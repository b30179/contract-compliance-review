"""One local FastAPI process serving the API and three Gradio tabs."""
from __future__ import annotations

from src.runtime import ROOT, configure_runtime

configure_runtime()  # Must precede multipart/Gradio imports and their temporary files.

from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
import gradio as gr
import uvicorn

from src.api.routes import create_router
from src.services.review import ReviewService
from src.ui.app import CSS, THEME, build_ui

PORT = int(os.environ.get("CONTRACT_REVIEW_PORT", "17860"))


class UploadBodyLimit:
    """Bound multipart bodies before the parser can spool an unlimited upload."""

    def __init__(self, app, limit: int = 6 * 1024 * 1024):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or scope.get("method") != "POST" or not (
                path == "/api/review" or path.endswith("/gradio_api/upload")):
            return await self.app(scope, receive, send)
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > self.limit:
                raise HTTPException(status_code=413, detail={
                    "code": "upload_body_too_large", "message": "上传请求超过 6 MiB；单份文件上限为 5 MiB。"})
            return message

        try:
            await self.app(scope, bounded_receive, send)
        except HTTPException as error:
            if error.status_code != 413:
                raise
            response = JSONResponse(status_code=413, content={"detail": {
                "code": "upload_body_too_large", "message": "上传请求超过 6 MiB；单份文件上限为 5 MiB。"}})
            await response(scope, receive, send)


def create_app(service: ReviewService | None = None, *, with_ui: bool = True,
               prepare: bool = True) -> FastAPI:
    from src.api.workspace import create_workspace_app
    return create_workspace_app(service, with_ui=with_ui, prepare=prepare)


def create_w3_reference_app(service: ReviewService | None = None, *, with_ui: bool = True,
                            prepare: bool = True) -> FastAPI:
    """Historical factory kept for code comparison; production uses create_app."""
    service = service or ReviewService()

    @asynccontextmanager
    async def lifespan(_app):
        if prepare:
            service.start_preparation()
        yield

    app = FastAPI(title="合同合规辅助审查", version="W3", lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    app.state.review_service = service
    app.add_middleware(UploadBodyLimit)
    app.include_router(create_router(service))
    if with_ui:
        blocks = build_ui(service)
        blocks.queue(default_concurrency_limit=1, max_size=4)
        app = gr.mount_gradio_app(
            app, blocks, path="/", server_name="127.0.0.1", server_port=PORT,
            theme=THEME, css=CSS, show_error=False, max_file_size=5 * 1024 * 1024,
            allowed_paths=[str(ROOT / "data/reviews")],
            blocked_paths=[str(ROOT / relative) for relative in (
                "data/raw", "data/processed", "data/indexes", ".venv", "src")],
            enable_monitoring=False,
        )
    return app


def main() -> None:
    if ROOT != Path.cwd().resolve():
        raise SystemExit("请从项目根目录运行 start.bat，以保持 Windows 索引路径可用。")
    if not 1024 <= PORT <= 65535:
        raise SystemExit("CONTRACT_REVIEW_PORT 必须为 1024 至 65535 的本机可用端口。")
    uvicorn.run(create_app(), host="127.0.0.1", port=PORT, workers=1,
                access_log=False, log_level="info")


if __name__ == "__main__":
    main()
