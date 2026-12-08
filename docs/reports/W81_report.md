# W81 收工报告：定制批注/一键修订二稿 Word 导出、版本对比大模型谈判解读与采集器暂停

<!-- w14-retained-ref: docs/reports/collector_2026-11-28_20261128_000706_171829.md -->

> 日期：2026-11-28 ｜ 负责人：Codex ｜ 基准提交：`704ccf0`（分支 `main`）
> 收据索引：[verification.json](evidence/W81/verification.json) · [live_acceptance.json](evidence/W81/live_acceptance.json)

---

## 1. 改了什么

### 1.1 默认暂停每日语料采集器（`DECISIONS.md` D-9 / `TASKS.md` T-05, T-12）
- [scripts/w12_contract_collector.py](../../scripts/w12_contract_collector.py)：新增默认开关 `COLLECTOR_PAUSED = True` 与 `--force` 参数。当未传 `--dry-run`、`--force` 且环境变量 `CONTRACT_COLLECTOR_ENABLE != "1"` 时直接输出 `{"stage": "paused", "status": "PAUSED", ...}` 并以 `0` 正常退出；保留 `--dry-run`、`--force` 手动恢复与既有历史采集收据，零外部网络写入。
- 经核查本机 Windows 任务计划程序（`schtasks`），未发现直接调度 `w12_contract_collector.py` 的本地任务；如外部 DSH 定时卡片（`7fbab2ce` / `189a62da`）仍触发脚本，将被默认暂停逻辑安全拦截。
- 同步更新 [DECISIONS.md](../../DECISIONS.md)（新增 `D-9 · 2026-11-28 · 暂停每日语料采集器`）及 [TASKS.md](../../TASKS.md) 中 `T-05`、`T-12` 状态为 `Paused`。

### 1.2 用户可勾选大模型改写采纳与双版本 Word 导出
- [src/services/docx_export.py](../../src/services/docx_export.py)：
  - 新增 `_filter_rewrites()`，支持按 `selected_rewrite_indices`（包括显式空集）过滤大模型改写建议并在 Word 批注摘要与《谈判修改建议对照表》中标注已选数量。
  - 新增 `build_revised_docx()` 及段落定位替换辅助 `_find_rewrite_paragraph()`、`_replace_paragraph_text()`、`_build_supplement_paragraphs()`：基于原上传 `.docx` 仅针对用户勾选改写直接替换对应段落文本，缺失型/无原文锚点条目追加 `【补充条款】` 段落，并在文末附加《已应用修订对照表》。
- [src/api/workspace.py](../../src/api/workspace.py)：扩展 `GET /api/review/{review_id}/report.docx`，新增 `selected_rewrites`（逗号分隔索引或 `none`）与 `variant`（仅允许 `annotated` 或 `revised`，非法值返回 `422 invalid_docx_variant`；非本人记录返回 `404`）。
- [src/ui/workspace.py](../../src/ui/workspace.py) & [src/ui/workbench.css](../../src/ui/workbench.css)：报告页右侧导出栏新增 `#report-rewrite-selector` 复选框组（独立挂载于 `load_multi_agent`，确保 `load_report()` 原有输出索引与 `test_w4_readiness_ui.py` 完全兼容），勾选确认后同步生成 **下载定制批注 Word（.docx）** 与 **下载一键修订二稿 Word（.docx）** 双入口。

### 1.3 版本对比页：按需大模型商业让步与新陷阱解读
- [src/agents/revision_llm.py](../../src/agents/revision_llm.py)：
  - 实现 `REVISION_BUSINESS_SYSTEM_PROMPT`、`analyze_revision_business_impact()` 与 `render_revision_llm_html()`。
  - 结合结构化 `comparison` 差异与 `build_revision_impact()` 成果，按用户所选谈判立场（`neutral` / `party_a` / `party_b`）生成《总评》《① 我方争取到的实质改进》《② 商业条件变动与让步评估》《③ 二稿新引入的隐患风险》《④ 下一轮谈判回应话术》。
  - 内置 `verify_revision_llm_output()` 双侧原文护栏与夸大表述软化（校验 `before_excerpt` 锚定左侧旧稿、`after_excerpt` 锚定右侧新稿，未锚定项一律拦截计入 `rejected_count`）。
- [src/services/workspace.py](../../src/services/workspace.py) & [src/api/workspace.py](../../src/api/workspace.py)：新增 `WorkspaceFacade.analyze_comparison_llm()` 与 `POST /api/compare/llm-analysis`（强制校验当前身份归属并沿用后端真实版本对比护栏）。
- [src/ui/workspace.py](../../src/ui/workspace.py) & [src/ui/workbench.css](../../src/ui/workbench.css)：在 `06-version-diff` 页面新增 `#diff-llm-stance`（我方谈判立场下拉框）、`#diff-llm-analyze`（启动大模型二稿谈判损益解读按钮）及 `#diff-llm-result` 结果面板，并在切换对比记录或重新对比时自动重置解读区避免旧状态串扰。

