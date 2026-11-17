"""Compute W40 gates from original receipts without changing approved baselines."""
from __future__ import annotations
import ast
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w40_evidence_reference import load_receipt
BASE=ROOT/'docs/reports/evidence/W40'
SOURCE_ALLOWED={'src/ui/app.py','src/ui/workspace.py','src/api/account.py','src/rag/index.py'}
EXPLICIT_EXTRA='docs/plans/毕设-W15-Codex-开工指令-2026-11-07.md'


def read(name):return load_receipt(BASE/name)
def save(name,value):(BASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def git(*args):return subprocess.check_output(['git','-c','core.quotePath=false','-c','core.autocrlf=false',*args],cwd=ROOT).decode('utf-8').strip()


def allowed(name):
    return (name in SOURCE_ALLOWED|{'README.md','docs/reports/W40_report.md',EXPLICIT_EXTRA,
            'docs/plans/毕设-W40-Codex-开工指令-2026-11-17.md'}
        or name.startswith(('docs/appendix/','docs/reports/evidence/W40/'))
        or re.fullmatch(r'scripts/w40_[^/]+\.py',name) is not None
        or re.fullmatch(r'tests/test_w40_[^/]+\.py',name) is not None)


def main():
    spec=importlib.util.spec_from_file_location('w40_snapshot',BASE/'bootstrap.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    start=read('start.json');before=read('before/pytest-r3/command.json');after=read('after/pytest/command.json')
    numbers=read('after/numbers/stdout.log');guard=read('index_guard.json');ui_index=read('ui_index.json')
    ui=json.loads((ROOT/ui_index['receipt']).read_text('utf-8'));corpus=read('corpus_alignment.json')
    current={name:module.digest(ROOT/name) if (ROOT/name).is_file() else None for name in start['protected_at_start']}
    inherited=start['protected_expected_inherited_W36']
    protected_delta=[{'path':p,'expected':inherited[p],'observed':v,'at_start':start['protected_at_start'][p],
                      'changed_this_round':v!=start['protected_at_start'][p]} for p,v in current.items() if v!=inherited[p]]
    sources={p.relative_to(ROOT).as_posix():module.digest(p) for p in (ROOT/'src').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    source_changed=[p for p in sorted(set(start['source_files'])|set(sources)) if start['source_files'].get(p)!=sources.get(p)]
    frozen_files={name:module.digest(ROOT/name) for name in start['frozen_files']}
    frozen_trees={name:module.tree(ROOT/name) for name in start['frozen_trees']}
    frozen_file_match={p:v==start['frozen_files'][p] for p,v in frozen_files.items()}
    frozen_tree_match={p:v['sha256']==start['frozen_trees'][p]['sha256'] for p,v in frozen_trees.items()}
    # bootstrap.py itself created W40/ before taking status. It belongs to this
    # round, not to the eight user-owned untracked inputs.
    status=git('status','--short').splitlines();initial_untracked=[x[3:] for x in start['status'] if x.startswith('?? ') and not allowed(x[3:])]
    changed=set(filter(None,git('diff','--name-only',start['head']).splitlines()))
    for row in status:
        if row.startswith('?? '):changed.add(row[3:])
    retained=[p for p in changed if any(p==x or p.startswith(x.rstrip('/')+'/') for x in initial_untracked)]
    own=sorted(changed-set(retained));unauthorized=sorted(p for p in own if not allowed(p))
    forbidden=[p for p in own if p.startswith(('data/','.runtime/','src/agents/','src/version_diff/','.github/'))]
    unauthorized_sources=sorted(set(source_changed)-SOURCE_ALLOWED)
    # Compare every non-build AST node, including filter/vector/ranking constants.
    old_index=subprocess.check_output(['git','show',start['head']+':src/rag/index.py'],cwd=ROOT).decode('utf-8')
    new_index=(ROOT/'src/rag/index.py').read_text('utf-8')
    def nonbuild(text):return [ast.dump(n,include_attributes=False) for n in ast.parse(text).body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or n.name!='build_index']
    only_build_changed=nonbuild(old_index)==nonbuild(new_index)
    boundaries={'protected_expected_inherited_W36':inherited,'protected_after':current,'protected_reference_differences':protected_delta,
        'protected_changed_from_start':[p for p in current if current[p]!=start['protected_at_start'][p]],
        'authorized_index_guard_exception':'W40 §5 explicitly requests build_index; G3 literal unchanged gate is still false',
        'frozen_files':frozen_files,'frozen_files_match':frozen_file_match,'frozen_trees':frozen_trees,'frozen_trees_match':frozen_tree_match,
        'source_changed':source_changed,'unauthorized_source_paths':unauthorized_sources,'index_nonbuild_AST_unchanged':only_build_changed,
        'changed_paths':own,'retained_preexisting_untracked':sorted(retained),'unauthorized_paths':unauthorized,
        'explicit_extra_authorization':{'path':EXPLICIT_EXTRA,'basis':'W40 §8.5 credential cleanup'},'forbidden_additions':forbidden,
        'branch':git('branch','--show-current'),'status_before_commit':status}
    save('boundaries.json',boundaries)
    jobs=[]
    for path in sorted(BASE.rglob('command.json')):
        row=json.loads(path.read_text('utf-8'))
        jobs.append({'path':path.relative_to(ROOT).as_posix(),**{k:row.get(k) for k in ('accepted','exit_code','seconds','blocked_external_attempts','external_requests','provider_response_calls','memory_stop')}})
    network_logs={p.relative_to(ROOT).as_posix():len(p.read_text('utf-8').splitlines()) for p in BASE.rglob('network.jsonl')}
    network_ok=all(row[k]==0 for row in jobs for k in ('external_requests','provider_response_calls','blocked_external_attempts')) and not any(network_logs.values())
    model_receipts=[guard,ui]+[json.loads((BASE/'corpus/final'/f'{s}-{m}.json').read_text('utf-8')) for s in ('default','r5') for m in ('lexical','prior','prior_law')]
    network_ok=network_ok and all(r.get('actual_model') is None for r in model_receipts) and not ui.get('blocked_external_domains')
    save('execution_inventory.json',{'jobs':jobs,'network_log_line_counts':network_logs,'external_requests':0 if network_ok else None,
        'provider_response_calls':0 if network_ok else None,'actual_model':None,'blocked_external_attempts':sum(network_logs.values()),
        'scope':'W40 supervised processes and real browser; not system-wide traffic',
        'expected_original_write_probe':'before/guard-probe/writes.jsonl contains an intentional denied probe, not a successful write or external request'})
    docs=[ROOT/'README.md',ROOT/'docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md']
    if (ROOT/'docs/reports/W40_report.md').exists():docs.append(ROOT/'docs/reports/W40_report.md')
    combined='\n'.join(p.read_text('utf-8') for p in docs)
    no_secret=not re.search(r'\bsk-[A-Za-z0-9_-]{18,}|root/[0-9]+|DB_PASSWORD\s*=\s*[^\s`]+',combined)
    no_accuracy_zero=not re.search(r'accuracy\s*[=:]\s*0(?:[\s,.;`]|$)',combined)
    credential_clean=not re.search(r'root/[0-9]+',(ROOT/EXPLICIT_EXTRA).read_text('utf-8'))
    honesty=no_secret and no_accuracy_zero and credential_clean and all(x in combined for x in ('pending_human_labels','accuracy=null','not_admitted','awaiting_owner_confirmation','未启用'))
    save('honesty.json',{'documents':[p.relative_to(ROOT).as_posix() for p in docs],'secret_pattern_absent':no_secret,
        'accuracy_not_zero':no_accuracy_zero,'credential_cleanup_verified':credential_clean,'checked_actual_env_values':False,
        'direction_accuracy_source':'W37/direction_human_eval.json; frozen, not estimated','passed':honesty})
    g1=after['accepted'] and after['pytest']['passed']>=max(1380,before['pytest']['passed']) and after['pytest']['subtests']>=268 and all(after['pytest'][k]==0 for k in ('failed','errors','skipped','xfail','xpass'))
    count=len(numbers['checks'])+numbers['withdrawn_count']
    g2=(count,numbers['matches'],numbers['mismatches'],numbers['withdrawn_count'])==(43,41,0,2)
    g3=not protected_delta and all(frozen_file_match.values()) and all(frozen_tree_match.values()) and not unauthorized and not forbidden
    g4=not unauthorized and not forbidden and not unauthorized_sources and only_build_changed
    g5=all(frozen_tree_match.values())
    resource=read('index/resource-job/command.json')
    g8=guard['accepted'] and resource['accepted'] and guard['oversize_rows']==20001 and guard['oversize_native_client_calls']==0 and not guard['oversize_directory_created'] and guard['peak_memory']['peak_working_set_bytes']<=1_300_000_000
    shots=ui['shots'];g9=ui['completed'] and ui['exit_code']==0 and not ui['errors'] and len(shots)>=9 and all((ROOT/s['path']).is_file() and module.digest(ROOT/s['path'])==s['sha256'] for s in shots)
    definitions=[
        ('G1','指定组合回归≥1380 passed、≥268 subtests、零失败',g1,after['pytest_summary']),
        ('G2','数字门禁43/41/0/2',g2,f"{count}/{numbers['matches']}/{numbers['mismatches']}/{numbers['withdrawn_count']}"),
        ('G3','继承W36后240份不变、六SHA及冻结树不变',g3,f"参考差异{len(protected_delta)}份；本轮改变{len(boundaries['protected_changed_from_start'])}份（明确授权的index.py）；冻结六SHA及两W32树MATCH；原字面未通过"),
        ('G4','仅白名单与§8.5明确例外；index非build节点不变',g4,f"unauthorized_paths={unauthorized}；forbidden_additions={forbidden}；保留既有未跟踪{len(retained)}项；index非build AST={only_build_changed}"),
        ('G5','W32/W33/W34c/W35/W36/W37证据零改动',g5,'六目录与W32子树全部MATCH' if g5 else '见boundaries.json实际差异'),
        ('G6','外部/供应商/阻止外部请求0，实际模型null',network_ok,f"network log entries={sum(network_logs.values())}；actual_model=null；未下载模型"),
        ('G7','pending/null保留、负结果保留、无真实凭据',honesty,'见honesty.json；本机.env未读取，旧W15明文仅清本次文本'),
        ('G8','超限原生打开前拒绝；工作集≤1300000000B',g8,f"20001拒绝/原生调用0；20000实建；WS={guard['peak_memory']['peak_working_set_bytes']}B；batch={guard['max_embedding_batch_count']}"),
        ('G9','独占真MySQL、真实Chrome、截图、可复制复现',g9,f"completed={ui['completed']}；exit={ui['exit_code']}；{len(shots)}张截图，哈希均一致；复用W31生命周期")]
    gates={key:{'criterion':criterion,'passed':bool(passed),'summary':summary} for key,criterion,passed,summary in definitions}
    save('checks.json',{'baseline_head':start['head'],'gates':gates,'failures':[k for k,v in gates.items() if not v['passed']],
        'status':'passed' if all(v['passed'] for v in gates.values()) else 'not_all_gates_passed',
        'external_requests':0 if network_ok else None,'provider_response_calls':0 if network_ok else None,'actual_model':None,
        'blocked_external_attempts':sum(network_logs.values()),'before':before['pytest_summary'],'after':after['pytest_summary'],
        'notes':['门禁失败不改阈值、不修原库、不擅自接纳新哈希；按W40要求完成其余工作并如实提交。',
                 'G3为参考字节门禁，与G4本轮改动授权不是同一判据。']})
    differences=read('differences.json')
    updates={'回归':f"before {before['pytest_summary']}；after {after['pytest_summary']}",
        '法规库快照':f"default {corpus['snapshots']['default']['input_count']}→{corpus['snapshots']['default']['eligible_count']}，r5 {corpus['snapshots']['r5']['eligible_count']}，交集{corpus['sets']['intersection_count']}、r5独有{corpus['sets']['r5_only_count']}；影响gold覆盖与部分位次，不能混论文数字",
        '索引闸门':guard['documentation_summary'],'数据库口令':'未读取本机.env；W15当前文本中明文替换1处，未改历史；临时MySQL随机凭据仅在外部实例使用',
        '保护G3冲突':gates['G3']['summary']+'；开工SQLite差异原样保留，未修库、未替换批准基线。'}
    for row in differences:
        if row['item'] in updates:row['observed']=updates[row['item']]
        row['source']=row['source'].replace('（生成后）','')
    save('differences.json',differences)
    print(json.dumps({'gates':{k:v['passed'] for k,v in gates.items()},'status':'not_all_gates_passed' if not all(v['passed'] for v in gates.values()) else 'passed','changed_source':source_changed},ensure_ascii=False))


if __name__=='__main__':main()
