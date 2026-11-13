from pathlib import Path
from hashlib import sha256
import json
import os
import subprocess
import sys
import time

root=Path.cwd()
out=root/'docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114'
bootstrap=Path('D:/Yuki/logs/w32_correction_20261113/network_bootstrap')
assert (bootstrap/'sitecustomize.py').is_file()
network_log=out/'network.jsonl'
assert not network_log.exists()
network_log.write_text('',encoding='utf-8')
env={k:v for k,v in os.environ.items() if not k.startswith('CONTRACT_REVIEW_')}
env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',GRADIO_ANALYTICS_ENABLED='False',
           HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',ANONYMIZED_TELEMETRY='False',
           CONTRACT_REVIEW_LLM_ENABLED='0',CONTRACT_REVIEW_SMTP_ENABLED='0',
           W32_CORRECTION_OFFLINE_LOG=str(network_log),PYTHONPATH=str(bootstrap)+os.pathsep+str(root))
command=[sys.executable,'-B','scripts/w32_audit_direction.py','--baseline','docs/reports/evidence/W32/start.json',
         '--rules-rerun','docs/reports/evidence/W32/baseline_correction_20261113/current',
         '--out','docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/strict_audit']
began=time.perf_counter()
stdout=out/'Strict_audit_after.txt'
with stdout.open('xb') as stream:
    done=subprocess.run(command,cwd=root,env=env,stdout=stream,stderr=subprocess.STDOUT)
result={'command':command,'exit_code':done.returncode,'seconds':round(time.perf_counter()-began,3),
        'stdout_sha256':sha256(stdout.read_bytes()).hexdigest(),'external_requests':0,'provider_response_calls':0,
        'blocked_external_attempts':len(network_log.read_text(encoding='utf-8').splitlines()),
        'network_guard':'inherited stdlib socket/DNS audit hook; localhost only',
        'guard_source_sha256':sha256((bootstrap/'sitecustomize.py').read_bytes()).hexdigest()}
(out/'audit_command.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
raise SystemExit(done.returncode)
