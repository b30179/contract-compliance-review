# W43 方向判断层 v2

## 1. 开工与提交

实际开工 HEAD 为 `d0cb1dbcc469987105f844b3c9d7ae02f0876e3b`。指令写的 `631c027` 是较早的快照。本报告与实现、测试及本轮证据同批提交。

## 2. 方向层改动

| 文件 | 改前 SHA-256 | 改后 SHA-256 |
| --- | --- | --- |
| `src/services/direction.py` | `4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3` | `01bb5240e1da4f02ef1d2efa0db9081a2f1f22f3646054f1bbb346fd4d4aa086` |

- `Pair` 新增独立的 `parties` 默认字典。原有五参数构造保持可用。
- `annotate()` 从原有合同全文提取定义，每份合同提取一次并传入候选对。
- `request_body()` 仅在映射非空时追加 `parties`，并用现有 `canonical()` 序列化。空映射的 user 消息和旧版逐字节相同。
- 照抄指令中的新增提示词段落，并给旧的指代兜底句加上「未在 parties 中定义」的前提，使两段规则能同时成立。
- 枚举、响应结构、证据验证和缓存键公式均通过改前后语法树比对。

## 3. 提示词与缓存

- 新 `PROMPT_VERSION` 为 `W43-direction-2`。
- `digest(SYSTEM_PROMPT)` 为 `8be3207f0f99344efb74fb1deb049dc954275757eca7bbc96fbf5ee295968bd9`。
- 旧摘要为 `bf4e97eea1d832daaaec8de86ce476782857f63dffad5b53f10e704139ce323c`，与 `D:/Yuki/logs/direction_capture/manifest.jsonl` 的现有记录一致。

缓存键仍由 prompt 摘要、条款摘要、候选 ID、模型和温度计算。prompt 摘要变化后，原有 85 个键不再命中新请求；本轮复算新键与旧目录交集为 0，旧文件逐个核对 SHA-256 相同。
若两份文档拥有相同条款及候选、但指代定义不同，键可能相同。现有请求体摘要校验会拒绝复用不同定义的响应，继续走原有回退。证据来自本地代码与合成测试。

## 4. 抽取位置与正则

`extract_parties(document)` 位于 [src/services/parties.py](../../src/services/parties.py)。先查前 2000 字，未得到映射才扫全文。识别同一句中的并列称谓，限制定义片段为 1–40 字。主体定义冲突或出现多个不同角色时，无法确定的称谓不入映射。

```regex
(?P<term>(?:[“"「『](?:您|你|我们|本公司|我司|甲方|乙方|投保人|被保险人|保险人|承保人|保险金受益人|受益人)[”"」』]|(?:您|你|我们|本公司|我司|甲方|乙方|投保人|被保险人|保险人|承保人|保险金受益人|受益人))(?:[ \t]*[、和及与][ \t]*(?:[“"「『](?:您|你|我们|本公司|我司|甲方|乙方|投保人|被保险人|保险人|承保人|保险金受益人|受益人)[”"」』]|(?:您|你|我们|本公司|我司|甲方|乙方|投保人|被保险人|保险人|承保人|保险金受益人|受益人))){0,12})[ \t]*(?:等[ \t]*)?(?:均[ \t]*)?(?:是|系|特)?指(?![定派示导向挥令明认出责使])(?P<def>[^。；;，,！？!?\r\n]{1,40})
```

## 5. 五份保单实查

使用现有 pypdfium2 5.8.0 读取 `D:/Yuki/logs/policyterms/` 的文字层。逐行去尾空白后按页拼接 LF，表中 `<br>` 为原文换行。偏移、文件 SHA-256 与逐字引文见 [implementation.json](evidence/W43/implementation.json)。

| 文件 · 页码 · 文本长度 | 代词/称谓及映射 | 原文片段 |
| --- | --- | --- |
| `caixin.pdf` · 第 1 页 · 21320 字 | 您 → 投保人、我们 → 保险公司、本公司 → 保险公司 | 在本条款中，“您”指投保人，“我们”、“本公司”均指财信吉祥人寿保险股份有限公司， |
| `cpic.pdf` · 第 2 页 · 12466 字 | 您 → 投保人、本公司 → 保险公司 | 在本保险条款中，“您”指投保人，“我<br>们”、“本公司”均指中国太平洋人寿保险股份有限公司， |
| `junlong.pdf` · 第 1 页 · 691 字 | 无 | 附近原文（没有定义）我们对免除保险人责任的条款作了特别提示，具体详见条款及脚注中背景突出显示的<br>内容。 |
| `sunshine.pdf` · 第 3 页 · 17927 字 | 您 → 投保人、我们 → 保险公司、本公司 → 保险公司 | 在本条款中，“您”指投保人，“我们”、“本公司”均指阳光人寿保险股份有限公司。 |
| `tongfang.pdf` · 第 3 页 · 9555 字 | 您 → 投保人、我们 → 保险公司 | 在本条款中，“您”指投保人，“我们”指同方全球人寿保险有限公司， |

太保文本将「我们」拆成两行，保留可直接读出的「您」「本公司」。截断测试只给到「“我」时，映射仅有「您 → 投保人」。同方的定义从偏移 2005 开始，通过全文回查命中。君龙本机文件只有一页责任免除条款，抽得 691 字，未发现定义。

## 6. 新增测试及回归

