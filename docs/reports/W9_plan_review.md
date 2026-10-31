# W9 方案复核报告（C1）

- 复核对象：W9 开工指令 `docs/plans/毕设-W9-Codex-开工指令-2026-10-30.md` §1 的八个问题
- 复核人：Yuki（DSH 小号侧机械助理，运行于 DeepSeek Harness）
- 复核所用模型：MiniMax-M3.1-Flash（`MiniMax-M3.1-Flash`，仓库外的宿主会话；指令要求"报告开头写明用的模型"，特此声明）
- 复核日期：2026-10-31
- 复核范围：**只做方案复核，不改任何产品代码**。本报告落盘前，本轮工作区只有 `?? docs/plans/`；本报告是本轮唯一的仓库改动。
- 证据纪律：每个结论后面给出「源码行号」或「本机实测脚本 + 产物路径」。源码行号均为我本人逐行读过的原文；子代理因沙箱 allowlist 只到 `D:\Yuki`，**无法直读仓库**，其转述行号一律不采信（它的结论我另做了独立验证，见 Q1/Q3/Q7）。
- 一句话结论：**W9 的六件里有三件是「先修观测、再修算法」，顺序不能反**——不先修降级可见性（`fallback_reason` 被吞）与无线表格崩溃，任何 CER 数字都不可信（崩溃的变体根本没有文本可比）；纠偏可以直接做（投影方差法本机 10/10 变体误差 0.000°，零新依赖），但**纠偏必须和表格顺序归一一起上**，单上纠偏会把 rot2 的顺序损失从 7.34pp 放大到 25.75pp。

---

## Q1. 纠偏放在哪一层？会不会搅乱「有文字层 PDF」路径？

**结论：放在结构 OCR 路径的图像入口（worker 内、PaddleX `predict` 之前），不要放在渲染层，也不要放在规则/条款层。**

依据（源码逐行）：

1. 有文字层的页**根本不会进 worker**。`src/data_loader/documents.py:101` `text = page.extract_text() or ""`；`:111` `needs_ocr = not valid or (valid<=50 and _has_image(page))`；只有 `needs_ocr` 才走 `:120 _render_pdf_page` → `:121 get_ocr_runtime().recognize(...)` → worker → `ocr_worker.predict` → `pipe.predict`。⇒ 纠偏放在 worker 里，对文字层路径是**零影响**，不需要额外开关也不需要分支判断。
2. 渲染层（`documents.py:75 _render_pdf_page`，用 `pypdfium2` 渲染、`:132` 记 `'renderer':'pypdfium2','dpi':200`）承担的是"把 PDF 变成像素"这一件事，它同时服务 OCR 与预览；在这一层插纠偏会造成两件事：一是纠偏图与预览图不一致（人工核对时看到的不是 OCR 看到的），二是纠偏失败要回滚成"重新渲染一次"，多一次落盘。
3. 规则层/条款层更不能放：纠偏是像素域操作，`src/agents/compliance_checker.py` 与 `src/agents/clause_extractor.py` 全程吃文本。

落地形态建议：

- 新增 `src/data_loader/ocr_deskew.py`，只提供两个纯函数：`estimate_skew(rgb: np.ndarray) -> float | None`、`deskew(rgb: np.ndarray, angle: float) -> np.ndarray`。
- 由 `src/data_loader/ocr_worker.py::predict` 调用（该函数是结构 OCR 路径**唯一**的图像入口，`:119-131`）。
- 注意 `ocr_worker.py:121` 要求图片路径在 `ROOT/'.runtime'` 下（`is_relative_to` 检查）⇒ 纠偏结果要落成 `.runtime` 下的临时 png 再喂给 `pipe.predict`，或改 `predict` 接受 ndarray（改动面更大，建议先落文件）。
- 失败语义：估角失败 / 任何异常 ⇒ **原样返回，不猜角度**；降级事实要写进 `layout_audit` 与 `warnings`（否则"没纠偏"和"纠偏了"不可区分）。

## Q2. 倾斜角怎么估？误判阈值与回退怎么定？

**结论：纯 numpy 投影方差法做主路径（零新依赖）；cv2 Hough 只做离线交叉验证，不进产品代码。**

