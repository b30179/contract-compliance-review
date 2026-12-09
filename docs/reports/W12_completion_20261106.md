# W12 执行与交付报告（续作2026-11-06）

任务标识日2026-11-05，续作实际日期2026-11-06。基线2039319，原630 passed/261 subtests/0 failed。按A→B→C→D→E实施，C与D各有一次自审补充提交，保留原始证据/历史；并发F、口径和旧回归归档也保留。不宣布项目全部验收通过。

## 1. 提交号与标题

| 提交 | 标题 |
| --- | --- |
| 524ff73 | W12 A: 增加人工复核工作台与只读人工指标重算 |
| 15834c4 | W12 B: 证明出现输运的条件化次数守恒并标注反例边界 |
| 1ddb54b | W12 F: 公开披露官方合同扫描件上的OCR实测（29页全跑零崩溃，10页参考集CER宏平均1.480%） |
| 96a8400 | W10: 答辩速查更正现代已签扫描合同口径（已采集2份29页，W12 F实测CER宏平均1.480%） |
| bab5061 | W12 C: 自动生成真实模型路由图源及逐数字说明书资产 |
| edb3fae | W12 D: 实现完整历史bundle与逐文件可校验资料包 |
| 3c37b15 | W12: 归档W12交付后全量回归原始日志（657 passed/261 subtests/0 failed）并更新答辩速查表 |
| b9f33eb | W12 D 补充: 限定项目完整历史引用并明确包内日期 |
| e0bb438 | W12 C 补充: 按唯一约束与可空外键修正ER基数 |
| 本提交（最终回复及包回执给出hash） | W12 E: 交付演示稿、最终回归及可复核总报告 |

本执行提交A/B/C/D、D补充、C补充及本E；1ddb54b/96a8400/3c37b15为并发提供的F与文档/旧日志，未冒称本执行重新完成。作者/提交者均按要求为b30179 <2394252752@qq.com>；无push。

## 2. 全量pytest原始尾行

```text
662 passed, 261 subtests passed in 199.24s (0:03:19)
exit_code=0
source_hashes_unchanged=true
```

源日志`evidence/W12/W12_E_final_v3_20261105/pytest.txt`，SHA256 `8d0de170314ec6f7d62150d84b37ce1f3e3f622611eaf721c1805799f4ccd81f`。测试冻结在e0bb438加待提交E脚本/测试的工作树；回执含所有src/scripts/tests/依赖及属性文件的源码哈希，运行前后相同，随后E提交相同代码。相比630基线新增32项测试，子测试仍261；没有减少旧测试。

实际命令：`.venv/Scripts/python.exe -B -m pytest -q --tb=short --durations=5 -p w12_ledger_trace`。附加插件仅调用原Ledger.finish并记录同一个异常后原样raise，不改返回、异常、断言或测试集合；其准确源文件归档为ledger_trace_plugin.py.txt。重放该诊断需将其复制为本次临时PYTHONPATH下的w12_ledger_trace.py。普通无诊断入口仍是python -B -m pytest。

| 取证版本 | 原始结果 | 用途 |
| --- | --- | --- |
| 并发W12_final_pytest_20261105 | 657 passed/261 subtests/208.34s | 较早并发日志，原件保留，不绑定最终E源码 |
| W12_E_final_20261105 | 662 passed/261 subtests/216.30s | ER基数补正前成功日志 |
| W12_E_final_v2_20261105 | 1 failed,661 passed/261 subtests/207.51s | 402脱敏结果断言已过，账本缺provider_error；不标通过 |
| W12_E_ledger_probe_20261105 | 3 tests/0 failure/0 error | 同一Mock用例三次不重现，无真实服务商请求 |
| W12_E_final_v3_20261105 | 662 passed, 261 subtests passed in 199.24s (0:03:19) | 最终冻结代码完整回归 |

