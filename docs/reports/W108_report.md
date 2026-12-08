# W108 项目制作过程与 AI 协作说明

2026-12-08 · T-17 · 主负责人 Codex · 基线 `141a217`

GitHub 首页增加开发与 AI 协作入口。独立说明按数据准备、审查主链路、业务工作台和验收交付梳理开发过程，并记录项目负责人、Codex、Yuki（DSH）、Antigravity 与本地子 Agent 的分工。面试稿增加项目负责人可以复述的协作回答。 [项目首页](../../README.md) · [开发实录](../showcase/development-with-agents.md) · [介绍稿](../showcase/project-brief.md)

协作说明依据 T-07 的本机回传记录、W57、W62、W66 和 W94–W97 归档。W62 的 3 次只读委派得到 2 份有效回传，Antigravity 的 OCR 合成测试以超时留档。W57 的隔离 MySQL 验收确认数据库恢复后补检新增 1 条通知，重复扫描新增 0 条。文档只保留用于理解分工、调用方式和验证结论的内容。 [调度恢复](W57_report.md) · [委派记录](W62_report.md) · [接续实施](W94_W97_report.md)

核对了 85 个展示文档内的本地链接和锚点。定向回归改前与改后均为 33 passed / 0 subtests / 0 failed，改后 43.28 秒。规则准入 `strict_admission PASS`，数字检查 matches=41 / mismatches=0 / withdrawn=2。 [验证收据](evidence/W108/checks.json) · [定向回归原始日志](evidence/W108/pytest.txt)
