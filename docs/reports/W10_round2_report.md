# W10 第二轮收尾报告

2026-11-03；开工HEAD=f46a348，只有原有未跟踪docs/plans/，无remote。任务依据为主人粘贴的2026-11-02完整指令；全量门槛至少552 passed、239 subtests、0 failed，未放宽。

## 1. 范围、提交与授权边界

按A→B→C→D→E分别提交，作者黄垚钧 2394252752@qq.com；五项完成后在E的HEAD实跑，再追加仅证据与文档引用的归档提交。最终hash与完整尾行将在归档时补齐。

主人逐项确认：既有OCR模型/验证索引只读、本轮新临时夹具和日志可读写，不改既有模型/索引/业务记录、不重建全量索引；历史原件保留并排除旧名搜索验收；允许追加纯证据提交。不访问data/indexes/，不改docs/plans/、项目.venv/或系统配置。

## 2. A：变体和正向字段

- gray保留PNG单通道L，不人为加噪声；黑白样本转回RGB后像素可相同，不同编码SHA不等于独立视觉退化实验。
- 已知控制注入+2.0°并施加已知逆角；估角控制注入+2.7°、估计后纠正，不硬编码估计角。实际模板估计−2.0°/−2.7°；不同输入不用于宣称某纠偏算法更优。
- 旧字段has_missing_heading改为heading_present；当前代码、活动文档及新证据使用正向语义，历史原件按主人确认保留并排除搜索验收。
- 每变体记录真实函数名、模式、注入角和估计角；全14至少13个SHA、两旋转控制不同SHA加入协议门槛。不放宽原CER/90秒；rot2_dsk按本轮要求增加≤8%。
- 定向原始日志：evidence/W9/W10_A_targeted_20261103/pytest.txt，6 passed, 14 subtests passed in 1.11s；审计钩子禁止.runtime/data/indexes/docs/plans。
- 实际模板仅变换：evidence/W9/W10_A_transform_20261103/transforms.json，14个不同PNG SHA；L模式/旋转不同/至少13项均true。没有运行OCR，不能冒充CER验收。
- 原生CER、区域计数和全量pytest待最终E的HEAD实跑，未测项目不填PASS。

## 3. B：按签署区域计数

geometry_table_body发布实际两主体检测框范围、原始区域文本与table_index；worker只在几何重排实际采用时暴露该证据，不改tables四键数据。新ocr_signature.py逐区域每字段期望1次，两主体合计2次；缺次、超次、重复区域记录全部留痕。没有区域证据就计0并失败，不退回全页计数。签署主体区域内次数的验证范围仅为既有五个签署字段，不能推成所有正文的重复守恒证明。

新增tests/test_w10_sig_region.py共6例：跨区域合法重复、同一区域3次、区域外同字段不计入、未采用几何不给成功、重复region_id拒绝、worker真实几何路径与四键原样。与W9顺序/W8回填/A合跑原始尾行：42 passed, 14 subtests passed in 1.55s；证据evidence/W9/W10_B_targeted_20261103/pytest.txt。原生14项每区域是否均1仍待最终实测，不预填PASS。

## 4. C：D02与D04

依据原审稿报告D02/D04，分别处理：

- D02保留现有单向子序列覆盖守卫，不声称它证明重复次数守恒。实测“付款100元”重复两段对一段仍返回true；而既有合成DEGRADED_HTML恢复夹具有3份字段，检测框证明两个主体各1份，盲目改为HTML字符次数相等会拒绝该必需的几何恢复。HTML无逐片段区域来源，不能据其重复次数分清幻觉与合法重复。任务C明确允许写保留理由，本轮采用此分支；B只对实际检测签署区域的五字段给独立计数证明，不能推为全部正文守恒。原始探针evidence/W9/W10_C_targeted_20261103/D02_decision_probe.json，未隐藏未修项。
- D04已修：实际_pipeline与executor.pipelines逐个验证，按对象身份去除别名；wrapper写入仅兼容、不计作实际目标成功。失败目标、异常类型与原有OCR是否已具备均留stage审计；部分实际目标缺失时表格预热失败，不挂入半可用流水线。既有非空设备OCR不覆盖；缺parent保持旧Fake兼容并记录不可验证，不宣称设备匹配或多GPU已验证。worker透传组件审计。
- 新增tests/test_w10_ocr_targets.py六例覆盖两设备部分失败、全部可写、getter异常、已有设备OCR保留、设备别名、部分注入预热失败。相关回归原始尾行：37 passed in 14.88s；日志evidence/W9/W10_C_targeted_20261103/pytest.txt。没有修改原有测试迁就实现。

## 5. D：工具链与现代扫描语料

### D1 唯一依赖例外与干净环境

