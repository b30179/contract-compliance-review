"""Literal query law/article identity, without labels, legal inference or recall changes."""
from __future__ import annotations
import re
import unicodedata
from src.rag.citation import ARTICLE, BOOK, family_key

ARTICLE_PRIORITY_PARAMETERS = {
    'version':'literal-law-article-tier-v1',
    'order':'exact original text > literal law/article > existing law tier > existing score > record_id',
    'sources':'eligible corpus titles and query literals only',
    'numbers':'NFKC and Chinese/Arabic integer identity, including article suffix',
    'multiple_references':'retain existing score order within the literal reference tier',
    'unknown_or_ambiguous':'no inferred reference',
    'meaning':'query citation priority only; never proof that the article applies',
}

_DIGITS=dict(zip('零〇一二两三四五六七八九',(0,0,1,2,2,3,4,5,6,7,8,9)))
_UNITS={'十':10,'百':100,'千':1000,'万':10000}
_ENUMERATION=re.compile(r'[、,，及和与]+')

def _integer(number):
    if number.isdecimal():return int(number)
    if all(c in _DIGITS for c in number):return int(''.join(str(_DIGITS[c]) for c in number))
    total=section=current=0;last_unit=10000;seen_wan=False
    for char in number:
        if char in _DIGITS:current=_DIGITS[char]
        elif char in _UNITS:
            unit=_UNITS[char]
            if unit==10000:
                if seen_wan:return None
                total+=(section+current)*unit;section=current=0;last_unit=10000;seen_wan=True
            else:
                if unit>=last_unit:return None
                section+=(current or 1)*unit;current=0;last_unit=unit
        else:return None
    return total+section+current

def article_key(value):
    normalized=re.sub(r'\s','',unicodedata.normalize('NFKC',value))
    match=ARTICLE.fullmatch(normalized)
    if match is None:return None
    primary=_integer(match[1]);suffix=_integer(match[2]) if match[2] else 0
    return (primary,suffix) if primary is not None and suffix is not None else None

def literal_article_references(query,law_names):
    """Associate only adjacent article enumerations with unambiguous observed names."""
    text=re.sub(r'\s','',unicodedata.normalize('NFKC',query))
    books=list(re.finditer(BOOK,text));spans=[match.span() for match in books]
    found={}
    def take(surface,end):
        families=law_names.names.get(family_key(surface),set())
        if len(families)!=1:return
        family=next(iter(families))
        if text[end:end+1] in {'的','之'}:end+=1
        while True:
            number=ARTICLE.match(text,end)
            if number is None:return
            key=article_key(number[0])
            if key is not None:found[(family,key)]={'family':family,'article_key':list(key),'surface_article':number[0]}
            separator=_ENUMERATION.match(text,number.end())
            if separator is None:return
            end=separator.end()
    for match in books:take(match['title'],match.end())
    if law_names.adjacent:
        for match in law_names.adjacent.finditer(text):
            if not any(start<=match.start()<end for start,end in spans):take(match[0],match.end())
    return [found[key] for key in sorted(found)]
