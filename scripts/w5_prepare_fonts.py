"""Copy already present OFL font assets; no network or font installation."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / '.runtime/visual-v2-fonts'
    target = ROOT / 'docs/design/components/fonts'
    evidence = ROOT / 'docs/reports/evidence/W5/font_copy.json'
    if target.exists() or evidence.exists():
        raise SystemExit('New destination and evidence required; no overwrite')
    manifest = json.loads((source/'manifest.json').read_text(encoding='utf-8'))
    names = ('InterVariable.woff2', 'SourceHanSansSC-Regular.otf', 'SourceHanSansSC-Bold.otf',
             'Inter-OFL.txt', 'SourceHanSansSC-OFL.txt', 'manifest.json')
    # Exact known filenames, no recursive copying or unrelated runtime files.
    if not all((source/name).is_file() for name in names):
        raise SystemExit('Expected six local font/license/manifest files')
    target.mkdir()
    records = []
    for name in names:
        original = (source/name).read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        item = next((a for a in manifest['assets'] if a['filename']==name), None)
        if item and (digest!=item['sha256'] or len(original)!=item['size_bytes']):
            raise SystemExit('Local asset differs from locked manifest')
        shutil.copyfile(source/name, target/name)
        assert (target/name).read_bytes()==original
        records.append({'filename':name,'bytes':len(original),'sha256':digest})
    result = {'files':records,'font_count':3,'file_count':6,
              'font_bytes':sum(r['bytes'] for r in records if r['filename'].endswith(('.woff2','.otf'))),
              'network_requests':0,'system_font_installation':False,'source_unchanged':True,
              'note':'Task says two fonts/five files, but explicitly lists three font files; preserve all three and two licenses plus manifest.'}
    evidence.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
