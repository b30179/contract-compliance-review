# W94–W97 收口报告 · 履约证据、商业/法规/Word 一致性、独立审校修补与独占终验

> 日期：2026-12-01 ｜ 基准提交：`c78d40c`（本地 main 分支，未 commit / 未 push）
> 分工与接续：W94–W97 主线核心功能与 W96/W97 初始探针由 Codex 实施，Codex 额度耗尽后由 Antigravity 接续完成 W91–W93 独立审查发现的 6 项缺陷修补、新增 `tests/test_w94_w97_audit_fixes.py`、W96 Path B 与压力/断库探针，以及最终全量回归与双硬门禁验收。

---

## 1. 做了什么（模块改动与新增清单）

### 1.1 W94（履约证据定位、日历序列号与通知历史）
- 新增 [src/services/source_evidence.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/source_evidence.py)：提供 `evidence_at()` / `evidence_url()`，将履约事项锚定到 `review_id`、`clause_index` 与起止字符偏移（`evidence_start` / `evidence_end`）并直接回跳原文对照页。
- 修改 [src/services/obligation_calendar.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/obligation_calendar.py)：`.ics` 导出补齐 `SEQUENCE`（基于 `revision` 递增）并在非 `open`（`completed` / `cancelled`）状态下移除 `VALARM`，关闭项支持 `STATUS:CANCELLED` 增量同步；同步更新 [src/persistence/repository.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/persistence/repository.py) 与 [src/ui/workspace.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/ui/workspace.py) 的履约来源回跳、批量校验与归档通知历史只读保留。

### 1.2 W95（商业口径与溯源、法规来源与时效排序、Word 与预览一致落位）
- 修改 [src/services/contract_matrix.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/contract_matrix.py)：解析货币、含税/不含税口径、计价周期与多金额候选，关联 `source_evidence` 直达链接，发现口径不一致或 `mixed_ocr`/OCR 标识时自动标注 `needs_review`（「口径待核对」），避免失真对比。
- 修改 [src/services/statute_lookup.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/statute_lookup.py)：保留 `source_dataset`、`source_url`、`version_date`、`effective_date`、`snapshot_status`、`snapshot_date`、`law_id`；`search_local_statutes` 按全量命中数 `total_hits` 输出并按 **现行有效 > 状态未标注 > 已修改/历史版本 > 已废止/失效** 优先级排序后截取上限；非现行有效条文的一键复制文本附加 `[快照状态：{status}，请核对现行法]` 警示前缀。
- 修改 [src/services/docx_export.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/docx_export.py) 与 [src/services/clause_library.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/clause_library.py)：新增 `preview_docx_rewrites()` 与 `_rewrite_plan()` 统一在线红绿预览与 `.docx` 写入计划；对重复段落、表格/复杂结构段落、同段落多改写、无法确认完整段落或未匹配的空白填补，均保留原文不动并显式写入清单供人工确认。

