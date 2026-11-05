"""Deterministic source/evidence tables and Mermaid; no DB, index, OCR or network."""
from __future__ import annotations
import argparse,ast,csv,hashlib,io,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.w11_materials import json_locations,pointer_value,transformed

DEFAULT=ROOT/'docs/reports/evidence/W12/doc_assets_v2_20261105'

def encoded(value):return (json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def csv_bytes(rows,fields):
    s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader()
    for row in rows:w.writerow({k:json.dumps(row[k],ensure_ascii=False) if isinstance(row[k],(list,dict)) else row[k] for k in fields})
    return s.getvalue().encode('utf-8')

def route_rows(text,path):
    rows=[]
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
        for d in node.decorator_list:
            if not isinstance(d,ast.Call) or not isinstance(d.func,ast.Attribute):continue
            method=d.func.attr
            if method not in ('get','post','put','patch','delete','head','options','api_route'):continue
            if not d.args or not isinstance(d.args[0],ast.Constant) or not isinstance(d.args[0].value,str):
                raise ValueError('Dynamic source route requires explicit resolution: '+path)
            methods=[method.upper()]
            if method=='api_route':
                methods=next((ast.literal_eval(k.value) for k in d.keywords if k.arg=='methods'),['GET'])
            for verb in methods:
                rows.append(dict(deployment='legacy' if path.endswith('/routes.py') else 'workspace',method=verb,
                    path=d.args[0].value,handler=node.name,parameters=ast.unparse(node.args),source=path,line=d.lineno))
    return rows

def model_rows():
    from sqlalchemy.dialects.mysql import dialect
    from src.persistence.models import Base
    from src.auth.models import SecurityBase
    tables=[];columns=[]
    for metadata,path,group in [(Base.metadata,'src/persistence/models.py','business'),(SecurityBase.metadata,'src/auth/models.py','authentication')]:
        tree=ast.parse((ROOT/path).read_text('utf-8'));classes={}
        for c in tree.body:
            if not isinstance(c,ast.ClassDef):continue
            table=next((n.value.value for n in c.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='__tablename__' for t in n.targets)),None)
            if table:classes[table]=c
        for name,t in sorted(metadata.tables.items()):
            c=classes[name];lines={n.target.id:n.lineno for n in c.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
            unique_keys=sorted([sorted(col.name for col in key.columns) for key in t.constraints if key.__class__.__name__ in ('PrimaryKeyConstraint','UniqueConstraint')])
            tables.append(dict(table=name,group=group,model=c.name,column_count=len(t.columns),unique_keys=unique_keys,source=path,line=c.lineno))
            for col in t.columns:
                columns.append(dict(table=name,column=col.name,mysql_type=str(col.type.compile(dialect=dialect())),
                    nullable=col.nullable,primary_key=col.primary_key,unique=bool(col.unique),index=bool(col.index),
                    foreign_keys=sorted(f.target_fullname for f in col.foreign_keys),
                    default=((col.default.arg.__module__+'.'+col.default.arg.__qualname__) if callable(col.default.arg) else repr(col.default.arg)) if col.default is not None else None,source=path,line=lines[col.name]))
    return tables,columns

def source_assets():
    tables,columns=model_rows();routes=[];sources={}
    paths=sorted((ROOT/'src/api').glob('*.py'))+[ROOT/'src/ui/layout.py']
    for p in paths:
        path=p.relative_to(ROOT).as_posix();routes+=route_rows(p.read_text('utf-8'),path)
    routes=sorted(routes,key=lambda r:(r['deployment'],r['path'],r['method'],r['source']))
    agent_path='src/agents/supervisor.py';agent_text=(ROOT/agent_path).read_text('utf-8');tree=ast.parse(agent_text)
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='build_graph')
    order=next(n.value for n in ast.walk(build) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='order' for t in n.targets))
    nodes=[n.value for n in order.elts if isinstance(n,ast.Constant)]
    definitions={n.name:n.lineno for n in tree.body if isinstance(n,ast.FunctionDef)}
    node_sources={}
    for n in nodes:
        expected='_real_supervisor' if n=='supervisor' else n
        if expected in definitions:node_sources[n]={'source':agent_path,'line':definitions[expected]}
        else:
            imported=next((x for x in tree.body if isinstance(x,ast.ImportFrom) and x.level==1 and any((a.asname or a.name)==expected for a in x.names)),None)
            if imported is None:raise ValueError('Unresolved agent node '+n)
            path='src/agents/'+imported.module.replace('.','/')+'.py'
            fn=next(x for x in ast.parse((ROOT/path).read_text('utf-8')).body if isinstance(x,ast.FunctionDef) and x.name==expected)
            node_sources[n]={'source':path,'line':fn.lineno}
    state_tree=ast.parse((ROOT/'src/agents/state.py').read_text('utf-8'))
    state=next(n for n in state_tree.body if isinstance(n,ast.ClassDef) and n.name=='AgentState')
    fields=[dict(field=n.target.id,type=ast.unparse(n.annotation),source='src/agents/state.py',line=n.lineno) for n in state.body if isinstance(n,ast.AnnAssign)]
    # Import graph, collapsed by real source directories; not a runtime call graph.
    edges=set();layers=set()
    for p in sorted((ROOT/'src').rglob('*.py')):
        path=p.relative_to(ROOT).as_posix();text=p.read_text('utf-8');sources[path]=hashlib.sha256(p.read_bytes()).hexdigest()
        parent=p.parent.relative_to(ROOT).as_posix();layers.add(parent)
        for n in ast.walk(ast.parse(text)):
            if isinstance(n,ast.ImportFrom) and n.module and n.module.startswith('src.'):
                target=ROOT/Path(n.module.replace('.','/')).with_suffix('.py')
                if target.is_file():
                    dest=target.parent.relative_to(ROOT).as_posix()
                    if parent!=dest:edges.add((parent,dest));layers.add(dest)
    navtree=ast.parse((ROOT/'src/ui/layout.py').read_text('utf-8'))
    nav=next(ast.literal_eval(n.value) for n in navtree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='NAVIGATION' for t in n.targets))
    return dict(tables=tables,columns=columns,http_endpoints=routes,agent_nodes=nodes,agent_node_sources=node_sources,state_fields=fields,page_paths=nav,
                import_layers=sorted(layers),import_edges=sorted(edges),source_sha256=sources,
                scope='All source-declared custom HTTP routes in src/api plus public font route; legacy and workspace separated. Gradio/Starlette generated internals are framework routes, not custom business endpoints.')

