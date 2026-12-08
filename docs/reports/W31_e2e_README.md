# W31 真实端到端验收与重放

在仓库根目录执行一条命令（PowerShell）：

```powershell
cmd /d /c scripts\accept_w31.cmd
```

该命令使用项目现有`.venv\Scripts\python.exe -B`，新建`docs/reports/evidence/W31/e2e_<时间>-<随机值>/`，不会覆盖已有证据。需本机现有MySQL（默认`C:\Program Files\MySQL\MySQL Server 9.5\bin\mysqld.exe`）和Chrome（默认`C:\Program Files\Google\Chrome\Application\chrome.exe`），以及当前venv的PyMySQL、Playwright、FastAPI、uvicorn、Gradio、Chroma、科学计算依赖。实际版本写入每次checks.dependencies。Playwright是既有验收工具，不在产品requirements.txt中；本轮不安装新软件、不下载浏览器或模型，不用Docker、ffmpeg。

采用可重放的**截图序列+完整日志**。通过现有Playwright的`page.screenshot`只截自动化浏览器页面，逐步演示和验证真实上传、按钮、报告链接、确认框、下载链接与离线文件。没有使用录屏插件或抓取主人桌面；不声称交付mp4。重放命令会重建一个新物理MySQL和全新验收账户，重新执行相同步骤。需要保留现有候选快照和公开模板，路径由脚本检查。

## MySQL 隔离和启动

使用本机独占mysqld进程，不连接主实例。沿用W19的监听PID归属/父子PID/PID文件和`@@datadir/@@port`核对。每次在仓库外新临时目录新建物理datadir，选择两个独占回环端口（明确拒绝3306）。库名`contract_review`，账号`root@localhost`；随机密码仅存在本轮进程环境和内存，不写入仓库、命令参数、截图或日志，真实JWT同样只传进程环境。

启动顺序：

1. `mysqld --no-defaults --initialize-insecure --basedir=<已有MySQL> --datadir=<新目录> --console`，此阶段不对外监听。
2. `mysqld --no-defaults --datadir=<新目录> --bind-address=127.0.0.1 --port=<独占端口> --mysqlx=OFF --pid-file=<本轮文件> --console`；核对监听归属和SQL身份后，用参数化SQL给新实例root设置本轮随机密码。
3. 子进程显式传`CONTRACT_REVIEW_DB_HOST/PORT/USER/NAME/PASSWORD`及随机`CONTRACT_REVIEW_JWT_SECRET`，运行`.venv\Scripts\python.exe -B scripts\prepare_database.py`；它执行现有建库、业务及认证迁移。本轮库初始reviews为空，鲜库记录业务v1/认证v2并要求两种health都ready；v3是旧库前向升级编号，不能要求新建当前结构额外记录v3。不改业务schema。
4. `.venv\Scripts\python.exe -B scripts\w31_e2e_server.py --workspace <新.runtime/w31目录> --port <独占端口> --evidence <新证据目录>`：启动真实uvicorn与既有Gradio工作台，开启当前身份边界。它仅在隔离进程把审查日期固定2026-11-01，认证和系统时间保持真实；选择新增`prior_law`实验mode，不修改产品默认lexical。现有候选Chroma只复制校验，原生快照不冷重建。现有入口模块导入完后再设置隔离上传缓存，并在启动时逐挂载页面核验缓存属于本轮服务根；不放宽受控路径检查。新上传/报告写到本轮workspace。
5. 浏览器本轮新注册账户上传公开模板；SQL确认真实`users/contracts/reviews`记录，另一个浏览器身份访问HTML应404。
6. 最后以本轮workspace停止请求使uvicorn正常退出、写OS峰值；仅对本轮验证过的MySQL执行SHUTDOWN。不删新datadir或旧证据。3306只读取OS监听表，不发SQL、不改主实例。

后端socket connect/DNS仅放行loopback；浏览器路由拒绝外部域名；LLM/SMTP/OCR授权开关显式关闭，线下规则仍走真实图。数值计算线程设1控制验收内存，不改变向量或规则口径。

## UI 和离线HTML

真实页面顺序为资料库账户注册→上传审查→选择公开道路货物运输模板→解析并开始审查→本次结果入口→合规报告→确认导出→准备报告下载→下载离线HTML→断网打开文件→查看候选溯源。

产品报告页增加受同一身份校验保护的`GET /api/review/{id}/report.html`，继续支持Markdown。每次从已保存审查快照生成HTML，沿用W28/W29离线渲染及候选/时效提示，不重新审查、不调用模型。下载响应为attachment、no-store、nosniff和CSP `default-src 'none'`；不开放Gradio私有文件通道。普通默认用既有引用表，隔离验收显式用候选v3引用表；不更新原表。

公开模板归属见每次`source_attribution.json`（字节复制W30原归属声明），不得把它称为真实交易。验收不更改模板正文或风险规则来制造风险。

截图每一步的期望/实际独立列在checks.expected_actual，截图路径和SHA在checks.shots。报告及溯源使用可读的浏览器视口截图，完整HTML保留全部条款，避免超长网页截图的浏览器拼接失真。点击计时用浏览器按钮点击开始，直到报告页summary显示本次文件（包含结果卡截图与点击报告链接）；这是UI计时，与服务内部耗时、脚本总耗时分别记录，不混称。

每次`report.html`来自真实点击下载；`review.json`是当前身份HTTP读回结果；`requests.txt`只记请求方法/路径/状态/时间，不含Cookie、JWT、请求体或密码。`service.txt`、`mysql.txt`和checks.steps保留完整执行日志；原始失败标签保留。`server_memory.json`记录真实服务进程生命周期OS峰值。

离线浏览器使用`offline=True`，检查navigator_online=false、external_requests=0、resource_entries=0、active_resource_markup=0、trace_panels=实际候选出现数，并断言两条候选/时效提示均存在。候选条数从HTTP审查结果逐finding读取，不手填历史21。

## 截图中的数字来源

`00-metrics.png`是独立验收附页`evidence.html`，不会把评测细节塞进产品页面。它直接读取本轮六份`ranking/{gold,independent}_{lexical,prior,prior_law}/checks.json`的coverage、hit_at_3、mrr，以及`scoring_validation/checks.json`的真实全量回归summary；文件路径及SHA256随页写出。这里回归数标注为“评分改动后”，最终整轮回归另看final_validation，不把历史截图数字当新源码测试结果。

本轮选用[最终端到端证据](evidence/W31/e2e_20261112T194054-1a2aea08/checks.json)，[所有原始尝试](evidence/W31/e2e_index.json)保留失败与成功记录。该轮真实MySQL端口14540、服务14541，点击到报告8.639734秒，服务内部6.328秒；脚本内部64.006秒、外层命令64.926秒。断网检查0外部请求/0资源/0主动标记，navigator_online=false，21面板=21候选。服务工作集峰值733282304B、提交737619968B。完整12项回报与整轮最终回归见[W31报告](W31_report.md)。
