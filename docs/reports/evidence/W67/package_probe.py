"""验证打包规则是否包含冷启动需要的代码和样式。"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path.cwd().resolve()
out = root / "docs/reports/evidence/W67"
parent = Path("D:/Yuki/tmp").resolve()
scratch = Path(tempfile.mkdtemp(prefix="codex-w67-package-", dir=parent)).resolve()
required = ["src/ui/layout.py","src/ui/account.css","docs/design/components/styles.css","docs/design/components/fonts/InterVariable.woff2",
            "scripts/bootstrap.py","scripts/load_env.py","scripts/prepare_database.py","scripts/launch_project.py",
            "env.example","一键启动.cmd","start.bat","docs/runtime.md"]
try:
    spec = importlib.util.spec_from_file_location("package_audit", root/"scripts/package_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stage = scratch/"source"
    stage.mkdir()
    shutil.copytree(root/"src",stage/"src",ignore=shutil.ignore_patterns("__pycache__"))
    for rel in required+["README.md","requirements.txt"]:
        source=root/rel
        if source.is_file() and not (stage/rel).exists():
            (stage/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,stage/rel)
    module.ROOT=stage
    results={}
    clean_env={k:v for k,v in os.environ.items() if not k.upper().startswith(("CONTRACT_REVIEW_","PYTHONPATH"))}
    clean_env.update(PYTHONUTF8="1",GRADIO_ANALYTICS_ENABLED="False")
    for target in ("school","defense","github"):
        members={path for path,num_bytes in module.collect(target)[0]}
        artifact=scratch/target
        artifact.mkdir()
        for rel in members:
            original=stage/rel
            (artifact/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(original,artifact/rel)
        command=[sys.executable,"-B","-c","from src.ui.layout import SHELL_CSS; print(bool(SHELL_CSS))"]
        run=subprocess.run(command,cwd=artifact,env=clean_env,text=True,encoding="utf-8",capture_output=True,timeout=120)
        results[target]={"files_checked":{p:p in members for p in required if (root/p).is_file()},
                         "layout_import_exit_code":run.returncode,
                         "layout_import_tail":run.stderr.splitlines()[-1] if run.stderr.strip() else run.stdout.strip()}
    with (out/"package.json").open("x",encoding="utf-8") as f:
        json.dump({"scope":"打包器实际收集规则，投影至启动依赖；未生成交付包", "targets":results},f,indent=2,ensure_ascii=False)
    print(json.dumps(results,ensure_ascii=False))
finally:
    assert scratch.resolve().parent==parent and scratch.name.startswith("codex-w67-package-")
    shutil.rmtree(scratch)
