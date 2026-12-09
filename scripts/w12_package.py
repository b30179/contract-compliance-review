"""Local full-history/source/document delivery. Explicit files, no data/runtime crawl."""
from __future__ import annotations
import argparse,hashlib,json,os,re,subprocess,sys,tempfile,zipfile
from datetime import datetime,timedelta,timezone
from pathlib import Path,PurePosixPath
ROOT=Path(__file__).resolve().parents[1]
MATERIALS=[
    {'role':'thesis_draft_chapter2','path':'D:/Yuki/projects/毕设-说明书-第2章-绪论-初稿-2026-11-05.md'},
    {'role':'thesis_draft_chapter4','path':'D:/Yuki/projects/毕设-说明书-第4章-系统设计-初稿-2026-11-05.md'},
    {'role':'opening_docx','path':'D:/ZM/毕设模板与规范/开题','pattern':'开题报告-*-基于多Agent协作的合同合规审查系统.docx'},
    {'role':'opening_pdf','path':'D:/ZM/毕设模板与规范/开题','pattern':'开题报告-*-基于多Agent协作的合同合规审查系统.pdf'},
    {'role':'official_topic','path':'D:/ZM/毕设模板与规范/题目-基于多Agent协作的合同合规审查系统.docx'},
]

def git(root,*args):
    p=subprocess.run(['git','-C',str(root),*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if p.returncode:raise RuntimeError(p.stderr.decode('utf-8',errors='replace'))
    return p.stdout

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as s:
        for chunk in iter(lambda:s.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def safe_name(name):
    p=PurePosixPath(name)
    return bool(name) and not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name

def allowed(name):
    if not safe_name(name):return False
    p=PurePosixPath(name)
    if any(x in p.parts for x in ('.git','.venv','.runtime','__pycache__','node_modules')):return False
    if name.startswith(('data/indexes/','data/reviews/','data/raw/','data/processed/','data/scanned/','docs/plans/')):return False
    if p.name.startswith('.env') or p.suffix.lower() in ('.pyc','.pyo','.key','.pem','.pfx'):return False
    if 'w12_version_human_review.csv' in name:return False
    if re.search(r'(^|/)(Dockerfile[^/]*|docker-compose[^/]*|compose\.ya?ml)$',name,re.I):return False
    return (name.startswith(('src/','tests/','scripts/','docs/reports/','docs/design/','data/eval/','项目文件/研究资料/')) or
            name in ('README.md','requirements.txt','requirements-ocr.txt','start.bat','pytest.ini','.gitattributes','.gitignore',
                     'data/README.md','docs/runtime.md','docs/ocr_runtime.md','docs/data_schema.md','docs/交付运行手册.md','项目文件/README.md','项目文件/交付规划.md'))

def collect(root,materials):
    items=[]
    for raw in git(root,'ls-files','-z').split(b'\0'):
        if not raw:continue
        name=raw.decode('utf-8')
        if not allowed(name):continue  # Filter BEFORE any filesystem stat/open.
        p=root/name
        if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):raise ValueError('Snapshot symlink escape: '+name)
        if not p.is_file():raise ValueError('Tracked source missing: '+name)
        items.append(('snapshot/'+name,p,'git-tracked worktree: '+name))
    for m in materials:
        role=m['role'];p=Path(m['path'])
        if 'pattern' in m:
            matches = sorted(p.glob(m['pattern']))
            if len(matches) != 1:
                raise ValueError(f'Expected one local file for {role}; specify it with --materials')
            p = matches[0]
        if not re.fullmatch(r'[A-Za-z0-9_-]+',role) or p.is_symlink() or not p.is_file():raise ValueError('Missing/invalid explicitly selected material: '+str(p))
        name='materials/'+role+'/'+p.name
        if not safe_name(name):raise ValueError('Unsafe material archive name')
        items.append((name,p,'explicit material: '+str(p.resolve())))
    if len({i[0] for i in items})!=len(items):raise ValueError('Duplicate archive entry')
    return sorted(items,key=lambda x:x[0])

def bundle_verify(path):
    # An empty repository cannot satisfy prerequisites: exit0 proves standalone history.
    with tempfile.TemporaryDirectory(prefix='w12-bundle-verify-') as d:
        repo=Path(d);assert repo.resolve().parent==Path(tempfile.gettempdir()).resolve()
        git(repo,'init','--quiet')
        p=subprocess.run(['git','-C',str(repo),'bundle','verify',str(path.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        output=p.stdout.decode('utf-8',errors='replace').replace('\r\n','\n')
        if p.returncode:raise ValueError('Full-history bundle verification failed: '+output)
        return output

def verify_delivery(out):
    receipt=json.loads((out/'PACKAGE_RECEIPT.json').read_text('utf-8'))
    for name,expected in receipt['external_sha256'].items():
        if not safe_name(name) or sha(out/name)!=expected:raise ValueError('External checksum mismatch: '+name)
    manifest=json.loads((out/'FILE_MANIFEST.json').read_text('utf-8'));expected={r['file']:r for r in manifest['files']}
    with zipfile.ZipFile(out/receipt['zip_name']) as z:
        members=z.infolist();names=[i.filename for i in members]
        if len(names)!=len(set(names)) or any(not safe_name(n) for n in names):raise ValueError('Unsafe or duplicate ZIP names')
        if set(names)!=set(expected)|{'FILE_MANIFEST.json','DELIVERY_CHECKLIST.md'}:raise ValueError('ZIP member inventory mismatch')
        for name,row in expected.items():
            h=hashlib.sha256();size=0
            with z.open(name) as s:
                for chunk in iter(lambda:s.read(1024*1024),b''):h.update(chunk);size+=len(chunk)
            if (size,h.hexdigest())!=(row['bytes'],row['sha256']):raise ValueError('Payload checksum mismatch: '+name)
        for name in ('FILE_MANIFEST.json','DELIVERY_CHECKLIST.md'):
            if hashlib.sha256(z.read(name)).hexdigest()!=receipt['external_sha256'][name]:raise ValueError('Metadata checksum mismatch')
        actual_bytes=sum(i.file_size for i in members)
    if len(members)!=receipt['archive_member_count'] or actual_bytes!=receipt['archive_uncompressed_bytes']:raise ValueError('ZIP totals mismatch')
    if sum(r['bytes'] for r in expected.values())!=receipt['payload_bytes'] or len(expected)!=receipt['payload_file_count']:raise ValueError('Payload totals mismatch')
    if (out/receipt['zip_name']).stat().st_size!=receipt['zip_bytes']:raise ValueError('ZIP byte count mismatch')
    return dict(ok=True,payload_files=len(expected),archive_members=len(members),archive_uncompressed_bytes=actual_bytes,
                zip_bytes=receipt['zip_bytes'],sha256_verified=len(expected)+len(receipt['external_sha256']),
                bundle_verify_output=bundle_verify(out/receipt['bundle_name']))

def build(root,out,materials,date):
    if git(root,'status','--porcelain'):raise ValueError('Require a clean committed snapshot before delivery')
    archive_date=datetime.strptime(date,'%Y%m%d')
    head=git(root,'rev-parse','HEAD').decode().strip();items=collect(root,materials)
    out.mkdir(parents=True,exist_ok=False)
    project_refs=git(root,'for-each-ref','--format=%(refname)','refs/heads','refs/tags').decode('utf-8').splitlines()
    bundle=out/f'W12_{date}_{head[:7]}.bundle';git(root,'bundle','create',str(bundle.resolve()),*project_refs,'HEAD')
    verification=bundle_verify(bundle);items.append(('history/'+bundle.name,bundle,'git bundle: all project branches/tags and HEAD, complete ancestors; HEAD '+head))
    archive=out/f'W12_{date}_{head[:7]}_delivery.zip';entries=[]
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,path,source in sorted(items,key=lambda x:x[0]):
            before=path.stat();h=hashlib.sha256();size=0
            info=zipfile.ZipInfo(name,date_time=(archive_date.year,archive_date.month,archive_date.day,0,0,0));info.compress_type=zipfile.ZIP_STORED if name.startswith('history/') else zipfile.ZIP_DEFLATED
            with path.open('rb') as s,z.open(info,'w',force_zip64=True) as target:
                for chunk in iter(lambda:s.read(1024*1024),b''):target.write(chunk);h.update(chunk);size+=len(chunk)
            after=path.stat()
            if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('Source changed while packaging: '+source)
            entries.append(dict(file=name,source=source,verification='SHA256 of ZIP member bytes',bytes=size,sha256=h.hexdigest()))
        manifest=dict(head=head,history='all project branch/tag ancestors and HEAD, verified in empty repository; Codex internal snapshot refs excluded',files=entries)
        meta=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        lines=['# DELIVERY_CHECKLIST','',f'冻结HEAD：{head}。完整历史bundle；源码、所有已跟踪reports/evidence、两章现有草稿、开题DOCX/PDF、官方题目与本机运行手册。',
            '','说明书为现有章节草稿，不是定稿。草稿旧表数/端点/页面数字须对照W12资产校准；未替作者修改原文。',
            '运行仍需按手册配置合法数据、离线模型、依赖与本机数据库；生产索引/模型/主venv/业务记录/密钥/无开放授权扫描PDF不入源码快照。',
            '全历史bundle保留项目分支/标签与HEAD的全部祖先，排除软件内部快照引用；源码白名单只针对当前快照，不改写旧历史。',
            '','以下每个payload文件均有来源、校验方式和SHA。清单与manifest不能包含自身SHA：由包外PACKAGE_RECEIPT.json校验两份元数据及ZIP/bundle整体。回执不声明自哈希。',
            '','| 文件 | 来源 | 校验方式 | 字节 | SHA256 |','| --- | --- | --- | ---: | --- |']
        lines += ['| '+r['file']+' | '+r['source'].replace('|','/')+' | '+r['verification']+' | '+str(r['bytes'])+' | '+r['sha256']+' |' for r in entries]
        checklist=('\n'.join(lines)+'\n').encode('utf-8')
        for name,blob in [('FILE_MANIFEST.json',meta),('DELIVERY_CHECKLIST.md',checklist)]:z.writestr(name,blob);(out/name).write_bytes(blob)
    if git(root,'rev-parse','HEAD').decode().strip()!=head or git(root,'status','--porcelain'):raise ValueError('Repository changed during delivery; choose fresh output after resolving')
    receipt=dict(head=head,history_refs=project_refs+['HEAD'],payload_timestamp_policy='normalized to supplied date at midnight, not original file timestamps',bundle_name=bundle.name,zip_name=archive.name,payload_file_count=len(entries),payload_bytes=sum(r['bytes'] for r in entries),
                 archive_member_count=len(entries)+2,archive_uncompressed_bytes=sum(r['bytes'] for r in entries)+len(meta)+len(checklist),zip_bytes=archive.stat().st_size,
                 external_sha256={p.name:sha(p) for p in (bundle,archive,out/'FILE_MANIFEST.json',out/'DELIVERY_CHECKLIST.md')},bundle_verify_output=verification)
    (out/'PACKAGE_RECEIPT.json').write_bytes((json.dumps(receipt,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    return verify_delivery(out)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path);p.add_argument('--date',default=datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d'))
    p.add_argument('--materials',type=Path);p.add_argument('--verify',type=Path);p.add_argument('--dry-run',action='store_true');a=p.parse_args()
    if a.verify:print(json.dumps(verify_delivery(a.verify),ensure_ascii=False,indent=2));return 0
    if not re.fullmatch(r'\d{8}',a.date):p.error('Date YYYYMMDD required')
    materials=json.loads(a.materials.read_text('utf-8')) if a.materials else MATERIALS
    if a.dry_run:
        items=collect(ROOT,materials);print(json.dumps({'selected_files':len(items),'bytes':sum(p.stat().st_size for _,p,_ in items),'materials':materials},ensure_ascii=False,indent=2));return 0
    head=git(ROOT,'rev-parse','--short','HEAD').decode().strip();out=a.out or ROOT/'.runtime/delivery'/f'W12_{a.date}_{head}'
    print(json.dumps(build(ROOT,out,materials,a.date),ensure_ascii=False,indent=2));print('DELIVERY_PATH '+str(out))
    return 0
if __name__=='__main__':raise SystemExit(main())
