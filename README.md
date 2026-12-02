# 基于多 Agent 协作的合同合规审查系统

> 广州华商学院 · 人工智能学院 · 计算机科学与技术 · 2027 届
> 作者：黄垚钧 · 导师已同意选题（2026-10-18）

本系统辅助合同初审：读取合同、定位可疑条款、给出可回查的候选依据链。工程功能、人工法律判断与模型效果分别验收。

## 主控文档

[项目总览](项目文件/README.md)保留原始里程碑；运行方式以本文和[运行说明](docs/runtime.md)为准。[系统与实验全记录附录](docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md)串联实现、门禁、证据与负结果。本轮依据W40，W39没有形成这两个文档的交付。

## 当前系统

LangGraph编排Supervisor与条款提取、合规检查、报告生成Specialist；可选场景路由与抽取并行。解析后先在合规节点内完成本地候选检索与规则定位，再汇聚报告。规则信号不是违法概率，候选法条不是已确认适用法条。

方向层独立读取既有候选和录制缓存，只回答`obligor / direction / condition`，附原文证据；不改规则分数、不作效力认定。报告页把原文、规则信号、候选溯源、规则对应依据和独立建议分区呈现。一般LLM建议与方向三字段是不同任务。

工作台使用原生 Gradio，并设有人工复核评测页。游客可直接上传合同并读取报告。需要将报告保存到个人资料库时，从报告点“保存到我的资料库”，在[账户页](/account)登录或注册，随后确认认领本浏览器的游客记录。认领后可以回到同一份报告。日常回看从合同资料库的“合同列表”开始，账户维护从右上角“账户管理”进入（`/account/security`）。

系统同时支持可选在线大模型多 Agent 协同（配置 `CONTRACT_REVIEW_AGENT_LLM_ENABLED=1` 与服务商密钥后启用，实测兼容 DeepSeek `deepseek-chat` / `deepseek-flash`，主流程并发三专员与 7 个垂类按需智能体均受规则与原文/RAG 护栏校验；所有次级云功能入口需显式二次确认，未配置密钥或选择离线模式时保持零外呼确定性运行），并在 `08-auth-library` 配备「在线法规更新/同步工具」（默认离线可用，联网增量同步需显式触发）。

W40 使用独占 MySQL 和 Chrome 验证了游客审查、注册、认领、退出、再次登录、续期、跨身份拒绝与离线下载。截图记录当时的界面。 [W40 验收收据](docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json)

## 官方七功能进度

| 功能 | 已实现及已验证范围 | 证据 | 仍未完成的验收 |
|---|---|---|---|
| OCR扫描识别 | 文字层优先、结构OCR与降级；有公开扫描件实测 | [W12 F](docs/reports/W12_F_扫描件OCR实测.md) | 复杂表格与更广样本的真人金标准pending |
| 六场景识别 | 规则路由与证据展示；不等于独立模型分类 | `src/agents/scenario.py::DEFAULT_SCENARIO_LABELS`、W25证据 | 独立双人标注下的识别效果pending |
| 多Agent协作 | 顺序/并行编排、重试、事件与回放 | [W13](docs/reports/W13_completion_20261107.md)、`src/agents/supervisor.py` | 不宣称已完成专家模型协商或通用法律准确率 |
| 版本对比 | 文本、条款与风险对照；有配对测试和复核界面 | [W11版本评测](docs/reports/W11_C_版本对比评测.md) | 已签真实修订合同的独立人工代表集pending |
| 数据可视化 | 原生页面展示真实身份作用域统计，并列分母、来源与样本不足 | `src/services/analytics.py`及工作台实现 | 长期真实业务记录下的完整使用验收pending |
| 免登录、注册与个人库 | Cookie认证、资料隔离、匿名记录认领、维护与续期；本轮真MySQL点击已验 | [W40 UI证据](docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json)、[W5](docs/reports/W5_round1_report.md) | 主库长期使用与真实邮件投递未验收 |
| 履约提醒与到期预警 | 可追溯人工日期、站内通知、调度与幂等；邮件发送代码已实现 | `src/services/due_dates.py`、`src/notify/mail.py`及W16报告 | 真实事项/原文日期与长期调度pending；SMTP需双开关且尚无真实投递验收 |

邮件能力应表述为“已实现、opt-in双开关、未启用未实投递验收”，不能写“未实现”。实现与本轮关闭发送可同时成立；SMTP接受也不能证明收件箱实际送达。

