"""Derive W41 G1-G7 and the eight requested answers from raw receipts."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[4]
BASE=Path(__file__).resolve().parent


def read(name):return json.loads((BASE/name).read_text('utf-8'))
def save(name,value):(BASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def table(headers,rows):return '| '+' | '.join(headers)+' |\n|'+'|'.join('---' for _ in headers)+'|\n'+''.join('| '+' | '.join(str(x).replace('|','／').replace('\n',' ') for x in row)+' |\n' for row in rows)
def quartet(value):return [len(value['checks'])+value['withdrawn_count'],value['matches'],value['mismatches'],value['withdrawn_count']]
def digest(path):return sha256(path.read_bytes()).hexdigest()


def main():
    start=read('start.json');before=read('before/pytest/command.json');after=read('after/pytest/command.json')
    old_numbers=read('before/numbers/stdout.log');numbers=read('after/numbers/stdout.log')
    pre_before=read('preflight_before.json');pre=read('preflight_after.json');slim=read('evidence_slimming.json');pack=read('pack_measurement.json');compat=read('compatibility.json')
    diagnosis=read('pack_diagnosis.json')
    spec=importlib.util.spec_from_file_location('w41_boundaries',BASE/'boundaries.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.main()
    bounds=read('boundaries.json');jobs=[]
    for path in sorted(BASE.rglob('command.json')):
        row=json.loads(path.read_text('utf-8'));jobs.append({'path':path.relative_to(ROOT).as_posix(),**{k:row.get(k) for k in ('accepted','exit_code','seconds','external_requests','provider_response_calls','blocked_external_attempts','memory_stop')}})
    network={p.relative_to(ROOT).as_posix():len(p.read_text('utf-8').splitlines()) for p in BASE.rglob('network.jsonl')}
    memory={p.relative_to(ROOT).as_posix():max((r['peak_working_set_bytes'] for r in json.loads(p.read_text('utf-8')).get('process_lifetime_peaks',[])),default=0) for p in BASE.rglob('command.json')}
    source_binding={'before_python_bytes_match_initial_snapshot':before['sources_before']=={n:v for n,v in start['source_files'].items() if n.endswith('.py')},
        'before_sources_unchanged':before['sources_unchanged'],'after_sources_unchanged':after['sources_unchanged'],
        'after_python_bytes_match_current':all(digest(ROOT/n)==v for n,v in after['sources_after'].items()),
        'raw_source_SHA_method':'raw bytes, not normalized AST; the separate AST check only limits the authorized implementation delta'}
    save('source_binding.json',source_binding)
    old_manifest=json.loads((ROOT/'docs/reports/evidence/W40/final_manifest.json').read_text('utf-8'))
    allowed_corpus={'docs/reports/evidence/W40/corpus_alignment.json','docs/reports/evidence/W40/corpus/final/inventory.json'}
    unchanged_W40={n:digest(ROOT/n)==v['sha256'] for n,v in old_manifest['files'].items() if n.startswith('docs/reports/evidence/W40/') and n not in allowed_corpus}
    save('W40_unchanged_evidence.json',{'except_two_authorized_summaries':sorted(allowed_corpus),'checked_count':len(unchanged_W40),'all_match':all(unchanged_W40.values()),'files':unchanged_W40,
        'old_manifest_not_rewritten':True,'new_hashes_recorded_in':'W41/evidence_slimming.json'})
    readonly=all(bounds['readonly_documents_match'].values())
    docs=(ROOT/'README.md').read_text('utf-8')+'\n'+(ROOT/'docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md').read_text('utf-8')
    honesty=readonly and all(t in docs for t in ('accuracy=null','pending_human_labels','not_admitted','awaiting_owner_confirmation')) and not re.search(r'\bsk-[A-Za-z0-9_-]{18,}|root/[0-9]+',docs)
    accepted_after=after['accepted'] and all(after['pytest'][k]==0 for k in ('failed','errors','skipped','xfail','xpass'))
    g1=accepted_after and after['pytest']['passed']>=max(1398,before['pytest']['passed']) and after['pytest']['subtests']>=268 and all(source_binding[k] for k in source_binding if k!='raw_source_SHA_method')
    g2=quartet(old_numbers)==quartet(numbers)==[43,41,0,2]
    g4=not bounds['unauthorized_paths'] and not bounds['forbidden_additions'] and not bounds['unauthorized_source_changes'] and not bounds['W40_noncorpus_changed'] and all(unchanged_W40.values()) and readonly
    g5=pre['default_max_documents']==25000 and [c['eligible_count'] for c in pre['cases']]==[23160,23784,25001] and [c['admitted'] for c in pre['cases']]==[True,True,False] and all(c['native_client_calls']==c['native_seed_calls']==0 and not c['index_directory_created'] for c in pre['cases']) and pre['cases'][-1]['mkdir_intercepts']==0 and len(bounds['production_calls'])==4 and all(c['max_documents']==25000 for c in bounds['production_calls'])
    g7=not any(network.values()) and all(j[k]==0 for j in jobs for k in ('external_requests','provider_response_calls','blocked_external_attempts')) and pre['actual_model'] is None and compat['actual_model'] is None
    definitions=[('G1',g1,after['pytest_summary']),('G2',g2,'/'.join(map(str,quartet(numbers)))),
        ('G3',bounds['approved_G3_policy_passed'],f"{bounds['unchanged_match_count']}/{bounds['unchanged_check_count']}匹配；2授权例外已登记；旧SQLite差异仍未批准；原字面未通过"),
        ('G4',g4,'unauthorized_paths=[]；forbidden_additions=[]；原8项用户资料保留'),
        ('G5',g5,'真实23160/23784放行；25001拒绝；所有native/seed调用0；四处显式25000'),
        ('G6',honesty,'README/附录原始SHA未变；accuracy=null/pending及扩库负结果保留；未读.env'),
        ('G7',g7,'external_requests=0；provider_response_calls=0；actual_model=null；blocked_external_attempts=0')]
    gates={k:{'passed':bool(p),'observed':v} for k,p,v in definitions}
    checks={'baseline_head':start['head'],'gates':gates,'failures':[k for k,v in gates.items() if not v['passed']],
        'status':'passed' if all(v['passed'] for v in gates.values()) else 'not_all_gates_passed',
        'external_requests':0 if g7 else None,'provider_response_calls':0 if g7 else None,'actual_model':None,
        'blocked_external_attempts':sum(network.values()),'maximum_observed_process_peak_working_set_bytes':max(memory.values()),
        'memory_limit_bytes':1300000000,'all_process_peaks_under_limit':all(v<=1300000000 for v in memory.values()),
        'slimming_lossless':slim['all_original_decision_data_reconstructable_byte_exact'] and compat['aggregate_raw_original_match'],
        'repack_refs_unchanged':pack['refs_unchanged'],'repack_fsck_exit_code':pack['fsck_exit_code'],
        'approx_60MiB_pack_target':'not achieved; actual 80.45MiB, historical objects remain reachable'}
    save('checks.json',checks);save('execution_inventory.json',{'jobs':jobs,'network_log_line_counts':network,'maximum_process_OS_peaks':memory})
    call_table=table(['文件','调用行','显式max_documents行','值'],[(x['path'],x['call_line'],x['explicit_argument_line'],x['max_documents']) for x in bounds['production_calls']])
    pre_table=table(['输入','原始行/合格行','修复前20k','修复后25k','建目录拦截次数','native/seed/实际目录'],[(c['name'],f"{c['input_count']}/{c['eligible_count']}",'放行' if b['admitted'] else '拒绝','放行' if c['admitted'] else '拒绝',c['mkdir_intercepts'],f"{c['native_client_calls']}/{c['native_seed_calls']}/{c['index_directory_created']}") for b,c in zip(pre_before['cases'],pre['cases'])])
    exceptions=table(['授权路径','before：W34c原始SHA','W41开工SHA','after SHA','授权'],[(p,v['before_sha256'],start['protected_at_start'][p],v['after_sha256'],v['authorization']) for p,v in bounds['authorized_modified'].items()])
    unresolved=table(['未授权基线差异','继承批准SHA','开工/本轮实测SHA','本轮改变'],[(d['path'],d['expected'],d['observed'],d['changed_in_W41']) for d in bounds['unresolved_protected_differences']])
    files=table(['文件','before字节','after字节','before SHA256','after SHA256'],[(f['path'],f['before_bytes'],f['after_bytes'],f['before_sha256'],f['after_sha256']) for f in slim['files']])
    frozen=table(['冻结文件','实测SHA256','判定'],[(n,v['observed'],'MATCH' if v['match'] else '不一致') for n,v in bounds['frozen_files'].items()])
    trees=table(['证据树','文件数','实测树SHA256','判定'],[(n,v['file_count'],v['observed'],'MATCH' if v['match'] else '不一致') for n,v in bounds['frozen_trees'].items()])
    gates_text=table(['G1–G7','实测','结果'],[(k,v['observed'],'通过' if v['passed'] else '未通过') for k,v in gates.items()])
    changed='\n'.join('  '+x for x in bounds['changed_paths'])
    report=f'''# W41回报：真实规模闸门、授权例外与证据瘦身

本轮按§2→§3→§4实施。基线取自实际冻结HEAD `{start['head']}`，不是抄指令数字。整体状态`{checks['status']}`：**G3仍未通过**，原因已收窄为原有SQLite字节漂移；index.py已正式登记授权例外。其他门禁如下，不用重置旧字节基线换取通过。

{gates_text}

## 1. 默认上限与四处显式传参

`build_index`最终默认`max_documents=25_000`；`batch_size=64`及1..64上限不变，None仍是显式关闭，完整合格目标计数包含恢复/增量，未改按批数规避上限的规则。

{call_table}

三个产品文件的AST除“默认20k→25k、四处新增显式关键字”外与开工版本完全相同（`boundaries.json::only_requested_source_AST_changes`）；eligible_law、FILTER_POLICY、向量参数、规则/排序/方向层未改。

必须有总量闸门：历史16万条级索引两次触发`chromadb_rust_bindings.pyd`的`0xC0000005`（exit 3221225477），依据W41任务§2.4及W40历史记录，本轮未重现。阈值也必须容纳正常语料，否则23,160/23,784在新环境会直接失败。旧完整快照可复用不能替代全新目标的preflight验证。

## 2. 真实语料双向preflight实测

{pre_table}

日期2026-11-17，原`FILTER_POLICY={pre['filter_policy']}`。两个真实JSONL由原_snapshot/eligible_law构造真实spec，计数为`len(spec['record_hashes'])`。全新空目标进入build_index，在第一次mkdir执行前抛截停信号，证明通过上限而没有写目录、seed或调用原生客户端。25,001输入是明确合成的独立record_id夹具，被ValueError提前拒绝，错误为：`{pre['cases'][-1]['error']}`。

真实放行仅证明preflight；**没有声称已完成23k条原生构建或验证其内存安全**。None仍只在3条合成夹具上验证。前后原始输出分别见`W41/before/preflight/stdout.log`、`after/preflight/stdout.log`及`preflight_before.json`/`preflight_after.json`。

两个真实输入文件SHA：default=`{pre['cases'][0]['source_sha256']}`；r5=`{pre['cases'][1]['source_sha256']}`。21项闸门/调用点测试通过；回归中对真实测得长度的缓存重放明确标为unit replay，不能替代上述真实文件执行。

指令§1有一处历史描述差异：W40的20,000片资源实验是真实法条，而非合成输入（W40/index_guard.json::selection/shard_sha256），但它确实没有验证完整23k新目标的默认放行；本轮补齐。

## 3. G3新口径逐项、授权例外与原字面结果

原文：**原字面未通过**。位置：`W41/boundaries.json::original_archived_literal.statement`；旧原件`W40/checks.json::gates.G3`及`docs/reports/W40_report.md`保留原字面未通过事实，未删改。

{exceptions}

`inherited_authorized_modified`只指向report_generator。index的5dc6fb…是W34c原始参考；W41开工活动文件是W40的ba066161…，两者分别列出，不把原始before冒充本轮开工SHA。

新口径239项按继承W36批准值核验：排除新授权index；report_generator按W36已批SHA且本轮没变，因此仍在239项内，并另列继承例外。实测{bounds['unchanged_match_count']}/{bounds['unchanged_check_count']}匹配。保护成员仍240，未删成员、未归一换行、未放宽逐字节判定。两条例外已列；六SHA和两个W32树MATCH；新G3仍有下列旧差异，**未通过**：

{unresolved}

这份Chroma SQLite差异开工前已存在，本轮未改变；没有批准其新基线，也没有修原库。不能用index授权一并掩盖它。W34c原始零线仍含历史report_generator与index差异，完整列表保留在`original_archived_literal.differences`。

## 4. 证据瘦身、size-pack与逐文件字节/SHA

{files}

三文件合计{slim['working_bytes_before']}→{slim['working_bytes_after']}字节。唯一完整库存保留在`W40/corpus/inventory.json`，原字节与SHA完全不变；另两份是字段名、计数、原SHA、基准SHA及差异清单。差异保留独有指标、同分母对照、逐对位次、原路径与说明，原完整JSON可逐字节重建，不是仅“指标看着相同”。

`compatibility.json`验证三个旧读取器展开后均得原完整SHA；重放全部六份原始逐对结果重新汇总也得同一SHA。W40脚本已支持引用，后续aggregate输出引用而非复制整份inventory；未运行会重写README/附录/旧报告的main。资源脚本明确区分生产25k默认和显式20k资源实验上限，本轮没有运行建库实验。

Git count-objects处理前：

```text
{pack['before']['human']}
```

处理后：

```text
{pack['after']['human']}
```

开工实测size-pack为81.56MiB，指令所述84.70MiB不是本轮基线。替换当前文件不会删除历史可达blob；本轮执行一次64m窗口内存、16m delta cache、单线程的标准repack重算delta。refs/HEAD未变，fsck退出{pack['fsck_exit_code']}，三份历史完整blob仍与开工SHA一致；没有改写提交历史、删引用或请求prune。实际命令/耗时/原始输出在`pack_measurement.json`、`repack.stdout.txt`与`after/repack/command.json`。

**≈60MiB目标未达到：81.56→80.45MiB。** 对象诊断`pack_diagnosis.json`与`verify_pack.stdout.txt`显示，三份历史库存实际物理压缩占{diagnosis['three_inventory_physical_packed_bytes']}字节（约{diagnosis['three_inventory_physical_packed_mib']:.4f}MiB，其中一份已是delta）；不能把当前树减去15MB直接当成历史pack减去15MB。两份既有OTF字体物理占用{diagnosis['two_font_assets_physical_packed_bytes']}字节，它们属于本轮范围外；这里说明占用构成，不把字体归因为W40增长。历史56.74MiB也不是本轮可直接恢复的已测基线。本轮保留全部引用和判断依据，不擅自扩到资产外置或历史重写来追数字。

旧W40 manifest继续记录W40时点的SHA，本轮两条授权瘦身的before/after另记在`evidence_slimming.json`；不能因本轮授权变更就重写旧manifest。其余W40证据{len(unchanged_W40)}份逐字节MATCH，包括完整库存和六份原始逐对结果。

## 5. 回归命令、退出码与同分母数字

两次均为`.venv/Scripts/python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`，外部物理副本、nohup后台运行，包含W34专项，未与裸tests数字混用。

- before：exit={before['exit_code']}，{before['pytest_summary']}。
- after：exit={after['exit_code']}，{after['pytest_summary']}。
- 新增7项闸门/生产入口回归、4项引用完整性测试；旧测试未改来迁就实现。通过的窄测为21项闸门、4项引用；失败的首次引用测试保留原日志，其原因是准备脚本把CSS误当Python哈希键、随后未检查退出码就启动了缺文件测试，修复副本准备后复跑通过，未改产品逻辑。
- before的全部Python源字节等于开工快照；after全部Python源字节等于当前原仓库，子进程测试前后源字节不变（source_binding.json）。
- 所有被监督进程Windows GetProcessMemoryInfo观测峰值工作集最大{checks['maximum_observed_process_peak_working_set_bytes']}B，门槛1,300,000,000B；原始逐进程OS峰值在各command.json，未错时相加。原data/runtime与冻结目录拒写，原生索引仅在外部物理副本；本轮真实库native重建为0。

## 6. number_gate四元组

before：`{'/'.join(map(str,quartet(old_numbers)))}`；after：`{'/'.join(map(str,quartet(numbers)))}`，顺序total/matches/mismatches/withdrawn。total由41个活动check与2项withdrawn相加；不把43写成43项通过。两个命令均为`.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --format json`；完整stdout/exit与源摘要保存在before/numbers及after/numbers。

## 7. 未授权面、冻结面与本轮文件

unauthorized_paths=`{bounds['unauthorized_paths']}`；forbidden_additions=`{bounds['forbidden_additions']}`；未授权源码变化=`{bounds['unauthorized_source_changes']}`。原有{len(bounds['preserved_preexisting_untracked'])}项用户未跟踪资料原样保留。README、附录和W41任务书SHA不变；旧规则/排序/方向代码、标签和评测集未改。

开工后HEAD由9b9a646推进到独立提交7ad7d9e，内容仅W38任务书同步。本轮没有编辑、暂存或回退该路径。`independent_committed_changes`保存提交/路径及“工作区与新HEAD相同”的核验；`raw_global_outside_scope_paths`保留全局差异，G4评估本轮改动时才排除这项已独立提交的外部变化。它不是把本轮越界改动静默忽略；测试源码字节绑定仍逐文件验证。

{frozen}

{trees}

树算法：相对POSIX路径排序，每文件path LF、原始字节SHA十六进制 LF后再SHA。未用换行归一替代冻结摘要。W40非corpus原件变化列表`{bounds['W40_noncorpus_changed']}`；两份授权摘要之外的旧证据已逐文件核验。

本轮改动路径（详细行号与摘要见最终manifest及production_calls）：

```text
{changed}
```

新增W41目录只含本轮计划、快照、原始命令/stdout/OS峰值/网络审计、G3登记、瘦身/pack校验、报告生成与归档证明。文档和脚本写UTF-8；未新增依赖、未读.env值、未下载、未调用模型。G1–G7完整结果在checks.json。

## 8. 未完成事项、owner输入与收尾

- G3需要owner提供经核验且明确批准的该SQLite字节基线，或另行授权专门修复；本轮没有擅自采纳当前SHA。
- 25k是准入上限，真实23k原生建库仍未做资源验证；本轮按指令只做preflight，历史16万级崩溃未重现。
- README/附录仍保留W40时点20k说明，因为本轮明令禁止改；当前25k与四调用点以本报告和源码为准，后续文档同步需owner决定。
- 方向准确率仍需真实人审与录制来源核验，不能由机器补标签；其他轮次的录制进度不由本轮离线零调用来推断。family原始统计、权威时效补证、正式库切换、真实邮件/履约、论文正文与完整视频的未验事项没有在本轮变成通过。
- 瘦身完整保留判定依据；pack只做本地存储优化。分支保持main，本轮提交号以最终交付回报和git log核对；报告不编造自身提交ID。提交前原有8项未跟踪资料保留，提交后不能谎称全仓干净。
- pack仍为80.45MiB，约60MiB目标未达。若owner坚持更小交付体积，需另行明确可处理的历史/大资产范围；本轮没有把该目标伪报成通过。
- **未push、未开始下一轮。**
'''
    (ROOT/'docs/reports/W41_report.md').write_text(report.rstrip()+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'gates':{k:v['passed'] for k,v in gates.items()},'status':checks['status'],'report_bytes':(ROOT/'docs/reports/W41_report.md').stat().st_size,'maximum_process_working_set':checks['maximum_observed_process_peak_working_set_bytes']},ensure_ascii=False))


if __name__=='__main__':main()
