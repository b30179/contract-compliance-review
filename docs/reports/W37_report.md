# W37 回报



1. 实现 HEAD：`28c07f5e581bb17f2a29a776620030514e50f96a`，`feat(w37): add offline human direction baseline evaluator`；开工 HEAD：`a20da0325e20b9d4cab94ed21b29968f15d13809`。随后只提交本报告与证据，最终归档 HEAD 见最终答复，避免文档自引用；不 push、不开始下一轮。

2. 新增文件逐项路径、行数、字节数、SHA-256 见 [file_manifest.json](evidence/W37/file_manifest.json)，包含接口脚本、26 项测试、四份正式 JSON、可选 Markdown、复现输出、完整命令/stdout/网络/资源收据及本报告；三份既有输入 CSV 不属于新增文件，禁止纳入提交。manifest 排除自身以避免自引用，其自身行数与 SHA 在最终回报列出。

3. §0.3 差异表：D1=192（一致）; D2=192（一致）; D3=561（一致）; D4=[34, 96]（一致）; D5=[112, 327]（一致）; D6=[39, 9, 90]（一致）; D7=13（一致）; D8=5（一致）; D9=3（一致）; D10=[12, 12, 10, 3, 10]（一致）。完整逐项数据见 [differences.json](evidence/W37/differences.json)。补充差异：SPOTCHECK 实为22列而非21列；G3 继承用户已批准的 W36 单项哈希；指令未提供 CSV 完整 SHA，仅前缀，故完整值由本轮自算并作前后逐字节比较。

4. join：47/47 唯一命中；未命中行号 `[]`；重复命中0。每行的三元键、三份来源记录号/物理行号、两位判定和采纳状态见 [label_join_report.json](evidence/W37/label_join_report.json)。

5. `human_reviewed=0`，`fully_human_reviewed=0`；按 obligor/direction/condition 顺序，agreement_rate=`[null, null, null]`，分母=`[0, 0, 0]`，双方确定但冲突数=`[0, 0, 0]`。无人工判定时不把 null 写成0。

6. 三字段 accuracy=`[null, null, null]`，judged_pairs=`[0, 0, 0]`；均为 `pending_human_labels`，原因是人工判定列全空，且真实方向模型响应尚未录制。561 对三字段覆盖率均0、不确定率均1，二者均非准确率。

7. 完整枚举混淆矩阵：obligor: 13×13=169 格，计数合计 0; direction: 5×5=25 格，计数合计 0; condition: 3×3=9 格，计数合计 0；全局与五组共1218格，当前均为0，不删未出现的枚举。

8. 五组切片（数组顺序均为 obligor/direction/condition）：A_blocks: judged_pairs=[0, 0, 0], accuracy=[null, null, null]; A_sections: judged_pairs=[0, 0, 0], accuracy=[null, null, null]; B: judged_pairs=[0, 0, 0], accuracy=[null, null, null]; C: judged_pairs=[0, 0, 0], accuracy=[null, null, null]; D: judged_pairs=[0, 0, 0], accuracy=[null, null, null]；每项 null 均因该组尚无已采纳人工判定。单元/候选对分别34/96、112/327、13/39、3/9、30/90，详见 [direction_human_eval.json](evidence/W37/direction_human_eval.json)。

9. G1 PASS：实跑基线 1354 passed, 268 subtests passed in 371.21s (0:06:11) → 1380 passed, 268 subtests passed in 304.25s (0:05:04)，failed/errors/skipped/xfail/xpass 均0；G2 PASS：前后41 matches/0 mismatches/2 withdrawn；G3 PASS（批准继承口径）：240份本轮零变更，239份等于W34c、1份继承W36，domain_tier未变；原字面G3为 false，差异保留；G4 PASS：3文件+2树+3CSV共8项均未变；G5 PASS：11个旧证据目录（含额外W36）added/removed/changed均0；G6 PASS：external_requests/provider_response_calls/blocked_external_attempts均0；G7 PASS：pending47/needs_manual0/invalid0/adopted0，192条原样本全部保持原值；G8 PASS：47/47唯一命中；G9 PASS：2662份既有冻结文件零漂移、禁止新增0、越界路径0。完整门禁收据见 [checks.json](evidence/W37/checks.json)。

10. 已观察进程的最大 OS 生命周期工作集 601292800 B（601.292800 MB）≤1.3GB；来源 `docs/reports/evidence/W37/after/pytest/command.json`。基线/终回归 pytest 本体耗时371.21s/304.25s（监督墙时380.855s/311.303s），接口 `--report` 本体0.267427s（监督墙时2.124s）；已完成受监控命令墙时累计921.096s。OS峰值按单进程及已观察子进程记录，不将异步峰值相加，非系统总体内存测量。详见 [resources.json](evidence/W37/resources.json)。

11. 八项 SHA-256 逐个复算：`scripts/w32_direction_bench.py` = `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248`（未变）; `src/services/direction.py` = `4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3`（未变）; `scripts/w32_direction_cache.py` = `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463`（未变）; `docs/reports/evidence/W32` = `a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f`（未变）; `docs/reports/evidence/W32/cache_replay` = `77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433`（未变）; `docs/reports/evidence/W37/labels/direction_rater1.csv` = `5d4642deccf519d641e481e08d39705aba6408bfdb3fc7c14b34b46e861a66a5`（未变）; `docs/reports/evidence/W37/labels/direction_rater2.csv` = `7744ed0116c41090835c0f09393bfa0cea9abb6fbe38ebbb5361288be38edd85`（未变）; `docs/reports/evidence/W37/labels/direction_spotcheck_from_labels.csv` = `367ef9c54d5897492cf660bb62fab1670593b27d6cf22f41503c0719ba14a56b`（未变）。两个树摘要严格使用§0.1.1：全部普通文件按POSIX相对路径排序，每文件拼接“路径LF、内容SHA256小写十六进制LF”，最后对整个字节串做SHA256。CSV完整值为实算；与给定前缀及本轮开始时完整字节均一致，原始Git blob换行未改。完整收据 [input_hashes.json](evidence/W37/input_hashes.json)。

12. 待做事实：47行真实人工判定仍待主人与第二位标注人填写；真实方向模型响应仍未录制（指令原排期2026-11-17，当前 recorded_model_responses=0，actual_model=null），本轮没有提前执行录制。CCL独立近似映射9716条（train6794/dev976/test1946）仅作对照，不与W32或人工表join，不用于accuracy。26项合成临时夹具只验证接口规则，不能当作人工评测。本轮未遇到既有回归失败，也未修复其他阶段问题；原有未跟踪用户资料均留在工作区、未纳入本轮提交。
