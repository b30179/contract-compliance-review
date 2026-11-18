# W42：保护集分层、文档同步与真实规模建库验证

执行日期：2026-11-18（Asia/Shanghai）；任务as_of=2026-11-17，另核对2026-11-18计数。开工HEAD `4e4b7b8fe3f9bf397b1515473a40f551b2727e5a`。
状态：**all_gates_passed**；失败项：`[]`。仅执行W42 §2→§3→§4，不push，不开始下一轮。

## 1. 本轮提交与push

实现、保护集测试、回归与原生建库证据提交：`4ac4e746bf4ec6dcf4a4c57a16663c881637f221`。随后补充文档与pack两个测量时点的归档提交，最终SHA见交付回复；该归档不修改业务源码或历史提交。可用`git log -2 --format=fuller`核验。同一提交的正文不循环写入自身SHA。未push，未改分支名，未改写历史。

## 2. G1–G7：判据、observed与结果

| 门禁 | 判据 | observed | 结果 |
|---|---|---|---|
| G1 | 指定组合回归≥1409 passed / ≥268 subtests / 0 failed，基线独立重跑 | {"before":"1409 passed, 268 subtests passed in 302.56s (0:05:02)","after":"1413 passed, 268 subtests passed in 273.82s (0:04:33)"} | 通过 |
| G2 | total/matches/mismatches/withdrawn=43/41/0/2 | [43,41,0,2] | 通过 |
| G3 | 全240成员保留；跟踪严格SHA；本地产物完整且变化说明；历史字面原样保留 | 164/164跟踪匹配；76本地产物；变化0；历史238/239 false保留 | 通过 |
| G4 | 无越界、无禁止新增，原8项用户资料保留 | unauthorized_paths=[]；forbidden_additions=[]；原8项保留 | 通过 |
| G5 | 当前25k/25001/四显式位置/两真实语料/pack一致；20k仅历史句 | {"stale_current_lines":[],"source_contracts":{"default":{"path":"src/rag/index.py","line":286,"max_documents":25000},"explicit_call_sites":[{"path":"src/rag/index.py","call_line":471,"explicit_argument_line":472,"max_documents":25000},{"path":"src/rag/index.py","call_line":583,"explicit_argument_line":584,"max_documents":25000},{"path":"src/services/index_worker.py","call_line":86,"explicit_argument_line":87,"max_documents":25000},{"path":"src/services/review.py","call_line":205,"explicit_argument_line":206,"max_documents":25000}]},"pack":"80.45 MiB"} | 通过 |
| G6 | 两份原真实全量顺序实建；完整资源/进度/退出收据，WS≤1.3e9、batch≤64 | 两次原始全量新建完成；raw SHA核验=True；完整指标见第6项，本机收据指纹见native_bindings.json | 通过 |
| G7 | 外部/供应商0；未读.env；无历史改写/prune；fsck0；验证span refs不变 | {"external_requests":0,"provider_response_calls":0,"blocked_external_attempts":0,"actual_model":null,"original_env_values_read":false,"history_rewritten":false,"prune_requested":false,"fsck_exit_code":0,"refs_unchanged_before_requested_commit":true} | 通过 |

