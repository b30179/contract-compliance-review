"""Prepare existing-source W32 units without inventing human labels or rewriting old evidence."""
from __future__ import annotations
import argparse
from collections import Counter
import contextlib
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
import sys
import secrets

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / 'src').is_dir():ROOT=Path.cwd().resolve()
sys.path.insert(0,str(ROOT))
from scripts import w12_risk_clause_bench as v2
from src.agents.compliance_checker import evaluate_rules
from src.agents.obligation_candidates import extract_obligation_candidates

SCRIPT = Path('D:/Yuki/scripts/_policy_terms_eval5_20261106.py')
PDFS = Path('D:/Yuki/logs/policyterms')
ARCHIVE = ROOT/'docs/reports/evidence/W12/policy_terms_20261106/policy_terms_eval_v5.json'


def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for part in iter(lambda:stream.read(1024*1024),b''):h.update(part)
    return h.hexdigest()


def save(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')


def load_legacy():
    spec=importlib.util.spec_from_file_location('w32_policy_v5',SCRIPT)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def unit(ident,group,kind,text,source,**extra):
    return {'id':ident,'dataset':group,'unit':kind,'clause_text':text,'clause_sha256':sha256(text.encode()).hexdigest(),
            'source':source,'human_baseline':{f:None for f in ('obligor','direction','condition','evidence','rater_1','rater_2','adjudication')},
            **extra}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args(argv)
    out=a.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W32'):p.error('use a fresh W32 evidence directory')
    out.mkdir(parents=True)
    legacy=load_legacy();legacy.OUT=out/'v5_rerun.json'
    log=io.StringIO()
    with contextlib.redirect_stdout(log):legacy.main()
    (out/'v5_stdout.txt').write_text(log.getvalue(),encoding='utf-8')
    rerun=json.loads(legacy.OUT.read_text('utf-8'));original=json.loads(ARCHIVE.read_text('utf-8'))
    # Counts may differ historically even with unchanged W31 rule source. Never
    # rewrite the original or quietly relabel current hits as zero.
    save(out/'v5_before_after_baseline.json',{'archived_summary':original['summary'],'current_summary':rerun['summary'],
        'equal':rerun==original,'source_scope':'same original v5 extraction script; current unchanged rule implementation',
        'rule_source_sha256':digest(ROOT/'src/agents/compliance_checker.py')})
    # v2.main writes under its REPO constant. Redirect only this imported module's
    # root to a newly owned runtime directory and copy its output, not old evidence.
    v2_original_root=v2.REPO
    v2.REPO=ROOT/'.runtime/w32'/('v2-prepare-'+secrets.token_hex(4))
    log=io.StringIO()
    try:
        with contextlib.redirect_stdout(log):v2.main()
        v2_result=json.loads((v2.REPO/'docs/reports/evidence/W12/risk_clauses_20261106/risk_clause_bench_v2.json').read_text('utf-8'))
    finally:
        v2.REPO=v2_original_root
    (out/'v2_stdout.txt').write_text(log.getvalue(),encoding='utf-8')
    save(out/'v2_rerun.json',v2_result)
    if v2_result['current_rules']['A']['total']!=8 or v2_result['current_rules']['B']['total']!=5:
        raise ValueError('v2 denominators changed')
    save(out/'v2_before_after_baseline.json',{'historical_zero_line_satisfied':
        v2_result['current_rules']['A']['detected']==0 and v2_result['current_rules']['B']['detected']==0,
        'current_rules':v2_result['current_rules'],'source_scope':'existing W21/W24 rule implementation, unchanged by W32'})
    all_units=[];inventory=[];all_docs={};A=[]
    import pypdfium2 as pdfium
    for pdf in sorted(PDFS.glob('*.pdf')):
        with pdfium.PdfDocument(str(pdf)) as doc:
            raw=[]
            for page in doc:
                textpage=page.get_textpage()
                try:
                    raw.extend(l.replace('\r','').rstrip() for l in textpage.get_text_range().splitlines())
                finally:
                    textpage.close()
                    page.close()
            pages=len(doc)
        info=legacy.analyse(pdf)
        inventory.append({'file':str(pdf),'sha256':digest(pdf),'pages':pages,'included_in_v5':info is not None})
        if info is None:continue
        lines,skipped=legacy.body_lines(raw);sections=legacy.split_sections(lines)
        valid=[s.strip() for s in raw if s.strip() and not legacy.is_toc(s)]
        frames={'v5_stripped_lines_lf':'\n'.join(valid),'v5_compact_lines':''.join(valid)}
        all_docs[pdf.name]=(sections,frames)
        cursor={'v5_stripped_lines_lf':0,'v5_compact_lines':0}
        for sec_index,sec in enumerate(sections):
            sec_text='\n'.join(sec['lines'])
            if not sec_text.strip():continue
            exempt=any(word in sec['title'] for word in legacy.EXEMPT_WORD)
            values=legacy.blocks(sec['lines']) if exempt else [{'text':sec_text}]
            for block_index,block in enumerate(values):
                text=block['text'];frame='v5_compact_lines' if exempt else 'v5_stripped_lines_lf'
                start=frames[frame].find(text,cursor[frame])
                if start<0:raise ValueError(f'cannot localize {pdf.name}/{sec_index}/{block_index} in declared source text frame')
                cursor[frame]=start+len(text)
                source={'file':str(pdf),'sha256':digest(pdf),'section_title':sec['title'],'section_index':sec_index,
                        'block_index':block_index if exempt else None,'text_frame':frame,
                        'text_frame_sha256':sha256(frames[frame].encode()).hexdigest(),'start':start,'end':start+len(text),
                        'normalization':'original v5 line-edge stripping/TOC removal; compact removes only line separators for existing block units'}
                ident=f'A-{pdf.stem}-{sec_index:03d}-{block_index:02d}'
                A.append(unit(ident,'A','exemption_block' if exempt else 'control_section',text,source,
                              source_rule_hits=[r['rule_id'] for r in evaluate_rules(sec_text)],
                              source_draft_v4_hit=bool(legacy.DRAFT_V4.search(sec_text)),
                              source_section_sha256=sha256(sec_text.encode()).hexdigest()))
    if Counter(row['unit'] for row in A)!={'exemption_block':34,'control_section':112}:raise ValueError('A denominators changed')
    B=[unit('B-'+s['id'],'B','v2_clause',s['clause_quote'],
            {'file':'scripts/w12_risk_clause_bench.py','sha256':digest(ROOT/'scripts/w12_risk_clause_bench.py'),'locator':s['id']},
            original_sample=s) for s in v2.A_SAMPLES+v2.B_SAMPLES if not s.get('exclude_from_detection')]
    caixin_sections,frames=all_docs['caixin.pdf']
    pins=[('C-01','效力中止与恢复','在本合同效力中止期间，我们不承担保险责任。'),
          ('C-02','明确说明与如实告知',None)]
    C=[]
    for ident,title,literal in pins:
        sec=next(s for s in caixin_sections if s['title']==title)
        section='\n'.join(sec['lines'])
        if literal is None:
            compact=''.join(sec['lines'])
            start=compact.index('对保险条款中免除我们责任的条款')
            stop=compact.index('该条款不成为合同的内容',start)+len('该条款不成为合同的内容')
            literal=compact[start:stop]+('。' if compact[stop:stop+1]=='。' else '')
            frame='v5_compact_lines'
        else:frame='v5_stripped_lines_lf'
        offset=frames[frame].find(literal)
        if offset<0:raise ValueError('mandatory C pin not found verbatim')
        C.append(unit(ident,'C','false_positive_pin',literal,{'file':str(PDFS/'caixin.pdf'),'sha256':digest(PDFS/'caixin.pdf'),
            'section_title':title,'text_frame':frame,'text_frame_sha256':sha256(frames[frame].encode()).hexdigest(),
            'start':offset,'end':offset+len(literal)}))
    report=ROOT/'docs/reports/W12_G_风险条款评测.md';report_text=report.read_text('utf-8')
    literal='发生如下情况履约保证金将被不予退还：由于卖方原因，未全部或部分履行完合同义务的'
    offset=report_text.find(literal)
    if offset<0:raise ValueError('third reported pin cannot be localized')
    C.append(unit('C-03','C','false_positive_pin',literal,{'file':str(report.relative_to(ROOT)),'sha256':digest(report),
        'section_title':'真实扫描件交叉验证','start':offset,'end':offset+len(literal),
        'text_frame':'UTF8 report text','original_scan_span':'pending; this is the preserved W12 source quotation'}))
    if any(evaluate_rules(row['clause_text']) for row in C):raise ValueError('C rule baseline is no longer empty')
    D=[];seen=set()
    for label,pool in [('v2',B),('v3_exemption',[r for r in A if r['unit']=='exemption_block']),
                       ('v3_control',[r for r in A if r['unit']=='control_section'])]:
        selected=0
        for row in sorted(pool,key=lambda r:r['id']):
            if row['clause_sha256'] in seen:continue
            seen.add(row['clause_sha256']);selected+=1
            D.append(unit(f'D-{len(D)+1:03d}','D','direction_source_excerpt',row['clause_text'],row['source'],
                          source_group=label,derived_from=row['id']))
            if selected==10:break
    if len(D)!=30:raise ValueError('D requires 30 distinct existing-source texts')
    all_units=A+B+C+D
    save(out/'samples.json',all_units)
    save(out/'location_before.json',{r['id']:extract_obligation_candidates(r['clause_text']) for r in all_units})
    fp=[{'file':doc['file'],**entry} for doc in rerun['documents'] if doc.get('status')=='ok'
        for entry in doc['control_hits'] if entry['v4']]
    if len(fp)!=12:raise ValueError('all 12 historical v4 control hits required')
    save(out/'all_12_control_hits.json',fp)
    save(out/'manifest.json',{'as_of':'2026-11-01','input_files':inventory,'input_pages':sum(x['pages'] for x in inventory),
        'included_pages':sum(x['pages'] for x in inventory if x['included_in_v5']),'v5_summary':rerun['summary'],
        'counts':dict(Counter(r['dataset'] for r in all_units)),'D_sources':dict(Counter(r['source_group'] for r in D)),
        'samples_sha256':digest(out/'samples.json'),'location_sha256':digest(out/'location_before.json'),
        'human_reviewed':0,'human_accuracy':None,'human_baseline_status':'pending',
        'original_v2_samples_unchanged':True,'C_current_rule_hits':{r['id']:[] for r in C},
        'sources':{str(SCRIPT):digest(SCRIPT),str(ARCHIVE.relative_to(ROOT)):digest(ARCHIVE),
                   'scripts/w12_risk_clause_bench.py':digest(ROOT/'scripts/w12_risk_clause_bench.py')},
        'limits':['No human fields populated; authority labels retained only as upstream source fields, not direction labels.',
                  'D overlaps the allowed existing A/B source pools and is not an independent holdout.',
                  'C-03 is anchored to the W12 report quote; original scan-coordinate validation remains pending.']})
    print(json.dumps({'counts':dict(Counter(r['dataset'] for r in all_units)),'D':len(D),'pages':sum(x['pages'] for x in inventory)},ensure_ascii=False))
    return 0


if __name__=='__main__':raise SystemExit(main())
