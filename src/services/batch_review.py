"""Bounded PDF packages: preflight the whole package, then review independently."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
from uuid import uuid4
from zipfile import ZipFile, BadZipFile

from src.services.review import ReviewError, MAX_FILE_BYTES, _validate_container

MAX_BATCH_FILES = 20
MAX_BATCH_PAGES = 200
MAX_BATCH_BYTES = MAX_BATCH_FILES * MAX_FILE_BYTES
ROLES = {'primary', 'attachment', 'supplement'}
BATCH_SUPPORTED_SUFFIXES = {'.pdf', '.docx'}
_BATCH_UNSUPPORTED_MSG = '批量仅支持PDF或DOCX；其余格式请走单件入口或先转PDF／DOCX。'
_ROLE_LABELS_ZH = {'primary': '主合同', 'attachment': '附件', 'supplement': '补充协议'}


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


def review_batch(service, files, roles=None, *, on_result=None, history_lookup=None):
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
            history_options = {"history_lookup": history_lookup} if history_lookup is not None else {}
            result = service.review_bytes(item['data'], Path(item['filename']).name, mode='rule_based',
                allow_ocr=False, package_role=item['role'], role_inferred=item['inferred'], _review_id=row['review_id'],
                **history_options)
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
        'primary': next((row['filename'] for row in rows if row['role'] == 'primary'), None)}
    markdown = ['# 合同包审查报告', '',
        f"件数：{overview['file_count']}；成功：{overview['ok_count']}；失败：{overview['failed_count']}；已核页数：{overview['known_page_count']}；未核页数文件：{overview['unknown_page_files']}；规则总命中条次：{overview['total_hit_count']}。",
        '主合同：' + _label(overview['primary'] or '未指定') + '。',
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
