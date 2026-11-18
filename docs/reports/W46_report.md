# W46 交差线三件事

口径门禁与隔离浏览器演练已执行。正式库 dry-run 使用既有 W30 入口，回滚入口缺失，G6 未通过。

## 1. HEAD 与提交

开工 HEAD 为 067beb7a5adb0c908ef8862d0bdb4c34a6742645。W46 实跑期间有独立提交，收尾父提交为 410d74c3a4b9a6ff856d2c024cf2397196005af0。逐路径核对独立差异均是计划文件新增，验证用源码、测试和依赖无变化。
收尾前 origin 跟踪引用另有独立变化，已登记。本轮提交范围只包含授权的 W46 脚本、测试、报告和证据，收尾提交号见交付回报。
提交前保留 9 项既有未跟踪资料。未推送且未开始下一轮。

## 2. 回归

| 阶段 | 命令 | 结果 |
| --- | --- | --- |
| 基线实跑 · 组合 | `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py` | 1436 passed, 268 subtests passed in 347.30s (0:05:47)，0 failed。 [日志](evidence/W46/runs/baseline-combined.txt) |
| 基线实跑 · 裸 pytest | `.venv\Scripts\python.exe -B -m pytest -q` | 1418 passed, 268 subtests passed in 332.83s (0:05:32)，0 failed。 [日志](evidence/W46/runs/baseline-bare.txt) |
| 收尾 · 组合 | `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py` | 1443 passed, 268 subtests passed in 303.32s (0:05:03)，0 failed。 [日志](evidence/W46/runs/final-combined.txt) |
| 收尾 · 裸 pytest | `.venv\Scripts\python.exe -B -m pytest -q` | 1425 passed, 268 subtests passed in 282.86s (0:04:42)，0 failed。 [日志](evidence/W46/runs/final-bare.txt) |

## 3. 数字门禁

合计、匹配、不匹配、撤回为 43/41/0/2。开工与收尾输出逐字节一致。
[数字门禁输出](evidence/W46/number_gate.json) · [执行命令和退出码](evidence/W46/verification.json)

## 4. 保护面

164 份跟踪文件按 W42 SHA-256 一致，76 份本地产物元数据和清单一致，240 个成员均保留。越权路径、禁止新增均为 0。
本轮新增单列授权登记，分层校验见 [保护收据](evidence/W46/boundaries.json)。

## 5. 冻结面

| 对象 | 实测 SHA-256 |
| --- | --- |
| `scripts/w32_direction_bench.py` | `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248` |
| `scripts/w32_direction_cache.py` | `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463` |
| `scripts/w37_direction_human_eval.py` | `98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207` |
| `tests/test_w37_direction_human_eval.py` | `34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03` |
| `src/agents/report_generator.py` | `d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6` |
| `docs/reports/evidence/W32/` | `a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f` |
| `docs/reports/evidence/W32/cache_replay/` | `77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433` |

## 6. 文档口径

开工快照扫描 31 份文档、提取 498 个数字。纳入本报告后复扫 32 份文档、提取 512 个数字，共 601 项。
收尾 match=159，mismatch=1，archive_exempt=352，unparsed=89，missing_reference=69。
严格运行退出码 1。对已存在的 README 和 docs 路径执行 git diff --stat --diff-filter=CDMRT 的输出为空。原文摘要复核一致。

| 文档和行 | 文档值 | 权威值 | 来源 |
| --- | --- | --- | --- |
| README.md:56 | 1413 | 1443 | docs/reports/evidence/W46/verification.json |

[完整差异、缺引用和未解析项](evidence/W46/doc_consistency.json) · [人读差异表](evidence/W46/doc_consistency.md) · [开工扫描原件](evidence/W46/doc_opening/doc_consistency.json)

## 7. 八镜头演练

| 镜头 | 结果 | 实跑秒 | 步骤及产出 |
| --- | --- | ---: | --- |
| 1 上传真实合同 | ok | 20.279 | [镜头收据](evidence/W46/demo_scenes/01_upload.json) |
| 2 分层展示报告 | ok | 0.36 | [镜头收据](evidence/W46/demo_scenes/02_layers.json) |
| 3 逐候选溯源与断网阅读 | ok | 1.711 | [镜头收据](evidence/W46/demo_scenes/03_trace.json) |
| 4 多 Agent 执行留痕 | ok | 2.255 | [镜头收据](evidence/W46/demo_scenes/04_agents.json) |
| 5 方向判断三字段 | ok | 2.736 | [镜头收据](evidence/W46/demo_scenes/05_direction.json) |
| 6 扫描件 OCR | failed | 1.149 | [镜头收据](evidence/W46/demo_scenes/06_ocr.json) |
| 7 个人库、版本对比和履约 | ok | 23.896 | [镜头收据](evidence/W46/demo_scenes/07_library.json) |
| 8 效果与边界 | ok | 0.447 | [镜头收据](evidence/W46/demo_scenes/08_evidence.json) |