本机实测（脚本 `D:\Yuki\scripts\_w9_skew_probe.py`、`D:\Yuki\scripts\_w9_skew_methods.py`，产物 `D:\Yuki\logs\w9_skew_probe\skew_methods.json`；样本 = 合同首页 200dpi 1654×2339，自造 clean/gray/jpeg30/noise05/noise10/rot1/rot1_3/rot2/shadow/phone 十个变体，扫描 ±5°/步长 0.1°，在 700px 宽缩略图上估计）：

| 方法 | 角度误差（10 变体） | 单页耗时 | 结论 |
|---|---|---|---|
| 投影方差（文本像素按候选角旋转后投到行轴，取行剖面方差峰） | **0.000°**（clean/gray/jpeg30/noise05/noise10/shadow/rot1/rot1_3/rot2/phone 全部精确命中，纠正后残差 0.0°） | 0.15–0.26 s（shadow 1.29 s） | **主路径** |
| cv2 `HoughLinesP`（minLineLength=0.25W，tol ±6°） | ≤0.082°（rot1 0.018 / rot1_3 0.082 / rot2 0.001 / phone 0.017） | 0.23–0.41 s（shadow 1.79 s） | 只做离线交叉验证 |
| cv2 `minAreaRect` 轮廓角 | 1.0–2.0°（错） | 0.024 s | 不可用（中文方块字主轴与行方向无关） |
| scipy 连通域主轴方向投票 | clean 就偏 5.599°、jpeg30 8.636°、rot1_3 14.042° | — | 不可用 |

为什么不用 PaddleOCR 自带朝向分类：`ocr_worker.py:114` 明确 `use_doc_orientation_classify=False`、`use_doc_unwarping=False`、`use_textline_orientation=False` —— 自带能力**全部关闭**（这也是为什么透视（persp/persp_phone）当前无人能救）。打开它是改引擎构造，风险大于收益，且 §8 钉死 paddleocr 3.6.0 / paddlex 3.6.1 / paddlepaddle 3.2.0。

为什么不用 cv2 做主路径：`requirements.txt` 只有 `numpy==2.3.5`、`Pillow==12.2.0`，**没有钉 opencv**；本机能 import 到 `cv2 4.13.0` 是 venv 用 `--system-site-packages` 蹭到 paddleocr 的传递依赖，属于"能用但没承诺"，按 §8「不许新增深度学习依赖」的精神不能进产品路径。

**误判阈值与回退（三重门，任一不满足 ⇒ 不纠偏，原样返回）：**

1. **角度上限**：|θ| ≤ 5°。超出范围视为"不是轻微倾斜"，纠偏收益不抵风险。
2. **峰值锐度**：`sharpness = (peak - runner) / peak ≥ 0.25`。正常页 0.62–0.72；**shadow 页只有 0.048**（阴影页文本像素 305,694 vs 正常 55–60k，Otsu 被阴影吃掉）⇒ 这一门能自动把阴影页挡在纠偏之外。
3. **文本像素占比**：落在正常区间（经验值 1%–35%），异常页直接放弃纠偏。

补充：估计必须在缩略图上做（700px 宽，实测 0.15–0.26 s），再用全分辨率旋转；否则单页 101 个角度 × 全图投影会到秒级。

**旋转必须 expand=True 且填白**（理由见 Q3）。

## Q3. expand=True 的黑边会不会影响版面模型与检测框？能不能裁掉？

**结论：会，而且必须用白色填充而不是黑色填充；黑边"能裁"，但只能按"内容凸包"裁，绝不能按整行/整列裁，因为整行裁剪剪不掉角楔形，而乱裁会切掉表格边框、直接制造 D 件那个崩溃。**

本机实测（`D:\Yuki\scripts\_w9_skew_probe.py`，2° 旋转）：

- 黑色填充：黑像素占 **8.68%**；Otsu 二值化把四角楔形当暗像素，文本像素 **84,927** vs 白填充 **55,305**（**+53.6% 幻影**）。
- 白色填充：黑像素仅 **1.65%**（自然墨迹量级）。
- 整行/整列全黑的行只有 **2 行 2 列** ⇒ 黑边是**四个角楔形**，不是均匀边框 ⇒ 按整行/整列裁剪根本剪不掉。
- 可裁的形状是"原图四角凸包 = 旋转后内容外接矩形"，裁它**不可能切到表格边框**（表格在内容矩形内部）。

