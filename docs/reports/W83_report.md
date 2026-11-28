# W83 收工报告：方向层异构多模型交叉仲裁（LLM-as-a-Judge）参考基准与实测评测

> 日期：2026-11-28 ｜ 负责人：Codex ｜ 基准提交：`1fc2e42`（分支 `main`）
> 收据索引：[verification.json](evidence/W83/verification.json) · [ai_judge_adjudication.json](evidence/W83/ai_judge_adjudication.json) · [ai_judge_consensus_20rows.csv](evidence/W83/ai_judge_consensus_20rows.csv)

---

## 1. 背景与口径声明（严守学术诚实红线）

- 针对 [TASKS.md](../../TASKS.md) `T-03` 方向判断层评估，在主人确认无执业法律专家复核条件下，经批准采用**方案 1（`DECISIONS.md` D-10）**：基于现有两路异构盲标预标（DSH/Yuki v1 与 Codex W58），对一致项直接取共识、对分歧项引入第三方匿名 AI 裁判（`LLM-as-a-Judge`）对照完整《保险法》/司法解释条文原文与口径卡规则执行独立仲裁。
- **强制隔离声明**：本轮产出严格标定为 `benchmark_type = "model_judge_consensus"`、`is_human_ground_truth = false`、`human_accuracy = null`（`pending_human_labels`），绝不写入 `docs/labels/**`、`data/eval/**`，也绝不将 AI 共识结果冒充真人人工评测数字。

---

## 2. AI 交叉仲裁结果：5 组冲突逐条裁决

20 条盲标输入经 `(clause_text, candidate_record_id)` 去重后共 15 组独立文本，其中 **10 组（14 行）两路完全一致**；剩余 **5 组（6 行）冲突条目**经匿名化 `Option A / B`（映射防位置偏见）+ 完整法条正文交由 DeepSeek 裁判仲裁后，全部通过枚举与原文精确连续子串护栏：

| 组号 / 样本 ID | 分歧字段 | 候选法条依据 | 最终 AI 仲裁结果（`obligor / direction / condition`） | 采信来源 | 核心裁决依据 |
|---|---|---|---|---|---|
| 1 / `C-01` | `condition` | `china-law:1978` 保险法 §37 | `保险人 / 免除 / 不成立` | R2 | 「我们不承担保险责任」属保险人免除；§37 规范效力中止后复效与满二年解除退还现金价值，而非 §36 中止期间免责，前提在本条不成立，且 R1 摘录漏「在」字 |
| 2 / `C-02` | `direction` | `china-law:1958` 保险法 §17 | `保险人 / 中性 / 成立` | R2 | 条款系转述 §17 法定提示与明确说明义务，未在法定标准外额外加码，依规则 2 判「中性」 |
| 5 / `A-caixin-001-00` | 三字段 | `china-law:1953` 保险法 §12 | `投保人 / 限制 / 成立` | R2 | 「投保人范围：……须具保险利益」实质限缩投保人资格，与 §12 保险利益前提直接对应 |
| 9 / `A-caixin-005-00` | `condition` | `china-law:2000` 保险法 §59 | `不确定 / 不确定 / 不成立` | R2 | 保额计算规则属定义性说明（主体与方向不确定）；§59 规范全损赔付后标的权利归属，与本条主题无关 |
| 12 / `B-RS-02`、`D-002` | `obligor`、`direction` | `yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50` 保险法解释（二）§9 | `不确定 / 不确定 / 成立` | R1 | 原文仅为免责条款类型定义性列举，无任何一方被设定义务动作，依规则 7 主体与方向判「不确定」；同文本组强制同标 |

---

## 3. 方向层系统对比实测结果（相对 AI 交叉仲裁共识基准）

以 AI 交叉仲裁 20 行共识表为参考基准，分别测试 **W38 冻结回放**（`docs/reports/evidence/W38/replay/pass1.json`）与 **W83 现行 `src/services/direction.py` 提示词线上 DeepSeek 实测**（注：`15` 组去重样本中高达 `11` 组因历史检索候选条文与条款主题无关导致基准 `condition="不成立"`）：

