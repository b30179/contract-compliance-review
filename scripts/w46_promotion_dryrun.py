"""Run the existing W30 promotion planner against physical copies."""

from __future__ import annotations

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.w42_protection import digest, tree
from scripts.w46_demo_rehearsal import prepare_project, save_new

EVIDENCE = Path("docs/reports/evidence")
ENTRY = Path("scripts/w30_candidate_promotion.py")
ADMISSION = EVIDENCE / "W30/threshold_20261112/checks.json"
OLD_PROMOTION = EVIDENCE / "W30/promotion_20261112"
LAWS = Path("data/processed/laws.jsonl")
INDEX = Path("data/indexes/laws-chroma")
CODE_FILES = (
    "src/rag/index.py", "src/rag/citation.py", "src/data_loader/preprocess.py", "scripts/w28_retrieval_gate.py",
)


def read_json(path):
    return json.loads(path.read_bytes())


def snapshot(repo):
    return {
        "formal_laws_sha256": digest(repo/LAWS),
        "formal_indexes": tree(repo/INDEX),
        "archived_promotion": tree(repo/OLD_PROMOTION),
    }


def scope_receipts(project):
    source = (ROOT/read_json(ROOT/ADMISSION)["retrieval_source"]["path"]).resolve()
    if not source.is_relative_to(ROOT/EVIDENCE/"W30"):
        raise ValueError("Existing W30 receipt points outside its evidence directory.")
    source_name = source.relative_to(ROOT)
    for name in (ADMISSION, source_name):
        shutil.copy2(ROOT/name,project/name)
    expected = read_json(source)["code_sha256"]
    current = {name:sha256((project/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for name in CODE_FILES}
    return source_name.as_posix(), [
        {"path":name, "required_sha256":expected.get(name), "clone_sha256":value}
        for name,value in current.items() if value!=expected.get(name)
    ]


def runbook(result):
    return "\n".join([
        "# W46 正式库切换演练 Runbook", "",
        f"本机隔离 dry-run 状态为 {result['status']}。正式库写入 {result['formal_writes']}，激活 {result['activated']}。",
        f"实测总耗时 {result['total_seconds']:.3f} 秒。计划入口耗时见 JSON。正式切换和回滚预计耗时要在独立演练实测。",
        "", "## 前置条件", "",
        "1. Owner 确认候选库版本、当前正式版本、法条数据与索引 SHA、适用审查日期和准入收据。",
        "2. 使用当前检索代码生成指纹匹配的准入收据。先验证门禁和同分母评测，再决定是否批准切换。",
        "3. 明确正式库写入授权、业务停机窗口、操作人和备份验证负责人。确认这三项后才安排正式操作。",
        "4. 准备可执行的现有激活与回滚入口。在当前仓库只定位到 W30 计划入口。",
        "", "## 步骤与校验点", "",
        "1. 记录正式 laws、索引树、映射和生效入口的逻辑身份及字节摘要。把备份存入独立位置并验证可读。",
        "2. 先在物理副本运行现有 W30 计划程序。校验输入收据、候选指纹、代码身份、输出状态和摘要。",
        "3. 核对本次记录的阻塞条件。存在任何未通过的准入项、指纹变化或入口缺失时停止。",
        "4. 在另一次获授权的窗口使用已验收的激活入口。停止写入期间检查待切快照、依赖和恢复路径。",
        "5. 生效后从产品就绪页核对快照指纹、候选检索、真实上传与报告。保留输出原件和实际耗时。",
        "", "## 回滚与验证", "",
        "1. 触发条件包括入口指纹不符、服务未就绪、真实审查失败、准入复跑失败或发现未批准写入。",
        "2. 先暂停本次服务写入，然后调用已经独立验收的回滚入口恢复旧入口与备份。现有计划 CLI 无此入口。",
        "3. 恢复后逐项核对原 laws SHA、索引树、引用映射、生效日期与健康状态，再做同一份真实合同审查。",
        "4. 保留候选和失败证据，异常仍在时不恢复写入。向 owner 汇报真实停机和验证耗时。",
        "", "## 风险与失败处置", "",
        "- 旧收据绑定旧检索实现时保留失败原件，由 owner 决定何时提交新准入收据。",
        "- 物理索引路径不相容时先在新副本校验 manifest 和快照身份，再继续。",
        "- 备份或回滚未经验证时，不安排正式写入。",
        "- 独占副本与历史 W30 证据目录分别核对前后字节。当前结果以 [dry-run 收据](promotion_dryrun.json) 为准。",
        "",
    ])


def rehearsal():
    began = time.perf_counter()
    original_before = snapshot(ROOT)
    scratch = Path(tempfile.mkdtemp(prefix="w46-promotion-")).resolve()
    if scratch.is_relative_to(ROOT):
        raise ValueError("The promotion dry run requires a directory outside the repository.")
    job, clone_before, clone_after, preview, error = None, None, None, None, None
    code_differences, source = [], None
    stdout_log, writes = None, None
    if (ROOT/ENTRY).is_file():
        try:
            project = prepare_project(scratch)
            for path in sorted((project/INDEX).rglob("manifest.json")):
                value = read_json(path)
                if "index_directory" in value:
                    value["index_directory"] = str(path.parent)
                    if value.get("fingerprint_version")=="eligible-records-v2":
                        value["laws_path"] = str(project/LAWS)
                    path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
            source, code_differences = scope_receipts(project)
            clone_before = snapshot(project)
            spec = importlib.util.spec_from_file_location("w42_runner",ROOT/EVIDENCE/"W42/runner.py")
            runner = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(runner)
            log = scratch/"plan-supervisor"
            log.mkdir()
            output = project/".runtime/w30/w46-dry-run-plan.json"
            runner.job(log,[ENTRY.as_posix(),"--receipt",str(project/ADMISSION),"--out",str(output)],project)
            job = read_json(log/"command.json")
            stdout_log = log/"stdout.log"
            if (log/"writes.jsonl").exists():
                writes = len((log/"writes.jsonl").read_bytes().splitlines())
            else:
                writes = 0
            clone_after = snapshot(project)
            if output.is_file():
                preview = read_json(output)
            if job["exit_code"]:
                error = next((line.strip() for line in reversed(stdout_log.read_text("utf-8",errors="replace").splitlines())
                              if re.match(r"(?:ValueError|RuntimeError|FileNotFoundError|PermissionError):",line.strip())),
                             f"existing runner exit {job['exit_code']}")
        except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError) as exc:
            error = f"{type(exc).__name__}: {exc}"
    else:
        error = "入口不存在或不可定位"

    original_after = snapshot(ROOT)
    original_equal = original_before==original_after
    unchanged_promotion = original_before["archived_promotion"]==original_after["archived_promotion"]
    clone_equal = clone_before is not None and clone_before==clone_after
    plan_verified = bool(job and not job["exit_code"] and preview and preview.get("activated") is False
                     and preview.get("formal_writes")==0)
    return {
        "mode":"dry_run", "entry":ENTRY.as_posix() if (ROOT/ENTRY).is_file() else None,
        "entry_scope":"W30 plan-only CLI. No existing activation or rollback command was located.",
        "status":"plan_verified_rollback_unavailable" if plan_verified else "blocked",
        "plan_generated":plan_verified, "plan_error":error, "source_receipt":source,"code_identity_differences":code_differences,
        "formal_writes":0 if original_equal and writes in (0,None) else None,
        "activated":False, "activation_attempts":0,
        "historical_promotion_unchanged":unchanged_promotion, "formal_snapshot_unchanged":original_equal,
        "clone_formal_snapshot_unchanged":clone_equal,
        "original_before":original_before, "original_after":original_after,
        "clone_before":clone_before, "clone_after":clone_after,
        "rollback_verified":False, "rollback_seconds":None,
        "rollback_reason":"现有计划入口没有激活或回滚事务，无法演练已有回滚路径。",
        "network_attempts_blocked":job.get("blocked_external_attempts") if job else None,
        "protected_writes_blocked":writes,
        "plan_run":{k:v for k,v in job.items() if k not in ("sources_before", "sources_after")} if job else None,
        "plan_stdout_path":str(stdout_log) if stdout_log else None,
        "plan_stdout_sha256":digest(stdout_log) if stdout_log else None,
        "total_seconds":round(time.perf_counter()-began,3),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", required=True)
    parser.add_argument("--out-dir", type=Path, default=ROOT/EVIDENCE/"W46")
    args = parser.parse_args(argv)
    out = args.out_dir.resolve()
    if not out.is_relative_to(ROOT/EVIDENCE/"W46"):
        parser.error("Select a W46 evidence output directory.")
    if any((out/name).exists() for name in ("promotion_dryrun.json","promotion_runbook.md")):
        parser.error("Select a new output directory for a later rehearsal.")
    result = rehearsal()
    out.mkdir(parents=True,exist_ok=True)
    save_new(out/"promotion_dryrun.json", result)
    with (out/"promotion_runbook.md").open("x",encoding="utf-8",newline="\n") as stream:
        stream.write(runbook(result))
    print(json.dumps({key:result[key] for key in ("status","formal_writes","activated","rollback_verified","total_seconds","plan_error")},
                     ensure_ascii=False))
    return 1 if result["status"]=="blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
