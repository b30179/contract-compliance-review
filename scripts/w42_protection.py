"""W42: raw-byte protection for tracked members; metadata for local artifacts."""
from __future__ import annotations
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def digest(path):
    result=sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):result.update(chunk)
    return result.hexdigest()


def tree(path):
    files={p.relative_to(path).as_posix():digest(p) for p in path.rglob('*') if p.is_file()}
    value=sha256()
    for name,checksum in sorted(files.items()):value.update(name.encode()+b'\n'+checksum.encode()+b'\n')
    return {'sha256':value.hexdigest(),'file_count':len(files),'files':files}


def partition(root,members):
    members=set(members);tracked=set();names=sorted(members)
    for start in range(0,len(names),40):
        output=subprocess.check_output(['git','ls-files','-z','--',*names[start:start+40]],cwd=root).decode('utf-8')
        tracked.update(filter(None,output.split('\0')))
    tracked &= members
    return sorted(tracked),sorted(members-tracked)


def local_group(name):
    for prefix in ('.runtime/llm/deepseek-probe-20261022/', '.runtime/llm-w3.1-deepseek/',
                   '.runtime/w29/narrow-20261111-r5/','data/indexes/laws-chroma/','.runtime/llm/'):
        if name.startswith(prefix):return prefix.rstrip('/')
    return name


def observe_local(root,name):
    path=Path(root)/name
    stat=path.stat() if path.is_file() else None
    category=('chroma_sqlite' if path.name=='chroma.sqlite3' else 'hnsw_binary' if path.suffix=='.bin' else
        'hnsw_metadata_pickle' if path.suffix=='.pickle' else 'processed_laws_snapshot' if path.suffix=='.jsonl' else
        'llm_response_archive' if name.startswith('.runtime/llm') and path.name.startswith('completion') else
        'llm_request_archive' if name.startswith('.runtime/llm') else 'index_manifest')
    derived=category in {'chroma_sqlite','hnsw_binary','hnsw_metadata_pickle','index_manifest'}
    dataset='r5' if name.startswith('.runtime/w29/') else 'default'
    command=(f'.venv\\Scripts\\python.exe -B scripts/w42_native_build.py --dataset {dataset} --as-of 2026-11-17 --run-name REBUILD_{dataset.upper()}_NEW') if derived else None
    return {'path':name,'category':category,'group':local_group(name),'exists':stat is not None,
        'bytes':stat.st_size if stat else None,'mtime_ns':stat.st_mtime_ns if stat else None,
        'mtime':datetime.fromtimestamp(stat.st_mtime,timezone.utc).isoformat() if stat else None,
        'changed_in_this_round':False,'rebuild_command':command,
        'rebuildable':'conditional' if derived else False if category=='llm_response_archive' else None,
        'rebuildability_verified_in_this_round':False,
        'rebuild_note':('逻辑索引可在新目录由匹配的源快照与as_of重建；历史输入/日期未逐项核验。所列命令是本轮当前default/r5的真实入口，不能直接代替每份历史快照；不保证旧原生字节、UUID或旧格式相同。' if derived else
            '历史外部响应不能由新调用保证重现；仅可从保留原件/备份恢复，本轮不调用供应商。' if category=='llm_response_archive' else
            '原始批次/请求来源及生成参数未在本轮核验，重建性pending；不读取可能敏感的请求payload。'),
        'protection_comparison':'existence/bytes/mtime only; no content SHA comparison'}


def evaluate(root,members,expected_tracked,local_before):
    tracked=set(expected_tracked);local=set(local_before);members=set(members)
    if tracked & local or tracked | local != members:raise ValueError('protection partition must retain every original member exactly once')
    observed={name:digest(Path(root)/name) if (Path(root)/name).is_file() else None for name in sorted(tracked)}
    tracked_differences=[{'path':n,'expected':expected_tracked[n],'observed':v} for n,v in observed.items() if v!=expected_tracked[n]]
    artifacts=[];modified=[]
    for name in sorted(local):
        row=observe_local(root,name);before=local_before[name]
        changes={key:{'before':before.get(key),'after':row.get(key)} for key in ('exists','bytes','mtime_ns') if before.get(key)!=row.get(key)}
        row['changed_in_this_round']=bool(changes)
        if changes:modified.append({'path':name,'category':row['category'],'metadata_changes':changes,
            'explanation':'本轮时间窗口内元数据变化；归属和原因须单独核对，不以此替代跟踪文件SHA判定。'})
        artifacts.append(row)
    groups={}
    for row in artifacts:
        group=groups.setdefault(row['group'],{'count':0,'bytes':0});group['count']+=1
        if row['bytes'] is not None:group['bytes']+=row['bytes']
    return {'original_member_count':len(members),'all_original_members_retained':True,
        'tracked_protected_count':len(tracked),'tracked_protected_after':observed,
        'tracked_protected_expected':expected_tracked,'tracked_protected_differences':tracked_differences,
        'unchanged_match_count':len(tracked)-len(tracked_differences),
        'unchanged_denominator_note':f'分母={len(tracked)}个git跟踪成员，包含已批准且本轮不再改动的两条继承例外；未跟踪产物不参与逐字节比较。',
        'local_artifacts_count':len(artifacts),'local_artifacts':artifacts,'local_artifact_groups':groups,
        'local_artifact_categories':dict(Counter(r['category'] for r in artifacts)),
        'local_artifacts_total_bytes':sum(r['bytes'] or 0 for r in artifacts),'missing_local_artifacts':[r['path'] for r in artifacts if not r['exists']],
        'unresolved_local_artifact_differences':modified,'tracked_byte_gate_passed':not tracked_differences,
        'approved_G3_policy_passed':not tracked_differences}
