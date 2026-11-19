# W49 本机端到端复跑

2026-11-19，使用系统 Chrome 157.0.8103.79 对本机 Gradio 执行真实点击。独占 MySQL 9.5.0 库名为 `contract_review_e2e_e14df3c1c898d802`，库端口 14256，应用端口 14257。检索复用隔离复制的 r5 物理快照，审查日期固定为 2026-11-01。

## 实际验收范围

- 67e646e941ecec12898cad9e.pdf，22 页，13,692 个提取字符，13 个条款，模型调用 0 次。SHA-256 `2ee91408addfd74a259c3c815c5e0979dd3df94960237fd89537cedc6573785f`。
- 99e00c3082280c1a.pdf，11 页，6,517 个提取字符，17 个条款，模型调用 0 次。SHA-256 `473c2acbce2b16a55ad1aaa4bef9954b0c7b454f4dac0de72632d68ddf42a7b2`。
- 隔离库创建 11 张表，持久化 2 条审查、30 条规则结果及 1 个独占测试账户。注册后再次查库确认两条匿名记录仍属于匿名身份。完整表及行数见 [机器收据](rehearsal.json)。
- 方向标注 **skipped**。以 `deepseek-flash` 同时配置实际模型名和别名，隔离副本与项目默认缓存逐字一致。92 个候选对中，83 个未找到缓存，9 个未通过绑定校验。命中和非「不确定」条目均为 0，服务调用模型 0 次。
- 导出两种标准报告。Chrome 通过 `file://` 在线下断网环境打开 HTML，`navigator.onLine` 为 `false`。浏览器控制台错误、请求外部站点均为 0。
- 正式 `data/processed/laws.jsonl` SHA-256 前后均为 `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc`。正式索引目录的 51 个文件逐一匹配，文件名与 SHA-256 映射的规范化聚合为 `d95dcac2c55ecd9c9f3a6f43b0f28faba429fecb5b22f838b2711565706dd22c`。
- 默认方向缓存 21 份文件逐一匹配，聚合 SHA-256 `9d7b0a1bd382aea4713cabe94ab35f190fce4bdfa2500875406e2939b008df99`。本轮服务和 MySQL 进程退出，两端口无监听，独占 schema 经查询确认不存在，本次 E2E 临时根已删除。

## 下载件

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| [review.md](exports/review.md) | 100450 | `d352c20b2d30d398f36d3da41af32ce4831037e0ab4cf0a1428a9af0bff1208d` |
| [review.html](exports/review.html) | 145738 | `0456286812b352eace73fb97f07785c4334f2b93631cd440e9367b140f7213c7` |

## 截图和实测 URL

14 个真实点击步骤，13 张实际数据截图。URL 记录的是拍摄当时的隔离地址，服务已清理。页面中文证明由截图前的可见性和文字断言取得。

