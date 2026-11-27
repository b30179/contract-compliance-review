# W78 轮次报告：升级“大模型驱动 + 规则/RAG 护栏”多 Agent 架构与真实线上联调实测

> 日期：2026-11-27
> 主负责人：Codex
> 基线提交：`5d189d9`（W77 里程碑，分支 `main`）
> 核心收据：[verification.json](evidence/W78/verification.json) · [real_llm_multi_agent_e2e.json](evidence/W78/real_llm_multi_agent_e2e.json) · [browser_audit.json](evidence/W78/browser_audit.json)

---

## 1. 改了什么

1. **通用大模型多 Agent 运行时（`src/services/llm_engine.py`）**：
   - 新增 `LLMRuntimeConfig`（默认 `enabled=False` 不破坏离线基线，显式设置 `CONTRACT_REVIEW_AGENT_LLM_ENABLED=1` 开启），支持 `deepseek`、`minimax`、`qwen` 与标准 OpenAI 兼容协议。
   - 新增 `LLMJsonClient` 与 `run_coro_safely`，内置 `<think>` / 代码围栏清理、JSON 对象提取、429/5xx 自动重试、线程事件循环隔离以及 `redact_secret` 凭据脱敏。
2. **并发三专员与确定性规则/RAG 护栏（`src/agents/llm_specialists.py`）**：
   - **Agent 1 语义风险深审（`llm_semantic_risk`）** + **Agent 2 立场改写专家（`llm_stance_redline`）** 通过 `asyncio.gather` 并发调用线上模型，分别识别规则之外隐蔽商事风险并生成可直接替换合同的修订条款与退让底线；
   - **Agent 3 质检辩论与交叉仲裁（`llm_critic_judge`）** 综合规则底座、完备性缺失与 Agent 1/2 产出提出谈判策略与分歧解决意见；
   - **确定性规则/RAG 护栏（`verify_llm_multi_agent_outputs`）** 对原文证据做连续子串对齐校验、剥离编造法条 ID、柔化越权违法断言，并输出 `guardrail_audit`。
3. **服务与编排链路集成（`src/services/review.py`、`src/agents/supervisor.py`）**：
   - `ReviewService.__init__` 新增可选 `llm_runtime_config`；在 `mode="auto"` 且开启 Agent LLM 开关（`self.adviser is None`）时执行并发三专员 + 护栏校验，通过 `build_compatible_llm_result` 兼容既有采纳台账与仲裁矩阵，并在 `supervisor.py` 写入 4 类大模型/护栏专员摘要。
4. **UI 面板与带改写批注 Word 导出升级（`src/ui/collaboration_viz.py`、`src/ui/workbench.css`、`src/ui/workspace.py`、`src/services/docx_export.py`）**：
   - 协作看板与合规报告“模型建议”页新增 `render_llm_multi_agent_panel`（展示模型耗时/Token、护栏通过率徽章、语义深审、可替换改写条款与退让底线、仲裁分歧决策）；
   - `docx_export.py` 将已过护栏的语义风险与立场改写写入原生 OOXML 批注（author 标注护栏校验身份）与文末 `谈判修改建议对照表`。
5. **实测脚本与回归用例（`scripts/w78_real_llm_multi_agent_e2e.py`、`tests/test_w78_*.py`）**：
   - 新增 11 项全离线单元测试（含端到端集成）与 4 项脚本离线冒烟测试（合计 +15 项自动化用例），以及只读解析本机配置运行线上对比的 E2E 验证脚本。

---

## 2. 验证结果

### 2.1 真实线上大模型（DeepSeek `deepseek-chat`）A/B 实测（获用户显式授权）

