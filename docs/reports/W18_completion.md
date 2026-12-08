# W18 完成回报（按用户要求分为八条）

任务书 §9 实列5项，本文细分为8条，覆盖其全部要求。执行范围为必做 A／B／C；可选 D／E 未执行。以下是实测记录，不能替代真实业务验收。

## 1. 基线、实际 HEAD 与工作区

开工实际 HEAD 为 `3e2bae42fc8ef0866b7d3efcbc9f1a626caf402a`，工作区干净。比任务书给出的 a529a3f 多一笔 W18 指令提交，以当前 HEAD 为准，没有回退或改历史。

新基线为 **874 passed / 261 subtests / 0 failed，246.57s**，不是复用 Yuki 的447.58s。原始日志及 head／SHA256：[baseline](evidence/W18/baseline_20261108/checks.json)。

初始数字核对为43项／41 MATCH／0 MISMATCH／2 WITHDRAWN；原始输出在 [numbers baseline](evidence/W18/numbers_baseline_20261108/)。

## 2. A：候选义务与三份真实 PDF

实现纯函数触发定位、条款原文精确子串、偏移及依据、绝对／相对日月年建议；未知年份、缺起点、多事项日期混杂时不推算。原文页可勾选／取消并改日期，复用既有义务 API；未选不写，重复加入不新增、不覆盖已存日期或修订号。候选列表从数据库审查 JSON 中排除，所属身份读取时从原文重建；结果文件及响应保留该输出。只有明确勾选且日期已确认的事项写入现有义务表。

|真实文件|页数|候选|needs_date|日期与写入结论|
|---|---:|---:|---:|---|
|工业品买卖模板 67c0297b41ecec12898c8e99.pdf|1|8|8|日期全为空，义务写入0|
|租赁模板 67c02aff41ecec12898c8ed3.pdf|1|11|11|日期全为空，义务写入0|
|施工合同负对照 67e646e941ecec12898cad9e.pdf|22|73|73|无唯一日期可推算，义务写入0|

三份 PDF 本机只读，没有上传到新增 API／浏览器，没有提交原文或图片。全部候选是原文及所属条款的精确子串。22页文件称谓沿用任务书，不认证签署或实际履行业务。

A 定向23项；最后另加2项存储守门测试。浏览器验证日期改为2026-12-02、首次新增1、重复新增0、库内仍1条。证据：[PDF汇总](evidence/W18/A_candidates_20261108/real_pdf_checks.json)、[浏览器](evidence/W18/A_browser_v4_20261108/checks.json)、[A报告](W18_A_候选义务_20261108.md)。最后存储补充由最终C全量覆盖，早期A日志未覆盖或改写。

## 3. B：合同包批量审查

上传页增加 PDF 多选／单 ZIP 清单、角色确认、逐件结果与合并 Markdown 下载；上限20件／200页，单件5 MiB／100页等原有限额保留，整包超额不启动。只处理可核实分页的 PDF，其他格式逐件提示转PDF或走原单件入口。

每件独立编号、目录和报告。失败项保存独立 failure.json／failure-report.md，明确未完成、不伪造成功业务记录。图片页提示“需单独开启 OCR 审查”，批量显式关闭 OCR。附件只解析原文，不执行主合同规则图或法规检索，风险指数null，不当低风险；主合同／补充协议各自独立规则审查，角色保留 inferred 或用户指定。

新批量测试26项。真实组件和接口的合成 PDF 浏览器验证：多选与ZIP各 **4件／成功3／失败1／命中2**；风险指数分别为主合同80、附件null、补充协议50，图像附件失败。模拟材料明确标记，使用本轮隔离的1条测试法规索引，数值不是实际业务或质量指标。OCR识别调用0、浏览器外部请求0、页面JS错误0，合并报告实际下载后逐字节核对。

证据：[最终浏览器](evidence/W18/B_browser_v3_20261108/checks.json)、[合成下载报告](evidence/W18/B_browser_v3_20261108/zip-report.md)、[B报告](W18_B_合同包批量审查_20261108.md)。新增接口只有批量路径；义务仍复用原路径。

## 4. C：完整离线建议闭环

