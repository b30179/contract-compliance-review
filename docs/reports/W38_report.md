# W38 方向判断的离线回放与人工基准接入

<!-- w14-retained-ref: tests/test_w37_evidence_match.py -->

本轮在同一组冻结候选对上复用 W45/W47，方向准确率仍待同任务真人基准。严格按任务书字面，G4 路径和 G6 计数等式未通过；冻结的实际文件与证据内容均匹配。

## 1. 起点与提交

实测起点 `a67397610373d31f3af580538dad40d888dd6d83`，较 W48 多了开工指令提交。交付提交标题：`W38: 收口方向判断人工基准与离线证据`。本报告不预写自身提交 SHA，最终答复附实际提交号。来源：D、V。

## 2. pytest

| 命令 | passed | subtests | failed | pytest 耗时 |
| --- | ---: | ---: | ---: | ---: |
| 开工组合 | 1469 | 268 | 0 | 283.98 s |
| 开工裸跑 | 1451 | 268 | 0 | 267.89 s |
| 收尾组合 | 1484 | 268 | 0 | 270.39 s |
| 收尾裸跑 | 1466 | 268 | 0 | 271.62 s |
| W38 专项 | 15 | 0 | 0 | 0.67 s |

组合命令为 `python -B -m pytest -q tests docs/reports/evidence/W34/verification.py`，裸跑为 `python -B -m pytest -q`。使用仓库的 .venv 解释器在外部源码副本、既有隔离索引副本上运行；原索引未打开或重建。最早一轮隔离副本欠缺已处理语料与 W11 数据，失败记录和原始日志 SHA 留在 V；补齐副本后才形成同分母基线。新增专项最初发现合并同表不必要的自比较，已修复并通过。G1 统计采用实跑终态，命令、stdout 与资源见 V 和 runs。

## 3. 数字门禁

`total=43`、`matches=41`、`mismatches=0`、`withdrawn=2`。以 `python -B scripts/w13_verify_numbers.py --format json` 前后复跑，stdout 逐字节一致。来源：N、V。

## 4. §0.6 冻结对象

复算命令：

```powershell
.venv/Scripts/python.exe -B docs/reports/evidence/W38/audit_protection.py --base a67397610373d31f3af580538dad40d888dd6d83
```

使用既有 W42 算法：普通文件的 POSIX 相对路径排序，每项写路径 LF、SHA-256 LF，再计算整树 SHA-256。字面 10/11，实际对象 11/11。指令要求的 W37 路径始终不存在，SHA 对应 W47 提交引入的文件；未制造同名副本。来源：B。

| 指令文件 | 结果 | SHA-256 |
| --- | --- | --- |
| `scripts/w32_direction_bench.py` | 一致 | `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248` |
| `scripts/w32_direction_cache.py` | 一致 | `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463` |
| `scripts/w32_prepare_direction.py` | 一致 | `520f5b667cd4003181f89a850e828b06b424dcc2577c5a07364a44af3681b69e` |
| `scripts/w37_direction_human_eval.py` | 一致 | `98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207` |
| `scripts/w45_direction_eval.py` | 一致 | `14f030894d361f86077d8ebecdaa0159c78c897ac935bd080597f00e4d6d4b24` |
| `scripts/w47_direction_metrics.py` | 一致 | `269d645d583779996a18d1f741adabfbcfcdd1cd55870746b498747edc407a30` |
| `src/agents/report_generator.py` | 一致 | `d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6` |
| `src/services/direction.py` | 一致 | `299036757b778ae11b70f45d2ffb25431446e94d6bbabb92bfd546f176f70e00` |
| `src/services/parties.py` | 一致 | `138411d7807a1724545dfcf97eda88076598f821e18e16ead4214ee8543bcc1b` |
| `tests/test_w37_direction_human_eval.py` | 一致 | `34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03` |
| `tests/test_w37_evidence_match.py` | 不存在；实际 `tests/test_w47_evidence_match.py` | `4318958ce551bd86442c24c7ef9f58e66db45d645751ffea5713e49fb2d4ab1f` |

| 目录 | 文件数 | SHA-256 |
| --- | ---: | --- |
| `docs/labels/` | 5 | `b46a63f1fa170de8077b1a052055ee4e03194886d26b1644d3d23d0c489206aa` |
| `docs/reports/evidence/W32/` | 136 | `a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f` |
| `docs/reports/evidence/W32/cache_replay/` | 8 | `77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433` |
| `docs/reports/evidence/W45/` | 54 | `6989ad9c0a5e65d2e9ac27cbfd36769633a8a3421f38f304f94004a93f592f13` |
| `docs/reports/evidence/W47/` | 3 | `a2ecf1d7ed079abae4c5a3725f58bcc1c8a49e20d57ca6aba6c46d2641fb389f` |