组合命令：`.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。基线原stdout：`docs/reports/evidence/W42/before/pytest/stdout.log`；最终：`after/pytest/stdout.log`。基线控制器耗时314.328秒，最终283.839秒；pytest自身计时见上表。保护专项：4 passed in 1.90s。一次只跑一个大任务，原data与旧runtime不写，pytest在物理副本运行。

## 3. 新保护集字段、成员与字节数

原240成员全部保留：tracked_protected_count=164，unchanged_match_count=164；local_artifacts_count=76，合计3,946,961,755 B。
`tracked_protected_after/expected/differences`逐字节比较全部164份跟踪成员，继承两项批准值也在分母内；`local_artifacts`每项含path/category/bytes/mtime/mtime_ns/changed_in_this_round/rebuild_command/rebuildable/rebuild_note。`unresolved_local_artifact_differences`记录本轮元数据变化，`original_archived_literal`原样保留W41对象，`historical_W41_policy`保留238/239及false；`approved_G3_policy_passed`为本轮分层结果。
`unchanged_denominator_note`：分母=164个git跟踪成员，包含已批准且本轮不再改动的两条继承例外；未跟踪产物不参与逐字节比较。
W41红灯来自开工前就存在的本机SQLite漂移，其`changed_in_W41=false`；另有报告生成器与闸门源码的既有批准变更。本轮不修原库、不接纳新本地SHA、不改W34c/W41历史原件。分层依据是Git真实跟踪归属，不是按失败结果挑选成员。**如果沿用旧字面口径，G3依然会红**；历史原字面对象及全部差异保持不变，不能把本轮164/164改称历史240/240。
本地产物只观察存在性/大小/mtime，不能据此证明本地内容逐字节相同；本轮不读取LLM请求/响应payload。

## 4. local_artifacts前20条、总数与分类

| 序号 | 路径 | 类别 | 字节数 |
|---|---|---|---|
| 1 | `.runtime/llm-w3.1-deepseek/request-1.json` | llm_request_archive | 878 |
| 2 | `.runtime/llm-w3.1-deepseek/request-2.json` | llm_request_archive | 878 |
| 3 | `.runtime/llm-w3.1-deepseek/request-3.json` | llm_request_archive | 878 |
| 4 | `.runtime/llm-w3.1-deepseek/request-4.json` | llm_request_archive | 880 |
| 5 | `.runtime/llm/deepseek-probe-20261022/completion-1.json` | llm_response_archive | 1613 |
| 6 | `.runtime/llm/deepseek-probe-20261022/request-1.json` | llm_request_archive | 894 |
| 7 | `.runtime/llm/request-1.json` | llm_request_archive | 808 |
| 8 | `.runtime/llm/request-2.json` | llm_request_archive | 858 |
| 9 | `.runtime/llm/request-3.json` | llm_request_archive | 1001 |
| 10 | `.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl` | processed_laws_snapshot | 46734228 |
| 11 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/data_level0.bin` | hnsw_binary | 196168608 |
| 12 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/header.bin` | hnsw_binary | 100 |
| 13 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/index_metadata.pickle` | hnsw_metadata_pickle | 1184030 |
| 14 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/length.bin` | hnsw_binary | 94176 |
| 15 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/link_lists.bin` | hnsw_binary | 202636 |
| 16 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/chroma/chroma.sqlite3` | chroma_sqlite | 227115008 |
| 17 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/manifest.json` | index_manifest | 2082445 |
| 18 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-77b9dca1e83dbc29765edffc/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/data_level0.bin` | hnsw_binary | 187703296 |
| 19 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-77b9dca1e83dbc29765edffc/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/header.bin` | hnsw_binary | 100 |
| 20 | `.runtime/w29/narrow-20261111-r5/indexes/snapshot-77b9dca1e83dbc29765edffc/chroma/1ce285ef-a987-4c01-abbd-7ae331dcd9a9/index_metadata.pickle` | hnsw_metadata_pickle | 1107882 |

总数：76，完整路径、UTC mtime、生成条件见`W42/boundaries.json::local_artifacts`。

| 路径分组 | 条数 | 字节数 |
|---|---|---|
| `.runtime/llm-w3.1-deepseek` | 4 | 3,514 |
| `.runtime/llm/deepseek-probe-20261022` | 2 | 2,507 |
| `.runtime/llm` | 3 | 2,667 |
| `.runtime/w29/narrow-20261111-r5` | 15 | 883,372,813 |
| `data/indexes/laws-chroma` | 51 | 3,006,618,398 |
| `data/processed/laws.jsonl` | 1 | 56,961,856 |

| 类别 | 条数 | 字节数 |
|---|---|---|
| llm_request_archive | 8 | 7,075 |
| llm_response_archive | 1 | 1,613 |
| processed_laws_snapshot | 2 | 103,696,084 |
| hnsw_binary | 36 | 1,672,599,584 |
| hnsw_metadata_pickle | 10 | 10,988,556 |
| chroma_sqlite | 10 | 2,147,237,888 |
| index_manifest | 9 | 12,430,955 |

可重建性：{'None': 10, 'False': 1, 'conditional': 65}。65份派生原生索引/manifest可在匹配源快照与as_of条件下逻辑重建，不保证原UUID、二进制字节或旧格式相同；2份processed JSONL与8份历史请求的原批次/参数未核验，明确pending；1份外部completion不能通过再次调用保证复现。本轮没有把76份全部宣称为可重建，也没有调用供应商。

## 5. 本轮改动的既有本地产物

`unresolved_local_artifact_differences=[]`。**空**；76份原本地产物存在性、大小、mtime_ns均未发生变化。
本轮新建的`.runtime/w42/native/default`与`r5`不属于原76份；只写新目录，未覆盖既有索引。