7个构造响应经过原 adviser：正例1，反例6，覆盖编造证据／编造法条号／定性措辞／格式不合法。两个裸定性措辞样本原校验会接收，已用新增独立服务层关卡拒收，并在采纳／展示入口守门；原 llm.py 及预算授权代码字节未动，不重试、不绕预算。

浏览器显示四类反例均无可采纳卡片；六个反例写入尝试均HTTP422且不建采纳文件。正例浏览器采纳／拒绝产生隔离JSONL两条记录；新浏览器上下文读回2条，原生Gradio导出按钮下载ZIP，JSON／CSV每条20字段、human_review_completed=false。恢复真实关闭配置后HTTP403，日志字节不变。

真实模型请求0；模拟传输7次并非真实调用。没有配真实API key或启用真实LLM，正式采纳台账、人工金标准未改。人工复核完成仍 **0组／0项，metrics=null**。台账路径注入本轮.runtime，避免构造结果污染正式记录。

C新增12项；候选存储补充2项。最后定向组合37 passed。证据：[最终闭环](evidence/W18/C_replay_v2_20261108/checks.json)、[逐步文本](evidence/W18/C_replay_v2_20261108/steps.txt)、[导出JSON](evidence/W18/C_replay_v2_20261108/export.json)、[C专项报告](W18_LLM建议闭环离线验收_20261108.md)。本轮只证明这些样本的链路和关卡，不评价模型质量。

## 5. 各步全量回归、失败与原始日志

命令均由仓库 `.venv/Scripts/python.exe -B -m pytest -q` 执行；长任务后台运行。checks.json分别记录实际HEAD、完整命令、实测秒数及原始日志SHA256。原始字节通过.gitattributes保留，提交前再次核对。

|阶段／label|passed|subtests|failed|秒|原始日志|
|---|---:|---:|---:|---:|---|
|baseline_20261108|874|261|0|246.57|[原始日志](evidence/W18/baseline_20261108/pytest.txt)|
|A_pytest_20261108|893|261|1|252.75|[原始日志](evidence/W18/A_pytest_20261108/pytest.txt)|
|A_v2_pytest_20261108|894|261|0|237.7|[原始日志](evidence/W18/A_v2_pytest_20261108/pytest.txt)|
|A_v3_pytest_20261108|897|261|0|194.75|[原始日志](evidence/W18/A_v3_pytest_20261108/pytest.txt)|
|B_pytest_20261108|922|261|0|202.5|[原始日志](evidence/W18/B_pytest_20261108/pytest.txt)|
|B_v2_pytest_20261108|923|261|0|197.12|[原始日志](evidence/W18/B_v2_pytest_20261108/pytest.txt)|
|C_pytest_20261108|935|261|0|261.37|[原始日志](evidence/W18/C_pytest_20261108/pytest.txt)|
|C_v2_pytest_20261108|937|261|0|241.76|[原始日志](evidence/W18/C_v2_pytest_20261108/pytest.txt)|

最终 **937 passed / 261 subtests / 0 failed，241.76s**，较开工净增63个passed项，旧测试未改。最终测试执行时HEAD为ad9a891，C代码尚未提交；[源码快照](evidence/W18/C_scope_v2_20261108/source_snapshot.json)记录测试所用每份src／tests文件的字节哈希，提交前已确认源码匹配，不伪称提交前日志来自后生成的提交ID。

首次A全量的唯一失败是新并发测试，暴露共享SQLite保存点交错，修复候选确认过程读写串行保护后重验。浏览器探针选择器、B合成字体以及C模拟账本路径的中间失败均在专项报告说明，没有删改旧测试断言或提高门槛；既有证据保留。C第一次浏览器关闭连接出现WinError10054清理日志，console.txt保留，不能声称运行期间无报错。

## 6. 汇报前数字核对

最终再次运行 `.venv/Scripts/python.exe -B scripts/ci_local.py --only numbers`，结果 **43项／41 MATCH／0 MISMATCH／2 WITHDRAWN**。

```text
numbers: PASS (0.440s)
checks.json: D:/ZM/基于多Agent协作的合同合规审查系统/.runtime/ci/20261108_211441_435330/checks.json
```

本机CI目录的checks.json另复制为 [numbers.json](evidence/W18/numbers_final_v2_20261108/numbers.json)，[输出与哈希](evidence/W18/numbers_final_v2_20261108/checks.json)可独立核对。两项撤回是既有跨日复用与全量重建数字，不改门槛或改历史数字使其通过。

