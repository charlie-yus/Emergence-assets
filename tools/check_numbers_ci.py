# -*- coding: utf-8 -*-
"""Config-driven Paper CI verifier (Python 3 standard library only).

Checks:
1. Frozen artifact SHA-256 prefix verification.
2. Forbidden phrase interception (e.g., p=0.000, proves causality, TODO/???).
3. Statistical numbers in tables & prose matched against result CSVs across precisions.
4. Optional explicit row assertions from result CSVs.

Usage:
  python3 check_numbers_ci.py --config ci_config.json --out-json ci_report.json --out-md ci_report.md
"""
import argparse
import csv
import glob
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path


NUMBER = r'[+−-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?'
TOKEN = re.compile(r'(?<![\d.])' + NUMBER + r'(?!\d)')
STAT = re.compile(
    r'(?<![a-z])(?:β|\\beta|beta|b|p(?:[- ]?value)?|s\.?e\.?|n|r(?:²|\^?2|\^\{2\})|t|f|z|obs|firms|years|样本量|标准误|系数)\s*[*$]*\s*(?:[=<>≤≥≈:：]|\\(?:leq|geq))+\s*[*$]*\s*$',
    re.I,
)
IGNORE = [
    r'\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b',
    r'[(（](?:19|20)\d{2}[a-z]?[)）]',
    r'(?:\b(?:table|figure|section)\s*|[表图第]\s*)\d+(?:\.\d+)*',
    r'\b(?:H\d+[a-z]?|t[-−+]\d+)\b',
    r'^\s*#{1,6}\s+\d+(?:\.\d+)*',
]
FORBIDDEN = [
    r'(?<![a-z])p\s*[<=]\s*0?\.000(?!\d)',
    r'\bproves\s+causality\b',
    r'因果证明',
    r'\b(?:TBD|TODO|XXX)\b',
    r'\?{3,}',
]


def normalize(raw):
    raw = raw.replace(',', '').replace('−', '-').lstrip('+')
    return re.sub(r'^(-?)\.', r'\g<1>0.', raw)


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def source_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        keys = reader.fieldnames or []
        if not keys or not all(keys) or len(keys) != len(set(keys)):
            raise ValueError(f'Invalid headers: {path}')
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'Ragged row: {path}:{reader.line_num}')
            yield row


def decimals(value):
    if type(value) is not int or not 0 <= value <= 15:
        raise ValueError('Decimals must be integers in 0..15')
    return value