新增 14 个用例，覆盖财信、阳光、同方、太保截断与换行原句，无定义及术语冲突，角色归一，2000 字优先及全文回查，空／非空请求及键序，生产入口传递，版本与枚举，条款原文证据限制，以及不同指代的缓存绑定。
在仓库外的隔离副本经 Git for Windows `nohup` 后台顺序执行。索引为物理副本，测试进程沿用 W42 的网络和原目录写入防护。

| 执行 | passed | subtests | failed | 实测时长 | 峰值工作集（单进程） |
| --- | ---: | ---: | ---: | ---: | ---: |
| [开工组合](evidence/W43/pytest/baseline-combined.txt) | 1413 | 268 | 0 | 415.88 秒 | 520,261,632 B |
| [方向层定向](evidence/W43/pytest/focused.txt) | 44 | 0 | 0 | 25.42 秒 | 304,717,824 B |
| [改后组合](evidence/W43/pytest/after-combined.txt) | 1427 | 268 | 0 | 242.28 秒 | 607,559,680 B |
| [改后裸跑](evidence/W43/pytest/after-bare.txt) | 1409 | 268 | 0 | 244.30 秒 | 590,921,728 B |

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
.venv\Scripts\python.exe -B -m pytest -q
```

## 7. 数字门禁

执行 `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json`。总计 43 项，41 匹配、0 不匹配、2 撤回。改前和改后输出逐字节一致。完整输出见 [number_gate.json](evidence/W43/number_gate.json)。

## 8. 分层保护

W42 的 164 份跟踪成员全部等于批准字节。76 份本地产物核对清单、大小和修改时间，240/240 成员保留。
本轮例外 `authorized_modified_this_round` 单列 `src/services/direction.py`，改前和改后 SHA-256 见第 2 节。该文件在冻结代码表内，独立于 164 份成员。未授权路径和禁止新增路径均为空。详见 [boundaries.json](evidence/W43/boundaries.json)。

## 9. 五份冻结文件与 W32 两棵目录树

| 对象 | 复算 SHA-256 | 与批准值一致 |
| --- | --- | --- |
| `scripts/w32_direction_bench.py` | `f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248` | 是 |
| `scripts/w32_direction_cache.py` | `4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463` | 是 |
| `scripts/w37_direction_human_eval.py` | `98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207` | 是 |
| `tests/test_w37_direction_human_eval.py` | `34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03` | 是 |
| `src/agents/report_generator.py` | `d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6` | 是 |
| `docs/reports/evidence/W32/` | `a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f` | 是（136 份） |
| `docs/reports/evidence/W32/cache_replay/` | `77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433` | 是（8 份） |

目录摘要按 POSIX 相对路径排序，逐文件拼接路径、LF、文件 SHA-256、LF，再用 SHA-256 汇总。另按 W42 口径核对其余冻结项，除方向层本轮授权例外外，14 份冻结文件和 9 棵目录树均一致。

## 10. 差异与未达项

| 编号 | 量项 | 指令 | 实测 | 说明 |
| --- | --- | --- | --- | --- |
| D1 | direction.py 改前 SHA-256 | 4d546f95… | `4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3` | 一致 |
| D2 | 改前 prompt SHA-256 | bf4e97ee… | `bf4e97eea1d832daaaec8de86ce476782857f63dffad5b53f10e704139ce323c` | 与旧录制 manifest 一致 |
| D3 | 唯一真实响应文件 | 85 | 85 | 历史 origin 均为 recorded_provider_response |
| D4 | 样本及配对 | 192 / 561 | 192 / 561 | A/B/C/D 为 423 / 39 / 9 / 90 |
| D5 | 全量可判定率 | 6.42% / 6.06% / 1.25% | 6.42% / 6.06% / 1.25% | 三字段分子 36 / 34 / 7，分母 561 |
| D6 | 旧缓存命中对可判定率 | 23.1% / 21.8% / 4.5% | 23.08% / 21.79% / 4.49% | 三字段分子 36 / 34 / 7，分母 156 |
| D7 | 含代词 / 不含代词 obligor 可判定率 | 22% / 57% | 12/54 (22.22%) / 24/102 (23.53%) | 按条款是否包含「我们」或「您」分组，复算与 57% 不同 |
| D8 | 开工组合回归 | 1413 / 268 / 0 | 1413 / 268 / 0 | 同命令后台实跑 |
| D9 | number_gate | 43 / 41 / 0 / 2 | 43 / 41 / 0 / 2 | 改前后 JSON 字节相同 |
| D10 | tracked / local | 164 / 76 | 164 / 76 | 240 个成员全部保留 |

旧缓存复算有 156/561 对命中，另 405 对缺缓存。A 组实际 43/423 对命中，对应 42 个组内唯一键，指令写的是 18 对。D7 的方向字段按两组分别为 12/54 和 22/102，条件字段为 6/54 和 1/102。均从相同旧缓存和配对集复算。

G1–G7 未达项为空。旧快照的 HEAD、A 组命中和 D7 以实测为准。定义抽取结果只覆盖这五份文件的本地文字层。
本轮没有发起外部请求及真实模型调用。收据记录 `external_requests=0`、`provider_response_calls=0`、`actual_model=null`、原始 .env 密钥值未读、`git fsck --full --no-dangling` 退出 0。原始锁定文件与缓存均保留。详见 [checks.json](evidence/W43/checks.json)。
