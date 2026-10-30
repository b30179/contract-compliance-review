"""Preposition existing local OCR weights; no network, installs or overwrites."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.data_loader.ocr_runtime import MODEL_NAMES

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=Path(os.environ['USERPROFILE'])/'.paddlex/official_models')
    p.add_argument('--extra-source',type=Path)
    args=p.parse_args()
    target=ROOT/'.runtime/ocr-models';extras=ROOT/'.runtime/ocr-extras'
    evidence=ROOT/'docs/reports/evidence/W7/model_preload.json'
    if target.exists() or evidence.exists() or (args.extra_source and extras.exists()):p.error('Require new target/evidence; no overwrite')
    files=[(name,file) for name in MODEL_NAMES for file in ('inference.yml','inference.json','inference.pdiparams')]
    if not all((args.source/name/file).is_file() for name,file in files):p.error('Incomplete source cache')
    rows=[]
    for name,file in files:
        src=args.source/name/file;dest=target/name/file;dest.parent.mkdir(parents=True,exist_ok=True)
        before=hashlib.sha256(src.read_bytes()).hexdigest();shutil.copyfile(src,dest)
        if hashlib.sha256(dest.read_bytes()).hexdigest()!=before:raise RuntimeError('Copy checksum mismatch')
        rows.append({'file':str(dest.relative_to(target)),'bytes':dest.stat().st_size,'sha256':before})
    extra_names=[]
    if args.extra_source:
        for name in ('latex2mathml','premailer','cssutils','encutils','more_itertools'):
            for src in [args.extra_source/name,*args.extra_source.glob(name+'-*.dist-info')]:
                if src.is_dir():
                    extras.mkdir(parents=True,exist_ok=True);shutil.copytree(src,extras/src.name);extra_names.append(src.name)
    result={'models':list(MODEL_NAMES),'model_count':len(MODEL_NAMES),'files':rows,
            'model_file_bytes':sum(r['bytes'] for r in rows),'source':str(args.source),'destination':str(target.relative_to(ROOT)),
            'network_weight_bytes':0,'source_changed':False,'extras_copied_to_ignored_runtime':extra_names,
            'excluded_models':['PaddleOCR-VL-1.6','PP-FormulaNet_plus-L','PP-DocBlockLayout','UVDoc'],'global_environment_changed':False}
    evidence.parent.mkdir(parents=True,exist_ok=True);evidence.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='files'},ensure_ascii=True))

if __name__=='__main__':main()
