"""Input sufficiency heuristics, separate from the fixed compliance RULES."""
from __future__ import annotations

import re


CORE_FIELDS = frozenset(('出卖人', '买受人', '合同编号', '金额', '单价', '总价', '签订日期', '期限'))
TYPE_FIELDS = {
    '销售': {'parties': ('出卖人', '买受人', '卖方', '买方', '销售方'),
           'amounts': ('金额', '单价', '总价', '价款'), 'terms': ('期限', '交货日期'), 'title': r'买卖|销售'},
    '采购': {'parties': ('采购人', '供应商', '采购方', '供货方', '供方', '需方', '出卖人', '买受人'),
           'amounts': ('金额', '单价', '总价', '采购价款'), 'terms': ('期限', '交货日期'), 'title': r'采购'},
    '租赁': {'parties': ('出租人', '承租人', '出租方', '承租方'),
           'amounts': ('租金', '押金', '保证金'), 'terms': ('租赁期限', '租期', '期限'), 'title': r'租赁|租用'},
    '服务': {'parties': ('委托人', '受托人', '服务提供方', '服务接受方', '服务方', '客户方'),
           'amounts': ('服务费', '服务费用', '服务报酬', '金额'), 'terms': ('服务期限', '期限'), 'title': r'服务'},
    '雇佣': {'parties': ('用人单位', '劳动者', '聘用方', '受聘人', '雇主', '雇员'),
           'amounts': ('工资', '薪酬', '劳动报酬'), 'terms': ('劳动合同期限', '聘用期限', '期限'), 'title': r'劳动合同|聘用|雇佣'},
    '合作': {'parties': ('合作方', '合作人', '甲方', '乙方', '丙方'),
           'amounts': ('出资额', '投资额', '合作费用', '金额'), 'terms': ('合作期限', '期限'), 'title': r'合作|合伙'},
    '转让': {'parties': ('转让人', '受让人', '转让方', '受让方'),
           'amounts': ('转让价款', '转让费', '金额'), 'terms': ('转让期限', '交付日期', '期限'), 'title': r'转让'},
    '特许经营': {'parties': ('特许人', '被特许人', '特许方', '被特许方'),
             'amounts': ('特许经营费', '特许权使用费', '加盟费'), 'terms': ('特许经营期限', '期限'), 'title': r'特许经营|加盟'},
    '工程承包': {'parties': ('发包人', '承包人', '发包方', '承包方'),
             'amounts': ('合同价款', '工程价款', '工程款', '金额'), 'terms': ('工期', '开工日期', '竣工日期', '期限'),
             'title': r'工程|施工|承包'},
    '委托': {'parties': ('委托人', '受托人', '委托方', '受托方'),
           'amounts': ('委托费用', '委托报酬', '报酬', '金额'), 'terms': ('委托期限', '期限'), 'title': r'委托'},
    '承揽': {'parties': ('定作人', '承揽人', '定作方', '承揽方'),
           'amounts': ('承揽报酬', '加工费', '报酬', '金额'), 'terms': ('承揽期限', '交付日期', '期限'), 'title': r'承揽|定作|加工'},
}
FIELD_NAMES = tuple(dict.fromkeys(
    ('出卖人', '买受人', '合同编号', '金额', '单价', '总价', '签订日期', '期限', '地址',
     '联系电话', '法定代表人', '委托代理人', '签订地点', '住所', '电话', '传真', '开户银行', '账号', '营业执照号码')
    + tuple(name for fields in TYPE_FIELDS.values() for key in ('parties', 'amounts', 'terms') for name in fields[key])))
TEMPLATE_BLANK_NOTICE = '本文件为未填写或未填完的合同模板，关键约定内容尚未补全，本次审查未覆盖实体条款；请补全合同后再审查。'
PLACEHOLDER = re.compile(r' {8,}|\u3000{4,}|_{2,}|＿{2,}|□{2,}|（\s*）|\(\s*\)')
_NAMES = '|'.join('[ \t\u3000]*'.join(map(re.escape, name)) for name in sorted(FIELD_NAMES, key=len, reverse=True))
_LABEL = re.compile('(?P<name>' + _NAMES + r')(?:[ \t\u3000]*[（(](?:大写|小写|甲方|乙方|章|签章|盖章)[）)])?')
_HEADING = re.compile(r'^(?:第[〇零一二三四五六七八九十百0-9]+条|[一二三四五六七八九十]+[、．.]|[（(]注|注[：:])')
# Colon labels are discovered from the document, independent of FIELD_NAMES.
_DOCUMENT_LABEL = re.compile(r'(?:^|(?<=[ \t\u3000]))(?P<name>[\u3400-\u9fff][\u3400-\u9fffA-Za-z0-9 \t\u3000]{1,23}?)'
                             r'(?:[（(](?:大写|小写|甲方|乙方|章|签章|盖章)[）)])?[ \t\u3000]*[：:]', re.MULTILINE)


