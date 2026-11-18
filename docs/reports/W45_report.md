# W45 显式当事人通道与可复现 pairs v2

任务一、任务二已完成。任务三缺真实录制，等 owner 通知后再跑。

## 1. HEAD 与提交范围

实际开工基线 `af848a00ac32404f233b86923f8ef146ca5b1651`。第一次查看时为 `3ae0da867903c940c45c391d96333f318e957a1a`，复跑前 W44 已独立提交。
提交前工作区含本轮文件与 9 项既有未跟踪资料，未纳入既有资料。W44 的 101 个文件逐字节复核一致。提交号见交付回报。

## 2. D1–D6 差异表

| 编号 | 指令值 | 实跑值 | 说明 |
| --- | --- | --- | --- |
| D1 | dabefd5 | af848a00ac32404f233b86923f8ef146ca5b1651 | 首次检查为 3ae0da8，W44 随后单独提交，验证副本以 af848a0 导出。 |
| D2 | 01bb5240… | 01bb5240e1da4f02ef1d2efa0db9081a2f1f22f3646054f1bbb346fd4d4aa086 | 一致。 |
| D3 | W43-direction-2 / 8be3207f… | W43-direction-2 / 8be3207f0f99344efb74fb1deb049dc954275757eca7bbc96fbf5ee295968bd9 | 一致。 |
| D4 | 组合 1427 / 268 / 0，裸跑 1409 / 268 / 0 | 组合 1430 / 268 / 0，裸跑 1412 / 268 / 0 | 实跑含已提交的 W44 新增测试。 |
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

## 5. 任务三前置检查

复查 `.runtime/w45/recorded-direction-cache` 时目录不存在，真实录制条目为 0。按 §4.0 停在任务二，没有生成回放或人工评估脚本与产物。
备案两种分母。全量固定为 561 对，已录命中分母待实跑。三字段的可判定率、真实缓存的 binding mismatch 及两遍模型回放一致性均未验。旧版 85 条录制按原始文件保留。
本轮显式调用计数为 provider_response_calls=0、external_requests=0，actual_model=null。冻结 bench 默认 model=None 会先回退到 actual_model_pending。后续回放应从真实缓存读取模型名并显式配置。

## 6. 人工口径与双模型一致

现有合表 47 行。人工仲裁专用表不存在。合表中的 adjudicated 值逐行验证与模型合并规则一致，已核验的人工判定行为 0。
人工准确率 accuracy=null，accuracy_status=pending_human_labels。混淆矩阵未生成。

| 字段 | 双模型同值数 / 47 | 双模型一致率 | 合表预填非空 |
| --- | --- | --- | ---: |
| obligor | 35/47 | 74.47% | 43 |
| direction | 29/47 | 61.70% | 41 |
| condition | 39/47 | 82.98% | 44 |

一致率是现有双模型输入表的只读核对，含双方同为「不确定」的行。人工基准评估未执行。 [标签来源收据](evidence/W45/label_inputs.json)

## 7. G1–G8

| 门禁 | 状态 | 证据 |
| --- | --- | --- |
| G1 | 通过 | 组合 1436 / 268 / 0，裸跑 1418 / 268 / 0。 |
| G2 | 通过 | 43 / 41 / 0 / 2 |
| G3 | 通过 | 164 / 76 / 240，越权路径 0，旧缓存 85 个原样保留。 |
| G4 | 通过 | 五个文件和两棵冻结树的摘要全匹配。 |
| G5 | 通过 | 192 个样本、561 个对，既有值逐字段一致。8 个登记帧匹配，阳光 2 帧无登记值。 |
| G6 | 待验 | W45 真实录制文件 0，未启动模型回放。 |
| G7 | 待验 | 人工评估未运行，已核验人工行 0，准确率为 null。 |
| G8 | 通过 | 原始 .env 内容未读，所有未验指标保留 pending/null。 |

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
.venv\Scripts\python.exe -B -m pytest -q
.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json
.venv\Scripts\python.exe -B scripts/w45_direction_pairs.py --verify
```

- [baseline-combined](evidence/W45/runs/baseline-combined.txt) 末行 `1430 passed, 268 subtests passed in 567.09s (0:09:27)`，退出码 0。
- [baseline-bare](evidence/W45/runs/baseline-bare.txt) 末行 `1412 passed, 268 subtests passed in 392.36s (0:06:32)`，退出码 0。
- [focused](evidence/W45/runs/focused.txt) 末行 `36 passed in 30.40s`，退出码 0。
- [after-combined](evidence/W45/runs/after-combined.txt) 末行 `1 failed, 1435 passed, 268 subtests passed in 405.86s (0:06:45)`，退出码 1。
- [after-bare](evidence/W45/runs/after-bare.txt) 末行 `1 failed, 1417 passed, 268 subtests passed in 367.70s (0:06:07)`，退出码 1。
- [authorized-assertion](evidence/W45/runs/authorized-assertion.txt) 末行 `1 passed in 0.62s`，退出码 0。
- [final-combined](evidence/W45/runs/final-combined.txt) 末行 `1436 passed, 268 subtests passed in 353.37s (0:05:53)`，退出码 0。
- [final-bare](evidence/W45/runs/final-bare.txt) 末行 `1418 passed, 268 subtests passed in 341.65s (0:05:41)`，退出码 0。

全部回归在外部副本 nohup 后台执行。Windows GetProcessMemoryInfo 实测最高单进程工作集 604,311,552 B。两套原命令复跑均保留原有用例，各新增 6 个用例。定向回归包含 W32 方向层原测试。
after-combined 与 after-bare 是获批同步断言前的记录。final-combined 与 final-bare 是同步后重新执行的门禁结果。

## 8. 保护面

跟踪 164 份逐字节一致，本地产物 76 份清单完整且元数据未变，共 240 个成员，越权路径 0。
authorized_modified_this_round 单列 direction.py 改前与改后 SHA-256。额外获批的 W43 测试版本断言单列 additional_owner_approved_test_assertion。两个文件均在 164 个跟踪成员之外。旧缓存的 85 个逐文件摘要以及 W44 文件核对一并保存。
[分层保护收据](evidence/W45/boundaries.json)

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

G6/G7 待验。下一次处理前，owner 可用此 pairs v2 和实际请求体摘要放入已录响应，人工仲裁另存为 direction_merged_with_human.csv 并保留来源。
本轮未联网、未调用模型、未重跑检索或构建索引、未将回退计为模型输出、未执行人工评估或进入下一轮。
旧模块首次导入查找原始 .env，保护钩子在读取前拦截。已切换到无 .env 的临时工作目录再载入，同一提取器重建通过。

| 本轮代码文件 | SHA-256 |
| --- | --- |
| `scripts/w45_direction_pairs.py` | `52ae3efc486819b2b8b7363cc52825fbf00e4cd78a6cd40f3d3b9addffc0b1b1` |
| `src/services/direction.py` | `b402557d4cf9af515c1806e63941803328bbd9fd5c3d16baf0e483c6441ed0f6` |
| `tests/test_w43_direction_parties.py` | `406613ccf9efe39ad5d17376179bee5bf7c6323c1ef6582af03c535f1638f78f` |
| `tests/test_w45_direction_pipeline.py` | `20ffb6abd9ad834e10c1b689f2f229eb22f2adc4e5bd890f87d07b6c5ff57de2` |

完整文件清单、摘要和命令收据见 [checks.json](evidence/W45/checks.json)。
