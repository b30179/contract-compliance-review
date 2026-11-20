"""Human gold labels and separate suggestion actions; loading/scoring never writes."""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from zipfile import ZIP_DEFLATED, ZipFile
from urllib.parse import urlencode
from uuid import uuid4

from src.runtime import ROOT

DATASET = ROOT / 'data/eval/w11_version_pairs_complete.json'
HUMAN_CSV = ROOT / 'data/eval/w12_version_human_review.csv'
KEYS = ('change', 'left_start', 'left_end', 'right_start', 'right_end')
FIELDS = ('dataset_sha256', 'case_id', 'edit_id', 'reviewer', 'reviewer_role',
          'actor_user_id', 'decision', 'note', 'human_gold_json', 'reviewed_at_utc', 'previous_revision')
DECISIONS = ('对', '错', '边界差异')
ALL_BATCH = '全部条目'
QUEUE_FILTERS = ('全部', '未复核', '已完成', '我复核的')
EXPORT_FIELDS = ('dataset_sha256', 'case_id', 'edit_id', 'left_start', 'left_end', 'right_start',
                 'right_end', 'left_snippet', 'right_snippet', 'decision', 'human_gold_json',
                 'reviewer', 'reviewer_role', 'actor_user_id', 'reviewed_at_utc', 'note',
                 'revision', 'previous_revision')
_LOCK = threading.RLock()


@dataclass(frozen=True)
class ReviewBatch:
    name: str
    edit_ids: tuple[str, ...]


def annotation_zip(json_data: bytes, csv_data: bytes) -> bytes:
    buffer = io.BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr('annotations.json', json_data)
        archive.writestr('annotations.csv', csv_data)
    return buffer.getvalue()


def _spreadsheet_text(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


@contextmanager
def _write_lock(path):
    # Invoked only by an explicit save, never on load/score/exit.
    lock_path = _lock_path(path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        flags = os.O_RDWR | getattr(os, 'O_BINARY', 0)
        try:
            descriptor = os.open(lock_path, flags | os.O_CREAT | os.O_EXCL, 0o666)
        except FileExistsError:
            descriptor = os.open(lock_path, flags)
        with os.fdopen(descriptor, 'r+b', buffering=0) as stream:
            def write_sentinel():
                if hasattr(os, 'pwrite'):
                    os.pwrite(descriptor, b'0', 0)
                else:
                    # Windows has no pwrite. This handle has a private offset.
                    stream.seek(0)
                    stream.write(b'0')

            repair_after_lock = False
            if os.fstat(descriptor).st_size == 0:
                try:
                    write_sentinel()
                except PermissionError:
                    # An existing byte needs no repair. If another process
                    # holds the empty byte range, finish recovery after it unlocks.
                    repair_after_lock = os.fstat(descriptor).st_size == 0
            stream.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX)
            try:
                if repair_after_lock and os.fstat(descriptor).st_size == 0:
                    write_sentinel()
                yield
            finally:
                stream.seek(0)
                if os.name == 'nt':
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream, fcntl.LOCK_UN)


def _lock_path(path):
    identity = os.path.normcase(str(Path(path).resolve()))
    return ROOT / '.runtime/locks/human-review' / (hashlib.sha256(identity.encode('utf-8')).hexdigest() + '.lock')


ADOPTION_LOG = ROOT / 'data/eval/w17_llm_adoptions.jsonl'
ADOPTION_FIELDS = ('record_id', 'record_kind', 'review_id', 'suggestion_id', 'clause_index',
                   'suggestion_summary', 'evidence', 'evidence_sha256', 'source_text_sha256',
                   'source_ref', 'source_start', 'source_end', 'model', 'review_created_at_utc',
                   'recorded_at_utc', 'decision', 'operator_id', 'operator_kind',
                   'human_review_completed', 'previous_record_id')


