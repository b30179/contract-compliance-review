"""Seal fresh W33 before metrics before allowing production ranking edits."""
from __future__ import annotations
import ast
from hashlib import sha256
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'docs/reports/evidence/W33'

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(p):return sha256(p.read_bytes()).hexdigest()
def save(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def main():
    before=BASE/'before'
    jobs={name:read(before/folder/'command.json') for name,folder in (
        ('pytest','pytest'),('numbers','numbers'),('ranking','ranking_job'))}
    if not all(row['accepted'] and row['sources_unchanged'] for row in jobs.values()):raise ValueError('before verification failed')
    if any(row['blocked_external_attempts'] for row in jobs.values()):raise ValueError('before external connection attempted')
    if (before/'baseline.md').exists():raise ValueError('baseline already sealed')
    start=read(BASE/'start.json')
    for name,expected in start['sources_before'].items():
        if digest(ROOT/name)!=expected:raise ValueError('production source changed before sealing baseline')
    sources={
        'gold_ranking.json':before/'ranking/prior_law/gold/checks.json',
        'independent_ranking.json':before/'ranking/prior_law/independent/checks.json',
        'number_gate.json':before/'numbers/stdout.log',
        'retrieval_gate.json':before/'ranking/retrieval_gate.json'}
    for name,source in sources.items():shutil.copyfile(source,before/name)
    gold=read(before/'gold_ranking.json');independent=read(before/'independent_ranking.json');numbers=read(before/'number_gate.json')
    counts={'total':len(numbers['checks'])+len(numbers['withdrawn']),'matches':numbers['matches'],
            'mismatches':numbers['mismatches'],'withdrawn':numbers['withdrawn_count']}
    function=next(n for n in ast.parse((ROOT/'src/rag/index.py').read_text(encoding='utf-8')).body
                  if isinstance(n,ast.FunctionDef) and n.name=='ranking_policy')
    mode_set=next(sorted(ast.literal_eval(n.comparators[0])) for n in ast.walk(function)
        if isinstance(n,ast.Compare) and isinstance(n.left,ast.Name) and n.left.id=='mode'
        and isinstance(n.ops[0],ast.NotIn) and isinstance(n.comparators[0],ast.Set))
    def hits(row):return [row['recall'][f'hit_at_{k}'] for k in (1,3,5,10)]
    def coverage(row):return [row['coverage']['expected_articles_in_corpus'],row['coverage']['expected_articles_total']]
    values=[('D1','gold hit@1/3/5/10',[8,11,11,14],hits(gold),'gold_ranking.json','recall.hit_at_1/3/5/10'),
        ('D2','gold MRR',0.21141304347826087,gold['recall']['mrr'],'gold_ranking.json','recall.mrr'),
        ('D3','gold recall@3',11/46,gold['recall']['recall_at_3'],'gold_ranking.json','recall.recall_at_3'),
        ('D4','gold production_hit_at_3',11,gold['recall']['production_hit_at_3'],'gold_ranking.json','recall.production_hit_at_3'),
        ('D5','gold literal_coverage',[46,55],coverage(gold),'gold_ranking.json','coverage'),
        ('D6','independent hit@1/3/5/10',[30,38,39,41],hits(independent),'independent_ranking.json','recall.hit_at_1/3/5/10'),
        ('D7','independent MRR',0.5200757575757576,independent['recall']['mrr'],'independent_ranking.json','recall.mrr'),
        ('D8','independent production_hit_at_3',38,independent['recall']['production_hit_at_3'],'independent_ranking.json','recall.production_hit_at_3'),
        ('D9','independent literal_coverage',[66,108],coverage(independent),'independent_ranking.json','coverage'),
        ('D10','number_gate',{'total':43,'matches':41,'mismatches':0,'withdrawn':2},counts,'number_gate.json','matches/mismatches/withdrawn_count/checks'),
        ('D11','pytest',[1210,268],[jobs['pytest']['pytest']['passed'],jobs['pytest']['pytest']['subtests']],'pytest/command.json','pytest.passed/subtests'),
        ('D12','ranking modes',['lexical','prior','prior_law','rrf'],mode_set,'src/rag/index.py','ranking_policy allowed set')]
    differences=[{'id':i,'metric':label,'instruction':expected,'measured':actual,'evidence':path,'field':field,
                  'consistent':expected==actual} for i,label,expected,actual,path,field in values]
    measurements={'head':start['head'],'gold':{'coverage':gold['coverage'],'recall':gold['recall']},
        'independent':{'coverage':independent['coverage'],'recall':independent['recall']},
        'number_gate':counts,'pytest':jobs['pytest']['pytest'],'pytest_summary':jobs['pytest']['pytest_summary'],
        'modes':mode_set,'differences':differences,'receipt_sha256':{p:digest(before/p) for p in sources},
        'external_requests':0,'provider_response_calls':0,'sealed_before_implementation':True}
    save(before/'measurements.json',measurements)
    lines=['# W33 实跑基线（排序实现修改前冻结）','',f"起点 HEAD `{start['head']}`；所有排序数字来自本次脚本执行，未用旧收据替代。",'',
        '复算命令（从项目根目录；输出路径应替换为新的W33目录）：','',
        '```powershell',
        '.venv/Scripts/python.exe -B scripts/w33_runner.py --out docs/reports/evidence/W33/before/pytest launch -- -m pytest -q',
        '.venv/Scripts/python.exe -B scripts/w33_runner.py --out docs/reports/evidence/W33/before/numbers launch -- scripts/w13_verify_numbers.py --format json',
        '.venv/Scripts/python.exe -B scripts/w33_runner.py --out docs/reports/evidence/W33/before/ranking_job launch -- scripts/w33_ranking_bench.py --out docs/reports/evidence/W33/before/ranking --modes prior_law lexical prior',
        '```','',f"pytest: {jobs['pytest']['pytest_summary']}",'',
        '| 编号 | 指标 | 指令值 | 实测值 | 原始证据 / 字段 | 一致 |',
        '| --- | --- | --- | --- | --- | --- |']
    for row in differences:
        lines.append('| '+' | '.join([row['id'],row['metric'],json.dumps(row['instruction'],ensure_ascii=False),
            json.dumps(row['measured'],ensure_ascii=False),row['evidence']+' / '+row['field'],'是' if row['consistent'] else '否'])+' |')
    lines.extend(['','| 原始收据 | SHA256 |','| --- | --- |'])
    lines.extend('| '+p+' | `'+digest(before/p)+'` |' for p in sources)
    lines.extend(['','`literal_coverage`在原始收据中的真实字段名为`coverage.expected_articles_in_corpus/expected_articles_total`，不新增同名数据字段。',
        f"可用内存启动实测 `{start['memory']['available_bytes']}` 字节；主分支 `{start['branch']}`。主人已确认必要排序文件作为保护例外，其余保护文件冻结，沿用main提交。",''])
    (before/'baseline.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
    report=ROOT/'docs/reports/W33_report.md'
    report.write_text('# W33 排序优化报告（进行中）\n\n## §0.1 实跑基线\n\n'+
        '\n'.join(lines[2:])+'\n\n§2基线已完成；尚未开始排序实现修改。后续14项回报会在本报告更新。\n',encoding='utf-8',newline='\n')
    print(json.dumps({'baseline_sealed':True,'gold':gold['recall'],'independent':independent['recall'],
        'pytest':jobs['pytest']['pytest'],'number_gate':counts,'differences':[r['id'] for r in differences if not r['consistent']]},ensure_ascii=False))
    return 0

if __name__=='__main__':raise SystemExit(main())
