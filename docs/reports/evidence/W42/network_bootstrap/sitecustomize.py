import json,os,sys
def _w37_network_guard(event,args):
    host=args[1][0] if event=='socket.connect' and isinstance(args[1],tuple) else args[0] if event=='socket.getaddrinfo' else None
    if isinstance(host,bytes):host=host.decode('ascii',errors='replace')
    if host is not None and host not in {'127.0.0.1','localhost','::1'}:
        path=os.environ.get('W40_NETWORK_LOG')
        if path:
            descriptor=os.open(path,os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o600)
            try:os.write(descriptor,(json.dumps({'event':event,'host':str(host),'blocked':True})+'\n').encode())
            finally:os.close(descriptor)
        raise RuntimeError('W40 evaluation forbids external network')
sys.addaudithook(_w37_network_guard)
from pathlib import Path
import sys

_original = Path(os.environ['W40_ORIGINAL_ROOT']).resolve()
_readonly = [_original/'data',_original/'.runtime'] + [
    _original/'docs/reports/evidence'/name for name in ('W32','W33','W34c','W35','W36','W37')]


def _protected(value):
    if not isinstance(value,(str,bytes,os.PathLike)):
        return False
    value=os.fsdecode(value)
    if value.startswith('file:'):
        value=value[5:].split('?',1)[0]
    try:
        path=Path(value).resolve()
        if path.is_relative_to(_original/'.runtime/w42'):return False
        return any(path.is_relative_to(root) for root in _readonly)
    except (OSError,ValueError):
        return False


def _deny_original_write(event,args):
    bad=False
    if event=='open':
        name,mode,flags=args
        writing=(isinstance(mode,str) and any(ch in mode for ch in 'wax+')) or bool(flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
        bad=writing and _protected(name)
    elif event in ('os.remove','os.unlink','os.rmdir','os.mkdir','shutil.rmtree'):
        bad=bool(args) and _protected(args[0])
    elif event in ('os.rename','os.replace'):
        bad=any(_protected(value) for value in args[:2])
    elif event=='sqlite3.connect' and args:
        value=os.fsdecode(args[0])
        bad=_protected(value) and not ('mode=ro' in value)
    if bad:
        with open(os.environ['W40_WRITE_LOG'],'a',encoding='utf-8') as log:
            log.write(json.dumps({'event':event,'blocked_original_write':True})+'\n')
        raise PermissionError('W40 forbids writes to original data, runtime and frozen evidence')


sys.addaudithook(_deny_original_write)

def _deny_actual_env_read(event,args):
    if event=='open' and args and isinstance(args[0],(str,bytes,os.PathLike)):
        if Path(os.fsdecode(args[0])).resolve()==_original/'.env':
            raise PermissionError('W42 forbids opening the original .env')
sys.addaudithook(_deny_actual_env_read)

_readonly.extend([_original/'src',_original/'scripts',_original/'tests',_original/'docs/reports/evidence/W40',_original/'docs/reports/evidence/W41'])
