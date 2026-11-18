"""Focused W42 updates; never rerun the frozen W40 document generator."""
from difflib import SequenceMatcher
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w42_protection import digest
BASE=ROOT/'docs/reports/evidence/W42'
APPENDIX='docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md'
CAP=('当前 W42 口径：默认上限25,000条合格记录、写入batch≤64；25,001条在创建索引目录和打开原生客户端前拒绝。'
    '四处显式传参：src/rag/index.py:472、src/rag/index.py:584、src/services/index_worker.py:87、'
    'src/services/review.py:205（调用行，参数在:206）；真实语料default 23,160条、r5 23,784条均放行。'
    '旧完整已验快照可只读复用，部分/增量按完整目标计数。')
POLICY=('W42保留全部240个原成员：164份git跟踪文件按批准SHA严格逐字节校验，76份本地产物只记录类别、大小、mtime及本轮变化；'
    '未跟踪产物不参与逐字节比较。继承W36报告生成器与W41索引闸门两项批准值，本轮不再改源码。'
    'W41开工前SQLite漂移且changed_in_W41=false，历史238/239及原字面未通过原样保留；沿用旧字面口径仍为红。')


def metrics():
    rows=[]
    for name in ('default','r5'):
        path=ROOT/'.runtime/w42/native'/name/'receipt.json'
        if not path.is_file():return 'W42两次23k真实规模原生建库尚未完成，安全性仍未验证；不把preflight放行当作建库成功。'
        row=json.loads(path.read_text('utf-8'))
        rows.append(f"{name}全量{row['eligible_count']:,}条：完成={row['completed']}、建库{row['build_seconds']}秒、"
            f"进程总耗时{row['wall_seconds']}秒、Windows GetProcessMemoryInfo峰值工作集{row['peak_working_set_bytes']:,} B、"
            f"native/seed调用{row['native_client_calls']}/{row['seed_function_calls']}（seed复制{row['seed_snapshot_copies']}）、"
            f"batch实际最大{row['max_actual_upsert_batch']}、退出码{row['exit_code']}、0xC0000005复现={row['access_violation_0xC0000005']}")
    success=all(json.loads((ROOT/'.runtime/w42/native'/n/'receipt.json').read_text('utf-8'))['accepted'] for n in ('default','r5'))
    return ('W42按原build_index、原始JSONL、新目录顺序实测：'+'；'.join(rows)+'。'
        +('两次23k规模在本机本轮通过，均未复现chromadb_rust_bindings.pyd崩溃；这不证明16万条规模或长期运行安全。' if success else
          '本轮存在未完成/未通过建库，不宣称两次23k规模均安全，完整失败stdout和资源收据保留。')
        +'原始索引、stdout及资源收据仅留.runtime/w42，不提交；报告见docs/reports/W42_report.md。')


def pack():
    status=BASE/'git_integrity.json'
    if not status.is_file():raise ValueError('measure Git integrity before writing pack claims')
    info=json.loads(status.read_text('utf-8'))
    if info['fsck_exit_code']!=0:raise ValueError('fsck did not pass')
    if 'size-pack: 80.45 MiB' not in info['count_objects_human']:raise ValueError('pack measurement changed; report instead of hardcoding')
    sizes=json.loads((BASE/'reachable_sizes.json').read_text('utf-8'))['files']
    fonts=[r for r in sizes if r['path'].endswith('.otf')]
    selection=next(r['git_blob_bytes'] for r in sizes if r['path']=='docs/reports/evidence/W34/selection.json')
    fonts_size=sum(r['git_blob_bytes'] for r in fonts)
    checks=[r['git_blob_bytes'] for r in sizes if r['path'].endswith('/checks.json')]
    post_path=BASE/'post_commit_pack.json'
    measured=('Git pack在W42实现提交前实测80.45 MiB；')
    if post_path.is_file():
        post=json.loads(post_path.read_text('utf-8'))
        size=post['post_commit_count_objects_human'].split('size-pack: ')[1].splitlines()[0]
        measured+=(f"提交{post['measured_head'][:7]}后只读复核为{size}，新增pack已记录于W42/post_commit_pack.json；"
            '触发原因未核实，数值分别绑定测量HEAD与时点，后续普通归档提交不保证维持相同大小。')
    return (measured+'W41原始repack收据的历史81.56 → 80.45 MiB与本轮提交前只读复核一致，'
        f'本轮git fsck退出{info["fsck_exit_code"]}，未repack、未改写历史、未prune。'
        f'历史可达大blob仍在：W34 selection.json {selection:,} B（{selection/1048576:.2f} MiB），'
        f'两份思源字体合计{fonts_size:,} B（{fonts_size/1048576:.2f} MiB），'
        f'大型per-pair checks.json {len(checks)}份、{min(checks):,}–{max(checks):,} B；修改当前文件不会让历史可达blob消失。')


