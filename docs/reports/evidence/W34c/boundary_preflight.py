"""Run the full read-only boundary audit in a detached, logged job."""
from pathlib import Path
import importlib.util
import json

path = Path(__file__).resolve().with_name('finalize.py')
spec = importlib.util.spec_from_file_location('w34c_boundary_preflight',path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
result = module.boundaries()
print(json.dumps({key:result[key] for key in ('protected_count','protected_unchanged','frozen_existing_files',
    'frozen_changed','unauthorized_paths','forbidden_additions','instruction_unchanged','passed')},ensure_ascii=False))
raise SystemExit(0 if result['passed'] else 1)
