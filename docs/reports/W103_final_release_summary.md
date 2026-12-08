# W103 · 最终收尾基线与答辩实测数字清单

> 更新日期：2026-12-02  
> 对应仓库：`D:\ZM\基于多Agent协作的合同合规审查系统`（分支 `main`，功能封板涵盖 `dd8a0a2` 及 W103 共享法规同步加固）  
> 用途：汇总当前系统的真实工程基线、门禁数据、在线多 Agent 与法规同步实测结果、交付包清单，以及与旧版说明书/答辩材料对照的口径更新表。

---

## 1. 最终基线与门禁实测总表

### 1.1 自动化回归与三大硬门禁

| 检查项 | 执行命令 | 实测结果 | 证据出处 |
|---|---|---|---|
| **全量组合回归（W103 最终）** | `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py` | **`1744 passed, 305 subtests passed, 0 failed`**，耗时 **`835.76s`（0:13:55）** | `docs/reports/evidence/W103/pytest_full.txt`、`docs/reports/W103_report.md` |
| **规则准入门禁（W27）** | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W103/rule_gate.json` | 退出码 **`0`**，`strict_admission PASS`；`in_scope hits=6/6, misses=0`；`controls FP=0, TN=24, new_controls=18` | `docs/reports/evidence/W103/rule_gate.json` |
| **数字一致性门禁** | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 **`0`**，43 项中 **`matches=41 / mismatches=0 / withdrawn=2`** | `docs/reports/evidence/W103/numbers.json` |
| **交付包体积预检** | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | 退出码 **`0`**，`github` ≤ 500 MB、`school` ≤ 200 MB、`defense` ≤ 500 MB 全部达标 | 本轮打包与校验见 §1.3 |

### 1.2 真网 `deepseek-flash` 多 Agent 与在线法规同步实测（W102）

- 证据文件：`docs/reports/evidence/W102/deepseek_flash_live_acceptance.json`（测试环境配置：`provider=deepseek`，`model=deepseek-flash`，`formal_db_connections=0`，`dotenv_modified=false`，`real_repo_laws_modified=false`）
- 总结论：**`all_passed: true`**，**`8 / 8` 在线大模型 Agent 链路全部通过**，在线法规更新检查与隔离全量同步通过：
  1. 主流程多 Agent 并发审查（`01_main_multi_agent_review`）：耗时 `22.39s`，`provider_response_calls=3`，`semantic_findings_count=5`，`rewrites_count=5`，规则/RAG 护栏审核 `10/10` 通过（`rejected_count=0`，`grounding_pass_rate=1.0`），导出批注 Word（18 条批注）与修订二稿 Word 均合法；
  2. 7 个按需垂类大模型智能体（`02`~`08`）全部 HTTP `200` / `status="success"` 并通过各自原文护栏与 Word/MD/HTML 导出校验；
  3. 在线法规更新/同步工具（`09_online_law_sync`）：更新检查返回 `check_status="checked"`（检出上游 `thu-lawyer/china-law-mcp` 提交 `cb6adb1241b6`），隔离执行同步返回 `run_status="updated"`，新增入库 `25,976` 条，同步后隔离汇总 `total_records=26,196`、`distinct_laws=367`、`current_effective_records=23,490`、`eligible_today_records=23,160`、`latest_effective_date="2027-01-01"`，清理全部临时目录。

### 1.3 四套正式交付 ZIP 包清单（W103 最终封板生成）

> 输出目录：`D:\ZM\毕设最终交付-20261202\`（基于封板提交 `6a6289c` 生成，均不含 `.env` 与协作脚手架文件；详细校验记录见 `docs/reports/evidence/W103/packages_verify.json`）。

| 交付目标 | 文件名 | 原始 / ZIP 体积 | 包内成员数 | ZIP SHA-256 | `--verify` 状态 |
|---|---|---|---|---|---|
| `software` | `基于多Agent协作的合同合规审查系统-software-20261202.zip` | 170.5 MB / **38.49 MB** (`40,358,048` B) | 170 | `94edd007fe7703c8a8cb5d93bf63cd9a875e85107f1a51b02f879dde125a3fb9` | `passed` |
| `github` | `基于多Agent协作的合同合规审查系统-github-20261202.zip` | 383.4 MB / **169.84 MB** (`178,088,473` B) | 4871 | `e29a14b19ef1484364883b909fac54b151f54629ef93c81747900ccfda29a99e` | `passed` |
| `school` | `基于多Agent协作的合同合规审查系统-school-20261202.zip` | 36.1 MB / **28.23 MB** (`29,599,610` B) | 345 | `abefa769b41ada8483f0a11eda062b29c9e40286afa1d0721a95628860398819` | `passed` |
| `defense` | `基于多Agent协作的合同合规审查系统-defense-20261202.zip` | 36.1 MB / **28.23 MB** (`29,599,611` B) | 345 | `71847ef49dbe06e3a523bad9ee783a5927035fec031166f2c74e4a49a16aefc5` | `passed` |

---

## 2. 多 Agent 架构与职责清单

系统采用「**确定性基线兜底 + 在线大模型主流程多专员并发 + 垂类按需智能体 + 规则/RAG 护栏校验**」双模协作架构，由 `src/agents/supervisor.py` 与 `src/services/llm_engine.py` 协调：

### 2.1 主流程并发专员与护栏

| 角色 / 节点 | 运行模式 | 职责与核心文件 |
|---|---|---|
| 编排中枢 | 双模通用 | `src/agents/supervisor.py`：LangGraph 编排场景路由、条款抽取、合规检查、完备性/立场/质检与报告汇聚 |
| 语义风险深审专员 (`llm_semantic_risk`) | 在线大模型 | `src/agents/llm_specialists.py`：并发识别规则正则之外的隐性商业与法律语义风险（支持长合同按条款分块并发归并） |
| 立场红线改写专员 (`llm_stance_redline`) | 在线大模型 | `src/agents/llm_specialists.py`：结合审查立场（甲方/乙方/中立）生成可直接替换的修订条款与退让底线 |
| 质检辩论仲裁专员 (`llm_critic_judge`) | 在线大模型 | `src/agents/llm_specialists.py`：交叉审校各路发现，过滤过度推断并统一风险等级判断 |
| 规则/RAG 原文护栏 (`rag_evidence_guardrail`) | 确定性校验 | `src/agents/llm_specialists.py` / `src/agents/compliance_checker.py`：校验引用法条与合同原文摘录一致性，拦截无据引用与夸大措辞（不依赖模型外呼） |
| 离线确定性专员链路 | 离线默认兜底 | `clause_extractor.py`、`compliance_checker.py`（5 条核心规则）、`completeness_auditor.py`、`stance_auditor.py`、`critic_auditor.py`、`report_generator.py`：无密钥或关闭云模式时全流程可独立闭环 |

### 2.2 7 个垂类按需大模型智能体（次级入口均带显式二次确认）

| 智能体名称 | 源码路径 | REST API 入口 | UI 页面位置 |
|---|---|---|---|
| 法务追问助手 | `src/agents/contract_qa_llm.py` | `POST /api/review/{review_id}/qa` | `05-report`「法务追问」Tab |
| 缺失条款补全与起草 | `src/agents/clause_draft_llm.py` | `POST /api/review/{review_id}/draft-clauses` | `05-report`「补全与起草」Tab |
| 谈判沟通函生成 | `src/agents/negotiation_letter_llm.py` | `POST /api/review/{review_id}/negotiation-letter` | `05-report`「谈判沟通函」Tab |
| 版本对比商业分析 | `src/agents/revision_llm.py` | `POST /api/compare/llm-analysis` | `06-version-diff` |
| 多合同管理层合规简报 | `src/agents/portfolio_brief_llm.py` | `POST /api/analytics/portfolio-brief` | `07-analytics` |
| 合同包跨文档冲突深审 | `src/agents/batch_conflict_llm.py` | `POST /api/review/batch/cross-analysis` | `02-upload` 合同包模式 |
| 履约里程碑与条件义务拆解 | `src/agents/obligation_llm.py` | `POST /api/contracts/{contract_id}/obligations-llm` | `09-obligation` |

---

## 3. 核心功能与工程能力验收对照表

| 模块 | 已实现与已验证能力 | 主要证据路径 |
|---|---|---|
| 1. OCR 扫描件识别 | 文字层优先 + PP-StructureV3 Mobile + RapidOCR 降级；扫描页原页影像与提取文本对照、页码/位置锚定；离线/无 OCR 模型清晰提示 | `docs/reports/W94_W97_report.md`、`docs/reports/W102_report.md` |
| 2. 场景识别与策略路由 | 13 类场景标签（`src/agents/scenario.py`）+ 4 套审查策略包（`src/services/playbooks.py`）+ 行业红线一键加载 | `docs/reports/W87_report.md`、`docs/reports/W53_report.md` |
| 3. 多 Agent 协作与在线大模型 | `deepseek-chat` / `deepseek-flash` 真网 8/8 全通；主流程 3 专员并发 + 7 垂类智能体 + 护栏校验；次级云功能前后端双重二次确认；10 页切换零 SSE 中止报错 | `docs/reports/evidence/W102/deepseek_flash_live_acceptance.json`、`docs/reports/W99_report.md`、`tests/test_w98_sse_cloud_confirm_and_packager.py` |
| 4. 法规检索与在线同步 | 23,160 条准入法规本地检索 + `src/rag/reranker.py` 主题门控重排可选开关；`08-auth-library` 新增「在线法规更新/同步工具」（GitHub API + Atom 兜底、GitHub Raw 优先下载、维护账号授权 403/422、候选快照完整性与防缺条降级校验、发布后真索引子进程 `preparing → ready` 切换、审计日志） | `src/services/law_sync.py`、`docs/reports/W103_report.md`、`tests/test_w101_law_sync_and_deepseek_flash.py`、`docs/reports/evidence/W102/deepseek_flash_live_acceptance.json` |
| 5. 版本对比与导出 | 两版本条款/风险差异对照、2~5 份多合同横向比选矩阵（含币种/税率/周期）、批注 Word / 一键替换修订二稿 Word / 补全定稿 Word / 脱敏对比、Word 预览与导出统一锚点计划 | `src/services/docx_export.py`、`docs/reports/W94_W97_report.md`、`docs/reports/W99_report.md` |
| 6. 免登录、账户认领与资料库 | 游客直审 + 登录后认领；JWT + Cookie 主体隔离；配置备份/恢复 ZIP 限制登录用户导出；条款级全文检索、自定义标签与签核审批单 | [W92 恢复收据](evidence/W92/verification.json)、`docs/reports/W94_W97_report.md`、`tests/test_w101_law_sync_and_deepseek_flash.py` |
| 7. 履约提醒、调度与数据可视化 | 履约到期提取（OCR 合同锁定待核）、`.ics` 日历导出（含 `SEQUENCE` 与关闭项去闹钟）、启动断库恢复与运行中退避补检；工作台行动中心、合规操作审计日志与统计分析 | `docs/reports/W88_report.md`、`docs/reports/W89_report.md`、`docs/reports/W94_W97_report.md` |

---

## 4. 说明书与答辩材料口径更新对照表

供同步更新外部说明书（最新已有 `2026-11-24-v10.docx`）与答辩 PPT/视频时核对使用：

| 核对项 | 旧文档常见数字/描述 | 当前最新实测口径（2026-12-02） | 出处 / 收据 |
|---|---|---|---|
| **全量组合回归** | `1535 passed / 302 subtests`（W53）或 `1730 / 305`（W97） | **`1744 passed / 305 subtests / 0 failed`**（耗时 `835.76s`） | `docs/reports/evidence/W103/pytest_full.txt` |
| **规则门禁** | W22/W23 历史 `5/7` 或 `5/13`（仅作历史留档） | 现行 W27 语料 **`strict_admission PASS`**（`in_scope 6/6, FP=0`，退出码 `0`） | `docs/reports/evidence/W103/rule_gate.json` |
| **数字一致性门禁** | `matches=41 / mismatches=0 / withdrawn=2` | 保持一致：**`matches=41 / mismatches=0 / withdrawn=2`**（退出码 `0`） | `docs/reports/evidence/W103/numbers.json` |
| **在线大模型多 Agent** | 早期仅离线规则/单次通用建议、默认关闭外呼 | 支持在线 `deepseek-chat` / `deepseek-flash`（真网 **8/8** 全通，含 3 主流程并发专员 + 7 垂类智能体），且保留零外呼离线基线 | `docs/reports/evidence/W102/deepseek_flash_live_acceptance.json` |
| **法规更新维护** | 仅本地静态 `laws.jsonl` 快照快查 | 新增 `08-auth-library`「在线法规更新/同步工具」与 `05-report` 快捷跳转（真网检查+同步新增 `25,976` 条实测通过） | `src/services/law_sync.py`、`tests/test_w101_law_sync_and_deepseek_flash.py` |
| **GitHub 交付包体积** | W54 约 `849.4 MB`（超出 500 MB 上限） | 通过目标白名单/前缀收敛至 **`383.3 MB <= 500 MB`**（不删除仓库源文件，保留 `W34/verification.py`） | `scripts/package_release.py` |
| **技术栈与版本说明** | 开题早期曾写 Gradio 4 / PaddleOCR-VL | 实际运行并锁定为 **Gradio 6.19.0**、**PP-StructureV3 Mobile + RapidOCR**、**Python 3.11.9**、**LangGraph 1.2.16**、**MySQL 8.0+（验收实测 9.5.0）** | `PROJECT.md` §2、`requirements.txt` |

---

## 5. 诚实边界与保留未验项（答辩需如实说明）

1. **方向判断人工仲裁基准（`T-03`）**：已完成 20 条样本双盲标尺与异构 AI 裁判参考实测，真实人工仲裁尚未闭环，方向 **`accuracy` 维持 `null`**（`accuracy_status = pending_human_labels`），未用模型结果回填。
2. **13 类场景分类人工基准（`T-04`）**：已扩展至 13 类场景标签并完成逻辑测试，尚未建立 13 类×3~5 份真人标注基准，因此不报分类准确率数值。
3. **两条历史免责样本缺陷（`T-02` `RS-06` / `RS-10`）**：原公开合同版本缺少对应免责主句，门禁已单列为 `corpus_defect`，未采用放宽正则的方式凑指标。
4. **第二台全新物理机安装与外部真实投递**：本机已使用实际交付 ZIP 在隔离空库、新建虚拟环境与本机依存下完成冷启动（23,160 条索引建库 568.14s）与重启复用实测（[W102 报告](docs/reports/W102_report.md)），尚缺第二台无缓存全新 Windows 物理机安装复验、真实 SMTP 外发邮件收件箱投递以及自然过夜跨日调度实测。
