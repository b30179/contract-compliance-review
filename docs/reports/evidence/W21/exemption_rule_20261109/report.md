# W21 A 实测明细

用 W21 开工提交的 \`evaluate_rules\` 和本任务改动后的同一入口分别运行。每条原文和标题来自 W19 固定输入。PDF 正文与归档 SHA256 核对，测试输入在该正文前放回单独存档的标题；双方输入字节一致。无标题引文和 29 页留存 OCR 文本原样传入。未重跑 OCR。

| 组 | 改前 → 改后 |
| --- | --- |
| 绝对免责锚点 | 0/7 → 6/7 |
| 保险对照章节 | 0/112 → 1/112 |
| W19 A 其他规则摘录 | 0/48 → 0/48 |
| W13 其余候选正样本 | 0/11 → 0/11 |
| 认定样本对照／W13 基准对照 | 0/6 → 0/6 |
| 29 页 OCR 文本 | 绝对免责 0 → 0，全部五条规则合计 0 → 0 |

「认定样本对照」与「W13 基准对照」均指 W12 bench 的 CT-01 至 CT-06，原始归档和现有脚本逐条一致，只计一次。各组每条的前后计数见 [recount.txt](recount.txt)，跨度、原文哈希、OCR 逐页计数见 [metrics.json](metrics.json)。

## 唯一保险对照命中

太保条款 \`cpic::合同成立与生\`，[原件](https://www.psbc.com/cn/grfw/tzlc/bx/hlwbxxxpl/cpfwgg/202509/P020250904609359268870.pdf)：

> 自我们收到您解除合同的通知书时，本合同即被解除，合同解除前
> 发生的保险事故我们不承担保险责任。

「我们」是显式主体，「不承担保险责任」满足候选形态；本句不含本项给付限制或其他被排除的语境。它限定解除生效前的承保时点，是流程条款。本对照按误报计，保留在本轮允许的 1/112 范围内，并交人工复核。W20 离线的 \`any/both/explicit_or_pronoun/any\` 同时排除解除流程，曾将这一个误报降为 0 且仍为 6/7；这次未切换组合。

## 复跑

在仓库根目录运行，\`$revision\` 指向新增本报告的 A 提交。指定该提交可避免 B 的规则变化进入 A 的前后比较。PDF 和 OCR 正文留在本机。

\`\`\`powershell
$revision = git log -1 --format=%H --diff-filter=A -- docs/reports/W21_绝对免责限定落地_20261109.md
.venv/Scripts/python.exe -B docs/reports/evidence/W21/exemption_rule_20261109/recount.py --after-ref $revision
\`\`\`
