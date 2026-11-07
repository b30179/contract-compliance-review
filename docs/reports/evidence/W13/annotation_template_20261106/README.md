# 保险合同条款人工标注

原件留在本机。用 `scripts/w13_desensitize.py` 处理 PDF 或图片，按清单逐页检查遮蔽效果。清单记录页码、字段类型、识别位置和遮蔽框。文字层 PDF 和图片的自动定位都需要人工检查，尤其是手写字和 OCR 难以识别的内容。标注只使用复核过的脱敏副本。

复制空的 `annotation_template.csv`，保持 UTF-8 编码、原列名和列序。除备注外都必填。

| 列 | 填写内容 |
|---|---|
| 样本ID | 对应脱敏清单的批次内样本编号。合并批次时加批次标识 |
| 来源 | 脱敏后的文件标识或公开来源。使用不含身份信息的名称 |
| 页码 | 副本中的实际页码，从 1 开始 |
| 条款号 | 条款实际编号。无编号时填写能定位该段的章节和段落 |
| 条款原文片段 | 人工核对后的脱敏原句，保留影响判定的上下文 |
| 风险类型 | 人工复核结论。无风险时明确填写无风险 |
| 严重度 | 按实际复核结果填写。无法定级时说明原因 |
| 复核人 | 实际复核人的本机标识或经约定的别名 |
| 复核时间 | 实际复核的 ISO 8601 日期和时刻，可附时区 |
| 备注 | 可选。记录判断依据、存疑点或原文定位说明 |

先校验再写入。替换命令中的 CSV 路径为实际人工标注文件。

```powershell
.venv/Scripts/python.exe -B scripts/w13_seed_review_dataset.py D:/Yuki/logs/annotations.csv --dry-run
.venv/Scripts/python.exe -B scripts/w13_seed_review_dataset.py D:/Yuki/logs/annotations.csv --confirm-human
```

写入前，操作者通过 `--confirm-human` 确认输入是人工填写的脱敏记录。空模板或全空行导入 0 条。错列、缺必填项、示例 ID 或同一人对同一条款的重复行会终止导入。默认目标为 `data/eval/w13_insurance_labels.csv`。后续批次如需另存，使用新的 `--target` 路径。
