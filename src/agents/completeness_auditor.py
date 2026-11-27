"""合同必备条款完备性检查专家节点（按 13 类合同场景匹配商事必备条款清单）。"""
from __future__ import annotations

import re
from typing import Any

from .scenario import SCENARIO_UNRESOLVED, classify_scenario
from .state import AgentState


def _item(key: str, label: str, patterns: tuple[str, ...], risk_hint: str, suggestion: str) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "patterns": patterns,
        "risk_hint": risk_hint,
        "suggestion": suggestion,
    }


_PRICE_PAYMENT = _item(
    "price_payment",
    "价款/费用与支付节点",
    (r"(?:价款|价格|费用|报酬|金额|租金|佣金|服务费|工程款|运费|物业费|借款本金).{0,30}(?:支付|付款|结算|发票|账户)",
     r"(?:支付|付款|结算).{0,20}(?:价款|费用|报酬|金额|款项)"),
    "缺少清晰的金额口径、支付节点或发票开具约定，履行阶段易发生对账争议。",
    "补充计价方式、分期付款节点、付款期限及发票开具要求。",
)
_DELIVERY_ACCEPTANCE = _item(
    "delivery_acceptance",
    "交付与验收标准/期限",
    (r"(?:交付|交货|提供服务|验收|竣工).{0,25}(?:期限|时间|标准|异议期|视为合格|验收单)",),
    "未约定明确验收期限与异议期时，付款方可能无限期拖延验收并拒付尾款。",
    "明确交付时点、验收书面异议期，以及逾期未提出异议视为验收合格的兜底条款。",
)
_LIABILITY_CAP = _item(
    "liability_breach",
    "违约责任与赔付上限",
    (r"(?:违约责任|违约金|赔偿损失|赔付上限)",),
    "未约定违约责任归责或赔付上限时，守约方索赔缺乏依据，违约方亦可能承担无上限责任。",
    "分别明确双方违约情形下的违约金比例、损失赔偿范围及合理赔付上限。",
)
_DISPUTE = _item(
    "dispute_resolution",
    "争议解决与管辖法院/仲裁",
    (r"(?:争议解决|管辖|仲裁委员会|人民法院|诉讼|仲裁)",),
    "缺少管辖约定在发生纠纷时将增加管辖权异议程序成本，甚至被迫赴对方所在地应诉。",
    "明确写明由我方所在地或合同履行地有管辖权的人民法院诉讼，或约定具体仲裁机构。",
)
_TERMINATION = _item(
    "termination_notice",
    "解除/终止条件与通知程序",
    (r"(?:解除本?合同|终止本?合同|书面通知.{0,12}(?:解除|终止)|提前.{0,10}通知)",),
    "未明确约定解除条件与提前通知期限，发生严重违约或合作变化时难以依法解约止损。",
    "补充可单方解除的根本违约情形、提前书面通知期限及解约后的清算退费安排。",
)
_IP_OWNERSHIP = _item(
    "ip_ownership",
    "知识产权与既有成果归属",
    (r"(?:知识产权|著作权|专利权|商标权|成果归属|职务发明|源代码)",),
    "委托研发或定制成果未明确归属与既有背景知识产权边界，极易引发权属纠纷。",
    "区分背景知识产权与新产生工作成果的归属，并明确交付物及源码使用授权范围。",
)
_CONFIDENTIALITY = _item(
    "confidentiality",
    "保密义务与商业秘密",
    (r"(?:保密|商业秘密|技术秘密|保密期限|不得向第三方披露)",),
    "涉及报价、技术方案或客户数据时未设保密条款，泄密后难以主张违约救济。",
    "补充保密信息范围、保密期限及泄密后的违约赔偿责任。",
)
_QUALITY_WARRANTY = _item(
    "quality_warranty",
    "质量标准与质保/售后",
    (r"(?:质量标准|国家标准|行业标准|质保期|质量保证期|质量保修期|售后|缺陷责任)",),
    "缺少质量参照标准与质保期限，交付后出现瑕疵时难定维修或退换责任。",
    "写明执行的质量标准、质保期限、响应时间及质保期内免费维修/更换义务。",
)

