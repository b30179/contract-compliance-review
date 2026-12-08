# W109 开发难点与面试介绍

2026-12-08 · T-18 · 主负责人 Codex · 基线 `913a869`

首页增加开发难点入口，案例页记录法规切换、履约恢复、OCR 降级、Word 修订定位和扩库排名回退。每个案例交代故障、选型理由、验收结果和范围。面试稿增加两分钟介绍顺序、法规切换口述示例和扩库追问。 [项目首页](../../README.md) · [完整案例](../showcase/engineering-challenges.md) · [面试稿](../showcase/project-brief.md)

首页沿用 GitHub README 指南给出的用途、入门和帮助入口，案例页按读者关心的问题组织内容。口述示例根据 STAR 顺序呈现情境、任务、行动和结果，并交代人工决策与开发协作的分工。 [GitHub README 指南](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes) · [Google 技术写作指南](https://developers.google.com/tech-writing/one/audience) · [MIT STAR 面试指南](https://capd.mit.edu/resources/the-star-method-for-behavioral-interviews/)

法规切换案例保留上游响应使用测试替身的限制。扩库案例的 Top 3 命中只对应同一组历史评测样本。运行结论沿用各轮原始验收，当前改动为展示文档。 [法规切换收据](evidence/W103/isolated_review.json) · [扩库对照](W34c_report.md)

定向回归改前与改后均为 33 passed / 0 subtests / 0 failed，分别耗时 32.20 秒和 26.52 秒。规则准入 `strict_admission PASS`，数字校验 matches=41 / mismatches=0 / withdrawn=2。本轮复跑定向组合，完整组合回归沿用独立的 W105 历史记录。 [本轮收据](evidence/W109/checks.json) · [定向回归日志](evidence/W109/pytest.txt) · [W105 完整组合回归](evidence/W105/pytest.txt)
