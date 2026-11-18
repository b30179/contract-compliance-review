# W45 显式当事人通道与真实录制回放

本次 §4 复跑验证 21 条真实录制，并使用 4 行人工承担主体判定。承担主体准确率为全回放 0/4、录制命中 0/2。方向和条件准确率待人工标注。

## 1. HEAD 与提交范围

受控复跑基线为 `00efbef054f229e6cb794e37098d867b850508d3`。人审输入由 `62698f3` 提交。上一轮 17 条录制的证据固定在 `d1a35e7`。
提交前工作区包含本轮交付以及 9 项既有未跟踪资料。后者排除在提交范围外，收尾提交号见交付回报。

## 2. D1–D6 差异表

| 编号 | 指令值 | 本次实跑 | 说明 |
| --- | --- | --- | --- |
| D1 | dabefd5 | 00efbef054f229e6cb794e37098d867b850508d3 | 首查为 62698f3。导出复跑基线前仓库另有独立文件提交，复跑以 00efbef 为准。 |
| D2 | 01bb5240… | b402557d4cf9af515c1806e63941803328bbd9fd5c3d16baf0e483c6441ed0f6 | 已在此前任务一升级，本次未改方向层。 |
| D3 | W43-direction-2 / 8be3207f… | W45-direction-3 / 8be3207f0f99344efb74fb1deb049dc954275757eca7bbc96fbf5ee295968bd9 | 版本为任务一升级值，提示词正文相同。 |
| D4 | 组合 1427 / 268 / 0，裸跑 1409 / 268 / 0 | 开工与收尾均为组合 1436 / 268 / 0，裸跑 1418 / 268 / 0 | 均为本次实跑。 |
| D5 | 43 / 41 / 0 / 2 | 43 / 41 / 0 / 2 | 一致。 |
| D6 | 164 / 76 / 240 | 164 / 76 / 240 | 一致。 |

## 3. 任务一

`src/services/direction.py` 改前 SHA-256 `01bb5240e1da4f02ef1d2efa0db9081a2f1f22f3646054f1bbb346fd4d4aa086`，改后 `b402557d4cf9af515c1806e63941803328bbd9fd5c3d16baf0e483c6441ed0f6`。
`PROMPT_VERSION` 从 `W43-direction-2` 改为 `W45-direction-3`。提示词正文的前后 SHA-256 均为 `8be3207f0f99344efb74fb1deb049dc954275757eca7bbc96fbf5ee295968bd9`。
非空字典优先作为显式当事人。其他输入由原文提取，提取不到时来源为 none。每对 provenance 写入实际来源和排序后的键名。空映射的 user 请求仍省略 parties。缓存键公式、证据校验和请求绑定未改。
`src/services/parties.py` SHA-256 `138411d7807a1724545dfcf97eda88076598f821e18e16ead4214ee8543bcc1b`，逐字节未变。
新增 6 个测试。用真实本地 DirectionCache 验证相同绑定可重复导入和读取，以及改变当事人后抛出预期的 cache_binding_mismatch。测试夹具单列来源。

- `test_explicit_parties_take_precedence_and_report_payload_source`
- `test_missing_explicit_parties_use_document_definitions`
- `test_empty_explicit_parties_are_equivalent_to_omission`
- `test_no_available_definitions_are_reported_as_none`
- `test_request_body_adds_parties_only_when_nonempty`
- `test_cache_reimports_the_same_binding_and_rejects_changed_parties`

初次全量回归保留了失败收据。唯一失败是 W43 的提示词版本断言仍固定为 W43-direction-2。经 owner 明确授权，tests/test_w43_direction_parties.py 只同步这一处断言，提示词正文与枚举等其余断言未动。
该测试文件改前 SHA-256 `e3536453d9970a3aff03212b4091d927d9805bb9895aed537867c86f46d87963`，改后 `406613ccf9efe39ad5d17376179bee5bf7c6323c1ef6582af03c535f1638f78f`。

§4 复跑向两份评估脚本增加 --out-dir，以便为新输入保留独立产物。人工评估读取显式 human_* 列。任务一的内容由原提交继承。

## 4. 任务二