重要局限：最终插件仍记录一次llm.py:445原子替换PermissionError（errno13/WinError5），当轮所有断言通过；插件测试ID赋值写错，未捕获对应nodeid，不能把它归因到402用例。此为真实被捕捉的文件替换拒绝，不声称已修复或根因已定。LLM产品源码、旧断言均未改。失败日志/插件/诊断原件全部保留；这是后续需专项处理的可靠性风险。

## 3. 人工复核工作台

正式应用挂载10页；`/ui/10-human-review/`经真实应用工厂与身份中间件HTTP GET为200，prepare=False、数据库未配置，未准备索引、未写人工CSV。隔离合成夹具另验证保存、刷新读回、过期提交拒绝与人工范围覆盖错误AI台账；不计真人。

加载28组/30处编辑；当前已复核0组/0编辑，未复核28组/30编辑，partial_pairs为空，P/R、严格事件召回与FPR为null。只对全部编辑完成人审的组计算指标，未复核不当对或当错。真实CSV仍不存在，默认加载/脚本不会创建。来源是完整w11_version_pairs_complete.json，四份旧JSON/CSV源SHA均未变。

重算命令：`.venv/Scripts/python.exe -B scripts/w12_human_review.py`。最新快照human_progress_final.json；页面/字段/并发写保护细节见W12_A_人工复核.md。尚缺真人真实点保存与使用体验验收，不编造已复核组数。

## 4. D02条件化结论与前提测试

**结论：已证（在所列前提下）**。P1—P4保出现的有限集合输运推出次数守恒，加P5才能推出区域内至多一次；当前OCR守卫的一般保证仍不成立并有反例，不因模型测试绿色而升级生产保证。

| 前提 | 对应测试（tests/test_w12_d02_conditions.py） |
| --- | --- |
| P1 可信唯一出现与单一归区 | test_p1_duplicate_or_ambiguous_occurrence_rejected |
| P2 区域映射全定义且单射 | test_p2_merging_parties_destroys_per_region_uniqueness |
| P3 每源出现恰发射一次，无漏无额外 | test_p3_dropping_or_duplicating_breaks_conservation |
| P4 保完整片段和区域 | test_p4_subsequence_is_not_content_preservation；test_p4_cross_region_stitch_fails_coverage_and_preservation |
| P5 源每区域每片段本就至多一次 | test_p5_legal_source_repetition_conserves_but_is_not_at_most_once |
| 参数化正例 | test_p1_to_p4_conserve_all_region_token_counts |

未在真实OCR上覆盖：真实出现/区域身份可信、物理检测块与真实出现对应、目标片段切分完备、识别内容正确、保留集合业务合理、生产算法确实实施这些条件。完整证明与八条反例边界表见W12_B_D02条件化.md和W12_B_conditions_20261105/theorem.json。

## 5. 文档资产清单与回源结果

当前资产使用`evidence/W12/doc_assets_v2_20261105/`，v1原件未覆盖。15文件：source_assets.json、numbers.json、counts.json、self_check.json、tables.csv、table_fields.csv、http_endpoints.csv、agent_state_fields.csv、numeric_evidence.csv、cer.csv、regression_latency.csv、layered.mmd、agents.mmd、review_sequence.mmd、data_model.mmd。

```text
NUMBERS_OK 122 ALL_MATCH; {"business_tables": 8, "authentication_tables": 3, "total_tables": 11, "table_fields": 88, "workspace_custom_endpoints": 31, "legacy_custom_endpoints": 4, "all_source_custom_endpoints": 35, "agent_nodes": 6, "state_fields": 47}
```

所有指标对上，未匹配项为空；来源值/SHA/JSON pointer/行号及结构计数重新提取，图源与表由源模型产生。8为基础表，认证另3，完整11表88字段。31为正式源码自定义端点，4为旧入口；Gradio/Starlette自动框架内部路由不混进业务数量。ER补正唯一/可空外键的基数与识别关系，旧独立断言未删，新结构断言覆盖三种关系。