为什么黑边会影响检测：黑楔形进入版面模型的输入后，会改变"有效内容占比/留白分布"（PP-DocLayout_plus-L 对整页版面块的分布假设被破坏），并且在 OCR 检测侧会被当作墨迹区域（上面的 +53.6% 文本像素幻影就是这么来的）。

**建议：A 件默认「expand=True + fillcolor=(255,255,255) + 不裁剪」**；把裁剪列为可选开关，且必须满足三个条件才允许裁：①裁剪矩形取自原图内容凸包 ②四周留 2–4px 余量 ③裁剪后必须**重新判定表格边框完整性**（边框被切 ⇒ 该表标 `structure_lost`）。**任何按行/列切黑边的实现直接否掉**——它切不掉角楔形，还会切表格。

## Q4. 表格单元格几何重排：用 bbox 还是 polygon？表头识别错了怎么办？rowspan/colspan 怎么保？

**结论：行聚类用 polygon（四点多边形），bbox 只作兜底；表头不可信就**不输出**「列名: 值」视图，退回现有 row-major；既有 `tables[].rows/cells/html` 三个字段的结构一行不改，重排只产出附加视图。**

1. **现状事实**：仓库的表格结构里**完全没有坐标**。`src/data_loader/ocr_worker.py:16-32 table_rows(html)` 用 BeautifulSoup 解析 HTML，得到 `rows`（行文本列表）与 `cells`（每格 `{'row','text','rowspan','colspan'}`）。坐标在 PaddleX 侧：`parsing_res_list` 的 table block 只给 HTML 字符串 + block 级 bbox；单元格级几何要从 table 子流水线的结果里取，**A/B 件开工时第一件事就是现场确认能拿到什么**（`ocr_tables.py:24` 的 `self.inner.create_pipeline(self.table_config)` 另造的那条子流水线，其 predict 结果里应有 cell 级 boxes）。页面级文本几何是有的：`overall_ocr_res.rec_polys`（多边形）与 `rec_boxes`，`ocr_layout.py` 现有写法是 `if polygons is None: polygons=rectangles` —— **这个优先级直接沿用**。
2. **为什么 polygon 优先**：倾斜 1–2° 时相邻行的 **bbox 在 y 轴互相重叠**，按 bbox 中心聚类会把上下行串成一团（这正是 shadow/rot 变体"顺序损失 15.53pp"的机制）；polygon 的四点能给出中心与行方向，行带划分更稳。polygon 缺失时降级到 bbox，且此时**只做同行语义配对，不跨行推断**。
3. **表头识别错了怎么办（双保险）**：①表头行必须满足「该行单元格绝大多数是非数字文本 + 列名互不重复 + 单元格数 = 列数」；②任何一条不满足 ⇒ **不输出「列名: 值」视图**，退回现有 row_major，绝不硬分。另外签署区 pairs 分支（`ocr_worker.py:52` 的五组主体对：出卖人/买受人、卖方/买方、甲方/乙方、出租人/承租人、委托人/受托人；`:55-56` 还要求两侧各 ≥2 个签署字段）是**更高优先级**的分支，识别失败也不许回退成错误分组。
4. **rowspan/colspan 怎么保**：**不改** `tables[].rows/cells/html`（cells 继续带 row/rowspan/colspan；rows 继续是"行锚点列表"而不是展开矩阵 —— 4 列表格的表头行在 rows 里只有 `["出卖人","买受人"]`，因为每个表头 cell 的 colspan=2）。逻辑格位分配沿用 `table_body` 已有的 occupied 集合算法（`ocr_worker.py:38-45`），不要重写一套。几何重排的产物写成**附加字段**（例如 `tables[i]['grouped_rows']` / `tables[i]['cell_boxes']`），既有 `table_body` 产出的 row_major 与 pairs 分支**输出保持逐字不变** ⇒ 这样 CER 基线不会因为 B 件整体漂移。

## Q5. 改成「列名: 值」输出，规则引擎会不会误命中？需不需要单独回归？

