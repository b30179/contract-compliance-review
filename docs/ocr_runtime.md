# W7 本机离线 OCR 使用说明

当前工作区中，含 OCR 识别内容的合同在报告和履约页保留待核对的识别片段。用户应对照原 PDF，在「履约提醒 → 录入履约事项」手工填写核实后的事项、日期和依据。普通文字输入仍可预填有明确依据的日期。

从「合规报告 → 核对原页」进入时，左侧显示保存的 PDF 原页，右侧显示审查实际使用的本页文字层或 OCR 文本。可翻页、放大原页。条款跨页时，各页只高亮本页对应的文字。归档后可从「合同资料库 → 已归档 → 原文证据」继续核对。旧报告缺少有效分页记录时显示「页码待核」，同时保留可核对的全文偏移定位。原件暂不可预览时，本页抽取文本仍可阅读。

文字层PDF继续用pypdf，TXT/DOCX/JSON没有OCR分支。OCR默认关闭，必须显式设置本次服务进程的 `CONTRACT_REVIEW_OCR_ENABLED=1`。主路为PP-StructureV3 mobile，失败/超时才尝试RapidOCR；后者一定标记 `structure_lost=True`。识别与模型重建均需人工核对，本批没有真实扫描件验收。

## 本机准备与启动

本轮未改venv或系统包；基础直接依赖声明在 `requirements.txt`，Paddle链为可选的 `requirements-ocr.txt`。干净机器尚未复建验证，继承系统包的历史15条冲突没有被这些声明修好。以后安装应使用独立环境，不要直接升级当前共享环境。

已有本机模型和隔离补充包时，可用下面的本地复制工具预置；目标存在即拒绝，不覆盖旧产物，不联网下载：

```powershell
.\.venv\Scripts\python.exe -B scripts\w7_prepare_ocr_models.py --extra-source D:\Yuki\projects\ocr-bench\libs
```

本轮已执行该命令；复验时不要重复覆盖。8个模型的24份推理文件共 **792,554,135字节**，清单为 `docs/reports/evidence/W7/model_preload.json`。复制到 `.runtime/ocr-models/`，未带入VL、公式、额外region及文档矫正模型；原缓存未删除。仅将缺失的补充Python包复制到 `.runtime/ocr-extras/` 并在OCR子进程挂载，没有写venv或全局site-packages。模型和补充包都不进Git；跨机需另行预置，不能把Git克隆称完整离线包。

```powershell
$env:CONTRACT_REVIEW_OCR_ENABLED='1'
.\.venv\Scripts\python.exe -B -m src.api.app
```

可覆盖 `CONTRACT_REVIEW_OCR_MODEL_ROOT` 和 `CONTRACT_REVIEW_OCR_EXTRA_LIBS`，默认即上述两个项目内目录。工作进程禁止套接字联网；每个模型明确给本地目录，缺失不会自动补权重。Windows原生Paddle不接受中文绝对模型路径，因此只在私有子进程内切换到模型目录并使用ASCII相对路径，不改服务cwd，不建junction/subst，不改系统设置。

## 就绪、延迟与失败

服务后台各预热一个结构OCR和Rapid工作进程，HTTP进程只读状态和传递任务，不导入Paddle。`GET /api/ocr/status` 与九页现有状态栏显示未启用/预热中/就绪/降级/不可用。配置开关打开不等于模型ready；第一次扫描若仍在预热会明确要求稍后重试，文字PDF不等待模型。

仅配置但没有启动服务/预热时，额外显示“已启用但尚未启动”，不会假报正在加载。短文字页检查普通图像、嵌套Form和内联图像；循环引用有保护，过深而无法完整检查的Form保守进入OCR。此规则仍不能证明长文字层覆盖了原图的全部正文，必须人工核对。

单页总识别预算默认120秒（`CONTRACT_REVIEW_OCR_PAGE_TIMEOUT`，允许1—120），主路约占80%并为Rapid保留预算。超时终止卡住的工作进程，不让原生推理在线程中继续跑；不自动无限重启。加载预算默认180秒（`CONTRACT_REVIEW_OCR_STARTUP_TIMEOUT`，1—300）；结构CPU线程默认8（`CONTRACT_REVIEW_OCR_CPU_THREADS`，1—8），Rapid最多2线程。Windows工作进程使用低于正常的优先级，保留UI响应空间。冷加载时间和ready后的识别时间分开，具体数值见W7基准。

