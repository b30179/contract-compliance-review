# W46b 扫描件演练与 Windows 采纳锁

## 1. HEAD 与提交范围

开工 HEAD `20d0ebf` 已包含 W47 和 owner 的 README 更新。期间新增一份独立计划文件，收尾父提交为 `2f6ff70`，该独立差异只涉及计划，验证源码与测试可继续使用。
本轮提交演练脚本、采纳锁、3 个测试文件、报告和 W46b 收据。开工时的 9 项用户未跟踪资料与 42 个 W46 历史文件已核对。[授权面登记](evidence/W46b/boundaries.json)

## 2. 开工与收尾回归

| 阶段 | 命令 | stdout 结果 | 失败 |
|---|---|---|---:|
| 开工组合 | `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py` | 1460 passed, 268 subtests passed in 371.69s (0:06:11) | 0 |
| 开工裸跑 | `.venv\Scripts\python.exe -B -m pytest -q` | 1442 passed, 268 subtests passed in 360.65s (0:06:00) | 0 |
| 收尾组合 | `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py` | 1469 passed, 268 subtests passed in 296.77s (0:04:56) | 0 |
| 收尾裸跑 | `.venv\Scripts\python.exe -B -m pytest -q` | 1451 passed, 268 subtests passed in 271.31s (0:04:31) | 0 |

新增 9 项，OCR 7 项，采纳锁 2 项。使用后台监督器在项目物理副本运行并落盘。[回归与资源收据](evidence/W46b/verification.json)

## 3. 原多进程用例

独立执行 `.venv\Scripts\python.exe -B -m pytest -q tests/test_w17_adoption_log.py::test_concurrent_processes_share_the_existing_file_lock`。普通调度开工为 `1 passed in 19.12s`，收尾为 `1 passed in 6.49s`。
对同一个原用例增加临时夹具，先独占空文件的字节 0，三个真实写进程到达锁入口后释放；原用例断言保留。旧实现输出 `PermissionError: [Errno 13] Permission denied`，`1 failed in 6.54s`。修复后 `1 passed in 7.92s`。[锁复跑输出](evidence/W46b/lock_replay.txt)

## 4. 数字门禁

`.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` 实得 43/41/0/2，开工与收尾 stdout 逐字节一致，SHA-256 `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912`。[原始数字门禁](evidence/W46b/number_gate.json)

## 5. 保护面

W42 跟踪文件 164/164 字节一致。本地产物 76/76 的存在、大小和修改时间一致。240 个成员齐全，越权路径与禁止新增均为 0。[保护收据](evidence/W46b/boundaries.json)

## 6. 冻结面

既有 5 文件和 2 棵树摘要 7/7 相符。新增 6 个冻结文件的开工与收尾摘要相符。[冻结摘要](evidence/W46b/boundaries.json)

## 7. 第六镜头 OCR

| 项目 | 结果 |
|---|---|
| 输入 | `D:\ZM\基于多Agent协作的合同合规审查系统\data\scanned\W11_public_contracts_20261105\futian-social.pdf` |
| SHA-256 | `bb475d43ca3d7cf60b6be2f40ac62e3988969e46127fd448b4e172d01991e32e` |
| 总页数 / 文字层 / OCR 页数 | 5 / 0 / 5 |
| 各页引擎 | 第1页 `rapidocr_onnx`、第2页 `rapidocr_onnx`、第3页 `rapidocr_onnx`、第4页 `rapidocr_onnx`、第5页 `rapidocr_onnx` |
| 字符、未审查页 | 2,441 字符、0 页 |
| 原仓库路径 | `D:\ZM\基于多Agent协作的合同合规审查系统\.runtime\ocr-models` · `D:\ZM\基于多Agent协作的合同合规审查系统\.runtime\ocr-extras` |
| 预热 / 镜头 | 13.469s / 35.375s |
| 线程 | 配置 4，RapidOCR 按既有实现实际使用 2 个算子内线程 |
| 工作集 | 单进程峰值 655,732,736 B，进程树生命周期峰值求和 1,086,771,200 B |