[paired_inputs_v2.json](evidence/W45/paired_inputs_v2.json) SHA-256 `0ee2cefdf8a58f707d0a2ebdb08dabc4976feac82d90cec28a9d77c24335146d`。
冻结输入 SHA-256 `0df09589311830eb34c23e1679ce6981fb1783cd0556e2f61fad3cc319ffbe06`。只在 192 条的 rule_result 中追加 parties 与 parties_source。移除两字段后的对象与冻结行逐字段相等，168 个 PDF 来源条款逐字核对了帧内偏移。
当事人定义覆盖 156/192 个样本（81.25%），458/561 个候选对带映射。覆盖只统计输入上下文。
按 W32 的原规则重建两种帧。统一用紧凑帧抽每文档映射，保留所有原条款的原有帧、偏移、规则结果和候选。太保的「我／们」在该已登记帧中连续。pairs 的 parties_source 指定义来自文档，annotate 收到显式字典时的 provenance 记为 payload。枚举值与原文引证分别留存。

| PDF | 带定义样本 | 当事人映射 | 紧凑帧原文及偏移 [start,end) | 帧 SHA-256 前 12 位（LF / 紧凑） |
| --- | ---: | --- | --- | --- |
| caixin.pdf | 64 | 您 → 投保人，我们 → 保险公司，本公司 → 保险公司 | “您”指投保人 [80,87)，“我们”、“本公司”均指财信吉祥人寿保险股份有限公司 [88,114) | c6e68607a385 / a51ad78ee117（匹配） |
| cpic.pdf | 24 | 您 → 投保人，我们 → 保险公司，本公司 → 保险公司 | “您”指投保人 [888,895)，“我们”、“本公司”均指中国太平洋人寿保险股份有限公司 [896,923) | cde550137a78 / b089b001ff9f（匹配） |
| junlong.pdf | 0 | {} | 无明确定义 | 4aa9739631b4 / 4c928f2898d0（匹配） |
| sunshine.pdf | 0 | 您 → 投保人，我们 → 保险公司，本公司 → 保险公司 | “您”指投保人 [1024,1031)，“我们”、“本公司”均指阳光人寿保险股份有限公司 [1032,1056) | 130f1a6e379e / 80e9ec41fd95（无登记） |
| tongfang.pdf | 68 | 您 → 投保人，我们 → 保险公司 | “您”指投保人 [706,713)，“我们”指同方全球人寿保险有限公司 [714,731) | 98b5c7e8bf21 / fbabacdb70ac（匹配） |

君龙仅有一页免责条款。阳光有定义，但冻结样本没有来自这份 PDF 的行。另有 24 个样本来自非 PDF 来源，保留空映射。
两次从原文件重建，pairs v2 与收据逐字节相同。完整哈希和定义位置见 [pairs_receipt.json](evidence/W45/pairs_receipt.json)。

§4 用已验收的同一份 pairs v2。续跑重新逐行核对剔除两个新增字段后的冻结值、五份来源 PDF 的文件 SHA-256，以及收据内八个帧登记值。

## 5. 真实录制回放与可判定率

从所有录制的 `provider_response.model` 读到 `deepseek-flash`，同时用作 DirectionConfig 的 model 与 model_alias，temperature=0.0。
冻结 bench 默认 model=None 会让缓存读取返回 actual_model_pending。此处显式配置后调用冻结 evaluate_rows，重用已验收的 annotate 显式当事人通道。规则和义务定位输出仍执行原断言。
两遍在同一输入上得到相同字节，SHA-256 均为 `bb6df7b2bba12c01e37c284bbaabacd229c599f2a01374508ea811039aa3a1dd`。独立的 --verify 进程重新计算并逐文件比对。
实际 192 个样本、561 个候选对位置。21 个缓存文件全部命中，共覆盖 40 个位置，其中 19 个文件各对应两个位置，2 个文件各对应一个位置。前次 17 个文件哈希保持一致，新增 4 个缓存覆盖 8 个位置。
cache_binding_mismatch=0，cache_miss=521，fallback=521，actual_model_pending=0。回退三字段均为不确定。
provider_response_calls=0，external_requests=0，blocked_external_attempts=0，schema_errors=0。

