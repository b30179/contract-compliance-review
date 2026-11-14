"""Deterministic corpus-title bracket variants; no evaluation input is read."""
from argparse import ArgumentParser
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = ROOT / 'docs/reports/evidence/W34'
OLD = gate.EVIDENCE / 'alias_map.json'
TO_SINGLE = str.maketrans('《》', '〈〉')
TO_DOUBLE = str.maketrans('〈〉', '《》')

def generate(laws, original):
    """Keep all old fields/entities/variants; add only mechanical variants."""
    payload = deepcopy(original)
    known, _ = gate.load_aliases(OLD)
    titles = sorted({ref['law_title'] for _, row in gate.jsonl(laws) for ref in row.get('law_ref', [])})
    generated, untouched = [], 0
    for title in titles:
        variants = sorted({title.translate(TO_SINGLE), title.translate(TO_DOUBLE)} - {title})
        if not variants:
            untouched += 1
            continue
        canonical = known.get(gate.name_key(title), title)
        # A title already present in a differently bracketed form is the same
        # entity only if the existing explicit alias map says so, or replacing
        # bracket characters alone makes the strings identical.
        for entity in sorted(payload['entities']):
            if entity.translate(TO_DOUBLE) == title.translate(TO_DOUBLE):
                canonical = entity
                break
        family = payload['entities'].setdefault(canonical, [])
        for variant in sorted({title, *variants}):
            key = gate.name_key(variant)
            target = known.get(key)
            if target is not None and target != canonical:
                raise ValueError('mechanical bracket variant conflicts with a frozen alias: ' + variant)
            if variant != canonical and variant not in family:
                if variant.translate(TO_DOUBLE) != title.translate(TO_DOUBLE):
                    raise ValueError('variant changed a non-bracket character')
                family.append(variant)
                generated.append({'title': title, 'variant': variant, 'canonical': canonical})
            known[key] = canonical
    payload['entities'] = {name: sorted(set(values)) for name, values in sorted(payload['entities'].items())}
    for entity, variants in original['entities'].items():
        if not set(variants) <= set(payload['entities'][entity]):
            raise ValueError('original alias was removed')
    return payload, {'corpus_titles': len(titles), 'titles_without_bracket_variants': untouched,
                     'new_alias_count': len(generated), 'generated': generated,
                     'rule': 'For every corpus title replace only 《》 with 〈〉 and the reverse; sort titles and variants.'}

def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('--laws', type=Path, required=True)
    p.add_argument('--out', type=Path, default=BASE / 'alias_map_w34.json')
    p.add_argument('--receipt', type=Path, default=BASE / 'alias_generation.json')
    a = p.parse_args()
    for target in (a.out, a.receipt):
        if not target.resolve().is_relative_to(BASE) or target.exists():
            p.error('fresh W34 evidence outputs required')
    payload, receipt = generate(a.laws, gate.json_file(OLD))
    gate.atomic_json(a.out, payload)
    gate.load_aliases(a.out)  # Conflicting normalized keys are a hard error.
    receipt.update(source_laws={'path': a.laws.as_posix(), 'sha256': gate.digest(a.laws)},
                   original_aliases={'path': OLD.relative_to(ROOT).as_posix(), 'sha256': gate.digest(OLD)},
                   output={'path': a.out.relative_to(ROOT).as_posix(), 'sha256': gate.digest(a.out)},
                   generator_sha256=gate.digest(Path(__file__)),
                   original_fields_retained=True, non_bracket_character_changes=0,
                   evaluation_inputs_read=0, external_requests=0)
    gate.atomic_json(a.receipt, receipt)
    print(json.dumps({k: receipt[k] for k in ('corpus_titles', 'new_alias_count', 'output')}, ensure_ascii=False))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
