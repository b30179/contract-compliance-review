# W5 OCR 依赖评估（只评估，不安装）

任务批次：2026-10-29。本机采样时间：2026-10-29 15:35:14 UTC（北京时间 23:35:14）。原始命令结果、包位置、模型 revision/字节数及未知值见 [ocr_assessment.json](evidence/W5/ocr_assessment.json)。

## 1. 结论与本轮边界

**当前环境尚不能宣布 PaddleOCR-VL 可用，但已有可进一步验证的本机直接推理路线，不能据此认定绝对装不上。** 本机 Python 3.11 和 RTX 2070 有相应官方支持路径；当前 Paddle CPU 3.2.0 低于模型卡要求的 3.2.1，环境继承系统包且存在依赖冲突，完整管线没有构造、加载或推理。本轮安装包数、下载权重字节数、OCR 推理次数均为 **0**。

后续如获安装授权，应先决定明确的管线版本和隔离方式，再验证单页、低并发的完整管线。不能直接升级现有共享环境，不能把“包可见”“权重约 2GB”写成“离线 OCR 已交付”。本轮没有证明“安装不可能”，也没有开展安装。

## 2. 本机环境实测

| 项目 | 实际结果 | 解释 |
|---|---|---|
| 操作系统 | Windows 11 Home Insider Preview China，10.0.26340，64-bit | 由 Win32_OperatingSystem 读取 |
| 本轮解释器 | 仓库 `.venv/Scripts/python.exe`，Python 3.11.9，AMD64 | 未切换解释器、未修改虚拟环境 |
| 环境隔离 | `include-system-site-packages = true` | 下列 OCR 相关包实际位于 `C:/Program Files/Python311/Lib/site-packages` |
| GPU | NVIDIA GeForce RTX 2070，Compute Capability **7.5**，驱动 **617.42** | 由 `nvidia-smi` 读取；不采用 WMI 的 AdapterRAM 数值作为显存容量 |
| GPU 显存 | 总计 **8192 MiB**；采样时空闲 **5127 MiB**、已用 **2880 MiB** | 空闲量随其他程序变化，不是 OCR 可独占容量承诺 |
| 系统内存 | 总计 **17,047,195,648 B**；采样时空闲 **5,149,760 KiB** | 不是持续空闲内存或管线峰值实测 |
| D 盘 | 采样时空闲 **449,182,814,208 B** | 包缓存、模型和临时文件尚未创建 |
| C 盘 | 采样时空闲 **40,498,524,160 B** | 未改变系统盘、Docker 或模型缓存配置 |

| 可见发行包 | 版本 |
|---|---:|
| paddlepaddle（CPU） | 3.2.0 |
| paddlepaddle-gpu | 未安装 |
| paddleocr | 3.6.0 |
| paddlex | 3.6.1 |
| torch | 2.11.0 |
| transformers | 5.8.0 |
| safetensors | 0.7.0 |
| numpy | 2.3.5 |

`python -m pip check` 实测退出码 **1**，共 **15 条**依赖冲突，全文保留在证据 JSON；其中 PaddleX 3.6.1 要求 PyYAML 6.0.2，实际为 6.0.3；PaddleNLP 2.6.1 要求 protobuf 3.20.2，实际为 7.35.1。包版本来自发行元数据，本轮未导入 OCR 推理组件、未执行它们可能触发的模型下载。

## 3. 权重来源、版本与体积

官方当前默认管线为 **v1.6**；旧 `PaddleOCR-VL` 仓库对应 **v1**，不能把其体积、环境和新版混报。未来实现必须显式固定 `pipeline_version`、模型 revision 和文件校验和。[官方使用指南](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/PaddleOCR-VL.html)

下表是本轮成功读取官方 Hugging Face **JSON 元数据**所得的精确字节数，没有请求权重文件。仓库总字节是元数据全部文件大小之和，含说明、配置等，不能解释为安装后的磁盘占用。

