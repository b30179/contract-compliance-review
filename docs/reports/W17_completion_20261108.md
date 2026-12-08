# W17 完整回报（2026-11-08）

本报告按任务书§7八条组织。执行顺序G1→G2→G3，每项一笔W17提交，不push。所有数字取本轮原始输出，不把自动化或合成夹具结果当成人工法律复核。

## 1. 基线B实测数字与日志

开工HEAD为6d8ce714e4fa0994830c85d368657871f46dffad，工作区干净。它比任务书指向的1c8096b多一笔仅新增W17指令的提交，产品代码相同；未回退或改写历史。

命令：`.venv/Scripts/python.exe -B -m pytest -q`。实际输出：`841 passed, 261 subtests passed in 324.00s (0:05:24)`；failed=0、exit_code=0，wall=335.693秒。记录时间 `2026-11-08T17:07:46.176234+08:00`，log_sha256 `638905e7cf98d3f26d22e5ddf22c6a3cb69fbcc2305c8eb64f17433e46fca524`。本轮基线通过数841；不沿用Yuki历史252.87秒作为本机耗时，也不据耗时差异改门槛。

[基线收据](evidence/W17/baseline_20261108/checks.json) / [完整日志](evidence/W17/baseline_20261108/pytest.txt)。

## 2. G1三份真实PDF与判据前后对照

| 样本 | 页 | 改前 | 改后 | 改后criterion |
| --- | ---: | --- | --- | --- |
| 买卖模板67c0297b41ecec12898c8e99.pdf | 1 | true | true | critical_fields_unfilled |
| 施工反例67e646e941ecec12898cad9e.pdf | 22 | false | false | not_mostly_blank |
| 租赁模板67c02aff41ecec12898c8ed3.pdf | 1 | false | true | critical_fields_unfilled |

method为template_blank_input_sufficiency_v2/types_and_document_labels，给出类型词表、核心空字段和文档自身标签统计。词表覆盖指令所列11类，当事人／金额／期限逐类定义；不改变六场景业务分类。保留原核心分支≥4种空字段、≥3种空核心、至多1种已填核心、留白率≥80%；新增独立blank_density_mostly分支为文档自身标签≥6、留白率≥60%、实质非空白字符／全文字符≤40%。新增判据不进入RULES，不改变既有合规或OCR门槛。

买卖标签留白35/39，施工20/121，租赁32/38。租赁命中出租人、承租人、合同编号、期限。独立未知标签用例命中blank_density_mostly；三份指定PDF的最终路径如上，不强行把租赁说成密度分支命中。施工false仅表示未命中主要空白保护，不是合同安全、已签或已填完整的证明。

租赁的真实图执行确认compliance skipped、risk_score=null，原报告提示及UI提示自然生效。新G1测试18项；组合定向42 passed，22.73秒，退出0。[G1报告](W17_G1_模板类型判据_20261108.md)、[before](evidence/W17/template_blank_types_20261108/before.json)、[after](evidence/W17/template_blank_types_20261108/after.json)。保留原空格后提取字符数分别2440/13671/2357，按实际提取口径记录，源PDF与文本SHA前后相同，未提交原文。

## 3. G2台账写入、读回与导出

由HumanReviewStore管理data/eval/w17_llm_adoptions.jsonl，独立于固定版本差异人工CSV，不改其字段或计分。记录样本／条款ID、建议摘要、脱敏证据、实际响应模型、关联审查时间、本次动作UTC、采纳／不采纳、脱敏登录账户标识、原文偏移与摘要，以及previous_record_id。没有把配置模型或不存在的供应商生成时刻编进记录。

写入只接受客户端建议ID与动作，服务端重建证据并检查当前审查归属、登录身份、LLM启用与既有授权条件；没有配key或发模型请求。同一选择幂等，不同选择追加；跨进程锁保证不覆盖。坏行逐条降级、原字节保留，读取与导出可继续。

定向输出36 passed /21 subtests /0 failed，31.06秒，退出0；新测试15项。含12条线程并发、3个独立进程并发、脱敏、公式防护、重读导出、坏行及表／列／迁移记录不变。[定向收据](evidence/W17/adoption_log_20261108/targeted_checks.json)。

关闭状态的真实HTTP入口返回403，code=llm_adoption_disabled；adoption_file_exists=false、human_gold_file_exists=false、model_requests=0。[关闭验证](evidence/W17/adoption_log_20261108/disabled/checks.json)。关闭时不把旧sessionStorage预览自动写入台账；已有历史可只读回看和导出。