**结论：不会引入误命中（实测三种形态命中集合完全相同）；真正的风险是**漏命中** —— 只要「标签」与「值」被拆到两行，R-DAILY-PENALTY 与 R-TEMPLATE-BLANK 会同时失效。因此「列名: 值」必须**同行输出**，且必须保留旧 row-major 作为并列输出之一。**

本机实测（脚本 `D:\Yuki\scripts\_w9_rules_dedup_probe.py`，直接 import 仓库 `src.agents.compliance_checker.evaluate_rules`，不改产品代码；产物 `D:\Yuki\logs\w9_skew_probe\rules_and_dedup.json`）。同一张签署区表，四种形态：

| 形态 | 命中规则 |
|---|---|
| V0 现状 row_major（TAB 分隔） | `['R-DAILY-PENALTY']` |
| V1「列名: 值」每行一对 | `['R-DAILY-PENALTY']` |
| V2 标签与值分行（值完整） | `['R-DAILY-PENALTY']` |
| V0 / V1 / V2 各加一行模板空白（金额______） | 三者都 `['R-DAILY-PENALTY','R-TEMPLATE-BLANK']` |
| **V3 标签与值分行，且值是 `__________` / 半句「乙方每日支付5‰」** | **`[]`（两个规则全漏）** |

机制（源码逐字）：`src/agents/compliance_checker.py:68` 里 R-DAILY-PENALTY 的句界字符是 `。；;\n`，句内必须同时出现「违约金」(`:74-75`)；R-TEMPLATE-BLANK 的 `[^\n。；;]{0,16}` 同样不允许换行（`:19-42`）。⇒ **换行即断句**。

决策（写进 B 件验收）：

1. 「列名: 值」与现有 row-major **并列输出**，不替换；既有形态字节不变 ⇒ 规则命中集合可逐条比对。
2. **标签与值必须同行**（硬约束）。
3. `clause_extractor` 的分段与分类正则要**单独回归**：「列名: 值」会多出大量短行，可能把条款切碎 —— B 件必须加一条分段回归测试（比对条款条数与切分边界）。
4. 不需要用 LLM 做重排（§8 也禁）。

## Q6. 回填去重改成文本级 n-gram：阈值多少？会不会误删真重复条款？怎么区分「重复输出」与「本来就重复」？

**结论：纯文本相似度**不可分**（实测同分），所以文本级 n-gram 只能当辅助信号；主判据必须是「同一版面区域/同一锚点」。可靠的可观测信号是**字段计数**，不是片段相似度。**

本机实测（证据 JSON `D:\Yuki\logs\w9_degraded_scan\degraded_scan_final.json` + 脚本 `_w9_rules_dedup_probe.py`）：

- `sig_field_duplicates`（营业执照号码/开户银行/税号/邮政编码/法定代表人/委托代理人/账号）：clean200、gray、jpeg30、rot1、rot2、rot2_dskx、phone、phone_dsk **全为 2**；**noise05 全为 4**；noise10 混合 **4/4/3/4/3/4/3**。
- 4-gram 包含度：真重复条款自比 = **1.0**；版面重复输出片段自比 = **1.0** ⇒ **同样高分，文本相似度本身不可分**。
- 重复是**交错**的：noise05 的插入样本形如 `买受人出卖人（章）:营业执照号码：买受人（章）：营业执照号码：住所：住所：法定代`；两半互相包含度仅 **0.2353**、Jaccard **0.1379** ⇒ 片段级比对抓不住交错重复。

根因（源码逐字，`src/data_loader/ocr_layout.py`）：现有去重只做两件事 —— `:63` 要求 det 框与原版面块**几何相交**（`intersection(b,box)>0`）才做 `overlap4` 比对；`:65` 的 `duplicate_candidate` 也要求与已接受候选**相交**。噪声把版面切碎后，原块与 det 框不再相交 ⇒ 同一段被判成漏检再插一遍 ⇒ 签署区字段出现 4 次。锚点插入位置同样是纯几何（按 `boxes` 的 y 边界找 `between_adjacent_blocks`，否则 `nearest_following_block_original_order_retained`）。

推荐三层做法（C 件）：

