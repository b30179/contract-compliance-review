# 候选条文方向标注与离线复核（W32）

报告页新增“方向标注”页签：点击“读取本次方向标注”，逐个展示当前保存结果中已有的(条款,候选条文)对，再下载独立方向HTML。没有录制响应时三个字段均为“不确定”；没有候选的条款单列未覆盖。旧报告正文、规则字段、评分和llm_result不变。接口不会重新检索、不会自动生成方向，也不读取API key。

- `GET /api/review/{review_id}/direction`：沿用已保存审查的所有权检查，返回方向标注和来源元数据。
- `GET /api/review/{review_id}/direction.html`：同一身份检查，attachment/no-store/nosniff与默认拒绝资源的CSP，独立断网页面。

## 字段、提示模板和缓存

完整schema见`evidence/W32/cache_replay/direction_item.schema.json`；模板见同目录`system_prompt.txt`，代码常量位于`src/services/direction.py`。版本W32-direction-1。固定system模板不拼接指令，只有不可信JSON资料随(条款,候选)变化。模型只返回record_id、obligor、direction、condition、evidence；其余版本、摘要、定位和basis由服务器重建。完整三字段枚举见schema。

direction严格相对obligor；无法确定主体或前提时用“不确定”，不能从合同类别猜代词指代。证据须是本条精确连续子串；无依据时只能三个字段全不确定并留空evidence。枚举越界、额外键、定性输出、非原文证据、候选ID不符、非JSON、超时和拒答均整条回退；原文引证和故障输入按主人确认的范围单列，不当成新方向结论。

生产默认仅**读取**`.runtime/direction-cache`已有文件，不创建provider客户端、请求、预算账本或缓存文件。只有显式的本机录制文件导入命令可以新增缓存；不覆盖同键的不同内容。旧`.runtime/llm`和`.runtime/llm-w3.1-deepseek`禁止用作方向缓存。

缓存键是固定system摘要、条款UTF8摘要、候选record_id、供应商返回的实际model、temperature五元组的规范JSON SHA256。缓存还须匹配完整规范request_body摘要，防止候选正文/日期/快照已变化但ID相同。缓存只保存与请求绑定的原始方向响应；当前条款编号和偏移在每次读取时重建，不能把旧basis串到另一记录。

实际model只从录制响应的model字段读，不把别名猜成实际版本；`model_alias_is_mutable=true`。使用已录制缓存时在本机配置非密钥变量`CONTRACT_REVIEW_DIRECTION_MODEL`为该响应返回的model，别名变量`CONTRACT_REVIEW_DIRECTION_MODEL_ALIAS`为原请求别名。未配置实际model时保持pending。两者均不能授予实时调用权限。

本轮**没有真实方向响应或人工标签**，主人已明确按pending继续；不能据此宣称任何方向准确率。评测真实缓存数0，实际model=null，语义混淆矩阵/准确率=null，人工基准全部待填。561个候选对均是不确定回退；failed_calls在该回放中表示未得到可用方向的对数，不是HTTP请求次数。provider_response_calls始终单列为0。

## 复跑命令（必须用新输出目录）

```powershell
.venv/Scripts/python.exe -B scripts/w32_prepare_direction.py --out docs/reports/evidence/W32/<新素材标签>
.venv/Scripts/python.exe -B scripts/w32_direction_bench.py --phase retrieve --samples <素材目录>/samples.json --limit 48 --out docs/reports/evidence/W32/<新pilot标签>
.venv/Scripts/python.exe -B scripts/w32_direction_bench.py --phase retrieve --samples <素材目录>/samples.json --out docs/reports/evidence/W32/<新候选标签>
.venv/Scripts/python.exe -B scripts/w32_direction_bench.py --phase replay --inputs <候选目录>/paired_inputs.json --out docs/reports/evidence/W32/<新回放标签>
.venv/Scripts/python.exe -B scripts/w32_direction_bench.py --phase faults --inputs <候选目录>/paired_inputs.json --out docs/reports/evidence/W32/<新故障标签>
.venv/Scripts/python.exe -B scripts/w32_retrieval_gate.py --out docs/reports/evidence/W32/<新检索门禁标签>
.venv/Scripts/python.exe -B scripts/w32_product_probe.py
```

素材命令只导入本机既有v5脚本函数，并将其OUT指向新W32目录；v2.main的REPO也只在该评测进程改到新.runtime/w32临时根，防止覆盖W12旧输出。复跑不改脚本原件。PDF仅复用已有pypdfium2，未安装新依赖。JSON schema用本机既有jsonschema4.26.0验证，不增加产品依赖。

候选命令走已有LawRetriever.search、prior_law、top3和快照副本，不重建原生索引、不开新检索算法。先48/192单元试跑，再192全量；逐片回放使用`--phase slice --offset 0 --limit 64`等独立进程，每次判断只处理1个候选对。批量评测阻断所有socket连接与DNS；产品探针只放行loopback，浏览器另外阻断外部资源。模型、OCR、SMTP与既有LLM开关均关闭；不读旧key、不使用或清空旧预算。

产品探针使用真实uvicorn/Chrome和**新显式SQLite夹具**，测试真实上传、方向页签、独立HTML下载、跨身份404和断网页面，不能冒称本轮又验收了MySQL。新目录和所有失败输出均保留，服务退出后收集OS生命周期峰值。W31真MySQL验收原件不变。

## 素材与人工工作

A严格保留34个免责块和112个对照章节，两套单位分别统计；本机5份PDF54页，实际计入4份39页。原PDF不入Git。B保留13条既有clause_quote/risk_types/verdict/basis，不把上游标签提供给方向接口。C包含两句原PDF钉子和第三句W12报告引文，第三句的原扫描坐标仍待核。D为30个既有公开来源文本（v2、v3块、v3对照各10），与A/B有来源重合，不冒称独立集，不把它们新标成已认定的问题条款。

素材来源的偏移坐标系在每条source.text_frame中说明：v5块沿用既有连行形式，章节保留LF；PDF/frame摘要和精确substring一起核验。该坐标不是PDF文件字节偏移或OCR人工金标准。

`direction_spotcheck.csv`有20行且严格使用任务书22列；`direction_rater1.csv`、`direction_rater2.csv`是两名独立标注人的空白工作副本。human_*、agree_*、adjudicated_*必须由人填，机器不预填。两人先独立按原文和候选填三字段及原文依据，记录身份/角色；锁定后比对，有冲突由第三方或指定仲裁者记理由、证据和最终值。未经这一步不计算准确率。human_baseline中的原始人工基准也均为null。

记录origin=synthetic_test_fixture的非空缓存只用于协议测试；普通产品接口拒绝它。四种MockTransport故障与两次合成缓存重放不能当成真实模型响应、语义效果或人工标签。

若将来已有真实录制包，可用`w32_direction_cache.py`导入；录制包需含origin=recorded_provider_response、原request_body及其规范SHA和response。导入命令不发请求，必须绑定本轮固定模板与已有候选。SHA证明内容一致性，不独立认证供应商来源；来源由操作者提供记录，不能把测试fixture改标签冒充录制。

## 本轮发现的旧基线差异

W12的零命中是历史原件，不等于W21/W24之后的当前规则。开工前复跑：v2 A4/8、B1/5，合计5/13；v5章节2/5、对照2/112，草案v4仍3/5和12/112。三句钉子当前均0命中。W32不改规则；源摘要、逐字段前后相等与历史零线是否满足分开出具。历史精确零线不能宣称通过，不能改输入/分母或规则凑回零。
