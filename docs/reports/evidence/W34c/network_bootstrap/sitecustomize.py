import json,os,sys
def _w34c_network_guard(event,args):
    host=args[1][0] if event=='socket.connect' and isinstance(args[1],tuple) else args[0] if event=='socket.getaddrinfo' else None
    if isinstance(host,bytes):host=host.decode('ascii',errors='replace')
    if host is not None and host not in {'127.0.0.1','localhost','::1'}:
        path=os.environ.get('W34c_NETWORK_LOG')
        if path:
            descriptor=os.open(path,os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o600)
            try:os.write(descriptor,(json.dumps({'event':event,'host':str(host),'blocked':True})+'\n').encode())
            finally:os.close(descriptor)
        raise RuntimeError('W34c evaluation forbids external network')
sys.addaudithook(_w34c_network_guard)
