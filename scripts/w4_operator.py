"""Local W4 operator: hidden database password, no credentials in arguments/files."""
import argparse
import getpass
import json
import os
from pathlib import Path
import secrets
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.runtime import configure_runtime
configure_runtime()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['prepare','serve'])
    ap.add_argument('--evidence',type=Path,required=True)
    ap.add_argument('--port',type=int,default=17860)
    args=ap.parse_args()
    output=args.evidence.resolve()
    if not output.is_relative_to(ROOT/'docs/reports/evidence/W4') or output.exists():
        ap.error('Evidence must be a new W4 file inside the project')
    if 'CONTRACT_REVIEW_DB_PASSWORD' in os.environ:
        password=os.environ['CONTRACT_REVIEW_DB_PASSWORD']
    elif sys.stdin.isatty() and sys.stderr.isatty():
        password=getpass.getpass('CONTRACT_REVIEW_DB_PASSWORD (hidden): ')
    else:
        ap.error('非交互环境缺少 CONTRACT_REVIEW_DB_PASSWORD；请先设置该环境变量，未尝试终端输入。')
    os.environ.update(CONTRACT_REVIEW_DB_HOST='127.0.0.1',CONTRACT_REVIEW_DB_PORT='3306',
        CONTRACT_REVIEW_DB_USER='root',CONTRACT_REVIEW_DB_NAME='contract_review',
        CONTRACT_REVIEW_DB_PASSWORD=password,CONTRACT_REVIEW_PORT=str(args.port),
        CONTRACT_REVIEW_LLM_ENABLED='0',CONTRACT_REVIEW_LLM_APPROVED='0')
    del password
    # A startup-generated process environment value is not a hard-coded secret.
    if not os.environ.get('CONTRACT_REVIEW_JWT_SECRET'):
        os.environ['CONTRACT_REVIEW_JWT_SECRET']=secrets.token_urlsafe(48)
        os.environ['CONTRACT_REVIEW_JWT_EPHEMERAL']='1'
    output.parent.mkdir(parents=True,exist_ok=True)
    if args.action=='serve':
        with output.open('x',encoding='utf-8',buffering=1) as log:
            sys.stdout=log;sys.stderr=log
            print('W4 serving; DB password in process only; ephemeral JWT requires re-login after restart.',flush=True)
            from src.api.app import main as serve
            serve()
        return
    from src.persistence.database import Database
    from src.persistence.repository import Repository
    db=Database.from_environment()
    evidence={'created_database':db.create_database(),'migration_first':db.migrate(),
              'migration_second':db.migrate(),'health':db.health(),
              'import_first':Repository(db).import_legacy(ROOT),
              'import_second':Repository(db).import_legacy(ROOT),
              'operation':'Only contract_review; no other schema or global server settings changed'}
    with output.open('x',encoding='utf-8') as f:json.dump(evidence,f,ensure_ascii=False,indent=2,default=str)
    print(json.dumps(evidence,ensure_ascii=False,indent=2,default=str))

if __name__=='__main__':main()
