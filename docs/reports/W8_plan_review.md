# W8 C1 独立复核

W14 引用说明：文中 W4 问题清单是当时未跟踪的本机材料，当前仓库无该文件。保留这一历史事实，不据此声称文件已入库；当前使用入口见 [交付运行手册](../交付运行手册.md)。
<!-- w14-retained-ref: docs/W4-问题清单-2026-10-28.md -->


复核模型：**用的是默认模型**，未切换或另调ChatGPT。2026-10-30；起点cb104bd；本阶段只新增本报告，不改产品、测试或依赖代码。命令均用仓库`.venv/Scripts/python.exe -B`。原生探针以临时标准输入执行，未改Yuki脚本或覆盖其结果。Context7返回Monthly quota exceeded，改查官方仓库和本机安装源码。

## 开工核对与冲突

- HEAD确为cb104bd；当前工作树干净。任务书提到的`docs/W4-问题清单-2026-10-28.md`在开工时已不存在，本轮没有删除、恢复或提交它。
- `python -B -m pytest --collect-only -q`实际收集418项。全量实跑：**418 passed /222 subtests passed /0 failed，308.12秒**。任务书316/160与当前同一HEAD实测不符；保留418/222作为本轮不得减少的基线，不利用旧数字降低门槛。
- B的字面“全文零个≥4字重复”与保留原文矛盾；2026-10-30用户已明确选择：**按不得新增重复验收，以几何对应和字符覆盖去重，保留原文合法重复**。以下据此实施，不擅改原文消重。
- 启动≤15秒目前没有本机证据支持；完整表格ready与基础文字ready必须分开，不能把模型仍未加载称为完整就绪。C将实现分阶段加载并报告实测，未达到15秒就明确未达到。

## 1. 按栏后规则引擎会不会混读？

**会，按栏只改善阅读顺序，不解决角色归属。** `src/agents/clause_extractor.py:49`首先寻找ARTICLE标题；只要全文命中，就按标题切分，不再按空行/物理行细分。回退顺序才是中文编号、阿拉伯编号、空行、物理行、句子。

本机把同一签署区分别写成同行双栏与两块顺序文本，前接“第一条/第二条”；两次均抽到2段，segmentation_method=article_heading，两方都留在第二段。因此不是“同一物理行必然混读、换行就自动分主体”。本轮不改契约式主链或主体抽取；保留真实Unicode偏移。A只承诺阅读顺序、字符保留和表结构不变。

## 2. 二维表结构与全部消费点

**仅改变正文拼接，不改变HTML、rows、cells或span。** `table_rows()`是行锚点列表，rows本身不是展开所有合并槽位后的矩阵。当前金额表11行、逻辑8列、74个锚点；签署表7行、逻辑4列，首行两个colspan=2，不能把首行误当四个普通单元格。

应按span求逻辑坐标后，将左半栏所有锚点、右半栏所有锚点依次输出；不改各单元格文本，不排序金额表。仅在表头为一对明确主体且正文存在签章/代表人/银行等签署字段时启用，普通主体对照金额表也不自动转栏。

已用`rg -n 'input_ocr_tables|table_rows|tables' src scripts tests`及调用链核对：

1. `src/data_loader/ocr_worker.py:80`解析HTML并输出text/tables；`src/data_loader/documents.py:133`给table加page/engine，落input_ocr_tables。
2. `src/agents/state.py:80`为可选字段声明；Supervisor保留load_contract的状态，实际规则抽取只读text，不读tables建主体关系。
3. `src/services/review.py:125`深拷贝筛选结果，`:484-490`将原始rule_result和显示副本写result.json；属于通用保存，不是二维表语义消费。
4. API/WorkspaceFacade返回上述真实结果；`src/ui/workspace.py`通用JSON展示和`src/ui/app.py`报告视图可展示保存状态及警告，但没有专门将input_ocr_tables渲染成法律语义表。
5. `src/agents/report_generator.py:73`读input_warnings、条款和findings生成Markdown，没有把tables独立渲染。报告正文仍来自抽取的text。
6. `scripts/w7_ocr_benchmark.py`保存tables到基准JSON；tests/test_w7_ocr_fallback.py校验span/metadata。docs/reports是历史说明/证据，并无另一个运行时表格消费者。

