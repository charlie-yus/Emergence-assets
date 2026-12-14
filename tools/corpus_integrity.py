# -*- coding: utf-8 -*-
"""Anti-false-zero document coverage and section-subset gates for text mining.

Prevents missing, unreadable, or scanned-empty filings (<min_valid_chars) from being
silently coded as 0 ("firm did not mention topic"), and verifies section hits <= full-text hits.
Never mutates the input DataFrame.
"""
import json
from pathlib import Path
import numpy as np


def _coverage(df, present, chars, minimum):
    if not df[present].dropna().isin([0, 1]).all() or minimum < 1:
        raise ValueError('Invalid presence flag or threshold')
    failed = (df[present].eq(0) | df[chars].lt(minimum)).fillna(False)
    valid = (df[present].eq(1) & df[chars].ge(minimum)).fillna(False)
    return valid, failed


def clean_anti_false_zero(
    df,
    id_col,
    year_col,
    doc_present_col,
    char_count_col,
    full_hit_col,
    section_hit_col=None,
    section_char_col=None,
    min_valid_chars=500,
):
    """Return a copy where hit counts on missing/unreadable sources are set to NaN instead of 0."""
    valid, _ = _coverage(df, doc_present_col, char_count_col, min_valid_chars)
    clean = df.copy()
    for column in (full_hit_col, section_hit_col):
        if column is not None:
            clean.loc[~valid, column] = np.nan
    return clean


def audit_corpus_integrity(
    df,
    id_col,
    year_col,
    doc_present_col,
    char_count_col,
    full_hit_col,
    section_hit_col=None,
    section_char_col=None,
    min_valid_chars=500,
    out_dir='.',
    strict=False,
):
    """Audit true positives, true zeros, missing sources, false zeros, and section-subset violations."""
    valid, failed = _coverage(df, doc_present_col, char_count_col, min_valid_chars)
    full = df[full_hit_col]
    subset = valid & False
    hits = [full_hit_col]
    if section_hit_col is not None:
        hits.append(section_hit_col)
        subset |= df[section_hit_col].gt(full).fillna(False)
    if section_char_col is not None:
        subset |= df[section_char_col].gt(df[char_count_col]).fillna(False)
    values = df[hits]
    zeros = values.eq(0).any(axis=1)
    populated = values.notna().any(axis=1)
    unknown = ~(valid | failed)
    bad = (failed & populated) | subset | (unknown & populated) | values.lt(0).any(axis=1)

    def keys(mask):
        return json.loads(df.loc[mask, [id_col, year_col]].to_json(orient='records'))

    report = dict(
        rows=len(df),
        true_positive=int((valid & full.gt(0)).sum()),
        true_zero=int((valid & full.eq(0)).sum()),
        missing_source=int((~valid).sum()),
        unknown_coverage=int(unknown.sum()),
        unverified_zero_rows=int((unknown & zeros).sum()),
        false_zero_violations=int((failed & zeros).sum()),
        invalid_source_populated=int((failed & populated).sum()),
        section_subset_violations=int(subset.sum()),
        section_offenders=keys(subset),
        false_zero_offenders=keys(failed & zeros),
        status='BLOCK' if bad.any() else 'PASS',
    )
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'corpus_integrity_report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    if strict and bad.any():
        raise ValueError('Blocked; inspect corpus_integrity_report.json')
    return report
