"""W80 测试：界面人话格式化、默认多 Agent 协同、进度条、报告/协作去重与统一 Diff 修复。"""
from __future__ import annotations

from types import SimpleNamespace

from src.services.llm_engine import LLMRuntimeConfig
from src.ui.advisory import render_advisory
from src.ui.app import collaboration_view, report_view
from src.ui.collaboration_viz import (
    render_arbitration_matrix,
    render_collaboration_topology,
    render_llm_multi_agent_panel,
)
from src.ui.workspace import (
    PAGE_PATHS,
    UPLOAD_PROGRESS_JS,
    build_workspace,
    contract_table,
    notification_table,
)
from src.version_diff.revision_report import build_revision_impact, render_revision_impact_html
from src.version_diff.service import compare_texts


def _sample_ma_result() -> dict:
    clause_text = "第三条 免责约定：在任何情况下，甲方均不承担任何赔偿责任。"
    return {
        "review_id": "11111111-1111-4111-8111-111111111111",
        "filename": "01_综合五规则触发_销售合同.docx",
        "mode": "llm_assisted",
        "mode_label": "大模型驱动多 Agent + 规则/RAG 护栏（待人工确认）",
        "stance": "party_b",
        "rule_result": {
            "contract_id": "22222222-2222-4222-8222-222222222222",
            "type": "其他",
            "scenario": "销售",
            "source": {"dataset": "local-user-input"},
            "text": clause_text,
            "clauses": [{"text": clause_text, "start_offset": 0, "end_offset": len(clause_text)}],
            "extraction_result": {"status": "success", "clauses": [{"text": clause_text, "start_offset": 0, "end_offset": len(clause_text)}]},
            "compliance_result": {"status": "success", "findings": [
                {"clause_index": 0, "risk_level": "高", "clause_type": "违约责任", "text": clause_text, "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}]}
            ]},
            "report_result": {"status": "success", "markdown": "# 报告\n正文"},
        },
        "llm_result": {
            "status": "success",
            "model": "deepseek-flash",
            "attempted_calls": 3,
            "successful_calls": 3,
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
            "coverage": {
                "meaning": "internal",
                "total_clauses": 6,
                "provided_clauses": 6,
                "budget_characters": 18000,
                "omitted_clause_indices": [],
            },
            "cache_usage": {"prompt_cache_hit_tokens": 256, "prompt_cache_miss_tokens": 744},
            "suggestions": [
                {
                    "clause_index": 0,
                    "suggested_type": "违约责任",
                    "risk_level": "高",
                    "evidence": clause_text,
                    "opinion": "建议删除绝对免责表述并明确直接损失赔偿。",
                    "law_record_ids": [],
                }
            ],
        },
        "timing_breakdown": {
            "rule_seconds": 1.9,
            "llm_seconds": 15.2,
            "other_seconds": 0.1,
            "total_seconds": 17.2,
            "llm_budget_seconds": 45.0,
            "meaning": "internal debug meaning",
        },
        "llm_multi_agent": {
            "enabled": True,
            "status": "success",
            "provider": "deepseek",
            "model": "deepseek-flash",
            "stance": "party_b",
            "stance_label": "我方为乙方",
            "elapsed_seconds": 15.2,
            "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
            "guardrail_audit": {
                "total_raw_items": 2,
                "verified_items": 2,
                "rejected_count": 0,
                "stripped_citations_count": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
            },
            "semantic_findings": [
                {
                    "clause_index": 0,
                    "risk_title": "单方绝对免责风险",
                    "risk_level": "高",
                    "category": "违约责任",
                    "evidence": clause_text,
                    "analysis": "免除全部违约及侵权责任，失衡严重。",
                    "law_record_ids": [],
                    "negotiation_note": "限缩为仅法定不可抗力免责。",
                }
            ],
            "rewrites": [
                {
                    "clause_index": 0,
                    "target_label": "免责条款对等修订",
                    "original_excerpt": clause_text,
                    "proposed_clause": "除法定不可抗力外，任一方违约均应赔偿对方直接损失。",
                    "rationale": "符合权责对等原则。",
                    "fallback_compromise": "赔偿上限不少于合同总价。",
                }
            ],
            "judge_summary": {
                "executive_summary": "优先删除绝对免责条款。",
                "top_priorities": ["取消绝对免责"],
                "disagreements": [
                    {"topic": "违约金比例", "rule_view": "高风险", "llm_view": "建议封顶", "resolution": "维持风险提示并压低日比例"}
                ],
                "negotiation_strategy": "以直接损失限额换取对等责任。",
            },
        },
        "collaboration_summary": {
            "orchestration": "multi_specialist",
            "specialists": [
                {"stage": "clause_extractor", "role": "条款结构化抽取", "status": "success", "elapsed_ms": 5.0, "attempts": 1, "summary": "切分 6 个条款"},
                {"stage": "scenario_router", "role": "合同场景路由", "status": "success", "elapsed_ms": 2.0, "attempts": 1, "summary": "识别「销售」（text_evidence_v1）"},
            ],
            "cross_check": {"extracted_clauses": 6, "rule_hit_clauses": 1},
            "advantages": [],
        },
        "arbitration_matrix": {
            "summary": {"consensus_red": 1, "complementary": 0, "disputed": 1},
            "rows": [
                {
                    "dimension": "规则红线 × 我方立场",
                    "category": "共同标红",
                    "target": "条款 #1",
                    "signals": "R-ABSOLUTE-EXEMPTION；direct_risk",
                    "verdict": "Critic质检(rule_llm_divergence/高)",
                    "action": "删除绝对免责",
                }
            ],
        },
    }


def test_report_and_collaboration_views_remove_raw_dicts_and_source_paths():
    result = _sample_ma_result()
    view = report_view(result)
    assert "模型建议出处" in view.llm_metadata
    assert "总计 1500" in view.llm_metadata
    assert "advisory_policy.py" not in view.llm_metadata
    assert "{'meaning'" not in view.llm_metadata
    assert "已提交 6/6 个条款" in view.llm_metadata
    assert "命中 256 token" in view.llm_metadata
    assert "大模型 15.20 秒" in view.llm_metadata

    cview = collaboration_view(result)
    assert "local-user-input" not in cview.input_summary
    assert "本次上传合同" in cview.input_summary
    assert "销售（自动识别）" in cview.input_summary
    assert "**状态：已完成**" in cview.extractor


def test_tables_and_panels_humanize_enums_times_and_filing_types():
    contracts_html = contract_table({
        "db_status": {"status": "ready"},
        "items": [{
            "id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
            "title": "采购框架合同",
            "contract_type": "其他",
            "latest_review_scenario": "采购",
            "created_at_utc": "2026-11-27T14:55:53+00:00",
            "review_count": 2,
            "latest_review_id": "rev-1",
        }],
    })
    assert "创建时间（UTC）" not in contracts_html
    assert "采购 · 自动识别" in contracts_html
    assert '<div class="table-id">' not in contracts_html

    notif_html = notification_table([
        {
            "obligation_id": "ob-1",
            "revision": 1,
            "created_at_utc": "2026-11-27T14:55:53.033137+00:00",
            "threshold_days": "已逾期（持久值-1）",
            "due_date": "2026-11-20",
            "status": "created_in_app",
            "channel": "in_app",
            "message": "已逾期7天",
        },
        {
            "obligation_id": "ob-2",
            "revision": 1,
            "created_at_utc": "2026-11-27T14:55:53.033137+00:00",
            "threshold_days": 30,
            "due_date": "2026-12-12",
            "status": "created_in_app",
            "channel": "in_app",
            "message": "30天到期",
        },
    ])
    assert "持久值-1" not in notif_html
    assert "in_app" not in notif_html
    assert "+00:00<" not in notif_html
    assert "站内通知" in notif_html
    assert "30 天" in notif_html

    topo = render_collaboration_topology(_sample_ma_result())
    assert "节点：<code>" not in topo
    assert "多专家并发协同" in topo
    assert "text_evidence_v1" not in topo
    assert "正文规则匹配" in topo

    arb = render_arbitration_matrix(_sample_ma_result())
    assert "R-ABSOLUTE-EXEMPTION" not in arb
    assert "绝对免责条款" in arb
    assert "direct_risk" not in arb
    assert "rule_llm_divergence" not in arb
    assert "质检仲裁（规则与模型分歧" in arb


def test_unified_diff_no_trailing_newline_gluing_and_revision_human_labels():
    left = "第一条 价款 50万\n第二条 违约\n第四条 依据《中华人民共和国合同法》诉讼。"
    right = "第一条 价款 48万\n第二条 违约\n第四条 依据《中华人民共和国民法典》诉讼。"
    comp = compare_texts(left, right, left_label="v1.docx", right_label="v2.docx")
    for line in comp["unified_diff"].splitlines():
        assert "+第四条" not in line[1:]
        assert "-第四条" not in line[1:]

    impact = build_revision_impact(comp)
    assert impact["resolved_rule_ids"] == ["R-OLD-CONTRACT-LAW"]
    html = render_revision_impact_html(impact)
    assert "R-OLD-CONTRACT-LAW" not in html
    assert "旧《合同法》引用" in html
    assert "无红线命中（原红线已消除）" in html
    assert "暂无双侧立场基准" in html


def test_report_and_collaboration_panels_deduplicate_and_collapse_legacy_cards():
    result = _sample_ma_result()
    collab_html = render_llm_multi_agent_panel(result, view="collaboration")
    assert "deepseek-flash" in collab_html
    assert "规则 / 模型分歧仲裁" in collab_html
    assert "前往合规报告查看深审与改写明细" in collab_html
    assert "可直接替换条款正文" not in collab_html

    report_html = render_llm_multi_agent_panel(result, view="report")
    assert "单方绝对免责风险" in report_html
    assert "可直接替换条款正文" in report_html
    assert "查看完整协作拓扑与分歧仲裁" in report_html

    legacy_collapsed = render_advisory(result, collapsed=True)
    assert "未启用（作者未开启）" not in legacy_collapsed
    assert '<details class="od-legacy-advisory">' in legacy_collapsed
    assert "展开逐条采纳勾选与采纳台账（共 1 条）" in legacy_collapsed


def test_upload_defaults_progress_and_analytics_dedup():
    class _StubService:
        def __init__(self, cfg=None):
            self.llm_runtime_config = cfg

        def readiness(self, *, start_if_needed=True):
            return {"status": "ready", "message": "就绪", "as_of": "2026-11-28"}

    class _StubFacade:
        def __init__(self, cfg=None):
            self.service = _StubService(cfg)

        def analytics(self, request):
            chart = lambda cid, title: {
                "id": cid, "title": title, "status": "ready", "denominator": 1, "unit": "份",
                "series": [{"label": "高", "value": 1}],
                "risk_score_states": [{"label": "已命中规则信号", "note": "仅作人工复核线索"}],
            }
            return {
                "db_status": {"status": "ready"},
                "charts": [chart("c1", "图1"), chart("risk_types", "风险类型"), chart("daily_risk", "每日趋势"), chart("c4", "图4"), chart("c5", "图5")],
            }

    pages_offline = build_workspace(_StubFacade(LLMRuntimeConfig(enabled=False, api_key=None)))
    comps_off = {c["props"].get("elem_id"): c["props"] for c in pages_offline[PAGE_PATHS["upload"]].config["components"] if isinstance(c.get("props"), dict)}
    assert comps_off["workspace-review-mode"]["value"] == "rule_based"
    assert comps_off["workspace-cloud-confirm"]["visible"] is False
    assert comps_off["workspace-review-orchestration"]["value"] == "multi_specialist"

    pages_cloud = build_workspace(_StubFacade(LLMRuntimeConfig(enabled=True, api_key="sk-w80-unit-test")))
    comps_cloud = {c["props"].get("elem_id"): c["props"] for c in pages_cloud[PAGE_PATHS["upload"]].config["components"] if isinstance(c.get("props"), dict)}
    assert comps_cloud["workspace-review-mode"]["value"] == "auto"
    assert comps_cloud["workspace-cloud-confirm"]["visible"] is True
    assert comps_cloud["workspace-cloud-confirm"]["value"] is False
    assert comps_cloud["workspace-review-orchestration"]["value"] == "multi_specialist"
    assert "workspace-review-submit" in UPLOAD_PROGRESS_JS

    load_analytics = next(fn.fn for fn in pages_cloud[PAGE_PATHS["analytics"]].fns.values() if fn.fn.__name__ == "load_analytics")
    analytics_out = load_analytics(SimpleNamespace(query_params={}))
    rendered_html = "\n".join(str(x) for x in analytics_out[1:])
    assert rendered_html.count("合同规则指数状态") == 1