镜头 1 用指定原 PDF 真实上传，在独占 MySQL 保留分析结果，解析 17 条、返回 92 个候选位置。
镜头 3 逐条核对 92 个离线 HTML 候选溯源面板。断网 Chrome navigator.onLine=false，外部请求和资源条目均为 0。
镜头 6 未达成 OCR。指定 PDF 的 10 页都有文字层，产品实际未触发 OCR。需要含真实图像页的指定原件。
镜头 7 核实了认领、同一真实文件的两次持久化审查及无差异对比。手动履约检查返回 200，未找到确切到期日，事项和通知均为 0。
镜头 5 现场 92/92 对回退不确定，当前审查录制命中 0。W45 已归档的 21 个缓存文件与本机实时清点分开。
演练采用 20 分钟录屏预算，7/8 个镜头通过。准备副本后实跑 117.99 秒，含副本准备的进程监测耗时 243.683 秒。
[演练总收据](evidence/W46/demo_rehearsal.json) · [录前检查与风险](evidence/W46/demo_rehearsal.md) · [首次演练原件索引](evidence/W46/demo_attempts/initial/archive_index.json)

## 8. 正式库 dry-run

既有 W30 计划入口状态 blocked，退出码 1。formal_writes=0，activated=false，rollback_verified=false。总耗时 191.731 秒，计划命令耗时 7.213 秒。
实际阻塞为 ValueError: 检索代码已变，请重新跑门禁再制定计划。正式 laws、正式索引树和 W30 原产物与演练前一致，独立副本也未写入正式快照。
[dry-run 收据](evidence/W46/promotion_dryrun.json) · [runbook](evidence/W46/promotion_runbook.md) · [原计划日志](evidence/W46/runs/promotion-planner.txt)

## 9. 资源

实测最高单进程工作集 755,482,624 B，Windows GetProcessMemoryInfo 查询运行中进程的生命周期峰值，采样后代进程。

## 10. 门禁

| 门禁 | 状态 | 证据 |
| --- | --- | --- |
| G1 | 通过 | 组合 1443，裸跑 1425，各 268 subtests、0 failed。 |
| G2 | 通过 | 43/41/0/2。 |
| G3 | 通过 | 164/76/240，越权 0。 |
| G4 | 通过 | 7/7 摘要一致。 |
| G5 | 通过 | 门禁可运行，严格退出 1 揭示 1 处不一致，原文未改。 |
| G6 | 未通过 | 演练 7/8，至少一镜端到端，外部请求 0。计划退出 1，formal_writes=0，activated=false，回滚未验证。 |
| G7 | 通过 | 缺项、失败和来源如实登记。 |
| G8 | 通过 | 755,482,624 B 不超过 1,300,000,000 B。 |

## 11. §0.3 差异

| 项 | 快照 | 实跑 | 原因 |
| --- | --- | --- | --- |
| D1 | 62698f3 | 067beb7a5adb0c908ef8862d0bdb4c34a6742645 | 已含 W45 人工评估续跑和 W46 指令文件提交。 |
| D2 | 1436 | 1436 | 开工组合实跑，相同命令的收尾新增 7 项测试。 |
| D3 | 41/0/2 | 41/0/2 | 同一数字门禁原始输出前后字节相同。 |
| D4 | 164/76/240 | 164/76/240 | 复核 W42 保护清单和 W45 元数据。 |
| D5 | 21 | 21 | 开工时 21 条，后续本机只读观察为 26 条，原 21 条 SHA 完全一致。 |
| D6 | 4 | 4 | 实读 human_obligor 非空行，方向和条件的人工列非空数均为 0。 |

历史 W44 本机复核 17 步、16 张截图和 82.197 秒，截图逐张摘要校验。W46 本进程 actual_model=null，模型调用和外部请求均为 0。

## 12. 未做与 owner 决策

- README 的现役回归值需要 owner 决定标为 W42 历史口径或更新到指定同命令收据。本轮没有改旧文档。
- 指定扫描文件只有可读文字层。需 owner 指定真实图像页原件，之后才能把 OCR 镜头记为成功。
- 现有 promotion CLI 仅生成计划。准入和回滚入口需要 owner 决定及验收后，才能另行授权正式写入。
- 没有录制完整视频，没有按未核实日期保存履约事项，没有调用 LLM、写正式库或开展下一轮。
