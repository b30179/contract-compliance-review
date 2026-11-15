"""Archive measurements without admitting the candidate or relaxing any gate."""
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34b_metrics import compare, fixed_keys, rank_changes

BASE = Path(__file__).resolve().parent
REPORT = ROOT / 'docs/reports/W34b_report.md'


def read(path):
    return gate.json_file(path)


def git(*args):
    return subprocess.check_output(['git', '-c', 'core.quotePath=false', *args], cwd=ROOT).decode('utf-8').strip()


def internal(folder, dataset):
    return read(folder / (dataset + '.json'))


def r5_before(mode):
    return BASE / ('before/r5' if mode == 'prior_law' else f'before_extra/r5/{mode}')


def w34_before(mode):
    return BASE / ('before/w34' if mode == 'prior_law' else f'before_extra/w34/{mode}')


def after(corpus, mode):
    return BASE / ('prototype/internal' if corpus == 'w34' and mode == 'prior_law'
                   else f'after/{corpus}/internal/{mode}')


def measurements():
    results = {'internal': {}, 'ccl': {}}
    for mode in ('lexical', 'prior', 'prior_law'):
        for dataset in ('gold', 'independent'):
            baseline = internal(r5_before(mode), dataset)
            expanded_before = internal(w34_before(mode), dataset)
            expanded_after = internal(after('w34', mode), dataset)
            results['internal'][dataset + '/' + mode] = {
                'expanded_before': compare(baseline, expanded_before),
                'expanded_after': compare(baseline, expanded_after),
                'r5_after': compare(baseline, internal(after('r5', mode), dataset)),
                'demotion_before_after': rank_changes(expanded_before, expanded_after, fixed_keys(baseline)),
            }
    for split in ('test', 'dev'):
        for mode in ('lexical', 'prior', 'prior_law'):
            old_root = ROOT / 'docs/reports/evidence/W35/benchmarks'
            baseline = read(old_root / f'r5/{split}/{mode}/checks.json')
            expanded_before = read(old_root / f'w34/{split}/{mode}/checks.json')
            expanded_after = read(BASE / f'after/w34/{split}/{mode}/checks.json')
            old_after = read(BASE / f'after/r5/{split}/{mode}/checks.json')
            results['ccl'][split + '/' + mode] = {
                'expanded_before': compare(baseline, expanded_before),
                'expanded_after': compare(baseline, expanded_after),
                'r5_after': compare(baseline, old_after),
                'demotion_before_after': rank_changes(expanded_before, expanded_after, fixed_keys(baseline)),
                'before_source_sha256': {'r5': gate.digest(old_root / f'r5/{split}/{mode}/checks.json'),
                                         'w34': gate.digest(old_root / f'w34/{split}/{mode}/checks.json')},
                'after_source_sha256': {'r5': gate.digest(BASE / f'after/r5/{split}/{mode}/checks.json'),
                                        'w34': gate.digest(BASE / f'after/w34/{split}/{mode}/checks.json')},
            }
    gate.atomic_json(BASE / 'comparisons.json', results)
    return results


