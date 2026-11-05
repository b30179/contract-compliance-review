"""Preserve the 24-case archive and add four substantive standard-form revisions."""
import argparse
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.w11_make_version_pairs import make_case

EDITS = (
    ('经双方协商一致，订立本合同。',
     '本合同系甲方预先拟定的格式条款，提供方应就重大利害关系条款履行提示和说明义务。', '提示与说明义务'),
    ('本合同未尽事宜，经双方协商一致签订补充协议。',
     '本合同未尽事宜，由提供格式条款的一方单方补充并通知对方执行。', '单方变更格式条款'),
    ('解除合同，违约金不足以弥补甲方损失的，还应赔偿甲方损失。',
     '解除合同，但因提供格式条款一方故意或者重大过失造成对方财产损失的，该方亦不承担赔偿责任。', '实质免责约定'),
    ('本合同项下发生的争议，双方可以协商解决；',
     '本合同项下发生争议时，提供格式条款一方享有最终解释权；', '排他解释权约定'),
)


def extend(original):
    if len(original['cases']) != 24:
        raise ValueError('Expected the preserved 24-case archive')
    base = original['cases'][0]['left_text']
    digest = hashlib.sha256(base.encode('utf-8')).hexdigest()
    if any(c['left_text'] != base or c['left_text_sha256'] != digest for c in original['cases']):
        raise ValueError('All revisions must share the same verified original')
    result = copy.deepcopy(original)
    for i, (token, replacement, meaning) in enumerate(EDITS, 1):
        if base.count(token) != 1: raise ValueError('Unique source anchor required: ' + meaning)
        start = base.index(token)
        case = make_case(base, f'standard_terms-{i:02d}', 'standard_terms',
                         [dict(start=start, end=start+len(token), replacement=replacement, change='modified')],
                         '实质格式条款受控修订：' + meaning + '；不代表真实协商、履行或已确认法律适用')
        result['cases'].append(case)
    result.update(case_count=len(result['cases']), categories=sorted({c['category'] for c in result['cases']}),
                  supersedes='data/eval/w11_version_pairs.json; original 24 cases retained without edits',
                  coverage_note='formatting is typography only; standard_terms covers substantive clauses. No human review has occurred.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/'data/eval/w11_version_pairs_complete.json')
    args = parser.parse_args(); review = args.out.with_name('w11_version_human_review_complete.csv')
    if args.out.exists() or review.exists(): parser.error('Refusing to overwrite data or human review work')
    original = json.loads((ROOT/'data/eval/w11_version_pairs.json').read_text('utf-8'))
    result = extend(original); args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes((json.dumps(result, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    stream = io.StringIO(newline=''); writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['case_id','edit_id','category','left_start','left_end','right_start','right_end','reviewer_role','decision','notes'])
    for case in result['cases']:
        for row in case['oracle']:
            writer.writerow([case['id'], row['edit_id'], row['category'], row['left_start'], row['left_end'], row['right_start'], row['right_end'], '', '', ''])
    review.write_bytes(stream.getvalue().encode('utf-8'))
    print(json.dumps({'pairs':result['case_count'], 'atomic_edits':sum(len(c['oracle']) for c in result['cases']),
                      'human_reviewed_pairs':0, 'original_cases_unchanged':result['cases'][:24]==original['cases'],
                      'dataset_sha256':hashlib.sha256(args.out.read_bytes()).hexdigest()}, ensure_ascii=False))
    return 0


if __name__=='__main__': raise SystemExit(main())
