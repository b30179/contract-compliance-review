# W13 交付回报

按任务书 §9 的八项回报整理。末次全量回归结束于 2026-11-07T13:33:32.589605+08:00。

## 1 B0 提交与基线

B0 两条提交为 a03e067（工作台改版）和 395dbb0（开题编排、回放与本机自检）。开工实际 HEAD 为 be3c883，其父提交为任务书预期的 0097410，增加内容为 W13 指令文件。

基线 B 为 663 passed / 261 subtests / 0 failed。pytest 内部 204.70 秒，外部墙钟 209.616 秒。

| 阶段 | passed | subtests | failed | pytest 原始摘要 | 外部墙钟秒 | 原始日志 |
| --- | ---: | ---: | ---: | --- | ---: | --- |
| 基线 B | 663 | 261 | 0 | 663 passed, 261 subtests passed in 204.70s (0:03:24) | 209.616 | [baseline_20261106](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/baseline_20261106/pytest.txt>) |
| A | 663 | 261 | 0 | 663 passed, 261 subtests passed in 212.95s (0:03:32) | 220.635 | [a_pytest_20261106](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/a_pytest_20261106/pytest.txt>) |
| B | 677 | 261 | 0 | 677 passed, 261 subtests passed in 219.86s (0:03:39) | 225.412 | [b_pytest_20261107](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/b_pytest_20261107/pytest.txt>) |
| C 修复后 | 681 | 261 | 0 | 681 passed, 261 subtests passed in 240.72s (0:04:00) | 247.159 | [c_pytest_r2_20261107](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/c_pytest_r2_20261107/pytest.txt>) |
| D 完整重跑 | 681 | 261 | 0 | 681 passed, 261 subtests passed in 305.19s (0:05:05) | 318.172 | [d_pytest_r2_20261107](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/d_pytest_r2_20261107/pytest.txt>) |
| E 最终 | 681 | 261 | 0 | 681 passed, 261 subtests passed in 317.30s (0:05:17) | 325.765 | [e_pytest_20261107](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/e_pytest_20261107/pytest.txt>) |

C 首次全量为 676 passed / 261 subtests / 4 failed。仓库外输出限制误拦测试临时目录，修复将限制放回命令行入口，原测试与门槛保留。D 首次全量退出码 1，日志只有进度，没有完整测试摘要，未计入通过。原日志分别保留于 [pytest.txt](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/c_pytest_20261107/pytest.txt>) 与 [pytest.txt](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/d_pytest_20261107/pytest.txt>)。

## 2 A 数字复核与初次差异

首次核验 33 MATCH / 13 MISMATCH，共 46 项。原始 JSON 与报告从提交 1fab6d5 按原字节恢复到独立目录，来源和 SHA256 见 [origin.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/number_check_initial_20261106/origin.json>)。

| 原始差异 ID | 初次文档值 | 原始证据值 | 原因 |
| --- | --- | --- | --- |
| reuse-17 | 未列／无同轮记录 | 17.17 | 速查表未列该数值 |
| reuse-5 | 未列／无同轮记录 | 未列／无同轮记录 | 指定归档只有 17.17 秒的原始计时，5.75 秒见外部答辩预案，缺同轮原始计时 |
| rebuild | 未列／无同轮记录 | [426.276283,721.067674] | 两次原始耗时分属不同条件，均无法确认所述约 580 秒 |
| endpoints | 未列／无同轮记录 | {"workspace":31,"legacy":4,"total":35} | 速查表未列该数值 |
| business_tables | 未列／无同轮记录 | 8 | 速查表未列该数值 |
| authentication_tables | 未列／无同轮记录 | 3 | 速查表未列该数值 |
| total_tables | 未列／无同轮记录 | 11 | 速查表未列该数值 |
| table_fields | 未列／无同轮记录 | 88 | 速查表未列该数值 |
| agent_nodes | 未列／无同轮记录 | 6 | 速查表未列该数值 |
| state_fields | 未列／无同轮记录 | 47 | 速查表未列该数值 |
| chapter4-endpoints | 34 | 35 | 数值不同 |
| chapter4-reuse-5 | 5.75 | 未列／无同轮记录 | 指定归档缺 5.75 秒的同轮原始计时 |
| chapter4-rebuild | 580 | [426.276283,721.067674] | 仅有两个不同条件的归档计时 |

