# W19 两条规则的召回评测语料

本目录保存 16 个正样本、32 个对照样本和现行规则的逐条原始输出。每个片段来自一份不同的公开文件。材料包括法院公开的裁判及案例所引条款、政府采购公告的合同正文、政府机关公开合同附件和市场监管总局示范文本。选录的是原文片段，保留 PDF 文字层中的换行、空格与全角符号。完整原件由各条的发布方 URL 提供。

## 字段与去重

- `source.authority`、`source.locator` 和 `source_url` 一起定位文件与条款。`source.text_page` 是 PDF 物理页或 HTML 的单页，偏移量从提取页的第 0 个字符起计。`source.response_sha256` 对读取的原始公开响应字节计算。
- `source.annotation_date` 为本轮风险标签的认定日期。`date` 记录能从原件核对的发布日期、文件落款或版年，具体含义由 `source.date_kind` 指明。缺少这类日期时记录本轮标注日期，并令 `source.source_date_observed` 为 false。
- `basis.law_named_in_excerpt` 记录片段明示的法律名称。`basis.references` 将本轮标注的参照依据与片段原本的引用区分开。日期和标签都以片段及其公开出处为范围。
- 每个来源最多取一个片段。检查 URL、来源响应 SHA256 与片段去重键三层重复。片段去重键做 NFKC 后去掉空白及常见标点，去重不改动传给规则的原文。48 个引用均在相应提取页中找到完全相同的子串。
- 从发布方正文核对比例和法名。发布方文字层与检索摘要不一致时，按原件核验。无法读取、无法定位或重复的候选没有纳入。

## 选择对照的依据

- 每日违约金组覆盖低于或恰等于工程阈值的日比率、固定日金额及日滞纳金。保留千分号、中文分数、括号比例和跨行等写法。正样本标签使用现行规则的严格大于 `0.1%/日` 边界。条款效力和是否调整违约金需要个案事实。[民法典第五百八十五条](https://wb.flk.npc.gov.cn/flfg/PDF/bd53dd912c1048f2aecbaa229238334b.pdf)
- 旧《合同法》组取合同正文确实引用旧法全称的片段。对照取同样在合同正文列明法律依据、其中采用民法典的片段。提示标签指向名称和适用时点核对。旧法引用应结合合同事实及时间效力判断。[民法典第一千二百六十条](https://wb.flk.npc.gov.cn/flfg/PDF/bd53dd912c1048f2aecbaa229238334b.pdf) · [最高人民法院时间效力规定](https://www.court.gov.cn/fabu/xiangqing/282051.html)
- 每条正样本对应的两条同主题对照见 `checks.json` 的 `paired_control_ids`。这些配对覆盖相似的用语或计费写法，属于定向测试。

## 从仓库根目录复算

以下命令只读取仓库中的结构化语料，按原始文本调用现行五条规则，并核对命中内容和逐条分类。

```powershell
@'
from collections import Counter
from pathlib import Path
import hashlib
import json
from src.agents.compliance_checker import RULES, evaluate_rules

root = Path("docs/reports/evidence/W19/recall_corpus_20261109")
def read(name):
    return json.loads((root / name).read_text(encoding="utf-8"))

checks = read("checks.json")
rows = read("samples.json") + read("controls.json")
recorded = {row["id"]: row for row in checks["rows"]}
assert hashlib.sha256(Path("src/agents/compliance_checker.py").read_bytes()).hexdigest() == checks["rule_file_sha256"]
counts = {rule["rule_id"]: Counter() for rule in RULES}
for row in rows:
    receipt = recorded[row["id"]]
    hits = evaluate_rules(row["text"])
    assert len(hits) == len(receipt["hits"])
    assert all({key: hit[key] for key in saved} == saved for hit, saved in zip(hits, receipt["hits"]))
    assert hashlib.sha256(row["text"].encode()).hexdigest() == receipt["excerpt_sha256"]
    active = any(hit["rule_id"] == row["rule_id"] for hit in hits)
    if row["label"] == "positive":
        outcome = "TP" if active else "FN"
    else:
        outcome = "FP" if active else "TN"
    assert outcome == receipt["outcome"], row["id"]
    counts[row["rule_id"]][outcome] += 1
for rid, observed in counts.items():
    expected = checks["by_rule"][rid]
    for key, field in (("TP", "true_positive"), ("FN", "false_negative"),
                       ("FP", "false_positive"), ("TN", "true_negative")):
        assert observed[key] == expected[field], (rid, key)
    print(rid, dict(observed))
'@ | .venv/Scripts/python.exe -B -
```

[正样本](samples.json) · [对照样本](controls.json) · [逐条输出](checks.json) · [召回语料报告](../../../W19_召回语料报告_20261109.md)