## 6. 两次真实原生建库完整指标

| 指标 | default | r5 |
|---|---|---|
| 合格/实际入库条数 | 23160 | 23784 |
| 建库耗时（秒） | 505.521302 | 570.669189 |
| 进程总耗时（秒，含导入/复开验证） | 519.265 | 580.307 |
| 峰值工作集（B，OS GetProcessMemoryInfo） | 529981440 | 535285760 |
| native client次数（新建+复开） | 2 | 2 |
| seed函数次数 | 1 | 1 |
| seed快照复制次数 | 0 | 0 |
| 实际配置batch | 64 | 64 |
| 实际最大upsert batch | 64 | 64 |
| 退出码 | 0 | 0 |
| 0xC0000005复现 | False | False |
| chromadb_rust_bindings.pyd崩溃复现 | False | False |
| 确认写入条数 | 23160 | 23784 |
| 复开持久化计数 | 23160 | 23784 |
| 最后阶段 | reopen_query_verified | reopen_query_verified |
| 模式 | fresh | fresh |
| 内存保护中止 | None | None |

严格顺序执行，没有与pytest并发。计数代理全部委托未修改的原_client/_seed_incremental/upsert；原始JSONL经原_snapshot/eligible_law过滤，不抽样、不手搓过滤、不换预制索引；fresh模式与seed复制0表明本轮新建。每批确认进度写入本机progress.jsonl，失败也保留stdout和退出码。峰值取控制器采样各子进程OS终身峰值与worker自身OS终身峰值的最大值，不是把多进程峰值相加。
真实输入绑定：

- default：input=30523、excluded=7363、eligible=23160；source SHA `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc`；eligible SHA `7d981faba33a657273041caba37972b95b43455d6a13128f64fd7d23cf67ae6d`；fingerprint `77b9dca1e83dbc29765edffce0b8d58c14ffb828435fde21107e9e2df17f3a5a`。原始收据 `.runtime/w42/native/default/receipt.json`，SHA `2d465e3127b5e57c599edaf33abbdd2a38c991ce07f9c2260a09312f43dcfc72`。
- r5：input=23784、excluded=0、eligible=23784；source SHA `648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151`；eligible SHA `29b59512e2f49242cb01fdf6cfa8cd440c1824774daf98b7efdddbf7d99c21f7`；fingerprint `32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762`。原始收据 `.runtime/w42/native/r5/receipt.json`，SHA `90636f9d58d966b8caf3d06febcd51db78e2aca46dae384fc09e3f983aa25c79`。

执行命令（Python均带-B；重复执行须更换run-name和--out为新路径）：

```powershell
.venv\Scripts\python.exe -B docs/reports/evidence/W42/runner.py --out .runtime/w42/native/default launch -- scripts/w42_native_build.py --dataset default --as-of 2026-11-17 --run-name default
.venv\Scripts\python.exe -B scripts/w42_collect_native.py --run-name default
# 确认default command.json已结束且收据完成，再启动下一次
.venv\Scripts\python.exe -B docs/reports/evidence/W42/runner.py --out .runtime/w42/native/r5 launch -- scripts/w42_native_build.py --dataset r5 --as-of 2026-11-17 --run-name r5
.venv\Scripts\python.exe -B scripts/w42_collect_native.py --run-name r5
```

索引、原始stdout、progress及完整资源收据均只留.runtime，不进commit；提交报告内的指标和路径/SHA足以绑定本机原件。两次23k单次构建的结果不能外推16万条、长期运行或法律准确率。
准备阶段保留了一次失败：Chroma导入Settings时试图打开原.env，被审计钩子在内容读取前拒绝。W42进程内从空导入目录加载真实Chroma，再用其Settings.model_config显式关闭env_file；源码、配置文件、native入口和真实路径均不改。input-inventory-job保留完整失败日志，-r2成功；没有放开.env读取保护、未读取任何值。

## 7. README与附录改动行对照

以下before行号来自开工原文，after行号来自最终文档；只列改动行，完整文本与SHA在document_changes.json。未运行冻结的w40_write_docs.py。

文档：`README.md`

