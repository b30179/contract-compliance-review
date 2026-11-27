# W76 多子 Agent 并行全线打磨（质检反思、自定义红线、交叉仲裁与 9 页巡检）

2026-11-27，主负责人 Codex（并行调遣 4 位文件互斥编码子 Agent 完成底层模块、UI 样式与验收脚本构建）。在 W75 基线（`1598 passed / 305 subtests / 0 failed`）之上，保留 `src/rag/**`、`src/agents/compliance_checker.py`、`src/services/direction.py`、`src/services/llm.py`、`src/persistence/models.py`、`MAX_FILE_BYTES = 5 MiB` 及 `.env` 完全不动，完成系统打磨与真实 Edge 全站巡检。

## 一、改了什么

1. **质检反思专家与四方交叉仲裁矩阵（`src/agents/critic_auditor.py`）**
   - 纯离线 `critique_review()`：校验模型建议中的越权绝对化断言（`overreach_claim`）、越界 `clause_index` 或缺失原文证据（`missing_or_invalid_evidence`）、规则与 LLM 风险等级分歧（`rule_llm_divergence`），以及高危规则未配兜底提醒的核验标记；
   - `build_arbitration_matrix()`：汇聚规则红线、必备条款缺失、我方立场对等、自定义红线与质检四方信号，归类产出「共同标红（`consensus_high_priority`）」「互补补漏（`complementary_gaps`）」「分歧待裁（`conflicts_for_human`）」明细与计数。

2. **轻量级个人自定义红线与谈判对照表 Word 导出（`src/services/custom_rules.py`、`src/services/docx_export.py`）**
   - `CustomRuleStore`：按身份 SHA-256 隔离存储在 `data/custom_rules/*.json`（不改数据库表），支持单身份最多 30 条规则、4 条商事预设幂等导入（账期超 60 天、非指定管辖、违约金无封顶、自动续约预警），采用忽略大小写子串扫描零 ReDoS 风险；
   - `build_annotated_docx(..., include_revision_appendix=True)`：保留原生 OOXML `word/comments.xml` 批注基础上，于 `<w:sectPr>` 前自动追加分页符、标题「谈判修改建议对照表」及规范 `<w:tbl>` 表格（汇聚命中红线、自定义红线、必备缺失项、质检分歧与人工复核意见）。

3. **编排扩容、API 暴露与真并行场景对齐（`src/agents/state.py`、`supervisor.py`、`completeness_auditor.py`、`src/services/review.py`、`workspace.py`、`src/api/workspace.py`）**
   - `POST /api/review`、工作台服务层及上传页全面支持 `orchestration` 切换（`sequential` / `parallel` / `multi_specialist`），非法值返回 `422 invalid_orchestration`；
   - 修正 `multi_specialist` 并行分支下 `completeness_auditor` 与 `scenario_router` 同时起跑时场景尚未落入 `state["scenario"]` 的问题（就地调用轻量确定性 `classify_scenario` 对齐 13 类场景 Checklist）；
   - 新增 `/api/custom-rules`（GET/POST）、`/api/custom-rules/presets`（POST）、`/api/custom-rules/{rule_id}`（DELETE）。

4. **8 角色协作看板、仲裁面板、自定义红线管理、批量单件引导与 CSS 精修（`src/ui/collaboration_viz.py`、`batch_review.py`、`workbench.css`、`workspace.py`）**
   - 协作页展示 8 角色 SVG 拓扑与 4×2 规整卡片（含 `custom_rules` 与 `critic_auditor`）及 `#workspace-collaboration-arbitration` 四方交叉仲裁矩阵表；
   - 上传页补充「多 Agent 编排模式」切换器与「我的自定义红线清单」折叠管理区；
   - 批量页对因非 PDF/需 OCR 被拒收的行附带「去单件审查」平滑跳转按钮；`workbench.css` 统一表容器横向防溢出与窄屏 `@media (max-width: 960px)`。

## 二、消融对比与真机 9 页浏览器巡检

1. **消融实验（`scripts/w76_ablation_and_browser_audit.py --mode ablation`，收据：`docs/reports/evidence/W76/ablation.json`）**
   - 编排对比（同一含 5 红线 + 缺失 + 失衡 + 自定义关键词 `.docx`）：`sequential`（6 事件，0 并行分支，耗时 0.981s，缺失 3 项）vs `multi_specialist`（9 事件，3 路并行分支 `clause_extractor` / `scenario_router` / `completeness_auditor`，耗时 1.042s，缺失 3 项）。
   - 覆盖对比：`baseline_rules_only`（1 维度 / 5 信号）扩展至 `multi_specialist_full`（**6 维度 / 14 信号**：5 条规则红线 + 3 项必备缺失 + 3 项立场直指我方高优 + 1 项单方违约失衡 + 2 项自定义红线命中 + 18 项信号质检反思核验；交叉仲裁共同标红 3、互补补漏 6、分歧待裁 0）。

2. **真实 Edge Headless 全站 9 页巡检（`1366×900`，收据：`docs/reports/evidence/W76/browser_audit.json`）**
   - 9 个页面（`/ui/01-dashboard/` ~ `/ui/09-obligation/`）全部返回 **HTTP 200**，**`total_page_errors = 0`**，**`any_horizontal_overflow = false`**；
   - 除 `01-dashboard` 有 1 条静态资源 `404` 提示外，其余 8 页 `console_errors = []`；
   - 通过浏览器同身份下载 `report.docx` 并另存样本至 `D:\Yuki\毕设工作区\测试数据包\01-规则与13类场景合同\示例产出_带批注与谈判对照表_销售合同.docx`（40,354 字节，`has_comments_xml = true`, `xml_parseable = true`, `comment_count = 6`）。

## 三、全仓验证与门禁结果

| 检查项 | 命令原文 | 实测结果 | 耗时/状态 |
|---|---|---|---|
| 定向测试集 | `.venv\Scripts\python.exe -B -m pytest -q tests/test_w76_*.py ... tests/test_w18_batch_review.py` | 114 passed, 32 subtests, 0 failed（加 ROOT.parent 沙箱修正后覆盖全过） | 60.30s / 退出码 0 |
| 全仓组合回归 | `.venv\Scripts\\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py` | **1617 passed, 305 subtests, 0 failed**（较 W75 `1598 / 305` 新增 +19） | 487.81s / 退出码 0 |
| 规则准入门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` | `strict_admission PASS`（`in_scope 6/6`, `controls FP=0 TN=24`） | 退出码 0 |
| 数字门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` | `matches=41, mismatches=0, withdrawn_count=2` | 退出码 0 |
| 打包干跑 | `.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` | `SCHOOL`: 289 文件 / 34.8 MB（达标）；`DEFENSE`: 289 文件 / 34.8 MB（达标）；`GITHUB`: 5655 文件 / 860.2 MB | 退出码 0 |

## 四、约束核对

- `external_requests = 0`、`provider_response_calls = 0`、`formal_db_connections = 0`、`commits_created = 0`。
- `.runtime/tests/w76*` 临时目录已确认清空（`REMAINING_W76: []`）。
- 已知边界：`01-dashboard` 存在 1 条未影响渲染与功能的静态 `404` 控制台提示；`GITHUB` 打包受存量 `docs/`（741.8 MB）与 `data/`（114.3 MB）影响仍超 500 MB 上限。

详情与全部 SHA-256 哈希见 [W76 验收收据](evidence/W76/verification.json)。
