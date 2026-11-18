# W44 登录注册与真 MySQL 走查

验证副本由开工 HEAD `dabefd5305d7cb6fdc04c0342184660b9b6611f1` 导出。回报时 HEAD 为 `3ae0da867903c940c45c391d96333f318e957a1a`，期间的独立提交仅添加 W45 指令文件。G1–G8 全部通过。

## 1. 改动文件

| 文件 | 用途 |
| --- | --- |
| `src/ui/app.py` | 接入共享身份条，保留 Gradio 页架构。 |
| `src/ui/workspace.py` | 分隔账户与匿名认领，沿用 account／claim ID，身份更新后刷新本人资料与认领控件。 |
| `src/ui/account_bar.py` | 共享身份条、同源异步表单与账户维护控件，读取现有 Cookie 会话。 |
| `src/api/account.py` | 将共享控件并入独立 /account，保留 /account/security 别名与原维护接口。 |
| `scripts/w44_e2e_walkthrough.py` | W31 生命周期走查，记录真实点击、双格式下载、MySQL 归属和截图。 |
| `scripts/w44_e2e_server.py` | 将既有隔离 MySQL 工厂与真实 uvicorn、Gradio 和明确来源的 r5 物理副本连接。 |
| `tests/test_w44_auth_ui.py` | 验证独立别名、原有 Cookie JSON 入口及 Gradio 账户／认领契约。 |
| `docs/reports/W44_report.md` | 记录本轮 12 项回报。 |
| `docs/reports/evidence/W44/**` | 保存回归、保护面、各次 MySQL/Chrome 走查与截图。逐文件用途见 checks.json 的 paths_reasons。 |

