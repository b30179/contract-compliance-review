# W102 · Windows 软件交付

2026-12-02，Codex 主负责，接续 T-09 软件交付复验。主人授权完成已验收版本封存、软件打包和 Windows 安装验收。

## 1. 软件交付包

| 项目 | 核验结果 |
|---|---|
| 成品 | `D:/ZM/毕设软件交付-W100-20261202/基于多Agent协作的合同合规审查系统-software-20261202.zip` |
| 字节数 | 40,337,294 |
| ZIP SHA-256 | `488d4614452224080a408f0c9a00461a6e40dfcdcc35319bff645a0214142fd7` |
| 版本 | `8a80b99fc0e3588571d864f78a22214a17048aa5` 为 Git 基点，实际运行字节由 W100 验收指纹确定 |
| 成员 | 168 个文件通过大小和 SHA-256 校验，另有 `FILE_MANIFEST.json` |
| 包内范围 | 运行源码、依赖清单、启动与建库脚本、法规语料和引用映射、安装说明及启动自检。校验确认第三方 PDF 计数为 0，临时环境、凭据、历史审查和开发资料在包外 |

根据 [W100 指纹](evidence/W100/business/snapshot.json) 复现 383 个冻结路径。暂存副本中的 `src/api/workspace.py`、`src/services/audit_log.py`、`src/services/workspace.py`、`src/ui/workspace.py` 恢复到原 SHA-256，工作区中的 W101 在制文件留在原处。包内 124 个运行源码文件逐一与 W100 指纹核对。更正打包器对临时目录祖先名称的误判后，再从实际 ZIP 解压重收集，成员及大小完全一致。[ZIP 校验](evidence/W102/package.txt) · [重收集校验](evidence/W102/package_recollection.json)

### 复跑命令

```powershell
.\.venv\Scripts\python.exe -B docs\reports\evidence\W102\freeze_w100.py --out-dir '<新的输出目录>'
.\.venv\Scripts\python.exe -B scripts\package_release.py --verify '<软件 ZIP>'
.\.venv\Scripts\python.exe -B docs\reports\evidence\W102\verify_software.py --zip '<软件 ZIP>' --out-dir '<新的验收目录>'
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py
.\.venv\Scripts\python.exe -B scripts\w22_rule_gate.py --out '<新的规则收据路径>'
.\.venv\Scripts\python.exe -B scripts\w13_verify_numbers.py --format json
```

## 2. 本轮改动

- `scripts/package_release.py` 新增 `software` 目标、文件白名单、清单和摘要核验。GitHub 目标保留回归引用的打包器，并排除内部开工计划、标注台账和 W38 标注过程证据。
- `docs/软件交付说明.md` 写明 Python、MySQL、OCR 模型、首次安装和包内自检。`项目文件/交付规划.md` 记录 software 目标及 GitHub 修订。
- `tests/test_w102_software_package.py` 覆盖嵌套临时目录、发布边界及同长度内容被替换时的摘要校验。
- `docs/reports/evidence/W102/` 保留可复跑的封存与验收脚本、门禁及测试原始输出。`TASKS.md` 登记本轮责任与验收状态。

## 3. 测试和门禁

| 核验 | 结果 | 证据 |
|---|---|---|
| W100 同口径组合基线 | 1736 passed / 305 subtests / 0 failed，754.91 秒 | [基线](evidence/W100/pytest_fixed.txt) |
| W102 修正前组合回归 | 1739 passed / 305 subtests / 2 failed，1227.61 秒。两个新增用例揭示绝对路径包含 `.runtime` 时，收集器误过滤整个项目 | [修正前](evidence/W102/pytest.txt) |
| W102 修正后组合回归 | 1741 passed / 305 subtests / 0 failed，1133.61 秒，退出 0 | [最终回归](evidence/W102/pytest_final.txt) |
| 启动和打包定向回归 | 23 passed / 0 failed，117.41 秒，退出 0 | [定向回归](evidence/W102/pytest_packaging_fixed.txt) |
| 规则准入门禁 | `strict_admission PASS`，退出 0 | [规则收据](evidence/W102/rule_final.json) |
| 数字门禁 | 41 一致 / 0 不一致 / 2 撤回，退出 0 | [数字收据](evidence/W102/numbers_final.json) |
| 实际 ZIP 随包启动自检 | 标准库 unittest，14 项通过，6.574 秒 | [包内测试](evidence/W102/zip_acceptance/package-launcher-tests.txt) |

## 4. 实际 ZIP 的本机业务验收

从成品 ZIP 解压到新的 Windows 临时目录，单独建 venv 并复用本机依赖及 OCR 模型，`pip check` 通过。空库完成版本 1、2、4 的迁移，两次都经 `一键启动.cmd` 打开工作台。首启从零构建 23,160 条索引，568.14 秒达到法规就绪。重启复用同一索引，66.97 秒达到就绪。首启期间并行执行仓库回归，耗时为本轮现场记录。[验收收据](evidence/W102/zip_acceptance/verification.json)

| 输入 | 实测 | 应用和数据库重启后 |
|---|---|---|
| 公开文字合同样本 | 11.22 秒，13 条发现，保存人工意见、下载 Word、归档 | 归档及人工意见可读，Word 正文指纹一致 |
| 5 页公开扫描合同 | 97.98 秒，5 页均使用 OCR，`pp_structure_v3_mobile`，21 条发现，保存人工意见、下载 Word、归档 | 归档及人工意见可读，Word 正文和第 2 页原图的指纹一致 |

相比同一个浏览器中的所有者，另一匿名会话读取归档及扫描原页均返回 404。OCR 缺模型时自检退出 1，显示缺件提示。正式库连接、外部请求和模型调用均为 0，隔离应用和 MySQL 端口已关，验收临时目录已清理。Edge 页面脚本错误为 0。服务日志记录了 Windows 的 `WinError 10054` 连接复位，业务断言及重启回查均通过。[首启日志](evidence/W102/zip_acceptance/first-launch.log) · [重启日志](evidence/W102/zip_acceptance/restart-launch.log)

## 5. 交付边界和待验项

- **待验** · 另一个干净 Windows 上首次安装依赖、配置并复验。登记的远程 Windows 设备实际对应本机，当前没有可用的独立 Windows。这次本机验证从实际 ZIP、空业务库与新 venv 开始，依赖使用本机已有副本。
- **随包范围** · 专用于评测的第十页工作台需要获授权的 `data/eval/w11_version_pairs_complete.json`。软件包在启动时提示该评测台账缺失，合同报告中的人工复核已用两份合同通过。独立评测材料仍在项目仓库。
- **本轮实测范围** · 离线审查与本机部署。云模型、邮件投递及跨日运行待目标环境单独验收。
- Git 基点仍为 `8a80b99fc0e3588571d864f78a22214a17048aa5`。改动保留在工作区，`git diff --check` 通过。
