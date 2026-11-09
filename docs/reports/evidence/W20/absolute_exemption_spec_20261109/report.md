# W20 绝对免责限定条件试验（2026-11-09）

沿用 W19 的 7 个锚点、112 个保险对照章节、48 个跨规则片段、11 个其余 W13 正样本及 6 个基准对照。以原件哈希和逐条特征确认五组分母及行号一致。章或片段内任一候选满足组合时计 1 次。

本轮只做离线统计。现行规则与宽匹配的输入、章切分和候选跨度保持不变。

## 维度

- 标题范围依次试任意、仅已识别的免责标题、免责标题或标题未知。裁判片段一般无原标题，未知单列。
- 语境依次试无限定、W19 常见语境、常见语境加事故通知，再分别或同时追加给付项限制和解除流程两种语境。给付项限制从同一候选子句识别“本项／该项／这一项”与给付对象。解除流程要求当前子句含解除时点，并在当前或前一子句出现解除通知或申请。两种语境从 W19 剩余误报中提炼，未另设独立验证集。
- 主体试全部宽匹配、明确主体否定自身责任、明确主体或代词否定。代词列入候选，主体指代仍需核对。
- 提示说明义务试不限制及只保留候选子句缺少相关表述。筛选使用条款字面，用语缺失不能说明义务是否实际履行。

全网格 108 个组合，另附现行规则。以下列出逐维对照与代表交叉点，逐组合五组数及命中 ID 见 [metrics.json](metrics.json) 和 [recount.txt](recount.txt)。

| 组合（标题／语境／主体／提示） | 锚点召回 | 保险对照误报 | A 跨域命中 | 其余 W13 命中 | bench 误报 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `current` | 0/7 | 0/112 | 0/48 | 0/11 | 0/6 |
| `any/unrestricted/any/any` | 7/7 | 13/112 | 0/48 | 1/11 | 0/6 |
| `exemption/unrestricted/any/any` | 2/7 | 0/112 | 0/48 | 0/11 | 0/6 |
| `exemption_or_unknown/unrestricted/any/any` | 7/7 | 1/112 | 0/48 | 1/11 | 0/6 |
| `any/common/any/any` | 7/7 | 5/112 | 0/48 | 1/11 | 0/6 |
| `any/unrestricted/explicit/any` | 5/7 | 9/112 | 0/48 | 0/11 | 0/6 |
| `any/unrestricted/explicit_or_pronoun/any` | 6/7 | 9/112 | 0/48 | 0/11 | 0/6 |
| `any/unrestricted/any/absent` | 7/7 | 11/112 | 0/48 | 1/11 | 0/6 |
| `any/accident/explicit/absent` | 5/7 | 2/112 | 0/48 | 0/11 | 0/6 |
| `any/benefit/explicit/absent` | 5/7 | 1/112 | 0/48 | 0/11 | 0/6 |
| `any/termination/explicit/absent` | 5/7 | 1/112 | 0/48 | 0/11 | 0/6 |
| `any/both/explicit/absent` | 5/7 | 0/112 | 0/48 | 0/11 | 0/6 |
| `any/both/explicit_or_pronoun/absent` | 6/7 | 0/112 | 0/48 | 0/11 | 0/6 |
| `any/both/any/absent` | 7/7 | 2/112 | 0/48 | 1/11 | 0/6 |
| `exemption_or_unknown/unrestricted/any/absent` | 7/7 | 0/112 | 0/48 | 1/11 | 0/6 |

## 帕累托前沿

以锚点召回最大、保险对照误报最小为目标，只有 **7/7 召回、0/112 误报** 一个非支配点，由 6 个组合并列达到。其余三组分别为 0/48、1/11、0/6。并列组合仅在六种语境取值上不同。

最少限定条件的并列组合 `exemption_or_unknown/unrestricted/any/absent` 允许免责标题及无标题片段，保留无提示说明相关用语的宽匹配。它保留了术语定义 RS-02。按其余六条具体表述另看，该组合也命中 6/6。

允许全部标题时，给付项和解除流程各消除一个遗留误报，二者合用后明确主体组合为 5/7、0/112。同时容许代词后为 6/7、0/112，只漏术语定义 RS-02。保险对照由 W19 按非免责章节构造，前沿会受标题分组影响。这些数字用于比较本批语料的规格。

## 复算

```powershell
.venv/Scripts/python.exe -B docs/reports/evidence/W20/absolute_exemption_spec_20261109/recount.py
.venv/Scripts/python.exe -B docs/reports/evidence/W20/absolute_exemption_spec_20261109/recount.py --terms-dir D:/Yuki/logs/policyterms
```

默认读本目录结构化特征重算。指定原件目录时另外核对 W19 的原件 SHA256、切分结果与新增语境标记。原件与章节全文留在原存放位置。[锚点及补充正样本](samples.json) · [对照与跨域样本](controls.json)
