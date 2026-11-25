# W67 系统功能与使用流程验收

2026-11-25 ｜ T-09 主负责人 Codex ｜ `1046974` 上当前工作区。验收以开题报告所列七项功能为基准，同时核对当前界面、异常处理、业务记录归属与部署。允许新增 W67 验收材料、更新 T-09 台账。本轮产品实现保持原样。

## 结论

本机工作区在隔离 MySQL 中可走通游客审查、账户认领、版本比对、统计、履约提醒和报告导出。结构 OCR 与降级用本机预置的实际引擎分别验证。学校包和答辩包存在可复现的界面启动阻断。归档后的历史回看、候选日期误录与改期交互需优先处理。当前证据支持在已配置环境中使用已验主流程，交付包独立部署仍有阻断。

## 必须处理

| 编号 | 发现与影响 | 建议验收 |
| --- | --- | --- |
| P1-01 | **学校包和答辩包缺少运行文件。** 用打包器当前收集规则重建启动依赖，两个输出导入 `src.ui.layout` 均退出 1，原因是缺少 `docs/design/components/styles.css`。清单同时缺少字体、启动脚本与环境模板。GitHub 档可导入布局，清单仍缺 README 所引用的 `env.example` 与 `一键启动.cmd`。 | 用真实生成的交付包在干净目录按随包说明启动，并从浏览器进入账户页、上传页及报告页。 [打包收据](evidence/W67/package.json) |
| P1-02 | **归档后的资料缺少可见回看路径。** 所有者确认软归档后，条目从列表移除，归档前保存的报告和 HTML URL 都返回 404。已知合同 ID 的确认导出仍返回 200，说明归档数据可导出。资料库操作写的是“删除所选归档”。 | 明确归档语义，给所有者可见的归档列表、历史报告及导出入口，验收其他账户仍不可读。 [HTTP 用例](evidence/W67/api-final.json) · [资料库截图](evidence/W67/08-library.jpg) |
| P1-03 | **抽取到日期后，空履约事项也能落库。** 选合同、抽取日期、留空事项点击保存，就会写入名称为“合同正文明确期限（抽取候选，待人工确认）”的待履约项。随后补写明确事项再保存得到另一条记录，站内提醒为两条不同事项分别生成。接口实测重复提交同一完整事项已去重。 | 缺少明确事项时阻止保存，或在界面展示预填内容并要求明确确认，再验证同一候选转履约的操作不产生意外重复。 [两条事项](evidence/W67/13-obligation-options.jpg) · [通知记录](evidence/W67/15-obligation-history.jpg) |

## 建议修正

| 编号 | 发现与影响 | 建议验收 |
| --- | --- | --- |
| P2-01 | **改期表单有异步回填竞争。** 选择履约项后立即输入日期、依据并保存，输入被清空，后台返回“请录入真实到期日”。待原有信息加载完成后，重新填写保存成功并显示版本 2。 | 回填期间禁用编辑或保证回填不覆盖已输入内容。按快速路径一遍完成保存，并在表单旁显示具体失败原因。 [改期成功画面](evidence/W67/14-obligation-revision.jpg) · [后台日志](evidence/W67/audit-app/app.log) |
| P2-02 | **审查场景和库内筛选口径容易混淆。** 浏览器中自动判定为“采购”的同一份合同，资料库类型显示“其他”，按“采购”筛选返回空。 | 显式标明两种分类的含义，或提供按审查场景筛选并显示匹配的版本。 [筛选复现](evidence/W67/09-library-filter.jpg) · [运行观察](evidence/W67/browser-observations.json) |
| P2-03 | **系统深色偏好下标签对比度过低。** 上传页“审查模式”在浅色偏好为 `#64748B`，在深色偏好切为 `#E2E8F0`，其背景仍为白色。观察色的对比度约 1.23:1。 | 浅色界面的 Gradio 标签、折叠栏和文件名提示使用协调的主题变量。用实际深色偏好复测。 [稳定截图](evidence/W67/18-upload-dark-ready.jpg) |
| P3-01 | **统计图把合同数和审查次数上下并列，阅读成本较高。** 同一合同有两次审查时，图的数值按合同去重，分母显示两次成功返回。业务聚合可区分，界面可把“1 份合同”和“2 次审查”放在对应标签旁。 | 用一合同两版本样本复核显示能清楚说明两个数量。 [统计截图](evidence/W67/11-analytics.jpg) · [统计实现](../../src/services/analytics.py) |

