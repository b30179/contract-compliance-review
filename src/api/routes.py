"""Local review API; no user library, listing, authentication or mock data."""

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from src.services.review import MAX_FILE_BYTES, ReviewError, ReviewService


def _error(error: ReviewError) -> JSONResponse:
    return JSONResponse(status_code=error.status_code,
                        content={"detail": {"code": error.code, "message": error.message}})


def create_router(service: ReviewService) -> APIRouter:
    router = APIRouter()

    @router.get("/api/health")
    def health():
        state = service.readiness()
        return {**state, "mode": "auto", "mode_label": "自动模式；LLM 未授权或不可用时使用真实离线规则"}

    @router.post("/api/review")
    def review(file: UploadFile = File(...), mode: str = Form("auto")):
        try:
            # Do not trust Content-Length, uploaded names or spooled-file length.
            chunks, size = [], 0
            while chunk := file.file.read(min(64 * 1024, MAX_FILE_BYTES + 1 - size)):
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise ReviewError(413, "file_too_large", "文件超过 5 MiB 上限。")
            return service.review_bytes(b"".join(chunks), file.filename or "", mode=mode)
        except ReviewError as error:
            return _error(error)
        finally:
            file.file.close()

    @router.get("/api/review/{review_id}")
    def get_review(review_id: str):
        try:
            return service.get(review_id)
        except ReviewError as error:
            return _error(error)

    @router.get("/api/review/{review_id}/report")
    def download_report(review_id: str):
        try:
            path = service.report_path(review_id)
            return FileResponse(path, media_type="text/markdown; charset=utf-8", filename="review-" + review_id + ".md")
        except ReviewError as error:
            return _error(error)

    return router