W37 三张 CSV 和 baseline_resolution 的解析语义一致，整个 W37 冻结目录的实际字节摘要也与 W48 一致。CSV 文件的行尾可与 Git blob 形式不同，不是本轮变动。

## 5. §0.7 保护面

跟踪 164 份逐字节 SHA 一致，本地产物 76 份只核对存在性/大小/mtime，合计 3,946,961,755 B；240 个成员均保留。`tracked_protected_differences=[]`、`unresolved_local_artifact_differences=[]`、`unauthorized_paths=[]`、`forbidden_additions=[]`。四个继承源码及 W48 计划入口的已批准版本保持；`domain_tier.py` SHA `c34726007ea6090708ec3004872370bb31afebd5bb3382bfef64aac3e5ddfb9e`。`historical_W41_G3_passed=false` 与历史 238/239 原样保留。来源：B。

## 6. 开工差异 D1–D24

| 编号 | 事项 | 实测值 | 处理 |
| --- | --- | --- | --- |
| D1 | 修订块的 HEAD 停在 W48 | a673976，从 2f26722 多 1 笔指令提交 | 按实测 HEAD 取基线；源码未被该指令提交修改。 |
| D2 | 同命令回归与归档对照 | 1469 / 1451；各 268 个子测试 | 与 W48 数字一致；耗时取本轮命令日志。 |
| D3 | 数字门禁重跑 | 43 / 41 / 0 / 2 | 活动检查加撤回为 total；前后 stdout 字节一致。 |
| D4 | W48 两层保护集实算 | 164/76/240，本地 3,946,961,755 B | 成员、tracked SHA 与 local 元数据均匹配。 |
| D5 | G4 引用的证据测试文件路径 | tests/test_w37_evidence_match.py 不存在；tests/test_w47_evidence_match.py 与指定 SHA 一致 | 保留字面差一项；实际对象内容通过，未改指令或补造文件。 |
| D6 | G6 把命中位置与唯一缓存文件要求相等 | 50 个命中位置，26 个真实文件，差 24 | 两种计数按来源保留；逐键核验均成立，字面 G6 未过。 |
| D7 | W45 历史命中率与 W47 当前缓存是不同快照 | W45 21 文件/40 命中/521 miss；W47 与本轮 26/50/511 | 分别绑定 raw SHA，不从旧结果补新样本。 |
| D8 | 全行一致率与双方确定一致率 | 全行 35/47 / 29/47 / 39/47；双方确定 21/25 / 14/20 / 37/40 | 保留 W45 全行口径，§3.3 的 agreement_rate 用双方确定分母。 |
| D9 | 旧 W45 human_eval 含跨任务 measured 字段 | 4 个跨任务位置，1 同值/3 异值；本轮同题 0 | 只保留非同题分歧；方向准确率 pending。 |
| D10 | §2.2 的示例输入是旧路径 | 当前主表与双列表 47/47 键唯一绑定，旧 W37 三张表只用于冻结核验 | CLI 支持形状探测；当前用 W45 cache 与 docs/labels。 |
| D11 | 原 W38 附录使用截至 W32 的复答不一致 | 旧 85 文件与当前提示词不绑定；本轮重放相等 | 同缓存回放不是实时重复采样；历史不一致不外推。 |
| D12 | 保护继承来源和旧目录产出冲突 | W48 无 inherited_authorized_modified；实测 4 个继承文件全匹配 | 继承 W42 收据及 W41 批准提交；W37 只读，新证据只落 W38。 |
| D13 | 旧初版写真实响应 0，后补 W32 夜间缓存 | 旧 W32 85 个文件，当前提示词命中 0 | 旧文件数独立保留，不能当现用来源。 |
| D14 | 缓存模型字段位置 | 当前 26 个文件的 provider_response.model 均为 deepseek-flash | 不读取顶层 actual_model；模型名不写死。 |
| D15 | 冻结 W32 replay() 默认 model=None | 本轮实际模型已显式传入；actual_model_pending=0、cache_binding_mismatch=0 | 调用 W32 evaluate_rows，复用 W45/W47 收据口径。 |
| D16 | 旧保护字面将本地产物混入逐字节集 | 164 SHA / 76 元数据；历史 238/239 为 false | 历史字段原样保留；不访问向量库内容。 |
| D17 | 旧 HEAD/回归从 W40/W42 多次推进 | 现在 a673976；回归 1469 / 1451 | 按本轮同分母日志，不抄早期 1398/1413。 |
| D18 | W42 历史与 W48 最新冻结目录数量不同 | W48 7 文件/15 目录全部匹配 | 另复算 W38 §0.6 的具体附加对象。 |
| D19 | 近版指令混列 W45 历史命中和 W47 当前缓存 | 在用 26 唯一文件、命中 50、miss 511 | W32 旧缓存实跑无绑定；W45 40/521 是另一次快照。 |
| D20 | 方向脚本由 W43/W45/W47 合法演进 | 299036757b778ae11b70f45d2ffb25431446e94d6bbabb92bfd546f176f70e00 | 完全匹配修订 SHA；本轮未改。 |
| D21 | 保护口径由 W42 延续到 W48 | 164/76/240 | 成员以 W48 收据为准，授权链按原历史证据。 |
| D22 | 旧人工 0 行与目前的任务范围 | 真实代词题 4 行，方向同任务 0；模型标注 47 | 真人代词题和方向准确率分开。 |
| D23 | 回归基线为 W48 之后实测 | 1469 / 1451 → 1484 / 1466 | 组合和裸跑分别比对。 |
| D24 | G4 修订要求 11 个文件和五棵树 | 字面 10/11、5/5；实际冻结对象 11/11 | 唯一差异为 D5 的错误路径。 |

