# W37 接入口与复现约定

本轮只新增人工 CSV 接入口与离线统计，不改既有 `src/`、W32 脚本、评测证据和输入 CSV。不访问模型 API、不建索引、不补人工事实。

默认运行（本轮均由同目录 `runner.py` 包装执行并留存 stdout、命令、网络拦截及资源收据）：

```powershell
.venv\Scripts\python.exe -B scripts/w37_direction_human_eval.py
.venv\Scripts\python.exe -B scripts/w37_direction_human_eval.py --report
```

`--labels-dir` 指向 CSV 所在目录；默认读取 `labels/` 的三份输入。文件身份只由显式列名识别：`*_r1` 是第一人、`*_r2` 是第二人、`human_*` 是仲裁目标。也可在另一个输入目录放一份同时包含两组判定列及 `adjudicated_*` 的 CSV。不得把合并格式与分离格式混放。各份输入必须有相同且不重复的三元键集合；每个键必须唯一绑定 W32 配对输入与回放 item。键错误、重复、列组残缺、内容上下文不符均返回非零，并写错误收据。CSV 记录号和物理起止行号同时保存，以支持包含换行的条款。

`R1_MAP`、`R2_MAP`、`ADJUDICATED_MAP` 和 `HUMAN_MAP` 均是代码中的显式映射。两位标注人的值始终分别读取，不相互补齐，也不从 `model_*` 或 CCL 填入。每字段按以下顺序处理：两人相同直接采纳；恰一方“不确定”采纳确定方并标记 `[resolved_by_uncertain]`；两人确定且冲突时等待人工，仅可采纳输入中已由人填写的 `adjudicated_*`；任一方空白保持 pending。所有 CSV 只读，自动采纳结果写入新的 JSON，不回写仲裁目标 CSV。`human_*` 原值保留审计，但不能绕过上述规则。

非法枚举会记录来源文件、列、记录号和物理行号，整行退出所有指标分母。其余合法行逐字段统计：`human_reviewed` 是至少一个字段有已采纳判定的候选行数，`fully_human_reviewed` 是三个字段都有判定的行数；各字段 `judged_pairs` 只统计自己的已采纳判定。一个字段缺失不使其他已填写字段失去记录，行分类优先级为 invalid、needs_manual、pending_label、adopted，字段状态另存。每字段一致率只用两人都填写该字段的合法行；确定且冲突数量另列。准确率分母为零时保存 null 和 `pending_human_labels`，不写成零。

模型覆盖率使用给定范围内全部回放候选数作为分母，不确定率与其互补；二者均不是准确率。将来人工表填完而模型仍未录制时，可复现比较的是给定降级回放输出，不能宣称已验证服务商模型的语义效果。当前所有真实人工判定仍为空，47 行均 pending。

192 条样本使用深拷贝，只更新 `human_baseline`，其他字段值逐字保留。空白标注时连原有七个 null 槽位也保持原样。若同一样本有多个候选，不能用后一个候选覆盖前一个：标量字段保持 null，各候选的判定、来源、状态在 `human_baseline.adjudication.items` 中分别保存，统计始终按三元键进行。

CCL 对照独立读取本地上游 train/dev/test。condition 和 direction 按任务书给定三类映射；obligor 只比较上游两角色的低/中/高风险，较高方映射为甲方或乙方，平局或未知为不确定。整体分数不是角色，不用它猜主体。该文件明确标记 `not_a_human_baseline`、`do_not_report_as_accuracy`，不与 W32 或人工表 join。它是粗略映射，不能作为三字段真实人工标注。

复现运行把相同输入输出到新目录 `reproduce/`。样本、join 和 CCL 文件逐字节比较；评测收据只排除实际执行耗时 `seconds` 后比较规范 JSON，不宣称两次耗时相同。单元测试使用显式标为合成的临时样本，只验证接入口规则，不进入正式人工指标。

W37 G3 的原字面基线与 W36 已授权改动存在冲突。用户已明确批准继承 `report_generator.py` 的 W36 哈希，详见 `baseline_resolution.json`。收据同时保留 W34c 原始差异，不能把本轮零变更写成原始 240 项完全相同；其余 239 项仍与 W34c 一致，`domain_tier.py` 单独校验。其余旧证据零增删改，三份 CSV 的工作区原始字节保持不变，提交时排除 CSV。CSV 工作区 CRLF 与原 Git blob 的换行差异早已存在，本轮不改其字节或索引。

本轮测试全部通过 nohup 启动，外部套接字由进程内网络护栏阻断，产品凭据从子进程环境移除；资源收据记录 Windows 监督进程及已观察到的子进程的 OS 生命周期峰值，不把各进程异步峰值相加冒充同时总工作集。所有原始 stdout/命令收据保留。最终归档摘要排除自身以避免自引用，归档提交号和该摘要自身 SHA 在最终回报给出。