SCENARIO_CHECKLISTS: dict[str, tuple[dict[str, Any], ...]] = {
    "销售": (
        _PRICE_PAYMENT,
        _DELIVERY_ACCEPTANCE,
        _QUALITY_WARRANTY,
        _LIABILITY_CAP,
        _TERMINATION,
        _DISPUTE,
    ),
    "采购": (
        _PRICE_PAYMENT,
        _DELIVERY_ACCEPTANCE,
        _QUALITY_WARRANTY,
        _LIABILITY_CAP,
        _TERMINATION,
        _DISPUTE,
    ),
    "服务": (
        _item("service_scope", "服务范围与考核标准", (r"(?:服务内容|服务范围|服务标准|SLA|响应时间|考核)",), "服务范围边界不清易引起需求蔓延或验收扯皮。", "在正文或附件清单写明服务边界、服务级别指标（SLA）及变更计价规则。"),
        _PRICE_PAYMENT,
        _DELIVERY_ACCEPTANCE,
        _CONFIDENTIALITY,
        _LIABILITY_CAP,
        _DISPUTE,
    ),
    "雇佣": (
        _item("job_duty", "工作岗位与地点/工时", (r"(?:岗位|工作内容|工作地点|工时制度|标准工时|考勤)",), "岗位、地点或工时界定模糊易在调岗、加班认定中引发劳动仲裁。", "写明岗位职责、工作地点变更条件与合法工时制度。"),
        _item("wage_social", "劳动报酬与社保缴纳", (r"(?:工资|薪资|劳动报酬|发薪|社会保险|公积金)",), "未明确工资构成、发薪日与社保基数易形成欠薪或违法用工风险。", "明确基本工资、绩效口径、发薪日期及依法缴纳社保公积金约定。"),
        _item("probation", "试用期与录用条件", (r"(?:试用期|录用条件|转正)",), "试用期期限或录用条件未量化时，试用期解除劳动关系往往被判违法。", "明确合规的试用期长度及可量化核验的岗位录用条件。"),
        _TERMINATION,
        _CONFIDENTIALITY,
        _DISPUTE,
    ),
    "合作": (
        _item("coop_split", "合作分工与投入/收益分配", (r"(?:分工|各自职责|出资|收益分配|利润分成|结算)",), "分工边界与收益分配机制缺位，会导致合作推进停滞和分账争议。", "明确各方资源投入清单、职责边界及收益结算周期与比例。"),
        _IP_OWNERSHIP,
        _CONFIDENTIALITY,
        _LIABILITY_CAP,
        _item("coop_exit", "退出与项目清算机制", (r"(?:退出|清算|终止|散伙|交接)",), "未约定中途退出条件与遗留资产清算办法，项目终止时风险难分割。", "补充退出触发条件、交接清单及未完结业务清算程序。"),
        _DISPUTE,
    ),
    "租赁": (
        _item("lease_object", "租赁标的与用途/交付状态", (r"(?:租赁物|房屋|场地|坐落|面积|用途|交付状态)",), "租赁物物理边界或法定用途约定不清，可能影响备案或引发拆改争议。", "写明地址面积、允许用途、权属证明编号及交付设施清单。"),
        _item("lease_term_rent", "租期、租金与递增/发票", (r"(?:租赁期限|租期|免租期|租金|押一付)",), "租期起算、免租期与租金调整方式缺失易在续约及退租结算时扯皮。", "写明租赁起止日、租金支付周期、是否含税及调整机制。"),
        _item("deposit_repair", "押金退还与维修责任划分", (r"(?:押金|保证金|退还|自然损耗|维修)",), "未划分主体结构与日常耗损维修责任或未限期退押金，退租极易扯皮。", "明确正常损耗免责、双方维修边界及退租验收后押金无息退还时限。"),
        _LIABILITY_CAP,
        _TERMINATION,
        _DISPUTE,
    ),
    "建设工程": (
        _item("project_scope", "工程范围、工期与开工竣工节点", (r"(?:工程范围|施工范围|工期|开工日期|竣工日期|顺延)",), "工期节点与不可抗力/甲方原因顺延条件不清，承包方易背负巨额逾期违约金。", "明确绝对工期日历天数、关键节点及发包方原因导致停工的工期顺延规则。"),
        _PRICE_PAYMENT,
        _item("change_visa", "工程变更与现场签证结算", (r"(?:工程变更|设计变更|现场签证|增减|结算)",), "变更签证无确认时限与计价规则，竣工结算极易出现巨额核减争议。", "约定变更签证申报与发包人答复期限、逾期未复视为认可及计价依据。"),
        _item("completion_warranty", "竣工验收与质量保修期/质保金", (r"(?:竣工验收|质量保修期|缺陷责任期|质保金|工程质量)",), "缺少保修期起算点与质保金返还期限约定，尾款长期难以收回。", "明确竣工验收程序、缺陷责任期长度及期满无质量问题返还质保金时限。"),
        _LIABILITY_CAP,
        _DISPUTE,
    ),
    "承揽": (
        _item("work_materials", "工作成果要求与原材料提供/风险", (r"(?:工作成果|定作|加工|原材料|材料|图纸|风险负担)",), "原材料检验责任与损毁灭失风险负担不明确，事故后双方互相推诿。", "明确材料提供方、入场检验期限及在途/加工期间损毁风险承担方。"),
        _PRICE_PAYMENT,
        _DELIVERY_ACCEPTANCE,
        _IP_OWNERSHIP,
        _LIABILITY_CAP,
        _DISPUTE,
    ),
    "技术开发": (
        _item("tech_milestones", "技术指标、里程碑与失败风险分担", (r"(?:技术指标|技术参数|里程碑|阶段性|研发失败|风险承担)",), "技术验收缺乏客观量化指标且未约定技术不可行时的风险承担方，极易引发全额退款纠纷。", "在附件写明可量化性能指标、分阶段交付里程碑，以及遵循《民法典》的风险责任分配原则。"),
        _PRICE_PAYMENT,
        _DELIVERY_ACCEPTANCE,
        _IP_OWNERSHIP,
        _CONFIDENTIALITY,
        _DISPUTE,
    ),
    "委托代理": (
        _item("agency_authority", "代理权限范围与禁止/允许转委托", (r"(?:代理权限|授权范围|特别授权|转委托|越权)",), "代理权限与转委托界限不明，受托人越权签约可能导致委托人对外担责。", "列明一般/特别授权事项清单及书面同意转委托的条件。"),
        _item("agency_term", "代理期限与随时解除清算", (r"(?:代理期限|委托期限|撤销委托|解除|工作交接)",), "代理期与终止后交接清算程序缺失，可能造成业务脱节或报酬争议。", "写明授权起止日期、解约后在手事项交接期限与阶段费用结算规则。"),
        _PRICE_PAYMENT,
        _CONFIDENTIALITY,
        _LIABILITY_CAP,
        _DISPUTE,
    ),
    "运输物流": (
        _item("cargo_route", "货物明细、路线与时限", (r"(?:货物|托运|起运地|目的地|运输路线|运达期限|装卸)",), "装卸责任人、交接单据和运达时限缺失会导致到货延误和短少无据可查。", "写明起运与交货地点、装卸义务方、回单签收规范及在途时限。"),
        _item("cargo_liability", "货损灭失赔偿与保价/免责", (r"(?:货损|毁损|灭失|保价|理赔|赔偿)",), "货损赔偿基数与保价声明缺失，易出现高货值低赔或全额扯皮。", "明确未保价与保价情形下的赔付计算基数及合理免责边界。"),
        _PRICE_PAYMENT,
        _LIABILITY_CAP,
        _DISPUTE,
    ),
    "物业服务": (
        _item("property_scope", "物业服务项目与质量考核", (r"(?:物业服务|保洁|安保|秩序维护|绿化|设施维护|服务标准)",), "服务频次和标准缺失使业主无法监督质量，进而诱发拒交物业费矛盾。", "列出清洁、安保、工程维保频次及可考核的质量标准。"),
        _item("property_fee", "物业费计收、公共收益与维修资金", (r"(?:物业费|收费标准|公共收益|共有部分|专项维修资金|调价)",), "共有部分公共收益归属不清与物业费调价程序欠缺是物业纠纷核心。", "明确物业费计费单价、电梯广告等公共收益分成比例与信息公示周期。"),
        _TERMINATION,
        _LIABILITY_CAP,
        _DISPUTE,
    ),
    "借款融资": (
        _item("loan_principal_rate", "借款本金、利率与放款前提", (r"(?:本金|借款金额|利率|年化|利息|放款)",), "利息口径未写明年化利率（LPR/法定上限参考）或放款前提模糊易触发合规与计息争议。", "写明借款本金币种、年化利率计算基础及放款前必须满足的担保/文件条件。"),
        _item("repayment_schedule", "还款期限、方式与提前还款", (r"(?:还款|归还|分期|到期日|提前还款|违约金)",), "还款方式与提前还款手续费约定不明容易引起计息及罚息分歧。", "明确还本付息计划表、收款账户及是否允许提前还款及费用口径。"),
        _item("guarantee_security", "担保方式与加速到期条款", (r"(?:担保|保证|抵押|质押|加速到期|宣布提前到期)",), "缺少担保落实与风险触发加速到期条款，借款人信用恶化时难及时保全债权。", "写明担保人/担保物详情、登记义务及触发提前到期收回贷款的明确情形。"),
        _LIABILITY_CAP,
        _DISPUTE,
    ),
    "通用": (
        _PRICE_PAYMENT,
        _DELIVERY_ACCEPTANCE,
        _LIABILITY_CAP,
        _TERMINATION,
        _DISPUTE,
    ),
}


