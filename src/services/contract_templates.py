"""标准商事合同范本生成器（内置 5 套低风险规范范本，纯离线生成预览/.docx/送审文本）。"""

from __future__ import annotations

import html
from io import BytesIO
from typing import Any

from docx import Document

from src.services.review import ReviewError


BUILTIN_CONTRACT_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "id": "tpl-saas-procurement",
        "name": "软件 / SaaS 服务采购标准合同",
        "scenario": "采购",
        "description": "条款权责对等，明确可用性 SLA、数据归属甲方、双向违约赔偿上限与验收付款节点。",
        "default_amount": "人民币240,000元（含税）",
        "default_duration": "自生效之日起 12 个月",
        "default_payment": "验收上线后 15 个工作日内支付首款 50%，满半年无异议后支付 30%，服务期满验收合格支付尾款 20%。",
        "default_forum": "合同签订地有管辖权的人民法院",
        "body": """软件与 SaaS 云服务采购合同

甲方（采购方）：{party_a}
乙方（服务方）：{party_b}

依据《中华人民共和国民法典》及相关法律法规，甲乙双方经友好协商一致，就乙方向甲方提供软件与云服务事宜订立本合同：

第一条 服务内容与验收标准
1. 乙方向甲方提供标准软件许可、云平台订阅及运维支持服务，服务可用性承诺不低于 99.9%。
2. 乙方完成系统部署及初始化配置后，应当提交测试交付报告；甲方在收到交付通知后 10 个工作日内组织验收。

第二条 合同金额与付款方式
1. 本合同含税总价为 {amount}。
2. 付款节点：{payment_terms} 乙方在每次收款前应向甲方开具等额合法增值税专用发票。

第三条 合同期限
本合同履行期限为 {duration}。期满前 30 日内双方协商一致可续签书面协议，不作默示自动续期扣费。

第四条 知识产权与数据安全
1. 甲方业务数据及使用过程中生成的全部成果归甲方所有，乙方不得将甲方非公开数据用于其他商业用途或向第三方披露。
2. 乙方保证其交付软件不侵犯任何第三方知识产权。

第五条 违约责任与解除条件
1. 任何一方违约造成对方直接损失的，应当承担相应赔偿责任；除故意或重大过失外，各方累计赔偿总额以本合同总价为上限，双方承担对等违约责任。
2. 任一方发生实质性违约且经书面催告后 15 个工作日内未纠正的，守约方有权书面通知解除本合同。

第六条 不可抗力与争议解决
1. 因自然灾害等不可抗力导致合同无法履行的，受影响方应及时书面通知对方，并在合理期限内免除相应迟延责任。
2. 因履行本合同发生的争议，双方协商不成的，提交 {dispute_forum} 诉讼解决。
{extra_block}""",
    },
    {
        "id": "tpl-tech-dev",
        "name": "委托技术开发标准合同",
        "scenario": "技术开发",
        "description": "明确需求确认、里程碑交付验收、定制源代码归属、质保缺陷免费修复期与对等违约责任。",
        "default_amount": "人民币480,000元（含税）",
        "default_duration": "180 个自然日",
        "default_payment": "签订后付 30%，完成联调交付付 40%，终验合格并移交源码后付 30%。",
        "default_forum": "原告所在地有管辖权的人民法院",
        "body": """委托技术开发合同

甲方（委托方）：{party_a}
乙方（开发方）：{party_b}

第一条 开发标的与交付成果
乙方向甲方定制开发约定软件系统，并在终验时交付完整可编译源代码、技术文档及测试报告。

第二条 开发费用与支付节点
1. 本合同研发总价为 {amount}。
2. 付款方式：{payment_terms}

第三条 期限与验收
1. 本项目总开发周期为 {duration}。
2. 甲方收到阶段或终验申请后 10 个工作日内反馈验收意见；出现缺陷由乙方免费修改直至符合需求规格说明书要求。

第四条 知识产权归属
基于本项目专属定制生成的软件成果及衍生代码知识产权归甲方所有；乙方原有通用底层工具保留原权利但授予甲方在项目范围内的永久免费使用许可。

第五条 质保与违约责任
1. 终验合格后乙方提供 12 个月免费缺陷修复质保期。
2. 任一方无正当理由逾期履行义务超过 30 日的，守约方有权解除合同并按直接损失主张赔偿；任何一方的违约赔偿责任对等适用上限约定。

第六条 争议解决
双方协商不成的，依法向 {dispute_forum} 起诉解决。
{extra_block}""",
    },
    {
        "id": "tpl-goods-purchase",
        "name": "通用货物采购标准合同",
        "scenario": "采购",
        "description": "含交货地点、质量标准、开箱检验异议期、质量保证金与对等逾期违约约定。",
        "default_amount": "人民币150,000元（含税）",
        "default_duration": "自签订之日起至质保期届满（12 个月）",
        "default_payment": "货到初验合格付 60%，安装调试终验合格付 30%，质保期满无质量问题付清剩余 10% 尾款。",
        "default_forum": "甲方所在地有管辖权的人民法院",
        "body": """货物买卖采购合同

甲方（买受人）：{party_a}
乙方（出卖人）：{party_b}

第一条 货物质量标准与交付
1. 乙方交付货物应符合国家强制标准及双方确认的技术规格书，随货附带出厂检验合格证明。
2. 甲方收货后 7 个工作日内开展外观与数量初验，发现瑕疵及时书面通知乙方调换或补齐。

第二条 货款与结算方式
1. 合同含税总价为 {amount}。
2. 付款安排：{payment_terms}

第三条 履行期限与质保义务
本合同有效期为 {duration}。质保期内如货物出现非因甲方不当操作导致的质量故障，乙方应当在接到通知后 48 小时内响应并负责免费维修或更换。

第四条 违约责任与争议管辖
1. 任一方逾期交货或逾期付款的，违约方应按违约部分货款对应合理比例向守约方支付违约金，双方违约责任标准一致。
2. 合同争议协商不成的，提交 {dispute_forum} 依法解决。
{extra_block}""",
    },
    {
        "id": "tpl-mutual-nda",
        "name": "双向商业保密协议（NDA）",
        "scenario": "合作",
        "description": "严格双向对等约束披露方与接收方责任、明确保密例外情形及违约救济程序。",
        "default_amount": "不涉及直接对价（保密协议）",
        "default_duration": "合作期间及结束后 3 年",
        "default_payment": "本协议不单独产生付款义务，具体商务项目另行签署主协议约定。",
        "default_forum": "被告所在地有管辖权的人民法院",
        "body": """双向商业保密协议

甲方：{party_a}
乙方：{party_b}

鉴于甲乙双方拟就潜在业务合作进行接洽评估，双方可能相互披露保密信息，特订立本协议：

第一条 保密信息范围与例外
1. 任意一方向另一方披露的明确标注“保密”的技术方案、客户资料、定价及未公开经营数据，均属保密信息。
2. 已为公众所知悉、接收方独立开发获得或依法被司法机关强制要求披露的信息，不适用保密限制。

第二条 保密期限与对等义务
1. 本协议保密义务期限为 {duration}。本协议涉及参考交易预算基准为 {amount}（如适用）；{payment_terms}
2. 接收方应采取不低于保护自身同类信息的合理措施保管对方资料，仅限于合作评估目的在必要知悉人员范围内使用。

第三条 资料返还与违约救济
1. 合作终止或披露方书面要求时，接收方应在 10 个工作日内返还或销毁全部保密载体并出具书面确认。
2. 任一方违反本协议约定给对方造成实际经济损失的，应承担赔偿责任，守约方亦有权申请禁令停止侵害。

第四条 争议解决
因本协议引起的一切争议，由双方友好协商解决；协商不成的，向 {dispute_forum} 提起诉讼。
{extra_block}""",
    },
    {
        "id": "tpl-consulting",
        "name": "专业咨询与顾问服务协议",
        "scenario": "服务",
        "description": "约定服务成果交付清单、工作量确认方式、独立顾问关系与双向提前解约通知机制。",
        "default_amount": "人民币120,000元（含税）",
        "default_duration": "6 个月",
        "default_payment": "按季度考核提交阶段报告并确认后 15 个工作日内等额支付。",
        "default_forum": "北京仲裁委员会",
        "body": """专业咨询服务协议

甲方（委托方）：{party_a}
乙方（受托方）：{party_b}

第一条 服务范围与成果交付
乙方向甲方提供专项管理咨询与合规评估服务，并按约定进度提交书面咨询方案与评审纪要。

第二条 服务费及付款条件
1. 服务费总额为 {amount}。
2. 结算节点：{payment_terms}

第三条 服务期限与通知解除
1. 本协议服务期限为 {duration}。
2. 任一方因客观情况变更需提前终止本协议的，应当提前 15 日书面通知对方，并按乙方实际已完成且经甲方书面确认的工作成果据实结算。

第四条 保密与违约责任
1. 双方对履行本协议过程中知悉的对方商业秘密负有双向保密义务。
2. 任一方违反合同约定义务的，应当在书面通知期限内纠正并就实际直接损失承担对等赔偿责任。

第五条 争议解决
凡因本协议引发的争议，双方协商不成的，提交 {dispute_forum} 按其现行有效规则裁决。
{extra_block}""",
    },
)


