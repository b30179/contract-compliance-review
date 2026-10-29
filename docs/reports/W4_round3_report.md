# W4 第三轮：边界实测与交付补齐

日期：2026-10-29。执行依据：[第三轮指令](D:/Yuki/projects/毕设-W4-Codex-开工指令-2026-10-29-第三轮.md)。基线 `252f20e`，283 passed / 125 subtests。按第①至⑤件顺序完成；版本链路和 2 秒性能指标未通过，如实留证，没有据此宣称完整业务验收通过。W5 未开始。

## 五件事逐项结论

| 顺序 | 实际结果 | 证据 | 结论 |
|---|---|---|---|
| ① README | 根目录增加官方七功能表，七行逐字对齐 W4_report §6；更新 10-29 尾注，修正仍声称未开始 W4 的当前状态 | [README](../../README.md)、[文档与保护项检查](evidence/W4/round3-20261029/final-check.json) | 通过 |
| ② 密钥扫描 | W4_report §8 只替换“完整性与密钥”一行，引用 Yuki 的 1947 文件、7 类模式、0 真实凭据命中结果 | [原扫描](evidence/W4/round2-20261028/secret-scan-w4r2.json)、[一行差异检查](evidence/W4/round3-20261029/final-check.json) | 通过；是引用 Yuki 扫描，不是本轮代码重新扫描 |
| ③ 版本归组 | 真库同一合同保存两个不同输入，distinct_input_count=2；页面无法选旧审查，直接比较两真实 ID 返回 HTTP 500，未返回差异条目 | [完整证据](evidence/W4/round3-20261029/version-compare.json)、[页面文本](evidence/W4/round3-20261029/version-ui.txt) | 链路未通过；断点已定位，未修改版本产品逻辑 |
| ④ API 性能 | 现有三格式代表样本各两次，6/6 HTTP 200，P50 5.753957s、P95/max 12.401985s；6/6 超过 2 秒 | [原始计时及全部超标样本](evidence/W4/round3-20261029/api-latency.json) | 测量完成；小于 2 秒指标未通过，未调参数 |
| ⑤ 日期来源 | 真实采购正文抽取返回 not_found / due_date=null；页面三字段留空，义务和通知均未新增。明确候选可携来源预填，人工核验保存后沿用审计链路 | [真实抽取](evidence/W4/round3-20261029/due-date-extraction.json)、[页面状态](evidence/W4/round3-20261029/due-date-ui.json) | 通过；未编造到期日，正向保存链路另由隔离测试验证 |

## 版本比较断点

实测合同归组 `47bd168c-6e4e-4251-983a-a866adcbf8b4`，两次上传为同一已有公开采购模板的 TXT 与 DOCX。它们是不同输入，不宣称已签合同的修订版本。两个审查 ID、输入 SHA、实际入库序号和归组详情均在证据 JSON。

1. `src/ui/workspace.py:116` 的 review_choices 期待 reviews 数组，而 load_diff（当前第 466 行）从 library 列表取数据；`src/persistence/repository.py:83` 的列表元数据只含 latest_review_id，没有历史 reviews。浏览器左右下拉各只有最新审查，无法选旧输入与新输入成对比较。
2. 直接 POST `/api/compare` 指定两 ID，`Repository.get_review`（第 192–198 行）返回原 result_json，没有 db_contract_id。`src/version_diff/service.py:179–182` 回退输入相关的 rule_result.contract_id，把同一数据库归组中的不同输入判为不同合同。
3. 服务端真实异常是 `ValueError: 历史版本比较必须选择同一合同的两次真实审查。`，HTTP 500 / `Internal Server Error`。差异条目数为 **null**，不能将失败记作零差异。

证据中的行号为实测时 `252f20e` 的位置；本轮日期功能插入使部分后续函数行号后移。上述版本函数和版本服务保持原实现，见 [AST/源码冻结核对](evidence/W4/round3-20261029/frozen-functions.json)。按任务要求只定位，修复由 Yuki 决定。

![同归组历史版本下拉仅有最新审查](evidence/W4/round3-20261029/version-compare.jpg)

## 同步 API 计时范围

代表集直接复用 `W3/browser-final/results.json` 的三个原文件，未截短、未生成新样本；均串行真实 multipart POST `/api/review`，mode=rule_based，实际 attempted_model_calls 全部为 0。

| 格式 | 原文件字节 | 解析字符 | 两次完整 HTTP 耗时（秒） |
|---|---:|---:|---|
| TXT | 15964 | 5840 | 4.974352 / 5.591596 |
| DOCX | 38236 | 7517 | 5.753957 / 5.881198 |
| 文字 PDF | 279774 | 13692 | 12.401985 / 8.493926 |

