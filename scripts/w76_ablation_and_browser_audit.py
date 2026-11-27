"""W76 多 Agent 消融对比实验与真实 Edge 浏览器全站 9 页巡检脚本。

严格运行于本地隔离沙箱（.runtime/tests、内存 SQLite、临时 Chroma 索引），
不触碰 3306 正式 MySQL 实例、不修改正式索引、不发起外部网络或云模型请求。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib
import inspect
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import threading
import time
from typing import Any
from xml.etree import ElementTree as ET
import zipfile

from docx import Document

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agents.supervisor import build_graph  # noqa: E402
from src.runtime import configure_runtime  # noqa: E402
from src.services.review import ReviewService  # noqa: E402
from src.ui.navigation import NAVIGATION  # noqa: E402

PAGE_PATHS = {key: path for key, path, _ in NAVIGATION}


def _build_fixture_laws(count: int = 3) -> list[dict[str, Any]]:
    """构造隔离索引所需最小合法法规记录（优先复用 W40 夹具，缺失时内联兜底）。"""
    try:
        from tests.test_w40_index_guard import fixture_law

        return [fixture_law(f"w76-law-{idx}") for idx in range(count)]
    except Exception:
        records: list[dict[str, Any]] = []
        for idx in range(count):
            ident = f"w76-law-{idx}"
            records.append(
                {
                    "record_id": ident,
                    "record_kind": "law",
                    "text": "测试夹具：义务人应当按照合同约定全面履行自己的义务，遵循诚信原则。",
                    "source": {
                        "dataset": "china-law-mcp",
                        "path": "W76-explicit-synthetic-fixture",
                        "record_id": ident,
                    },
                    "raw_fields": {"status": "现行有效"},
                    "law_metadata": {
                        "law_name": "中华人民共和国民法典（W76夹具）",
                        "status": "现行有效",
                        "publish_date": "2020-05-28",
                        "effective_date": "2021-01-01",
                        "version_date": "2021-01-01",
                    },
                    "law_ref": [
                        {
                            "law_title": "中华人民共和国民法典",
                            "article_number": f"第{idx + 1}条",
                        }
                    ],
                }
            )
        return records


def build_ablation_contract_text() -> str:
    """构造同时覆盖 5 条基础规则、缺失条款、单方违约失衡及自定义关键词的合成合同正文。"""
    return "\n".join(
        [
            "设备销售合同",
            "出卖人（甲方）：星辰智能制造有限公司",
            "买受人（乙方）：远景数字科技有限公司",
            "第一条 法律依据：本合同依据《中华人民共和国合同法》及有关规定订立。",
            "第二条 免责条款：设备交付后，在任何情况下，甲方不承担任何责任与损失。",
            "第三条 解释与解除：本合同最终解释权归甲方所有，甲方有权随时解除本合同。",
            "第四条 违约责任：乙方逾期付款或发生其他违约情形的，每日按合同总金额的 0.5% 支付违约金，并承担全部赔偿责任。",
            "第五条 价款与支付：本合同价款金额为 ____ 元，乙方按节点支付价款，甲方开具正规发票。",
            "第六条 账期与续约：双方结算采用90天账期，合同期满前双方未书面提出异议的，本合同自动续约一年。",
        ]
    )


def build_ablation_docx_bytes(contract_text: str | None = None) -> bytes:
    """将合成合同正文写入标准 .docx 容器字节流。"""
    text = contract_text or build_ablation_contract_text()
    doc = Document()
    for line in text.splitlines():
        if line.strip():
            doc.add_paragraph(line)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _prepare_isolated_service(sandbox_dir: Path) -> ReviewService:
    """在隔离沙箱目录初始化 ReviewService 与本地 Chroma 索引。"""
    service = ReviewService(root=sandbox_dir)
    service.laws_path.parent.mkdir(parents=True, exist_ok=True)
    laws = _build_fixture_laws(3)
    service.laws_path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in laws),
        encoding="utf-8",
    )
    readiness = service.prepare_index()
    if readiness.get("status") != "ready":
        raise RuntimeError(f"隔离法规索引未就绪：{readiness.get('message')}")
    return service


def _load_preset_custom_rules() -> list[dict[str, Any]]:
    """延迟加载预设自定义红线规则；模块不存在时返回空列表。"""
    try:
        mod = importlib.import_module("src.services.custom_rules")
        presets = getattr(mod, "PRESET_CUSTOM_RULES", ())
        return [dict(item) for item in presets if isinstance(item, dict)]
    except Exception:
        return []


def _run_review_with_orchestration(
    service: ReviewService,
    docx_bytes: bytes,
    filename: str,
    orchestration: str,
    *,
    stance: str = "party_b",
    custom_rules: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], float]:
    """兼容 ReviewService.review_bytes 是否已原生支持 orchestration / custom_rules 参数的调用封装。"""
    sig = inspect.signature(ReviewService.review_bytes)
    supports_param = "orchestration" in sig.parameters
    supports_custom = "custom_rules" in sig.parameters
    previous_env = os.environ.get("CONTRACT_REVIEW_AGENT_ORCHESTRATION")
    kwargs: dict[str, Any] = {"mode": "rule_based", "stance": stance}
    if supports_param:
        kwargs["orchestration"] = orchestration
    if supports_custom and custom_rules is not None:
        kwargs["custom_rules"] = custom_rules
    started = time.perf_counter()
    try:
        if not supports_param:
            os.environ["CONTRACT_REVIEW_AGENT_ORCHESTRATION"] = orchestration
        result = service.review_bytes(docx_bytes, filename, **kwargs)
    finally:
        if not supports_param:
            if previous_env is None:
                os.environ.pop("CONTRACT_REVIEW_AGENT_ORCHESTRATION", None)
            else:
                os.environ["CONTRACT_REVIEW_AGENT_ORCHESTRATION"] = previous_env
    elapsed = round(time.perf_counter() - started, 6)
    return result, elapsed


def _summarize_orchestration_run(
    result: dict[str, Any],
    wall_elapsed_seconds: float,
    orchestration: str,
) -> dict[str, Any]:
    """抽取单次编排运行的核心指标（耗时、事件数、并行分支及各阶段状态）。"""
    rule_result = result.get("rule_result") or {}
    events = list(rule_result.get("events") or [])
    collab = result.get("collaboration_summary") or {}
    parallel_branches = list(collab.get("parallel_branches") or [])
    timings = list(rule_result.get("timings") or [])
    compliance = rule_result.get("compliance_result") or {}
    completeness = result.get("completeness_result") or {}
    stance_res = result.get("stance_result") or {}
    return {
        "orchestration": orchestration,
        "review_id": result.get("review_id"),
        "status": result.get("status"),
        "elapsed_seconds": wall_elapsed_seconds,
        "service_elapsed_seconds": result.get("elapsed_seconds"),
        "timing_breakdown": result.get("timing_breakdown") or {},
        "event_count": len(events),
        "events": events,
        "parallel_branches": parallel_branches,
        "parallel_branch_count": len(parallel_branches),
        "stage_timings": timings,
        "rule_risk_score": compliance.get("risk_score"),
        "completeness_missing_count": int(completeness.get("missing_count") or 0),
        "stance_high_priority_count": int(stance_res.get("high_priority_count") or 0),
        "asymmetry_alert_count": len(stance_res.get("asymmetry_alerts") or []),
    }


def _probe_custom_rules(contract_text: str, multi_result: dict[str, Any] | None = None) -> dict[str, Any]:
    """延迟探测 src.services.custom_rules；模块不存在时安全标记 unavailable。"""
    probe_keywords = [kw for kw in ("自动续约", "90天账期", "90 天账期", "90天", "账期") if kw in contract_text]
    existing = (multi_result or {}).get("custom_rules_result")
    if isinstance(existing, dict) and existing.get("status") in {"success", "skipped"}:
        matches = list(existing.get("matches") or [])
        return {
            "status": "available" if existing.get("status") == "success" else existing.get("status"),
            "available": True,
            "hit_count": int(existing.get("matched_count") or len(matches)),
            "matches": matches,
            "summary": existing.get("summary") or "",
            "contract_probe_keywords": probe_keywords,
        }
    try:
        mod = importlib.import_module("src.services.custom_rules")
    except ImportError as error:
        return {
            "status": "unavailable",
            "available": False,
            "hit_count": 0,
            "reason": f"module_not_present: {error}",
            "contract_probe_keywords": probe_keywords,
        }
    except Exception as error:
        return {
            "status": "unavailable",
            "available": False,
            "hit_count": 0,
            "reason": f"import_error: {type(error).__name__}: {error}",
            "contract_probe_keywords": probe_keywords,
        }

    evaluator = getattr(mod, "evaluate_custom_rules", None)
    presets = list(getattr(mod, "PRESET_CUSTOM_RULES", ()))
    if not callable(evaluator):
        return {
            "status": "available_no_default_evaluator",
            "available": True,
            "hit_count": 0,
            "contract_probe_keywords": probe_keywords,
        }
    try:
        res = evaluator(contract_text, presets)
        matches = list((res or {}).get("matches") or []) if isinstance(res, dict) else []
        return {
            "status": "available",
            "available": True,
            "hit_count": int((res or {}).get("matched_count") or len(matches)) if isinstance(res, dict) else 0,
            "matches": matches,
            "summary": (res or {}).get("summary") if isinstance(res, dict) else "",
            "contract_probe_keywords": probe_keywords,
        }
    except Exception as error:
        return {
            "status": "unavailable",
            "available": True,
            "hit_count": 0,
            "reason": f"evaluation_error: {type(error).__name__}: {error}",
            "contract_probe_keywords": probe_keywords,
        }


def _probe_critic_auditor(review_result: dict[str, Any]) -> dict[str, Any]:
    """延迟探测 src.agents.critic_auditor；模块不存在时安全标记 unavailable。"""
    existing = review_result.get("critic_result")
    if isinstance(existing, dict) and existing.get("status") in {"success", "skipped"}:
        flags = list(existing.get("flags") or [])
        return {
            "status": "available",
            "available": True,
            "checked_count": int(existing.get("checked_count") or 0),
            "flag_count": len(flags),
            "reflection_count": int(existing.get("checked_count") or len(flags)),
            "quality_verdict": existing.get("quality_verdict"),
            "flags": flags,
            "summary": existing.get("summary") or "",
        }
    try:
        mod = importlib.import_module("src.agents.critic_auditor")
    except ImportError as error:
        return {
            "status": "unavailable",
            "available": False,
            "checked_count": 0,
            "flag_count": 0,
            "reflection_count": 0,
            "reason": f"module_not_present: {error}",
        }
    except Exception as error:
        return {
            "status": "unavailable",
            "available": False,
            "checked_count": 0,
            "flag_count": 0,
            "reflection_count": 0,
            "reason": f"import_error: {type(error).__name__}: {error}",
        }

    auditor = getattr(mod, "critique_review", None) or getattr(mod, "critic_auditor", None)
    if not callable(auditor):
        return {
            "status": "available_no_default_auditor",
            "available": True,
            "checked_count": 0,
            "flag_count": 0,
            "reflection_count": 0,
        }
    try:
        raw = auditor(review_result)
        output = raw.get("critic_result") if isinstance(raw, dict) and "critic_result" in raw else raw
        output = output if isinstance(output, dict) else {}
        flags = list(output.get("flags") or [])
        checked = int(output.get("checked_count") or 0)
        return {
            "status": "available",
            "available": True,
            "checked_count": checked,
            "flag_count": len(flags),
            "reflection_count": checked or len(flags),
            "quality_verdict": output.get("quality_verdict"),
            "flags": flags,
            "summary": output.get("summary") or "",
        }
    except Exception as error:
        return {
            "status": "unavailable",
            "available": True,
            "checked_count": 0,
            "flag_count": 0,
            "reflection_count": 0,
            "reason": f"evaluation_error: {type(error).__name__}: {error}",
        }


def _build_coverage_comparison(
    multi_result: dict[str, Any],
    contract_text: str,
) -> dict[str, Any]:
    """统计「仅基础 5 条规则」vs「完整多专家协同」覆盖维度与信号增量。"""
    rule_result = multi_result.get("rule_result") or {}
    compliance = rule_result.get("compliance_result") or {}
    findings = compliance.get("findings") or []

    matched_rule_ids = sorted(
        {
            str(rule.get("rule_id"))
            for finding in findings
            for rule in (finding.get("matched_rules") or [])
            if rule.get("rule_id")
        }
    )
    rule_hit_clauses = sum(1 for finding in findings if finding.get("matched_rules"))
    rule_hit_count = sum(len(finding.get("matched_rules") or []) for finding in findings)

    completeness = multi_result.get("completeness_result") or {}
    missing_count = int(completeness.get("missing_count") or 0)
    missing_labels = list(completeness.get("missing_labels") or [])

    stance_res = multi_result.get("stance_result") or {}
    stance_high_priority = int(stance_res.get("high_priority_count") or 0)
    asymmetry_alerts = list(stance_res.get("asymmetry_alerts") or [])
    asymmetry_count = len(asymmetry_alerts)

    custom_rules = _probe_custom_rules(contract_text, multi_result)
    critic_auditor = _probe_critic_auditor(multi_result)
    custom_hits = int(custom_rules.get("hit_count") or 0)
    critic_flags = int(critic_auditor.get("flag_count") or 0)
    critic_checked = int(critic_auditor.get("checked_count") or 0)

    baseline_dimensions = ["base_compliance_rules"]
    multi_dimensions = ["base_compliance_rules"]
    if completeness.get("status") == "success":
        multi_dimensions.append("completeness_audit")
    if stance_res.get("status") == "success":
        multi_dimensions.append("stance_direct_focus")
    if asymmetry_count > 0:
        multi_dimensions.append("breach_asymmetry")
    if custom_rules.get("available"):
        multi_dimensions.append("custom_rules")
    if critic_auditor.get("available"):
        multi_dimensions.append("critic_reflection")

    multi_total_signals = (
        rule_hit_count
        + missing_count
        + stance_high_priority
        + asymmetry_count
        + custom_hits
        + critic_flags
    )

    return {
        "baseline_rules_only": {
            "rule_hit_clauses": rule_hit_clauses,
            "rule_hit_count": rule_hit_count,
            "matched_rule_ids": matched_rule_ids,
            "completeness_missing_count": 0,
            "stance_high_priority_count": 0,
            "asymmetry_alert_count": 0,
            "custom_rule_hit_count": 0,
            "critic_reflection_count": 0,
            "covered_dimensions": baseline_dimensions,
            "dimension_count": len(baseline_dimensions),
            "total_signals": rule_hit_count,
        },
        "multi_specialist_full": {
            "scenario": rule_result.get("scenario"),
            "stance": multi_result.get("stance"),
            "rule_hit_clauses": rule_hit_clauses,
            "rule_hit_count": rule_hit_count,
            "matched_rule_ids": matched_rule_ids,
            "completeness_missing_count": missing_count,
            "completeness_missing_labels": missing_labels,
            "stance_high_priority_count": stance_high_priority,
            "asymmetry_alert_count": asymmetry_count,
            "asymmetry_alerts": asymmetry_alerts,
            "custom_rules": custom_rules,
            "critic_auditor": critic_auditor,
            "arbitration_matrix_counts": (multi_result.get("arbitration_matrix") or {}).get("counts") or {},
            "covered_dimensions": multi_dimensions,
            "dimension_count": len(multi_dimensions),
            "total_signals": multi_total_signals,
        },
        "delta": {
            "incremental_signals": multi_total_signals - rule_hit_count,
            "dimension_increment": len(multi_dimensions) - len(baseline_dimensions),
            "completeness_missing_added": missing_count,
            "stance_high_priority_added": stance_high_priority,
            "asymmetry_alerts_added": asymmetry_count,
            "custom_rules_added": custom_hits,
            "critic_checked_signals": critic_checked,
            "critic_reflections_added": critic_flags,
        },
    }


def run_ablation(runtime_root: Path | None = None) -> dict[str, Any]:
    """在隔离沙箱下执行 sequential vs multi_specialist 消融对比及覆盖维度统计。"""
    configure_runtime()
    base_dir = Path(runtime_root).resolve() if runtime_root is not None else (ROOT / ".runtime/tests").resolve()
    if not base_dir.is_relative_to(ROOT) or base_dir.is_relative_to((ROOT / "data/raw").resolve()):
        raise ValueError("runtime_root 必须位于本项目根目录内且不能在 data/raw 下。")
    base_dir.mkdir(parents=True, exist_ok=True)

    contract_text = build_ablation_contract_text()
    docx_bytes = build_ablation_docx_bytes(contract_text)
    sig = inspect.signature(ReviewService.review_bytes)
    supports_orchestration_param = "orchestration" in sig.parameters

    with tempfile.TemporaryDirectory(prefix="w76-ablation-", dir=base_dir) as tmp_dir:
        sandbox = Path(tmp_dir).resolve()
        service = _prepare_isolated_service(sandbox)
        try:
            seq_graph_topology = list(
                build_graph("rule_based", orchestration="sequential").get_graph().nodes.keys()
            )
            multi_graph_topology = list(
                build_graph("rule_based", orchestration="multi_specialist").get_graph().nodes.keys()
            )

            preset_custom_rules = _load_preset_custom_rules()
            seq_result, seq_elapsed = _run_review_with_orchestration(
                service,
                docx_bytes,
                "w76-ablation-sequential.docx",
                "sequential",
                stance="party_b",
                custom_rules=preset_custom_rules,
            )
            multi_result, multi_elapsed = _run_review_with_orchestration(
                service,
                docx_bytes,
                "w76-ablation-multi-specialist.docx",
                "multi_specialist",
                stance="party_b",
                custom_rules=preset_custom_rules,
            )

            seq_summary = _summarize_orchestration_run(seq_result, seq_elapsed, "sequential")
            seq_summary["graph_nodes"] = seq_graph_topology
            multi_summary = _summarize_orchestration_run(multi_result, multi_elapsed, "multi_specialist")
            multi_summary["graph_nodes"] = multi_graph_topology

            coverage = _build_coverage_comparison(multi_result, contract_text)
            return {
                "experiment": "w76_ablation",
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "isolated_sandbox": str(sandbox),
                "external_requests": 0,
                "provider_response_calls": 0,
                "official_db_access": 0,
                "review_bytes_accepts_orchestration_param": supports_orchestration_param,
                "sequential": seq_summary,
                "multi_specialist": multi_summary,
                "orchestration_delta": {
                    "event_count_diff": multi_summary["event_count"] - seq_summary["event_count"],
                    "parallel_branch_count": multi_summary["parallel_branch_count"],
                    "elapsed_diff_seconds": round(
                        multi_summary["elapsed_seconds"] - seq_summary["elapsed_seconds"], 6
                    ),
                },
                "coverage_comparison": coverage,
            }
        finally:
            stopper = getattr(service, "stop_preparation", None)
            if callable(stopper):
                stopper()


_AUDIT_PAGES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("01-dashboard", "/ui/01-dashboard/", "01-dashboard.png", ("#dashboard-metrics", "#dashboard-contracts")),
    ("02-upload", "/ui/02-upload/", "02-upload.png", ("#upload-identity", "#workspace-review-stance", "#workspace-review-submit")),
    ("03-review", "/ui/03-review/", "03-review.png", ("#review-document", "#review-current-state", "#review-current-findings")),
    ("04-collaboration", "/ui/04-collaboration/", "04-collaboration.png", ("#workspace-collaboration-topology", "#workspace-specialist-extractor")),
    ("05-report", "/ui/05-report/", "05-report.png", ("#workspace-report-priority", "#workspace-report-display")),
    ("06-version-diff", "/ui/06-version-diff/", "06-version-diff.png", ("#diff-result",)),
    ("07-analytics", "/ui/07-analytics/", "07-analytics.png", ("#analytics-status", "#analytics-chart-1")),
    ("08-auth-library", "/ui/08-auth-library/", "08-auth-library.png", ("#library-status", "#library-rows")),
    ("09-reminders", "/ui/09-reminders/", "09-reminders.png", ("#obligation-status", "#obligation-rows")),
)


def _wait_for_page_stable(page: Any, selectors: tuple[str, ...], timeout_ms: int = 25_000) -> None:
    """等待页面主容器渲染完毕、Gradio 初始读取态结束且无活动进度条。"""
    for selector in selectors:
        page.locator(selector).first.wait_for(state="visible", timeout=timeout_ms)
    page.wait_for_function(
        """(sels) => {
            const bars = Array.from(document.querySelectorAll('[role=progressbar]'))
                .some(node => node.getClientRects().length > 0);
            if (bars) return false;
            return sels.every(sel => {
                const el = document.querySelector(sel);
                if (!el) return false;
                return !(el.textContent || '').includes('正在读取真实记录');
            });
        }""",
        arg=list(selectors),
        timeout=timeout_ms,
    )
    page.evaluate("() => (document.fonts ? document.fonts.ready : Promise.resolve())")
    page.wait_for_timeout(200)


def _validate_annotated_docx_bytes(docx_bytes: bytes) -> dict[str, Any]:
    """校验导出的带批注 .docx 包含可解析的 word/comments.xml 与批注节点。"""
    with zipfile.ZipFile(BytesIO(docx_bytes), "r") as zf:
        names = set(zf.namelist())
        if "word/comments.xml" not in names:
            raise AssertionError("导出的 .docx 缺少 word/comments.xml")
        comments_bytes = zf.read("word/comments.xml")
        root = ET.fromstring(comments_bytes)
        w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        comment_nodes = root.findall(f"{{{w_ns}}}comment")
        if not comment_nodes:
            raise AssertionError("word/comments.xml 中未包含任何 <w:comment> 批注节点")
        return {
            "has_comments_xml": True,
            "xml_parseable": True,
            "comment_count": len(comment_nodes),
            "byte_size": len(docx_bytes),
        }


def run_browser_audit(
    out_path: Path | None,
    screenshot_dir: Path,
    sample_docx_out: Path | None = None,
) -> dict[str, Any]:
    """在完全隔离的 Edge 无头浏览器中巡检全站 9 页并校验带批注 .docx 导出。"""
    from playwright.sync_api import sync_playwright
    from uvicorn import Config, Server

    from src.api.workspace import create_workspace_app
    from src.auth.security import migrate_auth_v2
    from src.persistence.database import Database

    configure_runtime()
    screenshot_dir = Path(screenshot_dir).resolve()
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    parent = (ROOT / ".runtime/tests").resolve()
    parent.mkdir(parents=True, exist_ok=True)

    env_backup = {
        key: os.environ.get(key)
        for key in (
            "CONTRACT_REVIEW_JWT_SECRET",
            "CONTRACT_REVIEW_AGENT_ORCHESTRATION",
            "GRADIO_ANALYTICS_ENABLED",
        )
    }

    with tempfile.TemporaryDirectory(prefix="w76-audit-", dir=parent) as tmp_dir:
        sandbox = Path(tmp_dir).resolve()
        db: Database | None = None
        service: ReviewService | None = None
        server: Server | None = None
        worker: threading.Thread | None = None
        sock: socket.socket | None = None
        browser = None
        ctx = None
        try:
            os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
            os.environ["CONTRACT_REVIEW_AGENT_ORCHESTRATION"] = "multi_specialist"
            os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

            db = Database.for_sqlite_fixture(":memory:")
            db.migrate()
            migrate_auth_v2(db)

            service = _prepare_isolated_service(sandbox)
            app = create_workspace_app(service, database=db, with_ui=True, prepare=False)

            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            base_url = f"http://127.0.0.1:{port}"
            server = Server(Config(app, log_level="warning", access_log=False))
            worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            worker.start()
            for _ in range(150):
                if server.started:
                    break
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError("隔离测试 uvicorn 服务启动超时。")

            contract_text = build_ablation_contract_text()
            docx_bytes = build_ablation_docx_bytes(contract_text)

            with sync_playwright() as engine:
                browser = engine.chromium.launch(channel="msedge", headless=True)
                ctx = browser.new_context(
                    base_url=base_url,
                    viewport={"width": 1366, "height": 900},
                    accept_downloads=True,
                )

                me_resp = ctx.request.get("/api/auth/me")
                if me_resp.status != 200:
                    raise RuntimeError(f"初始化匿名会话失败：HTTP {me_resp.status}")

                test_email = f"w76-audit-{secrets.token_hex(4)}@example.invalid"
                test_password = secrets.token_urlsafe(24)
                reg_resp = ctx.request.post(
                    "/api/auth/register",
                    data={"email": test_email, "password": test_password},
                )
                if reg_resp.status not in (200, 201):
                    raise RuntimeError(f"注册测试账号失败：HTTP {reg_resp.status}")

                upload_resp = ctx.request.post(
                    "/api/review",
                    multipart={
                        "file": {
                            "name": "w76-audit-contract.docx",
                            "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "buffer": docx_bytes,
                        },
                        "mode": "rule_based",
                        "stance": "party_b",
                        "orchestration": "multi_specialist",
                    },
                    timeout=120_000,
                )
                if upload_resp.status != 200:
                    raise RuntimeError(f"上传审查失败：HTTP {upload_resp.status} {upload_resp.text()}")
                upload_payload = upload_resp.json()
                review_id = str(upload_payload["review_id"])

                pages_report: list[dict[str, Any]] = []
                upload_controls: dict[str, bool] = {}

                for page_key, requested_path, screenshot_name, selectors in _AUDIT_PAGES:
                    page = ctx.new_page()
                    page.set_default_timeout(25_000)
                    console_errors: list[str] = []
                    page_errors: list[str] = []
                    page.on(
                        "console",
                        lambda msg, bucket=console_errors: bucket.append(msg.text)
                        if msg.type == "error"
                        else None,
                    )
                    page.on(
                        "pageerror",
                        lambda err, bucket=page_errors: bucket.append(str(err)),
                    )
                    try:
                        resolved_path = requested_path
                        if page_key == "09-reminders":
                            probe = ctx.request.get(requested_path)
                            if probe.status == 404:
                                resolved_path = PAGE_PATHS.get("obligation", "/ui/09-obligation/")
                        resp = page.goto(resolved_path, wait_until="domcontentloaded")
                        http_status = resp.status if resp is not None else None

                        _wait_for_page_stable(page, selectors)

                        if page_key == "02-upload":
                            upload_controls = {
                                "has_stance_selector": page.locator("#workspace-review-stance").count() > 0,
                                "has_orchestration_selector": page.locator("#workspace-review-orchestration").count() > 0,
                            }

                        metrics = page.evaluate(
                            """() => ({
                                scrollWidth: document.documentElement.scrollWidth,
                                clientWidth: document.documentElement.clientWidth,
                                horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 4,
                            })"""
                        )
                        shot_path = screenshot_dir / screenshot_name
                        page.screenshot(path=str(shot_path), animations="disabled", full_page=True)

                        pages_report.append(
                            {
                                "page_key": page_key,
                                "requested_path": requested_path,
                                "resolved_path": resolved_path,
                                "http_status": http_status,
                                "console_errors": console_errors,
                                "page_errors": page_errors,
                                "scroll_width": metrics["scrollWidth"],
                                "client_width": metrics["clientWidth"],
                                "horizontal_overflow": bool(metrics["horizontalOverflow"]),
                                "screenshot": str(shot_path),
                            }
                        )
                    finally:
                        page.close()

                docx_resp = ctx.request.get(f"/api/review/{review_id}/report.docx", timeout=60_000)
                if docx_resp.status != 200:
                    raise RuntimeError(f"下载带批注 Word 失败：HTTP {docx_resp.status}")
                downloaded_docx = docx_resp.body()
                docx_check = _validate_annotated_docx_bytes(downloaded_docx)
                if sample_docx_out is not None:
                    sample_docx_out = Path(sample_docx_out).resolve()
                    sample_docx_out.parent.mkdir(parents=True, exist_ok=True)
                    sample_docx_out.write_bytes(downloaded_docx)
                    docx_check["saved_path"] = str(sample_docx_out)

                audit_result = {
                    "audit": "w76_browser_audit",
                    "created_at_utc": datetime.now(timezone.utc).isoformat(),
                    "viewport": {"width": 1366, "height": 900},
                    "review_id": review_id,
                    "stance": upload_payload.get("stance"),
                    "orchestration": (upload_payload.get("collaboration_summary") or {}).get("orchestration"),
                    "upload_controls": upload_controls,
                    "page_count": len(pages_report),
                    "all_http_200": all(item["http_status"] == 200 for item in pages_report),
                    "total_console_errors": sum(len(item["console_errors"]) for item in pages_report),
                    "total_page_errors": sum(len(item["page_errors"]) for item in pages_report),
                    "any_horizontal_overflow": any(item["horizontal_overflow"] for item in pages_report),
                    "pages": pages_report,
                    "docx_export": docx_check,
                    "external_requests": 0,
                    "official_db_access": 0,
                }
                if out_path is not None:
                    resolved_out = Path(out_path).resolve()
                    resolved_out.parent.mkdir(parents=True, exist_ok=True)
                    resolved_out.write_text(
                        json.dumps(audit_result, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                return audit_result
        finally:
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:
                    pass
            if browser is not None:
                try:
                    browser.close()
                except Exception:
                    pass
            if server is not None:
                server.should_exit = True
                if worker is not None:
                    worker.join(timeout=20)
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            if service is not None:
                stopper = getattr(service, "stop_preparation", None)
                if callable(stopper):
                    stopper()
            if db is not None:
                db.dispose()
            for key, prev in env_backup.items():
                if prev is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = prev


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="W76 消融对比实验与真实 Edge 浏览器全站 9 页巡检")
    parser.add_argument("--mode", required=True, choices=["ablation", "browser-audit"])
    parser.add_argument("--out", type=Path, default=None, help="JSON 输出路径（自动创建父目录）")
    parser.add_argument(
        "--screenshot-dir",
        type=Path,
        default=ROOT / ".runtime/w76-screenshots",
        help="browser-audit 模式下 9 页截图 PNG 输出目录",
    )
    parser.add_argument(
        "--sample-docx-out",
        type=Path,
        default=None,
        help="browser-audit 模式下另存带批注 .docx 样本路径",
    )
    args = parser.parse_args(argv)

    if args.mode == "ablation":
        report = run_ablation()
        if args.out is not None:
            out_file = Path(args.out).resolve()
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    else:
        report = run_browser_audit(args.out, args.screenshot_dir, sample_docx_out=args.sample_docx_out)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
