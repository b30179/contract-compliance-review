import json, os, socket, sys
_allowed = {'127.0.0.1', 'localhost', '::1'}
def _w32_guard(event, args):
    host = None
    if event == 'socket.connect' and isinstance(args[1], tuple):
        host = args[1][0]
    elif event == 'socket.getaddrinfo':
        host = args[0]
    if host is not None and host not in _allowed:
        path = os.environ.get('W32_CORRECTION_OFFLINE_LOG')
        if path:
            data = (json.dumps({'event': event, 'host': str(host), 'blocked': True}) + '\n').encode('utf-8')
            descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try: os.write(descriptor, data)
            finally: os.close(descriptor)
        raise RuntimeError('W32 baseline correction forbids external network')
sys.addaudithook(_w32_guard)
