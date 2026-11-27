"""W77 测试：多 Agent 协作拓扑 SVG 与仲裁矩阵交互定位联动、XSS 转义及 CSS 样式。"""
from __future__ import annotations

import re

from src.runtime import ROOT
from src.ui.collaboration_viz import (
    COLLAB_INTERACTION_JS,
    render_arbitration_matrix,
    render_collaboration_topology,
    render_completeness_and_stance_panel,
)


_EIGHT_STAGES = (
    "clause_extractor",
    "scenario_router",
    "completeness_auditor",
    "compliance_checker",
    "custom_rules",
    "stance_auditor",
    "critic_auditor",
    "report_generator",
)

_SIX_STAGES = (
    "clause_extractor",
    "scenario_router",
    "completeness_auditor",
    "compliance_checker",
    "stance_auditor",
    "report_generator",
)


def _sample_result(*, eight_roles: bool = True) -> dict:
    """构造多 Agent 审查结果样例。"""
    role_names = {
        "clause_extractor": "条款结构化抽取",
        "scenario_router": "合同场景路由",
        "completeness_auditor": "必备条款缺失核查",
        "compliance_checker": "红线规则校验与法规检索",
        "custom_rules": "自定义红线专家",
        "stance_auditor": "我方立场聚焦与对等性分析",
        "critic_auditor": "质检反思仲裁专家",
        "report_generator": "溯源证据报告汇总",
    }
    stages = _EIGHT_STAGES if eight_roles else _SIX_STAGES
    specialists = [
        {
            "stage": stage,
            "role": role_names[stage],
            "status": "success",
            "elapsed_ms": 10.0,
            "attempts": 1,
            "summary": f"{role_names[stage]}已完成",
        }
        for stage in stages
    ]
    return {
        "review_id": "rev-w77-001",
        "stance": "party_b",
        "collaboration_summary": {
            "orchestration": "multi_specialist",
            "specialists": specialists,
            "cross_check": {
                "extracted_clauses": 6,
                "rule_hit_clauses": 2,
                "custom_rule_hits": 1 if eight_roles else 0,
                "missing_essential_clauses": 1,
                "direct_stance_risks": 2,
                "asymmetry_alerts": 1,
            },
            "advantages": ["支持 SVG 节点与仲裁明细交互联动。"],
        },
    }


def test_topology_svg_targets_match_card_stages_and_ids():
    topo_8 = render_collaboration_topology(_sample_result(eight_roles=True))
    svg_targets_8 = re.findall(r'class="od-svg-node"\s+data-stage-target="([^"]+)"', topo_8)
    card_stages_8 = re.findall(r'data-stage="([^"]+)"', topo_8)
    card_ids_8 = re.findall(r'id="(collab-card-[^"]+)"', topo_8)

    assert set(svg_targets_8) == set(_EIGHT_STAGES)
    assert len(svg_targets_8) == 8
    assert set(card_stages_8) == set(_EIGHT_STAGES)
    assert set(card_ids_8) == {f"collab-card-{s}" for s in _EIGHT_STAGES}
    assert topo_8.count('tabindex="0"') == 8
    assert topo_8.count('role="button"') == 8
    assert topo_8.count('aria-label="定位到') == 8

    topo_6 = render_collaboration_topology(_sample_result(eight_roles=False))
    svg_targets_6 = re.findall(r'class="od-svg-node"\s+data-stage-target="([^"]+)"', topo_6)
    card_stages_6 = re.findall(r'data-stage="([^"]+)"', topo_6)
    assert set(svg_targets_6) == set(_SIX_STAGES)
    assert set(card_stages_6) == set(_SIX_STAGES)
    assert "custom_rules" not in svg_targets_6
    assert "critic_auditor" not in svg_targets_6


def test_collab_interaction_js_contains_required_selectors_and_guards():
    assert isinstance(COLLAB_INTERACTION_JS, str) and COLLAB_INTERACTION_JS.strip()
    for token in (
        "element",
        "document",
        "[data-stage-target]",
        "[data-locate-stage]",
        ".od-collab-card.is-highlighted",
        ".od-collab-card[data-stage=",
        "is-highlighted",
        "scrollIntoView",
        "nearest",
        "Enter",
        '" "',
        "preventDefault",
        "click",
        "keydown",
    ):
        assert token in COLLAB_INTERACTION_JS