| 图 | 页面操作 | 可见断言 | URL | SHA-256 |
| --- | --- | --- | --- | --- |
| [01.png](screenshots/01.png) | 上传审查 公开工程合同 | 本次审查已返回 | `http://127.0.0.1:14257/ui/02-upload/` | `ffa4d943a1995b390ba3507a6d8c1180e27fcb4e1887f2db0fbb68e6c9379340` |
| [02.png](screenshots/02.png) | 打开第一份合同报告 | 抽取条款 | `http://127.0.0.1:14257/ui/05-report/?review_id=da47882a-43d0-408d-9d61-7ccaeeacedc4` | `a9858e9d1d1539af7866c011c59d8f14d8fecf94a88c90d54998bc1fb7194107` |
| [03.png](screenshots/03.png) | 打开本次协作记录 | 本次文件 | `http://127.0.0.1:14257/ui/04-collaboration/?review_id=da47882a-43d0-408d-9d61-7ccaeeacedc4` | `c69eceba97df9d934fd00dc2ea3a311064d365a5a2a3aac69745a1af0768a029` |
| [04.png](screenshots/04.png) | 展开本次运行事件 | 实际运行事件 | `http://127.0.0.1:14257/ui/04-collaboration/?review_id=da47882a-43d0-408d-9d61-7ccaeeacedc4` | `bc7a1110fc5cbb8b522c15cb7c543f919314430e0ba91f2ff361b0af259a120f` |
| [05.png](screenshots/05.png) | 上传审查 公开商务合同 | 本次审查已返回 | `http://127.0.0.1:14257/ui/02-upload/` | `af255f5895fcbc6dfe22399e9cb66342fd2480c65ffd45958449f804bdfea9ec` |
| [06.png](screenshots/06.png) | 查看商务合同报告 | 结果标识 | `http://127.0.0.1:14257/ui/05-report/?review_id=8c50925a-bda1-48b3-8888-757ee5889aa3` | `351822c1f629669f91db7bf9c0920ef6af7ba4aa8748593d431428466d3f47ce` |
| [07.png](screenshots/07.png) | 查看原始逐条规则 | 复核意见 | `http://127.0.0.1:14257/ui/05-report/?review_id=8c50925a-bda1-48b3-8888-757ee5889aa3` | `92c8d7b4e89d1243b99d3a5b6f42a1ad8f3525832f194f4d7cbafd7906c4512e` |
| [08.png](screenshots/08.png) | 查看实际规则信号 | 规则信号 | `http://127.0.0.1:14257/ui/05-report/?review_id=8c50925a-bda1-48b3-8888-757ee5889aa3` | `41baa14bb640fbea7ef7d2880b22d618ffcccb248a5ff63ab189b5f39ccf03a8` |
| [09.png](screenshots/09.png) | 打开完整报告正文 | 审查报告 | `http://127.0.0.1:14257/ui/05-report/?review_id=8c50925a-bda1-48b3-8888-757ee5889aa3` | `b3ad821ecebc06d4ee5c3e6a543230dc0495f712347ac0aac310169e2ac8b2a5` |
| [10.png](screenshots/10.png) | 从报告读取方向标注 | 全部不确定 | `http://127.0.0.1:14257/ui/05-report/?review_id=8c50925a-bda1-48b3-8888-757ee5889aa3` | `b3c69a8c731f17f0d21287a98b5f9aefbcb4115dd3f9083e940fe75c50d25384` |
| [11.png](screenshots/11.png) | 确认并生成双格式下载链接 | 下载离线 HTML 报告 | `http://127.0.0.1:14257/ui/05-report/?review_id=8c50925a-bda1-48b3-8888-757ee5889aa3` | `b65c479917169d7a614af928cc7534a7f784e6d7c31d8d7f0c3d072313cc2091` |
| [12.png](screenshots/12.png) | 断网阅读下载的 HTML | 报告 | `file:///D:/ZM/codex-w49-kff9ddmc/w49-e2e-gzk_semb/worker-evidence/exports/review.html` | `434d66cfa276f062c481b3df8141ef1c433796fcf3fe48590d7375cb033860bb` |
| [13.png](screenshots/13.png) | 提交测试账户注册 | 账户维护 | `http://127.0.0.1:14257/account` | `676505c4a49ef452dc7d463940848b108d3d990c93e6939952e02714c18fbc8c` |

## 重跑和边界

选用新的输出目录，端口可由系统分配，也可通过 `--db-port` 与 `--app-port` 指定。用 `--contract-first` 和 `--contract-demo` 替换公开 PDF 时，结果和缓存匹配取决于输入。

```powershell
$w49Output = Join-Path ([IO.Path]::GetTempPath()) ("w49-evidence-" + [guid]::NewGuid().ToString("N"))
& .\.venv\Scripts\python.exe -B scripts\w49_e2e_recheck.py --output $w49Output
```

启动和截图有重试。原文页自动化曾等待不到实际内容，最终通过本次报告的协作链接核对规则链路。另有一次额外认领探针在账户页查找了工作台专用侧栏，终止于该探针。本次验收含注册与匿名边界，原文页稳定性、认领、OCR 和长期调度均未纳入。上传按钮改为在实际文件名出现后点击，早期加载中截图未计入交付。

回归使用开工时工作树的隔离副本，将 W49 新代码和测试放入收尾副本。退出状态、用时和数字门禁见 [机器收据](rehearsal.json)。开工前已有文件保留原样。完整本轮路径及哈希见 [文件清单](file_manifest.json)。
