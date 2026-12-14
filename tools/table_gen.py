# -*- coding: utf-8 -*-
"""Generate publication-ready Markdown and LaTeX three-line tables from CSV (stdlib only).

Supports styles:
  - amj   : † p<.10, * p<.05, ** p<.01, *** p<.001
  - jfe   : * p<0.10, ** p<0.05, *** p<0.01
  - cn_gb : 中文国标三线表 (* p<0.1, ** p<0.05, *** p<0.01)

Usage:
  python3 table_gen.py --input results.csv --style cn_gb --title "表1 基准回归结果" \
      --out-md table1.md --out-tex table1.tex
"""
import argparse
import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path


LEVELS = {
    'amj': [('†', '.10'), ('*', '.05'), ('**', '.01'), ('***', '.001')],
    'jfe': [('*', '0.10'), ('**', '0.05'), ('***', '0.01')],
    'cn_gb': [('*', '0.1'), ('**', '0.05'), ('***', '0.01')],
}
CHINESE = {
    'Controls': '控制变量',
    'Firm FE': '企业固定效应',
    'Year FE': '年份固定效应',
    'Industry FE': '行业固定效应',
    'Observations': '观测值',
    'Within R2': '组内 R²',
    'Mean DV': '因变量均值',
    'Yes': '是',
    'No': '否',
    'Mean': '均值',
    'SD': '标准差',
    'Min': '最小值',
    'Max': '最大值',
}
ESCAPES = {char: '\\' + char for char in '&%$#_{}'}
ESCAPES.update({
    '\\': r'\textbackslash{}',
    '~': r'\textasciitilde{}',
    '^': r'\textasciicircum{}',
    '²': '$^2$',
    '<': '$<$',
    '>': '$>$',
    '†': r'$\dagger$',
})


def tex(text):
    return ''.join(ESCAPES.get(char, char) for char in text)


def number(raw):
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ValueError(f'Expected numeric value, got {raw!r}') from None
    if not value.is_finite():
        raise ValueError(f'Nonfinite value: {raw}')
    return value


def read_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if not all(fields) or len(set(fields)) != len(fields):
            raise ValueError('Blank or duplicate column name')
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'Ragged row {reader.line_num}')
            rows.append({key: value.strip() for key, value in row.items()})
    if not rows:
        raise ValueError('No input rows')
    return rows


def build(args):
    rows = read_rows(args.input)
    chinese = args.style == 'cn_gb'
    translate = lambda text: CHINESE.get(text, text) if chinese else text
    fixed = lambda value: format(value, f'.{args.decimals}f')

    def statistic(raw, label):
        value = number(raw)
        if label.lower() in ('n', 'obs', 'observations', 'firms', 'years', '样本量', '观测值'):
            if value < 0 or value != int(value):
                raise ValueError(f'Invalid count: {raw}')
            return str(int(value))
        return fixed(value)

    header = ['变量' if chinese else 'Variable']
    if args.mode == 'summary' and 'model_col' not in rows[0]:
        label, *fields = rows[0]
        if not fields:
            raise ValueError('Summary needs statistic columns')
        body = [[row[label]] + [statistic(row[key], key) for key in fields] for row in rows]
        return header + list(map(translate, fields)), body, [], ''

    models = list(dict.fromkeys(row['model_col'] for row in rows))
    estimates, errors, footer = {}, {}, {}
    bracket = args.se_mode == 'bracket'
    for row in rows:
        term, model = row['term'], row['model_col']
        if not term or not model or model in estimates.get(term, {}) or model in footer.get(term, {}):
            raise ValueError(f'Empty or duplicate key: {term}, {model}')
        if row.get('row_type') == 'meta' or args.mode == 'summary':
            raw = row.get('value') or row.get('beta', '')
            if not raw:
                raise ValueError(f'Missing value: {term}')
            if args.mode == 'summary':
                estimates.setdefault(term, {})[model] = statistic(raw, model)
            else:
                try:
                    Decimal(raw)
                except InvalidOperation:
                    cell = translate(raw)
                else:
                    cell = statistic(raw, term)
                footer.setdefault(term, {})[model] = cell
            continue
        beta, se, prob = [number(row[key]) for key in ('beta', 'se', 'p_value')]
        if not 0 <= prob <= 1 or se < 0:
            raise ValueError(f'Invalid probability or standard error: {term}')
        mark = next((symbol for symbol, cut in reversed(LEVELS[args.style]) if prob < Decimal(cut)), '')
        estimates.setdefault(term, {})[model] = fixed(beta) + mark
        stat = number(row['t_stat']) if row.get('t_stat') else None
        if bracket and stat is None:
            if not se:
                raise ValueError('Cannot derive t with zero SE')
            stat = beta / se
        errors.setdefault(term, {})[model] = f'[{fixed(stat)}]' if bracket else f'({fixed(se)})'

    def cells(mapping):
        return [mapping.get(model, '') for model in models]

    body = []
    for term, values in estimates.items():
        body.append([term] + cells(values))
        if term in errors:
            body.append([''] + cells(errors[term]))
    foot = [[translate(term)] + cells(values) for term, values in footer.items()]
    note = ''
    if errors:
        if chinese:
            note = '方括号内为 t 值。' if bracket else '圆括号内为标准误。'
            note += '，'.join(f'{mark} p<{level}' for mark, level in LEVELS[args.style]) + '。'
        else:
            note = 't statistics in brackets. ' if bracket else 'Standard errors in parentheses. '
            note += ', '.join(f'{mark} p < {level}' for mark, level in LEVELS[args.style]) + '.'
    return header + models, body, foot, note


