"""Assemble the eight-section W2 report from successful, retained real runs."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "docs/reports/evidence/W2"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def output(path):
    return Path(path).read_text(encoding="utf-8").replace("\r", "").rstrip()


def fence(value, language="text"):
    return "\n~~~~" + language + "\n" + value + "\n~~~~\n"


def link(path):
    return f"[{Path(path).name}]({Path(path).relative_to(ROOT / 'docs/reports').as_posix()})"


def main():
    manifest = read(ROOT / "data/processed/manifest.json")
    tests = read(E / "tests_final.run.json")
    runs = read(E / "e2e_runs.json")
    rag_run = read(E / "rag_build_recovered.run.json")
    rag = json.loads(output(E / "rag_build_recovered.stdout.txt"))
    raw_audit = read(E / "source_verification.json")
    extraction = read(E / "extraction_final_audit.json")
    graph_tests = read(E / "review_graph_final.run.json")
    assert tests["returncode"] == 0 and len(tests["tests"]) >= 20
    assert graph_tests["returncode"] == 0
    assert all(t["result"] == "ok" for t in tests["tests"])
    assert len(runs) == 3 and all(r["returncode"] == 0 and not r["errors"] for r in runs)
    assert rag_run["returncode"] == 0 and rag["indexed_count"] > 0
    assert raw_audit["baseline_raw_files_unchanged"] == 729
    with (ROOT / "data/processed/contracts.jsonl").open(encoding="utf-8") as stream:
        contracts = [json.loads(line) for line in stream if line.strip()]
    chinese = [r for r in contracts if r.get("language") == "zh"]
    assert len(chinese) >= 50 and set(r["type"] for r in chinese) == {"采购", "销售", "劳务", "租赁", "其他"}
    counts = Counter(r["type"] for r in chinese)
    all_counts = Counter(r["type"] for r in contracts)
    before = read(E / "classification_before.json")
    before_counts = before.get("types", before.get("type_counts", before.get("counts", before)))
    views = manifest["derived_outputs"]["ccl_split_views"]
    source = manifest["diagnostics"]["approved-chinese-contracts"]
    p = ["# W2 真实 Agent 实现报告", "", "日期：2026-10-21（Asia/Shanghai）。当前为规则实现，未接 LLM。",
         "", f"验收数据：中文完整公开商务模板{len(chinese)}份，英文补充510份；实际法规索引{rag['indexed_count']:,}条；"
         f"{len(tests['tests'])}项测试全部通过；采购、劳务服务、商业办公租赁三份完整模板均真实CLI退出0并生成报告。",
         "界面重制已停止；未修改src/ui，未提前实现W3–W5业务接口、OCR、认证、版本或提醒。", "",
         "## 1. 三个 Agent 的实现方案", "",
         "ClauseExtractor采用原文结构规则：优先第X条（含真实断行条号），其次中文/阿拉伯编号，最后段落或句子。"
         "条款保留类型、完整原文、Unicode左闭右开偏移和结构confidence；不复制CUAD已有标注。"
         "分类采用9种中文关键词标签，未训练模型，也不宣称覆盖CUAD全部41类。confidence只是固定结构启发值，不是经评估概率。",
         f"对全部{len(chinese)}份中文来源的独立覆盖核验见{link(E / 'extraction_final_audit.json')}，实际{extraction['actual_clauses']}段，每个span精确切回全文、无重叠、覆盖全部非空白字符；没有补写条款。",
         "ComplianceChecker对每条本次抽取条款执行真实ChromaDB检索，再按公开规则给人工复核优先级；"
         "ReportGenerator只在校验和汇聚之后生成Markdown，逐条给出类型、片段、偏移、风险信号、候选法条及意见。",
         "", "|规则|权重/级别|含义与限制|", "|---|---|---|",
         "|R-OLD-CONTRACT-LAW|50/中|出现旧《合同法》名称，需结合签订/履行年代核对，不自动宣布合同无效|",
         "|R-ABSOLUTE-EXEMPTION|80/高|绝对免责措辞，需核对责任范围和格式条款性质；局部否定保护不等于完整语义理解|",
         "|R-UNILATERAL-DISCRETION|50/中|单方最终解释或随时任意解除/变更，需人工审查条件与救济|",
         "|R-DAILY-PENALTY|50/中|明示每日违约金比例>0.1%触发工程关注；该阈值不是法定上限，保存原数值与单位换算|",
         "|R-TEMPLATE-BLANK|20/低|明确字段后仍有横线/方框，提醒填写真实信息；模板空白本身不是已发生交易风险|",
         "", "风险指数=max(命中规则权重)，无命中null；范围量尺和公式写入risk_score_scale，不读取或混用CCL上游0–4评分。"
         "未命中标未判定，不人为给低风险；无匹配法条保持空候选。",
         "", "真实图：Supervisor → ClauseExtractor → ComplianceChecker → aggregate → ReportGenerator → finalize。"
         "依赖阶段顺序执行；节点各写独立结果，events/errors/timings使用列表追加reducer。抽取失败跳过合规，"
         "节点异常进入故障报告，报告节点自身失败由独立finalize兜底；CLI非零退出。W1三节点并行offline_stub仍通过兼容测试。",
         "TXT保留原始Unicode换行，DOCX按正文段落/表格顺序读取，PDF仅读文字层；空/扫描PDF明确失败。"
         "页眉页脚、文本框、嵌套表格和PDF阅读顺序限制在input_warnings中说明，不提前做OCR。",
         "", "## 2. RAG 索引详情", "",
         f"输入{rag['input_count']:,}条；实际入库{rag['indexed_count']:,}条，排除{rag['excluded_count']:,}条。"
         "门禁只接受china-law-mcp来源，要求raw_fields.status与law_metadata.status都为现行有效且一致，"
         "publish_date/effective_date/version_date均可解析且不晚于2026-10-21。", "",
         "|排除原因|条数|", "|---|---:|"]
    p.extend(f"|{reason}|{count:,}|" for reason, count in rag["exclusion_counts"].items())
    p.extend(["", "原23,490条现行有效记录中，451条所属法规尚未生效，因此只按状态过滤会出错；"
              "CCL 4,327条缺时效信息，未自动继承同文来源状态。所有原状态、日期与排除ID保留。"
              "110部法律的首次生效日期早于版本日期，不能把首次生效日期当作修订生效证明。"
              "该筛选是上游快照门禁，未联网认证审查日法律时效。",
              "2048维HashingVectorizer字符2–4gram、L2归一化、cosine距离，显式传embeddings且embedding_function=None，"
              "不下载默认模型、不调用API。默认top-k=3，先取最多12条近邻，再要求相似度≥0.12且真实2gram交集≥3；不足不回填。"
              "候选均candidate_only，完整保存实际原文、来源、嵌套状态/日期、条号、相似度和索引指纹；不代表已确认适用。",
              "source SHA256：`" + rag["source_sha256"] + "`；指纹：`" + rag["fingerprint"] + "`。",
              "索引目录：`" + str(Path(rag["index_directory"]).relative_to(ROOT)) + "`。完整排除明细在该目录manifest.json。",
              "CLI原始构建输出：" + link(E / "rag_build_recovered.stdout.txt") + "；计时：" + link(E / "rag_build_recovered.run.json") + "。",
              "[Chroma官方持久化客户端文档](https://docs.trychroma.com/reference/python/client)、"
              "[显式向量文档](https://docs.trychroma.com/docs/embeddings/embedding-functions)和"
              "[LangGraph状态/依赖文档](https://docs.langchain.com/oss/python/langgraph/graph-api)用于接口复核；实际安装版本固定在requirements.txt。",
              "", "本机修复记录：首次全量构建返回正常count，但独立CLI重开失败：", fence(
                  "InternalError: Error executing plan: Error sending backfill request to compactor: "
                  "Error constructing hnsw segment reader: Error creating hnsw segment reader: Error loading hnsw index"),
              "旧目录仅SQLite与index_metadata.pickle，未生成完整HNSW bin；8.3短路径不可用。"
              "在本机，项目cwd下ASCII相对native路径使1,205条2048维记录成功跨独立进程落盘/重开/query。"
              "据此修复storage_policy并隔离旧指纹；不改系统设置、不建项目外映射、不删除旧证据。"
              "现在构建后核验真实query与HNSW文件，回归包含超过1000同步阈值的跨进程测试。"
              "这项结论来自本机复现，不推断所有平台或Chroma版本都会出现相同故障。",
              "旧构建和首次端到端失败见" + link(E / "rag_build.run.json") + "、"
              + link(E / "e2e_runs_initial_failure.json") + "，不能把这次失败算作成功实跑。",
              "", "## 3. 三份真实合同端到端实跑", "",
              "输入均是官方完整公开商务模板，不填当事人/金额/日期，不添加预设风险，不用mock。"
              "输入全文及来源哈希清单：" + link(E / "e2e_inputs.json") + "；每份输出JSON含完整候选法条与诊断。", "",
              "|合同|字数|抽取/校验条款|规则指数|候选条次|进程/链路秒|", "|---|---:|---:|---:|---:|---:|"])
    for run in runs:
        p.append(f"|{run['input']['title']}|{run['input']['text_characters']}|{run['extracted_clauses']}|"
                 f"{run['risk_score'] if run['risk_score'] is not None else 'null'}|{run['candidate_count']}|"
                 f"{run['process_elapsed_seconds']:.6f} / {run['output']['elapsed_seconds']:.6f}|")
    for ordinal, run in enumerate(runs, 1):
        artifact = read(run["output"]["json_path"])
        assert len(artifact["clauses"]) == len(artifact["compliance_result"]["findings"])
        p.extend(["", f"### 3.{ordinal} {run['input']['title']}", "",
                  "命令：", fence(" ".join(run["command"]), "powershell"),
                  f"exit={run['returncode']}；完整stdout如下（未删减条款结果）：",
                  fence(output(E / f"e2e/{ordinal:02d}.stdout.txt")),
                  "stderr：" + ("空。" if not output(E / f"e2e/{ordinal:02d}.stderr.txt") else fence(output(E / f"e2e/{ordinal:02d}.stderr.txt"))),
                  "完整结构化结果：" + link(Path(run["output"]["json_path"])) + "。"])
    p.extend(["", "## 4. 测试结果", "",
              fence(" ".join(tests["command"]), "powershell"),
              f"退出码{tests['returncode']}；{len(tests['tests'])}项全部ok，无失败、无跳过。"
              "测试包括原CUAD510份全文/全部span、CCL标签和split保留、中文P0门禁/来源防篡改/去重、"
              "真实DOCX/PDF读取、精确偏移、真实Chroma持久化与跨进程、时效门禁、无匹配、规则否定与量尺、"
              "依赖顺序、状态合并和三节点故障注入。故障注入夹具仅用于单元测试，不充当业务结果。",
              "完整逐项原输出：", fence(output(E / "tests_final.stderr.txt")),
              "命令、每项状态和进程计时：" + link(E / "tests_final.run.json") + "。"
              "最终复核还修正了覆盖失败时摘要状态未同步的问题；对受影响图/报告另补跑12项全通过，原输出："
              + link(E / "review_graph_final.stderr.txt") + "，进程计时" + str(graph_tests["elapsed_seconds"]) + "秒。",
              "", "## 5. W2 真实用时", ""])
    start = datetime.fromisoformat(read(E / "execution_start.json")["first_reliable_clock_sample_utc"].replace("Z", "+00:00"))
    finished = datetime.now(timezone.utc)
    timing = {"first_reliable_sample_utc": start.isoformat(), "report_sample_utc": finished.isoformat(),
              "wall_interval_seconds": (finished - start).total_seconds(),
              "scope": "墙钟含额度中断、用户续作等待及工具等待；不估算持续编码工时，也不覆盖首次采样前阅读。"}
    (E / "execution_finish.json").write_text(json.dumps(timing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    p.extend([f"首次可靠时钟{start.isoformat()}至报告采样{finished.isoformat()}，墙钟间隔{timing['wall_interval_seconds']:.3f}秒。"
              "包含额度中断、续作等待和工具等待，不能当成持续编码工时；有效编码工时无法可靠分离，不编估计。", "",
              "|实际命令/阶段|perf_counter实测秒|", "|---|---:|",
              f"|首次预处理|{read(E / 'preprocess.run.json')['elapsed_seconds']:.6f}|",
              f"|分类修正后必要重建预处理|{read(E / 'preprocess_final.run.json')['elapsed_seconds']:.6f}|",
              f"|首次索引构建（后续重开失败，保留）|{read(E / 'rag_build.run.json')['elapsed_seconds']:.6f}|",
              f"|路径修复后正式索引重建|{rag_run['elapsed_seconds']:.6f}|",
              f"|最终全套测试（进程含导入）|{tests['elapsed_seconds']:.6f}|"])
    p.extend(f"|端到端{index}（进程含导入）|{run['process_elapsed_seconds']:.6f}|" for index, run in enumerate(runs, 1))
    p.extend(["", "分节点耗时和完整开始时刻在e2e_runs.json/timings中，CLI摘要elapsed不含Python启动导入，进程计时包含；"
              "二者口径分开，未宣称生产性能。官方请求日志保留真实下载时刻，但不从请求跨度臆算持续人工工时。",
              "", "## 6. 对 Yuki 六个问题的回答", "",
              "1. **先确定状态与汇聚依赖，再填节点。** W1三个独立stub能并行，但真实校验依赖条款、报告依赖校验；"
              "因此真实图顺序抽取→校验→汇聚→报告，用列表reducer保留事件、错误、计时，避免报告抢跑。",
              f"2. **先做中文合同P0。** 已先下载、逐字核验、去重入库{len(chinese)}份中文完整商务模板并放在前面，"
              "保留英文510份作补充，不把上游合成条款拼装充数。公开模板可支撑中文文本链路验证，但不是实际签署交易样本。",
              "3. **当前为规则实现，未接LLM。** 没有请求key或使用环境旧key。真实LangGraph节点、状态依赖、检索和报告可以验证架构，"
              "论文不能把它描述成已完成多LLM语义协商/推理实验或模型效果评估。任务书明确允许规则版完成W2。",
              f"4. **现在处理精确泄漏，评估留W5。** 原条款、split和标签保持不变；发现18组跨split精确同文，"
              f"派生视图按test>dev>train优先，排除{views['excluded_records']}条训练记录；train/dev/test为"
              f"{views['views']['train']['records']}/{views['views']['dev']['records']}/{views['views']['test']['records']}行。"
              "分组依据是原文SHA256，近似模板家族仍待评估；没有在W2编造准确率。",
              "5. **status没丢，是检查层级不对。** SQLite来源26,196条保留raw_fields.status、law_metadata.status、law_ref[0].status，"
              "顶层无status。原23,490/505/1,198/1,003分别为现行有效/已修改/历史/废止；CCL4,327条确实未知。"
              "不重标未知为现行；再过滤451未来生效条目，实际活动索引23,039条，仍明确快照时效局限。",
              "6. **关键前置还包括输入证据、离线嵌入、持久化和失败语义。** TXT/DOCX/文字PDF边界明确，精确偏移，"
              "候选不等于适用依据，旧标注清空，坏索引不能只验count，需跨独立进程重开/query；"
              "本次正是此项验收发现并修复Windows路径问题。来源SHA、日期、向量及storage policy绑定指纹；失败可读且非零退出。",
              "", "## 7. 中文合同数据扩充结果", "",
              f"两源60条规范化记录，跨源同版alias排除2份，最终{len(chinese)}份，完整中文优先，英文510份补充；"
              "主源原59条record另排除同BF别名1、明确生活消费维修1，原文件均保留。"
              "机器长度/条款/签章门禁之外，五类各做全文阅读，食品批发、农产品收购、企业服务、经营设备/场地租赁均有来源。",
              "", "|类型|扩充前全部510份|扩充后中文主集|扩充后含英文总集|", "|---|---:|---:|---:|"])
    for kind in ("采购", "销售", "劳务", "租赁", "其他"):
        p.append(f"|{kind}|{before_counts.get(kind, 0)}|{counts[kind]}|{all_counts[kind]}|")
    p.extend(["", "大桃购销按正文收购方/供货方/收购款证据派生纠正为采购，raw不改；原中文类型计数与修正清单分别保留。"
              "其他含1份完整15条租赁保证金附属协议，不冒称租赁主合同；若后续论文严格限定主合同，可另设派生视图。",
              "", "主源：[北京市市场监管局目录](https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/)，"
              "[该局法律声明二（三）](https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html)允许局原创内容"
              "按资料性公共免费目的善意合理署名转载；补充源[首都之窗](https://www.beijing.gov.cn/fwcj/htsfwb/index.html)依其"
              "[声明](https://www.beijing.gov.cn/shouye/zdxx/202512/t20251226_4365275.html)附条件非商业署名使用。"
              "不是MIT/CC0或一般商业再分发授权，不搭建政府站点镜像，保持原制定机关、来源、原意和权利信息。",
              "[原始来源台账](../../data/raw/_sources.md)；逐份URL/许可/下载日期/SHA在各源manifest和normalized_contracts.jsonl。"
              "真实下载请求与原件均位于规定`data/raw/chinese_contracts/<英文小写连字符名>/`内；旧raw729文件哈希全部未变。",
              "主源请求171次，168个200、robots404一次（记录为无规则文件，不冒称规则存在）、连接重置2次各重试一次成功；"
              "最短记录间隔2.085162秒。补充源探目录POST403后停用，没有绕过；独立审计发现早期探目录一次间隔1.587534秒，"
              "如实记录为建议2秒的例外，没有篡改日志或声称所有请求都满足2秒。",
              "完整目录命令与真实输出见" + link(E / "chinese_download_dir.txt") + "；以下为实际浅层dir：",
              fence(output(E / "chinese_download_dir_top.txt")),
              "未采纳：明确LLM生成的ZhiFa-Bench、生成问答、拼装条款/裁判数据；版权不清的第三方目录不入库；"
              "台湾法域资料不补大陆主集。少量MIT静态模板虽可候选，本轮官方来源已足量，未继续下载。"
              "正文仅附件、含未转文字图片、消费用途或重复格式均未计入。详见" + link(E / "dataset_candidates.md")
              + "、各新源_missing.md和" + link(E / "chinese_acquisition_review.md") + "。",
              "", "## 8. 已知问题", "", "### 待 W3 及后续阶段", "",
              "- W3再实现业务API、Gradio实际交互和OCR；本次页面不改。扫描件、PDF表格顺序、DOCX文本框/修订/嵌套内容仍需相应输入能力。",
              "- 词法向量和五项规则覆盖有限，不能替代法律适用判断；可能误报/漏报。原模板含旧引用、空白填写项和个别网页重复表单，"
              "保持原貌并人工复核，不宣称有已验证准确率。",
              "- 法规来源是快照，修订生效日期及后续法律变更需官方核验；旧版本、未知时效与未来生效条目已保守排除。",
              "- W5需按近似模板家族划分、制定真实标注与评价；当前只解决精确同文跨split泄漏，不报告模型指标。",
              "- 本机Windows持久化需从项目根运行，native索引路径必须项目内ASCII相对路径；旧失败索引仅留作诊断，不被新指纹使用。",
              "", "### 后续需主人决策", "",
              "- 若论文要验证多LLM协商，需要另定模型/供应商/预算和新key授权；规则版不能代称该实验。本次不需要key。",
              "- 若转商业用途或对外再分发材料，需要按来源实际许可另行处理；本次仅非商业学术资料性使用。",
              "- 当前.venv沿用既有共享依赖环境，本次未安装全局包或修复系统依赖；直接依赖固定实际测试版本，"
              "不宣称已验证全新干净环境的安装可复现。", ""])
    report = ROOT / "docs/reports/W2_report.md"
    report.write_text("\n".join(p), encoding="utf-8")
    print(json.dumps({"report": str(report), "bytes": report.stat().st_size,
                      "tests": len(tests["tests"]), "chinese_contracts": len(chinese),
                      "indexed_laws": rag["indexed_count"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
