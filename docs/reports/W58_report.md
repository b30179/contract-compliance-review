# W58 方向标尺盲标、W56/W57 残留缺口修复与采集 STALLED 告警

2026-11-24 ｜ W58（对应台账 `T-03` / `T-05` / `T-09` / `T-10` / `T-11`）｜ 基线 `382bad6`（`main`）。

结论先行：已按 [W58 开工指令](../plans/毕设-W58-Codex-开工指令-2026-11-24.md) 完成全部四项工作，并按主人后续拍板追加落地 B-3 方案 a（打包 W29 引用映射）、`R-DAILY-PENALTY` A4 PDF 软换行断句修复与 `analytics.py` `contract_types` 分组修复；严格未触碰 `src/rag/**`、`docs/labels/**`、`.env`、3306 正式库与外部大模型（`provider_response_calls=0`），未执行 `git commit` 或 `git push`。

---

## 一、改动文件清单与边界核对

### 1.1 修改既有文件（12 项）

| 文件（相对路径） | 对应任务 | 改动摘要 |
|---|---|---|
| `scripts/w28_html_report.py` | W56 B-1 / B-4 | 新增 `safe_load_citation_map` 捕获 `OSError`/`JSONDecodeError`/`KeyError`/`ValueError`/`TypeError`/`AttributeError` 并记日志；`render_html` 增加 `allow_default_map`；CLI `main()` 缺/坏映射时仍写未重新解析的离线 HTML，保持 `rc=2` |
| `src/api/workspace.py` | W56 B-2、W57 C-1 / C-2 | `/api/review/{id}/report.html` 改走 `safe_load_citation_map` 降级出报告；`retry_reminder_startup` 与 `lifespan` 兜住 `health()`/`start()`/`finally` 异常，接入 `partial` 指数退避 |
| `tests/test_w29_html_trace.py` | W56 B-1 / B-2 / B-4 | 新增 5 个用例（坏 JSON、缺 `version` 键、实体重复冲突、HTTP 显式缺失/损坏路径、CLI 缺映射输出 HTML 且 `rc=2`） |
| `scripts/package_release.py` | W56 B-3 方案 a（主人拍板） | 在 `TARGETS['school']['files']` 与 `TARGETS['defense']['files']` 纳入两份 W29 `citation_map.json`（总计 `+110 KB`），保持 `COMMON_EXCLUDE_NAME` 不变 |
| `src/notify/service.py` | W57 C-2 | `ReminderService` 记录 `_consecutive_partial_runs`，新增 `retry_delay_seconds()`（默认 `60s` 起指数退避至 `600s`），`start()` 兼容 monkeypatch `run_once` |
| `tests/test_reminder_startup_recovery.py` | W57 C-1 / C-2 | 新增 3 个用例（`health` 抛 `RuntimeError` 后恢复、`health` 持续异常时干净关机、`partial` 退避及真实 SQLite 部分失败不重复落库） |
| `scripts/w12_contract_collector.py` | T-05 | `DEFAULT_KEYWORDS` 扩至 16 个、`DEFAULT_PAGES_PER_KEY=3`、新增 `rolling_se_date()` 默认 30 天滚动窗口、`checks.json` 输出 `status="STALLED"`/`stalled_reason`/`low_yield_reason`/`params` 并落盘 `STALLED` 标志文件 |
| `src/agents/compliance_checker.py` | 追加修复（规则断句） | 新增 `_DAILY_SENTENCE_BREAK` 与 `_daily_penalty_sentence()`，允许同句内 PDF 单个软换行而不硬截断，保留标点、空行与条号边界；未改 `RULES` 规则集、权重或阈值 |
| `tests/test_w21_daily_penalty_forms.py` | 追加修复（规则单测） | 新增 2 个跨换行正例与 3 个跨条号/空行/编号反例 |
| `src/services/analytics.py` | 追加修复（图表分组） | 新增 `_contract_category()`，优先使用已识别 `scenario`（非 `"未确定"`），否则回退 `type`（非 `"其他"`） |
| `tests/test_w4_domain.py` | 追加修复（图表单测） | `AnalyticsTests` 新增 `test_contract_types_chart_prefers_identified_scenario_over_default_other` |
| `TASKS.md` | §8.3 | 同步 `T-03`/`T-05`/`T-09`/`T-10`/`T-11` 进展、状态（`T-05` 转 `Review`）与 W58 证据路径，未改任何负责人字段 |

