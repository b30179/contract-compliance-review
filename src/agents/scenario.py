"""功能②合同类型分类：标签集、证据分类器、校验层与场景政策。

标签集＝学院《题目》要求的五类（销售/采购/服务/雇佣/合作）＋产品扩展类（租赁、建设工程、
承揽、技术开发、委托代理、运输物流、物业服务、借款融资），共 13 类。扩展原因与证据见
docs/reports/W53_report.md：五类对施工、承揽、技术开发等常见合同没有对应格子，只能被塞进
最接近的一类，标签语义被迫拉伸；扩展只影响审查政策侧重，不改变校验与报告流程。

设计约束（来自 docs/reports/W3.1_report.md）:
  * 场景只选择审查政策(检索范围/规则侧重/提示词侧重)，不因为是某类合同就跳过校验或报告。
  * 未知/低置信/无法判定 -> 「未确定」，绝不以「其他」冒充其中一类。
  * 原来源类别(type/original_type)与新预测(scenario*)分开记录，互不覆盖。

本模块不做 LLM 调用、不依赖 langgraph、不读数据库：纯确定性文本证据打分，
同样输入必得同样输出（离线可复现）。LLM 场景分类属下一轮。
"""

from __future__ import annotations

import os
import re
from typing import Any


SCENARIO_UNRESOLVED = "未确定"
DEFAULT_SCENARIO_LABELS = ("销售", "采购", "服务", "雇佣", "合作", "租赁", "建设工程", "承揽",
                         "技术开发", "委托代理", "运输物流", "物业服务", "借款融资")
LEGACY_TYPE_TO_SCENARIO = {"采购": "采购", "销售": "销售", "租赁": "租赁", "服务": "服务",
                           "劳务": "服务", "雇佣": "雇佣", "合作": "合作"}
ENV_SCENARIO_LABELS = "CONTRACT_REVIEW_SCENARIO_LABELS"
# 「其他」是旧弱显示口径的兜底值，永远不是五类之一；「未确定」是固定桶，不可配置。
FORBIDDEN_LABELS = ("其他", SCENARIO_UNRESOLVED)

TITLE_WEIGHT = 4.0
STANCE_WEIGHT = 1.5
TOPIC_WEIGHT = 1.0
MIN_SCORE = 3.0
MIN_SEPARATION = 0.25
MIN_TEXT_CHARACTERS = 50
MAX_EVIDENCE = 12

