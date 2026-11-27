"""W76 测试：8 角色多 Agent 拓扑、四方交叉仲裁矩阵、自定义红线/质检面板、批量引导与 CSS 样式。"""
from __future__ import annotations

import re
import sys
import types

from src.runtime import ROOT
from src.ui.batch_review import PACKAGE_HTML, PACKAGE_JS
from src.ui.collaboration_viz import (
    render_arbitration_matrix,
    render_collaboration_topology,
    render_completeness_and_stance_panel,
)


def _sample_eight_role_result() -> dict:
    """构造包含 8 类专家节点、自定义红线与质检反思的完整审查样例。"""
    return {
        "stance": "party_b",
        "collaboration_summary": {
            "orchestration": "multi_specialist",
            "specialists": [
                {"stage": "clause_extractor", "role": "条款结构化抽取", "status": "success", "elapsed_ms": 12.4, "attempts": 1, "summary": "切分 5 个条款"},
                {"stage": "scenario_router", "role": "合同场景路由与视角选择", "status": "success", "elapsed_ms": 5.1, "attempts": 1, "summary": "识别场景「销售」"},
                {"stage": "completeness_auditor", "role": "必备条款缺失核查", "status": "success", "elapsed_ms": 18.2, "attempts": 1, "summary": "缺失 2 项必备条款"},
                {"stage": "compliance_checker", "role": "红线规则校验与法规检索", "status": "success", "elapsed_ms": 34.0, "attempts": 1, "summary": "命中红线 2 段"},
                {"stage": "custom_rules", "role": "自定义红线专家", "status": "success", "elapsed_ms": 9.3, "attempts": 1, "summary": "命中 1 条企业红线"},
                {"stage": "stance_auditor", "role": "我方立场聚焦与对等性分析", "status": "success", "elapsed_ms": 11.7, "attempts": 1, "summary": "识别我方为乙方"},
                {"stage": "critic_auditor", "role": "质检反思仲裁专家", "status": "revised", "elapsed_ms": 15.0, "attempts": 1, "summary": "完成四方交叉仲裁"},
                {"stage": "report_generator", "role": "溯源证据报告汇总", "status": "success", "elapsed_ms": 6.8, "attempts": 1, "summary": "已生成报告"},
            ],
            "cross_check": {
                "extracted_clauses": 5,
                "rule_hit_clauses": 2,
                "custom_rule_hits": 1,
                "missing_essential_clauses": 2,
                "direct_stance_risks": 2,
                "asymmetry_alerts": 1,
            },
            "advantages": ["8 类专家分域协作并由质检反思交叉仲裁。"],
        },
        "completeness_result": {
            "scenario": "销售",
            "status": "success",
            "summary": "已检出 3 项，疑似缺失 2 项。",
            "items": [
                {"label": "价款与支付", "status": "present", "evidence": "第一条 合同价款 100000 元"},
                {"label": "交付与验收标准/期限", "status": "missing", "risk_hint": "缺少验收标准", "suggestion": "补充验收期限与异议期"},
            ],
        },
        "stance_result": {
            "stance": "party_b",
            "stance_label": "我方为乙方",
            "parties": {"party_a_name": "华星设备公司", "party_b_name": "远景科技公司"},
            "summary": "发现 2 条直指乙方的风险条款。",
            "focused_findings": [
                {"clause_index": 1, "risk_level": "高", "impact": "direct_risk", "negotiation_tip": "删除甲方绝对免责表述"},
            ],
            "asymmetry_alerts": [
                {"title": "单方解约权失衡", "detail": "仅甲方享有随时解除权", "suggestion": "改为双方对等解除条件"},
            ],
        },
        "custom_rules_result": {
            "status": "success",
            "rule_count": 3,
            "hit_count": 1,
            "summary": "共校验 3 条自定义红线，命中 1 条。",
            "hits": [
                {
                    "rule_id": "CR-001",
                    "rule_name": "付款账期不得超过 60 天",
                    "risk_level": "高",
                    "reason": "条款约定验收后 90 日内付款，超出企业红线。",
                }
            ],
        },
        "critic_result": {
            "status": "pass",
            "quality_score": 92,
            "summary": "规则命中与立场建议一致，无漏报高危冲突。",
            "reflections": [
                {"title": "交叉复核", "detail": "已补齐账期自定义红线与免责条款的优先级排序。"}
            ],
        },
        "arbitration_matrix": {
            "summary": {"consensus_red": 2, "complementary": 3, "disputed": 1},
            "rows": [
                {
                    "dimension": "责任限制",
                    "category": "共同标红",
                    "target": "第二条 免责条款",
                    "signals": {"合规规则": "高风险", "立场专家": "直指乙方风险"},
                    "verdict": "确认高风险",
                    "action": "要求删除绝对免责并设置赔偿上限",
                },
                {
                    "dimension": "企业账期",
                    "category": "互补补漏",
                    "target": "第一条 付款周期",
                    "signals": {"自定义红线": "超 60 天红线", "通用规则": "未命中"},
                    "verdict": "补漏采纳",
                    "action": "将账期调整为不超过 60 天",
                },
                {
                    "dimension": "解除条件",
                    "category": "分歧待裁",
                    "target": "第三条 单方解除权",
                    "signals": {"合规规则": "中风险", "质检反思": "建议结合商业背景复核"},
                    "verdict": "人工复核",
                    "action": "与业务确认是否允许对等解除",
                },
            ],
        },
    }


