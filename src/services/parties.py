"""Extract only explicit party definitions from contract text."""
from __future__ import annotations

import re


_TERMS = re.compile(r'您|你|我们|本公司|我司|甲方|乙方|投保人|被保险人|保险人|承保人|保险金受益人|受益人')
_TERM = rf'(?:[“"「『](?:{_TERMS.pattern})[”"」』]|(?:{_TERMS.pattern}))'
_DEFINITION = re.compile(
    rf'(?P<term>{_TERM}(?:[ \t]*[、和及与][ \t]*{_TERM}){{0,12}})'
    r'[ \t]*(?:等[ \t]*)?(?:均[ \t]*)?(?:是|系|特)?指(?![定派示导向挥令明认出责使])'
    r'(?P<def>[^。；;，,！？!?\r\n]{1,40})'
)
_ROLES = re.compile(r'被保险人|投保人|保险人|承保人|保险金受益人|受益人|甲方|乙方|消费者|经营者|双方')


def _role(definition: str) -> str | None:
    if re.search(r'保险|人寿|财险|人保|养老', definition) and re.search(r'公司|股份|有限', definition):
        return '保险公司'
    roles = {
        '保险金受益人' if role == '受益人' else role
        for role in _ROLES.findall(definition)
    }
    return next(iter(roles)) if len(roles) == 1 else None


def _extract(text: str) -> dict[str, str]:
    by_term: dict[str, set[str]] = {}
    for match in _DEFINITION.finditer(text):
        role = _role(match['def'])
        if role is not None:
            for term in _TERMS.findall(match['term']):
                by_term.setdefault(term, set()).add(role)
    return {term: next(iter(roles)) for term, roles in by_term.items() if len(roles) == 1}


def extract_parties(document: str) -> dict[str, str]:
    """Prefer the first 2,000 characters; scan the whole text if none map."""
    parties = _extract(document[:2000])
    if not parties and len(document) > 2000:
        return _extract(document)
    return parties