## 7. 真实输入、模型与回放

评估读两类输入：真实录制缓存与两张冻结的标注 CSV。缓存只有 26 份 `recorded_provider_response`，从 `provider_response.model` 读回 `deepseek-flash`。同一文件可能绑定多个候选位置：561 个位置中 50 个命中，511 个 `cache_miss`。两遍回放 SHA 同为 `7322f78526973f174e19be2dec1ddfb5bd3cbfc28bb725f1c54fc2ed8931bbd4`，逐字节相同，也与 W47 一致。夹具统计独立在 F，未进入真实命中和准确率。

从仓库根按同一输入复算以下命令。准确率命令另外使用 W47 冻结的代词题原件，默认路径与可替换项见脚本帮助；原件 SHA 见 A。不读取本机配置密钥。

```powershell
.venv/Scripts/python.exe -B scripts/w38_direction_accuracy.py replay --cache-root .runtime/w45/recorded-direction-cache --out-dir docs/reports/evidence/W38 --verify
.venv/Scripts/python.exe -B scripts/w38_direction_accuracy.py accuracy --labels docs/labels/direction_merged_with_human.csv --rater-labels docs/labels/direction_merged_r1_r2.csv --out-dir docs/reports/evidence/W38 --verify
```

从 W47 冻结收据读到此前 W45 录制尝试 40 次、W47 录制尝试 10 次；后者在该收据记录的授权额度内。本轮评估调用 0 次，不消耗新增额度，仓库不记录金额。不把命中位置或缓存文件数量写成历史调用次数。来源：R、F、L、W47。

## 8. 可判定率与不确定率

单元格为“可判定 / 不确定”；两者各自显示计数和分母。W47 的模型拒答口径另见 R，系统回退仍单列。来源：R、W47。

| 范围 | 原分母 | obligor | direction | condition |
| --- | ---: | --- | --- | --- |
| 全部候选对 | 561 | 26/561（4.63%） / 535/561（95.37%） | 26/561（4.63%） / 535/561（95.37%） | 6/561（1.07%） / 555/561（98.93%） |
| A_blocks | 96 | 2/96（2.08%） / 94/96（97.92%） | 2/96（2.08%） / 94/96（97.92%） | 0/96（0.00%） / 96/96（100.00%） |
| A_sections | 327 | 8/327（2.45%） / 319/327（97.55%） | 8/327（2.45%） / 319/327（97.55%） | 3/327（0.92%） / 324/327（99.08%） |
| B | 39 | 2/39（5.13%） / 37/39（94.87%） | 2/39（5.13%） / 37/39（94.87%） | 0/39（0.00%） / 39/39（100.00%） |
| C | 9 | 2/9（22.22%） / 7/9（77.78%） | 2/9（22.22%） / 7/9（77.78%） | 0/9（0.00%） / 9/9（100.00%） |
| D | 90 | 12/90（13.33%） / 78/90（86.67%） | 12/90（13.33%） / 78/90（86.67%） | 3/90（3.33%） / 87/90（96.67%） |
| 命中位置 | 50 | 26/50（52.00%） / 24/50（48.00%） | 26/50（52.00%） / 24/50（48.00%） | 6/50（12.00%） / 44/50（88.00%） |
| 唯一录制文件 | 26 | 14/26（53.85%） / 12/26（46.15%） | 14/26（53.85%） / 12/26（46.15%） | 3/26（11.54%） / 23/26（88.46%） |

