# 基于多 Agent 协作的合同合规审查系统

[![合同初审与履约管理。右侧是合规报告实拍](docs/showcase/portfolio-cover.png)](docs/showcase/report.png)

**Contract Compliance Review** · b30179 · 广州华商学院计算机科学与技术本科毕业设计

把合同初审、人工复核和后续跟进放在同一个工作台。审查发现可以回查合同原文和候选法条，修订后可以比较版本，确认义务日期后可以登记履约提醒。

[观看中文完整演示](https://b30179.github.io/contract-compliance-review/) · [真实界面](docs/showcase/README.md) · [技术架构](docs/showcase/architecture.md) · [制作过程](#项目开发与-ai-协作) · [开发难点](#开发难点与解决过程) · [项目介绍](docs/showcase/project-brief.md) · [快速启动](#启动与使用) · [开发验证](#开发验证)

## 用一份合同走完流程

**三分钟演示** · 上传示例采购合同 → 定位单方解释条款及原文 → 登记人工意见 → 对比修订版 → 确认交付提醒。 [看四步案例与截图](docs/showcase/sample-contract-review.md) · [验收证据](#开发验证)

示例采购合同约定乙方享有单方解释权。系统把第三条放入优先复核区，展示命中规则，并提供原文定位入口。复核后，示例修订版将变更或解除改为双方书面确认，并调整了违约金基数与比例。交付日期经确认后进入履约台账。

| 步骤 | 可以看到什么 |
|---|---|
| **提交合同** | 支持上传 TXT、DOCX、PDF 或粘贴正文。可选场景、审查立场与策略包。图像型扫描件按本机配置使用 OCR。 [上传审查](docs/showcase/upload.png) |
| **核对证据** | 审查报告显示优先复核条款。对于有分页记录的 PDF，可并排检查合同原页与审查使用的抽取文本。 [合规报告](docs/showcase/report.png) |
| **登记意见** | 人工意见关联到本次审查和具体发现。复核清单可以回看意见、原文和处理状态。 [人工复核](docs/showcase/review-checklist.png) |
| **继续跟进** | 同一合同可上传修订版并比较变化。履约事项可关联来源条款，由使用者确认日期后保存。 [版本对比](docs/showcase/comparison-detail.png) · [履约提醒](docs/showcase/obligations.png) |

## 界面实拍

以下画面使用隔离实例中的示例采购合同、修订版和示例账户。点击图片查看原尺寸。

<table>
  <tr>
    <th width="50%">合规报告</th>
    <th width="50%">多 Agent 协作</th>
  </tr>
  <tr>
    <td><a href="docs/showcase/report.png"><img src="docs/showcase/report.png" alt="优先复核条款、原文定位和报告导出"></a></td>
    <td><a href="docs/showcase/collaboration.png"><img src="docs/showcase/collaboration.png" alt="多 Agent 工作流及节点执行状态"></a></td>
  </tr>
  <tr>
    <th>PDF 原页对照</th>
    <th>版本差异</th>
  </tr>
  <tr>
    <td><a href="docs/showcase/pdf-evidence.png"><img src="docs/showcase/pdf-evidence.png" alt="左侧 PDF 原页与右侧抽取文本"></a></td>
    <td><a href="docs/showcase/comparison-detail.png"><img src="docs/showcase/comparison-detail.png" alt="原版和修订版条款并排对比"></a></td>
  </tr>
  <tr>
    <th>履约提醒</th>
    <th>审查统计</th>
  </tr>
  <tr>
    <td><a href="docs/showcase/obligations.png"><img src="docs/showcase/obligations.png" alt="有来源依据的示例交付事项和到期窗口"></a></td>
    <td><a href="docs/showcase/analytics.png"><img src="docs/showcase/analytics.png" alt="审查数量及风险规则相应统计"></a></td>
  </tr>
</table>

[查看全部界面与讲解](docs/showcase/README.md)

## 技术架构与工程取舍

| 工程问题 | 实现与证据 |
|---|---|
| **流程编排** | LangGraph 分开编排条款抽取、场景路由和完备性检查。合规节点等待必要输入，再由报告节点汇总。本次执行状态可以回看。 [编排源码](src/agents/supervisor.py) |
| **法规检索** | ChromaDB 保存按来源、有效状态和审查日期筛过的快照。检索用字符 n-gram 哈希向量取候选，再用字符重合筛选。结果保留条号、审查日期与快照指纹。 [检索源码](src/rag/index.py) |
| **离线审查** | 规则审查可独立运行。云端建议按配置和授权启用，调用失败后保留已有的规则结果。 [运行说明](docs/runtime.md) |
| **记录归属** | FastAPI 和 Gradio 共用业务服务。MySQL 保存账户与合同业务记录，复核意见关联到发现，履约事项可以保存来源条款。 [业务 API](src/api/workspace.py) |

核心技术栈为 **Python · FastAPI · LangGraph · Gradio · ChromaDB · MySQL**。 [架构图与源码导览](docs/showcase/architecture.md)

## 项目开发与 AI 协作

项目先做数据准备和离线审查主链路，再接入界面、账户和合同资料库，最后逐项补齐异常恢复、证据回查和 Windows 安装验收。由项目负责人确定需求、范围和验收标准。Codex 承担工程实现与集成，通过 MCP 委派 DSH 做只读核查，也通过 CLI 与 Antigravity 协作设计测试、独立审查及接续实施。

每项协作从明确的基线和任务边界开始。主负责人依据回传的证据复现问题，再通过测试和隔离验收决定是否合入。开发协作有自己的任务台账，系统里的 LangGraph Agent 负责运行时的条款抽取、规则校验和报告生成。 [制作历程、调用方式与实测案例](docs/showcase/development-with-agents.md)

## 开发难点与解决过程

| 遇到的问题 | 解决办法与验证 |
|---|---|
| 法规文件更新后，审查可能仍然读取旧索引 | 发布前检查快照是否缺条，发布后等待新索引就绪。隔离验收中，同一份合同先收到 503，建库完成后返回 200。 [切换验收](docs/reports/W103_report.md) |
| 数据库晚于应用启动，履约提醒可能漏发 | 调度检测数据库恢复后补检，数据库用唯一键防重复。隔离 MySQL 恢复后补出一条通知，再扫描没有新增。 [恢复验收](docs/reports/W57_report.md) |
| 扫描件的一页表格识别失败，其他页已经拿到了结果 | 逐页降级到备用 OCR，保留成功页的表格，并标明降级页的结构丢失。两种引擎均无法提供可审文本时拦截入库。 [扫描件验收](docs/reports/W62_report.md) |
| 扩充法规库后，新条文把原有相关结果挤出前列 | 独立集词法检索用同一组 66 对样本比较排名，Top 3 命中从 26 降到 20，未启用候选扩库。 [对照评测](docs/reports/W34c_report.md) |

[查看完整案例、设计取舍与面试追问](docs/showcase/engineering-challenges.md)

## 启动与使用

- **先看效果**。无须安装即可查看示例合同的界面与操作流程。 [截图导览](docs/showcase/README.md)
- **运行软件包**。准备 Windows、Python 3.11 和本机 MySQL，按说明配置后双击 `一键启动.cmd`。 [软件包使用说明](docs/软件交付说明.md)
- **从源码运行**。按部署文档准备依赖、数据库和授权法规数据。源码 ZIP 不含运行用法规库和索引。 [源码部署](docs/deployment.md)

## 开发验证

| 核对项 | 已验证行为 |
|---|---|
| **本机组合回归** | 1745 项通过，305 个子测试通过，0 失败。 [回归记录](docs/reports/W105_report.md) |
| **账户与记录归属** | 隔离环境验证了游客审查、注册登录、记录认领、跨身份拒绝和报告下载。 [账户流程收据](docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json) |
| **法规快照切换** | 索引准备时审查返回 503，新快照就绪后同一合同审查返回 200。 [索引切换验收](docs/reports/W103_report.md) |
| **断库恢复与提醒去重** | 独占 MySQL 恢复后补检生成一条通知，重复扫描保持一条。 [履约恢复验收](docs/reports/W57_report.md) |

规则信号和候选法条供人工核对。方向判断的人工准确率仍待评测。 [研究指标与复现命令](docs/research-reproduction.md) · [数据来源](data/README.md)

## 完整视频演示

通过合成设备采购合同，展示多 Agent 协作、报告中的原文定位、人工复核、修订对比与履约跟进。开发部分讲任务分工、法规索引切换和冻结评测，可按章节跳转。 [观看中文旁白与字幕版](https://b30179.github.io/contract-compliance-review/) · [四步案例](docs/showcase/sample-contract-review.md)