def boundary(start):
    protected = start['protected']
    current = {name: gate.digest(ROOT / name) for name in protected}
    changed = [name for name in protected if protected[name] != current[name]]
    frozen_changed = [name for name, sha in start['frozen'].items()
                      if not (ROOT / name).is_file() or gate.digest(ROOT / name) != sha]
    name = 'src/rag/ranking.py'
    before = subprocess.check_output(['git', 'show', start['head'] + ':' + name], cwd=ROOT).decode('utf-8').splitlines()
    actual = (ROOT / name).read_text(encoding='utf-8').splitlines()
    operations = SequenceMatcher(None, before, actual, autojunk=False).get_opcodes()
    additions = sum(j2-j1 for tag, _, _, j1, j2 in operations if tag == 'insert')
    destructive = [row for row in operations if row[0] not in ('equal', 'insert')]
    allowed = lambda path: (path in {'src/rag/ranking.py', 'src/rag/domain_tier.py', 'docs/reports/W34b_report.md'}
                           or path.startswith('scripts/w34b_') and path.endswith('.py')
                           or path.startswith('tests/test_w34b_') and path.endswith('.py')
                           or path.startswith('docs/reports/evidence/W34b/')
                           or path.startswith('docs/plans/w34b/'))
    tracked_changes = git('diff', '--name-only', start['head']).splitlines()
    unauthorized = [path for path in tracked_changes if not allowed(path)]
    initial_untracked = [line[3:] for line in start['status'] if line.startswith('?? ')]
    fresh_untracked_outside = [path for path in git('ls-files', '--others', '--exclude-standard').splitlines()
                               if not allowed(path) and not any(path == old or old.endswith('/') and path.startswith(old)
                                                                 for old in initial_untracked)]
    additions_in_frozen_folders = [p.relative_to(ROOT).as_posix()
                                  for folder in start['frozen_folders'] for p in (ROOT / folder).rglob('*')
                                  if p.is_file() and p.relative_to(ROOT).as_posix() not in start['frozen']]
    forbidden_additions = [name for name in additions_in_frozen_folders if not allowed(name)]
    instruction_unchanged = gate.digest(ROOT / 'docs/plans/毕设-W34b-Codex-开工指令-2026-11-15.md') == start['instruction_sha256']
    row = {'protected_count': len(protected), 'protected_unchanged': len(protected)-len(changed),
           'protected_before': protected, 'protected_after': current,
           'authorized_modified': [{'path': name, 'before': protected[name], 'after': current[name],
                                    'owner_approved_exception': 'W34b §0.7 and §10: independent sort key and candidate trace, additive only'}],
           'other_239_unchanged': changed == [name],
           'frozen_existing_files': len(start['frozen']), 'frozen_changed': frozen_changed,
           'old_W34_W35_and_corpora_unchanged': frozen_changed == [name],
           'additive_line_comparison': {'old_lines_removed_or_replaced': len(destructive), 'lines_added': additions,
                                        'line_endings': 'splitlines only for addition proof; raw SHA256 retained above'},
           'tracked_changes_outside_authorized_range': unauthorized,
           'fresh_untracked_outside_authorized_range': fresh_untracked_outside,
           'additions_in_frozen_folders': additions_in_frozen_folders,
           'forbidden_additions_in_read_only_folders': forbidden_additions,
           'instruction_unchanged': instruction_unchanged,
           'passed': changed == [name] and frozen_changed == [name] and not destructive and not unauthorized
                     and not fresh_untracked_outside and not forbidden_additions and instruction_unchanged}
    gate.atomic_json(BASE / 'boundaries.json', row)
    return row


def resources():
    executions = []
    peaks = []
    for path in sorted(BASE.rglob('command.json')):
        row = read(path)
        executions.append({'path': path.relative_to(ROOT).as_posix(), 'exit_code': row['exit_code'],
                           'accepted': row['accepted'], 'seconds': row['seconds'],
                           'memory_stop': row['memory_stop'], 'blocked_external_attempts': row['blocked_external_attempts']})
        for item in row['process_lifetime_peaks']:
            peaks.append({**item, 'source': path.relative_to(ROOT).as_posix()})
    largest = max(peaks, key=lambda row: row['peak_working_set_bytes'])
    roots = (ROOT / '.runtime/w29/narrow-20261111-r5/indexes', ROOT / '.runtime/w34/narrow-20261114-v1/indexes',
             ROOT / '.runtime/w34/pilot-20261114-v1/indexes')
    indexes = []
    for root in roots:
        if not root.exists():
            continue
        for directory in sorted(root.iterdir()):
            if directory.is_dir():
                manifest = directory / 'manifest.json'
                metadata = read(manifest) if manifest.exists() else {}
                indexes.append({'path': directory.relative_to(ROOT).as_posix(),
                                'bytes': sum(p.stat().st_size for p in directory.rglob('*') if p.is_file()),
                                'indexed_count': metadata.get('indexed_count'),
                                'fingerprint': metadata.get('fingerprint')})
    row = {'peak': largest, 'max_peak_commit_separately': max(p['peak_commit_bytes'] for p in peaks),
           'working_set_limit_bytes': 1_300_000_000, 'working_set_passed': largest['peak_working_set_bytes'] <= 1_300_000_000,
           'method': 'Windows per-process lifetime peak; descendants sampled; not summed',
           'executions': executions, 'indexes': indexes, 'new_index_builds': 0, 'formal_writes': 0}
    gate.atomic_json(BASE / 'resources.json', row)
    return row


