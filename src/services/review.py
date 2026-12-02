"""Controlled uploads and optional advice around the unchanged W2 rule graph."""

from __future__ import annotations

import copy
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
from io import BytesIO
import json
from math import isfinite
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from typing import Callable
from uuid import UUID, uuid4
import zipfile

from src.agents.clause_extractor import clause_extractor
from src.agents.report_generator import report_generator
from src.agents.rule_basis import advisory_basis, basis_text, enrich_findings, finding_basis
from src.agents.stance_auditor import normalize_stance
from src.agents.supervisor import ORCHESTRATIONS, build_graph, configured_orchestration, run_specialist_collaboration
from src.agents.template_blank import TEMPLATE_BLANK_NOTICE
from src.data_loader.documents import load_contract
from src.rag.index import LawRetriever, build_index, prepared_snapshot


ROOT = Path(__file__).resolve().parents[2]
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_DOCX_EXPANDED_BYTES = 30 * 1024 * 1024
MAX_PDF_PAGES = 100
MAX_TEXT_CHARACTERS = 60_000
MAX_CLAUSES = 150
SUPPORTED_SUFFIXES = {".txt", ".docx", ".pdf"}
SHANGHAI = timezone(timedelta(hours=8))
BUSINESS_LAW = re.compile(
    r"民法典|民事诉讼法|仲裁法|公司法|合伙企业法|企业破产法|票据法|电子签名法|"
    r"招标投标法|政府采购法|产品质量法|标准化法|反不正当竞争法|反垄断法|"
    r"著作权法|商标法|专利法|劳动合同法|劳动法|保险法|担保法|建筑法|"
    r"税收征收管理法|涉外民事关系法律适用法|合同法"
)
STAGE_LABELS = {
    "supervisor": "审查任务已调度",
    "scenario_router": "合同场景识别完成",
    "clause_extractor": "条款抽取阶段完成",
    "completeness_auditor": "必备条款完备性检查完成",
    "compliance_checker": "规则校验与候选法条检索阶段完成",
    "stance_auditor": "我方立场与对等性分析完成",
    "aggregate": "规则结果汇聚完成",
    "report_generator": "规则报告生成阶段完成",
    "finalize": "规则链路结束",
}


