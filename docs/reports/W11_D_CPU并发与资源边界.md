# W11 D：CPU并发、资源与一致性边界

## 结论

同一公开合同的15次成功重复审查，通过既有`compare_states`默认12字段共180/180项比对；单服务4请求实测1成功、3个429。隔离服务实例N=1/2/4各两轮均成功且一致。**多GPU未验证**。未部署内存或整个进程线程数的硬上限，不能声称资源上限保证。

附加单步回放仅11/12字段相同，`report_result`因采购类型元数据未恢复而不同。因此整个探针退出码为**1**，checks.json中的`stepwise_replay_identical=false`保持原样；不能把本轮CPU探针称为全通过。没有放宽比较规则，也没有为通过该探针修改W10回放产品代码。

## 复现与环境隔离

```powershell
.venv\Scripts\python.exe -B scripts/w11_cpu_validation.py --label W11_D_CPU_20261105
.venv\Scripts\python.exe -B -m pytest -q --tb=short tests/test_w11_cpu_evidence.py tests/test_w10_replay.py
```

同名证据目录不可覆盖；重放使用新label。实际执行加装了既有W10 Python审计守卫，拒绝生产data/indexes及docs/plans读写、拒绝主venv/原始语料/既有运行数据写入；完整命令、退出码和输出在`evidence/W9/W11_D_CPU_20261105/{command.json,run.txt}`。审计152次runtime读、235次新夹具写，拒绝0次；仅覆盖Python审计事件，不冒称完整native I/O追踪。

原文SHA256 `3befa47cac94e6cdafa7000e5b028e301b92a84cefff6a079b83ba1f8a4fe548`，与C相同公开合同；13条款、13条规则结论、26条法规候选，风险分未确定，未用相等的空报告冒充有效审查。所有成功请求状态errors为空、LLM attempted_calls=0。无外部付费调用、数据库、邮件或生产审查写入。

`scripts/w10_validation.py::copied_validation_service`只复制既有批准的W9验证快照：23160条、7文件、409526302字节；只在新副本打开Chroma。源树SHA256前后均`f6e59ff612a312ec8980c4457b0f7aef54268c927c20dacbbee8b335af2818cc`，副本已清理，未全量建索引。全部新增审查输出随临时副本根清理；归档baseline_rule.json、12字段比较及稳定载荷SHA，原始不一致轨迹留存。

## 并发结果

| 模式 | 请求 | 成功 | 429 | 与基线一致 | 组墙钟秒 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 同一ReviewService | 4 | 1 | 3 | 1 | 2.516 |
| 隔离实例N1，第1轮 | 1 | 1 | 0 | 1 | 2.657 |
| 隔离实例N1，第2轮 | 1 | 1 | 0 | 1 | 2.765 |
| 隔离实例N2，第1轮 | 2 | 2 | 0 | 2 | 3.453 |
| 隔离实例N2，第2轮 | 2 | 2 | 0 | 2 | 3.782 |
| 隔离实例N4，第1轮 | 4 | 4 | 0 | 4 | 5.093 |
| 隔离实例N4，第2轮 | 4 | 4 | 0 | 4 | 7.922 |

18次客户端尝试不含独立基线和附加单步回放。屏障同步发起，多个ReviewService实例使用独立夹具存储根，查询同一新索引副本。单服务非阻塞锁的上限为1；实验客户端最多4任务不代表产品全局并发或原生线程上限。不是多进程、多卡、HTTP吞吐、索引构建并发或OCR并发压力测试。

12字段为scenario/scenario_method/scenario_confidence/clauses/extraction_result/compliance_result/review_summary/report_result/risk_score/law_ref/events/errors。沿用现有工具对易变时间字段、报告耗时行的规范化；不比较整个JSON字节，不包含LLM成功结果。既有工具会移除含“耗时/perf_counter/elapsed”的报告行，故这一范围之外的差异不在本次一致性保证中。

## 资源实测与限制

使用Win32 GetProcessMemoryInfo查询**本测试进程**工作集、系统记录的生命周期工作集峰值及private commit；Toolhelp线程快照只统计同一PID。测试进程包括图、RAG、客户端线程和采样线程，不等同于独立OCR或索引worker。

| 数据 | 实测 |
| --- | ---: |
| Windows生命周期工作集峰值（字节） | 486875136 |
| 采样工作集最大值（字节） | 458133504 |
| 采样private commit最大值（字节） | 529289216 |
| 采样线程最大数 | 12 |
| 采样点数 | 108 |
| 请求采样间隔（秒） | 0.1 |
| 实际最大采样开始间隔（秒） | 8.187000000000005 |
| 实验总墙钟秒（含复制与校验） | 73.562 |

100ms是期望值，Python采样线程受GIL/native工作调度影响，实际间隔明显变长；阶段归属也可能偏移。Windows生命周期工作集峰值能保留漏采的RSS尖峰，但线程最大值和private commit仍只是观测值，不是全时段数学上界。原始每点资源值为resource_samples.json，分阶段峰值为cpu_validation.json/resource_summary，派生值为analysis.json。

实验在导入数值库前把OMP/OPENBLAS/MKL/NUMEXPR/RAYON/TOKIO环境线程配置为1，现有索引HNSW配置为1；实测进程线程仍可达12，不能把库内线程设置说成整个进程硬上限。没有设置Job Object/RSS硬限制，没有验证OOM、长时间稳态、多用户公平性或多GPU同步、显存、模型切分、跨卡一致性；这些能力仍未验证。

Win32字段依据：[GetProcessMemoryInfo](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo)、[PROCESS_MEMORY_COUNTERS_EX](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex)、[THREADENTRY32](https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/ns-tlhelp32-threadentry32)。运行本身不请求这些网页。

## 附加回放失败与剩余事项

stepwise_replay.json保留了报告第7行差异：存档“类型：采购”，回放“类型：其他”。`src/agents/replay.py:20`的STATE_ONLY_KEYS不含type，load_review_state在第220行仅恢复白名单字段；`src/agents/report_generator.py`读取type，缺省其他。其余11监测字段相同。重复完整服务审查仍是15/15一致，这两个不同问题分别报告。

定向单元/现有回放测试：`10 passed in 7.57s`，exit0；它们没有覆盖上述已归档公开合同的type遗漏，不能覆盖掉真实探针exit1。本轮提交证据和边界，不修改产品；后续需要单独补齐回放输入元数据并对该公开合同回归，再重新进行完整基线审查。人工标注、真实扫描CER、多GPU及资源硬限制均无新增保证。