| 字段 | 全部候选对位置 | 命中录制的候选对位置 | 按唯一录制文件去重 |
| --- | ---: | ---: | ---: |
| obligor | 20/561（3.57%） | 20/40（50.00%） | 11/21（52.38%） |
| direction | 20/561（3.57%） | 20/40（50.00%） | 11/21（52.38%） |
| condition | 4/561（0.71%） | 4/40（10.00%） | 2/21（9.52%） |

表中比率是字段可判定率。缓存复用明细保留每次命中的样本和条文标识。
[第一遍](evidence/W45/task3_human_62698f3/w45_replay_pass1.json) · [第二遍](evidence/W45/task3_human_62698f3/w45_replay_pass2.json) · [回放收据](evidence/W45/task3_human_62698f3/w45_replay_checks.json) · [缓存复用明细](evidence/W45/task3_human_62698f3/checks.json)

## 6. 人工准确率与双模型一致率

所选 CSV 是 `docs/labels/direction_merged_with_human.csv`，SHA-256 `5271e98a4b370331f8c46f0151437dcd6380efcf42a2ffa4074054b57792e248`。47 行均与冻结候选位置唯一匹配。
核对 47 行，原合表字段逐格一致。人工答案来自 human_*，来源为 owner_pronoun_task_2026-11-18。adjudicated 三列的预填属于双模型合并结果，单列统计。
human_reviewed=4，accuracy=`{"condition": null, "direction": null, "obligor": 0.0}`，accuracy_status=`measured`。

| 字段 | 双模型 agreement | 合表预填非空 | 全回放人工准确率 | 录制命中人工准确率 |
| --- | ---: | ---: | ---: | ---: |
| obligor | 35/47（74.47%） | 43 | 0/4（0.00%） | 0/2（0.00%） |
| direction | 29/47（61.70%） | 41 | null（0 行，pending_human_labels） | null（0 行，pending_human_labels） |
| condition | 39/47（82.98%） | 44 | null（0 行，pending_human_labels） | null（0 行，pending_human_labels） |

一致率包括双方都选择不确定的行。人工准确率按各字段获人工判定的行计分，录制命中口径另限制在真实响应相交子集。
每套矩阵的枚举维度为 13×13、5×5、3×3。承担主体矩阵的计数和为全回放 4、仅录制 2。方向和条件矩阵的计数和为 0。

| 样本与候选 | 人工承担主体 | 回放承担主体 | 来源 |
| --- | --- | --- | --- |
| `A-caixin-008-00` / `china-law:1983` | 保险公司 | 不确定 | 缺录制回退 |
| `D-025` / `china-law:1957` | 投保人 | 保险公司 | 录制 |
| `D-027` / `china-law:1990` | 保险公司 | 不确定 | 录制 |
| `D-030` / `china-law:1977` | 保险公司 | 不确定 | 缺录制回退 |

[人工评估收据](evidence/W45/task3_human_62698f3/w45_human_eval.json) · [混淆矩阵](evidence/W45/task3_human_62698f3/w45_confusion_matrices.json)

## 7. G1–G8

