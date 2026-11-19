# W48 正式库 plan-only 与克隆回滚实跑

G1–G8 全部通过。 正式库未激活、未写入；本轮只在仓库外物理副本切换并回滚。本报告的证据路径相对本目录，提交以本报告所在的本地 Git 提交为准。

## 1. 开工差异 D1–D6

- D1：实测开工 HEAD `66e56dc01ebe998810ca57ca26dd9d5e76049012`，比指令所列 `20d0ebf` 多以下提交：
- `2f6ff70 docs: 增加 W48 开工指令（正式库 plan-only 门禁重跑 + 克隆库激活回滚演练）`
- `66e56dc W46b verify offline scan OCR and recover Windows adoption locks`
- D2：两个开工命令同分母实跑。combined `1469 passed, 268 subtests passed in 340.59s (0:05:40)`；bare `1451 passed, 268 subtests passed in 315.83s (0:05:15)`。相较 W47 历史同口径 1460/1442 分别 +9/+9，与 W46b 收尾实测 1469/1451 相同。增加来自 W46b 的 OCR 镜头 7 项及采纳锁 2 项（持空字节的 3 写进程、已有空锁文件恢复）。
- D3：数字门禁重跑总计 43，41 相符、0 不符、2 撤回。
- D4：跟踪 164 / 本地产物 76 / 成员 240；与 W42 分层口径一致。
- D5：正式库 fingerprint、法规 SHA、合格条数与 W30 一致；活动索引 7 文件中 1 个开工前已经不同，见第 6 项逐文件对照；整个正式索引根另有历史快照，合计 51 个文件。
- D6：候选窄库存在；按当前 `_snapshot()` 实测 23784 条，fingerprint、法规 SHA 与 W30 一致。

## 2. 任务一：原始 CLI 与新的准入收据

物理候选副本工作目录：`C:\Users\MrMW\AppData\Local\Temp\codex-w48-fwimyz3m\gate-project`。`nohup` 后台时间 **16.298 秒**。W28 报 `live_reused_snapshot`，未建索引；本轮检索代码与原库一致。以下是实跑命令（冻结 gold、别名表、映射及 baseline 用 CLI 原默认）：

```text
D:\ZM\基于多Agent协作的合同合规审查系统\.venv\Scripts\python.exe -B scripts\w28_retrieval_gate.py --laws .runtime\w29\narrow-20261111-r5\data\processed\laws.jsonl --index-root .runtime\w29\narrow-20261111-r5\indexes --probe-laws data\processed\laws.jsonl --cases data/processed/cases.jsonl --out C:\Users\MrMW\AppData\Local\Temp\codex-w48-fwimyz3m\retrieval_checks.json
```

- [准入 checks.json](threshold_20261119/checks.json) SHA-256 `009a3df6cf908fb4f51459919b8d58069869980cc6566cdf050398bad7dfa90d`。
- [W28 原始 JSON](threshold_20261119/retrieval_checks.json) SHA-256 `05f88080a031921d3ce8522de4cefdf8fe0fc8ba5f4269ed53599332910f9f93`，与 CLI 写入的原始字节相同。
- `code_sha256` 四项实测全部等于当前 `code_identity()`；`src/rag/index.py` 为 `6c023c41a4c678fb6cdee003d3e81dbdb1140782daeb56d55fb7d7d3ffca22ac`。正式语料仅供冻结自检索探针文本，实际搜索对象是候选活动索引。副本 manifest 仅迁移 `index_directory`、`laws_path`；输入文件摘要与冻结资料见收据。

## 3. 任务一：准入结果与失败诊断

`validate_admission()` **全部满足**，15/15 项为真。覆盖 46/55，Hit@1/3/5/10 6/8/8/9，production Hit@3 8，Recall@3 0.17391304347826086，MRR 0.151268115942029，自检索首位 6/6，冻结基线 `passed=true`。

独立标题统计实跑 1.343 秒，分母 8523 次引用，presence/eligibility 均为 0.345418279948375，`truly_missing=4265`。初次误用 W28 的默认 v1 映射统计标题，`truly_missing=4428` 超出原阈值 4301，`validate_admission()` 拒绝，[失败诊断](threshold_20261119/diagnostic_titles_v1.json)原字节保留。W30 报告锁定了标题统计独立使用候选 v3；从该已冻结本地映射和现有来源重算。检索原始结果、两套映射、准入条件与阈值未改。

## 4. 任务二：默认参数兼容

