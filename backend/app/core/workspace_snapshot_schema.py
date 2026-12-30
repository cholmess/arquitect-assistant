"""Strict metadata schema and deterministic replay of the reviewed local model.
Self-reported events and hashes still do not establish provenance or approval.
"""
import copy
import json
import re
import unicodedata
from datetime import date,datetime
from pathlib import Path
from .server_workspace import WorkspaceInputError,HASH

WORKSPACE_SCHEMA='project-workspace/v1'
RETAIL_TEMPLATES={'cl_retail_scope_contract','cl_retail_exempt_5121','cl_retail_obra_menor_5141b','cl_retail_housing_change_destination','cl_retail_recepcion_om_1b'}
TEMPLATES={'technical_delivery','application_dossier','cl_dom_obra_nueva','bounded_change','prospect_feasibility'}|RETAIL_TEMPLATES
PHASES={'scope','design','coordination','issue','submission','pre_grant'}
DISCIPLINES={'coordination','administrative','urbanism','architecture','structure','electricity','telecommunications','water','sewer','stormwater','hvac','fire','waste','gas','vertical_transport','mobility','costs','authority','other'}
STATUS={'missing','received','review_required','reviewed','submitted','not_applicable'}
ACTIONS={'applicable','reviewed','submitted','review_required','not_applicable','reopen'}
EMPTY_HASH='e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
ID=re.compile(r'[a-zA-Z0-9_-]{1,80}\Z')
RESERVED={'__proto__','constructor','prototype'}
STAMP=re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z\Z')
DATE=re.compile(r'\d{4}-\d{2}-\d{2}\Z')
DATA_URI=re.compile(r'\bdata:[^\s,]{0,200},',re.I)
OPAQUE_TEXT=re.compile(r'[A-Za-z0-9+/_=-]{256,}')
EDIT_FIELDS={'title','description','phase','discipline','required','owner','role','revision','dueDate'}
PROJECT_FIELDS={'name','code','owner','dueDate'}
ITEM_FIELDS=EDIT_FIELDS|{'id','applicability','applicabilityDecision','sourceRef','custom','status','evidence','review','submission','na','archived'}
MAX_PROJECTS=30
MAX_ITEMS=200
MAX_HISTORY=5000
MAX_EVIDENCE=20
MAX_EVIDENCE_FILE=50*1024*1024
SEEDS=json.loads(Path(__file__).with_name('workspace_templates_v1.json').read_text(encoding='utf-8'))


def require(ok):
    if not ok:raise WorkspaceInputError('Metadatos de cartera incompatibles con project-workspace/v1.')


def keys(value,expected):return isinstance(value,dict) and set(value)==set(expected)
def member(value,allowed):return isinstance(value,str) and value in allowed

def identifier(value):return isinstance(value,str) and ID.fullmatch(value) is not None and value.lower() not in RESERVED

def text(value,max_len,empty=False):
    if not isinstance(value,str) or value!=value.strip() or (not empty and not value):return False
    if any(unicodedata.category(c) in ('Cc','Cf','Cs') or c in '\u2028\u2029' for c in value):return False
    # No binary/data URI field; also reject long opaque encoded runs in notes.
    if DATA_URI.search(value) or OPAQUE_TEXT.search(value):return False
    return len(value.encode('utf-16-le'))//2<=max_len


def route_text(value,max_len):
    # Route-specific text cannot conceal a data URI behind a Unicode prefix,
    # where Python and browser regex word-boundary semantics differ.
    return text(value,max_len) and not re.search(r"data:[^\s,]{0,200},",value,re.I)


def timestamp(value):
    if not isinstance(value,str) or not STAMP.fullmatch(value):return False
    try:datetime.fromisoformat(value.replace('Z','+00:00'));return True
    except ValueError:return False


def due_date(value):
    if value=='':return True
    if not isinstance(value,str) or not DATE.fullmatch(value):return False
    try:date.fromisoformat(value);return True
    except ValueError:return False


def hash_value(v):return isinstance(v,str) and HASH.fullmatch(v) is not None


def hashes(values):
    return (isinstance(values,list) and len(values)<=MAX_EVIDENCE and all(hash_value(v) and v!=EMPTY_HASH for v in values)
            and values==sorted(set(values)))


def evidence(e):
    require(keys(e,('name','sha256','bytes','mime','revision','at')) and text(e['name'],255)
            and hash_value(e['sha256']) and e['sha256']!=EMPTY_HASH
            and type(e['bytes']) is int and 0<e['bytes']<=MAX_EVIDENCE_FILE
            and text(e['mime'],150,True) and text(e['revision'],80) and timestamp(e['at']))


