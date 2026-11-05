"""Build/verify cited thesis materials from committed evidence, without product work."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = Path('docs/reports/evidence/W9')
REPORT = Path('docs/reports/W11_说明书素材包.md')
BENCH = EVIDENCE / 'W10_latest_bench_20261105/degraded_scan.json'
A = EVIDENCE / 'W11_A_scans_20261105/scan_manifest.json'
B = EVIDENCE / 'W11_B_D02_20261105/counterexamples.json'
C = EVIDENCE / 'W11_C_standard_terms_20261105/evaluation.json'
D = EVIDENCE / 'W11_D_CPU_20261105/cpu_validation.json'
DA = EVIDENCE / 'W11_D_CPU_20261105/analysis.json'
SOURCE = EVIDENCE / 'final-audit-v2/source_numbers.json'


def json_locations(text):
    """Locate JSON-pointer value tokens, distinguishing repeated keys/values."""
    decoder = json.JSONDecoder(); positions = {}
    def ws(i):
        while i < len(text) and text[i].isspace(): i += 1
        return i
    def scan(i, pointer):
        i = ws(i); positions[pointer] = text.count('\n', 0, i) + 1
        if text[i] == '{':
            i = ws(i + 1)
            while text[i] != '}':
                key, i = decoder.raw_decode(text, i); i = ws(i)
                if text[i] != ':': raise ValueError('Expected JSON colon')
                segment = key.replace('~', '~0').replace('/', '~1')
                i = ws(scan(i + 1, pointer + '/' + segment))
                if text[i] == '}': break
                if text[i] != ',': raise ValueError('Expected JSON comma')
                i = ws(i + 1)
            return i + 1
        if text[i] == '[':
            i = ws(i + 1); n = 0
            while text[i] != ']':
                i = ws(scan(i, pointer + '/' + str(n))); n += 1
                if text[i] == ']': break
                if text[i] != ',': raise ValueError('Expected JSON comma')
                i = ws(i + 1)
            return i + 1
        return decoder.raw_decode(text, i)[1]
    if ws(scan(0, '')) != len(text): raise ValueError('Extra JSON data')
    return positions


def pointer_value(data, pointer):
    if not pointer: return data
    if not pointer.startswith('/'): raise ValueError('JSON pointer must start with /')
    for segment in pointer[1:].split('/'):
        key = segment.replace('~1', '/').replace('~0', '~')
        data = data[int(key)] if isinstance(data, list) else data[key]
    return data


def transformed(value, operation):
    if operation == 'identity': return value
    if operation == 'length': return len(value)
    if operation == 'prefix12': return value[:12]
    if operation == 'all_gates': return 'PASS' if value and all(value.values()) else 'FAIL'
    raise ValueError('Unsupported evidence operation: ' + operation)


def rendered(value, spec):
    if spec == 'raw':
        return str(value) if not isinstance(value, bool) else str(value).lower()
    if spec not in ('.6f', '.4%', '.6%'): raise ValueError('Unsupported numeric display')
    return format(value, spec)


def unbound_numbers(markdown):
    text = re.sub(r'<span data-fact="[^"]+">[^<]*</span>', '', markdown)
    text = re.sub(r'```[\s\S]*?```|`[^`]*`|\[[^\]]*\]\([^)]*\)', '', text)
    # Filenames, code, URLs, W-stage names and chapter numbering are identifiers,
    # not measurements. Quantitative Arabic literals in prose must use a fact span.
    return re.findall(r'(?<![A-Za-z0-9_])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?![A-Za-z0-9_])', text)


def parse_pytest(text):
    matches = re.findall(r'(?m)^([^\n]*?\b(\d+) passed[^\n]*?\bin ([\d.]+)s[^\n]*)$', text)
    if not matches: raise ValueError('No completed pytest summary')
    tail, passed, seconds = matches[-1]
    if re.search(r'\b(?:failed|error|errors|skipped|deselected|xfailed|xpassed)\b', tail):
        raise ValueError('Full-run summary contains incomplete/failing outcomes: ' + tail)
    subs = re.search(r'(\d+) subtests passed', tail)
    return dict(tail=tail, passed=int(passed), subtests=int(subs.group(1)) if subs else 0,
                failed=0, seconds=float(seconds))


def validate_pytest_receipt(root, path):
    result = json.loads((root / path).read_text('utf-8'))
    log = root / result['log_path']; blob = log.read_bytes()
    if result['exit_code'] != 0 or hashlib.sha256(blob).hexdigest() != result['log_sha256']:
        raise ValueError('Full-run exit code or raw log hash mismatch')
    if not result.get('source_hashes_unchanged') or not result.get('product_source_unchanged_from_W10_baseline'):
        raise ValueError('Full run is not bound to an unchanged source snapshot')
    hashes = result.get('working_tree_source_hashes') or {}
    if not hashes: raise ValueError('No source snapshot hashes')
    for name, digest in hashes.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest() != digest:
            raise ValueError('Source changed since full run: ' + name)
    observed = parse_pytest(blob.decode('utf-8'))
    for key, value in observed.items():
        if result[key] != value: raise ValueError('Full-run receipt mismatch: ' + key)
    if observed['passed'] < 584 or observed['subtests'] < 257:
        raise ValueError('Full-run count below unchanged W10 baseline')
    return result


def verify(registry_path, root=ROOT):
    registry = json.loads((root / registry_path).read_text('utf-8'))
    markdown = (root / registry['report']).read_text('utf-8'); errors = []; cache = {}
    seen = set()
    for fact in registry['facts']:
        try:
            if fact['id'] in seen: raise ValueError('Duplicate metric id')
            seen.add(fact['id']); path = root / fact['source']
            if fact['source'] not in cache:
                blob = path.read_bytes(); text = blob.decode('utf-8')
                cache[fact['source']] = (hashlib.sha256(blob).hexdigest(), json.loads(text), json_locations(text))
            digest, data, locations = cache[fact['source']]
            value = transformed(pointer_value(data, fact['pointer']), fact['operation'])
            if digest != fact['sha256']: raise ValueError('Source bytes changed')
            if type(value) is not type(fact['value']) or value != fact['value']: raise ValueError('Source value mismatch')
            if locations[fact['pointer']] != fact['line']: raise ValueError('Wrong source line')
            display = rendered(value, fact['format'])
            if display != fact['display']: raise ValueError('Wrong displayed value')
            marker = '<span data-fact="' + fact['id'] + '">' + display + '</span>'
            if markdown.count(marker) != 1: raise ValueError('Missing/duplicated/altered report value')
        except (ValueError, KeyError, IndexError, TypeError, OSError) as error:
            errors.append({'id': fact['id'], 'error': str(error)})
    declared = re.findall(r'<span data-fact="([^"]+)">', markdown)
    if set(declared) != seen or len(declared) != len(seen): errors.append({'error': 'Unknown or repeated report fact markers'})
    with (root / registry['csv']).open(encoding='utf-8', newline='') as stream:
        csv_rows = list(csv.DictReader(stream))
    expected = [{k: str(f[k]) for k in ('id', 'value', 'display', 'unit', 'source', 'pointer', 'line', 'sha256')} for f in registry['facts']]
    if csv_rows != expected: errors.append({'error': 'Chart/index CSV differs from verified facts'})
    unbound = unbound_numbers(markdown)
    if unbound: errors.append({'error': 'Uncited numeric literals', 'values': unbound})
    validate_pytest_receipt(root, registry['full_pytest_result'])
    return {'metric_count': len(seen), 'source_file_count': len(cache), 'errors': errors,
            'uncited_numeric_literals': unbound, 'ok': not errors,
            'scope': 'All experimental Arabic numbers in this material report; identifiers/chapter numbering/code excluded. Source SHA, JSON pointer, token line, exact value, formatting and chart CSV verified.'}


def build(label, full_result):
    validate_pytest_receipt(ROOT, full_result)
    out = EVIDENCE / label
    if (ROOT / out).exists() or (ROOT / REPORT).exists(): raise ValueError('Refusing to overwrite existing material evidence/report')
    (ROOT / out).mkdir(); facts = []; documents = {}
    historical = Path('docs/reports/evidence/W9/W10_latest_full_20261105/pytest.txt')
    blob = (ROOT / historical).read_bytes()
    baseline = dict(parse_pytest(blob.decode('utf-8')), log_path=historical.as_posix(),
                    log_sha256=hashlib.sha256(blob).hexdigest(), meaning='Historical W10 completed summary; W11 did not observe its original exit code')
    (ROOT/out/'baseline_pytest.json').write_bytes((json.dumps(baseline,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    def add(identifier, source, pointer, unit='', spec='raw', operation='identity'):
        source = Path(source).as_posix()
        if source not in documents:
            blob = (ROOT / source).read_bytes(); text = blob.decode('utf-8')
            documents[source] = (hashlib.sha256(blob).hexdigest(), json.loads(text), json_locations(text))
        digest, data, locations = documents[source]
        value = transformed(pointer_value(data, pointer), operation)
        fact = dict(id=identifier, source=source, pointer=pointer, line=locations[pointer], sha256=digest,
                    value=value, operation=operation, format=spec, display=rendered(value, spec), unit=unit)
        facts.append(fact)
        return '<span data-fact="' + identifier + '">' + fact['display'] + '</span>'
    def table(rows):
        return '\n'.join('| ' + ' | '.join(row) + ' |' for row in rows)
    lines = ['# W11 毕业设计说明书素材包', '',
             '本包是可引用数据和写作材料，不替代说明书，也不宣布项目全部通过。日期以本机用户时区`2026-11-05`为准。OCR数据复用W10原生实跑，本轮未改产品代码、未重新运行OCR bench；新完成的是扫描来源核验、数学反例、受控版本评测和CPU重复审查。', '',
             '每个实验数值带data-fact标识；`numeric_facts.csv`同时是可重画的长格式数据和证据索引，含来源文件、JSON pointer、准确行号、源SHA。`metric_registry.json`保存未四舍五入的数值；展示值只按声明精度格式化。`scripts/w11_materials.py --verify`逐项核验数值、字节、行号、文档及CSV；本报告不包含未经绑定的实验数值。', '',
             '## OCR退化对照（历史实测）', '',
             '冻结源码`cd7a4d8de006d6653539a63b5bbff52c91ab2913`，来源`' + BENCH.as_posix() + '`。样本是公开文字层PDF的受控合成退化，不能称真实扫描准确率。变体数：' + add('bench.count', BENCH, '/variants', '项', operation='length') + '。raw CER保留标点、忽略空白，以百分数为单位，值越低越好。', '',
             '| 变体 | raw CER% | 图像SHA前缀 | OCR秒 | 规则秒 | 原有gates |', '| --- | ---: | --- | ---: | ---: | --- |']
    bench = documents[BENCH.as_posix()][1]
    for i, row in enumerate(bench['variants']):
        name = row['variant']; prefix = '/variants/' + str(i)
        cells = ['`' + name + '`', add('bench.'+name+'.cer', BENCH, prefix+'/cer', '%', '.6f'),
                 add('bench.'+name+'.sha12', BENCH, prefix+'/image_sha256', 'SHA12', operation='prefix12'),
                 add('bench.'+name+'.ocr_seconds', BENCH, prefix+'/seconds', '秒', '.6f'),
                 add('bench.'+name+'.rule_seconds', BENCH, prefix+'/rule_seconds', '秒', '.6f'),
                 add('bench.'+name+'.gates', BENCH, prefix+'/gates', operation='all_gates')]
        lines.append('| ' + ' | '.join(cells) + ' |')
    lines += ['', '灰度是L编码；旋转估计与已知角度控制的输入不同，不能直接作为纠偏算法优劣的配对证据。既有门槛保持，不据本轮任务书较松口径降级。gates是原始记录的逐项布尔值汇总，不是新跑的判断。', '',
              '## 延迟与索引元数据', '', '| 项目 | 实测 | 范围 |', '| --- | ---: | --- |']
    for key, pointer, meaning in [
        ('startup.base','/startup/process_start_to_base_ready_seconds','新子进程基础ready秒'),
        ('startup.table','/startup/table/init_seconds','表格追加初始化秒'),
        ('startup.full','/startup/process_start_to_full_ready_seconds','新子进程完整ready秒'),
        ('startup.wait','/wall_to_ready_seconds','外层等待秒')]:
        lines.append('| '+key+' | '+add(key, BENCH, pointer, '秒', '.6f')+' | '+meaning+' |')
    for key, source, pointer, meaning in [
        ('index.count', D, '/validation_snapshot/indexed_count', '按当日过滤的验证集合条数；非全量法规均有效'),
        ('index.files', D, '/validation_snapshot/source_integrity_before/files', '验证快照文件数'),
        ('index.bytes', D, '/validation_snapshot/source_integrity_before/bytes', '验证快照字节'),
        ('laws.source_lines', SOURCE, '/laws_source_lines', '历史法规源行数，非当前索引条数'),
        ('laws.titles', SOURCE, '/law_titles_in_source', '历史源中不同标题数，非均现行'),
        ('laws.metadata', SOURCE, '/law_metadata_records', '不同元数据law_id数，非均现行')]:
        lines.append('| '+key+' | '+add(key, source, pointer)+' | '+meaning+' |')
    lines += ['', '日期/过滤元数据：验证快照建于`2026-11-01`，查询按`2026-11-05`过滤；源树SHA`f6e59ff612a312ec8980c4457b0f7aef54268c927c20dacbbee8b335af2818cc`前后相同，查询副本已清理，没有全量构建。向量配置与候选过滤定义见`src/rag/index.py`，法规候选不等于确认法律适用。', '',
              '## 新增证据与仍欠事实', '', '| 项目 | 实测 | 解释 |', '| --- | ---: | --- |']
    entries = [
        ('scan.files', A, '/publicly_disclosed_contract_files', '官方公开合同影像份数'),
        ('scan.pages', A, '/image_only_pages', '双引擎逐页无文字层'),
        ('scan.authenticated', A, '/independently_authenticated_transactions', '独立验真交易份数；公开称已签不等于独立验真'),
        ('scan.open_licenses', A, '/open_redistribution_licenses_confirmed', '确认开放再分发许可数；原件仅本机ignored'),
        ('scan.human_pages', A, '/human_annotated_pages', '人工金标准页数；现有页标注是AI草稿'),
        ('D02.family', B, '/bounded_family_size', '数学有界族；不是语料样本'),
        ('D02.counterexamples', B, '/bounded_count_counterexamples', '守卫接受但次数不守恒；结论已给反例'),
        ('diff.pairs', C, '/pair_count', '同一公开合同受控修订组数'),
        ('diff.edits', C, '/metrics/gold_events', '独立编辑台账原子事件数'),
        ('diff.precision', C, '/metrics/precision', '行级precision', '.4%'),
        ('diff.recall', C, '/metrics/recall', '行级recall', '.4%'),
        ('diff.fpr', C, '/metrics/false_positive_rate', 'FP/(FP+TN)', '.6%'),
        ('diff.accuracy', C, '/metrics/localization_accuracy', '大量未修改行抬高accuracy，不能单独宣传', '.4%'),
        ('diff.event_recall', C, '/metrics/strict_event_recall', '严格事件召回', '.4%'),
        ('diff.human_pairs', C, '/human_reviewed_pairs', '人工已复核组数；台账不是人工金标准'),
        ('cpu.accepted', D, '/summary/accepted', 'CPU成功重复服务审查'),
        ('cpu.rejected', D, '/summary/rejected', '同实例审查锁拒绝，非审查失败结果'),
        ('cpu.equal', D, '/summary/identical_accepted', '成功重复审查与独立基线一致'),
        ('cpu.fields_equal', DA, '/accepted_equal_field_comparisons', '既有比较器字段相等项数'),
        ('cpu.peak_working_set', DA, '/os_lifetime_peak_working_set_bytes', 'Windows生命周期工作集峰值字节'),
        ('cpu.sampled_threads', DA, '/observed_max_threads', '采样线程最大值；不是硬上限'),
        ('cpu.sample_gap', DA, '/actual_max_sample_start_gap_seconds', '实际最大采样起点间隔秒', '.6f'),
        ('cpu.replay_equal', DA, '/stepwise_equal_fields', '附加单步回放相同字段数'),
        ('cpu.replay_total', DA, '/stepwise_total_fields', '附加单步回放总字段；报告采购类型丢失')]
    for identifier, source, pointer, meaning, *spec in entries:
        lines.append('| '+identifier+' | '+add(identifier, source, pointer, spec=spec[0] if spec else 'raw')+' | '+meaning+' |')
    lines += ['', '**缺口必须保留**：真实扫描OCR准确率未评测；独立交易验真、开放许可、人工页标注及人工差异复核均缺；D02一般命题已给反例。多GPU未验证，无进程RSS/线程硬限制证明；CPU探针因附加回放type遗漏退出非零，不能称全通过。详见各W11专题报告。', '',
              '## 回归', '', '| 范围 | passed | subtests | failed | 秒 |', '| --- | ---: | ---: | ---: | ---: |']
    for name, path in [('W10历史', out/'baseline_pytest.json'), ('W11本轮', full_result)]:
        values = [name] + [add('pytest.'+name+'.'+k, path, '/'+k, spec='.6f' if k=='seconds' else 'raw') for k in ('passed','subtests','failed','seconds')]
        lines.append('| '+' | '.join(values)+' |')
    lines += ['', '本轮日志、退出码及源代码文件哈希在完整回归证据目录。绿色回归不代表公开扫描准确率、人工标注完成或附加CPU回放一致；这些是不同验收范围。', '',
              '## 可重画图表与流程源', '',
              '- 延迟堆叠柱状图：CSV筛选startup.base与startup.table，表示基础ready和表格追加；full/wait是累计端点，勿再堆叠重复相加。未清操作系统缓存，不能称绝对冷机。',
              '- 单页柱状图：筛选bench.*.ocr_seconds和bench.*.rule_seconds，OCR与规则分别画；只代表已测两段，不声称含所有调度/渲染总时长。',
              '- CER对照表/点图：筛选bench.*.cer，百分数原值直接绘制，SHA前缀可追踪原始输入。',
              '- 版本定位图：同图并列precision、recall、fpr和严格事件召回；注明受控台账与人工复核待完成。', '',
              '真实rule_based图按顺序运行，下面不伪画为多个LLM并行。图源可直接保存为Mermaid文本：', '',
              '```mermaid', 'flowchart TD', '  U[受控文件输入与页数字数检查] --> P{文字层可用}',
              '  P -->|是| T[文字解析]', '  P -->|否| O[本机离线OCR与表格/版面核对]',
              '  O --> T', '  T --> S[supervisor 场景识别]', '  S --> X[clause_extractor 条款抽取]',
              '  X --> C[compliance_checker 规则与法规候选]', '  I[当日验证索引副本] --> C',
              '  C --> A[aggregate 覆盖与风险汇总]', '  A --> R[report_generator 报告]',
              '  R --> F[finalize 故障兜底]', '  F --> V[服务层候选筛选]',
              '  V --> L{LLM授权可用且有预算时间}', '  L -->|是| H[辅助建议 待人工确认]',
              '  L -->|否| B[保留真实离线规则结果]', '  H --> Z[保存审查报告与受控持久化]',
              '  B --> Z', '```', '',
              '流程依据`src/agents/supervisor.py::build_graph`、`src/services/review.py::review_bytes`；本轮CPU只运行rule_based，不代表LLM成功路径实测。', '',
              '## 六环节章节建议', '',
              '官方定版主要内容为五个编号，最后一项“系统设计与测试”在此拆成系统设计、测试部署两个写作环节；六环节是章节映射，不改写官方原文。', '',
              '| 环节 | 建议材料 | 不应越界的表述 |', '| --- | --- | --- |',
              '| 需求调研 | 合同场景、用户与合规工作流；官方题目与原始总任务书 | 用户角色和法律结论不能臆造 |',
              '| 技术选型 | LangGraph状态图、difflib、RAG、Gradio与本机部署理由 | 选型不等于功能已验收 |',
              '| 数据准备 | source_numbers、扫描来源/许可清单、受控修订台账 | 区分上游数据、AI草稿和人工标签 |',
              '| 模型开发 | 抽取/校验/报告职责、规则与候选、失败重试和回放 | 本机规则图不描述成多模型训练/多卡并行 |',
              '| 系统设计 | API、持久化、权限、版本、履约和真实顺序流程图 | 图应与实现相符 |',
              '| 测试部署 | 本包表格、完整回归、CPU资源和所有未验证项 | 本机直接部署，不补容器产品，不宣称全部通过 |', '',
              '最高权重来源：官方定版题目`D:/ZM/毕设模板与规范/题目-基于多Agent协作的合同合规审查系统.docx`及原始`TASKS_Codex.md`；已读原件，文件SHA在W11交付报告。源码和历史证据仅作可追踪实测，不将来源页公开等同于开放版权。', '']
    (ROOT / REPORT).write_bytes(('\n'.join(lines)).encode('utf-8'))
    registry = dict(report=REPORT.as_posix(), csv=(out/'numeric_facts.csv').as_posix(),
                    full_pytest_result=full_result.as_posix(), facts=facts)
    (ROOT/out/'metric_registry.json').write_bytes((json.dumps(registry,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    stream=io.StringIO(newline=''); writer=csv.DictWriter(stream,fieldnames=['id','value','display','unit','source','pointer','line','sha256'],lineterminator='\n')
    writer.writeheader()
    for fact in facts: writer.writerow({k:fact[k] for k in writer.fieldnames})
    (ROOT/out/'numeric_facts.csv').write_bytes(stream.getvalue().encode('utf-8'))
    return out/'metric_registry.json'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',action='store_true'); parser.add_argument('--label',default='W11_E_materials_20261105')
    parser.add_argument('--full-result',type=Path,default=EVIDENCE/'W11_final_full_20261105/pytest_result.json')
    parser.add_argument('--verify',type=Path)
    args=parser.parse_args()
    if args.build == bool(args.verify): parser.error('Choose --build or --verify REGISTRY')
    if not args.label.replace('-','').replace('_','').isalnum(): parser.error('Safe new label required')
    if args.build:
        registry=build(args.label,args.full_result)
    else: registry=args.verify
    result=verify(registry)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.build:
        (ROOT/registry.parent/'verification.json').write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    return 0 if result['ok'] else 1


if __name__=='__main__': raise SystemExit(main())
