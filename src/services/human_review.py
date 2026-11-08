"""Human-entered evaluation labels. Loading/scoring never creates a file."""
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
    with _LOCK, lock_path.open('a+b') as stream:
        if stream.tell() == 0: stream.write(b'0'); stream.flush()
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        try: yield
        finally:
            stream.seek(0)
            if os.name == 'nt': msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else: fcntl.flock(stream, fcntl.LOCK_UN)


def _lock_path(path):
    identity = os.path.normcase(str(Path(path).resolve()))
    return ROOT / '.runtime/locks/human-review' / (hashlib.sha256(identity.encode('utf-8')).hexdigest() + '.lock')


class HumanReviewStore:
    def __init__(self, dataset=DATASET, csv_path=HUMAN_CSV):
        self.dataset_path = Path(dataset); self.csv_path = Path(csv_path)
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
