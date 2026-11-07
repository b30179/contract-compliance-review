"""Mask detected insurance identifiers locally and emit only geometric evidence."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import re

import fitz
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("D:/Yuki/logs/w13_desensitize")
MAX_PIXELS = 8_000_000
MAX_FILE_BYTES = 64 * 1024 * 1024
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
# Full-width variants map one-to-one, so hit offsets remain valid.
WIDTH_MAP = {code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)}
WIDTH_MAP.update({0x3000: ord(" "), 0xA0: ord(" ")})
PII_PATTERNS = (
    ("id_card", r"(?:身份证(?:件)?(?:号码|号)?|证件(?:号码|号)|ID\s*card)\s*:\s*(?P<value>[0-9X](?:[ -]*[0-9X]){14,17})(?![0-9X])"),
    ("bank_account", r"(?:银行账号|银行账户|收款账号|账户号码|账户号|账号|account\s*(?:no\.?|number))\s*:\s*(?P<value>[A-Z0-9][A-Z0-9 -]{4,33}[A-Z0-9])"),
    ("bank_card", r"(?:银行卡号|银行卡号码|卡号|card\s*(?:no\.?|number))\s*:\s*(?P<value>[0-9](?:[ -]*[0-9]){11,18})(?![0-9])"),
    ("policy_no", r"(?:保单(?:号码|编号|号)|保险单(?:号码|编号|号)|policy\s*(?:no\.?|number))\s*:\s*(?P<value>[A-Z0-9][A-Z0-9-]{4,39})"),
    ("id_card", r"(?<![0-9A-Z])[0-9](?:[ -]*[0-9]){16}[ -]*[0-9X](?![0-9A-Z])"),
    ("phone", r"(?<![0-9])(?:\+86[ .-]*)?1[3-9](?:[ .-]*[0-9]){9}(?![0-9])"),
    ("email", r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}"),
    ("bank_card", r"(?<![0-9])[0-9](?:[ -]*[0-9]){15,18}(?![0-9])"),
    ("person_name", r"(?:姓名|投保人|被保险人|受益人|联系人|法定代表人|代理人|甲方|乙方|丙方)\s*:\s*(?P<value>[\u3400-\u9fff·]{2,24})"),
    ("person_name", r"\b(?:(?:full|insured|policyholder|beneficiary)\s*)?name\s*:\s*(?P<value>[A-Z][A-Z'.-]*(?:[ \t]+[A-Z][A-Z'.-]*){0,5})"),
    ("address", r"(?:联系地址|通讯地址|通信地址|邮寄地址|住址|住所|地址|address)\s*:\s*(?P<value>[A-Z0-9\u3400-\u9fff][^;\n，。；|]{2,120})"),
    ("address", r"[\u3400-\u9fff]{2,10}(?:省|自治区|市)[\u3400-\u9fff0-9 \t-]{0,65}(?:路|街|道|号|栋|幢|室|小区|村|镇|大厦)[\u3400-\u9fff0-9 \t-]{0,32}"),
)
COMPILED = tuple((kind, re.compile(pattern, re.IGNORECASE)) for kind, pattern in PII_PATTERNS)
PLACEHOLDERS = {
    "id_card": "[ID]", "bank_account": "[ACCOUNT]", "bank_card": "[CARD]",
    "policy_no": "[POLICY]", "phone": "[PHONE]", "email": "[EMAIL]",
    "person_name": "[NAME]", "address": "[ADDRESS]",
}
Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class TextLine:
    text: str
    boxes: tuple[Box, ...]  # One box for an OCR line, otherwise one per character.


def find_sensitive(text: str) -> list[tuple[int, int, str]]:
    """Locate values in priority order and keep offsets into the original text."""
    normalized = text.translate(WIDTH_MAP)
    spans = []
    for kind, pattern in COMPILED:
        for match in pattern.finditer(normalized):
            start, end = match.span("value") if "value" in match.groupdict() else match.span()
            # More specific types claim the overlapping portion first. Retain any
            # uncovered part of a broader hit, e.g. an address containing a phone.
            remaining = [(start, end)]
            for left, right, _ in spans:
                if left < end and start < right:
                    remaining = [
                        piece for lo, hi in remaining
                        for piece in ((lo, min(hi, left)), (max(lo, right), hi))
                        if piece[0] < piece[1]
                    ]
            spans.extend((lo, hi, kind) for lo, hi in remaining)
    return sorted(spans)


def _native_lines(page, matrix) -> list[TextLine]:
    flags = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
    transform = page.rotation_matrix * matrix
    lines = []
    for block in page.get_text("rawdict", flags=flags, sort=True)["blocks"]:
        for line in block.get("lines", []):
            chars = [char for span in line["spans"] for char in span["chars"]]
            if chars:
                lines.append(TextLine(
                    "".join(char["c"] for char in chars),
                    tuple(tuple(fitz.Rect(char["bbox"]) * transform)
                          for char in chars for _ in char["c"]),
                ))
    return lines


@lru_cache(maxsize=1)
def _ocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    # Use the project's installed RapidOCR weights and cap ONNX compute threads.
    return RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1, text_score=0.35)


def _ocr_lines(image: Image.Image) -> list[TextLine]:
    import numpy as np

    bgr = np.asarray(image)[:, :, ::-1].copy()
    result, _ = _ocr_engine()(bgr)
    lines = []
    for polygon, text, _confidence in result or []:
        xs, ys = zip(*polygon)
        lines.append(TextLine(text, ((min(xs), min(ys), max(xs), max(ys)),)))
    return lines


def _mask_hits(image: Image.Image, lines: list[TextLine], number: int, origin: str) -> list[dict]:
    parts = []
    offset = 0
    for index, line in enumerate(lines, start=1):
        parts.append((offset, offset + len(line.text), index, line))
        offset += len(line.text) + 1

    hits = []
    for start, end, kind in find_sensitive("\n".join(line.text for line in lines)):
        for lo, hi, index, line in parts:
            if lo >= end:
                break
            if hi <= start:
                continue
            left, right = max(start - lo, 0), min(end - lo, len(line.text))
            boxes = line.boxes[left:right] if origin == "pdf_text" else line.boxes
            x0 = min(box[0] for box in boxes)
            y0 = min(box[1] for box in boxes)
            x1 = max(box[2] for box in boxes)
            y1 = max(box[3] for box in boxes)
            if x1 <= 0 or y1 <= 0 or x0 >= image.width or y0 >= image.height:
                continue  # The detected text is outside the rendered crop.
            pad = max(3, math.ceil((y1 - y0) * 0.10))
            mask = (max(0, math.floor(x0) - pad), max(0, math.floor(y0) - pad),
                    min(image.width - 1, math.ceil(x1) + pad),
                    min(image.height - 1, math.ceil(y1) + pad))
            hits.append({
                "page": number,
                "kind": kind,
                "box": [round(value, 2) for value in (x0, y0, x1, y1)],
                "mask_box": mask,
                "location": {"origin": origin, "line": index, "start": left, "end": right},
                "placeholder": PLACEHOLDERS[kind],
            })
    return hits


def _redact_page(image: Image.Image, native: list[TextLine], number: int, *, scan: bool) -> dict:
    ocr = _ocr_lines(image) if scan else []
    if not native and not ocr and any(low != high for low, high in image.getextrema()):
        raise ValueError(f"第 {number} 页未识别到文字，未输出副本。请先人工遮蔽。")
    hits = _mask_hits(image, native, number, "pdf_text") + _mask_hits(image, ocr, number, "ocr")
    draw = ImageDraw.Draw(image)
    for hit in hits:
        draw.rectangle(hit["mask_box"], fill="black")
    for hit in hits:
        x0, y0, x1, y1 = hit["mask_box"]
        label = hit["placeholder"]
        if draw.textlength(label) + 4 <= x1 - x0 and y1 - y0 >= 14:
            draw.text((x0 + 2, y0 + 1), label, fill="white")
    return {
        "page": number, "width": image.width, "height": image.height,
        "detection": "pdf_text+ocr" if native and scan else "ocr" if scan else "pdf_text",
        "hits": hits,
    }


def _new_directory(out_dir: Path) -> Path:
    path = out_dir.resolve()
    if path.exists():
        raise FileExistsError("输出目录已存在，请使用新的批次名。")
    return path


def _fingerprint(source: Path) -> str:
    if not 0 < source.stat().st_size <= MAX_FILE_BYTES:
        raise ValueError("输入文件为空或超过 64 MiB。")
    with source.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _manifest(fingerprint: str, pages: list[dict], output: str) -> dict:
    hits = [hit for page in pages for hit in page.pop("hits")]
    return {
        "source_sha256": fingerprint,
        "output": output,
        "coordinate_system": "渲染像素，左上为原点；location 为识别行内从 0 开始的字符区间，右端不含。",
        "pages": pages,
        "hits": hits,
        "hit_total": len(hits),
        "kinds": sorted({hit["kind"] for hit in hits}),
        "needs_manual_redaction": True,
        "note": "自动定位可能漏掉手写、OCR 误识别或缺少标签的字段。逐页人工核对后才可使用副本。",
    }


def _png(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.info.clear()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def redact_pdf(pdf_path: Path, out_dir: Path, dpi: int = 150) -> dict:
    out_dir = _new_directory(out_dir)
    fingerprint = _fingerprint(pdf_path)
    if not 72 <= dpi <= 300:
        raise ValueError("PDF 分辨率必须在 72 至 300 DPI。")
    matrix = fitz.Matrix(dpi / 72, dpi / 72)
    pages = []
    raster = []
    with fitz.open(pdf_path) as source, fitz.open() as output:
        if not source.is_pdf or source.needs_pass or not 0 < source.page_count <= 50:
            raise ValueError("需要未加密的 PDF，且页数在 1 至 50 页。")
        for number, page in enumerate(source, start=1):
            if (page.rect * matrix).irect.get_area() > MAX_PIXELS:
                raise ValueError(f"第 {number} 页超过 800 万像素，请降低 DPI。")
            pixmap = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False, annots=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            native = _native_lines(page, matrix)
            receipt = _redact_page(image, native, number, scan=not native or bool(page.get_image_info()))
            png = _png(image)
            target = output.new_page(width=page.rect.width, height=page.rect.height)
            target.insert_image(target.rect, stream=png)
            name = f"policy_p{number:03d}.png"
            receipt["image"] = name
            pages.append(receipt)
            raster.append((name, png))

        out_dir.mkdir(parents=True)
        output.save(out_dir / "redacted.pdf", garbage=4, deflate=True)
        for name, png in raster:
            (out_dir / name).write_bytes(png)
    return _manifest(fingerprint, pages, "redacted.pdf")


def redact_image(image_path: Path, out_dir: Path) -> dict:
    out_dir = _new_directory(out_dir)
    fingerprint = _fingerprint(image_path)
    with Image.open(image_path) as source:
        if source.width * source.height > MAX_PIXELS or getattr(source, "n_frames", 1) != 1:
            raise ValueError("需要不超过 800 万像素的单帧图片。")
        rgba = ImageOps.exif_transpose(source).convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    receipt = _redact_page(image, [], 1, scan=True)
    receipt["image"] = "redacted.png"
    out_dir.mkdir(parents=True)
    (out_dir / receipt["image"]).write_bytes(_png(image))
    return _manifest(fingerprint, [receipt], receipt["image"])


def redact_path(source: Path, out_dir: Path, dpi: int = 150) -> dict:
    suffix = source.suffix.lower()
    if suffix == ".pdf":
        return redact_pdf(source, out_dir, dpi=dpi)
    if suffix not in IMAGE_SUFFIXES:
        raise ValueError("输入格式须为 PDF、PNG、JPEG、BMP、WebP 或单帧 TIFF。")
    return redact_image(source, out_dir)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="保险合同本地脱敏工具（W13-C）")
    parser.add_argument("inputs", nargs="+", type=Path, help="PDF 或图片路径")
    parser.add_argument("--out-dir", type=Path, help="仓库外的新目录，省略时创建时间戳批次")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--batch", help="默认输出根目录下的新批次名")
    args = parser.parse_args(argv)

    batch = args.batch or datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", batch):
        parser.error("批次名只允许英文字母、数字、下划线和短横线。")
    if not all(path.is_file() for path in args.inputs):
        parser.error("一个或多个输入文件不存在。")

    manifests = []
    try:
        out_dir = _new_directory(args.out_dir or DEFAULT_OUTPUT / batch)
        if out_dir.is_relative_to(ROOT):
            raise ValueError("脱敏副本只能写到仓库外。")
        out_dir.mkdir(parents=True)
        for index, source in enumerate(args.inputs, start=1):
            sample = f"sample-{index:03d}"
            manifest = redact_path(source, out_dir / sample, dpi=args.dpi)
            manifests.append({"sample": sample, **manifest})
            print(f"{sample} 生成遮蔽区域 {manifest['hit_total']} 处，仍需人工核对。")
        receipt = out_dir / "desensitization_manifest.json"
        with receipt.open("x", encoding="utf-8", newline="\n") as file:
            json.dump(manifests, file, ensure_ascii=False, indent=2)
            file.write("\n")
    except ValueError as error:
        parser.exit(2, f"脱敏失败。{error}\n")
    except (OSError, RuntimeError):
        parser.exit(2, "脱敏失败。请检查输入格式、输出目录权限和本地 OCR 环境。\n")
    print(f"清单 {receipt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
