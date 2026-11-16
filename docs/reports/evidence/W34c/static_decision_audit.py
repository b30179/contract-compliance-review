"""Audit answer-list references in decision sources, excluding evaluators."""
from pathlib import Path
import ast
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent


def main():
    names = ('src/rag/domain_tier.py', 'src/rag/ranking.py',
             'scripts/w34b_aliases.py', 'scripts/w34_alias_variants.py', 'scripts/w34c_audit.py')
    forbidden = ('gold.json', 'freeze.json', 'pairs.jsonl', 'law_reference')
    references = []
    identities = {}
    for name in names:
        source = ROOT / name
        identities[name] = gate.digest(source)
        tree = ast.parse(source.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value == 'expected' or any(word in node.value.lower() for word in forbidden):
                    references.append({'path': name, 'line': node.lineno, 'kind': 'answer list or expected-label literal'})
    result = {'decision_sources': identities, 'evaluation_expected_list_reference_count': len(references),
              'references': references,
              'scope': 'decision source literals plus separate runtime data-open audit; evaluators necessarily read labels for metrics',
              'external_requests': 0, 'provider_response_calls': 0}
    gate.atomic_json(BASE / 'static_decision_audit.json', result)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not references else 1


if __name__ == '__main__':
    raise SystemExit(main())