## 真实浏览器步骤

| 步骤 | 操作及结果 | 截图 |
| --- | --- | --- |
| 1 | 首页显示实际匿名空库、法规索引状态与开始上传入口。 | [首页](evidence/W67/01-dashboard.jpg) |
| 2 | 未选择文件会提示选择。上传合成 TXT 后进入真实审查。 | [上传](evidence/W67/02-upload.jpg) |
| 3 | 游客报告显示 5 条检查及分层提示，确认导出后才提供 Markdown 和 HTML。 | [游客报告](evidence/W67/03-guest-report.jpg) |
| 4 | 从报告打开绑定同一审查标识的原文和执行状态。 | [原文](evidence/W67/04-original.jpg) |
| 5 | 从报告打开同次协作，看到条款抽取、合规校验、报告生成及模型调用状态。 | [协作](evidence/W67/05-collaboration.jpg) |
| 6 | 游客从报告进入账户页。错误密码显示就地提示，可切换注册并保留认领去向。 | [登录](evidence/W67/06-login.jpg) |
| 7 | 注册后进入认领页，按钮默认不可提交。确认后转入 1 份合同与 1 条审查，可回原报告。 | [认领](evidence/W67/07-claim.jpg) |
| 8 | 个人资料库打开同一报告，类型筛选发现 P2-02。 | [资料库](evidence/W67/08-library.jpg) |
| 9 | 原生上传入口关联现有合同提交修订，版本对比定位 1 处金额变化，保存并重开得到同一对比。 | [版本对比](evidence/W67/10-compare.jpg) |
| 10 | 查看实际统计分母、累计和样本不足状态。 | [统计](evidence/W67/11-analytics.jpg) |
| 11 | 从原文提取日期和偏移，写入履约、运行通知，其后改期。新旧日期分别保留为 60 天窗口与 30 天历史记录。录入和回填问题详见 P1-03、P2-01。 | [履约](evidence/W67/12-obligation.jpg) · [通知历史](evidence/W67/15-obligation-history.jpg) |
| 12 | 缺少版本评测台账的隔离副本展示明确提示。项目现有台账可解析 28 个案例。业务报告内人工意见保存和权限另经真库接口复验。 | [评测页](evidence/W67/16-human-review.jpg) · [HTTP 用例](evidence/W67/api-final.json) |
| 13 | 键盘跳转聚焦正文。退出恢复游客空库，重新登录可回看自己的合同。 | [退出](evidence/W67/19-logout.jpg) · [交互观察](evidence/W67/browser-observations.json) |

## 开题功能对照