末次复核为 44 MATCH / 0 MISMATCH，另有 4 项撤回的旧断言，单列 withdrawn，未计入 MATCH。新增两项将归档重建耗时与各自法条数一起核对。44 条 checks 的 status 均为 MATCH/MISMATCH。末次原始输出见 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/number_recheck_20261107/checks.json>)。

归档确认 426.276283 秒对应 23,160 条，721.067674 秒对应 23,039 条。任务书 A1 后续版本写两次均 23,039 条，与第一份原始记录冲突，本次按各自归档陈述。公开扫描件仍使用视觉转写参考口径。

## 3 B 人工复核工作台

新增 tests/test_w13_human_review.py 的 8 项测试，旧 W12 人工复核 7 项也通过。B 阶段工作区全量为 677/261/0，当时同时收集到并发加入的 6 项 C 测试。最终 681 项包括基线 663 项及本轮 B/C 共 18 项新增测试。

批次导入、进度、未复核／已完成／我复核的筛选和一键标注包导出已接线。自动浏览器在实际 Gradio 页面验证导入批次、显式保存和 ZIP 下载，ZIP 含 JSON 和 CSV。使用隔离合成版本对及测试身份，正式台账和锁文件哈希前后相同。回执见 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/human_review_ui_20261107/checks.json>)。

最后一次 --progress 的关键输出如下。

```json
{
  "total_pairs": 28,
  "reviewed_pairs": 0,
  "unreviewed_pairs": 28,
  "total_edits": 30,
  "reviewed_edits": 0,
  "agreement": {
    "rate": null,
    "comparable_pairs": 0,
    "agreed_pairs": 0,
    "reason": "尚无人工复核，无法计算一致率。"
  }
}
```

一致率为 null，因为没有至少两名复核人对同一版本对的完整独立判定。完整进度和只读校验见 [progress.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/final_scope_20261107/progress.json>) 与 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/final_scope_20261107/checks.json>)。

## 4 C 脱敏与标注工具

验收使用本地合成的文字层 PDF、图片和纯扫描 PDF，各检出并遮蔽八类字段。重 OCR 未检出完整证件号、手机号、邮箱或卡号模式。清单只含类型、页码、坐标、识别命中位置与占位符。自动定位仍需逐页人工检查，手写或 OCR 误识别可能漏检。

清单为 [desensitization_manifest.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/desensitize_20261107/desensitization_manifest.json>)，回执为 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/desensitize_20261107/checks.json>)。原件和副本留在 D:/Yuki/logs/w13_desensitize/acceptance_r2_20261107/。

十列 UTF-8 空模板为 [annotation_template.csv](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/annotation_template_20261106/annotation_template.csv>)，填写说明为 [README.md](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/annotation_template_20261106/README.md>)。种子脚本实际导入 0 行，data/eval/w13_insurance_labels.csv 未生成。有行时需显式确认人工来源及脱敏状态，错列、缺必填项、示例 ID 和重复记录会拒绝导入。

## 5 D 十页截图

截图目录为 [screenshots_20261106](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106>)，分辨率均为 1440×960。

| 页面 | 文件 |
| --- | --- |
| 工作台总览 | [dashboard.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/dashboard.png>) |
| 上传审查 | [upload.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/upload.png>) |
| 审查原文 | [review.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/review.png>) |
| 协作审查 | [collaboration.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/collaboration.png>) |
| 合规报告 | [report.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/report.png>) |
| 版本对比 | [version-diff.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/version-diff.png>) |
| 审查统计 | [analytics.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/analytics.png>) |
| 合同资料库 | [auth-library.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/auth-library.png>) |
| 履约提醒 | [obligation.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/obligation.png>) |
| 人工复核 | [human-review.png](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/human-review.png>) |

