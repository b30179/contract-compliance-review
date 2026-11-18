"""Create a fresh external verification copy without editing frozen W40/W41 tools."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'docs/reports/evidence/W42'


def main():
    start=json.loads((BASE/'start.json').read_text('utf-8'));external=Path(start['external_root']);project=external/'project'
    if project.exists():raise ValueError('fresh verification copy required')
    spec=importlib.util.spec_from_file_location('frozen_copy_tools',ROOT/'scripts/w40_prepare_validation.py')
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    archive=external/'source.tar';helper.create_project(start,external,project,archive)
    source=ROOT/'.runtime/w29/narrow-20261111-r5';target=project/'.runtime/w29/narrow-20261111-r5'
    for name in ('data/processed','indexes'):shutil.copytree(source/name,target/name)
    rewritten=[]
    for index_root,laws in ((project/'data/indexes/laws-chroma',project/'data/processed/laws.jsonl'),(target/'indexes',target/'data/processed/laws.jsonl')):
        for path in index_root.glob('snapshot-*/manifest.json'):
            row=json.loads(path.read_text('utf-8'));row['index_directory']=str(path.parent.resolve())
            if row.get('fingerprint_version')=='eligible-records-v2':row['laws_path']=str(laws.resolve())
            path.write_text(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n',encoding='utf-8',newline='\n');rewritten.append(path.relative_to(project).as_posix())
    (project/'.git').write_text('gitdir: '+str(ROOT/'.git')+'\n',encoding='utf-8',newline='\n')
    row={'project':str(project),'initial_head':start['head'],'source_archive_sha256':helper.digest(archive),
        'all_initial_source_bytes_restored':all(helper.digest(project/n)==v for n,v in start['source_files'].items()),
        'native_indexes':'physical copies; original data/runtime indexes never opened by test code','manifest_paths_relocated':rewritten,
        'original_env_copied':False,'original_data_written':False,'original_old_runtime_written':False}
    assert row['all_initial_source_bytes_restored']
    (BASE/'validation_copy.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(row,ensure_ascii=False))


if __name__=='__main__':main()