## 9. 准确率、混淆矩阵与论文口径

全量可判定率分母是 561 个候选位置。准确率只接纳同任务、已由真人给出确定答案，且回放命中真实缓存、模型给出确定答案的交集。五个组的三个字段准确率分母均为 0，均待真人基准。全量见下表（矩阵完整标签与所有单元在 M，含「不确定」的轴行/列保留，本轮全是零）。来源：A、J、M。

| 字段 | 准确率分子 | 准确率分母 | accuracy / status | coverage_rate | uncertain_rate | 矩阵行/列 |
| --- | ---: | ---: | --- | ---: | ---: | --- |
| obligor | 0 | 0 | null / pending_human_labels | 4.63% | 95.37% | 13 / 13 |
| direction | 0 | 0 | null / pending_human_labels | 4.63% | 95.37% | 5 / 5 |
| condition | 0 | 0 | null / pending_human_labels | 1.07% | 98.93% | 3 / 3 |

| 字段 | 全行双模型一致率（W45 既有口径） | 双方都确定时的一致率（§3.3） |
| --- | --- | --- |
| obligor | 35/47（74.47%） | 21/25（84.00%） |
| direction | 29/47（61.70%） | 14/20（70.00%） |
| condition | 39/47（82.98%） | 37/40（92.50%） |

人工代词题的 parties 指代一致性为 **4/4**。同 4 个位置的「整条承担主体」答案，仅 1 同值、3 异值，两者不是同一道题。旧 W45 输出中的跨任务 measured 字段留在历史收据，不作为准确率。来源：A、W45h、W47。

| 论文可写 | 论文不可写 |
| --- | --- |
| 三种分母下的可判定/不确定、双模型一致率及四道题的指代一致性 | 方向、人机、法律适用或整系统准确率；把人工代词题写成模型方向正确率 |
| 固定缓存可复算、回退位置和拒答分列 | 双模型一致代表两位真人同意；同一缓存两次一致代表在线重答稳定 |

以下强制限制按指令原文核对：

- 可判定率（coverage_rate）与准确率（accuracy）必须同时报
- 不确定是单独的一类，**不进准确率分母**，但要进 `uncertain_rate`。
- **分母为 0 时：`accuracy=null` 且 `accuracy_status='pending_human_labels'`**
- **不许把 `synthetic_test_fixture` 来源的缓存计入真实统计**
- 两者不是同一道题

## 10. 诚实性字段与 join

47 行模型代标注来自 GPT/Codex r1、Yuki 侧模型 r2；`adjudicated_*` 是合并值。真人抽检只来自 owner 的代词题。标注三元键 `(sample_id, clause_index, candidate_record_id)`，47/47 唯一命中、0 未命中、0 重复。`pending_label` 与 `needs_manual` 按行互斥；有任一待标签字段的行共 47。`invalid_values=[]`。来源：A、J。

| 字段 | 实测值 |
| --- | --- |
| `human_reviewed` | `4` |
| `same_task_human_rows` | `0` |
| `model_annotated_rows` | `47` |
| `annotated_rows` | `47` |
| `adjudicated_rows` | `0` |
| `model_merge_rows` | `47` |
| `pending_label` | `37` |
| `needs_manual` | `10` |
| `invalid_value_count` | `0` |
| `recorded_model_responses` | `26` |
| `pairs_with_recorded_response` | `50` |
| `pairs_total` | `561` |
| `sample_count` | `192` |
| `provider_response_calls` | `0` |
| `external_requests` | `0` |
| `blocked_external_attempts` | `0` |
| `actual_model` | `deepseek-flash` |

`label_source`：obligor=mixed（包含人工代词题）、direction=model_generated、condition=model_generated。模型代标注没有作为方向真值。

## 11. 文件清单