默认仍读取 W30 证据、候选 r5 与 `.runtime/w30` 的新输出路径。新选项可选择证据目录、输出目录、候选目录；新的输出仍须在许可目录内且不存在。`validate_admission` 函数原文、计划输出结构、五步与限制文案相同。新旧入口对同一真实历史默认收据都拒绝（检索代码摘要过期）；同一隔离成功夹具的 JSON 与 stdout 字节相同，计划 SHA `741470f9448a969c7a3e0ed26f1911749b2b5a9efb51f8ff3a968439a97c4a0c`，非活动/既有写入目标均被拒绝。`tests/test_w30_promotion.py` 三条原测试定义未改，展开实测 `8 passed in 10.94s`。

## 5. 任务三：新计划

[新计划](promotion_20261119/plan.json) SHA-256 `9942dbda9f3e3a93076f869b5981399bb3a5292dbf04098f4c69d4f7d537c564`。`status=awaiting_owner_confirmation`、`activated=false`、`formal_writes=0`。原入口对当前候选身份、正式条数和 S0 正文逐条通过。首次从仓库根启动时，依赖读取原 `.env` 被离线隔离守卫拒绝，未输出文件；从外部工作目录以原脚本绝对路径重试成功，环境检查的失败日志保留在[实跑输出](verification_stdout.txt)。

```text
D:\ZM\基于多Agent协作的合同合规审查系统\.venv\Scripts\python.exe -B D:\ZM\基于多Agent协作的合同合规审查系统\scripts\w30_candidate_promotion.py --receipt D:\ZM\基于多Agent协作的合同合规审查系统\docs\reports\evidence\W48\threshold_20261119\checks.json --evidence-dir D:\ZM\基于多Agent协作的合同合规审查系统\docs\reports\evidence\W48 --out-dir D:\ZM\基于多Agent协作的合同合规审查系统\docs\reports\evidence\W48\promotion_20261119 --candidate-dir D:\ZM\基于多Agent协作的合同合规审查系统\.runtime\w29\narrow-20261111-r5 --out D:\ZM\基于多Agent协作的合同合规审查系统\docs\reports\evidence\W48\promotion_20261119\plan.json
```

## 6. 任务三：正式与候选现场身份

| 库 | 合格记录 | JSONL 实际行 | fingerprint | laws SHA-256 |
| --- | ---: | ---: | --- | --- |
| formal | 23160 | 30523 | `77b9dca1e83dbc29765edffce0b8d58c14ffb828435fde21107e9e2df17f3a5a` | `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc` |
| candidate | 23784 | 23784 | `32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762` | `648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151` |

两个库的 fingerprint、合格记录数与 laws SHA-256 均与 W30 旧计划一致。以下为正式活动快照的本轮 SHA-256；只有 SQLite 相对 W30 档案变化，且记录于开工快照。W30 的旧文件与本轮库都没有改来消除差异。

| 活动索引文件 | W48 SHA-256 | W30 对照 |
| --- | --- | --- |
| `manifest.json` | `27ef92c0c00672ab954e15cd6c27bf0868931b7ee7b318bac223e1c5e129b80a` | 同 W30 |
| `chroma/chroma.sqlite3` | `beef7ad33f6c72cd76c6254c9b84429e26aaad44780983cd9e4015e0cdfb0b29` | W30 为 `ef31cceab21952b04645feb28b59a8d611f93141c87f02820bffce6bc4ebe4d7` |
| `chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/data_level0.bin` | `d86274f274247c8494ab3c19a44cf4916496ace02fcf44071297f3d270473662` | 同 W30 |
| `chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/header.bin` | `b1f034203d9d43e627486fc2c7a19c3c33c13985821913125ecadf8c35a2ad3d` | 同 W30 |
| `chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/index_metadata.pickle` | `2707da6235b97f9cf55b42397ca2dacafb2ab5aa74a9a9aa3e26561ad2885ebb` | 同 W30 |
| `chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/length.bin` | `ea210f0df34d2e6d20662ba0fd774f2b816bcdef5561d1c507408631557c4add` | 同 W30 |
| `chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/link_lists.bin` | `0b933d8b91a2f16a4dddd93879b3de2afc5e6d55303ca3e4d9bf1576b3151b9d` | 同 W30 |

## 7. 任务四：真实克隆切换与回滚

临时克隆 `C:\Users\MrMW\AppData\Local\Temp\w48-promotion-qo7qmxif\clone`。全物理复制；未复制真实 `.env`、Git 元数据或 MySQL 业务数据；法规向量索引仍包含 SQLite。候选复制、切换与校验共 **20.064 秒**（移动 0.036 秒）；恢复及 SHA/逐字节核验共 **37.891 秒**（移动 0.033 秒）。整个收据探针 144.087 秒。切换时只调整候选**副本**活动 manifest 的两个物理路径字段。