def list_contract_templates() -> list[dict[str, Any]]:
    """返回供前端展示的标准范本摘要清单。"""
    return [
        {
            "id": tpl["id"],
            "name": tpl["name"],
            "scenario": tpl["scenario"],
            "description": tpl["description"],
            "default_amount": tpl["default_amount"],
            "default_duration": tpl["default_duration"],
            "default_payment": tpl["default_payment"],
            "default_forum": tpl["default_forum"],
        }
        for tpl in BUILTIN_CONTRACT_TEMPLATES
    ]


def render_contract_template(template_id: str, fields: dict[str, Any] | None = None) -> dict[str, Any]:
    """根据用户填写的商业要素渲染标准合同正文与 HTML 预览。"""
    tid = str(template_id or "").strip()
    tpl = next((item for item in BUILTIN_CONTRACT_TEMPLATES if item["id"] == tid), None)
    if tpl is None:
        raise ReviewError(404, "template_not_found", "未找到指定标准合同范本。")

    data = fields or {}
    party_a = str(data.get("party_a") or "").strip() or "甲方科技有限公司"
    party_b = str(data.get("party_b") or "").strip() or "乙方服务有限公司"
    amount = str(data.get("amount") or "").strip() or tpl["default_amount"]
    duration = str(data.get("duration") or "").strip() or tpl["default_duration"]
    payment_terms = str(data.get("payment_terms") or "").strip() or tpl["default_payment"]
    dispute_forum = str(data.get("dispute_forum") or "").strip() or tpl["default_forum"]
    extra_terms = str(data.get("extra_terms") or "").strip()
    extra_block = f"\n第七条 特别约定补充\n{extra_terms}\n" if extra_terms else ""

    text = tpl["body"].format(
        party_a=party_a,
        party_b=party_b,
        amount=amount,
        duration=duration,
        payment_terms=payment_terms,
        dispute_forum=dispute_forum,
        extra_block=extra_block,
    ).strip()

    safe_name = f"{tpl['name']}-{party_a}-{party_b}".replace("/", "_").replace("\\", "_")[:60] + ".txt"
    preview_html = (
        '<div class="od-template-preview" data-testid="upload-tpl-preview">'
        f'<div class="od-panel-head"><h3>{html.escape(tpl["name"])}</h3><span>适用场景：{html.escape(tpl["scenario"])}</span></div>'
        f'<pre class="od-redact-pre">{html.escape(text)}</pre>'
        "</div>"
    )
    return {
        "template_id": tpl["id"],
        "template_name": tpl["name"],
        "scenario": tpl["scenario"],
        "filename": safe_name,
        "text": text,
        "html": preview_html,
    }


def build_template_docx(rendered: dict[str, Any]) -> bytes:
    """将渲染后的标准合同正文生成标准 .docx 文档。"""
    doc = Document()
    text = str(rendered.get("text") or "").strip()
    lines = text.splitlines()
    if lines:
        doc.add_heading(lines[0], level=1)
        for line in lines[1:]:
            if not line.strip():
                continue
            if line.strip().startswith("第") and "条" in line[:8]:
                doc.add_heading(line.strip(), level=2)
            else:
                doc.add_paragraph(line.strip())
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