# 标题信号（合同名称行）、立场信号（审查方身份，正则）、主题信号（正文用词）。
SCENARIO_SIGNALS: dict[str, dict[str, list[str]]] = {
    "销售": {
        "title": ["销售合同", "出售合同", "经销合同", "销售协议"],
        "stance": [r"出卖人", r"卖方", r"销售方",
                   r"(?:乙方|卖方)[^。；;\n]{0,10}(?:销售|出售)"],
        "topic": ["销售", "经销", "批发", "零售", "标的物"],
    },
    "采购": {
        "title": ["采购合同", "采购协议", "订购合同", "物资采购合同", "招标采购合同"],
        "stance": [r"采购人", r"需方", r"招标人", r"采购方",
                   r"(?:甲方|买方)[^。；;\n]{0,10}(?:采购|购买|购入|需购)"],
        "topic": ["采购", "招标", "询价", "比选", "订购"],
    },
    "服务": {
        "title": ["技术服务合同", "咨询服务协议", "服务合同", "服务协议", "技术服务协议",
                  "委托服务合同", "劳务合同"],
        "stance": [r"受托方", r"委托方", r"服务提供方", r"服务方",
                   r"(?:乙方|受托方)[^。；;\n]{0,10}(?:提供服务|提供技术|提供咨询)"],
        "topic": ["服务费", "技术服务", "咨询服务", "服务内容", "验收标准", "服务期限"],
    },
    "雇佣": {
        "title": ["劳动合同", "聘用合同", "雇佣合同", "用工协议"],
        "stance": [r"用人单位", r"劳动者", r"受雇人", r"职工"],
        "topic": ["试用期", "工资", "社会保险", "劳动报酬", "工作时间"],
    },
    "合作": {
        "title": ["战略合作协议", "合作框架协议", "联合开发协议", "合作协议", "合作意向书"],
        "stance": [r"合作方", r"双方(?:就|共同|合作)", r"各方",
                   r"(?:甲方|乙方)[^。；;\n]{0,10}(?:共同|合作)"],
        "topic": ["合作", "收益分配", "分工", "退出机制", "联合开发"],
    },
    "租赁": {
        "title": ["房屋租赁合同", "场地租赁合同", "设备租赁合同", "租赁合同", "租赁协议"],
        "stance": [r"出租方", r"出租人", r"承租方", r"承租人"],
        "topic": ["租金", "押金", "租赁期限", "租赁物", "房屋租赁", "出租"],
    },
    "建设工程": {
        "title": ["建设工程施工合同", "建设工程合同", "建筑工程施工合同", "施工合同",
                  "专业承包合同", "总承包合同", "施工协议"],
        "stance": [r"发包人", r"发包方", r"承包人", r"分包人", r"工程承包方",
                   r"(?:甲方|乙方)[^。；;\n]{0,10}(?:发包|承包)"],
        "topic": ["工程款", "进度款", "竣工验收", "质量保修", "施工许可", "工程变更",
                  "签证", "竣工结算"],
    },
    "承揽": {
        "title": ["承揽合同", "加工承揽合同", "定作承揽合同", "定作合同", "承揽协议", "加工合同"],
        "stance": [r"定作人", r"承揽人"],
        "topic": ["工作成果", "定作物", "原材料", "加工费", "报酬", "交付"],
    },
    "技术开发": {
        "title": ["技术开发合同", "委托开发合同", "技术合同", "研发合同", "技术合作协议"],
        "stance": [r"研究开发方", r"委托开发方", r"开发方"],
        "topic": ["技术指标", "里程碑", "知识产权归属", "成果交付", "验收标准", "研究开发"],
    },
    "委托代理": {
        "title": ["委托代理合同", "委托代理协议", "代理协议", "居间合同", "中介服务合同"],
        "stance": [r"委托人", r"受托代理人", r"代理人"],
        "topic": ["代理权限", "委托事项", "转委托", "佣金", "居间"],
    },
    "运输物流": {
        "title": ["运输合同", "货物运输合同", "物流合同", "仓储合同", "运输协议"],
        "stance": [r"托运人", r"承运人", r"收货人"],
        "topic": ["运费", "运输路线", "货损", "装卸", "仓储费", "签收"],
    },
    "物业服务": {
        "title": ["物业服务合同", "物业管理合同", "物业服务协议", "保洁服务合同"],
        "stance": [r"物业服务人", r"物业服务企业", r"业主委员会"],
        "topic": ["物业费", "服务标准", "业主大会", "公共收益", "维修养护"],
    },
    "借款融资": {
        "title": ["借款合同", "借款协议", "贷款合同", "融资协议", "授信协议"],
        "stance": [r"借款人", r"出借人", r"贷款人"],
        "topic": ["利率", "还款", "担保", "授信额度", "逾期利息", "还款计划"],
    },
}