因此必须保持结构对象原样，并验证通用序列化和警告没有断链；不能宣称这些下游已实现表格法律关系理解。

## 3. 严格去重判据与原文重复

**全局4字相交不可用。** 实际参考和旧模型中“营业执照号码”“开户银行”各2次；参考有“出卖人违约责任”和“买受人违约责任”各1次，旧模型分别1/0次。候选“买受人违约责任：”与已有文本相交的连续4字包括“人违约责”“违约责任”“约责任：”。若按字面全局4字拒绝，恰好禁止修复本题缺陷。

按用户修正后的可实现判据：

- 先按bbox中心/交叠确认是否已在任一parsing块覆盖，表格bbox无条件排除回填；即使文字被拆成数块，也按同一几何区域检查。
- 去排版空白后检查同区域字符覆盖，连续4字相交作为已覆盖证据，而非不同位置的通用法律词语禁用表；完整已存在碎片也不再次补入。
- 候选只取真实overall_ocr_res的文本、score和bbox；不生成或纠正字符。对原parsing序列做稳定插入，不全页重排。
- 已接受候选立即进入覆盖集合，防止两个候选重复注入同一来源。输出候选索引、接受/拒绝原因和几何证据，供脚本复算。
- 验收“新增重复0”指额外注入同一来源/已有覆盖文字为0；样本另按参考次数对比关键token及4字片段的超额增量。原文已有重复保留；缺失标题合法增加“违约责任”的第二次出现。

旧Yuki原始输出`D:/Yuki/logs/w8_probe/overall_ocr.json`中该标题score=0.99189466、bbox=[368,1558,576,1586]。几何回放能找回它。标点孤框“。.”也暴露在简单原型里，正式实现需将纯标点噪声与可用正文区分并记录，不能把任何高score碎片都当正文。

无法取得overall_ocr_res时必须输出可观测的“未执行回填”诊断和输入警告，不能静默冒称查漏完成。

## 4. 快启动而不砍表格的方案

**选分阶段加载，共享基础流水线，五个表格模型后台初始化；不换识别方案。** 对比Yuki“70→10.3秒”的实验，须注意其脚本先初始化完整pipe_on，再创建pipe_off；后者不包含首次PaddleOCR导入，不能当新进程到ready。

本轮独立新进程测试：use_table_recognition=False，其他开关与W7一致、CPU8、OMP/BLAS1、离线本地权重：

|指标|秒|
|---|---:|
|进程入口至PaddleOCR导入结束|38.627782|
|基础layout/det/rec构造|20.026944|
|进程入口至基础ready|58.654726|
|该基础管线表格页预测（不还原表）|25.544280|

这是本轮一次冷进程样本，不是硬件普遍上界；预测文字/布局不等于保留表格能力。C须复测，不能以模型构造时间替代进程入口耗时。

本机PaddleX3.6.1源码`inference/pipelines/layout_parsing/pipeline_v2.py:183-207`证明基础GeneralOCR与TableRecognition可分开构造；`get_model_settings/check_model_settings`还会拒绝未初始化却要求table=True的组合。落地方案：基础就绪先报告真实阶段；后台创建同一配置的TableRecognition，成功后原子接回原流水线；尚未就绪的表格请求明确报预热，不让Rapid替代来伪造快启动。失败/超时要可终止，不无限重启。

公开来源：[PP-StructureV3](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/pipeline_usage/PP-StructureV3.en.md)。内部适配必须受精确版本和形状检查约束；若安装API不符，明确失败，不猜属性。基础ready、表格ready、完整ready耗时和失败原因分别可见。

## 5. 模型体量与更小替代

对项目已有24份推理文件逐个stat，不扫任何索引：总792,554,135字节；五个表格模型640,414,347字节，占80.80%。SLANeXt_wired为365,732,881字节，SLANet_plus为7,984,210字节。与Yuki607.4/750.9MB的差异包含统计文件/单位口径，不把MB与MiB混用。

[官方表格模型文档](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/pipeline_usage/table_recognition_v2.en.md)列有更小SLANet_plus，但官方不同模型的评测不能证明本项目74格完全相同。本机有其已有权重，不下载新模型；目前没有“替换wired模型仍逐格不退化”的独立实测，故本轮不换。保留现有五个表格模型，通过加载次序改善，不用牺牲准确性换启动数字。

