# W22 判定口径出处（2026-11-09）

新写入的每条 \`review_findings.detail_json\` 包含 \`basis\`。它有版本、来源种类、口径类别、仓库文件及符号位置，命中时另列每条规则的定义和可用的验证样本。例如：

\`\`\`json
{
  "version": 1,
  "kind": "rule_match",
  "category": "命中固定规则",
  "source": {"path": "src/agents/compliance_checker.py", "symbol": "evaluate_rules"},
  "rules": [{
    "rule_id": "R-ABSOLUTE-EXEMPTION",
    "category": "免责主体与限定语境",
    "definition": {"path": "src/agents/compliance_checker.py", "symbol": "R-ABSOLUTE-EXEMPTION"},
    "sample_refs": [{"path": "docs/reports/evidence/W22/rule_gate_20261109/samples.json", "id": "RS-03"}]
  }]
}
\`\`\`

验证样本用于复算该规则的口径。条款自己的原文和偏移沿用本次命中证据。无命中、缺少归档证据、模型建议分别标明来源。模型建议保持待人工复核，来源指向既有建议处理入口。

规则结果生成后加上来源元数据。保存时规则和模型各自写入现有 JSON 键。报告每条条款下有「判定口径依据」，界面的展示及原始规则表新增「判定依据」栏。候选法条仍单列，原文定位、规则匹配、权重、分数及 scale 保持原样。旧数据库行和既有下载报告保留原样，旧结果界面可从原有规则 ID 回显可定位出处。

9 个新增用例验证了五条规则、同条多命中、规则与模型隔离、真实离线输出入库及下载和历史缺项。数据库与索引均使用隔离夹具。 [定向指标](checks.json)