def metric_rows():
    registry=json.loads((ROOT/'docs/reports/evidence/W9/W11_E_materials_20261105/metric_registry.json').read_text('utf-8'))
    rows=[];cache={}
    for f in registry['facts']:
        if f['source'] not in cache:
            b=(ROOT/f['source']).read_bytes();text=b.decode('utf-8');cache[f['source']]=(hashlib.sha256(b).hexdigest(),json.loads(text),json_locations(text))
        sha,data,locations=cache[f['source']];value=transformed(pointer_value(data,f['pointer']),f['operation'])
        if sha!=f['sha256'] or value!=f['value'] or locations[f['pointer']]!=f['line']:raise ValueError('Historical fact mismatch '+f['id'])
        rows.append(dict(id=f['id'],value=value,source=f['source'],line=f['line'],pointer=f['pointer'],
                         command='.venv/Scripts/python.exe -B scripts/w12_doc_assets.py --verify',scope='historical W10/W11, not a new W12 measurement'))
    return rows

def diagrams(data):
    layers=data['import_layers'];ids={p:'L'+str(i) for i,p in enumerate(layers)}
    layered=['flowchart LR','%% Real absolute-import edges collapsed by source directories; not request sequence']
    layered += [f'  {ids[p]}["{p}"]' for p in layers]
    layered += [f'  {ids[a]} --> {ids[b]}' for a,b in data['import_edges']]
    agent=['stateDiagram-v2','%% src/agents/supervisor.py::build_graph rule_based order',f"  [*] --> {data['agent_nodes'][0]}"]
    agent += [f'  {a} --> {b}' for a,b in zip(data['agent_nodes'],data['agent_nodes'][1:])]
    agent += [f"  {data['agent_nodes'][-1]} --> [*]"]
    er=['erDiagram']
    for t in data['tables']:
        er+=['  '+t['table']+' {']
        for c in [x for x in data['columns'] if x['table']==t['table']]:
            kind=re.sub(r'[^A-Za-z0-9_]','_',c['mysql_type']);flags=','.join(k for k,v in [('PK',c['primary_key']),('FK',bool(c['foreign_keys'])),('UK',c['unique'])] if v)
            er.append('    '+kind+' '+c['column']+(' '+flags if flags else ''))
        er+=['  }']
    for c in data['columns']:
        table=next(t for t in data['tables'] if t['table']==c['table'])
        unique=c['unique'] or [c['column']] in table['unique_keys']
        parent='|o' if c['nullable'] else '||'
        child='o|' if unique else 'o{'
        identification='--' if c['primary_key'] else '..'
        for target in c['foreign_keys']:
            er.append('  '+target.split('.')[0]+' '+parent+identification+child+' '+c['table']+' : '+c['column'])
    # Use the HTTP entry; Gradio invokes the same facade directly via its queue.
    references=[('src/api/workspace.py','review'),('src/services/workspace.py','review_bytes'),
                ('src/services/review.py','review_bytes'),('src/services/review.py','_run_rules'),
                ('src/persistence/repository.py','save_review')]
    for path,name in references:
        if not any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in ast.walk(ast.parse((ROOT/path).read_text('utf-8')))):
            raise ValueError('Sequence method missing: '+path+'::'+name)
    sequence=['sequenceDiagram','  participant Client','  participant API as src/api/workspace.py',
        '  participant Facade as src/services/workspace.py','  participant Review as src/services/review.py',
        '  participant Graph as src/agents/supervisor.py','  participant Repo as src/persistence/repository.py',
        '  Client->>API: POST /api/review','  API->>Facade: review_bytes',
        '  Facade->>Review: review_bytes','  Review->>Review: load_contract / preflight',
        '  Review->>Graph: _run_rules / build_graph(rule_based)',
        '  Graph-->>Review: real rule_result','  Review-->>Facade: filtered result + optional LLM advice',
        '  Facade->>Repo: _record / save_review','  Repo-->>Facade: persistence status',
        '  Facade-->>API: result','  API-->>Client: JSON + X-Persistence-Status']
    return {'layered.mmd':('\n'.join(layered)+'\n').encode(),'agents.mmd':('\n'.join(agent)+'\n').encode(),
            'review_sequence.mmd':('\n'.join(sequence)+'\n').encode(),'data_model.mmd':('\n'.join(er)+'\n').encode()}