POLICIES: dict[str, dict[str, Any]] = {
    "销售": {
        "label": "销售",
        "retrieval_terms": ["买卖合同", "质量保证", "价款支付"],
        "clause_keywords": ["出卖", "销售", "买方", "标的", "货物"],
        "focus_rule_ids": ["R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为出卖方：标的物质量与交付、价款与支付节奏、违约责任与免责边界是否对出卖方过重。",
        "review_focus": "重点核对交付与验收标准、价款与发票约定、质量保证期与责任上限、格式条款与最终解释权。",
        "basis": "《民法典》合同编买卖合同章；销售场景的核心风险集中在标的交付、质量责任与价款支付。",
    },
    "采购": {
        "label": "采购",
        "retrieval_terms": ["招标投标", "采购合同", "验收结算"],
        "clause_keywords": ["采购", "招标", "需方", "验收", "货物"],
        "focus_rule_ids": ["R-OLD-CONTRACT-LAW", "R-DAILY-PENALTY", "R-TEMPLATE-BLANK", "R-ABSOLUTE-EXEMPTION"],
        "prompt_focus": "复核视角为采购人：交付与验收标准、结算与发票、供应商违约责任是否对采购人过轻。",
        "review_focus": "重点核对交付验收、结算与发票、供货质量异议期、逾期交付违约金比例与上限。",
        "basis": "《民法典》合同编买卖合同章与《招标投标法》；采购场景的核心风险在验收结算与供货违约。",
    },
    "服务": {
        "label": "服务",
        "retrieval_terms": ["服务合同", "验收标准", "报酬支付"],
        "clause_keywords": ["服务", "受托", "委托", "验收", "咨询"],
        "focus_rule_ids": ["R-UNILATERAL-DISCRETION", "R-ABSOLUTE-EXEMPTION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为委托方：服务内容与验收标准、报酬与成果交付、知识产权归属是否清晰可验收。",
        "review_focus": "重点核对服务内容清单与验收标准、报酬支付节点、成果与知识产权归属、终止与退出安排。",
        "basis": "《民法典》合同编技术合同章与承揽合同章；服务场景的核心风险在交付验收标准与知识产权。",
    },
    "雇佣": {
        "label": "雇佣",
        "retrieval_terms": ["劳动合同", "试用期", "社会保险"],
        "clause_keywords": ["劳动", "用人单位", "工资", "试用期", "社会保险"],
        "focus_rule_ids": ["R-OLD-CONTRACT-LAW", "R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION", "R-TEMPLATE-BLANK"],
        "prompt_focus": "复核视角为用人单位：劳动合同必备条款、试用期与工资工时、社会保险与解除条件是否合法合规。",
        "review_focus": "重点核对劳动合同必备条款、试用期长度与工资下限、社会保险缴纳、解除与竞业限制条款。",
        "basis": "《劳动合同法》与《劳动法》；雇佣场景的核心风险在必备条款缺失、试用期与工时工资、社会保险。",
    },
    "合作": {
        "label": "合作",
        "retrieval_terms": ["合作协议", "收益分配", "违约责任"],
        "clause_keywords": ["合作", "分工", "收益", "退出", "联合"],
        "focus_rule_ids": ["R-UNILATERAL-DISCRETION", "R-ABSOLUTE-EXEMPTION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为合作参与方：合作事项与分工、投入与收益分配、责任分担与退出机制是否可执行。",
        "review_focus": "重点核对合作事项与分工、收益分配与结算、知识产权与成果归属、退出与清算安排。",
        "basis": "《民法典》合同编与《合伙企业法》；合作场景的核心风险在分工与收益分配、退出与责任分担。",
    },
    "租赁": {
        "label": "租赁",
        "retrieval_terms": ["租赁合同", "租金支付", "押金返还"],
        "clause_keywords": ["出租", "承租", "租金", "押金", "租赁"],
        "focus_rule_ids": ["R-OLD-CONTRACT-LAW", "R-UNILATERAL-DISCRETION", "R-TEMPLATE-BLANK", "R-ABSOLUTE-EXEMPTION"],
        "prompt_focus": "复核视角为承租方：租赁物与用途、租期与续租、租金押金、维修与返还责任是否清晰。",
        "review_focus": "重点核对租赁物与用途、租期与租金调整、押金退还条件、维修与改动责任、到期返还标准。",
        "basis": "《民法典》合同编租赁合同章；租赁场景的核心风险在租赁物返还、押金与维修责任。",
    },
    "建设工程": {
        "label": "建设工程",
        "retrieval_terms": ["建设工程施工合同", "工程款支付", "竣工验收"],
        "clause_keywords": ["发包人", "承包人", "工程款", "竣工验收", "质量保修"],
        "focus_rule_ids": ["R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为承包方：工程范围与工期、工程款支付节奏与结算、变更签证与竣工验收、质量保修责任是否清晰。",
        "review_focus": "重点核对工程范围与工期约定、工程款比例与支付条件、变更签证与结算依据、竣工验收与质量保修期、连带与挂靠条款。",
        "basis": "《民法典》合同编建设工程合同章与《建设工程质量管理条例》；建设工程场景的核心风险在工期与价款结算、变更签证与质量保修责任。",
    },
    "承揽": {
        "label": "承揽",
        "retrieval_terms": ["承揽合同", "工作成果交付", "报酬支付"],
        "clause_keywords": ["定作人", "承揽人", "工作成果", "原材料", "报酬"],
        "focus_rule_ids": ["R-UNILATERAL-DISCRETION", "R-ABSOLUTE-EXEMPTION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为承揽方：工作成果与交付标准、原材料与风险负担、报酬结算与验收是否可执行。",
        "review_focus": "重点核对工作成果与验收标准、原材料提供与风险转移、报酬支付与结算节点、留置与解除权约定。",
        "basis": "《民法典》合同编承揽合同章；承揽场景的核心风险在成果交付标准与原材料风险负担。",
    },
    "技术开发": {
        "label": "技术开发",
        "retrieval_terms": ["技术开发合同", "技术指标", "成果交付"],
        "clause_keywords": ["研究开发方", "技术指标", "里程碑", "知识产权", "成果交付"],
        "focus_rule_ids": ["R-UNILATERAL-DISCRETION", "R-ABSOLUTE-EXEMPTION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为委托方：技术指标与里程碑、失败风险与成果交付、知识产权归属与后续使用是否明确。",
        "review_focus": "重点核对技术指标与验收办法、里程碑与阶段性交付、研发失败的风险分担、知识产权归属与许可范围、技术秘密与保密义务。",
        "basis": "《民法典》合同编技术合同章与《反不正当竞争法》商业秘密条款；技术开发场景的核心风险在技术指标、失败风险与知识产权归属。",
    },
    "委托代理": {
        "label": "委托代理",
        "retrieval_terms": ["委托代理", "代理权限", "佣金结算"],
        "clause_keywords": ["委托人", "受托代理人", "代理权限", "转委托", "佣金"],
        "focus_rule_ids": ["R-UNILATERAL-DISCRETION", "R-ABSOLUTE-EXEMPTION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为委托人：代理权限范围与期限、越权与转委托的责任、佣金结算条件与纠纷承担是否清楚。",
        "review_focus": "重点核对代理事项与权限范围、代理期限与终止、越权与转委托的责任分配、佣金或费用结算条件、保密与利益冲突条款。",
        "basis": "《民法典》合同编委托合同章与代理制度相关规定；委托代理场景的核心风险在授权范围与责任归属。",
    },
    "运输物流": {
        "label": "运输物流",
        "retrieval_terms": ["货物运输", "运费结算", "货损责任"],
        "clause_keywords": ["托运人", "承运人", "运费", "货损", "装卸"],
        "focus_rule_ids": ["R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为托运人：运输路线与时限、货损灭失责任与理赔、运费结算与异常费用是否清晰。",
        "review_focus": "重点核对运输标的与路线时限、装卸责任与风险转移节点、货损灭失赔偿与免责上限、运费结算与滞期费、异常情形处理。",
        "basis": "《民法典》合同编运输合同章与《道路交通安全法》相关条款；运输物流场景的核心风险在货损责任与风险转移节点。",
    },
    "物业服务": {
        "label": "物业服务",
        "retrieval_terms": ["物业服务合同", "物业费收取", "业主大会"],
        "clause_keywords": ["物业服务人", "业主", "物业费", "服务标准", "业主大会"],
        "focus_rule_ids": ["R-UNILATERAL-DISCRETION", "R-ABSOLUTE-EXEMPTION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为业主：服务内容与标准、物业费计收与欠费处理、公共收益与退出机制是否清楚。",
        "review_focus": "重点核对服务项目与质量标准、物业费计收方式与调价程序、公共收益与维修资金使用、业主大会与解约退出机制。",
        "basis": "《民法典》合同编物业服务合同章与《物业管理条例》；物业服务场景的核心风险在服务标准、费用与退出机制。",
    },
    "借款融资": {
        "label": "借款融资",
        "retrieval_terms": ["借款合同", "利率约定", "担保"],
        "clause_keywords": ["借款人", "出借人", "利率", "还款", "担保"],
        "focus_rule_ids": ["R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION", "R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "复核视角为借款人：利率与费用、还款安排与提前到期、担保与增信责任是否在法定限度内。",
        "review_focus": "重点核对利率与综合费用是否超过司法保护上限、还款方式与提前到期条款、担保与增信安排、用途限制与违约责任、争议解决方式。",
        "basis": "《民法典》合同编借款合同章与《最高人民法院关于审理民间借贷案件适用法律若干问题的规定》；借款融资场景的核心风险在利率上限、担保与提前到期。",
    },
    SCENARIO_UNRESOLVED: {
        "label": SCENARIO_UNRESOLVED,
        "retrieval_terms": [],
        "clause_keywords": [],
        "focus_rule_ids": ["R-TEMPLATE-BLANK", "R-OLD-CONTRACT-LAW"],
        "prompt_focus": "场景未确定，提示词按通用合同审查给出，不做场景特化；不因未确定而省略复核。",
        "review_focus": "场景未确定：需人工确认合同类型后重跑，以获得对应的审查侧重。",
        "basis": "证据不足或审查方立场不明确时不做场景特化；宁可标注未确定，也不以猜测替代人工判断。",
    },
}


def allowed_scenario_labels(environment: dict | None = None) -> tuple[str, ...]:
    """Return the configurable business label set (never 其他 / 未确定).

    Reads CONTRACT_REVIEW_SCENARIO_LABELS (comma separated). Blank, malformed or
    forbidden-only configuration falls back to DEFAULT_SCENARIO_LABELS.
    """
    env = os.environ if environment is None else environment
    raw = str(env.get(ENV_SCENARIO_LABELS, "") or "")
    labels: list[str] = []
    for chunk in raw.split(","):
        item = chunk.strip()
        if not item or item in FORBIDDEN_LABELS or item in labels:
            continue
        labels.append(item)
    if not labels:
        return DEFAULT_SCENARIO_LABELS
    return tuple(labels)


def normalize_scenario_label(raw: Any, *, environment: dict | None = None) -> str | None:
    """Map an external label (manual choice or legacy type name) to a legal label.

    Returns None for anything that is not a legal scenario label; 「其他」never
    normalizes into a scenario.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    allowed = allowed_scenario_labels(environment)
    if text in allowed:
        return text
    mapped = LEGACY_TYPE_TO_SCENARIO.get(text)
    if mapped and mapped in allowed:
        return mapped
    return None


def policy_for(label: Any) -> dict[str, Any]:
    """Return the review policy of a scenario label (generic policy when unknown)."""
    key = str(label or "").strip()
    policy = POLICIES.get(key)
    if policy is None:
        result = dict(POLICIES[SCENARIO_UNRESOLVED])
        result["label"] = key or SCENARIO_UNRESOLVED
        result["review_focus"] = ("场景「%s」不在已配置的场景政策内，按通用政策审查；"
                                  "如需场景特化请先补齐政策或人工选择已知场景。" % result["label"])
        return result
    result = dict(policy)
    result["label"] = key
    result["retrieval_terms"] = list(policy.get("retrieval_terms", []))
    result["clause_keywords"] = list(policy.get("clause_keywords", []))
    result["focus_rule_ids"] = list(policy.get("focus_rule_ids", []))
    return result


def _split_title(text: str) -> tuple[str, str]:
    """Split the contract header line from the body (title = first non-empty line)."""
    lines = (text or "").splitlines()
    title = ""
    title_index = -1
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped:
            title = stripped[:80]
            title_index = index
            break
    body = "\n".join(line for index, line in enumerate(lines) if index != title_index)
    return title, body


def _effective_length(text: str) -> int:
    return len(re.sub(r"\s+", "", text or ""))


def _title_signal(label: str, title: str) -> str | None:
    """Return the longest matching title signal of a label (None when absent)."""
    best = None
    for signal in SCENARIO_SIGNALS[label]["title"]:
        if signal in title and (best is None or len(signal) > len(best)):
            best = signal
    return best


def _excluded_title_signal(title: str, allowed: tuple[str, ...]) -> tuple[str, str] | None:
    """Return (label, signal) when the title names a scenario outside the allowed set."""
    for label in SCENARIO_SIGNALS:
        if label in allowed:
            continue
        signal = _title_signal(label, title)
        if signal:
            return label, signal
    return None


def _score(title: str, body: str, labels: tuple[str, ...] | None = None
           ) -> tuple[dict[str, float], dict[str, list[dict]], dict[str, str]]:
    """Deterministic evidence scoring per scenario label.

    Only the labels in ``labels`` (the configured allow-list) are scored, so a
    deployment that narrows CONTRACT_REVIEW_SCENARIO_LABELS can never receive a
    prediction outside that set. Labels without signal definitions score 0.
    """
    scored_labels = tuple(SCENARIO_SIGNALS) if labels is None else tuple(labels)
    scores: dict[str, float] = {}
    evidences: dict[str, list[dict]] = {}
    title_signals: dict[str, str] = {}
    for label in scored_labels:
        spec = SCENARIO_SIGNALS.get(label)
        if spec is None:
            scores[label] = 0.0
            evidences[label] = []
            continue
        items: list[dict] = []
        score = 0.0
        title_signal = _title_signal(label, title)
        if title_signal:
            title_signals[label] = title_signal
            score += TITLE_WEIGHT
            items.append({"signal": title_signal, "source": "标题行", "weight": TITLE_WEIGHT})
        stance_signal = None
        for pattern in spec["stance"]:
            match = re.search(pattern, body)
            if match:
                stance_signal = match.group(0)
                break
        if stance_signal:
            score += STANCE_WEIGHT
            items.append({"signal": stance_signal, "source": "正文立场词", "weight": STANCE_WEIGHT})
        for signal in spec["topic"]:
            if signal in body:
                score += TOPIC_WEIGHT
                items.append({"signal": signal, "source": "正文主题词", "weight": TOPIC_WEIGHT})
        scores[label] = score
        evidences[label] = items
    return scores, evidences, title_signals


def classify_scenario(text: str, *, override: Any = None, source_override: Any = "",
                      environment: dict | None = None) -> dict[str, Any]:
    """Classify a contract into a scenario label with evidence, confidence and refusal.

    Priority: manual selection > source-side classification > deterministic text
    evidence. Uncertain or conflicting input resolves to 「未确定」 instead of
    guessing; the original source category is never overwritten here.
    """
    body_text = str(text or "")
    notes: list[str] = []

    manual = normalize_scenario_label(override, environment=environment)
    if manual:
        return {
            "label": manual,
            "method": "manual_selection",
            "confidence": 1.0,
            "evidence": [{"signal": "人工指定", "source": "人工选择", "weight": 1.0}],
            "reason": "人工指定场景，按该场景的审查政策执行；场景只决定审查侧重，不替代合规判断。",
            "policy": policy_for(manual),
        }
    if override:
        notes.append("人工指定的场景标签不在允许集合内，已忽略。")

    sourced = normalize_scenario_label(source_override, environment=environment)
    if sourced:
        return {
            "label": sourced,
            "method": "source_classification_override",
            "confidence": 0.9,
            "evidence": [{"signal": str(source_override).strip(), "source": "来源侧已有人工分类",
                          "weight": 1.0}],
            "reason": "采用来源侧已有分类结果（来源侧已人工复核），本次未重新做文本判定。",
            "policy": policy_for(sourced),
        }

    title, body = _split_title(body_text)
    effective = _effective_length(body_text)
    allowed = allowed_scenario_labels(environment)
    scores, evidences, title_signals = _score(title, body, allowed)
    excluded = _excluded_title_signal(title, allowed)
    if excluded:
        notes.append("标题指向「%s」，该标签不在当前允许的场景集合内，未采用。" % excluded[0])
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    best_label, best_score = ranked[0]
    second_label, second_score = (ranked[1] if len(ranked) > 1 else ("", 0.0))
    separation = (best_score - second_score) / best_score if best_score > 0 else 0.0

    def unresolved(reason: str, confidence: float = 0.0) -> dict[str, Any]:
        items: list[dict] = []
        for label, _value in ranked:
            if scores[label] <= 0:
                continue
            items.extend(evidences[label])
        prefix = "".join(note + " " for note in notes)
        return {
            "label": SCENARIO_UNRESOLVED,
            "method": "unresolved",
            "confidence": round(max(0.0, min(0.3, confidence)), 4),
            "evidence": items[:MAX_EVIDENCE],
            "reason": prefix + reason,
            "policy": policy_for(SCENARIO_UNRESOLVED),
        }

    excluded_labels: set[str] = set()
    if len(title_signals) > 1:
        # 更具体的标题信号优先：若某标签命中的信号被另一个标签命中的更长信号包含
        # （例如「服务合同」被「物业服务合同」包含、「合作协议」被「技术合作协议」包含），
        # 泛化标签不参与本轮竞争，也不作为区分度对比的对手。
        for label_a, signal_a in title_signals.items():
            for label_b, signal_b in title_signals.items():
                if label_a == label_b:
                    continue
                if signal_a != signal_b and signal_a in signal_b and len(signal_a) < len(signal_b):
                    excluded_labels.add(label_a)
        specific = {label: signal for label, signal in title_signals.items()
                    if label not in excluded_labels}
        if len(specific) == 1:
            chosen_signal_label = next(iter(specific))
            notes.append("标题命中更具体的场景「%s」，泛化信号「%s」不参与竞争。"
                         % (chosen_signal_label, "、".join(sorted(excluded_labels))))
            title_signals = specific
        else:
            pool = specific or title_signals
            return unresolved("标题同时命中多个场景（%s），无法确定唯一场景，拒绝硬分。"
                              % "、".join(sorted(pool)))
    if effective < MIN_TEXT_CHARACTERS and not title_signals:
        return unresolved("正文有效字符仅 %d 个且标题未标明场景，证据不足，拒绝硬分。" % effective)

    buyer_stance = "采购" in allowed and any(
        re.search(pattern, body) for pattern in SCENARIO_SIGNALS["采购"]["stance"])
    seller_stance = "销售" in allowed and any(
        re.search(pattern, body) for pattern in SCENARIO_SIGNALS["销售"]["stance"])
    if buyer_stance and seller_stance and not title_signals:
        return unresolved("同时出现采购方与销售方立场词，审查方立场不明确，拒绝硬分。")

    if title_signals:
        chosen = next(iter(title_signals))
        chosen_score = scores[chosen]
        rivals = sorted(((label, value) for label, value in scores.items()
                         if label != chosen and label not in excluded_labels),
                        key=lambda item: (-item[1], item[0]))
        second_score = rivals[0][1] if rivals else 0.0
        second_label = rivals[0][0] if rivals else ""
        separation = ((chosen_score - second_score) / chosen_score) if chosen_score > 0 else 0.0
        if separation < MIN_SEPARATION:
            return unresolved("标题指向「%s」，但正文「%s」证据接近，无法区分，拒绝硬分。"
                              % (chosen, second_label))
        strength = min(1.0, chosen_score / (2 * TITLE_WEIGHT))
        confidence = min(0.97, 0.6 * separation + 0.4 * strength)
        reason = "标题命中「%s」，判定为「%s」场景。" % (title_signals[chosen], chosen)
        if second_score > 0:
            reason += "正文另有「%s」相关证据，区分度 %.2f。" % (second_label, separation)
        prefix = "".join(note + " " for note in notes)
        return {
            "label": chosen,
            "method": "text_evidence_v1",
            "confidence": round(confidence, 4),
            "evidence": evidences[chosen][:MAX_EVIDENCE],
            "reason": prefix + reason,
            "policy": policy_for(chosen),
        }

    if best_score < MIN_SCORE:
        return unresolved("最高得分 %.1f 低于阈值 %.1f，未命中足够场景证据，拒绝硬分。"
                          % (best_score, MIN_SCORE))
    if separation < MIN_SEPARATION:
        return unresolved("「%s」（%.1f）与「%s」（%.1f）得分接近，无法区分，拒绝硬分。"
                          % (best_label, best_score, second_label, second_score))
    strength = min(1.0, best_score / (2 * TITLE_WEIGHT))
    confidence = min(0.97, 0.6 * separation + 0.4 * strength)
    prefix = "".join(note + " " for note in notes)
    return {
        "label": best_label,
        "method": "text_evidence_v1",
        "confidence": round(confidence, 4),
        "evidence": evidences[best_label][:MAX_EVIDENCE],
        "reason": prefix + "正文证据支持「%s」场景（得分 %.1f，区分度 %.2f）。"
                  % (best_label, best_score, separation),
        "policy": policy_for(best_label),
    }
