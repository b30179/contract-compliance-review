"""Synthetic-only labels exercise the importer; they never enter real W37 outputs."""
from copy import deepcopy
import csv
import json

import pytest

from scripts import w37_direction_human_eval as evaluator


def inputs(predictions=None, second=False):
    text = '合成接口测试条款\n第二行，非真实人工事实。'
    sample = {'id':'synthetic:unit','dataset':'B','unit':'v2_clause','clause_text':text,
              'human_baseline':dict.fromkeys((*evaluator.FIELDS,'evidence','rater_1','rater_2','adjudication')),
              'preserved':{'text':'逐字保留\r\n\u200b','number':1.0}}
    items = [{'clause_index':0,'record_id':'synthetic:law-a','law_title':'合成候选条文','article_number':'第一条',
              **(predictions or dict.fromkeys(evaluator.FIELDS,'不确定'))}]
    if second:
        items.append({**items[0],'record_id':'synthetic:law-b'})
    pair = {'id':sample['id'],'dataset':'B','unit':'v2_clause','review':{'rule_result':{
        'compliance_result':{'findings':[{'clause_index':0,'text':text,'candidates':[{'record_id':r['record_id']} for r in items]}]}}}}
    replay = {'cases':[{'id':sample['id'],'dataset':'B','unit':'v2_clause','items':items}],
              'cache_inventory':{},'model':None,'models_observed':[]}
    return [sample],[pair],replay


def label_files(path, data, r1=None, r2=None, manual=None, human=None, combined=False):
    path.mkdir(parents=True,exist_ok=True)
    r1,r2,manual,human = r1 or {},r2 or {},manual or {},human or {}
    definitions = [('combined','arbitrary-name.csv',[*evaluator.R1_MAP.values(),*evaluator.R2_MAP.values(),*evaluator.ADJUDICATED_MAP.values()])]
    if not combined:
        # Names intentionally do not identify the rater role.
        definitions = [('r1','z.csv',list(evaluator.R1_MAP.values())),('r2','a.csv',list(evaluator.R2_MAP.values())),
                       ('target','rater-unknown.csv',[*evaluator.HUMAN_MAP.values(),*evaluator.ADJUDICATED_MAP.values()])]
    base = ['sample_id','clause_index','candidate_record_id','dataset','clause_text','law_title','article_number',
            'model_obligor','model_direction','model_condition','model_evidence','human_evidence','notes']
    sample = data[0][0]
    for role,name,columns in definitions:
        with (path/name).open('w',encoding='utf-8-sig',newline='') as stream:
            writer = csv.DictWriter(stream,fieldnames=base+columns)
            writer.writeheader()
            for pos,item in enumerate(data[2]['cases'][0]['items']):
                row = dict.fromkeys(base+columns,'')
                row.update(sample_id=sample['id'],clause_index='0',candidate_record_id=item['record_id'],dataset='B',
                           clause_text=sample['clause_text'],law_title=item['law_title'],article_number=item['article_number'],
                           model_obligor='甲方',model_direction='免除',model_condition='成立',model_evidence='合成模型摘录')
                for mapping,labels in ((evaluator.R1_MAP,r1),(evaluator.R2_MAP,r2),(evaluator.ADJUDICATED_MAP,manual),(evaluator.HUMAN_MAP,human)):
                    value = labels[pos] if isinstance(labels,list) else labels
                    row.update({column:value.get(field,'') for field,column in mapping.items() if column in columns})
                writer.writerow(row)
    return evaluator.read_label_tables(path)


def run(path, data=None, **labels):
    data = data or inputs()
    return evaluator.evaluate(*data,label_files(path,data,**labels))


def test_blank_humans_are_pending_even_when_csv_model_columns_are_nonempty(tmp_path):
    data = inputs()
    original = deepcopy(data)
    output,result,join = run(tmp_path,data)
    assert data == original and output == data[0]
    assert result['human_reviewed'] == 0
    assert join['classification_counts'] == {'pending_label':1,'needs_manual':0,'invalid':0,'adopted':0}
    for field in evaluator.FIELDS:
        assert result['fields'][field]['accuracy'] is None
        assert result['fields'][field]['accuracy_status'] == 'pending_human_labels'
        assert result['agreement_rate'][field] is None and result['agreement_denominators'][field] == 0
        assert result['fields'][field]['coverage_rate'] == 0 and result['fields'][field]['uncertain_rate'] == 1
        matrix = result['fields'][field]['confusion_matrix']
        assert list(matrix) == list(evaluator.DOMAINS[field])
        assert all(list(row)==list(evaluator.DOMAINS[field]) for row in matrix.values())
        assert sum(sum(row.values()) for row in matrix.values()) == 0


def test_column_detection_not_filename_identity_and_multiline_locations(tmp_path):
    data = inputs()
    tables = label_files(tmp_path,data)
    assert {table['role'] for table in tables} == {'r1','r2','target'}
    assert next(t for t in tables if t['file'].endswith('z.csv'))['role'] == 'r1'
    assert all(t['rows'][0]['location']['csv_line_end']>t['rows'][0]['location']['csv_line_start'] for t in tables)


