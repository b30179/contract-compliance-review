# TASKS.md · 任务台账

> 仓库：`D:\ZM\基于多Agent协作的合同合规审查系统`（基线 `1fc2e42`，分支 `main`）
> 维护规则见本文末尾「生命周期与规则」。约定见 [AGENTS.md](AGENTS.md)，事实基线见 [PROJECT.md](PROJECT.md)，前例决策见 [DECISIONS.md](DECISIONS.md)。
> 本表只登记**当前仍然开放**的事项。已经决定不做的事不登记为待办（见 [DECISIONS.md](DECISIONS.md) D-3、D-4）。

---

## 1. 台账

| ID | 名称 | 状态 | 负责人 | 验收标准 | 证据路径 |
|---|---|---|---|---|---|
| **T-01** | 说明书 §6.15 门禁口径更新为「现行 W27 门禁 PASS，11-09 legacy 口径作历史留档」 | In Progress（v10 已写入，待主人复核） | Yuki | 说明书 §6.15 的措辞与仓库实测一致：现行口径写明 W27 `strict_admission PASS`（退出码 0），W22/W23 两行以「历史留档」标注为 11-09 旧口径，并保留「命中 5／漏判 8」「范围内 7 条命中 5／漏判 2」这两组历史数字但明确其不是当前状态 | 说明书：`D:\ZM\毕设模板与规范\说明书\毕设-说明书-黄垚钧-基于多Agent协作的合同合规审查系统-2026-11-20-v9.docx` §6.15「规则改动的准入门禁与样本分域（2026-11-09）」<br>脚本：`scripts/w22_rule_gate.py`（W27 语料路径 L15、`CORPUS_DEFECT_IDS` L36、`strict_admission` 打印 L406、`--legacy-strict` L423）<br>收据：`docs/reports/evidence/W27/rule_gate_class_20261110/checks.json`、`docs/reports/evidence/W22/rule_gate_20261109/checks.json`<br>口径表：`docs/reports/W23_规则门禁分域说明_20261109.md` §「分域与实测」（W22 原口径行 / W23 分域行）<br>改写草案（2026-11-21 已备，**尚未写入 docx**）：`D:\Yuki\毕设工作区\说明书.15-口径更新草案-20261121.md`（表格改三行：W22/W23 标历史留档 + 新增 W27 现行行；首段补现行口径段；末段补实现现状；附四条口径纪律）。写入方式：另存 v10 不覆盖 v9，需主人拍板；**由 Yuki 执行写入（Codex 不动说明书 docx）**<br>v10 已写入（2026-11-24，主人 seq 616「按你推荐的来吧」）：`D:/ZM/毕设模板与规范/说明书/毕设-说明书-黄垚钧-基于多Agent协作的合同合规审查系统-2026-11-24-v10.docx`<br>写入记录：`D:/Yuki/毕设工作区/说明书\6.15-写入记录-20261124.md`（sha256 15d31166d4b55661…） |
| **T-02** | RS-06 / RS-10 两个 corpus_defect 处理 | In Progress | Codex | 逐案核对原合同版本、拒赔主句和对应列举项或特别约定，记录可回查来源、位置及指纹。两条缺陷各自在语料侧补全，或凭原文验证既有规则链路修复。W27 门禁 `strict_admission PASS`、范围内漏判 0、对照误报 0，组合回归失败数不增加。**不得放宽正则**（见 [DECISIONS.md](DECISIONS.md) D-4）。 | 缺陷清单：`scripts/w22_rule_gate.py` 的 `CORPUS_DEFECT_IDS` 与 `run_w27_gate`<br>逐条理由：`docs/reports/W23_规则门禁分域说明_20261109.md` §「分域与实测」<br>补证及边界：`docs/reports/W23_绝对免责召回规格_20261109.md`、`docs/reports/W19_绝对免责限定条件规格_20261109.md`、`docs/reports/W24_绝对免责条款级上下文_20261109.md` |
| **T-03** | 方向判断层人工标注基准建立（当前唯一真缺口） | Pending | Yuki | 双人独立标注 + 仲裁完成；`accuracy` 由 `null` 变为有值、`accuracy_status` 由 `pending_human_labels` 变为已标注状态。标注规则：**不能**用模型输出或 CCL 近似映射回填 | 现状口径：`docs/reports/W38_report.md`、`docs/reports/evidence/W38/`、仓库根 `README.md`「LLM 实际状态」节<br>评测脚本：`scripts/w37_direction_human_eval.py`（只读真人标注）、`scripts/w45_direction_human_eval.py`、`scripts/w38_direction_accuracy.py`<br>评测台账：`data/eval/` 下方向标注 CSV（当前 `human_reviewed=0`）<br>第一路标尺 v1（20 条，DSH 线按 W32 口径标定，仓库外保存）：`D:\Yuki\毕设工作区\v3-方向标尺\方向判断标尺-v1-定稿-20条-20261124.csv`、口径说明同目录 `方向判断标尺-v1-口径说明-20261124.md`<br>盲标输入与口径卡（已入库，**不含任何标签**）：`docs/reports/evidence/W58/dsh_方向判断标尺-盲标输入-20条-20261124.csv`、`docs/reports/evidence/W58/dsh_方向判断标尺-口径卡-20261124.md`<br>第二路盲标（W58 已完成并自检通过，20 行全部就位，待 DSH 线出一致率与冲突清单，**不合并不仲裁**）：`docs/reports/evidence/W58/codex_方向判断独立标注-20条-20261124.csv`、`docs/reports/evidence/W58/codex_blind_selfcheck.json` |
| **T-04** | 分类准确率人工基准（13 类各 3~5 份标注样本） | Pending | 待定 | 13 个标签各有 3~5 份真实合同样本完成人工标注并可算分类准确率；在此之前**任何准确率数字都不报** | 边界说明：`docs/reports/W53_report.md` §5「未做与下一步」、§6「下一步候选」<br>标签集与判定：`src/agents/scenario.py`（`DEFAULT_SCENARIO_LABELS` 13 类）、`src/agents/scenario_llm.py`<br>现有用例：`tests/test_scenario_labels_extension.py` |
| **T-05** | 每日语料采集流水线稳定性 | Paused（2026-11-28 主人拍板暂停，见 D-9） | Codex | 采集任务每日 09:30 稳定产出；`docs/reports/evidence/W12/collector/<日期>/` 连续无缺；采集错误 0 条；**不改动产品规则集、不自动 commit**；**采集趋零：11-22 scanned_new=0、11-23 =0、11-24 =1（duplicates 232/231/226，errors 均 0），一天只捡到 1 份新样本，去饱和改法见任务单——单轮 scanned_new≥3 或写明为何无新样本，并加 scanned_new==0 的 STALLED 告警** | 去饱和任务单：`docs/reports/W12_采集流水线去饱和_任务单.md`｜饱和证据：`docs/reports/evidence/W12/collector/2026-11-22/20261122_000704_730271/checks.json`（scanned_new=0, duplicates=232, errors=0）<br>采集脚本：`scripts/w12_contract_collector.py`（W58 已扩至 16 关键词、`pages_per_key=3`、30 天滚动 `seDate`、显式 `STALLED` 告警与 `STALLED` 标志文件及 `low_yield_reason`；工作目录 `D:\Yuki\logs\contract_collector`）—— **脚本自身无定时器**，「每日 09:30」由外部 DSH 调度器触发<br>W58 实测收据：`docs/reports/evidence/W58/collector_stalled_selftest.json`（离线 STALLED 自测 PASS）、`docs/reports/evidence/W58/collector_run/checks.json`（隔离联网 dry-run：`keywords=16, unique_urls=161, text_docs=83, duplicates=78, errors=0, scanned_new=0, status=STALLED`）<br>调度卡：DSH 任务卡 `7fbab2ce`（每日 09:30）与 `189a62da`（每日 13:30 补跑），见 `docs/reports/W13_下一步计划_20261109.md` §四「关机影响」L42、`docs/reports/W13_规则方向决策简报.md` L71<br>产物目录：`docs/reports/evidence/W12/collector/`（现有 2026-11-06 ~ 2026-11-24，缺 11-19 因 `state.json` 在 11-18 至 11-20 间无运行记录）<br>采集面记录：`docs/reports/W13_合同语料台账.md` §三<br>**别与另一套调度混淆**：应用内履约到期检查走 APScheduler，每日 **09:00**（`src/notify/service.py` L191、L91），与采集的 09:30 无关 |
| **T-06** | 文件化协作骨架落地（本 4 份文件） | Done | Yuki | `AGENTS.md` / `PROJECT.md` / `TASKS.md` / `DECISIONS.md` 四份文件已生成且互相可跳转，并按主人 2026-11-21 拍板**入库到仓库根目录**；`scripts/package_release.py` 排除清单已加入这四个文件名 ⇒ 三种交付包均不含它们；索引 `README.md` 与开工指令留在仓库外 `D:\Yuki\毕设工作区\协作骨架\` | 本目录四份文件<br>仓库侧现状（2026-11-21 落地前已核）：仓库根原无 `AGENTS.md` / `CLAUDE.md` / `PROJECT.md` / `TASKS.md` / `DECISIONS.md`；现四份已入库并提交 `0346fcb`<br>永不入库原则：`项目文件/交付规划.md` §「永不在项目里的东西」、`scripts/package_release.py` L23–L36 排除清单<br>验收证据（2026-11-21 实测）：`python scripts/package_release.py --target all --dry-run` ⇒ github 5289 文件 / 849.4 MB、school 236 文件 / 1.8 MB、defense 236 文件 / 1.8 MB；脚本核对三包 `collect()` 结果中这四个文件名 leaked=[]<br>回归收据：`pytest -q tests docs/reports/evidence/W34/verification.py` ⇒ 1535 passed / 302 subtests / 0 failed（602.30s），与 `docs/reports/W53_report.md` L67 一致<br>门禁收据：`scripts/w22_rule_gate.py --out D:/Yuki/tmp/gate_w27_after_scaffold.json` ⇒ strict_admission PASS / exit 0 / in_scope 6/6 / controls FP=0<br>提交：`0346fcb`「W54: 落地文件化协作骨架（AGENTS/PROJECT/TASKS/DECISIONS 入库根目录）并同步打包排除」（主人 16:52 明确同意后提交） |
| **T-07** | Codex→DSH 只读自动委派打通 | Review（真实回传已验） | Codex | 新桥接进程按配置完成 MCP 握手、仓库范围校验和只读任务回传。Codex 白名单仅含 `deepseek_explore`、`deepseek_review`、`deepseek_stats`。DSH 在隔离工作树读取，任务结束后核对清理。常用客户端在新进程加载配置时验收工具列表。DSH→Codex 仍由主人转达。 | 分工决定见 [DECISIONS.md](DECISIONS.md) D-1。2026-11-24 在 `3e75870` 实测 Windows 凭据管理器自动取用，`ds_20261124_j1mpc02` 用时 24.99 秒，返回 README 第 47 行的启动文件名，工作树改动 0、清理通过。仓库外本机收据为 `%USERPROFILE%/.codex/mcp-servers/codex-dsh-mcp/local-t07/t07-final-receipt.json`。 |
| **T-08** | 仓库文档口径滞后于实现（2026-11-21 新发现） | Done | Yuki | 2026-11-24 经主人批准后已完成四处口径对齐：README.md L56 → 1535/302（引 `docs/reports/W53_report.md` L66）、docs/deployment.md L166 与 L202 → 1535/302、docs/deployment.md L79 场景默认标签 → 13 类（取 `src/agents/scenario.py` L25–26）；只改数字与标签，不改结构与结论；改前改后逐条见 `docs/reports/T-08-口径对齐提案-20261124.md`。下列各处与实测对齐：`README.md` L56（1443 → 1535/302）、`docs/deployment.md` L166 与 L202（1499 → 1535/302）、`docs/deployment.md` L79（场景标签 6 类 → 13 类）、`scripts/package_release.py` L179（`--target <A\|B\|C>` → `github/school/defense/all`）、L178（补「任务书」到排除清单）。改 `README.md` 与 `docs/deployment.md` 属 **L3（对外口径）**，等主人批准再动。其中 `scripts/package_release.py` L178–L179 两项已于 2026-11-21 随 T-06 一并修好（用法提示改为 `github/school/defense/all`，「永不带」清单补上协作脚手架四份文件） | 差异全表：[PROJECT.md](PROJECT.md) §7「已知口径差异」（共 9 条，第 1/2/3/7/8 条属本条范围）<br>现行数字出处：`docs/reports/W53_report.md` L66–68；`src/agents/scenario.py` L25–26<br>打包器：`scripts/package_release.py` L178–L179、L23–L32<br>提案与改前改后：`docs/reports/T-08-口径对齐提案-20261124.md`<br>提交：`a42696c`（T-08 口径对齐，2026-11-24） |
| **T-09** | 系统业务主链路复验（W56） | Review | Codex | 真实浏览器与隔离 MySQL 复验七项开题功能。报告逐项登记操作、可重复的判据、实测结果与限制。核对归档后可回看、账户作用域、履约窗口和重复写入，以及隔离进程清理。组合回归、规则门禁和数字门禁留收据。已复现 HTML 导出依赖未随部署副本提供的引用映射时返回 500。修复范围为 `scripts/w28_html_report.py` 与对应回归测试；验收为缺映射仍生成离线 HTML、保留实际候选与来源、明确标注未重新解析。 | 计划书第 2 节（仓库外）。[W56 报告](docs/reports/W56_report.md)及[验收收据](docs/reports/evidence/W56/verification.json)。7 条隔离验收路径通过，结构 OCR 复杂样本整链与真实跨日调度保留待验。<br>DSH 线独立审查（只读、不改实现）实测出 4 项残留缺口 B-1..B-4；**W58 已补齐 B-1 / B-2 / B-4 代码与回归用例**（`scripts/w28_html_report.py`、`src/api/workspace.py`、`tests/test_w29_html_trace.py`），并经主人 2026-11-24 拍板落地 **B-3 方案 a**（`scripts/package_release.py` 已纳入两份 W29 `citation_map.json`，`school`/`defense` 各 `239` 文件 / `2.0 MB` 且脚手架零泄露）及 **B-4 保持 `rc=2`**，见 [W58 报告](docs/reports/W58_report.md)。<br>W59 补齐扫描件在线/离线共享 OCR 表格与提示（`src/ui/ocr_tables.py` 等，`1556/302`），独立只读复核通过（[W59 报告](docs/reports/W59_report.md)）。<br>审查报告（仓库外）：`D:\Yuki\毕设工作区\W56-T09-独立代码审查\W56-T09-独立代码审查报告-20261124.md` |
| **T-12** | 采集器扫描件密度：关键词与检索窗口 | Paused（2026-11-28 随 T-05 暂停，见 D-9） | Codex | 采集器判定器**不用改**（fitz 逐页判图像 + pypdfium2 文字层字符数，已证明正确）；`scanned_new=0` 的含义是「今天没有新扫描件」而非「找不到图片」（SHA 去重先于分类是正确行为）。真瓶颈是关键词：宽关键词（合同/协议/意向书…）90 天窗口 106 份候选 → 扫描件 **0**；精准关键词（法律意见书/担保/服务合同/采购合同/承包合同）64 份 → 扫描件 **3**（4.7%，均为律所法律意见书且 known 里没有）。请 Codex 判断并落地：①`DEFAULT_KEYWORDS` 增补上述精准词；②`DEFAULT_WINDOW_DAYS` 30→90 天；③把「本轮最多下载几份」与「本轮最多收几份扫描件」解耦（现在 `len(scanned_new)>=max_new` 就 break，易被文字公告吃光配额）。验收：连续两轮 `scanned_new≥1`、`errors=0`、扫描件密度 ≥3%，`docs/reports/evidence/W12/collector/<日期>/` 连续无缺；STALLED 告警文案改成「本轮无新扫描件（近 N 轮共 M 份）」，其中 N/M 必须按 `state.json` 的运行历史动态统计（截至 2026-11-26：最近 20 轮合计 **2** 份，4 份是全历史汇总，勿写死）。**明确不做**：不改判定逻辑、不引入政府采购源（ccgp 对本机 IP 限流，返回「频繁访问」拦截页）、不重捞已评分的 4 份、不动产品规则集；改动落在 `scripts/w12_contract_collector.py`（与 T-05 同脚本），若涉 `src/rag/**` 等受保护路径先取得负责人确认 | 开工卡：`docs/plans/毕设-T12-采集器扫描件密度-20261126.md`（主人 2026-11-26 01:25 指示交 Codex 定方案）<br>探源脚本与结果（仓库外）：`D:\Yuki\tmp\probe_cninfo.py`、`D:\Yuki\tmp\probe_cninfo\probe-result.json`（宽 106 份 0 扫描 / 精准 64 份 3 扫描）<br>3 份新扫描件 sha 前缀：`def57a1d18a0`（6 页 金杜-合肥晶合）、`435bcb843e05`（7 页 大成-九号）、`92a5f29c7bda`（15 页 金诚同达-中国铝业）<br>已抓到的 4 份扫描件：`72191b152692045f`（11-06 保证担保合同）、`82d679b66ea6fbf0`（11-06 国枫 AN208-3）、`177eaf99adb2a4ca`（11-08 福田街道购买服务合同）、`5260316a445b0e42`（11-24 国枫 AN208-4）<br>核查记录（仓库外）：`D:\Yuki\memory\2026-11-26-scanned-docs-findings.md` |
| **T-10** | 履约调度从启动时数据库故障恢复（W57） | Review | Codex | 数据库已配置但启动时不可用，应用可先提供服务；数据库恢复后无需重启即可补检并启动每日调度，同一义务、修订、窗口、渠道重复扫描只保留一条。补检失败可重试，关闭应用后不再探测。用隔离数据库验证并保留回归、规则和数字门禁收据。 | 独占 MySQL 恢复后补检新增 1 条，重复扫描新增 0 条，待独立复核。 [W57 报告](docs/reports/W57_report.md) · [收据](docs/reports/evidence/W57/verification.json)<br>DSH 线独立审查实测出 2 项调度缺陷 C-1 / C-2；**W58 已补齐 C-1（健康/启动异常兜底与干净 shutdown）与 C-2（partial 指数退避，0.5s 探针调用 16→3 次且真库部分失败不重复落库）**（`src/api/workspace.py`、`src/notify/service.py`、`tests/test_reminder_startup_recovery.py`、`docs/reports/evidence/W58/w57_c2_partial_backoff.json`），见 [W58 报告](docs/reports/W58_report.md)。<br>W60（历史通知按修订回读 `due_date`、当前身份手动摘要隔离、模拟跨日窗口去重、`1559/302`）已通过独立只读复核（[W60 报告](docs/reports/W60_report.md)）；其自身探针 [daily-outage-gap.json](docs/reports/evidence/W60/daily-outage-gap.json) 暴露的运行期每日作业断库未自动补检缺口转入 W61 修复。<br>审查报告（仓库外）：`D:\Yuki\毕设工作区\W57-T10-独立代码审查\W57-T10-独立代码审查报告-20261124.md` |
| **T-11** | 候选条文配准修复（方向评测的分母质量） | Review（已接入主链路与端到端实测闭环） | Codex | 方向评测的分母先修再扩量：①W32 spotcheck 20 条里候选条文与条款主题无关的有 10 条（condition 因此 12/20 判「不成立」），配准修好后该比例可判；②评估取候选正文必须覆盖 regulations 库（`yuki-regulation:*` 不在 `data/processed/laws.jsonl` 里，B-RS-02 就踩这条）；③扩量按**独立文本**去重（B 组与 D 组 5 条同文本 ⇒ 20 行只含 15 段独立文本）；④改动落在 `src/rag/**`（AGENTS.md §2.1 受保护路径），**动手前先取得负责人确认** | 现状证据：`docs/reports/evidence/W32/cache_replay/direction_spotcheck.csv`（20 行、候选与条款对照）<br>盲标输入（同一批 20 条，7 列）：`docs/reports/evidence/W58/dsh_方向判断标尺-盲标输入-20条-20261124.csv`<br>W58 盲标复核附记：20 条中确认 `B-RS-02` / `D-002` 的 `yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50` 位于 `data/raw/regulations/flk_20261110/articles.jsonl` L4575–4577（不在 `laws.jsonl`）<br>W84–W85 落地与闭环收据（主人授权 `src/rag/**`，见 [DECISIONS.md](DECISIONS.md) D-11 / D-12）：①W84 实现 `src/rag/reranker.py` 与 `ranking_policy("topic_calibrated")`（[rag_ablation.json](docs/reports/evidence/W84/rag_ablation.json)：基线错配 11/15 被 `100%` 拦截，新命中 `regulations` 11 处）；②W85 将 `rag_calibrate: bool = False` 透传接入 `ReviewService`、`WorkspaceFacade`、`POST /api/review` 与 `02-upload` UI，并在真实 420 条隔离 Chroma 索引 + 162 条司法解释上完成端到端检索+审查开关评测（[t11_e2e_eval.json](docs/reports/evidence/W85/t11_e2e_eval.json)：默认检索 Top-1 主题对齐率 `0.3333` (`5/15`, `10` 错配) → `topic_calibrated` 返回组 Top-1 对齐率 `1.0` (`12/12`, `0` 错配，`9` 组命中 `regulations`)，`service_switch_check.passed=true`）。<br>口径卡：`docs/reports/evidence/W58/dsh_方向判断标尺-口径卡-20261124.md` |

> T-01 ~ T-07 是 2026-11-21 主人给定的既有待办；**T-08 是本次核验新发现的**（仓库里几处文档与实测不一致），单列以便主人决定要不要收进主线。
>
> T-06 已 **Done**（2026-11-21）：四份文件已生成、已入库仓库根目录；`scripts/package_release.py` 的 `COMMON_EXCLUDE_NAME` 已含四个文件名，且根级 `files` 也走 `excluded()` 判定；`--target all --dry-run` 实测三包均不含这四份。索引与开工指令仍留在仓库外 `D:\Yuki\毕设工作区\协作骨架\`。

> T-02 由 Codex 于 2026-11-23 认领。本机归档核查已完成，两案仍缺同一合同版本的免责主句及对应条款，状态保留 In Progress。改动范围为本条、[W55 复核报告](docs/reports/W55_report.md)、[来源复核收据](docs/reports/evidence/W55/t02/source_review.json)和[回归收据](docs/reports/evidence/W55/t02/verification.json)。
> T-05 于 2026-11-24 由 Yuki 补登去饱和任务单（根因：`cninfo_candidates()` 每关键词只拉 2 页、`seDate` 留空、关键词仅 6 个，SHA 去重把命中全判 duplicate；实测 11-22=0、11-23=0、11-24=1，属趋零而非恒零）。**2026-11-24 主人 seq 644 批准后由 Codex 认领**（负责人改为 Codex，交接日期 2026-11-24），去饱和与 STALLED 告警按 `docs/plans/毕设-W58-Codex-开工指令-2026-11-24.md` §5 执行；本次仍只改台账，未动脚本。
> T-03 于 2026-11-24 归 Yuki（DSH 线出第一路标尺 v1，2026-11-24 主人 seq 643「按你推荐的来吧」定稿三个仲裁点）；Codex 作为第二路盲标方参与，见 `docs/plans/毕设-W58-Codex-开工指令-2026-11-24.md` §2；冲突仲裁交主人或第三方，DSH 线不合并不仲裁。
> T-11 于 2026-11-24 由 Yuki 新登记：方向评测的分母（候选条文配准）先修再谈准确率与扩量；改动落在受保护路径 `src/rag/**`，需负责人确认后再动。
> T-09 由 Codex 继续负责，W59 补齐离线 HTML 的 OCR 表格和识别提示。相同两页扫描件的在线与离线报告各保留 1 张表格和 7 条提示，逐格一致。真实跨页合并表格和主动降级的浏览器整链复验仍待补，状态保留 Review。 [W59 报告](docs/reports/W59_report.md)
> T-10 由 Codex 继续负责，W60 修复历史通知日期并分开显示手动、自动检查。独占 MySQL 与真实浏览器已验证，实际定时作业以加速时钟验证跨窗去重。常驻期间的定时检查故障恢复后仍缺自动补检，状态保留 Review。 [W60 报告](docs/reports/W60_report.md)
> T-10 的 W61 已补齐运行中每日检查失败后的自动补检。独占 MySQL 在应用保持运行时停库再起，恢复后补出 1 条，重复扫描新增 0 条。真实过夜常驻和 SMTP 实投递仍待验，状态保留 Review。 [W61 报告](docs/reports/W61_report.md)
> T-09、T-10 的 W62 由 Codex 继续负责。隔离实测的关停在途记账和连续部分失败已修复，真实扫描页的 RapidOCR 降级与重审已复验。待真实跨页续表样本与自然 09:00 观测终态，保留 Review。 [W62 报告](docs/reports/W62_report.md)
> T-03 的主负责人仍为 Yuki。W62 收到 DSH 的冲突清单，已按行与独立文本重算并保留差异。等待人工仲裁，方向 `accuracy` 仍为 `null`。 [差异收据](docs/reports/evidence/W62/direction-disagreement.json)
> T-09 的 W63 由 Codex 主负责。512 条真实法规的干净副本通过快捷启动、源库及应用重启、独立 MySQL 恢复和两账户归属核对。实测完整备份需要 SQL 与 `data/reviews/`。完整法规冷启动和不同电脑全新安装继续待验，保留 Review。 [W63 报告](docs/reports/W63_report.md)
> T-09 的 W64 由 Codex 主负责。本机隔离副本从空库准备独立 MySQL，认证版本 2 就绪，从空索引目录构建完整本机法规源的 23,160 条准入记录，并通过公开合同上传、入库、报告读取和两种导出。不同电脑从零安装仍待验，保留 Review。 [W64 报告](docs/reports/W64_report.md)
> T-09 的 W65 由 Codex 主负责。更新账户入口与合同归属流程。验收为游客能读本次报告、登录或注册保留认领去向、确认后可回到原报告，且其他账户不能读取。隔离 Chrome 验收通过，T-09 整体保持 Review。 [W65 报告](docs/reports/W65_report.md)
> T-09 的 W66 由 Codex 主负责。本地子 Agent 独立复核顶栏样式与键盘跳转。隔离 Chrome 复验首页和上传页的登录按钮、顶栏空白及 Tab/Enter 操作通过。T-09 整体保持 Review。 [W66 报告](docs/reports/W66_report.md)
> T-09 的 W67 由 Codex 主负责。复验 10 个业务页面、账户入口、七项开题功能、异常处理、独占 MySQL 的重启与备份恢复。学校和答辩包缺启动依赖、软归档缺历史回看、日期候选在事项留空时可入库，列为优先修正。T-09 整体保持 Review。 [W67 报告](docs/reports/W67_report.md)
> T-09 的 W68 由 Codex 主负责。含 OCR 的报告保留候选证据，履约日期由用户核对原件后手填；文字合同留空事项不能保存，日期抽取保留已填写的事项。真实扫描页、隔离接口和浏览器已复验，T-09 整体保持 Review。 [W68 报告](docs/reports/W68_report.md)
> T-09 的 W69 由 Codex 主负责。已修复改期草稿被回填覆盖，补齐所有者的归档回看和下载。真实浏览器和独占 MySQL 验证了快速切换、修订后提醒去重和跨账户隔离。已签扫描件缺明确日期，改期使用独立合成合同复验。T-09 整体保持 Review。 [W69 报告](docs/reports/W69_report.md)
> T-09 的 W70 由 Codex 主负责。资料库可按最新审查场景筛选，暗色偏好下修复上传标签，报告首屏提供规则复核卡片和原文定位。独占 MySQL、Edge 与全量回归已复验。扫描原页对照待补，T-09 保持 Review。 [W70 报告](docs/reports/W70_report.md)
> T-09 的 W71 由 Codex 主负责。报告可直达已核验的 PDF 页，对照原页与本页抽取文字，旧档保留全文。已用真实 5 页扫描件、Edge 和独占 MySQL 复验定位、翻页、放大、缺原件回退和归档隔离，规则与数字门禁通过。T-09 整体保持 Review。 [W71 报告](docs/reports/W71_report.md) [验收收据](docs/reports/evidence/W71/verification.json)
> T-09 的 W72 由 Codex 主负责。报告可直达条款原页并填写人工意见，保存后同步更新进度，支持继续至下一条待复核项。真实扫描合同验证了 1/21 保存、重新登录回查和账户隔离；风险卡直达由合成合同验证。T-09 整体保持 Review。 [W72 报告](docs/reports/W72_report.md) [验收收据](docs/reports/evidence/W72/verification.json)
> T-09 的 W73 由 Codex 主负责。归档审查可只读回看人工意见并定位原页，在用与归档审查均可下载 HTML 复核清单，合同 JSON 按审查编号附带意见。真实扫描合同及隔离浏览器复验通过，组合回归、规则和数字门禁均通过。T-09 整体保持 Review。 [W73 报告](docs/reports/W73_report.md) [验收收据](docs/reports/evidence/W73/verification.json)
> T-12 于 2026-11-26 由 Yuki 登记（主人 seq 688「可以交给 codex 问一下让他想办法怎么办」）：采集器扫描件密度问题，事实与验收见 `docs/plans/毕设-T12-采集器扫描件密度-20261126.md`；可并入 T-05 一起执行。DSH 线只提供实测数据，不改 `scripts/w12_contract_collector.py`。
> W74–W77（2026-11-27，Codex 主负责）：已完成交付打包补全（W74）、多 Agent 协同链条（完备性/立场/质检/自定义红线/交叉仲裁）与批注 Word 导出（W75–W76，`3374ca8`），以及 W77 `/favicon.ico` 控制台清零（9 页 0 报错/0 横向溢出）、二稿谈判成效对比导出（HTML/DOCX）、拓扑交互联动、大文件/旧 `.doc` 本地预处理 CLI（`scripts/prepare_contract_file.py`）与本机 OCR 4 份扫描件全链路实测；全量组合回归 `1633 passed / 305 subtests / 0 failed`。[W77 报告](docs/reports/W77_report.md) [W77 收据](docs/reports/evidence/W77/verification.json)
> W78（2026-11-27，Codex 主负责，获主人明确授权真调线上模型）：升级为「大模型驱动（语义风险深审 + 立场改写 + 质检辩论仲裁并发三专员）+ 规则/RAG 护栏校验」多 Agent 架构（默认关闭以保持离线确定性零破坏，`CONTRACT_REVIEW_AGENT_LLM_ENABLED=1` 开启），并将语义风险与可直接替换修订条款/退让底线接入拓扑面板、合规报告与批注 Word 导出；实测 DeepSeek `deepseek-chat` 跑通 2 份真实合同 A/B 对比（护栏通过率 `100%`，`provider_response_calls=6`），Edge 9 页 0 报错/0 横向溢出，全量组合回归 `1648 passed / 305 subtests / 0 failed`。[W78 报告](docs/reports/W78_report.md) [W78 收据](docs/reports/evidence/W78/verification.json)
> W79（2026-11-27，Codex 主负责）：在真实隔离 MySQL 9.5 + 120 条法规 Chroma 索引 + 真实 Uvicorn + 真实线上 DeepSeek + 真实 Edge 浏览器（9 页 1366×900）下完成十大业务场景全方位真机验收；过程中首轮真库复现并彻底修复 `src/persistence/repository.py` 在含大 `result_json` 排序时触发 MySQL `1038 Out of sort memory` 的真实产品缺陷（新增 `tests/test_w79_mysql_sort_buffer_fix.py`），复测全部 `10/10` 场景与截图视觉检查通过，全量组合回归 `1650 passed / 305 subtests / 0 failed`。[W79 报告](docs/reports/W79_acceptance_report.md) [W79 收据](docs/reports/evidence/W79/verification.json)
> W80（2026-11-28，Codex 主负责）：完成第一批真实使用体验打磨——全面去除 UI 工程调试字段（隐藏 Python dict/源码路径/`持久值-1`/`in_app`/`manual`/UTC 微秒并全部转为本地时间与中文业务标签，同步修复 `unified_diff` 末行粘连）；上传页在云模型就绪时默认展示「智能模式 + 多专家并发协同」及环境能力徽章并新增 4 步进度条；实现报告页与协作页职责去重及统计页指数说明去重，并对未人工指定类型的合同展示识别场景标签；在隔离 MySQL 9.5 + 真实 DeepSeek + Edge 下复跑 `10/10` 验收与 9 页截图核验通过，全量组合回归 `1655 passed / 305 subtests / 0 failed`。[W80 报告](docs/reports/W80_ui_polish_report.md) [W80 收据](docs/reports/evidence/W80/verification.json)
>
> W81（2026-11-28，Codex 主负责）：经主人拍板暂停每日语料采集器（`COLLECTOR_PAUSED = True`，保留 `--dry-run`/`--force` 与既有历史收据，登记 [DECISIONS.md](DECISIONS.md) D-9 并更新 T-05 / T-12）；新增用户可勾选大模型改写采纳导出（`variant=annotated` 定制批注版 + `variant=revised` 一键直接替换匹配原文段落/追加缺失条款并附《已应用修订对照表》的修订二稿 Word）；版本对比页新增按需大模型二稿商业让步与新引入隐患解读（`POST /api/compare/llm-analysis`，双侧原文护栏 + 夸大软化）；在隔离 MySQL 9.5 + Chroma + 真实 DeepSeek + Edge UI 实操验收通过（`05-report-w81.png` / `06-version-diff-w81.png` 零错误零溢出），全量组合回归 `1660 passed / 305 subtests / 0 failed`。[W81 报告](docs/reports/W81_report.md) [W81 收据](docs/reports/evidence/W81/verification.json)
>
> W82（2026-11-28，Codex 主负责）：新增三大业务智能体能力并严格保留原有护栏与兼容性——①报告页新增「法务追问」Tab（[contract_qa_llm.py](src/agents/contract_qa_llm.py)、`POST /api/review/{id}/qa`），支持条款聚焦、立场选择、快捷提问与原文锚定护栏；②合同包升级支持 `.docx` + `.pdf` + `.zip` 混包与中文化显示，并新增「大模型跨文档冲突深审」Agent（[batch_conflict_llm.py](src/agents/batch_conflict_llm.py)、`POST /api/review/batch/cross-analysis`），强制双文件原文摘录护栏；③履约页新增「大模型里程碑与条件义务拆解」按需候选提取（[obligation_llm.py](src/agents/obligation_llm.py)、`POST /api/contracts/{id}/obligations-llm`），强制原句锚定与 OCR 日期锁定且仅预填不自动入库（`src/agents/obligation_candidates.py` 确定性链路保持零改动）。`T-03` 方向评测维持诚实口径 `accuracy=null`（不代签真人标注）。在隔离 MySQL 9.5 + Chroma + 真实 DeepSeek + Edge UI 三页全链路验收通过（`05-report-qa-w82.png`、`02-upload-batch-conflict-w82.png`、`09-obligation-llm-w82.png` 零报错零溢出），全量组合回归 `1666 passed / 305 subtests / 0 failed`。[W82 报告](docs/reports/W82_report.md) [W82 收据](docs/reports/evidence/W82/verification.json)
>
> W83（2026-11-28，Codex 主负责）：依主人批准方案 1 落地方向层「异构多模型双盲 + 第三方 AI 裁判（LLM-as-a-Judge）」参考基准与系统对比实测（[w83_direction_ai_judge.py](scripts/w83_direction_ai_judge.py)）。对 20 条样本（15 组独立文本）中 14 条一致项直接确立共识，5 组冲突条款采用匿名化 Option A/B + 完整《保险法》/司法解释法条正文交由 DeepSeek 裁判仲裁（4 组采信 R2、1 组采信 R1）；同步评测 W38 冻结回放（15 组去重：`obligor 60.0% / direction 66.7% / condition 13.3% / all 6.7%`）与现行 `src/services/direction.py` 线上 DeepSeek 实测（15 组去重：`obligor 40.0% / direction 46.7% / condition 33.3% / all 13.3%`；20 行全量：`40.0% / 45.0% / 35.0% / 15.0%`），并量化验证 `T-11` 候选条文不匹配与保守 `parties` 拒答对联合吻合率的决定性约束。严守红线，未改动 `docs/labels/**` 与 `data/eval/**`，`human_accuracy` 继续诚实保留 `null`，登记 [DECISIONS.md](DECISIONS.md) D-10。全量组合回归 `1670 passed / 305 subtests / 0 failed`。[W83 报告](docs/reports/W83_report.md) [W83 收据](docs/reports/evidence/W83/verification.json)
>
> W84（2026-11-29，Codex 主负责）：依主人批准执行方向 1–3，落地三大能力：①`T-11` RAG 主题门控重排与 `regulations`（162 条）司法解释补强（[reranker.py](src/rag/reranker.py)、[index.py](src/rag/index.py) 默认 `calibrate=False` 保兼容，[DECISIONS.md](DECISIONS.md) D-11），15 组去重 A/B 消融拦截全部 11/11 错配组（Top-1 对齐率 `100%`、新命中 `11` 处，[rag_ablation.json](docs/reports/evidence/W84/rag_ablation.json)）；②`02-upload` 新增采购/SaaS/劳动用工 3 套行业红线包与身份隔离 JSON 导入导出，`05-report` 新增「补全与起草」Tab（[clause_draft_llm.py](src/agents/clause_draft_llm.py)、[docx_export.py](src/services/docx_export.py) `build_completed_docx`），融合空白填补+勾选改写+起草补全导出定稿 Word；③`07-analytics` 新增「管理层多合同合规简报」面板与 HTML/DOCX 导出（[portfolio_brief_llm.py](src/agents/portfolio_brief_llm.py)）。在隔离 MySQL 9.5 + Chroma + 真实 DeepSeek + Edge（1366×900）下全项验收通过（[live_acceptance.json](docs/reports/evidence/W84/live_acceptance.json)）；全量组合回归 `1677 passed / 305 subtests / 0 failed`，`w22_rule_gate`、`w13_verify_numbers`、`package_release --dry-run` 均退出 0。[W84 报告](docs/reports/W84_report.md) [W84 收据](docs/reports/evidence/W84/verification.json)
>
> W85（2026-11-29，Codex 主负责）：依主人批准全部落实 4 个优化方向：①`T-11` 端到端闭环，将 `rag_calibrate: bool = False` 接入 `ReviewService`、`WorkspaceFacade`、`POST /api/review` 与 `02-upload` UI（[review.py](src/services/review.py)），420 条隔离 Chroma 索引 + 162 条 `regulations` 评测实测默认 Top-1 对齐率 `0.3333`（10 错配）→ 重排返回组 Top-1 对齐率 `1.0`（0 错配，`9` 组命中 `regulations`）[t11_e2e_eval.json](docs/reports/evidence/W85/t11_e2e_eval.json)；②长合同（>18,000 字）按条款分块并发深审并去重归并（[llm_specialists.py](src/agents/llm_specialists.py) `MAX_CHUNKS=4`）且在 `03-review` 新增规则+大模型语义双层协同定位卡片（[advisory.py](src/ui/advisory.py) `render_source_risk_overlay_html`），支持定位原文、带条款参数预聚焦追问与人工复核直达；③`05-report` 新增「谈判沟通函」Tab（[negotiation_letter_llm.py](src/agents/negotiation_letter_llm.py)），生成 P0/P1/P2 分级沟通函并支持 Markdown/`.docx` 导出；④新增确定性核心商业要素提取与防注入 UTF-8 CSV 台账导出（[key_terms.py](src/agents/key_terms.py)），挂载于 `08-auth-library` 独立面板 `#library-ledger-section`（保持 W40/W44 既定 `tabitem` 集合不变）与 `01-dashboard` 摘要卡片。在隔离 MySQL 9.5 + Chroma + 真实 DeepSeek + Edge（1366×900）下全项验收通过（[live_acceptance.json](docs/reports/evidence/W85/live_acceptance.json)）；全量组合回归 `1684 passed / 305 subtests / 0 failed`，`w22_rule_gate`、`w13_verify_numbers`、`package_release --dry-run` 均退出 0。[W85 报告](docs/reports/W85_report.md) [W85 收据](docs/reports/evidence/W85/verification.json)
>
> W86（2026-11-29，Codex 主负责）：依主人批准 4 项打包完成系统能力与日常可用性升级——①`05-report` 新增在线红绿修订对比预览（`difflib` 字符级红删绿增）、行内微调同步 Word 导出（`POST /api/review/{id}/export-revised.docx`）及主体隔离标准条款库（[clause_library.py](src/services/clause_library.py)，`/api/clause-library*`、4 条预设与 JSON 导入导出、一键插入定稿补全）；②`09-obligation` 新增 RFC 5545 履约日历 `.ics` 导出（[obligation_calendar.py](src/services/obligation_calendar.py)、`GET /api/obligations/calendar.ics`）、5 档 30/60/90 天可视化时间轴（`#obligation-timeline`）及批量完成/顺延/取消（`POST /api/obligations/batch`）；③`02-upload` 合同包批量审查补齐 `stance` 与 `rag_calibrate` 透传，并新增一体化综合交付 ZIP 包导出（[batch_review.py](src/services/batch_review.py) `build_batch_dossier_zip`、`POST /api/review/batch/export.zip`）；④`04-collaboration` 新增执行可观测性面板 `#workspace-collaboration-observability`（[collaboration_viz.py](src/ui/collaboration_viz.py) `render_observability_panel`），展示耗时瀑布条、长合同分块覆盖、RAG 重排策略与护栏拦截明细。全量组合回归 `1693 passed / 305 subtests / 0 failed`（`577.96s`），`w22_rule_gate`（`strict_admission PASS`）、`w13_verify_numbers`（`matches=41 / mismatches=0`）、`package_release --dry-run` 均退出 0，隔离浏览器验收 [live_acceptance.json](docs/reports/evidence/W86/live_acceptance.json) `all_passed: true`。[W86 报告](docs/reports/W86_report.md) [W86 门禁收据](docs/reports/evidence/W86/rule_gate.json)

---

## 2. 状态取值

| 状态 | 含义 |
|---|---|
| Pending | 已登记，未开工 |
| In Progress | 有主负责人在推进 |
| Review | 产物已出，等审；审的人与做的**不是同一人** |
| Done | 验收标准已满足，且证据路径可核 |

---

## 3. 生命周期与规则

### 3.1 流转

```
Pending ──认领(指定主负责人)──▶ In Progress ──产物+收据齐备──▶ Review ──验收通过──▶ Done
   ▲                              │                              │
   └──────────── 验收不通过，退回 ─┴──────────────────────────────┘
```

- 状态只能单向前进，Review 退回直接回到 In Progress，不新开条目。
- Done 的条目不再出现在本表正文，只在必要时作为历史条目保留一行并标注 Done。
- 同一件事不重复登记。需要换负责人的，更新负责人字段并在备注里写交接日期。

### 3.2 单一负责人

- 每条任务**有且只有一个**主负责人，对三件事负责：验收标准是否被真的满足、结论是否基于真实证据、收据是否完整。
- 负责人可以换，换了要留交接记录。
- 需要多方参与时，其余参与方写在备注里，不并列成负责人。

### 3.3 验收门槛客观化

- 验收标准必须**能被一条命令或一个文件核对**，不能是「质量良好」「基本可用」这类主观描述。
- 合格线写成数字、退出码或文件存在性。例：T-01 的验收是「说明书 §6.15 的措辞与 `scripts/w22_rule_gate.py` 的现行实测一致」；T-03 的验收是「`accuracy` 不再为 `null`」。
- 门槛未达要如实记为未达。**不把已知缺口改称通过**（这是 `docs/reports/W22_规则改动准入门禁_20261109.md` 的原话，也是仓库一贯口径）。

### 3.4 变更分级：L1 / L2 自动，L3 需审批

| 级别 | 范围 | 谁批 | 附加要求 |
|---|---|---|---|
| **L1** | 只读核查、取证、写文档与报告；不改实现与产品行为 | 自动 | 不写仓库文件时无需收据；写了要列改动清单 |
| **L2** | 改实现、改规则、改测试、加新脚本；不改对外口径、不动受保护路径 | 自动 | 必须跑 pytest + `scripts/w22_rule_gate.py` + 数字门禁，三份收据齐备；受保护路径清单见 [AGENTS.md](AGENTS.md) §2.1 |
| **L3** | 改对外口径（说明书／答辩数字）、动受保护路径、动正式库 3306、动环境与凭据与模型配置、改交付范围与打包内容、删除既有文件 | **需主人批准** | 批准前不动；批准后把批准人、时间、范围写进收据 |

- 级别有疑问时**按高一级处理**。
- L2 做完发现触及 L3，**停下来**并把改动拆出来单独立项。
- 任务卡（`docs/plans/毕设-W*-Codex-开工指令-*.md`）自带的允许清单比本表更严时，以任务卡为准。

### 3.5 防循环

- **委派深度上限 2 层**（Codex → DSH → 回到 Codex）。第 3 层委派不发起，直接在上一层解决或上报。
- **同一任务不重复委派**。DSH 已经交过的东西不再派第二遍。
- **失败即上报，不重试到底**。同一命令连续失败 2 次就停下来写清现象与已排除的原因，不做第 3 次。
- **任务卡不重叠**。同时在跑的任务卡不得改同一批文件；派工前先看 `git status` 与当前 HEAD。
- **额度是硬约束**。外部调用失败且原因指向额度/凭据时，立刻停手并记录剩余额度与恢复时间，不要用改口径的方式绕过。
- **未验证就写未验证**。委派出去的事，没拿到带出处的产物就记 `pending`，不记 Done。
