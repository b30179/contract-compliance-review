# W42证据入口

- `start.json`：任何测试/建库前采集的原始字节与元数据快照，不覆盖。
- `boundaries.json`：全部240成员分层。164份跟踪SHA严格不变；76份既有本地产物仅比较存在性、大小、mtime，历史G3失败对象原样保留。
- `before/pytest`、`after/pytest`：指定组合回归原始stdout、退出码、源码绑定与Windows OS峰值；一次只跑一个大任务。
- `protection-tests`：真实临时Git夹具验证单字节变更拒绝、局部元数据变更报告、成员不丢失。
- `input_inventory.json`：原始JSONL通过原`_snapshot`计数，没有预过滤样本。
- `native_bindings.json`：两次真实新建索引的本机原始收据路径及SHA。**不包含原始建库产物、stdout或完整资源收据**；这些仅留`.runtime/w42/native/default`和`r5`，不入commit。
- `document_changes.json`：两份授权文档改动前后行号和原文，`documents_before.json`保留本轮开工文本。
- `checks.json`、`differences.json`、`git_integrity.json`：G1–G7、D1–D8、只读fsck与pack实测。
- `final_manifest.json`：交付文件原始字节清单（不包含自身）。

失败记录不删除：首次`input-inventory-job`中Chroma默认Settings试图打开原`.env`，防护在读取内容前拒绝；修正只作用于本轮进程的dotenv设置，`input-inventory-job-r2`为后续复验。原配置和生产源码均不变，未读取环境文件值。

使用现有`.venv\Scripts\python.exe -B`，不安装依赖、不联网、不调用模型。`runner.py`使用后台nohup与Windows进程监控；pytest必须在外部物理验证副本运行，新原生索引必须在新`.runtime/w42`目录运行。不能覆盖既有证据或现有索引。验证期间refs不变的比较在最终授权普通提交之前完成；提交之后main/HEAD会正常前移。

报告见`docs/reports/W42_report.md`，完整复跑命令和指标按任务书十条排列。提交后停手，不push、不开始下一轮。
