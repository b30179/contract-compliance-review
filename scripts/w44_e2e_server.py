"""Start the real workspace on the owned W44 MySQL instance and the r5 copy."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.w16_delivery_walkthrough import verify_mysql_identity
from scripts.w31_e2e_server import local_network_only


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()
    db_port = int(os.environ["CONTRACT_REVIEW_DB_PORT"])
    datadir = Path(os.environ["W44_OWNED_MYSQL_DATADIR"]).resolve()
    if (ROOT == original or ROOT.is_relative_to(original) or (ROOT / ".env").exists()
            or not workspace.is_relative_to(ROOT / ".runtime/w31")
            or datadir.is_relative_to(original) or not datadir.is_relative_to(ROOT.parent)
            or {args.port, db_port} & {0, 3306} or args.port == db_port):
        parser.error("external workspace, owned datadir and two non-primary ports required")

    local_network_only()
    from sqlalchemy import URL
    import uvicorn
    import src.api.app
    import src.ui.app
    from src.api.workspace import create_workspace_app
    from src.persistence import Database
    from src.rag.index import ranking_policy
    from src.rag.resources import peak_memory
    from src.services.review import ReviewService
    from scripts import w28_retrieval_gate as gate
    from scripts.w31_ranking_bench import CMAP, INDEXES, LAWS

    for key, name in (("TEMP", "tmp"), ("TMP", "tmp"), ("GRADIO_TEMP_DIR", "gradio")):
        directory = workspace / name
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(directory)
    tempfile.tempdir = str(workspace / "tmp")

    database = Database.for_mysql_isolated(URL.create(
        "mysql+pymysql", username="root", password=os.environ["CONTRACT_REVIEW_DB_PASSWORD"],
        host="127.0.0.1", port=db_port, database=os.environ["CONTRACT_REVIEW_DB_NAME"],
    ))
    workers = []
    try:
        with database.engine.connect() as connection:
            actual = connection.exec_driver_sql("SELECT @@datadir, @@port, DATABASE()").one()
            verify_mysql_identity(actual, datadir, db_port)
            if actual[2] != os.environ["CONTRACT_REVIEW_DB_NAME"]:
                raise RuntimeError("unexpected active MySQL schema")
        if database.health()["status"] != "ready":
            raise RuntimeError("owned isolated MySQL not ready")
        # Select the matching review date for the existing index. Account
        # authentication still uses the real clock, and all writes are real MySQL.
        with patch("src.services.review._today", return_value=gate.AS_OF), \
                gate.read_only_retriever(LAWS, INDEXES, gate.AS_OF) as (verified, index):
            service = ReviewService(workspace)
            service.laws_path = LAWS
            service.index_path = Path(verified.manifest["index_directory"]).parent
            service._index_manifest = dict(verified.manifest)
            stat = LAWS.stat()
            service._source_stamp = stat.st_size, stat.st_mtime_ns
            service._state = {
                "status": "ready", "as_of": gate.AS_OF, "message": "隔离候选快照已校验",
                "indexed_count": index["indexed_count"], "fingerprint": index["fingerprint"], "build_mode": "reused",
            }
            app = create_workspace_app(service, database=database, prepare=False, citation_map_path=CMAP)
            uploads = {route.path: str(route.app.uploaded_file_dir) for route in app.routes
                       if hasattr(getattr(route, "app", None), "uploaded_file_dir")}
            if not uploads or any(not Path(path).resolve().is_relative_to(workspace) for path in uploads.values()):
                raise RuntimeError("upload cache escapes the isolated workspace")
            gate.atomic_json(args.evidence / "server_configuration.json", {
                "workspace": str(workspace), "upload_directories": uploads,
                "db": {"driver": "mysql+pymysql", "host": "127.0.0.1", "port": db_port,
                       "name": actual[2], "datadir": str(datadir)},
                "as_of": gate.AS_OF, "ranking": "prior_law", "laws_sha256": gate.digest(LAWS),
                "index": index, "index_provenance": "existing r5 physical copy; no rebuild",
            })
            config = uvicorn.Config(app, host="127.0.0.1", port=args.port, access_log=True, log_level="info")
            server = uvicorn.Server(config)
            stopped = threading.Event()

            def watch_stop():
                while not stopped.wait(0.2):
                    if (workspace / "server-stop.request").is_file():
                        server.should_exit = True
                        return

            monitor = threading.Thread(target=watch_stop, daemon=True)
            monitor.start()
            with ranking_policy("prior_law") as workers:
                try:
                    server.run()
                finally:
                    stopped.set()
                    monitor.join(timeout=2)
    finally:
        gate.atomic_json(args.evidence / "server_memory.json", {
            "peak_memory": peak_memory(), "worker_profiles": workers,
            "scope": "real uvicorn and workspace with loopback-only guard",
        })
        database.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