浏览器合成夹具实际点击采纳、不采纳产生2条记录，关掉首个浏览器会话后新会话读回2条，实际下载ZIP内的JSON/CSV完整且脱敏，服务端金标准CSV未写、模型请求0，探针退出0且服务停止。模型名synthetic-model-not-real-call是夹具标识，不是真模型响应。真实产品配置保持关闭，生产采纳文件不存在。[浏览器收据](evidence/W17/adoption_log_20261108/browser_native/checks.json)、[实际导出JSON](evidence/W17/adoption_log_20261108/browser_native/export.json)、[CSV](evidence/W17/adoption_log_20261108/browser_native/export.csv)。

页面回看／刷新建议动作，导出复用原人工工作台的annotation_zip与Data-URL交付；原HTTP ZIP接口也可只读使用。前四次原生附件下载失败均保留，不用HTTP200代替浏览器下载结论。[G2报告](W17_G2_建议采纳台账_20261108.md)含失败细目。

实际生产台账只读核对为28组／30条、完整复核0组／0条、metrics=null。采纳动作不等于人工已复核，human_review_completed=false，不能计入人工金标准。[生产只读统计](evidence/W17/adoption_log_20261108/production_readonly.json)。

## 4. G3说明书与答辩材料路径及行数

| 生效文件 | 改动与位置 |
| --- | --- |
| D:/Yuki/projects/毕设-说明书-第6章-系统测试-初稿-2026-11-05.md | 新增47行，284→331；6.12从279行、6.13从308行开始 |
| D:/Yuki/projects/毕设-演示与答辩视频脚本-2026-11-06.md | 新增3行，151→154；镜4a在35行、口播在72行 |
| docs/reports/W17_说明书第6章增补_20261108.md | 仓库新增50行，两个可合稿小节与来源说明 |
| docs/reports/W17_答辩脚本增补_20261108.md | 仓库新增17行，新增镜头、口播和录制提示 |

已写明输入充分性判据、三份真实PDF结论、未覆盖实体条款与null风险；提醒三种状态、SMTP接受非投递、脱敏失败原因和不自动重试。原章节与镜头没有删除；移除本次插入内容可逐字节还原外部原稿。首次镜头锚点过宽的问题已修正，v1保留、v2生效。

[G3报告](W17_G3_文档回写_20261108.md)、[生效SHA／行数](evidence/W17/document_sync_v2_20261108/checks.json)、[新增差异](evidence/W17/document_sync_v2_20261108/text_changes.patch)。G3没有改产品代码或旧数字门槛。

## 5. 每项之后的全量回归

命令统一：`.venv/Scripts/python.exe -B -m pytest -q`。每项passed≥基线841，failed=errors=0，exit_code=0。

| 范围 | passed | subtests | failed | 秒 | 日志／收据 |
| --- | ---: | ---: | ---: | ---: | --- |
| 基线B | 841 | 261 | 0 | 324.00 | [pytest](evidence/W17/baseline_20261108/pytest.txt) / [checks](evidence/W17/baseline_20261108/checks.json) |
| G1 | 859 | 261 | 0 | 269.16 | [pytest](evidence/W17/g1_pytest_20261108/pytest.txt) / [checks](evidence/W17/g1_pytest_20261108/checks.json) |
| G2 | 874 | 261 | 0 | 283.04 | [pytest](evidence/W17/g2_pytest_20261108/pytest.txt) / [checks](evidence/W17/g2_pytest_20261108/checks.json) |
| G3 | 874 | 261 | 0 | 253.98 | [pytest](evidence/W17/g3_pytest_20261108/pytest.txt) / [checks](evidence/W17/g3_pytest_20261108/checks.json) |

各收据保留实际command/head/recorded_at/log_sha256，日志已重算一致。G1/G2在前一HEAD加本项在制源码验证，source_snapshot保留当时字节；G3源码与G2快照一致。没有将前一HEAD冒充包含工作区改动的提交。

G1提交facfcbf，G2提交b555ac9；本报告与G3归入第三笔W17任务提交，最后SHA和干净状态由提交后命令核对，不push。

## 6. 数字核对

开工与收尾均运行 `.venv/Scripts/python.exe -B scripts/ci_local.py --only numbers`。最终实际：`numbers: PASS (0.509s)`，43项／41 MATCH／0 MISMATCH／2 WITHDRAWN，退出0，differences为空。撤回项为原有reuse-5与rebuild，未重写冻结数值或改门槛。