命令：`.venv/Scripts/python.exe -B scripts/w12_doc_assets.py --verify`，单项可加`--metric <id>`只读取值。结构计数定位到贡献定义，不伪称源代码某行写死该计数；全部贡献定义见source_assets.json。

E演示稿自检：`DEMO_EVIDENCE_OK`，51项数字绑定、23个界面文案、0个未绑定实验数字。预算与测量分开，取证表numbers.csv和citations.json；完整回归数字来自最终v3日志。

## 6. 交付包与校验

实现`scripts/w12_package.py`，源码快照+全部已跟踪reports/evidence+本次图表资产/演示稿+两章现有说明书MD草稿+开题DOCX/PDF+官方题目DOCX+本机交付手册。先按路径白名单过滤再stat/open，不扫描生产索引/模型/业务数据。说明书仅现有两章草稿，未冒称定稿；原作者旧数字未擅改，须以W12资产校准。

实包原型（3c37b15，完整输出见W12_D_scope_20261105/prototype_BUILD_CONSOLE.txt）：1076个payload、1078成员、展开153266358字节、ZIP112922898字节、1080项SHA核验通过；空仓库verify输出含“The bundle records a complete history.”。原型--all带入内部Codex引用，故b9f33eb修正为项目分支/标签与HEAD全部祖先；内部引用保留本机，不改写历史。

最终E提交后执行`.venv/Scripts/python.exe -B scripts/w12_package.py --date 20261106`，在新`.runtime/delivery/W12_20261106_<HEAD>/`生成最终完整bundle/ZIP与DELIVERY_CHECKLIST.md、FILE_MANIFEST.json、PACKAGE_RECEIPT.json。随后`--verify <该目录>`逐payload重算SHA、清单/manifest及ZIP/bundle外部SHA、成员/展开字节/压缩字节，并在空Git仓库确认无基线前提。文件名日期是本次真实续作日期。

最终包自身的字节数与SHA不能循环写入其所包含的同一提交，因此**最终包的真实文件数、字节、完整verify输出及所有SHA结果由包外PACKAGE_RECEIPT.json、BUILD_CONSOLE.txt及最终交互回报提供**，不是预填或冒称已经运行。该外置回执是本报告交付结果的组成部分。包内payload时间戳按传入日期归一到零时，非原件时间；回执明示。全历史bundle保留项目历史对象，源码白名单只针对当前快照。

## 7. 演示脚本与每步预算

完整稿W12_E_演示与视频脚本.md包含从注册/登录到上传、审查、风险原文、导出、日期/履约、站内提醒和可选真人复核；每一步有可回查按钮/字段或状态。以下区间是制作/操作预算，非实测延迟，不保证任意合同达成；直接来自video_plan.json。

| 步骤 | 预算秒 | 实际按钮／核对文案 |
| --- | ---: | --- |
| ready | 15—30 | 刷新仪表板 |
| register | 15—30 | 注册 |
| login | 10—20 | 登录 |
| upload | 10—20 | 选择合同文件 → 仅离线规则 → 解析并开始审查 |
| review | 3—30 | 读取最新审查结果 |
| risk | 20—35 | 合规报告 → 读取当前结果 → 原始规则 JSON → 规则信号 |
| export | 10—20 | 我确认导出当前审查的真实报告 → 准备报告下载 → 下载真实 Markdown 报告 |
| date | 15—30 | 所属真实合同 → 从所选合同最新正文抽取日期候选 |
| obligation | 20—40 | 履约事项 → 日期来源与依据（必填） → 保存真实履约事项 |
| reminder | 10—20 | 刷新履约列表 → 手动检查30／60／90天窗口 |
| human | 30—60 | 读取／刷新本条 → 保存本人人工判定 |

录制顺序、1920×1080/30fps、建议0.5倍慢放/2秒停留、180秒问题—方法—证据—局限讲稿时间轴均在计划源与numbers.csv有出处。实际语速需真人试读，尚未实录计时；本任务交的是脚本，不是已完成视频。无真实到期事项/原文日期时展示未知/空列表，不为演示编日期；如另录隔离夹具必须显著标注且不计业务。

