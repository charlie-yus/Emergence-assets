# -*- coding: utf-8 -*-
"""Inter-coder reliability and rare-class LLM/human validation diagnostics.

Provides:
  - krippendorff_alpha (nominal, ordinal, interval)
  - cohens_kappa (unweighted or quadratic weighted)
  - rare_class_audit (precision, recall, FPR/FNR, Wilson 95% CIs, F1, prevalence bias)
  - export_adjudication_sheet (exports disagreements & low-confidence cases for blind resolution)
"""
from math import sqrt
import numpy as np
import pandas as pd


def krippendorff_alpha(ratings_matrix, level='nominal'):
    """Rows are units, columns are coders. Ordinal labels must sort in measurement order."""
    ratings = pd.DataFrame(ratings_matrix)
    if ratings.shape[1] < 2 or level not in ('nominal', 'ordinal', 'interval'):
        raise ValueError('Expected two or more coders and a supported level')
    ratings = ratings.loc[ratings.count(axis=1) >= 2]
    codes, labels = pd.factorize(ratings.to_numpy().ravel(), sort=level != 'nominal')
    if len(labels) < 2:
        return np.nan
    counts = np.bincount(codes[codes >= 0]).astype(float)
    if level == 'ordinal':
        scores = counts.cumsum() - counts / 2
    elif level == 'interval':
        scores = np.asarray(labels, dtype=float)
        if not np.isfinite(scores).all():
            raise ValueError('Nonfinite rating')

    def disagreement(values, freq):
        total = freq.sum()
        if level == 'nominal':
            return (total ** 2 - freq @ freq) / (total - 1)
        centered = scores[values] - np.average(scores[values], weights=freq)
        return 2 * total * (freq @ (centered ** 2)) / (total - 1)

    observed = 0.0
    for row in codes.reshape(ratings.shape):
        values, freq = np.unique(row[row >= 0], return_counts=True)
        observed += disagreement(values, freq.astype(float))
    expected = disagreement(np.arange(len(labels)), counts)
    return float(1 - observed / expected) if expected else np.nan


def _pairs(first, second):
    pairs = pd.DataFrame({'first': list(first), 'second': list(second)}).dropna()
    if pairs.empty:
        raise ValueError('No complete pairs')
    return pairs.to_numpy()


def cohens_kappa(y1, y2, weights=None):
    pairs = _pairs(y1, y2)
    codes, labels = pd.factorize(pairs.ravel(), sort=True)
    confusion = np.zeros((len(labels), len(labels)), dtype=int)
    np.add.at(confusion, tuple(codes.reshape(-1, 2).T), 1)
    if weights not in (None, 'quadratic'):
        raise ValueError('Use None or quadratic')
    ranks = np.arange(len(labels))
    cost = np.subtract.outer(ranks, ranks) ** 2 if weights else 1 - np.eye(len(labels))
    expected = np.outer(confusion.sum(1), confusion.sum(0)) / len(pairs)
    denominator = (cost * expected).sum()
    return dict(
        kappa=float(1 - (cost * confusion).sum() / denominator) if denominator else np.nan,
        percent_agreement=float(100 * np.trace(confusion) / len(pairs)),
        labels=labels.tolist(),
        confusion_matrix=confusion.tolist(),
        n=len(pairs),
    )


def rare_class_audit(y_gold, y_pred, positive_label=1):
    gold, pred = (_pairs(y_gold, y_pred) == positive_label).T
    tp, fp, fn, tn = [int(mask.sum()) for mask in (gold & pred, ~gold & pred, gold & ~pred, ~gold & ~pred)]
    result = dict(tp=tp, fp=fp, fn=fn, tn=tn, wilson_95={})
    critical = 1.959963984540054
    for name, hits, size in [
        ('precision', tp, tp + fp),
        ('recall', tp, tp + fn),
        ('false_positive_rate', fp, fp + tn),
        ('false_negative_rate', fn, tp + fn),
        ('gold_rate', tp + fn, len(gold)),
        ('pred_rate', tp + fp, len(gold)),
    ]:
        rate = result[name] = hits / size if size else None
        bounds = None
        if size:
            center = hits + critical ** 2 / 2
            width = critical * sqrt(hits * (1 - rate) + critical ** 2 / 4)
            bounds = [
                max(0, (center - width) / (size + critical ** 2)),
                min(1, (center + width) / (size + critical ** 2)),
            ]
        result['wilson_95'][name] = bounds
    result['f1'] = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None
    result['prevalence_bias'] = (fp - fn) / len(gold)
    return result


def export_adjudication_sheet(df, unit_id_col, text_col, coder_cols, out_csv, confidence_threshold=0.8):
    review = df[coder_cols].nunique(axis=1) > 1
    for coder in coder_cols:
        column = coder + '_confidence'
        if column in df and confidence_threshold is not None:
            review |= df[column].lt(confidence_threshold)
    sheet = df.loc[review, [unit_id_col, text_col, *coder_cols]].copy()
    sheet['human_gold_label'] = sheet['adjudication_rationale'] = ''
    sheet.to_csv(out_csv, index=False)
    return sheet
