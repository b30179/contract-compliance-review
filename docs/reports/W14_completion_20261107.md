# W14 八项交付回报

执行任务书为仓库 W14 2026-11-07 版本；按 §1—§8 顺序推进。以下按 §9 的八项逐条回报，不把跳过、未适用或未完成记为通过。

## 1. B0 与全量基线

开工 HEAD `132c5f3976a14d325b9c40c9032af13744de6471`，父提交 `a2862f7`，工作区干净。W13 遗留单独提交的条件未触发，**B0 无新增提交**。本轮 Codex 未执行 git commit 或 push。

首轮基线进程在完整摘要前退出，原因未确定，不计通过；原始日志与中断说明在 `evidence/W14/baseline_20261107/`。用新标签完整重跑后的基线 B 为 693 passed / 261 subtests / 0 failed。

| 阶段 | passed | subtests | failed | pytest 秒 | 墙钟秒 | 原始日志 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| B 基线 | 693 | 261 | 0 | 251.11 | 256.482 | [pytest.txt](evidence/W14/baseline_r2_20261107/pytest.txt) |
| A | 702 | 261 | 0 | 203.95 | 208.883 | [pytest.txt](evidence/W14/a_pytest_20261107/pytest.txt) |
| B 任务 | 708 | 261 | 0 | 188.61 | 193.423 | [pytest.txt](evidence/W14/b_pytest_20261107/pytest.txt) |
| C | 708 | 261 | 0 | 191.32 | 196.31 | [pytest.txt](evidence/W14/c_pytest_20261107/pytest.txt) |
| D | 717 | 261 | 0 | 193.86 | 198.805 | [pytest.txt](evidence/W14/d_pytest_20261107/pytest.txt) |
| E 首轮 | 722 | 261 | 0 | 193.25 | 198.525 | [pytest.txt](evidence/W14/e_pytest_20261107/pytest.txt) |
| E 最终 | 723 | 261 | 0 | 204.46 | 210.029 | [pytest.txt](evidence/W14/e_pytest_r2_20261107/pytest.txt) |

每次阶段全量均未低于 B；最后 723 = 原 693 + 新增 30 个测试。E 首轮后补 Windows 换行兼容用例，再完整复跑，未把 722 的旧回执当作最终 723 的证据。

## 2. A：CI 四组

本机命令：`.venv/Scripts/python.exe -B scripts/ci_local.py`，可用 `--out-dir` 指定新的输出目录。首次指定目录 `ci_20261107` 与第二轮 `ci_r2_20261107` 原件保留；最终输出为 [ci_final checks.json](evidence/W14/ci_final_20261107/checks.json)。

| 组 | 结论 | 耗时秒 | 实测范围 |
| --- | --- | ---: | --- |
| 回归子集 | PASS | 226.147 | 674 passed, 18 skipped, 31 deselected, 1 warning, 253 subtests passed in 194.11s (0:03:14) |
| 数字核对 | PASS | 0.367 | 43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN |
| 引用体检 | PASS | 6.316 | 1605 处引用，活动错误 0；历史/任务目标 27 条单列 |
| DOCX 表格 | NOT_APPLICABLE | 0.089 | docs 下 0 个 DOCX，没有宣称检查过仓库外说明书 |

四组总墙钟 232.924 秒；这是本机同脚本实测，不含 GitHub 安装依赖时间。DOCX 判定的等列/错列、空目录，以及引用判定、失败汇总、跳过不计通过都有夹具覆盖。

### 跳过清单与实际判定依据

`skipped_requires_model` 的完整清单为 **[]（0）**。本次 pytest 没有观察到必须读取真实 PaddleX 权重的用例；真实 RapidOCR 小图用例在资源受限环境实跑通过，继续纳入 CI。不得把虚拟 SDK/协议用例称作原生 PaddleX 模型实测。

其他未纳入通过数的完整清单都在最终 checks.json：`skipped_requires_data` 46 条，`skipped_requires_optional_sdk` 3 条，`skipped_other` 0 条。31 个显式 deselect 与 18 个运行时 skip 均不算 passed。可选 SDK 三条为：

