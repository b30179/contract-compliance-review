# AGENTS.md · 仓库级工作约定

> 适用范围：`D:\ZM\基于多Agent协作的合同合规审查系统`（本仓库，git HEAD `db07ae6`，分支 `main`）
> 面向对象：在本仓库干活的编码 Agent（当前为 Codex）。人类同事的口径同样以此为准。
> 配套文件：[PROJECT.md](PROJECT.md)（事实）· [TASKS.md](TASKS.md)（台账）· [DECISIONS.md](DECISIONS.md)（决策）
> 位置：**仓库根目录**（2026-11-21 主人拍板入库）——本文件是协作脚手架，**不进任何交付包**（`scripts/package_release.py` 排除清单里有这四个文件名）。
> 仓库外的索引与开工指令：`D:\Yuki\毕设工作区\协作骨架\README.md`、`D:\Yuki\毕设工作区\协作骨架\给Codex的开工指令.md`。

---

## 0. 开工前 30 秒

1. 读本文件。
2. 读 [PROJECT.md](PROJECT.md) 拿到当前基线数字（别凭记忆）。
3. 读 `docs/plans/` 里**编号最高**的任务卡。目录里目前最高是 W50：
   `docs/plans/毕设-W50-Codex-开工指令-2026-11-19.md`。
   W51–W53 只有报告（`docs/reports/W51_report.md` 等），没有任务卡 —— 说明这三轮是**事后补的**，不再有开工指令可依。
4. 查 [TASKS.md](TASKS.md) 里有没有自己这条任务；查 [DECISIONS.md](DECISIONS.md) 有没有相关前例决策。
5. 认领任务时明确写下：**谁是这轮的主负责人**。

> 任务卡是分域的：每张卡自带「本轮唯一允许的文件」「不许碰」「门禁」三段。
> **卡里 §0.3/§7 的允许清单优先于本文件的通用约定** —— 卡更具体、更严。

---

## 1. 语言与表达

- **中文优先**：代码注释、docstring、文档、提交说明、收据里的说明文字，一律中文。
- 标识符（变量名、函数名、目录名、JSON key）保持英文，不翻译。
- 数字与标识符原样保留，不做「一二三」改写。
- **不做推销词**：不写「一绝 / 保证 / 绝对 / 完美 / 100% / 彻底解决」。
- **不做汇报腔**：不写「本轮取得了重大突破」「显著提升」。写做了什么、跑出多少、还差什么。
- 写给同事看的语气：结论先行，能核的给出处，不能核的写「待核」。

---

## 2. 硬性禁令

违反下面任何一条，产物一律视为不可用，不管代码跑得多通。

