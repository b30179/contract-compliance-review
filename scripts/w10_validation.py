"""Reuse a byte-preserved copy of the approved W9 validation snapshot; never build."""
from pathlib import Path
import hashlib,json,shutil,tempfile
ROOT=Path(__file__).resolve().parents[1]

def tree_digest(root):
    files=[]
    for path in sorted(Path(root).rglob('*')):
        if path.is_symlink():raise ValueError('Validation snapshot symlinks are not accepted')
        if path.is_file():
            digest=hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
            files.append((path.relative_to(root).as_posix(),path.stat().st_size,digest.hexdigest()))
    value=json.dumps(files,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    return {'sha256':hashlib.sha256(value).hexdigest(),'files':len(files),'bytes':sum(f[1] for f in files)}

def copy_snapshot(source,target):
    before=tree_digest(source);shutil.copytree(source,target)
    after=tree_digest(source)
    if before!=after or tree_digest(target)!=before:
        raise RuntimeError('Validation source changed while copying; no rebuild is allowed')
    manifest=json.loads((target/'manifest.json').read_text('utf-8'))
    manifest['index_directory']=str(target.resolve())
    (target/'manifest.json').write_bytes(json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf-8'))
    return manifest,before

def require_equivalent(stored,current):
    for key in ('source_sha256','vector_config','filter_policy','storage_policy'):
        if stored.get(key)!=current.get(key):raise RuntimeError('Validation snapshot mismatch: '+key)
    if stored.get('fingerprint_version')!='eligible-records-v2':
        raise RuntimeError('No verifiable record hashes; refusing any index rebuild')
    if stored.get('record_hashes')!=current.get('record_hashes'):
        raise RuntimeError('Eligible laws changed since validation snapshot; refusing full rebuild')
    if stored['indexed_count']!=len(current['record_hashes']):
        raise RuntimeError('Validation count does not match eligible records')

def copied_validation_service():
    from src.services.review import ReviewService,_today
    from src.rag.index import _snapshot,_validate_snapshot,_runtime_manifest
    evidence=ROOT/'docs/reports/evidence/W9/final-audit-v2/index_preparation.json'
    receipt=json.loads(evidence.read_text('utf-8'))
    approved=ROOT/'.runtime/w9/f-service/indexes/w9-ef'
    source=(approved/('snapshot-'+receipt['state']['fingerprint'][:24])).resolve()
    if not source.is_relative_to(approved.resolve()) or not (source/'manifest.json').is_file():
        raise RuntimeError('Approved existing W9 validation snapshot unavailable; no build attempted')
    parent=ROOT/'.runtime/tests';parent.mkdir(parents=True,exist_ok=True)
    temporary=tempfile.TemporaryDirectory(prefix='w10-validation-',dir=parent)
    root=Path(temporary.name);laws=root/'data/processed/laws.jsonl';laws.parent.mkdir(parents=True)
    shutil.copyfile(ROOT/'data/processed/laws.jsonl',laws)
    index_root=root/'indexes';directory,spec=_snapshot(laws,index_root,_today())
    original=json.loads((source/'manifest.json').read_text('utf-8'))
    try:
        require_equivalent(original,spec)
        index_root.mkdir()
        stored,integrity=copy_snapshot(source,directory)
        _validate_snapshot(directory,stored,stored['fingerprint'])
        manifest=_runtime_manifest(stored,spec,mode='copied_validation_snapshot_no_build')
        service=ReviewService(root=root);service.index_path=index_root
        service._index_manifest=manifest
        stamp=laws.stat();service._source_stamp=(stamp.st_size,stamp.st_mtime_ns)
        service._state={'status':'ready','message':'已验证的既有快照副本，仅查询，不构建。',
            'as_of':spec['as_of'],'indexed_count':stored['indexed_count'],'fingerprint':spec['fingerprint'],
            'build_mode':'copied_validation_snapshot_no_build','built_as_of':stored['as_of']}
        metadata={'source_snapshot':str(source.relative_to(ROOT)),'copy_root':str(root.relative_to(ROOT)),
            'built_as_of':stored['as_of'],'review_as_of':spec['as_of'],'indexed_count':stored['indexed_count'],
            'source_integrity_before':integrity,'no_index_build':True,'original_snapshot_opened_by_chroma':False}
        service.validation_snapshot=metadata
        def no_build(*args,**kwargs):raise RuntimeError('W10 validation forbids index building')
        service.prepare_index=no_build
        original_stop=service.stop_preparation
        def stop():
            original_stop()
            metadata['source_integrity_after']=tree_digest(source)
            metadata['source_unchanged']=metadata['source_integrity_after']==integrity
            try:
                temporary.cleanup();metadata['new_copy_removed']=True
            except OSError as error:
                metadata.update(new_copy_removed=False,copy_cleanup_error_type=type(error).__name__)
            if not metadata['source_unchanged']:raise RuntimeError('Original validation source changed')
        service.stop_preparation=stop
        return service
    except Exception:
        temporary.cleanup()
        raise
