"""Locate exact-text candidates only; no clock, database, network or legal decision."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
import hashlib
import re

TRIGGERS = {
    '履约保证': 'other', '付款': 'payment', '支付': 'payment', '结算': 'settlement',
    '交付': 'delivery', '验收': 'acceptance', '质保': 'warranty', '保修': 'warranty',
    '期限': 'other', '届满': 'other', '到期': 'other', '退还': 'settlement',
    '返还': 'settlement', '解付': 'settlement',
}
_WORD = re.compile('|'.join(TRIGGERS))
_FULL = r'(?P<year>\d{4})\s*年\s*(?P<month>\d{1,2})\s*月\s*(?P<day>\d{1,2})\s*日'
_DATE = re.compile(_FULL)
_NUMBER = r'[0-9一二三四五六七八九十百两]+'
_RELATIVE = re.compile(r'(?:自|从)?(?P<anchor>[^。；;\n]{0,45}?)(?:之日|日)起\s*(?P<n>' + _NUMBER + r')\s*(?P<unit>天|日|个月|月|年)(?:内)?')
_UNSURE = re.compile(r'若|如果|暂定|预计|另行|顺延|延期|工作日|不迟于另|示例')
OCR_CONFIRMATION_MESSAGE = '本合同含 OCR 识别内容。请核对原 PDF 后，在履约页手工填写已确认的事项、日期和依据。'


def input_uses_ocr(rule_result: dict) -> bool:
    """同时兼容保存了整份来源或仅保存逐页来源的报告。"""
    return (rule_result.get('input_text_source') in ('ocr_only', 'mixed_ocr')
            or any(page.get('source') == 'ocr' for page in rule_result.get('input_ocr_pages') or []))


def _dates(text):
    values = []
    for match in _DATE.finditer(text):
        try:
            values.append((date(*(int(match[k]) for k in ('year', 'month', 'day'))), match))
        except ValueError:
            return []
    return values


def _integer(value):
    if value.isascii() and value.isdigit():
        return int(value)
    digits = dict(zip('零一二三四五六七八九两', (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 2)))
    total = current = 0
    for char in value:
        if char in digits:
            current = digits[char]
        elif char in '十百':
            total += (current or 1) * (10 if char == '十' else 100)
            current = 0
        else:
            raise ValueError()
    return total + current


def _suggest(evidence, signature_dates):
    if _UNSURE.search(evidence):
        return None, '表述含条件或待核期限，请补充确认日期。'
    relative = list(_RELATIVE.finditer(evidence))
    if relative:
        if len(relative) != 1:
            return None, '存在多个相对期限，请逐项确认日期。'
        match = relative[0]
        anchor_text = match['anchor'] + '日'
        anchors = _dates(anchor_text)
        if len(_dates(evidence)) != len(anchors):
            return None, '同段另有日期，无法唯一关联本事项，请人工确认。'
        if not anchors and re.search(r'合同签[订署]', anchor_text) and len(signature_dates) == 1:
            anchors = [(signature_dates[0], None)]
        if len(anchors) != 1:
            return None, '相对期限缺少唯一明确的起算日期。'
        base = anchors[0][0]
        try:
            n = _integer(match['n'])
            if n <= 0:
                raise ValueError()
            if match['unit'] in {'天', '日'}:
                end = base + timedelta(days=n)
            else:
                months = n * (12 if match['unit'] == '年' else 1)
                year, month = divmod(base.year * 12 + base.month - 1 + months, 12)
                end = date(year, month + 1, min(base.day, calendar.monthrange(year, month + 1)[1]))
            return end.isoformat(), '明确起点加日历期限；月末取目标月末，仅为待人工确认的日期建议。'
        except (ValueError, OverflowError):
            return None, '相对期限无法计算，请人工填写日期。'
    # Unsupported relative grammar must not be misread as an absolute deadline.
    if re.search(r'后\s*' + _NUMBER + r'\s*(?:日|天|月|年)|日\s*(?:后|起)|签[订署]', evidence):
        return None, '起点或期限关系需人工确认。'
    dates = _dates(evidence)
    if len(dates) == 1:
        return dates[0][0].isoformat(), '证据中唯一完整日历日期；保存前请核对它是否对应本事项。'
    calendar_date = r'\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日'
    if len(dates) == 2 and re.search(calendar_date + r'\s*(?:起)?\s*(?:至|到|—|～)\s*' + calendar_date, evidence):
        if dates[0][0] <= dates[1][0]:
            return dates[1][0].isoformat(), '明确日期区间的终点；保存前请人工确认。'
    return None, '日期缺失、不完整或不唯一；不使用当前年份或当前日期补齐。'


def extract_obligation_candidates(text: str) -> dict:
    if not isinstance(text, str):
        raise TypeError('合同正文必须为字符串。')
    signature = re.compile(r'合同签[订署](?:日期|日|时间)?\s*[:：为]?\s*(' + _FULL + ')')
    signature_dates = sorted({value for match in signature.finditer(text) for value, _ in _dates(match.group())})
    items = []
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()
    from src.agents.clause_extractor import clause_extractor
    clauses = clause_extractor({'mode': 'rule_based', 'text': text})['clauses']
    spans = [(clause['start_offset'], span) for clause in clauses
             for span in re.finditer(r'[^。！？!?；;]+[。！？!?；;]?', clause['text'])]
    for base, span in spans:
        raw = span.group()
        left = base + span.start() + len(raw) - len(raw.lstrip())
        evidence = raw.strip()
        if not evidence:
            continue
        seen_types = set()
        for trigger in _WORD.finditer(evidence):
            kind = TRIGGERS[trigger.group()]
            if kind in seen_types:
                continue
            seen_types.add(kind)
            due, reason = _suggest(evidence, signature_dates)
            offset = left + trigger.start()
            identity = f'{digest}:{left}:{left + len(evidence)}:{kind}'
            items.append({'id': hashlib.sha256(identity.encode()).hexdigest()[:32],
                'obligation_type': kind, 'trigger_word': trigger.group(), 'evidence': evidence,
                'evidence_start': left, 'evidence_end': left + len(evidence),
                'suggested_due_date': due, 'needs_date': due is None,
                'basis': f'触发词「{trigger.group()}」位于原文 [{offset}, {offset + len(trigger.group())})；{reason}'})
    return {'version': 1, 'items': items, 'count': len(items)}


def review_obligation_candidates(rule_result: dict) -> dict:
    candidates = extract_obligation_candidates(rule_result.get('text') or '')
    if input_uses_ocr(rule_result):
        candidates.update(requires_image_review=True, message=OCR_CONFIRMATION_MESSAGE)
        for item in candidates['items']:
            original_basis = item.get('basis') or ''
            item.update(suggested_due_date=None, needs_date=True,
                        basis=(f"原推导：{original_basis}；"
                               f"OCR 识别文本 [{item['evidence_start']}, {item['evidence_end']})，需对照原 PDF 核对。"))
    return candidates
