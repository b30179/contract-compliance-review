"""Write the fourteen requested W36 answers from measured receipts."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent


def read(name):
    return gate.json_file(BASE/name)


def write_report(checks,bounds,memory):
    start,map_data,freeze = read('start.json'),read('rule_basis_map.json'),read('map_freeze.json')
    probe,map_checks,rank = read('rule_basis_attach.json'),read('map_checks.json'),read('ranking_equality.json')
    sources,example = read('rule_basis_sources.json'),read('example_checks.json')
    text_rows = read('statute_texts.json')['records']
    unique = {(r['law_title'],r['article_number']):r for r in text_rows}
    group_sizes = {r['rule_id']:len(r['statutes']) for r in map_data['entries']}
    metadata = {r['rule_id']:r for r in start['rules']}
    lines = ['# W36 报告：规则对应依据法条','',
             '## 0.3 差异表 D1—D10','',
             '| 编号 | 指令参考 | 本轮实测 | 是否一致及说明 |','|---|---|---|---|',
             f"| D1 | 5条规则及既有ID | {len(start['rules'])}条，ID及顺序、pattern/weight/risk_level原值不变 | 一致；语义收据见rules_semantics.json。 |",
             f"| D2 | 窄库23784条/436标题 | {freeze['corpus']['article_entries']}条/{freeze['corpus']['law_titles']}标题 | 一致；按gate.load_corpus实算。 |",
             f"| D3 | A_SAMPLES共14条 | A={probe['sample_group_counts']['A']}、B={probe['sample_group_counts']['B']}，合计{probe['sample_count']} | 不一致；正式14条表使用现有A+B，不改样本。初次A-only的9条诊断与旧脚本另存保留。 |",
             f"| D4 | W12全组25条期望对 | {probe['expected_pairs']} | 一致；沿用冻结gold中对应原始sample id。 |",
             f"| D5 | W12全组在库21 | {probe['expected_in_corpus']}在库、{probe['expected_missing']}不在库 | 一致；缺失仍保留，未补写入语料。 |",
             f"| D6 | 各规则命中条数自取 | {json.dumps(probe['rule_sample_hit_counts'],ensure_ascii=False)} | 一致（按要求实测）；统计样本条数，另存原始命中次数。 |",
             f"| D7 | W12公开依据去重13组法名+条号 | {probe['w12_public_basis_unique_keys']}个legal_key；独立冻结的本轮映射为{freeze['unique_legal_keys']}个 | 不一致；不把W12依据盘点与本轮规则映射混为同一清单。 |",
             f"| D8 | W12公开依据12/13在库 | {probe['w12_public_basis_keys_in_corpus']}/{probe['w12_public_basis_unique_keys']}；本轮映射13/13 | 不一致；W12有3个不同缺失键，而非仅1个。本轮未保留这些缺失条文。 |",
             f"| D9 | 旧rule_basis映射5条且无法条 | {probe['legacy_rule_basis_count']}条，仍只记录类别/定义/验证样本 | 一致；旧模块未改。 |",
             '| D10 | 现有依据提示仅CANDIDATE_LAW_NOTICE一句 | 原来还有判定口径依据、LAW_CURRENCY_NOTICE及无匹配提示；没有规则法条节 | 不一致；本轮只追加独立节及调用，原文案原样保留。 |','',
             '原文引证口径：任务同时要求固定标题含“非违法认定”、法条首句原样摘录，以及不生成判定结论。法条原文里的“无效”“不予支持”“违法所得”等保留在明确的引用区，固定标题按任务保留；新增说明与note不输出针对输入合同的判定。既有报告中的风险刻度和文案未修改。','',
             '## 1. 实际HEAD与基线','',
             f"开工HEAD：`{start['head']}`，分支`{start['branch']}`。相对上一轮W34c归档2bb2e72，已存在106099a、3dc5177、a62ab98三次指令/资料提交；本轮不推进W37。任务表未给出新的HEAD哈希。保护基线严格取`{start['protected_source']}`，未使用W33旧SHA。",'',
             f"全量测试实际起点共{checks['baseline_collected_main_tests']}个主测试，参考门槛1225已落后。初次实跑收据为{checks['pytest_before_summary']}，唯一失败发生在未改代码时的W17并发锁初始化；原样单测复跑1 passed，未改锁实现或既有断言，不声称该既有间歇问题已修复。",'',
             '## 2. 差异表结论','',
             'D1—D10逐项结果完整列于§0.3。主要差异是A/B样本分组、公开依据去重数量及在库数量；所有统计沿用legal_key与原冻结样本，未用family_key代替。','',
             '## 3. 映射表路径与条目数','',
             f"映射：[rule_basis_map.json](evidence/W36/rule_basis_map.json)，{freeze['rule_count']}条规则、{freeze['statute_entries']}条规则×法条记录、{freeze['unique_legal_keys']}个去重法名+条号。version={map_data['version']}，as_of={map_data['as_of']}。",'',
             '| rule_id | 依据条目数 |','|---|---:|']
    lines += [f'| {rule_id} | {count} |' for rule_id,count in group_sizes.items()]
    lines += ['',f"映射冻结SHA：`{freeze['map_sha256']}`。collect_statutes/build_map对W12、gold、independent、CCL输入读取均为0；先读任务指定法条及公开原文，冻结映射后才做显式W12组诊断，未因评测答案增补映射。独立运行的排序基线按评测职责读取期望文件，与映射构建进程分开；上述零读取不冒充整个评测流程不读答案。",'',
              '## 4. 每条依据的在库核对','',
              '| 法名 | 条号 | in_corpus | 语料record_id |','|---|---|---|---|']
    for item in unique.values():
        lines.append(f"| {item['law_title']} | {item['article_number']} | {str(item['in_corpus']).lower()} | {item['record_id']} |")
    lines += ['', '本轮映射无不在库条目。每条corpus_key都是gate.legal_key的JSON数组输出，[n,m]保留为数组；availability按key in normalized独立复算。16条记录的字段名、身份、可用性、首句逐字、正文SHA均复核通过，见map_checks.json。','',
              'W12原文依据中另有以下缺失键；它们不属于本轮映射，没有伪造条文首句或标成已收录：','']
    for item in probe['w12_public_basis_inventory']:
        if not item['in_corpus']:
            lines.append(f"- 《{item['law_title']}》{item['article_number']}：窄库未收录，需人工核对原文；本轮未保留为产品映射。")
    lines += ['', '## 5. 来源逐条说明','',
              '来源全部是已有公开法条原文快照：保险法与民法典来自china-law-mcp的laws.db转换记录，保险法解释（二）来自国家法律法规数据库缓存，消费者权益规章来自中国政府网规章库缓存。没有把W12评测期望或人工标签当映射来源；没有联网核验法律时效。','',
              '共同语料定位：`.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl`；下表行号从1起。完整正文、首句、来源元数据和SHA在statute_texts.json，16个规则关联在rule_basis_sources.json。','',
              '| 法名/条号 | 窄库行号 | 记录ID | 上游公开源（缓存元数据） |','|---|---:|---|---|']
    for item in unique.values():
        url = item['source'].get('upstream_url','')
        lines.append(f"| {item['law_title']} / {item['article_number']} | {item['line']} | {item['record_id']} | [公开来源]({url}) |")
    lines += ['', '## 6. 函数签名与幂等性','',
              '`statute_basis_for_rules(rule_ids) -> list[dict]`：返回按请求顺序去重的规则分组，每组保留rule_id与statutes，未知ID略过。不是平铺的检索候选列表。','',
              '`attach_statute_basis(finding) -> dict`：返回可赋给finding.statute_basis的version/as_of/entries值，不返回finding本身；已有字段直接返回原值且不再读取映射。没有已知规则、映射缺失、坏JSON或无效行时降级为空，不阻断审查。函数不修改finding、候选列表或映射，返回的派生数据独立复制。','',
              f"运行读取审计：evaluation_input_reads={checks['runtime_evaluation_input_reads']}，只读本映射文件，retrieval/evaluation imports=[]；已有字段幂等重入额外文件读取为0。见decision_audit.json。",'',
              '## 7. 完整JSON样例','',
              '以下是合成接口验证文本，非真实交易；规则命中由现有evaluate_rules实际计算。此样例未执行检索，candidates=[]不表示实测检索无匹配；依据内容来自冻结的真实映射。完整文件为finding_example.json。','',
              '```json',json.dumps(read('finding_example.json'),ensure_ascii=False,indent=2),'```','',
              '## 8. Markdown呈现与并列证明','',
              f"公开样本{example['report_example_public_sample_id']}的完整渲染见[report_example.md](evidence/W36/report_example.md)，原渲染见report_before.md。新Markdown以实际起点代码生成的旧Markdown为精确前缀={example['old_markdown_is_exact_prefix']}；status/events/message及输入不变。候选来自该样本本轮实跑的production_top3，未混入规则依据。",'',
              '新增节片段（完整首句及全部依据见链接）：','', '```markdown']
    rendered = (BASE/'report_example.md').read_text(encoding='utf-8')
    marker = '## 规则对应依据法条（复核线索，非违法认定）'
    section = rendered[rendered.index(marker):]
    lines += section.splitlines()[:17]
    lines += ['```','',
              '原候选节仍使用CANDIDATE_LAW_NOTICE及实际候选列表；新节只列规则关联的核对条文并单独保留LAW_CURRENCY_NOTICE。extra字段不进入candidates/law_ref，_display_result及candidate_filter原实现不动。HTTP、SQLite持久化、重读与缺失映射降级均有新测试。','',
              '## 9. W12全14条挂载表','',
              '| 样本ID | 命中规则 | 每规则依据条数 | 依据记录合计 | 去重法条数 |','|---|---|---|---:|---:|']
    for row in probe['samples']:
        counts = '；'.join(rule_id+'='+str(n) for rule_id,n in row['rule_statute_counts'].items()) or '—'
        lines.append(f"| {row['id']} | {'、'.join(row['matched_rule_ids']) or '—'} | {counts} | {row['statute_count']} | {row['unique_statute_count']} |")
    lines += ['',f"规则命中样本数：{json.dumps(probe['rule_sample_hit_counts'],ensure_ascii=False)}。合计带出{sum(r['statute_count'] for r in probe['samples'])}条次依据，未命中规则的样本不补依据。before/after规则命中与候选列表均不变。",'',
              f"原25条期望对的本轮基线：在库{probe['expected_in_corpus']}、缺失{probe['expected_missing']}、top10={probe['top10_hits']}、生产top3={probe['production_top3_hits']}。这些是检索指标；规则挂载的40条次不计入检索命中，不拿它们声称召回提升。",'',
              '## 10. 排序不变性','',
              'before/after均调用scripts/w31_ranking_bench.py原evaluate_gold/evaluate_independent，mode=prior_law；W31 CLI限制输出只能写W31，而本任务要求W31只读，因此用W36 wrapper调用原函数并把新收据放W36，未改评测函数、参数或数据。','',
              '| 集合 | 版本 | judged_pairs | hit@1/3/5/10 | MRR | production_hit@3 |','|---|---|---:|---|---:|---:|']
    for name in ('gold','independent'):
        for phase in ('before','after'):
            row = rank[name][phase]['recall']
            hits = '/'.join(str(row['hit_at_'+str(k)]) for k in (1,3,5,10))
            lines.append(f"| {name} | {phase} | {row['judged_pairs']} | {hits} | {row['mrr']} | {row['production_hit_at_3']} |")
    lines += ['', 'checks.json关键字段与逐项对照：','', '```json',json.dumps({
        'ranking_equality':checks['ranking_equality'],'ranking_floors_passed':checks['ranking_floors_passed'],
        'datasets':{name:{field:rank[name][field] for field in ('coverage_identical','recall_identical','candidate_id_order_identical','frozen_gate_exit_code')}
                    for name in ('gold','independent')},'evaluation_frozen_sha256':rank['evaluation_frozen_sha256']},ensure_ascii=False,indent=2),'```','',
              '## 11. pytest、数字门禁及执行记录','',
              f"- before首次全量：{checks['pytest_before_summary']}；{json.dumps(checks['pytest_before'],ensure_ascii=False)}。",
              '- 唯一失败：tests/test_w17_adoption_log.py::test_concurrent_processes_share_the_existing_file_lock；human_review.py锁初始化stream.flush出现PermissionError，发生于产品代码改动前。原样单测复跑1 passed in 5.64s；失败日志保留，锁模块未改。',
              f"- after完整范围：{checks['pytest_after_summary']}；{json.dumps(checks['pytest_after'],ensure_ascii=False)}。",
              '- 两次完整范围均为tests与docs/reports/evidence/W34/verification.py，python -B -m pytest后台nohup执行；未缩小范围或改旧断言。',
              f"- number_gate before：{json.dumps(checks['number_gate_before'],ensure_ascii=False)}；after：{json.dumps(checks['number_gate_after'],ensure_ascii=False)}。",
              f"- 完整退出收据峰值工作集：{memory['peak']['peak_working_set_bytes']} B；≤1.3GB={memory['passed']}，来源{memory['peak']['source']}。各进程OS生命周期峰值不相加。",
              f"- external_requests=0、provider_response_calls=0、actual_model=null、blocked_external_attempts={memory['blocked_external_attempts']}；网络拦截启用，无模型调用、无新增依赖、无索引重建、formal_writes=0。",'',
              '## 12. 保护基线与批准例外','',
              f"保护源：{bounds['protected_source']}。{bounds['protected_unchanged']}/{bounds['protected_count']}逐个SHA未变；唯一变动是已批准的report_generator.py。{bounds['frozen_existing_files']}个既有文件快照中，仅review.py与report_generator.py在授权范围内改变；既有测试、RAG、规则、旧证据及根配置未改。",'',
              '```json',json.dumps({'authorized_modified':bounds['authorized_modified'],'additive_source_diffs':bounds['additive_source_diffs'],
                  'domain_tier_before':bounds['domain_tier_before'],'domain_tier_after':bounds['domain_tier_after'],
                  'domain_tier_unchanged':bounds['domain_tier_unchanged'],'unauthorized_paths':bounds['unauthorized_paths']},ensure_ascii=False,indent=2),'```','',
              '## 13. 规则层语义校验','',
              f"规则条数、ID顺序、pattern/weight/risk_level及RISK_SCALE逐项一致={read('rules_semantics.json')['passed']}。compliance_checker.py整文件SHA也与开工相同。",'',
              '| rule_id | 既有weight/risk_level | pattern SHA256（前后相同） |','|---|---|---|']
    semantic = read('rules_semantics.json')
    for rule_id,row in metadata.items():
        lines.append(f"| {rule_id} | {row['weight']}/{row['risk_level']} | {semantic['pattern_sha256'][rule_id]} |")
    lines += ['', '## 14. 一句话结论与提交','',
              '本轮补上了固定规则命中后可追溯到公开条文原文的复核依据挂载与报告呈现；没有提升检索召回、没有新增规则或替代人工适用性核对。答辩可表述为“规则层负责定位及给出待核对条文，检索层负责通用候选召回，两套输出并列，均需人工复核”。','']
    if (BASE/'commits.json').exists():
        lines += [f"- `{row['hash']}`：{row['subject']}。" for row in read('commits.json')['commits']]
    lines += ['- 渲染、最终报告与完整原始收据为第三次独立提交；最终哈希在回报提供，避免自引用。','',
              f"改后验收门禁passed={checks['passed']}。初次既有并发失败仍单独披露，未宣称修复。未push、未amend，未开始下一轮。",'']
    (ROOT/'docs/reports/W36_report.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
