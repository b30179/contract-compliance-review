# W32 基线口径更正（2026-11-13）

主人已通过补充指令授权两栏并列：历史归档数字保留，当前审计改为核对现行规则实跑数字。更正的是审计参照版本，不改规则、样本、标注、检索或排序，也不改变方向效果 pending。

| 指标 | 2026-11-06 归档口径（82ddbcd） | 现行口径（W21 + W24） |
| --- | --- | --- |
| v2 A | 0/8 | 4/8 |
| v2 B | 0/5 | 1/5 |
| v2 recall_all（四位小数） | 0.0 | 0.3846 |
| v3 / v5 免责章节命中 | 0/5 | 2/5 |
| v3 / v5 对照章节误报 | 0/112 | 2/112 |
| v2 原六条对照命中 | 0/6 | 0/6 |

v3 指任务书的真实保险条款评测集，实际章节分节算法来自 v5 脚本；不是本机较早版本的 v3/v4 输出。分母仍是 5 免责章节、34 免责块、112 对照章节；参与统计 4 份 39 页，全部 PDF 输入 5 份 54 页。

## 来源版本与因果链

- 归档规则提交：`82ddbcd8cb7fff2cf2e282ef07a58fd4ec8b46e4`；用该提交的 `src/agents/compliance_checker.py` 中原 `evaluate_rules` 复算，v2 / v5 的完整 JSON 与 W12 原归档逐项相同。
- W20 桥接提交：`7038fc97fd7e1fce23c9c1c4cc99ac5b8651dea5`；同一 v2 的 A=0/8、B=1/5、recall_all=0.0769，证明 RS-12 命中已在 W20 出现。
- W21：`2fcfde395c4bcf60ccae2e748cbe97cfb6e2069e`，扩大绝对免责动词与主体/语境族；W24：`d947c4701e1fbfb17ab755b5ac8818c20da13e5c`，保留拒赔主句与列举证据。没有把本轮审计调整写成规则效果改进。
- 本轮现行代码起点：`92e059b6e07a477f8f241eaae53cd255db14f82a`。直接调用现有 `evaluate_rules` 复算 v2 / v5，完整 JSON 与 W32 `direction_20261113_r3/` 逐项相同。当前规则文件 SHA256：`c36831216857dcf5f992cca68b277d0c8d47549de15fe9c18c42c913bfc49ff9`。
- W12 原件：`docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json` 与 `docs/reports/evidence/W12/policy_terms_20261106/policy_terms_eval_v5.json`。旧原件不覆盖。
- 新对跑证据：`baseline_correction_20261113/recompute.json`、`archived/v2_rerun.json`、`archived/v5_rerun.json`、`w20/v2_rerun.json`、`current/v2_rerun.json`、`current/v5_rerun.json`。对跑检查 6/6 为 true，全部原六条对照零命中。

## 复算方式与审计判据

在仓库根目录，使用已有虚拟环境，输出必须是尚不存在的新目录：

```powershell
.venv/Scripts/python.exe -B docs/reports/evidence/W32/baseline_correction_20261113/recompute.py --out docs/reports/evidence/W32/baseline_recompute_NEW
.venv/Scripts/python.exe -B scripts/w32_audit_direction.py --baseline docs/reports/evidence/W32/start.json --rules-rerun docs/reports/evidence/W32/baseline_correction_20261113/current --out docs/reports/evidence/W32/baseline_audit_NEW
```

复算通过 `git show <commit>:src/agents/compliance_checker.py` 将历史规则只加载到内存，不 checkout、不改工作区；保留相同 v2 样本和 v5 PDF/分节脚本。v2 的写出根仅重定向到本轮新建临时夹具，v5 的 OUT 仅重定向到新证据目录，防止改写旧 W12 原件。网络由既有 `block_network` 禁止外部连接，provider 调用为 0，不建索引。

首轮实际执行代码逐字保存在 `recompute_executed.py`；`recompute.py` 仅增加新输出目录参数和独立临时目录，供再次复算。来源提交、源摘要、原件匹配结果及实际输出以 `recompute.json` 为准。

审计精确核对 A={4,8}、B={1,5}、recall_all=0.3846、免责章节=5/命中2、对照章节=112/误报2。任何数字漂移都失败，并继续核对保护源、原文绑定、定位、schema、人工空列和四类故障；不是把任意非零结果都视作通过。

`historical_zero_lines_passed` 是保留兼容的旧收据键，本轮含义由 `baseline_policy=W32-current-rules-correction-20261113` 明示为“符合主人批准的现行基线”；两栏原值在收据 `baseline_comparison` 和本说明保留，不表示历史归档数字变成非零。

原失败审计 `Strict_audit.txt` 已先复制为 `baseline_correction_20261113/Strict_audit_before.txt`；原严格 JSON `interface_audit_final/checks.json` 保留。240 份保护文件集合继续使用 W32 `start.json`，前后逐文件 SHA256 与账本目录文件集合都须相同。