## 8. 未达标、并发F与禁止项确认

- 真人复核仍0组；独立授权真实业务合同/人工金标准仍未补齐。后续渠道：实习单位书面授权并确认脱敏/用途；导师提供可评测教学样本并安排真人标签；自有或亲属合同获得各方同意后离线评测。只列渠道，本执行未联系任何人或假造授权。
- 并发1ddb54b在既有2份29页公示影像上补做OCR、10页视觉转写参考宏平均CER1.4803%；算术复核一致，但本执行未独立重跑/核对参考文本。它不是人类金标准或独立验真业务样本，开放再分发权未确认，原PDF/正文不进包。不能再笼统称“完全无公示影像实测”，也不能称“真实扫描件准确率”。
- D02真实几何/出现身份及源内容正确等前提仍待验；多GPU、进程资源硬上限、W11附加回放type遗漏、长期调度与邮件投递验收均未扩项补齐。
- 既有账本原子替换曾拒绝访问：最终诊断捕获WinError5但无法归属用例，402失败未稳定复现；未修改LLM产品实现或旧断言来达成绿色结果，不把该风险说成修复完成。

依赖文件与旧测试未改。产品src只改A明确授权的src/api/workspace.py、src/ui/layout.py、src/ui/workspace.py，新增src/ui/human_review.py与src/services/human_review.py；其余agents/rag/data_loader/persistence/auth无diff。未改门槛/既有tables四键/结构路Rapid口径/stage契约；W11四份评测源SHA未变，人工CSV未由程序代填。

未打开或重建生产data/indexes/laws-chroma，未改两个既有w4隔离根、主venv/旧模型、旧业务记录，未新增依赖/Docker产物，未改写历史/force push或push，remote仍空。对本执行三次全量及Mock探针的Python路径审计分别19/19/19/1份、denied均0；该审计不覆盖完整原生I/O，不能扩大为内核层保证。W9历史证据目录本执行只读；并发W9速查文字更新保留。

## 新增文件与行数

以下为2039319后所有新增入Git文件（含已注明的并发F/归档），不含仅修改文件；临时夹具与.runtime下包/回执另列于最终包回执。二进制无伪造文本行数。机器清单new_files.json与此表逐项核对实际字节/行数。

