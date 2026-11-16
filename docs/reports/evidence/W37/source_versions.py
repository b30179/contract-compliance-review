"""Record final implementation bytes while the final regression is still running."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = Path(__file__).resolve().parent
target = BASE/'implementation_sources.json'
if target.exists():
    raise ValueError('source snapshot already exists')
if (BASE/'after/pytest/command.json').exists():
    raise ValueError('record source versions before the regression completes')
files = {name:sha256((ROOT/name).read_bytes()).hexdigest() for name in (
    'scripts/w37_direction_human_eval.py','tests/test_w37_direction_human_eval.py')}
target.write_text(json.dumps({'files':files,'recorded_at_utc':datetime.now(timezone.utc).isoformat(),
    'scope':'final implementation after launch and before completion of after/pytest; compare again at acceptance',
    'external_requests':0,'provider_response_calls':0},ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(files))
