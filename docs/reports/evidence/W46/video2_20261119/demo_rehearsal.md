# W46 演示演练

录屏预算为 20 分钟，各镜头实跑秒数另列。

## 录前检查

- MySQL 程序可用 True，独占实例就绪 True。
- r5 快照文件就绪 True，实跑复用 True。
- 指定合同在位 True，指定扫描件在位 True。
- W45 缓存实读 26 条记录。Chrome 断网验证 {'navigator_online': False, 'external_requests': 0, 'resource_entries': 0, 'trace_panels': 92}。
- 现场录屏需保留未知、OCR 降级和无日期状态。应用业务交互走本机回环，离线 HTML 在真实断网视图打开。

| 镜头 | 结果 | 实跑秒 | 录屏预算分钟 | 证据 |
| --- | --- | ---: | ---: | --- |
| 上传真实合同 | ok | 30.137 | 3 | [upload](demo_scenes/01_upload.json) |
| 分层展示报告 | ok | 2.17 | 2 | [layers](demo_scenes/02_layers.json) |
| 逐候选溯源与断网阅读 | ok | 3.052 | 3 | [trace](demo_scenes/03_trace.json) |
| 多 Agent 执行留痕 | ok | 3.085 | 2 | [agents](demo_scenes/04_agents.json) |
| 方向判断三字段 | ok | 6.861 | 2 | [direction](demo_scenes/05_direction.json) |
| 扫描件 OCR | ok | 44.578 | 3 | [ocr](demo_scenes/06_ocr.json) |
| 个人库、版本对比和履约 | ok | 28.264 | 3 | [library](demo_scenes/07_library.json) |
| 效果与边界 | ok | 0.471 | 2 | [evidence](demo_scenes/08_evidence.json) |
| 工作台总览 | ok | 3.605 | 1 | [dashboard](demo_scenes/09_dashboard.json) |
| 上传审查 | ok | 3.387 | 1 | [upload](demo_scenes/10_upload.json) |
| 审查原文 | ok | 11.026 | 1 | [review](demo_scenes/11_review.json) |
| 协作审查 | ok | 3.523 | 1 | [collaboration](demo_scenes/12_collaboration.json) |
| 合规报告 | ok | 3.961 | 1 | [report](demo_scenes/13_report.json) |
| 版本对比 | ok | 3.346 | 1 | [version-diff](demo_scenes/14_version-diff.json) |
| 审查统计 | ok | 3.506 | 1 | [analytics](demo_scenes/15_analytics.json) |
| 合同资料库 | ok | 3.851 | 1 | [auth-library](demo_scenes/16_auth-library.json) |
| 履约提醒 | ok | 3.321 | 1 | [obligation](demo_scenes/17_obligation.json) |
| 人工复核 | ok | 3.307 | 1 | [human-review](demo_scenes/18_human-review.json) |

## 风险与处置


履约展示按可用日期与通知记录呈现。版本对比只使用实际保存的两次审查。真实邮件与长期调度未纳入本场演练。