## 6. 依赖钉法

**预计不新增依赖。** A/B用现有BeautifulSoup、标准库几何/字符串；C用已安装PaddleOCR/PaddleX及线程/进程协议。基础requirements保留现有直接依赖版本；Paddle链继续在requirements-ocr.txt：paddleocr3.6.0、paddlex[ocr]3.6.1、CPU paddlepaddle3.2.0、latex2mathml3.81.1、premailer3.10.0。

固定可复现实测的直接版本，不把本机绝对路径、缓存目录、CUDA或所有传递包钉进去。模型路径可配置、逐项验证，缺失离线失败。此次可见性继承系统包，不等于干净venv已复建；不安装/升级现有环境、全局包或模型。内部流水线适配只支持已验证版本，其他版本明确不兼容，而非偷偷升级。

## 7. 离线最容易翻车的改动

**C的延迟加载最危险。** 基础ready不等于五个表格模型已齐、已加载。若仅预检基础3个模型，答辩第一次表格请求才发现其余缺失，会形成“页面能开但表格不能用”的错觉。必须独立显示表格状态，后台校验五模型完整性，保持断网禁止自动补权重；预热/永久失败区别处理，结果不可被空正文伪装。

A/B本身是本地后处理，但缺overall_ocr_res、bbox无效、低分或表格重叠都要留下诊断。现有三层来源/结构丢失警告继续保留。不能把Git克隆说成完整离线包，现有模型和额外补充包尚无跨机完整交付验收。

## 8. 阈值是否可达、可复现方式

同一原始输出回放，参考668个非空白字符、输入PDF SHA256=`1759c42d6fdb393c6394461c90cc304c6d05a386d998ec184769fe1de816818c`：

- W7原始标准CER15.7186%、编辑距离105；按完整签署逻辑栏展开，**5.0898%、距离34**，非空白字符多重集完全相同。Yuki的105→58是其另一种局部展开结果；本轮完整包含表头的分栏更低，不照抄旧数字。
- Yuki已存blocks/overall输出的几何回填原型为3.8922%，标题恢复；这只是原始模型输出的后处理可行性实验，尚非改后产品/新推理验收。A≤9.5%、B≤8%有样本依据，但正式提交仍须同口径复测，不改小数点/句号来凑分。
- **新进程结构ready≤15秒未被本机实测支持**，连导入38.63秒已超过它。候选运行界限为基础ready≤75秒、完整表格ready≤180秒，表格页预测先维持约29秒目标；这些不是已验收保证，C将给实际冷/热数据和达标/未达标结论，不能把分阶段ready偷换完整ready。Web首屏≤1秒继续守住。

复现主要数据：

```powershell
# 当前真实基线，不以316替代418。
$env:NO_PROXY='*'; $env:no_proxy='*'
.venv\Scripts\python.exe -B -m pytest -q --tb=short
# 表头与原文次数、4字冲突可直接从以下原始输出读取。
# D:/Yuki/logs/w7_table_gt/reference_text.txt
# D:/Yuki/logs/w7_table_gt/model_text.txt
# docs/reports/evidence/W7/ocr_benchmark.json（tables）
# D:/Yuki/logs/w8_probe/blocks_base.json、overall_ocr.json
```

复算CER采用仓库真实`scripts.w7_ocr_benchmark.cer_metrics(reference,hypothesis)`，只忽略排版空白，保留标点，Levenshtein分母为参考字符数。按7行签署表逐行取左/右逻辑半栏，首行两个colspan=2仍分属两栏，其余各4格；替换原表正文时不动任何单元格字符。A开始后将把这次标准输入探针固化成版本化复现脚本，原始输入/模型版本和输出SHA写入W8证据。

新增测试：本阶段0；只新增此报告。尚未验证：真实扫描件、跨页/无框线复杂表格、人工标注来源的独立复审、跨机离线包、15秒启动目标。Yuki提供的“人工逐格真值”声明与其脚本实际用PyMuPDF矢量层自动抽取须分开归属；D将补充已有逐格证据及来源，不把自动算法输出冒称本轮新人工标注。