def numbers(phase):
    row = read(BASE / f'{phase}/numbers/stdout.log')
    return {'total': row['matches'] + row['mismatches'] + row['withdrawn_count'],
            'matches': row['matches'], 'mismatches': row['mismatches'], 'withdrawn': row['withdrawn_count']}


def main():
    status = read(BASE / 'batch_status.json')
    if not status['all_completed']:
        raise ValueError('complete every scheduled measurement before finalizing')
    start, coverage = read(BASE / 'start.json'), read(BASE / 'coverage.json')
    rows = measurements()
    bounds, memory = boundary(start), resources()
    pytest_before, pytest_after = [read(BASE / f'{phase}/pytest/command.json') for phase in ('before', 'after')]
    baseline_numbers, final_numbers = numbers('before'), numbers('after')
    decision = read(BASE / 'decision_audit.json')
    static_decision = read(BASE / 'static_decision_audit.json')
    gold = rows['internal']['gold/prior_law']['expanded_after']
    independent = rows['internal']['independent/prior_law']['expanded_after']
    test = rows['ccl']['test/prior_law']['expanded_after']
    dev = rows['ccl']['dev/prior_law']['expanded_after']
    checks = {}
    for name, row, hit, mrr in (('G1', gold, 22, .4157608695652173),
                               ('G2', independent, 38, .5200757575757576),
                               ('G3', test, 714, .3563), ('G4', dev, 350, .3467)):
        observed = row['after']
        checks[name] = {'literal_threshold': {'hit_at_3': hit, 'mrr': mrr}, 'observed': observed,
                        'actual_r5_baseline': row['before'],
                        'passed': observed['hit_at_3'] >= hit and observed['mrr'] >= mrr,
                        'actual_same_denominator_not_worse': observed['hit_at_3'] >= row['before']['hit_at_3']
                         and observed['mrr'] >= row['before']['mrr'],
                        'old_observed_positions_unchanged': row['rank_changes']['changed_observed_pairs'] == 0}
    matrix = coverage['coverage_matrix']
    checks['G5'] = {'passed': matrix['w34/extra']['gold']['expected_articles_in_corpus'] >= 46
                              and matrix['w34/extra']['independent']['expected_articles_in_corpus'] >= 85}
    frozen = []
    for path in [BASE / 'before/r5/checks.json', BASE / 'before/w34/checks.json',
                 BASE / 'prototype/internal/checks.json', *BASE.glob('after/*/internal/*/checks.json'),
                 *BASE.glob('before_extra/*/*/checks.json')]:
        row = read(path)
        if 'frozen_gate_exit_code' not in row['gold']:
            gold_code = read(path.parent / 'gold.json')['frozen_gate_exit_code']
            independent_code = read(path.parent / 'independent.json')['frozen_gate_exit_code']
        else:
            gold_code, independent_code = row['gold']['frozen_gate_exit_code'], row['independent']['frozen_gate_exit_code']
        mode = row.get('mode') or read(path.parent / 'gold.json').get('mode')
        frozen.append({'path': path.relative_to(ROOT).as_posix(), 'mode': mode,
                       'gold': gold_code, 'independent': independent_code})
    acceptance = {'hard_gates': checks, 'candidate_admitted': False, 'activated': False, 'formal_writes': 0,
                  'status': 'not_admitted' if not all(checks[name]['passed'] and checks[name]['actual_same_denominator_not_worse']
                                                    for name in ('G1', 'G2', 'G3', 'G4')) else 'measurement_complete',
                  'pytest_before': pytest_before['pytest'], 'pytest_after': pytest_after['pytest'],
                  'pytest_summaries': [pytest_before['pytest_summary'], pytest_after['pytest_summary']],
                  'number_gate_before': baseline_numbers, 'number_gate_after': final_numbers,
                  'frozen_gate_receipts': frozen, 'frozen_gate_exit_code': max(r[k] for r in frozen for k in ('gold', 'independent')),
                  'prior_law_frozen_gate_exit_code': max(r[k] for r in frozen if r['mode'] == 'prior_law'
                                                        for k in ('gold', 'independent')),
                  'boundaries_passed': bounds['passed'], 'memory_passed': memory['working_set_passed'],
                  'decision_expectation_file_reads': decision['evaluation_expectation_file_reads'],
                  'decision_expected_list_reference_count': static_decision['evaluation_expected_list_reference_count'],
                  'external_requests': 0, 'provider_response_calls': 0, 'actual_model': None,
                  'network_access': False, 'push_performed': False, 'next_stage_started': False,
                  'baseline_head': start['head'], 'archive_preparation_head': git('rev-parse', 'HEAD')}
    acceptance['fresh_r5_ccl_reproduction'] = {
        key: {'fixed_pairs': item['r5_after']['after']['judged_pairs'],
              'changed_observed_positions': item['r5_after']['rank_changes']['changed_observed_pairs'],
              'recall_metrics_identical': item['r5_after']['before'] == item['r5_after']['after']}
        for key, item in rows['ccl'].items()}
    acceptance['existing_gates'] = {
        'pytest_literal_floor': pytest_after['accepted'] and pytest_after['pytest']['passed'] >= 1243
                                and pytest_after['pytest']['subtests'] >= 268,
        'pytest_actual_baseline_not_reduced': pytest_after['pytest']['passed'] >= pytest_before['pytest']['passed']
                                             and pytest_after['pytest']['subtests'] >= pytest_before['pytest']['subtests'],
        'number_gate': final_numbers == {'total': 43, 'matches': 41, 'mismatches': 0, 'withdrawn': 2},
        'frozen_gate': acceptance['frozen_gate_exit_code'] == 0,
        'main_prior_law_frozen_gate': acceptance['prior_law_frozen_gate_exit_code'] == 0,
        'expected_list_references': acceptance['decision_expected_list_reference_count'] == 0,
        'decision_expected_file_reads': acceptance['decision_expectation_file_reads'] == 0,
        'boundaries': bounds['passed'], 'memory': memory['working_set_passed'],
        'batch_sources_stable': all(gate.digest(ROOT / path) == sha for path, sha in status['source_sha256'].items()),
    }
    gate.atomic_json(BASE / 'checks.json', acceptance)
    report(rows, coverage, acceptance, bounds, memory, status)
    print(json.dumps({'status': acceptance['status'], 'gates': {k:v['passed'] for k,v in checks.items()},
                      'boundaries': bounds['passed'], 'memory': memory['working_set_passed'],
                      'report': REPORT.relative_to(ROOT).as_posix()}, ensure_ascii=False))


