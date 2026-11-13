# W33 排序优化报告（进行中）

## §0.1 实跑基线

起点 HEAD `7fdba8cc4de1929bb6eec991a2aafc691428a48e`；所有排序数字来自本次脚本执行，未用旧收据替代。

复算命令（从项目根目录；输出路径应替换为新的W33目录）：

```powershell
.venv/Scripts/python.exe -B scripts/w33_runner.py --out docs/reports/evidence/W33/before/pytest launch -- -m pytest -q
.venv/Scripts/python.exe -B scripts/w33_runner.py --out docs/reports/evidence/W33/before/numbers launch -- scripts/w13_verify_numbers.py --format json
.venv/Scripts/python.exe -B scripts/w33_runner.py --out docs/reports/evidence/W33/before/ranking_job launch -- scripts/w33_ranking_bench.py --out docs/reports/evidence/W33/before/ranking --modes prior_law lexical prior
```

pytest: 1210 passed, 268 subtests passed in 432.63s (0:07:12)

| 编号 | 指标 | 指令值 | 实测值 | 原始证据 / 字段 | 一致 |
| --- | --- | --- | --- | --- | --- |
| D1 | gold hit@1/3/5/10 | [8, 11, 11, 14] | [8, 11, 11, 14] | gold_ranking.json / recall.hit_at_1/3/5/10 | 是 |
| D2 | gold MRR | 0.21141304347826087 | 0.21141304347826087 | gold_ranking.json / recall.mrr | 是 |
| D3 | gold recall@3 | 0.2391304347826087 | 0.2391304347826087 | gold_ranking.json / recall.recall_at_3 | 是 |
| D4 | gold production_hit_at_3 | 11 | 11 | gold_ranking.json / recall.production_hit_at_3 | 是 |
| D5 | gold literal_coverage | [46, 55] | [46, 55] | gold_ranking.json / coverage | 是 |
| D6 | independent hit@1/3/5/10 | [30, 38, 39, 41] | [30, 38, 39, 41] | independent_ranking.json / recall.hit_at_1/3/5/10 | 是 |
| D7 | independent MRR | 0.5200757575757576 | 0.5200757575757576 | independent_ranking.json / recall.mrr | 是 |
| D8 | independent production_hit_at_3 | 38 | 38 | independent_ranking.json / recall.production_hit_at_3 | 是 |
| D9 | independent literal_coverage | [66, 108] | [66, 108] | independent_ranking.json / coverage | 是 |
| D10 | number_gate | {"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2} | {"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2} | number_gate.json / matches/mismatches/withdrawn_count/checks | 是 |
| D11 | pytest | [1210, 268] | [1210, 268] | pytest/command.json / pytest.passed/subtests | 是 |
| D12 | ranking modes | ["lexical", "prior", "prior_law", "rrf"] | ["lexical", "prior", "prior_law", "rrf"] | src/rag/index.py / ranking_policy allowed set | 是 |

| 原始收据 | SHA256 |
| --- | --- |
| gold_ranking.json | `c6cf73da2385e9c1cfd0a6b8f8171e6dae94f5f59e28afd5c038ff3d43103f96` |
| independent_ranking.json | `86c38397e8a14789f4cda5326863717e5f95ef4ea423191e1fb46dbabe6758ca` |
| number_gate.json | `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912` |
| retrieval_gate.json | `01ba82b8d407e96f0c5b4e135ed404cb373d8fa529cd05b3ee82ffb80c0a2276` |

`literal_coverage`在原始收据中的真实字段名为`coverage.expected_articles_in_corpus/expected_articles_total`，不新增同名数据字段。
可用内存启动实测 `6368862208` 字节；主分支 `main`。主人已确认必要排序文件作为保护例外，其余保护文件冻结，沿用main提交。


§2基线已完成；尚未开始排序实现修改。后续14项回报会在本报告更新。