每份最多20个OCR页、总处理预算180秒；单页渲染最多800万像素、200dpi。超过预算或任一扫描页两个引擎都失败时拒绝本次读取，不将已读到的其他页冒充完整审查。长文件应拆分并人工核对。两个引擎都无可用文字也拒绝，空白页不生成假正文。

出现问题时检查 `.runtime/ocr-workers/*stderr.txt`：公开状态给出安全原因，初始化日志留在本机。关闭服务会停止工作进程。方向/公式/印章/图表/手写专项均未实现；尤其显式关闭 `use_table_orientation_classify`，不要因默认值又加载方向处理。

## 来源与表格

`input_text_source` 为 `text_layer` / `mixed_ocr` / `ocr_only`；逐页引擎、页码、渲染参数/哈希在 `input_ocr_pages`，未处理页在 `input_unreviewed_pages`。结构主路保留 `input_ocr_tables` 的原HTML、每行单元格列表及rowspan/colspan；这些是未经人工核验的模型结构，不是已签业务事实或金标准。规则正文中的表格是声明过的行列文本，span对应关系须回查HTML及原图，不能宣称已实现复杂表格法律语义推理。

`input_ocr_pages` 的 `text_start_offset` 和 `text_end_offset` 采用同一份审查正文中的字符偏移，左闭右开，分页分隔符留在页范围之外。预览逐次核验当前身份、归档状态和保存原件的 `input_sha256`，在本机生成单页 PNG，响应禁止缓存。标黄定位的粒度为抽取文本，原页用于人工比对。

Rapid降级的警告在报告及预览流程可见；主路文案为“模型重建、需核对”，降级文案为“未做版面还原、表格结构已丢失”。短文字签字页不因不足50字被覆盖；短文字层覆盖图像时须补识别并核对重复。新字段追加在total=False的AgentState，原输入PDF SHA不改。

## 复现

```powershell
.\.venv\Scripts\python.exe -B scripts\w7_ocr_benchmark.py --pages 1,20 --profiles normal,moderate,strong
.\.venv\Scripts\python.exe -B -m pytest tests\test_w7_ocr_fallback.py -q
```

基准输出仅允许新文件；复跑用 `--output docs/reports/evidence/W7/<新名字>.json`。三个降质档由现有PDF渲染生成，无真实扫描样本；保留标点的标准CER和Yuki兼容匹配误差分列。小图测试现场生成400×200中文图片验证真实Rapid引擎，不向仓库提交图片，不构造“全图PDF端到端验收”伪样本。


## W8分阶段加载

基础layout/det/rec先在私有进程构造；五个原表格模型后台加载并接回同一流水线，权重与默认CPU8线程保持。text_ready仅表示基础文字可用，表格仍预热；ready才表示表格完整就绪。预热表格请求明确要求稍后重试，不以Rapid或空正文冒充成功。表格永久失败另列table_unavailable，真实降级仍标structure_lost。

状态init_seconds.structure为基础阶段（含导入），init_seconds.table为表格后台阶段；process_start_to_base_ready_seconds与process_start_to_full_ready_seconds记录实际进程到就绪时间，未就绪为null。加载总预算从进程启动计，不因分阶段重新获得180秒；超时终止原生进程。私有进程关闭PaddleX训练仓库急切初始化，但当前SDK导入仍实测约40秒；现版任务书按基础75秒/完整180秒/表格预测33秒验收，预测用指定脚本三次最小值；初次与中位数也须公开。基础就绪在并发UI与索引冷启动时曾108.859秒，不能承诺75秒上界；详见W8报告。

正文只对明确签署双栏按主体顺序输出，二维表格对象保留；overall_ocr_res中未被覆盖的文字按几何位置回填。layout_audit记录接受/拒绝原因，缺少全页OCR、坐标无效或低分候选会有可见补核警告。原文合法重复保留，不按全文4字去重。