## 启动与使用

以下命令在仓库根执行。先备好已有Python环境、本机MySQL和授权使用的本地语料/索引；raw、processed和运行索引不随Git完整交付。新电脑安装与本轮复用环境验收是不同范围。

```powershell
Set-Location -LiteralPath 'D:\ZM\基于多Agent协作的合同合规审查系统'
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath env.example -Destination .env }
```

仅在本机填写`.env`，不要覆盖已有配置、不要把值入库。必须核对的键名：`CONTRACT_REVIEW_HOST`、`CONTRACT_REVIEW_PORT`、`CONTRACT_REVIEW_DB_HOST`、`CONTRACT_REVIEW_DB_PORT`、`CONTRACT_REVIEW_DB_USER`、`CONTRACT_REVIEW_DB_NAME`、`CONTRACT_REVIEW_DB_PASSWORD`、`CONTRACT_REVIEW_JWT_SECRET`。OCR可选键见`env.example`；模型、预算和邮件键见[运行说明](docs/runtime.md)与对应源码，默认不授予外呼权限。

首次部署可用 Python 3.11 执行 `python -B scripts/bootstrap.py`。需要扫描件识别时加 `--with-ocr` 并按运行说明预置模型。验证通过的 `.runtime/venv` 会被自动用于启动。双击根目录 `一键启动.cmd` 打开工作台，也可执行 `cmd /d /c .\start.bat`。开始审查前查看法规索引状态。上传扫描件时还要核对 OCR 状态。账户入口为 `/account`，个人库路径为 `/ui/08-auth-library/`。 [运行说明](docs/runtime.md#环境准备与限制)

本轮实际组合回归命令如下，在仓库外复制项目中执行，避免测试夹具或Chroma读写影响原项目；准备与复跑命令见附录。不要把裸跑数与组合数混比。

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json
```

基线实跑：1380 passed, 268 subtests passed in 199.20s (0:03:19)（`docs/reports/evidence/W40/before/pytest-r3/command.json::pytest`）。**当前最终收尾基线（W103 收尾）**：`1744 passed, 305 subtests passed, 0 failed` in `835.76s (0:13:55)`（详见 [W103 报告](docs/reports/W103_report.md) 与 [W103 终验收尾清单](docs/reports/W103_final_release_summary.md)）。
历史口径（归档，不作为当前基线）：W40 after 1398、W42 after 1413、W53 1535/302（`docs/reports/W53_report.md` L66）、W94–W97 1730/305（`docs/reports/W94_W97_report.md`）、W98–W102（`dd8a0a2`）1743/305。数字守门实跑43项：matches=41、mismatches=0、withdrawn=2；total按活动checks与withdrawn相加（`before/numbers/stdout.log`）。这些不是法律效果指标。

### 复现首次交付走查

既有入口`cmd /d /c .\scripts\accept_w31.cmd`需要本机现有MySQL、Chrome、Playwright及对应数据；它会建立新独占实例并留证，不应在当前冻结目录直接重跑。W40在外部源码与物理索引副本中复用该生命周期；[验收原理](docs/reports/W31_e2e_README.md)与附录给出本轮入口。没有录制视频，截图序列不等于完整视频交付。

### 复现路径

公开来源与许可见[data/raw/_sources.md](data/raw/_sources.md)。`scripts/w12_contract_collector.py`负责受控公开材料采集，`scripts/preprocess_data.py`负责规范化，`scripts/w29_narrow_ingest.py`保留候选筛选/入库流程，`scripts/w31_ranking_bench.py`和`scripts/w35_ccl_bench.py`提供检索评测，`scripts/w37_direction_human_eval.py`只读取真人标注。W40期间不执行采集、全库索引重建、模型调用或正式库切换。

## LLM 实际状态

[W3.1](docs/reports/W3.1_report.md)记录过通用建议接缝的真实成功响应，仅证明指定样本管线通；不能移作方向模型效果证据。W37冻结方向基准实读`human_reviewed=0`、`recorded_model_responses=0`、`model_pairs=561`（`docs/reports/evidence/W37/direction_human_eval.json`同名字段）。三字段`judged_pairs=0`，`accuracy=null`、`accuracy_status=pending_human_labels`：准确率尚不存在，不能写成0。

方向人审需双人独立标注与仲裁，不能用模型列或CCL近似映射回填。当前离线不确定回退、故障测试及字节一致回放不构成真实语义能力证明。本轮`provider_response_calls=0`、`external_requests=0`、`actual_model=null`，来源为本轮进程与浏览器收据；不代表其他进程在同一时段的网络活动。

## 数据与验证

系统默认与r5属于同一项目法规语料在不同阶段的快照，不是两个独立语料实验。物理文件、准入集合、审查日期和排序模式必须随论文数字一起引用。

本轮2026-11-17按sqlite-current-three-dates-v1实测：default输入30523、可入库23160；r5输入23784、可入库23784；交集23160，default独有0，r5独有624，交集内容变化0。同一项目语料的两个阶段快照，不是两套独立语料。 固定查询与代码，对比lexical/prior/prior_law后，额外记录会改变部分覆盖或排序指标，不能把两快照论文数字混用。

| 模式/集合 | default覆盖 | r5覆盖 | default hit@3 / MRR | r5 hit@3 / MRR | 同分母位次变化对数 |
|---|---|---|---|---|---|
| lexical/gold | 30/55 | 46/55 | 5 / 0.15 | 8 / 0.151268115942029 | 2 |
| lexical/independent | 66/108 | 66/108 | 26 / 0.38131313131313127 | 26 / 0.38131313131313127 | 0 |
| prior/gold | 30/55 | 46/55 | 5 / 0.15476190476190474 | 10 / 0.1983695652173913 | 1 |
| prior/independent | 66/108 | 66/108 | 36 / 0.4993686868686869 | 36 / 0.49179292929292934 | 1 |
| prior_law/gold | 30/55 | 46/55 | 14 / 0.4436507936507937 | 22 / 0.4157608695652173 | 2 |
| prior_law/independent | 66/108 | 66/108 | 62 / 0.8868686868686869 | 62 / 0.8868686868686869 | 0 |

时效/来源未知4327条，来源分布{"CCL-DRR": 4327}；直接可据现有状态/来源/三日期修复0条（0.00%）。正文对应比例83.91%只是补证线索，不能当可入库比例；没有修改原数据。指纹、排除逐行明细与每对位次见W40/corpus_alignment.json。

同分母复核单独列出；不得直接比较上表不同gold分母的MRR：

| 模式/集合 | 共同在库期望对 | default hit@3 / MRR | r5 hit@3 / MRR |
|---|---|---|---|
| lexical/gold | 30 | 5 / 0.15 | 5 / 0.12777777777777777 |
| lexical/independent | 66 | 26 / 0.38131313131313127 | 26 / 0.38131313131313127 |
| prior/gold | 30 | 5 / 0.15476190476190474 | 5 / 0.15416666666666667 |
| prior/independent | 66 | 36 / 0.4993686868686869 | 36 / 0.49179292929292934 |
| prior_law/gold | 30 | 14 / 0.4436507936507937 | 14 / 0.4263888888888889 |
| prior_law/independent | 66 | 62 / 0.8868686868686869 | 62 / 0.8868686868686869 |

覆盖按通过原eligible_law的记录计算。上游候选文件里写有某条法名/条号，不代表该条通过入库筛选；因此不能拿未过滤文件的法名计数声称default也覆盖46/55。以上是本轮现代码的两个快照对照；不是W34c扩大候选快照的准入重跑。

gold与独立公开文书评测的用途是候选检索；CCL-DRR是上游生成条款的标准配对，不是真实合同的人工法律审查。CCL的test/dev原始行分母与“在库可判定对”分母不同，重复行权重与缺覆盖不能隐去。具体数字、同分母比较及引用/family/排序三套口径见附录，不能互相换算。

### 已知限制与负结果

- W34/W34b/W34c保留覆盖收益，但同分母位次/MRR仍未全部恢复；`status=not_admitted`、`activated=false`、`formal_writes=0`（W34c/checks.json）。不是“扩库后检索更准”。
- W35整体`not_all_gates_passed`，唯一未过项`W34_candidate_existing_gates`；第三方相对红线不替代旧集准入。
- 多法并列查询没有唯一机械选择信号，不能根据评测答案挑法；原诊断见W34c/multiple_diagnostic.json。
- 邮件发送已实现，但本轮未启用；真实投递、真实履约事项和长期调度未完成验收。
- 正式库仍`awaiting_owner_confirmation`、activated=false、formal_writes=0（W30/promotion_20261112/checks.json）；隔离验收不能称为正式上线。
- 方向准确率尚不存在；W38定向检查未见交付报告，不替后续录制或人审编结论。
- 两个阶段的法规快照不可混标；时效/来源不足的记录不能猜状态。语料差异结论以本轮复算为准。
- W42保留全部240个原成员：164份git跟踪文件按批准SHA严格逐字节校验，76份本地产物只记录类别、大小、mtime及本轮变化；未跟踪产物不参与逐字节比较。继承W36报告生成器与W41索引闸门两项批准值，本轮不再改源码。W41开工前SQLite漂移且changed_in_W41=false，历史238/239及原字面未通过原样保留；沿用旧字面口径仍为红。
- 当前 W42 口径：默认上限25,000条合格记录、写入batch≤64；25,001条在创建索引目录和打开原生客户端前拒绝。四处显式传参：src/rag/index.py:472、src/rag/index.py:584、src/services/index_worker.py:87、src/services/review.py:205（调用行，参数在:206）；真实语料default 23,160条、r5 23,784条均放行。旧完整已验快照可只读复用，部分/增量按完整目标计数。
- W42按原build_index、原始JSONL、新目录顺序实测：default全量23,160条：完成=True、建库505.521302秒、进程总耗时519.265秒、Windows GetProcessMemoryInfo峰值工作集529,981,440 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False；r5全量23,784条：完成=True、建库570.669189秒、进程总耗时580.307秒、Windows GetProcessMemoryInfo峰值工作集535,285,760 B、native/seed调用2/1（seed复制0）、batch实际最大64、退出码0、0xC0000005复现=False。两次23k规模在本机本轮通过，均未复现chromadb_rust_bindings.pyd崩溃；这不证明16万条规模或长期运行安全。原始索引、stdout及资源收据仅留.runtime/w42，不提交；报告见docs/reports/W42_report.md。
- Git pack在W42实现提交前实测80.45 MiB；提交4ac4e74后只读复核为81.14 MiB，新增pack已记录于W42/post_commit_pack.json；触发原因未核实，数值分别绑定测量HEAD与时点，后续普通归档提交不保证维持相同大小。W41原始repack收据的历史81.56 → 80.45 MiB与本轮提交前只读复核一致，本轮git fsck退出0，未repack、未改写历史、未prune。历史可达大blob仍在：W34 selection.json 34,462,224 B（32.87 MiB），两份思源字体合计33,493,260 B（31.94 MiB），大型per-pair checks.json 24份、11,343,633–12,562,692 B；修改当前文件不会让历史可达blob消失。

## 目录

| 路径 | 内容 |
|---|---|
| `src/agents/`、`src/rag/` | 规则链路、依据挂载、本地候选检索与快照筛选 |
| `src/auth/`、`src/persistence/`、`src/notify/` | 认证、持久化与opt-in邮件 |
| `src/api/`、`src/ui/` | 同源接口、原生Gradio页面和独立账户入口 |
| `scripts/`、`tests/` | 复现、受控采集、评测与隔离回归 |
| `data/raw/`、`data/processed/`、`data/indexes/` | 原始资料、规范化语料与本机快照；不是Git克隆自带的完整数据包 |
| `docs/design/` | Open Design原静态稿、产品样式与本地字体 |
| `docs/reports/`、`docs/appendix/` | 各轮报告、原始证据与本轮自足附录 |

## 协作与禁止项

本轮只按W40授权范围更新，不改规则、排序、样本、标签或旧证据；不写原`data/`与`.runtime/`，不替换索引批准基线，不切正式库，不push。W15文档明文凭据清理由W40 §8.5单独授权，只清当前文本，不重写Git历史。

### 引用与致谢

公开合同来源为北京市市场监管局与首都之窗，需保留原机关、许可和来源台账。[CCL-DRR](https://github.com/im1129/CCL-DRR)提供上游生成条款与候选法条，[CUAD](https://github.com/TheAtticusProject/cuad)提供英文合同标注；另有[china-law-mcp](https://github.com/thu-lawyer/china-law-mcp)和[行政诉讼案例索引](https://github.com/thu-lawyer/xingzheng-susongfa-case-index)。获取方式、附条件非商业署名与再分发限制以本地来源台账和上游许可原件为准，不把生成条款、法条或案例行数写成完整合同数。本轮离线读取，没有重新下载或在线认证法律时效。

最后更新：2026-12-02；W42 口径与历史门禁保留在原报告及附录历史表；W98–W103 最终收尾实测、在线 `deepseek-flash` 多 Agent 验收与全套交付包清单见 [W103 终验收尾清单](docs/reports/W103_final_release_summary.md)。