def test_combined_and_separate_formats_produce_same_measurement(tmp_path):
    labels = {'obligor':'甲方','direction':'加重','condition':'成立'}
    data = inputs(labels)
    separate = run(tmp_path/'separate',data,r1=labels,r2=labels)
    combined = run(tmp_path/'combined',data,r1=labels,r2=labels,combined=True)
    assert separate[1] == combined[1]
    assert separate[1]['human_reviewed'] == separate[1]['fully_human_reviewed'] == 1
    assert all(separate[1]['fields'][field]['accuracy']==1 for field in evaluator.FIELDS)
    assert all(separate[1]['agreement_rate'][field]==1 for field in evaluator.FIELDS)


@pytest.mark.parametrize('uncertain_first',[True,False])
def test_exactly_one_uncertain_adopts_the_determinate_value(tmp_path,uncertain_first):
    known = {'obligor':'乙方','direction':'限制','condition':'不成立'}
    unknown = dict.fromkeys(evaluator.FIELDS,'不确定')
    _,result,join = run(tmp_path,r1=unknown if uncertain_first else known,r2=known if uncertain_first else unknown)
    row = join['rows'][0]
    assert row['accepted'] == known
    assert all(row['field_status'][field]=='resolved_by_uncertain' for field in evaluator.FIELDS)
    assert sum('[resolved_by_uncertain]' in note for note in row['notes']) == 3
    assert all(result['agreement_rate'][field]==0 for field in evaluator.FIELDS)


def test_two_uncertain_values_are_real_labels_not_empty_cells(tmp_path):
    labels = dict.fromkeys(evaluator.FIELDS,'不确定')
    _,result,_ = run(tmp_path,r1=labels,r2=labels)
    assert result['fully_human_reviewed'] == 1
    assert all(result['fields'][field]['judged_pairs']==1 for field in evaluator.FIELDS)


def test_determinate_disagreement_requires_manual_adjudication(tmp_path):
    _,result,join = run(tmp_path,r1={'obligor':'甲方'},r2={'obligor':'乙方'})
    row = join['rows'][0]
    assert row['accepted']['obligor'] is None and row['field_status']['obligor'] == 'needs_manual'
    assert join['needs_manual'][0]['fields'] == ['obligor']
    assert result['two_determinate_disagreements']['obligor'] == 1
    assert result['agreement_denominators']['obligor'] == 1 and result['agreement_rate']['obligor'] == 0


def test_only_explicit_human_adjudication_resolves_two_determinate_values(tmp_path):
    _,result,join = run(tmp_path,r1={'obligor':'甲方'},r2={'obligor':'乙方'},manual={'obligor':'双方'})
    assert join['rows'][0]['accepted']['obligor'] == '双方'
    assert join['rows'][0]['field_status']['obligor'] == 'manual_adjudication'
    assert result['human_reviewed'] == 1 and result['fully_human_reviewed'] == 0


def test_empty_rater_cannot_be_backfilled_by_target_or_adjudication(tmp_path):
    _,result,join = run(tmp_path,r1={'obligor':'甲方'},manual={'obligor':'双方'},human={'obligor':'双方'})
    assert result['human_reviewed'] == 0 and result['agreement_denominators']['obligor'] == 0
    assert join['rows'][0]['accepted']['obligor'] is None
    assert join['rows'][0]['classification'] == 'pending_label'


@pytest.mark.parametrize('role',['r1','r2','manual','human'])
def test_invalid_value_skips_whole_row_and_preserves_error_location(tmp_path,role):
    labels = {'obligor':'甲方','direction':'加重','condition':'成立'}
    kwargs = {'r1':labels,'r2':labels}
    kwargs[role] = {**labels,'obligor':'unsupported-synthetic-role'}
    output,result,join = run(tmp_path,**kwargs)
    assert join['classification_counts']['invalid'] == 1
    assert join['invalid_values'][0]['value'] == 'unsupported-synthetic-role'
    assert join['invalid_values'][0]['csv_record_number'] == 1
    assert result['human_reviewed'] == 0
    assert all(result['fields'][field]['judged_pairs']==0 and result['agreement_denominators'][field]==0 for field in evaluator.FIELDS)
    assert all(value is None for value in output[0]['human_baseline'].values())


def test_candidate_level_confusion_counts_and_multiple_items_are_not_overwritten(tmp_path):
    predictions = {'obligor':'甲方','direction':'加重','condition':'成立'}
    truth = [predictions,{**predictions,'obligor':'乙方'}]
    data = inputs(predictions,second=True)
    output,result,join = run(tmp_path,data,r1=truth,r2=truth)
    assert result['human_reviewed'] == 2
    assert result['fields']['obligor']['judged_pairs'] == 2 and result['fields']['obligor']['accuracy'] == .5
    assert result['fields']['obligor']['confusion_matrix']['甲方']['甲方'] == 1
    assert result['fields']['obligor']['confusion_matrix']['乙方']['甲方'] == 1
    assert output[0]['human_baseline']['obligor'] is None
    assert len(output[0]['human_baseline']['adjudication']['items']) == 2
    assert join['sample_other_fields_unchanged']