| 阶段 | laws SHA-256 | 整个索引根摘要 | 文件数 |
| --- | --- | --- | ---: |
| clone_before | `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc` | `8a5c9ec7e0fb4adab85f719cfccac32e90411cbc6f75465510c54192e0e23bc4` | 51 |
| clone_switched | `648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151` | `ae3d71fff8bbd656ea8f346111c204214fe51be3cf5e1e6de2b65f2001c5fd95` | 14 |
| clone_after | `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc` | `8a5c9ec7e0fb4adab85f719cfccac32e90411cbc6f75465510c54192e0e23bc4` | 51 |

## 8. 任务四：实库和克隆前后对照

| 阶段 | laws SHA-256 | 整个索引根摘要 | 文件数 |
| --- | --- | --- | ---: |
| formal_before | `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc` | `8a5c9ec7e0fb4adab85f719cfccac32e90411cbc6f75465510c54192e0e23bc4` | 51 |
| formal_after | `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc` | `8a5c9ec7e0fb4adab85f719cfccac32e90411cbc6f75465510c54192e0e23bc4` | 51 |

[回滚收据](promotion_20261119/clone_rollback.json) SHA-256 `2fe6f788de32463651d6a06184902727d7af5acbd7531b4347938e6147c83260`；`formal_writes=0`、`activated=false`、`clone_activated=true`、`rollback_verified=true`。整套文件相对路径一致，回滚后逐字节比对为 `true`，临时目录已清理。另用独立小夹具让第二个替换件缺失，真实部分切换失败后用原恢复函数恢复了两处原字节。克隆演练验证文件切换；没有把新库启动为产品服务。

## 9. 任务五：Runbook

[切换草案](promotion_runbook.md)，**8** 个核心步骤，含审批、门禁、停服、备份、暂存、切换、产品核对和故障回滚。正式改动等 owner 明确同意后才能执行。

## 10. G1–G8 和内存

| 门禁 | 结果 | 本轮依据 |
| --- | --- | --- |
| G1 | 通过 | combined `1469 passed, 268 subtests passed in 335.96s (0:05:35)`；bare `1451 passed, 268 subtests passed in 275.10s (0:04:35)`；原 W17 多进程锁独立实跑 `1 passed in 10.15s`，修复提交 `66e56dc`。 |
| G2 | 通过 | 43/41/0/2，开工与收尾 stdout 逐字节一致，SHA `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912`。 |
| G3 | 通过 | 跟踪 164、本地 76、总 240。 |
| G4 | 通过 | 冻结文件 7/7、目录树 15/15；只登记 W30 入口参数化例外。 |
| G5 | 通过 | `awaiting_owner_confirmation / false / 0`。 |
| G6 | 通过 | 克隆恢复原字节，正式不变，清理完成。 |
| G7 | 通过 | 真跑收据、原失败诊断、隔离重试分别归档。 |
| G8 | 通过 | Windows `GetProcessMemoryInfo`；最大同步树工作集采样 1,047,142,400 B，保守峰值 1,117,220,864 B（`baseline-bare`），上限 1,300,000,000 B。 |

[验证与命令收据](verification.json) · [原始输出汇编](verification_stdout.txt) · [数字门禁 stdout](number_gate.json)。回归与 W28 命令用 `nohup` 后台日志运行；没有新增 pytest 收集项。

## 11. 保护面与提交范围

[保护面收据](boundaries.json) 按 W42 口径：跟踪文件逐字节 SHA 核对、本地产物比存在性/大小/mtime，不从历史归档覆盖本地。开工已有未跟踪项保留。`unauthorized_paths=[]`，`forbidden_additions=[]`。本轮参数化例外 `scripts/w30_candidate_promotion.py` 原 SHA `e25cbaeefec882d26796a3be0811bce70bea364db7ed6144542dac52abbf918b`，改后 SHA `a96ec6a193677293368e2510391094a252a5e78ce1f4f487bc5e8ccd0b00d37a`；两个 W32 冻结目录使用既有树摘要算法。

## 12. 未执行与 owner 决定项

**本轮未激活正式库。** 未停正式服务，未写正式库，未执行生产切换、产品上线或正式回滚；未联网下载、未重建全量索引。若将来切换，需要 owner 确认新计划/准入摘要、所用引用映射、停服时段、负责人及备份/回滚窗口。此轮只在本地提交，不 push，不启动下一轮。
