"""纯离线合同文件本地预处理助手（PDF 渲染压缩与旧版 .doc 转换提示）。

严格只读原文件并输出到独立目标路径，绝不覆盖或修改原始文件。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

import fitz


DEFAULT_MAX_MB = 4.5
DEFAULT_DPI = 150
DEFAULT_JPEG_QUALITY = 80
_FALLBACK_LADDER: tuple[tuple[int, int], ...] = (
    (120, 68),
    (96, 55),
    (72, 42),
    (56, 32),
)
DOC_CONVERT_HINT = "请使用 Word 或 WPS 打开 `.doc` 并另存为 `.docx` 后上传系统"


def _default_output_path(src: Path, suffix: str | None = None) -> Path:
    target_suffix = suffix if suffix is not None else src.suffix
    return src.with_name(f"{src.stem}_prepared{target_suffix}")


def _build_compression_ladder(initial_dpi: int, initial_quality: int) -> list[tuple[int, int]]:
    """构造按清晰度递减的 (dpi, jpeg_quality) 压缩阶梯。"""
    start_dpi = max(48, int(initial_dpi))
    start_quality = max(20, min(95, int(initial_quality)))
    ladder: list[tuple[int, int]] = [(start_dpi, start_quality)]
    for dpi, quality in _FALLBACK_LADDER:
        if dpi < ladder[-1][0] or (dpi == ladder[-1][0] and quality < ladder[-1][1]):
            ladder.append((dpi, min(quality, ladder[-1][1])))
    if len(ladder) == 1 and (start_dpi > 48 or start_quality > 25):
        ladder.append((max(48, int(start_dpi * 0.7)), max(25, int(start_quality * 0.65))))
    return ladder


def _render_pdf_jpeg_bytes(src_doc: fitz.Document, dpi: int, quality: int) -> bytes:
    """使用 PyMuPDF 逐页渲染为 RGB JPEG 并重组为新 PDF 字节流。"""
    out_doc = fitz.open()
    scale = dpi / 72.0
    matrix = fitz.Matrix(scale, scale)
    try:
        for page in src_doc:
            pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False)
            img_bytes = pix.tobytes("jpeg", jpg_quality=quality)
            rect = page.rect
            new_page = out_doc.new_page(width=rect.width, height=rect.height)
            new_page.insert_image(rect, stream=img_bytes)
        return out_doc.tobytes(deflate=True, garbage=4)
    finally:
        out_doc.close()


def compress_pdf_under_limit(
    src: Path,
    dst: Path,
    *,
    max_bytes: int = 4_500_000,
    initial_dpi: int = DEFAULT_DPI,
    initial_quality: int = DEFAULT_JPEG_QUALITY,
) -> dict[str, Any]:
    """将 PDF 离线压缩至 max_bytes 以下；绝不删除或覆盖原文件 src。"""
    src_path = Path(src)
    dst_path = Path(dst)
    if not src_path.is_file():
        raise FileNotFoundError(f"输入文件不存在：{src_path}")
    if max_bytes <= 0:
        raise ValueError("max_bytes 必须为正整数。")
    if src_path.resolve() == dst_path.resolve():
        raise ValueError("输出路径不得与原文件相同，禁止覆盖原文件。")

    before_bytes = src_path.stat().st_size
    src_doc = fitz.open(src_path)
    try:
        if src_doc.is_encrypted and not src_doc.authenticate(""):
            raise ValueError("PDF 已加密，无法在离线预处理阶段读取。")
        page_count = len(src_doc)
        if page_count <= 0:
            raise ValueError("PDF 页数为 0，无法处理。")

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        if before_bytes <= max_bytes:
            shutil.copy2(src_path, dst_path)
            after_bytes = dst_path.stat().st_size
            return {
                "ok": True,
                "src_path": str(src_path),
                "dst_path": str(dst_path),
                "before_bytes": before_bytes,
                "after_bytes": after_bytes,
                "page_count": page_count,
                "dpi_used": None,
                "quality_used": None,
                "under_limit": after_bytes <= max_bytes,
                "within_limit": after_bytes <= max_bytes,
            }

        best_bytes: bytes | None = None
        best_dpi = initial_dpi
        best_quality = initial_quality
        used_dpi = initial_dpi
        used_quality = initial_quality

        for dpi, quality in _build_compression_ladder(initial_dpi, initial_quality):
            candidate = _render_pdf_jpeg_bytes(src_doc, dpi, quality)
            used_dpi, used_quality = dpi, quality
            if best_bytes is None or len(candidate) < len(best_bytes):
                best_bytes = candidate
                best_dpi, best_quality = dpi, quality
            if len(candidate) <= max_bytes:
                best_bytes = candidate
                best_dpi, best_quality = dpi, quality
                break

        assert best_bytes is not None
        dst_path.write_bytes(best_bytes)
        after_bytes = len(best_bytes)
        under_limit = after_bytes <= max_bytes
        return {
            "ok": under_limit,
            "src_path": str(src_path),
            "dst_path": str(dst_path),
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "page_count": page_count,
            "dpi_used": best_dpi if best_bytes else used_dpi,
            "quality_used": best_quality if best_bytes else used_quality,
            "under_limit": under_limit,
            "within_limit": under_limit,
        }
    finally:
        src_doc.close()


def _convert_doc_with_soffice(src: Path, dst: Path, soffice_bin: str) -> bool:
    """尝试通过本地 LibreOffice (soffice) 无头模式将 .doc 转为 .docx。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prep_doc_") as tmp_dir:
        proc = subprocess.run(
            [soffice_bin, "--headless", "--convert-to", "docx", "--outdir", tmp_dir, str(src)],
            capture_output=True,
            text=True,
            check=False,
        )
        converted = Path(tmp_dir) / f"{src.stem}.docx"
        if proc.returncode == 0 and converted.is_file():
            shutil.copy2(converted, dst)
            return True
    return False