def actor_reason(decision):
    require(keys(decision,('actor','at','reason')) and text(decision['actor'],120)
            and timestamp(decision['at']) and text(decision['reason'],1000))


def project_fields(value):
    require(keys(value,PROJECT_FIELDS) and text(value['name'],120) and text(value['code'],80,True)
            and text(value['owner'],120,True) and due_date(value['dueDate']))


def edit_fields(value):
    require(keys(value,EDIT_FIELDS) and text(value['title'],180) and text(value['description'],1000,True)
            and member(value['phase'],PHASES) and member(value['discipline'],DISCIPLINES)
            and type(value['required']) is bool and text(value['owner'],120,True) and text(value['role'],120,True)
            and text(value['revision'],80,True) and due_date(value['dueDate']))


def bound_decision(value,item,field,current_hashes):
    require(keys(value,('actor','at',field,'revision','hashes')) and text(value['actor'],120)
            and timestamp(value['at']) and text(value[field],1000) and value['revision']==item['revision']
            and hashes(value['hashes']) and value['hashes']==current_hashes and bool(current_hashes))


def item(value):
    require(keys(value,ITEM_FIELDS) and identifier(value['id']) and member(value['applicability'],{'base','conditional','custom'})
            and text(value['sourceRef'],250,True) and type(value['custom']) is bool and member(value['status'],STATUS)
            and isinstance(value['evidence'],list) and len(value['evidence'])<=MAX_EVIDENCE)
    edit_fields({k:value[k] for k in EDIT_FIELDS})
    for e in value['evidence']:evidence(e)
    refs={(e['revision'],e['sha256']) for e in value['evidence']};require(len(refs)==len(value['evidence']))
    current=sorted(e['sha256'] for e in value['evidence'] if e['revision']==value['revision'])
    status=value['status']
    if value['applicabilityDecision'] is not None:
        require(value['applicability']=='conditional' and status!='not_applicable');actor_reason(value['applicabilityDecision'])
    if value['applicability']=='conditional' and status in ('reviewed','submitted'):require(value['applicabilityDecision'] is not None)
    if status in ('received','reviewed','submitted'):require(bool(current))
    if status in ('reviewed','submitted'):
        require(text(value['owner'],120));bound_decision(value['review'],value,'note',current)
    else:require(value['review'] is None)
    if status=='submitted':bound_decision(value['submission'],value,'reference',current)
    else:require(value['submission'] is None)
    if status=='not_applicable':actor_reason(value['na'])
    else:require(value['na'] is None)
    if value['archived'] is not None:require(value['custom']);actor_reason(value['archived'])


def event(entry,i,ids,project):
    require(keys(entry,('seq','at','actor','type','itemId','details')) and type(entry['seq']) is int and entry['seq']==i+1
            and timestamp(entry['at']) and text(entry['actor'],120) and keys(entry['details'],('summary','data'))
            and text(entry['details']['summary'],1000))
    kind=entry['type'];item_id=entry['itemId'];data=entry['details']['data']
    if kind in ('created','project_edited','project_archived','project_restored','discipline_added'):require(item_id is None)
    else:require(identifier(item_id) and item_id in ids)
    if kind=='created':
        needs_route=project['template'] in RETAIL_TEMPLATES
        expected=PROJECT_FIELDS|{'id','template'}|({'routeConfirmation'} if needs_route else set())
        require(i==0 and keys(data,expected) and data['id']==project['id'] and data['template']==project['template'])
        project_fields({k:data[k] for k in PROJECT_FIELDS})
        if needs_route:
            route=data['routeConfirmation']
            require(keys(route,('confirmed','professional','reference')) and route['confirmed'] is True and route_text(route['professional'],120) and route_text(route['reference'],1000)
                    and route_text(entry['actor'],120) and entry['actor']!='Usuario local (no autenticado)')
    else:require(i>0)
    if kind=='created':return
    if kind=='project_edited':
        require(keys(data,('before','after')));project_fields(data['before']);project_fields(data['after'])
    elif kind in ('project_archived','project_restored'):require(keys(data,()))
    elif kind=='discipline_added':
        require(keys(data,('discipline','items')) and member(data['discipline'],DISCIPLINES) and isinstance(data['items'],list)
                and len(data['items'])==4 and all(identifier(x) and x in ids for x in data['items']) and len(set(data['items']))==4)
    elif kind=='item_added':edit_fields(data)
    elif kind=='item_edited':
        require(keys(data,('before','after','priorStatus')) and member(data['priorStatus'],STATUS));edit_fields(data['before']);edit_fields(data['after'])
    elif kind=='evidence_attached':
        require(keys(data,('evidence','priorStatus')) and member(data['priorStatus'],STATUS));evidence(data['evidence'])
    elif kind=='status_changed':
        require(keys(data,('action','from','to','revision','evidenceHashes')) and member(data['action'],ACTIONS)
                and member(data['from'],STATUS) and member(data['to'],STATUS) and text(data['revision'],80,True) and hashes(data['evidenceHashes']))
    elif kind=='item_archived':require(keys(data,('title','status')) and text(data['title'],180) and member(data['status'],STATUS))
    else:require(False)


