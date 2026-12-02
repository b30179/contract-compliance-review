# W100 · 独立副本首次启动与合同回查验收

2026-12-01，Codex 主负责，接续 T-09。以 `8a80b99` 与经审查的 W99 工作区为源，通过选定路径和 SHA-256 固定验收快照。新副本起初无 `.env`、审查历史与法规索引，使用独立 MySQL 数据目录、随机回环端口与测试专用账户。正式库连接、真实外部请求和真实模型调用在验收范围内均为 0。

## 首轮发现与修复

首次运行 `.venv/Scripts/python.exe -B docs/reports/evidence/W100/clean_acceptance.py`。空库已迁移，应用开始构建法规索引，但快捷启动器只接受 `/api/health` 的旧 `auto` 模式，实际工作台返回 `rule_based`。启动器等待超时后退出 1。应用、MySQL 端口和试验目录均清理完成。[首轮收据](evidence/W100/verification.json) · [首轮启动日志](evidence/W100/first-launch.log)

修改 `scripts/launch_project.py`，识别当前离线模式和既有 `auto` 模式，仍核对健康响应与工作台页面。`tests/test_project_launcher.py` 增加离线模式在索引准备期间打开工作台的回归。启动及工作流专项测试 **27 passed / 0 subtests / 0 failed**，41.56 秒，退出 0。[专项日志](evidence/W100/launcher_fixed.txt)

修复后执行 `.venv/Scripts/python.exe -B docs/reports/evidence/W100/clean_acceptance.py --out-dir docs/reports/evidence/W100/recheck`。实测由快捷入口识别工作台，完整法规源从空目录建成 **23,160 条**索引，用时 297.86 秒。MySQL 迁移版本为 1、2、4，结构 OCR 和 RapidOCR 均就绪。随后浏览器探针沿用旧注册页默认入口，填写隐藏表单时超时。该次保留退出 1 日志，探针改用现行 `mode=register` 后复跑。[启动修复复验](evidence/W100/recheck/verification.json) · [注册探针失败日志](evidence/W100/acceptance_fixed.txt)

下一次运行用 `--out-dir docs/reports/evidence/W100/final`。注册和文字合同上传已完成，探针等待默认折叠的报告运行详情时超时。验收改为检查报告可见导航，并通过服务接口校验所打开的审查记录。[报告探针失败日志](evidence/W100/acceptance_final.txt)

## 最终复验

执行 `.venv/Scripts/python.exe -B docs/reports/evidence/W100/clean_acceptance.py --out-dir docs/reports/evidence/W100/business`，退出 0。独立副本固定 383 份文件，最终与首次快照的唯一路径差异为 `scripts/launch_project.py`。隔离 MySQL 为空时迁移到版本 1、2、4。快捷入口记录了回环工作台地址，Edge 随后实际打开该地址。完整法规索引首次就绪为 176.61 秒，建立 23,160 条记录。结构 OCR 及 RapidOCR 均就绪，表格 OCR 全部就绪用时 42.03 秒。[最终收据](evidence/W100/business/verification.json) · [快照指纹](evidence/W100/business/snapshot.json)

| 路径 | 实测 |
|---|---|
| 公开文字合同 | Edge 上传、审查、保存人工复核、导出批注 Word、归档通过，13 项可核对条款。无云模型配置时，追问返回 `disabled`。 |
| 公开签署扫描合同 | 5 页由 PP-StructureV3 Mobile 识别，审查、人工复核、原页预览、Word 导出、归档通过，21 项可核对条款。 |
| 应用与数据库重启 | 复用法规索引，46.39 秒就绪。重新登录后，两份归档及人工意见均可回查，导出的 Word 正文摘要一致，扫描第 2 页 PNG 摘要一致。另一游客会话读取归档报告或扫描原页返回 404。 |
| 缺 OCR 模型 | `scripts/preflight_env.py --check` 返回 1，输出明确指出预置 OCR 模型缺件。 |

Edge 页面运行错误计数为 0，两次应用端口和隔离 MySQL 端口已关闭，临时工作区已清理。首启和重启用时取本轮终验记录，反映该次独立副本的实际运行。

## 回归与门禁

- `.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py`。修复前 **1735 passed / 305 subtests / 0 failed**，965.04 秒。修复后 **1736 passed / 305 subtests / 0 failed**，754.91 秒。两次均退出 0。[修复前](evidence/W100/pytest.txt) · [修复后](evidence/W100/pytest_fixed.txt)
- `.venv/Scripts/python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W100/rule_fixed.json`，`strict_admission PASS`，退出 0。[规则收据](evidence/W100/rule_fixed.json)
- `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --format json`，41 匹配、0 不一致、2 撤回，退出 0。[数字收据](evidence/W100/numbers_fixed.json)

## 安装边界

本机 pip 缓存缺少项目所需的 Gradio、grandalf 和 ChromaDB 等安装包。验收在新独立 venv 中复制已安装的包与预置 OCR 模型，实测 `pip --isolated check` 通过。实际联网安装和在另一台电脑上从零安装仍待验。独立副本用于验收，正式交付包留到交付阶段。
