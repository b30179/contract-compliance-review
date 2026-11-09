# W20 人工复核工作台隔离演练（2026-11-09）

实际 Gradio 工作台挂载到本机回环地址，运行时注入一个专用演练身份。批次、台账和下载都在新隔离目录。正式语料只读，演练开始和结束时 SHA256 一致。

| 流程 | 实测 |
| --- | --- |
| 打开空台账 | HTTP 200，界面显示  未开始 · 已复核 0 / 30，加载未创建台账 |
| 导入批次 | 导入 28 组对应的 30 条编辑 |
| 核对原文 | 浏览器展示并核对 amount-01-1 两侧片段 |
| 填写 | 在临时台账保存 1 条合成演练标签 |
| 导出 | 浏览器下载 1,592 字节，ZIP 含 JSON 和 CSV，各 1 条 |
| 复算 | 独立身份 1 个，可比较组 0，一致率 null。单人复核，无法计算一致率。 |

正式口径为 **已复核 0 组，一致率 null**。正式台账未生成，缺少同一版本对上至少两位实际复核者。隔离目录里的 1 组夹具记录仅证明流程能够保存和导出。工作台空台账可正常打开，页面脚本错误 0 个，演练后端已关闭。

本次下载哈希为 `19f3760ae9d28cd4691a2154f8ee8eb9d2bfc31b63b681500c1d34fd7f4caff5`。下载保留于 `.runtime/w20/human_review_drill_20261109/human-review-annotations.zip`。[过程收据](checks.json) · [独立核对](verify.json) · [命令输出](cli.txt)

```powershell
.venv/Scripts/python.exe -B scripts/w20_human_review_drill.py --temp-dir .runtime/w20/human-review-new --out-dir .runtime/w20/human-review-evidence-new
```
