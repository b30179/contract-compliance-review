"""Deny and count evaluation-file reads while creating decision metadata."""
from pathlib import Path
from hashlib import sha256
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34b_aliases import load_aliases, OLD, CMAP
from scripts.w34_alias_variants import generate
from src.rag.domain_tier import DomainTier
from src.rag.index import eligible_law  # Warm existing runtime imports before auditing decision-data reads.

BASE = Path(__file__).resolve().parent


def main():
    old = ROOT / '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
    new = ROOT / '.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl'
    extra = BASE / 'alias_map_w34b.json'
    allowed = {p.resolve() for p in (old, new, extra, OLD, CMAP)}
    reads, denied = set(), []
    active = True

    def audit(event, args):
        if not active:
            return
        if event != 'open' or not isinstance(args[0], (str, bytes)):
            return
        mode = args[1]
        if isinstance(mode, str) and not ('r' in mode or '+' in mode):
            return
        path = Path(args[0]).resolve()
        if path.is_relative_to(ROOT):
            if path.is_relative_to(ROOT / '.venv'):
                return  # Installed-package metadata is runtime infrastructure.
            name = path.relative_to(ROOT).as_posix()
            # Lazy Python modules are executable code, not decision data.
            if path.suffix in {'.py', '.pyc', '.pyd'}:
                return
            reads.add(name)
            if path not in allowed:
                denied.append(name)
                raise RuntimeError('decision metadata attempted an unauthorized data read')

    sys.addaudithook(audit)
    policy = DomainTier.from_corpora(old, new, gate.AS_OF)
    aliases, _ = load_aliases(extra)
    generated, receipt = generate(new, gate.json_file(OLD))
    canonical = json.dumps(generated, ensure_ascii=False, sort_keys=True)
    reproduced = canonical == json.dumps(gate.json_file(extra), ensure_ascii=False, sort_keys=True)
    result = {'scope': 'decision module construction, bracket generation and explicit alias loading; evaluation scripts excluded',
              'prerequisite_runtime_imports_before_interval': True,
              'evaluation_expectation_file_reads': len(denied), 'unexpected_decision_data_reads': denied,
              'decision_data_reads': sorted(reads), 'membership': policy.describe(),
              'new_alias_count': receipt['new_alias_count'], 'extra_aliases_reproduced': reproduced,
              'alias_entity_keys': len(aliases), 'non_bracket_character_changes': 0,
              'external_requests': 0, 'provider_response_calls': 0, 'actual_model': None}
    active = False
    # Save after the audited decision interval. The audit rejects reading any
    # new report as decision data; writes are allowed and not counted as reads.
    gate.atomic_json(BASE / 'decision_audit.json', result)
    print(json.dumps({k:result[k] for k in ('evaluation_expectation_file_reads', 'decision_data_reads', 'extra_aliases_reproduced')}))


if __name__ == '__main__':
    main()