class ReviewError(Exception):
    """A public, stable service error shared by HTTP and UI callers."""

    def __init__(self, status_code: int, code: str, message: str, *, retry_after_seconds=None, details=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retry_after_seconds=retry_after_seconds;self.details=details or {}


def _today() -> str:
    return datetime.now(SHANGHAI).date().isoformat()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _filename(filename: str) -> tuple[str, str]:
    name = str(filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    suffix = Path(name).suffix.lower()
    if not name or suffix not in SUPPORTED_SUFFIXES:
        raise ReviewError(415, "unsupported_format", "仅支持 UTF-8 TXT、DOCX 和有文字层的 PDF。")
    return name[:240], suffix


def _validate_container(data: bytes, suffix: str) -> None:
    if not data:
        raise ReviewError(422, "empty_file", "上传文件为空，请选择包含合同正文的文件。")
    if len(data) > MAX_FILE_BYTES:
        raise ReviewError(413, "file_too_large", "文件超过 5 MiB 上限。")
    if suffix == ".txt":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError as error:
            raise ReviewError(422, "invalid_text_encoding", "TXT 必须使用 UTF-8 编码。") from error
        if "\x00" in text:
            raise ReviewError(422, "invalid_text", "TXT 含二进制空字符，无法作为合同正文读取。")
        if not text.strip():
            raise ReviewError(422, "empty_text", "文件没有可审查的合同正文。")
        if len(text) > MAX_TEXT_CHARACTERS:
            raise ReviewError(413, "text_too_long", "合同正文超过 60,000 字符上限。")
    elif suffix == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                entries = archive.infolist()
                if sum(entry.file_size for entry in entries) > MAX_DOCX_EXPANDED_BYTES:
                    raise ReviewError(413, "docx_expansion_too_large", "DOCX 解压后超过 30 MiB 上限。")
                names = {entry.filename for entry in entries}
                if not {"[Content_Types].xml", "word/document.xml"}.issubset(names):
                    raise ReviewError(422, "invalid_docx", "文件不是完整的 DOCX 文档。")
                if any(entry.flag_bits & 1 for entry in entries):
                    raise ReviewError(422, "encrypted_docx", "不支持加密的 DOCX 文件。")
        except (zipfile.BadZipFile, OSError, ValueError) as error:
            raise ReviewError(422, "invalid_docx", "DOCX 文件损坏或格式与扩展名不一致。") from error
    else:
        if not data.lstrip().startswith(b"%PDF-"):
            raise ReviewError(422, "invalid_pdf", "PDF 文件头无效或格式与扩展名不一致。")
        try:
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted and not reader.decrypt(""):
                raise ReviewError(422, "encrypted_pdf", "PDF 已加密，请提供可读取的文字版合同。")
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ReviewError(413, "pdf_too_many_pages", "PDF 超过 100 页上限。")
        except ReviewError:
            raise
        except Exception as error:
            raise ReviewError(422, "invalid_pdf", "PDF 文件损坏，无法读取正文。") from error


def _display_result(rule_result: dict) -> tuple[dict, dict]:
    """Keep W2 intact and expose only conservative business-law candidates."""
    result = copy.deepcopy(rule_result)
    compliance = result.get("compliance_result", {})
    kept, removed, references = 0, 0, {}
    for finding in compliance.get("findings", []):
        candidates = finding.get("candidates", [])
        base = [candidate for candidate in candidates if not candidate.get("scenario_extra")]
        extra = [candidate for candidate in candidates if candidate.get("scenario_extra")]
        relevant = [candidate for candidate in base
                    if BUSINESS_LAW.search(str(candidate.get("law_title", "")))]
        kept += len(relevant)
        removed += len(base) - len(relevant)
        scenario_extra = [candidate for candidate in extra
                          if BUSINESS_LAW.search(str(candidate.get("law_title", "")))]
        finding["candidates"] = relevant + scenario_extra
        for candidate in relevant:
            references[candidate["record_id"]] = candidate
        # Replace the W2 retrieval suffix, never the underlying rule opinion.
        opinion = str(finding.get("opinion", ""))
        opinion = opinion.replace(" 检索结果仅为候选依据，未确认适用。", "")
        opinion = opinion.replace(" 未检索到满足相似度及词法重合阈值的候选法条。", "")
        if relevant:
            finding["opinion"] = opinion + " 商务法律主题筛选后仍仅为候选依据，未确认适用。"
        elif scenario_extra:
            finding["opinion"] = (opinion + " 商务法律主题筛选后无直接候选法条；"
                                  "场景补充候选仅供人工参考，不能据此判断没有法律风险。")
        else:
            finding["opinion"] = opinion + " 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。"
    references_list = list(references.values())
    compliance["law_ref"] = references_list
    result["law_ref"] = references_list
    policy = {"policy": "business-law-title-allowlist-v1", "kept_candidate_count": kept,
              "removed_candidate_count": removed,
              "meaning": "仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。"}
    compliance.setdefault("rag", {}).update(candidate_count=kept,
                                            unique_candidate_count=len(references),
                                            candidate_filter=policy)
    result["report_result"] = report_generator(result)["report_result"]
    return result, policy


class ReviewService:
    """One local process, one index-preparation job, one review at a time."""

    def __init__(self, root: Path = ROOT, adviser=None, llm_runtime_config=None):
        self.root = Path(root).resolve()
        if not self.root.is_relative_to(ROOT) or self.root.is_relative_to(ROOT / "data/raw"):
            raise ValueError("审查服务目录必须位于本项目内且不能是 data/raw。")
        self.storage = (self.root / "data/reviews").resolve()
        if not self.storage.is_relative_to(self.root) or self.storage.is_relative_to(ROOT / "data/raw"):
            raise ValueError("上传与报告存储路径必须位于项目内且不能是 data/raw。")
        self.laws_path = self.root / "data/processed/laws.jsonl"
        self.index_path = self.root / "data/indexes/laws-chroma"
        self.adviser = adviser
        self.llm_runtime_config = llm_runtime_config
        self._state_lock = threading.RLock()
        self._prepare_lock = threading.Lock()
        self._review_lock = threading.Lock()
        self._prepare_thread: threading.Thread | None = None
        self._prepare_process: subprocess.Popen | None = None
        self._prepare_cancel = threading.Event()
        self._source_stamp: tuple[int, int] | None = None
        self._index_manifest: dict = {}
        self._state = {"status": "preparing", "message": "索引尚未准备，等待启动准备任务。", "as_of": _today()}

    def prepare_index(self) -> dict:
        """Explicit offline preparation; web background jobs delegate to a process."""
        if threading.current_thread() is self._prepare_thread:
            return self._prepare_in_worker()
        with self._prepare_lock:
            as_of = _today()
            with self._state_lock:
                self._state = {"status": "preparing", "message": "正在校验或创建当日法规索引；首次可能需要数分钟。", "as_of": as_of}
            started = time.perf_counter()
            try:
                manifest = build_index(self.laws_path, self.index_path, as_of,
                                       max_documents=25_000)
                with prepared_snapshot(manifest, self.laws_path, self.index_path), \
                        LawRetriever(self.laws_path, self.index_path, as_of) as retriever:
                    documents = retriever.collection.get(limit=1, include=["documents"])["documents"]
                    if not documents or not retriever.search(documents[0], top_k=1):
                        raise ValueError("当日法规索引实际查询未通过。")
                source_stat = self.laws_path.stat()
                with self._state_lock:
                    self._index_manifest = manifest
                    self._source_stamp = (source_stat.st_size, source_stat.st_mtime_ns)
                    self._state = {"status": "ready", "message": "当日法规索引已就绪，可以上传合同。", "as_of": as_of,
                                   "indexed_count": manifest["indexed_count"], "fingerprint": manifest["fingerprint"],
                                   "preparation_seconds": round(time.perf_counter() - started, 6)}
            except Exception as error:
                with self._state_lock:
                    self._state = {"status": "failed", "message": "法规索引准备失败：" + type(error).__name__ + "：" + str(error),
                                   "as_of": as_of, "preparation_seconds": round(time.perf_counter() - started, 6)}
            return self.readiness()

    def _prepare_in_worker(self) -> dict:
        """The monitor thread only launches/waits/reads JSON; no indexing or queries."""
        with self._prepare_lock:
            as_of, started = _today(), time.perf_counter()
            with self._state_lock:
                self._state = {"status": "preparing", "message": "法规索引准备中；正在独立进程校验或更新，请稍后。",
                               "as_of": as_of}
            status_path = self.root / ".runtime/index-preparation" / (str(uuid4()) + ".json")
            status_path.parent.mkdir(parents=True, exist_ok=True)
            environment = dict(os.environ)
            for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                         "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "RAYON_NUM_THREADS"):
                environment[name] = "1"
            flags = 0
            if os.name == "nt":
                flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
            process = None
            try:
                process = subprocess.Popen([sys.executable, "-B", "-m", "src.services.index_worker",
                    "--laws", str(self.laws_path), "--index-root", str(self.index_path),
                    "--as-of", as_of, "--result", str(status_path)], cwd=ROOT,
                    env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=flags)
                with self._state_lock:
                    self._prepare_process = process
                    self._state["worker_pid"] = process.pid
                last_status_stamp = None
                while process.poll() is None:
                    if self._prepare_cancel.wait(0.1):
                        process.terminate()
                        process.wait(timeout=5)
                        raise RuntimeError("索引准备任务已停止。")
                    try:
                        stamp = status_path.stat().st_mtime_ns
                        if stamp != last_status_stamp:
                            progress = json.loads(status_path.read_text(encoding="utf-8"))
                            last_status_stamp = stamp
                            with self._state_lock:
                                self._state.update(preparation_phase=progress.get("phase"),
                                    resource_controls=progress.get("resource_controls", {}))
                    except (OSError, ValueError):
                        pass  # A status file is published atomically; initial absence is normal.
                if not status_path.is_file():
                    raise RuntimeError("索引准备子进程退出，未生成完整状态。")
                result = json.loads(status_path.read_text(encoding="utf-8"))
                if process.returncode != 0 or result.get("status") != "ready":
                    raise RuntimeError(result.get("message", "法规索引子进程未完成准备。"))
                with self._state_lock:
                    self._index_manifest = result["manifest"]
                    self._source_stamp = tuple(result["source_stamp"])
                    self._state = {"status": "ready", "message": "当日法规索引已就绪，可以上传合同。",
                        "as_of": as_of, "indexed_count": result["manifest"]["indexed_count"],
                        "fingerprint": result["manifest"]["fingerprint"],
                        "build_mode": result["manifest"].get("build_mode"),
                        "built_as_of": result["manifest"].get("built_as_of"),
                        "worker_pid": result["worker_pid"],
                        "resource_controls": result["resource_controls"],
                        "preparation_seconds": round(time.perf_counter() - started, 6)}
            except Exception as error:
                with self._state_lock:
                    self._state = {"status": "failed", "message": "法规索引准备失败：" +
                        type(error).__name__ + "：" + str(error), "as_of": as_of,
                        "preparation_seconds": round(time.perf_counter() - started, 6)}
            finally:
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
                with self._state_lock:
                    self._prepare_process = None
            return self.readiness(start_if_needed=False)

    def start_preparation(self) -> None:
        """Start one lightweight process monitor; never embed in the web process."""
        with self._state_lock:
            if self._prepare_thread is not None and self._prepare_thread.is_alive():
                return
            if self._state["status"] == "ready" and self._state["as_of"] == _today():
                return
            if self._state["status"] == "failed" and self._state["as_of"] == _today():
                return
            self._prepare_cancel.clear()
            self._prepare_thread = threading.Thread(target=self.prepare_index, name="contract-index-preparation", daemon=True)
            self._prepare_thread.start()

    def publish_law_snapshot(self, staged_source: Path) -> dict:
        """切换法规源，立即停止接收依赖旧索引的新审查。"""
        busy = ReviewError(409, "law_index_busy", "正在准备法规索引或审查合同，请完成后重试同步。")
        if not self._prepare_lock.acquire(blocking=False):
            raise busy
        try:
            if not self._review_lock.acquire(blocking=False):
                raise busy
            try:
                with self._state_lock:
                    if self._prepare_thread is not None and self._prepare_thread.is_alive():
                        raise busy
                    staged_source.replace(self.laws_path)
                    self._state = {"status": "preparing", "message": "法规源已更新，正在准备新索引。", "as_of": _today()}
                    self.start_preparation()
                    return dict(self._state)
            finally:
                self._review_lock.release()
        finally:
            self._prepare_lock.release()

    def stop_preparation(self) -> None:
        """Stop only this service's worker when its owning application shuts down."""
        self._prepare_cancel.set()
        with self._state_lock:
            process, monitor = self._prepare_process, self._prepare_thread
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if monitor is not None and monitor is not threading.current_thread():
            monitor.join(timeout=6)

    def readiness(self, *, start_if_needed: bool = True) -> dict:
        stale = False
        with self._state_lock:
            if self._state.get("as_of") != _today():
                self._state = {"status": "preparing", "message": "审查日期已变化，正在准备当日索引。", "as_of": _today()}
                stale = True
            result = dict(self._state)
            if (self._state["status"] == "preparing" and
                    (self._prepare_thread is None or not self._prepare_thread.is_alive())):
                stale = True
        if stale and start_if_needed:
            self.start_preparation()
        return result

    def _ready_or_raise(self) -> dict:
        state = self.readiness()
        if state["status"] != "ready":
            raise ReviewError(503, "index_not_ready", state["message"])
        if self._source_stamp is not None:
            try:
                stat = self.laws_path.stat()
                unchanged = (stat.st_size, stat.st_mtime_ns) == self._source_stamp
                directory = Path(self._index_manifest["index_directory"])
                complete = (directory / "manifest.json").is_file() and (directory / "chroma/chroma.sqlite3").is_file()
                complete = complete and all((directory / "chroma" / name).is_file()
                                            for name in self._index_manifest.get("native_index_files", []))
            except (OSError, KeyError):
                unchanged = complete = False
            if not unchanged or not complete:
                with self._state_lock:
                    self._state = {"status": "preparing", "message": "法规文件或索引已变化，正在重新校验；暂不启动审查。", "as_of": _today()}
                self.start_preparation()
                raise ReviewError(503, "index_not_ready", "法规文件或索引已变化，请等待索引重新就绪。")
        return state

    def review_path(self, path: str | Path, mode: str = "auto", on_progress: Callable[[str], None] | None = None,
                    scenario_override: str = "", stance: str = "neutral", orchestration: str = "",
                    custom_rules: list[dict] | None = None, *, rag_calibrate: bool = False,
                    history_lookup=None) -> dict:
        path = Path(path).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ReviewError(422, "invalid_upload_path", "上传文件必须存在于项目的受控目录。")
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise ReviewError(413, "file_too_large", "文件超过 5 MiB 上限。")
            data = path.read_bytes()
        except OSError as error:
            raise ReviewError(422, "upload_read_failed", "上传文件已失效或无法读取，请重新上传。") from error
        return self.review_bytes(data, path.name, mode=mode, on_progress=on_progress,
                                 scenario_override=scenario_override, stance=stance,
                                 orchestration=orchestration, custom_rules=custom_rules,
                                 rag_calibrate=rag_calibrate, history_lookup=history_lookup)

    def _run_rules(self, state: dict, emit: Callable[[str], None]) -> dict:
        from contextlib import nullcontext
        from src.rag.index import ranking_policy

        result = copy.deepcopy(state)
        policy_cm = ranking_policy("topic_calibrated") if state.get("rag_calibrate") else nullcontext()
        with prepared_snapshot(self._index_manifest, self.laws_path, self.index_path), policy_cm:
            orchestration = state.get("orchestration")
            if orchestration in {"parallel", "multi_specialist"}:
                graph = build_graph("rule_based", orchestration=orchestration)
                for channel, payload in graph.stream(state, stream_mode=["updates", "values"]):
                    if channel == "values":
                        # Save the graph's merged state. Parallel updates may arrive in either order.
                        result = payload
                    else:
                        for name, update in payload.items():
                            blank = ((update or {}).get("compliance_result") or {}).get("message") == TEMPLATE_BLANK_NOTICE
                            emit("未填写模板，已跳过实质审查与候选法条检索" if name == "compliance_checker"
                                 and blank
                                 else STAGE_LABELS.get(name, "审查阶段完成：" + name))
                return result
            for step in build_graph("rule_based").stream(state, stream_mode="updates"):
                for name, update in step.items():
                    if not isinstance(update, dict):
                        continue
                    for key, value in update.items():
                        if key in {"events", "errors", "timings", "retry_events"}:
                            result[key] = result.get(key, []) + copy.deepcopy(value)
                        else:
                            result[key] = copy.deepcopy(value)
                    emit("未填写模板，已跳过实质审查与候选法条检索" if name == "compliance_checker"
                         and (result.get("extraction_result", {}).get("template_blank") or {}).get("is_mostly_blank")
                         else STAGE_LABELS.get(name, "审查阶段完成：" + name))
        return result

    def review_bytes(self, data: bytes, filename: str, mode: str = "auto",
                     on_progress: Callable[[str], None] | None = None,
                     scenario_override: str = "", stance: str = "neutral", orchestration: str = "",
                     custom_rules: list[dict] | None = None, *, rag_calibrate: bool = False,
                     allow_ocr=True, package_role=None, role_inferred=False,
                     _review_id=None, history_lookup=None) -> dict:
        started = time.perf_counter()
        measured_started = time.monotonic()
        if mode not in {"auto", "rule_based"}:
            raise ReviewError(422, "invalid_mode", "审查模式仅支持 auto 或 rule_based。")
        try:
            normalized_stance = normalize_stance(stance)
        except ValueError as error:
            raise ReviewError(422, "invalid_stance", str(error)) from None
        if package_role not in {None, 'primary', 'attachment', 'supplement'}:
            raise ReviewError(422, 'invalid_package_role', '合同包角色不合法。')
        context_only = package_role == 'attachment'
        if not isinstance(data, bytes):
            raise ReviewError(422, "invalid_upload", "上传内容必须是文件字节。")
        requested_orch = str(orchestration or "").strip().lower()
        if requested_orch:
            if requested_orch not in ORCHESTRATIONS:
                raise ReviewError(422, "invalid_orchestration", "编排模式仅支持 sequential、parallel 或 multi_specialist。")
            orchestration_plan = requested_orch
        else:
            try:
                orchestration_plan = configured_orchestration()
            except ValueError as error:
                raise ReviewError(503, "invalid_orchestration", str(error)) from None
        name, suffix = _filename(filename)
        _validate_container(data, suffix)
        if not self._review_lock.acquire(blocking=False):
            raise ReviewError(429, "review_busy", "当前正在审查另一份合同，请稍后重试。")
        progress: list[str] = []

        def emit(message: str) -> None:
            progress.append(message)
            if on_progress is not None:
                try:
                    on_progress(message)
                except Exception:
                    # A disconnected progress consumer cannot invalidate a saved review.
                    pass

        try:
            ready = self._ready_or_raise()
            identifier = _review_id or str(uuid4())
            folder = self._folder(identifier)
            folder.mkdir(parents=True, exist_ok=False)
            input_path = folder / ("input" + suffix)
            with input_path.open("xb") as stream:
                stream.write(data)
            emit("上传文件已保存，开始读取合同正文")
            try:
                state = load_contract(input_path) if allow_ocr else load_contract(input_path, allow_ocr=False)
            except Exception as error:
                from src.data_loader.documents import DocumentOcrPreparing
                if isinstance(error,DocumentOcrPreparing):
                    raise ReviewError(503,'ocr_preparing',str(error),retry_after_seconds=error.retry_after_seconds,
                                      details=error.details) from None
                raise ReviewError(422, "document_parse_failed", "合同读取失败：" + str(error)) from error
            if len(state["text"]) > MAX_TEXT_CHARACTERS:
                raise ReviewError(413, "text_too_long", "合同正文超过 60,000 字符上限。")
            if state.get("source", {}).get("dataset") == "local-user-input":
                state["title"] = Path(name).stem
            state.update(mode="rule_based", orchestration=orchestration_plan, review_date=ready["as_of"], laws_path=str(self.laws_path),
                         rag_index_path=str(self.index_path), top_k=3, events=[], errors=[], timings=[],
                         scenario_override=str(scenario_override or ""), stance=normalized_stance,
                         rag_calibrate=bool(rag_calibrate))
            emit("合同正文读取完成")
            # Bound retrieval work before entering the unchanged W2 graph.
            # This is a structural preflight; W2 performs its own extraction again.
            preflight = clause_extractor(state)
            if len(preflight["clauses"]) > MAX_CLAUSES:
                raise ReviewError(413, "too_many_clauses", "正文分段超过 150 段上限，请核对文档排版或改由人工审查。")
            emit("正文分段预检通过")
            try:
                if context_only:
                    raw_result = {**state, **preflight, 'compliance_result': {
                        'status': 'skipped', 'findings': [], 'risk_score': None, 'law_ref': [],
                        'message': '附件仅解析原文，不按主合同进行风险判断。'},
                        'report_result': {'status': 'success', 'markdown':
                            '# 附件原文\n\n附件仅解析原文，不按主合同进行风险判断；请结合主合同人工核对。\n\n'
                            + '\n'.join('> ' + line for line in state['text'].splitlines())}}
                else:
                    raw_result = self._run_rules(state, emit)
                    enrich_findings(raw_result)
                if context_only:
                    displayed = copy.deepcopy(raw_result)
                    candidate_filter = {'policy': 'attachment_context_only', 'kept_candidate_count': 0,
                                        'removed_candidate_count': 0, 'meaning': '附件仅解析，未执行候选法规检索。'}
                else:
                    displayed, candidate_filter = _display_result(raw_result)
            except ReviewError:
                raise
            except Exception as error:
                raise ReviewError(500, "review_failed", "审查链路异常，未完成合同审查。") from error
            emit("附件原文解析完成，未作主合同风险判断" if context_only else "商务法律主题候选筛选完成")
            from .llm import LLMAdviser, LLMConfig, render_advisory_markdown
            from .llm_engine import LLMRuntimeConfig
            from src.agents.llm_specialists import (
                build_compatible_llm_result,
                render_llm_multi_agent_markdown,
                run_llm_multi_agent_pipeline,
            )

            rule_elapsed = time.perf_counter() - started
            llm_started = time.monotonic()
            template_blank = (raw_result.get("extraction_result") or {}).get("template_blank")
            blank_input = isinstance(template_blank, dict) and template_blank.get("is_mostly_blank") is True
            runtime_config = (
                None if blank_input or context_only or mode != "auto" or self.adviser is not None
                else (self.llm_runtime_config if self.llm_runtime_config is not None else LLMRuntimeConfig.from_environment())
            )
            use_runtime_ma = bool(isinstance(runtime_config, LLMRuntimeConfig) and runtime_config.enabled)
            llm_multi_agent = None
            public_config = None if blank_input or context_only or use_runtime_ma else (LLMConfig.from_environment(read_key=False) if self.adviser is None
                             else getattr(self.adviser, "config", None))
            deepseek = isinstance(public_config, LLMConfig) and public_config.provider == "deepseek"
            remaining = min(24.0, 28.0 - rule_elapsed)
            skip_for_time = (not use_runtime_ma) and mode == "auto" and (remaining < 1.0 if deepseek else rule_elapsed >= 19)
            if context_only:
                advice = {'status': 'skipped', 'model': None, 'suggestions': [], 'attempted_calls': 0,
                          'successful_calls': 0, 'mode_label': '附件仅解析原文',
                          'fallback_reason': '附件不作主合同风险判断，未发起LLM请求。'}
            elif blank_input:
                advice = {"status": "skipped", "model": None, "configured_model": None,
                          "mode_label": "未填写模板，未进行实质审查", "fallback_reason": "模板关键信息未补全，未发起LLM辅助复核。",
                          "failure_code": "template_blank_no_request", "attempted_calls": 0, "successful_calls": 0,
                          "provider_response_calls": 0, "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                          "suggestions": [], "coverage": {}, "disclaimer": "请补全合同后再审查。"}
            elif use_runtime_ma:
                base_collab = run_specialist_collaboration(
                    raw_result,
                    stance=normalized_stance,
                    custom_rules=custom_rules,
                )
                llm_multi_agent = run_llm_multi_agent_pipeline(
                    raw_result,
                    displayed_result=displayed,
                    stance=normalized_stance,
                    completeness_result=base_collab.get("completeness_result"),
                    stance_result=base_collab.get("stance_result"),
                    custom_rules_result=base_collab.get("custom_rules_result"),
                    config=runtime_config,
                )
                advice = build_compatible_llm_result(llm_multi_agent)
            elif skip_for_time:
                # Skip before constructing the adviser or reading its key configuration.
                # The completed rule graph remains intact; this is not a timed-out LLM call.
                advice = {"status": "skipped", "model": None, "configured_model": None,
                          "mode_label": "真实离线规则审查",
                          "fallback_reason": "规则与输入处理已接近本次时限，未发起LLM辅助复核",
                          "attempted_calls": 0, "successful_calls": 0, "provider_response_calls": 0,
                          "usage": {"prompt_tokens": None if deepseek else 0,
                                    "completion_tokens": None if deepseek else 0,
                                    "total_tokens": None if deepseek else 0},
                          "suggestions": [], "coverage": {}, "disclaimer": "建议，待人工确认。"}
                advice["failure_code"] = "insufficient_remaining_time_no_request"
            else:
                adviser = self.adviser if self.adviser is not None else LLMAdviser()
                try:
                    if deepseek:
                        advice = adviser.advise(displayed, mode=mode, timeout_seconds=remaining)
                    else:
                        advice = adviser.advise(displayed, mode=mode)
                except Exception:
                    # Provider exceptions can contain credentials or request headers.
                    # An unexpected adapter failure must still leave the rule report usable.
                    advice = {"status": "failed", "model": None, "configured_model": None,
                              "mode_label": "真实离线规则审查", "fallback_reason": "LLM 辅助模块异常，已保留规则结果。",
                              "attempted_calls": None, "successful_calls": None,
                              "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
                              "suggestions": [], "coverage": {}, "disclaimer": "建议，待人工确认。"}
            llm_finished = time.monotonic()
            from .advisory_policy import guard_advice
            advice = guard_advice(advice)
            emit("附件仅解析，未发起LLM请求" if context_only else "模板未补全，未发起LLM辅助复核" if blank_input else
                 "大模型驱动多 Agent + 规则/RAG 护栏复核完成" if use_runtime_ma and advice.get("status") == "success" else
                 "LLM 辅助复核完成" if advice.get("status") == "success" else "已使用真实离线规则结果；LLM 未成功启用")
            markdown = displayed.get("report_result", {}).get("markdown") or "审查报告未生成，不能据此判断合同合规。\n"
            if not context_only:
                markdown += "\n\n## 服务层候选筛选\n\n"
                markdown += (f"保留 {candidate_filter['kept_candidate_count']} 条次商务法律主题候选；"
                         f"剔除 {candidate_filter['removed_candidate_count']} 条次其他法律主题候选。"
                         "原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。\n")
            markdown += "\n" + render_advisory_markdown(advice)
            if llm_multi_agent is not None:
                markdown += "\n\n" + render_llm_multi_agent_markdown(llm_multi_agent)
            if advice.get("suggestions"):
                markdown += "\n模型建议出处：" + basis_text(advisory_basis()) + "。\n"
            if context_only:
                collab = {
                    "stance": normalized_stance,
                    "completeness_result": {"status": "skipped", "summary": "附件仅解析原文，跳过完备性检查。", "items": [], "missing_labels": [], "total_items": 0, "present_count": 0, "missing_count": 0},
                    "stance_result": {"status": "skipped", "stance": normalized_stance, "summary": "附件仅解析原文，跳过立场分析。", "focused_findings": [], "asymmetry_alerts": [], "high_priority_count": 0},
                    "custom_rules_result": {"status": "skipped", "total_rules": 0, "matched_count": 0, "matches": [], "summary": "附件仅解析原文，跳过自定义红线检查。"},
                    "critic_result": {"status": "skipped", "checked_count": 0, "flags": [], "quality_verdict": "通过核验", "summary": "附件仅解析原文，跳过质检核验。", "message": "已跳过。"},
                    "arbitration_matrix": {"consensus_high_priority": [], "complementary_gaps": [], "conflicts_for_human": [], "rows": [], "counts": {"consensus_high_priority": 0, "complementary_gaps": 0, "conflicts_for_human": 0, "total": 0}, "summary": "附件仅解析原文。"},
                    "collaboration_summary": None,
                }
            else:
                collab = run_specialist_collaboration(
                    raw_result,
                    stance=normalized_stance,
                    custom_rules=custom_rules,
                    llm_result=advice,
                    llm_multi_agent=llm_multi_agent,
                )
            if not context_only and not blank_input:
                comp_res = collab.get("completeness_result") or {}
                stance_res = collab.get("stance_result") or {}
                custom_res = collab.get("custom_rules_result") or {}
                critic_res = collab.get("critic_result") or {}
                arb_res = collab.get("arbitration_matrix") or {}
                markdown += "\n\n## 多 Agent 协作摘要（立场、完备性与交叉仲裁）\n\n"
                if comp_res.get("summary"):
                    markdown += f"- 必备条款检查：{comp_res['summary']}\n"
                if stance_res.get("summary"):
                    markdown += f"- 我方立场分析：{stance_res['summary']}\n"
                if custom_res.get("summary") and custom_res.get("status") == "success":
                    markdown += f"- 自定义红线扫描：{custom_res['summary']}\n"
                if critic_res.get("summary"):
                    markdown += f"- 质检反思核验：{critic_res['summary']}\n"
                if arb_res.get("summary"):
                    markdown += f"- 交叉仲裁结论：{arb_res['summary']}\n"
                for alert in stance_res.get("asymmetry_alerts") or []:
                    markdown += f"- 对等性提示：{alert.get('title', '')} — {alert.get('suggestion', '')}\n"
            input_sha256 = hashlib.sha256(data).hexdigest()
            history = history_lookup(input_sha256) if history_lookup is not None and not context_only else None
            from .review_history import report_with_history, same_content_message

            history_message = same_content_message(history)
            if history_message:
                markdown = report_with_history(markdown, history_message)
            emit("审查结果和报告已生成，正在保存")
            from src.agents.obligation_candidates import review_obligation_candidates
            result = {"review_id": identifier, "status": displayed.get("report_result", {}).get("status", "error"),
                      "mode": "llm_assisted" if advice.get("status") == "success" else "rule_based",
                      "mode_label": advice.get("mode_label", "真实离线规则审查"),
                      "fallback_reason": advice.get("fallback_reason"), "filename": name,
                      "stance": collab["stance"],
                      "completeness_result": collab["completeness_result"],
                      "stance_result": collab["stance_result"],
                      "custom_rules_result": collab["custom_rules_result"],
                      "critic_result": collab["critic_result"],
                      "arbitration_matrix": collab["arbitration_matrix"],
                      "collaboration_summary": collab["collaboration_summary"],
                      "created_at_utc": _utc_now(), "elapsed_seconds": round(time.perf_counter() - started, 6),
                      "input_sha256": input_sha256,
                       "rule_result": raw_result, "display_rule_result": displayed, "template_blank": template_blank,
                       "assessment_status": "attachment_context_only" if context_only else "skipped_template_blank" if blank_input else
                                            "completed" if displayed.get("report_result", {}).get("status") == "success" else "incomplete",
                      "candidate_filter": candidate_filter,
                      "rag_policy": "topic_calibrated" if rag_calibrate else "default",
                      "llm_result": advice,
                      "llm_multi_agent": llm_multi_agent,
                      "obligation_candidates": review_obligation_candidates(raw_result),
                      "report_markdown": markdown, "progress": progress}
            if history_message:
                result["same_content_history"] = history
            if package_role is not None:
                result['package_context'] = {'role': package_role, 'inferred': bool(role_inferred), 'ocr_allowed': bool(allow_ocr)}
            with (folder / "report.md").open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(markdown)
            with (folder / "result.json").open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            measured_finished = time.monotonic()
            total = measured_finished - measured_started
            result["elapsed_seconds"] = round(total, 6)
            result["timing_breakdown"] = {
                "rule_seconds": round(llm_started - measured_started, 6),
                "llm_seconds": round(llm_finished - llm_started, 6),
                "other_seconds": round(measured_finished - llm_finished, 6),
                "total_seconds": round(total, 6), "under_30_seconds": total < 30,
                "llm_budget_seconds": (
                    round(float(runtime_config.timeout_seconds), 6)
                    if use_runtime_ma and isinstance(runtime_config, LLMRuntimeConfig)
                    else (round(max(0.0, remaining), 6) if deepseek else 8.0)
                ),
                "meaning": "规则含入口验证、输入保存/解析、预检、图和筛选；总计含主要报告/JSON落盘。最后计时元数据回写及HTTP/浏览器调度另计，浏览器点击到报告独立测量。"}
            # Only this invocation's newly created result receives its measured metadata.
            with (folder / "result.json").open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            return result
        finally:
            self._review_lock.release()

    def _folder(self, review_id: str) -> Path:
        try:
            if str(UUID(review_id)) != review_id:
                raise ValueError("noncanonical UUID")
        except (ValueError, AttributeError, TypeError) as error:
            raise ReviewError(404, "review_not_found", "未找到该审查结果。") from error
        folder = (self.storage / review_id).resolve()
        if not folder.is_relative_to(self.storage.resolve()):
            raise ReviewError(404, "review_not_found", "未找到该审查结果。")
        return folder

    def get(self, review_id: str) -> dict:
        path = self._folder(review_id) / "result.json"
        try:
            result = json.loads(path.read_text(encoding="utf-8"))
            if result.get("review_id") != review_id:
                raise ValueError("review identifier mismatch")
            return result
        except (OSError, ValueError, TypeError) as error:
            raise ReviewError(404, "review_not_found", "未找到已完整保存的审查结果。") from error

    def report_path(self, review_id: str) -> Path:
        self.get(review_id)
        path = self._folder(review_id) / "report.md"
        if not path.is_file():
            raise ReviewError(404, "report_not_found", "未找到已保存的审查报告。")
        return path

    def original_pdf_page(self, review_id: str, page_number: int, expected_sha256: str | None) -> bytes:
        """渲染已完成审查对应的一页原件，调用方先核验审查归属。"""
        import pypdfium2 as pdfium

        folder = self._folder(review_id)
        try:
            path = (folder / "input.pdf").resolve(strict=True)
            if path.parent != folder:
                raise OSError("不属于当前审查目录")
            with path.open("rb") as stream:
                data = stream.read(MAX_FILE_BYTES + 1)
        except OSError:
            raise ReviewError(404, "original_pdf_missing", "未找到这次审查的原 PDF。") from None
        if (len(data) > MAX_FILE_BYTES or not expected_sha256
                or hashlib.sha256(data).hexdigest() != expected_sha256):
            raise ReviewError(409, "original_pdf_changed", "原 PDF 与审查时的文件指纹不一致。")
        if not self._review_lock.acquire(blocking=False):
            raise ReviewError(429, "review_busy", "文档正在处理，请稍后重试预览。")
        try:
            with closing(pdfium.PdfDocument(data)) as document:
                if not 1 <= page_number <= min(len(document), MAX_PDF_PAGES):
                    raise ReviewError(404, "pdf_page_not_found", "原 PDF 中没有这一页。")
                with closing(document[page_number - 1]) as page:
                    width, height = page.get_size()
                    if not all(isfinite(value) and value > 0 for value in (width, height)):
                        raise ValueError("PDF 页面尺寸无效")
                    scale = min(2.0, 1600 / max(width, height))
                    with closing(page.render(scale=scale)) as bitmap:
                        output = BytesIO()
                        bitmap.to_pil().save(output, format="PNG")
                        return output.getvalue()
        except (pdfium.PdfiumError, ValueError, OSError):
            raise ReviewError(422, "pdf_preview_failed", "这一页无法生成预览，请用原 PDF 核对。") from None
        finally:
            self._review_lock.release()

    def original_input_bytes(self, review_id: str, expected_sha256: str | None) -> tuple[str, bytes] | None:
        """只读读取已完成审查的原始上传文件并核验 SHA-256 指纹，供带批注 Word 导出使用。"""
        if not expected_sha256:
            return None
        folder = self._folder(review_id)
        for suffix in (".docx", ".pdf", ".txt"):
            candidate = folder / ("input" + suffix)
            try:
                resolved = candidate.resolve(strict=True)
                if resolved.parent != folder or not resolved.is_file():
                    continue
                with resolved.open("rb") as stream:
                    data = stream.read(MAX_FILE_BYTES + 1)
                if len(data) <= MAX_FILE_BYTES and hashlib.sha256(data).hexdigest() == expected_sha256:
                    return suffix, data
            except OSError:
                continue
        return None