1. **锚点层（主判据）**：把"同一版面区域"从"bbox 严格相交"改成**归属关系**（同一 block 内 / 同一表格块内 / 同一文本行带）；噪声切碎后归属仍是同一个签署区块。
2. **文本层（辅助）**：同一锚点内做 4-gram 包含度比对，≥0.9 判重复并丢弃后出现者；0.6–0.9 只记 `layout_audit` 不丢（可疑）；<0.6 保留。**跨锚点不比对** —— 这一条是"不误删合同真重复条款"的保证。
3. **计数层（事后审计）**：对七个签署字段做出现次数统计（基线 2），>2 ⇒ 写进 `layout_audit` 并告警。噪声 05/10 的真实表现（4/4/3/…）说明这一层抓得住而片段相似抓不住。

配套：加全文一致性检查（同一标题如「买受人违约责任」不得出现两次、也不得缺失），不一致写 `layout_audit` + `warnings`，**不许静默通过**。

## Q7. 无线表格优雅降级返回什么？下游会不会静默把它当结构用？

**结论：降级必须返回四件套，缺一不可 —— `structure_lost=True`、`tables[i]['verified']=False` + 降级原因、`warnings` 一条人可读原因、`layout_audit` 非空并写明原因。现状最大的洞是 `fallback_reason` 被吞：**它已经在运行时产生，却没进 `input_ocr_pages`，下游只看到一个布尔值 + 一句自由文本，这就是"静默降级"。**

现状事实（我本人逐行核对）：

- `src/data_loader/ocr_runtime.py:241`：RapidOCR 兜底时返回 `{**value, 'engine':'rapidocr_onnx', 'structure_lost':True, 'fallback_reason':reason}` ⇒ **运行时层是有原因的**。
- `src/data_loader/documents.py:131-132`：`pages.append({'page':…,'source':'ocr','engine':…,'structure_lost':…,'renderer':'pypdfium2','dpi':200,'rendered_image_sha256':…,'layout_audit':…})` ⇒ **`fallback_reason` 没被透传**；`:133` 只把 `value.get('warnings')` 拼成"第 N 页：…"；`:135-138` 只按 `structure_lost` 加一句通用提示。
- `src/data_loader/ocr_worker.py:67-81 structure_result` 返回 `{text, tables, layout_reconstructed, layout_audit, warnings}`；`tables[i]` 已有 `'verified':False` 字段 ⇒ **结构上已有承载位**。
- 崩溃点（子代理给出行号、我用日志核对）：`paddleocr/_pipelines/pp_structurev3.py:261 → paddlex …/layout_parsing/pipeline_v2.py:1196 → paddlex …/table_recognition/pipeline_v2.py:1368 → :1072 split_ocr_bboxes_by_table_cells → :704 self.general_ocr_pipeline.text_rec_model(` → `AttributeError: 'NoneType' object has no attribute 'text_rec_model'`（日志 `D:\Yuki\logs\w8_unclip_sweep.log:46`、`D:\Yuki\logs\w9_degraded_scan\degraded_scan_persp.json:53-54`）。根因在我读过的源码里很清楚：`ocr_worker.py:114` 建引擎时 `use_table_recognition=False`，`ocr_tables.py:24` 用 `self.inner.create_pipeline(self.table_config)` **另造**一条表格子流水线，`:42-43` 预热完挂回 `table_recognition_pipeline` 并置 `use_table_recognition=True` ⇒ 这条另造的流水线**没有 general_ocr_pipeline** ⇒ 任何"无线表格"（边框不直）走到 `:704` 必崩。

下游"静默当结构用"的具体风险点：降级后 `tables[i]` 里的 `html`/`rows`/`cells` **仍然存在**（只是内容被拍平成「计量 价款 标的物名称 商标 规格型号…」），任何"tables 非空 ⇒ 表格已识别"的判断都会误判。⇒ 降级时必须：①`verified=False` ②`rows/cells` 明确标为不可信 ③`input_ocr_tables` 计数**只统计 verified=True 的表**（现在 `documents.py:134` 是 `tables.append({**table,'page':…,'engine':…})` 全量计数）④`fallback_reason` 透传进 `input_ocr_pages`。

D 件还要顺带修的两个观测缺口：