### 1.4 回归测试与真机验收脚本
- [tests/test_w81_docx_revised_and_diff_llm.py](../../tests/test_w81_docx_revised_and_diff_llm.py)：覆盖采集器默认暂停/`--dry-run`/`--force`、选择性批注与修订二稿 `.docx` 生成、版本对比大模型双侧护栏与 XSS 转义、HTTP API 租户隔离（404）与参数校验（422）、UI 控件挂载与索引兼容共 5 项测试。
- [scripts/w81_live_acceptance.py](../../scripts/w81_live_acceptance.py)：启动隔离 MySQL 9.5 + 真实 DeepSeek 云模型 + 本地 Edge 浏览器无头验收。

---

## 2. 真机核验与全量回归实测

### 2.1 隔离 MySQL 9.5 + 真实 DeepSeek + Edge UI 全链路验收
命令：
```powershell
.venv\Scripts\python.exe -B -X utf8 scripts/w81_live_acceptance.py --out docs/reports/evidence/W81/live_acceptance.json --screenshot-dir docs/reports/evidence/W81/screenshots
```
- 总耗时：`75.555s`，`all_passed: true`，`official_3306_touched: false`，`formal_index_touched: false`，`dotenv_modified: false`，`temp_dir_cleaned: true`。
- **定制批注与一键修订二稿 Word**：基于真实 DeepSeek 审查结果（5 条改写建议），全量批注 19 条、勾选 `0,1` 定制批注缩减至 16 条；`variant=revised&selected_rewrites=0,1` 生成 `37956` 字节有效修订二稿 Word，且包含替换正文与《已应用修订对照表》；非法 `variant` 返回 `422`，跨租户访问返回 `404`。
- **版本对比大模型接口**：真实调用 `deepseek-flash`（`2251` tokens），HTTP `200`，双侧原文护栏核验 `9/9`（`grounding_pass_rate: 1.0`，`rejected_count: 0`）；跨租户访问返回 `404`。
- **Edge UI 实操与截图审阅**：
  - [05-report-w81.png](evidence/W81/screenshots/05-report-w81.png)：报告页右侧 5 条改写复选框清晰可读，同时呈现定制批注 Word 与一键修订二稿 Word 下载入口；控制台错误 `0`，页面异常 `0`，无水平溢出。
  - [06-version-diff-w81.png](evidence/W81/screenshots/06-version-diff-w81.png)：版本对比页成功触发大模型二稿谈判损益解读，四板块卡片结构与双侧护栏徽章完整展示；控制台错误 `0`，页面异常 `0`，无水平溢出。

### 2.2 全量组合回归
命令：
```powershell
.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py
```
- **before（W80 基线）**：`1655 passed / 305 subtests / 0 failed`
- **after（W81 实测）**：`1660 passed / 305 subtests / 0 failed`（耗时 `442.59s / 0:07:22`，`exit_code: 0`）

---

## 3. 三条硬门禁与打包预检结果

| 检查项 | 执行命令 | 实测结果 | 退出码 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` | `strict_admission PASS`（`in_scope 6/6`, `controls FP=0 TN=24 new_controls=18`） | `0` |
| 文档数字门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` | `matches=41 / mismatches=0 / withdrawn_count=2` | `0` |
| 交付打包预检 | `.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` | `school` `301` 文件 / `35.1 MB`（达标）；`defense` `301` 文件 / `35.1 MB`（达标）；`github` `5730` 文件 / `875.5 MB`（超 `500 MB` 上限，系历史 `docs/` 与 `data/` 存量） | `0` |

---

## 4. 边界、未改受保护路径与已知留白
1. **受保护路径零改动**：`src/rag/**`、`src/services/direction.py`、`src/services/llm.py`、`src/agents/compliance_checker.py`、`src/persistence/models.py`、`.env`、`env.example`、`data/processed/**`、`data/indexes/**` 均保持原样。
2. **工作区既有未跟踪采集产出**：开工前工作区已存在历史定时采集残留（`docs/reports/collector_2026-11-28_20261128_000706_171829.md` 与 `docs/reports/evidence/W12/collector/2026-11-28/`），属既有数据保留项，不纳入 W81 提交范围。
3. **版本对比大模型解读交互局限**：大模型二稿解读依赖真实线上模型开关与有效 Key；当网络离线或模型关闭时页面将明确提示未开启/降级状态，不伪造业务解读结果。