def _current(item):
    return sorted(e['sha256'] for e in item['evidence'] if e['revision']==item['revision'])


def _initial_status(item):
    return 'received' if _current(item) else 'missing'


def _reset(item,status=None):
    return {**item,'status':status if status is not None else _initial_status(item),'review':None,'submission':None,'na':None}


def _project_fields(project):
    return {k:project[k] for k in PROJECT_FIELDS}


def _edit_fields(item):
    return {k:item[k] for k in EDIT_FIELDS}


def _transition(item,action,actor,reason,at):
    if action=='applicable':
        require(item['applicability']=='conditional' and item['applicabilityDecision'] is None)
        return {**(_reset(item) if item['status']=='not_applicable' else item),'applicabilityDecision':{'actor':actor,'at':at,'reason':reason}}
    if action=='reviewed':
        require(item['applicability']!='conditional' or item['applicabilityDecision'] is not None)
        require(item['status'] in ('received','review_required') and bool(_current(item)) and text(item['owner'],120) and text(item['revision'],80))
        return {**_reset(item,'reviewed'),'review':{'actor':actor,'at':at,'note':reason,'revision':item['revision'],'hashes':_current(item)}}
    if action=='submitted':
        require(item['status']=='reviewed')
        return {**item,'status':'submitted','submission':{'actor':actor,'at':at,'reference':reason,'revision':item['revision'],'hashes':_current(item)}}
    if action=='review_required':
        require(item['status']!='not_applicable')
        return _reset(item,'review_required')
    if action=='not_applicable':
        return {**_reset(item,'not_applicable'),'applicabilityDecision':None,'na':{'actor':actor,'at':at,'reason':reason}}
    require(action=='reopen')
    return _reset(item)


