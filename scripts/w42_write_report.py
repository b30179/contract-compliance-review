"""Render the ten requested W42 report items from completed observations."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w42_protection import digest
BASE=ROOT/'docs/reports/evidence/W42'


def read(name):return json.loads((BASE/name).read_text('utf-8'))
def cell(value):return str(value).replace('|','&#124;').replace('\n','<br>')
def compact(value):return json.dumps(value,ensure_ascii=False,separators=(',',':')) if not isinstance(value,str) else value


def main():
    checks=read('checks.json');boundary=read('boundaries.json');start=read('start.json')
    before=read('before/pytest/command.json');after=read('after/pytest/command.json');changes=read('document_changes.json')
    native={n:json.loads((ROOT/'.runtime/w42/native'/n/'receipt.json').read_text('utf-8')) for n in ('default','r5')}
    old_checks=json.loads((ROOT/'docs/reports/evidence/W41/checks.json').read_text('utf-8'))
    old_pack=json.loads((ROOT/'docs/reports/evidence/W41/pack_measurement.json').read_text('utf-8'))
    inventory=read('input_inventory.json');integrity=read('git_integrity.json')
    post=read('post_commit_pack.json') if (BASE/'post_commit_pack.json').is_file() else None
    commit_note=(f"实现、保护集测试、回归与原生建库证据提交：`{post['measured_head']}`。"
        '随后补充文档与pack两个测量时点的归档提交，最终SHA见交付回复；该归档不修改业务源码或历史提交。'
        if post else '本报告、授权实现和证据元数据随本轮普通提交一起归档，实际提交SHA在交付回复中逐项给出；')
    lines=['# W42：保护集分层、文档同步与真实规模建库验证','',
        f"执行日期：2026-11-18（Asia/Shanghai）；任务as_of=2026-11-17，另核对2026-11-18计数。开工HEAD `{start['head']}`。",
        f"状态：**{checks['status']}**；失败项：`{checks['failures']}`。仅执行W42 §2→§3→§4，不push，不开始下一轮。",'',
        '## 1. 本轮提交与push','',
        commit_note+'可用`git log -2 --format=fuller`核验。'
        '同一提交的正文不循环写入自身SHA。未push，未改分支名，未改写历史。','',
        '## 2. G1–G7：判据、observed与结果','',
        '| 门禁 | 判据 | observed | 结果 |','|---|---|---|---|']
    for name,row in checks['gates'].items():
        observed=row['observed']
        if name=='G4':observed=f"unauthorized_paths={observed['unauthorized_paths']}；forbidden_additions={observed['forbidden_additions']}；原8项保留"
        if name=='G6':observed='两次原始全量新建完成；raw SHA核验='+str(observed['raw_files_match'])+'；完整指标见第6项，本机收据指纹见native_bindings.json'
        lines.append(f"| {name} | {cell(row['criterion'])} | {cell(compact(observed))} | {'通过' if row['passed'] else '未通过'} |")
    lines += ['',f"组合命令：`.venv\\Scripts\\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。"
        f"基线原stdout：`docs/reports/evidence/W42/before/pytest/stdout.log`；最终：`after/pytest/stdout.log`。"
        f"基线控制器耗时{before['seconds']}秒，最终{after['seconds']}秒；pytest自身计时见上表。"
        f"保护专项：{read('protection-tests/command.json')['pytest_summary']}。一次只跑一个大任务，原data与旧runtime不写，pytest在物理副本运行。",'',
        '## 3. 新保护集字段、成员与字节数','',
        f"原240成员全部保留：tracked_protected_count={boundary['tracked_protected_count']}，unchanged_match_count={boundary['unchanged_match_count']}；"
        f"local_artifacts_count={boundary['local_artifacts_count']}，合计{boundary['local_artifacts_total_bytes']:,} B。",
        '`tracked_protected_after/expected/differences`逐字节比较全部164份跟踪成员，继承两项批准值也在分母内；'
        '`local_artifacts`每项含path/category/bytes/mtime/mtime_ns/changed_in_this_round/rebuild_command/rebuildable/rebuild_note。'
        '`unresolved_local_artifact_differences`记录本轮元数据变化，`original_archived_literal`原样保留W41对象，'
        '`historical_W41_policy`保留238/239及false；`approved_G3_policy_passed`为本轮分层结果。',
        f"`unchanged_denominator_note`：{boundary['unchanged_denominator_note']}",
        'W41红灯来自开工前就存在的本机SQLite漂移，其`changed_in_W41=false`；另有报告生成器与闸门源码的既有批准变更。'
        '本轮不修原库、不接纳新本地SHA、不改W34c/W41历史原件。分层依据是Git真实跟踪归属，不是按失败结果挑选成员。'
        '**如果沿用旧字面口径，G3依然会红**；历史原字面对象及全部差异保持不变，不能把本轮164/164改称历史240/240。',
        '本地产物只观察存在性/大小/mtime，不能据此证明本地内容逐字节相同；本轮不读取LLM请求/响应payload。', '',
        '## 4. local_artifacts前20条、总数与分类','',
        '| 序号 | 路径 | 类别 | 字节数 |','|---|---|---|---|']
    for i,row in enumerate(boundary['local_artifacts'][:20],1):lines.append(f"| {i} | `{row['path']}` | {row['category']} | {row['bytes']} |")
    lines += ['',f"总数：{boundary['local_artifacts_count']}，完整路径、UTC mtime、生成条件见`W42/boundaries.json::local_artifacts`。",'',
        '| 路径分组 | 条数 | 字节数 |','|---|---|---|']
    for name,row in boundary['local_artifact_groups'].items():lines.append(f"| `{name}` | {row['count']} | {row['bytes']:,} |")
    lines += ['', '| 类别 | 条数 | 字节数 |','|---|---|---|']
    for category,count in boundary['local_artifact_categories'].items():
        size=sum(r['bytes'] or 0 for r in boundary['local_artifacts'] if r['category']==category)
        lines.append(f'| {category} | {count} | {size:,} |')
    rebuild=Counter(str(r['rebuildable']) for r in boundary['local_artifacts'])
    lines += ['',f"可重建性：{dict(rebuild)}。65份派生原生索引/manifest可在匹配源快照与as_of条件下逻辑重建，"
        '不保证原UUID、二进制字节或旧格式相同；2份processed JSONL与8份历史请求的原批次/参数未核验，明确pending；'
        '1份外部completion不能通过再次调用保证复现。本轮没有把76份全部宣称为可重建，也没有调用供应商。', '',
        '## 5. 本轮改动的既有本地产物','',
        f"`unresolved_local_artifact_differences={compact(boundary['unresolved_local_artifact_differences'])}`。"
        +('**空**；76份原本地产物存在性、大小、mtime_ns均未发生变化。' if not boundary['unresolved_local_artifact_differences'] else '逐项元数据差异见boundaries.json，不能据此抹去跟踪SHA失败。'),
        '本轮新建的`.runtime/w42/native/default`与`r5`不属于原76份；只写新目录，未覆盖既有索引。', '',
        '## 6. 两次真实原生建库完整指标','',
        '| 指标 | default | r5 |','|---|---|---|']
    metrics=[('合格/实际入库条数','eligible_count'),('建库耗时（秒）','build_seconds'),('进程总耗时（秒，含导入/复开验证）','wall_seconds'),
        ('峰值工作集（B，OS GetProcessMemoryInfo）','peak_working_set_bytes'),('native client次数（新建+复开）','native_client_calls'),
        ('seed函数次数','seed_function_calls'),('seed快照复制次数','seed_snapshot_copies'),('实际配置batch','actual_batch_size'),
        ('实际最大upsert batch','max_actual_upsert_batch'),('退出码','exit_code'),('0xC0000005复现','access_violation_0xC0000005'),
        ('chromadb_rust_bindings.pyd崩溃复现','chromadb_rust_bindings_crash_reproduced'),('确认写入条数','confirmed_rows_before_exit'),
        ('复开持久化计数','reopened_persisted_count'),('最后阶段','last_phase'),('模式','build_mode'),('内存保护中止','memory_stop')]
    for label,key in metrics:lines.append(f"| {label} | {cell(native['default'][key])} | {cell(native['r5'][key])} |")
    lines += ['', '严格顺序执行，没有与pytest并发。计数代理全部委托未修改的原_client/_seed_incremental/upsert；原始JSONL经原_snapshot/eligible_law过滤，'
        '不抽样、不手搓过滤、不换预制索引；fresh模式与seed复制0表明本轮新建。每批确认进度写入本机progress.jsonl，失败也保留stdout和退出码。'
        '峰值取控制器采样各子进程OS终身峰值与worker自身OS终身峰值的最大值，不是把多进程峰值相加。',
        '真实输入绑定：','']
    for name in ('default','r5'):
        data=inventory['snapshots'][name]['2026-11-17'];binding=read('native_bindings.json')[name]
        lines += [f"- {name}：input={data['input_count']}、excluded={data['excluded_count']}、eligible={data['eligible_count']}；"
            f"source SHA `{data['source_sha256']}`；eligible SHA `{data['eligible_sha256']}`；fingerprint `{data['fingerprint']}`。"
            f"原始收据 `{binding['receipt_path']}`，SHA `{binding['receipt_sha256']}`。"]
    lines += ['', '执行命令（Python均带-B；重复执行须更换run-name和--out为新路径）：','', '```powershell',
        '.venv\\Scripts\\python.exe -B docs/reports/evidence/W42/runner.py --out .runtime/w42/native/default launch -- scripts/w42_native_build.py --dataset default --as-of 2026-11-17 --run-name default',
        '.venv\\Scripts\\python.exe -B scripts/w42_collect_native.py --run-name default',
        '# 确认default command.json已结束且收据完成，再启动下一次',
        '.venv\\Scripts\\python.exe -B docs/reports/evidence/W42/runner.py --out .runtime/w42/native/r5 launch -- scripts/w42_native_build.py --dataset r5 --as-of 2026-11-17 --run-name r5',
        '.venv\\Scripts\\python.exe -B scripts/w42_collect_native.py --run-name r5','```','',
        '索引、原始stdout、progress及完整资源收据均只留.runtime，不进commit；提交报告内的指标和路径/SHA足以绑定本机原件。'
        '两次23k单次构建的结果不能外推16万条、长期运行或法律准确率。',
        '准备阶段保留了一次失败：Chroma导入Settings时试图打开原.env，被审计钩子在内容读取前拒绝。'
        'W42进程内从空导入目录加载真实Chroma，再用其Settings.model_config显式关闭env_file；源码、配置文件、native入口和真实路径均不改。'
        'input-inventory-job保留完整失败日志，-r2成功；没有放开.env读取保护、未读取任何值。', '',
        '## 7. README与附录改动行对照','',
        '以下before行号来自开工原文，after行号来自最终文档；只列改动行，完整文本与SHA在document_changes.json。未运行冻结的w40_write_docs.py。','']
    for name,row in changes.items():
        lines += [f'文档：`{name}`','', '| 改动前行号/内容 | 改动后行号/内容 |','|---|---|']
        for hunk in row['changes']:
            old='<br>'.join(f"{hunk['before_start_line']+i}: {cell(line)}" for i,line in enumerate(hunk['before_lines'])) or '（新增）'
            new='<br>'.join(f"{hunk['after_start_line']+i}: {cell(line)}" for i,line in enumerate(hunk['after_lines'])) or '（删除）'
            lines.append(f'| {old} | {new} |')
        lines.append('')
    differences=[
        ('D1','240=164跟踪+76未跟踪',f"{boundary['original_member_count']}={boundary['tracked_protected_count']}+{boundary['local_artifacts_count']}",'独立git ls-files复算一致，全成员保留'),
        ('D2','10 SQLite=2147237888 B；36 bin=1672599584 B；76总3946961755 B',
            f"SQLite={sum(r['bytes'] or 0 for r in boundary['local_artifacts'] if r['category']=='chroma_sqlite')} B；bin={sum(r['bytes'] or 0 for r in boundary['local_artifacts'] if r['category']=='hnsw_binary')} B；总={boundary['local_artifacts_total_bytes']} B",
            '构成、字节一致；可重建性细分：65条件可重建、10未核验pending、1外部响应不可保证复现'),
        ('D3','新口径逐字节匹配数待跑',f"{boundary['unchanged_match_count']}/{boundary['tracked_protected_count']}",'继承两批准SHA仍计入164分母；旧238/239 false不改'),
        ('D4','W41 G1–G7 observed；指令HEAD9551c4d',
            f"实读W41 checks={compact({n:{'observed':r['observed'],'passed':r['passed']} for n,r in old_checks['gates'].items()})}；本轮基线={before['pytest_summary']}；最终={after['pytest_summary']}；开工HEAD={start['head']}",
            'W41原收据未变；开工HEAD多了W42指令提交，非擅改；本轮G3定义按授权分层，其余当前判据见第2项'),
        ('D5','历史pack81.56→80.45 MiB；接受实测',
            '实现提交前count-objects=80.45 MiB；'+(f"提交{post['measured_head'][:7]}后={post['post_commit_count_objects_human'].split('size-pack: ')[1].splitlines()[0]}；" if post else '')
                +'W41原始repack收据before81.56/after80.45；本轮fsck='+str(integrity['fsck_exit_code']),
            '未显式再次repack/重写/prune；post_commit_pack.json绑定提交后实测，大小变化触发原因未核实；原文selection32.87、字体31.94的单位实际是MiB，已按原始字节明确'),
        ('D6','eligible default23160/r523784',
            '/'.join(str(inventory['snapshots'][n]['2026-11-17']['eligible_count']) for n in ('default','r5'))+'；2026-11-18相同',
            '以原_snapshot实取；额外核对实际日期，未手工过滤'),
        ('D7','README114；附录65/109/277过期',
            '另发现附录231复现叙述含旧20k、255保护待办过期；review.py调用205、显式参数206；大checks有24份',
            '授权两文档精准修订；历史数字同句标历史 W40 口径；不改旧报告。前后实际行号见第7项'),
        ('D8','真实建库耗时/峰值待测',
            '；'.join(f"{n}={r['build_seconds']}s/{r['peak_working_set_bytes']}B/exit{r['exit_code']}" for n,r in native.items()),
            '完整23k真实路径顺序新建，未复现崩溃；不外推16万条规模')]
    (BASE/'differences.json').write_text(json.dumps([dict(zip(('id','stated','observed','reason'),r)) for r in differences],ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    lines += ['## 8. §0.3差异表（D1–D8）','', '| 编号 | 指令所述 | 本轮实跑 | 原因与处理 |','|---|---|---|---|']
    lines += ['| '+' | '.join(cell(v) for v in row)+' |' for row in differences]
    lines += ['', '## 9. §0.6冻结面逐项结果','', '| 文件 | 实测摘要（完整值见boundaries.json） | 结果 |','|---|---|---|']
    for name,row in boundary['frozen_files'].items():
        lines.append(f"| `{name}` | SHA `{row['observed_sha256']}`；git blob `{row['observed_git_blob']}` | {'全部未变' if row['raw_sha_match'] and row['git_blob_match'] else '变化，必须停止'} |")
    lines += ['', '| 冻结目录 | 文件数 | 树SHA256 | 结果 |','|---|---|---|---|']
    for name,row in boundary['frozen_trees'].items():lines.append(f"| `{name}` | {row['file_count']} | `{row['observed']}` | {'未变' if row['match'] else '变化'} |")
    lines += ['', '树算法：按POSIX相对路径升序拼relpath+LF+sha256hex+LF后哈希；两份W32树精确匹配批准摘要。'
        f"src全{len(start['source_files'])}文件、旧报告、W42原指令、W40/W41脚本均按开工原始字节核验；未用换行归一替代SHA比较。", '',
        '## 10. 外部请求、模型、历史、fsck与下一轮建议','',
        f"外部请求={checks['external_requests']}；供应商/模型响应调用={checks['provider_response_calls']}；"
        f"阻止的外部尝试={checks['blocked_external_attempts']}；actual_model=null。未联网、未安装依赖、未读.env值、未写凭据。",
        f"未改写历史，未prune，未repack，`git fsck --connectivity-only --no-dangling`退出{integrity['fsck_exit_code']}。"
        f"验证期间refs/HEAD未变={boundary['refs_unchanged_during_validation']}；最终按授权创建普通提交必然前移main/HEAD，"
        '不能把验证span引用不变误写为提交后HEAD仍等于开工HEAD。未push，不开启下一轮。',
        '建议下一轮：由owner独立复核本轮164/76分层收据和两份原生结果，然后补真实双人方向标注、真实响应来源绑定及论文正文同步。'
        '建议不要做：不因本轮建库通过就激活未准入扩库、不跳到16万条全库重建、不抹去旧G3红灯、不rewrite/prune、不把工程回归当法律准确率。',
        '这些仅为建议，本轮不执行。','']
    (ROOT/'docs/reports/W42_report.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
    print(json.dumps({'report':'docs/reports/W42_report.md','bytes':(ROOT/'docs/reports/W42_report.md').stat().st_size,'status':checks['status']},ensure_ascii=False))


if __name__=='__main__':main()
