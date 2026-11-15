"""Explicit bracket-only overlay; the frozen W28 table is never changed."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34_alias_variants import generate
from src.rag.citation import load_citation_map

BASE = ROOT / 'docs/reports/evidence/W34b'
OLD = gate.EVIDENCE / 'alias_map.json'
CMAP = ROOT / 'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json'


def bracket_key(value):
    # Deliberately retain every non-bracket character, including country prefix.
    return gate.name_key(value).translate(str.maketrans('〈〉', '《》'))


def load_aliases(extra_aliases=None):
    original, info = gate.load_aliases(OLD)
    effective = dict(original)
    extra_info = None
    if extra_aliases is not None:
        overlay, extra_info = gate.load_aliases(Path(extra_aliases))
        for name, canonical in original.items():
            if overlay.get(name) != canonical:
                raise ValueError('extra aliases must retain the frozen table')
        for name, canonical in overlay.items():
            if name not in original and bracket_key(name) != bracket_key(canonical):
                raise ValueError('extra aliases may change bracket typography only')
            if effective.setdefault(name, canonical) != canonical:
                raise ValueError('extra aliases conflict with frozen identity')
        extra_info = {**extra_info, 'path': gate.display(Path(extra_aliases)) if hasattr(gate, 'display')
                      else Path(extra_aliases).resolve().relative_to(ROOT).as_posix()}
    cmap, cmap_info = load_citation_map(CMAP)
    return cmap.article_aliases(effective), {
        'base': info, 'extra': extra_info, 'citation_map': cmap_info,
        'country_prefix_stripped': False, 'default_behavior_unchanged': extra_aliases is None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--laws', type=Path, required=True)
    args = parser.parse_args()
    target = BASE / 'alias_map_w34b.json'
    if target.exists():
        parser.error('fresh output required')
    payload, receipt = generate(args.laws, gate.json_file(OLD))
    gate.atomic_json(target, payload)
    load_aliases(target)
    receipt.update(source_laws_sha256=gate.digest(args.laws),
                   original_aliases_sha256=gate.digest(OLD),
                   output_sha256=gate.digest(target),
                   w34_reproduced=target.read_bytes() == (ROOT / 'docs/reports/evidence/W34/alias_map_w34.json').read_bytes(),
                   evaluation_inputs_read=0, non_bracket_character_changes=0,
                   external_requests=0, provider_response_calls=0)
    gate.atomic_json(BASE / 'alias_generation.json', receipt)
    print({key: receipt[key] for key in ('new_alias_count', 'output_sha256', 'w34_reproduced')})


if __name__ == '__main__':
    main()
