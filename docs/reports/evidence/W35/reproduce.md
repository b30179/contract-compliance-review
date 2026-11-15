# W35 离线复测说明

本仓库不随Git分发raw/processed数据或runtime索引。复现需准备既有requirements对应的环境、本地CCL-DRR源文件，以及与收据SHA一致的r5/W34法规语料和对应索引。仅clone本仓库、仅下载CCL文件都不足以直接复现全套本机结果。

## 数据准备（由复现者另行获取，本轮未联网）

- 名称：CCL-DRR；上游：https://github.com/im1129/CCL-DRR；MIT许可，许可原文另存CCL-DRR-LICENSE.txt。
- 可自行下载上游main分支ZIP或clone，将文件放到`data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/`。上游可能更新，内容摘要不一致时必须记录版本不一致，不能假定同一数据或猜造上游commit。
- `test.json`：`31b8f9ef1fb3ae93421d1643ccad18813275cbe69474a1030fdfa6eaa96b8fa4`。
- `dev.json`：`8108045829a91d49749de8baba33fc5ee671757f7ab3b73a26f570f7f4c253b1`。
- `candidate_law_4327.json`：`3bff8352019cf28ec4306ad3aaf2768cb24fef610a50a7761fee58a74f1eeee4`。
- 完整训练集、README、LICENSE摘要及交集审计见data_inventory.json。原始split不去重、不重做预处理，条款由上游法条生成，不代表真实交易合同。

本轮默认语料为`.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl`，SHA256 `158239851b7cdb44836b52f1001b09f0a53006c6539cb7a7d4589d72257f4cd4`。该候选在W34未获准入库，本轮只读评测，不切换产品活动库。法规副本需按原收据在授权环境重建，或使用持有者提供并核验的本机副本；本轮不重建、不分发。

## 单元测试（不需要本地CCL数据）

```powershell
.venv/Scripts/python.exe -B -m pytest -q tests/test_w35_ccl_bench.py
```

本轮另用no_data_unit.py禁止所有data/raw与data/processed读取，37项仍通过，读取尝试为0；这项审计不下载任何数据。

## 接线与完整评测

所有输出标签需新建。50条用于接线验证；完整评测必须`--limit 0`。长任务通过现有nohup监督器启动，使用既有虚拟环境，不安装依赖、不联网、不调用模型。

```powershell
.venv/Scripts/python.exe -B docs/reports/evidence/W35/runner.py --out docs/reports/evidence/W35/replay/smoke_job launch -- scripts/w35_ccl_bench.py --split test --mode lexical --limit 50 --out docs/reports/evidence/W35/replay/smoke/checks.json
.venv/Scripts/python.exe -B docs/reports/evidence/W35/runner.py --out docs/reports/evidence/W35/replay/test_lexical_job launch -- scripts/w35_ccl_bench.py --split test --mode lexical --limit 0 --out docs/reports/evidence/W35/replay/test_lexical.json
```

依次将split改为test/dev，mode改为lexical/prior/prior_law。最多两项并发。省略laws/index-root时读取W34；r5控制需显式指定：

```powershell
.venv/Scripts/python.exe -B docs/reports/evidence/W35/runner.py --out docs/reports/evidence/W35/replay/r5_test_lexical_job launch -- scripts/w35_ccl_bench.py --split test --mode lexical --limit 0 --laws .runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl --index-root .runtime/w29/narrow-20261111-r5/indexes --out docs/reports/evidence/W35/replay/r5_test_lexical.json
```

原始执行计划见batch_plan.json；该计划与已执行标签不覆盖。每项receipt含原文query的SHA、行号、单独测得的top10/top3、来源SHA、代码SHA及执行快照，所有指标由仓库原summarize计算。unparsed与不可测状态单列，不补猜、不写成0命中。

查询只取contract_clause，不注入law_reference、label、analysis、summary。源条款本身存在引文结构的事实保留，未删除这些行。别名固定使用W28表叠加W29 citation_map，不按CCL期望补库或增加别名。