[最终原始输出](evidence/W17/numbers_final_20261108/output.txt)、[完整小型JSON](evidence/W17/numbers_final_20261108/ci_checks.json)、[开工核对](evidence/W17/numbers_baseline_20261108/ci_checks.json)。这是冻结数字核对，不是重新执行OCR性能实验或当前新接口总数的测量。

## 7. 硬约束自检

[约束收据](evidence/W17/final_scope_20261108/checks.json)：9个保护文件SHA与开工相同，包括整个compliance_checker.py、llm.py、requirements、业务与认证模型、schema定义、既有W9 bench、W13数字脚本及W17指令。RULES仍5条，权重50/80/50/50/20、等级中/高/中/中/低；两条草案未加入，id/pattern/opinion未动。

旧841项测试与断言、旧报告、旧证据及docs/plans没有修改。未新增第三方依赖、表、列、索引或迁移，没有使用主库；LLM未启用、未配置或读取key、真实模型请求0。无.runtime、data/indexes、data/raw、data/scanned、第三方原件或扫描图片进入变更；没有Docker、历史改写或push。G3代码与G2完全一致，两个外部文字源只追加并保留旧字节。

## 8. 未完成与边界

- 未完成：真实LLM开启后的真实用户采纳业务验收。本轮禁止启用、配key和真实请求，正向链路只用明确标记的隔离合成夹具验证。
- 未完成：独立人工金标准与完整人工复核，仍0组，质量指标null；采纳事件不能填补这个缺口。
- 未完成：更广真实合同类型的人工判空质量评估。三份指定PDF与合成反例不代表全语料识别效果。
- 未完成：Word/PDF重新合稿及实际视频录制。本轮按任务要求回写Markdown源和可合稿正文；原稿其他历史数字未整体重测，录制须按冻结范围或当次实跑解释。
- 未完成：真实SMTP收件箱投递验收；本轮只回写既有状态、脱敏和幂等实现口径，没有实际发信。

本轮三项软件／文字交付的实测与失败记录已分别归档，不把上述范围缺口改写成已完成。

## Yuki 独立复验（2026-11-08 18:50）

- **全量回归（我独立跑）**：`874 passed / 261 subtests passed / 0 failed in 447.58s`，高于基线 841；差额 33 项＝test_w17_template_blank_types(18)＋test_w17_adoption_log(15)。日志与校验清单：`docs/reports/evidence/W17/yuki_verify_pytest_20261108/`。
- **数字核对**：`scripts/ci_local.py --only numbers` ⇒ PASS（0.842 秒），43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN。
- **硬约束逐条核对（只读）**：`src/agents/compliance_checker.py::RULES` 五条规则、`requirements.txt`、`src/services/llm.py`、`src/persistence/` 全部**未改动**；采纳台账是文件台账 `data/eval/w17_llm_adoptions.jsonl`（已加入 .gitignore，理由写明「用户操作不是金标签，不得入库」）⇒ **未加表、未加列、未改 schema_migrations**；本次提交范围内无 PDF／图片等原件；未 push。
- **G1 我用仓库三份真实 PDF 独立复测**（不是合成夹具）：`data/raw/chinese_contracts/` 下 北京市工业品买卖合同模板 ⇒ is_mostly_blank=true（35/39 空标签，占比 0.90）；**北京市租赁合同模板 ⇒ true（32/38，0.84；修前为 false）**；22 页已填的建设工程施工合同 ⇒ false（20/122，0.16，未误伤）。三份真实 PDF 的期望结论已写入 `tests/test_w17_template_blank_types.py` 作回归用例（定向 18 passed）。
- **G2 我复跑了它的测试并读了实现**：采纳记录走独立 JSONL 台账，`HumanReviewStore` 只新增 `adoption_path` 参数、原方法 AST 未改（证据 `adoption_log_20261108/legacy_methods.json`）；生产只读核对仍是 28 组台账／0 组已复核（`production_readonly.json`）⇒ 采纳记录不会冒充人工复核结论；定向 33 passed（adoption_log＋template_blank_types）。
- **G3 口径回写后我把说明书重新合稿重出**：第 6 章与答辩脚本的改动进了合稿源 markdown，我重新合并并重出 PDF（**58 页、2,240,737 字节**，段落 384／表格 25／标题 89／中文 24,026 字），10 张真实界面截图重新嵌入（图 6-1 在第 42 页），目录域已渲染；PDF 文本层核验「输入充分性提示」「未填写或未填完的合同模板」「failed_not_retried」都在，占位提示与「9 分 40 秒」「5.75」各 0 次；docx/PDF 已同步到 `D:\Yuki\projects\` 与 `D:\ZM\毕设模板与规范\说明书\`。
