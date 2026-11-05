"""Generate/verify a cited demo script. Does not drive UI, write labels or send mail."""
from __future__ import annotations
import argparse,ast,csv,hashlib,io,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.w11_materials import json_locations,pointer_value,parse_pytest,unbound_numbers

OUT=Path('docs/reports/evidence/W12/W12_E_demo_v2_20261105')
REPORT=Path('docs/reports/W12_E_演示与视频脚本.md')
FULL=Path('docs/reports/evidence/W12/W12_E_final_v3_20261105/pytest_result.json')

def ui_line(source,caption):
    values=[n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
    exact=[n.lineno for n in values if n.value==caption]
    partial=[n.lineno for n in values if caption in n.value]
    if not (exact or partial):raise ValueError('UI caption absent from actual source: '+caption)
    return min(exact or partial)

def uncited_numbers(markdown):
    return unbound_numbers(re.sub(r'<span data-ui="[^"]+">[^<]*</span>','',markdown))

def validate_full(root,path):
    result=json.loads((root/path).read_text('utf-8'));blob=(root/result['log_path']).read_bytes()
    if result['exit_code']!=0 or not result['source_hashes_unchanged'] or hashlib.sha256(blob).hexdigest()!=result['log_sha256']:
        raise ValueError('Full-run outcome/source/log not verified')
    observed=parse_pytest(blob.decode('utf-8'))
    if observed['passed']<630 or observed['subtests']<261:raise ValueError('Below unchanged baseline')
    for key,value in observed.items():
        if result[key]!=value:raise ValueError('Full-run summary differs: '+key)
    if not result['working_tree_source_hashes']:raise ValueError('Missing frozen source hashes')
    for name,sha in result['working_tree_source_hashes'].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:raise ValueError('Code changed after full run: '+name)
    return result

def generate(out=OUT,full=FULL,root=ROOT):
    validate_full(root,full)
    planpath=out/'video_plan.json';humanpath=out/'human_progress.json'
    plan=json.loads((root/planpath).read_text('utf-8'));cache={};facts={};ui={}
    def fact(identifier,path,pointer,kind='measured',spec='raw'):
        path=Path(path).as_posix()
        if identifier not in facts:
            if path not in cache:
                blob=(root/path).read_bytes();s=blob.decode('utf-8');cache[path]=(json.loads(s),json_locations(s),hashlib.sha256(blob).hexdigest())
            data,locations,digest=cache[path];value=pointer_value(data,pointer)
            display=str(value) if spec=='raw' else format(value,spec)
            facts[identifier]=dict(id=identifier,value=value,display=display,source=path,pointer=pointer,line=locations[pointer],source_sha256=digest,kind=kind,
                                   command='.venv/Scripts/python.exe -B scripts/w12_demo.py --verify')
        return '<span data-fact="'+identifier+'">'+facts[identifier]['display']+'</span>'
    specs={
        'pytest.passed':(full,'/passed'),'pytest.subtests':(full,'/subtests'),'pytest.failed':(full,'/failed'),'pytest.seconds':(full,'/seconds'),
        'human.total_pairs':(humanpath,'/total_pairs'),'human.total_edits':(humanpath,'/total_edits'),
        'human.reviewed_pairs':(humanpath,'/reviewed_pairs'),'human.unreviewed_pairs':(humanpath,'/unreviewed_pairs'),
        'human.reviewed_edits':(humanpath,'/reviewed_edits'),'human.unreviewed_edits':(humanpath,'/unreviewed_edits'),
        'schema.business':('docs/reports/evidence/W12/doc_assets_v2_20261105/counts.json','/business_tables'),
        'schema.auth':('docs/reports/evidence/W12/doc_assets_v2_20261105/counts.json','/authentication_tables'),
        'http.workspace':('docs/reports/evidence/W12/doc_assets_v2_20261105/counts.json','/workspace_custom_endpoints'),
        'scan.files':('docs/reports/evidence/W9/W11_A_scans_20261105/scan_manifest.json','/publicly_disclosed_contract_files'),
        'scan.pages':('docs/reports/evidence/W9/W11_A_scans_20261105/scan_manifest.json','/image_only_pages'),
    }
    def measured(identifier):return fact(identifier,*specs[identifier])
    def label(path,caption):
        key=path+'::'+caption
        if key not in ui:
            blob=(root/path).read_bytes();ui[key]=dict(id='ui'+str(len(ui)),source=path,line=ui_line(blob.decode('utf-8'),caption),caption=caption,source_sha256=hashlib.sha256(blob).hexdigest())
        return '<span data-ui="'+ui[key]['id']+'">'+caption+'</span>'
    lines=['# W12 E 演示与答辩视频脚本','',
        '任务标识日`2026-11-05`；本次续作`2026-11-06`。这是供操作者使用的剧本，本执行没有代人注册、填写人工结论、保存真实义务、发送邮件或制作录屏。',
        '', '## 现场演示：真实状态与异常都要保留','',
        '演示前按`docs/交付运行手册.md`确认本机数据库、法规和已授权离线模型配置；使用已有公开采购模板TXT。以下耗时是制作/操作预算，来源video_plan.json，明确不是实测性能或上界。准备/冷启动和正文审查分别录，未就绪不能剪成就绪。',
        '', '| 步骤 | 页面 | 操作或核对文案 | 预算秒 | 期望结果／未具备事实时的分支 |', '| --- | --- | --- | ---: | --- |']
    for i,step in enumerate(plan['steps']):
        actions=' → '.join(label(path,caption) for path,caption in step['actions'])
        lo=fact('budget.'+step['id']+'.min',planpath,f'/steps/{i}/budget_seconds/0','planned')
        hi=fact('budget.'+step['id']+'.max',planpath,f'/steps/{i}/budget_seconds/1','planned')
        lines.append('| '+step['id']+' | `'+step['page']+'` | '+actions+' | '+lo+'—'+hi+' | '+step['expected']+' |')
    lines+=['','本轮真实人工台账：总计'+measured('human.total_pairs')+'组／'+measured('human.total_edits')+'编辑，已复核'+measured('human.reviewed_pairs')+'组／'+measured('human.reviewed_edits')+'编辑，未复核'+measured('human.unreviewed_pairs')+'组／'+measured('human.unreviewed_edits')+'编辑。无完整人工组时P/R、严格事件召回和FPR为null，不填程序台账分数。这里的进度是取证快照，不是录屏后臆测。',
        '', '## 录屏顺序与制作设置','',
        '使用操作者已有的本机录屏工具，先设置画面'+fact('record.width',planpath,'/recording/width','planned')+'×'+fact('record.height',planpath,'/recording/height','planned')+'、帧率'+fact('record.fps',planpath,'/recording/fps','planned')+' fps。分辨率与帧率是制作设置，不是系统性能测量。',
        '', '先录就绪检查，再录注册登录与上传；等待阶段保留状态及真实经过时间，旁白解释是否已预热。随后录报告原文/规则与导出，再录日期候选、可保存或未知分支、站内提醒；人工复核页作为可选附录。密码输入和凭据内容不入画。',
        '', '报告层次与导出确认可在剪辑阶段按'+fact('record.slowdown',planpath,'/recording/slowdown','planned')+'倍播放；关键条款、日期依据和未知提示建议停留'+fact('record.pause',planpath,'/recording/pause_seconds','planned')+'秒并配旁白。这些是编辑建议，不是已经录制完成的事实。不能用慢放或剪接掩盖等待、失败和缺少真实日期。',
        '', '如需展示完整到期通知而没有真实可用事项，只能另录明确标注“隔离测试夹具”的片段；主业务流程保持空白/未知。手动检查不等于长期调度成功，站内结果不等于邮件已投递。',
        '', '## 三分钟讲稿：问题—方法—证据—局限','',
        '以下时间轴总长'+fact('voice.total',planpath,'/voice/3/end','planned')+'秒，是分配预算；实际语速与录制时长需真人试读后核对，尚未实录计时。','']
    voice_text=[]
    for i,block in enumerate(plan['voice']):
        start=fact('voice.'+str(i)+'.start',planpath,f'/voice/{i}/start','planned');end=fact('voice.'+str(i)+'.end',planpath,f'/voice/{i}/end','planned')
        text=re.sub(r'\{\{([^}]+)\}\}',lambda m:measured(m.group(1)),block['text'])
        lines+=['**'+block['label']+'（'+start+'—'+end+'秒）**','',text,'']
        voice_text+=['【'+block['label']+'】',re.sub(r'<[^>]+>','',text),'']
    lines+=['## 数字与文案核验','',
        '上述回归数字来自本轮完整日志：'+measured('pytest.passed')+' passed／'+measured('pytest.subtests')+' subtests／'+measured('pytest.failed')+' failed，'+measured('pytest.seconds')+'秒。只证明所跑测试范围，未宣布项目全部通过。',
        '', 'numbers.csv与citations.json逐项列值、源文件、JSON pointer、准确行号、SHA和取证命令；计划值另标planned。所有操作文案按源AST字符串定位，保留源SHA和行号，不能用自己想象的按钮名。','',
        '并发F已提供公示影像上的视觉转写参考实验，原报告与数字原件保留；本执行未独立重跑OCR。其参考非人工金标准，真实业务授权样本、独立验真与人类转写仍欠缺，不把这些状态混为已补齐。','']
    md='\n'.join(lines)
    unknown=uncited_numbers(md)
    if unknown:raise ValueError('Uncited numbers in demo: '+repr(unknown))
    registry=dict(report=REPORT.as_posix(),plan=planpath.as_posix(),full_result=full.as_posix(),facts=list(facts.values()),ui=list(ui.values()))
    s=io.StringIO(newline='');writer=csv.DictWriter(s,fieldnames=['id','value','source','line','pointer','kind','command'],lineterminator='\n');writer.writeheader()
    for row in facts.values():writer.writerow({key:row[key] for key in writer.fieldnames})
    payloads={REPORT:md.encode('utf-8'),out/'citations.json':(json.dumps(registry,ensure_ascii=False,indent=2)+'\n').encode('utf-8'),
              out/'numbers.csv':s.getvalue().encode('utf-8'),out/'voice_script.txt':('\n'.join(voice_text)).encode('utf-8')}
    return payloads,dict(ok=True,numbers=len(facts),ui_captions=len(ui),uncited_numeric_literals=[],scope='Measured evidence and planned budgets separately cited; UI/source and frozen full-run hashes checked. Not a recording or human-review action.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--verify',action='store_true');p.add_argument('--out',type=Path,default=OUT);p.add_argument('--pytest-result',type=Path,default=FULL);a=p.parse_args()
    payloads,result=generate(a.out,a.pytest_result)
    for path,blob in payloads.items():
        target=ROOT/path
        if target.exists() and target.read_bytes()!=blob:raise ValueError('Use a fresh evidence label; do not overwrite '+str(path))
        if a.verify and not target.exists():raise ValueError('Missing generated demo '+str(path))
    if not a.verify:
        for path,blob in payloads.items():
            target=ROOT/path
            if not target.exists():target.write_bytes(blob)
    print('DEMO_EVIDENCE_OK '+json.dumps(result,ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