| 改动前行号/内容 | 改动后行号/内容 |
|---|---|
| 113: - 开工前已有一份Chroma SQLite与批准字节基线不符。本轮不覆盖原库；索引闸门源码又与保护清单存在授权范围冲突，G3必须保留原字面结果，不能自动改绿。<br>114: - 索引闸门默认最多20,000条合格记录、写入batch≤64；旧完整已验快照允许只读复用，部分/增量目标仍按完整目标计数。实际20,001条在原生客户端打开与目录创建前拒绝；新建外部真实20,000条分片用时113.544秒，Windows GetProcessMemoryInfo峰值工作集518963200字节（≤1,300,000,000），batch实际最大64。未重建既有窄库；本机大索引仍未验证安全。 | 113: - W42保留全部240个原成员：164份git跟踪文件按批准SHA严格逐字节校验，76份本地产物只记录类别、大小、mtime及本轮变化；未跟踪产物不参与逐字节比较。继承W36报告生成器与W41索引闸门两项批准值，本轮不再改源码。W41开工前SQLite漂移且changed_in_W41=false，历史238/239及原字面未通过原样保留；沿用旧字面口径仍为红。<br>114: - 当前 W42 口径：默认上限25,000条合格记录、写入batch≤64；25,001条在创建索引目录和打开原生客户端前拒绝。四处显式传参：src/rag/index.py:472、src/rag/index.py:584、src/services/index_worker.py:87、src/services/review.py:205（调用行，参数在:206）；真实语料default 23,160条、r5 23,784条均放行。旧完整已验快照可只读复用，部分/增量按完整目标计数。<br>115: - W42按原build_index、原始JSONL、新目录顺序实测：default全量23,160条：完成=True、建库505.521302秒、进程总耗时519.265秒、Windows GetProcessMemoryInfo峰值工作集529,981,440 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False；r5全量23,784条：完成=True、建库570.669189秒、进程总耗时580.307秒、Windows GetProcessMemoryInfo峰值工作集535,285,760 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False。两次23k规模在本机本轮通过，均未复现chromadb_rust_bindings.pyd崩溃；这不证明16万条规模或长期运行安全。原始索引、stdout及资源收据仅留.runtime/w42，不提交；报告见docs/reports/W42_report.md。<br>116: - Git pack在W42实现提交前实测80.45 MiB；提交4ac4e74后只读复核为81.14 MiB，新增pack已记录于W42/post_commit_pack.json；触发原因未核实，数值分别绑定测量HEAD与时点，后续普通归档提交不保证维持相同大小。W41原始repack收据的历史81.56 → 80.45 MiB与本轮提交前只读复核一致，本轮git fsck退出0，未repack、未改写历史、未prune。历史可达大blob仍在：W34 selection.json 34,462,224 B（32.87 MiB），两份思源字体合计33,493,260 B（31.94 MiB），大型per-pair checks.json 24份、11,343,633–12,562,692 B；修改当前文件不会让历史可达blob消失。 |
| 136: 最后更新：2026-11-17；最终门禁、未验事项与受测源码见W40报告。 | 138: 最后更新：2026-11-18；W42口径、真实建库指标及未验事项见W42报告；W40历史门禁保留在原报告和附录历史表。 |

文档：`docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md`

