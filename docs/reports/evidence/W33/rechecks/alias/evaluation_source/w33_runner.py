"""Offline, bounded Windows background verification for W33 ranking work."""
from __future__ import annotations
import argparse
import ctypes
from ctypes import wintypes as W
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'docs/reports/evidence/W33'

def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for part in iter(lambda:stream.read(1024*1024),b''):h.update(part)
    return h.hexdigest()

def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def read(path):return json.loads(path.read_text(encoding='utf-8'))

def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').strip()

def source_hashes():return {p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src').rglob('*.py'))}

class MemoryStatus(ctypes.Structure):
    _fields_=[('length',W.DWORD),('load',W.DWORD)]+[(n,ctypes.c_ulonglong) for n in (
        'total','available','page_total','page_available','virtual_total','virtual_available','extended')]

class Counters(ctypes.Structure):
    _fields_=[('cb',W.DWORD),('faults',W.DWORD)]+[(n,ctypes.c_size_t) for n in (
        'peak_ws','ws','peak_paged','paged','peak_nonpaged','nonpaged','commit','peak_commit','private')]

class ProcessEntry(ctypes.Structure):
    _fields_=[('size',W.DWORD),('usage',W.DWORD),('pid',W.DWORD),('heap',ctypes.c_size_t),
        ('module',W.DWORD),('threads',W.DWORD),('parent',W.DWORD),('priority',W.LONG),
        ('flags',W.DWORD),('exe',W.WCHAR*260)]

kernel=ctypes.windll.kernel32
kernel.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];kernel.OpenProcess.restype=W.HANDLE
kernel.CloseHandle.argtypes=[W.HANDLE]
kernel.CreateToolhelp32Snapshot.argtypes=[W.DWORD,W.DWORD];kernel.CreateToolhelp32Snapshot.restype=W.HANDLE
kernel.Process32FirstW.argtypes=[W.HANDLE,ctypes.POINTER(ProcessEntry)]
kernel.Process32NextW.argtypes=[W.HANDLE,ctypes.POINTER(ProcessEntry)]
ctypes.windll.psapi.GetProcessMemoryInfo.argtypes=[W.HANDLE,ctypes.POINTER(Counters),W.DWORD]

def available_memory():
    value=MemoryStatus();value.length=ctypes.sizeof(value)
    if not kernel.GlobalMemoryStatusEx(ctypes.byref(value)):raise ctypes.WinError()
    return {'total_bytes':value.total,'available_bytes':value.available,'load_percent':value.load}

def process_tree(parent):
    handle=kernel.CreateToolhelp32Snapshot(2,0)
    if handle==ctypes.c_void_p(-1).value:return {parent}
    entry=ProcessEntry();entry.size=ctypes.sizeof(entry);parents={}
    try:
        more=kernel.Process32FirstW(handle,ctypes.byref(entry))
        while more:
            parents[entry.pid]=entry.parent
            more=kernel.Process32NextW(handle,ctypes.byref(entry))
    finally:kernel.CloseHandle(handle)
    found={parent}
    while True:
        more={pid for pid,owner in parents.items() if owner in found}
        if more<=found:return found
        found|=more

def process_memory(pid):
    handle=kernel.OpenProcess(0x410,False,pid)
    if not handle:return None
    value=Counters();value.cb=ctypes.sizeof(value)
    try:
        if not ctypes.windll.psapi.GetProcessMemoryInfo(handle,ctypes.byref(value),value.cb):return None
        return {'pid':pid,'peak_working_set_bytes':value.peak_ws,'peak_commit_bytes':value.peak_commit}
    finally:kernel.CloseHandle(handle)

def find_nohup():
    candidates=[shutil.which('nohup')]
    executable=shutil.which('git')
    if executable:
        candidates.extend(str(p/'usr/bin/nohup.exe') for p in Path(executable).resolve().parents)
    return next((p for p in candidates if p and Path(p).is_file()),None)