## 7. 硬约束自检

[最终约束证据](evidence/W18/final_scope_v2_20261108/checks.json)：

- RULES完整文件、requirements.txt、llm.py、persistence模型／schema、auth模型以及两个数字守门脚本等9份保护文件与开工SHA256一致；两条草案未进入RULES。
- 仓储行为有改：候选主键幂等及临时字段不随审查JSON入库。**不能笼统声称整个persistence未动**；模型定义、迁移及版本没有动。隔离SQLite结构检查为11表／88字段、版本1和2；不连接或迁移生产MySQL。
- 原有测试、既有证据和docs/plans归档未被本轮修改；共享HEAD里出现的W13台账两行是下条说明的并行提交，不由本轮改写。
- 新增探针只用合成文件；三份真实PDF仅本地读取。未提交.runtime、原始／扫描数据、索引、原件、图片或二进制包。原有主laws-chroma和两个W4隔离根未改；B仅新建本轮隔离小索引用于验证。
- 没有真实模型请求、真实key配置或真实发信；无新依赖、Docker、系统配置改动、force或push。候选触发词不作法律定性，未知日期不猜；建议采纳不计入人工金标准完成数。

## 8. 提交、未完成与明确限制

- A：`44a9d2a`，W18前缀提交。
- B：暂存审阅期间，非本轮发起的 `ad9a891` 提交把B的26个文件和W13台账两行一并收录，标题为“W13 语料台账…”。本轮随后提交命令返回nothing to commit；已逐文件哈希确认B代码等于实跑快照。**未完成单独W18前缀B提交这一格式项**；保留并行提交，不自行拆分或重写历史。
- C及最后候选存储守门、报告与原始证据随本次W18前缀提交。未push；提交后以git log／git status核对，不再修改历史证据来追写新HEAD。
- **未执行可选D**：没有100／300页十路并发性能报告，不能把20件／200页边界测试或4线程幂等测试冒充压测。
- **未执行可选E**：没有一键交付成包及全仓UI文案巡检产物，不宣称已经产出相应脚本或ZIP。
- 批量TXT／DOCX和批量OCR未实现，分别提供转PDF／单件入口及单件OCR路径；附件之间的法律关系仍需人判断。真实模型质量、专家复核、真实日期业务验收及真实邮件投递仍未在本轮完成；不以构造样本替代这些事实。

## Yuki 独立复验（2026-11-08 21:35）

- **全量回归（我独立跑）**：`937 passed / 261 subtests passed / 0 failed in 242.43s`，日志与校验清单在 `docs/reports/evidence/W18/yuki_verify_pytest_20261108/`（pytest.txt＋checks.json）。对照基线 B＝874（HEAD a529a3f），通过数不降、failed 仍为 0。
- **数字核对**：`scripts/ci_local.py --only numbers` ⇒ PASS（0.430s），43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN。
- **硬约束只读核对**：`src/agents/compliance_checker.py::RULES` 五条规则、`requirements.txt`、`src/services/llm.py`、`src/persistence/{models,database,schema}.py` 自 3e2bae4 起**全部未改动** ⇒ 未加表、未加列、未改 `schema_migrations`、未启用 LLM、无新增依赖；`src/persistence/repository.py` 仅 `save_obligation(..., candidate_key=None)` 增加幂等入参（uuid5 派生 id，未加列）；本轮提交未包含任何 PDF/图片；未 push。
- **任务 A 复验（我另做的独立核对）**：三份仓库真实 PDF 的候选抽取全部 `needs_date=100%`——核对后确认是文档与设计使然（买卖模板与租赁模板的日期位在 PDF 文字层里本来就是空的；`_RELATIVE` 要求「…之日起 N 天」锚定写法；`_DATE` 只认阿拉伯数字），到期日本就要人工确认，符合指令书要求；仅记录一个窄口子：中文数字日期（二〇一四年八月）不解析，留作后续小项，不作为缺陷。
- **未完成项（Codex 如实标注）**：真人完整复核 0 组；全新电脑安装、真实 SMTP 投递、新模型实际效果未验证；建议采纳动作尚未持久化到业务库。
