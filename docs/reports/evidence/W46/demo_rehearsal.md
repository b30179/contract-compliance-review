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
| 上传真实合同 | ok | 20.279 | 3 | [upload](demo_scenes/01_upload.json) |
| 分层展示报告 | ok | 0.36 | 2 | [layers](demo_scenes/02_layers.json) |
| 逐候选溯源与断网阅读 | ok | 1.711 | 3 | [trace](demo_scenes/03_trace.json) |
| 多 Agent 执行留痕 | ok | 2.255 | 2 | [agents](demo_scenes/04_agents.json) |
| 方向判断三字段 | ok | 2.736 | 2 | [direction](demo_scenes/05_direction.json) |
| 扫描件 OCR | failed | 1.149 | 3 | [ocr](demo_scenes/06_ocr.json) |
| 个人库、版本对比和履约 | ok | 23.896 | 3 | [library](demo_scenes/07_library.json) |
| 效果与边界 | ok | 0.447 | 2 | [evidence](demo_scenes/08_evidence.json) |

## 风险与处置

- 扫描件 OCR。指定原件的 10 页走产品文字层，实际 OCR 页数为 0。需另提供有图像页的同源原件。 核对本地 OCR 模型，保留未准备、超时或版面降级结果。

履约展示按可用日期与通知记录呈现。版本对比只使用实际保存的两次审查。真实邮件与长期调度未纳入本场演练。
