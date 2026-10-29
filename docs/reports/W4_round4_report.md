# W4 第四轮：归组历史比较修复与性能口径更新

日期：2026-10-29。执行依据：[第四轮指令](D:/Yuki/projects/毕设-W4-Codex-开工指令-2026-10-29-第四轮.md)。基线 `5b5dc08`，316 passed / 160 subtests。按第①、②、③件顺序完成；本轮没有开始 W5，也不代表 W4 完整业务验收完成。

## 三件事结论

| 顺序 | 实际结果 | 证据 | 结论 |
|---|---|---|---|
| ① 版本比较 | 真库同一归组的 TXT/DOCX 两次不同输入均可从左右下拉选择；真实点击与 API 比较均 HTTP 200，返回 13 条差异（删除1、修改12、新增0、未变0） | [比较 JSON](evidence/W4/round4-20261029/version-compare.json)、[浏览器请求与条目数](evidence/W4/round4-20261029/browser-comparison.json)、[下拉截图](evidence/W4/round4-20261029/version-dropdown.jpg)、[结果截图](evidence/W4/round4-20261029/version-compare.jpg) | 历史比较链路通过；显示类别标签仍有待办，见下文 |
| ② 性能行 | W4_report §8 仅替换“性能指标”一行，引用第三轮规则模式实测 P50 5.753957s / P95及max 12.401985s；明确不承诺2秒，未调整参数或重新凑数 | [原始计时](evidence/W4/round3-20261029/api-latency.json)、[单行变更核对](evidence/W4/round4-20261029/final-check.json) | 文档更新通过；2秒指标仍未通过 |
| ③ README | 第④行改为归组内不同输入的历史比较已实测通过，保留已签真实修订合同代表集尚缺；同步最新报告链接 | [README](../../README.md)、[文档核对](evidence/W4/round4-20261029/final-check.json) | 通过 |

## 两个断点的修复

`src/persistence/repository.py:192` 的 get_review 在原深拷贝结果上补数据库权威 db_contract_id、filename，不修改原 result_json、输入标识、摘要或磁盘文件。`compare_reviews` 优先读数据库归组号的原业务判定保持原样，不允许任意两个审查跨组比较。

选择“列表返回轻量历史元信息”这一条数据通路：`_contract_dict`（第83行）返回 `_review_meta` 数组，其 Review 查询加 `defer(Review.result_json)`；get() 复用同一结果，去掉重复的完整 Review 排序查询。页面 load_diff 继续调用 library，未另改为逐个请求详情。UI 的 review_choices（第116行）展示真实审查序号及 filename，最新审查只列一次。

新增7项隔离回归覆盖同归组不同输入的 HTTP200、历史选项唯一、跨组拒绝、越权/归档404、所有列表/详情 SELECT 不读取大JSON或触发懒加载、嵌套拷贝不改存储、权威归组号覆盖 payload 同名字段。原三处完整对象相等断言调整为“新增数据库元信息正确＋其余原结果相等”，不可变性及权限检查继续保留。`tests/test_w3_app.py` 整文件未改。

## 真库及页面实测

合同归组：`47bd168c-6e4e-4251-983a-a866adcbf8b4`。以下均为本轮实际上传产生的审查：

| 侧别 | 审查ID | 审查序号 | 真实输入 |
|---|---|---:|---|
| 左 | `6d3cac48-4f71-41bd-9798-c04e4f2cb14c` | 5 | `t20221017_2837494.txt` |
| 右 | `37d76011-bc57-40f7-b41c-3262f9c8537e` | 6 | `P020221017541265260286.docx` |

两个 SHA 不同且均保留在证据 JSON；左右结果的 db_contract_id 相同。它们来自同一既有公开模板的两种载体，不推定签署或法律修订事实，审查序号也不是已签版本号。

真实浏览器选择左右输入并点击“比较版本”，捕获 `/ui/06-version-diff/gradio_api/queue/join` 的两个真实 ID 及 HTTP200，页面返回13条原文对照。另一次真实 POST `/api/compare` 同样 HTTP200，counts 为 added=0 / removed=1 / modified=12 / unchanged=0；两侧逐行原文重建及条款顺序四项校验均为 true。difference_count 的定义为 added＋removed＋modified；若失败应为 null，本轮实际为 **13**。

实测开始前全库为 **7 个归组 / 20 次审查 / 265 finding**，owner_kind 为 anonymous4、legacy3，见 [环境证据](evidence/W4/round4-20261029/environment.json)。当前浏览器只可见 **3 个归组 / 10 次审查**，见 [身份范围列表](evidence/W4/round4-20261029/library-scope.json)；不能把3写成全库总数。此列表7087字节，仅含审查元信息，没有 result_json 或 rule_result。本轮在已有归组追加两次真实审查，没有创建用户、假日期或合成业务结果。

![归组内不同输入比较成功](evidence/W4/round4-20261029/version-compare.jpg)

## 性能数字的适用范围

只引用第三轮既有测量：LLM关闭、mode=rule_based，TXT/DOCX/文字PDF各两次，6/6超过2秒；nearest-rank P50 5.753957s、P95/max 12.401985s。规则阶段包含输入处理、真实检索与规则流程，不能把 rule_seconds 当作单独检索耗时。本轮未重新测试或调整检索、模型、并发及超时参数；准确性与人工金标准仍未验收。

验证服务运行于 `.runtime/w4-round4-20261029/app`。只复制第三轮 Codex 自建运行快照的7个文件（407425243字节），逐文件哈希核对，源副本未变；只调整本轮复制件 manifest 中的路径，再由真实 worker 校验并查询。就绪结果为 reused / 23039条 / 46.544295秒，见比较证据 initial_health 与 [复制记录](evidence/W4/round4-20261029/snapshot-copy.json)。这不是生产索引重建或本轮审查性能承诺。三个禁止索引根未参与查询、复制或重建。

## 回归与完整性

- 最终全量：**323 passed / 160 subtests / 0 failed**；pytest内部284.12秒，进程304.141秒。见 [完整输出](evidence/W4/round4-20261029/pytest-final.txt)、[运行记录](evidence/W4/round4-20261029/pytest-final.json)。使用项目 `.venv`，测试子进程清空真库配置并规范NO_PROXY；未改系统环境。
- 原316个节点全部保留，新增7个，见 [节点对照](evidence/W4/round4-20261029/collection-comparison.json)。定向三文件回归31 passed / 11 subtests，45.15秒。
- 指定 `--label w4r4 --stage static` 五项通过，原始输出见 [static-check](evidence/W4/round4-20261029/static-check.txt)。脚本可达，没有为它修改仓库或外部脚本。
- 保护文件、原有用户改动及文档范围检查见 [final-check](evidence/W4/round4-20261029/final-check.json)。三个原有未跟踪文件不删、不提交；测试120秒基线不动。未迁移或删除真库，未碰W5；本轮服务、浏览器和临时会话文件在验证后结束。

## 新发现与明确待办

新发现的显示层问题：`src/ui/workspace.py:668` 的 render_diff 只读取 kind/tag/operation，而实际条目使用 change；本轮页面的13个标题因此统称“差异”，没有显示删除/修改类别。后端类型、计数及原文对照已真实返回，链路修复通过；该既有显示映射本轮未扩展修复，须单独处理。

**未通过/待办：** 三类变动的页面标签映射、已签真实修订合同代表集、代表集准确性及人工金标准、完整业务人工验收仍未完成；2秒指标不再承诺。空库从零恢复本轮明确跳过，必须另行授权。W5仍未开始，不把本轮称为W4整体验收完成。