| 改动前行号/内容 | 改动后行号/内容 |
|---|---|
| （新增） | 56: 下表是历史 W40 口径，保留当时未通过项，不作为W42当前门禁；W42结果另见docs/reports/W42_report.md。<br>57:  |
| 65: &#124; G8 &#124; 超限原生打开前拒绝；工作集≤1300000000B &#124; 20001拒绝/原生调用0；20000实建；WS=518963200B；batch=64 &#124; 通过 &#124; `docs/reports/evidence/W40/checks.json::gates.G8` &#124; | 67: &#124; G8 &#124; 超限原生打开前拒绝；工作集≤1300000000B &#124; 历史 W40 口径：20001拒绝/原生调用0；20000实建；WS=518963200B；batch=64 &#124; 通过 &#124; `docs/reports/evidence/W40/checks.json::gates.G8` &#124; |
| （新增） | 69: <br>70: 当前 W42 口径：默认上限25,000条合格记录、写入batch≤64；25,001条在创建索引目录和打开原生客户端前拒绝。四处显式传参：src/rag/index.py:472、src/rag/index.py:584、src/services/index_worker.py:87、src/services/review.py:205（调用行，参数在:206）；真实语料default 23,160条、r5 23,784条均放行。旧完整已验快照可只读复用，部分/增量按完整目标计数。<br>71: <br>72: W42保留全部240个原成员：164份git跟踪文件按批准SHA严格逐字节校验，76份本地产物只记录类别、大小、mtime及本轮变化；未跟踪产物不参与逐字节比较。继承W36报告生成器与W41索引闸门两项批准值，本轮不再改源码。W41开工前SQLite漂移且changed_in_W41=false，历史238/239及原字面未通过原样保留；沿用旧字面口径仍为红。<br>73: <br>74: W42按原build_index、原始JSONL、新目录顺序实测：default全量23,160条：完成=True、建库505.521302秒、进程总耗时519.265秒、Windows GetProcessMemoryInfo峰值工作集529,981,440 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False；r5全量23,784条：完成=True、建库570.669189秒、进程总耗时580.307秒、Windows GetProcessMemoryInfo峰值工作集535,285,760 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False。两次23k规模在本机本轮通过，均未复现chromadb_rust_bindings.pyd崩溃；这不证明16万条规模或长期运行安全。原始索引、stdout及资源收据仅留.runtime/w42，不提交；报告见docs/reports/W42_report.md。<br>75: <br>76: Git pack在W42实现提交前实测80.45 MiB；提交4ac4e74后只读复核为81.14 MiB，新增pack已记录于W42/post_commit_pack.json；触发原因未核实，数值分别绑定测量HEAD与时点，后续普通归档提交不保证维持相同大小。W41原始repack收据的历史81.56 → 80.45 MiB与本轮提交前只读复核一致，本轮git fsck退出0，未repack、未改写历史、未prune。历史可达大blob仍在：W34 selection.json 34,462,224 B（32.87 MiB），两份思源字体合计33,493,260 B（31.94 MiB），大型per-pair checks.json 24份、11,343,633–12,562,692 B；修改当前文件不会让历史可达blob消失。 |
| 109: &#124; 历史大规模原生崩溃 &#124; W40指令记录过大索引触发0xC0000005；本轮禁止重现全量 &#124; 索引闸门默认最多20,000条合格记录、写入batch≤64；旧完整已验快照允许只读复用，部分/增量目标仍按完整目标计数。实际20,001条在原生客户端打开与目录创建前拒绝；新建外部真实20,000条分片用时113.544秒，Windows GetProcessMemoryInfo峰值工作集518963200字节（≤1,300,000,000），batch实际最大64。未重建既有窄库；本机大索引仍未验证安全。 &#124;<br>110: &#124; 保护字节基线差异 &#124; W40开始前已有SQLite哈希不符，index.py又被本轮明确要求变更 &#124; 原字面G3不能自动改绿；未修库或接纳新哈希 &#124; | 119: &#124; 历史大规模原生崩溃 &#124; 历史 W40 口径：20,000条分片完成，20,001条拒绝，非23k全量；当时未验证更大规模 &#124; 当前 W42 口径：默认上限25,000条合格记录、写入batch≤64；25,001条在创建索引目录和打开原生客户端前拒绝。四处显式传参：src/rag/index.py:472、src/rag/index.py:584、src/services/index_worker.py:87、src/services/review.py:205（调用行，参数在:206）；真实语料default 23,160条、r5 23,784条均放行。旧完整已验快照可只读复用，部分/增量按完整目标计数。W42按原build_index、原始JSONL、新目录顺序实测：default全量23,160条：完成=True、建库505.521302秒、进程总耗时519.265秒、Windows GetProcessMemoryInfo峰值工作集529,981,440 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False；r5全量23,784条：完成=True、建库570.669189秒、进程总耗时580.307秒、Windows GetProcessMemoryInfo峰值工作集535,285,760 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False。两次23k规模在本机本轮通过，均未复现chromadb_rust_bindings.pyd崩溃；这不证明16万条规模或长期运行安全。原始索引、stdout及资源收据仅留.runtime/w42，不提交；报告见docs/reports/W42_report.md。 &#124;<br>120: &#124; 保护字节基线差异 &#124; 历史W40/W41开工前已有SQLite哈希不符，W41保留238/239未通过 &#124; W42保留全部240个原成员：164份git跟踪文件按批准SHA严格逐字节校验，76份本地产物只记录类别、大小、mtime及本轮变化；未跟踪产物不参与逐字节比较。继承W36报告生成器与W41索引闸门两项批准值，本轮不再改源码。W41开工前SQLite漂移且changed_in_W41=false，历史238/239及原字面未通过原样保留；沿用旧字面口径仍为红。 &#124; |
| 231: 最后一条查询后台进度，完成前可重复查询同一路径。`w40_reproduce.py`顺序执行下列已分别实跑的负载，避免多个大任务并发：指定组合pytest、数字门禁、两快照×三模式（每次独立进程）、20,001拒绝与新20,000片资源测试、真MySQL与Chrome。准备工具和各子命令本轮已实际使用；组合调度入口做语法/CLI检查，不宣称又完整重复一轮。首次复制需要磁盘空间，原资料/模型/原生索引取本机已有输入；测试不借此下载依赖。`copy.json`明确副本路径与归档指纹；runner保留命令、stdout、源SHA、OS内存峰值、网络审计与退出码。失败必须查看对应原始stdout，不删除失败记录。 | 241: 以上为历史 W40 口径的复现入口：当时20,001拒绝与20,000条分片资源结果保存在原W40收据；不把冻结旧调度器描述为当前阈值验收。W42使用新runner顺序执行两份完整真实JSONL，不改旧脚本、不复用旧建库产物，不与pytest并发。完整命令与收据指纹见W42报告。重跑必须使用新的.runtime/w42输出目录，不能覆盖已有结果；不安装依赖、不读.env、不调用模型。 |
| 255: &#124; 可信索引字节基线与保护例外 &#124; owner确认；本轮不修库、不修改旧基线 &#124; G3原字面差异保留 &#124; | 265: &#124; 旧索引原字面SHA差异 &#124; W42已分为164跟踪逐字节与76本地产物元数据；不修原库、不改历史基线 &#124; 现行分层判定见W42/boundaries.json，W41原字面失败原样保留 &#124; |
| 259: 以下由`docs/reports/evidence/W40/differences.json`直接渲染；stated为任务描述，不冒充本轮实测。正在执行的项目在最终报告前补齐observed字段。 | 269: 本表以历史W40/differences.json为底稿，索引闸门行补充W42当前口径；其余历史observed保留原记录。stated是当时任务描述，W42实测与完整D1–D8差异另见docs/reports/W42_report.md，不把两轮结果混称同一次实验。 |
| 277: &#124; 索引闸门 &#124; batch128、无总量保护；历史大规模崩溃 &#124; 索引闸门默认最多20,000条合格记录、写入batch≤64；旧完整已验快照允许只读复用，部分/增量目标仍按完整目标计数。实际20,001条在原生客户端打开与目录创建前拒绝；新建外部真实20,000条分片用时113.544秒，Windows GetProcessMemoryInfo峰值工作集518963200字节（≤1,300,000,000），batch实际最大64。未重建既有窄库；本机大索引仍未验证安全。 &#124; W40/index_guard.json &#124; | 287: &#124; 索引闸门 &#124; 历史 W40 口径：20,000上限、20,001拒绝；W40分片实建收据保留 &#124; 当前 W42 口径：默认上限25,000条合格记录、写入batch≤64；25,001条在创建索引目录和打开原生客户端前拒绝。四处显式传参：src/rag/index.py:472、src/rag/index.py:584、src/services/index_worker.py:87、src/services/review.py:205（调用行，参数在:206）；真实语料default 23,160条、r5 23,784条均放行。旧完整已验快照可只读复用，部分/增量按完整目标计数。W42按原build_index、原始JSONL、新目录顺序实测：default全量23,160条：完成=True、建库505.521302秒、进程总耗时519.265秒、Windows GetProcessMemoryInfo峰值工作集529,981,440 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False；r5全量23,784条：完成=True、建库570.669189秒、进程总耗时580.307秒、Windows GetProcessMemoryInfo峰值工作集535,285,760 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False。两次23k规模在本机本轮通过，均未复现chromadb_rust_bindings.pyd崩溃；这不证明16万条规模或长期运行安全。原始索引、stdout及资源收据仅留.runtime/w42，不提交；报告见docs/reports/W42_report.md。 &#124; W40/index_guard.json（历史）；W42报告（当前） &#124; |

