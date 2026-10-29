# W4 第五轮：差异标签修复与回归口径统一

日期：2026-10-29。任务：[第五轮指令](D:/Yuki/projects/毕设-W4-Codex-开工指令-2026-10-29-第五轮.md)。基线 `271ff87`，323 passed / 160 subtests；本轮提交 `e5f34c3`。

## 改动与验证结论

| 事项 | 改动及实测 | 证据 |
|---|---|---|
| ① 标签映射 | 只修改 src/ui/workspace.py 的 render_diff，优先实际 change 字段；第四轮13条只读差异离线渲染得到删除1、修改12，左右条款原文及逐行 diff 未变 | [离线核对](evidence/W4/round5-20261029/render-check.json)、[真实函数输出](evidence/W4/round5-20261029/rendered-diff.html) |
| ② 回归测试 | 新增 tests/test_w4_diff_labels.py，5项、14 subtests定向通过；最终全量328 passed / 174 subtests / 0 failed / exit 0 | [定向输出](evidence/W4/round5-20261029/pytest-targeted.txt)、[全量输出](evidence/W4/round5-20261029/pytest-final.txt)、[进程记录](evidence/W4/round5-20261029/pytest-final.json) |
| ③ 口径统一 | §5只补给定第四轮323/160/284.12秒行；§8门禁改为第四轮323/160及w4r4静态命令，性能行原样保留 | [W4报告](W4_report.md)、[范围及保护核对](evidence/W4/round5-20261029/final-check.json) |

## 标签与兼容行为

已先核对 src/version_diff/service.py：line_diff、clause_diff 的实际字段均为 change，取值 added、removed、modified、unchanged；没有改后端判定、compare_reviews 或 load_diff。

| change | 中文标题 | 原有/中性样式类 |
|---|---|---|
| added | 新增 | diff-add |
| removed | 删除 | diff-remove |
| modified | 修改 | diff-change |
| unchanged | 未变 | diff-unchanged；不改CSS，沿用基础样式 |

源码位置：render_diff 第657行，映射第664–667行，优先级及兜底第669–674行。未新增函数外的辅助函数或常量。缺少 change 才回落 kind/tag/operation；空值或未知值显示“差异”，不抛缺字段异常。真实 change=unchanged 保留原文块并显示“未变”；旧路径 kind=equal/unchanged 继续沿用原先隐藏行为。左右原文、条款详情JSON及unified_diff的拼装未修改。

五个测试均调用真实渲染函数；删除和修改样本由真实 compare_texts 生成，另外覆盖四类标题、主字段优先级、缺字段/空值/未知值、旧字段兼容、HTML转义、原文重建及输入不变。测试名：

- test_added_and_unchanged_titles_keep_their_clause_pairs
- test_removed_real_clause_renders_deleted_title
- test_modified_real_clause_renders_modified_title
- test_missing_empty_unknown_and_legacy_fields_have_safe_fallbacks
- test_original_clause_line_output_and_input_object_remain_unchanged

## 测试与证据范围

定向：`5 passed, 14 subtests passed in 23.57s`，exit0。全量：`328 passed, 174 subtests passed in 192.14s (0:03:12)`，exit0，完整进程203.274秒。全部使用项目 `.venv/Scripts/python.exe`；测试子进程清空真库配置、关闭LLM并规范NO_PROXY，不改系统环境。原323节点全部保留，新增5，见 [节点对照](evidence/W4/round5-20261029/collection-comparison.json)。

`--label w4r4 --stage static` 已在最终提交 `e5f34c30ad175394bd07a760b86aa57ed0c395ab` 上实跑，坑⑤入口、坑⑥defer、坑⑦a独立worker、坑⑦b准备提示及异常日志五项均已修，exit0。见 [完整输出](evidence/W4/round5-20261029/static-check.txt)、[提交及执行记录](evidence/W4/round5-20261029/static-check.json)。没有改静态脚本。

离线核对只读取第四轮原始JSON，不创建新审查、不运行服务或浏览器，不声称完成页面浏览器复验。首次核对脚本误把展开的JSON也计入原文块，导致断言失败；收紧选择器后原文逐字相等。首次失败原因保留于 [attempt1](evidence/W4/round5-20261029/render-check-attempt1.json)，未为此修改产品。

## 口径与提交白名单的解释

任务一处要求git stat只含UI、测试、W4报告三个文件，另要求新证据及独立报告。因此本轮仅提交这三个白名单文件；本报告及round5证据写入本地，保持未跟踪，不混入提交。实际清单见 [git show --stat](evidence/W4/round5-20261029/git-show-stat.txt)。主人原有三个未跟踪文件仍保留，不删、不改、不提交。

任务明确给定“第四轮 323/160/284.12秒”行，另一句称“第五轮那一行”。按具体给定内容补第四轮行，本轮第五轮实际328/174只记录于本报告及新证据，没有擅自将§8门禁改为未指定的新数字。

§5新增原文：

```text
| 第四轮 版本比较修复后 | 323 passed / 160 subtests / 0 failed | 284.12 秒 | [step-round4](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round4-20261029/pytest-final.txt) |
```

§8门禁从第二轮283/125、w4r2同步为第四轮323/160、w4r4；历史行没有删除或修改。性能行与基线逐字相同，继续使用第三轮实测P50 5.753957s / P95及max 12.401985s，不承诺2秒。范围、冻结函数、保护文件、全部链接及用户文件状态由 [final-check](evidence/W4/round5-20261029/final-check.json)记录。

## 仍未完成与未越界事项

已签真实修订合同代表集、人工金标准及完整业务人工验收仍未完成，2秒指标不再承诺；不宣布W4整体验收完成。九页浏览器探针按指令不跑，交由Yuki统一调度，本轮没有浏览器验证结论。

未连接或写入真实库、未改审查归组；未查询、复制或重建三个禁止索引根，也未做其目录扫描或内容哈希。未改 test_w3_app.py 的120秒基线、repository.py、version_diff/service.py、api/workspace.py、rag/index.py或index_worker.py。空库恢复继续跳过；未开始W5，未写论文/PPT/视频材料，未push。