def bootstrap():
    if BASE.exists():raise ValueError('W33 evidence already exists')
    expected=read(ROOT/'docs/reports/evidence/W32/start.json')
    protected={p:digest(ROOT/p) for p in expected['protected']}
    if protected!=expected['protected']:raise ValueError('W32 protected baseline drift')
    existing={}
    for folder in ('docs/reports/evidence/W31','docs/reports/evidence/W32','tests'):
        existing.update({p.relative_to(ROOT).as_posix():digest(p) for p in (ROOT/folder).rglob('*') if p.is_file()})
    for name in ('src/agents/compliance_checker.py','src/services/advisory_policy.py','src/services/direction.py',
        'scripts/w13_verify_numbers.py','scripts/_daily_catchup.py','README.md','docs/runtime.md',
        'docs/reports/W32_report.md','.env','requirements.txt','.gitattributes'):
        p=ROOT/name
        if p.is_file():existing[name]=digest(p)
    for p in (ROOT/'docs/reports').glob('W31*.md'):existing[p.relative_to(ROOT).as_posix()]=digest(p)
    for folder in (ROOT,*ROOT.parents):
        p=folder/'AGENTS.md'
        if p.is_file():print(p.read_text(encoding='utf-8'))
    BASE.mkdir(parents=True)
    (BASE/'.gitattributes').write_text('** -text -whitespace\n',encoding='utf-8',newline='\n')
    (BASE/'network_bootstrap').mkdir()
    (BASE/'network_bootstrap/sitecustomize.py').write_text('''import json,os,sys
def _w33_network_guard(event,args):
    host=args[1][0] if event=='socket.connect' and isinstance(args[1],tuple) else args[0] if event=='socket.getaddrinfo' else None
    if isinstance(host,bytes):host=host.decode('ascii',errors='replace')
    if host is not None and host not in {'127.0.0.1','localhost','::1'}:
        path=os.environ.get('W33_NETWORK_LOG')
        if path:
            descriptor=os.open(path,os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o600)
            try:os.write(descriptor,(json.dumps({'event':event,'host':str(host),'blocked':True})+'\\n').encode())
            finally:os.close(descriptor)
        raise RuntimeError('W33 evaluation forbids external network')
sys.addaudithook(_w33_network_guard)
''',encoding='utf-8',newline='\n')
    save(BASE/'start.json',{'head':git('rev-parse','HEAD'),'branch':git('branch','--show-current'),
        'instruction_sha256':digest(ROOT/'docs/plans/毕设-W33-Codex-开工指令-2026-11-13.md'),
        'status':git('-c','core.quotePath=false','status','--short').splitlines(),
        'sources_before':source_hashes(),'protected_240':protected,'frozen_files':existing,
        'approved_exception':'owner confirmed necessary sorting files only; other protected files unchanged; use main',
        'memory':available_memory(),'nohup':find_nohup(),'python':sys.version,
        'time':datetime.now(timezone(timedelta(hours=8))).isoformat()})
    print(json.dumps({'protected_240':len(protected),'frozen_files':len(existing),'memory':available_memory(),'nohup':find_nohup()}))