## 8. §0.3差异表（D1–D8）

| 编号 | 指令所述 | 本轮实跑 | 原因与处理 |
|---|---|---|---|
| D1 | 240=164跟踪+76未跟踪 | 240=164+76 | 独立git ls-files复算一致，全成员保留 |
| D2 | 10 SQLite=2147237888 B；36 bin=1672599584 B；76总3946961755 B | SQLite=2147237888 B；bin=1672599584 B；总=3946961755 B | 构成、字节一致；可重建性细分：65条件可重建、10未核验pending、1外部响应不可保证复现 |
| D3 | 新口径逐字节匹配数待跑 | 164/164 | 继承两批准SHA仍计入164分母；旧238/239 false不改 |
| D4 | W41 G1–G7 observed；指令HEAD9551c4d | 实读W41 checks={"G1":{"observed":"1409 passed, 268 subtests passed in 300.11s (0:05:00)","passed":true},"G2":{"observed":"43/41/0/2","passed":true},"G3":{"observed":"238/239匹配；2授权例外已登记；旧SQLite差异仍未批准；原字面未通过","passed":false},"G4":{"observed":"unauthorized_paths=[]；forbidden_additions=[]；原8项用户资料保留","passed":true},"G5":{"observed":"真实23160/23784放行；25001拒绝；所有native/seed调用0；四处显式25000","passed":true},"G6":{"observed":"README/附录原始SHA未变；accuracy=null/pending及扩库负结果保留；未读.env","passed":true},"G7":{"observed":"external_requests=0；provider_response_calls=0；actual_model=null；blocked_external_attempts=0","passed":true}}；本轮基线=1409 passed, 268 subtests passed in 302.56s (0:05:02)；最终=1413 passed, 268 subtests passed in 273.82s (0:04:33)；开工HEAD=4e4b7b8fe3f9bf397b1515473a40f551b2727e5a | W41原收据未变；开工HEAD多了W42指令提交，非擅改；本轮G3定义按授权分层，其余当前判据见第2项 |
| D5 | 历史pack81.56→80.45 MiB；接受实测 | 实现提交前count-objects=80.45 MiB；提交4ac4e74后=81.14 MiB；W41原始repack收据before81.56/after80.45；本轮fsck=0 | 未显式再次repack/重写/prune；post_commit_pack.json绑定提交后实测，大小变化触发原因未核实；原文selection32.87、字体31.94的单位实际是MiB，已按原始字节明确 |
| D6 | eligible default23160/r523784 | 23160/23784；2026-11-18相同 | 以原_snapshot实取；额外核对实际日期，未手工过滤 |
| D7 | README114；附录65/109/277过期 | 另发现附录231复现叙述含旧20k、255保护待办过期；review.py调用205、显式参数206；大checks有24份 | 授权两文档精准修订；历史数字同句标历史 W40 口径；不改旧报告。前后实际行号见第7项 |
| D8 | 真实建库耗时/峰值待测 | default=505.521302s/529981440B/exit0；r5=570.669189s/535285760B/exit0 | 完整23k真实路径顺序新建，未复现崩溃；不外推16万条规模 |