def audit(config_path, report):
    config = json.loads(config_path.read_text(encoding='utf-8-sig'))
    base = config_path.parent
    report.update(
        project_name=config.get('project_name', 'Paper'),
        target_journal=config.get('target_journal', ''),
    )
    issues = report['issues']

    def flag(kind, value, file='', line=None, snippet='', severity='P0'):
        issues.append(dict(kind=kind, value=value, file=file, line=line, snippet=snippet, severity=severity))

    for name, prefix in config.get('frozen_artifacts', {}).items():
        path = base / name
        actual = digest(path) if path.is_file() else 'missing'
        if not re.fullmatch('[a-fA-F0-9]{1,64}', prefix) or not actual.startswith(prefix.lower()):
            flag('frozen', actual, name, snippet=f'Expected SHA-256 prefix {prefix}')

    sources = set()
    for pattern in config['csv_sources']:
        absolute = pattern if Path(pattern).is_absolute() else glob.escape(str(base.resolve())) + '/' + pattern
        paths = {Path(name).resolve() for name in glob.glob(absolute, recursive=True) if Path(name).is_file()}
        if not paths:
            flag('source', 'Pattern matched no files', pattern)
        sources.update(paths)

    corpus = set()
    precision = [decimals(value) for value in config.get('rounding_decimals', [2, 3, 4])]
    for path in sorted(sources):
        for row in source_rows(path):
            for cell in row.values():
                raw = cell.strip().rstrip('%％')
                if not re.fullmatch(NUMBER, raw):
                    continue
                value = Decimal(normalize(raw))
                if abs(value.adjusted()) > 500:
                    raise ValueError(f'Extreme numeric exponent: {path}')
                for candidate in (value, abs(value), value * 100, abs(value) * 100):
                    if candidate == int(candidate):
                        corpus.add(str(int(candidate)))
                    corpus.update(format(candidate, f'.{digits}f') for digits in precision)
    if not corpus or not config['manuscripts']:
        flag('input', 'Missing numeric corpus or manuscript list')

    ignores = [re.compile(pattern, re.I) for pattern in IGNORE + config.get('ignore_patterns', [])]
    forbidden = [(re.compile(pattern, re.I), 'P0') for pattern in FORBIDDEN]
    for rule in config.get('forbidden_phrases', []):
        if isinstance(rule, str):
            rule = {'pattern': rule}
        severity = rule.get('severity', 'P0')
        if severity not in ('P0', 'P1'):
            raise ValueError('Invalid forbidden phrase severity')
        forbidden.append((re.compile(rule['pattern'], re.I), severity))

    seen = set()
    for name in config['manuscripts']:
        lines = (base / name).read_text(encoding='utf-8-sig').splitlines()
        in_table = False
        for index, line in enumerate(lines, 1):
            for pattern, severity in forbidden:
                for match in pattern.finditer(line):
                    flag('forbidden', match[0], name, index, line, severity)
            masked = line
            for pattern in ignores:
                masked = pattern.sub(lambda match: ' ' * len(match[0]), masked)
            separator = '|' in line and re.fullmatch(r'[\s|:-]+', line)
            in_table = '|' in line and (
                in_table
                or bool(separator)
                or line.strip().startswith('|')
                or (index < len(lines) and '|' in lines[index] and bool(re.fullmatch(r'[\s|:-]+', lines[index])))
            )
            for match in TOKEN.finditer(masked):
                token = normalize(match[0])
                seen.add(token)
                if not (in_table and '.' in token or STAT.search(masked[:match.start()])):
                    continue
                report['checked'] += 1
                if token in corpus:
                    report['matched'] += 1
                else:
                    flag('orphan', match[0], name, index, line)
                    issues[-1].update(context='table' if in_table else 'prose', column=match.start() + 1)

    for rule in config.get('explicit_assertions', []):
        name = rule['csv']
        path = (base / name).resolve()
        rows = (
            [row for row in source_rows(path) if all(row[key] == str(value) for key, value in rule.get('filter', {}).items())]
            if path in sources
            else []
        )
        if len(rows) != 1:
            flag('assertion', rule['label'], name, snippet=f'Expected one verified row; got {len(rows)}')
            continue
        raw = rows[0][rule['column']].strip()
        if not re.fullmatch(NUMBER, raw):
            flag('assertion', rule['label'], name, snippet='Invalid numeric cell')
            continue
        value = Decimal(normalize(raw))
        expected = format(value, f".{decimals(rule.get('decimals', 4))}f")
        if ('expected' in rule and value != Decimal(str(rule['expected']))) or (
            rule.get('must_appear_in_manuscript', True) and expected not in seen
        ):
            flag('assertion', rule['label'], name, snippet=f'Check {rule["column"]} = {expected} against manuscript and expected value')


def main():
    parser = argparse.ArgumentParser(description='Config-driven manuscript number & SHA-256 CI checker.')
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--out-json', type=Path, default=Path('ci_report.json'))
    parser.add_argument('--out-md', type=Path, default=Path('ci_report.md'))
    args = parser.parse_args()
    report = dict(issues=[], checked=0, matched=0)
    try:
        audit(args.config, report)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, csv.Error, re.error) as exc:
        report['issues'].append(dict(kind='input', value=str(exc), file=str(args.config), line=None, snippet='', severity='P0'))
    counts = {level: sum(issue['severity'] == level for issue in report['issues']) for level in ['P0', 'P1']}
    rate = report['matched'] / report['checked'] if report['checked'] else None
    report.update(counts=counts, match_rate=rate)
    summary = f"{report['matched']}/{report['checked']} matched ({format(rate, '.2%') if rate is not None else 'N/A'}); P0: {counts['P0']}; P1: {counts['P1']}"
    lines = [f"# {report.get('project_name', 'Paper')} — {report.get('target_journal', '')} audit", '', summary, '']
    for issue in report['issues']:
        location = issue['file'] + (f":{issue['line']}" if issue['line'] else '')
        lines.append(f"- {issue['severity']} {issue['kind']} `{location}`: `{issue['value']}` — {issue['snippet']}")
    for path, text in [(args.out_md, '\n'.join(lines)), (args.out_json, json.dumps(report, indent=2, ensure_ascii=False))]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + '\n', encoding='utf-8')
    print(summary)
    return int(bool(counts['P0']))


if __name__ == '__main__':
    raise SystemExit(main())
