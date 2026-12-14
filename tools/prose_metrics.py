# -*- coding: utf-8 -*-
"""Paragraph and sentence metrics helpers for bilingual academic prose linting (stdlib only)."""
import re
import statistics as stats
from pathlib import Path

BASE = Path(__file__).resolve().parent
WORD = re.compile(r"[A-Za-zÀ-ž0-9]+(?:[’'-][A-Za-zÀ-ž0-9]+)*")
HAN = re.compile(r'[\u4e00-\u9fff]')
CITE = re.compile(
    r'[(（][^()（）]{0,500}?(?:19|20)\d{2}[a-z]?[^()（）]{0,500}?[)）]|[\[［]\s*\d+(?:[，,、–\- ]+\d+)*\s*[\]］]'
)
END = re.compile(r'''[。！？!?]+[”’」』"']*|\.+[”’"']*(?=\s|$)''')


def length(text, zh):
    return len(re.sub(r'\s', '', text)) if zh else len(WORD.findall(text))


def sentences(text):
    start = 0
    for match in END.finditer(text):
        if re.search(
            r'\b(?:e\.g|i\.e|et al|Dr|Mr|Ms|Prof|Fig|Eq|[A-Z])\.$',
            text[max(0, match.end() - 10):match.end()],
        ):
            continue
        yield start, text[start:match.end()]
        start = match.end()
        while start < len(text) and text[start].isspace():
            start += 1
    if start < len(text):
        yield start, text[start:]


def distribution(values):
    if not values:
        return dict(n=0, mean=0, median=0, sd=0, cv=0, iqr=0)
    mean = stats.mean(values)
    sd = stats.pstdev(values)
    quartiles = stats.quantiles(values, method='inclusive') if len(values) > 1 else [0] * 3
    return dict(
        n=len(values),
        mean=mean,
        median=stats.median(values),
        sd=sd,
        cv=sd / mean if mean else 0,
        iqr=quartiles[2] - quartiles[0],
    )


def markdown(source):
    section, depth, block, fence = 'body', 0, 0, ''
    buffer = []
    first = 1
    for line, raw in enumerate(source.splitlines() + [''], 1):
        text = raw.strip()
        heading = re.match(r'^(#{1,6})\s+(.+)', text)
        marker = re.match(r'`{3,}|~{3,}|\$\$', text)
        if fence:
            if text.startswith(fence):
                fence = ''
            continue
        if text and not (
            heading
            or marker
            or text.startswith(('|', '![', '<!--', '>', '```'))
            or re.match(r'^(?:图|表|附表)\s*\d+\s+[^。！？]*$|^[-=*]{3,}$', text)
            or text.count('|') >= 2
        ):
            if not buffer:
                first = line
            buffer.append(re.sub(r'`[^`]*`', lambda m: ' ' * len(m[0]), raw))
            continue
        if buffer:
            body = '\n'.join(buffer)
            if body.strip():
                yield section, block, first, body
            buffer = []
        if text:
            block += 1
        if marker and not (text.startswith('$$') and '$$' in text[2:]):
            fence = marker[0]
        if heading:
            level, title = len(heading[1]), heading[2].lower()
            if re.match(r'(references|bibliography|appendix|参考文献|附录|致谢)', title):
                break
            if re.search(r'theor|literature|hypothes|理论|文献|假[说设]', title):
                section, depth = 'theory', level
            elif re.search(r'introduction|引言|引论|绪论|问题提出', title):
                section, depth = 'intro', level
            elif level <= depth or re.search(r'^methods?|^results?|研究设计|实证结果', title):
                section, depth = 'body', level