## 9. §0.6冻结面逐项结果

| 文件 | 实测摘要（完整值见boundaries.json） | 结果 |
|---|---|---|
| `src/services/direction.py` | SHA `4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3`；git blob `0597ea9ccfc056a4feb36b165ff7bad021c05b21` | 全部未变 |
| `scripts/w32_direction_bench.py` | SHA `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248`；git blob `1b5b554ac0267d14f68ecdf89d54338af1e7e651` | 全部未变 |
| `scripts/w32_direction_cache.py` | SHA `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463`；git blob `94a41508ac4017d6fb4efcb1d4f00d8dde37c3b2` | 全部未变 |
| `scripts/w37_direction_human_eval.py` | SHA `98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207`；git blob `3099f531936dadb0cc5416f7d1aafc4dfebf3ec8` | 全部未变 |
| `tests/test_w37_direction_human_eval.py` | SHA `34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03`；git blob `c605feaea73e761a8a62d75f18fde14f38932bf4` | 全部未变 |
| `src/agents/report_generator.py` | SHA `d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6`；git blob `19dd298514c4a6ea8638d82180a4a27366de58a1` | 全部未变 |
| `scripts/w40_audit.py` | SHA `366b03bbb23ab89045ca9aae12aadbd99e21da1cea7d0b208db62f481fe80999`；git blob `f55ee7b2f442a533a264a9ac87208c137a680bf7` | 全部未变 |
| `scripts/w40_corpus_alignment.py` | SHA `0fd50a40359eb7b235c265b1df4809c1f22dcd1e5ef3512323c482c84e5161ce`；git blob `ac4af0cdb3f712aafff1a4549b6ae6bf90954a10` | 全部未变 |
| `scripts/w40_index_guard_probe.py` | SHA `8666c4b23f1acf131aaea0a44345dbe286170bdca5f19eb1e8537b7139d184ac`；git blob `4b54a9dff625d9f7ce1108bf7f7758bfdcb83d1e` | 全部未变 |
| `scripts/w40_prepare_validation.py` | SHA `2115295d6efba09e587ae20dd3d49e8a75ecdaa52cc97cc1fc4653a785b47688`；git blob `f7cdedf3157bbad088302347aec3d93af2642859` | 全部未变 |
| `scripts/w40_write_docs.py` | SHA `dcb1ebbe9dd83a2883330211531a9c347407b010c9cbf354d77e859e63234845`；git blob `0b3130a9ce34511e02b041f515756914e7933327` | 全部未变 |
| `scripts/w40_write_report.py` | SHA `51765f2c683825d0ce4946ef27d6fa4c1d53425d54577a2ff71f92f5b9f66742`；git blob `785c9eb367f4e4520d5ac4fe033e0f22e63681b8` | 全部未变 |
| `tests/test_w40_index_guard.py` | SHA `bebde7cb49ada823a86f84e4cfb9ba0450e1c78c45f7e23e37d0f1580d4313a7`；git blob `ec3637b76394ccb75e11ec2bef3c6ba69140b083` | 全部未变 |
| `docs/reports/evidence/W41/boundaries.py` | SHA `58a3aeb8cb6faedcb163897e5998f5ee7b56b75e76f903ac098692b9e5e53a1e`；git blob `3e6336c9b25b393fd14d767c51cb4d3cf3bb2c5a` | 全部未变 |
| `docs/reports/evidence/W41/runner.py` | SHA `5078977ac99050f7a022302ebf1761ebd14373525ec333a9078d405f474881f2`；git blob `e48e0d59a976bbea77169d4e5d16a7f7e0f7e563` | 全部未变 |

