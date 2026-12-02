"""W4 production HTTP boundary: one identity policy for API and Gradio."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, Request, File, Form, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, RedirectResponse, FileResponse, Response
import gradio as gr

from src.runtime import ROOT
from src.persistence.database import Database, StoreError
from src.services.review import ReviewService, ReviewError, MAX_FILE_BYTES
from src.services.workspace import WorkspaceFacade, ANON_COOKIE, AUTH_COOKIE
from src.version_diff.service import ComparisonInputError


LOGGER = logging.getLogger(__name__)
REMINDER_RETRY_SECONDS = 10
REMINDER_PARTIAL_RETRY_SECONDS = 60
REMINDER_PARTIAL_MAX_RETRY_SECONDS = 600


def _confirmed_cloud_payload(payload: dict | None) -> dict:
    if payload is None or payload.get("confirmed_cloud") is not True:
        raise StoreError(422, "cloud_confirmation_required", "请确认本次发送至云模型的数据范围后再提交。")
    return payload


def create_workspace_app(service=None, *, database=None, with_ui=True, prepare=True, human_review_store=None,
                         citation_map_path=None, direction_service=None):
    from src.api.app import UploadBodyLimit
    service = service or ReviewService()
    database = database or Database.from_environment()
    facade = WorkspaceFacade(service, database)
    facade.human_review_store = human_review_store
    facade.direction_service = direction_service
    scheduler = facade.reminders

    def _database_configured() -> bool:
        return bool(getattr(database, "_url", None) is not None or getattr(database, "fixture", False))

    async def retry_reminder_startup(shutdown):
        while not shutdown.is_set():
            delay = scheduler.retry_delay_seconds(
                base_seconds=REMINDER_RETRY_SECONDS,
                partial_base_seconds=REMINDER_PARTIAL_RETRY_SECONDS,
                partial_max_seconds=REMINDER_PARTIAL_MAX_RETRY_SECONDS,
            )
            try:
                await asyncio.wait_for(shutdown.wait(), timeout=delay)
                return
            except TimeoutError:
                pass
            if shutdown.is_set():
                return
            try:
                state = await asyncio.to_thread(database.health)
            except Exception as error:
                LOGGER.warning("履约调度恢复检查数据库健康失败，将继续重试（%s）: %s",
                               type(error).__name__, error)
                continue
            if isinstance(state, dict) and state.get("status") == "ready" and not shutdown.is_set():
                try:
                    status = await asyncio.to_thread(scheduler.start)
                except Exception as error:
                    LOGGER.warning("履约调度恢复启动失败，将继续重试（%s）: %s",
                                   type(error).__name__, error)
                    continue
                if status.get("running"):
                    return

    @asynccontextmanager
    async def lifespan(_app):
        ocr=None
        reminder_shutdown = asyncio.Event()
        reminder_retry = None
        if prepare:
            service.start_preparation()
            from src.data_loader.ocr_runtime import get_ocr_runtime, OcrUnavailable
            try:
                ocr=get_ocr_runtime();ocr.start()
            except OcrUnavailable:
                pass  # Explicit OCR status remains available; text layers still work.
        try:
            database_status = {"status": "unavailable", "configured": _database_configured()}
            try:
                database_status = await asyncio.to_thread(database.health)
            except Exception as error:
                LOGGER.warning("应用启动阶段检查数据库健康异常，将在后台重试履约调度（%s）: %s",
                               type(error).__name__, error)
            if isinstance(database_status, dict) and database_status.get("status") == "ready":
                try:
                    await asyncio.to_thread(scheduler.start)
                except Exception as error:
                    LOGGER.warning("应用启动阶段履约补检或调度启动异常，将在后台重试（%s）: %s",
                                   type(error).__name__, error)
            configured = (bool(database_status.get("configured"))
                          if isinstance(database_status, dict) else _database_configured())
            if configured and not scheduler.status()["running"]:
                reminder_retry = asyncio.create_task(retry_reminder_startup(reminder_shutdown))
            yield
        finally:
            reminder_shutdown.set()
            try:
                if reminder_retry is not None:
                    try:
                        await reminder_retry
                    except Exception:
                        LOGGER.exception("履约调度恢复任务退出异常")
            finally:
                await asyncio.to_thread(scheduler.stop)
                if ocr is not None:ocr.close()
                if prepare:
                    service.stop_preparation()

    app = FastAPI(title="合同合规审查工作台", version="W4", lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    app.state.review_service = service
    app.state.workspace = facade
    app.state.reminders = scheduler
    app.add_middleware(UploadBodyLimit)

    @app.middleware("http")
    async def identity_and_boundaries(request: Request, call_next):
        path = request.url.path
        # Private exports use authenticated API routes, never Gradio file caches.
        if "/gradio_api/file=" in path or "/gradio_api/file/" in path:
            return JSONResponse(status_code=403, content={"detail": {
                "code": "private_file_endpoint_disabled", "message": "文件请通过当前身份的报告或合同导出接口下载。"}})
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.url.netloc:
                return JSONResponse(status_code=403, content={"detail": {
                    "code": "origin_rejected", "message": "写入请求须来自本机同源页面。"}})
        raw = request.cookies.get(ANON_COOKIE)
        new_cookie = False
        try:
            if not raw:
                raise ValueError("missing")
            facade.auth.anonymous_principal(raw)
        except (StoreError, ValueError):
            _, raw = facade.auth.new_anonymous()
            new_cookie = True
        # This state also handles the first request before its cookie round trip.
        request.state.workspace_cookies = {**request.cookies, ANON_COOKIE: raw}
        # Starlette/Gradio will subsequently read this request's actual cookie map.
        request._cookies = request.state.workspace_cookies
        response = await call_next(request)
        if new_cookie:
            response.set_cookie(ANON_COOKIE, raw, httponly=True, samesite="lax", path="/", max_age=30*86400)
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.exception_handler(StoreError)
    async def store_error(_request, error):
        return JSONResponse(status_code=error.status_code, content={"detail": {"code": error.code, "message": error.message}})

    @app.exception_handler(ComparisonInputError)
    async def comparison_input_error(_request, error):
        return JSONResponse(status_code=422, content={"detail": {"code": "invalid_comparison_inputs", "message": str(error)}})

    @app.exception_handler(ReviewError)
    async def review_error(_request, error):
        detail={"code":error.code,"message":error.message,**error.details}
        headers={'Retry-After':str(error.retry_after_seconds)} if error.retry_after_seconds else None
        return JSONResponse(status_code=error.status_code,content={'detail':detail},headers=headers)

    @app.get("/")
    def home():
        return RedirectResponse("/ui/01-dashboard/", status_code=303)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            'stroke="#1D4ED8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>'
        )
        return Response(
            svg,
            media_type="image/svg+xml",
            headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/health")
    def health():
        return {**service.readiness(), "database": database.health(), "mode": "rule_based",
                "mode_label": "默认本地离线规则；仅在明确选择且授权可用时调用云模型", "scheduler": scheduler.status()}

    @app.get("/api/workspace/status")
    def workspace_status(request: Request):
        latest = facade.latest_review(request)
        return {"identity": facade.identity(request), "database": database.health(),
                "latest_persistence": facade.persistence_metrics.get(latest["review_id"]) if latest else None}

    @app.get('/api/review/{review_id}/adoptions')
    def adoption_history(request: Request, review_id: str):
        return facade.adoption_history(request, review_id)

    @app.post('/api/review/{review_id}/adoptions')
    async def save_adoption(request: Request, review_id: str):
        try:
            payload = await request.json()
        except ValueError:
            raise StoreError(422, 'adoption_invalid', '建议动作须为JSON对象。') from None
        if not isinstance(payload, dict) or set(payload) != {'suggestion_id', 'decision'}:
            raise StoreError(422, 'adoption_invalid', '只接收建议ID与采纳动作；证据和操作者由服务端核验。')
        return facade.save_adoption(request, review_id, payload['suggestion_id'], payload['decision'])

    @app.get('/api/review/{review_id}/adoptions/export')
    def export_adoptions(request: Request, review_id: str):
        from src.services.human_review import annotation_zip
        json_data, csv_data = facade.export_adoptions(request, review_id)
        return Response(annotation_zip(json_data, csv_data), media_type='application/zip',
                        headers={'Content-Disposition': 'attachment; filename="llm-adoption-log.zip"'})

    @app.get('/api/ocr/status')
    def get_ocr_status():
        from src.data_loader.ocr_runtime import ocr_status
        return ocr_status()

    @app.get("/api/auth/me")
    def me(request: Request):
        return facade.identity(request)

    async def credentials(request):
        try:
            if "application/json" in request.headers.get("content-type", ""):
                payload = await request.json()
            else:
                payload = dict(await request.form())
            if not isinstance(payload, dict):
                raise ValueError()
            return payload
        except Exception:
            raise StoreError(422, "invalid_auth_form", "账号表单格式无效。")

    from src.api.account import REFRESH_COOKIE, account_target, register_account_routes, render_account_page

    def wants_auth_json(request):
        return any("application/json" in request.headers.get(name, "") for name in ("accept", "content-type"))

    def auth_response(request, result, payload, *, force_json=False):
        if force_json or wants_auth_json(request):
            response = JSONResponse({"user": jsonable_encoder(result["user"]), "expires_in": result["expires_in"]})
        else:
            response = RedirectResponse(account_target(payload.get("next")), status_code=303)
        secure = request.url.scheme == "https"
        response.set_cookie(AUTH_COOKIE, result["access_token"], httponly=True, samesite="lax", path="/", max_age=result["expires_in"], secure=secure)
        from src.api.account import REFRESH_COOKIE
        if result.get("refresh_token"):
            response.set_cookie(REFRESH_COOKIE, result["refresh_token"], httponly=True,
                samesite="lax", path="/api/auth", max_age=result["refresh_expires_in"], secure=secure)
        else:
            response.delete_cookie(REFRESH_COOKIE, path="/api/auth")
        response.headers["Cache-Control"] = "no-store"
        return response

    async def submit_credentials(request, mode, authenticate):
        payload = await credentials(request)
        email = payload.get("login") or payload.get("email") or ""
        try:
            result = authenticate(email, payload.get("password") or "")
        except StoreError as error:
            if payload.get("from_account") != "1" or wants_auth_json(request):
                raise
            return render_account_page(mode=mode, target=payload.get("next"), error=error.message,
                                       email=email[:254] if isinstance(email, str) else "",
                                       status_code=error.status_code)
        return auth_response(request, result, payload)

    @app.post("/api/auth/register")
    async def register(request: Request):
        return await submit_credentials(request, "register", facade.auth.register)

    @app.post("/api/auth/login")
    async def login(request: Request):
        return await submit_credentials(request, "login", facade.auth.login)

    @app.post("/api/auth/logout")
    def logout(request: Request):
        facade.auth.logout(request.cookies.get(AUTH_COOKIE), request.cookies.get(REFRESH_COOKIE))
        response = RedirectResponse("/ui/08-auth-library/", status_code=303)
        response.delete_cookie(AUTH_COOKIE, path="/")
        response.delete_cookie(REFRESH_COOKIE, path="/api/auth")
        response.headers["Cache-Control"] = "no-store"
        return response

    register_account_routes(app, facade, credentials, auth_response)

    @app.post("/api/auth/claim")
    def claim(request: Request):
        return facade.claim(request)

    def _review_json_response(result: dict) -> JSONResponse:
        meta = facade.persistence_metrics.get(result["review_id"], {})
        # Persistence is mutable operational metadata, outside the immutable review snapshot.
        response = JSONResponse(jsonable_encoder(result))
        response.headers["X-Persisted"] = str(bool(meta.get("persisted", False))).lower()
        response.headers["X-Persistence-Status"] = meta.get("status", "unknown")
        if meta.get("database_seconds") is not None:
            response.headers["X-Persistence-Seconds"] = str(meta["database_seconds"])
        return response

    @app.post("/api/review")
    def review(request: Request, file: UploadFile = File(...), mode: str = Form("rule_based"), contract_id: str = Form(""),
               scenario: str = Form(""), stance: str = Form("neutral"), orchestration: str = Form(""),
               rag_calibrate: bool = Form(False), base_review_id: str = Form("")):
        try:
            data = file.file.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise StoreError(413, "file_too_large", "文件超过5 MiB上限。")
            result = facade.review_bytes(request, data, file.filename or "", mode=mode, contract_id=contract_id or None,
                                         scenario_override=scenario, stance=stance, orchestration=orchestration,
                                         rag_calibrate=rag_calibrate, base_review_id=base_review_id or None)
            return _review_json_response(result)
        finally:
            file.file.close()

    @app.post("/api/review/text")
    async def review_text_api(request: Request):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        result = facade.review_pasted_text(
            request,
            str(payload.get("text") or ""),
            title=str(payload.get("title") or ""),
            mode=str(payload.get("mode") or "rule_based"),
            contract_id=str(payload.get("contract_id") or "") or None,
            base_review_id=str(payload.get("base_review_id") or "") or None,
            scenario_override=str(payload.get("scenario") or ""),
            stance=str(payload.get("stance") or "neutral"),
            orchestration=str(payload.get("orchestration") or ""),
            rag_calibrate=bool(payload.get("rag_calibrate")),
        )
        return _review_json_response(result)

    @app.get("/api/dashboard/action-center")
    def dashboard_action_center_api(request: Request):
        return facade.action_center(request)

    @app.get("/api/review/{review_id}")
    def get_review(request: Request, review_id: str, archived: bool = False):
        if archived:
            return facade.archived_review(request, review_id)
        return facade.get_review(request, review_id)

    @app.get("/api/review/{review_id}/original-page/{page_number}")
    def original_page(request: Request, review_id: str, page_number: int, archived: bool = False):
        payload = (facade.archived_review(request, review_id) if archived
                   else facade.get_review(request, review_id, flush_pending=False))
        png = service.original_pdf_page(review_id, page_number, payload.get("input_sha256"))
        return Response(png, media_type="image/png", headers={
            "Cache-Control": "private, no-store",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
        })

    @app.get("/api/review/{review_id}/findings")
    def finding_reviews(request: Request, review_id: str, archived: bool = False):
        return JSONResponse(facade.finding_reviews(request, review_id, archived=archived),
                            headers={"Cache-Control": "private, no-store"})

    @app.get("/api/review/{review_id}/findings/report.html")
    def finding_review_report(request: Request, review_id: str, archived: bool = False):
        from src.services.finding_review_report import CHECKLIST_CSP, render_review_checklist

        items = facade.finding_reviews(request, review_id, archived=archived)["items"]
        snapshot = (facade.archived_review(request, review_id) if archived
                    else facade.get_review(request, review_id, flush_pending=False))
        html = render_review_checklist(snapshot, items, archived=archived)
        return Response(html, media_type="text/html", headers={
            "Content-Disposition": f'attachment; filename="review-{review_id}-checklist.html"',
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": CHECKLIST_CSP,
        })

    @app.put("/api/review/{review_id}/findings/{finding_id}/human-review")
    def save_finding_review(request: Request, review_id: str, finding_id: int, payload: dict):
        if set(payload) != {"note", "confirmed"}:
            raise StoreError(422, "invalid_finding_review", "请仅提交人工意见与确认状态。")
        return facade.save_finding_review(request, review_id, finding_id, payload["note"],
                                          confirmed=payload["confirmed"])

    @app.post('/api/review/batch')
    def batch_review(request: Request, files: list[UploadFile] = File(...), roles: str = Form('{}'),
                     inspect_only: bool = Form(False), stance: str = Form("neutral"),
                     rag_calibrate: bool = Form(False)):
        from src.services.batch_review import MAX_BATCH_BYTES, MAX_BATCH_FILES
        try:
            if not 1 <= len(files) <= MAX_BATCH_FILES:
                raise ReviewError(413, 'batch_file_limit', '合同包须为1至20件，请拆分后提交。')
            try:
                selected_roles = json.loads(roles)
            except (ValueError, TypeError):
                raise ReviewError(422, 'invalid_batch_roles', '角色须为文件名与角色的JSON对象。') from None
            inputs = []
            for file in files:
                cap = MAX_BATCH_BYTES if Path(file.filename or '').suffix.lower() == '.zip' else MAX_FILE_BYTES
                data = file.file.read(cap + 1)
                if len(data) > cap and cap == MAX_BATCH_BYTES:
                    raise ReviewError(413, 'batch_byte_limit', '上传文件超出字节上限，请拆分后提交。')
                inputs.append((file.filename or '', data))
            return facade.review_batch(request, inputs, selected_roles, inspect_only=inspect_only,
                                       stance=stance, rag_calibrate=rag_calibrate)
        finally:
            for file in files:
                file.file.close()

    @app.get("/api/review/{review_id}/report")
    def report(request: Request, review_id: str, archived: bool = False):
        if archived:
            payload = facade.archived_review(request, review_id)
            return Response(payload.get("report_markdown") or "", media_type="text/markdown; charset=utf-8",
                            headers={"Content-Disposition": 'attachment; filename="review-' + review_id + '.md"',
                                     "Cache-Control": "no-store"})
        facade.get_review(request, review_id)
        return FileResponse(service.report_path(review_id), media_type="text/markdown; charset=utf-8",
                            filename="review-" + review_id + ".md")

    @app.get("/api/review/{review_id}/report.html")
    def html_report(request: Request, review_id: str, archived: bool = False):
        # Same owner check as every saved-review read; never expose a Gradio file path.
        payload = get_review(request, review_id, archived)
        from scripts.w28_html_report import render_html, CSP, safe_load_citation_map
        if citation_map_path:
            citation_map = safe_load_citation_map(citation_map_path)
            html = render_html(payload, citation_map, allow_default_map=False)
        else:
            html = render_html(payload)
        return Response(html, media_type="text/html; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="review-' + review_id + '.html"',
                                 "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                                 "Cache-Control": "no-store"})

    @app.get("/api/review/{review_id}/report.docx")
    def docx_report(
        request: Request,
        review_id: str,
        archived: bool = False,
        selected_rewrites: str | None = None,
        variant: str = "annotated",
    ):
        clean_variant = str(variant or "annotated").strip().lower()
        if clean_variant not in {"annotated", "revised"}:
            raise StoreError(
                422,
                "invalid_docx_variant",
                "Word 导出类型仅支持 annotated（批注版）或 revised（修订二稿版）。",
            )
        parsed_indices: list[int] | None
        if selected_rewrites is None:
            parsed_indices = None
        else:
            raw_sel = str(selected_rewrites).strip()
            if not raw_sel or raw_sel.lower() == "none":
                parsed_indices = []
            else:
                parsed_indices = []
                for token in raw_sel.split(","):
                    part = token.strip()
                    if not part or not part.isdigit():
                        raise StoreError(422, "invalid_selected_rewrites", "selected_rewrites 须为逗号分隔的非负整数索引。")
                    parsed_indices.append(int(part))

        payload = get_review(request, review_id, archived)
        from src.services.docx_export import build_annotated_docx, build_revised_docx

        human_items = None
        try:
            human_items = facade.finding_reviews(request, review_id, archived=archived).get("items")
        except StoreError:
            human_items = None
        original = service.original_input_bytes(review_id, payload.get("input_sha256"))
        source_docx = original[1] if original and original[0] == ".docx" else None
        if clean_variant == "revised":
            content = build_revised_docx(
                payload,
                source_docx_bytes=source_docx,
                selected_rewrite_indices=parsed_indices,
            )
            dl_name = f"review-{review_id}-revised.docx"
        else:
            content = build_annotated_docx(
                payload,
                source_docx_bytes=source_docx,
                finding_reviews=human_items,
                selected_rewrite_indices=parsed_indices,
            )
            dl_name = f"review-{review_id}-annotated.docx"
        return Response(
            content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{dl_name}"',
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get('/api/review/{review_id}/direction')
    def direction_annotations(request: Request, review_id: str):
        return facade.direction_annotations(request, review_id)

    @app.get('/api/review/{review_id}/direction.html')
    def direction_download(request: Request, review_id: str):
        from src.ui.direction import offline_html
        value = facade.direction_annotations(request, review_id)
        return Response(offline_html(value), media_type='text/html; charset=utf-8',
            headers={'Content-Disposition': 'attachment; filename="direction-' + review_id + '.html"',
                     'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'",
                     'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})

    @app.get("/api/contracts")
    def contracts(request: Request, title: str = "", contract_type: str = "", date_from: str = "", date_to: str = "",
                  archived: bool = False, scenario: str = ""):
        return facade.library(request, title, contract_type, date_from, date_to, archived=archived, scenario=scenario)

    @app.get("/api/contracts/{contract_id}")
    def get_contract(request: Request, contract_id: str):
        return facade.repository.get(contract_id, facade.principal(request))

    @app.delete("/api/contracts/{contract_id}")
    def archive(request: Request, contract_id: str, confirmed: bool = False):
        return facade.delete_contract(request, contract_id, confirmed)

    @app.get("/api/contracts/{contract_id}/export")
    def export(request: Request, contract_id: str, confirmed: bool = False):
        facade.export_link(request, contract_id, confirmed)
        result = facade.repository.export(contract_id, facade.principal(request))
        return Response(json.dumps(result, ensure_ascii=False, indent=2), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="contract-' + contract_id + '.json"',
                                 "Cache-Control": "private, no-store"})

    @app.get("/api/analytics")
    def analytics(request: Request, start_date: str | None = None, end_date: str | None = None):
        return facade.analytics(request, start_date=start_date, end_date=end_date)

    @app.get("/api/analytics/counterparties")
    def analytics_counterparties_api(
        request: Request,
        query: str = "",
        start_date: str | None = None,
        end_date: str | None = None,
    ):
        return facade.counterparty_profiles(request, query=query, start_date=start_date, end_date=end_date)

    @app.post("/api/analytics/executive-brief")
    def generate_executive_brief_api(request: Request, payload: dict | None = None):
        _confirmed_cloud_payload(payload)
        return facade.generate_executive_brief(request)

    @app.get("/api/analytics/executive-brief.html")
    def download_executive_brief_html(request: Request):
        from src.agents.portfolio_brief_llm import BRIEF_HTML_CSP, render_portfolio_brief_html

        brief = facade.get_cached_executive_brief(request)
        html_doc = render_portfolio_brief_html(brief, standalone=True)
        return Response(
            html_doc,
            media_type="text/html; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="executive-risk-brief.html"',
                "Content-Security-Policy": BRIEF_HTML_CSP,
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/analytics/executive-brief.docx")
    def download_executive_brief_docx(request: Request):
        from src.agents.portfolio_brief_llm import build_portfolio_brief_docx

        brief = facade.get_cached_executive_brief(request)
        doc_bytes = build_portfolio_brief_docx(brief)
        return Response(
            doc_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": 'attachment; filename="executive-risk-brief.docx"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/custom-rules")
    def list_custom_rules(request: Request):
        return facade.list_custom_rules(request)

    @app.post("/api/custom-rules")
    async def create_custom_rule(request: Request):
        try:
            payload = await request.json()
        except Exception:
            raise StoreError(422, "invalid_custom_rule", "请提交有效的 JSON 红线配置。") from None
        if not isinstance(payload, dict):
            raise StoreError(422, "invalid_custom_rule", "红线配置必须为 JSON 对象。")
        return facade.add_custom_rule(
            request,
            str(payload.get("name") or ""),
            payload.get("keywords") or "",
            risk_level=str(payload.get("risk_level") or "中"),
            advice=str(payload.get("advice") or ""),
        )

    @app.post("/api/custom-rules/presets")
    def create_preset_custom_rules(request: Request):
        return facade.add_custom_rule_presets(request)

    @app.post("/api/custom-rules/packs/{pack_key}")
    def apply_industry_custom_rule_pack(request: Request, pack_key: str):
        return facade.add_custom_rule_pack(request, pack_key)

    @app.get("/api/custom-rules/export")
    def export_custom_rules_json(request: Request):
        return JSONResponse(facade.export_custom_rules(request), headers={"Cache-Control": "private, no-store"})

    @app.post("/api/custom-rules/import")
    async def import_custom_rules_json(request: Request):
        try:
            payload = await request.json()
        except Exception:
            raise StoreError(422, "invalid_custom_rule", "请提交有效的 JSON 红线规则包。") from None
        return facade.import_custom_rules(request, payload)

    @app.delete("/api/custom-rules/{rule_id}")
    def remove_custom_rule(request: Request, rule_id: str):
        return facade.delete_custom_rule(request, rule_id)

    @app.get("/api/dashboard")
    def dashboard(request: Request):
        return facade.overview(request)

    @app.get("/api/obligations")
    def obligations(request: Request):
        return facade.obligations(request)

    @app.post("/api/obligations")
    async def obligation(request: Request):
        payload = await request.json()
        if 'selections' in payload:
            return facade.add_obligation_candidates(request, payload.get('review_id', ''), payload['selections'])
        return facade.add_obligation(request, payload.get("contract_id", ""), payload.get("description") or payload.get("content", ""),
                                     payload.get("due_date", ""), payload.get("source_note", ""),
                                     **{key: payload[key] for key in ("source_review_id", "source_clause_index") if key in payload})

    @app.patch("/api/obligations/{obligation_id}")
    def change_obligation(request: Request, obligation_id: str, payload: dict):
        return facade.change_obligation(request, obligation_id, action=payload.get("action"),
            expected_revision=payload.get("expected_revision"), due_date=payload.get("due_date"),
            source_note=payload.get("source_note"))

    @app.get("/api/contracts/{contract_id}/due-date")
    def due_date_candidate(request: Request, contract_id: str, review_id: str = ""):
        return facade.due_date_candidate(request, contract_id, review_id or None)

    @app.post("/api/reminders/run")
    def run_reminders(request: Request):
        return facade.run_reminders(request)

    @app.get("/api/compare")
    def saved_comparison(request: Request, left_id: str = "", right_id: str = ""):
        if bool(left_id) != bool(right_id) or (left_id and left_id == right_id):
            raise ComparisonInputError("请选择同一合同的两次不同审查。")
        saved = facade.saved_comparison(request, left_id or None, right_id or None)
        if saved is None:
            raise StoreError(404, "comparison_not_found", "未找到当前身份可访问的已保存比较。")
        return saved

    @app.post("/api/compare")
    def compare(request: Request, payload: dict):
        left, right = payload.get("left_id"), payload.get("right_id")
        if not isinstance(left, str) or not isinstance(right, str):
            raise ComparisonInputError("请选择同一合同的两次不同审查。")
        return facade.compare(request, left_id=left, right_id=right)

    @app.post("/api/compare/llm-analysis")
    def compare_llm_analysis(request: Request, payload: dict | None = None):
        payload = _confirmed_cloud_payload(payload)
        left, right = payload.get("left_id"), payload.get("right_id")
        stance = str(payload.get("stance") or "neutral").strip()
        if not isinstance(left, str) or not isinstance(right, str) or not left.strip() or not right.strip():
            raise ComparisonInputError("请选择同一合同的两次不同审查。")
        return facade.analyze_comparison_llm(request, left_id=left.strip(), right_id=right.strip(), stance=stance)

    @app.post("/api/review/{review_id}/qa")
    def review_qa(request: Request, review_id: str, payload: dict | None = None):
        payload = _confirmed_cloud_payload(payload)
        return facade.ask_review_question(
            request,
            review_id,
            payload.get("question") or "",
            clause_index=payload.get("clause_index"),
            stance=str(payload.get("stance") or "neutral").strip(),
            history=payload.get("history") if isinstance(payload.get("history"), list) else None,
        )

    @app.post("/api/review/{review_id}/draft-missing")
    def review_draft_missing(request: Request, review_id: str, payload: dict | None = None):
        body = _confirmed_cloud_payload(payload)
        target_labels = body.get("target_labels")
        if target_labels is not None and not isinstance(target_labels, list):
            raise StoreError(422, "invalid_draft_input", "target_labels 必须是条款名称列表。")
        stance = str(body.get("stance") or "neutral").strip() or "neutral"
        return facade.draft_missing_clauses(
            request,
            review_id,
            target_labels=target_labels,
            stance=stance,
        )

    @app.post("/api/review/{review_id}/export-completed.docx")
    def review_export_completed_docx(request: Request, review_id: str, payload: dict | None = None):
        if payload is not None and not isinstance(payload, dict):
            raise StoreError(422, "invalid_completed_export_input", "请提交有效的 JSON 定稿导出参数。")
        body = payload or {}
        selected_rewrites = body.get("selected_rewrites")
        if selected_rewrites is not None and not isinstance(selected_rewrites, list):
            raise StoreError(422, "invalid_completed_export_input", "selected_rewrites 必须是列表。")
        blank_fills = body.get("blank_fills")
        if blank_fills is not None and not isinstance(blank_fills, dict):
            raise StoreError(422, "invalid_completed_export_input", "blank_fills 必须是键值映射对象。")
        drafted_clauses = body.get("drafted_clauses")
        if drafted_clauses is not None and not isinstance(drafted_clauses, list):
            raise StoreError(422, "invalid_completed_export_input", "drafted_clauses 必须是列表。")
        rewrite_overrides = body.get("rewrite_overrides")
        if rewrite_overrides is not None and not isinstance(rewrite_overrides, dict):
            raise StoreError(422, "invalid_completed_export_input", "rewrite_overrides 必须是映射对象。")
        docx_bytes = facade.export_completed_docx(
            request,
            review_id,
            selected_rewrite_indices=selected_rewrites,
            blank_fills=blank_fills,
            drafted_clauses=drafted_clauses,
            rewrite_overrides=rewrite_overrides,
        )
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        name = f"completed-{safe_id}.docx"
        return Response(
            docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.post("/api/review/batch/cross-analysis")
    def batch_cross_analysis(request: Request, payload: dict | None = None):
        payload = _confirmed_cloud_payload(payload)
        return facade.analyze_batch_conflicts(
            request,
            payload.get("review_ids"),
            roles=payload.get("roles") if isinstance(payload.get("roles"), dict) else None,
            stance=str(payload.get("stance") or "neutral").strip(),
        )

    @app.post("/api/contracts/{contract_id}/obligations-llm")
    def contract_obligations_llm(request: Request, contract_id: str, payload: dict | None = None):
        payload = _confirmed_cloud_payload(payload)
        review_id = str(payload.get("review_id") or "").strip()
        return facade.extract_contract_obligations_llm(request, contract_id, review_id=review_id or None)

    def _saved_comparison_with_impact(request: Request, left_id: str, right_id: str):
        if not left_id or not right_id or left_id == right_id:
            raise ComparisonInputError("请选择同一合同的两次不同审查。")
        saved = facade.saved_comparison(request, left_id, right_id)
        if saved is None:
            raise StoreError(404, "comparison_not_found", "未找到当前身份可访问的已保存比较。")
        from src.version_diff.revision_report import build_revision_impact

        left_review = right_review = None
        try:
            left_review = facade.get_review(request, left_id, flush_pending=False)
            right_review = facade.get_review(request, right_id, flush_pending=False)
        except StoreError:
            pass
        impact = build_revision_impact(saved, left_review=left_review, right_review=right_review)
        return saved, impact

    @app.get("/api/compare/export.html")
    def compare_export_html(request: Request, left_id: str = "", right_id: str = ""):
        saved, impact = _saved_comparison_with_impact(request, left_id, right_id)
        from src.version_diff.revision_report import DIFF_HTML_CSP, render_diff_html

        html_doc = render_diff_html(saved, impact)
        name = f"compare-{left_id[:8]}-{right_id[:8]}.html"
        return Response(
            html_doc,
            media_type="text/html; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "Content-Security-Policy": DIFF_HTML_CSP,
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/compare/export.docx")
    def compare_export_docx(request: Request, left_id: str = "", right_id: str = ""):
        saved, impact = _saved_comparison_with_impact(request, left_id, right_id)
        from src.version_diff.revision_report import build_diff_docx

        docx_bytes = build_diff_docx(saved, impact)
        name = f"compare-{left_id[:8]}-{right_id[:8]}.docx"
        return Response(
            docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.post("/api/review/{review_id}/negotiation-letter")
    def create_negotiation_letter(request: Request, review_id: str, payload: dict | None = None):
        body = _confirmed_cloud_payload(payload)
        selected_rewrites = body.get("selected_rewrites")
        if selected_rewrites is not None and not isinstance(selected_rewrites, list):
            raise StoreError(422, "invalid_negotiation_input", "selected_rewrites 必须是列表。")
        drafted_clauses = body.get("drafted_clauses")
        if drafted_clauses is not None and not isinstance(drafted_clauses, list):
            raise StoreError(422, "invalid_negotiation_input", "drafted_clauses 必须是列表。")
        return facade.generate_negotiation_letter(
            request,
            review_id,
            stance=str(body.get("stance") or "neutral").strip() or "neutral",
            tone=str(body.get("tone") or "balanced").strip() or "balanced",
            counterparty_name=str(body.get("counterparty_name") or "").strip(),
            selected_rewrite_indices=selected_rewrites,
            drafted_clauses=drafted_clauses,
        )

    @app.get("/api/review/{review_id}/negotiation-letter.md")
    def download_negotiation_letter_md(request: Request, review_id: str):
        letter = facade.get_cached_negotiation_letter(request, review_id)
        from src.agents.negotiation_letter_llm import render_negotiation_letter_markdown

        md_text = render_negotiation_letter_markdown(letter)
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        return Response(
            md_text,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="negotiation-{safe_id}.md"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/review/{review_id}/negotiation-letter.docx")
    def download_negotiation_letter_docx(request: Request, review_id: str):
        letter = facade.get_cached_negotiation_letter(request, review_id)
        from src.agents.negotiation_letter_llm import build_negotiation_letter_docx

        docx_bytes = build_negotiation_letter_docx(letter)
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        return Response(
            docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="negotiation-{safe_id}.docx"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/library/ledger")
    def get_library_ledger(request: Request, query: str = "", scenario: str = "", risk_level: str = ""):
        return facade.library_ledger(request, query=query, scenario=scenario, risk_level=risk_level)

    @app.get("/api/library/ledger.csv")
    def download_library_ledger_csv(request: Request, query: str = "", scenario: str = "", risk_level: str = ""):
        csv_bytes = facade.export_library_ledger_csv(request, query=query, scenario=scenario, risk_level=risk_level)
        return Response(
            csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="contract-key-terms-ledger.csv"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.post("/api/review/{review_id}/export-revised.docx")
    def export_revised_docx_api(request: Request, review_id: str, payload: dict | None = None):
        if payload is not None and not isinstance(payload, dict):
            raise StoreError(422, "invalid_revised_export_input", "请提交有效的 JSON 修订导出参数。")
        body = payload or {}
        selected_rewrites = body.get("selected_rewrites")
        if selected_rewrites is not None and not isinstance(selected_rewrites, list):
            raise StoreError(422, "invalid_revised_export_input", "selected_rewrites 必须是列表。")
        rewrite_overrides = body.get("rewrite_overrides")
        if rewrite_overrides is not None and not isinstance(rewrite_overrides, dict):
            raise StoreError(422, "invalid_revised_export_input", "rewrite_overrides 必须是映射对象。")
        variant = str(body.get("variant") or "revised").strip().lower()
        docx_bytes = facade.export_revised_docx_with_overrides(
            request,
            review_id,
            selected_rewrite_indices=selected_rewrites,
            rewrite_overrides=rewrite_overrides,
            variant=variant,
        )
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        dl_name = f"review-{safe_id}-{variant}.docx"
        return Response(
            docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{dl_name}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/clause-library")
    def list_clause_library_api(request: Request, query: str = "", category: str = ""):
        return facade.list_clause_library(request, query=query, category=category)

    @app.post("/api/clause-library")
    async def create_clause_library_api(request: Request):
        try:
            payload = await request.json()
        except Exception:
            raise StoreError(422, "invalid_clause_library", "请提交有效的 JSON 标准条款配置。") from None
        if not isinstance(payload, dict):
            raise StoreError(422, "invalid_clause_library", "标准条款配置必须为 JSON 对象。")
        return facade.add_clause_library_item(
            request,
            str(payload.get("title") or ""),
            str(payload.get("content") or ""),
            category=str(payload.get("category") or "通用条款"),
            tags=payload.get("tags"),
            source_note=str(payload.get("source_note") or ""),
        )

    @app.post("/api/clause-library/presets")
    def add_clause_library_presets_api(request: Request):
        return facade.add_clause_library_presets(request)

    @app.get("/api/clause-library/export")
    def export_clause_library_api(request: Request):
        return JSONResponse(facade.export_clause_library(request), headers={"Cache-Control": "private, no-store"})

    @app.post("/api/clause-library/import")
    async def import_clause_library_api(request: Request):
        try:
            payload = await request.json()
        except Exception:
            raise StoreError(422, "invalid_clause_library", "请提交有效的 JSON 条款包。") from None
        return facade.import_clause_library(request, payload)

    @app.delete("/api/clause-library/{clause_id}")
    def delete_clause_library_api(request: Request, clause_id: str):
        return facade.delete_clause_library_item(request, clause_id)

    @app.get("/api/obligations/calendar.ics")
    def download_obligations_ics_api(request: Request, contract_id: str = "", include_closed: bool = False):
        ics_bytes = facade.export_obligations_ics(
            request,
            contract_id=contract_id or None,
            include_closed=include_closed,
        )
        return Response(
            ics_bytes,
            media_type="text/calendar; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="contract-obligations.ics"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.post("/api/obligations/batch")
    def batch_change_obligations_api(request: Request, payload: dict):
        if not isinstance(payload, dict):
            raise StoreError(422, "invalid_batch_obligations", "请提交有效的 JSON 批量维护请求。")
        return facade.batch_change_obligations(
            request,
            payload.get("obligation_ids"),
            action=str(payload.get("action") or ""),
            shift_days=payload.get("shift_days"),
            source_note=payload.get("source_note"),
        )

    @app.post("/api/review/batch/export.zip")
    def export_batch_dossier_zip_api(request: Request, payload: dict):
        if not isinstance(payload, dict):
            raise StoreError(422, "invalid_batch_export", "请提交有效的 JSON 合同包导出参数。")
        zip_bytes = facade.export_batch_dossier_zip(
            request,
            payload.get("review_ids"),
            roles=payload.get("roles") if isinstance(payload.get("roles"), dict) else None,
            conflict_analysis=payload.get("conflict_analysis") if isinstance(payload.get("conflict_analysis"), dict) else None,
            batch_overview=payload.get("batch_overview") if isinstance(payload.get("batch_overview"), dict) else None,
        )
        return Response(
            zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="contract-package-dossier.zip"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/playbooks")
    def list_playbooks_api(request: Request):
        return facade.list_playbooks(request)

    @app.post("/api/playbooks")
    async def create_playbook_api(request: Request):
        try:
            payload = await request.json()
        except Exception:
            raise StoreError(422, "invalid_playbook", "请提交有效的 JSON 策略包配置。") from None
        if not isinstance(payload, dict):
            raise StoreError(422, "invalid_playbook", "策略包配置必须为 JSON 对象。")
        return facade.add_playbook(
            request,
            str(payload.get("name") or ""),
            scenario=str(payload.get("scenario") or "auto"),
            stance=str(payload.get("stance") or "neutral"),
            orchestration=str(payload.get("orchestration") or "multi_specialist"),
            rag_calibrate=bool(payload.get("rag_calibrate")),
            custom_rule_pack=str(payload.get("custom_rule_pack") or ""),
            load_presets=bool(payload.get("load_presets")),
            description=str(payload.get("description") or ""),
        )

    @app.delete("/api/playbooks/{playbook_id}")
    def delete_playbook_api(request: Request, playbook_id: str):
        return facade.delete_playbook(request, playbook_id)

    @app.post("/api/playbooks/{playbook_id}/apply")
    def apply_playbook_api(request: Request, playbook_id: str):
        return facade.apply_playbook(request, playbook_id)

    @app.get("/api/contracts/{contract_id}/evolution")
    def contract_evolution_api(request: Request, contract_id: str):
        return facade.contract_evolution(request, contract_id)

    @app.get("/api/review/{review_id}/archive.zip")
    def download_single_review_archive_zip(request: Request, review_id: str, archived: bool = False):
        zip_bytes = facade.export_single_review_archive_zip(
            request,
            review_id,
            archived=archived,
            citation_map_path=citation_map_path,
        )
        safe_id = "".join(ch for ch in str(review_id) if ch.isalnum() or ch in "-_")[:16] or "review"
        return Response(
            zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="contract-archive-{safe_id}.zip"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/library/risk-bundle.zip")
    def download_library_risk_bundle_zip(request: Request, query: str = "", scenario: str = "", risk_level: str = ""):
        zip_bytes = facade.export_library_risk_bundle_zip(
            request,
            query=query,
            scenario=scenario,
            risk_level=risk_level,
        )
        return Response(
            zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="library-risk-bundle.zip"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.post("/api/review/{review_id}/redaction-preview")
    async def preview_redaction_api(request: Request, review_id: str):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        categories = payload.get("categories")
        custom_text = payload.get("custom_text")
        return facade.preview_redaction(
            request,
            review_id,
            categories=categories if isinstance(categories, list) else None,
            custom_text=str(custom_text) if custom_text is not None else None,
        )

    @app.post("/api/review/{review_id}/redacted-export")
    async def export_redacted_contract_api(request: Request, review_id: str):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        fmt = str(payload.get("format") or "docx")
        categories = payload.get("categories")
        custom_text = payload.get("custom_text")
        data, filename, media_type, _ = facade.export_redacted_contract(
            request,
            review_id,
            export_format=fmt,
            categories=categories if isinstance(categories, list) else None,
            custom_text=str(custom_text) if custom_text is not None else None,
        )
        return Response(
            data,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/library/clause-search")
    def library_clause_search_api(request: Request, q: str = "", risk_level: str = ""):
        return facade.search_library_clauses(request, query=q, risk_level=risk_level)

    @app.get("/api/library/tags")
    def list_contracts_tags_api(request: Request, tag: str = ""):
        return facade.list_contract_tags(request, tag=tag)

    @app.put("/api/contracts/{contract_id}/tags")
    async def save_contract_tags_api(request: Request, contract_id: str):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        return facade.save_contract_tags(
            request,
            contract_id,
            tags=payload.get("tags"),
            note=str(payload.get("note") or ""),
        )

    @app.get("/api/review/{review_id}/signoff")
    def get_signoff_api(request: Request, review_id: str):
        return facade.get_signoff(request, review_id)

    @app.post("/api/review/{review_id}/signoff")
    async def save_signoff_api(request: Request, review_id: str):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        return facade.save_signoff(
            request,
            review_id,
            decision=str(payload.get("decision") or ""),
            conditions=payload.get("conditions"),
            comment=str(payload.get("comment") or ""),
            approver=str(payload.get("approver") or ""),
        )

    @app.get("/api/review/{review_id}/signoff.docx")
    def download_signoff_docx_api(request: Request, review_id: str):
        data, filename, media_type = facade.export_signoff_document(request, review_id, export_format="docx")
        return Response(
            data,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/review/{review_id}/signoff.html")
    def download_signoff_html_api(request: Request, review_id: str):
        data, filename, media_type = facade.export_signoff_document(request, review_id, export_format="html")
        return Response(
            data,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/templates")
    def list_templates_api():
        return facade.list_contract_templates()

    @app.post("/api/templates/{template_id}/render")
    async def render_template_api(request: Request, template_id: str):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        fields = payload.get("fields") if isinstance(payload.get("fields"), dict) else payload
        output_format = str(payload.get("output_format") or "json")
        res = facade.render_contract_template(
            request,
            template_id,
            fields=fields,
            output_format=output_format,
            mode=str(payload.get("mode") or "rule_based"),
            stance=str(payload.get("stance") or "neutral"),
            orchestration=str(payload.get("orchestration") or ""),
            rag_calibrate=bool(payload.get("rag_calibrate")),
        )
        if output_format.strip().lower() == "docx":
            data, filename, media_type = res
            return Response(
                data,
                media_type=media_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Content-Type-Options": "nosniff",
                    "Cache-Control": "private, no-store",
                },
            )
        return res

    @app.get("/api/audit-logs")
    def list_audit_logs_api(request: Request, action: str = "", limit: int = 100):
        return facade.list_audit_logs(request, action=action, limit=limit)

    @app.get("/api/audit-logs/export.csv")
    def export_audit_logs_csv_api(request: Request, action: str = ""):
        csv_bytes = facade.export_audit_logs_csv(request, action=action)
        return Response(
            csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="compliance-audit-logs.csv"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @app.post("/api/contracts/compare-matrix")
    async def compare_contracts_matrix_api(request: Request):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        fmt = str(payload.get("format") or "json")
        review_ids = payload.get("review_ids") if isinstance(payload.get("review_ids"), list) else []
        res = facade.compare_contracts_matrix(request, review_ids, export_format=fmt)
        if fmt.strip().lower() == "csv":
            data, filename, media_type = res
            return Response(
                data,
                media_type=media_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Content-Type-Options": "nosniff",
                    "Cache-Control": "private, no-store",
                },
            )
        return res

    @app.post("/api/review/{review_id}/amendment")
    async def generate_amendment_api(request: Request, review_id: str):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        fmt = str(payload.get("output_format") or "json")
        res = facade.generate_amendment(
            request,
            review_id,
            doc_type=str(payload.get("doc_type") or "supplement"),
            extend_months=payload.get("extend_months"),
            effective_date=str(payload.get("effective_date") or ""),
            custom_clauses=str(payload.get("custom_clauses") or ""),
            facts=payload.get("facts"),
            facts_confirmed=payload.get("facts_confirmed") is True,
            output_format=fmt,
            mode=str(payload.get("mode") or "rule_based"),
            association=str(payload.get("association") or "standalone"),
        )
        if fmt.strip().lower() == "docx":
            data, filename, media_type = res
            return Response(
                data,
                media_type=media_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Content-Type-Options": "nosniff",
                    "Cache-Control": "private, no-store",
                },
            )
        return res

    @app.get("/api/statutes/search")
    def search_statutes_api(request: Request, q: str = "", law: str = "", limit: int = 20):
        return facade.search_statutes(request, query=q, law_filter=law, limit=limit)

    @app.get("/api/statutes/sync/status")
    def law_sync_status_api(request: Request):
        return facade.law_sync_status(request)

    @app.post("/api/statutes/sync/check")
    async def law_sync_check_api(request: Request):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        return facade.check_law_updates(request, confirmed_online=payload.get("confirmed_online") is True)

    @app.post("/api/statutes/sync/run")
    async def law_sync_run_api(request: Request):
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        return facade.sync_online_laws(request, confirmed_online=payload.get("confirmed_online") is True)

    @app.get("/api/workspace/config-backup.zip")
    def export_workspace_config_backup_api(request: Request):
        zip_bytes = facade.export_workspace_config_backup(request)
        return Response(
            zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="workspace-config-backup.zip"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    def read_config_backup(file: UploadFile):
        try:
            data = file.file.read(MAX_FILE_BYTES + 1)
        finally:
            file.file.close()
        return data

    @app.post("/api/workspace/config-restore/preview")
    def preview_workspace_config_backup_api(request: Request, file: UploadFile = File(...)):
        return facade.preview_workspace_config_backup(request, read_config_backup(file))

    @app.post("/api/workspace/config-restore")
    async def restore_workspace_config_backup_api(request: Request):
        form = await request.form()
        file = form.get("file")
        if not hasattr(file, "file"):
            raise ReviewError(422, "invalid_config_backup", "请上传配置备份 ZIP 文件。")
        token_val = form["preview_token"] if "preview_token" in form else None
        token = str(token_val) if token_val is not None else None
        result = facade.restore_workspace_config_backup(request, read_config_backup(file), preview_token=token)
        if result["status"] == "blocked":
            return JSONResponse(status_code=422, content=result)
        return result

    if with_ui:
        from src.ui.workspace import build_workspace
        from src.ui.layout import register_font_assets
        register_font_assets(app)
        from src.ui.layout import SHELL_CSS
        from src.ui.app import THEME
        pages = build_workspace(facade, include_human_review=True, human_review_store=human_review_store)
        for path, blocks in pages.items():
            blocks.queue(default_concurrency_limit=4, max_size=32)
            app = gr.mount_gradio_app(app, blocks, path=path.rstrip("/"), server_name="127.0.0.1",
                css=SHELL_CSS, theme=THEME, footer_links=[], show_error=False,
                enable_monitoring=False, max_file_size=MAX_FILE_BYTES,
                blocked_paths=[str(ROOT / value) for value in ("data", ".venv", "src")])
    return app