def _adoption_actor(actor):
    if (getattr(actor, 'kind', None) != 'user' or not isinstance(getattr(actor, 'id', None), str)
            or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', actor.id)):
        raise ValueError('请先登录，再保存或读取自己的建议采纳记录。')
    return hashlib.sha256(('user:' + actor.id).encode('utf-8')).hexdigest()


def _adoption_time(value):
    try:
        stamp = datetime.fromisoformat(value)
        return stamp.astimezone(timezone.utc).isoformat() if stamp.tzinfo else ''
    except (ValueError, TypeError):
        return ''


def _redact_adoption(value):
    from scripts.w13_desensitize import find_sensitive
    chars = list(value)
    spans = [(start, end) for start, end, _ in find_sensitive(value)]
    for pattern in (r'\bsk-[A-Za-z0-9_-]{12,}', r'\beyJ[\w-]+\.[\w-]+\.[\w-]+',
                    r'(?i)\bBearer\s+[^\s,;<>]+',
                    r'(?:[¥￥]\s*\d[\d,.]*|\d[\d,.]*(?:万|亿)?元|\d+(?:\.\d+)?[%％])'):
        spans.extend(match.span() for match in re.finditer(pattern, value))
    for start, end in spans:
        chars[start:end] = ['■'] * (end - start)
    return ''.join(chars)


def _validate_adoption_row(row):
    if not isinstance(row, dict) or set(row) != set(ADOPTION_FIELDS):
        raise ValueError('采纳记录字段不匹配。')
    if (row['record_kind'] != 'llm_suggestion_adoption' or row['decision'] not in {'adopted', 'rejected'}
            or row['operator_kind'] != 'user' or row['human_review_completed'] is not False):
        raise ValueError('采纳来源或动作无效。')
    for field in ('record_id', 'review_id', 'suggestion_id', 'model', 'operator_id', 'evidence', 'suggestion_summary'):
        if not isinstance(row[field], str) or not row[field] or len(row[field]) > 5000:
            raise ValueError('采纳标识或文本无效。')
    if not re.fullmatch(r'[a-f0-9]{32}', row['record_id']):
        raise ValueError('记录ID无效。')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', row['review_id']):
        raise ValueError('审查ID无效。')
    for field in ('operator_id', 'evidence_sha256', 'source_text_sha256'):
        if not isinstance(row[field], str) or not re.fullmatch(r'[a-f0-9]{64}', row[field]):
            raise ValueError('采纳来源摘要无效。')
    if (type(row['clause_index']) is not int or row['clause_index'] < 0
            or type(row['source_start']) is not int or type(row['source_end']) is not int
            or not 0 <= row['source_start'] < row['source_end']
            or row['source_end'] - row['source_start'] != len(row['evidence'])
            or row['source_ref'] != 'review.rule_result.text'):
        raise ValueError('采纳证据位置无效。')
    if not re.fullmatch(re.escape(row['review_id']) + r':[a-f0-9]{24}', row['suggestion_id']):
        raise ValueError('建议标识无效。')
    previous = row['previous_record_id']
    if not isinstance(previous, str) or (previous and not re.fullmatch(r'[a-f0-9]{32}', previous)):
        raise ValueError('采纳历史来源无效。')
    if not isinstance(row['review_created_at_utc'], str) or (row['review_created_at_utc'] and not _adoption_time(row['review_created_at_utc'])):
        raise ValueError('审查来源时间无效。')
    if not _adoption_time(row['recorded_at_utc']):
        raise ValueError('采纳记录时间无效。')


def _adoption_integer(value):
    return type(value) is int and value >= 0


def advisory_items(result, *, persistent=False):
    """Offsets are original Unicode [start,end); initial choices are unconfirmed until an explicit save."""
    from src.services.advisory_policy import guard_advice
    llm = guard_advice(result.get('llm_result') or {})
    if llm.get('status') != 'success':
        return []
    rule = result.get('rule_result') or {}
    clauses = (rule.get('extraction_result') or {}).get('clauses') or rule.get('clauses') or []
    original = rule.get('text') or ''
    review_id = str(result.get('review_id') or '')
    items = []
    for suggestion in llm.get('suggestions') or []:
        index, evidence = suggestion.get('clause_index'), suggestion.get('evidence')
        if not _adoption_integer(index) or index >= len(clauses) or not isinstance(evidence, str) or not evidence:
            continue
        clause = clauses[index]
        if not isinstance(clause, dict):
            continue
        fragment, offset = clause.get('text', ''), clause.get('start_offset')
        if not isinstance(fragment, str) or not isinstance(original, str):
            continue
        found = fragment.find(evidence)
        if found < 0:
            continue
        located = (_adoption_integer(offset) and original[offset:offset + len(fragment)] == fragment and bool(review_id))
        start = offset + found if located else None
        end = start + len(evidence) if located else None
        identity = hashlib.sha256(json.dumps([review_id, index, evidence, suggestion.get('opinion')],
                                             ensure_ascii=False).encode()).hexdigest()[:24]
        query = {'review_id': review_id, 'clause_index': index, 'evidence_start': start, 'evidence_end': end}
        items.append({'id': review_id + ':' + identity, 'clause_index': index,
                      'opinion': str(suggestion.get('opinion') or '待人工复核'), 'evidence': evidence,
                      'suggested_type': str(suggestion.get('suggested_type') or '未建议'),
                      'risk_level': str(suggestion.get('risk_level') or '未判定'),
                      'law_record_ids': list(suggestion.get('law_record_ids') or []),
                      'evidence_start': start, 'evidence_end': end,
                      'source_href': '/ui/03-review/?' + urlencode(query) if located else None,
                      'confirmation': '待人工确认', 'decision': None,
                      'decision_storage': 'human_review_ledger' if persistent else 'browser_session_only', 'persisted': False})
    return items


def optional_human_review_store() -> HumanReviewStore | None:
    """A missing or unreadable evaluation dataset affects only its own page."""
    try:
        return HumanReviewStore(DATASET)
    except (OSError, ValueError, KeyError, TypeError):
        return None


class HumanReviewStore:
    def __init__(self, dataset=DATASET, csv_path=HUMAN_CSV, *, adoption_path=ADOPTION_LOG):
        self.dataset_path = Path(dataset); self.csv_path = Path(csv_path)
        self.adoption_path = Path(adoption_path)
        raw = self.dataset_path.read_bytes(); self.dataset_sha = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw); self.cases = {c['id']: c for c in data['cases']}
        self.edits = {e['edit_id']: (c, e) for c in data['cases'] for e in c['oracle']}
        if len(self.cases) != len(data['cases']) or len(self.edits) != sum(len(c['oracle']) for c in data['cases']):
            raise ValueError('Duplicate evaluation identity')

    def parse_batch(self, data: bytes, name='导入批次') -> ReviewBatch:
        if not data or len(data) > 64 * 1024:
            raise ValueError('批次清单必须非空且不超过 64 KiB。')
        content = data.decode('utf-8-sig')
        if content.lstrip().startswith(('{', '[')):
            batch = json.loads(content)
            if isinstance(batch, dict):
                if set(batch) - {'name', 'edit_ids'} or 'edit_ids' not in batch:
                    raise ValueError('JSON 批次字段为 name（可选）与 edit_ids。')
                name, edit_ids = batch.get('name', name), batch['edit_ids']
            else:
                edit_ids = batch
        else:
            reader = csv.reader(io.StringIO(content, newline=''), strict=True)
            if next(reader, None) != ['edit_id']:
                raise ValueError('CSV 批次须只有 edit_id 列。')
            edit_ids = []
            for row in reader:
                if not row:
                    continue
                if len(row) != 1:
                    raise ValueError('CSV 批次每行须有一个编辑 ID。')
                edit_ids.append(row[0])
        if not isinstance(name, str) or not name.strip() or len(name) > 80 or any(ord(c) < 32 for c in name):
            raise ValueError('批次名称无效。')
        name = name.strip()
        if name == ALL_BATCH:
            raise ValueError('此批次名称保留给全量视图。')
        if not isinstance(edit_ids, list) or not edit_ids or any(
            not isinstance(edit_id, str) or edit_id not in self.edits for edit_id in edit_ids
        ):
            raise ValueError('批次须包含台账中存在的编辑 ID。')
        if len(set(edit_ids)) != len(edit_ids):
            raise ValueError('同一批次内不得重复编辑 ID。')
        return ReviewBatch(name, tuple(edit_ids))

    def queue(self, batch=None, selection='全部', actor_user_id=None):
        if selection not in QUEUE_FILTERS:
            raise ValueError('未知复核筛选条件。')
        ids = batch.edit_ids if batch else tuple(self.edits)
        rows, _ = self.read()
        completed = {row['edit_id'] for row in rows}
        reviewed = sum(edit_id in completed for edit_id in ids)
        state = '未开始' if not reviewed else '已完成' if reviewed == len(ids) else '进行中'
        eligible = {
            '全部': set(ids),
            '未复核': set(ids) - completed,
            '已完成': completed,
            '我复核的': {row['edit_id'] for row in rows if row['actor_user_id'] == actor_user_id},
        }[selection]
        progress = dict(name=batch.name if batch else ALL_BATCH, status=state,
                        total_edits=len(ids), reviewed_edits=reviewed, pending_edits=len(ids)-reviewed)
        return [edit_id for edit_id in ids if edit_id in eligible], progress

    def read(self):
        rows, revision, _ = self._read_with_diagnostics()
        return rows, revision

    def _read_with_diagnostics(self):
        if not self.csv_path.exists(): return [], 'missing', []
        raw = self.csv_path.read_bytes()
        reader = csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
        if tuple(next(reader, ())) != FIELDS:
            raise ValueError('人工CSV字段不匹配，未写入任何数据。')
        records = []
        try:
            while True:
                start = reader.line_num + 1
                cells = next(reader, None)
                if cells is None: break
                if cells: records.append((start, reader.line_num, cells))
        except csv.Error:
            raise ValueError(f'人工CSV文件结构无法解析，位置在第{reader.line_num}行附近；未写入任何数据。') from None
        # A wholly foreign ledger is a file-provenance failure, not one damaged row.
        digests = {cells[0] for _, _, cells in records if len(cells) == len(FIELDS)}
        if (records and all(len(cells) == len(FIELDS) for _, _, cells in records)
                and len(digests) == 1 and self.dataset_sha not in digests
                and all(re.fullmatch(r'[a-f0-9]{64}', value) for value in digests)):
            raise ValueError('人工CSV不是当前固定台账，请核对来源。')
        rows, skipped = [], []
        for start, end, cells in records:
            try:
                if len(cells) != len(FIELDS): raise ValueError('CSV列数与表头不匹配。')
                row = dict(zip(FIELDS, cells))
                if row['dataset_sha256'] != self.dataset_sha or row['edit_id'] not in self.edits:
                    raise ValueError('数据集摘要或编辑ID与当前固定台账不符。')
                case, _ = self.edits[row['edit_id']]
                if row['case_id'] != case['id'] or row['decision'] not in DECISIONS:
                    raise ValueError('人工CSV身份或判定无效。')
                if not all(row[k].strip() for k in ('reviewer','reviewer_role','actor_user_id','reviewed_at_utc')):
                    raise ValueError('人工CSV缺少操作者来源。')
                self.gold(row['edit_id'], row['human_gold_json'])
            except (ValueError, TypeError, KeyError) as error:
                skipped.append({'line': start, 'end_line': end, 'reason': str(error)})
                continue
            rows.append(row)
        return rows, hashlib.sha256(raw).hexdigest(), skipped

    def gold(self, edit_id, raw):
        if edit_id not in self.edits: raise ValueError('未知编辑ID。')
        case, _ = self.edits[edit_id]; rows = json.loads(raw)
        if not isinstance(rows, list): raise ValueError('人工范围须为JSON数组，可用[]明确表示无差异。')
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(KEYS): raise ValueError('人工范围字段不匹配。')
            if row['change'] not in ('added','removed','modified'): raise ValueError('差异类型无效。')
            for side in ('left','right'):
                a, b = row[side+'_start'], row[side+'_end']; limit = len(case[side+'_text'].splitlines(keepends=True))
                if type(a) is not int or type(b) is not int or not 0 <= a <= b <= limit:
                    raise ValueError('人工范围必须是正文内的零起点半开行区间。')
            if row['change']=='added' and row['left_start']!=row['left_end']: raise ValueError('新增的左侧区间应为空。')
            if row['change']=='removed' and row['right_start']!=row['right_end']: raise ValueError('删除的右侧区间应为空。')
        return rows

    def snippets(self, edit_id):
        case, edit = self.edits[edit_id]
        snippets = {}
        for side in ('left', 'right'):
            lines = case[side+'_text'].splitlines(keepends=True)
            start, end = edit[side+'_start'], edit[side+'_end']
            snippets[side] = ''.join(f'{i}: {lines[i]}' for i in
                                     range(max(0, start-2), min(len(lines), max(end, start+1)+2)))
        return snippets

    def view(self, edit_id, *, actor_user_id=None):
        case, edit = self.edits[edit_id]; rows, revision = self.read()
        current = next((r for r in reversed(rows) if r['edit_id'] == edit_id
                        and (actor_user_id is None or r['actor_user_id'] == actor_user_id)), None)
        from src.version_diff.service import compare_texts
        predicted = [r for r in compare_texts(case['left_text'],case['right_text'])['line_diff'] if r['change']!='unchanged']
        return dict(case_id=case['id'], edit_id=edit_id, snippets=self.snippets(edit_id), revision=revision, human=current,
                    proposal={k:edit[k] for k in KEYS}, program_positions=[{k:r[k] for k in KEYS} for r in predicted])

    def export_package(self, batch=None) -> tuple[bytes, bytes]:
        rows, revision, skipped = self._read_with_diagnostics()
        allowed = set(batch.edit_ids if batch else self.edits)
        latest = {(row['edit_id'], row['actor_user_id']): row
                  for row in rows if row['edit_id'] in allowed}
        records = []
        for (edit_id, _), row in sorted(latest.items()):
            _, edit = self.edits[edit_id]
            snippets = self.snippets(edit_id)
            record = {key: row[key] for key in EXPORT_FIELDS if key in row}
            record.update({key: edit[key] for key in KEYS if key != 'change'})
            record.update(left_snippet=snippets['left'], right_snippet=snippets['right'], revision=revision)
            records.append(record)
        package = dict(dataset_sha256=self.dataset_sha, revision=revision,
                       batch=batch.name if batch else ALL_BATCH, line_numbering='zero_based_half_open',
                       annotations=records, skipped_rows=len(skipped), skipped_row_reasons=skipped)
        stream = io.StringIO(newline='')
        writer = csv.DictWriter(stream, fieldnames=EXPORT_FIELDS, lineterminator='\n')
        writer.writeheader()
        writer.writerows({key: _spreadsheet_text(value) for key, value in row.items()} for row in records)
        json_data = (json.dumps(package, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        return json_data, stream.getvalue().encode('utf-8-sig')

    def save(self, edit_id, reviewer, role, decision, note, human_gold_json, confirmed, revision, actor):
        if not confirmed or decision not in DECISIONS or not reviewer.strip() or not role.strip():
            raise ValueError('请由本人填写判定、姓名/代号、角色和人工范围，并勾选本人复核确认。')
        if not actor or getattr(actor,'kind',None)!='user': raise ValueError('请先登录，再由本人保存人工复核。')
        gold=self.gold(edit_id,human_gold_json)
        if len(reviewer)>100 or len(role)>100 or len(note)>2000: raise ValueError('人工输入过长。')
        case,_=self.edits[edit_id]
        with _write_lock(self.csv_path):
            rows,current,skipped=self._read_with_diagnostics()
            if skipped:
                raise ValueError('台账含损坏行；页面与导出仍可用，请先备份并人工修复后再保存，未删除任何坏行。')
            if current != revision: raise ValueError('台账已由其他操作更新，请重新读取后再确认。')
            rows.append(dict(zip(FIELDS,[self.dataset_sha,case['id'],edit_id,reviewer.strip(),role.strip(),str(actor.id),
                        decision,note,json.dumps(gold,ensure_ascii=False,separators=(',',':')),
                        datetime.now(timezone.utc).isoformat(),current])))
            stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=FIELDS,lineterminator='\n')
            writer.writeheader();writer.writerows(rows)
            fd,name=tempfile.mkstemp(prefix='w12-review-',suffix='.tmp',dir=self.csv_path.parent)
            try:
                with os.fdopen(fd,'wb') as output:
                    output.write(stream.getvalue().encode('utf-8'));output.flush();os.fsync(output.fileno())
                os.replace(name,self.csv_path)
            finally:
                if os.path.exists(name): os.unlink(name)
        return self.summary()

    def summary(self):
        from scripts.w11_eval_version_diff import score
        from src.version_diff.service import compare_texts
        rows,_,skipped=self._read_with_diagnostics();latest={r['edit_id']:r for r in rows};evaluated=[];partial=[]
        by_author = {(r['edit_id'], r['actor_user_id']): r for r in rows}
        authors = {r['actor_user_id']: r for r in rows}
        reviewer_counts = Counter(author for _, author in by_author)
        reviewers = [dict(actor_user_id=author, reviewer=authors[author]['reviewer'],
                          reviewer_role=authors[author]['reviewer_role'], reviewed_edits=count)
                     for author, count in sorted(reviewer_counts.items())]
        authors_by_edit = defaultdict(set)
        for edit_id, author in by_author:
            authors_by_edit[edit_id].add(author)
        comparable = agreed = 0
        for case in self.cases.values():
            ids=[e['edit_id'] for e in case['oracle']]
            if not ids:
                continue
            complete_authors = set.intersection(*(authors_by_edit[edit_id] for edit_id in ids))
            if len(complete_authors) >= 2:
                comparable += 1
                decisions = {tuple(by_author[edit_id, author]['decision'] for edit_id in ids)
                             for author in complete_authors}
                agreed += int(len(decisions) == 1)
            if not all(i in latest for i in ids):
                if any(i in latest for i in ids): partial.append(case['id'])
                continue
            gold=[e for i in ids for e in self.gold(i,latest[i]['human_gold_json'])]
            predicted=compare_texts(case['left_text'],case['right_text'])['line_diff']
            m=score(gold,predicted,len(case['left_text'].splitlines(keepends=True)),len(case['right_text'].splitlines(keepends=True)))
            evaluated.append(dict(case_id=case['id'],metrics=m))
        metrics=None
        if evaluated:
            m={k:sum(c['metrics'][k] for c in evaluated) for k in ('tp','fp','fn','tn','strict_event_tp','gold_events','predicted_events')}
            ratio=lambda a,b:a/b if b else None
            metrics={**m,'precision':ratio(m['tp'],m['tp']+m['fp']),'recall':ratio(m['tp'],m['tp']+m['fn']),
                     'false_positive_rate':ratio(m['fp'],m['fp']+m['tn']),
                     'strict_event_recall':ratio(m['strict_event_tp'],m['gold_events'])}
        reason = (None if comparable else '尚无人工复核，无法计算一致率。' if not authors
                  else '单人复核，无法计算一致率。' if len(authors) == 1
                  else '尚无两名复核人各自完成同一个版本对。')
        agreement = dict(rate=agreed/comparable if comparable else None, comparable_pairs=comparable,
                         agreed_pairs=agreed, reason=reason)
        return dict(dataset_sha256=self.dataset_sha,total_pairs=len(self.cases),total_edits=len(self.edits),
                    reviewed_pairs=len(evaluated),unreviewed_pairs=len(self.cases)-len(evaluated),
                    reviewed_edits=len(latest),unreviewed_edits=len(self.edits)-len(latest),partial_pairs=partial,
                    reviewer_distribution=reviewers, agreement=agreement, metrics=metrics,cases=evaluated,
                    skipped_rows=len(skipped), skipped_row_reasons=skipped,
                    scope='范围指标按每条最新提交计算。判定一致率以至少两人各自完成的同一版本对为分母。')


    def read_adoptions(self, actor, review_id=None):
        actor_id = _adoption_actor(actor)
        if not self.adoption_path.exists():
            return {'records': [], 'revision': 'missing', 'skipped_rows': [],
                    'human_review_completed': False, 'message': '暂无模型建议采纳记录。'}
        try:
            raw = self.adoption_path.read_bytes()
        except OSError:
            return {'records': [], 'revision': 'unavailable', 'skipped_rows': [],
                    'human_review_completed': False, 'message': '建议采纳台账暂不可读，未写入任何记录。'}
        records, skipped = [], []
        for number, line in enumerate(raw.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line.decode('utf-8'))
                _validate_adoption_row(row)
            except (ValueError, TypeError, KeyError, UnicodeError):
                skipped.append({'line': number, 'reason': '记录结构或来源无效；已跳过，原文件保留。'})
                continue
            if row['operator_id'] != actor_id or (review_id is not None and row['review_id'] != review_id):
                continue
            row = dict(row)
            for field in ('suggestion_summary', 'evidence', 'model'):
                row[field] = _redact_adoption(row[field])
            records.append(row)
        return {'records': records, 'revision': hashlib.sha256(raw).hexdigest(), 'skipped_rows': skipped,
                'human_review_completed': False,
                'message': '模型建议采纳记录独立留痕，不等于人工已复核，不进入人工金标准或完成组数。'}

    def save_adoption(self, result, suggestion_id, decision, actor, *, config=None):
        from src.services.llm import LLMConfig
        config = config or LLMConfig.from_environment(read_key=False)
        if not config.enabled or not config.approved or config.approval_problem():
            raise ValueError('LLM未启用或授权配置不满足要求，未写入建议采纳台账。')
        actor_id = _adoption_actor(actor)
        if not isinstance(decision, str) or decision not in {'adopted', 'rejected'}:
            raise ValueError('建议动作只能是采纳或不采纳。')
        item = next((item for item in advisory_items(result, persistent=True)
                     if item['id'] == suggestion_id), None)
        if item is None or item['source_href'] is None:
            raise ValueError('建议或精确原文位置不可核验，未写入台账。')
        model = (result.get('llm_result') or {}).get('model')
        if not isinstance(model, str) or not model.strip() or len(model) > 200:
            raise ValueError('本次响应未提供可追溯模型标识，未用配置模型冒充。')
        original = (result.get('rule_result') or {}).get('text') or ''
        row = {'record_id': uuid4().hex, 'record_kind': 'llm_suggestion_adoption',
               'review_id': str(result.get('review_id') or ''), 'suggestion_id': item['id'],
               'clause_index': item['clause_index'],
               'suggestion_summary': _redact_adoption(item['opinion'])[:800],
               'evidence': _redact_adoption(item['evidence']),
               'evidence_sha256': hashlib.sha256(item['evidence'].encode('utf-8')).hexdigest(),
               'source_text_sha256': hashlib.sha256(original.encode('utf-8')).hexdigest(),
               'source_ref': 'review.rule_result.text', 'source_start': item['evidence_start'],
               'source_end': item['evidence_end'], 'model': _redact_adoption(model),
               'review_created_at_utc': _adoption_time(result.get('created_at_utc')),
               'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
               'decision': decision, 'operator_id': actor_id, 'operator_kind': 'user',
               'human_review_completed': False, 'previous_record_id': ''}
        _validate_adoption_row(row)
        self.adoption_path.parent.mkdir(parents=True, exist_ok=True)
        with _write_lock(self.adoption_path):
            history = self.read_adoptions(actor, row['review_id'])
            if history['revision'] == 'unavailable':
                raise ValueError('建议采纳台账暂不可读，未追加记录。')
            previous = next((entry for entry in reversed(history['records'])
                             if entry['suggestion_id'] == suggestion_id), None)
            if previous and previous['decision'] == decision:
                return {'created': False, 'record': previous, 'history': history}
            row['previous_record_id'] = previous['record_id'] if previous else ''
            # Preserve every prior byte, including malformed rows. A damaged tail
            # is separated before appending, never silently rewritten or deleted.
            needs_separator = self.adoption_path.exists() and self.adoption_path.stat().st_size > 0
            if needs_separator:
                with self.adoption_path.open('rb') as stream:
                    stream.seek(-1, os.SEEK_END)
                    needs_separator = stream.read(1) != b'\n'
            with self.adoption_path.open('ab') as stream:
                if needs_separator:
                    stream.write(b'\n')
                stream.write((json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))
                stream.flush()
                os.fsync(stream.fileno())
            return {'created': True, 'record': row, 'history': self.read_adoptions(actor, row['review_id'])}

    def export_adoptions(self, actor, review_id=None):
        history = self.read_adoptions(actor, review_id)
        package = {**history, 'record_kind': 'llm_suggestion_adoption',
                   'scope': '当前登录用户的模型建议采纳日志；不是人工金标准，不计人工复核完成数。'}
        stream = io.StringIO(newline='')
        writer = csv.DictWriter(stream, fieldnames=ADOPTION_FIELDS, lineterminator='\n')
        writer.writeheader()
        writer.writerows({key: _spreadsheet_text(value) for key, value in row.items()} for row in history['records'])
        return ((json.dumps(package, ensure_ascii=False, indent=2) + '\n').encode('utf-8'),
                stream.getvalue().encode('utf-8-sig'))
