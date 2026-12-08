# 数据说明（W2）

完整合同当前568份：58份中文公开商务示范模板排在前面，510份CUAD英文合同作为补充。模板不是已签署真实交易，不填造主体、金额或日期。原始资料不随提交包自动再分发，使用时须逐来源遵守许可条件。

|材料|实测数量|性质与许可|
|---|---:|---|
|北京市市场监管局/首都之窗合同|58份跨源去重后模板|主源57、补充源3中2份同版不重复计数；附条件非商业署名资料性使用，非MIT/CC0|
|CUAD|510份英文完整合同、41类上游条款标注|CC BY 4.0，发布者许可见原始来源台账|
|CCL-DRR|9,716条上游生成条款、4,327法规候选|MIT整理资料；条款不是完整合同。新增第三方公开检索基准（检索层无引文注入场景，保留原文已有引文），见 [w35_ccl_bench.py](../scripts/w35_ccl_bench.py) 与 [W35证据](../docs/reports/evidence/W35/)|
|china-law-mcp|26,196条法条、378法律元数据|MIT仓库整理资料，包含历史/已修改/废止状态，保留原来源限制|
|行政诉讼案例|635条索引中417篇有全文|整理成果CC BY-NC 4.0，纯元数据另CC0；全文原来源条件另保留|

逐来源 URL、下载日期、许可、本机路径和方法见语料工作区的 `data/raw/_sources.md`。源码仓库保留概要与 [W2 来源说明](../docs/reports/W2_report.md)。未记录的旧下载日期不以文件时间猜测。新合同原件、全文 TXT、SHA256、许可和请求日志在本机 `raw/chinese_contracts/beijing-market-contracts/` 与 `beijing-official-contracts/`，原件只读。

分类以正文人工核对的派生口径为准：采购15、销售8、劳务服务9、租赁3、其他23。大桃购销按真实收购业务派生为采购，原raw type不变；manifest保留修正理由。其他包含工程、供用能源、代销、委托、保管等完整商务协议，其中1份租赁保证金是完整附属协议，不称为租赁主合同。

```powershell
.\.venv\Scripts\python.exe -B -m src.data_loader.preprocess
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

预处理先验证中文全文、原件哈希、许可和跨源去重，再检查中文≥50且五类齐全；门禁失败时不打开任何processed输出。只读ZIP/SQLite，不执行来源仓库代码。`contracts.jsonl`只放完整合同；`clauses.jsonl`、`laws.jsonl`、`cases.jsonl`分别保存条款、法条与案例，`corpus.jsonl`为四者并集41,224行，不能把其行数当合同数。

CCL原split/标注保持原样；`ccl_train_no_leakage.jsonl`等派生视图按精确全文分组，测试优先于验证、验证优先于训练，移除18条跨split同文训练记录。近似模板家族泄漏尚未评估。法规活动索引另按嵌套状态和三日期筛选，候选不等于法律适用确认。

FLK恢复的120条仅是法规目录元数据，没有合同或法条正文，仍不计入以上语料。未采纳、缺失和质量限制见各新源 `_missing.md`、[W2报告](../docs/reports/W2_report.md)与 [数据格式](../docs/data_schema.md)。旧raw缺失清单未改写。
