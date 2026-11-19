# W48 正式法规库切换 Runbook（待 owner 确认）

本轮没有激活正式库，`activated=false`、`formal_writes=0`。仅仓库外的物理克隆曾切换并完整回滚，临时目录已清理。真实停服、原库改动及生产复验都需要 owner 对具体计划和窗口作**明确确认**。下文第 3–8 步是审批后的草案，没有在正式库上执行。

全部验收值以本轮[准入收据](threshold_20261119/checks.json)、[W28 CLI 原始结果](threshold_20261119/retrieval_checks.json)、[新计划](promotion_20261119/plan.json)和[克隆回滚收据](promotion_20261119/clone_rollback.json)为准。读取 `formal.rows` 时注意它是按本轮 `as_of` 合格并入索引的条数。正式库核对覆盖整个索引根；计划的 `formal.index_files` 单列实际选中的快照。

## 1. 绑定 owner 审批与基线

从仓库根取得 `$repo`、`$ev`、`$py`。工单写明新计划与 `checks.json` 的 SHA、候选 fingerprint、冻结日期、停服窗口、操作人、回滚触发条件和备份路径，取得明确回复后才进入第 3 步。候选文件、收据、检索代码或原库 SHA 有变化时，重新跑门禁和计划，审批不自动随版本转移。

```powershell
$repo = (Get-Location).Path
$ev = Join-Path $repo 'docs/reports/evidence/W48'
$py = Join-Path $repo '.venv/Scripts/python.exe'
$planFile = Join-Path $ev 'promotion_20261119/plan.json'
$checkFile = Join-Path $ev 'threshold_20261119/checks.json'
Get-FileHash -Algorithm SHA256 -LiteralPath $planFile,$checkFile
$plan = Get-Content -LiteralPath $planFile -Encoding UTF8 -Raw | ConvertFrom-Json
if ($plan.status -ne 'awaiting_owner_confirmation' -or $plan.activated -ne $false -or $plan.formal_writes -ne 0) { throw '计划状态不符' }
```

## 2. 在审批前复跑离线门禁与克隆

在仓库外准备只含项目代码、W28 冻结证据、W29 冻结映射、候选活动索引和法规/案例输入的物理副本 `$gateCopy`；不复制真实 `.env`。复制前后对 `checks.json::inputs.candidate.files` 逐项对 SHA。只在副本 manifest 修改 `index_directory` 与 `laws_path` 以匹配副本位置；冻结样本、别名表、基线、适用日期、法规及原生索引文件保持原字节。按下列 CLI 跑，使用离线网络防护和进程树资源监督。W28 检索用冻结检索映射；独立的 W30 引用标题核对用收据 `citation_coverage_run.map` 的候选 v3 映射。

```powershell
Push-Location -LiteralPath $gateCopy
try {
    & $py -B scripts/w28_retrieval_gate.py --laws .runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl `
        --index-root .runtime/w29/narrow-20261111-r5/indexes --probe-laws data/processed/laws.jsonl `
        --cases data/processed/cases.jsonl --out $freshRawReceipt
    if ($LASTEXITCODE -ne 0) { throw '检索门禁未过' }
} finally { Pop-Location }
```

回归另用仓库外测试副本 `$validationCopy`，包含同一检索代码、测试、W34 检查文件和已准备的本机只读输入；所有可写夹具均留在该副本。

```powershell
Push-Location -LiteralPath $validationCopy
try {
    & $py -B -m pytest -q tests docs/reports/evidence/W34/verification.py
    if ($LASTEXITCODE -ne 0) { throw '组合回归未过' }
    & $py -B -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw '裸回归未过' }
} finally { Pop-Location }
```

新准入收据需绑定原始 JSON 的 SHA、`code_identity()`、本轮候选数据指纹与全部准入项。要复跑现有计划或外部演练，从**无 `.env` 的仓库外工作目录**用绝对路径调用，选取 W48 目录内未使用的 `$newPlan`、`$newCloneReceipt`。这些命令只生成证据和临时克隆。

```powershell
& $py -B (Join-Path $repo 'scripts/w30_candidate_promotion.py') --receipt $checkFile `
    --evidence-dir $ev --out-dir (Split-Path -Parent $newPlan) `
    --candidate-dir (Join-Path $repo '.runtime/w29/narrow-20261111-r5') --out $newPlan
if ($LASTEXITCODE -ne 0) { throw '计划或 S0 校验未过' }
& $py -B (Join-Path $repo 'scripts/w48_promotion_clone_rollback.py') --plan $newPlan --out $newCloneReceipt
if ($LASTEXITCODE -ne 0) { throw '外部克隆没有通过' }
```

## 3. 停服并封住入口