- `ocr_runtime.py:127-129 _table_deadline` 用 `left = max(0, startup_timeout - (now - process_start))`，表格模型与基础模型**共用同一个 180s 预算**；冷启动基础 OCR 自己就 160.73s ready，表格只剩 ~19s ⇒ 超时后 `self.stop('表格模型后台加载超时，原生工作进程已终止；未自动重试')` **把已就绪的基础 OCR 进程一起杀掉** ⇒ 整条结构路挂掉、全页降级 RapidOCR。这是 F 件的 F-1/F-2，但也决定了 D 件"表格降级"时基础能力必须还在。
- `ocr_runtime.py:189 status()` 的状态结构是嵌套的（`table.state`、`init_seconds.structure`、`process_start_to_base_ready_seconds`、`primary_reason`/`fallback_reason`），F 件报"预计 N 秒后重试"时要用这里的真实数字，不要现编。

## Q8. CER 门槛定在合成图上合不合理？会不会过拟合我自己的合成噪声？

**结论：门槛本身合理，但它的**合法用途只有两个** —— 回归护栏 + 暴露未修的雷。它**不能**代表真实扫描件成像分布，报告里必须写「合成退化集上的 CER」而不是"扫描件准确率"。同时门槛一旦为实现放宽就等于本轮作废，我会独立复核 git 历史。**

判断依据：

1. 合成集覆盖的是我亲手造的退化维度（倾斜/灰度/JPEG/高斯噪声/透视/阴影/手机翻拍），它**系统性地**不包含：真实扫描仪的色偏与背景不均、装订阴影与弯曲、复印代偿、纸张纹理、字体缺失等等。所以 §7 里 `shadow ≤8.0%` 这条门槛，实际是"我的阴影模型 ≤8%"，不是"任何阴影 ≤8%"。
2. 门槛与基线的距离要讲清楚来源：rot2 从 31.14% 降到 ≤12% 靠的是**纠偏 + 表格顺序归一**（把两个已知雷排掉），不是"模型变强"；shadow 的 15.53pp 顺序损失靠顺序归一，与倾斜无关。报告里必须把"哪个变体是被哪个改动救的"逐条对上，否则数字会显得莫名其妙。
3. 过拟合的对策（写进 E 件自审清单）：①**门槛不得动**（§7 已写死，做不到就报做不到）；②必须有一条**走产品真实入口**的无文字层 PDF 端到端路径（§6.5 F 的 `scripts/w9_make_imaged_pdf.py` → `load_contract`/上传 API），这条走的是真链路而不是脚本直调；③**真扫描件样本仍为 0**（`data/raw` 三份 PDF 全部有文字层），这个缺口必须在报告里显式写出来，不能拿合成集充数。

**顺带查出一个既存数据 bug（会影响所有人读这份证据）**：`D:\Yuki\logs\w9_degraded_scan\degraded_scan_final.json` 的 `order_free_cer` 存的是**分数**（clean200 = 0.0329 即 3.29%），而 `cer` 存的是**百分数**（3.8922），`order_loss` 直接相减 ⇒ 存成 3.8593，**真值应为 0.6022pp**；rot2_dskx 同理存 31.232、**真值 25.7474pp**（与 W9 指令 §0 表的 25.75pp 一致）。十个变体同错。⇒ **指令里的数字是对的，JSON 的 `order_loss` 字段单位错了**；任何引用顺序损失的地方都必须重算，否则会把顺序损失夸大约 6 倍。E 件修 bench 时要一并修掉这个字段。

---

## 本轮查到的既存缺陷清单（按建议修复顺序）