def collect():
    data=source_assets();metrics=metric_rows()
    counts=dict(business_tables=sum(t['group']=='business' for t in data['tables']),authentication_tables=sum(t['group']=='authentication' for t in data['tables']),
                total_tables=len(data['tables']),table_fields=len(data['columns']),
                workspace_custom_endpoints=sum(r['deployment']=='workspace' for r in data['http_endpoints']),
                legacy_custom_endpoints=sum(r['deployment']=='legacy' for r in data['http_endpoints']),
                all_source_custom_endpoints=len(data['http_endpoints']),agent_nodes=len(data['agent_nodes']),state_fields=len(data['state_fields']))
    for key,value in counts.items():
        if key in ('business_tables','authentication_tables','total_tables','table_fields'):
            group='authentication' if key=='authentication_tables' else 'business'
            first=next(t for t in data['tables'] if t['group']==group);source,line=first['source'],first['line']
        elif key=='state_fields':source,line=data['state_fields'][0]['source'],data['state_fields'][0]['line']
        elif key=='agent_nodes':source,line='src/agents/supervisor.py',next(n.lineno for n in ast.walk(ast.parse((ROOT/'src/agents/supervisor.py').read_text('utf-8'))) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='order' for t in n.targets))
        else:
            first=next(r for r in data['http_endpoints'] if r['deployment']==('legacy' if key=='legacy_custom_endpoints' else 'workspace'));source,line=first['source'],first['line']
        metrics.append(dict(id=key,value=value,source=source,line=line,pointer='',command='.venv/Scripts/python.exe -B scripts/w12_doc_assets.py --verify',scope='Derived aggregate: locator is a contributing definition, not a numeric literal; all contributing definitions/lines in source_assets.json'))
    result={'source_assets.json':encoded(data),'numeric_evidence.csv':csv_bytes(metrics,['id','value','source','line','pointer','command','scope']),
            'numbers.json':encoded(metrics),'counts.json':encoded(counts),
            'tables.csv':csv_bytes(data['tables'],list(data['tables'][0])),
            'table_fields.csv':csv_bytes(data['columns'],list(data['columns'][0])),
            'http_endpoints.csv':csv_bytes(data['http_endpoints'],list(data['http_endpoints'][0])),
            'agent_state_fields.csv':csv_bytes(data['state_fields'],list(data['state_fields'][0]))}
    result.update(diagrams(data))
    benchpath='docs/reports/evidence/W9/W10_latest_bench_20261105/degraded_scan.json'
    raw=json.loads((ROOT/benchpath).read_text('utf-8'))
    cer=[dict(variant=r['variant'],raw_cer_percent=r['cer'],image_sha256=r['image_sha256'],
              ocr_seconds=r['seconds'],rule_seconds=r['rule_seconds'],source=benchpath) for r in raw['variants']]
    result['cer.csv']=csv_bytes(cer,list(cer[0]))
    result['regression_latency.csv']=csv_bytes([m for m in metrics if m['id'].startswith(('pytest.','startup.','cpu.'))],['id','value','source','line','pointer','command','scope'])
    checks=dict(ok=True,verified_numbers=len(metrics),source_derived_counts=counts,
                note='Source AST/SQLAlchemy metadata and historical JSON values/lines/hashes rederived; no DB/index opened. Custom routes exclude framework-generated Gradio internals.')
    result['self_check.json']=encoded(checks)
    return result,checks

def publish(out,payloads,verify=False):
    for name,blob in payloads.items():
        path=out/name
        if path.exists() and path.read_bytes()!=blob:raise ValueError('Source/output changed; choose a new evidence directory: '+str(path))
        if verify and not path.exists():raise ValueError('Missing asset '+str(path))
    if not verify:
        out.mkdir(parents=True,exist_ok=True)
        for name,blob in payloads.items():
            path=out/name
            if not path.exists():path.write_bytes(blob)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=DEFAULT);p.add_argument('--verify',action='store_true');p.add_argument('--metric');a=p.parse_args()
    result,checks=collect()
    if a.metric:
        row=next((r for r in json.loads(result['numbers.json']) if r['id']==a.metric),None)
        if row is None:p.error('Unknown metric id')
        print(json.dumps(row,ensure_ascii=False,indent=2));return 0
    publish(a.out,result,a.verify)
    print('NUMBERS_OK '+str(checks['verified_numbers'])+' ALL_MATCH; '+json.dumps(checks['source_derived_counts'],ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