| 官方仓库 | 锁定 revision | 主权重字节数 | 仓库全部文件字节数 |
|---|---|---:|---:|
| [PaddlePaddle/PaddleOCR-VL（v1）](https://huggingface.co/PaddlePaddle/PaddleOCR-VL) | `7fa00a8c55b735ba51ba49a9058f3f9c57a99a11` | 1,917,255,968 | 2,144,156,890 |
| [PaddlePaddle/PaddleOCR-VL-1.6](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6) | `c5630abae1d940eafe0697512a0325494b02ab42` | 1,917,255,968 | 1,930,462,423 |
| [PaddlePaddle/PP-DocLayoutV3](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3) | `241f8bdfc77a7c7bee915a5057aaee58c235a8d3` | 130,806,572 | 132,018,611 |

三个官方模型仓库元数据均声明 Apache-2.0。主权重 SHA256 及首查 URL 见证据 JSON，后续真正取得文件时仍须对本地字节校验，元数据不能代替本地校验。

VL1.6 完整识别流程还需要版面模型。官方 PaddleX 3.6 管线配置使用 **PP-DocLayoutV3 + PaddleOCR-VL-1.6-0.9B**，文档方向与展平预处理默认未启用。[官方配置](https://github.com/PaddlePaddle/PaddleX/blob/release/3.6/paddlex/configs/pipelines/PaddleOCR-VL-1.6.yaml)

VL1.6 与 PP-DocLayoutV3 两个仓库全部文件合计 **2,062,481,034 B**（约 2.06GB，十进制）。这是上述指定仓库的资产规模，**不包含** Python 运行环境、CUDA 依赖、安装展开、缓存副本、可选预处理模型和 OCR 输出。只运行 VLM 也不能作为完整文档管线验收。

## 4. Python、Windows 与硬件兼容性

官方 Windows 安装说明包含 Python 3.11/x64，故 Python 次版本本身不是阻断项；模型卡要求 Paddle ≥3.2.1 与 PaddleOCR 的 doc-parser 依赖，现有 Paddle 3.2.0 不满足，发行包存在也不证明 extras 已完整安装。[Paddle Windows 说明](https://www.paddlepaddle.org.cn/documentation/docs/en/install/pip/windows-pip_en.html)、[VL1.6 模型卡](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6)

官方给出的本地 Paddle/Transformers 路线支持 x64 CPU，NVIDIA 路线要求 CC≥7.0、CUDA≥11.8；本机 CC7.5 存在直接推理评估路径。vLLM、SGLang、FastDeploy 不支持原生 Windows，其加速路线要求或推荐 CC≥8.0，因此本机不能按这些服务端路线默认配置交付。驱动版本不等于相应 GPU wheel、运行库和模型已验证。[官方硬件矩阵](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/PaddleOCR-VL.html#paddleocr-vl-inference-method-and-hardware-support-matrix)

| 资源问题 | 本轮能确认的范围 |
|---|---|
| 显存最低要求 | 旧 v1 的 FastDeploy 指南建议 GPU≥8GB，但这是指定后端/版本建议，不能推成 VL1.6 全管线保证 |
| 共享内存 | 同一指南建议共享内存≥4GB；这不是系统 RAM 最低配置，不能与显存或系统内存混用 |
| 系统 RAM 最低量 | 本轮核对的官方材料没有给出可通用于本机 VL1.6 完整管线的硬下限，**未知** |
| 本机峰值显存/RAM | 没有加载模型，**未知**；8GB 总显存也不能证明批量、长页或高分辨率输入不会 OOM |
| CPU 降级 | 官方存在 CPU 路线，但本机完整管线的可运行性、延迟和内存峰值均未测，不能承诺性能 |

v1 后端硬件建议来源：[FastDeploy PaddleOCR-VL-0.9B 指南](https://paddlepaddle.github.io/FastDeploy/best_practices/PaddleOCR-VL-0.9B/)。未来原型应记录实际设备、空闲资源、页分辨率、batch、并发、dtype、超时与峰值，再决定是否保留 GPU 路线。

## 5. 离线包、安装耗时与磁盘代价

**离线封装有官方路径，当前没有制作离线包。** 离线必须包含固定版本的运行依赖及所有启用模型，显式配置本地模型目录；不能让缺失目录在首次运行时隐式联网。官方也提供预置模型的离线镜像，部署需另行确认 Docker/WSL/GPU 透传条件。[官方离线方法](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/PaddleOCR-VL.html#11-method-1-using-docker-image)

| 方案 | 可核实的资产规模 | 仍未知或额外成本 |
|---|---|---|
| 固定 VL1.6 + LayoutV3 本地依赖包 | 上述两个仓库共 2,062,481,034 B | wheel 依赖闭包、展开大小、缓存、可选模型、实际兼容性均未解析，完整安装大小未知 |
| 官方 Paddle 管线离线镜像 | 官方说明约 **10GB** | 镜像层展开、导出 tar、WSL/Docker 存储及 GPU 透传未测 |
| 官方 vLLM 离线服务镜像 | 官方说明约 **15GB** | 本机架构与原生 Windows 路线不宜作为默认部署；另需管线客户端 |
| 官方 FastDeploy 离线服务镜像 | 官方说明约 **45GB** | 同上，不能按“权重 2GB”预算这一部署方式 |

镜像大小是官方近似声明，非本机下载实测，不应直接当作最终占用。未来应固定版本/镜像 digest，再计算是否需同时保留下载包、解压目录与回退版本。

预计安装时间目前只能写：

`总时间 = 实际下载字节 / 实测有效带宽 + 依赖解析与安装 + 解包/导入 + 首次加载与受控验证`

本轮未下载、未测速、未安装，因此 **完整安装分钟数未知**。磁盘规划亦需采用 `模型 + wheel/镜像 + 展开环境 + 缓存/副本 + 输出 + 安全余量`，而不是仅计主权重；D 盘当时有空间不等于已证明安装兼容或系统盘预算足够。

## 6. W5b 的降级与未知值口径

当前继续使用已有 TXT、DOCX 和**有文本层 PDF**的文本提取链路。它们的提取时间和后续审查时间应按载体分别计量；有文本层 PDF 不算扫描件 OCR。

扫描图像、纯图像 PDF、旋转/模糊/盖章等扫描输入，在没有经授权完成 OCR 和人工核对前统一写：**扫描件性能层未覆盖**。OCR 耗时、峰值 RAM/显存、识别质量、由扫描件触发的审查质量均为 **未知/未覆盖**；不得填 0、复用文本 PDF 数值，或用人工抄录文本冒充 OCR 输出。

若后续成本或兼容性验证失败，应保留失败命令、版本和原因，明确只交付文字载体范围。人工转录只能作为另一个有来源和操作者说明的输入方式，不能证明扫描件自动处理能力。

若后续批准做原型，验收需包含真实扫描输入及人工对照、禁止外网自动补权重、完整管线执行、单页资源记录、超时/OOM/依赖失败记录。原型结果只覆盖实际测到的设备、版本和样本，不能提前扩大结论。

## 7. 核查过程与限制

- 本机只读命令：`Get-CimInstance`、`Get-PSDrive`、`nvidia-smi --query-gpu=...`、仓库解释器的 `importlib.metadata` 与 `python -m pip check`；准确输出见证据 JSON。
- 网络只读取官方文档和官方 Hugging Face 元数据 JSON，没有请求权重文件。首查三个元数据请求成功；稍后的刷新遇到 `URLError: TLS handshake timed out`，未生成半份证据、未伪造复查成功。JSON 明确保存本轮首查精确值，首查未记录精确时间，主机采样 UTC 单独记录。
- Context7 的库解析请求返回 `Monthly quota exceeded`；没有申请新 key，改用上述官方来源核验。
- 本报告没有安装、模型加载、推理、扫描性能或本项目识别质量结果。官方页面中的模型评测数字不作为本项目结果引用。

## 8. W7 OCR 分层实测与选型（2026-10-30，补充而非改写W5历史）

W5只评估的边界保留。W7在本机已预置缓存基础上实现了可选逐页OCR；本节是新的实现/合成基准，不能把前面W5的0安装/0推理改成不存在，也不宣称真扫描件性能已覆盖。独立选型见 [W7_plan_review.md](W7_plan_review.md)，运行与缺失依赖处理见 [OCR说明](../ocr_runtime.md)。

三层入口：pypdf逐页文字层直抽；无完整文字层时调用PP-StructureV3 mobile；主路初始化/识别失败或超时后真正调用RapidOCR并标structure_lost。TXT/DOCX/JSON没有OCR分支。22页原始文字与PyMuPDF去空白后虽相同，但22页未归一化字符串都不同，故保留pypdf，不改精确归档匹配和证据偏移的刻度。

本轮从已有缓存复制8模型/24推理文件共792554135字节到忽略目录，另复制缺失补充包到自有.runtime目录，没有安装/升级venv或全局包，没有下载模型，没有VL/公式/方向/印章/图表专项。Paddle全链路为requirements-ocr.txt可选组，基础只新增直接用到的RapidOCR、pypdfium2、Pillow；15条共享环境历史冲突没有被解决，不冒称干净机器已复建。

模型在两个独立持久进程预热，Web进程不导入Paddle；状态接口和九页原状态栏可见。首次扫描未ready时明确要求稍后重试；单页120秒，主路使用约80%并为降级预留预算，超时终止进程、不无限重试。单份20个OCR页/180秒、单页800万像素限制。主路保留原表格HTML和span属性，但未人工核验；Rapid只有行文字，未还原版面和表格，降级警告立即出现在上传结果及报告中。

原生Paddle初次无法打开中文绝对模型路径，导致所有主路请求降级，见[失败首跑](evidence/W7/ocr_benchmark_attempt1.json)。已通过仅在私有进程切换cwd、使用ASCII相对模型路径修复，不改系统映射；最终基准严格统计actual_engine，不把降级当主路成功。

### 8.1 最终本机合成基准

命令：`.venv/Scripts/python.exe -B scripts/w7_ocr_benchmark.py`。证据：[ocr_benchmark.json](evidence/W7/ocr_benchmark.json)。以下只列normal档，moderate/strong和每个渲染SHA、包版本、线程、标准CER、兼容误差均在JSON。结构8线程、Rapid2线程、Windows子进程低于正常优先级；最终轮与pytest分开执行。并发探索轮不作性能结论，见[运行上下文](evidence/W7/benchmark_contexts.json)。

|输入|实际路径|预测秒|Yuki参考匹配遗漏指标（非标准CER）%|标准CER（保留标点Levenshtein）%|表数量|
|---|---|---:|---:|---:|---:|
|22页合同第1页|pp_structure_v3_mobile|8.141000|1.6949|6.1538|0|
|22页合同第1页|rapid|2.875000|1.6949|1.5385|0|
|22页合同第20页|pp_structure_v3_mobile|9.828000|0.9662|2.0921|0|
|22页合同第20页|rapid|5.750000|2.8986|5.4393|0|
|表格页|pp_structure_v3_mobile|25.297000|8.6176|15.7186|2|
|表格页|rapid|8.188000|7.1813|16.0180|0|

**W8补充：签署顺序与表格结构分开评价。** 兼容列是Yuki参考匹配遗漏指标，不是标准CER，更不是表格结构错误率；8.6176%主要受签署区阅读顺序影响。连同首行合并表头按完整签署逻辑栏展开，编辑距离105→34（标准CER15.7186%→5.0898%），回填标题后26/668=3.8922%。金额表另有原始PDF矢量格逐项参照：11×8逻辑网格合并后74个单元格锚点，跨度位置74/74、沿用Yuki算法的token探针19/19；非空文本唯一差异是“合计人民币金额（大写）：￥：”末尾全角冒号被识别为半角。独立GT由PyMuPDF find_tables从原始PDF矢量文字层自动抽取，与OCR路径独立；非人工标注，本轮未新增人工金标准。见[W8报告](W8_round1_report.md)与[真实原始输出](evidence/W8/a_native.json)。

文字层整份1.016000秒/22页，每页46.182ms，input_text_source=text_layer，OCR调用页0。结构加载58.109000秒、Rapid加载1.000000秒，与ready后的预测时间单列。最终7次结构、7次Rapid，失败0；表格结构主路返回2表，Rapid返回0表。返回2表和span属性不等于单元格逐项正确，也不代表跨页/无线框表覆盖。

**偏离如实保留：**本轮部分normal页时延未落入Yuki值±30%，例如结构第20页9.828秒、Rapid第20页5.750秒。使用PDFium渲染、受控线程和进程IPC，与Yuki原脚本条件不同；这些差异尚未被单因素试验归因为某一个原因，不能用猜测宣布速度目标已满足。仍是秒级流程，但不把6.4—6.8秒复制成产品承诺。小数点/百分号等标点保留后CER明显高于旧匹配遗漏指标；三档样本只是现有文字PDF的降质合成。W7当时尚无该页逐格参照，W8补充如上；仍无真实扫描代表集及正式人工金标准。

### 8.2 验证与尚未覆盖

测试文件为tests/test_w7_ocr_fallback.py，真实OCR条目只生成一张400×200中文图验证Rapid；其余逐页路由/缺失/警告使用明确夹具，没有造全图PDF端到端用例。原tests/test_documents.py的空白PDF错误匹配仅由“W2不做OCR”改为“OCR兜底”，是功能文案更新，未删除测试或放宽120秒预算。图的原件不进仓库，金标准候选未改。

B阶段全量最终结果由W7报告及原始pytest日志给出；九页首屏在C2开启OCR后台预热后复验，模型冷加载与首屏不混计。真实扫描质量、复杂表格、跨机离线完整包和长期资源占用未验收。今后应使用真实扫描输入与独立人工对照；当前只表述“无文字层页面已具备OCR兜底，质量见合成实测”。
