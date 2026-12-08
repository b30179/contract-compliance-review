# W1 执行报告

<!-- w14-retained-ref: data/processed/manifest.json -->
<!-- w14-retained-ref: data/raw/_missing.md -->
<!-- w14-retained-ref: data/raw/flk_npc/recovery/recovery_attempts.json -->

执行日期：2026-10-20（Asia/Shanghai）。范围：仅 W1。六项交付均已完成并验证，未实现 W2–W5。

## 1. 数据预处理

**完整合同与非合同资料按真实类型分开，所有可用正文另汇合到统一语料。** 原要求同时要求“四来源统一”和“一行一份合同”，但后面三类来源实际不是完整合同，不能虚称合同或拼接生成整份中文合同。

| 来源 / 实际文件 | 原始记录数 | 成功处理数 | 去重或缺失处理 |
| --- | ---: | ---: | --- |
| CUAD：`data/raw/cuad/data.zip` 的 `CUADv1.json` | 510 份完整合同 | 510 → contracts.jsonl | test 102、train 408 为同一主数据的分割，不重复导入；zipfile.open 读取，不解压 |
| CCL-DRR：train / dev / test.json | 6,794 / 976 / 1,946 | 9,716 → clauses.jsonl | 上游生成的条款级样本，非整份真实合同；保留 split、id、variation_id、原标注 |
| CCL-DRR：candidate_law_4327.json | 4,327 条候选法条 | 4,327 → laws.jsonl | 保留来源；test_query 的 1,946 条是 test 查询投影，不重复导入 |
| china-law-mcp：data/laws.db | 378 部法律元数据、26,196 条法条 | 26,196 → laws.jsonl | 第二份 SQLite 同 SHA-256，不重复导入；所有时效状态保留 |
| 行政诉讼案例：data/judgments.jsonl / cases/*.md | 635 条索引、635 个 Markdown | 417 篇全文 → cases.jsonl | 218 条无全文逐条列在 manifest，不把占位 Markdown 当全文；425 条有匹配标题也不等于有全文 |
| flk_npc：原空清单与本次 recovery/ | 原清单 0 条；重取 120 条唯一法规元数据 | 正文 0，合同 0 | 7 次真实 HTTP 请求均 200，详情只有目录与元数据；120 是法规目录数，正文条数未知，不导入正文语料 |

| 产物 | 实际 JSONL 行数 |
| --- | ---: |
| contracts.jsonl：完整英文合同 | 510 |
| clauses.jsonl：上游生成的中文条款 | 9,716 |
| laws.jsonl：保留来源和版本的法条记录 | 30,523 |
| cases.jsonl：真实判决全文 | 417 |
| corpus.jsonl：上述四类正文的并集 | 41,166 |

41,166 是语料记录数，完整合同数仅为 510。corpus 与分类型文件内容重叠，不能再次相加。30,523 法条记录也不宣称为互异现行法条。

Schema（详情见 [data_schema.md](../data_schema.md)）：

- `contract_id`：仅完整合同有值；`record_id` 为全局来源标识，`record_kind` 区分 contract / contract_clause / law / case。
- `type`：采购 / 销售 / 劳务 / 租赁 / 其他；保守弱规则映射，保留 `original_type`、`type_method`，不是 LLM 分类。完整合同实际采购 0、销售 5、劳务 44、租赁 1、其他 460，不为凑齐类别造样本。
- `text` 与 `clauses[]`：原全文和原标注答案；CUAD 保留所有原 qas，20,910 个 QA、13,823 个答案 span 均验证原文偏移，0 处不匹配。CCL 保留原条款及分析、标签、summary、variation_id。
- `risk_score`：CCL 直接保留上游 overall_score，量尺 0–4；其他来源一律 null，不填 0 伪装为低风险。`risk_score_scale` 记录原量尺。
- `law_ref[]`：CCL 原法条引用，或法条自身名称/条号/状态元数据；无证据留空。
- `source`：数据集、真实本地路径、原始记录 ID、split、上游 URL、许可及许可 URL，必要时带 ZIP 成员或原始行号。

[manifest.json](../../data/processed/manifest.json) 记录各输入字节数、SHA-256、原始数量、输出哈希、时效与重复诊断。690 个原始文件的内容哈希验收通过，未删除或覆盖；已有 `data/processed/cuad/` 原始副本保留，预处理不使用它们。预处理脚本实测耗时 4.954 秒；该耗时不是整个 W1 用时。

CCL 9,716 条有 9,687 种条款文本，保留不同来源/标注的 29 条同文额外记录；train/dev 共享文本 5 种，train/test 13 种。SQLite 现行有效 23,490、已被修改 505、历史版本 1,198、已废止 1,003；原文档的 23,995 只是前两类之和。

原文档误写 CUAD 为 MIT，已依[官方发布者许可页](https://www.atticusprojectai.org/legal/)纠正为 CC BY 4.0。其他许可和全文来源说明保存在 source 和数据格式文档中。缺失原因、影响和待办见 [_missing.md](../../data/raw/_missing.md)，FLK 实际请求见 [recovery_attempts.json](../../data/raw/flk_npc/recovery/recovery_attempts.json)。

复现（项目根目录）：

```powershell
.\.venv\Scripts\python.exe -B scripts\preprocess_data.py
```

## 2. LangGraph 与三个 Specialist

实现：`src/agents/supervisor.py` 的 `StateGraph(AgentState)`；START → supervisor → 三个并行节点 → END。`build_graph().get_graph().draw_ascii()` 的实际输出如下，原样证据见 [graph_ascii.txt](evidence/graph_ascii.txt)：

```text
                                    +-----------+                                    

                                    | __start__ |                                    

                                    +-----------+                                    

                                          *                                          

                                          *                                          

                                          *                                          

                                   +------------+                                    

                                   | supervisor |*                                   

                             ******+------------+ ******                             

                        *****             *             *****                        

                  ******                  *                  ******                  

               ***                        *                        ***               

+------------------+           +--------------------+           +------------------+ 

| clause_extractor |           | compliance_checker |           | report_generator | 

+------------------+****       +--------------------+        ***+------------------+ 

                        *****             *             *****                        

                             ******       *       ******                             

                                   ***    *    ***                                   

                                    +---------+                                      

                                    | __end__ |                                      

                                    +---------+
```

入口与签名：

| 文件 | 函数签名 | 状态更新 |
| --- | --- | --- |
| src/agents/clause_extractor.py | clause_extractor(state: AgentState) -> ExtractionUpdate | extraction_result：stub、空 clauses、待实现说明；events 追加节点名 |
| src/agents/compliance_checker.py | compliance_checker(state: AgentState) -> ComplianceUpdate | compliance_result：stub、空 findings/law_ref、risk_score=None；events 追加节点名 |
| src/agents/report_generator.py | report_generator(state: AgentState) -> ReportUpdate | report_result：stub、markdown=None、待实现说明；events 追加节点名 |

`src/agents/state.py` 已定义 AgentState：contract_id、text、type、clauses、risk_score、law_ref、source、mode、三个独立 result 字段和带 operator.add reducer 的 events；嵌套 TypedDict 固定 stub 返回结构。各分支不覆盖其他分支字段；报告 stub 不读取尚未完成的兄弟分支结果。此处 events 仅用于程序验收，页面没有 Trace 图。

已用第一份真实预处理合同实际 invoke；输入未修改，三个结果均为 stub。三方 threading.Barrier 测试证实并发到达，状态合并无冲突；独立只读复核无阻塞缺陷。W2 真报告需增加结果汇聚/依赖阶段。

```powershell
.\.venv\Scripts\python.exe -B -m src.agents.supervisor
```

## 3. 启动与验收

实际执行：

```bat
cmd /d /c "start.bat > docs\reports\evidence\start.log 2>&1"
```

批处理确实先 conda activate base，再激活项目 `.venv`，最后显式使用项目 Python。成功启动日志关键行：

```text
[W1] Conda base activated.
[W1] Starting the offline stub at http://localhost:7860
[W1] Python 3.11.9: D:\ZM\基于多Agent协作的合同合规审查系统\.venv\Scripts\python.exe
[W1] Gradio 6.19.0; LangGraph 1.2.16; grandalf 0.8
* Running on local URL:  http://127.0.0.1:7860
```

本机 base 是 Python 3.10.9，不能直接满足项目要求；项目 `.venv` 使用 Python 3.11.9，继承基础 Python 系统及用户 site 已有依赖，仅补装 grandalf 0.8 到项目内，未安装或更改系统包。首次启动额外禁用用户 site 导致 Brotli 缺失，已去除该限制并成功重新启动，失败日志保存在 [start_attempt1.log](evidence/start_attempt1.log)。因此当前环境依赖本机现有包，不是可独立搬运的环境。

`requirements.txt` 固定已实际验证的 Gradio 6.19.0、gradio-client 2.5.0、LangGraph 1.2.16、grandalf 0.8、pyparsing 3.3.2。临时文件和缓存均指向项目 `.runtime`。环境准备、bootstrap（本次未重复执行）和停服方法见 [runtime.md](../runtime.md)。

验收结果：

- `http://localhost:7860` 和 `http://127.0.0.1:7860` 均 HTTP 200；独立验收收到 8,785 字节 HTML，配置版本 6.19.0。
- gradio_client 通过页面按钮同一个 `/check_connectivity` 接口实际请求，读取首份真实合同，返回下方结果，没有调用模型或产生合规结论。
- 全部 9 项 unittest 通过，0 failures / 0 errors，实测 17.079 秒。覆盖全文、答案偏移、原标注、split、法条、案例、语料并集、原始哈希以及图调用、并发屏障和状态合并。

```json
{
  "contract_id": "cuad:f71b4149a185d0167321979c",
  "mode": "offline_stub",
  "clause_extractor": "stub",
  "compliance_checker": "stub",
  "report_generator": "stub",
  "risk_score": null,
  "risk_status": "unknown"
}
```

完整证据：[start.log](evidence/start.log)、[http_check.json](evidence/http_check.json)、[runtime_check.json](evidence/runtime_check.json)、[final_tests.log](evidence/final_tests.log)、[dependencies.log](evidence/dependencies.log)。服务在验收结束时保持运行，监听 PID 30752；该 PID 仅代表此次运行。

**Gradio 差异与影响**：按 06 全自动执行版指示使用现有 6.19.0，没有降级到任务书的 4。当前单页 Blocks / Markdown / Button / JSON / launch 组合已实跑。Gradio 6 的 theme/css/js/head 在 launch 参数中，不能直接把 Gradio 4 示例传给 Blocks；W3 做上传、多页面和设计适配时需按锁定版本核对接口。本周没有实现业务 REST API、上传、OCR、LLM、RAG、登录、多页、版本对比、提醒或 Docker。

复验命令：

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

## 4. W1 真实用时

可靠计时区间：**2026-10-20 21:09:23 → 2026-10-20 21:30:28（北京时间）**。

实测墙钟耗时：**0.351586 小时（21 分 5.708 秒；1265.708 秒）**，包含该区间内的数据预处理、并行辅助检查、依赖准备、两次启动、完整验收和报告整理。并行子任务不重复累加。

计时从首次可靠时钟工具采样开始；在这之前的首轮文档读取没有准确开始时间，因此未计入，也不将此数字声称为整个会话总时长。起止与六项验收记录保存在 [execution.json](evidence/execution.json)。

## 5. 已知问题

| 标记 | 问题与后续处理 |
| --- | --- |
| 待 W2 处理 | 仅 CUAD 510 份完整英文合同；中文数据为上游合成条款，尚无中文整份合同，不应据此宣称完整中文合同审查效果。 |
| 待 W2 处理 | FLK 120 条仅为法规元数据，正文可用 0 条；缺失法条总数未知。案例 218 条无全文，逐条缺失记录已保存。 |
| 待 W2 处理 | CCL 原始 train/dev/test 存在同文重叠，正式评估需防泄漏；本周未训练模型，未报告准确率、召回率或法律效果指标。 |
| 待 W2 处理 | 法规保留全部历史/废止/修改状态和跨来源重叠，检索前需过滤时效、核对引用并保留出处；不可把全量当成现行有效法。 |
| 待 W2 处理 | 分类为预处理弱规则；三个 Specialist 均为 stub。真实报告需等待抽取和校验结果汇聚，并补输入、完成、失败状态与错误处理。 |
| 待 W2 处理 | 当前 `.venv` 继承本机系统及用户 site 包；更换机器需重建并复验。任务书 Gradio 4 示例应按当前 6.19.0 适配。 |
| 需我决策 | 当前无阻塞决策，也不需要 API key。后续真正接入模型时再配置用户选定的服务与密钥。 |
