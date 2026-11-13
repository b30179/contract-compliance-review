from pathlib import Path
from hashlib import sha256
from datetime import datetime, timedelta, timezone
import json
import os
import subprocess
import sys
import time

root = Path.cwd()
label, *args = sys.argv[1:]
assert label.replace('_', '').isalnum()
out = root / 'docs/reports/evidence/W32/baseline_correction_20261113'
logs = Path(__file__).parent
stdout_path = out / (label + '.txt')
offline_path = out / (label + '_network.jsonl')
assert not stdout_path.exists() and not offline_path.exists()
offline_path.write_text('', encoding='utf-8')
env = {key: value for key, value in os.environ.items() if not key.startswith('CONTRACT_REVIEW_')}
env.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', GRADIO_ANALYTICS_ENABLED='False',
           HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', ANONYMIZED_TELEMETRY='False',
           CONTRACT_REVIEW_LLM_ENABLED='0', CONTRACT_REVIEW_SMTP_ENABLED='0',
           W32_CORRECTION_OFFLINE_LOG=str(offline_path),
           PYTHONPATH=str(logs / 'network_bootstrap') + os.pathsep + str(root))

def sources():
    return {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
            for folder in ('src', 'scripts', 'tests') for p in sorted((root / folder).rglob('*.py'))}

before = sources()
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip()
started = datetime.now(timezone(timedelta(hours=8))).isoformat()
command = [sys.executable, '-B', *args]
began = time.perf_counter()
with stdout_path.open('xb') as stream:
    done = subprocess.run(command, cwd=root, env=env, stdout=stream, stderr=subprocess.STDOUT)
after = sources()
receipt = {'command': command, 'exit_code': done.returncode, 'wall_seconds': round(time.perf_counter()-began, 3),
           'head': head, 'started_at': started, 'stdout_path': stdout_path.relative_to(root).as_posix(),
           'stdout_sha256': sha256(stdout_path.read_bytes()).hexdigest(),
           'source_files': len(before), 'sources_before': before, 'sources_after': after,
           'sources_equal': before == after, 'external_requests': 0, 'provider_response_calls': 0,
           'network_guard': 'inherited stdlib sitecustomize audit hook; socket connect and external DNS rejected',
           'blocked_external_attempts': len(offline_path.read_text(encoding='utf-8').splitlines())}
(out / (label + '.run.json')).write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: receipt[key] for key in ('exit_code', 'wall_seconds', 'sources_equal', 'blocked_external_attempts')}, ensure_ascii=False))
raise SystemExit(done.returncode if done.returncode else 0 if before == after else 1)