| 冻结目录 | 文件数 | 树SHA256 | 结果 |
|---|---|---|---|
| `docs/reports/evidence/W32` | 136 | `a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f` | 未变 |
| `docs/reports/evidence/W33` | 200 | `192e5ef3939ace99b4110670b10aa485143513e464eb1c8616ed7af6e89f8a15` | 未变 |
| `docs/reports/evidence/W34c` | 646 | `0edd39202b988c0ed5877354e759d8e4b795435ac69de4c99c4ad4673cbf7178` | 未变 |
| `docs/reports/evidence/W35` | 223 | `1317c77ce0a5d9255365ea01a4c1e03c5705bc9b12f8d7b0bcf889241ad02af6` | 未变 |
| `docs/reports/evidence/W36` | 165 | `22616b03ff002f2d3eff86e4bf001b8eb08c8eb4c8202785eb1c351487f60b99` | 未变 |
| `docs/reports/evidence/W37` | 99 | `c8fdc951cbfb93ce75ae6909e851a087522509722467fae4ec2c48763a46b228` | 未变 |
| `docs/reports/evidence/W40` | 234 | `f4945c06bce90ebec284949cf017ad05e5a10087b9246fa2e727088102e7b91a` | 未变 |
| `docs/reports/evidence/W41` | 97 | `4114f75621d1bdfe07a0bfa0c9adad237013f648e93ad9c4fabdb0958d73b84c` | 未变 |
| `docs/reports/evidence/W32/cache_replay` | 8 | `77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433` | 未变 |

树算法：按POSIX相对路径升序拼relpath+LF+sha256hex+LF后哈希；两份W32树精确匹配批准摘要。src全78文件、旧报告、W42原指令、W40/W41脚本均按开工原始字节核验；未用换行归一替代SHA比较。

## 10. 外部请求、模型、历史、fsck与下一轮建议

外部请求=0；供应商/模型响应调用=0；阻止的外部尝试=0；actual_model=null。未联网、未安装依赖、未读.env值、未写凭据。
未改写历史，未prune，未repack，`git fsck --connectivity-only --no-dangling`退出0。验证期间refs/HEAD未变=True；最终按授权创建普通提交必然前移main/HEAD，不能把验证span引用不变误写为提交后HEAD仍等于开工HEAD。未push，不开启下一轮。
建议下一轮：由owner独立复核本轮164/76分层收据和两份原生结果，然后补真实双人方向标注、真实响应来源绑定及论文正文同步。建议不要做：不因本轮建库通过就激活未准入扩库、不跳到16万条全库重建、不抹去旧G3红灯、不rewrite/prune、不把工程回归当法律准确率。
这些仅为建议，本轮不执行。
