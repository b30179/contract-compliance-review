# 基于多 Agent 协作的合同合规审查系统

> 广州华商学院 · 人工智能学院 · 计算机科学与技术 · 2027 届
> 作者：黄垚钧 · 导师已同意选题（2026-10-18）

## 主控文档

[项目文件/README.md](项目文件/README.md)记录项目总览、里程碑与决策。运行方式以本文和[本机运行说明](docs/runtime.md)为准。

## 当前系统

用 LangGraph 编排 Supervisor 与三个 Specialist，辅助企业法务、初审律师和合同管理员进行合同初审。
实际链路为结构规则抽取 → 本地 ChromaDB 词法检索与规则校验 → 汇聚 → Markdown 报告，再按配置追加独立 LLM 建议。

有依赖的阶段顺序执行；W1 并行 stub 仅保留兼容验证。规则信号、候选法条和模型建议均需人工复核，未命中不表示合同安全。

当前运行使用 Python 3.11.9、LangGraph 1.2.16、FastAPI、Gradio 6.19.0、ChromaDB，以及 TXT / DOCX / 文字型 PDF 读取。
W3.1 已有上传、报告与协作审查三个真实 Tab；没有实现 OCR、账号库、版本对比、图表、提醒或 Docker。

## 启动与使用

在项目根目录运行：

```bat
cmd /d /c start.bat
```

访问 <http://127.0.0.1:17860>，等待“审查服务：已就绪”，在“上传审查”页选择文件并点击“开始审查”。
完成后自动进入“合规报告”，可核对条款原文、规则信号计数、独立 LLM 建议和实际 Markdown 报告，并下载报告文件。

默认未配置 LLM 时执行真实离线规则，不发模型请求，不使用 stub 或固定假报告。文件上限为 5 MiB；扫描件需要先取得文字版。
索引在启动后单任务后台准备，未就绪时明确拒绝审查；冷建耗时单列，不藏进单份审查时间。
详细输入边界、接口、环境限制和可选模型配置见[本机运行说明](docs/runtime.md)。

本机 Windows 排除范围包含 7860，默认改用 17860，没有修改系统端口配置。
可在当前启动进程设置 `CONTRACT_REVIEW_PORT` 使用其他可用端口。

真实浏览器上传 TXT / DOCX / 文字 PDF 的点击到报告耗时分别为 4.319 / 6.287 / 25.862 秒，当时索引已就绪；
三个样本不代表任意合同均能在 30 秒内完成。[原始验证](docs/reports/evidence/W3/browser-final/results.json)包含完整进度和下载哈希。
跨日 2026-10-22 的真正冷建准备耗时为 643.396 秒，期间同时运行回归测试，不能当作无其他负载的性能基准。

## LLM 实际状态

W3.1 默认提供商为 DeepSeek / `deepseek-flash`，保留 Qwen 与 MiniMax 可切换配置。
完整采购 TXT 的全部 13 段条款及完整正文已取得真实建议，实际输入/输出/总 token 为 9423/337/9760；
浏览器点击到报告 8.850088 秒，实际下载一致。完整文字 PDF 也取得真实模型建议，HTTP 全程 10.816361 秒。
这些是指定样本的实际结果，不代表任意合同均满足 30 秒，也不是官方五场景分类路由已经完成。

同一 TXT 相同请求体独立复测成功，但建议措辞有差异；固定温度不能保证逐字可复现。
规则原始结果、主题筛选展示与模型建议独立呈现，不合并分数，模型意见均待人工确认。
第三 Tab 显示本次三 Specialist 的真实状态、返回 JSON 和实际 events，不画伪并行或假进度。

本轮独立授权最多 5 次/2 元，实际 4 次预留槽（1 次真实连接超时、3 次有效响应），
保守预留合计 0.47852 元；实际账单未知，预留不是扣费。历史 MiniMax 三次 402 账本保留且未重试。
见 [W3.1 报告](docs/reports/W3.1_report.md)、[完整真实响应](docs/reports/evidence/W3.1/full_contract_llm.json)。

日常 `start.bat` 只选非密钥默认值，无授权/key时继续真实离线规则。当前验收后服务处于无 key 规则状态。
专用 key 只经不回显输入进入本次服务进程，不写源码、命令行或持久配置；完整合同云端外发范围在页面明示。
受限启动及保留的 MiniMax 配置见 [本机运行说明](docs/runtime.md)。

## 数据与验证

原始资料位于 `data/raw/`，已有原始文件保留，不被上传审查覆盖。

| 数据源 | 规模 | 许可说明 |
| --- | --- | --- |
| 官方中文商务合同 | 跨源去重 58 份完整公开模板，优先入库 | 附条件非商业署名资料性使用，见来源台账 |
| CUAD 英文合同 | 510 份，41 类上游标注 | CC BY 4.0 |
| CCL-DRR 中文 | 9,716 条上游生成条款，4,327 条候选法条 | MIT |
| china-law-mcp 法条 | 26,196 条，包含历史及废止版本 | MIT，保留原来源说明 |
| 行政诉讼案例 | 635 条索引，417 篇有全文 | CC BY-NC 4.0，保留全文来源说明 |

`data/processed/contracts.jsonl` 共 568 行，中文 58 份在前，英文 510 份为补充。
条款、法条与案例分别保存，统一 `corpus.jsonl` 共 41,224 行；不能把语料行数当合同数。
参见[数据格式](docs/data_schema.md)、[来源台账](data/raw/_sources.md)、[缺失清单](data/raw/_missing.md)和[W2 报告](docs/reports/W2_report.md)。

W3.1 最终回归实跑 `189 tests / OK`，保留原 180 项并新增 9 项；测试内部耗时 71.731 秒。
见[完整输出](docs/reports/evidence/W3.1/all_tests_w3.1.txt)。原始 1081 文件、20 个 W2 保护文件及 W3 定稿哈希未变。

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

W2 命令行链路继续可用，不启动界面：

```powershell
.\.venv\Scripts\python.exe -B -m src.rag.index
.\.venv\Scripts\python.exe -B -m src.agents.supervisor --input data\raw\chinese_contracts\beijing-market-contracts\texts\t20221017_2837494.txt
```

## 目录

| 路径 | 内容 |
| --- | --- |
| `docs/design/` | 已有 Open Design 设计交付物，本轮未重制 |
| `docs/reports/` | W1–W3.1 计划、报告和真实验证证据 |
| `data/raw/` / `data/processed/` | 原始资料与预处理数据 |
| `data/reviews/` | UUID 独占保存的上传输入、审查结果和报告 |
| `src/agents/` / `src/services/` / `src/api/` / `src/ui/` | 规则链路、共享业务服务、接口与三个Tab界面 |
| `tests/` / `scripts/` | 回归测试与辅助命令 |

## 协作与禁止项

用户通过 Codex 桌面版实施，Yuki 准备任务书并独立验收。
归档任务书位置和既有决策见[主控文档](项目文件/README.md)，当前执行边界见[W3.1 计划](docs/reports/W3.1_plan.md)。

禁止编造数据、计时或 token；不提前实现 W4/W5 图表、版本、登录、个人合同库、提醒；不做黑盒 Trace、炫技动画或 Docker；不删改已有原始数据。

*最后更新：2026-10-22 · W3.1 整份真实LLM补测通过；正式七功能仍有差距，未开始W4。*
