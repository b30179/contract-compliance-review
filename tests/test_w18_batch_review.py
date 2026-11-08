"""Synthetic PDFs and new isolated stores only; no third-party original uploads."""
from io import BytesIO
from functools import lru_cache
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile, ZipInfo

import pytest

from src.runtime import ROOT
from src.services.batch_review import inspect_batch, review_batch
from src.services.review import ReviewError, ReviewService, _today

TEXT = '合成合同测试，不是业务事实。第一条 付款\n甲方于2026年12月1日付款。第二条 责任\n甲方不承担任何责任。'


@lru_cache(maxsize=32)
def pdf_bytes(pages=1, text=TEXT):
    import fitz
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject
    with fitz.open() as doc:
        for index in range(pages):
            page = doc.new_page()
            if text:
                page.insert_text((50, 70), text + f'\n合成页码{index + 1}', fontname='china-s', fontsize=10)
        data = doc.tobytes()
    # All fixture text is BMP. Declare the matching standard UCS2 CMap so both
    # PyMuPDF and pypdf read the generated text, without platform fonts/downloads.
    writer = PdfWriter(); writer.clone_document_from_reader(PdfReader(BytesIO(data)))
    for page in writer.pages:
        for font in (page.get('/Resources') or {}).get('/Font', {}).values():
            font.get_object()[NameObject('/Encoding')] = NameObject('/UniGB-UCS2-H')
    output = BytesIO(); writer.write(output)
    return output.getvalue()


def zip_bytes(files):
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        for name, data in files:
            archive.writestr(name, data)
    return stream.getvalue()


def image_pdf_bytes(header=''):
    import fitz
    from PIL import Image, ImageDraw
    image = Image.new('RGB', (600, 800), 'white')
    ImageDraw.Draw(image).text((30, 50), 'SYNTHETIC IMAGE CONTRACT - NOT A REAL DOCUMENT', fill='black')
    stream = BytesIO(); image.save(stream, format='PNG')
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_image(page.rect, stream=stream.getvalue())
        if header:
            page.insert_text((50, 50), header)
        return doc.tobytes()


class FakeService:
    """Only the batch bookkeeping tests use fixed fake scores, never reports of quality."""
    def __init__(self, directory):
        self.storage = directory / 'reviews'
        self.calls = []

    def review_bytes(self, data, filename, **kwargs):
        self.calls.append((filename, kwargs))
        if filename == '故障.pdf':
            raise ReviewError(422, 'synthetic_failure', '合成审查故障')
        identifier = kwargs['_review_id']
        folder = self.storage / identifier; folder.mkdir(parents=True)
        (folder/'report.md').write_text('合成报告，不是业务结果。', encoding='utf-8')
        attachment = kwargs['package_role'] == 'attachment'
        return {'review_id': identifier, 'report_markdown': '# 合成报告\n不用于质量结论。',
            'assessment_status': 'attachment_context_only' if attachment else 'completed',
            'rule_result': {'compliance_result': {'risk_score': None if attachment else 50,
                'findings': [] if attachment else [{'matched_rules': [{'rule_id': 'fixture-only'}]}]}}}


def prepare_small_index(service):
    from tests.test_rag import fixture_law
    service.laws_path.parent.mkdir(parents=True, exist_ok=True)
    service.laws_path.write_text(json.dumps(fixture_law('w18-fixture-only-not-real-law'), ensure_ascii=False)+'\n', encoding='utf-8')
    ready = service.prepare_index()
    assert ready['status'] == 'ready'
    return ready


def test_file_count_limit_rejects_whole_batch_before_any_review(tmp_path):
    service = FakeService(tmp_path)
    with pytest.raises(ReviewError, match='20'):
        review_batch(service, [(f'{i}.pdf', b'') for i in range(21)])
    assert not service.calls and not service.storage.exists()


def test_total_page_limit_rejects_without_truncating_or_reviewing(tmp_path):
    service = FakeService(tmp_path)
    with pytest.raises(ReviewError) as error:
        review_batch(service, [('主合同.pdf', pdf_bytes(101)), ('附件.pdf', pdf_bytes(100))])
    assert error.value.code == 'batch_page_limit' and '201' in error.value.message
    assert not service.calls


def test_exact_two_hundred_pages_and_twenty_files_are_accepted(tmp_path):
    service = FakeService(tmp_path)
    result = review_batch(service, [(f'{i}.pdf', pdf_bytes(10)) for i in range(20)])
    assert result['overview']['file_count'] == 20 and result['overview']['known_page_count'] == 200
    assert result['overview']['ok_count'] == 20


def test_single_file_page_limit_is_not_raised_by_batch(tmp_path):
    service = FakeService(tmp_path)
    result = review_batch(service, [('主合同.pdf', pdf_bytes(101)), ('补充协议.pdf', pdf_bytes())])
    assert result['items'][0]['error_code'] == 'pdf_too_many_pages'
    assert result['overview']['failed_count'] == 1 and result['overview']['ok_count'] == 1


