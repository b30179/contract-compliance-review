"""Read a single contract document without OCR, synthesis, or copied labels."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re

from .chinese_contracts import APPROVED_SOURCES, validate_chinese_record
from .preprocess import apply_chinese_classification_override


ROOT = Path(__file__).resolve().parents[2]


def _read_docx(path: Path) -> tuple[str, list[str]]:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(path)
    parts: list[str] = []
    nested = False
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            parts.append(Paragraph(child, document).text)
        elif child.tag == qn("w:tbl"):
            table = Table(child, document)
            for row in table.rows:
                parts.append("\t".join(cell.text for cell in row.cells))
                if any(cell._tc.findall(".//" + qn("w:tbl")) for cell in row.cells):
                    nested = True
    warnings = ["DOCX 按正文段落和表格顺序读取；未读取页眉页脚、批注、文本框或修订语义；合并单元格可能重复显示。"]
    if nested:
        warnings.append("发现嵌套表格：当前仅抽取外层单元格直接段落，嵌套表格正文未展开，请人工补核。")
    return "\n".join(parts), warnings


def _read_pdf(path: Path) -> tuple[str, list[str]]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("PDF 已加密，无法用空密码读取；本阶段不破解或请求外部服务。")
    if not reader.pages:
        raise ValueError("PDF 没有页面，无法读取合同正文。")
    parts = []
    empty_pages = []
    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        parts.append(text)
        if not text.strip():
            empty_pages.append(number)
    text = "\n\n".join(parts)
    if not text.strip():
        raise ValueError("PDF 未提取到文字，可能是扫描件或空白页；W2 不做 OCR，不能将其当作已审查正文。")
    warnings = ["PDF 仅读取现有文字层；阅读顺序、表格与文字层正确性需人工核对，未做 OCR。"]
    if empty_pages:
        warnings.append("以下页没有文字层，未审查其图像内容：" + ", ".join(map(str, empty_pages)))
    return text, warnings


def _same_path(value: str | None, path: Path) -> bool:
    if not isinstance(value, str):
        return False
    candidate = Path(value)
    return ((ROOT / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()) == path


def _raw_source_record(row: dict) -> dict:
    """Locate an actual immutable raw record, never reconstruct it from an override."""
    source = row.get("source")
    if not isinstance(source, dict) or source.get("dataset") not in APPROVED_SOURCES:
        raise ValueError("Classification override has no approved raw source")
    folder = (ROOT / "data/raw/chinese_contracts" / source["dataset"]).resolve()
    normalized = folder / "normalized_contracts.jsonl"
    matches = []
    if normalized.is_file():
        with normalized.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    candidate = json.loads(line)
                    if isinstance(candidate, dict) and candidate.get("record_id") == row.get("record_id"):
                        matches.append(candidate)
    if len(matches) > 1:
        raise ValueError("Classification override has ambiguous duplicate raw records")
    if matches:
        return matches[0]
    identifier = str(source.get("record_id", ""))
    if not re.fullmatch(r"[A-Za-z0-9_-]+", identifier):
        raise ValueError("Classification override has an invalid raw record identifier")
    path = (folder / "records" / (identifier + ".json")).resolve()
    if not path.is_relative_to(folder) or not path.is_file():
        raise ValueError("Classification override has no matching retained raw record")
    candidate = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(candidate, dict) or candidate.get("record_id") != row.get("record_id"):
        raise ValueError("Classification override does not match its retained raw record")
    return candidate


def _validate_archived_record(row: dict) -> None:
    if "classification_override" not in row:
        validate_chinese_record(row, ROOT)
        return
    original = _raw_source_record(row)
    validate_chinese_record(original, ROOT)
    # Compare the entire deterministic derivative, including original source,
    # text and evidence. Merely trusting source_type from the override would
    # allow a forged processed classification to bypass the original validator.
    expected = apply_chinese_classification_override(original)
    if row != expected:
        raise ValueError("Classification override differs from the independently validated raw derivative")


def _archived_match(text: str, path: Path) -> tuple[dict | None, list[str]]:
    """Only attribute identical text whose retained original evidence validates."""
    processed = ROOT / "data/processed/contracts.jsonl"
    if not processed.is_file():
        return None, []
    warnings = []
    with processed.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            source = row.get("source", {})
            if source.get("dataset") not in APPROVED_SOURCES:
                continue
            linked_path = any(_same_path(source.get(key), path) for key in ("path", "extracted_text_path"))
            if row.get("text") != text:
                if linked_path:
                    warnings.append("输入路径曾关联归档合同，但当前全文不一致；未沿用归档标题、分类或来源。")
                continue
            try:
                _validate_archived_record(row)
            except (ValueError, UnicodeError) as error:
                warnings.append("同文归档的原件证据核验失败，未沿用其来源：" + str(error))
                continue
            return row, warnings
    return None, warnings


def load_contract(path: Path) -> dict:
    """Load UTF-8 TXT, DOCX, text PDF, or one archived JSON contract.

    Offsets refer to the exact returned Unicode ``text``. TXT newlines are not
    rewritten; DOCX/PDF text is a declared extraction, not a layout facsimile.
    All old risk scores, law references and clause annotations are cleared.
    """
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Contract input does not exist: {path}")
    suffix = path.suffix.lower()
    if suffix not in {".txt", ".docx", ".pdf", ".json"}:
        raise ValueError("只支持单份 UTF-8 TXT、DOCX、文字型 PDF 或 JSON 合同；不支持 JSONL 多合同输入。")
    file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    warnings: list[str] = []
    archived_json = None
    if suffix == ".txt":
        try:
            text = path.read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("TXT 必须是 UTF-8 或 UTF-8 BOM；未猜测编码或替换损坏字符。") from error
    elif suffix == ".docx":
        text, warnings = _read_docx(path)
    elif suffix == ".pdf":
        text, warnings = _read_pdf(path)
    else:
        try:
            payload = json.loads(path.read_bytes().decode("utf-8-sig"))
        except (json.JSONDecodeError, UnicodeError) as error:
            raise ValueError("JSON 输入必须是一个完整 UTF-8 合同对象；不能是 JSONL 或多个对象。") from error
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            raise ValueError("JSON 输入必须是含 text 字符串的单份合同对象，不能是数组。")
        if payload.get("record_kind", "contract") != "contract":
            raise ValueError("JSON 输入不是完整合同 record_kind=contract。")
        text = payload["text"]
        payload_source = payload.get("source")
        if isinstance(payload_source, dict) and payload_source.get("dataset") in APPROVED_SOURCES:
            _validate_archived_record(payload)
            archived_json = payload
    if not text.strip():
        raise ValueError("合同正文为空或仅含空白，未启动审查。")
    matched, association_warnings = _archived_match(text, path)
    warnings.extend(association_warnings)
    # An explicitly validated archived object remains traceable even if it has
    # not been emitted into processed (for example a retained source alias).
    if matched is None and archived_json is not None:
        matched = archived_json
    try:
        display_path = path.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        display_path = str(path)
    if matched is not None:
        keys = ("record_id", "contract_id", "record_kind", "title", "type", "original_type",
                "type_method", "type_reason", "language", "document_status", "source", "classification_override")
        result = {key: copy.deepcopy(matched[key]) for key in keys if key in matched}
        result["input_attribution_method"] = "exact_text_and_validated_archived_original"
    else:
        identifier = "local:" + file_hash[:24]
        result = {"record_id": identifier, "contract_id": identifier, "record_kind": "contract",
                  "title": path.stem, "type": "其他", "type_method": "unclassified_input",
                  "source": {"dataset": "local-user-input", "path": display_path,
                             "record_id": file_hash, "sha256": file_hash},
                  "input_attribution_method": "local_file_only; no verified archive match"}
    result.update(text=text, clauses=[], risk_score=None, risk_score_scale=None, law_ref=[],
                  input_path=display_path, input_format=suffix.lstrip("."), input_sha256=file_hash,
                  input_warnings=warnings)
    return result