def _find_evidence(text: str, patterns: tuple[str, ...] | str) -> dict[str, Any] | None:
    """在原文中定位满足任一条检查模式的紧凑证据片段（附偏移）。"""
    if isinstance(patterns, str):
        patterns = (patterns,)
    best: re.Match[str] | None = None
    for raw_pat in patterns:
        match = re.search(raw_pat, text, flags=re.IGNORECASE | re.DOTALL)
        if match and (best is None or match.start() < best.start()):
            best = match
    if best is None:
        return None
    left = max(0, text.rfind("\n", 0, best.start()) + 1)
    right_nl = text.find("\n", best.end())
    right = right_nl if right_nl != -1 else len(text)
    if right - left > 120:
        left = max(0, best.start() - 20)
        right = min(len(text), best.end() + 45)
    excerpt = text[left:right].strip()
    return {
        "evidence": excerpt,
        "start_offset": best.start(),
        "end_offset": best.end(),
    }


def audit_completeness(text: str, scenario: str = "") -> dict[str, Any]:
    """按给定合同场景执行必备条款缺失扫描（只产出复核线索，不作法律效力认定）。"""
    if not isinstance(text, str) or not text.strip():
        return {
            "status": "skipped",
            "scenario": scenario or SCENARIO_UNRESOLVED,
            "total_items": 0,
            "present_count": 0,
            "missing_count": 0,
            "coverage_ratio": None,
            "items": [],
            "missing_labels": [],
            "summary": "正文为空，未执行必备条款完备性检查。",
            "message": "正文为空，跳过完备性检查。",
        }
    checklist_key = scenario if scenario in SCENARIO_CHECKLISTS else "通用"
    checklist = SCENARIO_CHECKLISTS[checklist_key]
    items: list[dict[str, Any]] = []
    present_count = 0
    missing_labels: list[str] = []
    for entry in checklist:
        hit = _find_evidence(text, entry["patterns"])
        if hit is not None:
            present_count += 1
            items.append({
                "key": entry["key"],
                "label": entry["label"],
                "status": "present",
                "evidence": hit["evidence"],
                "start_offset": hit["start_offset"],
                "end_offset": hit["end_offset"],
                "risk_hint": "",
                "suggestion": "",
            })
        else:
            missing_labels.append(entry["label"])
            items.append({
                "key": entry["key"],
                "label": entry["label"],
                "status": "missing",
                "evidence": "",
                "start_offset": None,
                "end_offset": None,
                "risk_hint": entry["risk_hint"],
                "suggestion": entry["suggestion"],
            })
    total = len(checklist)
    missing_count = total - present_count
    ratio = round(present_count / total, 4) if total else None
    summary = (
        f"按「{checklist_key}」场景核对 {total} 项必备条款：检出 {present_count} 项，"
        f"缺失 {missing_count} 项" + (f"（建议人工核对：{'、'.join(missing_labels)}）。" if missing_labels else "。")
    )
    return {
        "status": "success",
        "scenario": checklist_key,
        "total_items": total,
        "present_count": present_count,
        "missing_count": missing_count,
        "coverage_ratio": ratio,
        "items": items,
        "missing_labels": missing_labels,
        "summary": summary,
        "message": summary,
    }