十页可见正文和可见表单值的敏感模式扫描为 0 命中；原文、报告、人工复核三张 PNG 的 OCR 抽查也为 0 命中。十张哈希与 checks.json 一致。见 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/checks.json>) 和 [spotcheck.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/screenshots_20261106/spotcheck.json>)。

使用实际工作台工厂、独立 SQLite、三条法规的新隔离索引和两个合成版本，模型调用 0 次。成功采集前全机 CPU 为 22.29%，端口 17860 由本轮预留。前两次版本下拉定位失败，最终通过上传双文件入口得到实际差异再截图，失败回执保留于 [d_capture_attempts_20261107](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/d_capture_attempts_20261107>)。10 页无缺失。

## 6 E 各处改动与规模

- docs/reports/W9_答辩数字速查.md 第 58 行统一 35=31+4，注明 grep 34、字体端点当前 :57 与冻结清单 :112。第 61 行分列两轮重建的耗时与条数。冻结九页行的命令读取冻结快照 ui_pages。本轮累计 6 行增加、4 行删除，保持 LF。
- docs/plans/毕设-W9-Codex-开工指令-2026-10-30.md 第 92 行仅替换“同一段文字在同一区域内最多出现一次”，为 1 行增加、1 行删除，保持 LF。
- scripts/w13_verify_numbers.py 第 173、218 行补两轮归档重建及条数核对，第 282 行使用 withdrawn_count，撤回项与测量结论分开。c02f080 到已提交版为 34 行增加、9 行删除，末尾元字段修正另为 1 行增加、1 行删除。
- E3 实查活动代码旧名 0 命中，W10 改名说明和历史原始证据保留。docs/reports/W13_项目体检报告.md 第 41、42、47 行同步 E 已复核、实际 UI 自动化验证和最新说明书文件信息，本次为 3 行增加、3 行删除。
- 说明书第 4 章表 4-1、4.7.1 与附录二统一字体端点的计入口径，局部调整架构表四列固定宽度。保留最新 6.11 节，DOCX 包只变更 word/document.xml。本机 Word 重导出同名 PDF，分页由前件 51 页变为 47 页。原件备份及校验见 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/e_document_20261107/checks.json>)。

现行说明书为 [DOCX](<D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx>) 和 [PDF](<D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.pdf>)，分别为 110848 字节及 1193921 字节。W9 原始证据没有整文件 diff。

## 7 约束与冲突披露

五条规则及权重/等级、既有 bench 门槛、OCR 布局源文件和依赖文件与基线 B 按字节一致。两条草案未进入产品 RULES。本轮使用新的临时隔离根，受保护代码哈希见 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W13/final_scope_20261107/checks.json>)。

本次 Codex 只执行 B0 两条授权提交。期间 Yuki 接手产生 eb8238e（B/C/D）、4adfbad（收口证据）和 9f0c0bf（体检报告）。末尾 E 补核、报告及新回执留在工作区，Codex 未 push。

当前分支存在与“既有证据只追加”约束冲突的并发改动。26a8b54 改写 W12 collector/2026-11-06 的 checks.json、run.json；419c573、a284f22、4adfbad 更新原路径 number_check_20261106/checks.json。本次保留这些已提交状态，将首次 A 原件从 Git 恢复到独立新目录，末次复核写入 number_recheck_20261107。历史证据改写不能表述为始终只追加。

另有 A1 对两轮重建条数“均 23,039”的口径冲突，已按原始记录分别写 23,160 和 23,039。原始失败及缺完整结论的日志均保留，后续通过结果使用新目录。

## 8 未完成

未完成的人工事实包括正式版本复核（0/28 组）和真实保险条款人工标注（0 行）。本轮 C 验收使用合成夹具，真实保险原件的逐页脱敏验收等待样本。真实人工判定与业务结果没有由脚本代填。