def test_arbitration_matrix_renders_locate_buttons_and_review_links_with_xss_escape():
    result = {
        "review_id": 'rev-1"<script>alert(9)</script>',
        "arbitration_matrix": {
            "summary": {"consensus_red": 1, "complementary": 3, "disputed": 1},
            "rows": [
                {
                    "dimension": "规则红线 × 我方立场",
                    "category": "共同标红",
                    "target": "条款 #3 免责限制",
                    "signals": ["规则红线(高)", "立场聚焦"],
                    "verdict": "确认高风险",
                    "action": "删除绝对免责",
                },
                {
                    "dimension": "必备条款缺失",
                    "category": "互补补漏",
                    "target": "争议解决与管辖",
                    "signals": ["完备性缺失"],
                    "verdict": "缺失条款",
                    "action": "补充管辖条款",
                },
                {
                    "dimension": "违约对等性",
                    "category": "互补补漏",
                    "target": "条款 4 违约金不对等",
                    "signals": ["立场对等性告警"],
                    "verdict": "失衡提示",
                    "action": "调整为双方对等",
                },
                {
                    "dimension": "自定义红线",
                    "category": "互补补漏",
                    "target": "付款账期",
                    "signals": ["自定义红线命中"],
                    "verdict": "超出 60 天",
                    "action": "缩短账期",
                },
                {
                    "dimension": "质检反思与分歧",
                    "category": "分歧待裁",
                    "target": "条款 #0",
                    "signals": ["Critic质检"],
                    "verdict": "人工裁决",
                    "action": "对比原文",
                },
                {
                    "stage": 'clause_extractor" onclick="alert(1)',
                    "dimension": "自定义阶段显式字段",
                    "category": "互补补漏",
                    "target": "前置切分",
                    "signals": ["显式 stage"],
                    "verdict": "待核",
                    "action": "检查分句",
                },
            ],
        },
    }

    html = render_arbitration_matrix(result)
    assert 'data-locate-stage="compliance_checker"' in html
    assert 'data-locate-stage="completeness_auditor"' in html
    assert 'data-locate-stage="stance_auditor"' in html
    assert 'data-locate-stage="custom_rules"' in html
    assert 'data-locate-stage="critic_auditor"' in html
    assert html.count('class="od-arb-locate-btn"') == 6
    assert html.count("定位专家") == 6

    # 仅涉及条款序号（条款 #3 / 条款 4 / 条款 #0）的行生成核对原文链接，且 review_id 经过安全 URL 编码与 HTML 转义
    assert html.count('class="od-arb-locate-link"') == 3
    assert "/ui/03-review/?review_id=rev-1%22%3Cscript%3Ealert%289%29%3C%2Fscript%3E&amp;clause_index=3" in html
    assert "clause_index=4" in html
    assert "clause_index=0" in html
    assert "<script>" not in html
    assert 'onclick="alert(1)' not in html
    assert "&quot; onclick=&quot;alert(1)" in html

    # 无 review_id 时不输出原文超链接，但仍保留专家定位按钮
    no_rid = {**result, "review_id": ""}
    no_rid_html = render_arbitration_matrix(no_rid)
    assert 'class="od-arb-locate-link"' not in no_rid_html
    assert 'class="od-arb-locate-btn"' in no_rid_html

    # 兼容既有导出函数
    assert render_completeness_and_stance_panel(None) == ""


def test_workbench_css_contains_w77_interactive_and_revision_impact_styles():
    css = (ROOT / "src/ui/workbench.css").read_text(encoding="utf-8")
    required = (
        "#od-page .od-svg-node",
        "cursor: pointer",
        ":hover rect",
        ":focus-visible rect",
        "#od-page .od-collab-card.is-highlighted",
        "var(--brand-blue-soft)",
        ".od-arb-locate-btn",
        ".od-arb-locate-link",
        "#od-page .od-revision-impact",
        ".od-impact-badges",
    )
    for token in required:
        assert token in css

    media_match = re.search(r"@media\s*\(max-width:\s*960px\)\s*\{(.+?)\n\}", css, re.S)
    assert media_match is not None
    media_block = media_match.group(1)
    assert ".od-revision-impact" in media_block
    assert ".od-impact-badges" in media_block
