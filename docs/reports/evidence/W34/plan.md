# W34 执行与冻结边界

执行日：2026-11-15（Asia/Shanghai）。以本轮实跑为准；起点 HEAD 记录于 start.json。当前 HEAD 相较 W33 归档仅增加文档，已有 W35/W36 指令不执行。

1. 先以 W33 boundaries.json 的 protected_after 核验 240 份文件，并封存原 src、tests、W28—W33 证据、整个 .runtime/w29、既有脚本和指定配置。所有旧文件只读。
2. 用独立 W34 适配器实跑 before lexical、prior_law，两套均跑 gold 与独立集。pytest 与 number_gate 通过 nohup 后台独立落盘。原始门禁数值、gold 和代码验证函数不变。
3. 先实现书名号生成器，再实现 S4 生成器。S0/S1/S2/S3 保留 r5 全部原始行及旧选取收据，不重新改变历史入库决定；S4 只读候选记录标题、规则字段与既有 eligible_law。规则 entries 仅在选取结果冻结后比较。
4. 新增别名仅处理每个新语料标题中的《》和〈〉，保留旧表全部字段、实体和变体；禁止前缀归一。新表不覆盖 W28，旧 bench 默认值不改。
5. 新语料固定写 .runtime/w34/narrow-20261114-v1/；输入文件分片不超过 20000 行，原生构建 batch=64。先确定性四分之一试跑，通过后完整构建，不裁样、不激活、不写正式库。
6. 唯一门槛放宽为 candidate_rows 与 index_below 两处 30000→50000，批准依据为任务书 §3.3。保留原所有其它数值门槛，并增加 G1；G2 为目标而非一票否决。
7. 选取、别名及两份生成器的 SHA 冻结后才做 after 和独立集缺口诊断。覆盖做旧库/新库 × 旧别名/新别名四格，隔离 S4 与括号效应。独立集从不回流到选取/别名逻辑。
8. 非评测对照为 cases.jsonl 的 S1 正文引文，另复算旧 W29 citation title coverage 以核验原入库门槛。S1 曾参与旧入库，故只称 sanity check。
9. 书名号新表改变身份摘要，W28 CLI 会因此拒绝直接复用旧表身份。W34 适配器保留新旧身份，并调用原 compare 的完全相同数值门槛；原基线文件、默认行为、期望与标注均不改。
10. 测试补在本目录 verification.py，原 tests 全部不改。正式前后回归与最后报告分别保存命令、源码摘要、原始日志、退出码、Windows 工作集峰值和网络审计。

外网与模型调用均禁止。actual_model=null、human_reviewed=0。coverage 增加只说明按缺口诊断后制定的域规则补全了语料，不能说明泛化能力提高。完成 W34 后提交，不 push，不开始下一轮，不纳入 collector 等用户未跟踪材料。
