"""Render every observed tightened record and case position for human review."""
from pathlib import Path
import json

BASE = Path(__file__).resolve().parent
source = BASE/'tightened_with_returned_ranks.jsonl'
target = BASE/'tightened_records.md'


def cell(value):
    if value is None:
        return '—'
    return str(value).replace('|','\\|').replace('\r',' ').replace('\n',' ')


def main():
    records = positions = 0
    with target.open('w',encoding='utf-8',newline='\n') as output:
        output.write('# W34c 收紧记录逐条表\n\n')
        output.write('原始证据：tightened_with_returned_ranks.jsonl。每个实际case位置各占一行；重复查询行保留。'
                     '完整排序键位置在相似度及字符重叠过滤之前；返回名次为实际top10，—表示未返回，具体过滤后名次未知。\n\n')
        output.write('| 模式 | 集合/case | 查询SHA | 记录ID | 法名 | 条号 | 该法被条文点名 | 完整键v1→v2 | 返回v1→v2 | 可观测位次差 |\n')
        output.write('|---|---|---|---|---|---|---|---|---|---|\n')
        with source.open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                records += 1
                for position in row['returned_positions']:
                    values = [row['mode'],position['dataset']+'/'+position['case_id'],row['query_sha256'],
                              row['record_id'],row['law_title'],row['article_number'],row['family_article_named'],
                              f"{row['sort_key_rank_v1']}→{row['sort_key_rank_v2']}",
                              cell(position['returned_rank_v1'])+'→'+cell(position['returned_rank_v2']),
                              position['observed_delta']]
                    output.write('| '+' | '.join(cell(value) for value in values)+' |\n')
                    positions += 1
    result = {'query_record_rows':records,'case_record_table_rows':positions,
              'source':source.name,'table':target.name,'unreturned_positions_not_invented':True}
    (BASE/'tightened_table.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
