# 规则、原文与候选依据的复测

本页记录用冻结语料和本机法规快照进行的复测。三项结果分别看规则信号、证据回查和检索，服务于合同初审后的人工核对。 [回到四步案例](sample-contract-review.md)

| 检查 | 本次结果 | 如何解读 |
| --- | --- | --- |
| W27 现行规则门禁 | 范围内正例 **6/6** 命中，对照 **0/24** 误报，门禁通过 | 只覆盖规则声明的适用范围。门禁还单列了 2 个语料缺陷和 6 个范围外未命中。 |
| 原文定位和引用 | 组合回归 **45 项通过** | 覆盖规范化空白后的原文偏移、重复片段、跨条款拒绝以及引用规则。用例通过情况适用于该组测试输入。 |
| W28 候选依据检索 | 期望条文 **55** 条，本机语料覆盖 **31** 条，生产 Top 3 命中 **5/31**，自检索探针 **6** 条命中首位 | 语料缺失的 24 条单列。复测通过冻结基线，候选依据由复核人员继续判断。 |

历史 W21 的绝对免责实验仍保留一个漏检和一个误报案例。漏检是术语定义缺乏明确的拒绝承担语义。误报来自以解除生效时间为界的保险责任条款。W27 和 W21 使用不同范围，数字分别按各自分母读取。 [历史逐条复核](../reports/evidence/W21/exemption_rule_20261109/report.md)

## 复现

在仓库虚拟环境运行定向测试和现行规则门禁。

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_w21_exemption_context.py tests/test_w47_evidence_match.py tests/test_w29_citation.py
.\.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --scope-file docs/reports/evidence/W27/rule_gate_class_20261110/samples.json --ci-receipt docs/reports/evidence/W103/rule_gate.json
```

已准备与冻结基线兼容的本机法规、案例与快照时，运行 `scripts/w28_retrieval_gate.py` 的真实检索模式。它在仓库运行时目录中创建查询副本。本机复测用隔离工作树，并保留相同的 gold、审查日期与基线配置。GitHub CI 的收据模式核验入库数据与基线。 [评测和数据准备](../research-reproduction.md) · [检索收据](../reports/evidence/W104/retrieval_gate.json) · [托管检查](https://github.com/b30179/contract-compliance-review/actions/workflows/ci.yml)
