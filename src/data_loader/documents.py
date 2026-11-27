"""Read one contract, preserving text layers and declaring optional OCR derivation."""

from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

from .chinese_contracts import APPROVED_SOURCES, validate_chinese_record
from .preprocess import apply_chinese_classification_override


ROOT = Path(__file__).resolve().parents[2]


class DocumentOcrPreparing(ValueError):
    """Controlled retry from the real loader; no successful review exists yet."""
    def __init__(self,page,error):
        self.retry_after_seconds=error.retry_after_seconds
        self.details={'page':page,'phase':error.phase,'queue_state':error.queue_state,
                      'retry_after_seconds':self.retry_after_seconds,'review_completed':False}
        super().__init__(f'第{page}页图像未审查：{error}')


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


def _has_image(page) -> bool:
    from pypdf.generic import ContentStream

    def inline_image(stream):
        if stream is None:return False
        operations=getattr(stream,'operations',None)
        if operations is None:
            if not hasattr(stream,'get_data'):return False
            operations=ContentStream(stream,None).operations
        return any(operator==b'INLINE IMAGE' for _,operator in operations)

    visited=set()
    def resource_image(resources,depth=0):
        if not resources:return False
        objects=resources.get_object().get('/XObject')
        if not objects:return False
        for reference in objects.get_object().values():
            value=reference.get_object()
            if value.get('/Subtype')=='/Image':return True
            if value.get('/Subtype')!='/Form' or id(value) in visited:continue
            visited.add(id(value))
            # A hostile/deep form must not turn an uninspected image into success.
            if depth>=32 or inline_image(value) or resource_image(value.get('/Resources'),depth+1):return True
        return False

    if resource_image(page.get('/Resources')):return True
    contents=getattr(page,'get_contents',None)
    return inline_image(contents() if contents else None)


def _render_pdf_page(path: Path,number: int,target: Path):
    import pypdfium2 as pdfium
    document=pdfium.PdfDocument(str(path))
    page=None;bitmap=None
    try:
        page=document[number-1];w,h=page.get_size();scale=200/72
        if w*h*scale*scale>8_000_000:raise ValueError('PDF单页超过OCR像素上限，请人工拆分核对。')
        bitmap=page.render(scale=scale);bitmap.to_pil().save(target)
    finally:
        if bitmap is not None:bitmap.close()
        if page is not None:page.close()
        document.close()


