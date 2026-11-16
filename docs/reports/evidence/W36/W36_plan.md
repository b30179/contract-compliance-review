# W36 实施口径

开工从实际HEAD开始，以W34c boundaries.json::protected_after的240个路径及哈希为保护基线，另锁定domain_tier.py。只增rule_statute_basis.py、review.py挂载、report_generator.py新增一节，既有正则、权重、风险刻度、检索和候选过滤不变。

先从任务§2.2列出的公开法条读取窄库正文。collect_statutes.py与build_map.py均阻断对W12、gold、independent、CCL评测输入的读取。13个起始法条已实读，映射为5条规则、16条依据记录；生成后先冻结SHA，再开始W12评测诊断，不根据期望补法条或改映射。

原文与新增说明分区：任务要求固定标题含“非违法认定”，并要求真实原文首句；真实第五百零六条、保险法解释第十条、处罚办法第十五条等摘录本身含判定用语。固定标题按任务保留，法条摘录原样放在引用区，系统新增note与说明不输出针对输入合同的判定结论；既有报告文案保持原字节。

statute_basis_for_rules返回按请求规则ID筛选的规则条目列表（每条保留rule_id与statutes）；attach_statute_basis返回可直接赋给finding.statute_basis的version/as_of/entries字典，不返回finding自身，避免循环引用。已有该字段时直接返回原值且不读取映射；无映射、坏文件、未知规则均降级为空，不阻断审查。

报告在原有内容后追加独立规则依据节，按finding和实际命中rule_id列出条文；不写入candidates/law_ref，不改变_display_result。报告节点可只读派生依据，不修改输入state；服务层在既有basis赋值旁挂载并随现有JSON持久化。

W31 CLI把输出硬限制到W31，而本任务禁止修改W31证据。因此仅用W36 wrapper调用原脚本的evaluate_gold/evaluate_independent函数，参数、数据、别名、排序入口保持原样；全部新收据落W36。before/after逐项比较coverage、recall、候选顺序、冻结输入哈希与src/rag逐字节。

新测试只新建tests/test_w36_*.py；所有验证辅助脚本和新日志只放W36。按映射、挂载、渲染三次提交；最后一次带本轮报告与完整收据，不amend、不push、不进入下一轮。

改动前第一次全量pytest出现W17既有并发锁初始化PermissionError，完整失败收据保留。先原样单独复跑定位，不改该保护模块或既有断言；最终报告分开披露首次失败与后续实测。

实读发现任务书将A_SAMPLES写成14条，但实际A为9条、B为5条。首次A-only诊断的9条输出与脚本原样保留；为满足W12全组14条和原25条期望口径，正式表使用现有A+B共14条，未改样本、标注或解析器。该差异写入D3；两套诊断均不参与已冻结映射的选择。
