"""Acquire explicitly public-domain historical Chinese contract-form scans.

These are scanned historical source books, not modern executed contracts and
not an OCR accuracy benchmark. Original PDF bytes are never transformed.
"""
from pathlib import Path
from datetime import datetime,timezone
from urllib import request,parse,robotparser,error
import argparse,hashlib,io,json,re,sys,time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
AGENT='ContractComplianceResearch/0.2 (educational source validation)'
HOSTS={'commons.wikimedia.org','upload.wikimedia.org'}
MAX_BYTES=32_000_000
SOURCES=(
    ('NLC416-07jh003367-41796','新式契約撮要'),
    ('NLC416-07jh003653-94615','契約程式大全'),
    ('NLC416-07jh008934-4016','契約程式匯編'),
    ('NLC416-17jh000242-107190','中國銀行契約分類舉例匯編'),
    ('NCL-002875715','現代契約程式'),
)

def utc():return datetime.now(timezone.utc).isoformat()
def license_details(html):
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(html,'html.parser')
    labels=[x.get_text(' ',strip=True) for x in soup.select('.licensetpl_short')]
    copyrighted=[x.get_text(' ',strip=True).lower() for x in soup.select('.licensetpl_nonfree')]
    categories=[x.get_text(' ',strip=True) for x in soup.select('#mw-hidden-catlinks a')]
    public_domain=any(label.lower()=='public domain' for label in labels)
    scan=any('pd-scan' in text.lower() for text in categories) or 'mere mechanical scan or photocopy' in soup.get_text(' ',strip=True)
    originals=soup.select('.fullMedia a[href], .fullImageLink a[href]')
    url=next((x.get('href','') for x in originals
        if parse.urlsplit(x.get('href','')).hostname=='upload.wikimedia.org'), '')
    if not public_domain or not scan or any(x=='true' for x in copyrighted):
        raise ValueError('No explicit Public domain + mechanical-scan declaration; PDF not downloaded')
    if parse.urlsplit(url).hostname!='upload.wikimedia.org':raise ValueError('Original PDF URL not on reviewed host')
    return {'license':'Public domain (source declaration)','source_claim_only':True,
        'license_scope':'Primary file page declares PD scan of public-domain original; not an independent legal opinion',
        'license_labels':labels,'categories':categories,'watermark_disclosed':any('watermark' in s.lower() for s in categories),
        'original_url':url,'material_kind':'historical Chinese contract-form source book scan; not a modern signed transaction'}

def inspect_pdf(data):
    from pypdf import PdfReader
    import fitz
    if not data.startswith(b'%PDF-'):raise ValueError('Response is not an original PDF')
    reader=PdfReader(io.BytesIO(data))
    if reader.is_encrypted:raise ValueError('Encrypted PDF rejected')
    if not 1<=len(reader.pages)<=2000:raise ValueError('Page-count bound exceeded')
    pages=[]
    with fitz.open(stream=data,filetype='pdf') as doc:
        for number,page in enumerate(reader.pages):
            text=page.extract_text() or ''
            pages.append({'page':number+1,'text_characters':len(text.strip()),
                'image_count':len(doc[number].get_images(full=True))})
    bad=[r['page'] for r in pages if r['text_characters']]
    if bad:raise ValueError('Text layer present on pages '+','.join(map(str,bad[:20])))
    if not any(r['image_count'] for r in pages):raise ValueError('No scanned image XObjects')
    return {'page_count':len(pages),'all_pages_without_text':True,'pages':pages}

