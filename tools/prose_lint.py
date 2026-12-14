# -*- coding: utf-8 -*-
"""Bilingual academic prose linter (Python 3 standard library only).

Flags:
  - Overstated causal wording without identification caveat
  - Defensive openings & colloquial expressions
  - AI cliché phrases (customizable via --dictionary)
  - Paragraph-length monotony & flat sentence-length windows (vs journal reference CV)
  - Run-on sentences (>95 Chinese chars / >55 English words)
  - Theory/literature paragraphs >300 Chinese chars (or >180 English words) without citations

Note: Editorial heuristics only — cannot catch Chinese grammatical blends (句式杂糅);
always perform a final human/primary-author read-through of opening & transition sentences.

Usage:
  python3 prose_lint.py --input draft.md --profile auto
  python3 prose_lint.py --input draft.md --profile cn_top --out-md prose_report.md --out-json prose_report.json
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from prose_metrics import BASE, CITE, HAN, WORD, distribution, length, markdown, sentences

# Aggregate reference coefficients of variation from top management/finance/Chinese journals
BENCHMARKS = {
    'amj_en': {'paragraph': {'cv': 0.6373}, 'sentence': {'cv': 0.3889}},
    'jfe_en': {'paragraph': {'cv': 0.6420}, 'sentence': {'cv': 0.5205}},
    'cn_top': {'paragraph': {'cv': 0.7713}, 'sentence': {'cv': 0.5681}},
}

WEIGHTS = {
    'causal': 12,
    'citation_gap': 7,
    'defensive': 6,
    'colloquial': 5,
    'cliche': 4,
    'monotony': 6,
    'flat': 4,
    'run_on': 2,
}

RULES = {
    'causal': (
        r'\b(?:proves?(?:\s+causality)?|demonstrates?\s+(?:a\s+)?causal\s+effects?|causes|establishes causality)\b|证明了(?:因果关系|因果)?|彻底解决了内生性|导致了',
        'Check identification; otherwise use “is associated with”. 核对设计，不足时改为“与…相关”。',
    ),
    'colloquial': (
        '因果识别失败|跑回归|显著性不好',
        '写明具体未满足的假设、估计方法或置信区间。',
    ),
    'defensive': (
        r'^\s*(?:although our study has (?:several |some )?limitations|despite the fact that our sample is small|尽管本文存在(?:诸多|一些)?不足)',
        'Lead with scope: “The estimates apply to [population] in [period].” 先界定样本与外推边界。',
    ),
}


def windows(items, threshold):
    previous = -1
    for index in range(3, len(items)):
        group = items[index - 3:index + 1]
        if group[0][0] != group[-1][0]:
            continue
        sizes = [entry[-1] for entry in group]
        stats = distribution(sizes)
        if stats['cv'] <= threshold and max(abs(size / stats['mean'] - 1) for size in sizes) <= 0.15000001:
            if index != previous + 1:
                yield group[0], sizes, stats['cv']
            previous = index


def audit(source, profile, phrases):
    if profile == 'auto':
        if len(HAN.findall(source)) > len(WORD.findall(source)):
            profile = 'cn_top'
        else:
            profile = 'jfe_en' if re.search(r'\b(finance|loan|equity|liquidity|credit|banking)\b', source, re.I) else 'amj_en'
    bench = BENCHMARKS[profile]
    findings, paragraphs, periods = [], [], []
    rules = [(key, re.compile(pattern, re.I), tip) for key, (pattern, tip) in RULES.items()]
    for phrase, tip in phrases.items():
        pattern = re.escape(phrase).replace(r'\ ', r'\s+').replace("'", "['’]")
        if not HAN.search(phrase):
            pattern = r'\b' + pattern + r'\b'
        rules.append(('cliche', re.compile(pattern, re.I), tip))

    def add(kind, line, col, evidence, tip):
        findings.append(dict(rule=kind, line=line, col=col, evidence=evidence, suggestion=tip))

    for section, block, first, text in markdown(source):
        def position(offset):
            return first + text.count('\n', 0, offset), offset - text.rfind('\n', 0, offset)

        zh = len(HAN.findall(text)) > len(WORD.findall(text))
        size = length(text, zh)
        if not size:
            continue
        start = position(len(text) - len(text.lstrip()))
        key = (block, zh)
        paragraphs.append((key, *start, size))
        if section == 'theory' and size > (300 if zh else 180) and not CITE.search(text):
            add('citation_gap', *start, str(size), 'Verify the premise and cite its source. 核对理论前提并补原始出处。')
        for kind, pattern, tip in rules:
            for match in pattern.finditer(text):
                if kind == 'causal' and re.search(r'(?:cannot|not|never|doesn.t)\s+$|(?:未|并未|不能|无法)$', text[:match.start()], re.I):
                    continue
                add(kind, *position(match.start()), ' '.join(match[0].split()), tip)
        for offset, sentence in sentences(text):
            count = length(sentence, zh)
            if not count:
                continue
            location = position(offset + len(sentence) - len(sentence.lstrip()))
            periods.append((key, *location, count))
            if count > (95 if zh else 55):
                add('run_on', *location, str(count), 'Separate the claim from its qualification. 将判断与限定条件分开。')

    if not paragraphs:
        raise ValueError('No body prose found')

    stats, thresholds = {}, {}
    for label, items, rule in [('paragraph', paragraphs, 'monotony'), ('sentence', periods, 'flat')]:
        stats[label] = distribution([item[-1] for item in items])
        thresholds[label] = min(0.15, bench[label]['cv'] / 4)
        for start, sizes, cv in windows(items, thresholds[label]):
            add(rule, start[1], start[2], f'{sizes} CV={cv:.3f}', 'Group by argument, not length. 按论证功能调整，勿机械凑字数。')

    counts = Counter(entry['rule'] for entry in findings)
    checklist = [
        dict(
            rule=rule,
            count=counts[rule],
            points=min(24, counts[rule] * weight),
            action=next(entry['suggestion'] for entry in findings if entry['rule'] == rule),
        )
        for rule, weight in WEIGHTS.items()
        if counts[rule]
    ]
    score = max(0, 100 - sum(item['points'] for item in checklist))
    return dict(
        profile=profile,
        score=score,
        counts=dict(counts),
        checklist=checklist,
        **stats,
        reference_cv={label: bench[label]['cv'] for label in stats},
        window_cv_limits=thresholds,
        findings=sorted(findings, key=lambda entry: (entry['line'], entry['col'])),
    )


def render(result):
    lines = [
        f"# Prose audit · {result['profile']} · {result['score']}/100",
        '',
        'Review prompts, not evidence of authorship or invalid inference. Units: English words / Chinese nonspace characters by paragraph.',
        '',
    ]
    for key in ('paragraph', 'sentence'):
        lines.append(
            f"- {key}: n={{n}}, mean={{mean:.2f}}, SD={{sd:.2f}}, median={{median}}, IQR={{iqr}}, CV={{cv:.3f}}; reference CV={result['reference_cv'][key]:.3f}".format(
                **result[key]
            )
        )
    lines.extend(['', '## Prioritized revisions', ''])
    for item in result['checklist']:
        lines.append('- [ ] {rule} × {count} (−{points}): {action}'.format(**item))
    lines.extend(['', '## Locations · line:column', ''])
    for entry in result['findings']:
        lines.append('- `{line}:{col}` **{rule}** · {evidence} — {suggestion}'.format(**entry))
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description='Bilingual academic prose linter (rhythm, clichés, causal/defensive checks).')
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--profile', choices=['auto', 'amj_en', 'jfe_en', 'cn_top'], default='auto')
    parser.add_argument('--dictionary', type=Path, default=BASE / 'prose_cliches.json')
    for flag in ('--out-json', '--out-md'):
        parser.add_argument(flag, type=Path)
    args = parser.parse_args()
    result = audit(
        args.input.read_text(encoding='utf-8-sig'),
        args.profile,
        json.loads(args.dictionary.read_text(encoding='utf-8-sig')),
    )
    destinations = [path.resolve() for path in (args.out_json, args.out_md) if path]
    if len(set(destinations)) != len(destinations) or any(path == args.input.resolve() for path in destinations):
        parser.error('Output paths must be distinct and must not overwrite the input file.')
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(render(result), encoding='utf-8')
    if not destinations:
        print(render(result))


if __name__ == '__main__':
    main()
