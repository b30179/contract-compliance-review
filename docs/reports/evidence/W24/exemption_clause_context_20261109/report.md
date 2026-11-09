# W24 条款级上下文门禁与独立语料

## 冻结门禁

原样调用 `scripts/w22_rule_gate.py`。7 条范围内样本命中 **5**、漏判 **2**，23 条门禁对照误报 **0**，6 条超范围样本继续只记账。严格退出码 **1**。RS-06、RS-10 的固定片段命中 **0/2**。产品评估只读取合同原文，W23 的庭审叙述和当事人抗辩只供缺口解释。

现有 CI 命令使用 W22 路径转到 W23 收据。当前规则源实现的指纹与该收据不同，实跑退出 2。使用本次现算收据仍退出 1，指向同一个严格缺口。门禁代码、阈值、语料和工作流均沿用既有版本。

| 对照 | 固定短句或原章节直接误报 | 开工代码经抽取误报 | W24 经抽取误报 | 上下文新增误报 |
| --- | ---: | ---: | ---: | ---: |
| W22 对照 | 0/23 | 0/23 | 0/23 | 0 |
| W23 对照 | 0/8 | 0/8 | 0/8 | 0 |
| W19 历史保险对照 | 2/112 | 6/112 | 6/112 | 0 |

W19 的 112 章从五份外置 PDF 的冻结范围按原提取法恢复，对原件和章节逐一核对 SHA-256。2 条直接误报和 6 条抽取后误报分别列在 [recount.txt](recount.txt)。6 条均已存在于开工代码。

## 独立条款

8 条来自 8 份公开产品条款，包含 6 份 HTML 和 2 份 PDF，4 条拒赔列举正例和 4 条边界对照。每条都保留同一 ARTICLE 中可复核的正文窗口、主句、子句和偏移。保留产品公开原文的通用角色和换行，原件和扫描件留在仓库外。样本来源及原响应 SHA-256 见 [samples.json](samples.json)。

| 编号 | 实测 | 来源 |
| --- | --- | --- |
| W24-P01 | 匹配拒赔主句和列举项 | [旅行社责任保险条款第五条](https://www.iachina.cn/col/col6190/index.html) |
| W24-P02 | 匹配拒绝给付保险金的主句和列举项 | [国寿爱无忧医疗保险利益条款第六条](https://www.e-chinalife.com/upload/resources/file/productBasicInfo/2f7300c653754b98a7bb8f02b53d6052/%E5%9B%BD%E5%AF%BF%E7%88%B1%E6%97%A0%E5%BF%A7%E5%8C%BB%E7%96%97%E4%BF%9D%E9%99%A9%E5%88%A9%E7%9B%8A%E6%9D%A1%E6%AC%BE%28%E5%90%88%E5%B9%B6%E6%9D%A1%E6%AC%BE%29.pdf) |
| W24-P03 | 匹配医疗责任的拒赔主句和列举项 | [医疗责任保险条款第七条](https://www.iachina.cn/col/col4841/index.html) |
| W24-P04 | 「也不予赔偿」变体由开工未命中变为双证据命中 | [山东省商业性茶树种植保险条款第六条](https://www.cpic.com.cn/upload/resources/file/2021/08/23/58977.pdf) |
| W24-N01 | 特别约定增加标的，正确拒绝 | [办公室综合保险条款第五条](https://www.iachina.cn/col/col7559/) |
| W24-N02 | 理赔材料，正确拒绝 | [商场公众责任保险条款第二十三条](https://www.iachina.cn/col/col4816/index.html) |
| W24-N03 | 肯定负责赔偿，正确拒绝 | [财产保险基本险条款第五条](https://www.iachina.cn/col/col3299/) |
| W24-N04 | 解除合同材料，正确拒绝 | [团体高额医疗费用保险条款第二十四条](https://www.iachina.cn/col/col3126/) |

独立正例只输入列举项时命中 0/4。包含原有主句时，开工代码的条款命中 3/4，W24 命中 4/4，四条的双证据和位置均匹配。独立对照误报 0/4。该结果限于选取的条款窗口。

## 复算

```powershell
./.venv/Scripts/python.exe -B scripts/w22_rule_gate.py
./.venv/Scripts/python.exe -B docs/reports/evidence/W24/exemption_clause_context_20261109/recount.py --terms-dir D:/Yuki/logs/policyterms
```

复算用开工 Git 提交 `fb15c24` 比较产品路径，按 [controls.json](controls.json) 复用 W22、W23 和 W19 的对照，不需要联网。结果与 [checks.json](checks.json) 和 [recount.txt](recount.txt) 逐字对拍。实跑原始门禁输出留在 `D:/Yuki/logs/w24_codex_20261109/B_strict.txt`，两次 CI 收据检查分别在同目录的 `B_ci_existing.txt` 与 `B_ci_fresh.txt`。