def replay(value,*,capture_seq=None):
    """Mirror reviewed JS replay; reject snapshots that client would reject.
    This detects inconsistent state/events, not a coherent fabricated history.
    """
    history=value['history'];first=history[0];seed=first['details']['data']
    template=SEEDS['templates'][seed['template']]
    project={**{k:v for k,v in seed.items() if k!='routeConfirmation'},'createdAt':first['at'],'updatedAt':first['at'],'archivedAt':None}
    items=copy.deepcopy(template['items'])
    active=list(template['activeDisciplines'])
    positions={row['id']:i for i,row in enumerate(items)}

    def capture():
        # Detached plain JSON state. Deep-copy before continuing replay; later
        # project edits and nested evidence/history must not mutate this view.
        return copy.deepcopy({'project':project,'activeDisciplines':active,
                              'items':items,'history':history[:capture_seq]})

    captured=capture() if capture_seq==1 else None
    for e in history[1:]:
        kind=e['type'];data=e['details']['data'];reason=e['details']['summary'];actor=e['actor'];at=e['at'];item_id=e['itemId']
        require(not project['archivedAt'] or kind=='project_restored')
        if kind=='project_edited':
            require(data['before']==_project_fields(project))
            project={**project,**data['after']}
        elif kind in ('project_archived','project_restored'):
            archived=kind=='project_archived'
            require(bool(project['archivedAt'])!=archived)
            project['archivedAt']=at if archived else None
        elif kind=='discipline_added':
            discipline=data['discipline']
            require(discipline not in active and discipline in SEEDS['disciplineItems'])
            generated=copy.deepcopy(SEEDS['disciplineItems'][discipline])
            require(data['items']==[i['id'] for i in generated] and len(items)+len(generated)<=MAX_ITEMS)
            for row in generated:
                require(row['id'] not in positions)
                positions[row['id']]=len(items);items.append(row)
            active.append(discipline)
        elif kind=='item_added':
            require(item_id==f"custom-{e['seq']}-{len(items)}" and item_id not in positions and len(items)<MAX_ITEMS)
            row={**data,'id':item_id,'applicability':'custom','applicabilityDecision':None,'sourceRef':'','custom':True,
                 'status':'missing','evidence':[],'review':None,'submission':None,'na':None,'archived':None}
            item(row);positions[item_id]=len(items);items.append(row)
            if row['discipline'] not in active:active.append(row['discipline'])
        else:
            require(item_id in positions)
            row=items[positions[item_id]];require(row['archived'] is None)
            if kind=='item_edited':
                require(data['before']==_edit_fields(row) and data['priorStatus']==row['status'] and data['after']!=data['before'])
                updated=_reset({**row,**data['after'],'applicabilityDecision':None})
            elif kind=='evidence_attached':
                ev=data['evidence'];require(data['priorStatus']==row['status'] and row['status']!='not_applicable'
                    and row['revision']==ev['revision'] and len(row['evidence'])<MAX_EVIDENCE
                    and not any(v['revision']==ev['revision'] and v['sha256']==ev['sha256'] for v in row['evidence']))
                updated=_reset({**row,'evidence':[*row['evidence'],ev]},'received')
            elif kind=='status_changed':
                require(data['from']==row['status'] and data['revision']==row['revision'] and data['evidenceHashes']==_current(row))
                updated=_transition(row,data['action'],actor,reason,at)
                require(updated['status']==data['to'])
            else:
                require(kind=='item_archived' and row['custom'] and data['title']==row['title'] and data['status']==row['status'])
                updated={**row,'archived':{'actor':actor,'at':at,'reason':reason}}
            item(updated);items[positions[item_id]]=updated
            if updated['discipline'] not in active:active.append(updated['discipline'])
        project['updatedAt']=at
        if e['seq']==capture_seq:captured=capture()
    require(project==value['project'] and items==value['items'] and active==value['activeDisciplines'])
    return captured


def dossier(value,*,capture_seq=None):
    require(keys(value,('project','activeDisciplines','items','history')))
    project=value['project'];require(keys(project,PROJECT_FIELDS|{'id','template','createdAt','updatedAt','archivedAt'})
                and identifier(project['id']) and member(project['template'],TEMPLATES) and timestamp(project['createdAt'])
                and timestamp(project['updatedAt']) and (project['archivedAt'] is None or timestamp(project['archivedAt'])))
    project_fields({k:project[k] for k in PROJECT_FIELDS})
    disciplines=value['activeDisciplines'];require(isinstance(disciplines,list) and len(disciplines)<=len(DISCIPLINES)
                and all(member(x,DISCIPLINES) for x in disciplines) and len(set(disciplines))==len(disciplines))
    items=value['items'];require(isinstance(items,list) and 1<=len(items)<=MAX_ITEMS)
    for row in items:item(row)
    ids={row['id'] for row in items};require(len(ids)==len(items))
    history=value['history'];require(isinstance(history,list) and 1<=len(history)<=MAX_HISTORY)
    for i,record in enumerate(history):event(record,i,ids,project)
    require(history[0]['type']=='created' and project['createdAt']==history[0]['at'] and project['updatedAt']==history[-1]['at'])
    return replay(value,capture_seq=capture_seq)


def dossier_at_history(value,seq):
    """Return exact v1 dossier prefix reconstructed by the verified replay.

    Validate the full supplied dossier, including its tail and final state,
    before exposing any prefix. The returned JSON data are detached from input
    and replay seeds (no mutation of source or future history). Not a trusted
    identity or signature. Invalid indices and malformed snapshots fail closed.
    """
    require(type(seq) is int and 1<=seq<=MAX_HISTORY)
    require(isinstance(value,dict) and isinstance(value.get('history'),list) and seq<=len(value['history']))
    captured=dossier(value,capture_seq=seq)
    require(captured is not None)
    return captured


def validate_workspace_snapshot(value):
    require(keys(value,('schema','projects','selectedId','updatedAt')) and value['schema']==WORKSPACE_SCHEMA
            and isinstance(value['projects'],list) and len(value['projects'])<=MAX_PROJECTS and timestamp(value['updatedAt']))
    for project in value['projects']:dossier(project)
    ids={d['project']['id'] for d in value['projects']}
    require(len(ids)==len(value['projects']) and (value['selectedId'] is None or identifier(value['selectedId']) and value['selectedId'] in ids))
    return value