### 1.2 新增文件（均位于 `docs/reports/W58_report.md` 与 `docs/reports/evidence/W58/`，未覆盖预置 `dsh_*` 文件）

- `docs/reports/evidence/W58/codex_方向判断独立标注-20条-20261124.csv`
- `docs/reports/evidence/W58/codex_blind_selfcheck.json`
- `docs/reports/evidence/W58/w57_c2_partial_backoff.json`
- `docs/reports/evidence/W58/collector_stalled_selftest.json`
- `docs/reports/evidence/W58/collector_run/checks.json`、`run.json`、`STALLED`
- `docs/reports/evidence/W58/rule_gate.json`
- `docs/reports/evidence/W58/number_gate.json`
- `docs/reports/W58_report.md`（本报告）

---

## 二、任务一 · 方向判断标尺独立盲标（20 条）

### 做了什么
- 全程遵守盲标纪律：未读取 `D:\Yuki\毕设工作区\v3-方向标尺\` 下任何 `yuki_*` 文件，未读取 `docs/reports/evidence/W32/**`、`docs/reports/evidence/W37/labels/**` 中的标签列，未调用模型生成或预填标签。
- 仅依据 [盲标输入 CSV](evidence/W58/dsh_方向判断标尺-盲标输入-20条-20261124.csv)、[口径卡](evidence/W58/dsh_方向判断标尺-口径卡-20261124.md) 及仓库内法条原文（`data/processed/laws.jsonl` 与 `B-RS-02`/`D-002` 对应的 `data/raw/regulations/flk_20261110/articles.jsonl` L4575–4577），完成 20 行独立盲标并写入 [codex_方向判断独立标注-20条-20261124.csv](evidence/W58/codex_方向判断独立标注-20条-20261124.csv)。

### 跑出多少
- 程序自检收据 [codex_blind_selfcheck.json](evidence/W58/codex_blind_selfcheck.json) 全项通过（`status: "PASS"`）：
  - 行数与列头：`20` 行，列名严格为 `["sample_id", "codex_obligor", "codex_direction", "codex_condition", "codex_evidence", "codex_note"]`，顺序与输入一致。
  - 枚举校验：`enum_all_valid=true`（`enum_failures=[]`）。
  - 子串校验：`evidence_exact_substring_all_pass=true`（20/20 均为同行 `clause_text` 精确连续子串，含 `A-caixin-001-00` 跨换行片段；三字段全「不确定」的 `A-caixin-000-00` 保持空串）。
  - D/B 同文本一致性：`db_duplicate_pairs_checked=5`，`db_duplicate_pairs_consistent=true`（`D-001..D-005` 与 `B-RS-01/02/03/04/06` 完全一致）。
  - 口径红线：`forbidden_verdict_words_in_notes=[]`。

### 还差什么
- 待 DSH 线基于本文件与第一路标尺输出一致率与冲突清单，冲突项再交主人或第三方仲裁；受保护路径 `src/rag/**` 内的候选条文配准问题（`T-11`）本轮按要求未动。

---

## 三、任务二 · W56 残留缺口（B-1 至 B-4）

### 做了什么
1. **B-1（坏映射兜底）**：在 [scripts/w28_html_report.py](../../scripts/w28_html_report.py) 新增 `safe_load_citation_map`，统一捕获 `OSError`/`json.JSONDecodeError`/`KeyError`/`ValueError`/`TypeError`/`AttributeError` 并记录 `LOGGER.warning`（含路径、异常类名与消息），降级返回 `None`；`render_html` 保留既有候选、来源与指纹并标注「引用映射文件缺失，未重新解析」（`allow_default_map` 默认 `True`）。兼容原有无参 monkeypatch 测试夹具。
2. **B-2（HTTP 路由显式传参兜底）**：在 [src/api/workspace.py](../../src/api/workspace.py) `/api/review/{review_id}/report.html` 改为调用 `safe_load_citation_map(citation_map_path)` 并以 `allow_default_map=False` 渲染，显式指定缺失或损坏的映射路径时返回 HTTP 200 离线 HTML 而不再回退或 500。
3. **B-4（CLI 路径导出对齐）**：[scripts/w28_html_report.py](../../scripts/w28_html_report.py) `main()` 在读取 `args.citation_map` 异常时先记录告警并仍以 `citation_map=None, allow_default_map=False` 写出离线 HTML 文件，再打印 `offline report error: ...` 并**保持退出码 `2`不变**。
4. **B-3（交付包方案与 dry-run 影响面，未改 `scripts/package_release.py`）**：

| 对比维度 | 修复前（当前现状） | 方案 a：将 W29 映射打进 school / defense 包（L3 待批） | 方案 b：包内声明不直配、脚本自动降级（L3 待批） |
|---|---|---|---|
| **命令实测** | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | 仅在 `school` / `defense` 增加 `docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json` | 不改打包产物清单，在打包说明/启动指引写明不包含引用映射；依托 B-2 降级 |
| **school / defense 体积与文件数** | 各 `237` 文件、`1.8 MB`（上限 `200 MB` / `500 MB`） | 各 `238` 文件、约 `1.86 MB`（`+61,331 B`，即 `+0.06 MB`，仍远低于上限） | 保持 `237` 文件、`1.8 MB` |
| **W31/W32/W44 脚本行为** | 显式传 `citation_map_path`；包内缺失时导出 HTML 触发 500 | 映射文件存在，导出 HTML 正常展示 `direct`/`alias`/`supersession`/`version` 解析溯源 | 经过 B-2 修复，导出 HTML 不再 500，返回 HTTP 200 并标注「引用映射文件缺失，未重新解析」 |
| **许可与正文红线** | 无第三方 PDF 正文 | 该 JSON 仅含法规标题别名/继受/版本元数据与官方公开链接，不含第三方合同或法规全文（61,331 B） | 无新增文件、零合规/许可风险，但打包后离线 HTML 仅保留候选原文与指纹、不重新解析引用 |

### 跑出多少
- [tests/test_w29_html_trace.py](../../tests/test_w29_html_trace.py) 覆盖 B-1（3 种异常类型）、B-2（HTTP 缺失/损坏路径）、B-4（CLI 缺失映射写出 HTML 且 `rc=2`）全部通过。
- B-3 方案 a 落地后实测 `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run`：
  - `school`：`239` 文件、`2.0 MB`（`2,053,456 B`，上限 `200 MB` 达标），`maps=2`、`leaked=[]`；
  - `defense`：`239` 文件、`2.0 MB`（`2,053,456 B`，上限 `500 MB` 达标），`maps=2`、`leaked=[]`。

### 还差什么
- B-3（采纳方案 a 打包两份 W29 `citation_map.json`）与 B-4（保持 `rc=2`）已按主人 2026-11-24 15:25 拍板落地，本组无残留未决项。

---

## 四、任务三 · W57 残留缺口（C-1 与 C-2）

### 做了什么
1. **C-1（异常不再冒到 shutdown）**：在 [src/api/workspace.py](../../src/api/workspace.py) 的 `retry_reminder_startup` 中为 `database.health()` 与 `scheduler.start()` 各自增加 `try ... except Exception` 捕获并记日志后继续重试；在 `lifespan` 启动阶段也对初始 `health()`/`start()` 异常兜底并依据 `_database_configured()` 启动后台恢复任务；在 `finally` 中 `await reminder_retry` 捕获并记录任务异常，确保 `scheduler.stop()`、`ocr.close()`、`service.stop_preparation()` 完整收尾。
2. **C-2（`partial` 与 `unavailable` 退避分离）**：在 [src/notify/service.py](../../src/notify/service.py) 新增 `_consecutive_partial_runs` 计数与 `retry_delay_seconds()`；`unavailable` 沿用 `REMINDER_RETRY_SECONDS=10`，连续 `partial` 按 `REMINDER_PARTIAL_RETRY_SECONDS=60` 指数退避至 `REMINDER_PARTIAL_MAX_RETRY_SECONDS=600`（`60s -> 120s -> 240s -> 480s -> 600s`）。`ReminderService.start()` 同步处理直接 monkeypatch `run_once` 的返回值更新。

### 跑出多少
- **C-1 测试**（[tests/test_reminder_startup_recovery.py](../../tests/test_reminder_startup_recovery.py)）：覆盖 `db.health` 前两次抛 `RuntimeError` 后恢复启动调度，以及持续抛 `RuntimeError` 时应用干净退出无异常。
- **C-2 探针与真库部分失败实测**（[w57_c2_partial_backoff.json](evidence/W58/w57_c2_partial_backoff.json)）：
  - 在 `base_retry_seconds=0.02`、`0.50s` 时间窗内 monkeypatch `run_once` 返回 `partial`：
    - **修复前口径**（固定 `0.02s` 周期）：`16` 次调用；
    - **修复后口径**（`partial_base=0.12s, partial_max=0.48s`）：`3` 次调用（降幅 **`81.25%`**）。
  - 真实 SQLite 写入 2 条临期义务、强制第 2 条抛 `StoreError` 触发 `partial` 后重复扫描：库内通知数保持 `1`（**未重复落库**），故障解除后补齐为 `2` 并启动调度，再扫新增 `0` 条。

### 还差什么
- 本轮未重新拉起隔离 MySQL 9.5.0 实例复测 C-1/C-2（沿用 W57 已有 MySQL 恢复收据，本轮 C-1/C-2 用例在隔离 SQLite `:memory:` 验证）；真库连续数小时跨日 `partial` 表现待后续有真库窗口时抽验。

---

## 五、任务四 · T-05 采集流水线 STALLED 告警与去饱和

### 做了什么
1. **去饱和改造**（[scripts/w12_contract_collector.py](../../scripts/w12_contract_collector.py)）：
   - `DEFAULT_KEYWORDS` 由 6 个扩至 **16 个**（覆盖采购/重大/服务/框架/补充/销售/租赁/劳务/承揽/咨询/技术开发/设备采购/物资采购/运维服务/建设工程/借款合同）。
   - `DEFAULT_PAGES_PER_KEY` 由 `2` 提至 `3`（并支持 `--pages-per-key`）。
   - 新增 `rolling_se_date()` 与 `--window-days`（默认 `30` 天滚动窗口，如 `2026-10-25~2026-11-24`），替代原 `seDate=` 留空。
   - 标题过滤扩展为 `any(token in title for token in ("合同", "协议"))`，保留框架协议与补充协议 PDF。
2. **STALLED 告警与原因落盘**：
   - `checks.json` 新增 `status`（`"STALLED"` / `"OK"`）、`stalled`（bool）、`stalled_reason`、`low_yield_reason`（`<3` 时记录构成）与 `params`。
   - 当 `scanned_new == 0` 时，同目录同步写出 `STALLED` JSON 标志文件并在 stdout 打印 `{"stage": "stalled", ...}`。
3. **11-19 目录缺失说明**：
   - 核查 `D:\Yuki\logs\contract_collector\state.json` 的 `runs` 记录：存在 `2026-11-18T14:01:01` 与 `2026-11-20T01:06:52` 两次运行，**`2026-11-19` 当天无调度执行记录**，因此 `docs/reports/evidence/W12/collector/` 下无 `2026-11-19` 目录（已如实说明，未伪造补写历史目录）。

### 跑出多少
- **离线 STALLED 自测**（[collector_stalled_selftest.json](evidence/W58/collector_stalled_selftest.json)）：mock 空候选集跑完 `main()`，`rc=0`，产出 `checks.json` 与 `STALLED` 标志文件（`status="STALLED"`, `stalled=true`, `keywords_count=16`, `pages_per_key=3`, `window_days=30`）。
- **隔离联网单轮实测**（命令：`.venv\Scripts\python.exe -B scripts/w12_contract_collector.py --dry-run --no-notify --work-dir <TEMP_DIR> --evidence-dir docs/reports/evidence/W58/collector_run --max-new 12`）：
  - 结果收据：[collector_run/checks.json](evidence/W58/collector_run/checks.json) 与 [collector_run/STALLED](evidence/W58/collector_run/STALLED)。
  - 实测数字：`candidates_fetched=172`、`unique_urls=161`、`text_docs=83`、`duplicates=78`、`policy_terms=5`、`errors=0`、`scanned_new=0`、`status="STALLED"`。
  - **无新扫描件客观原因**（已写入 `checks.json` 的 `stalled_reason`）：30 天滚动窗口内去重后的 161 份 PDF 中，78 份与既有 `state.json` SHA-256 重复，其余 83 份新下载公告 PDF 经 `pdf_profile()` 检测均含完整文字层（`chars >= 50`），无图像型扫描件（`scanned_new=0`），故按规则正确触发 `STALLED` 告警而非静默空跑。
  - **清理与边界**：仓库外临时 `--work-dir` 已在 `finally` 中 `Remove-Item -Recurse -Force` 彻底删除，未修改 `D:\Yuki\logs\contract_collector\state.json`；本轮 `external_requests` 仅包含上述巨潮资讯网与既有 `PUBLIC_SOURCES` 只读检索/下载（`--dry-run` 未跑 OCR），`provider_response_calls=0`，仓库内未保留任何第三方 PDF 正文。

---

## 六、追加修复（主人拍板后落地：PDF 换行断句 + 统计图表分组）

1. **`R-DAILY-PENALTY` A4 窄栏 PDF 软换行漏报修复**（[compliance_checker.py](../../src/agents/compliance_checker.py)）：
   - 新增 `_DAILY_SENTENCE_BREAK` 与 `_daily_penalty_sentence()`：句界保留 `[。；;！？!?]`、空行以及新条款/新编号项开头换行，允许同句内的单次排版软换行；对句内文本去除空白后校验 `"违约金"`，修复 `0.3%向甲方支付\n违约金。` 与 `支付违\n约金。` 漏报。未修改 `RULES` 条数、权重或 0.1% 阈值。
   - [test_w21_daily_penalty_forms.py](../../tests/test_w21_daily_penalty_forms.py) 新增 2 个跨换行正例与 3 个跨条款/空行/编号反例并全部通过。
2. **`analytics.py` `contract_types` 分组字段修复**（[analytics.py](../../src/services/analytics.py)）：
   - 新增 `_contract_category()`：优先聚合已识别的 `rule_result["scenario"]`（非 `"未确定"`），未确定或缺失时回退 `type`（非 `"其他"`）。
   - [test_w4_domain.py](../../tests/test_w4_domain.py) 新增用例验证 `type="其他"` + `scenario="采购"` 归入 `"采购"`，兼容仅含 `type` 的历史夹具。

---

## 七、门禁回归收据（改动前 vs 改动后同口径）

| 检查项 | 命令原文 | 改动前基线 | 改动后实测 | 收据路径 |
|---|---|---|---|---|
| 专项回归（含追加修复） | `.venv\Scripts\python.exe -B -m pytest -q tests/test_w21_daily_penalty_forms.py tests/test_w20_rule_patterns.py tests/test_w4_domain.py tests/test_w29_html_trace.py tests/test_reminder_startup_recovery.py` | — | `78 passed, 8 subtests passed in 24.83s`（rc=0） | — |
| 组合全量回归 | `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py` | `1540 passed, 302 subtests passed, 0 failed` | **`1554 passed, 302 subtests passed in 458.81s`**（rc=0，+14 新增用例） | — |
| W27 规则准入门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py --out docs/reports/evidence/W58/rule_gate.json` | `strict_admission PASS`（rc=0） | **`strict_admission PASS`**（rc=0，in_scope `6/6`、controls `FP=0 TN=24`、`new_controls=18`、`corpus_defect RS-06 RS-10`） | [rule_gate.json](evidence/W58/rule_gate.json) |
| 数字门禁 | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | `matches=41 / mismatches=0 / withdrawn=2`（rc=0） | **`matches=41 / mismatches=0 / withdrawn=2`**（rc=0） | [number_gate.json](evidence/W58/number_gate.json) |
| 打包 `dry-run` 校核 | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | `school`/`defense` 各 `237` 文件 / `1.8 MB` | `school`/`defense` 各 `239` 文件 / `2.0 MB`（达标，`maps=2`, `leaked=[]`） | — |

- 正式数据库（3306）连接与写入：0 次。
- 模型外呼（`provider_response_calls`）：0 次。

---

## 八、差距清单与已知未完成项

### 1. 必须修（待下轮/权限解锁后推进）
- **T-03 方向标尺对比与冲突仲裁**：第二路盲标已输出（[codex_方向判断独立标注-20条-20261124.csv](evidence/W58/codex_方向判断独立标注-20条-20261124.csv)），待 DSH 线产出一致率与冲突清单并由主人/第三方仲裁后，`accuracy` 方可由 `null` 转为实测值。
- **T-11 候选条文配准修复（受保护路径 `src/rag/**`）**：20 条盲标中大量候选条文与条款主题无关（如 `C-03` 配到民法典债务清偿顺序），且 `yuki-regulation:*` 未进入 `laws.jsonl`；因 `src/rag/**` 属受保护路径，W58 未动，需负责人批准后单开轮次修复。

### 2. 建议修
- **采集源扩充**：巨潮近 30 天新增公告几乎全为文字层 PDF（本次 83 份新文档全带文字层），若后续需提高图像扫描件日产出，可在不改正文入库原则下补充公开政采/裁判附件扫描源（衔接 `W12_采集流水线去饱和_任务单.md` 第 3 条）。

### 3. 不用修
- **11-19 历史采集目录**：`state.json` 证实当日无调度运行记录，不补造历史目录。
- **旧 `README.md` / `docs/deployment.md` 对外数字**：属 L3 口径且已在 W58 §7 禁止改动范围内，不顺手修改。

### 已知没做完的事及原因
1. **DSH 第一路标尺比对与一致率统计**：按 W58 §2.5 分工属于 DSH 线后续动作，本轮严守盲标纪律未读取 `D:\Yuki\毕设工作区\v3-方向标尺\yuki_*` 文件。
2. **`T-09`/`T-10` 隔离 MySQL 实机复跑**：因 W56/W57 已有隔离 MySQL 实机收据，本轮 C-1/C-2 与 B-2 在隔离 SQLite `:memory:` 与 FastAPI `TestClient` 完成了全部回归验证。

## 九、工作区复跑

在独立副本复跑 `382bad6` 及开工时已有的 W58 工作区改动。组合测试为 1554 passed / 302 subtests / 0 failed，473.78 秒。W27 规则准入通过，数字门禁为 43 项、匹配 41、差异 0、撤回 2。学校包和答辩包的 dry-run 各列出 239 个文件。复跑未改变产品源码，副本已清理。 [复跑收据](evidence/W58/independent_recheck/verification.json)

盲标复核确认 20 行包含 15 段独立文本，5 组同文标签一致。17 条非空引文均是原文连续子串。另有 3 条空引文，其中 `B-RS-06` 与 `D-005` 同时写了 `condition=不成立`。它们属于候选条文与原文主题无关、原文又缺完整义务的交叉情形，口径卡第 3 条与第 5 条的适用先后待复核。原 CSV 保留，人工准确率仍为 `null`。 [结构复核](evidence/W58/independent_recheck/blind-structure.json)