- 命令：`.venv\Scripts\python.exe -B -X utf8 scripts/w78_real_llm_multi_agent_e2e.py --out docs/reports/evidence/W78/real_llm_multi_agent_e2e.json`
- 运行结果：`status: "success"`，真实调用 `deepseek` / `deepseek-chat`（`external_requests = 6`，`provider_response_calls = 6`，`.env` 未被修改，密钥零泄露，正式库写入 `0`）：
  1. **`01_综合五规则触发_销售合同.docx`（乙方立场 `party_b`，`multi_specialist`）**：
     - 离线规则基线（`rule_based`）：命中 `5` 条，耗时 `1.093s`；
     - 线上多 Agent（`auto`）：`provider_response_calls = 3`（`prompt_tokens=6832 / completion_tokens=3128 / total_tokens=9960`），耗时 `18.735s`；在 5 条规则命中外，额外产出 **`5` 项语义深审发现 + `5` 条可直接替换修订条款与退让底线**，`guardrail_audit` **`10/10` 通过**（`grounding_pass_rate = 1.0`，`rejected_count = 0`，`stripped_citations_count = 0`）；
     - 导出带批注 Word 样本 `D:\Yuki\毕设工作区\测试数据包\01-规则与13类场景合同\示例LLM多Agent产出_销售合同_乙方立场_带批注改写.docx`（`46,487 B`）：含 **`19` 条原生批注**与 `谈判修改建议对照表`（`valid: true`, `has_table: true`, `has_rewrite_comments: true`）。
  2. **`03_服务合同.docx`（甲方立场 `party_a`，`multi_specialist`）**：
     - 离线规则基线（`rule_based`）：命中 **`0` 条**，耗时 `0.969s`；
     - 线上多 Agent（`auto`）：`provider_response_calls = 3`（`total_tokens = 6266`），耗时 `16.485s`；在规则 0 命中的合同上成功补抓 **`3` 项语义风险 + 生成 `5` 条甲方保护修订条款**，`guardrail_audit` **`8/8` 通过**（`grounding_pass_rate = 1.0`）。

### 2.2 全量组合回归（最终代码定版后实测）

- 命令：`.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py`
- 测试规模：`160` 个 `tests/test_*.py` + `docs/reports/evidence/W34/verification.py`
- Before（W77 基线 `5d189d9`）：`1633 passed / 305 subtests / 0 failed`
- After（W78 实测）：**`1648 passed, 305 subtests passed in 510.56s (0:08:30)`，`0 failed`**

### 2.3 九页 Edge 无头浏览器巡检与门禁

- **Edge 九页巡检**（`docs/reports/evidence/W78/browser_audit.json`）：`page_count: 9`、`all_http_200: true`、`total_console_errors: 0`、`total_page_errors: 0`、`any_horizontal_overflow: false`（`1366x900`），Word 导出 `comment_count: 6`、`byte_size: 40353`。
- **规则准入门禁**：`.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` -> 退出码 `0`，`strict_admission PASS`（`in_scope hits=6/6`、`controls FP=0 TN=24`、`new_controls=18`）。
- **数字一致性门禁**：`.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` -> 退出码 `0`，`matches=41 / mismatches=0 / withdrawn_count=2`。
- **交付打包试跑**：`.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` -> 退出码 `0`：`SCHOOL` `297` 文件 / `35.0 MB`（≤ `200 MB` 达标）、`DEFENSE` `297` 文件 / `35.0 MB`（≤ `500 MB` 达标）、`GITHUB` `5694` 文件 / `865.0 MB`（按用户决定维持 `500 MB` 上限不改）。

---

## 3. 边界与不许说错

1. 本轮仅在获用户授权后运行 `scripts/w78_real_llm_multi_agent_e2e.py` 发起了 `6` 次真实线上 DeepSeek 请求（`deepseek-chat`）；其余 `1648` 项全量回归与 9 页浏览器巡检均为 `0` 外部请求的离线可复现测试。
2. 未修改任何受保护文件（`src/services/llm.py`、`src/services/direction.py`、`src/rag/**`、`src/agents/compliance_checker.py`、`src/persistence/models.py`、`.env`、`data/processed/**`、`data/indexes/**`），未连接正式库 3306，未执行 `git push`。