确认本次切换明确获批，通过部署管理器正常停止 API、UI 和会访问索引的后台队列；等在途审查和索引句柄退出。用 `Get-Process -Id $approvedServicePids -ErrorAction SilentlyContinue` 和 `Get-NetTCPConnection -LocalPort $approvedPorts -State Listen -ErrorAction SilentlyContinue` 核验已停。PID 和端口由现场确认。若索引仍有占用或不能隔离写入，保持原库，不进入下一步。

## 4. 备份和校验

用 `Copy-Item -LiteralPath $liveLaws -Destination $backupLaws` 与 `Copy-Item -LiteralPath $liveIndex -Destination $backupIndex -Recurse` 把正式 `laws.jsonl` 和**整个** `laws-chroma` 根复制到独立审批准许的备份目录。另备份当前启用的引用映射、对应的 manifest、应用版本或选择该映射的配置，以及计划/准入/回滚收据。凭据留在既有保管位置。用 `Get-FileHash -LiteralPath ... -Algorithm SHA256` 对文件、`Get-ChildItem -LiteralPath $backupIndex -File -Recurse` 对相对路径清单逐项校验；保存整个根和活动快照两份清单。备份摘要与停服后的实测原库逐项相同，且路径可读，方可继续。

## 5. 准备同卷候选目录

以 `Copy-Item -LiteralPath $checkedCandidateLaws -Destination $stagedLaws`、`Copy-Item -LiteralPath $checkedCandidateIndex -Destination $stagedIndex -Recurse` 生成新暂存副本，检查其原生索引 SHA 等于新准入收据，不从草案日期或目录名推断候选。登记候选 v3 映射，禁止静默替换应用正在用的映射。先以暂存物理路径核对门禁。产品会按现场日期准备索引；用隔离副本的 `_snapshot(laws, index_root, approved_as_of)` 核对批准上线日的合格集合和 fingerprint。若与冻结评测证据不同，先重新走门禁和审批，不能启动并等待自动重建。然后在**候选副本活动 manifest** 中把 `index_directory`、`laws_path` 改成批准的正式绝对路径。用 `ConvertFrom-Json` 核对这两个值，再以 `_stored_fingerprint` 验证指纹不变，文件 SHA 差异只能是这份 manifest。保留原正式库与原候选文件。

## 6. 按顺序切换并记录每次移动

只允许在审批窗口内执行。先让负责人核对 `$liveLaws`、`$liveIndex` 正好是本仓库两个正式目标，`$staged*`、`$retained*` 是本次新建、相互独立的同卷路径；保留独立备份。正式服务仍停止。每条成功后记下时间与路径，任何失败直接走第 8 步；两次逐路径切换并非跨文件事务。

```powershell
$ErrorActionPreference = 'Stop'
Move-Item -LiteralPath $liveLaws -Destination $retainedLaws
Move-Item -LiteralPath $stagedLaws -Destination $liveLaws
Move-Item -LiteralPath $liveIndex -Destination $retainedIndex
Move-Item -LiteralPath $stagedIndex -Destination $liveIndex
```

按同一相对路径清单复核新库的 SHA、fingerprint、条数和活动 manifest 路径，发现不一致即回滚。切换顺序对应克隆实跑；现场绝对路径会影响 manifest 文件 SHA。

## 7. 产品复验并决定恢复服务

按批准配置启动服务；执行 `$ready = Invoke-RestMethod -Uri "$approvedOrigin/api/health"`，核对 `status=ready`、`as_of` 是批准的现场审查日、`fingerprint` 等于已验候选，日志显示复用已有快照。没有就绪、回退到旧库或试图重建时，停止并走回滚。用已获授权的样本做一次上传、审查、报告查阅，核对引证和 UI 状态；不在正式数据上跑破坏性测试。把现场摘要与 `checks.json` 的当前指标并排保存。若失败、超时、写错版本或出现任何门禁退化，停止接收请求后转第 8 步。

## 8. 回滚、对字节并复验旧库

停服务后查第 6 步的逐笔记录。只处理已移动的路径，按相反顺序先索引、后法规；对每一项，若候选已到正式位置，用 `Move-Item -LiteralPath $livePath -Destination $quarantinePath` 移入本次新隔离路径，再用 `Move-Item -LiteralPath $retainedPath -Destination $livePath` 恢复旧件。若保留件缺失，使用第 4 步独立备份且先验 SHA，不覆盖未确认的文件。恢复曾经改过的引用映射和配置。逐个对照停服备份的相对路径、大小与 SHA，也做流式逐字节比对；确认原 fingerprint 和索引就绪后再恢复服务。记录切换、恢复、复验耗时并保存所有新旧收据；有差异时保持停服并报 owner。

W48 克隆实际的 `switch_seconds`、`rollback_seconds`、`literal_rollback_match`、前后整树 SHA 与清理状态见[回滚收据](promotion_20261119/clone_rollback.json)。W48 没有实库切换、产品上线或正式回滚的收据。
