"""Input sufficiency heuristics, separate from the fixed compliance RULES."""
from __future__ import annotations

import re


FIELD_NAMES = ('出卖人', '买受人', '合同编号', '金额', '单价', '总价', '签订日期', '期限', '地址',
               '联系电话', '法定代表人', '委托代理人', '签订地点', '住所', '电话', '传真', '开户银行', '账号', '营业执照号码')
CORE_FIELDS = frozenset(('出卖人', '买受人', '合同编号', '金额', '单价', '总价', '签订日期', '期限'))
TEMPLATE_BLANK_NOTICE = '本文件为未填写或未填完的合同模板，关键约定内容尚未补全，本次审查未覆盖实体条款；请补全合同后再审查。'
PLACEHOLDER = re.compile(r' {8,}|\u3000{4,}|_{2,}|＿{2,}|□{2,}|（\s*）|\(\s*\)')
_NAMES = '|'.join('[ \t\u3000]*'.join(map(re.escape, name)) for name in sorted(FIELD_NAMES, key=len, reverse=True))
_LABEL = re.compile('(?P<name>' + _NAMES + r')(?:[ \t\u3000]*[（(](?:大写|小写|甲方|乙方|章|签章|盖章)[）)])?')
_HEADING = re.compile(r'^(?:第[〇零一二三四五六七八九十百0-9]+条|[一二三四五六七八九十]+[、．.]|[（(]注|注[：:])')


def _merge(spans):
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]: merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        elif start < end: merged.append((start, end))
    return merged


def _has_value(value):
    return any(char.isalnum() for char in PLACEHOLDER.sub('', value))


def analyze_template_blank(text: str) -> dict:
    """Count original-character filler coverage without modifying input offsets.

    Core-field coverage decides whether long standard wording is still an
    unfilled form. Indentation density alone never classifies a filled contract.
    """
    if not isinstance(text, str): raise TypeError('Contract text must be a string')
    spans = [(match.start(), match.end()) for match in PLACEHOLDER.finditer(text)]
    labels = []
    for match in _LABEL.finditer(text):
        tail = text[match.end():]
        colon = re.match(r'[ \t\u3000]*[：:]', tail)
        gap = re.match(r'[ \t\u3000]*', tail)[0]
        if colon or len(gap) >= 8 or gap.count('\u3000') >= 4 or tail.startswith(('\n', '\r')):
            labels.append((re.sub(r'\s', '', match['name']), match.start(), match.end() + (colon.end() if colon else 0)))
    blank_names, filled_names, blank_count = set(), set(), 0
    empty_slots = 0
    for position, (name, _start, value_start) in enumerate(labels):
        next_start = labels[position + 1][1] if position + 1 < len(labels) else len(text)
        line_end = text.find('\n', value_start)
        bound = min(next_start, line_end if line_end >= 0 else len(text))
        region = text[value_start:bound]
        region = re.split(r'[，,；;。\t]', region, maxsplit=1)[0]
        filled = _has_value(region)
        if not filled and line_end >= 0 and line_end < next_start:
            # Filled values may wrap to the following physical line.
            following = text[line_end + 1:next_start].splitlines()
            following = next((line.strip() for line in following if line.strip()), '')
            if following and not _HEADING.match(following): filled = _has_value(following)
        if filled:
            filled_names.add(name)
        else:
            blank_names.add(name); blank_count += 1
            if bound > value_start and text[value_start:bound].isspace():
                spans.append((value_start, bound))
            else:
                empty_slots += 1
    merged = _merge(spans)
    stripped = []
    previous = 0
    for start, end in merged:
        stripped.append(text[previous:start]); previous = end
    stripped.append(text[previous:])
    substantive = sum(not char.isspace() for char in ''.join(stripped))
    covered = sum(end - start for start, end in merged)
    ratio = covered / len(text) if text else 0.0
    field_ratio = blank_count / len(labels) if labels else 0.0
    core_blank = blank_names & CORE_FIELDS
    core_filled = filled_names & CORE_FIELDS
    missing_core = (len(blank_names) >= 4 and len(core_blank) >= 3 and len(core_filled) <= 1 and field_ratio >= 0.8)
    symbols_only = bool(merged) and substantive == 0
    return {'blank_ratio': ratio, 'substantive_characters': substantive, 'blank_fields': len(merged) + empty_slots,
            'is_mostly_blank': bool(missing_core or symbols_only), 'identified_fields': len(labels),
            'blank_labeled_fields': blank_count, 'blank_labeled_ratio': field_ratio,
            'blank_field_names': sorted(blank_names), 'filled_field_names': sorted(filled_names),
            'criterion': 'critical_fields_unfilled' if missing_core else 'placeholder_only' if symbols_only else 'not_mostly_blank',
            'method': 'template_blank_input_sufficiency_v1'}