- `tests/test_w7_adversarial.py::W7AdversarialTests::test_injected_missing_dependency_is_a_real_worker_startup_failure`。资源不可用实际试跑失败；原始异常已被测试内工作线程/业务层捕获，故以显式排除列出，不转记为通过。基线 B 全量通过。
- `tests/test_w8_adversarial.py::W8AdversarialTests::test_background_native_stdout_does_not_corrupt_real_worker_protocol`。资源不可用实际试跑失败；原始异常已被测试内工作线程/业务层捕获，故以显式排除列出，不转记为通过。基线 B 全量通过。
- `tests/test_w8_adversarial.py::W8AdversarialTests::test_injected_table_failure_performs_only_explicitly_tagged_fallback`。资源不可用实际试跑失败；原始异常已被测试内工作线程/业务层捕获，故以显式排除列出，不转记为通过。基线 B 全量通过。

判定过程：实际 collect-only 后，逐用例在语料/模型/可选 SDK 不可用的环境运行；首轮 32 failed / 651 passed / 18 skipped 的日志原样保留。核对资源请求与失败栈后，31 条确实依赖本机资源的用例写入 `docs/ci/resource_profile.json` 并绑定源码指纹。另 1 条 RapidOCR 因探测器误拦可选目录枚举而失败，修复探测器后实跑通过，没有为了绿色结果排除它。指纹仅容许同源码 LF/CRLF 表示，其他变化会使清单失效。

Actions 配置为 `.github/workflows/ci.yml`：windows-latest、Python 3.11，先安装原 requirements.txt，再按用户明确授权安装既有 pytest==9.1.1，然后运行同一 CI 脚本。job 与步骤注明不含原生模型实测；artifact 仅 checks.json（本次 144367 字节），不上传数据、模型、扫描原件或截图。

pytest 条件依据：[GitHub 官方 Python 工作流文档](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)。本轮没有 push，**GitHub Actions 远端实跑未完成**，没有运行 ID 或远端耗时。

## 3. B：扫描件标注任务与对齐

任务包：[tasks.json](evidence/W14/annotation_tasks_20261107/tasks.json)；模板：[annotation_template.csv](evidence/W14/annotation_tasks_20261107/annotation_template.csv)；报告：[OCR 对齐](W14_OCR对齐报告_20261107.md)。

共 29 页任务，其中 10 页有视觉转写参考，19 页没有参考，CER/差异数保持 null。参考文本是视觉模型转写，不是人工金标准；人工校订页数为 0，29 行模板的人审字段、姓名及时间均为空。正文和每页对齐明细只写在仓库外 `D:/Yuki/logs/w14_annotation_tasks/20261107_195927_768002/`。

十页逐页重算均与归档值一致：宏平均 CER 1.4803%、alnum CER 1.0238%。总编辑 41：数字 0、标点/符号 22、中文 19、其他 0。小数点差异 2、千分位候选 2、异体/兼容字形候选 1 是编辑的子类别，不再叠加到 41。手写与数字图像几何错位为未评估/null。只描述这十页已裁剪的印刷体区域，不能外推到全部 29 页。

真人操作：将模板复制到上述本机目录后填写；对照合法持有的原件校订本机参考/识别文字，另存新文件并填写实际复核人和时间。整页文字保留在仓库外，不在仓库模板内粘贴全文。

## 4. C：演示截图

[截图目录](evidence/W14/demo_assets_20261107/)；[素材说明](W14_演示素材说明.md)。实际重新运行十页，均为 1360×820 的页面级截图：

