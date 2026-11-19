"""Generate a checked promotion plan only. Never activate or write the formal library."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if not (ROOT/'src').is_dir():ROOT=Path.cwd().resolve()
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from src.rag import index as rag

CANDIDATE=ROOT/'.runtime/w29/narrow-20261111-r5'
EVIDENCE_DIR=ROOT/'docs/reports/evidence/W30'
OUT_DIR=ROOT/'.runtime/w30'
W48_OUT_DIR=ROOT/'docs/reports/evidence/W48'


def validate_admission(receipt, retrieval):
    if receipt.get('status')!='candidate_ready' or receipt.get('activated') is not False:
        raise ValueError('需要尚未激活的合格候选收据')
    if not receipt.get('admission') or not all(receipt['admission'].values()):
        raise ValueError('候选准入检查未全部满足')
    coverage=retrieval['coverage']
    if coverage['expected_articles_in_corpus']/coverage['expected_articles_total']<46/55:
        raise ValueError('覆盖率低于46/55')
    counts={'hit_at_1':6,'hit_at_3':8,'hit_at_5':8,'hit_at_10':9,'production_hit_at_3':8}
    if any(retrieval['recall'][k]<v for k,v in counts.items()):raise ValueError('未满足W30检索计数门禁')
    if (retrieval['recall']['recall_at_3']<8/46 or retrieval['recall']['mrr']<0.151268115942029
            or retrieval['self_retrieval']['self_hit_at_1']!=6 or not retrieval['baseline']['passed']):
        raise ValueError('未满足W30检索比率或自检索门禁')


def plan(output, receipt_path, *, evidence_dir=EVIDENCE_DIR, out_dir=OUT_DIR, candidate_dir=CANDIDATE):
    output=Path(output).resolve();receipt_path=Path(receipt_path).resolve()
    allowed=Path(out_dir).resolve()
    if not any(allowed.is_relative_to(root) for root in (OUT_DIR,W48_OUT_DIR)):
        raise ValueError('仅可在.runtime/w30或W48证据内指定计划输出目录')
    if not output.is_relative_to(allowed) or output==allowed or output.exists():
        message='仅可写.runtime/w30内的新计划文件' if allowed==OUT_DIR else '仅可写指定输出目录内的新计划文件'
        raise ValueError(message)
    receipt=gate.json_file(receipt_path)
    source=(ROOT/receipt['retrieval_source']['path']).resolve()
    if not source.is_relative_to(Path(evidence_dir).resolve()) or gate.digest(source)!=receipt['retrieval_source']['sha256']:
        raise ValueError('门禁来源摘要不符')
    retrieval=gate.json_file(source)
    validate_admission(receipt,retrieval)
    if retrieval['code_sha256']!=gate.code_identity():raise ValueError('检索代码已变，请重新跑门禁再制定计划')
    candidate=Path(candidate_dir).resolve()
    laws=candidate/'data/processed/laws.jsonl'
    directory,spec=rag._snapshot(laws,candidate/'indexes',gate.AS_OF)
    manifest=gate.json_file(directory/'manifest.json')
    original,formal=rag._snapshot(rag.DEFAULT_LAWS,rag.DEFAULT_INDEX,gate.AS_OF)
    old_manifest=gate.json_file(original/'manifest.json')
    if (spec['fingerprint']!=retrieval['index']['fingerprint'] or len(spec['record_hashes'])!=23784
            or manifest['fingerprint']!=spec['fingerprint'] or len(formal['record_hashes'])!=23160):
        raise ValueError('候选或正式库身份不符')
    if any(spec['record_hashes'].get(k)!=v for k,v in old_manifest['record_hashes'].items()):
        raise ValueError('S0有遗漏或正文变化')
    files=[{'path':p.relative_to(original).as_posix(),'sha256':gate.digest(p)} for p in sorted(original.rglob('*')) if p.is_file()]
    result={'version':'w30-promotion-plan-v1','status':'awaiting_owner_confirmation','activated':False,
        'formal_writes':0,'candidate':{'laws':str(laws.relative_to(ROOT)),'fingerprint':spec['fingerprint'],'rows':23784,
            'laws_sha256':gate.digest(laws)},'receipt':{'path':str(receipt_path.relative_to(ROOT)),'sha256':gate.digest(receipt_path)},
        'formal':{'fingerprint':formal['fingerprint'],'laws_sha256':gate.digest(rag.DEFAULT_LAWS),'rows':23160,'index_files':files},
        'steps':['停止应用并备份正式laws、当前索引、引用映射及其SHA清单。',
            '在新版本目录准备候选法律、索引和v3映射；修正副本manifest中的物理路径，不修改旧快照。',
            '按将要启用的检索代码、固定as_of和新物理路径重跑完整门禁及回归。',
            '取得主人对具体版本和门禁收据的确认；再另行实施有回滚步骤的正式入口切换。',
            '检查产品就绪指纹、实际上传与报告；失败即恢复入口，保留全部原快照和新证据。'],
        'limitation':'现有运行服务使用固定root下的laws/index；仓库没有既定promotion事务。本命令只验证并输出计划，没有apply选项。'}
    output.parent.mkdir(parents=True,exist_ok=True);gate.atomic_json(output,result)
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--receipt',type=Path,default=ROOT/'docs/reports/evidence/W30/threshold_20261112/checks.json')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--evidence-dir',type=Path,default=EVIDENCE_DIR)
    p.add_argument('--out-dir',type=Path,default=OUT_DIR)
    p.add_argument('--candidate-dir',type=Path,default=CANDIDATE)
    a=p.parse_args(argv);value=plan(a.out,a.receipt,evidence_dir=a.evidence_dir,out_dir=a.out_dir,candidate_dir=a.candidate_dir)
    print(json.dumps({'status':value['status'],'activated':False,'formal_writes':0},ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