预热保护线为 425,000,000 B。实测 428,240,896 B 时停止结构进程，RapidOCR 就绪后计时。五页均记录结构丢失。Chrome 断网打开本地汇总页面时 `navigator.onLine=false`，外部请求 0，资源条目 0。正式写入 0，激活为 false。
配置 1 的复跑预热 14.484s，镜头 57.344s。两次识别均为 5 页、2,441 个字符。耗时为本机单次实测。[镜头收据](evidence/W46b/06_ocr.json) · [复跑收据](evidence/W46b/verification.json)

## 8. Windows 文件锁

`_write_lock()` 自第 59 行起。`O_CREAT | O_EXCL` 独占创建，已有非空文件直接去锁字节 0。空文件才补哨兵。Windows 缺少 `os.pwrite`，使用独立句柄写固定偏移。空范围仍被独占时先等锁，获得锁后复查长度再补写。路径算法与 RLock 保留。
已有一字节时本机 `a+b` 实测 `tell()=1`。旧失败在受控持空字节时复现。三个进程退出码 0/0/0，台账 3 行、3 个唯一记录 ID，丢行 0，恢复后的哨兵为 1 字节。预留空锁文件恢复用例通过。[锁实现](../../src/services/human_review.py#L59) · [实跑输出](evidence/W46b/lock_replay.txt)

## 9. W29 清理

原恢复断言放在独占的短生命周期子进程中执行，父进程等待退出后回收目录。WinError 32 或 33 时最多 5 次删除尝试，退避 0.05、0.10、0.20、0.40 秒，耗尽后抛出。document 参数单独复跑 3 次。

| 复跑 | 结果 |
|---|---|
| 1 | 1 passed in 16.01s |
| 2 | 1 passed in 18.97s |
| 3 | 1 passed in 14.29s |

## 10. D1–D6

| 项目 | 实测 | 原因 |
|---|---|---|
| D1 素材 | 默认 24 页、0 文字层，按页数上限报失败。验收用 `CONTRACT_REVIEW_DEMO_SCAN_PDF` 指定 futian-social.pdf，5 页全识别。 | 产品单次图像页上限为 20。 |
| D2 模型 | 原始仓库的两个绝对路径，模型 8 个、extras 10 个条目。 | 副本只承担当次图像和日志。 |
| D3 计时 | 预热 13.469s，镜头 35.375s。 | 降级引擎可用后才启动镜头计时。 |
| D4 线程 | 选定 4。1 的镜头实测 57.344s。 | 同一文件分别实跑。 |
| D5 锁 | 受控空字节旧版失败，修复后 3 条完整。 | Windows 走独立句柄固定偏移。 |
| D6 清理 | document 复跑 3/3，删除最多尝试 5 次。 | 等待原生句柄随子进程退出释放。 |

## 11. G1–G8 与验收边界

| 门禁 | 状态 | 实测 |
|---|---|---|
| G1 | pass | 组合 1469 / 268 / 0，裸跑 1451 / 268 / 0，新增 9 项。 |
| G2 | pass | 43/41/0/2，开工至收尾字节一致。 |
| G3 | pass | 164 / 76 / 240，越权和禁止新增各 0。 |
| G4 | pass | 原 7 项及新增 6 项均一致。 |
| G5 | pass | 5 页真 OCR，文字层 0，外部请求 0。 |
| G6 | pass | README 已由 owner 更新。严格检查 612 项，mismatch 0，退出码 0。 |
| G7 | pass | 缺件、超时、文字层、超页数及降级均记录真实状态。 |
| G8 | pass（收尾） | 验收最大值 1,092,747,264 B，OCR 采用进程树生命周期峰值求和，限额 1,300,000,000 B。 |

早期两次试跑各为 1,310,924,800 B 和 1,446,367,232 B，均已超过资源限额并保留在收据。临时 Git 引用和临时目录重名也已纠正。收尾将保护线前移后，4 和 1 两组实测均满足上限。OCR 每 0.2 秒用 Windows GetProcessMemoryInfo 的 PeakWorkingSetSize 查询进程树。

本轮复用正式演练入口的第六镜头代码单独验收。其余七个镜头、正式库计划、激活和回滚属于既有验收范围。[完整验证收据](evidence/W46b/verification.json)
