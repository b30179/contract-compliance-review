"""Isolated law-index preparation; no web server, credentials or model calls."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time


_PUBLISH_RETRY_DELAYS = (0.01, 0.02, 0.04, 0.08, 0.16, 0.32)


def publish(path: Path, result: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    # Windows readers can briefly hold the old status file without delete
    # sharing. Keep atomic replacement (and the last valid status) intact;
    # retry only that transient permission failure, for at most 0.63 seconds.
    for attempt in range(len(_PUBLISH_RETRY_DELAYS) + 1):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == len(_PUBLISH_RETRY_DELAYS):
                raise
            time.sleep(_PUBLISH_RETRY_DELAYS[attempt])


def constrain_resources() -> dict:
    """Bound this worker only; leave the web process and system settings alone."""
    limits = {}
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        process = kernel.GetCurrentProcess()
        process_mask, system_mask = ctypes.c_size_t(), ctypes.c_size_t()
        kernel.GetProcessAffinityMask.argtypes = [ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
        kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        if not kernel.GetProcessAffinityMask(process, ctypes.byref(process_mask), ctypes.byref(system_mask)):
            raise ctypes.WinError(ctypes.get_last_error())
        worker_mask = process_mask.value & -process_mask.value
        if not kernel.SetProcessAffinityMask(process, worker_mask):
            raise ctypes.WinError(ctypes.get_last_error())
        if not kernel.SetPriorityClass(process, 0x00004000):  # BELOW_NORMAL_PRIORITY_CLASS
            raise ctypes.WinError(ctypes.get_last_error())
        limits = {"cpu_affinity_mask": worker_mask, "logical_cpu_limit": 1,
                  "priority": "below_normal"}
    else:
        if hasattr(os, "sched_getaffinity"):
            available = os.sched_getaffinity(0)
            os.sched_setaffinity(0, {min(available)})
            limits["logical_cpu_limit"] = 1
        if hasattr(os, "nice"):
            os.nice(10)
        limits["priority"] = "lower"
    return limits


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--laws", required=True, type=Path)
    parser.add_argument("--index-root", required=True, type=Path)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--result", required=True, type=Path)
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    destination = arguments.result.resolve()
    if not destination.is_relative_to(root) or ".runtime" not in destination.relative_to(root).parts:
        parser.error("索引状态文件必须位于项目内的 .runtime。")
    started = time.perf_counter()
    result = {"status": "failed", "worker_pid": os.getpid(), "as_of": arguments.as_of}
    try:
        controls = constrain_resources()
        result.update(status="preparing", phase="loading_native_libraries", resource_controls=controls)
        publish(arguments.result, result)
        # These imports occur only after the process has its own CPU budget.
        from src.rag.index import LawRetriever, build_index, prepared_snapshot
        before = arguments.laws.stat()
        result["phase"] = "building_index"
        publish(arguments.result, result)
        manifest = build_index(arguments.laws, arguments.index_root, arguments.as_of,
                               max_documents=25_000)
        result["phase"] = "verifying_query"
        publish(arguments.result, result)
        with prepared_snapshot(manifest, arguments.laws, arguments.index_root):
            with LawRetriever(arguments.laws, arguments.index_root, arguments.as_of) as retriever:
                documents = retriever.collection.get(limit=1, include=["documents"])["documents"]
                if not documents or not retriever.search(documents[0], top_k=1):
                    raise ValueError("当日法规索引实际查询未通过。")
        after = arguments.laws.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("法规源在索引准备期间变化，请重新校验。")
        result.update(status="ready", phase="ready", resource_controls=controls,
                      source_stamp=[after.st_size, after.st_mtime_ns],
                      manifest={key: value for key, value in manifest.items()
                                if key not in {"record_hashes", "excluded_records"}})
    except Exception as error:
        result["status"] = "failed"
        result["message"] = "法规索引准备失败：" + type(error).__name__ + "：" + str(error)
    result["preparation_seconds"] = round(time.perf_counter() - started, 6)
    publish(arguments.result, result)
    return 0 if result["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