## 2. 回归

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
```

| 运行 | pytest 完整末行 | 退出码 | 原始日志 |
| --- | --- | ---: | --- |
| 开工组合 | 1427 passed, 268 subtests passed in 447.69s (0:07:27) | 0 | [baseline-combined.txt](evidence/W44/pytest/baseline-combined.txt) |
| 改后组合 | 1430 passed, 268 subtests passed in 271.46s (0:04:31) | 0 | [after-combined.txt](evidence/W44/pytest/after-combined.txt) |
| 账户定向 | 12 passed in 33.06s | 0 | [focused.txt](evidence/W44/pytest/focused.txt) |

复用 W42 的 Windows 隔离副本和 nohup 后台监督。pytest 夹具与真库走查分开顺序执行。单进程最高峰值工作集 732,381,184 B。

## 3. number_gate

运行 `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json`。总计 43 项，匹配 41，不匹配 0，撤回 2。
[门禁原始 JSON](evidence/W44/number_gate.json)

## 4. 分层保护

164/164 份跟踪文件匹配 W42 批准字节。76 份本地产物逐项核对存在、字节数和 mtime，差异 0 项。未发生差异的成员 `caused_by_w44=false`。W42 留档与本轮开工时的元数据差异 0 项。保留 240/240 个成员。
[76 项前后清单与 SHA-256](evidence/W44/boundaries.json)

## 5. 冻结面和 W43 继承

| 对象 | 实查 SHA-256 | 匹配 |
| --- | --- | --- |
| `scripts/w32_direction_bench.py` | `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248` | True |
| `scripts/w32_direction_cache.py` | `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463` | True |
| `scripts/w37_direction_human_eval.py` | `98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207` | True |
| `tests/test_w37_direction_human_eval.py` | `34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03` | True |
| `docs/reports/evidence/W32/` | `a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f` | True |
| `docs/reports/evidence/W32/cache_replay/` | `77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433` | True |

`src/services/direction.py` 继承例外，来源提交 `dabefd5305d7cb6fdc04c0342184660b9b6611f1`。W43 改前 `4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3`，改后 `01bb5240e1da4f02ef1d2efa0db9081a2f1f22f3646054f1bbb346fd4d4aa086`。W44 工作区 SHA 与该提交一致。

## 6. 最终入口与交互

| 入口 | 源码位置 |
| --- | --- |
| 右上角身份条 | `src/ui/app.py:351` |
| 共享账户表单与维护入口 | `src/ui/account_bar.py:211` |
| 资料库账户页签 | `src/ui/workspace.py:768` |
| 资料库认领页签 | `src/ui/workspace.py:771` |
| 独立账户页与旧 /account/security | `src/api/account.py:53` |

1. 游客从顶部「登录 / 注册」进入独立账户页，或从资料库的「账户」页签操作。
2. 注册成功后原页显示登录名。退出后同一文档显示游客，可在同页重新登录。
3. 登录后从资料库打开「认领匿名记录」，勾选当前浏览器记录并确认。合同列表显示本次报告。
4. 资料库原页退出后更新列表，重新登录恢复本人记录。邮箱验证和找回密码入口可见，旧安全链接可继续使用。

资料库沿用 id=account 和 id=claim，现有 Gradio 配置标签保留识别兼容，Chrome 的可访问页签名为「账户」。原表单接口和旧 /account/security 路由均可用。

## 7. 真实 Chrome 和 MySQL 收据

[完整收据](evidence/W44/e2e_20261118T192929-4fb9bfc5/checks.json) 记录新数据目录、schema `contract_review_e2e_a3792a9434d5290a`、db_port `7399`、app_port `7400`、MySQL `9.5.0`、Chrome `157.0.8103.79`。
Playwright Node 驱动 SHA-256 `d14ba95cdce1ef7dc9ad3ac74949ca5db38b27378ee30f30a23cf26f9e875a11`。Chrome 程序 SHA-256 `a527591d96df1f30bdabf5599d257b8b80c83d90c405ff997ddbc202ba5e9ada`。
使用既有 r5 物理副本 `32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762`，日期 `2026-11-01`，实测索引条数 23784。检索副本来源、复用状态与当前独占真库的来源分别记录。
实际解析 7 条，候选出现 21 次。方向层 21/21 对均回退不确定，W43 提示词改变后尚无新录制。使用本地 Chrome 打开带溯源的离线 HTML，实际 navigator.onLine 为 false。

| 下载 | 字节数 | SHA-256 |
| --- | ---: | --- |
| .md | 22436 | `fa9dca1c52ebb8dab92444a66f0df464579a32c0caf0a549b356c66210609873` |
| .html | 46310 | `654e365d5fdb8f0c3d17d075cc05415f9037bd8579b133545b2b6a88b5444d40` |

| 截图 | SHA-256 |
| --- | --- |
| [00-guest-upload.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/00-guest-upload.png) | `26a10abc257f5504ead6240573b40f56b1e2ac51b06a3998e46659ea4633a218` |
| [01-parsed-reviewed.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/01-parsed-reviewed.png) | `23172321c28212ff9a9cac97b46dbdf693b0e3d620606f1bd7fc5991476dc6bb` |
| [02-report.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/02-report.png) | `ba0814bdcf1961fcc399a71eca11d8e5d8538515509d9272409940fb62d3f60d` |
| [03-direction-fallback.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/03-direction-fallback.png) | `c7aa20138bb307ac72ecef59077c482fc835acdf23d9455dbfc8926e646060a6` |
| [04-download-links.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/04-download-links.png) | `91e3050b015e6d91d8b4c7cf331926139603122190b1c804fa76513f6558255d` |
| [05-account-entry.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/05-account-entry.png) | `8270ceee65db6f9a6eee742a3b335f352a8c2e0845575bd5b756f4673c99fa19` |
| [06-registered.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/06-registered.png) | `984e429d1a6c97e2a36d19e60195ec276c862539ac24af261c40e1b3c2f8ce92` |
| [07-account-logged-out.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/07-account-logged-out.png) | `54a34a6af06efa6f49f9c0edfd0818a1e6b252c650d325d0a35df61ae91ef8d9` |
| [08-account-logged-in.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/08-account-logged-in.png) | `707e4d7fd155a7157a96e3c01ffeb68be376edbfc9c95bb15da28c27d692eaf4` |
| [09-library-account.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/09-library-account.png) | `4f4bb43f64d0673cdb48b83b7f45654ab07672387ca7cdc4c9816e962d5c8380` |
| [10-claimed.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/10-claimed.png) | `c28609d07075a1240896941a62d87e855a7f32c60f8e2293187118eac805f729` |
| [11-private-library.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/11-private-library.png) | `60ae2d87e3f4494177d2fa3efec394184838f23a65538fb3c233ba33743a0c9f` |
| [12-library-logged-out.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/12-library-logged-out.png) | `cacd1829388ee0f1e2723e53a9f0156f7f7e665736360206e43e2fea82261c0b` |
| [13-library-logged-in.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/13-library-logged-in.png) | `561534e509009299ed1e6162cb6034c3131be7d5dd67bc02dc7ea6740acb432b` |
| [14-account-alias.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/14-account-alias.png) | `528198d5b15c4a1be3b3aea899912ba865557a627c946195db3784d21f24f2a4` |
| [15-offline-html.png](evidence/W44/e2e_20261118T192929-4fb9bfc5/15-offline-html.png) | `cd1c79aa1440bd3d33e98a521102cae2ec2896e8fc4bd31ffeda0802652ab3ef` |

真点击、访问状态与文档连续性见步骤收据、browser-requests.txt、browser-navigation.txt 和 service.txt。离线核验以步骤最终状态 ok 为准，原始 offline 字段保存的是步骤内快照。

## 8. 失败与修复

| 次数 | 结果与处理 |
| --- | --- |
| [e2e-attempt1](evidence/W44/e2e_20261118T191238-982c396d/checks.json) | 加了 --skip-name-resolve 后，回环 TCP 不匹配初始化的 root@localhost，MySQL 虽已监听，客户端仍收到 1130。去掉该选项，恢复 W31 已验证的回环启动方式。 |
| [e2e-attempt2](evidence/W44/e2e_20261118T191427-e0be67c4/checks.json) | 生产环境工厂只接受固定库名 contract_review，迁移脚本按设计拒绝随机名。改用既有 Database.for_mysql_isolated() 和 contract_review_e2e_ 前缀，迁移与 server 都使用真实隔离库。 |
| [e2e-attempt3](evidence/W44/e2e_20261118T191741-3607cff7/checks.json) | 退出请求服务端返回 303，Playwright 未发出手动重定向的 response 事件。以浏览器 POST、服务访问日志 303、游客身份和原文档连续性组合验收。 |
| [e2e-attempt4](evidence/W44/e2e_20261118T192111-f66c5a3a/checks.json) | 走查用上传文件名等待资料库条目，实际展示的是解析后的合同标题。用本次 review_id 对应的报告链接核对显示、移除和恢复。 |
| [e2e-attempt5](evidence/W44/e2e_20261118T192404-3273f742/checks.json) | 断网 Chrome 已打开下载原件，复用的检查器再开一层同步 Playwright，被运行时拒绝。把相同的双提示、溯源数量及资源检查放进已有的离线上下文。 |
| [e2e-attempt6](evidence/W44/e2e_20261118T192929-4fb9bfc5/checks.json) | 完整真实走查成功，两个独占端口均已释放。 |

## 9. 外部和供应商调用

`external_requests=0`、`provider_response_calls=0`、`actual_model=null`。Python 进程阻止外部连接和读取原始 .env，Chrome 请求限制在本轮回环服务。审查结果也记录模型尝试 0 次。

## 10. 授权范围

`unauthorized_paths=[]`，`forbidden_additions=[]`。按 §9 保留工作区交付，未暂存、未 commit、未 push。

## 11. §0.3 差异表

| 编号 | 指令 | 实读 | 处理 |
| --- | --- | --- | --- |
| D1 | 回归 1413/268/0 | 1427 passed, 268 subtests passed in 447.69s (0:07:27) | 开工 HEAD 已含 W43 增加的 14 个用例，本轮继续用同一组合命令。 |
| D2 | 旧界面无身份条，账户和认领混在一个页签，独立页仅维护 | W40 已有身份条、独立页和分开的 account／claim。原生表单成功后跳转，身份条仅加载或聚焦时读取。 | 沿用可核验原件。 |
| D3 | 上次真 MySQL + Chrome 是 W31 | W40 有独占真 MySQL 的成功收据，重查 10 张截图 SHA-256 全匹配。 | 沿用可核验原件。 |
| D4 | 85 个唯一响应在 561 对中命中 156 | 按旧摘要复算 156/561，当前 W43 摘要命中 0。人工复核仍为 0，三字段 null/pending。 | 记录当前离线回退，未做重新录制或 W38。 |
| D5 | 不重建索引，旧索引不能冒充新环境 | 新 MySQL 数据目录、端口、随机 schema 与真实当前代码，使用明确标注的现有 r5 物理副本。 | 端到端日期沿用 W31 的 2026-11-01。r5 既有检索位次从冻结逐对证据独立复算，见 baseline.json。 |
| D6 | §8 模板写提交，§9 硬边界写不 commit | 按 §9 执行，W44 工作区交付，未 commit。工作期间有独立提交，仅新增 W45 指令文档。 | 测试副本的源文件 SHA 与 W44 交付一致，独立提交不计入 W44。 |

r5 同分母从原始个别位次复算。gold 22/46，MRR 0.4157608695652173。独立集 62/66，MRR 0.8868686868686869。

## 12. 门禁和未验证事项

| 门禁 | 结果 |
| --- | --- |
| G1 | 通过 |
| G2 | 通过 |
| G3 | 通过 |
| G4 | 通过 |
| G5 | 通过 |
| G6 | 通过 |
| G7 | 通过 |
| G8 | 通过 |

未达项 `[]`。方向层 `human_reviewed=0`，三字段 `accuracy=null`/`pending_human_labels`。外部邮件投递和真实模型重新录制未验证。本轮无须用户提供凭据。
