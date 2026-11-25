# W66 顶栏账户入口与键盘跳转修正

2026-11-25 ｜ T-09 本轮主负责人 Codex。验收为首页与上传页右上角显示按钮样式的账户入口，顶栏贴到页面顶部，跳转链接只在键盘聚焦时显现，按 Enter 后焦点到达正文标题。

## 原因与修正

- 对用户截图所在的本机上传页做只读 Chrome 检查。旧身份控件由 JS 移到右上角后，原 Gradio 容器仍占 20 px，外层间距再加 16 px，导致工作台顶栏从视口的 36 px 处开始。跳转链接依靠负向平移隐藏，未聚焦时其边框底部仍落在视口内约 20 px。
- 账户身份条由共享工作台布局直接渲染在顶栏内。游客的“登录 / 注册”用深蓝实底按钮样式，登录后的“账户管理”用描边按钮样式，保留跳转链接语义与原有账户操作。 [布局](../../src/ui/layout.py) · [样式](../../src/ui/workbench.css)
- “跳到页面内容”是供键盘操作跳过侧栏的无障碍链接。改为未聚焦时裁切，聚焦时完整显示，保留正文标题的原生锚点与焦点。 [样式](../../src/ui/workbench.css)
- Codex 实现及验收。本地 Codex 子 Agent `header_accessibility_review` 只读独立复核了 CSS 优先级、隐藏原因、对比度和键盘验收条件。该复核没有改文件。DSH 和 Antigravity 本轮未调用。

## 范围

实现变更为 `src/ui/layout.py`、`src/ui/workbench.css`、`src/ui/account_bar.py` 和 `src/ui/workspace.py`。工作区保留既有改动。浏览器验收使用隔离应用及 SQLite 夹具，线上本机实例仅进行了只读观察。

## 浏览器验收

- 用 Chrome 分别在浅色和深色系统偏好下打开首页与上传审查页。四个场景中，工作台与顶栏从视口 `0 px` 开始，游客账户入口高 `38 px`，背景为品牌深蓝，文字为白色。
- 每个场景初始的跳转链接裁切为 `1 × 1 px`。首次 Tab 完整显示，按 Enter 后 URL 片段为 `#workspace-heading`，键盘焦点移动至标题。
- 两种系统偏好下，登录入口都跳到 `/account`。浅色场景还用夹具注册并核对描边的“账户管理”按钮、可见的退出控件和 `/account/security` 路由。
- 关闭隔离浏览器后日志出现一次 Windows 连接重置提示。探针退出码为 0，隔离服务已结束，临时目录已清理。真实外部请求、模型调用、正式库写入均为 0。 [浏览器结果](evidence/W66/browser/browser.json) · [进程与源码指纹](evidence/W66/browser-gates.json) · [原始日志](evidence/W66/browser-probe.log)

[新版上传页](evidence/W66/browser/upload-light.png) · [深色系统偏好下的上传页](evidence/W66/browser/upload-dark.png) · [Tab 聚焦时的首页](evidence/W66/browser/keyboard-focus.png)

## 回归与门禁

改动前核对了 W65 收据中的 87 份源码和样式指纹。按同口径，组合 pytest 从 **1568 passed / 302 subtests / 0 failed**（414.21 秒）到 **1568 passed / 302 subtests / 0 failed**（355.26 秒）。W22 规则准入 `strict_admission PASS`。W13 数字核对 43 项，匹配 41、差异 0、撤回 2。三项退出码为 0，应用源码在浏览器副本、回归副本与工作区三处完全匹配。 [验证汇总](evidence/W66/verification.json) · [pytest 输出](evidence/W66/after-pytest.log) · [规则收据](evidence/W66/after-rule.json) · [数字输出](evidence/W66/after-numbers.log)

改动落在工作区，运行中的工作台在下次启动时加载新版。