| 新增路径 | 行数 |
| --- | ---: |
| docs/reports/W12_A_人工复核.md | 27 |
| docs/reports/W12_B_D02条件化.md | 46 |
| docs/reports/W12_C_说明书资产.md | 19 |
| docs/reports/W12_D_交付打包.md | 23 |
| docs/reports/W12_E_演示与视频脚本.md | 61 |
| docs/reports/W12_F_扫描件OCR实测.md | 82 |
| docs/reports/W12_completion_20261106.md | 303 |
| docs/reports/W12_plan.md | 16 |
| docs/reports/evidence/W12/W12_A_human_20261105/checks.json | 13 |
| docs/reports/evidence/W12/W12_A_human_20261105/command.json | 13 |
| docs/reports/evidence/W12/W12_A_human_20261105/pytest.txt | 2 |
| docs/reports/evidence/W12/W12_A_human_20261105/real_progress.json | 13 |
| docs/reports/evidence/W12/W12_B_conditions_20261105/boundary_table.csv | 9 |
| docs/reports/evidence/W12/W12_B_conditions_20261105/build.txt | 88 |
| docs/reports/evidence/W12/W12_B_conditions_20261105/command.json | 14 |
| docs/reports/evidence/W12/W12_B_conditions_20261105/pytest.txt | 11 |
| docs/reports/evidence/W12/W12_B_conditions_20261105/theorem.json | 88 |
| docs/reports/evidence/W12/W12_C_assets_20261105/build.txt | 1 |
| docs/reports/evidence/W12/W12_C_assets_20261105/commands.json | 42 |
| docs/reports/evidence/W12/W12_C_assets_20261105/final_publish.txt | 1 |
| docs/reports/evidence/W12/W12_C_assets_20261105/final_verify.txt | 1 |
| docs/reports/evidence/W12/W12_C_assets_20261105/pytest.txt | 2 |
| docs/reports/evidence/W12/W12_C_assets_20261105/repeat.txt | 1 |
| docs/reports/evidence/W12/W12_C_assets_20261105/verify.txt | 1 |
| docs/reports/evidence/W12/W12_C_er_v2_20261105/build.txt | 1 |
| docs/reports/evidence/W12/W12_C_er_v2_20261105/commands.json | 32 |
| docs/reports/evidence/W12/W12_C_er_v2_20261105/pytest.txt | 2 |
| docs/reports/evidence/W12/W12_C_er_v2_20261105/verify.txt | 1 |
| docs/reports/evidence/W12/W12_D_package_20261105/preflight.json | 44 |
| docs/reports/evidence/W12/W12_D_scope_20261105/command.json | 13 |
| docs/reports/evidence/W12/W12_D_scope_20261105/prototype_BUILD_COMMAND.json | 12 |
| docs/reports/evidence/W12/W12_D_scope_20261105/prototype_BUILD_CONSOLE.txt | 10 |
| docs/reports/evidence/W12/W12_D_scope_20261105/prototype_PACKAGE_RECEIPT.json | 17 |
| docs/reports/evidence/W12/W12_D_scope_20261105/pytest.txt | 2 |
| docs/reports/evidence/W12/W12_E_demo_20261105/build.txt | 1 |
| docs/reports/evidence/W12/W12_E_demo_20261105/citations.json | 731 |
| docs/reports/evidence/W12/W12_E_demo_20261105/commands.json | 19 |
| docs/reports/evidence/W12/W12_E_demo_20261105/demo_report_draft.md | 61 |
| docs/reports/evidence/W12/W12_E_demo_20261105/human_progress.json | 13 |
| docs/reports/evidence/W12/W12_E_demo_20261105/numbers.csv | 52 |
| docs/reports/evidence/W12/W12_E_demo_20261105/plan_validation.json | 146 |
| docs/reports/evidence/W12/W12_E_demo_20261105/production_mount.json | 20 |
| docs/reports/evidence/W12/W12_E_demo_20261105/verify.txt | 1 |
| docs/reports/evidence/W12/W12_E_demo_20261105/video_plan.json | 254 |
| docs/reports/evidence/W12/W12_E_demo_20261105/voice_script.txt | 11 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/build.txt | 1 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/citations.json | 731 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/commands.json | 22 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/delivery_checks.json | 91 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/human_progress.json | 13 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/human_progress_final.json | 13 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/new_files.json | 886 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/numbers.csv | 52 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/verification.json | 7 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/verify.txt | 1 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/version_note.json | 5 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/video_plan.json | 254 |
| docs/reports/evidence/W12/W12_E_demo_v2_20261105/voice_script.txt | 11 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/10028.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/11632.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/17716.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/2084.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/25580.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/25624.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/26992.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/27140.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/27872.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/29712.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/31720.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/32684.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/36320.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/36612.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/37968.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/38204.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/38664.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/9472.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/audit/9872.json | 10 |
| docs/reports/evidence/W12/W12_E_final_20261105/execution.json | 15 |
| docs/reports/evidence/W12/W12_E_final_20261105/pytest.txt | 15 |
| docs/reports/evidence/W12/W12_E_final_20261105/pytest_result.json | 211 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/17056.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/18760.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/20368.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/22372.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/2280.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/26880.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/26984.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/28148.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/31116.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/33884.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/34992.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/35264.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/35588.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/35668.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/38448.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/4384.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/5972.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/7456.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/audit/8928.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/execution.json | 16 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/pytest.txt | 23 |
| docs/reports/evidence/W12/W12_E_final_v2_20261105/pytest_result.json | 207 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/1296.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/14012.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/16332.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/20556.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/20704.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/25140.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/25240.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/25680.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/26160.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/31452.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/32656.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/33748.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/34120.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/36316.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/37828.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/38092.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/6136.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/7340.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/audit/9660.json | 10 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/execution.json | 18 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/ledger_trace.json | 14 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/ledger_trace_plugin.py.txt | 21 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/pytest.txt | 15 |
| docs/reports/evidence/W12/W12_E_final_v3_20261105/pytest_result.json | 213 |
| docs/reports/evidence/W12/W12_E_ledger_probe_20261105/audit/20096.json | 10 |
| docs/reports/evidence/W12/W12_E_ledger_probe_20261105/command.json | 8 |
| docs/reports/evidence/W12/W12_E_ledger_probe_20261105/probe.py.txt | 15 |
| docs/reports/evidence/W12/W12_E_ledger_probe_20261105/probe.txt | 7 |
| docs/reports/evidence/W12/W12_F_realscan_20261105/cer_metrics.json | 160 |
| docs/reports/evidence/W12/W12_F_realscan_20261105/run_summary.json | 12 |
| docs/reports/evidence/W12/W12_final_pytest_20261105/checks.json | 7 |
| docs/reports/evidence/W12/W12_final_pytest_20261105/pytest.txt | 10 |
| docs/reports/evidence/W12/doc_assets_20261105/agent_state_fields.csv | 48 |
| docs/reports/evidence/W12/doc_assets_20261105/agents.mmd | 9 |
| docs/reports/evidence/W12/doc_assets_20261105/cer.csv | 15 |
| docs/reports/evidence/W12/doc_assets_20261105/counts.json | 11 |
| docs/reports/evidence/W12/doc_assets_20261105/data_model.mmd | 120 |
| docs/reports/evidence/W12/doc_assets_20261105/http_endpoints.csv | 36 |
| docs/reports/evidence/W12/doc_assets_20261105/layered.mmd | 41 |
| docs/reports/evidence/W12/doc_assets_20261105/numbers.json | 1100 |
| docs/reports/evidence/W12/doc_assets_20261105/numeric_evidence.csv | 123 |
| docs/reports/evidence/W12/doc_assets_20261105/regression_latency.csv | 22 |
| docs/reports/evidence/W12/doc_assets_20261105/review_sequence.mmd | 18 |
| docs/reports/evidence/W12/doc_assets_20261105/self_check.json | 16 |
| docs/reports/evidence/W12/doc_assets_20261105/source_assets.json | 2125 |
| docs/reports/evidence/W12/doc_assets_20261105/table_fields.csv | 89 |
| docs/reports/evidence/W12/doc_assets_20261105/tables.csv | 12 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/agent_state_fields.csv | 48 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/agents.mmd | 9 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/cer.csv | 15 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/counts.json | 11 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/data_model.mmd | 120 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/http_endpoints.csv | 36 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/layered.mmd | 41 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/numbers.json | 1100 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/numeric_evidence.csv | 123 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/regression_latency.csv | 22 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/review_sequence.mmd | 18 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/self_check.json | 16 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/source_assets.json | 2193 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/table_fields.csv | 89 |
| docs/reports/evidence/W12/doc_assets_v2_20261105/tables.csv | 12 |
| scripts/w12_d02_conditions.py | 54 |
| scripts/w12_demo.py | 117 |
| scripts/w12_doc_assets.py | 206 |
| scripts/w12_human_review.py | 12 |
| scripts/w12_package.py | 142 |
| src/services/human_review.py | 144 |
| src/ui/human_review.py | 51 |
| tests/test_w12_d02_conditions.py | 47 |
| tests/test_w12_demo.py | 14 |
| tests/test_w12_doc_assets.py | 31 |
| tests/test_w12_human_review.py | 78 |
| tests/test_w12_package.py | 38 |