def _merge(spans):
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]: merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        elif start < end: merged.append((start, end))
    return merged


def _has_value(value):
    return any(char.isalnum() for char in PLACEHOLDER.sub('', value))


def _field_values(text, labels):
    """Read only each label's own region; wrapped values retain W16 handling."""
    values = []
    for position, (name, start, value_start) in enumerate(labels):
        next_start = labels[position + 1][1] if position + 1 < len(labels) else len(text)
        line_end = text.find('\n', value_start)
        bound = min(next_start, line_end if line_end >= 0 else len(text))
        region = re.split(r'[，,；;。\t]', text[value_start:bound], maxsplit=1)[0]
        filled = _has_value(region)
        if not filled and line_end >= 0 and line_end < next_start:
            following = text[line_end + 1:next_start].splitlines()
            following = next((line.strip() for line in following if line.strip()), '')
            if following and not _HEADING.match(following): filled = _has_value(following)
        values.append((name, start, value_start, bound, filled))
    return values


def analyze_template_blank(text: str) -> dict:
    """Count original-character filler coverage without modifying input offsets.

    Typed core coverage and dictionary-independent label density are separate
    input-sufficiency criteria. Indentation density alone is never sufficient.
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
    document_labels = [(re.sub(r'\s', '', match['name']), match.start('name'), match.end())
                       for match in _DOCUMENT_LABEL.finditer(text)]
    # Known labels keep exact short field names when a preceding label-like phrase overlaps.
    labels.extend(item for item in document_labels
                  if not any(item[1] < end and start < item[2] for _, start, end in labels))
    labels = sorted(set(labels), key=lambda item: item[1])
    blank_names, filled_names, blank_count = set(), set(), 0
    empty_slots = 0
    for name, _start, value_start, bound, filled in _field_values(text, labels):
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
    selected = {kind: set(fields['parties'] + fields['amounts'] + fields['terms']) | {'合同编号', '签订日期'}
                for kind, fields in TYPE_FIELDS.items() if re.search(fields['title'], re.sub(r'\s', '', text[:600]))}
    selected = selected or {'通用': CORE_FIELDS}
    matched_core = {kind: sorted(blank_names & core) for kind, core in selected.items()}
    missing_core = (len(blank_names) >= 4 and field_ratio >= 0.8 and
                    any(len(blank_names & core) >= 3 and len(filled_names & core) <= 1 for core in selected.values()))
    own_values = _field_values(text, document_labels)
    own_blank = [name for name, _, _, _, filled in own_values if not filled]
    own_ratio = len(own_blank) / len(own_values) if own_values else 0.0
    substantive_ratio = substantive / len(text) if text else 0.0
    density_blank = len(own_values) >= 6 and own_ratio >= 0.6 and substantive_ratio <= 0.4
    symbols_only = bool(merged) and substantive == 0
    return {'blank_ratio': ratio, 'substantive_characters': substantive, 'blank_fields': len(merged) + empty_slots,
            'is_mostly_blank': bool(missing_core or density_blank or symbols_only), 'identified_fields': len(labels),
            'blank_labeled_fields': blank_count, 'blank_labeled_ratio': field_ratio,
            'blank_field_names': sorted(blank_names), 'filled_field_names': sorted(filled_names),
            'criterion': 'critical_fields_unfilled' if missing_core else 'blank_density_mostly' if density_blank
                         else 'placeholder_only' if symbols_only else 'not_mostly_blank',
            'method': 'template_blank_input_sufficiency_v2/types_and_document_labels',
            'contract_field_profiles': list(selected), 'matched_core_blank_fields': matched_core,
            'document_label_check': {'identified_fields': len(own_values), 'blank_labeled_fields': len(own_blank),
                                     'blank_labeled_ratio': own_ratio, 'blank_field_names': sorted(set(own_blank))},
            'substantive_ratio': substantive_ratio}