| 页面 | 文件 | 图片 PII/token 命中 | 二次 OCR | 地址栏 |
| --- | --- | ---: | --- | --- |
| 工作台总览 | [dashboard.png](evidence/W14/demo_assets_20261107/dashboard.png) | 0/0 | 未抽检 | 无 |
| 上传审查 | [upload.png](evidence/W14/demo_assets_20261107/upload.png) | 0/0 | 未抽检 | 无 |
| 审查原文 | [review.png](evidence/W14/demo_assets_20261107/review.png) | 0/0 | 0 命中 | 无 |
| 协作审查 | [collaboration.png](evidence/W14/demo_assets_20261107/collaboration.png) | 0/0 | 未抽检 | 无 |
| 合规报告 | [report.png](evidence/W14/demo_assets_20261107/report.png) | 0/0 | 0 命中 | 无 |
| 版本对比 | [version-diff.png](evidence/W14/demo_assets_20261107/version-diff.png) | 0/0 | 未抽检 | 无 |
| 审查统计 | [analytics.png](evidence/W14/demo_assets_20261107/analytics.png) | 0/0 | 未抽检 | 无 |
| 合同资料库 | [auth-library.png](evidence/W14/demo_assets_20261107/auth-library.png) | 0/0 | 未抽检 | 无 |
| 履约提醒 | [obligation.png](evidence/W14/demo_assets_20261107/obligation.png) | 0/0 | 未抽检 | 无 |
| 人工复核 | [human-review.png](evidence/W14/demo_assets_20261107/human-review.png) | 0/0 | 0 命中 | 无 |

每张实际 PNG 用 RapidOCR 提取文字后做敏感模式扫描；原文、报告、人工复核三页以 1.5 倍内存缩放复检，命中均为 0。同引擎重检不是独立人审。实际隔离 SQLite、三条法规副本的新索引、合成合同输入；正式 data/indexes 未写入、不连真库、LLM 请求 0。

**至少 3 张真实地址栏截图未完成，实际 0 张。** Computer Use 对唯一选定的隔离 Chrome 原文窗口截图时，自动安全检查无法可靠确认当前 Windows 浏览器 URL 而拒绝操作。此后停止原生窗口操作，未改用其他原生方式重试；遵照 C1 的替代分支交付无头页面截图，没有绘制地址栏。失败记录见 [attempt_3.json](evidence/W14/c_capture_attempts_20261107/attempt_3.json)。

首次 CPU 55.39% 超过沿用的 45% 门槛而未启动，原记录保留；成功页面采集前 CPU 26.95%。另一次相对临时路径尝试中断后，修正为绝对路径并取得页面进展。全部失败/中断日志保留。

## 5. D：来源与历史引用

[来源实测报告](W14_采集来源扩展_20261107.md)；[逐条引用清理](W14_历史遗留引用清理_20261107.md)。新增显式注册的可用入口：

