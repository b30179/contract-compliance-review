# W79 全方位真机实操验收报告

> 日期：2026-11-27
> 主负责人：Codex
> 基线提交：`6c6e94a`（W78 里程碑，分支 `main`）
> 核心收据：[acceptance.json](evidence/W79/acceptance.json) · [verification.json](evidence/W79/verification.json) · [截图目录](evidence/W79/screenshots/)

---

## 1. 测试环境与真实运行栈

本次验收未走内存 SQLite 替身，全部在接近真实生产条件的独占隔离环境中跑通完整用户操作闭环：
- **数据库**：本机真实 **MySQL 9.5.0**（独立临时数据目录 + 随机非 3306 端口 `4630`，正式 `3306` 库零访问，通过系统自带 `db.create_database()` + `db.migrate()` + `migrate_auth_v2()` 建库迁移）；
- **法规检索底座**：从只读 `data/processed/laws.jsonl` 筛选 `120` 条现行有效商务法规建隔离 Chroma 索引；
- **Web 与 UI 服务**：真实 `uvicorn` 挂载完整 FastAPI + 原生 Gradio `create_workspace_app(..., with_ui=True)`；
- **线上大模型**：内存注入本机 DeepSeek（`deepseek-chat` / `deepseek-flash`），启用 W78 大模型驱动并发三专员 + 规则/RAG 护栏；
- **真实浏览器**：Playwright 驱动本机 **Microsoft Edge**（`1366×900` 视口）实际登录、访问全站 9 页并模拟鼠标点击交互。

---

## 2. 真机实测过程中暴露并修复的 1 项真实产品 Bug

1. **MySQL 9.5 `Error 1038 (Out of sort memory)` 真实缺陷（`src/persistence/repository.py`）**
   - **首次实测现象**：当隔离 MySQL 9.5 `reviews` 表写入 2 份含 DeepSeek 多 Agent 全量产出的大体积 `result_json` 后，服务端连续抛出 5 次 `OperationalError: (1038, 'Out of sort memory, consider increasing server sort buffer size')`。界面直观表现为：`01-dashboard.png`、`06-version-diff.png` 出现「**项目数据库暂不可用；匿名离线审查仍可使用。**」，最近合同列表空白、版本对比合同下拉框为空。
   - **精准根因**：`Repository.list()`（`src/persistence/repository.py:241-251`）在带 `ORDER BY Contract.updated_at_utc DESC` 的主查询中，同时通过 `add_columns(latest_scenario)` 拼接了读取大 JSON 列 `Review.result_json["rule_result"]["scenario"].as_string()` 的关联子查询，撑爆 MySQL 默认 256 KB 排序缓冲区。`Repository.list_notifications()`（L737-755）存在同类隐忧。
   - **修复方案与验证**：
     - 改造 `Repository.list()` 与 `Repository.list_notifications()`：严格**先按索引/元字段完成 `ORDER BY`，再按主键 `Review.id` / `ObligationAudit.id` 单独读取标量 JSON**，彻底禁止在同一 `ORDER BY` 语句中投影大 JSON 列；
     - 新增专项回归测试 [tests/test_w79_mysql_sort_buffer_fix.py](../../tests/test_w79_mysql_sort_buffer_fix.py)（含 >250 KB `result_json` 多合同排序、场景筛选与履约修订历史通知回读）；
     - 修复后重跑真机验收：`1038` 报错完全归零，`01-dashboard.png`、`06-version-diff.png`、`08-auth-library.png` 均正常渲染所有已入库合同与下拉选项。

---

## 3. 十大场景全方位真机验收结果（`10/10` 全部 `true`）