def _convert_doc_with_word_com(src: Path, dst: Path) -> bool:
    """仅在 Windows 且安装了 pywin32 与 Word COM 时尝试转换 .doc -> .docx。"""
    if sys.platform != "win32":
        return False
    try:
        import win32com.client  # type: ignore[import-not-found]
    except ImportError:
        return False

    word = None
    doc = None
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(str(src.resolve()), ReadOnly=True)
        # FileFormat=16 为 wdFormatXMLDocument (.docx)
        doc.SaveAs2(str(dst.resolve()), FileFormat=16)
        return dst.is_file()
    except Exception:
        return False
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass


def convert_doc_to_docx(src: Path, dst: Path) -> dict[str, Any]:
    """检测本地转换工具将 .doc 转为 .docx；均不可用时返回可提示的失败状态。"""
    src_path = Path(src)
    dst_path = Path(dst)
    if src_path.resolve() == dst_path.resolve():
        raise ValueError("输出路径不得与原文件相同，禁止覆盖原文件。")

    soffice_bin = shutil.which("soffice")
    if soffice_bin and _convert_doc_with_soffice(src_path, dst_path, soffice_bin):
        return {
            "ok": True,
            "converter": "soffice",
            "src_path": str(src_path),
            "dst_path": str(dst_path),
            "after_bytes": dst_path.stat().st_size,
        }
    if _convert_doc_with_word_com(src_path, dst_path):
        return {
            "ok": True,
            "converter": "word_com",
            "src_path": str(src_path),
            "dst_path": str(dst_path),
            "after_bytes": dst_path.stat().st_size,
        }
    return {
        "ok": False,
        "converter": None,
        "src_path": str(src_path),
        "dst_path": str(dst_path),
        "message": DOC_CONVERT_HINT,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="合同文件本地离线预处理助手（PDF 压缩 / .doc 转换）")
    parser.add_argument("--input", required=True, type=Path, help="待预处理的本地合同文件路径")
    parser.add_argument("--output", default=None, type=Path, help="输出文件路径（默认同目录 <stem>_prepared<suffix>）")
    parser.add_argument("--max-mb", default=DEFAULT_MAX_MB, type=float, help="目标文件体积上限（MB，默认 4.5）")
    parser.add_argument("--dpi", default=DEFAULT_DPI, type=int, help="PDF 重渲染初始 DPI（默认 150）")
    parser.add_argument("--jpeg-quality", default=DEFAULT_JPEG_QUALITY, type=int, help="JPEG 压缩初始质量（默认 80）")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 入口：对 .pdf 执行压缩或复制，对 .doc 尝试本地转换并在不可用时以退出码 2 提示。"""
    args = _build_parser().parse_args(argv)
    src = Path(args.input)
    if not src.is_file():
        print(f"错误：输入文件不存在：{src}", file=sys.stderr)
        return 2

    max_bytes = int(round(float(args.max_mb) * 1_000_000))
    suffix = src.suffix.lower()

    if suffix == ".doc":
        dst = Path(args.output) if args.output is not None else _default_output_path(src, ".docx")
        result = convert_doc_to_docx(src, dst)
        if not result["ok"]:
            print(result["message"], file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False))
        return 0

    if suffix == ".pdf":
        dst = Path(args.output) if args.output is not None else _default_output_path(src)
        result = compress_pdf_under_limit(
            src,
            dst,
            max_bytes=max_bytes,
            initial_dpi=args.dpi,
            initial_quality=args.jpeg_quality,
        )
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 1

    dst = Path(args.output) if args.output is not None else _default_output_path(src)
    if src.resolve() == dst.resolve():
        print("错误：输出路径不得与原文件相同。", file=sys.stderr)
        return 2
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    after_bytes = dst.stat().st_size
    under_limit = after_bytes <= max_bytes
    print(
        json.dumps(
            {
                "ok": under_limit,
                "src_path": str(src),
                "dst_path": str(dst),
                "before_bytes": src.stat().st_size,
                "after_bytes": after_bytes,
                "under_limit": under_limit,
                "within_limit": under_limit,
            },
            ensure_ascii=False,
        )
    )
    return 0 if under_limit else 1


if __name__ == "__main__":
    raise SystemExit(main())