P50/P95 使用 nearest rank：排序后取 `ceil(p*n)-1`。计时包含文件接收、解析、规则、真实法规检索、结果落盘、MySQL 保存及 JSON 响应，不含预先的索引冷建。原始文件 SHA、服务内部时间、持久化时间、输入警告及所有超标样本均保留。六次均完成并入库，不能把这个结果扩大成全部 5–20 页合同或 LLM 时延结论。

为避开三个禁止根，运行服务使用本轮新建 `.runtime/w4-round3-20261029/app`，完整 processed 法规源逐字节复制校验后在其独立 `round3-snapshot` 中冷建。实际 23039 条，冷建 721.067674 秒，单核、below_normal；数值在计时 JSON 的 initial_health。没有复制或重建任何禁止索引。验证服务另有 Python 文件访问防护，其范围不涵盖原生 I/O；实际路径边界由明确的服务和 worker 新根配置保证，此环境差异一并披露。

## 到期日来源与保存边界

`src/services/due_dates.py:54` 从原始 Unicode 正文识别完整中文/ISO 日期的明确期限表述，保留原文及可重建偏移。不从当前日期、签署日期、封面年月或缺起算日的相对期限推算。无日期返回 not_found；多值、否定、延期或条件不明返回 needs_review，due_date 均为空。只在 extracted 且日期和证据均存在时预填。

`WorkspaceFacade.due_date_candidate`（第 217 行）先验证合同所有权、未归档状态和审查归组，再读取真实 review.rule_result.text；GET `/api/contracts/{contract_id}/due-date` 返回审查 ID、输入 SHA、来源、候选及 persisted=false。09 页按钮填入现有表单，用户核验后保存仍使用 manual 来源及已有审计，不自动插入义务或发送通知。未知日期不写数据库的非空 due_date 列。

真实采购合同供货期为“自 年 月 日至 年 月 日”空白，签订时间空白，付款/保密相对期限也缺参数；因此实际未抽取到。页面三个录入字段均为空，义务及通知前后均为 0。截图验证的是此真实空态；明确日期、人工确认及提醒候选的正向链路在 SQLite 隔离夹具中验证，没有将测试日期写入真库。

独立复核发现并修复一处本轮新增竞态：A 合同抽取迟到时可能覆盖已切换到 B 的表单。`src/ui/workspace.py:148` 的 save_obligation_from_form 保存前检查候选 contract_id 与当前选择一致，错误归组直接拒绝；切换合同清空旧字段，空候选仍允许人工录入。新增三项测试确认错误归组零写入、匹配候选和纯人工路径正常。

![真实正文未抽取到到期日，录入字段保持空白](evidence/W4/round3-20261029/due-date.jpg)

## 回归、数据影响与禁止项

- 最终全量回归：**316 passed / 160 subtests / 0 failed**，pytest 内部 296.54 秒，完整进程 312.698 秒。使用项目 `.venv`，清空测试子进程的真库配置并规范 NO_PROXY，启用 Python 文件访问防护。见 [完整输出](evidence/W4/round3-20261029/pytest-final.txt)、[运行记录](evidence/W4/round3-20261029/pytest-final.json)。
- 33 项新增测试：日期解析 20 项（35 subtests）、来源/权限/人工保存/竞态 13 项。原 283 节点完整保留，见 [节点对照](evidence/W4/round3-20261029/collection-comparison.json)。原有 125 subtests 未减少。
- 第一轮全量回归为修复保存竞态被主动中止，未当作成功；[原日志](evidence/W4/round3-20261029/pytest-interrupted-before-source-guard.txt)及退出记录保留，最终结果来自修正后的重跑。
- 指定外部静态脚本可达，`--label w4r3 --stage static` 五项均判定已修；没有修改该脚本。该检查不能替代业务行为验收。
- 真库只新增本轮真实公开样本产生的 3 个合同归组、8 次审查和 101 条 finding。表计数从 contracts=4/reviews=12/findings=164 到 7/20/265；users、obligations、audits、notifications 仍为 0。计数来源：[开始前](evidence/W4/round3-20261029/environment.json)、[上传计时后](evidence/W4/round3-20261029/environment-after-code.json)。未删库、清库、重建空库或执行迁移。
- 1128 个保护文件 SHA256 无变化，包含原始资料、原审查、封存 W3/W3.1 报告、Yuki 扫描和指定用户文件；`tests/test_w3_app.py` 当前 120 秒基线原样保留。见 [final-check](evidence/W4/round3-20261029/final-check.json)。
- 三个禁止索引未作为本轮查询、复制或重建目标，也未对它们进行目录扫描或内容哈希。所有新增法规索引和审查落盘均在本轮 `.runtime`；原 data/reviews 未修改。
- 两份指定未跟踪文件不删、不提交；Yuki 原有扫描证据只引用并保留未跟踪状态。没有改系统配置、计划任务、W5 功能或 push。本轮临时服务、浏览器验证已结束，临时会话文件已移除。

空库从零恢复继续跳过，必须另行授权；完整业务人工验收也未由本轮五项工作替代。
