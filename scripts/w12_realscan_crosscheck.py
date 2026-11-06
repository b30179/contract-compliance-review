# -*- coding: utf-8 -*-
# 仓库内可复跑版本：python -B scripts/w12_realscan_crosscheck.py
"""把 W12 G 的风险条款标尺（法院/监管认定）用到真实已签合同扫描件的 OCR 文本上。

数据源：
  - 真实已签合同扫描件 OCR 结果：D:\Yuki\logs\w12_scan\hypotheses_29.json（29 页图像页，本机留存）
  - 评测集与规则：docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json
输出：
  - docs/reports/evidence/W12/risk_clauses_20261106/realscan_crosscheck.json
只报命中与未命中，不做正确性断言：真实扫描件上的命中可能来自正常条款表述（需人工判读）。
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.agents.compliance_checker import evaluate_rules  # noqa: E402

HYPS = Path(r"D:\Yuki\logs\w12_scan\hypotheses_29.json")
EVID = REPO / "docs" / "reports" / "evidence" / "W12" / "risk_clauses_20261106"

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


def context(text, match):
    start = max(0, match.start() - 40)
    end = min(len(text), match.end() + 40)
    return text[start:end].replace("\n", " ")


def main():
    pages = json.loads(HYPS.read_text("utf-8"))
    rows = []
    for item in pages:
        text = item.get("text") or ""
        cur = evaluate_rules(text)
        a = list(DRAFT_A.finditer(text))
        b = list(DRAFT_B.finditer(text))
        rows.append({
            "page": item.get("page"),
            "chars": len(text),
            "current_rule_ids": sorted({h["rule_id"] for h in cur}),
            "current_hits": len(cur),
            "draft_insurance_hits": len(a),
            "draft_unfair_hits": len(b),
            "draft_contexts": [context(text, m) for m in (a + b)][:6],
        })

    pages_with_current = [r for r in rows if r["current_hits"]]
    pages_with_draft = [r for r in rows if r["draft_insurance_hits"] or r["draft_unfair_hits"]]
    result = {
        "purpose": "用 W12 G 的风险条款标尺去扫真实已签合同扫描件的 OCR 文本，看现行规则与拟新增规则的命中情况",
        "recorded_at": "2026-11-06T14:10:00+08:00",
        "corpus": {
            "source": "data/scanned/W11_public_contracts_20261105/（深圳福田街道购买服务合同 5 页 ＋ 北京量子院扫描电子显微镜政府采购合同 24 页，共 29 页图像页，每页文字层 0 字）",
            "ocr_hypotheses": str(HYPS),
            "pages": len(rows),
            "total_chars": sum(r["chars"] for r in rows),
        },
        "current_rules": {
            "rule_ids": ["R-OLD-CONTRACT-LAW", "R-ABSOLUTE-EXEMPTION", "R-UNILATERAL-DISCRETION",
                          "R-DAILY-PENALTY", "R-TEMPLATE-BLANK"],
            "pages_hit": len(pages_with_current),
            "hits": sum(r["current_hits"] for r in rows),
            "detail": pages_with_current,
        },
        "draft_rules": {
            "R-INSURANCE-EXEMPTION": {
                "pages_hit": sum(1 for r in rows if r["draft_insurance_hits"]),
                "hits": sum(r["draft_insurance_hits"] for r in rows),
            },
            "R-UNFAIR-FORMAT-TERM": {
                "pages_hit": sum(1 for r in rows if r["draft_unfair_hits"]),
                "hits": sum(r["draft_unfair_hits"] for r in rows),
            },
            "pages_hit": len(pages_with_draft),
            "detail": pages_with_draft,
        },
        "caveats": [
            "命中不等于风险成立：真实合同里的免责与赔偿表述需要结合上下文判读，本检查只给命中位置与前后文。",
            "这 29 页是政府采购与服务合同，不含保险责任免除类条款，因此保险规则零命中属于样本构成原因，不能推广为结论。",
            "OCR 文本存在识别错误（如金额 4.180.000.00、签署日期 7V.），命中统计受此影响。",
        ],
    }
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "realscan_crosscheck.json").write_bytes(
        json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8"))

    print("页数 %d，OCR 文本合计 %d 字" % (len(rows), result["corpus"]["total_chars"]))
    print("现行规则：命中 %d 处 / %d 页" % (result["current_rules"]["hits"], result["current_rules"]["pages_hit"]))
    print("拟新增：保险免责 %d 处 / %d 页；不公平格式条款 %d 处 / %d 页"
          % (result["draft_rules"]["R-INSURANCE-EXEMPTION"]["hits"],
             result["draft_rules"]["R-INSURANCE-EXEMPTION"]["pages_hit"],
             result["draft_rules"]["R-UNFAIR-FORMAT-TERM"]["hits"],
             result["draft_rules"]["R-UNFAIR-FORMAT-TERM"]["pages_hit"]))
    for r in pages_with_draft:
        print("  ", r["page"], r["draft_contexts"][:2])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
