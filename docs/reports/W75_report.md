# W75 第一梯队实用增强与多 Agent 协作显性化

2026-11-27，主负责人 Codex。在 W74 基线（`1592 passed / 305 subtests / 0 failed`）之上，保留既有 `src/rag/**`、`src/agents/compliance_checker.py`、`src/services/direction.py`、`src/services/llm.py`、5 MiB 上限与批处理契约不动，完成了两方面增强：**真实业务可落地性（必备条款漏项排查、甲方/乙方立场聚焦、带原生 Word 批注的 `.docx` 导出）**以及**多 Agent 协同机制的实质扩容与可视化**。

## 一、改了什么

1. **两个全新专职专家节点（Specialist Agents）**
   - `src/agents/completeness_auditor.py`：内置覆盖全部 13 类场景 + 通用兜底的 `SCENARIO_CHECKLISTS`，扫描缺少的商事必备条款（价款支付节点、交付验收期限、违约赔付上限、争议解决管辖、解除通知及场景专项如知识产权归属、押金维修、工期保修等），区分 `present`（附原文片段和偏移）与 `missing`（附风险提示与补全建议）。
   - `src/agents/stance_auditor.py`：提供 `neutral` / `party_a`（我方甲方） / `party_b`（我方乙方）立场切换、`extract_named_parties` 主体提取、直指我方风险排序聚焦与谈判改稿提示，以及违约责任单方失衡检测（`asymmetry_alerts`）。

2. **多 Agent 编排图扩展与服务层透传**
   - `src/agents/state.py`、`src/agents/supervisor.py`：
     - 保持 `sequential` 与 `parallel` 两种既有图的节点、边和 `events`/`timings` 完全不变；
     - 新增 `orchestration="multi_specialist"` 真并行 DAG：`supervisor` 并行分叉至 `clause_extractor`、`scenario_router`、`completeness_auditor` 三路节点，汇合至 `compliance_checker`，再由 `[compliance_checker, completeness_auditor]` 汇合至 `stance_auditor` 后经 `aggregate`、`report_generator`、`finalize` 结束；
     - 新增 `build_collaboration_summary` 与 `run_specialist_collaboration`，对 6 类专职角色按真实耗时与状态汇总「职责拆解 / 真并行与容错隔离 / 交叉印证」。
   - `src/services/review.py`、`src/services/workspace.py`、`src/api/workspace.py`：透传校验 `stance`（非法值返回 `422 invalid_stance`），在 `result` 写入 `stance`、`completeness_result`、`stance_result`、`collaboration_summary` 并在报告末尾追加摘要；新增只读指纹核验读取原文件方法 `original_input_bytes`。

3. **带原生 Word 批注（OOXML Comments）的 `.docx` 审查稿导出**
   - `src/services/docx_export.py`：实现 `build_annotated_docx()`。原件为 `.docx` 时直接解析并保留原排版，按条款文本定位段落注入规范 `<w:commentRangeStart>` / `<w:commentRangeEnd>` / `<w:commentReference>` 及 `word/comments.xml`（同步完善 `[Content_Types].xml` 与 `word/_rels/document.xml.rels`）；原件为 `.txt`/`.pdf` 时从正文构建标准 `.docx` 并注入同等批注。批注内容聚合总览信息、红线命中线索、立场谈判建议及人工复核意见。
   - `src/api/workspace.py`：新增 `GET /api/review/{review_id}/report.docx`（支持 `?archived=true` 与严格跨账号 `404` / 游客 `401` 权限边界）。

4. **多 Agent 协作拓扑看板与工作台 UI 接入**
   - `src/ui/collaboration_viz.py`：纯离线 SVG + HTML/CSS 呈现 6 角色多 Agent 协同工作流、实测毫秒耗时与交叉印证计数指标，以及报告页的「必备条款完备性 Checklist + 立场谈判提示」面板（全动态内容均 HTML 转义）。
   - `src/ui/workspace.py`：上传页增加「我方审查立场」下拉选择及扫描件 DPI/大小、旧 `.doc` 转存实用引导；多 Agent 协作页嵌入 `#workspace-collaboration-topology`；合规报告页注入 `#workspace-report-multi-agent`（独立回调以保持 `load_report` 原输出签名兼容）；报告导出区与已归档页面增加「下载带批注 Word 审查稿（.docx）」链接。

5. **新增测试与兼容修复记录**
   - `tests/test_w75_multi_agent_and_docx.py`：6 项测试覆盖 13 类场景完备性、甲乙方立场切换与失衡检测、`multi_specialist` 三路 `Barrier(3)` 真并发与单节点 fault 隔离、OOXML 批注 `.docx` 结构校验、`TestClient` 端到端下载与归档隔离、以及 SVG/Checklist XSS 转义。
   - 首轮回归发现两处兼容细节已零侵入修正：图外补全节点改为 `time.monotonic()`（避免干扰 `test_w31.py` 与 `test_w3_service.py` 的 `perf_counter` 桩），报告页多 Agent 面板拆为 `load_multi_agent` 独立绑定（保持 `test_w4_readiness_ui.py` 对 `load_report` 输出位置索引断言）。

## 二、验证与门禁结果

| 检查项 | 命令原文 | 实测结果 | 耗时/状态 |
|---|---|---|---|
| 受影响集与 W75 专项 | `.venv\Scripts\python.exe -B -m pytest -q tests/test_w31.py tests/test_w3_service.py tests/test_w4_readiness_ui.py tests/test_w75_multi_agent_and_docx.py` | 56 passed, 32 subtests, 0 failed | 52.27s / 退出码 0 |
| 全仓组合回归 | `.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py` | 1598 passed, 305 subtests, 0 failed（较 W74 `1592 / 305` 新增 +6） | 540.46s / 退出码 0 |
| 规则准入门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` | `strict_admission PASS`（`in_scope 6/6`, `controls FP=0 TN=24`） | 退出码 0 |
| 数字门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` | `matches=41, mismatches=0, withdrawn_count=2` | 退出码 0 |
| 打包干跑 | `.venv\\Scripts\\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` | `SCHOOL`: 283 文件 / 34.7 MB（达标 `<= 200 MB`）；`DEFENSE`: 283 文件 / 34.7 MB（达标 `<= 500 MB`）；`GITHUB`: 5635 文件 / 857.7 MB | 退出码 0 |

## 三、约束核对

- `external_requests = 0`、`provider_response_calls = 0`、`formal_db_connections = 0`、`commits_created = 0`。
- `.runtime/tests/w75*` 临时目录已清空（`REMAINING_W75: []`）。
- 未触碰 `src/rag/**`、`src/services/direction.py`、`src/services/llm.py`、`src/agents/compliance_checker.py`、`MAX_FILE_BYTES` 与 `.env`。

详细文件哈希与门禁数据见 [W75 验收收据](evidence/W75/verification.json)。