| 开题报告中的功能 | 本轮证据与边界 |
| --- | --- |
| 扫描件 OCR 结构化识别 | 本机公开扫描件第 22、23 页复测。结构 OCR 和 RapidOCR 各实际处理 1 页，落盘回读 5 个字段一致，1 张表、6 条提示，离线 HTML 返回 200。两路受控失败时 422，库无新记录。解除故障后两页结构 OCR 通过，原报告保持相同字节。 [OCR 收据](evidence/W67/ocr-final.json) |
| 合同场景识别与审查策略路由 | 浏览器和 MySQL API 实测识别采购。API 手动覆盖的来源标记为 `manual_selection`。销售、采购、服务、雇佣、合作、租赁的 6 个定向夹具全部得到预期标签。独立标注的分类准确率仍待真人比对。 [API 收据](evidence/W67/api-final.json) · [定向验证](evidence/W67/admitted-index-and-scenarios.json) |
| 多 Agent 协作审查 | 浏览器按同一审查记录读三个执行节点。TXT、DOCX、文本层 PDF 全链路通过，PDF 合同包区分主、附件。自动模式在本轮禁用公网模型时保留离线规则结果，实测发起及响应调用均为 0。 [协作页](evidence/W67/05-collaboration.jpg) · [API 收据](evidence/W67/api-final.json) |
| 条款级版本对比 | 两个已保存版本正反比较、结果存储和重开通过，拒绝同版本输入。 [版本对比](evidence/W67/10-compare.jpg) · [API 收据](evidence/W67/api-final.json) |
| 风险数据可视化 | 实测同合同两次审查、分母、样本不足及不同账户零数据。报告区分规则信号与未判定。 [统计](evidence/W67/11-analytics.jpg) |
| 注册登录与个人合同库 | 游客上传、注册/登录、手动认领、续期、退出、跨账户读取拒绝、导出与软归档均实测。归档后回看仍有 P1-02。 [认领](evidence/W67/07-claim.jpg) · [API 收据](evidence/W67/api-final.json) |
| 履约提醒与到期预警 | 日期候选、来源校验、录入、同事项重复保存和通知去重通过。改期保留历史日期与窗口，真实邮件投递和自然跨日常驻未在本轮验证。 [通知历史](evidence/W67/15-obligation-history.jpg) · [API 收据](evidence/W67/api-final.json) |

## 运行、备份和验证门禁

- **一键启动。** 同机干净副本在无 `.env` 下通过 `cmd.exe /d /c 一键启动.cmd --timeout 180` 启动，重复执行复用原监听进程。首页、游客审查与离线 HTML 按顺序返回 200。无库时明确返回 `persisted=false`。这是使用本机已有依赖的验证。 [快捷启动](evidence/W67/launcher.json)
- **隔离库的重启与恢复。** 重启应用及源 MySQL 后，归属用户再次登录可读旧报告。导出隔离 SQL 并复制报告文件，恢复到另一个独立 MySQL，账户、合同列表和报告回读通过，HTML 摘要一致，游客仍返回 404。首次导入漏传 Windows MySQL 客户端的二进制模式参数，记录失败后按 UTF-8 和二进制模式完成复验。 [最终收据](evidence/W67/recovery-final.json) · [清理收据](evidence/W67/recovery-final-cleanup.json)
- **索引。** 未按准入筛选的首批 512 条候选均被来源条件拒绝，保留初次探针现象。以原算法筛得本机 512 条符合准入的民法典记录后，在临时目录完成原生冷建、自检和就绪查询。浏览器业务副本使用 3 条明确标记的合成法规。当前机器这一轮的完整法规冷启动耗时与候选准确率未做复测。 [索引和场景](evidence/W67/admitted-index-and-scenarios.json)
- **实际 HTTP。** 最终 16 组用例中 15 组通过，1 组观测到 P1-02 的历史回看问题。无效扩展名、空文件、损坏 PDF、超限及未启用 OCR 的扫描输入分别返回 415、422、422、413、422。早期探针中的扩展名期望、合成 PDF 编码、方向评测 JSON 形状已按产品契约修正并复验。 [最终用例](evidence/W67/api-final.json) · [首轮记录](evidence/W67/api-first.json)
- **全量回归。** `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py` 实测 **1568 passed / 302 subtests / 0 failed**，537.34 秒。`scripts/w22_rule_gate.py` 为 `strict_admission PASS`，`scripts/w13_verify_numbers.py --format json` 为 43 项、匹配 41、差异 0、撤回 2。三项退出码均为 0。 [全量收据](evidence/W67/current-gates.json) · [pytest 日志](evidence/W67/current-pytest.log) · [规则](evidence/W67/current-rule.json) · [数字](evidence/W67/current-numbers.log)

正式库连接与写入、真实云模型调用、真实 SMTP 投递均为 0。方向三个字段的准确率仍为 `null`。自然跨日常驻、全新机器安装、真人大规模评测和生产数据长期负载仍待验。工作区保持本轮原有产品代码，验收应用、独占库和临时目录已清理。 [应用清理](evidence/W67/audit-app/app-cleanup.json) · [源码指纹与清理](evidence/W67/audit-app/app-process.json) · [18 张截图索引](evidence/W67/contact-sheet.jpg)
