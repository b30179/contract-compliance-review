"""Reproduce public W11 scan corpus. Writes only under data/scanned; never rasterizes/signs PDFs."""
from __future__ import annotations
import argparse,hashlib,json,re,shutil,subprocess,tempfile
from datetime import datetime,timezone
from pathlib import Path
import httpx
ROOT=Path(__file__).resolve().parents[1]
MAX_DOWNLOAD_BYTES=25_000_000

def sha256(data):return hashlib.sha256(data).hexdigest()
def destination(label,root=ROOT):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',label):raise ValueError('Safe new label required')
    base=(Path(root)/'data/scanned').resolve();target=base/label
    if not base.is_relative_to(Path(root).resolve()) or not target.is_relative_to(base):raise ValueError('Only data/scanned is writable')
    if target.exists():raise FileExistsError('New output label required; existing evidence is immutable')
    return target

def inspect_pdf(path):
    import fitz
    from pypdf import PdfReader
    reader=PdfReader(path);document=fitz.open(path);rows=[]
    try:
        if reader.is_encrypted:raise ValueError('Encrypted source is not accepted')
        for i,page in enumerate(reader.pages):
            first=len((page.extract_text() or '').strip());second=len(document[i].get_text().strip());images=len(document[i].get_images(full=True))
            rows.append({'page':i+1,'pypdf_text_characters':first,'mupdf_text_characters':second,'image_count':images,'image_only':first==0 and second==0 and images>0,'page_width_pt':document[i].rect.width,'page_height_pt':document[i].rect.height})
        return {'page_count':len(rows),'all_pages_image_only':bool(rows) and all(r['image_only'] for r in rows),'pages':rows,'pdf_metadata':document.metadata}
    finally:document.close()

def validate_annotations(source,page_count):
    rows=source['annotations']
    if [r['page'] for r in rows]!=list(range(1,page_count+1)):raise ValueError('One annotation proposal per PDF page required')
    for row in rows:
        if row['human_review_status']!='pending' or row['annotation_role']!='AI visual inspection (Codex)':raise ValueError('This blueprint has no human approval; cannot relabel it as human gold')
        if not row['clause_types']:raise ValueError('Page content type required')
        for region in row['signature_regions']:
            x0,y0,x1,y1=region['bbox_norm']
            if not (0<=x0<x1<=1 and 0<=y0<y1<=1):raise ValueError('Normalized region outside page')

def obtain(source,out,cache=None):
    name=source['id']
    if not re.fullmatch(r'[a-z0-9-]+',name):raise ValueError('Invalid source id')
    expected=source['sha256'];attempts=[]
    if cache:
        cached=Path(cache)/(name+'.pdf')
        if cached.is_file():
            data=cached.read_bytes()
            if sha256(data)!=expected:raise ValueError('Cached source SHA mismatch')
            return data,[{'transport':'verified_existing_download_cache','path':str(cached),'new_http_request':False}]
    url=source['download_url']
    if not url.startswith('https://'):raise ValueError('HTTPS official source required')
    try:
        with httpx.Client(follow_redirects=True,timeout=40) as client:
            with client.stream('GET',url) as response:
                response.raise_for_status();chunks=[];total=0
                for chunk in response.iter_bytes():
                    total+=len(chunk)
                    if total>MAX_DOWNLOAD_BYTES:raise ValueError('Source exceeds download budget')
                    chunks.append(chunk)
                data=b''.join(chunks)
        attempts.append({'transport':'httpx','status':response.status_code,'final_url':str(response.url)})
    except httpx.TransportError as error:
        attempts.append({'transport':'httpx','error_type':type(error).__name__,'error':str(error)})
        curl=shutil.which('curl.exe')
        if not curl:raise RuntimeError('TLS transport unavailable; no dependency installation or insecure TLS fallback is permitted') from error
        # Windows curl uses Schannel. Keep certificate validation enabled.
        with tempfile.TemporaryDirectory(prefix='transport-',dir=out) as folder:
            target=Path(folder)/'source.pdf'
            command=[curl,'--fail','--location','--proto','=https','--max-time','40','--max-filesize',str(MAX_DOWNLOAD_BYTES),'--output',str(target),'--write-out','%{http_code}',url]
            done=subprocess.run(command,capture_output=True,timeout=45)
            attempts.append({'transport':'curl_schannel','command':command,'exit_code':done.returncode,'stdout':done.stdout.decode('utf-8',errors='replace'),'stderr':done.stderr.decode('utf-8',errors='replace'),'certificate_validation_disabled':False})
            if done.returncode:raise RuntimeError('Public source download failed; see transport result')
            data=target.read_bytes()
    if len(data)>MAX_DOWNLOAD_BYTES or not data.startswith(b'%PDF-'):raise ValueError('Not an accepted PDF payload')
    if sha256(data)!=expected:raise ValueError('Published bytes changed; refusing silent source replacement')
    return data,attempts

def build(label,config_path=ROOT/'data/eval/w11_scan_sources.json',cache=None,root=ROOT):
    out=destination(label,root);config=json.loads(Path(config_path).read_text('utf-8'))
    if config.get('human_annotations_confirmed')!=0:raise ValueError('No human annotations were supplied for this blueprint')
    out.mkdir(parents=True);records=[]
    for source in config['sources']:
        data,transport=obtain(source,out,cache);path=out/(source['id']+'.pdf')
        with path.open('xb') as stream:stream.write(data)
        check=inspect_pdf(path)
        if not check['all_pages_image_only'] or check['page_count']!=source['expected_pages']:raise ValueError('PDF fails declared page/text-layer requirements')
        validate_annotations(source,check['page_count'])
        annotation_path=out/(source['id']+'.annotations.json')
        annotation_path.write_bytes((json.dumps(source['annotations'],ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
        records.append({**{k:v for k,v in source.items() if k!='annotations'},**check,'path':path.name,'bytes':len(data),'observed_sha256':sha256(data),'transport':transport,'annotations_file':annotation_path.name,'annotation_role':'AI visual inspection (Codex)','human_annotations_confirmed':0,'physical_print_sign_scan_performed':False,'pdf_bytes_transformed':False,'may_redistribute_original_in_git':False})
    manifest={'schema_version':1,'generated_at_utc':datetime.now(timezone.utc).isoformat(),'publicly_disclosed_contract_files':len(records),'image_only_pages':sum(r['page_count'] for r in records),'publisher_claimed_signed_contracts':sum(r['publisher_discloses_signed_transaction'] for r in records),'independently_authenticated_transactions':0,'open_redistribution_licenses_confirmed':0,'human_annotated_pages':0,'constructed_scan_files':0,'meaning':'Public official disclosures with visible signatures/seals; not independent transaction authentication, open-license corpus, human gold or real-scan OCR accuracy evaluation.','records':records}
    (out/'manifest.json').write_bytes((json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    return out,manifest

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,help='new label under data/scanned');p.add_argument('--cache-dir',type=Path);a=p.parse_args()
    out,result=build(a.output,cache=a.cache_dir)
    print(json.dumps({'output':str(out),'files':result['publicly_disclosed_contract_files'],'pages':result['image_only_pages'],'independent_authentication':0,'human_annotated_pages':0},ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