def render(args):
    header, body, foot, note = build(args)
    note = ' '.join(filter(None, [note, args.note]))
    if note:
        note = ('注：' if args.style == 'cn_gb' else 'Note. ') + note
    md = [f'**{args.title}**', ''] if args.title else []
    latex = [r'\begin{table}[htbp]', r'\centering', r'\begin{threeparttable}']
    if args.title:
        latex.append(r'\caption{' + tex(args.title) + '}')
    latex += [r'\begin{tabular}{l' + 'c' * (len(header) - 1) + '}', r'\toprule']

    def line(row, estimate=False):
        md.append('| ' + ' | '.join(cell.replace('|', r'\|').replace('\n', ' ') for cell in row) + ' |')
        formatted = []
        for index, cell in enumerate(row):
            match = re.fullmatch(r'(-?\d+(?:\.\d+)?)(†|\*+)', cell) if estimate and index else None
            if match:
                mark = match[2] if match[2] != '†' else r'\dagger'
                formatted.append(match[1] + '$^{' + mark + '}$')
            else:
                formatted.append(tex(cell))
        latex.append(' & '.join(formatted) + r' \\')

    line(header)
    md.append('| --- |' + ' ---: |' * (len(header) - 1))
    latex.append(r'\midrule')
    for row in body:
        line(row, True)
    if foot and args.style != 'cn_gb':
        latex.append(r'\midrule')
    for row in foot:
        line(row)
    latex += [r'\bottomrule', r'\end{tabular}']
    if note:
        md += ['', note.replace('*', r'\*')]
        latex += [r'\begin{tablenotes}[flushleft]', r'\footnotesize\item ' + tex(note), r'\end{tablenotes}']
    latex += [r'\end{threeparttable}', r'\end{table}']
    for path, lines in [(args.out_md, md), (args.out_tex, latex)]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Generate AMJ/JFE/Chinese GB three-line tables from CSV.')
    for flag in ('--input', '--out-md', '--out-tex'):
        parser.add_argument(flag, type=Path, required=True)
    parser.add_argument('--style', choices=LEVELS, required=True)
    parser.add_argument('--title', default='')
    parser.add_argument('--note', default='')
    parser.add_argument('--mode', choices=['regression', 'summary'], default='regression')
    parser.add_argument('--se-mode', choices=['paren', 'bracket'], default='paren')
    parser.add_argument('--decimals', type=int, choices=range(16), default=3)
    options = parser.parse_args()
    if len({path.resolve() for path in (options.input, options.out_md, options.out_tex)}) != 3:
        parser.error('Use distinct input and output paths')
    try:
        render(options)
    except (ValueError, KeyError, OSError, csv.Error, ArithmeticError) as error:
        parser.error(str(error))