def test_topology_supports_eight_roles_semantic_classes_and_xss_escape():
    empty_html = render_collaboration_topology(None)
    assert "od-collab-viz" in empty_html

    result = _sample_eight_role_result()
    result["collaboration_summary"]["specialists"][0]["role"] = '条款抽取专家<script>alert(1)</script>'
    result["collaboration_summary"]["specialists"][4]["summary"] = '命中"红线"<img src=x onerror=alert(2)>'
    result["collaboration_summary"]["specialists"].append(
        {"stage": "extra_ninth", "role": "多余第九角色", "status": "pending", "summary": "不应超过八个"}
    )

    topo = render_collaboration_topology(result)
    assert "<svg" in topo
    assert "条款抽取专家" in topo
    assert "立场对等专家" in topo
    assert "自定义红线" in topo
    assert "质检反思仲裁" in topo
    assert "od-collab-viz" in topo
    assert "od-collab-metrics" in topo
    assert "od-collab-cards" in topo
    assert topo.count('class="od-collab-card"') == 8
    assert "多余第九角色" not in topo
    assert "<script>" not in topo
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in topo
    assert "&lt;img src=x onerror=alert(2)&gt;" in topo


def test_arbitration_matrix_renders_badges_table_and_escapes_xss():
    empty_matrix = render_arbitration_matrix(None)
    assert "od-arb-panel" in empty_matrix
    assert "od-empty" in empty_matrix

    result = _sample_eight_role_result()
    result["arbitration_matrix"]["rows"][0]["target"] = '第二条<script>alert("xss")</script>'
    result["arbitration_matrix"]["rows"][0]["action"] = '修改"条款"&<script>'

    html = render_arbitration_matrix(result)
    assert "od-arb-panel" in html
    assert "od-arb-stats" in html
    assert "od-arb-table-wrap" in html
    assert "od-arb-table" in html
    for heading in ("共同标红", "互补补漏", "分歧待裁", "维度", "类别", "对象", "各专家信号", "裁决结论", "建议动作"):
        assert heading in html
    assert ">2<" in html
    assert ">3<" in html
    assert ">1<" in html
    assert "合规规则：高风险；立场专家：直指乙方风险" in html
    assert "<script>" not in html
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html


def test_arbitration_matrix_lazy_computes_from_critic_auditor_when_missing(monkeypatch):
    fake_mod = types.ModuleType("src.agents.critic_auditor")
    called = {}

    def _fake_build_arbitration_matrix(payload):
        called["payload"] = payload
        return {
            "summary": {"consensus_red": 1, "complementary": 0, "disputed": 0},
            "rows": [
                {
                    "dimension": "违约金",
                    "category": "共同标红",
                    "target": "第四条",
                    "signals": {"合规规则": "偏高", "立场专家": "乙方承压"},
                    "verdict": "确认标红",
                    "action": "下调日违约金比例",
                }
            ],
        }

    fake_mod.build_arbitration_matrix = _fake_build_arbitration_matrix
    monkeypatch.setitem(sys.modules, "src.agents.critic_auditor", fake_mod)

    result = _sample_eight_role_result()
    result.pop("arbitration_matrix")
    html = render_arbitration_matrix(result)

    assert called["payload"] is result
    assert "违约金" in html
    assert "下调日违约金比例" in html


