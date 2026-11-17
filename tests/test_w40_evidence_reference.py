"""Lossless evidence summaries retain all unique metrics and reject corruption."""
import json
from pathlib import Path
import pytest
from scripts.w40_evidence_reference import encoded,make_reference,load_receipt


def prepare(tmp_path):
    folder=tmp_path/'docs/reports/evidence/unit';folder.mkdir(parents=True)
    base=folder/'inventory.json';base.write_bytes(encoded({'records':{'one':'a'*64,'two':'b'*64},'path':'old','rows':[{'x':1,'y':2}]}))
    return base,folder/'summary.json'


def test_summary_reconstructs_unique_metrics_keys_lists_and_raw_bytes(tmp_path):
    base,summary=prepare(tmp_path)
    original={'rows':[{'y':3,'x':1}],'records':{'one':'a'*64,'two':'b'*64},'path':'new','metrics':{'mrr':None,'pairs':2}}
    reference=make_reference(original,base,root=tmp_path,original_bytes=encoded(original));summary.write_bytes(encoded(reference))
    assert encoded(load_receipt(summary,root=tmp_path))==encoded(original)
    assert 'records' not in str([d['path'] for d in reference['differences']])


def test_changed_canonical_inventory_is_rejected(tmp_path):
    base,summary=prepare(tmp_path);value=json.loads(base.read_bytes());summary.write_bytes(encoded(make_reference(value,base,root=tmp_path)))
    base.write_bytes(encoded({'changed':True}))
    with pytest.raises(ValueError,match='canonical inventory'):load_receipt(summary,root=tmp_path)


def test_reference_cannot_read_outside_evidence(tmp_path):
    base,summary=prepare(tmp_path);value=json.loads(base.read_bytes());reference=make_reference(value,base,root=tmp_path)
    reference['base_inventory']['path']='private.json';summary.write_bytes(encoded(reference))
    with pytest.raises(ValueError,match='within evidence'):load_receipt(summary,root=tmp_path)


def test_modified_unique_result_is_rejected(tmp_path):
    base,summary=prepare(tmp_path);value=json.loads(base.read_bytes());value['mrr']=0.5
    reference=make_reference(value,base,root=tmp_path);reference['differences'][0]['value']=0.9;summary.write_bytes(encoded(reference))
    with pytest.raises(ValueError,match='canonical SHA'):load_receipt(summary,root=tmp_path)