def _read_pdf(path: Path, *, allow_ocr=True) -> tuple[str, list[str], dict]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("PDF 已加密，无法用空密码读取；本阶段不破解或请求外部服务。")
    if not reader.pages:
        raise ValueError("PDF 没有页面，无法读取合同正文。")
    parts=[];empty_pages=[];warnings=[];pages=[];tables=[]
    enabled=allow_ocr and os.environ.get('CONTRACT_REVIEW_OCR_ENABLED')=='1'
    ocr_count=0;text_count=0;lost=False;started=time.monotonic()
    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        valid=sum(char.isalnum() and char!='\ufffd' for char in text)
        if not enabled:
            parts.append(text)
            if not text.strip():empty_pages.append(number)
            pages.append({'page':number,'source':'text_layer' if text.strip() else 'not_reviewed','effective_characters':valid,'fallback_reason':None})
            continue
        # Keep short valid signature pages. A small text header over an image
        # is suspicious; never silently discard either source on that branch.
        needs_ocr=not valid or (valid<=50 and _has_image(page))
        if valid:text_count+=1
        if not needs_ocr:
            parts.append(text);pages.append({'page':number,'source':'text_layer','effective_characters':valid,'fallback_reason':None});continue
        if ocr_count>=20 or time.monotonic()-started>=180:
            raise ValueError('OCR文档页数或总时间预算已到，剩余图像未审查；请拆分后人工核对。')
        from .ocr_runtime import get_ocr_runtime, OcrUnavailable, OcrPreparing
        folder=ROOT/'.runtime/ocr-pages';folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='page-',dir=folder) as temporary:
            image=Path(temporary)/'page.png'
            _render_pdf_page(path,number,image)
            try:value=get_ocr_runtime().recognize(image,timeout=min(120,180-(time.monotonic()-started)))
            except OcrPreparing as error:
                raise DocumentOcrPreparing(number,error) from None
            except OcrUnavailable as error:
                raise ValueError(f'第{number}页图像未审查，OCR识别失败：{error}；本次审查未完成，后续页面未继续处理。') from None
            rendered_hash=hashlib.sha256(image.read_bytes()).hexdigest() if image.is_file() else None
        recognized=value.get('text','')
        if not isinstance(recognized,str) or not recognized.strip():raise ValueError(f'第{number}页OCR未返回文字，图像尚未审查。')
        if text.strip() and text.strip() not in recognized:
            recognized=text+'\n'+recognized
            warnings.append(f'第{number}页短文字层与OCR内容合并，须人工核对重复与遗漏。')
        parts.append(recognized);ocr_count+=1;lost=lost or value.get('structure_lost',False)
        pages.append({'page':number,'source':'ocr','engine':value['engine'],'structure_lost':bool(value.get('structure_lost')),
                      'renderer':'pypdfium2','dpi':200,'rendered_image_sha256':rendered_hash,'layout_audit':value.get('layout_audit'),
                      'fallback_reason':value.get('fallback_reason')})
        warnings.append(f"第{number}页OCR引擎：{value['engine']}。"+('降级原因：'+str(value['fallback_reason']) if value.get('fallback_reason') else '本页未报告降级原因。'))
        warnings.extend(f'第{number}页：{message}' for message in value.get('warnings') or [])
        for table in value.get('tables') or []:tables.append({**table,'page':number,'engine':value['engine']})
        if value.get('structure_lost'):
            if value.get('engine')=='rapidocr_onnx':
                warnings.append(f'第{number}页无完整文字层，已用OCR识别（需人工核对，未做版面还原）；RapidOCR降级，表格结构已丢失。')
            else:
                warnings.append(f'第{number}页无完整文字层，已用OCR识别（需人工核对，未做版面还原）；表格结构降级，表格正文按纯文本保留，表格关系已丢失。')
        else:
            warnings.append(f'第{number}页无完整文字层，已用OCR识别；版面与表格为模型重建，未经人工核验。')
    text = "\n\n".join(parts)
    offset = 0
    for page_info, page_text in zip(pages, parts, strict=True):
        end = offset + len(page_text)
        page_info.update(text_start_offset=offset, text_end_offset=end)
        offset = end + 2
    if not text.strip():
        raise ValueError("PDF 未提取到文字，可能是扫描件或空白页；OCR 兜底未启用或识别失败，不能将其当作已审查正文。")
    if ocr_count:warnings.insert(0,'本份含OCR识别内容，所有文字、阅读顺序与表格关系均需人工核对。')
    else:warnings.insert(0,'PDF仅读取现有文字层；本份未调用OCR，阅读顺序和文字层正确性需人工核对。'+('未启用OCR兜底。' if not enabled else ''))
    if empty_pages:
        warnings.append("以下页没有文字层，未审查其图像内容：" + ", ".join(map(str, empty_pages)))
    metadata={'input_text_source':('mixed_ocr' if text_count else 'ocr_only') if ocr_count else 'text_layer',
              'structure_lost':bool(lost),'input_ocr_pages':pages,'input_ocr_tables':tables,'input_unreviewed_pages':empty_pages}
    return text, warnings, metadata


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


def load_contract(path: Path, *, allow_ocr=True) -> dict:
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
    input_metadata={'input_text_source':'text_layer','structure_lost':False,'input_ocr_pages':[],
                    'input_ocr_tables':[],'input_unreviewed_pages':[]}
    archived_json = None
    if suffix == ".txt":
        try:
            text = path.read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("TXT 必须是 UTF-8 或 UTF-8 BOM；未猜测编码或替换损坏字符。") from error
    elif suffix == ".docx":
        text, warnings = _read_docx(path)
    elif suffix == ".pdf":
        text, warnings, input_metadata = _read_pdf(path, allow_ocr=allow_ocr)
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
                  input_warnings=warnings, **input_metadata)
    return result
