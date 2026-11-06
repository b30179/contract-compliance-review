# -*- coding: utf-8 -*-
# 仓库内可复跑版本：python -B scripts/w12_risk_clause_bench.py
# 说明：样本为公开法院裁判报道中的条款表述，归档在 docs/reports/evidence/W12/risk_clauses_20261106/
"""风险条款评测集：用法院公开案例里的条款表述评测规则引擎的检出率。

样本全部来自公开法院/政法媒体的裁判报道，条款表述为原文引用；每条附来源、日期、
裁判结论与法律依据。评测只报检出率（召回），因为本集只收录被法院认定有问题的条款，
没有足量负样本，不报精确率。
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.agents.compliance_checker import evaluate_rules  # noqa: E402

SAMPLES = [
    {
        "id": "RS-01",
        "court": "河南省南阳市中级人民法院（社旗县人民法院）",
        "date": "2026-01-12",
        "source_title": "社旗法院：免责条款因未尽法定提示说明义务不产生效力，保险公司应赔偿",
        "url": "https://nyzy.hncourt.gov.cn/public/detail.php?id=36988",
        "local_file": "38b95877",
        "clause_quote": "停运损失属于间接损失，依据保险条款不予赔偿",
        "clause_context": "保险公司以“停运损失属于间接损失，依据保险条款不予赔偿”为由拒绝赔付停运损失。",
        "risk_types": ["间接损失除外", "其他减轻保险人责任的条款"],
        "verdict": "保险人未依法履行格式条款提示说明义务，其免责事由不成立，判令保险人赔偿停运损失。",
        "basis": "《保险法》第十七条；《民法典》第一千一百六十五条、第一千二百一十三条；《道交解释》第十二条",
    },
    {
        "id": "RS-02",
        "court": "甘肃省兰州市中级人民法院",
        "date": "2025-09-19",
        "source_title": "【以案说法】保险公司对格式条款未尽到提示说明义务，能否免除赔偿责任？",
        "url": "https://lanzhou.chinagscourt.gov.cn/Show/98734",
        "local_file": "39cd19c0",
        "clause_quote": "责任免除条款、免赔额、免赔率、比例赔付或者给付等免除或者减轻保险人责任的条款",
        "clause_context": "《团体意外伤害保险（A款）条款》未出示、未就免责内容明确说明。",
        "risk_types": ["责任免除条款", "免赔额", "免赔率", "比例赔付或给付"],
        "verdict": "上述条款不产生效力，判决保险人在保险限额范围内承担赔偿责任。",
        "basis": "《保险法》第十七条；《保险法解释（二）》第九条",
    },
    {
        "id": "RS-03",
        "court": "湖北省建始县人民法院",
        "date": "2026-02-27",
        "source_title": "阅读保险条款时长无最低限制，保险人被判承担责任",
        "url": "https://www.thepaper.cn/newsDetail_forward_32662124",
        "local_file": "4a17c2a8",
        "clause_quote": "对被保险人的故意、重大过失行为造成被监护人的人身伤亡，保险人不负责赔偿",
        "clause_context": "监护人责任险附加被监护人伤亡责任险条款第四条；投保用时 41 秒，未收到纸质合同。",
        "risk_types": ["责任免除条款"],
        "verdict": "该条对投保人不发生法律效力，判赔死亡伤残 90,000.00 元与医疗费 5,001.97 元，合计 95,001.97 元。",
        "basis": "《民法典》第四百九十六条；提示说明义务的核心在于“实质履行”",
    },
    {
        "id": "RS-04",
        "court": "河南省临颍县人民法院",
        "date": "2012-07-19",
        "source_title": "明确告知义务不到位 保险公司被诉判赔偿",
        "url": "https://hnlyxfy.hncourt.gov.cn/public/detail.php?id=276",
        "local_file": "84b7e488",
        "clause_quote": "发生事故后驾车逃逸，保险公司不负责赔偿",
        "clause_context": "第三者责任保险相关条款；保险公司仅证明提示，未证明明确说明。",
        "risk_types": ["责任免除条款"],
        "verdict": "保单中添加的免责条款无效，判决赔偿 24 万余元。",
        "basis": "《保险法》第十七条（“明确说明”的含义与举证）",
    },
    {
        "id": "RS-06",
        "court": "吉林省（吉林普法网转载案例）",
        "date": "2024-09-29",
        "source_title": "保险人已尽提示义务的免责条款认定（遗传性疾病、先天性畸形除外责任）",
        "url": "http://sft.jl.gov.cn/jlspfw/jasf/202409/t20240929_8981305.html",
        "local_file": "d75fd59f",
        "clause_quote": "被保险人的遗传性疾病、先天性畸形、变形或染色体异常",
        "clause_context": "条款属责任免除范围且已加粗加黑，但无证据证明以书面或口头方式作出解释说明。",
        "risk_types": ["责任免除条款（特定疾病除外）"],
        "verdict": "该免责条款对王某不产生法律效力，判决给付保险金 16,399.19 元。",
        "basis": "《保险法》第十七条；提示说明义务不因委托代办投保手续而免除",
    },
]

# 结论样本：报道给出了结论但未完整给出条款原文，只作类型参考，不参与检出率统计。
CONCLUSION_ONLY = [
    {
        "id": "RS-05",
        "court": "湖南省衡阳市石鼓区人民法院",
        "date": "2025-10-10",
        "source_title": "保险公司的“免责条款”一定有效？法院：未尽提示说明义务，条款无效！",
        "url": "http://www.efaw.cn/content/14882710",
        "local_file": "f7a2862f",
        "clause_quote": None,
        "clause_context": "保险公司在签订合同时未对该免责内容进行显著标识，也未向投保人作明确提示和解释。",
        "risk_types": ["限额条款"],
        "verdict": "法院认定该限额条款对投保人不产生效力，判赔残疾赔偿金、误工费等共计 3.7 万余元。",
        "basis": "《保险法》第十七条",
    },
]

# 对照样本：同一批报道里的普通条款表述，用于观察拟新增规则的误报；不参与召回统计。
CONTRAST = [
    {"id": "CT-01", "text": "投保人、被保险人、被监护人身故受益人均为周某", "from": "RS-03"},
    {"id": "CT-02", "text": "被监护人意外伤亡10万(其中意外医疗费用赔偿限额10000.00元)", "from": "RS-03"},
    {"id": "CT-03", "text": "法院认为，根据《中华人民共和国民法典》第一千一百六十五条规定，行为人因过错侵害他人民事权益造成损害的，应当承担侵权责任", "from": "RS-01"},
    {"id": "CT-04", "text": "周某通过手机点击进入“校园安全风险管理”平台，投保某保险公司的监护人责任险附加被监护人伤亡责任险", "from": "RS-03"},
]

DRAFT_PATTERN = (
    r"(?:免赔额|免赔率|比例赔付|责任免除(?:条款|范围)?|"
    r"间接损失|不(?:承担|负责|予)(?:任何)?(?:赔偿|赔付)(?:责任)?)"
)


def draft_hits(text):
    return bool(re.search(DRAFT_PATTERN, text))


def main():
    out_rows = []
    for s in SAMPLES:
        hits = evaluate_rules(s["clause_quote"])
        out_rows.append({
            "id": s["id"],
            "clause_quote": s["clause_quote"],
            "matched_rule_ids": [h["rule_id"] for h in hits],
            "matched_weights": [h["weight"] for h in hits],
            "risk_level": max((h["risk_level"] for h in hits), default=None),
            "detected": bool(hits),
            "draft_detected": draft_hits(s["clause_quote"]),
        })

    detected = sum(1 for r in out_rows if r["detected"])
    draft_detected = sum(1 for r in out_rows if r["draft_detected"])
    false_pos = [c["id"] for c in CONTRAST if draft_hits(c["text"])]

    result = {
        "benchmark": "保险合同风险条款检出评测集（法院公开裁判报道条款表述）",
        "built_at": "2026-11-06T12:05:00+08:00",
        "samples": out_rows,
        "conclusion_only": CONCLUSION_ONLY,
        "contrast": CONTRAST,
        "current_rules": {
            "rule_ids": ["R-OLD-CONTRACT-LAW", "R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION",
                          "R-DAILY-PENALTY", "R-TEMPLATE-BLANK"],
            "detected": detected,
            "total": len(out_rows),
            "recall": round(detected / len(out_rows), 4),
            "note": "本集只收录被法院认定有问题的条款，缺足量负样本，故只报检出率不报精确率。",
        },
        "draft_rule": {
            "rule_id": "R-INSURANCE-EXEMPTION",
            "status": "拟新增，尚未落入产品代码",
            "pattern": DRAFT_PATTERN,
            "detected": draft_detected,
            "total": len(out_rows),
            "recall": round(draft_detected / len(out_rows), 4),
            "contrast_false_positives": false_pos,
        },
        "risk_type_taxonomy": {
            "source": "《最高人民法院关于适用〈中华人民共和国保险法〉若干问题的解释（二）》第九条",
            "items": ["责任免除条款", "免赔额", "免赔率", "比例赔付或者给付", "其他免除或者减轻保险人责任的条款"],
        },
    }

    out_dir = Path(r"D:\Yuki\logs\riskcases")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "risk_clause_bench.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print("当前规则检出 %d/%d（recall=%.2f）" % (detected, len(out_rows), result["current_rules"]["recall"]))
    print("拟新增规则检出 %d/%d（recall=%.2f），对照样本误报 %s"
          % (draft_detected, len(out_rows), result["draft_rule"]["recall"], false_pos or "无"))
    for r in out_rows:
        print("  %s detected=%s draft=%s matched=%s" % (r["id"], r["detected"], r["draft_detected"], r["matched_rule_ids"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
