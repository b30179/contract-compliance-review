# 基于多 Agent 协作的合同合规审查系统

> 广州华商学院 · 人工智能学院 · 计算机科学与技术 · 2027 届
> 作者：黄垚钧 · 导师已同意选题（2026-10-18）

## 主控文档

[项目文件/README.md](项目文件/README.md)记录项目总览、里程碑与决策。运行方式以本文和[本机运行说明](docs/runtime.md)为准。

## 当前系统

W31 真实 MySQL、浏览器上传审查及离线 HTML 下载验收可在项目根运行 `.\scripts\accept_w31.cmd`；会新建独占实例和证据目录，详见[验收与截图重放说明](docs/reports/W31_e2e_README.md)。

报告页的“方向标注”可读取已有候选对应的承担主体、相对效果和条件，并导出独立离线HTML。没有真实录制响应时显示“不确定”；人工基准与方向效果仍待验证。[方向接口与离线复核说明](docs/reports/W32_direction_README.md)

用 LangGraph 编排 Supervisor 与三个 Specialist，辅助企业法务、初审律师和合同管理员进行合同初审。
实际链路为结构规则抽取 → 本地 ChromaDB 词法检索与规则校验 → 汇聚 → Markdown 报告，再按配置追加独立 LLM 建议。

规则审查默认顺序编排，也可启用场景识别与条款抽取的并行编排。合规校验等待两路结果，报告随后生成。规则信号、候选法条和模型建议均需人工复核。[编排与回放](docs/runtime.md#规则编排与回放)

当前运行使用 Python 3.11.9、LangGraph 1.2.16、FastAPI、Gradio 6.19.0、ChromaDB，以及 TXT / DOCX / 文字型 PDF 读取。
W4 已扩展为九个 Gradio 页面，包含个人合同库、版本对比、统计和站内履约提醒；完整业务人工验收尚未完成。

## 官方七功能进度

以下基础口径来自 [W4 报告 §6](docs/reports/W4_report.md#6-官方-7-大功能最终完成度对照)，版本比较更新以第四轮实测为准，不代表正式毕设全部完成。

| 官方核心功能 | 当前真实状态 | 仍缺或待实测 |
|---|---|---|
| ① OCR 扫描件识别 | 文字层优先，扫描页支持结构 OCR 与 Rapid 降级。W12 F 有公开披露的合同扫描件实测 | 复杂表格和更广样本的人工金标准待验。详见 [W12 F](docs/reports/W12_F_扫描件OCR实测.md) |
| ② 六场景合同类型识别 | 默认销售、采购、服务、雇佣、合作、租赁。根据文本证据选择审查策略，保留原来源类别 | 证据不足转通用审查。六类独立标注语料的识别效果及可选模型分类待验 |
| ③ 多 Agent 协作审查 | LangGraph 提供顺序编排及场景识别／条款抽取并行编排，支持节点重试、留痕和存档回放 | 法律领域专家协商和更广样本上的质量与时延评价待补 |
| ④ 合同版本对比 | 文本与条款差异、三类变动和真实风险比较已有实现/测试 | 归组内不同输入的历史比较链路已实测通过；已签真实修订合同代表集仍待实测 |
| ⑤ 数据可视化 | 五类真实作用域统计、分母/来源/不足样本有实现与测试 | 当前采用 HTML/CSS 展示，原生图表与折线展示差异；完整交互/长期真实记录待验 |
| ⑥ 免登录＋注册/个人库 | W5 真库验证注册、登录、退出、匿名认领和资料导出。认证 v2 支持邮箱验证、重置密码及会话续期 | 实际邮件投递待配置及验收。详见 [W5 真库记录](docs/reports/W5_round1_report.md#4-认证与提醒实现测试结果) |
| ⑦ 履约提醒与到期预警 | 人工可追溯日期、30/60/90、站内通知、Cron/手动及幂等已有实现/测试 | 真库无真实日期；实际长期调度与邮件通知未完成验收，邮件不宣称已实现 |

版本链路修复实测见 [W4 第四轮报告](docs/reports/W4_round4_report.md)，同步接口计时和正文日期来源见 [W4 第三轮报告](docs/reports/W4_round3_report.md)。

## 启动与使用

首次交付先按[交付运行手册](docs/交付运行手册.md)准备已有 Python／`.venv`、本机 MySQL 和公开法规源 `data/processed/laws.jsonl`（法规源不在 Git 中）。复制 `env.example` 为 `.env`，填写本机数据库密码和至少 32 字节的 JWT 随机密钥；端口冲突时使用空闲端口。不要把凭据提交进仓库。

双击根目录的 **`一键启动.cmd`**，会复用 `start.bat` 启动整个系统，并在页面可访问后自动用默认浏览器打开工作台。重复点击会打开已运行的系统；法规索引和 OCR 的准备状态以页面显示为准。启动窗口保留服务日志，按 `Ctrl+C` 停止本次启动的服务。入口读取现有 `.env` 的端口与监听配置。

在项目根目录运行：

```bat
cmd /d /c .\start.bat
```

可先运行 `cmd /d /c .\start.bat --check`，只读检查 MySQL、认证、监听参数和所选规则编排。

CI 与本地体检：`.venv/Scripts/python.exe -B scripts/ci_local.py`；只核数字用 `--only numbers`。输出为新目录中的 `checks.json`，模型/SDK/本机语料的跳过均单列，不算通过。按需在 `.env` 设置 `CONTRACT_REVIEW_VERIFY_NUMBERS=1` 可启用启动前数字守门，失败会在数据库准备前退出；默认关闭。答辩现场以本机实跑数字为准，CI 只是一道守门。

访问 <http://127.0.0.1:17860>，等待“法规索引已就绪”，在“上传审查”页选择文件并点击“解析并开始审查”。
完成后点击结果卡片的“查看本次合规报告”，可核对条款原文、规则信号计数、独立 LLM 建议和报告正文，并确认下载 Markdown 或含候选溯源的离线 HTML。页面不会自动跳转。

默认未配置 LLM 时执行真实离线规则，不发模型请求，不使用 stub 或固定假报告。文件上限为5 MiB；可按[OCR运行说明](docs/ocr_runtime.md)预置本地模型并启用逐页OCR。未启用或未就绪时明确提示，无真实扫描件验收结论。
索引在启动后单任务后台准备，未就绪时明确拒绝审查；冷建耗时单列，不藏进单份审查时间。
W16 新目录、新物理 MySQL 实例、新索引的自动化走查已完成，产品冷建记录为 112.656 秒；本机复用既有依赖，不代表全新电脑安装验收。[逐步记录与限制](docs/reports/W16_交付走查记录_20261108.md)
详细输入边界、接口、环境限制和可选模型配置见[本机运行说明](docs/runtime.md)。

本机 Windows 排除范围包含 7860，默认改用 17860，没有修改系统端口配置。
可在当前启动进程设置 `CONTRACT_REVIEW_PORT` 使用其他可用端口。

真实浏览器上传 TXT / DOCX / 文字 PDF 的点击到报告耗时分别为 4.319 / 6.287 / 25.862 秒，当时索引已就绪；
三个样本不代表任意合同均能在 30 秒内完成。[原始验证](docs/reports/evidence/W3/browser-final/results.json)包含完整进度和下载哈希。
跨日 2026-10-22 的真正冷建准备耗时为 643.396 秒，期间同时运行回归测试，不能当作无其他负载的性能基准。

### 复现首次交付走查

已备好本机 MySQL、Chrome、现有虚拟环境及其中的 Playwright、公开法规源后，在仓库根目录运行以下命令。

```powershell
.venv/Scripts/python.exe -B scripts/w19_delivery_walkthrough.py --run --out-dir .runtime/w19-delivery-check
```

脚本从当前 Git 提交导出全新源码目录，在独占端口启动 MySQL 和应用，冷建索引后使用合成合同走通上传、真实规则报告与下载校验。每次运行使用新的证据目录。[交付运行手册](docs/交付运行手册.md) · [W19 实测记录](docs/reports/W19_交付走查记录_20261109.md)

## LLM 实际状态

W3.1 默认提供商为 DeepSeek / `deepseek-flash`，保留 Qwen 与 MiniMax 可切换配置。
完整采购 TXT 的全部 13 段条款及完整正文已取得真实建议，实际输入/输出/总 token 为 9423/337/9760；
浏览器点击到报告 8.850088 秒，实际下载一致。完整文字 PDF 也取得真实模型建议，HTTP 全程 10.816361 秒。
这些是指定样本的实际结果，不代表任意合同均满足 30 秒，也不是官方五场景分类路由已经完成。

同一 TXT 相同请求体独立复测成功，但建议措辞有差异；固定温度不能保证逐字可复现。
规则原始结果、主题筛选展示与模型建议独立呈现，不合并分数，模型意见均待人工确认。
协作审查页显示本次三 Specialist 的真实状态、返回 JSON 和实际 events，不画伪并行或假进度。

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

W4 第二轮验收基线为 **283 passed / 125 subtests / 0 failed**；详情见 [W4 报告](docs/reports/W4_report.md)。W3.1 历史回归为 `189 tests / OK`，保留原 180 项并新增 9 项；测试内部耗时 71.731 秒。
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
| `docs/design/` | Open Design 的 V1 静态快照与 V2 产品视觉、OFL 本地字体 |
| `docs/reports/` | W1–W5 计划、报告和真实验证证据 |
| `data/raw/` / `data/processed/` | 原始资料与预处理数据 |
| `data/reviews/` | UUID 独占保存的上传输入、审查结果和报告 |
| `src/agents/` / `src/services/` / `src/api/` / `src/ui/` | 规则链路、共享业务服务、接口与九页 Gradio 界面 |
| `tests/` / `scripts/` | 回归测试与辅助命令 |

## 协作与禁止项

用户通过 Codex 桌面版实施，Yuki 准备任务书并独立验收。
归档任务书位置和既有决策见[主控文档](项目文件/README.md)，W4 实现与待验边界见 [W4 报告](docs/reports/W4_report.md)。

禁止编造数据、计时或 token；W5 第一批仅建立实验协议、人工标注工具与家族候选划分，并补齐认证、提醒和视觉。没有运行模型效果实验或安装 OCR；不做黑盒 Trace、炫技动画或 Docker；不删改已有原始数据。

W5 账户维护入口为同源 `/account/security`，可申请邮箱验证、重置密码与手动续期。认证 v2 必须显式授权迁移：先运行 `scripts/migrate_w5_auth.py` 预览 SQL，再按运维授权执行；应用启动不会自动迁移。启用后 access 15 分钟、refresh 绝对上限 30 天，旧无会话 ID 的 JWT 须重新登录。

邮件只读取 `CONTRACT_REVIEW_SMTP_` 前缀变量：`ENABLED=1`、`APPROVED=1`、`HOST`、`PORT`、`FROM`、`SECURITY=starttls|ssl`，可选成对 `USERNAME`/`PASSWORD`，超时 `TIMEOUT_SECONDS` 默认 5、最大 10 秒。不在文件里填密钥。账户安全链接使用 `CONTRACT_REVIEW_PORT`（默认 17860），需与本机服务端口一致；链接含一次性片段令牌，进入维护页后立即清除地址栏片段。未配置时不发送邮件、不自动验证邮箱；提醒降级原因直接显示在原有手动触发结果中。仅当前已验证的合同所有者邮箱接收履约邮件，SMTP 接受不代表实际投递。

本批实测与未完成边界见 [W5 第一批报告](docs/reports/W5_round1_report.md)。

*最后更新于 2026-11-06。 [开题承诺对齐与复测](docs/reports/开题对齐_20261106.md)。*
