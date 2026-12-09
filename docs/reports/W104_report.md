# W104 GitHub CI 与仓库入口优化

2026-12-07 · T-13 · 主负责人 Codex · 基线 `d1175ac`

GitHub 的旧运行卡在规则收据校验。用同一提交的干净源码继续往下查，发现检索收据也与当前源码不符，旧资源清单阻止 pytest 执行，文档扫描另有 19 条活动引用错误。 [GitHub 运行记录](https://github.com/b30179/contract-compliance-review/actions/runs/47666194854)

## 改动

- CI 使用与现行规则实测一致的 W103 收据，保留 W27 样本和原准入门槛。检索在隔离副本复用原冻结快照实跑，更新 CI 的输入收据。规则、检索和通用检查分别写入独立目录，单项失败后其余检查仍可产出收据。 [工作流](../../.github/workflows/ci.yml)
- 受限环境实跑确认原 28 个语料排除项均能执行，恢复其 CI 覆盖。保留仍需原生 SDK 的 3 项显式排除。另有 3 项真实语料检查由资源守卫记为跳过。离线建议探针使用运行 pytest 的解释器，避免依赖检出目录下固定的虚拟环境路径。 [资源清单](../ci/resource_profile.json)
- README 分开指引源码部署、软件包试用和验证。修复活动引用，对本机语料和旧路径保留可追溯的历史标记。 [仓库首页](../../README.md) · [部署说明](../deployment.md)

## 验证

| 检查 | 改前 | 改后 |
|---|---|---|
| 规则准入 | 严格准入通过，旧收据校验退出 2 | `strict_admission PASS`，收据校验退出 0 |
| 冻结检索 | 检索源码指纹变化，旧收据校验退出 2 | 隔离副本真跑并通过收据复核。覆盖 31/55，语料内 Top-3 召回 5/31，与原同分母结果一致 |
| 干净源码 CI | 资源清单过期，引用错误 19 条 | 1699 passed / 305 subtests / 0 failed；25 skipped，另有 3 deselected；活动引用错误 0 |
| 本机完整组合 | 1745 passed / 305 subtests / 0 failed，1316.10 秒 | 1745 passed / 305 subtests / 0 failed，526.94 秒 |
| 数字守门 | matches=41 / mismatches=0 / withdrawn=2 | matches=41 / mismatches=0 / withdrawn=2 |

改前与改后的完整组合使用同一 pytest 参数。耗时来自两次不同运行环境，仅用于追溯。干净源码 CI 无 DOCX，表格检查为 `NOT_APPLICABLE`。顺序复跑核对了规则、检索和数字检查的三个产物路径。 [检查收据与命令](evidence/W104/checks.json) · [检索实跑收据](evidence/W104/retrieval_gate.json) · [完整回归日志](evidence/W104/pytest.txt)

## 发布状态

改动留在本地工作区。GitHub 托管运行和全新环境安装待实测。本轮验证使用既有虚拟环境与隔离检出，正式数据库与索引零写入，未调用在线模型。

自动审批拦截了临时目录的递归清理。验证日志与隔离副本保留在本机临时目录 `codex-github-ci-46tqiiiz`。

## GitHub 托管复验

第一次托管复验通过规则准入、冻结检索、数字与活动引用检查。回归有 1696 项通过、305 个子测试通过、3 项失败。3 项失败均为 W46 录像参数测试，它们导入 Playwright 的 Python 接口、使用替身浏览器。已在 CI 安装本机验证所用的 Playwright 版本，浏览器模型与浏览器二进制均无需为这 3 项下载。 [第一次托管复验](https://github.com/b30179/contract-compliance-review/actions/runs/48065541549)
