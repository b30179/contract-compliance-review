"""Lossless JSON references: one full inventory, integrity-checked differences."""
from __future__ import annotations
import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCHEMA='w41-json-reference-v1'


def encoded(value):return (json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def canonical(value):return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def escape(value):return str(value).replace('~','~0').replace('/','~1')
def parts(path):return [x.replace('~1','/').replace('~0','~') for x in path.split('/')[1:]]


def differences(before,after,path=''):
    result=[]
    if isinstance(before,dict) and isinstance(after,dict):
        for key in before.keys()-after.keys():result.append({'op':'remove','path':path+'/'+escape(key)})
        for key,value in after.items():
            target=path+'/'+escape(key)
            if key not in before:result.append({'op':'add','path':target,'value':value})
            else:result.extend(differences(before[key],value,target))
        simulated=[k for k in before if k in after]+[k for k in after if k not in before]
        if simulated!=list(after):result.append({'op':'order','path':path,'keys':list(after)})
    elif isinstance(before,list) and isinstance(after,list) and len(before)==len(after):
        for number,(left,right) in enumerate(zip(before,after)):result.extend(differences(left,right,path+'/'+str(number)))
    elif before!=after or type(before)!=type(after):result.append({'op':'replace','path':path,'value':after})
    return result


def apply(base,operations):
    value=copy.deepcopy(base)
    for operation in operations:
        keys=parts(operation['path']);parent=None;target=value;last=None
        for key in keys:
            parent=target;last=int(key) if isinstance(target,list) else key;target=target.get(last) if isinstance(target,dict) else target[last]
        op=operation['op']
        if op=='order':
            assert isinstance(target,dict) and set(target)==set(operation['keys'])
            changed={k:target[k] for k in operation['keys']}
        elif op=='remove':
            assert parent is not None
            del parent[last];continue
        elif op in ('replace','add'):changed=copy.deepcopy(operation['value'])
        else:raise ValueError('unsupported inventory difference operation')
        if parent is None:value=changed
        else:parent[last]=changed
    return value


def safe_inventory(path,root):
    target=Path(path).resolve();allowed=(Path(root)/'docs/reports/evidence').resolve()
    if not target.is_relative_to(allowed) or target.suffix!='.json':raise ValueError('inventory must be JSON within evidence root')
    return target


def make_reference(value,base_path,*,root=ROOT,original_bytes=None):
    base_path=safe_inventory(base_path,root);payload=base_path.read_bytes();base=json.loads(payload)
    if isinstance(base,dict) and base.get('$schema')==SCHEMA:raise ValueError('canonical inventory must remain a full document')
    operations=differences(base,value);reconstructed=apply(base,operations)
    raw=original_bytes if original_bytes is not None else encoded(value)
    if reconstructed!=value or encoded(reconstructed)!=raw:raise ValueError('reference cannot exactly reconstruct original UTF-8 JSON bytes')
    snapshots=value.get('snapshots',{})
    return {'$schema':SCHEMA,'base_inventory':{'path':base_path.relative_to(Path(root)).as_posix(),'bytes':len(payload),'sha256':sha256(payload).hexdigest()},
        'original_field_names':list(value),'original_bytes':len(raw),'original_sha256':sha256(raw).hexdigest(),
        'original_canonical_sha256':canonical(value),'serialization':'utf8-json-indent2-lf',
        'counts':{name:{key:row[key] for key in ('input_count','eligible_count','excluded_count')} for name,row in snapshots.items()},
        'difference_count':len(operations),'differences':operations}


def load_receipt(path,*,root=ROOT,_seen=None):
    path=Path(path).resolve();seen=set() if _seen is None else set(_seen)
    if path in seen:raise ValueError('inventory reference cycle')
    seen.add(path);value=json.loads(path.read_bytes())
    if not isinstance(value,dict) or value.get('$schema')!=SCHEMA:return value
    base=safe_inventory(Path(root)/value['base_inventory']['path'],root)
    payload=base.read_bytes()
    if len(payload)!=value['base_inventory']['bytes'] or sha256(payload).hexdigest()!=value['base_inventory']['sha256']:
        raise ValueError('canonical inventory bytes or SHA changed')
    result=apply(load_receipt(base,root=root,_seen=seen),value['differences'])
    if list(result)!=value['original_field_names'] or canonical(result)!=value['original_canonical_sha256']:
        raise ValueError('reconstructed inventory fields or canonical SHA mismatch')
    raw=encoded(result)
    if len(raw)!=value['original_bytes'] or sha256(raw).hexdigest()!=value['original_sha256']:
        raise ValueError('reconstructed original bytes or SHA mismatch')
    return result


def slim(out):
    evidence=ROOT/'docs/reports/evidence/W41'
    if not (evidence/'boundaries.json').is_file():raise ValueError('complete W41 authorization registration before slimming')
    if out.exists() or not out.resolve().is_relative_to(evidence):raise ValueError('new W41 slimming receipt required')
    base=ROOT/'docs/reports/evidence/W40/corpus/inventory.json';base_raw=base.read_bytes()
    selected=[ROOT/'docs/reports/evidence/W40/corpus_alignment.json',ROOT/'docs/reports/evidence/W40/corpus/final/inventory.json']
    prepared=[]
    for path in selected:
        old=path.read_bytes();document=json.loads(old)
        if document.get('$schema')==SCHEMA:raise ValueError('already slimmed; do not replace original proof')
        summary=make_reference(document,base,original_bytes=old);new=encoded(summary)
        prepared.append((path,old,new,summary))
    rows=[]
    for path,old,new,summary in prepared:
        temporary=path.with_suffix('.w41.tmp');temporary.write_bytes(new);temporary.replace(path)
        restored=load_receipt(path)
        assert encoded(restored)==old
        rows.append({'path':path.relative_to(ROOT).as_posix(),'before_bytes':len(old),'before_sha256':sha256(old).hexdigest(),
            'after_bytes':len(new),'after_sha256':sha256(new).hexdigest(),'original_fields':list(restored),
            'difference_count':summary['difference_count'],'reconstructed_original_sha256':sha256(encoded(restored)).hexdigest(),
            'reconstructed_original_bytes_identical':True,'semantic_evidence_deleted':False})
    assert base.read_bytes()==base_raw
    rows.append({'path':base.relative_to(ROOT).as_posix(),'before_bytes':len(base_raw),'after_bytes':len(base_raw),
        'before_sha256':sha256(base_raw).hexdigest(),'after_sha256':sha256(base_raw).hexdigest(),'kept_full':True})
    receipt={'canonical_inventory':base.relative_to(ROOT).as_posix(),'files':rows,'working_bytes_before':sum(r['before_bytes'] for r in rows),
        'working_bytes_after':sum(r['after_bytes'] for r in rows),'only_duplicate_content_removed':True,
        'all_original_decision_data_reconstructable_byte_exact':True,'old_commits_rewritten':False,'pack_measurement':'recorded separately in pack_measurement.json; file slimming alone does not remove reachable old Git objects'}
    out.write_bytes(encoded(receipt));print(json.dumps(receipt,ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--slim',action='store_true');parser.add_argument('--out',type=Path);args=parser.parse_args()
    if not args.slim or not args.out:parser.error('--slim --out required')
    slim(args.out.resolve())


if __name__=='__main__':main()
