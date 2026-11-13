"""Import an already recorded direction response; this command never calls a provider."""
import argparse,json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.services.direction import DirectionCache,DirectionConfig,Pair,request_body,canonical,digest


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--paired-inputs',type=Path,required=True);p.add_argument('--sample-id',required=True)
    p.add_argument('--record-id',required=True);p.add_argument('--capture',type=Path,required=True)
    p.add_argument('--cache-root',type=Path,default=ROOT/'.runtime/direction-cache')
    a=p.parse_args(argv)
    if not a.cache_root.resolve().is_relative_to(ROOT/'.runtime'):p.error('cache imports stay in owned runtime')
    inputs=json.loads(a.paired_inputs.read_text('utf-8'))
    row=next(r for r in inputs if r['id']==a.sample_id)
    state=row['review']['rule_result'];finding=state['compliance_result']['findings'][0]
    candidate=next(c for c in finding['candidates'] if c['record_id']==a.record_id)
    pair=Pair(finding['clause_index'],finding['text'],finding['start_offset'],finding['end_offset'],candidate)
    capture=json.loads(a.capture.read_text('utf-8'))
    if capture.get('origin')!='recorded_provider_response':p.error('only previously recorded provider responses may be imported')
    response=capture['response'];config=DirectionConfig(model=response['model'],model_alias=capture['request_body']['model'],cache_root=a.cache_root)
    expected=request_body(pair,config)
    if capture['request_body']!=expected or capture['request_body_sha256']!=digest(canonical(expected)):
        p.error('capture does not bind to this fixed prompt and candidate input')
    path=DirectionCache(a.cache_root).import_response(pair,config,response,
        request_sha256=capture['request_body_sha256'],origin=capture['origin'])
    print(json.dumps({'cache_key':path.stem,'cache_sha256':digest(path.read_bytes()),'actual_model':response['model'],
        'model_alias_is_mutable':True,'provider_response_calls':0,
        'limits':'operator supplies recording origin; hashes prove binding, not an independently authenticated provider signature'},ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