| # | 禁令 | 说明 |
|---|---|---|
| B1 | **禁止删除或覆盖既有文件** | 需要改既有文件时，改动要小而可审。确实要废弃某文件，先在 [TASKS.md](TASKS.md) 立条目、标明处置方式并取得负责人确认，不要直接 `rm`、不要 `>` 覆盖、不要删目录。 |
| B2 | **不擅自改环境、凭据、模型配置** | `.env` 不动；`env.example` 不动；`.venv/`、`.runtime/` 不动；不换 provider、不换模型名、不改预算开关、不改 `MINIMAX1_API_KEY` 之类的注入方式。凭据缺失要**显式注入**到本次进程，不写进仓库文件。 |
| B3 | **不擅自 commit / push** | 除非任务卡或主人明确要求。也不许改历史提交、不许 `git rebase` 已推送的提交。 |
| B4 | **不连正式库写** | 3306 正式实例与正式索引只读。需要写入的场景一律用隔离实例（照 `scripts/w49_e2e_recheck.py` 的做法：自有 MySQL 数据目录 + 独立端口），并在收据里写明清理结果。 |
| B5 | **不发真实外部请求 / 不调真实模型** | 除非任务卡显式授权且额度可用。收据里要如实写 `external_requests`、`provider_response_calls`。额度用尽时如实记「未做」，不拿离线验证冒充真调成功。 |
| B6 | **不改规则判定逻辑来凑指标** | 见 §5 门禁一节。放宽正则、拆条件、加豁免来提高命中率属于绕过门禁。 |
| B7 | **不把第三方 PDF 原文写进仓库** | 只登记指纹、指标与来源 URL。 |
| B8 | **不把话术、开场白、施工单写进仓库** | 放 `D:\Yuki\毕设工作区\`。见 `项目文件/交付规划.md`「永不在项目里的东西」。 |

### 2.1 受保护路径（历史任务卡的禁区清单）

`docs/plans/毕设-W50-Codex-开工指令-2026-11-19.md` §7 列出过一批禁改路径，做其他轮次时按同一原则对待：

- `src/rag/**`、`src/services/direction.py`、`src/services/llm.py`
- `docs/reports/evidence/W32/**`、`W34c/**`、`W49/**`
- `.env`、`data/processed/**`、`data/indexes/**`、`.runtime/direction-cache/**`

被禁改的路径若确实要动，先说明理由并取得负责人确认。

---

## 3. 改任何代码之前

1. **读 `docs/plans/` 最新任务卡**（§0）。没有卡就参考最近一轮的 `docs/reports/W*_report.md` 的「改了什么 / 验证 / 边界与不许说错」三段。
2. **读相关源码再改**，不要凭文件名猜语义。规则相关的先读 `src/agents/compliance_checker.py`（`RULES` / `evaluate_rules`）。
3. **先只做检查与取证，不顺手改实现。** 发现的问题写进差距清单交 owner 定，不要自己扩大改动面（这是 W50 任务卡 §0.2 第 1 条的惯例）。
4. **列出本轮允许改动的文件清单**，改动必须落在这个清单内；超出就先问。

---

## 4. 每次改动必须留下收据

### 4.1 回归

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
```

- **必须用仓库 venv**（`.venv/Scripts/python.exe`）；系统 Python 缺 `grandalf` 会假失败（`docs/plans/毕设-W50-Codex-开工指令-2026-11-19.md` §0.1）。
- **before 与 after 要同口径**，失败数不得增加。裸跑数与组合数不可混比。
- 报数字时写「passed / subtests / failed」三个量，加耗时。

### 4.2 规则准入门禁

```powershell
.venv/Scripts/python.exe -B scripts/w22_rule_gate.py
```

- 现行口径（W27 语料）：`strict_admission PASS`，退出码 0。
- 历史口径（11-09 W22/W23）：`--legacy-strict` 退出码 1，这是**历史留档**，不是当前状态，别把它写成「现在门禁不通过」。
- 改了 `src/agents/compliance_checker.py` 之后，门禁收据必须重新出（`--out <路径>`），且与实测一致。
- 退出码含义：0 达标 / 1 门槛未达 / 2 输入或收据错误。

### 4.3 数字门禁

```powershell
.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json
```

期望 **43 项中 matches=41 / mismatches=0 / withdrawn=2**。数字守门管的是「文档里写的法条编号与规则还对不对」，**不是法律效果指标**。

### 4.4 收据落点

- 脚本产出的 JSON 收据写到 `docs/reports/evidence/W<轮次>/**`。
- 人读报告写到 `docs/reports/W<轮次>_report.md`。
- 收据里必须包含：**改了哪些文件（相对路径）**、**跑的命令原文**、**before/after 数字**、**失败项如实记录**、**没做完的事及原因**。

---

## 5. 结论口径

### 5.1 以实物为准

- 结论以**真实 diff、真实测试输出、真实 Git 状态**为准。
- 不引用旧文档里的旧数字当现状 —— 现场跑一遍取。取不到就写 `pending`。
- 写「已通过」必须有收据路径；写「已实现」必须有代码路径；写「未验证」就明说未验证。
- 数字冲突时，**以最新的、带收据的那一份为准**，并在报告里把旧数字标为「历史口径（归档）」。

### 5.2 不编造

- **不得编造文献**：参考文献必须能在 `D:\ZM\毕设模板与规范\开题\参考文献原文\` 找到原文 PDF，且清单见 `开题/参考文献原文/参考文献-原文对照清单.md`。引不到的条目不写。
- **不得编造实现**：不能说「已实现 X」而仓库里没有对应代码或测试。
- **不得编造验收**：不能把「代码写完了」写成「真机验收通过了」；不能把「离线验证」写成「真实调用成功」。
- **不得把未判定说成低风险**，不得把候选法条说成已认定适用，不得把规则命中说成违法概率。这三条在 README.md 第 14 行、W50 任务卡 §4 第 1–4 条里都点名过。

### 5.3 代码与文档口径必须一致

- 文档里引用的每个数字，都要能在仓库里找到出处（文件 + 行号 / 小节名）。
- 改了实现就同步改对应文档；改了文档就要确认实现确实如此。
- 已知待修的口径不一致，写进 [TASKS.md](TASKS.md)，不要靠两边各写一半糊过去。

---

## 6. 任务与负责人

- **每个任务有且只有一个主负责人。** 负责人对该任务的验收标准、结论真实性、收据完整性负责。
- 状态流转：Pending → In Progress → Review → Done（细则见 [TASKS.md](TASKS.md)）。
- 结论已经定了的，不要再当待办写回去（例如 11-09 已决定不做的两条草案规则，见 [DECISIONS.md](DECISIONS.md) D-3）。
- 改口径前先查 [DECISIONS.md](DECISIONS.md)：有些「看起来该改」的地方是当年有意决定不做的，改要有新的理由并重新记一条决策。

### 6.1 当前分工（2026-11-21 决定）

| 角色 | 职责 |
|---|---|
| Codex | 工程主控：代码理解、技术方案、实现、测试、集成 |
| DSH | 协作 Agent：需求梳理、资料研究、论文整理、独立代码审查、测试任务 |
| 主人 | 最终决策人：口径拍板、范围裁剪、对外交付 |

先打通 Codex→DSH 的**只读**自动委派；DSH→Codex 保留手动流程作备用。理由见 [DECISIONS.md](DECISIONS.md) D-1。

---

## 7. 收尾自查

- [ ] `git status` 与开工前一致，或差异全部落在任务卡允许清单内
- [ ] `git diff --name-only` 里没有越界路径
- [ ] pytest before/after 同口径，失败数未增加
- [ ] `scripts/w22_rule_gate.py` 已跑，收据已落盘
- [ ] `scripts/w13_verify_numbers.py` 仍是 43/41/0/2
- [ ] 正式库零写入证据（如涉及写库）
- [ ] 临时实例、临时目录、临时端口已清理
- [ ] 差距清单按「必须修 / 建议修 / 不用修」三档排序，每条带证据
- [ ] 「已知没做完的事及原因」已写
- [ ] 新增/变更的数字在文档里有对应出处

---

## 8. 相关文件速查

| 想知道的 | 去哪看 |
|---|---|
| 现在做到哪、基线数字多少 | [PROJECT.md](PROJECT.md) |
| 谁在做什么、验收标准是什么 | [TASKS.md](TASKS.md) |
| 为什么当初这么定 | [DECISIONS.md](DECISIONS.md) |
| 任务卡（本轮的施工单） | `docs/plans/毕设-W*-Codex-开工指令-*.md` |
| 每轮做了什么、边界在哪 | `docs/reports/W*_report.md` |
| 原始证据与收据 | `docs/reports/evidence/W*/` |
| 交付形态与永不入库清单 | `项目文件/交付规划.md` |
| 怎么装、怎么跑 | 仓库根 `README.md`、`docs/runtime.md` |
| 长期记忆写哪个 bank、怎么写 | 本文件 §9 |

---

## 9. 长期记忆（Hindsight）

- **长期记忆一律写进 bank `yuki`**：不要新建 bank，也不要往 `default` 写。
- 调 Hindsight 工具时**必须显式传 `bank_id="yuki"`**。不传参数会落到会话私有的 session bank —— 写是写了，但别的会话检索不到，等于没共享。
- 写入前先 `recall` 查重，同一条事实别反复灌。
- 分工别搞混：**仓库四份文件仍是「事实」的定义处**（PROJECT.md / TASKS.md / DECISIONS.md / AGENTS.md）；Hindsight 只放跨会话的偏好、约定、里程碑、踩坑，**不放会变的基线数字**（那些以 PROJECT.md 为准）。
- DSH 侧五个 profile（web / desktop / headless / bili-duty / bridge-test）都已挂 `mcp-hindsight`，端点 `http://127.0.0.1:18088/mcp`，服务端 `hindsight-mcp-server 0.9.0`。
- 2026-11-24 现状：bank `yuki` 约 19.9 万条（`last_write_at` 2026-11-23T16:40:18Z）；另有 `default`（280 条，2026-11-09 后无人写），**不要再往 default 写**。
- 派活给 DSH（`【DSH_TASK】`）时带上 `memory_bank: yuki`，对方才知道往哪个 bank 写。