def test_partial_failures_and_unknown_page_counts_remain_visible(tmp_path):
    service = FakeService(tmp_path)
    result = review_batch(service, [('主合同.pdf', pdf_bytes()), ('损坏.pdf', b'bad pdf'), ('说明.txt', b'text')])
    assert result['status'] == 'partial'
    assert result['overview']['ok_count'] == 1 and result['overview']['failed_count'] == 2
    assert result['overview']['unknown_page_files'] == 2
    assert r'损坏\.pdf' in result['report_markdown'] and '未完成' in result['report_markdown']
    assert len(service.calls) == 1


def test_role_inference_uses_names_then_page_count():
    result = inspect_batch([('甲.pdf', pdf_bytes(2)), ('乙.pdf', pdf_bytes()),
                            ('附件清单.pdf', pdf_bytes(3)), ('补充协议.pdf', pdf_bytes())])
    assert [row['role'] for row in result] == ['primary', 'attachment', 'attachment', 'supplement']
    assert all(row['inferred'] for row in result)


def test_explicit_roles_override_inference_and_multiple_primaries_reject():
    files = [('主合同.pdf', pdf_bytes()), ('附件.pdf', pdf_bytes())]
    result = inspect_batch(files, {'主合同.pdf': 'attachment', '附件.pdf': 'primary'})
    assert [row['role'] for row in result] == ['attachment', 'primary']
    assert not any(row['inferred'] for row in result)
    with pytest.raises(ReviewError) as error:
        inspect_batch(files, dict.fromkeys(['主合同.pdf', '附件.pdf'], 'primary'))
    assert error.value.code == 'multiple_primary'


def test_zip_independent_ids_folders_reports_and_accurate_overview(tmp_path):
    service = FakeService(tmp_path)
    package = zip_bytes([('包/主合同.pdf', pdf_bytes()), ('包/附件.pdf', pdf_bytes()), ('补充协议.pdf', pdf_bytes())])
    result = review_batch(service, [('包.zip', package)])
    ids = {row['review_id'] for row in result['items']}
    assert len(ids) == 3 and all((service.storage/rid/'report.md').is_file() for rid in ids)
    assert result['overview']['primary'] == '包/主合同.pdf'
    assert result['overview']['total_hit_count'] == 2
    assert result['items'][1]['risk_score'] is None and result['items'][1]['hit_count'] == 0
    assert all(call[1]['allow_ocr'] is False and call[1]['mode'] == 'rule_based' for call in service.calls)
    assert (service.storage/result['batch_id']/'package-report.md').read_text(encoding='utf-8') == result['report_markdown']


@pytest.mark.parametrize('name', ['../escape.pdf', '/absolute.pdf', 'C:/escape.pdf', 'folder/../../escape.pdf'])
def test_zip_traversal_paths_are_never_extracted(name):
    with pytest.raises(ReviewError) as error:
        inspect_batch([('bad.zip', zip_bytes([(name, pdf_bytes())]))])
    assert error.value.code == 'unsafe_zip_member'


def test_zip_symlink_and_duplicate_names_reject():
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        info = ZipInfo('link.pdf'); info.create_system = 3; info.external_attr = 0o120777 << 16
        archive.writestr(info, b'elsewhere')
    with pytest.raises(ReviewError) as error:
        inspect_batch([('symlink.zip', stream.getvalue())])
    assert error.value.code == 'unsafe_zip_member'
    with pytest.raises(ReviewError) as error:
        inspect_batch([('x.pdf', pdf_bytes()), ('x.pdf', pdf_bytes())])
    assert error.value.code == 'duplicate_batch_filename'


@pytest.mark.parametrize('header', ['', 'SHORT HEADER'])
def test_image_pdf_is_explicit_failure_without_ocr_even_if_env_enabled(tmp_path, monkeypatch, header):
    monkeypatch.setenv('CONTRACT_REVIEW_OCR_ENABLED', '1')
    with patch('src.data_loader.ocr_runtime.get_ocr_runtime', side_effect=AssertionError('No OCR in batch')) as ocr:
        result = review_batch(FakeService(tmp_path), [('主合同.pdf', pdf_bytes()), ('扫描页.pdf', image_pdf_bytes(header))])
    assert result['items'][1]['error_code'] == 'batch_ocr_required'
    assert '需单独开启 OCR 审查' in result['items'][1]['reason']
    assert result['overview']['ok_count'] == 1 and result['ocr_calls'] == 0
    ocr.assert_not_called()


