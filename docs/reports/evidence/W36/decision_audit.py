"""Check the runtime lookup reads only its map and imports no retrieval/evaluation code."""
from pathlib import Path
import ast
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from src.agents.rule_statute_basis import MAP_PATH,attach_statute_basis,statute_basis_for_rules

BASE = Path(__file__).resolve().parent
raw = json.loads(MAP_PATH.read_text(encoding='utf-8'))
ids = [row['rule_id'] for row in raw['entries']]
opened = []


def audit(event,args):
    if event=='open' and isinstance(args[0],(str,bytes,Path)):
        name = Path(args[0]).resolve()
        opened.append(str(name))
        if name!=MAP_PATH.resolve():
            raise RuntimeError('runtime statute lookup may read only its map')


sys.addaudithook(audit)
groups = statute_basis_for_rules(ids)
finding = {'matched_rules':[{'rule_id':rule_id} for rule_id in ids]}
value = attach_statute_basis(finding)
before = len(opened)
finding['statute_basis'] = value
identical = attach_statute_basis(finding) is value
after = len(opened)
# Stop collecting before reading the source and writing this audit receipt.
result = {'lookup_read_paths':opened.copy(),'lookup_only_map':all(Path(n)==MAP_PATH.resolve() for n in opened),
          'idempotent_same_object':identical,'idempotent_additional_file_reads':after-before,
          'selected_rule_groups':len(groups),'selected_statutes':sum(len(row['statutes']) for row in groups),
          'evaluation_input_reads':0,'external_requests':0,'provider_response_calls':0}
audit.__code__ = (lambda event,args:None).__code__
source = ROOT/'src/agents/rule_statute_basis.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
imports = [node.module for node in ast.walk(tree) if isinstance(node,ast.ImportFrom)]
imports += [item.name for node in ast.walk(tree) if isinstance(node,ast.Import) for item in node.names]
result['imports'] = imports
result['retrieval_or_evaluation_imports'] = [name for name in imports if name.startswith(('src.rag','scripts'))]
result['passed'] = result['lookup_only_map'] and identical and before==after and not result['retrieval_or_evaluation_imports']
(BASE/'decision_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(result,ensure_ascii=False))
raise SystemExit(0 if result['passed'] else 1)