requirements.txt只新增PyMuPDF==1.27.2.2（既有主环境版本），选择主清单而非OCR可选清单，因为F造件和语料逐页检查不启用OCR也会导入fitz。其余钉法不改；未安装/升级项目.venv、全局环境或其他项目。

在系统TEMP/contract-w10-20261103/clean-env新建不含system-site-packages的独立venv，从公共PyPI完整安装主requirements，175.474秒、exit0；pip check原始结果“No broken requirements found.”；fitz实际导入位置属于该新环境；同一清洁环境运行真实w9_make_imaged_pdf.py成功，产出1页1图、两种解析器文字数均0。只证明造件与基本依赖复现，不冒称在该环境已安装可选Paddle模型或完成原生识别。原始输出evidence/W9/W10_D1_clean_20261103/；产物W10_D1_clean_generator_20261103/imaged/。

### D2 现代样本缺口与历史台账修正

本轮现代已签合同新增0、现有仍0，明确只做历史格式书版式参考。五份历史原PDF共1324页，本轮逐份重算SHA与原manifest一致。W9_真扫描语料报告.md改为最终接受的五份表，每份有完整SHA、许可声明、material_kind；银行书的初次429单列历史，最终219页已接受，不再把429与“实收5份”放在同一最终状态表。

公开检索与候选许可/类型/拒收记录在evidence/W9/W10_D2_corpus_20261103/及ignored data/scanned/W10_modern_search_20261103/；AOSSig需申请且为测试模板签署、HanSig为裁切签名、SCID为发票，均不是可直接充数的真实交易合同；政府公开扫描附件没有在所查页面建立逐文件再利用授权，未下载或计数。未代发申请，没有新合同的虚构SHA/页数。

### D3 最终HEAD原生复跑的安全工具链

当前工具不再调用prepare_index冷建。scripts/w10_validation.py只读既有W9专用验证快照，将其复制到新.runtime/tests/w10-validation-*，核对原源SHA/配置/当前合格记录hash集合一致，重定位仅副本manifest，再对副本作真实Chroma查询。原快照7文件409526302字节，前后树哈希相同；当前2026-11-03仍23160条，与2026-11-01的合格集合完全一致。禁止构建函数实测拒绝，原始快照没有交给Chroma打开；本轮未全量重建，副本已清理。

w9_common.rules_for_text使用prepared_snapshot上下文进入真实规则图，防止隐式构建；bench记录git HEAD、源码/测试/requirements的逐文件SHA、原快照前后摘要和复用模式。相关定向原始尾行：25 passed, 18 subtests passed in 1.99s；真实查询探针rule_status=success、有1条测试句结论，见W10_D_validation_20261103/validation_probe.json。测试句不是扫描质量证据。

完整14项原生bench仍严格留到最终E提交之后，在新label W10_final_bench_20261103归档；尚未有CER数值时不先填成功。

## 6. E：文档、行号与口径

三份指定文档共检查117处本地file:line引用，按f46a348的原符号映射至当前定义，修正6处漂移；另逐条读取10条实际定义行核对，其中优先包含改变的引用。原始检查及10条实际行见evidence/W9/W10_E_refs_20261103/reference_check.json与semantic_review.json，不把纯行数边界检查当语义核对。

手册改为与速查同源：2026-11-03合格集合/验证副本23160，本轮没有生产索引读验或全量重建；426.276秒是2026-11-01历史隔离冷建，删除固定9~10分钟和“每天都秒级”的承诺。OCR历史33.828/47.813秒仍明确日期；产品默认180/120，基准显式300/120。PyMuPDF主依赖说明同步，现代已签0与历史5份1324页分开。

E提交完成后，源码/测试/requirements冻结，在E的HEAD依次执行全量pytest和14变体原生bench；原始输出写新label W10_final_pytest_20261103与W10_final_bench_20261103。按主人确认，随后只追加证据与文档引用的归档提交，不回写源码。新数字未出前，W9表明确为历史，不写本轮已通过。

## 7. 当前未达标与待验项

- 现代已签扫描合同仍0；仅历史格式书版式参考，缺口未弥补。
- D02按允许分支保留理由，通用正文重复次数守恒未实现；B独立证明范围仅为五签署字段。
- 多GPU设备匹配未验证；既有设备OCR不覆盖，不声称跨设备对象兼容已确认。
- 本轮最终HEAD全量与原生14变体尚待E提交后执行。干净环境D1与定向验证已完成，不能混写成最终原生识别已通过。

## 8. 证据与复现

所有新增证据在docs/reports/evidence/W9/新label，原始输出按字节保留。旧W7/W8/W9证据不改；归档时列全量尾行、14项CER/SHA前12位/秒、新文件行数和逐项验收。
