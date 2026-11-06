# -*- coding: utf-8 -*-
# 仓库内可复跑版本：python -B scripts/w12_risk_clause_bench.py
# 样本来源、条款原文与认定依据见 docs/reports/W12_G_风险条款评测.md
"""风险条款评测集 v2：跨行业（保险免责 + 一般消费格式条款）。

样本 A 组＝保险类免责/减责条款，来源为公开法院裁判报道，附裁判结论与法律依据。
样本 B 组＝一般消费与服务领域被市场监管部门认定不公平的格式条款，附处罚结论与依据。
只报检出率（召回）：本集只收录被认定有问题的条款，缺足量负样本，不报精确率。
对照样本仅用于观察拟新增规则的误报。
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.agents.compliance_checker import evaluate_rules  # noqa: E402

DRAFT_A = re.compile(
    r"(?:免赔额|免赔率|比例赔付|责任免除(?:条款|范围)?|间接损失"
    r"|不(?:承担|负责|予)(?:任何)?(?:赔偿|赔付)|不承担(?:保险)?责任)"
)
DRAFT_B = re.compile(
    r"(?:最终解释权(?:归|由|属于)[^，。；]{0,10}所有|不支持退换货"
    r"|不予退(?:还|费|货)|有权[^，。；]{0,12}(?:强制驱离|暂停供应|停水|停电)"
    r"|给予\s*\d+\s*[-~至]\s*\d+\s*元的罚款|因消费者原因[^。；]{0,30}违约金"
    r"|扩大[^，。；]{0,8}不可抗力)"
)

A_SAMPLES = [
    {
        "id": "RS-01", "group": "A", "date": "2026-01-12",
        "authority": "河南省南阳市中级人民法院（社旗县人民法院）",
        "source_title": "社旗法院：免责条款因未尽法定提示说明义务不产生效力，保险公司应赔偿",
        "url": "https://nyzy.hncourt.gov.cn/public/detail.php?id=36988",
        "clause_quote": "停运损失属于间接损失，依据保险条款不予赔偿",
        "risk_types": ["间接损失除外", "其他减轻保险人责任的条款"],
        "verdict": "保险人未依法履行格式条款提示说明义务，免责事由不成立，判令赔偿停运损失。",
        "basis": "《保险法》第十七条；《民法典》第一千一百六十五条、第一千二百一十三条；《道交解释》第十二条",
    },
    {
        "id": "RS-02", "group": "A", "date": "2025-09-19",
        "authority": "甘肃省兰州市中级人民法院",
        "source_title": "【以案说法】保险公司对格式条款未尽到提示说明义务，能否免除赔偿责任？",
        "url": "https://lanzhou.chinagscourt.gov.cn/Show/98734",
        "clause_quote": "责任免除条款、免赔额、免赔率、比例赔付或者给付等免除或者减轻保险人责任的条款",
        "risk_types": ["责任免除条款", "免赔额", "免赔率", "比例赔付或给付"],
        "verdict": "上述条款不产生效力，判决保险人在保险限额内承担赔偿责任。",
        "basis": "《保险法》第十七条；《保险法解释（二）》第九条",
    },
    {
        "id": "RS-03", "group": "A", "date": "2026-02-27",
        "authority": "湖北省建始县人民法院（澎湃新闻·政务转载）",
        "source_title": "阅读保险条款时长无最低限制，保险人被判承担责任",
        "url": "https://www.thepaper.cn/newsDetail_forward_32662124",
        "clause_quote": "对被保险人的故意、重大过失行为造成被监护人的人身伤亡，保险人不负责赔偿",
        "risk_types": ["责任免除条款"],
        "verdict": "该条对投保人不发生法律效力，判赔 95,001.97 元。",
        "basis": "《民法典》第四百九十六条；提示说明义务的核心在于实质履行",
    },
    {
        "id": "RS-04", "group": "A", "date": "2012-07-19",
        "authority": "河南省临颍县人民法院",
        "source_title": "明确告知义务不到位 保险公司被诉判赔偿",
        "url": "https://hnlyxfy.hncourt.gov.cn/public/detail.php?id=276",
        "clause_quote": "发生事故后驾车逃逸，保险公司不负责赔偿",
        "risk_types": ["责任免除条款"],
        "verdict": "免责条款无效，判赔 24 万余元。",
        "basis": "《保险法》第十七条（明确说明的含义与举证）",
    },
    {
        "id": "RS-06", "group": "A", "date": "2024-09-29",
        "authority": "吉林省（吉林普法网转载案例）",
        "source_title": "遗传性疾病、先天性畸形除外责任的免责条款认定",
        "url": "http://sft.jl.gov.cn/jlspfw/jasf/202409/t20240929_8981305.html",
        "clause_quote": "被保险人的遗传性疾病、先天性畸形、变形或染色体异常",
        "risk_types": ["责任免除条款"],
        "verdict": "该免责条款不产生法律效力，判赔 16,399.19 元。",
        "basis": "《保险法》第十七条；提示说明义务不因委托代办投保而免除",
    },
    {
        "id": "RS-07", "group": "A", "date": "2025-03-05",
        "authority": "河南省桐柏县人民法院",
        "source_title": "免责条款未履行提示说明义务 拒赔雇主责任险被判败诉",
        "url": "https://tbxfy.hncourt.gov.cn/public/detail.php?id=3795",
        "clause_quote": "特别约定清单中注明承保雇员不含高空作业人员，若发生高空作业事故，保险公司不负责赔付",
        "risk_types": ["责任免除条款", "特别约定免责"],
        "verdict": "该免责条款未以特别标识提示、未明确说明，不作为合同内容；判赔 55 万元。",
        "basis": "《保险法》第十七条；《民法典》关于格式条款的规定",
    },
    {
        "id": "RS-08", "group": "A", "date": "2023-09-13",
        "authority": "云南省砚山县人民法院（澎湃号·政务）",
        "source_title": "保险公司未尽到提示义务，免责条款无效！",
        "url": "https://m.thepaper.cn/newsDetail_forward_24601935",
        "clause_quote": "保险合同中的免责条款（报道以“法律、行政法规的禁止性规定情形”指代，未引用条款原句）",
        "risk_types": ["责任免除条款"],
        "verdict": "保险人未交付保单、未提示说明，免责条款不产生效力，判赔意外身故保险金。",
        "basis": "《保险法》第十七条；《保险法解释（二）》第十条、第十一条、第十三条",
        "note": "条款为间接引用，原文未给出条款原句，检出评测意义有限，仅作类型参考。",
        "exclude_from_detection": True,
    },
    {
        "id": "RS-09", "group": "A", "date": "2019-06-03",
        "authority": "山东省高唐县人民法院（聊城市中级人民法院二审）",
        "source_title": "高唐县某运输有限公司诉某财产保险股份有限公司聊城市分公司保险合同纠纷案",
        "url": "http://lylzqfy.sdcourt.gov.cn/lcgtfy/375040/375041/4442835/index.html",
        "clause_quote": "驾驶人在实习期内驾驶机动车牵引挂车的，其不承担保险责任",
        "risk_types": ["责任免除条款"],
        "verdict": "保险人不能证明已履行提示义务，免责事由不产生效力；判赔 131,847.65 元。",
        "basis": "《保险法》第十七条；《保险法解释（二）》第十条、第十一条",
    },
    {
        "id": "RS-10", "group": "A", "date": "2017-02-07",
        "authority": "山东省新泰市人民法院（案例指导）",
        "source_title": "于吉连、于士荣诉张志峰等机动车交通事故责任纠纷案",
        "url": "http://sdcourt.gov.cn/taxtfy/368956/368957/1509209/index.html",
        "clause_quote": "“安全锁一对一”、“主挂车唯一性”的特别约定免责条款",
        "risk_types": ["特别约定免责"],
        "verdict": "即使履行了明确说明义务，该特别约定违背公平、诚实信用原则，亦不产生法律效力。",
        "basis": "《保险法》第十七条第二款；保险合同公平、诚实信用原则",
        "note": "条款以特别约定名称出现，正文未给出免责表述原文，关键词规则难以命中。",
    },
]

B_SAMPLES = [
    {
        "id": "RS-11", "group": "B", "date": "2017-12-05",
        "authority": "河南省市场监管部门（河南消费网·中国消费者报）",
        "source_title": "家装合同存猫腻 侵害消费者权益被处罚",
        "url": "http://www.hnxfw.org.cn/anli/7706.html",
        "clause_quote": "乙方在所提供的材料中存在掺杂、掺假、以次充好或不符合双方约定材料等欺诈行为的，乙方应当以材料价款的一倍给予甲方赔偿",
        "risk_types": ["加重经营者责任的不公平条款"],
        "verdict": "认定为含侵害消费者权益内容的格式条款，责令改正并罚款 2000 元。",
        "basis": "《侵害消费者权益行为处罚办法》第十二条",
    },
    {
        "id": "RS-12", "group": "B", "date": "2022-10-24",
        "authority": "杭州市拱墅区市场监督管理局",
        "source_title": "杭州市拱墅区市场监督管理局公布合同格式条款典型违法案例",
        "url": "https://www.cqn.com.cn/ms/content/2022-10/24/content_8872541.htm",
        "clause_quote": "兑换的产品，非质量问题，不支持退换货；最终解释权归活动方所有",
        "risk_types": ["免除经营者责任", "排除消费者权利", "最终解释权"],
        "verdict": "属于在格式条款中免除自身保证责任、排除消费者解释格式条款权利的违法行为，警告并处罚款。",
        "basis": "《合同违法行为监督处理办法》第九条第（三）项、第十二条",
    },
    {
        "id": "RS-13", "group": "B", "date": "2022-10-24",
        "authority": "杭州市拱墅区市场监督管理局",
        "source_title": "杭州市拱墅区市场监督管理局公布合同格式条款典型违法案例",
        "url": "https://www.cqn.com.cn/ms/content/2022-10/24/content_8872541.htm",
        "clause_quote": "停课1年内未复课，学费不予退还；如因个人特殊情况中断学习提出退费，一对多集体课程不予退费",
        "risk_types": ["加重消费者责任"],
        "verdict": "属于在格式条款中加重消费者责任的违法行为，给予警告处罚。",
        "basis": "《合同违法行为监督处理办法》第十条第（一）项、第十二条",
    },
    {
        "id": "RS-14", "group": "B", "date": "2022-10-24",
        "authority": "杭州市拱墅区市场监督管理局",
        "source_title": "杭州市拱墅区市场监督管理局公布合同格式条款典型违法案例",
        "url": "https://www.cqn.com.cn/ms/content/2022-10/24/content_8872541.htm",
        "clause_quote": "如因消费者原因申请提前退学的，应承担未消耗课时所对应培训费50%金额的违约金，如因当事人的原因，导致无法继续向乙方提供培训服务的，甲方支付剩余培训费10%金额的违约金",
        "risk_types": ["违约金失衡", "不公平条款"],
        "verdict": "属格式合同中的不公平、不合理规定，责令改正并给予警告。",
        "basis": "《侵害消费者权益行为处罚办法》第十二条、第十五条",
    },
    {
        "id": "RS-15", "group": "B", "date": "2022-01-27",
        "authority": "达州市达川区市场监督管理局",
        "source_title": "达川一物业管理公司合同违法被罚",
        "url": "http://www.dachuan.gov.cn/xxgk-show-122184.html",
        "clause_quote": "在装修期间，施工人员严禁在施工现场留宿，一经发现，物业服务单位有权强制驱离，并给予200-1000元的罚款；违反者不但自行清理外，而且将给予相应处罚；物业服务单位有权对其违反规定者要求停止施工及暂停供应装修水、电",
        "risk_types": ["加重消费者责任", "经营主体自设处罚权"],
        "verdict": "物业服务公司加重消费者责任，违反《合同违法行为监督处理办法》，立案调查。",
        "basis": "《合同违法行为监督处理办法》；《行政处罚法》关于处罚权的规定",
    },
]

CONTRAST = [
    {"id": "CT-01", "text": "甲方应于合同生效之日起三十日内向乙方支付合同总价款的百分之三十作为预付款。"},
    {"id": "CT-02", "text": "乙方逾期交付的，每日按合同总价款的万分之五向甲方支付违约金。"},
    {"id": "CT-03", "text": "保险事故发生后，被保险人应在三十日内向保险人提出索赔申请并提供证明材料。"},
    {"id": "CT-04", "text": "本合同未尽事宜，由双方另行协商并签订补充协议，补充协议与本合同具有同等法律效力。"},
    {"id": "CT-05", "text": "乙方负责在约定工期内完成施工，并按甲方确认的工程量清单结算工程款。"},
    {"id": "CT-06", "text": "本保险合同的保险责任以保险单所载保险金额为限。"},
]


def draft_hits(text):
    hits = []
    if DRAFT_A.search(text):
        hits.append("R-INSURANCE-EXEMPTION")
    if DRAFT_B.search(text):
        hits.append("R-UNFAIR-FORMAT-TERM")
    return hits


def main():
    rows = []
    for s in A_SAMPLES + B_SAMPLES:
        quote = s["clause_quote"]
        hits = evaluate_rules(quote)
        row = {
            "id": s["id"], "group": s["group"], "clause_quote": quote,
            "matched_rule_ids": [h["rule_id"] for h in hits],
            "detected": bool(hits),
            "draft_detected": bool(draft_hits(quote)),
            "draft_rule_ids": draft_hits(quote),
            "excluded": bool(s.get("exclude_from_detection")),
        }
        rows.append(row)

    scored = [r for r in rows if not r["excluded"]]
    groups = {"A": [r for r in scored if r["group"] == "A"], "B": [r for r in scored if r["group"] == "B"]}
    contrast_fp = []
    for c in CONTRAST:
        d = draft_hits(c["text"])
        cur = [h["rule_id"] for h in evaluate_rules(c["text"])]
        if d:
            contrast_fp.append({"id": c["id"], "draft": d, "current": cur, "text": c["text"]})

    result = {
        "benchmark": "风险条款检出评测集 v2（保险免责类 A + 一般消费格式条款类 B）",
        "built_at": "2026-11-06T13:05:00+08:00",
        "samples": rows,
        "samples_detail": A_SAMPLES + B_SAMPLES,
        "contrast": CONTRAST,
        "current_rules": {
            "rule_ids": ["R-OLD-CONTRACT-LAW", "R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION",
                          "R-DAILY-PENALTY", "R-TEMPLATE-BLANK"],
            "A": {"detected": sum(1 for r in groups["A"] if r["detected"]), "total": len(groups["A"])},
            "B": {"detected": sum(1 for r in groups["B"] if r["detected"]), "total": len(groups["B"])},
            "note": "只报检出率：样本全部为被认定有问题的条款，缺足量负样本，不报精确率。",
        },
        "draft_rules": {
            "R-INSURANCE-EXEMPTION": {
                "pattern": DRAFT_A.pattern,
                "A": {"detected": sum(1 for r in groups["A"] if "R-INSURANCE-EXEMPTION" in r["draft_rule_ids"]),
                      "total": len(groups["A"])},
            },
            "R-UNFAIR-FORMAT-TERM": {
                "pattern": DRAFT_B.pattern,
                "B": {"detected": sum(1 for r in groups["B"] if "R-UNFAIR-FORMAT-TERM" in r["draft_rule_ids"]),
                      "total": len(groups["B"])},
            },
            "contrast_false_positives": contrast_fp,
        },
    }
    result["current_rules"]["recall_all"] = round(
        sum(1 for r in scored if r["detected"]) / len(scored), 4)

    out_dir = REPO / "docs" / "reports" / "evidence" / "W12" / "risk_clauses_20261106"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "risk_clause_bench_v2.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "risk_clause_bench.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print("现行规则：A %d/%d，B %d/%d，合计 %d/%d"
          % (result["current_rules"]["A"]["detected"], result["current_rules"]["A"]["total"],
             result["current_rules"]["B"]["detected"], result["current_rules"]["B"]["total"],
             sum(1 for r in scored if r["detected"]), len(scored)))
    print("拟新增规则：A %d/%d，B %d/%d"
          % (result["draft_rules"]["R-INSURANCE-EXEMPTION"]["A"]["detected"], result["current_rules"]["A"]["total"],
             result["draft_rules"]["R-UNFAIR-FORMAT-TERM"]["B"]["detected"], result["current_rules"]["B"]["total"]))
    print("对照样本拟新增误报：", [c["id"] for c in contrast_fp] or "无")
    for r in rows:
        print("  %s[%s] 现=%s 拟=%s %s" % (r["id"], r["group"], r["detected"], r["draft_rule_ids"],
                                          "(不计入统计)" if r["excluded"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