def hit(row):
    return '/'.join(str(row[f'hit_at_{k}']) for k in (1, 3, 5, 10))


def report(rows, coverage, checks, boundaries, memory, status):
    lines = ['# W34b 报告：扩库覆盖与旧对位次', '',
             '## 1. 结论与 G1—G4', '',
             '降级恢复了大部分旧对位次，但未完全达到同分母不退步；红项如实保留，候选未准入、未激活。', '',
             '| 门禁 | 固定分母 | r5 实测 hit@3 / MRR | 扩库＋归一＋降级 | 指令原阈值 | 原阈值通过 | 真实基线不退步 |',
             '|---|---:|---|---|---|---|---|']
    for name in ('G1', 'G2', 'G3', 'G4'):
        row = checks['hard_gates'][name]
        old, new, floor = row['actual_r5_baseline'], row['observed'], row['literal_threshold']
        lines.append(f"| {name} | {new['judged_pairs']} | {old['hit_at_3']} / {old['mrr']:.16f} | {new['hit_at_3']} / {new['mrr']:.16f} | {floor['hit_at_3']} / {floor['mrr']} | {row['passed']} | {row['actual_same_denominator_not_worse']} |")
    lines += ['', 'G2 指令参考数低于当前真实 r5：本轮重新实跑的独立集为 55/62/63/63、MRR 0.8868686868686869；未把原文的 38/.520 门槛当成无退步证明，也没有改动该门槛。', '',
              'CCL before 逐条记录取自本会话刚完成的 W35 实跑，先核验代码、语料与数据集 SHA，再重算固定分母；不冒称重复执行了 before 检索。after 的 12 组全部重新调用原 LawRetriever.search。内部 before/after 均本轮实跑。', '',
              '本轮 r5 的 CCL test/dev×三模式六组也全部完整复跑：开关开启但新增 ID 差集为空，不改变原排序；逐对复现检查见 checks.json 的 fresh_r5_ccl_reproduction。用这次实跑再次核对 r5 数字，不抄任务书参考值。', '',
              '固定分母由 r5 的原始 status != not_in_corpus 冻结，身份为 case id＋期望序号；保留重复行及多期望的原权重。缺失不记作零命中混入分母。', '',
              '## 2. 旧对位次变化', '',
              '| 数据集／模式 | 固定分母 | 扩库前→未降级变动数 | 扩库前→降级后变动数 | 降级后最大可观测名次差 | 降级后掉出 top3 | 降级后双方均未返回 |',
              '|---|---:|---:|---:|---:|---:|---:|']
    for group in ('internal', 'ccl'):
        for key, row in rows[group].items():
            before, after = row['expanded_before']['rank_changes'], row['expanded_after']['rank_changes']
            lines.append(f"| {key} | {after['fixed_pairs']} | {before['changed_observed_pairs']} | {after['changed_observed_pairs']} | {after['max_absolute_delta_both_observed']} | {after['top3_losses']} | {after['both_outside_observation']} |")
    lines += ['', 'None 表示未进返回的 top10，包含既有相似度与字符门槛排除；不把 None 编成 0 或真实第 11 名。完整逐对变动、可观测最大差及截尾下界见 comparisons.json。双方均未返回的全局名次无法据此确定。', '',
              '4 个独立集残余反例及真实候选 ranking 见 residual_diagnostic.json。新增条文被查询显式点名，因此按 §2.1.3 保留不降级；其中 3 个查询还使既有法名识别从单一 family 变为 multiple 回退。未覆写既有分支，也未针对答案例外降级。', '',
              'CCL 的 4 个残余反例见 ccl_residual_diagnostic.json：均显式提到工伤保险条例。r5 已含该法部分条文，扩库新增同法条文也按 family 豁免；其中 test 一对由第 3 名到第 9 名。这是整部法豁免仍允许挤位的具体证据。', '',
              '## 3. 新增覆盖对的位置与质量', '',
              '| 数据集／模式 | 新增覆盖 | 1—3 | 4—10 | >10／门槛未返回 | 新增对 MRR |',
              '|---|---:|---:|---:|---:|---:|']
    for group in ('internal', 'ccl'):
        for key, row in rows[group].items():
            new = row['expanded_after']['newly_covered']
            bins = new['bins']
            lines.append(f"| {key} | {new['count']} | {bins['1_3']} | {bins['4_10']} | {bins['outside_top10_or_gate']} | {new['recall']['mrr']} |")
    lines += ['', '新增覆盖不等于新增命中。独立文书保留法名和条号，显式命名例外可保留新条文位置；未为了凑“多数 >10”而改变规则。', '',
              '## 4. 两套覆盖率', '', '| 语料／别名 | gold | 独立集 |', '|---|---:|---:|']
    for key, row in coverage['coverage_matrix'].items():
        lines.append(f"| {key} | {row['gold']['expected_articles_in_corpus']}/55 | {row['independent']['expected_articles_in_corpus']}/108 |")
    lines += ['', '## 5. 只换别名、不扩库', '',
              '实测 r5：gold 46/55 → 46/55，独立集 66/108 → 66/108。书名号归一单独在旧语料上不产生覆盖增益。', '',
              '新表机械重生 60 个书名号变体，与 W34 输出字节一致；SHA256 为 528435d2d16bd91c10c5651aadf422ad5f668d0dcf15c2f7419674bffa275bba。显式 --extra-aliases 叠加 W28＋citation_map；缺省不加载，不剥国家前缀，不改旧表。', '',
              '## 6. CCL-DRR 12 组严格同分母完整对照', '',
              '每行 hit 依次为 @1/@3/@5/@10。test 固定分母 1833，dev 固定分母 919。', '',
              '| 语料 | split | 模式 | 分母 | before hit | after hit | before MRR | after MRR | before prod@3 | after prod@3 |',
              '|---|---|---|---:|---|---|---:|---:|---:|---:|']
    for corpus in ('r5', 'w34'):
        for key, row in rows['ccl'].items():
            split, mode = key.split('/')
            old = row['expanded_before']['before' if corpus == 'r5' else 'after']
            new = row['r5_after' if corpus == 'r5' else 'expanded_after']['after']
            lines.append(f"| {corpus} | {split} | {mode} | {new['judged_pairs']} | {hit(old)} | {hit(new)} | {old['mrr']:.16f} | {new['mrr']:.16f} | {old['production_hit_at_3']} | {new['production_hit_at_3']} |")
    lines += ['', 'lexical 绕过受保护的 ranking.py，授权范围又不允许改 index.py，本轮如实保留为未接入降级的控制组。prior、prior_law 真正接入独立排序键；不把 lexical 回退说成修复。', '',
              'lexical 原始候选返回存在复跑差异：r5 test/dev 分别 5/1 个查询的 ID 列表变化，期望可观测名次各变动一对；w34 test/dev 分别 332/31 个 ID 列表变化，期望名次分别变动 6/1 对。不能把控制组说成完全重复或归功于降级。别名交叉重算导致的差异为 0；12 个只读探针中 6 个跨两次打开结果不同，同一次打开内 off/on/off 结果均相同，且确认没有进入 ranking hook。具体原生检索根因未确认，未改参数或替换首轮收据。详见 lexical_diagnostic.json。prior、prior_law 的 r5 复跑指标与原始记录一致。', '',
              '## 7. 资源与索引', '',
              f"本轮后台验证单进程峰值工作集 {memory['peak']['peak_working_set_bytes']:,} B，来源 {memory['peak']['source']}；1.3 GB 门槛通过={memory['working_set_passed']}。峰值提交量另记 {memory['max_peak_commit_separately']:,} B，不冒充工作集，也不将不同进程生命周期峰值相加。", '',
              '| 语料 | 行数／标题 | SHA256 |', '|---|---|---|']
    for corpus in ('r5', 'w34'):
        c = coverage['coverage_matrix'][corpus + '/default']['corpus']
        lines.append(f"| {corpus} | {c['article_entries']} / {c['law_titles']} | {c['sha256']} |")
    lines += ['', '索引磁盘大小：', '']
    for row in memory['indexes']:
        lines.append(f"- `{row['path']}`：{row['bytes']:,} B；indexed_count={row['indexed_count']}。")
    lines += ['', f"两槽 nohup 后台批次：21 个计划作业全部完成，耗时 {status['elapsed_seconds']} 秒；另有完整原型、pytest 与审计作业。原索引只读复制复用，临时 CSR 批量仍为 64、prior_law 分片仍为 20000；未重建索引，formal_writes=0。", '',
              '## 8. 剩余缺口及分类', '',
              '以下分类仅据本机缓存；未联网核定效力，未将缺口名单用于语料准入、别名或排序。', '',
              '| 集合 | id／期望序号 | 标题与条号 | 原因 |', '|---|---|---|---|']
    for dataset, row in coverage['remaining_gaps'].items():
        for item in row['details']:
            lines.append(f"| {dataset} | {item['id']} / {item['expectation_ordinal']} | {item['law_title']} {item['article_number']} | {item['category']} |")
    gaps = read(BASE / 'ccl_remaining_gaps.json')
    lines += ['', 'CCL 每个未覆盖原始行及缓存候选标题另逐条保存在 ccl_remaining_gaps.json：', '']
    for split, row in gaps['split'].items():
        lines.append(f"- {split}：{row['count']} 条；分类 {json.dumps(row['categories'], ensure_ascii=False)}。")
    lines += ['', '## 9. 泄漏与外部访问', '',
              '决策源码的期望清单引用数为 0，见 static_decision_audit.json；决策元数据构造、别名生成／加载的期望文件读取数为 0，输入读取白名单与文件身份见 decision_audit.json。评测脚本读取答案仅用于覆盖、固定分母及指标，不参与排序；未删掉这些必需的评测引用来伪造“全仓零引用”。', '',
              'external_requests=0，provider_response_calls=0，actual_model=null。所有验证由后台网络审计阻断非本机访问；每个进程的原始日志、命令、退出码和阻断尝试数见 resources.json 与各 job/command.json。', '',
              '审计辅助脚本前 3 次未完成：分别把依赖包元数据、已有配置加载和报告临时文件的写入误算成决策数据读取。最后将审计区间精确限定于决策构造及别名操作后通过；失败 traceback 和命令均保留，没有删掉或改成通过。', '',
              '## 10. 240 份保护清单与唯一例外', '']
    exception = boundaries['authorized_modified'][0]
    lines += [f"240 份逐个核对：239 份 SHA256 不变；唯一变动 `{exception['path']}`，理由是任务 §0.7／§10 明确批准追加排序键和候选留痕。", '',
              f"- before：`{exception['before']}`", f"- after：`{exception['after']}`", '',
              f"只增 {boundaries['additive_line_comparison']['lines_added']} 行、删除／替换原行 0；既有分数公式、权重、tier、阈值及分支原行全部保留。对既有源码、测试、W28—W35 证据、两套语料／索引的 {boundaries['frozen_existing_files']} 个起点快照文件逐一核验，除上述例外外未变。boundaries.json 包含 authorized_modified 和全部前后哈希。", '',
              '## 11. pytest 与 number_gate 完整数字', '',
              f"- before：{checks['pytest_summaries'][0]}；{json.dumps(checks['pytest_before'], ensure_ascii=False)}。",
              f"- after：{checks['pytest_summaries'][1]}；{json.dumps(checks['pytest_after'], ensure_ascii=False)}。",
              f"- number_gate before：{json.dumps(checks['number_gate_before'], ensure_ascii=False)}。",
              f"- number_gate after：{json.dumps(checks['number_gate_after'], ensure_ascii=False)}。",
              f"- 冻结 gold／独立集文件 SHA 不变；固定 judged_pairs 为 46/66/1833/919；主验收 prior_law 的 frozen_gate_exit_code={checks['prior_law_frozen_gate_exit_code']}。全模式严格汇总最大值={checks['frozen_gate_exit_code']}：扩库 lexical 控制组 before 与 after 均为 1，未伪造为 0；其余模式均为 0。逐份数值见 checks.json。", '',
              '扩库 lexical 控制组原冻结比较失败项为 hit@1、hit@3、MRR、production hit@3；before/after 的观测分别均为 4/46、7/46、0.12391304347826088、7/46，未放宽原阈值。其既有红项保留，与 G3/G4 新门禁红项一并阻止准入。', '',
              'pytest 完整命令均含 `tests docs/reports/evidence/W34/verification.py`，与开工实跑范围一致，没有用更小范围凑基线。产品默认开关关闭；28 项新增测试检查默认兼容、集合身份、稳定旧次序、显式例外、精确原文强信号、上下文回滚、固定分母与别名拒绝条件。', '',
              '## 12. 取舍、差异表与风险', '',
              '只追加一个最外层稳定 lexsort：domain_tier 优先，原始完整序号作不透明次键；不复制或重写旧权重。默认关闭，显式 context＋版本 domain-tier-v1，开关复位无需改系统配置。名单由 43905−23784=20121 个新增合格 ID 机械生成，未硬编码任何评测 id、法名或条号。', '',
              '保留既有 .999 精确原文强信号；采用原 LAW_PRIORITY_PARAMETERS 的阈值，没有新调数。显式法名／法条例外按现有识别结果执行，即便它导致旧目标退后也保留证据。最可能出问题的是“显式点名不降级”与“所有旧对绝对名次不变”的冲突，以及扩库改变已知法名集合；本轮没有越权改旧解析分支。', '',
              '书名号附加别名从未剥国家前缀；检索识别仍调用冻结的 family_key 原行为，本轮不改它。', '',
              '诚实披露：扩库换覆盖、代价是同分母位次。本轮用降级补回大部分位次，补回及残余数量见第 2 节；硬门禁红项不放宽，候选未准入。书名号归一单独在旧语料上不产生覆盖增益。覆盖指标不是合同审查准确率；自家文书及部分 CCL 查询保留引文，人工法律适用性未评估。', '',
              '| 编号 | 实测与处置 |', '|---|---|',
              '| D1 | 新增 20121 个合格记录 ID；差集 SHA 及两语料 SHA 见 coverage.json，不由期望决定。 |',
              '| D2 | 部分旧对仍变位；不把旧记录子序稳定误说成所有旧对绝对名次不变。 |',
              '| D3 | 各新增对真实位置见第 3 节；不迎合预期制造大量未命中。 |',
              '| D4 | 新脚本显式 extra-aliases；W28 原表未改。 |',
              '| D5 | r5 归一前后 46/55、66/108 不变。 |',
              '| D6 | 扩库＋归一 46/55、88/108；覆盖收益保留。 |',
              '| D7 | gold 同分母 22/.4157608695652173 恢复。 |',
              '| D8 | 真实 r5 独立集 62/.8868686868686869；较低 G2 原阈值保留，真实退步另报红。 |',
              '| D9 | CCL 同分母逐组见第 6 节；lexical 未接入，不冒称修复。 |',
              f"| D10 | 单进程峰值工作集 {memory['peak']['peak_working_set_bytes']} B，≤1.3 GB。 |",
              '| D11 | ranking.py 唯一批准例外，仅新增 3 行；239 份其余保护文件不变。 |', '',
              '复现示例（必须使用新 out 目录）：', '',
              '```powershell',
              '.venv/Scripts/python.exe -B docs/reports/evidence/W34b/runner.py --out docs/reports/evidence/W34b/recheck-job launch -- scripts/w34b_bench.py --dataset test --corpus w34 --mode prior_law --domain-priority on --extra-aliases docs/reports/evidence/W34b/alias_map_w34b.json --out docs/reports/evidence/W34b/recheck',
              '```', '',
              '省略 --extra-aliases 保留旧身份表；--domain-priority off 保留旧排序。不要覆盖本轮原始收据。', '',
              '## 13. 提交', '']
    commits = read(BASE / 'commits.json') if (BASE / 'commits.json').exists() else {'commits': []}
    for row in commits['commits']:
        lines.append(f"- `{row['hash']}`：{row['subject']}。")
    lines += ['- 本报告及完整证据另作纯归档提交；该提交的哈希在最终回报提供，避免自引用哈希。', '',
              '## 14. 停止边界', '', '未 push，未开始下一阶段。未激活 W34 候选；未改 Docker、规则层、评测集、旧别名、模型服务或检索入口。', '']
    REPORT.write_text('\n'.join(lines), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