| 编号 | 位置 | 现象 | 根因 | 影响 |
|---|---|---|---|---|
| W9-BUG-01 | `src/data_loader/ocr_worker.py:114` + `src/data_loader/ocr_tables.py:24` | 透视/裁剪纠偏变体整页抛 `AttributeError`（`general_ocr_pipeline` 为 None） | 表格子流水线是另造的，没有挂 general OCR 流水线 | 三个变体无文本可比，§7 门槛直接不可测 |
| W9-BUG-02 | `src/data_loader/documents.py:131` | 降级原因不可见 | `ocr_runtime` 产出了 `fallback_reason`，组装 `input_ocr_pages` 时没透传 | "假成功"，下游无法区分真降级与真识别 |
| W9-BUG-03 | `src/data_loader/ocr_runtime.py:127-129` | 表格超时把已就绪的基础 OCR 进程一起杀掉 | 表格与基础模型共用 180s 预算；`self.stop()` 停整个工作进程 | 冷启动第一份扫描件必然整页退化成 RapidOCR |
| W9-BUG-04 | `src/data_loader/ocr_layout.py:63-65` | 噪声下签署区字段出现 4 次 | 去重只看几何相交，版面被切碎后不相交 | CER 20.66%、条款被插两遍 |
| W9-BUG-05 | 证据 JSON `order_loss` 字段 | 顺序损失被夸大约 6 倍 | `order_free_cer` 存分数、`cer` 存百分数，直接相减 | 复验会读出错误结论 |
| W9-BUG-06 | `src/data_loader/ocr_layout.py` 锚点 | 纠偏后「买受人违约责任」条款丢失 | 回填锚点纯几何（按 y 边界插队） | 条款缺失，属漏检 |

## 下一件的验收要点（给 A–F，按件）

- **A（纠偏）**：角度估计用投影方差，|θ|≤5°、sharpness≥0.25、文本像素占比在区间三重门；估角失败/异常 ⇒ 原样返回不猜；旋转 expand=True + **白填充**（不裁剪）；估计在缩略图上做；证据 `tests/test_w9_deskew.py`：1°/2° 残差 ≤0.3°、正常图不误判、失败走回退。
- **B（表格重排）**：polygon 优先、bbox 兜底；表头不可信 ⇒ 不输出分组视图（退回 row-major）；**标签与值同行**；`tables[].rows/cells/html` 结构与既有 row-major/pairs 输出**逐字不变**；补 `clause_extractor` 分段回归；证据 `tests/test_w9_table_order.py`。
- **C（回填去重）**：主判据＝锚点归属，文本 4-gram 只作同锚点内辅助（≥0.9 丢、0.6–0.9 记审计）；跨锚点不比对（保证不误删真重复条款）；加七字段计数审计（基线 2，>2 告警）与全文一致性检查；证据 `tests/test_w9_backfill_dedup.py`。
- **D（无线表格降级）**：就地捕获 AttributeError ⇒ `structure_lost=True` + `verified=False` + 降级原因 + `warnings` + `layout_audit`；进程不退出、整页仍有文本；**rot2_dsk 与 persp/persp_phone 两个触发条件都要覆盖**（bench 已改成逐变体隔离崩溃 ⇒ "整轮跑完但那行是 crash" 判不通过）。
- **E（对抗性自审）**：查"静默失败/假成功/降级没上报/阈值被放宽/测试只为迎合实现"五类；顺手修 W9-BUG-05；产物 `docs/reports/W9_round1_report.md` + `docs/reports/evidence/W9/` + `scripts/w9_degraded_bench.py`（去掉对我私有路径的依赖）+ `scripts/run_w9_checks.py`。
- **F（无文字层端到端）**：预算分离（W9-BUG-03）、冷启动给"预计 N 秒后重试"且 N 取自 `ocr_runtime.status()` 的真实数字、表格就绪后必须拿到 `engine=pp_structure_v3_mobile` 且 `structure_lost=false` 且 `input_ocr_tables ≥ 1`（不许用 RapidOCR 冒充成功）、`input_ocr_pages` 必须带 `fallback_reason`（W9-BUG-02）、端到端 ≤90s；证据 `tests/test_w9_imageonly_pdf.py`。

## 复核的边界（自曝）

1. 子代理**没能直读仓库**（allowlist 只到 `D:\Yuki`），它给的行号是从既有产物反推的；本报告里所有 `file:line` 引用要么是我本人逐行读过的，要么明确标注了"子代理转述、用日志核对"。
2. §8 的门槛我**没有改**，也不建议改；本报告只解释门槛的适用边界。
3. 本轮**未改任何产品代码**：工作区改动 = 本报告一个文件（外加 `?? docs/plans/` 两个未跟踪文件，是否入库待主人定）。
4. 真扫描件样本 0 的缺口**没有补上**，本报告的所有 OCR 数字都来自合成退化集。
