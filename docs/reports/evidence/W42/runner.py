"""Offline, bounded Windows background verification for W42 verification."""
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

ROOT=Path(__file__).resolve().parents[4]
BASE=ROOT/'docs/reports/evidence/W42'

def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for part in iter(lambda:stream.read(1024*1024),b''):h.update(part)
    return h.hexdigest()

def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def read(path):return json.loads(path.read_text(encoding='utf-8'))

def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').strip()

def source_hashes(root):return {p.relative_to(root).as_posix():digest(p) for p in sorted((root/'src').rglob('*.py'))}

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
    raise ValueError('initial snapshot is archival; use scripts/w42_prepare_validation.py')

def job(out,args,cwd):
    before=source_hashes(cwd);network=out/'network.jsonl';network.write_text('',encoding='utf-8')
    env={k:os.environ[k] for k in ('PATH','SystemRoot','WINDIR','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','PROGRAMFILES','COMSPEC','PATHEXT') if k in os.environ}
    env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',GRADIO_ANALYTICS_ENABLED='False',
        HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',ANONYMIZED_TELEMETRY='False',
        PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',CONTRACT_REVIEW_LLM_ENABLED='0',CONTRACT_REVIEW_SMTP_ENABLED='0',
        PYTHONPATH=str(BASE/'network_bootstrap')+os.pathsep+str(cwd),W40_NETWORK_LOG=str(network),W40_ORIGINAL_ROOT=str(ROOT),W40_WRITE_LOG=str(out/'writes.jsonl'))
    command=[sys.executable,'-B',*args];began=time.perf_counter();peaks={};stopped=None
    with (out/'stdout.log').open('xb') as stream:
        process=subprocess.Popen(command,cwd=cwd,env=env,stdout=stream,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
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
    after=source_hashes(cwd);data=(out/'stdout.log').read_bytes()
    result={'command':command,'exit_code':exit_code,'seconds':round(time.perf_counter()-began,3),
        'head':git('rev-parse','HEAD'),'source_root':str(cwd),'stdout_sha256':sha256(data).hexdigest(),'sources_before':before,'sources_after':after,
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
    p.add_argument('--out',type=Path);p.add_argument('--cwd',type=Path,default=ROOT);p.add_argument('command',nargs=argparse.REMAINDER);a=p.parse_args()
    if a.action=='bootstrap':bootstrap();return 0
    out=a.out.resolve();cwd=a.cwd.resolve()
    if not (out.is_relative_to(BASE) or out.is_relative_to(ROOT/'.runtime/w42')):p.error('W42 evidence or new runtime path required')
    args=a.command[1:] if a.command[:1]==['--'] else a.command
    if args[:2]==['-m','pytest'] and cwd==ROOT:p.error('pytest requires the external verification copy')
    if a.action=='launch':
        if out.exists():p.error('fresh job directory required')
        out.mkdir(parents=True)
        command=[sys.executable,'-B',str(Path(__file__).resolve()),'--out',str(out),'--cwd',str(cwd),'job','--',*args]
        nohup=find_nohup()
        if nohup:command=[nohup,*command]
        with (out/'supervisor.log').open('xb') as stream:
            process=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
                creationflags=subprocess.DETACHED_PROCESS|subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_BREAKAWAY_FROM_JOB)
        save(out/'launch.json',{'pid':process.pid,'command':command,'nohup':nohup,
            'background_method':'nohup' if nohup else 'Windows detached process, breakaway from console job'})
        print(json.dumps({'pid':process.pid,'nohup':nohup,'out':out.relative_to(ROOT).as_posix()}));return 0
    if a.action=='job':return job(out,args,cwd)
    path=out/'command.json'
    if path.is_file():print(json.dumps({k:v for k,v in read(path).items() if k not in ('sources_before','sources_after')},ensure_ascii=False))
    else:
        print('running')
        path=out/'stdout.log'
        if path.is_file():print(path.read_text(encoding='utf-8',errors='replace')[-1000:])
    return 0

if __name__=='__main__':raise SystemExit(main())
