"""One local FastAPI process serving the API and three Gradio tabs."""
from __future__ import annotations

from src.runtime import ROOT, configure_runtime

configure_runtime()  # Must precede multipart/Gradio imports and their temporary files.

import os
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
import uvicorn

from src.services.review import ReviewService

PORT = int(os.environ.get("CONTRACT_REVIEW_PORT", "17860"))
# 默认只绑本机；容器或需要外部访问时用 CONTRACT_REVIEW_HOST 显式覆盖。
HOST = (os.environ.get("CONTRACT_REVIEW_HOST") or "127.0.0.1").strip()


class UploadBodyLimit:
    """Bound multipart bodies before the parser can spool an unlimited upload."""

    def __init__(self, app, limit: int = 6 * 1024 * 1024):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or scope.get("method") != "POST" or not (
                path in {"/api/review", "/api/review/batch"} or path.endswith("/gradio_api/upload")):
            return await self.app(scope, receive, send)
        size = 0
        limit = 106 * 1024 * 1024 if path == '/api/review/batch' else self.limit
        message_text = ('合同包上传请求超过106 MiB，请拆分后提交。' if path == '/api/review/batch'
                        else '上传请求超过 6 MiB；单份文件上限为 5 MiB。')

        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > limit:
                raise HTTPException(status_code=413, detail={
                    "code": "upload_body_too_large", "message": message_text})
            return message

        try:
            await self.app(scope, bounded_receive, send)
        except HTTPException as error:
            if error.status_code != 413:
                raise
            response = JSONResponse(status_code=413, content={"detail": {
                "code": "upload_body_too_large", "message": message_text}})
            await response(scope, receive, send)


def create_app(service: ReviewService | None = None, *, with_ui: bool = True,
               prepare: bool = True) -> FastAPI:
    from src.api.workspace import create_workspace_app
    return create_workspace_app(service, with_ui=with_ui, prepare=prepare)


def create_w3_reference_app(service: ReviewService | None = None, *, with_ui: bool = True,
                            prepare: bool = True) -> FastAPI:
    """Compatibility entry point using the current owner-checked HTTP boundary."""
    return create_app(service, with_ui=with_ui, prepare=prepare)


def main() -> None:
    if ROOT != Path.cwd().resolve():
        raise SystemExit("请从项目根目录运行 start.bat，以保持 Windows 索引路径可用。")
    if not 1024 <= PORT <= 65535:
        raise SystemExit("CONTRACT_REVIEW_PORT 必须为 1024 至 65535 的本机可用端口。")
    host = HOST or "127.0.0.1"
    if host not in {"127.0.0.1", "localhost", "0.0.0.0", "::"}:
        raise SystemExit("CONTRACT_REVIEW_HOST 只接受 127.0.0.1 / localhost / 0.0.0.0 / ::。")
    if host not in {"127.0.0.1", "localhost"}:
        print(f"[W4] 警告：正在监听 {host}:{PORT}，局域网或外部可直接访问；"
              "请确认防火墙、反向代理与访问控制已就位。", flush=True)
    uvicorn.run(create_app(), host=host, port=PORT, workers=1,
                access_log=False, log_level="info")


if __name__ == "__main__":
    main()