| 序号 | 验收场景 | 关键实测指标 | 结果 |
|---|---|---|---|
| 0 | 健康检查与 Favicon | `/api/health` 200（`backend: mysql`, `status: ready`）、`/favicon.ico` 200 | ✅ 通过 |
| 1 | 游客审查 → 注册 → 匿名认领 → 租户隔离 | `claimed_contracts: 1`、`claimed_reviews: 1`；另一账号 `peer` 访问合同/审查/docx 全部返回 `404` | ✅ 通过 |
| 2 | 真实线上 DeepSeek 多 Agent + MySQL 落库 | `01_综合五规则触发_销售合同.docx`（`semantic=5, rewrites=5`, `11556` tokens, `grounding_pass_rate=1.0`）与真实公开示范文本 `P020191129401345965439.docx`（`semantic=6, rewrites=5`, `13112` tokens, `grounding_pass_rate=1.0`）均成功并查实入库隔离 MySQL `reviews` 表（`2` 条） | ✅ 通过 |
| 3 | 自定义红线 + 人工复核 + 四格式导出 | 自定义红线落盘 `1` 条；人工复核保存 `200`；Markdown / HTML（带 CSP）/ 复核清单 HTML / `.docx` 全 `200`，`.docx`（`47,668 B`）含 `20` 条原生批注与 `谈判修改建议对照表` | ✅ 通过 |
| 4 | 二稿版本对比与导出 + 跨租户隔离 | v1/v2 对比 `200`、HTML（带 CSP）与 `.docx` 导出 `200`，`peer` 访问返回 `404` | ✅ 通过 |
| 5 | 履约到期抽取、窗口提醒与去重 | `due_probe=extracted (2026-12-12)`；保存 30 天内及已逾期 2 条；第 1 次提醒 `created_count=2`，第 2 次 `created_count=0`（零重复） | ✅ 通过 |
| 6 | 批量包 ZIP 与 4 类异常边界防御 | 混合包 `file_count=4`、`ok_count=2`、`failed_count=2`；`.xyz` `415`、空文件 `422`、损坏 PDF `422`、加密 PDF `422` 均有明确中文报错 | ✅ 通过 |
| 7 | 软归档与只读历史回看导出 | `DELETE ?confirmed=true` `200`；在用列表移除、归档列表存在、`?archived=true` 下 md/html/docx 均 `200`，`peer` `404` | ✅ 通过 |
| 8 | 真实 Edge 9 页交互 + 视觉截图核验 | 9/9 页面 HTTP `200`、`console_errors=0`、`page_errors=0`、`horizontal_overflow=false`（`1366×900`）；`04-collaboration` 拓扑点击联动生效、`05-report` 大模型多 Agent 面板可见、`01-dashboard`/`06-version-diff`/`08-auth-library` 真实合同列表正常；肉眼核验核心截图清晰无乱码错位 | ✅ 通过 |
| 9 | 本地预处理 CLI `prepare_contract_file.py` | 真实旧 `.doc`（`P020191129399501063388.doc`）调用本机 `word_com` 成功转 `.docx` 并上传返回 `200`；`5.76 MB` 合成超大扫描 PDF 压至 `3.20 MB`（未开 OCR 场景上传严格返回 `422` 不伪成功） | ✅ 通过 |

---

## 4. 全量回归与硬门禁（最终代码定版后实测）

- **全量组合回归**：`.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py` -> **`1650 passed, 305 subtests passed in 606.49s (0:10:06)`，`0 failed`**（`161` 个 `tests/test_*.py` + `W34/verification.py`）。
- **规则准入门禁**：`.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` -> **`strict_admission PASS`**（`in_scope hits=6 misses=0 samples=6`，`controls FP=0 TN=24 new_controls=18`）。
- **数字守门检查**：`.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` -> **`matches=41, mismatches=0, withdrawn_count=2`**。
- **交付打包干跑**：`.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` -> **退出码 `0`**，其中 `SCHOOL`（`298 文件 / 35.1 MB`）与 `DEFENSE`（`298 文件 / 35.1 MB`）达标；`GITHUB`（`5708 文件 / 870.1 MB`）提示超出 `500 MB` 上限（与基线一致）。
- **清理确认**：`temp_dir_cleaned: true`，隔离 MySQL 与临时沙箱均已完全退出删除；`.env` 未被修改，正式 `3306` 库零写入，未执行 `git push`。

---

## 5. 客观结论与已知运行边界

**结论：系统已具备真实且正确可用的端到端交付能力。** 本次不仅验证了离线确定性主干、MySQL 持久化、DeepSeek 在线多 Agent 协同、规则/RAG 护栏防幻觉、原生批注 Word 导出、版本对比与履约提醒等全部功能，还在真库大数据量排序压力下抓出并修复了一个极易在上线后复现的 MySQL 9.5 排序内存溢出隐患。

**已知边界（如实说明，答辩时保持透明口径）**：
1. **邮箱 SMTP 外发与真实跨夜常驻**：本次因无已授权发件箱凭据，邮件模块按设计优雅降级为站内提醒；每日定时检查以接口与推进时钟验证为主。
2. **超大/纯扫描 PDF 上传依赖开关**：未开启 `CONTRACT_REVIEW_OCR_ENABLED=1` 时，纯图像型扫描件（含压缩后图像 PDF）会如实返回 `422` 提示无文字层；开启本机 OCR 后（见 W77 实测）可完整解析并导出原页定位 + 批注 Word。
3. **本机 DeepSeek 线上响应模型标识**：DeepSeek 接口兼容字段返还实际标识为 `deepseek-flash` / `deepseek-chat`，多 Agent 全流程约 `16–19s`，明显长于离线规则（`~1s`），适合上传后选择「自动」模式执行深审。