- [太平洋人寿官网公开条款 PDF](https://life.cpic.com.cn/upload/resources/file/2025/07/31/88371.pdf)：GET 无登录。首轮 9 页/文字层 9705 字，登记指纹；第二轮按 SHA 去重。
- [福田政府公开合同附件](https://www.szft.gov.cn/attachment/0/811/811307/9039847.pdf)：GET 政府 HTTPS 公开附件；本轮接入采集器。这是 W12 已有来源，不是新增独立评测样本。

首轮江苏 HTTPS 附件失败（连接重置证据单列），没有绕过 WAF；后续选择可用的福田 HTTPS 路径。第二轮实测 1 份扫描候选、1 份 SHA 重复、0 错误。原件与完整工作状态只在本机新目录，沿用原去重状态种子，未写回共享原状态。两轮均 --dry-run --no-notify：OCR 和规则未执行，原始 stdout 的 hits=0 不作为实际检出为零的结论，外部消息 0。

引用初检 25 条中 13 条是 .py.txt/.jsonl 截断误报；修正解析器后按真实 12 个目标逐条记录。原入口行号改为 src/api/app.py:67/:78；本机历史脚本指向已验证的 D:/Yuki/scripts/ 实际位置；撤销脚本和未入库文档加精确历史注记，未伪造文件。W6 所述四处引用在本仓库未定位，明确保留未定位结果。

## 6. E：日常守门

[E 回执说明](W14_E_口径守门_20261107.md)。独立命令：

```powershell
.venv/Scripts/python.exe -B scripts/ci_local.py --only numbers
```

本轮输出为 [e_numbers checks.json](evidence/W14/e_numbers_20261107/checks.json)，43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN，0.386 秒。

CONTRACT_REVIEW_VERIFY_NUMBERS=1 才开启启动核对，默认关闭；失败会打印差异并返回非零。start.bat 只在开关开启时检查该退出码，在数据库准备前停止。默认关闭保留原启动行为。已用真实 Windows 批处理夹具验证开启拒绝/关闭继续两分支，未执行真库迁移。实际 .env 没有修改。

## 7. 约束与并行变更

[最终约束核对](evidence/W14/final_scope_20261107/checks.json)：原五条规则文件、依赖清单、W9 bench 与 W13 数字脚本、原始开工指令的字节哈希保持不变。src 无变更，旧 evidence 无改动，W9 速查原文无变化；没有提交 .runtime、索引、第三方原件、扫描图片，没有 force push。本机未安装包；仅 CI 安装既有 pytest 9.1.1 的例外获用户明确授权。

期间外部并行提交为 5f1b055、0496cd7、7a24532、15c40a6、b07f427、45e068d，新增审查报告、W15 指令并为 W13 加注记；最后一条仅新增数据库设计建议与开题报告口径核对报告。收尾 HEAD 为 45e068dbcddf14820a9203831e9064aa9dbe6778。开工之后原有源码没有因此改变；本轮未把这些提交算作 Codex 提交，W15 没有执行。最后已测试的 14 份本轮代码/测试/批处理文件快照与当前工作区逐项一致。没有观察到本轮越界修改约束的行为；C 地址栏缺口不伪装成满足。

报告生成后的独立引用复核为 PASS：1629 处引用、活动错误 0、历史/任务目标 27 条，耗时 6.520 秒，见 [收尾引用回执](evidence/W14/final_report_refs_20261107/checks.json)。git diff --check 返回 0；原始最终四组 CI 回执保留不改写。

## 8. 明确未完成

- 未完成：至少 3 张真实浏览器地址栏截图，因 Computer Use 自动安全检查拒绝，使用任务书允许的页面级截图替代。
- 未完成：GitHub Actions 远端执行，未 push/无远端运行记录；已交配置与本机同脚本实测。
- 未完成：真人校订 29 页，当前 0 页。19 页还没有参考文本，本轮仅生成任务、模板和十页视觉转写对齐结果。
- 未完成/未定位：任务书提到的 W6 四处历史引用，当前基线没有对应报告或四个具体位置。
- 未执行：W15 的产品缺陷修复、真实 MySQL 写入回归和任何未授权的迁移/消息发送。

## 九、Yuki 独立复验（2026-11-07 21:45）

本节由 Yuki 独立执行，不改上面八项回报的任何原始数字与日志。

| 复验项 | 方法 | 结果 |
| --- | --- | --- |
| 全量回归 | 独立跑 `.venv/Scripts/python.exe -B -m pytest -q`（日志 `evidence/W14/yuki_verify_pytest_20261107/pytest.txt`，sha256 前 12 位 81c281f542c9） | 723 passed / 261 subtests / 0 failed，223.01s，与回报一致 |
| 数字核对组 | 独立跑 `scripts/ci_local.py --only numbers` | PASS，43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN，0.245s |
| 引用体检组 | 独立跑 `scripts/ci_local.py --only references` | PASS，8.335s |
| 硬约束 | `git diff --stat -- src/ requirements.txt` | 无输出，src/ 与 requirements.txt 未被改动 |
| 标注任务包 | 解析 `evidence/W14/annotation_tasks_20261107/tasks.json` | 29 条任务，字段并集里没有 text/content/body/markdown/html/ocr_text/raw 等正文类字段，manual_checked_pages=0 |
| 约束回执 | 解析 `evidence/W14/final_scope_20261107/checks.json` | protected_byte_hashes_unchanged 全 true、src_changes 空、forbidden_untracked_artifacts 空、new_third_party_product_dependencies=0、pushed=false、native_address_bar_images=0 |

认可 Codex 如实标注的三项未完成：带地址栏真实截图 0 张（Computer Use URL 安全策略拒绝，按任务书允许的页面级截图替代）、GitHub Actions 远端实跑未完成（无 remote 未 push）、真人校订 0 页；W6 四处历史引用在当前基线未定位，保留未定位结论。

本轮 W15 未执行。