@pytest.mark.parametrize('kind',['missing','duplicate_replay','duplicate_label','context','different_role_keys'])
def test_join_failures_are_explicit_and_never_silently_dropped(tmp_path,kind):
    data = inputs()
    tables = label_files(tmp_path,data)
    if kind=='missing':
        for table in tables:
            table['rows'][0]['key'] = ('synthetic:unit',0,'absent-candidate')
    elif kind=='duplicate_replay':
        data[2]['cases'][0]['items'].append(deepcopy(data[2]['cases'][0]['items'][0]))
    elif kind=='duplicate_label':
        tables[0]['rows'].append(deepcopy(tables[0]['rows'][0]))
    elif kind=='context':
        tables[0]['rows'][0]['values']['clause_text'] = 'wrong synthetic context'
    else:
        tables[0]['rows'].clear()
    with pytest.raises(evaluator.InputError):
        evaluator.evaluate(*data,tables)


def test_csv_model_values_never_replace_frozen_replay_predictions(tmp_path):
    predictions = {'obligor':'甲方','direction':'加重','condition':'成立'}
    _,result,_ = run(tmp_path,inputs(predictions),r1=predictions,r2=predictions)
    assert result['fields']['direction']['accuracy'] == 1  # CSV model_direction is deliberately 免除.


def test_empty_label_tables_do_not_silently_remove_all_annotation_rows(tmp_path):
    data = inputs()
    tables = label_files(tmp_path,data)
    for table in tables:
        table['rows'].clear()
    with pytest.raises(evaluator.InputError,match='no annotation rows'):
        evaluator.evaluate(*data,tables)


def test_ccl_mapping_is_separate_and_never_reports_accuracy(tmp_path):
    for split in ('train','dev','test'):
        rows = [{'id':0,'label':'清晰明确无风险','analysis':{'甲方':{'risk_level':'低'},'乙方':{'risk_level':'低'}}},
                {'id':1,'label':'风险高','analysis':{'甲方':{'risk_level':'高'},'乙方':{'risk_level':'低'}}},
                {'id':2,'label':'模糊不清','analysis':{'甲方':{'risk_level':'低'},'乙方':{'risk_level':'中'}}}]
        (tmp_path/(split+'.json')).write_text(json.dumps(rows),encoding='utf-8')
    result = evaluator.approximate_ccl(tmp_path)
    assert result['not_a_human_baseline'] and result['do_not_report_as_accuracy']
    assert 'accuracy' not in result and not result['joined_to_W32_or_human_labels']
    assert result['rows'][0]['mapped'] == {'obligor':'不确定','direction':'中性','condition':'成立'}
    assert result['rows'][1]['mapped'] == {'obligor':'甲方','direction':'限制','condition':'不成立'}
    assert result['rows'][2]['mapped'] == {'obligor':'乙方','direction':'不确定','condition':'不确定'}


@pytest.mark.parametrize('columns',[
    ['sample_id','clause_index','candidate_record_id','obligor_r1'],
    ['sample_id','clause_index','candidate_record_id','obligor_r1','direction_r1','condition_r1','obligor_r1'],
    ['sample_id','clause_index','candidate_record_id','human_obligor'],
])
def test_incomplete_or_duplicate_column_groups_are_rejected(columns):
    with pytest.raises(evaluator.InputError):
        evaluator.detect_format(columns)


def test_cli_default_and_markdown_use_owned_outputs_without_mutating_inputs(tmp_path,monkeypatch):
    own = tmp_path/'W37'
    data = inputs()
    label_files(own/'labels',data)
    for name,value in zip(('samples','pairs','replay'),data):
        path = tmp_path/(name+'.json')
        path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        monkeypatch.setattr(evaluator,{'samples':'SAMPLES','pairs':'PAIRED','replay':'REPLAY'}[name],path)
    ccl = tmp_path/'ccl'
    ccl.mkdir()
    for split in ('train','dev','test'):
        (ccl/(split+'.json')).write_text('[]',encoding='utf-8')
    monkeypatch.setattr(evaluator,'CCL',ccl)
    monkeypatch.setattr(evaluator,'EVIDENCE',own)
    monkeypatch.setattr(evaluator,'LABELS',own/'labels')
    before = {p:p.read_bytes() for p in (own/'labels').glob('*.csv')}
    assert evaluator.main(['--report']) == 0
    assert (own/'direction_human_eval.md').exists()
    assert json.loads((own/'direction_human_eval.json').read_text(encoding='utf-8'))['human_reviewed'] == 0
    assert all(p.read_bytes()==raw for p,raw in before.items())
    with pytest.raises(SystemExit):
        evaluator.main(['--out-dir',str(own/'labels')])
    with pytest.raises(SystemExit):
        evaluator.main(['--report','direction_human_eval.json'])