class Redirects(request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        parts=parse.urlsplit(newurl)
        if parts.scheme!='https' or parts.hostname not in HOSTS:raise ValueError('Redirect to unreviewed source rejected')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class Collector:
    def __init__(self,folder):
        self.folder=folder;self.opener=request.build_opener(Redirects());self.robots={};self.last=0
    def fetch(self,url,limit=MAX_BYTES,*,robots=False):
        parts=parse.urlsplit(url)
        if parts.scheme!='https' or parts.hostname not in HOSTS:raise ValueError('Only reviewed HTTPS source hosts allowed')
        if not robots:
            if parts.hostname not in self.robots:
                rp=robotparser.RobotFileParser()
                try:raw,_=self.fetch('https://'+parts.hostname+'/robots.txt',1_000_000,robots=True);rp.parse(raw.decode('utf-8','replace').splitlines())
                except error.HTTPError as exc:
                    if exc.code!=404:raise
                    rp.parse([])
                self.robots[parts.hostname]=rp
            if not self.robots[parts.hostname].can_fetch(AGENT,url):raise PermissionError('robots.txt disallows the source path')
        delay=max(0,1.1-(time.monotonic()-self.last))
        if delay:time.sleep(delay)
        self.last=time.monotonic();when=utc()
        with self.opener.open(request.Request(url,headers={'User-Agent':AGENT}),timeout=30) as response:
            body=response.read(limit+1)
            if len(body)>limit:raise ValueError('Response exceeds byte limit')
            record={'url':url,'final_url':response.geturl(),'downloaded_at_utc':when,'status':response.status,
                    'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}
        with (self.folder/'requests.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(record,ensure_ascii=False)+'\n')
        return body,record

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True)
    parser.add_argument('--only',choices=[r[0] for r in SOURCES],help='One previously rejected source, with a fresh label')
    args=parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',args.label):parser.error('Safe new label required')
    from scripts.verify_w4_round3 import guard_indexes
    guard_indexes()
    folder=ROOT/'data/scanned'/args.label
    if folder.exists():parser.error('New label required; existing evidence is never overwritten')
    (folder/'originals').mkdir(parents=True);(folder/'evidence').mkdir()
    collector=Collector(folder);records=[]
    for identifier,title in SOURCES:
        if args.only and identifier!=args.only:continue
        file_title=f'File:{identifier} {title}.pdf'
        url='https://commons.wikimedia.org/wiki/'+parse.quote(file_title.replace(' ','_'),safe=':')
        row={'id':identifier,'title':title,'source_url':url,'status':'rejected','checked_at_utc':utc()}
        try:
            html,provenance=collector.fetch(url,2_000_000)
            (folder/'evidence'/(identifier+'.html')).write_bytes(html)
            license_info=license_details(html);row.update(license_info)
            data,download=collector.fetch(license_info['original_url'])
            # Do not persist rejected PDFs: every page must pass before promotion.
            verification=inspect_pdf(data)
            target=folder/'originals'/(identifier+'.pdf');target.write_bytes(data)
            row.update(status='accepted',**verification,download=download,
                bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),path=str(target.relative_to(ROOT)).replace('\\','/'))
        except Exception as exc:
            row.update(reason=type(exc).__name__+': '+str(exc))
        records.append(row)
        with (folder/'decisions.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
        print(json.dumps({'source':identifier,'status':row['status'],'reason':row.get('reason'),'pages':row.get('page_count')},ensure_ascii=False),flush=True)
    accepted=[r for r in records if r['status']=='accepted']
    result={'label':args.label,'created_at_utc':utc(),'records':records,'accepted_files':len(accepted),
        'accepted_pages':sum(r['page_count'] for r in accepted),'modern_signed_contracts':0,
        'requested_files':len(records),'all_selected_accepted':len(accepted)==len(records),
        'scope':'Authentic historical contract-form book scans; all pages checked with pypdf; not modern contract representativeness or OCR accuracy',
        'pdf_bytes_transformed':False,'minimum_five_met':len(accepted)>=5}
    (folder/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'manifest':str((folder/'manifest.json').relative_to(ROOT)),'accepted':len(accepted)},ensure_ascii=False))
    return 0 if len(accepted)==len(records) else 1

if __name__=='__main__':raise SystemExit(main())
