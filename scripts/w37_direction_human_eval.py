"""Offline human-label import and measurement; never generates human judgments.

CSV role identity comes only from explicit column maps. CCL approximations have
their own output and never enter the human evaluator. Existing W32 inputs and
all supplied CSV files are read only.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.services.direction import OBLIGORS,DIRECTIONS,CONDITIONS,FIELDS

EVIDENCE = ROOT/'docs/reports/evidence/W37'
LABELS = EVIDENCE/'labels'
SAMPLES = ROOT/'docs/reports/evidence/W32/direction_20261113_r3/samples.json'
PAIRED = ROOT/'docs/reports/evidence/W32/retrieved_pairs/paired_inputs.json'
REPLAY = ROOT/'docs/reports/evidence/W32/cache_replay/directions_pass1.json'
CCL = ROOT/'data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main'
R1_MAP = {'obligor':'obligor_r1','direction':'direction_r1','condition':'condition_r1'}
R2_MAP = {'obligor':'obligor_r2','direction':'direction_r2','condition':'condition_r2'}
ADJUDICATED_MAP = {'obligor':'adjudicated_obligor','direction':'adjudicated_direction','condition':'adjudicated_condition'}
HUMAN_MAP = {'obligor':'human_obligor','direction':'human_direction','condition':'human_condition'}
KEY_COLUMNS = ('sample_id','clause_index','candidate_record_id')
DOMAINS = {'obligor':OBLIGORS,'direction':DIRECTIONS,'condition':CONDITIONS}
GROUPS = ('A_blocks','A_sections','B','C','D')
UNCERTAIN = '不确定'
CCL_CONDITION = {'清晰明确无风险':'成立','风险高':'不成立','模糊不清':'不确定'}
CCL_DIRECTION = {'清晰明确无风险':'中性','风险高':'限制','模糊不清':'不确定'}
CCL_ROLE_RISK = {'低':0,'中':1,'高':2}


class InputError(ValueError):
    def __init__(self,message,details=None):
        super().__init__(message)
        self.details = details or []


def digest(raw):
    return sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def read_json(path):
    raw = Path(path).read_bytes()
    return json.loads(raw),{'path':str(path),'bytes':len(raw),'sha256':digest(raw)}


def group(row):
    if row['dataset']=='A':
        try:
            return {'exemption_block':'A_blocks','control_section':'A_sections'}[row['unit']]
        except KeyError as error:
            raise InputError('unknown A unit') from error
    if row['dataset'] not in GROUPS:
        raise InputError('unknown dataset group')
    return row['dataset']


def key_from_row(row):
    ident,number,record = (row.get(name) for name in KEY_COLUMNS)
    if not isinstance(ident,str) or not ident or not isinstance(record,str) or not record:
        raise InputError('missing join identity')
    if not isinstance(number,str) or not number.isascii() or not number.isdecimal():
        raise InputError('clause_index must be a nonnegative decimal integer')
    return ident,int(number),record


def detect_format(columns):
    names = set(columns)
    if len(names)!=len(columns) or not set(KEY_COLUMNS)<=names:
        raise InputError('duplicate columns or missing join columns')
    maps = (R1_MAP,R2_MAP,HUMAN_MAP,ADJUDICATED_MAP)
    for mapping in maps:
        hits = names & set(mapping.values())
        if hits and hits!=set(mapping.values()):
            raise InputError('incomplete explicit label column group',sorted(hits))
    r1,r2,human = (set(mapping.values())<=names for mapping in maps[:3])
    if r1 and r2 and not human:
        return 'combined'
    if r1 and not r2 and not human:
        return 'r1'
    if r2 and not r1 and not human:
        return 'r2'
    if human and not r1 and not r2:
        return 'target'
    raise InputError('unrecognized or ambiguous label columns; filenames are not used')


def read_label_tables(directory):
    tables = []
    for path in sorted(Path(directory).glob('*.csv')):
        raw = path.read_bytes()
        reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
        columns = reader.fieldnames or []
        role = detect_format(columns)
        rows,previous = [],reader.line_num
        for ordinal,row in enumerate(reader,1):
            location = {'file':str(path),'role':role,'csv_record_number':ordinal,
                        'csv_line_start':previous+1,'csv_line_end':reader.line_num}
            previous = reader.line_num
            if None in row or any(value is None for value in row.values()):
                raise InputError('CSV row has a wrong column count',[location])
            try:
                key = key_from_row(row)
            except InputError as error:
                raise InputError(str(error),[{**location,'raw_key':{name:row.get(name) for name in KEY_COLUMNS}}]) from error
            rows.append({'key':key,'values':row,'location':location})
        tables.append({'file':str(path),'role':role,'columns':columns,'rows':rows,'sha256':digest(raw),'bytes':len(raw)})
    if not tables:
        raise InputError('no CSV label files')
    return tables


def index_labels(tables):
    formats = Counter(table['role'] for table in tables)
    combined = formats=={'combined':1}
    separated = formats['r1']==formats['r2']==1 and formats['target']<=1 and not formats['combined'] and len(tables)==2+formats['target']
    if not (combined or separated):
        raise InputError('use one combined file or separate r1/r2 files with an optional target',[dict(formats)])
    indexes = {}
    for table in tables:
        index = {}
        for row in table['rows']:
            if row['key'] in index:
                raise InputError('duplicate label join key',[index[row['key']]['location'],row['location']])
            index[row['key']] = row
        indexes[table['role']] = index
    main = indexes['combined'] if combined else indexes['r1']
    if not main:
        raise InputError('label files contain no annotation rows')
    for role,index in indexes.items():
        if set(index)!=set(main):
            raise InputError('label files cover different join keys',[
                {'role':role,'missing_keys':sorted(set(main)-set(index)),'extra_keys':sorted(set(index)-set(main))}])
    rows = []
    for key in main:
        rows.append({'key':key,'r1':indexes['combined' if combined else 'r1'][key],
                     'r2':indexes['combined' if combined else 'r2'][key],
                     'target':indexes.get('target',{}).get(key) or (indexes['combined'][key] if combined else None),
                     'sources':[index[key] for index in indexes.values()]})
    return rows


def values(row,mapping):
    return {field:((row['values'].get(column) or '').strip() or None) if row else None for field,column in mapping.items()}


def model_index(samples,pairs,replay):
    def by_id(rows,name):
        result = {row['id']:row for row in rows}
        if len(result)!=len(rows):
            raise InputError('duplicate '+name+' sample id')
        return result
    sample_map,pair_map,cases = by_id(samples,'source'),by_id(pairs,'paired'),by_id(replay['cases'],'replay')
    if set(sample_map)!=set(pair_map) or set(sample_map)!=set(cases):
        raise InputError('samples, paired inputs and replay ids differ')
    index,models = defaultdict(list),[]
    for ident,case in cases.items():
        if group(case)!=group(sample_map[ident]) or group(case)!=group(pair_map[ident]):
            raise InputError('sample group differs across inputs',[{'sample_id':ident}])
        findings = pair_map[ident]['review']['rule_result']['compliance_result']['findings']
        for item in case['items']:
            if type(item['clause_index']) is not int or item['clause_index']<0:
                raise InputError('invalid model clause_index')
            if any(item.get(field) not in DOMAINS[field] for field in FIELDS):
                raise InputError('invalid frozen model field',[{'sample_id':ident,'record_id':item.get('record_id')}])
            matching = [finding for finding in findings if finding['clause_index']==item['clause_index']]
            if len(matching)!=1 or sum(candidate['record_id']==item['record_id'] for candidate in matching[0]['candidates'])!=1:
                raise InputError('replay item does not bind uniquely to paired input')
            key = ident,item['clause_index'],item['record_id']
            value = {'key':key,'group':group(case),'item':item,'clause_text':matching[0]['text'],'dataset':case['dataset']}
            index[key].append(value)
            models.append(value)
    return sample_map,index,models


def arbitrate(row):
    r1,r2 = values(row['r1'],R1_MAP),values(row['r2'],R2_MAP)
    manual,human = values(row['target'],ADJUDICATED_MAP),values(row['target'],HUMAN_MAP)
    invalid = []
    for record,mapping in ((row['r1'],R1_MAP),(row['r2'],R2_MAP),(row['target'],ADJUDICATED_MAP),(row['target'],HUMAN_MAP)):
        if record is None:
            continue
        for field,value in values(record,mapping).items():
            if value is not None and value not in DOMAINS[field]:
                invalid.append({**record['location'],'field':field,'column':mapping[field],'value':value,'allowed':list(DOMAINS[field])})
    accepted,status,notes = dict.fromkeys(FIELDS),{},[]
    if invalid:
        status = dict.fromkeys(FIELDS,'invalid')
    else:
        for field in FIELDS:
            a,b = r1[field],r2[field]
            if a is None or b is None:
                status[field] = 'pending_label'
            elif a==b:
                accepted[field],status[field] = a,'agreed'
            elif (a==UNCERTAIN)!=(b==UNCERTAIN):
                accepted[field],status[field] = b if a==UNCERTAIN else a,'resolved_by_uncertain'
                notes.append(field+':[resolved_by_uncertain]')
            elif manual[field] is not None:
                accepted[field],status[field] = manual[field],'manual_adjudication'
            else:
                status[field] = 'needs_manual'
            if accepted[field] is not None and manual[field] is not None and status[field]!='manual_adjudication' and manual[field]!=accepted[field]:
                notes.append(field+':provided adjudication differs; fixed automatic policy retained')
            if human[field] is not None and human[field]!=accepted[field]:
                notes.append(field+':target human_* retained as input, not used to replace the two-rater policy')
    classification = ('invalid' if invalid else 'needs_manual' if 'needs_manual' in status.values()
                      else 'pending_label' if 'pending_label' in status.values() else 'adopted')
    supplied_notes = list(dict.fromkeys(record['values'].get('notes','') for record in row['sources'] if record['values'].get('notes')))
    evidence = (row['target']['values'].get('human_evidence','') or None) if row['target'] else None
    return {'rater_1':r1,'rater_2':r2,'provided_adjudication':manual,'provided_target_human':human,
            'accepted':accepted,'field_status':status,'classification':classification,'invalid_values':invalid,
            'evidence':evidence,'notes':supplied_notes+notes,
            'has_human_input':any(value is not None for labels in (r1,r2,manual,human) for value in labels.values()) or evidence is not None}


def metrics(models,rows):
    fields,agreement,denominators,determinate_disagreements = {},{},{},{}
    for field in FIELDS:
        matrix = {truth:{prediction:0 for prediction in DOMAINS[field]} for truth in DOMAINS[field]}
        judged,correct,both,equal,conflicts = 0,0,0,0,0
        for row in rows:
            if row['classification']=='invalid':
                continue
            a,b = row['rater_1'][field],row['rater_2'][field]
            if a is not None and b is not None:
                both += 1
                equal += a==b
                conflicts += a!=b and a!=UNCERTAIN and b!=UNCERTAIN
            truth = row['accepted'][field]
            if truth is not None:
                prediction = row['model'][field]
                judged += 1
                correct += prediction==truth
                matrix[truth][prediction] += 1
        uncertain = sum(row['item'][field]==UNCERTAIN for row in models)
        total = len(models)
        fields[field] = {'judged_pairs':judged,'correct_pairs':correct,
            'accuracy':correct/judged if judged else None,'accuracy_status':'measured' if judged else 'pending_human_labels',
            'confusion_matrix':matrix,'model_pairs':total,'determinate_count':total-uncertain,'uncertain_count':uncertain,
            'coverage_rate':(total-uncertain)/total if total else None,'uncertain_rate':uncertain/total if total else None}
        agreement[field],denominators[field],determinate_disagreements[field] = equal/both if both else None,both,conflicts
    return {'human_reviewed':sum(any(value is not None for value in row['accepted'].values()) for row in rows),
            'fully_human_reviewed':sum(all(value is not None for value in row['accepted'].values()) for row in rows),
            'fields':fields,'agreement_rate':agreement,'agreement_denominators':denominators,
            'two_determinate_disagreements':determinate_disagreements}


def populate_samples(samples,rows):
    output = deepcopy(samples)
    grouped = defaultdict(list)
    for row in rows:
        if row['classification']!='invalid' and row['has_human_input']:
            grouped[row['key'][0]].append(row)
    for sample in output:
        selected = grouped[sample['id']]
        if not selected:
            continue
        baseline = deepcopy(sample['human_baseline'])
        for field in FIELDS:
            baseline[field] = selected[0]['accepted'][field] if len(selected)==1 else None
        baseline['evidence'] = selected[0]['evidence'] if len(selected)==1 else None
        for key in ('rater_1','rater_2'):
            baseline[key] = [{'clause_index':row['key'][1],'candidate_record_id':row['key'][2],'values':row[key]}
                             for row in selected if any(value is not None for value in row[key].values())] or None
        baseline['adjudication'] = {'items':[{'clause_index':row['key'][1],'candidate_record_id':row['key'][2],
            'accepted':row['accepted'],'field_status':row['field_status'],'evidence':row['evidence'],'notes':row['notes'],
            'provided_adjudication':row['provided_adjudication'],'sources':row['sources']} for row in selected],
            'scalar_field_scope':'one labelled candidate only; multiple candidates remain separate in items'}
        sample['human_baseline'] = baseline
    return output


def evaluate(samples,pairs,replay,tables):
    sample_map,index,models = model_index(samples,pairs,replay)
    merged = index_labels(tables)
    joined,failures = [],[]
    for row in merged:
        matches = index.get(row['key'],[])
        if len(matches)!=1:
            failures.append({'key':row['key'],'matches':len(matches),'sources':[r['location'] for r in row['sources']]})
            continue
        target = matches[0]
        for source in row['sources']:
            context = source['values']
            expected = {'dataset':target['dataset'],'clause_text':target['clause_text'],
                        'law_title':target['item']['law_title'],'article_number':target['item']['article_number']}
            for field,value in expected.items():
                if field in context and context[field]!=value:
                    failures.append({'key':row['key'],'matches':1,'reason':'context_mismatch','field':field,'source':source['location']})
        joined.append({'key':row['key'],'group':target['group'],'model':{field:target['item'][field] for field in FIELDS},
                       'sources':[r['location'] for r in row['sources']],**arbitrate(row)})
    if failures:
        raise InputError('label keys must bind uniquely with matching input context',failures)
    result = metrics(models,joined)
    result.update(version=1,model_pairs=len(models),label_rows=len(merged),sample_count=len(samples),
        groups={name:{'units':sum(group(sample)==name for sample in samples),
                      'label_rows':sum(row['group']==name for row in joined),
                      **metrics([row for row in models if row['group']==name],[row for row in joined if row['group']==name])}
                for name in GROUPS},
        recorded_model_responses=len(replay.get('cache_inventory',{})),provider_response_calls=0,external_requests=0,
        actual_model=replay.get('model'),models_observed=replay.get('models_observed',[]),
        accuracy_unavailable_reason=('人工标注列尚未形成可采纳判定。'+('真实方向模型响应也未录制。' if not replay.get('cache_inventory') else '不能在缺少人工判定时计算准确率。')) if not result['human_reviewed'] else None,
        limits=['Human truth comes only from the two CSV raters and explicit adjudicated_* cells, never model_* or CCL.',
                'Accuracy compares supplied replay items, including fallbacks; it is not provider semantic quality when recorded_model_responses=0.',
                'Field accuracy uses accepted fields; human_reviewed counts rows with at least one accepted field; fully_human_reviewed requires all three.',
                'Invalid values exclude the entire row. Per-field agreement requires both raters to fill that field.',
                'human_* target cells are retained for audit, not used to bypass the specified two-rater arbitration.',
                'coverage_rate uses all replay items; uncertain_rate is its complement, neither is accuracy.'])
    output = populate_samples(samples,joined)
    original_nonhuman = [{k:v for k,v in row.items() if k!='human_baseline'} for row in samples]
    output_nonhuman = [{k:v for k,v in row.items() if k!='human_baseline'} for row in output]
    classifications = Counter(row['classification'] for row in joined)
    report = {'status':'completed','label_rows':len(merged),'unique_matches':len(joined),'unmatched':[],
        'classification_counts':{name:classifications[name] for name in ('pending_label','needs_manual','invalid','adopted')},
        'invalid_values':[value for row in joined for value in row['invalid_values']],
        'needs_manual':[{'key':row['key'],'fields':[field for field in FIELDS if row['field_status'][field]=='needs_manual']}
                        for row in joined if 'needs_manual' in row['field_status'].values()],
        'rows':joined,'sample_other_fields_unchanged':original_nonhuman==output_nonhuman,
        'sample_other_fields_sha256':digest(canonical(original_nonhuman)),
        'all_samples_unchanged_when_no_human_input':output==samples if not any(row['has_human_input'] for row in joined) else None,
        'input_files':[{key:table[key] for key in ('file','role','columns','sha256','bytes')} for table in tables],
        'approximate_labels_used_as_human':False,'provider_response_calls':0,'external_requests':0}
    return output,result,report


def approximate_ccl(path):
    rows,sources = [],[]
    for split in ('train','dev','test'):
        data,source = read_json(Path(path)/(split+'.json'))
        sources.append(source)
        for ordinal,row in enumerate(data,1):
            roles = row.get('analysis') or {}
            levels = {role:(roles.get(role) or {}).get('risk_level') for role in ('甲方','乙方')}
            ranks = {role:CCL_ROLE_RISK.get(value) for role,value in levels.items()}
            owner = UNCERTAIN
            if all(value is not None for value in ranks.values()) and ranks['甲方']!=ranks['乙方']:
                owner = max(ranks,key=ranks.get)
            rows.append({'split':split,'row_number':ordinal,'source_id':row.get('id'),'variation_id':row.get('variation_id'),
                'upstream_label':row.get('label'),'upstream_role_risk':levels,
                'mapped':{'obligor':owner,'direction':CCL_DIRECTION.get(row.get('label'),UNCERTAIN),
                          'condition':CCL_CONDITION.get(row.get('label'),UNCERTAIN)},
                'obligor_reason':'unequal ordered role risks' if owner!=UNCERTAIN else 'equal or unsupported role risk; no role inferred'})
    return {'version':1,'kind':'CCL upstream approximate mapping, not a human baseline','not_a_human_baseline':True,
        'do_not_report_as_accuracy':True,'sources':sources,'rows':rows,'row_count':len(rows),
        'split_counts':dict(Counter(row['split'] for row in rows)),
        'mapped_value_counts':{field:dict(Counter(row['mapped'][field] for row in rows)) for field in FIELDS},
        'policy':{'condition':CCL_CONDITION,'direction':CCL_DIRECTION,'role_risk_order':CCL_ROLE_RISK,
                  'obligor':'strictly higher role risk; ties/unknowns -> 不确定',
                  'warning':'限制 is a coarse proxy for 风险高, not evidence of semantic direction or the actual obligor.'},
        'joined_to_W32_or_human_labels':False,'provider_response_calls':0,'external_requests':0}


def save(path,value):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.'+path.name+'.',delete=False) as stream:
        temporary = Path(stream.name)
        stream.write((json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8'))
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def markdown(result):
    lines = ['# 方向人工基准评测','',
        f"human_reviewed={result['human_reviewed']}；recorded_model_responses={result['recorded_model_responses']}。",'',
        '| 字段 | judged_pairs | accuracy | 状态 | 一致率分母 | agreement_rate |','|---|---:|---|---|---:|---|']
    for field,row in result['fields'].items():
        lines.append(f"| {field} | {row['judged_pairs']} | {json.dumps(row['accuracy'])} | {row['accuracy_status']} | {result['agreement_denominators'][field]} | {json.dumps(result['agreement_rate'][field])} |")
    lines += ['',result['accuracy_unavailable_reason'] or '按已采纳人工字段与给定回放输出逐项比较。',
              '覆盖率和不确定率不是准确率；CCL近似映射另存，不能当作人工基准。','']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--labels-dir',type=Path,default=LABELS)
    parser.add_argument('--out-dir',type=Path,default=EVIDENCE)
    parser.add_argument('--report',nargs='?',const='direction_human_eval.md')
    args = parser.parse_args(argv)
    out = args.out_dir.resolve()
    labels = args.labels_dir.resolve()
    if not out.is_relative_to(EVIDENCE.resolve()) or out.is_relative_to(labels) or out.is_relative_to(LABELS.resolve()):
        parser.error('outputs must stay in W37 and outside every input labels directory')
    report_path = None
    if args.report is not None:
        value = Path(args.report)
        report_path = (value if value.is_absolute() else (ROOT/value if len(value.parts)>1 else out/value)).resolve()
        if report_path.suffix.lower()!='.md' or not report_path.is_relative_to(EVIDENCE.resolve()) or report_path.is_relative_to(labels) or report_path.is_relative_to(LABELS.resolve()):
            parser.error('a .md report must stay in W37 and outside labels')
    began = time.perf_counter()
    try:
        samples,a = read_json(SAMPLES)
        pairs,b = read_json(PAIRED)
        replay,c = read_json(REPLAY)
        tables = read_label_tables(labels)
        output,result,join = evaluate(samples,pairs,replay,tables)
        approximation = approximate_ccl(CCL)
    except (InputError,ValueError,KeyError,OSError,UnicodeError) as error:
        failure = {'status':'error','error_type':type(error).__name__,'message':str(error),
                   'unmatched_or_invalid_inputs':getattr(error,'details',[]),'normal_outputs_written':False,
                   'previous_normal_outputs_may_be_stale':True,
                   'provider_response_calls':0,'external_requests':0}
        save(out/'label_join_report.json',failure)
        print(json.dumps(failure,ensure_ascii=False),file=sys.stderr)
        return 2
    result['inputs'] = {'samples':a,'paired_inputs':b,'replay':c,'labels':join['input_files']}
    result['seconds'] = round(time.perf_counter()-began,6)
    save(out/'samples_with_human_baseline.json',output)
    save(out/'direction_human_eval.json',result)
    save(out/'label_join_report.json',join)
    save(out/'ccl_approx_mapping.json',approximation)
    if report_path is not None:
        report_path.parent.mkdir(parents=True,exist_ok=True)
        report_path.write_text(markdown(result),encoding='utf-8',newline='\n')
    print(json.dumps({'human_reviewed':result['human_reviewed'],'model_pairs':result['model_pairs'],
        'label_rows':result['label_rows'],'unique_matches':join['unique_matches'],
        'classification_counts':join['classification_counts'],'fields':{field:{key:row[key] for key in ('judged_pairs','accuracy','accuracy_status','coverage_rate','uncertain_rate')} for field,row in result['fields'].items()},
        'ccl_mapping_rows':approximation['row_count'],'seconds':result['seconds'],'provider_response_calls':0,'external_requests':0},ensure_ascii=False))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