def test_attachment_real_service_does_not_execute_rule_graph_or_llm():
    service = ReviewService(ROOT/'.runtime/w18'/('attachment-'+uuid4().hex))
    service._state = {'status': 'ready', 'as_of': _today()}
    with patch.object(service, '_run_rules', side_effect=AssertionError('No graph for attachment')) as graph, \
         patch('src.services.llm.LLMAdviser.advise', side_effect=AssertionError('No LLM for attachment')) as llm:
        result = service.review_bytes(pdf_bytes(), '附件.pdf', mode='auto', allow_ocr=False,
                                      package_role='attachment', role_inferred=True)
    graph.assert_not_called(); llm.assert_not_called()
    assert result['assessment_status'] == 'attachment_context_only'
    assert result['rule_result']['compliance_result']['risk_score'] is None
    assert '不按主合同进行风险判断' in result['report_markdown']
    assert result['package_context']['ocr_allowed'] is False


def test_one_review_failure_does_not_cancel_later_members(tmp_path):
    service = FakeService(tmp_path)
    result = review_batch(service, [('故障.pdf', pdf_bytes()), ('补充协议.pdf', pdf_bytes())])
    assert result['items'][0]['status'] == 'failed' and result['items'][1]['status'] == 'ok'


def test_real_offline_batch_api_owns_each_review_and_preflight_does_not_write(tmp_path):
    from fastapi.testclient import TestClient
    from tests.test_w17_adoption_log import api_fixture
    with api_fixture(tmp_path) as fixture:
        service = fixture['app'].state.workspace.service
        prepare_small_index(service)
        files = [('files', ('主合同.pdf', pdf_bytes(), 'application/pdf')),
                 ('files', ('附件.pdf', pdf_bytes(text=TEXT+'附件清单。'), 'application/pdf'))]
        client = fixture['client']
        before = set(service.storage.glob('*')) if service.storage.exists() else set()
        preview = client.post('/api/review/batch', files=files, data={'inspect_only': 'true'})
        assert preview.status_code == 200 and preview.json()['review_started'] is False
        assert (set(service.storage.glob('*')) if service.storage.exists() else set()) == before
        response = client.post('/api/review/batch', files=files)
        assert response.status_code == 200
        result = response.json()
        assert result['overview']['ok_count'] == 2 and result['overview']['total_hit_count'] == 1
        assert [row['risk_score'] for row in result['items']] == [80, None]
        with TestClient(fixture['app']) as other:
            for row in result['items']:
                assert client.get('/api/review/'+row['review_id']).status_code == 200
                assert other.get('/api/review/'+row['review_id']).status_code == 404
                assert (service.storage/row['review_id']/'result.json').is_file()
                assert row['persistence']['persisted'] is True


def test_original_single_upload_caps_remain():
    from src.services.review import MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_CHARACTERS, MAX_CLAUSES
    assert (MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_CHARACTERS, MAX_CLAUSES) == (5*1024*1024, 100, 60000, 150)


def test_generated_pdf_fixture_has_exact_portable_text_layer():
    from pypdf import PdfReader
    assert TEXT in PdfReader(BytesIO(pdf_bytes())).pages[0].extract_text()


@pytest.mark.parametrize('roles', [[], {'主合同.pdf': []}, {'unknown.pdf': 'primary'}, {'主合同.pdf': 'unknown'}])
def test_invalid_client_role_values_are_controlled_errors(roles):
    with pytest.raises(ReviewError) as error:
        inspect_batch([('主合同.pdf', pdf_bytes())], roles)
    assert error.value.code == 'invalid_batch_roles'


def test_api_oversized_member_fails_only_that_member(tmp_path):
    from tests.test_w17_adoption_log import api_fixture
    with api_fixture(tmp_path) as f:
        service = f['app'].state.workspace.service
        response = f['client'].post('/api/review/batch', data={'inspect_only': 'true'}, files=[
            ('files', ('超大.pdf', b'x'*(5*1024*1024+1), 'application/pdf')),
            ('files', ('主合同.pdf', pdf_bytes(), 'application/pdf'))])
        assert response.status_code == 200
        items = response.json()['items']
        assert '5 MiB' in items[0]['error'] and items[1]['error'] is None
        assert not service.storage.exists()


def test_failed_items_have_distinct_attempt_ids_and_standalone_failure_reports(tmp_path):
    service = FakeService(tmp_path)
    result = review_batch(service, [('主合同.pdf', pdf_bytes()), ('坏文件.pdf', b'bad'), ('故障.pdf', pdf_bytes())])
    assert len({row['review_id'] for row in result['items']}) == 3
    failed = [row for row in result['items'] if row['status'] == 'failed']
    assert len(failed) == 2
    for row in failed:
        folder = service.storage/row['review_id']
        assert (folder/'failure-report.md').read_text(encoding='utf-8') == row['report_markdown']
        assert json.loads((folder/'failure.json').read_text(encoding='utf-8'))['review_completed'] is False
        assert not (folder/'result.json').exists()
