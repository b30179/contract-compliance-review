"""Archive W37 receipt/report hashes; never stage or rewrite the CSV inputs."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from finalize import BASE,ROOT,allowed,git,read,resources,save

REPORT = ROOT/'docs/reports/W37_report.md'
MANIFEST = BASE/'file_manifest.json'


def new_paths():
    paths = {p for p in BASE.rglob('*') if p.is_file() and p!=MANIFEST and not p.is_relative_to(BASE/'labels')}
    paths.update(ROOT/name for name in ('scripts/w37_direction_human_eval.py','tests/test_w37_direction_human_eval.py','docs/reports/W37_report.md'))
    return sorted(paths)


def write_report(checks,memory):
    start,commits,metrics,joined = (read(name) for name in ('start.json','commits.json','direction_human_eval.json','label_join_report.json'))
    hashes,diffs = read('input_hashes.json'),read('differences.json')
    gates = checks['gates']
    fields = ('obligor','direction','condition')
    groups = '; '.join(name+': judged_pairs='+str([row['fields'][f]['judged_pairs'] for f in fields])+
        ', accuracy='+json.dumps([row['fields'][f]['accuracy'] for f in fields]) for name,row in metrics['groups'].items())
    differences = '; '.join(key+'='+json.dumps(row['measured'])+'（一致）' for key,row in diffs['D1_D10'].items())
    hash_rows = '; '.join('`'+path+'` = `'+row['after']+'`（未变）' for path,row in hashes['objects'].items())
    before,after = read('before/pytest/command.json'),read('after/pytest/command.json')
    final_cli = read('final-cli-job/command.json')
    shapes = gates['G7']['confusion_shapes']['all']
    matrix = '; '.join(f+': '+str(r['rows'])+'×'+str(r['columns'][0])+'='+str(r['cells'])+' 格，计数合计 '+str(r['count_sum']) for f,r in shapes.items())
    total_cells = sum(r['cells'] for scope in gates['G7']['confusion_shapes'].values() for r in scope.values())
    lines = ['# W37 回报','',
        '1. 实现 HEAD：`'+commits['implementation_commit']+'`，`'+commits['implementation_subject']+'`；开工 HEAD：`'+start['head']+'`。随后只提交本报告与证据，最终归档 HEAD 见最终答复，避免文档自引用；不 push、不开始下一轮。',
        '2. 新增文件逐项路径、行数、字节数、SHA-256 见 [file_manifest.json](evidence/W37/file_manifest.json)，包含接口脚本、26 项测试、四份正式 JSON、可选 Markdown、复现输出、完整命令/stdout/网络/资源收据及本报告；三份既有输入 CSV 不属于新增文件，禁止纳入提交。manifest 排除自身以避免自引用，其自身行数与 SHA 在最终回报列出。',
        '3. §0.3 差异表：'+differences+'。完整逐项数据见 [differences.json](evidence/W37/differences.json)。补充差异：SPOTCHECK 实为22列而非21列；G3 继承用户已批准的 W36 单项哈希；指令未提供 CSV 完整 SHA，仅前缀，故完整值由本轮自算并作前后逐字节比较。',
        '4. join：'+str(joined['unique_matches'])+'/'+str(joined['label_rows'])+' 唯一命中；未命中行号 `[]`；重复命中0。每行的三元键、三份来源记录号/物理行号、两位判定和采纳状态见 [label_join_report.json](evidence/W37/label_join_report.json)。',
        '5. `human_reviewed='+str(metrics['human_reviewed'])+'`，`fully_human_reviewed='+str(metrics['fully_human_reviewed'])+'`；按 obligor/direction/condition 顺序，agreement_rate=`'+json.dumps([metrics['agreement_rate'][f] for f in fields])+'`，分母=`'+str([metrics['agreement_denominators'][f] for f in fields])+'`，双方确定但冲突数=`'+str([metrics['two_determinate_disagreements'][f] for f in fields])+'`。无人工判定时不把 null 写成0。',
        '6. 三字段 accuracy=`'+json.dumps([metrics['fields'][f]['accuracy'] for f in fields])+'`，judged_pairs=`'+str([metrics['fields'][f]['judged_pairs'] for f in fields])+'`；均为 `pending_human_labels`，原因是人工判定列全空，且真实方向模型响应尚未录制。561 对三字段覆盖率均0、不确定率均1，二者均非准确率。',
        '7. 完整枚举混淆矩阵：'+matrix+'；全局与五组共'+str(total_cells)+'格，当前均为0，不删未出现的枚举。',
        '8. 五组切片（数组顺序均为 obligor/direction/condition）：'+groups+'；每项 null 均因该组尚无已采纳人工判定。单元/候选对分别34/96、112/327、13/39、3/9、30/90，详见 [direction_human_eval.json](evidence/W37/direction_human_eval.json)。',
        '9. G1 PASS：实跑基线 '+before['pytest_summary']+' → '+after['pytest_summary']+'，failed/errors/skipped/xfail/xpass 均0；G2 PASS：前后41 matches/0 mismatches/2 withdrawn；G3 PASS（批准继承口径）：240份本轮零变更，239份等于W34c、1份继承W36，domain_tier未变；原字面G3为 false，差异保留；G4 PASS：3文件+2树+3CSV共8项均未变；G5 PASS：11个旧证据目录（含额外W36）added/removed/changed均0；G6 PASS：external_requests/provider_response_calls/blocked_external_attempts均0；G7 PASS：pending47/needs_manual0/invalid0/adopted0，192条原样本全部保持原值；G8 PASS：47/47唯一命中；G9 PASS：2662份既有冻结文件零漂移、禁止新增0、越界路径0。完整门禁收据见 [checks.json](evidence/W37/checks.json)。',
        '10. 已观察进程的最大 OS 生命周期工作集 '+str(memory['peak']['peak_working_set_bytes'])+' B（'+format(memory['peak']['peak_working_set_bytes']/1_000_000,'.6f')+' MB）≤1.3GB；来源 `'+memory['peak']['source']+'`。基线/终回归 pytest 本体耗时371.21s/304.25s（监督墙时'+str(before['seconds'])+'s/'+str(after['seconds'])+'s），接口 `--report` 本体'+str(metrics['seconds'])+'s（监督墙时'+str(final_cli['seconds'])+'s）；已完成受监控命令墙时累计'+str(memory['commands_wall_seconds_sum'])+'s。OS峰值按单进程及已观察子进程记录，不将异步峰值相加，非系统总体内存测量。详见 [resources.json](evidence/W37/resources.json)。',
        '11. 八项 SHA-256 逐个复算：'+hash_rows+'。两个树摘要严格使用§0.1.1：全部普通文件按POSIX相对路径排序，每文件拼接“路径LF、内容SHA256小写十六进制LF”，最后对整个字节串做SHA256。CSV完整值为实算；与给定前缀及本轮开始时完整字节均一致，原始Git blob换行未改。完整收据 [input_hashes.json](evidence/W37/input_hashes.json)。',
        '12. 待做事实：47行真实人工判定仍待主人与第二位标注人填写；真实方向模型响应仍未录制（指令原排期2026-11-17，当前 recorded_model_responses=0，actual_model=null），本轮没有提前执行录制。CCL独立近似映射9716条（train6794/dev976/test1946）仅作对照，不与W32或人工表join，不用于accuracy。26项合成临时夹具只验证接口规则，不能当作人工评测。本轮未遇到既有回归失败，也未修复其他阶段问题；原有未跟踪用户资料均留在工作区、未纳入本轮提交。']
    REPORT.write_text('\n\n'.join(lines)+'\n',encoding='utf-8',newline='\n')


def main():
    checks = read('checks.json')
    memory = resources()
    if not checks['passed'] or not memory['passed'] or any(memory[k] for k in ('external_requests','provider_response_calls','blocked_external_attempts')):
        raise ValueError('cannot package failed or incomplete gates')
    start = read('start.json')
    old_tracked = set(git('ls-tree','-r','--name-only',start['head']).splitlines())
    changed = git('diff','--name-only',start['head']).splitlines()
    if any(name in old_tracked or not allowed(name) for name in changed):
        raise ValueError('existing tracked file changed or unauthorized tracked addition')
    for name,record in start['labels'].items():
        if sha256((ROOT/name).read_bytes()).hexdigest()!=record['sha256']:
            raise ValueError('readonly labels changed')
        if git('rev-parse',start['head']+':'+name)!=git('ls-files','--stage','--',name).split()[1]:
            raise ValueError('readonly label Git blob staged')
    if any(sha256((ROOT/name).read_bytes()).hexdigest()!=value for name,value in checks['implementation_sources'].items()):
        raise ValueError('tested implementation changed')
    save('delivery_scope.json',{'checked_head':git('rev-parse','HEAD'),'tracked_changes_since_start':changed,
        'old_tracked_files_changed':[],'labels_working_bytes_and_original_git_index_unchanged':True,
        'allowed_additions_only':True,'push_performed':False,'next_phase_started':False})
    write_report(checks,memory)
    files = {}
    for path in new_paths():
        name = path.relative_to(ROOT).as_posix()
        if not allowed(name):
            raise ValueError('out of scope: '+name)
        raw = path.read_bytes()
        files[name] = {'lines':raw.count(b'\n')+int(bool(raw) and not raw.endswith(b'\n')),
                       'bytes':len(raw),'sha256':sha256(raw).hexdigest()}
    save('file_manifest.json',{'files':files,'new_file_count_including_this_manifest':len(files)+1,
        'excluded_self':MANIFEST.relative_to(ROOT).as_posix(),
        'excluded_existing_inputs':list(start['labels']),
        'self_lines_and_sha256':'provided in final reply after final commit; avoids hash self-reference',
        'archive_commit':'provided by final reply','external_requests':0,'provider_response_calls':0})
    raw = MANIFEST.read_bytes()
    print(json.dumps({'new_files':len(files)+1,'total_new_bytes_excluding_manifest':sum(r['bytes'] for r in files.values()),
        'manifest':str(MANIFEST),'manifest_lines':raw.count(b'\n'),'manifest_sha256':sha256(raw).hexdigest()},ensure_ascii=False))


if __name__=='__main__':
    main()
