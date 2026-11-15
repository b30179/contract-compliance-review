# W35 执行边界

执行日2026-11-15。仅新增公开检索基准及其无本机数据依赖的测试，补data/README.md的溯源入口；不修改产品实现、排序、既有别名、语料或标注。

W34已执行并提交，但not_admitted。CCL-DRR按本轮指令默认使用W34隔离候选，仍不激活。r5现状回归和W34候选回归分别重新运行，两个结果不混为一项通过，不掩盖W34已存在的失败。

1. 以W33 protected_after核验240份文件，另冻结所有既有src/tests/相关脚本、W28—W34证据、r5与整个.runtime/w34、本地CCL原始及派生文件。旧文件只读。
2. before pytest包含原tests与W34专项；数字守门、r5与W34的gold/独立集均实跑并落新收据。所有长任务通过本机nohup后台运行，禁外网并监测逐进程工作集。
3. CCL直接读取本地原始test/dev.json；query只取contract_clause，不拼law_reference或标注；不重新预处理或去重/裁剪原split。审计原文中的引文，避免把“未注入引文”误称为“原文绝无引文”。
4. 只机械解析law_reference的首个书名号标题及相邻条号token；失败单列unparsed，排除judged，完全不可解析不得写成0命中。
5. 使用原ranking_policy、block_network、legal_key、load_corpus、summarize；别名固定W28表叠加W29 citation_map，不沿用W34新增别名来改变本轮规定口径。
6. 六项完整CCL评测为test/dev×lexical/prior/prior_law。先limit小样本检查接线，再按原行序全量。缺失期望保留，不入库，不修改任何阈值或mode以追分。
7. 不联网、不下载、不安装、不重建索引、不写真实数据库、不启动产品服务；raw及processed数据不进Git。CLI只写W35新标签。
8. 报告按14项交付，D1—D10实填。原样保留任务书§2.3四条口径限制，并标明本轮离线不核验外部论文可获取性。结果若不同于参考表，逐项披露，不调整规则掩盖。
9. 所有文件清单与SHA、原始日志、固定源码、哈希保护核验随W35归档。仅提交本轮授权路径，不amend、不push、不执行W36；下一轮建议只写不做。
