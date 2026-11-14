# W34 本机复测

在仓库根目录使用既有 `.venv/Scripts/python.exe -B`，不装包、不联网、不配置模型。所有输出标签必须新建；脚本拒绝覆盖既有收据。

需要保留两套本机输入（不随 Git 提交）：

- before：`.runtime/w29/narrow-20261111-r5/`，语料 SHA256 `648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151`。
- after：`.runtime/w34/narrow-20261114-v1/`，语料 SHA256 `158239851b7cdb44836b52f1001b09f0a53006c6539cb7a7d4589d72257f4cd4`。

原位已有新库时，只复测门禁，不再调用 prepare/pilot/full。初次构建必须在上述 W34 固定目录不存在时按原始命令收据顺序运行，先 pilot 通过再 full；绝不删除或覆盖旧 W29 库。

## 后台回归与数字守门

```powershell
.venv/Scripts/python.exe -B docs/reports/evidence/W34/runner.py --out docs/reports/evidence/W34/replay/pytest launch -- -m pytest -q tests docs/reports/evidence/W34/verification.py
.venv/Scripts/python.exe -B docs/reports/evidence/W34/runner.py --out docs/reports/evidence/W34/replay/numbers launch -- scripts/w13_verify_numbers.py --format json
```

## 前后同口径复测

```powershell
.venv/Scripts/python.exe -B docs/reports/evidence/W34/runner.py --out docs/reports/evidence/W34/replay/before_job launch -- docs/reports/evidence/W34/evaluate.py --out docs/reports/evidence/W34/replay/before
.venv/Scripts/python.exe -B docs/reports/evidence/W34/runner.py --out docs/reports/evidence/W34/replay/after_job launch -- docs/reports/evidence/W34/evaluate.py --out docs/reports/evidence/W34/replay/after --laws .runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl --index-root .runtime/w34/narrow-20261114-v1/indexes --aliases docs/reports/evidence/W34/alias_map_w34.json
```

读取进度时，使用相同 `--out` 和 `status` 子命令。`command.json` 才是监督进程终态；日志尚无终态不能算通过。

## 重算别名确定性

输出表及其收据使用仓库内的完整绝对路径，保持旧别名表不变。例如：

```powershell
$w34Repo = (Get-Location).Path
.venv/Scripts/python.exe -B scripts/w34_alias_variants.py --laws .runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl --out "$w34Repo/docs/reports/evidence/W34/replay/alias_map.json" --receipt "$w34Repo/docs/reports/evidence/W34/replay/alias_generation.json"
```

原始规则文件的整体 SHA256 为 `195cfc161206229e2059306fe6a80f39384935bed6976753f432d6ab686885ed`，内嵌 manifest 摘要为另一个对象。S4 范围按规则字段计算，entries 仅作逐条交叉校验；不拿 gold 或独立期望反推选取范围。

本轮非评测 sanity check 以 `S1_sanity.json` 为主，它直接复用 W29 原始 S1 canonicalizer 与 reference_targets；`diagnostics.json` 另保留严格 gate.legal_key 的对照，两个分母不混用。

独立集只用于选取和别名冻结后的报数。域规则是在缺口诊断后制定的，coverage 增加不是泛化能力证据。默认产品模式、正式库和人工复核状态均不因本轮改变。
