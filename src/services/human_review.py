"""Human-entered evaluation labels. Loading/scoring never creates a file."""
from __future__ import annotations

from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading

from src.runtime import ROOT

DATASET = ROOT / 'data/eval/w11_version_pairs_complete.json'
HUMAN_CSV = ROOT / 'data/eval/w12_version_human_review.csv'
KEYS = ('change', 'left_start', 'left_end', 'right_start', 'right_end')
FIELDS = ('dataset_sha256', 'case_id', 'edit_id', 'reviewer', 'reviewer_role',
          'actor_user_id', 'decision', 'note', 'human_gold_json', 'reviewed_at_utc', 'previous_revision')
DECISIONS = ('对', '错', '边界差异')
_LOCK = threading.RLock()


@contextmanager
def _write_lock(path):
    # Invoked only by an explicit save, never on load/score/exit.
    with _LOCK, path.with_suffix(path.suffix + '.lock').open('a+b') as stream:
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


class HumanReviewStore:
    def __init__(self, dataset=DATASET, csv_path=HUMAN_CSV):
        self.dataset_path = Path(dataset); self.csv_path = Path(csv_path)
        raw = self.dataset_path.read_bytes(); self.dataset_sha = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw); self.cases = {c['id']: c for c in data['cases']}
        self.edits = {e['edit_id']: (c, e) for c in data['cases'] for e in c['oracle']}
        if len(self.cases) != len(data['cases']) or len(self.edits) != sum(len(c['oracle']) for c in data['cases']):
            raise ValueError('Duplicate evaluation identity')

    def read(self):
        if not self.csv_path.exists(): return [], 'missing'
        raw = self.csv_path.read_bytes(); reader = csv.DictReader(io.StringIO(raw.decode('utf-8'), newline=''))
        if tuple(reader.fieldnames or ()) != FIELDS: raise ValueError('人工CSV字段不匹配，未写入任何数据。')
        rows = list(reader)
        for row in rows:
            if row['dataset_sha256'] != self.dataset_sha or row['edit_id'] not in self.edits:
                raise ValueError('人工CSV不是当前固定台账，请核对来源。')
            case, _ = self.edits[row['edit_id']]
            if row['case_id'] != case['id'] or row['decision'] not in DECISIONS:
                raise ValueError('人工CSV身份或判定无效。')
            if not all(row[k].strip() for k in ('reviewer','reviewer_role','actor_user_id','reviewed_at_utc')):
                raise ValueError('人工CSV缺少操作者来源。')
            self.gold(row['edit_id'], row['human_gold_json'])
        return rows, hashlib.sha256(raw).hexdigest()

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

    def view(self, edit_id):
        case, edit = self.edits[edit_id]; rows, revision = self.read()
        current = next((r for r in reversed(rows) if r['edit_id']==edit_id), None)
        from src.version_diff.service import compare_texts
        predicted = [r for r in compare_texts(case['left_text'],case['right_text'])['line_diff'] if r['change']!='unchanged']
        snippets = {}
        for side in ('left','right'):
            lines = case[side+'_text'].splitlines(keepends=True); start=edit[side+'_start']; end=edit[side+'_end']
            snippets[side] = ''.join(f'{i}: {lines[i]}' for i in range(max(0,start-2),min(len(lines),max(end,start+1)+2)))
        return dict(case_id=case['id'], edit_id=edit_id, snippets=snippets, revision=revision, human=current,
                    proposal={k:edit[k] for k in KEYS}, program_positions=[{k:r[k] for k in KEYS} for r in predicted])

    def save(self, edit_id, reviewer, role, decision, note, human_gold_json, confirmed, revision, actor):
        if not confirmed or decision not in DECISIONS or not reviewer.strip() or not role.strip():
            raise ValueError('请由本人填写判定、姓名/代号、角色和人工范围，并勾选本人复核确认。')
        if not actor or getattr(actor,'kind',None)!='user': raise ValueError('请先登录，再由本人保存人工复核。')
        gold=self.gold(edit_id,human_gold_json)
        if len(reviewer)>100 or len(role)>100 or len(note)>2000: raise ValueError('人工输入过长。')
        case,_=self.edits[edit_id]
        with _write_lock(self.csv_path):
            rows,current=self.read()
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
        rows,_=self.read();latest={r['edit_id']:r for r in rows};evaluated=[];partial=[]
        for case in self.cases.values():
            ids=[e['edit_id'] for e in case['oracle']]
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
        return dict(dataset_sha256=self.dataset_sha,total_pairs=len(self.cases),total_edits=len(self.edits),
                    reviewed_pairs=len(evaluated),unreviewed_pairs=len(self.cases)-len(evaluated),
                    reviewed_edits=len(latest),unreviewed_edits=len(self.edits)-len(latest),partial_pairs=partial,
                    metrics=metrics,cases=evaluated,scope='Only fully human-reviewed pairs; pending labels are excluded, not guessed.')
