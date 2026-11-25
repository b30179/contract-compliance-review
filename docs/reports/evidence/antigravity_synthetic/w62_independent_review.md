# W62 只读独立复核意见

> 复核人：Antigravity｜复核时间：2026-11-24｜复核对象：`docs/reports/W62_report.md`、`docs/reports/evidence/W62/verification.json` 及 W62 改动文件

## 一、复核结论

**通过（建议同步微调 1 处低风险并发边界留备忘，不阻塞当前验收）。**

W62 对 `src/notify/service.py`、`src/api/workspace.py`、`scripts/launch_project.py` 及对应回归用例的改动最小、边界克制，且 `W62_report.md` 与 `evidence/W62/` 收据实事求是，未将 `waiting` 态的过夜观测或待仲裁指标写成已完成。

---

## 二、逐文件代码核对

1. **`src/notify/service.py`（L110, L186-L188, L211-L222, L257-L259）**
   - **修复反复部分失败退避（A1）**：L186-L188 改为 `processed = result["created_count"] or result["duplicate_or_changed_count"]`，当首轮写入 1 条、次轮首条去重且次条再抛错时，正确保持 `partial` 状态并继续指数退避（60s → 120s），消除了退避跌回 10s 的死循环隐患。
   - **关停排空在途每日检查**：新增 `self._scheduled_run_lock`，`_run_scheduled()` 全程持锁并在锁内重检 `self._scheduler is scheduler`，`stop()` 先置 `self._scheduler = None` 再获取 `self._scheduled_run_lock` 后调用 `scheduler.shutdown(wait=False)`。逻辑正确，可确保已经进入记账的每日检查完整写完后再关停。
   - **次要并发观察（不用修/留作备忘）**：`stop()` 在获取 `_scheduled_run_lock` 前即清空 `self._scheduler = None`。若同一时刻有两个线程并发调用 `stop()`，后一线程会因看到 `scheduler is None` 直接返回，而不会等待第一线程持锁排空在途 `_run_scheduled`。在 FastAPI 单实例 `lifespan` 退出的正常路径下仅单线程调用一次 `stop()`，不影响当前主链路安全。

2. **`src/api/workspace.py`（L113）**
   - 将 `lifespan` `finally` 中的 `scheduler.stop()` 改为 `await asyncio.to_thread(scheduler.stop)`，避免在途调度持锁等待期间阻塞事件循环，确保 `ocr.close()` 与 `service.stop_preparation()` 在清理阶段仍受保护执行。

3. **`scripts/launch_project.py`（L9, L82）**
   - `project_available()` 增补捕获 `http.client.HTTPException`（覆盖服务端返回非 HTTP 响应行触发的 `BadStatusLine`），按未就绪返回 `False` 继续等待或沿用端口占用判定，不误报崩溃。

4. **测试覆盖与收据一致**
   - `tests/test_reminder_startup_recovery.py` 补全了二次部分失败 `120s` 退避断言（`L337-L343`）与真实阻塞 `insert_notification_if_absent` 下的关停排空测试 `test_shutdown_drains_inflight_daily_check`（`L378-L426`）。
   - `tests/test_project_launcher.py` 补全了畸形 HTTP 健康响应夹具与断言（`L19-L27, L85-L88`）。
   - `evidence/W62/verification.json` 记载组合 pytest `1565 passed / 302 subtests / 0 failed`（570.51s）、`w22_rule_gate` `PASS`、`w13_verify_numbers` `41/0/2`、`external_requests=0`、`provider_response_calls=0`、`formal_db_connections=0`。

---

## 三、对报告口径与待定项的核验

- **过夜观测未提前报成**：`evidence/W62/overnight.json` 实为 `status="waiting"`、`planned_natural_trigger="2026-11-25T09:00:00+08:00"`，报告明确标注“计划在本机北京时间 2026-11-25 09:00 自然触发”，无越界表述。
- **跨页续表范围诚实**：`evidence/W62/ocr-continuation.json` 明示采用“带文字层的公开核查意见，试验输入是其原页生成的无文字层图像 PDF”，且报告仍将“原生扫描续表样本”列为待复验，与 `scope` 一致。
- **方向冲突未擅自仲裁**：`evidence/W62/direction-disagreement.json` 按独立文本（15 组）精确复算并列出 6 条冲突 ID，保留 `accuracy: null`。
- **并行补充说明**：W62 中 Antigravity CLI 合成三场景请求超时未返回（`evidence/W62/antigravity.json`）；本目录下 `test_synthetic_exception_paths.py` 已补齐对应 3 个可执行合成测试用例（`B5`/`B6`/`B7`）并与 W62 修复后的 `A1` 对齐跑通。