### 1.3 W91–W93 独立代码审查 6 项修复补丁（接续补齐）
1. **W91 默认模式统一**：将 [src/api/routes.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/api/routes.py#L17-L23) `/api/review` 默认参数及 [src/api/routes.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/api/routes.py#L20) / [src/api/workspace.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/api/workspace.py#L189) `/api/health` 返回的 `mode` 统一由 `auto` 改为 `rule_based`。
2. **W91 有条件签署前置条件状态追踪**：[src/services/signoff.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/signoff.py#L71-L265) 新增 `condition_items`（`pending` / `fulfilled`）并向后兼容旧字符串列表，面板与 `.docx` 展示 `[待办]`/`[已完成]` 标签；[src/services/amendment_builder.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/amendment_builder.py#L111-L125) 仅将待办条件带入衍生协议。
3. **W92 归档合同标签归属与空 token 校验**：[src/services/workspace.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/workspace.py#L2001-L2020) `owned_contracts` 与 `apply_config_restore` 纳入已归档自有合同；[src/api/workspace.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/api/workspace.py#L1347-L1357) 直接解析表单以区分「未传 `preview_token`（兼容旧测试）」与「显式空 `preview_token=""`（返回 409）」。
4. **W93 版本对比导出一致**：[src/version_diff/revision_report.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/version_diff/revision_report.py#L426-L610) 为 `render_diff_html` 与 `build_diff_docx` 补齐 `risk_needs_review`（「待核对」替代误印 `"无"`）、`alignment_needs_review`（「 · 对齐待核对」）与 `warnings`。
5. **W93 上传页退出修订模式 & 已归档对比回看**：[src/ui/workspace.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/ui/workspace.py#L1081-L1083) 允许同时清空合同与基准审查两个下拉框退回新合同提交；[src/services/workspace.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/src/services/workspace.py#L638-L642) `saved_comparison` 对已归档历史审查传入 `include_archived=True`。
6. **新增回归文件**：[tests/test_w94_w95_source_and_documents.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/tests/test_w94_w95_source_and_documents.py)、[tests/test_w94_w97_audit_fixes.py](file:///d:/ZM/基于多Agent协作的合同合规审查系统/tests/test_w94_w97_audit_fixes.py)。

---

## 2. 验证命令、实测输出与收据对照

| 检查项 | 执行命令原文 | 实测结果（Before → After） | 收据路径 |
|---|---|---|---|
| **全量组合回归** | `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py` | Before（Codex 断点基线）：`1725 passed / 305 subtests / 0 failed` (`819.14s`)<br>After（全部补丁完成后最终）：**`1730 passed / 305 subtests / 0 failed` (`932.99s`)** | [pytest.txt](file:///d:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W97/pytest.txt) / [pytest_final.txt](file:///d:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W97/pytest_final.txt) |
| **定向专项回归** | `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_w94_w97_audit_fixes.py tests/test_w90_... tests/test_w91_... tests/test_w92_... tests/test_w93_... tests/test_w94_w95_... tests/test_w3_service.py tests/test_w4_readiness_ui.py` | **`63 passed / 32 subtests / 0 failed`** (`97.64s`) | — |
| **规则准入门禁** | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W97/rule_gate_final.json` | 退出码 `0`；`strict_admission PASS`，`in_scope hits=6/misses=0/samples=6`，`controls FP=0/TN=24/new_controls=18` | [rule_gate_final.json](file:///d:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W97/rule_gate_final.json) |
| **数字一致性门禁** | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 `0`；`matches=41 / mismatches=0 / withdrawn_count=2` | [numbers_final.json](file:///d:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W97/numbers_final.json) |
| **W96 独占环境双路径** | `browser_probe.py` / `recovery_probe` / `native_ocr` / `path_b_and_stress_probe.py` | 独占 MySQL `9.5.0`、Edge `159.0.4402.13`、本机 OCR（4 份 14 页全通）与 Path B/异常/暗色 `1024×768` 零溢出/断库重启恢复全通；`formal_db_connections=0`、`external_requests=0`、进程与临时目录全清 | [W96/verification.json](file:///d:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W96/verification.json) |
| **W97 研究指标评测** | `.venv\Scripts\python.exe -B docs/reports/evidence/W97/frozen_evaluation.py`（及 W85 复现） | W85 15 组复现：默认 `5/15` → 重排整批 `12/15`（返回条件 `12/12`，`filtered_empty=3`）；独立冻结队列 W28（55 对）& W30（108 对）：`calibrated` 分别产生 `26/43` 与 `49/108` 空返回，按 D-11 暂保留默认 `calibrate=False`；`human_accuracy=null`、`scenario independent_accuracy=null` | [W97/verification.json](file:///d:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W97/verification.json) |

---

## 3. 边界、保留未做项及说明

- **外部访问与正式库零触碰**：全过程 `external_requests = 0`、`provider_response_calls = 0`、`formal_db_connections = 0`；未连接 3306 正式库，未调用外部模型。
- **未提交与未动文件**：遵守 `AGENTS.md` B3，所有改动留在本地工作区未 `git commit` / `git push`；未修改规则判定逻辑、未修改 `docs/reports/evidence/W37/direction_human_eval.json`。注：全量回归运行中由 `w45`/`w47` 测试按当日本地日期自动写出了未追踪文件 `docs/labels/direction_merged_with_human_20261201.csv`，因遵守 B1 未作删除，待后续统一归档处理。
- **已知保留边界**（如实登记，待后续人工研究/交付阶段推进）：
  1. `T-03` 方向判断与 `T-04` 13 类场景的真人专家独立评测基准仍维持 `null`；
  2. 真实复杂扫描合同的印章遮挡/手写日期逐格表格人工对照仍需后续专项扫描件样张；
  3. 真实跨日定时通知与真实 SMTP 邮件投递需在授权收件箱环境下单独验收；
  4. `scripts/package_release.py` 交付包（尤其 `github` 方案含存量 `data/` 与 `docs/` 体积）与跨机全新环境启动留待交付前最终复核。
