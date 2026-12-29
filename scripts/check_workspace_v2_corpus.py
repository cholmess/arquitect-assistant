"""Execute same rehashed hostile corpus with integrated Python/JS v2 validators. Offline synthetic only."""
import copy,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(os.environ.get("WORKSPACE_V2_PYTHON_ROOT",str(ROOT/"backend")))))
from tests.test_workspace_extensions_v2 import body,raw,rechain,digest,_reopen_same_ms
from app.core.workspace_extensions_v2 import import_workspace_v2
from app.core.server_workspace import WorkspaceInputError
cases=[]
def add(name,b):
    r=raw(b)
    try:x=import_workspace_v2(r,enabled=True);expected={'accepted':True,'derived':x['derived']}
    except WorkspaceInputError:expected={'accepted':False}
    cases.append({'name':name,'raw':r.decode(),'expected':expected})
b=body();add('valid fixture',b)
b=body();_reopen_same_ms(b);add('same-ms stale freshness',b)
b=body();d=_reopen_same_ms(b);entry=b['extensions'][0]
for prior in entry['events'][2:4]:
 e=copy.deepcopy(prior);e['payload']['id']='m-second';e['dossierSeq']=10;e['dossierHistorySha256']=digest(d['history'][:10]);entry['events'].append(e)
rechain(entry);add('two identical inner hash milestones, independent anchors',b)
for name in ('rehashed anchor','graph unknown','graph cycle','graph confirm early','legacy missing witness','legacy future witness','legacy bool count','unknown discard','route uri','reserved milestone','duplicate project extension','stale reanchored submission'):
 b=body();e=b['extensions'][0];l=b['extensions'][1]
 if name=='rehashed anchor':e['events'][0]['dossierHistorySha256']='0'*64
 elif name=='graph unknown':e['events'][0]['payload']['prerequisite']='unknown-item'
 elif name=='graph cycle':
  event=copy.deepcopy(e['events'][0]);event['payload']={'downstream':'scope','prerequisite':'register'};e['events'].insert(1,event)
 elif name=='graph confirm early':
  d=b['workspace']['projects'][0]
  for ev in e['events'][:2]:ev['dossierSeq']=1;ev['dossierHistorySha256']=digest(d['history'][:1])
 elif name=='legacy missing witness':l['events'][1]['payload']['witnesses']=[]
 elif name=='legacy future witness':l['events'][1]['payload']['witnesses'][0]['initialSeq']=999
 elif name=='legacy bool count':l['events'][1]['payload']['legacyRegister']['milestones'][0]['initialSnapshot']['counts']['total']=True
 elif name=='unknown discard':
  event=copy.deepcopy(e['events'][0]);event['kind']='graph_discard';event['payload']={'itemId':'unknown-item'};e['events'].insert(1,event)
 elif name=='route uri':e['events'][0]['note']='édata:text/plain,payload'
 elif name=='reserved milestone':e['events'][2]['payload']['id']='constructor'
 elif name=='duplicate project extension':b['extensions'].append(copy.deepcopy(e))
 else:
  d=_reopen_same_ms(b)
  for ev in e['events'][-2:]:ev['dossierSeq']=11;ev['dossierHistorySha256']=digest(d['history'])
 for ent in b['extensions']:rechain(ent)
 add(name,b)
subprocess.run(['node',str(ROOT/'scripts/check_workspace_v2_corpus.mjs'),str(ROOT/'frontend/src/components')],
               input=json.dumps(cases,ensure_ascii=False),text=True,check=True,timeout=60)