def main():
    original_path=BASE/'documents_before.json'
    start=json.loads((BASE/'start.json').read_text('utf-8'))
    if not original_path.exists():
        originals={n:{'sha256':digest(ROOT/n),'text':(ROOT/n).read_text('utf-8')} for n in ('README.md',APPENDIX)}
        assert all(v['sha256']==start['documents_before'][n]['sha256'] for n,v in originals.items())
        original_path.write_text(json.dumps(originals,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    originals=json.loads(original_path.read_text('utf-8'))
    previous=json.loads((BASE/'document_changes.json').read_text('utf-8')) if (BASE/'document_changes.json').is_file() else {}
    assert all(digest(ROOT/n) in {v['sha256'],previous.get(n,{}).get('after_sha256')} for n,v in originals.items()),'unrecognized concurrent document edit'
    outcome=metrics();packing=pack();changes={}
    for name,original in originals.items():
        before=original['text'];lines=before.splitlines();out=[]
        for number,line in enumerate(lines,1):
            if name=='README.md':
                if number==113:line='- '+POLICY
                elif number==114:line='- '+CAP+'\n- '+outcome+'\n- '+packing
                elif line.startswith('最后更新：'):line='最后更新：2026-11-18；W42口径、真实建库指标及未验事项见W42报告；W40历史门禁保留在原报告和附录历史表。'
            else:
                if line=='## 2. 门禁判据与实际值':line+='\n\n下表是历史 W40 口径，保留当时未通过项，不作为W42当前门禁；W42结果另见docs/reports/W42_report.md。'
                elif number==65:line=line.replace('| 20001','| 历史 W40 口径：20001')
                elif number==68:line=CAP+'\n\n'+POLICY+'\n\n'+outcome+'\n\n'+packing+'\n\n'+line
                elif number==109:
                    line='| 历史大规模原生崩溃 | 历史 W40 口径：20,000条分片完成，20,001条拒绝，非23k全量；当时未验证更大规模 | '+CAP+outcome+' |'
                elif number==110:
                    line='| 保护字节基线差异 | 历史W40/W41开工前已有SQLite哈希不符，W41保留238/239未通过 | '+POLICY+' |'
                elif number==231:
                    line=('以上为历史 W40 口径的复现入口：当时20,001拒绝与20,000条分片资源结果保存在原W40收据；'
                        '不把冻结旧调度器描述为当前阈值验收。W42使用新runner顺序执行两份完整真实JSONL，'
                        '不改旧脚本、不复用旧建库产物，不与pytest并发。完整命令与收据指纹见W42报告。'
                        '重跑必须使用新的.runtime/w42输出目录，不能覆盖已有结果；不安装依赖、不读.env、不调用模型。')
                elif number==255:
                    line='| 旧索引原字面SHA差异 | W42已分为164跟踪逐字节与76本地产物元数据；不修原库、不改历史基线 | 现行分层判定见W42/boundaries.json，W41原字面失败原样保留 |'
                elif number==259:
                    line=('本表以历史W40/differences.json为底稿，索引闸门行补充W42当前口径；其余历史observed保留原记录。'
                        'stated是当时任务描述，W42实测与完整D1–D8差异另见docs/reports/W42_report.md，不把两轮结果混称同一次实验。')
                elif number==277:
                    line='| 索引闸门 | 历史 W40 口径：20,000上限、20,001拒绝；W40分片实建收据保留 | '+CAP+outcome+' | W40/index_guard.json（历史）；W42报告（当前） |'
            out.append(line)
        after='\n'.join(out)+'\n'
        assert before.count('\n## ')==after.count('\n## '),'retain document hierarchy'
        for line in after.splitlines():
            if any(k in line for k in ('20,000','20,001','20000','20001')):assert '历史 W40 口径' in line
        assert '≈60' not in after
        (ROOT/name).write_text(after,encoding='utf-8',newline='\n')
        hunks=[];after_lines=after.splitlines()
        for kind,a,b,c,d in SequenceMatcher(None,lines,after_lines,autojunk=False).get_opcodes():
            if kind!='equal':hunks.append({'kind':kind,'before_start_line':a+1,'before_lines':lines[a:b],
                'after_start_line':c+1,'after_lines':after_lines[c:d]})
        changes[name]={'before_sha256':original['sha256'],'after_sha256':digest(ROOT/name),'changes':hunks}
    (BASE/'document_changes.json').write_text(json.dumps(changes,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({n:{'changed_hunks':len(v['changes']),'after_sha256':v['after_sha256']} for n,v in changes.items()},ensure_ascii=False))


if __name__=='__main__':main()