| 门禁 | 结果 | 实测证据 |
| --- | --- | --- |
| G1 | 通过 | 组合 1436 / 268 / 0，裸跑 1418 / 268 / 0。 |
| G2 | 通过 | 43 / 41 / 0 / 2，前后数字门禁输出字节相同。 |
| G3 | 通过 | 164 / 76 / 240，越权路径 0。 |
| G4 | 通过 | 七项冻结摘要全部一致。 |
| G5 | 通过 | 192 样本、561 对，8 个登记帧匹配，阳光 2 帧无登记。 |
| G6 | 通过 | 21 条真实录制，绑定失败 0，两遍文件一致，外呼 0。 |
| G7 | 通过 | 4 个人工主体标签，实测 0/4 和 0/2。方向与条件均为 null，完整枚举矩阵。 |
| G8 | 通过 | 两套可判定率和人工准确率分别计数，原 .env 内容未读取。 |

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
.venv\Scripts\python.exe -B -m pytest -q
.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json
.venv\Scripts\python.exe -B scripts/w45_direction_eval.py --out-dir docs/reports/evidence/W45/task3_human_62698f3
.venv\Scripts\python.exe -B scripts/w45_direction_human_eval.py --out-dir docs/reports/evidence/W45/task3_human_62698f3
.venv\Scripts\python.exe -B scripts/w45_direction_eval.py --out-dir docs/reports/evidence/W45/task3_human_62698f3 --verify
.venv\Scripts\python.exe -B scripts/w45_direction_human_eval.py --out-dir docs/reports/evidence/W45/task3_human_62698f3 --verify
```

- [baseline-combined](evidence/W45/task3_human_62698f3/runs/baseline-combined.txt) `1436 passed, 268 subtests passed in 261.73s (0:04:21)`，退出码 0。
- [baseline-bare](evidence/W45/task3_human_62698f3/runs/baseline-bare.txt) `1418 passed, 268 subtests passed in 233.07s (0:03:53)`，退出码 0。
- [final-combined](evidence/W45/task3_human_62698f3/runs/final-combined.txt) `1436 passed, 268 subtests passed in 235.93s (0:03:55)`，退出码 0。
- [final-bare](evidence/W45/task3_human_62698f3/runs/final-bare.txt) `1418 passed, 268 subtests passed in 234.21s (0:03:54)`，退出码 0。

组合和裸跑均在独立物理副本后台串行执行。Windows GetProcessMemoryInfo 实测最高单进程工作集 600,621,056 B。回放和人工评估在原仓库由网络及写保护钩子监管，仅写 W45 续跑证据。
另在隔离副本用原 17 条录制和符合原摘要的标签 CSV 复验旧默认目录，两份历史输出均通过逐字节检查。准备过程中发现 Git 归档换行和实读 CSV 换行不同，原日志已保留。
[数字门禁输出](evidence/W45/task3_human_62698f3/w45_number_gate.json) · [构建和运行收据](evidence/W45/task3_human_62698f3/checks.json)

## 8. 保护面

164 份跟踪成员逐字节一致，76 份本地产物的大小、mtime 和存在性一致，原 240 个成员全部保留。越权路径和禁止新增均为 0。
核对旧 W32 缓存 85 个、新 W45 缓存 21 个及 W44 文件 101 个的 SHA-256。此前方向层与 W43 测试的一次性授权变更保留原登记，本次两份 §4 评估脚本登记改前、改后摘要，并新增一套独立收据。
[分层保护收据](evidence/W45/task3_human_62698f3/boundaries.json)

## 9. 七个冻结摘要

| 对象 | SHA-256 |
| --- | --- |
| `scripts/w32_direction_bench.py` | `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248` |
| `scripts/w32_direction_cache.py` | `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463` |
| `scripts/w37_direction_human_eval.py` | `98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207` |
| `tests/test_w37_direction_human_eval.py` | `34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03` |
| `src/agents/report_generator.py` | `d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6` |
| `docs/reports/evidence/W32/` | `a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f` |
| `docs/reports/evidence/W32/cache_replay/` | `77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433` |

## 10. 未达项与后续输入

承担主体负结果仅来自这 4 行，其中两个确切候选缺录制。后续优先补齐 A-caixin-008-00 / china-law:1983 和 D-030 / china-law:1977 的请求绑定，再补方向和条件人工标注。现有录制的两行中，D-025 主体与人工不同，D-027 返回不确定。
本轮未发起外部请求、未调模型、未重跑检索或重建索引、未修改评测样本和标签、未开始 W38。

| §4 脚本 | 改前 SHA-256 | 改后 SHA-256 |
| --- | --- | --- |
| `scripts/w45_direction_eval.py` | `00aa52eccdab2d6807c9227da7a14c7f79f26910fbf4f5c444f6dc8c423df40e` | `14f030894d361f86077d8ebecdaa0159c78c897ac935bd080597f00e4d6d4b24` |
| `scripts/w45_direction_human_eval.py` | `5a95c26ab8821320dd516254f2d1915ce1b0573891da69e08aa2889773ebd32b` | `61277dd61d479e20b330066f98f82895723b44e1e98a2ce55fd2f10949ffbeb2` |

[本次全部文件的 SHA-256 清单](evidence/W45/task3_human_62698f3/checks.json)。前两次证据原样保留，[17 条录制阶段](evidence/W45/task3/checks.json)的报告和脚本摘要绑定当时的提交。