[逐文件路径、字节数、SHA-256 与总字节数](evidence/W38/file_manifest.json)。清单排除自身，最终回报列出清单自身摘要及含清单总量。所有旧证据、标注和评测集均保留。

## 12. 未达项

- G4 字面差 1 个路径：指令写 W37，固定摘要属于 W47，见第 4 节。内容未变。
- G6 字面差 24 个：位置命中和唯一录制不是同一单位。26 个真实文件逐个绑定，50 个命中位置逐个核对；未改数字来过门禁。
- 方向准确率待同种问题的真人标注；本轮没有增加真人方向标签、模型调用、正式索引或产品变化。未 push，不启动下一轮。
- 其余 G1、G2、G3、G5、G7、G8、G9 通过。最大受监控进程树工作集采样 819,200,000 B，保守峰值 1,224,028,160 B，低于 1,300,000,000 B；来源 V。

证据路径及全量 SHA-256：

| 标号 | 路径 | SHA-256 |
| --- | --- | --- |
| B | [docs/reports/evidence/W38/boundaries.json](../../docs/reports/evidence/W38/boundaries.json) | `4c0a168b1c14f506c7de1f7fc8ab3512e7acf1d48827c453ebcdcf0047f9ddd9` |
| D | [docs/reports/evidence/W38/differences.json](../../docs/reports/evidence/W38/differences.json) | `f06342cc2847eee9ba7950ae375972f67c8edcd5cf3ce3469cc47b5fbe6dd5a1` |
| V | [docs/reports/evidence/W38/verification.json](../../docs/reports/evidence/W38/verification.json) | `6c276b5143865aa56fa29873018e5341c203098ee9f2e15d73912273c727555e` |
| N | [docs/reports/evidence/W38/number_gate.json](../../docs/reports/evidence/W38/number_gate.json) | `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912` |
| R | [docs/reports/evidence/W38/replay/checks.json](../../docs/reports/evidence/W38/replay/checks.json) | `c77ee2fec1dbb6bad3f38379630879d9b88e2013f157bb6110e062412915f98b` |
| A | [docs/reports/evidence/W38/accuracy/checks.json](../../docs/reports/evidence/W38/accuracy/checks.json) | `188789a6681b7cc25a28fd42dae9785298e2277b56864d1f75d995895ca74956` |
| J | [docs/reports/evidence/W38/labels_join_report.json](../../docs/reports/evidence/W38/labels_join_report.json) | `2106b0369b66e243b934b244d0f5c2926d6ec8672a8819579cab7fde0eacec2d` |
| M | [docs/reports/evidence/W38/accuracy/confusion_matrices.json](../../docs/reports/evidence/W38/accuracy/confusion_matrices.json) | `8dbf1276895d1d40bc886a52de91c5b9b157f7596296afe177ca1e234c858d3a` |
| L | [docs/reports/evidence/W38/runs/evaluation.txt](../../docs/reports/evidence/W38/runs/evaluation.txt) | `5f8cc7b53ee169d4a5a81f44385ec16e2078381b013cf2dc72e652ec2dc31d58` |
| F | [docs/reports/evidence/W38/replay/fixture_appendix.json](../../docs/reports/evidence/W38/replay/fixture_appendix.json) | `12586d6cd80df74290761e92477316ad9ed7cd038cada9cf38ff6f02a277f293` |
| W45r | [docs/reports/evidence/W45/task3_human_62698f3/w45_replay_checks.json](../../docs/reports/evidence/W45/task3_human_62698f3/w45_replay_checks.json) | `8d29f33704d1c6997fd0e2046a2914bf2e9b108f5d04ce30ec9a055195724bbf` |
| W45h | [docs/reports/evidence/W45/task3_human_62698f3/w45_human_eval.json](../../docs/reports/evidence/W45/task3_human_62698f3/w45_human_eval.json) | `999c22687c29419ff6724262d3943c7f7bef719cc6b32bcaa33e5ebb7cf570c0` |
| W47 | [docs/reports/evidence/W47/direction_metrics.json](../../docs/reports/evidence/W47/direction_metrics.json) | `e1eb66e8418b01159fcef0cde4f3dfb253afabb036fe1ca05def1b77760ffed7` |
| W48 | [docs/reports/evidence/W48/verification.json](../../docs/reports/evidence/W48/verification.json) | `5a9ecc4c72e40931cab5ad1a6c0b6e6018154e1af9013e4f291ae7ef0c9f3a1f` |
