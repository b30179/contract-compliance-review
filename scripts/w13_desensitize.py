"""W13-C: 保险合同脱敏工具。

用途：把主人提供的保险合同（PDF 或图片）转成可评测的脱敏副本，
原件与脱敏前的正文一律只留本机，仓库只保存脱敏后的产物与脱敏清单。

实现要点：
- 文字层 PDF：用 pypdfium2 逐页取字符框，按高精度正则定位敏感串，
  在渲染位图上直接刷黑块（不依赖 PDF 编辑能力，电子件与扫描件同一条路径）。
- 图片输入：没有文字层就无法定位，脚本只标记为需人工处理并给出提示。
- 清单：每个命中记录页码、字段类型、位置框、脱敏前长度与 sha256，
  不记录脱敏前的原文内容。

只做脱敏，不做风险判断；不联网，不把原件写出仓库目录。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

# --- 高精度敏感串规则（宁可漏，不可误伤合同正文） ---
RULES: tuple[tuple[str, str], ...] = (
    ("id_card", r"(?<![0-9A-Za-z])\d{17}[0-9Xx](?![0-9A-Za-z])"),
    ("phone", r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    ("email", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ("bank_card", r"(?<!\d)\d{16,19}(?!\d)"),
    ("policy_no", r"(?:保单号|保险单号|保险单号码|保单号码)\s*[：:]?\s*([A-Za-z0-9][A-Za-z0-9\-]{5,})"),
    ("person_name", r"(?:投保人|被保险人|投保人姓名|被保险人姓名|法定代表人|代理人|客户姓名|甲方|乙方|丙方)\s*[：:]\s*([一-龥]{2,4})"),
    ("address", r"([一-龥]{2,10}(?:省|自治区|市))[一-龥\d]{0,24}?(?:路|街|道|号|栋|单元|室|小区|村|镇|大厦)"),
)

COMPILED = [(name, re.compile(pattern)) for name, pattern in RULES]

# 需要把前缀标签一起涂掉的规则（标签本身不含隐私，但涂掉更干净）
LABEL_PREFIXED = {"policy_no", "person_name"}


@dataclass
class Hit:
    page: int
    kind: str
    length: int
    box: tuple
    sha256: str
    page_label: str


def find_sensitive(text: str) -> list:
    """返回 (start, end, kind) 列表，按位置排序且互不重叠。

    规则按「特异性从高到低」依次命中（身份证优先于银行卡），先占用的区间
    不会被后面的规则重复认领，避免同一串数字被判成两种类型。
    """
    spans = []
    for name, pattern in COMPILED:
        for match in pattern.finditer(text):
            start, end = match.span()
            if name in LABEL_PREFIXED and match.groups():
                start = match.start()  # 含标签
            if any(start < kept_end and kept_start < end for kept_start, kept_end, _ in spans):
                continue
            spans.append((start, end, name))
    spans.sort()
    return spans


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def redact_pdf(pdf_path: Path, out_dir: Path, dpi: int = 150) -> dict:
    """逐页渲染 + 刷黑块，返回脱敏清单。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf_path))
    scale = dpi / 72.0
    hits = []
    pages_out = []
    for index in range(len(doc)):
        page = doc[index]
        width, height = page.get_size()
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil().convert("RGB")
        textpage = page.get_textpage()
        text = textpage.get_text_range()
        spans = find_sensitive(text)
        draw = ImageDraw.Draw(image)
        page_hits = 0
        for start, end, kind in spans:
            try:
                box = textpage.get_charbox(start)
                last = textpage.get_charbox(max(start, end - 1))
            except Exception:
                continue
            if box is None or last is None:
                continue
            left, bottom, right, top = box
            _, _, r2, t2 = last
            x0 = min(left, r2) * scale
            x1 = max(right, r2) * scale
            y0 = (height - max(top, t2)) * scale
            y1 = (height - min(bottom, t2)) * scale
            pad = 2
            rect = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
            draw.rectangle(rect, fill=(0, 0, 0))
            hits.append(Hit(
                page=index + 1,
                kind=kind,
                length=end - start,
                box=tuple(round(value, 2) for value in rect),
                sha256=_sha(text[start:end]),
                page_label="第 %d 页" % (index + 1),
            ))
            page_hits += 1
        name = "%s_p%03d.png" % (pdf_path.stem, index + 1)
        image.save(out_dir / name)
        pages_out.append({"page": index + 1, "image": name, "hits": page_hits,
                          "text_chars": len(text)})
        textpage.close()
        page.close()
    doc.close()
    return {
        "source_name": pdf_path.name,
        "source_sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "source_bytes": pdf_path.stat().st_size,
        "dpi": dpi,
        "pages": pages_out,
        "hits": [asdict(hit) for hit in hits],
        "hit_total": len(hits),
        "kinds": sorted({hit.kind for hit in hits}),
        "note": "脱敏副本为渲染图；脱敏前正文与原件不入仓库，清单不含敏感原文，只含长度与 sha256。",
    }


def redact_image(image_path: Path, out_dir: Path) -> dict:
    """图片没有文字层，脚本只复制并标注需人工处理。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / image_path.name
    Image.open(image_path).convert("RGB").save(target)
    return {
        "source_name": image_path.name,
        "source_sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
        "source_bytes": image_path.stat().st_size,
        "pages": [{"page": 1, "image": target.name, "hits": 0, "text_chars": 0}],
        "hits": [],
        "hit_total": 0,
        "kinds": [],
        "needs_manual_redaction": True,
        "note": "图片输入无文字层，脚本不做自动定位；请人工核对后再入评测语料。",
    }


def redact_path(source: Path, out_dir: Path, dpi: int = 150) -> dict:
    if source.suffix.lower() == ".pdf":
        return redact_pdf(source, out_dir, dpi=dpi)
    return redact_image(source, out_dir)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="保险合同脱敏工具（W13-C）")
    parser.add_argument("inputs", nargs="+", help="PDF 或图片路径")
    parser.add_argument("--out-dir", default="", help="脱敏产物目录，默认 D:/Yuki/logs/w13_desensitize/<批次>")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--batch", default="", help="批次名，默认取输入文件 stem")
    args = parser.parse_args(argv)

    sources = [Path(item) for item in args.inputs]
    missing = [str(item) for item in sources if not item.exists()]
    if missing:
        raise SystemExit("输入不存在：" + "; ".join(missing))

    batch = args.batch or sources[0].stem
    out_dir = Path(args.out_dir) if args.out_dir else Path("D:/Yuki/logs/w13_desensitize") / batch
    out_dir.mkdir(parents=True, exist_ok=True)

    manifests = []
    for source in sources:
        target_dir = out_dir / source.stem
        manifest = redact_path(source, target_dir, dpi=args.dpi)
        manifest["batch"] = batch
        manifests.append(manifest)
        print("[脱敏]", source.name, "命中", manifest["hit_total"], "处", manifest["kinds"])

    receipt = out_dir / "desensitization_manifest.json"
    receipt.write_bytes((json.dumps(manifests, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("[清单]", receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
