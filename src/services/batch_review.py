"""Bounded PDF packages: preflight the whole package, then review independently."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
from uuid import uuid4
from zipfile import ZipFile, BadZipFile, ZIP_DEFLATED

from src.services.review import ReviewError, MAX_FILE_BYTES, _validate_container

MAX_BATCH_FILES = 20
MAX_BATCH_PAGES = 200
MAX_BATCH_BYTES = MAX_BATCH_FILES * MAX_FILE_BYTES
ROLES = {'primary', 'attachment', 'supplement'}
BATCH_SUPPORTED_SUFFIXES = {'.pdf', '.docx'}
_BATCH_UNSUPPORTED_MSG = '批量仅支持PDF或DOCX；其余格式请走单件入口或先转PDF／DOCX。'
_ROLE_LABELS_ZH = {'primary': '主合同', 'attachment': '附件', 'supplement': '补充协议'}
VALID_BATCH_STANCES = {'neutral', 'party_a', 'party_b'}
_STANCE_LABELS_ZH = {'neutral': '中立审校', 'party_a': '我方为甲方', 'party_b': '我方为乙方'}


def _reject(code, message, status=422):
    raise ReviewError(status, code, message)


def expand_uploads(files):
    if not files or len(files) > MAX_BATCH_FILES:
        _reject('batch_file_limit', '合同包须为1至20件；超出请拆成多个包提交。', 413)
    if sum(len(data) for _, data in files) > MAX_BATCH_BYTES:
        _reject('batch_byte_limit', '合同包超过100 MiB，请拆分后提交。', 413)
    zip_files = [(name, data) for name, data in files if Path(name).suffix.lower() == '.zip']
    if zip_files:
        if len(files) != 1:
            _reject('batch_zip_mixed', '请选择多个PDF，或仅一个ZIP，不要混合提交。')
        try:
            with ZipFile(BytesIO(zip_files[0][1])) as archive:
                members = [entry for entry in archive.infolist() if not entry.is_dir()]
                if not 1 <= len(members) <= MAX_BATCH_FILES:
                    _reject('batch_file_limit', 'ZIP须含1至20件文件；请拆分后提交。', 413)
                if sum(entry.file_size for entry in members) > MAX_BATCH_BYTES:
                    _reject('batch_expansion_limit', 'ZIP展开超过100 MiB，请拆分后提交。', 413)
                result = []
                for entry in members:
                    name = entry.filename.replace('\\', '/')
                    if (PurePosixPath(name).is_absolute() or PureWindowsPath(name).drive
                            or '..' in name.split('/') or '\x00' in name
                            or stat.S_ISLNK(entry.external_attr >> 16)):
                        _reject('unsafe_zip_member', 'ZIP含不安全路径或符号链接，请移除后提交。')
                    error = None
                    if entry.flag_bits & 1:
                        error = '加密文件不可读取，请提供未加密PDF。'
                    elif entry.file_size > MAX_FILE_BYTES:
                        error = '单件超过5 MiB，请拆分该文件。'
                    elif Path(name).suffix.lower() not in BATCH_SUPPORTED_SUFFIXES:
                        error = _BATCH_UNSUPPORTED_MSG
                    # Read bounded data only; never extract archive paths to disk.
                    data = b''
                    if error is None:
                        try:
                            with archive.open(entry) as stream:
                                data = stream.read(MAX_FILE_BYTES + 1)
                        except (RuntimeError, BadZipFile, OSError, NotImplementedError):
                            error = 'ZIP成员损坏或压缩方式不支持，请重新打包。'
                    result.append({'filename': name, 'data': data, 'error': error})
                return _unique(result)
        except (BadZipFile, OSError, ValueError):
            _reject('invalid_batch_zip', 'ZIP损坏或格式不合法，请重新打包。')
    return _unique([{'filename': str(name).replace('\\', '/').rsplit('/', 1)[-1], 'data': data, 'error': None}
                    for name, data in files])


def _unique(items):
    names = [item['filename'] for item in items]
    if len(set(names)) != len(names):
        _reject('duplicate_batch_filename', '包内文件名重复，无法明确选择角色；请重命名后提交。')
    return items


def assign_roles(items, roles=None):
    roles = {} if roles is None else roles
    if (not isinstance(roles, dict) or set(roles) - {row['filename'] for row in items}
            or any(not isinstance(role, str) or role not in ROLES for role in roles.values())):
        _reject('invalid_batch_roles', '角色只能是primary、attachment或supplement，且必须对应包内文件。')
    if sum(role == 'primary' for role in roles.values()) > 1:
        _reject('multiple_primary', '一个合同包仅指定一件主合同，请修正角色或拆分。')
    for item in items:
        name = item['filename']
        inferred = name not in roles
        role = roles.get(name)
        if inferred:
            role = ('supplement' if re.search('补充|变更协议|supplement', name, re.I) else
                    'attachment' if re.search('附件|附表|清单|报价|图纸|attachment', name, re.I) else None)
        item.update(role=role, inferred=inferred)
    unassigned = [row for row in items if row['role'] is None]
    if unassigned and not any(row['role'] == 'primary' for row in items):
        primary = max(unassigned, key=lambda row: (bool(re.search('主合同|正文|primary', row['filename'], re.I)), row.get('page_count') or 0))
        primary['role'] = 'primary'
    for row in unassigned:
        if row['role'] is None:
            row['role'] = 'attachment'
    return items


def inspect_batch(files, roles=None):
    from pypdf import PdfReader
    items = expand_uploads(files)
    for item in items:
        item['page_count'] = None
        if item['error']:
            continue
        suffix = Path(item['filename']).suffix.lower()
        if suffix not in BATCH_SUPPORTED_SUFFIXES:
            item['error'] = _BATCH_UNSUPPORTED_MSG
        elif len(item['data']) > MAX_FILE_BYTES:
            item['error'] = '单件超过5 MiB，请拆分该文件。'
        elif suffix == '.docx':
            try:
                _validate_container(item['data'], '.docx')
                from docx import Document

                document = Document(BytesIO(item['data']))
                para_chars = sum(len((para.text or '').strip()) for para in document.paragraphs)
                table_chars = sum(
                    len((cell.text or '').strip())
                    for table in document.tables
                    for r in table.rows
                    for cell in r.cells
                )
                total_chars = para_chars + table_chars
                if total_chars == 0:
                    raise ValueError('empty_docx')
                item['page_count'] = max(1, min(100, (total_chars + 1799) // 1800))
            except ReviewError as error:
                item['error'] = error.message
            except Exception:
                item['error'] = 'DOCX损坏或加密，无法读取内容；未启动该件审查。'
        else:
            try:
                reader = PdfReader(BytesIO(item['data']))
                if reader.is_encrypted and not reader.decrypt(''):
                    raise ValueError()
                item['page_count'] = len(reader.pages)
            except Exception:
                item['error'] = 'PDF损坏或加密，无法核实页数；未启动该件审查。'
    pages = sum(row['page_count'] or 0 for row in items)
    if pages > MAX_BATCH_PAGES:
        _reject('batch_page_limit', f'合同包共{pages}页，超过200页；整包未启动审查，请拆分后提交。', 413)
    return assign_roles(items, roles)


def _text_pdf_only(item):
    from pypdf import PdfReader
    from src.data_loader.documents import _has_image
    _validate_container(item['data'], '.pdf')
    try:
        reader = PdfReader(BytesIO(item['data']))
        for page in reader.pages:
            text = page.extract_text() or ''
            valid = sum(char.isalnum() and char != '\ufffd' for char in text)
            if not valid or (valid <= 50 and _has_image(page)):
                _reject('batch_ocr_required', '需单独开启 OCR 审查；本批未调用OCR。')
    except ReviewError:
        raise
    except Exception:
        _reject('invalid_batch_pdf', 'PDF页面读取失败，未启动该件审查。')


def _label(value):
    import html
    return re.sub(r'([\\`*_{}\[\]()#+.!|>~-])', r'\\\1', html.escape(str(value), quote=True).replace('\n', ' ').replace('\r', ' '))


def review_batch(service, files, roles=None, *, on_result=None, history_lookup=None,
                 stance: str = 'neutral', rag_calibrate: bool = False):
    clean_stance = str(stance or 'neutral').strip() or 'neutral'
    if clean_stance not in VALID_BATCH_STANCES:
        _reject('invalid_stance', '审查立场仅支持 neutral、party_a 或 party_b。', 422)
    rag_flag = bool(rag_calibrate)
    rag_policy = 'topic_calibrated' if rag_flag else 'default'
    items = inspect_batch(files, roles)
    rows = []
    for item in items:
        row = {key: item[key] for key in ('filename', 'role', 'inferred', 'page_count')}
        row.update(status='failed', review_completed=False, review_id=str(uuid4()), risk_score=None, hit_count=0, report_markdown=None)
        try:
            if item['error']:
                _reject('batch_member_invalid', item['error'])
            suffix = Path(item['filename']).suffix.lower()
            if suffix == '.pdf':
                _text_pdf_only(item)
            else:
                _validate_container(item['data'], suffix)
            extra_options = {"history_lookup": history_lookup} if history_lookup is not None else {}
            if clean_stance != 'neutral':
                extra_options["stance"] = clean_stance
            if rag_flag:
                extra_options["rag_calibrate"] = True
            result = service.review_bytes(item['data'], Path(item['filename']).name, mode='rule_based',
                allow_ocr=False, package_role=item['role'], role_inferred=item['inferred'], _review_id=row['review_id'],
                **extra_options)
            if on_result:
                row['persistence'] = on_result(result)
            compliance = (result.get('rule_result') or {}).get('compliance_result') or {}
            context_only = item['role'] == 'attachment'
            row.update(status='ok', review_completed=True, review_id=result['review_id'],
                risk_score=None if context_only else compliance.get('risk_score'),
                hit_count=0 if context_only else sum(len(f.get('matched_rules') or []) for f in compliance.get('findings') or []),
                assessment_status=result.get('assessment_status'), report_markdown=result['report_markdown'], reason=None)
        except ReviewError as error:
            row.update(reason=error.message, error_code=error.code)
        except Exception:
            row.update(reason='该件审查或入库异常，未确认成功；其他文件继续处理。', error_code='batch_member_failed')
        if row['status'] == 'failed':
            row['review_completed'] = False
            row['report_markdown'] = '# 本件未完成审查\n\n' + _label(row['filename']) + '\n\n未完成：' + row['reason'] + '\n'
            folder = service.storage/row['review_id']
            folder.mkdir(parents=True, exist_ok=True)
            # Do not create result.json or a successful business review from a failure.
            with (folder/'failure-report.md').open('x', encoding='utf-8') as stream:
                stream.write(row['report_markdown'])
            with (folder/'failure.json').open('x', encoding='utf-8') as stream:
                json.dump(row, stream, ensure_ascii=False, indent=2)
        rows.append(row)
    overview = {'file_count': len(rows), 'ok_count': sum(row['status'] == 'ok' for row in rows),
        'failed_count': sum(row['status'] == 'failed' for row in rows),
        'known_page_count': sum(row['page_count'] or 0 for row in rows),
        'unknown_page_files': sum(row['page_count'] is None for row in rows),
        'total_hit_count': sum(row['hit_count'] for row in rows),
        'primary': next((row['filename'] for row in rows if row['role'] == 'primary'), None),
        'stance': clean_stance,
        'rag_policy': rag_policy}
    markdown = ['# 合同包审查报告', '',
        f"件数：{overview['file_count']}；成功：{overview['ok_count']}；失败：{overview['failed_count']}；已核页数：{overview['known_page_count']}；未核页数文件：{overview['unknown_page_files']}；规则总命中条次：{overview['total_hit_count']}。",
        f"主合同：{_label(overview['primary'] or '未指定')}；审查立场：{_STANCE_LABELS_ZH.get(clean_stance, clean_stance)}；RAG 策略：{rag_policy}。",
        '角色推断仅供确认。附件仅解析原文，不按主合同判断风险；包内没有整体法律结论。空值表示未判定。', '',
        '|文件|角色|来源|状态|风险指数|命中条次|', '|---|---|---|---|---|---|']
    for row in rows:
        role_label = _ROLE_LABELS_ZH.get(row['role'], row['role'])
        source_label = '系统推断（待核对）' if row['inferred'] else '用户指定'
        markdown.append('|'+ '|'.join([_label(row['filename']), role_label, source_label,
            row['status'], str(row['risk_score']) if row['risk_score'] is not None else '—', str(row['hit_count'])])+'|')
    for index, row in enumerate(rows, 1):
        markdown.extend(['', f"## {index}. {_label(row['filename'])}", '',
                         ('审查标识：' if row['review_completed'] else '失败编号（非完成审查记录）：') + row['review_id'], '',
                         row['report_markdown'] if row['status'] == 'ok' else '未完成：' + row['reason']])
    identifier = str(uuid4())
    result = {'batch_id': identifier, 'status': 'completed' if not overview['failed_count'] else 'partial' if overview['ok_count'] else 'failed',
              'overview': overview, 'items': rows, 'report_markdown': '\n'.join(markdown)+'\n',
              'limits': {'files': MAX_BATCH_FILES, 'pages': MAX_BATCH_PAGES, 'single_file_bytes': MAX_FILE_BYTES}, 'ocr_calls': 0}
    folder = service.storage / identifier
    folder.mkdir(parents=True, exist_ok=False)
    (folder/'batch.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (folder/'package-report.md').write_text(result['report_markdown'], encoding='utf-8')
    return result


def _safe_archive_stem(raw_name: str, idx: int) -> str:
    stem = Path(str(raw_name or f'doc-{idx}')).stem
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', '_', stem).strip('._')
    return (cleaned[:48] or f'doc-{idx}')


def _build_batch_summary_docx(
    ordered_ids: list[str],
    reviews_by_id: dict[str, dict],
    *,
    roles_by_id: dict[str, str],
    conflict_analysis: dict | None,
    batch_overview: dict | None,
) -> bytes:
    """使用 python-docx 生成合同包综合审查汇总 Word（含逐份清单与跨文档冲突矩阵）。"""
    from docx import Document

    doc = Document()
    doc.add_heading('合同包批量审查一体化汇总报告', level=0)

    ov = batch_overview if isinstance(batch_overview, dict) else {}
    stance_val = str(ov.get('stance') or 'neutral')
    rag_val = str(ov.get('rag_policy') or 'default')
    doc.add_paragraph(
        f"纳入文件数：{len(ordered_ids)} 件 | 审查立场：{_STANCE_LABELS_ZH.get(stance_val, stance_val)} | RAG 策略：{rag_val}"
    )
    if ov:
        doc.add_paragraph(
            f"包概览：成功 {ov.get('ok_count', len(ordered_ids))} 件，失败 {ov.get('failed_count', 0)} 件，"
            f"已核页数 {ov.get('known_page_count', '—')} 页，规则总命中 {ov.get('total_hit_count', 0)} 条次。"
        )
    doc.add_paragraph('注：附件仅解析原文背景，不直接作违规判定；空值不代表低风险，所有结论须由人工复核确认。')

    doc.add_heading('一、合同包逐件审查摘要', level=1)
    table = doc.add_table(rows=1, cols=6)
    table.style = 'Table Grid'
    headers = ['序号', '文件名', '包内角色', '识别场景', '规则风险分', '命中条次']
    for col_i, h in enumerate(headers):
        table.rows[0].cells[col_i].text = h

    for pos, rid in enumerate(ordered_ids, 1):
        payload = reviews_by_id.get(rid) or {}
        rule = payload.get('rule_result') or {}
        comp = rule.get('compliance_result') or {}
        role_code = str(
            roles_by_id.get(rid)
            or payload.get('package_role')
            or (payload.get('package_context') or {}).get('role')
            or 'attachment'
        )
        context_only = role_code == 'attachment'
        hit_cnt = 0 if context_only else sum(len(f.get('matched_rules') or []) for f in (comp.get('findings') or []))
        risk_val = '—（附件）' if context_only else (str(comp.get('risk_score')) if comp.get('risk_score') is not None else '未判定')
        row_cells = table.add_row().cells
        row_cells[0].text = str(pos)
        row_cells[1].text = str(payload.get('filename') or rid[:8])
        row_cells[2].text = _ROLE_LABELS_ZH.get(role_code, role_code)
        row_cells[3].text = str(rule.get('scenario') or payload.get('scenario') or '通用')
        row_cells[4].text = risk_val
        row_cells[5].text = str(hit_cnt)

    if isinstance(conflict_analysis, dict) and conflict_analysis.get('status') == 'success':
        doc.add_heading('二、跨文档条款冲突深审摘要', level=1)
        if conflict_analysis.get('overall_summary'):
            doc.add_paragraph(f"总体评估：{conflict_analysis['overall_summary']}")
        conflicts = [c for c in (conflict_analysis.get('conflicts') or []) if isinstance(c, dict)]
        if conflicts:
            ctbl = doc.add_table(rows=1, cols=4)
            ctbl.style = 'Table Grid'
            for col_i, h in enumerate(['维度/风险', '冲突议题', '文件对照摘录', '冲突分析与处理建议']):
                ctbl.rows[0].cells[col_i].text = h
            for c in conflicts:
                cells = ctbl.add_row().cells
                cells[0].text = f"[{c.get('dimension') or '冲突'}] {c.get('severity') or '中'}风险"
                cells[1].text = str(c.get('title') or '')
                cells[2].text = (
                    f"{c.get('doc_a_name') or '文档A'}：{c.get('doc_a_excerpt') or ''}\n"
                    f"vs\n"
                    f"{c.get('doc_b_name') or '文档B'}：{c.get('doc_b_excerpt') or ''}"
                )
                cells[3].text = f"{c.get('conflict_analysis') or ''}\n处理建议：{c.get('resolution_advice') or ''}"
        else:
            doc.add_paragraph('跨文档冲突深审未发现已核验的条款实质性矛盾。')

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_batch_dossier_zip(
    review_ids: list[str],
    *,
    reviews_by_id: dict[str, dict],
    source_docx_by_id: dict[str, bytes | None] | None = None,
    roles_by_id: dict[str, str] | None = None,
    conflict_analysis: dict | None = None,
    batch_overview: dict | None = None,
) -> bytes:
    """将合同包汇总 Word、商业要素 CSV 台账与全部单件批注稿打包为一体交付 ZIP。"""
    from src.agents.key_terms import build_library_ledger_csv, extract_key_terms
    from src.services.docx_export import build_annotated_docx

    ordered_ids = [rid for rid in review_ids if rid in reviews_by_id]
    role_map = roles_by_id if isinstance(roles_by_id, dict) else {}
    src_map = source_docx_by_id if isinstance(source_docx_by_id, dict) else {}

    summary_docx = _build_batch_summary_docx(
        ordered_ids,
        reviews_by_id,
        roles_by_id=role_map,
        conflict_analysis=conflict_analysis,
        batch_overview=batch_overview,
    )

    ledger_rows = [
        extract_key_terms(reviews_by_id[rid], contract_id=str((reviews_by_id[rid] or {}).get('db_contract_id') or ''))
        for rid in ordered_ids
    ]
    ledger_csv = build_library_ledger_csv(ledger_rows)

    md_lines = ['# 合同包一体化审查摘要', '']
    manifest_items = []
    out_buf = BytesIO()
    with ZipFile(out_buf, 'w', compression=ZIP_DEFLATED) as zf:
        zf.writestr('00-合同包审查汇总报告.docx', summary_docx)
        zf.writestr('01-合同包核心商业要素台账.csv', ledger_csv)

        for idx, rid in enumerate(ordered_ids, 1):
            payload = reviews_by_id[rid]
            fname = str(payload.get('filename') or f'contract-{idx}')
            stem = _safe_archive_stem(fname, idx)
            annotated = build_annotated_docx(payload, source_docx_bytes=src_map.get(rid))
            arc_name = f'02-单件批注稿/{idx:02d}-{stem}-annotated.docx'
            zf.writestr(arc_name, annotated)
            manifest_items.append({
                'index': idx,
                'review_id': rid,
                'filename': fname,
                'role': role_map.get(rid) or payload.get('package_role') or (payload.get('package_context') or {}).get('role') or '',
                'archive_path': arc_name,
            })
            md_lines.append(f"## {idx}. {fname} (`{rid[:8]}`)")
            md_lines.append(str(payload.get('report_markdown') or ''))
            md_lines.append('')

        zf.writestr('03-合同包汇总报告.md', '\n'.join(md_lines).encode('utf-8'))
        zf.writestr('manifest.json', json.dumps({
            'file_count': len(ordered_ids),
            'overview': batch_overview or {},
            'has_conflict_analysis': bool(isinstance(conflict_analysis, dict) and conflict_analysis.get('status') == 'success'),
            'items': manifest_items,
        }, ensure_ascii=False, indent=2).encode('utf-8'))
    return out_buf.getvalue()