def test_real_critic_auditor_and_custom_rules_shape_integration():
    real_like_result = {
        "stance": "party_b",
        "rule_result": {
            "compliance_result": {
                "status": "success",
                "findings": [
                    {
                        "clause_index": 0,
                        "risk_level": "高",
                        "text": "甲方不承担任何赔偿责任。",
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "opinion": "建议删除绝对免责表述并人工复核。",
                    }
                ],
            }
        },
        "completeness_result": {
            "scenario": "销售",
            "status": "success",
            "summary": "缺失 1 项。",
            "items": [{"label": "争议解决", "status": "missing", "risk_hint": "缺少管辖约定", "suggestion": "补充管辖法院"}],
        },
        "stance_result": {
            "stance": "party_b",
            "stance_label": "我方为乙方",
            "parties": {"party_a_name": "甲方公司", "party_b_name": "乙方公司"},
            "summary": "直指乙方 1 项。",
            "focused_findings": [{"clause_index": 0, "risk_level": "高", "impact": "direct_risk", "negotiation_tip": "删除免责"}],
            "asymmetry_alerts": [],
        },
        "custom_rules_result": {
            "status": "success",
            "total_rules": 2,
            "matched_count": 1,
            "summary": "自定义红线扫描完成：共核对 2 条规则，命中 1 项。",
            "matches": [
                {
                    "rule_id": "preset-payment-over-60d",
                    "name": "账期超过 60 天预警",
                    "risk_level": "中",
                    "matched_keyword": "90天",
                    "excerpt": "验收后90天内付款",
                    "advice": "缩短账期至60日内",
                    "clause_index": 1,
                }
            ],
        },
        "critic_result": {
            "status": "success",
            "checked_count": 3,
            "quality_verdict": "存在分歧需人工裁决",
            "summary": "质检反思完成：检出 1 项分歧。",
            "flags": [
                {
                    "kind": "rule_llm_divergence",
                    "severity": "中",
                    "clause_index": 0,
                    "message": "条款 #0 规则与模型存在分歧",
                    "suggestion": "人工复核",
                }
            ],
        },
    }

    matrix_html = render_arbitration_matrix(real_like_result)
    assert "od-arb-panel" in matrix_html
    assert "共同标红" in matrix_html
    assert "互补补漏" in matrix_html
    assert "分歧待裁" in matrix_html
    assert "条款 #0" in matrix_html
    assert "争议解决" in matrix_html
    assert "账期超过 60 天预警" in matrix_html

    panel_html = render_completeness_and_stance_panel(real_like_result)
    assert "账期超过 60 天预警" in panel_html
    assert "90天" in panel_html
    assert "存在分歧需人工裁决" in panel_html
    assert "rule_llm_divergence" in panel_html


def test_completeness_and_stance_panel_shows_custom_rules_and_critic_with_xss_escape():
    assert render_completeness_and_stance_panel(None) == ""

    result = _sample_eight_role_result()
    result["custom_rules_result"]["hits"][0]["rule_name"] = '企业红线<script>alert(3)</script>'
    result["critic_result"]["summary"] = '质检反思<script>alert(4)</script>已完成'

    panel = render_completeness_and_stance_panel(result)
    assert "必备条款完备性检查" in panel
    assert "我方为乙方" in panel
    assert "od-custom-rules" in panel
    assert "自定义红线命中摘要" in panel
    assert "od-critic-summary" in panel
    assert "质检反思摘要" in panel
    assert "92" in panel
    assert "<script>" not in panel
    assert "&lt;script&gt;alert(3)&lt;/script&gt;" in panel
    assert "&lt;script&gt;alert(4)&lt;/script&gt;" in panel


def test_batch_review_preserves_contract_and_adds_single_entry_guide_button():
    # 保留既有 HTML 提示语义、按钮与 data-* 属性不变
    assert "批量不调用OCR" in PACKAGE_HTML
    assert "data-batch-files" in PACKAGE_HTML
    assert "data-batch-inspect" in PACKAGE_HTML
    assert "data-batch-start" in PACKAGE_HTML
    assert "data-batch-status" in PACKAGE_HTML
    assert "data-batch-manifest" in PACKAGE_HTML
    assert "/api/review/batch" in PACKAGE_JS

    # showManifest 中对「单件入口」或「OCR」失败项生成引导按钮并平滑聚焦 #workspace-contract-file
    assert "showManifest(items, editable)" in PACKAGE_JS
    assert "单件入口" in PACKAGE_JS
    assert "OCR" in PACKAGE_JS
    assert "od-batch-guide-btn" in PACKAGE_JS
    assert "去单件审查" in PACKAGE_JS
    assert "#workspace-contract-file" in PACKAGE_JS
    assert "scrollIntoView" in PACKAGE_JS
    assert "if (!target) return;" in PACKAGE_JS


def test_workbench_css_contains_open_design_classes_and_responsive_media_query():
    css = (ROOT / "src/ui/workbench.css").read_text(encoding="utf-8")
    required_selectors = (
        ".od-collab-viz",
        ".od-collab-metrics",
        ".od-collab-cards",
        ".od-collab-card",
        ".od-arb-panel",
        ".od-arb-stats",
        ".od-arb-table-wrap",
        ".od-arb-table",
        ".od-custom-rules",
        ".od-batch-guide-btn",
    )
    for selector in required_selectors:
        assert selector in css

    assert re.search(r"\.od-arb-table-wrap\s*\{[^}]*overflow-x:\s*auto", css, re.S)
    assert "var(--surface)" in css
    assert "var(--ink)" in css
    assert "var(--brand-blue)" in css
    assert "@media (max-width: 960px)" in css