def completeness_auditor(state: AgentState) -> dict[str, Any]:
    """LangGraph 专家节点：审查合同必备条款完备性并提示潜在漏项。"""
    extraction = state.get("extraction_result") or {}
    if extraction.get("status") == "error" or (extraction.get("template_blank") or {}).get("is_mostly_blank"):
        skipped = {
            "status": "skipped",
            "scenario": state.get("scenario") or SCENARIO_UNRESOLVED,
            "total_items": 0,
            "present_count": 0,
            "missing_count": 0,
            "coverage_ratio": None,
            "items": [],
            "missing_labels": [],
            "summary": "空白模板或条款抽取失败，已跳过完备性检查。",
            "message": "空白模板或条款抽取失败，跳过完备性检查。",
        }
        return {"completeness_result": skipped, "events": ["completeness_auditor"]}
    scenario = str(state.get("scenario") or "").strip()
    text_body = state.get("text") or ""
    if not scenario and text_body.strip():
        source_type = ""
        override = state.get("classification_override")
        if isinstance(override, dict) and override.get("type"):
            source_type = str(override.get("type")).strip()
        scenario = str(
            classify_scenario(
                text_body,
                override=str(state.get("scenario_override") or ""),
                source_override=source_type,
            ).get("label")
            or ""
        ).strip()
    result = audit_completeness(text_body, scenario)
    return {"completeness_result": result, "events": ["completeness_auditor"]}