def job(out,args):
    before=source_hashes();network=out/'network.jsonl';network.write_text('',encoding='utf-8')
    env={k:v for k,v in os.environ.items() if not k.startswith('CONTRACT_REVIEW_')}
    env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',GRADIO_ANALYTICS_ENABLED='False',
        HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',ANONYMIZED_TELEMETRY='False',
        PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',CONTRACT_REVIEW_LLM_ENABLED='0',CONTRACT_REVIEW_SMTP_ENABLED='0',
        PYTHONPATH=str(BASE/'network_bootstrap')+os.pathsep+str(ROOT),W33_NETWORK_LOG=str(network))
    command=[sys.executable,'-B',*args];began=time.perf_counter();peaks={};stopped=None
    with (out/'stdout.log').open('xb') as stream:
        process=subprocess.Popen(command,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
        save(out/'running.json',{'pid':process.pid,'command':command,'memory_at_start':available_memory()})
        min_available=available_memory()['available_bytes']
        while process.poll() is None:
            for pid in process_tree(process.pid):
                value=process_memory(pid)
                if value:peaks[pid]=value
            mem=available_memory();min_available=min(min_available,mem['available_bytes'])
            if any(p['peak_working_set_bytes']>=1_280_000_000 for p in peaks.values()) or mem['available_bytes']<700_000_000:
                stopped='memory safety threshold'
                subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True)
                break
            time.sleep(1)
        exit_code=process.wait()
    after=source_hashes();data=(out/'stdout.log').read_bytes()
    result={'command':command,'exit_code':exit_code,'seconds':round(time.perf_counter()-began,3),
        'head':git('rev-parse','HEAD'),'stdout_sha256':sha256(data).hexdigest(),'sources_before':before,'sources_after':after,
        'sources_unchanged':before==after,'process_lifetime_peaks':list(peaks.values()),'minimum_available_bytes':min_available,
        'memory_method':'Windows GetProcessMemoryInfo OS peaks per supervised process; sampled descendants; not summed',
        'memory_stop':stopped,'external_requests':0,'provider_response_calls':0,
        'blocked_external_attempts':len(network.read_text(encoding='utf-8').splitlines())}
    if args[:3]==['-m','pytest','-q']:
        lines=data.decode('utf-8',errors='replace').splitlines()
        summary=next((line.strip() for line in reversed(lines) if re.search(r'\d+ passed.* in [\d.]+s',line)),'')
        counts={}
        for key,suffix in {'passed':'passed','subtests':'subtests? passed','failed':'failed','errors':'errors?',
                           'skipped':'skipped','xfail':'xfailed','xpass':'xpassed'}.items():
            match=re.search(rf'(\d+) {suffix}',summary);counts[key]=int(match[1]) if match else 0
        result.update(pytest_summary=summary,pytest=counts)
    result['accepted']=exit_code==0 and before==after and stopped is None
    save(out/'command.json',result)
    print(json.dumps({k:result[k] for k in ('exit_code','seconds','accepted','memory_stop','blocked_external_attempts')}))
    return 0 if result['accepted'] else 1

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['bootstrap','launch','job','status'])
    p.add_argument('--out',type=Path);p.add_argument('command',nargs=argparse.REMAINDER);a=p.parse_args()
    if a.action=='bootstrap':bootstrap();return 0
    out=a.out.resolve()
    if not out.is_relative_to(BASE):p.error('W33 evidence path required')
    args=a.command[1:] if a.command[:1]==['--'] else a.command
    if a.action=='launch':
        if out.exists():p.error('fresh job directory required')
        out.mkdir(parents=True)
        command=[sys.executable,'-B',str(Path(__file__).resolve()),'--out',str(out),'job','--',*args]
        nohup=find_nohup()
        if nohup:command=[nohup,*command]
        with (out/'supervisor.log').open('xb') as stream:
            process=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
                creationflags=subprocess.DETACHED_PROCESS|subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_BREAKAWAY_FROM_JOB)
        save(out/'launch.json',{'pid':process.pid,'command':command,'nohup':nohup,
            'background_method':'nohup' if nohup else 'Windows detached process, breakaway from console job'})
        print(json.dumps({'pid':process.pid,'nohup':nohup,'out':out.relative_to(ROOT).as_posix()}));return 0
    if a.action=='job':return job(out,args)
    path=out/'command.json'
    if path.is_file():print(json.dumps({k:v for k,v in read(path).items() if k not in ('sources_before','sources_after')},ensure_ascii=False))
    else:
        print('running')
        path=out/'stdout.log'
        if path.is_file():print(path.read_text(encoding='utf-8',errors='replace')[-1000:])
    return 0

if __name__=='__main__':raise SystemExit(main())