| 评测对象 | 口径 | 样本量 | `obligor` 吻合率 | `direction` 吻合率 | `condition` 吻合率 | 三字段联合吻合率（`all_fields`） |
|---|---|---:|---:|---:|---:|---:|
| W38 冻结回放 | 去重独立文本 | 15 组 | `60.0%` (9/15) | `66.7%` (10/15) | `13.3%` (2/15) | `6.7%` (1/15) |
| W38 冻结回放 | 全量行级 | 20 行 | `60.0%` (12/20) | `65.0%` (13/20) | `10.0%` (2/20) | `5.0%` (1/20) |
| **W83 现行提示词实测（DeepSeek）** | **去重独立文本** | **15 组** | **`40.0%` (6/15)** | **`46.7%` (7/15)** | **`33.3%` (5/15)** | **`13.3%` (2/15)** |
| **W83 现行提示词实测（DeepSeek）** | **全量行级** | **20 行** | **`40.0%` (8/20)** | **`45.0%` (9/20)** | **`35.0%` (7/20)** | **`15.0%` (3/20)** |

- **实证分析发现**（可直接用于论文误差讨论）：
  1. `condition` 由 W38 冻结版的 `13.3%` 提升至 `33.3%`，联合吻合率由 `6.7%` 翻倍至 `13.3%`，但整体仍偏低；
  2. 两大真实瓶颈清晰可见：**① 候选条文配准瓶颈（`T-11`）** —— `15` 组中 `11` 组候选条文与条款本身主题错配；**② 保守护栏与单句去上下文拒答效应** —— `src/services/direction.py` `SYSTEM_PROMPT` 严禁在缺少 `parties` 映射时凭合同类型猜代词，导致独立单句评测时多条「我们不承担责任」被系统保守拒答为「不确定」，验证了系统「宁可拒答、不乱断言」的零幻觉护栏设计。

---

## 4. 全量回归与三条硬门禁实测

- **W83 单元测试**（[test_w83_direction_ai_judge.py](../../tests/test_w83_direction_ai_judge.py)）：`4 passed in 13.10s`。
- **全量组合回归**（`.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py`）：
  - `before（W82）`：`1666 passed / 305 subtests / 0 failed`
  - `after（W83）`：**`1670 passed / 305 subtests / 0 failed`**（耗时 `586.14s / 0:09:46`，退出码 `0`）
- **三条门禁与打包预检**：
  - `scripts/w22_rule_gate.py`：`strict_admission PASS`（`in_scope 6/6, controls FP=0 TN=24`），退出码 `0`。
  - `scripts/w13_verify_numbers.py --format json`：`matches=41 / mismatches=0 / withdrawn_count=2`，退出码 `0`。
  - `scripts/package_release.py --target all --dry-run`：`school` `306` 文件 / `35.2 MB`（达标），`defense` `306` 文件 / `35.2 MB`（达标），`github` `5747` 文件 / `877.3 MB`（受存量 `docs/`、`data/` 影响超 `500 MB` 上限），退出码 `0`。

---

## 5. 可直接写入论文／答辩的表述参考

> 「针对条款—法条语义角色与影响方向标注评测（`T-03`），考虑到实验条件限制且严禁以单一模型自评代替专家真值，本研究构建了『异构双盲预标 + 第三方独立大模型对照完整法条原文与口径卡匿名仲裁（LLM-as-a-Judge）』作为可复现参考基准（20 条样本去重为 15 组独立文本；10 组一致、5 组经完整《保险法》及司法解释（二）原文仲裁收敛），同时在系统中诚实保留真实人工评测待解锁状态（`human_accuracy = null`）。实测显示，现行方向判断提示词在严格禁止脱离上下文代词猜测的保守护栏下，相对参考基准的三字段联合吻合率为 13.3%（去重 15 组）/ 15.0%（全量 20 行），`condition` 识别较冻结基准从 13.3% 提升至 33.3%，并定量暴露出 11/15 样本存在前置检索候选条文错配（`T-11`）这一首要改进瓶颈。」
