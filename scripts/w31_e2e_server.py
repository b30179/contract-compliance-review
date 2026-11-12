"""Only the W31 isolated harness: fixed review date and cloned candidate snapshot."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import sys
import threading
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def local_network_only():
    original_connect = socket.socket.connect
    original_dns = socket.getaddrinfo
    def connect(sock, address):
        if not isinstance(address, tuple) or address[0] not in {'127.0.0.1', 'localhost', '::1'}:
            raise RuntimeError('W31 only permits loopback network connections')
        return original_connect(sock, address)
    def dns(host, *args, **kwargs):
        if host not in {'127.0.0.1', 'localhost', '::1', None}:
            raise RuntimeError('W31 rejects external DNS')
        return original_dns(host, *args, **kwargs)
    socket.socket.connect = connect
    socket.getaddrinfo = dns
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', ANONYMIZED_TELEMETRY='False', GRADIO_ANALYTICS_ENABLED='False')
    for key in tuple(os.environ):
        if key.upper() in {'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'}:
            os.environ.pop(key)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace', type=Path, required=True)
    p.add_argument('--port', type=int, required=True)
    p.add_argument('--evidence', type=Path, required=True)
    args = p.parse_args(argv)
    workspace = args.workspace.resolve()
    if not workspace.is_relative_to(ROOT / '.runtime/w31') or args.port == 3306:
        p.error('owned W31 workspace and non-primary port required')
    local_network_only()
    from src.runtime import configure_runtime
    configure_runtime()
    # Both existing entry modules configure their global runtime at import time.
    # Finish those imports before setting this harness's narrower upload root.
    import src.api.app
    import src.ui.app
    for key, name in [('TEMP', 'tmp'), ('TMP', 'tmp'), ('GRADIO_TEMP_DIR', 'gradio')]:
        directory = workspace / name
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(directory)
    tempfile.tempdir = str(workspace / 'tmp')
    from src.services.review import ReviewService
    from src.persistence import Database
    from src.api.workspace import create_workspace_app
    from scripts import w28_retrieval_gate as gate
    from scripts.w31_ranking_bench import LAWS, INDEXES, CMAP
    from src.rag.index import ranking_policy
    from src.rag.resources import peak_memory
    import uvicorn
    database = Database.from_environment()
    if database.health()['status'] != 'ready':
        raise RuntimeError('isolated MySQL not ready')
    workers = []
    try:
        # Only this process's review-date provider is historical; authentication stays real-time.
        with patch('src.services.review._today', return_value=gate.AS_OF), \
                gate.read_only_retriever(LAWS, INDEXES, gate.AS_OF) as (verified, index):
            service = ReviewService(workspace)
            service.laws_path = LAWS
            service.index_path = Path(verified.manifest['index_directory']).parent
            service._index_manifest = dict(verified.manifest)
            stat = LAWS.stat()
            service._source_stamp = stat.st_size, stat.st_mtime_ns
            service._state = {'status': 'ready', 'as_of': gate.AS_OF, 'message': '隔离候选快照已校验',
                             'indexed_count': index['indexed_count'], 'fingerprint': index['fingerprint'], 'build_mode': 'reused'}
            app = create_workspace_app(service, database=database, prepare=False, citation_map_path=CMAP)
            uploads = {route.path: str(route.app.uploaded_file_dir) for route in app.routes
                       if hasattr(getattr(route, 'app', None), 'uploaded_file_dir')}
            if not uploads or any(not Path(path).resolve().is_relative_to(workspace) for path in uploads.values()):
                raise RuntimeError('Gradio upload caches must stay inside this isolated service root')
            gate.atomic_json(args.evidence / 'server_configuration.json', {'workspace': str(workspace),
                'upload_directories': uploads, 'as_of': gate.AS_OF, 'ranking': 'prior_law',
                'laws_sha256': gate.digest(LAWS), 'index': index})
            config = uvicorn.Config(app, host='127.0.0.1', port=args.port, access_log=True, log_level='info')
            server = uvicorn.Server(config)
            stopped = threading.Event()
            def watch_stop():
                while not stopped.wait(0.2):
                    if (workspace / 'server-stop.request').is_file():
                        server.should_exit = True
                        return
            monitor = threading.Thread(target=watch_stop, daemon=True)
            monitor.start()
            with ranking_policy('prior_law') as workers:
                try:
                    server.run()
                finally:
                    stopped.set()
                    monitor.join(timeout=2)
    finally:
        gate.atomic_json(args.evidence / 'server_memory.json', {'peak_memory': peak_memory(), 'worker_profiles': workers,
            'as_of': gate.AS_OF, 'scope': 'real uvicorn + Gradio + rule graph; isolated MySQL, snapshot copy; default policy unchanged',
            'network': 'loopback-only connect and DNS guard; browser separately blocks all remote resources'})
        database.dispose()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
