"""EXPERIMENTAL offline Python parity validator for workspace v2 extension ledger.

Not registered in the HTTP app, not a storage format accepted by v1 endpoints.
Every graph decision and milestone witness is reconstructed from actual v1
history, not a caller-provided derived snapshot. Hashes are not identity proof.
"""
import copy
import hashlib
import re

from .server_workspace import canonical_json, strict_json, WorkspaceInputError
from .workspace_snapshot_schema import (
    dossier_at_history, validate_workspace_snapshot, keys, identifier, text,
    timestamp, due_date, HASH,
)

V2_SCHEMA='project-workspace/v2'
GRAPH_SCHEMA='dossier-dependencies/v1'
MILESTONE_SCHEMA='contract-milestones/v1'
MAX_V2_BYTES=8*1024*1024
MAX_V2_LOCAL_BYTES=4*1024*1024
MAX_EXTENSION_EVENTS=500
MAX_TOTAL_EXTENSION_EVENTS=1000
MAX_HISTORY_PREFIXES=128
MAX_HISTORY_EVENT_VISITS=100_000
MAX_HISTORY_CACHE_BYTES=16*1024*1024
MAX_DERIVED_REPLAY_BYTES=128*1024*1024
MAX_DERIVED_STATE_BYTES=8*1024*1024
MAX_GRAPH_CONFIRMATION_HASH_WORK=50_000
MAX_GRAPH_BYTES=1024*1024
MAX_EDGES=800
MAX_MILESTONES=24
MAX_SELECTED=100
MAX_MILESTONE_EVENTS=40
MAX_REGISTER_BYTES=4*1024*1024
MAX_RECEIPT_BYTES=20*1024*1024
MAX_SAFE_INT=2**53-1
KINDS={'graph_migrate','graph_add','graph_remove','graph_confirm','graph_discard',
       'milestones_migrate','milestone_add','milestone_append'}
EVENT_KEYS={'seq','dossierSeq','dossierHistorySha256','kind','actor','at','note','payload','previousEventSha256','eventSha256'}
MILESTONE_EVENT_KEYS={'seq','kind','recordedAt','actor','note','declaredDate','externalParty','reference','receipt','decision',
                      'readinessEventSha256','submissionEventSha256','snapshot','previousEventSha256','eventSha256'}
RESERVED={'__proto__','constructor','prototype'}


def require(condition):
    if not condition:raise WorkspaceInputError('Metadatos o historial de cartera v2 incompatibles.')


def _int(v,lo=0,hi=MAX_SAFE_INT):
    return type(v) is int and lo<=v<=hi


def _hash(v):
    return isinstance(v,str) and HASH.fullmatch(v) is not None


def _one_of(v,choices):
    return isinstance(v,str) and v in choices


def _safe_tree(value,depth=0):
    # All admitted v2 fields are JSON primitives, bounded integers and known
    # keys. Reject unsafe keys and noninteger numbers before canonical hashing.
    require(depth<32)
    if value is None or isinstance(value,(str,bool)):return
    if type(value) is int:require(-MAX_SAFE_INT<=value<=MAX_SAFE_INT);return
    if isinstance(value,list):
        for child in value:_safe_tree(child,depth+1)
        return
    require(isinstance(value,dict))
    for key,child in value.items():
        require(isinstance(key,str) and key.lower() not in RESERVED)
        _safe_tree(child,depth+1)


def _canonical(v):
    _safe_tree(v)
    return canonical_json(v)


def _digest(v):
    return hashlib.sha256(_canonical(v)).hexdigest()


def _equal(a,b):
    # Python bool == int (False == 0) is not JSON semantic equality.
    return _canonical(a)==_canonical(b)


def _without(v,key):
    return {k:x for k,x in v.items() if k!=key}


def _ref(d):
    return {'id':d['project']['id'],'createdAt':d['project']['createdAt']}


def _metadata(v,n,empty=False):
    # v2 server-side candidate retains no source bytes. The legacy graph/
    # milestone UI may admit more text; parity is intentionally fail closed
    # on data-URI/base64-like content before any storage activation.
    return text(v,n,empty) and not re.search(r'data:[^\s,]{0,200},',v,re.I)


def _date(v):
    return isinstance(v,str) and bool(v) and due_date(v)


class _HistoryBudget:
    def __init__(self):
        self.prefixes=self.visits=self.bytes=self.derived_replay=self.graph_work=0

    def charge(self,history_length):
        self.prefixes+=1;self.visits+=history_length
        require(self.prefixes<=MAX_HISTORY_PREFIXES and self.visits<=MAX_HISTORY_EVENT_VISITS)

    def capture(self,state):
        self.bytes+=len(_canonical(state))
        require(self.bytes<=MAX_HISTORY_CACHE_BYTES)

    def derive(self,state):
        self.derived_replay+=len(_canonical(state))
        require(self.derived_replay<=MAX_DERIVED_REPLAY_BYTES)

    def graph_confirmation(self,h):
        self.graph_work+=2*len(h['items'])
        require(self.graph_work<=MAX_GRAPH_CONFIRMATION_HASH_WORK)
        self.derive(h)


def _history_context(d,budget):
    cache={}
    def get(seq):
        require(_int(seq,1,len(d['history'])))
        if seq not in cache:
            budget.charge(len(d['history']))
            h=d if seq==len(d['history']) else dossier_at_history(d,seq)
            require(_equal(_ref(h),_ref(d)) and _equal(h['history'],d['history'][:seq]))
            budget.capture(h)
            cache[seq]=(h,_digest(h['history']))
        return cache[seq]
    return get


def _graph(d):
    return {'schema':GRAPH_SCHEMA,'projectId':d['project']['id'],'projectCreatedAt':d['project']['createdAt'],
            'sequence':0,'edges':[],'scopeMarks':[],'confirmations':[]}


def _topology(g,nodes):
    parents={node:[] for node in nodes}
    for edge in g['edges']:parents[edge['downstream']].append(edge)
    visiting=set();finished=set();order=[]
    def visit(node):
        require(node not in visiting)
        if node in finished:return
        visiting.add(node)
        for edge in parents[node]:visit(edge['prerequisite'])
        visiting.remove(node);finished.add(node);order.append(node)
    for n in nodes:visit(n)
    return parents,order


def _graph_valid(g,d):
    require(keys(g,('schema','projectId','projectCreatedAt','sequence','edges','scopeMarks','confirmations'))
            and g['schema']==GRAPH_SCHEMA and g['projectId']==d['project']['id']
            and g['projectCreatedAt']==d['project']['createdAt'] and _int(g['sequence'])
            and isinstance(g['edges'],list) and len(g['edges'])<=MAX_EDGES
            and isinstance(g['scopeMarks'],list) and len(g['scopeMarks'])<=200
            and isinstance(g['confirmations'],list) and len(g['confirmations'])<=200)
    nodes={item['id'] for item in d['items']};pairs=set();numbers=set()
    for e in g['edges']:
        require(keys(e,('downstream','prerequisite','sequence','actor','reason','at'))
                and identifier(e['downstream']) and e['downstream'] in nodes
                and identifier(e['prerequisite']) and e['prerequisite'] in nodes
                and e['downstream']!=e['prerequisite']
                and _int(e['sequence'],1,g['sequence']) and _metadata(e['actor'],120)
                and _metadata(e['reason'],1000) and timestamp(e['at']))
        pair=(e['downstream'],e['prerequisite'])
        require(pair not in pairs and e['sequence'] not in numbers)
        pairs.add(pair);numbers.add(e['sequence'])
    marks={}
    for m in g['scopeMarks']:
        require(keys(m,('itemId','sequence','actor','reason','at')) and identifier(m['itemId'])
                and m['itemId'] in nodes and m['itemId'] not in marks and _int(m['sequence'],1,g['sequence'])
                and _metadata(m['actor'],120) and _metadata(m['reason'],1000) and timestamp(m['at']))
        marks[m['itemId']]=m
    for e in g['edges']:
        require(e['downstream'] in marks and marks[e['downstream']]['sequence']>=e['sequence'])
    acks=set()
    for c in g['confirmations']:
        require(keys(c,('itemId','fingerprint','actor','reason','at')) and identifier(c['itemId'])
                and c['itemId'] in nodes and c['itemId'] not in acks and _hash(c['fingerprint'])
                and _metadata(c['actor'],120) and _metadata(c['reason'],1000) and timestamp(c['at']))
        acks.add(c['itemId'])
    require(len(_canonical(g))<=MAX_GRAPH_BYTES-100)
    _topology(g,nodes)
    return g


def _item_status(item):
    # Items originate only in the fully validated historical v1 replay.
    # Thus reviewed/submitted states already have matching lifecycle records.
    status=item['status']
    valid_na=status=='not_applicable'
    pending=item['applicability']=='conditional' and not valid_na and item['applicabilityDecision'] is None
    current=sum(1 for e in item['evidence'] if e['revision']==item['revision'])
    reviewed=status in ('reviewed','submitted')
    eligible=item['required'] and item['archived'] is None and not valid_na
    return valid_na,pending,current,reviewed,eligible


def _graph_rows(g,d):
    items={i['id']:i for i in d['items']};parents,order=_topology(g,items)
    latest={e['itemId']:{'index':index,'event':e} for index,e in enumerate(d['history']) if e['itemId'] is not None}
    inputs={n:_digest({'item':i,'lastEvent':latest.get(n)}) for n,i in items.items()}
    marks={m['itemId']:m for m in g['scopeMarks']}
    confirmed={c['itemId']:c for c in g['confirmations']}
    rows={}
    for n in order:
        i=items[n]
        edges=sorted(parents[n],key=lambda e:e['downstream']+'|'+e['prerequisite'])
        upstream=[rows[e['prerequisite']] for e in edges]
        fingerprint=_digest({'item':inputs[n],'scopeMark':marks.get(n),
                             'dependencies':[{'edge':e,'fingerprint':r['fingerprint']} for e,r in zip(edges,upstream)]})
        c=confirmed.get(n);needs=n in marks or c is not None
        fresh=c is not None and c['fingerprint']==fingerprint
        na,pending,_,reviewed,_=_item_status(i)
        own_block=i['archived'] is not None or pending or not (na or reviewed)
        upstream_blockers={b for r in upstream if not r['ready'] for b in r['rootBlockers']}
        can_confirm=not own_block and not upstream_blockers and needs and not fresh
        self_block=own_block or (not upstream_blockers and needs and not fresh)
        root=upstream_blockers|({n} if self_block else set())
        rows[n]={'fingerprint':fingerprint,'canConfirm':can_confirm,'rootBlockers':root,'ready':not root}
    return rows


def _graph_operation(g,d,e):
    kind=e['kind'];p=e['payload'];actor=e['actor'];note=e['note'];at=e['at']
    g=copy.deepcopy(g)
    g['sequence']+=1
    if kind in ('graph_add','graph_remove'):
        require(keys(p,('downstream','prerequisite')) and identifier(p['downstream']) and identifier(p['prerequisite']))
        down,up=p['downstream'],p['prerequisite']
        if kind=='graph_add':
            active={i['id'] for i in d['items'] if i['archived'] is None}
            require(down in active and up in active)
            g['edges'].append({'downstream':down,'prerequisite':up,'sequence':g['sequence'],'actor':actor,'reason':note,'at':at})
        else:
            require(any(x['downstream']==down and x['prerequisite']==up for x in g['edges']))
            g['edges']=[x for x in g['edges'] if (x['downstream'],x['prerequisite'])!=(down,up)]
        g['scopeMarks']=[m for m in g['scopeMarks'] if m['itemId']!=down]+[
            {'itemId':down,'sequence':g['sequence'],'actor':actor,'reason':note,'at':at}]
    else:
        require(keys(p,('itemId',)) and identifier(p['itemId']))
        item_id=p['itemId']
        if kind=='graph_confirm':
            # sequence is not a fingerprint input, so pre-increment doesn't
            # alter the existing graph's exact semantic confirmation.
            row=_graph_rows(g,d).get(item_id)
            require(row is not None and row['canConfirm'])
            g['confirmations']=[c for c in g['confirmations'] if c['itemId']!=item_id]+[
                {'itemId':item_id,'fingerprint':row['fingerprint'],'actor':actor,'reason':note,'at':at}]
        else:
            require(kind=='graph_discard' and any(i['id']==item_id and i['archived'] is not None for i in d['items'])
                    and (any(c['itemId']==item_id for c in g['confirmations']) or any(m['itemId']==item_id for m in g['scopeMarks']))
                    and not any(x['downstream']==item_id for x in g['edges']))
            g['scopeMarks']=[m for m in g['scopeMarks'] if m['itemId']!=item_id]
            g['confirmations']=[c for c in g['confirmations'] if c['itemId']!=item_id]
    return _graph_valid(g,d)


def _milestones(d):
    return {'schema':MILESTONE_SCHEMA,'project':_ref(d),'milestones':[]}


def _selected(ids):
    return isinstance(ids,list) and 1<=len(ids)<=MAX_SELECTED and all(identifier(x) for x in ids) and len(set(ids))==len(ids)


def _capture(d,ids):
    require(_selected(ids))
    by_id={i['id']:i for i in d['items']}
    items=copy.deepcopy([by_id.get(n,{'id':n,'missing':True}) for n in sorted(ids)])
    rows=[]
    for i in items:
        if i.get('missing'):
            rows.append({'id':i['id'],'title':'Ítem no encontrado','eligible':False,'present':False,'ready':False,
                         'submitted':False,'reason':'Ítem ausente del expediente'})
            continue
        _,pending,current,reviewed,eligible=_item_status(i)
        rows.append({'id':i['id'],'title':i['title'],'eligible':eligible,'present':eligible and current>0,
                     'ready':eligible and reviewed and not pending,
                     'submitted':eligible and i['status']=='submitted' and not pending,
                     'reason':'Ya no es requerido activo / aplica N/A' if not eligible else 'Confirmar aplicabilidad' if pending
                     else 'Sin evidencia vigente' if not current else 'Revisión documental pendiente' if not reviewed else ''})
    counts={'rows':rows,'total':len(rows),'present':sum(x['present'] for x in rows),'reviewReady':sum(x['ready'] for x in rows),
            'submitted':sum(x['submitted'] for x in rows),'unavailable':sum(not x['eligible'] for x in rows)}
    version=_digest({'project':_ref(d),'items':[ _without(_without(i,'status'),'submission') for i in items]})
    submission=_digest({'versionSha256':version,'items':[{'id':i['id'],'status':i.get('status','missing'),'submission':i.get('submission')} for i in items]})
    data={'project':_ref(d),'items':items,'versionSha256':version,'submissionSha256':submission}
    return {**data,'snapshotSha256':_digest(data),'counts':counts}


def _all_ready(s):
    c=s['counts'];return c['total']>0 and c['reviewReady']==c['total'] and c['unavailable']==0


def _all_submitted(s):
    return _all_ready(s) and s['counts']['submitted']==s['counts']['total']


def _receipt(r):
    if not keys(r,('sha256','name','bytes','source')) or not _hash(r['sha256']):return False
    if r['source']=='declared_sha256':return r['name']=='' and r['bytes'] is None
    return r['source']=='file_hashed_in_browser' and _metadata(r['name'],255) and _int(r['bytes'],1,MAX_RECEIPT_BYTES)


def _last(events,kind):
    return next((e for e in reversed(events) if e['kind']==kind),None)


def _milestone_definition(m):
    require(keys(m,('id','name','dueDate','contractRef','itemIds','created','initialSnapshot','events'))
            and identifier(m['id']) and _metadata(m['name'],180) and _date(m['dueDate']) and _metadata(m['contractRef'],250)
            and _selected(m['itemIds']) and m['itemIds']==sorted(m['itemIds'])
            and keys(m['created'],('actor','recordedAt','note')) and _metadata(m['created']['actor'],120)
            and timestamp(m['created']['recordedAt']) and _metadata(m['created']['note'],1000)
            and isinstance(m['events'],list) and len(m['events'])<=MAX_MILESTONE_EVENTS)


def _check_milestone_event(e,prior,readiness,submission,index,created):
    require(keys(e,MILESTONE_EVENT_KEYS) and type(e['seq']) is int and e['seq']==index+1
            and _one_of(e['kind'],('readiness','submission','decision')) and timestamp(e['recordedAt'])
            and _metadata(e['actor'],120) and _metadata(e['note'],1000)
            and e['previousEventSha256']==(prior['eventSha256'] if prior else None)
            and e['recordedAt']>=(prior['recordedAt'] if prior else created)
            and _hash(e['eventSha256']) and _digest(_without(e,'eventSha256'))==e['eventSha256'])
    s=e['snapshot']
    if e['kind']=='readiness':
        require(_all_ready(s) and all(e[k] is None for k in ('declaredDate','externalParty','reference','receipt','decision','readinessEventSha256','submissionEventSha256')))
    elif e['kind']=='submission':
        require(_all_submitted(s) and readiness is not None and s['versionSha256']==readiness['snapshot']['versionSha256']
                and e['readinessEventSha256']==readiness['eventSha256'] and _date(e['declaredDate'])
                and _metadata(e['externalParty'],160) and _metadata(e['reference'],250)
                and (e['receipt'] is None or _receipt(e['receipt'])) and e['decision'] is None and e['submissionEventSha256'] is None)
    else:
        require(_all_submitted(s) and submission is not None and s['submissionSha256']==submission['snapshot']['submissionSha256']
                and e['submissionEventSha256']==submission['eventSha256'] and e['readinessEventSha256']==submission['readinessEventSha256']
                and _date(e['declaredDate']) and e['declaredDate']>=submission['declaredDate']
                and _metadata(e['externalParty'],160) and _metadata(e['reference'],250)
                and _receipt(e['receipt']) and _one_of(e['decision'],('accepted','conditional','not_accepted')))


def _register_shape(r,d):
    require(keys(r,('schema','project','milestones')) and r['schema']==MILESTONE_SCHEMA and r['project']==_ref(d)
            and isinstance(r['milestones'],list) and len(r['milestones'])<=MAX_MILESTONES
            and len(_canonical(r))<=MAX_REGISTER_BYTES)
    ids=set();known={i['id'] for i in d['items']}
    for m in r['milestones']:
        _milestone_definition(m)
        require(m['id'] not in ids and set(m['itemIds'])<=known)
        ids.add(m['id'])
    return r


def _stage_history_current(d,ids,anchor_seq,target_seq,kind):
    if not _int(anchor_seq,1,target_seq):return False
    selected=set(ids)
    return not any(e['itemId'] in selected and not (kind=='readiness' and e['type']=='status_changed'
                    and e['details']['data']['action']=='submitted')
                   for e in d['history'][anchor_seq:target_seq])


def _stage_cursor(m,e,seq,d,anchors):
    if e['kind'] in ('submission','decision'):
        kind='readiness' if e['kind']=='submission' else 'submission'
        ref=e['readinessEventSha256'] if kind=='readiness' else e['submissionEventSha256']
        require(_stage_history_current(d,m['itemIds'],anchors.get((m['id'],ref)),seq,kind))
    anchors[(m['id'],e['eventSha256'])]=seq


def _milestone_freshness(r,d,anchors):
    rows=[]
    for m in r['milestones'] if r is not None else []:
        row={'id':m['id']}
        for kind in ('readiness','submission','decision'):
            e=_last(m['events'],kind)
            if e is None:row[kind]=None;continue
            seq=anchors.get((m['id'],e['eventSha256']))
            row[kind]={'anchorSeq':seq,'historyCurrent':_stage_history_current(d,m['itemIds'],seq,len(d['history']),kind)}
        rows.append(row)
    return rows


def _migrate_milestones(r,witnesses,d,context,max_seq,anchors):
    _register_shape(r,d)
    require(isinstance(witnesses,list) and len(witnesses)==len(r['milestones']))
    by_id={m['id']:m for m in r['milestones']};used=set()
    for w in witnesses:
        require(keys(w,('id','initialSeq','eventSeqs')) and identifier(w['id'])
                and w['id'] in by_id and w['id'] not in used)
        used.add(w['id']);m=by_id[w['id']]
        require(isinstance(w['eventSeqs'],list) and len(w['eventSeqs'])==len(m['events']))
        seqs=[w['initialSeq'],*w['eventSeqs']]
        snapshots=[m['initialSnapshot'],*[e.get('snapshot') if isinstance(e,dict) else None for e in m['events']]]
        previous=0
        for seq,s in zip(seqs,snapshots):
            require(_int(seq,max(1,previous),max_seq));previous=seq
            h,_=context(seq)
            require(h['project']['archivedAt'] is None and _equal(_capture(h,m['itemIds']),s))
        require(m['initialSnapshot']['counts']['unavailable']==0)
        prior=readiness=submission=None
        for index,e in enumerate(m['events']):
            _check_milestone_event(e,prior,readiness,submission,index,m['created']['recordedAt'])
            _stage_cursor(m,e,seqs[index+1],d,anchors)
            if e['kind']=='readiness':readiness=e
            elif e['kind']=='submission':submission=e
            prior=e
    return copy.deepcopy(r)


def _milestone_operation(r,d,e,anchors):
    p=e['payload'];r=copy.deepcopy(r)
    if e['kind']=='milestone_add':
        require(keys(p,('id','name','dueDate','contractRef','itemIds')) and identifier(p['id'])
                and len(r['milestones'])<MAX_MILESTONES and not any(m['id']==p['id'] for m in r['milestones']))
        initial=_capture(d,p['itemIds'])
        require(initial['counts']['unavailable']==0)
        r['milestones'].append({**p,'itemIds':[i['id'] for i in initial['items']],
                                'created':{'actor':e['actor'],'recordedAt':e['at'],'note':e['note']},
                                'initialSnapshot':initial,'events':[]})
    else:
        require(keys(p,('id','kind','declaredDate','externalParty','reference','receipt','decision')) and identifier(p['id']))
        m=next((x for x in r['milestones'] if x['id']==p['id']),None)
        require(m is not None and len(m['events'])<MAX_MILESTONE_EVENTS)
        events=m['events'];prior=events[-1] if events else None
        readiness=_last(events,'readiness');submission=_last(events,'submission')
        kind=p['kind']
        event={**_without(p,'id'),'actor':e['actor'],'recordedAt':e['at'],'note':e['note'],'seq':len(events)+1,
               'readinessEventSha256':None if kind=='readiness' else (readiness['eventSha256'] if readiness else None) if kind=='submission' else (submission['readinessEventSha256'] if submission else None),
               'submissionEventSha256':submission['eventSha256'] if kind=='decision' and submission else None,
               'snapshot':_capture(d,m['itemIds']),'previousEventSha256':prior['eventSha256'] if prior else None}
        event['eventSha256']=_digest(event)
        _check_milestone_event(event,prior,readiness,submission,len(events),m['created']['recordedAt'])
        _stage_cursor(m,event,e["dossierSeq"],d,anchors)
        events.append(event)
    return _register_shape(r,d)


def _replay_extension(entry,d,budget):
    require(keys(entry,('project','events','headSha256')) and entry['project']==_ref(d)
            and isinstance(entry['events'],list) and 1<=len(entry['events'])<=MAX_EXTENSION_EVENTS and _hash(entry['headSha256']))
    context=_history_context(d,budget);prior=None;last_seq=0;g=r=None;anchors={}
    for index,e in enumerate(entry['events']):
        require(keys(e,EVENT_KEYS) and type(e['seq']) is int and e['seq']==index+1 and _one_of(e['kind'],KINDS)
                and _metadata(e['actor'],120) and _metadata(e['note'],1000) and timestamp(e['at'])
                and (prior is None or e['at']>=prior['at']) and _int(e['dossierSeq'],max(1,last_seq),len(d['history']))
                and _hash(e['dossierHistorySha256']) and e['previousEventSha256']==(prior['eventSha256'] if prior else None)
                and _hash(e['eventSha256']) and _digest(_without(e,'eventSha256'))==e['eventSha256'])
        h,digest=context(e['dossierSeq'])
        require(digest==e['dossierHistorySha256'] and h['project']['archivedAt'] is None)
        p=e['payload'];kind=e['kind']
        if kind=='graph_migrate':
            require(g is None and keys(p,('legacyGraph',)))
            g=copy.deepcopy(_graph_valid(p['legacyGraph'],h))
            g['confirmations']=[]
        elif kind.startswith('graph_'):
            if kind=='graph_confirm':budget.graph_confirmation(h)
            g=_graph_operation(g or _graph(h),h,e)
        elif kind=='milestones_migrate':
            require(r is None and keys(p,('legacyRegister','witnesses')))
            r=_migrate_milestones(p['legacyRegister'],p['witnesses'],h,context,e['dossierSeq'],anchors)
        else:
            r=_milestone_operation(r or _milestones(h),h,e,anchors)
        budget.derive(g if kind.startswith("graph_") else r)
        prior=e;last_seq=e['dossierSeq']
    require(prior['eventSha256']==entry['headSha256'])
    if g is not None:_graph_valid(g,d)
    if r is not None:_register_shape(r,d)
    return {'project':copy.deepcopy(entry['project']),'graph':g,'milestones':r,'milestoneFreshness':_milestone_freshness(r,d,anchors)}


def validate_workspace_v2(body):
    """Return derived graph/milestone metadata after deterministic replay.
    NO storage registration. Malformed/over-budget data fail closed."""
    require(keys(body,('schema','workspace','extensions')) and body['schema']==V2_SCHEMA
            and isinstance(body['extensions'],list) and len(_canonical(body))<=MAX_V2_BYTES-100)
    validate_workspace_snapshot(body['workspace'])
    projects={(d['project']['id'],d['project']['createdAt']):d for d in body['workspace']['projects']}
    require(len(body['extensions'])<=len(projects))
    seen=set();derived=[];budget=_HistoryBudget();total=0
    for entry in body['extensions']:
        require(keys(entry,('project','events','headSha256')) and keys(entry['project'],('id','createdAt'))
                and identifier(entry['project']['id']) and timestamp(entry['project']['createdAt'])
                and isinstance(entry['events'],list))
        ref=(entry['project']['id'],entry['project']['createdAt'])
        require(ref in projects and ref not in seen);seen.add(ref)
        total+=len(entry['events']);require(total<=MAX_TOTAL_EXTENSION_EVENTS)
        derived.append(_replay_extension(entry,projects[ref],budget))
        require(len(_canonical(derived))<=MAX_DERIVED_STATE_BYTES)
    return {'body':body,'derived':derived}


def import_workspace_v2(raw,*,enabled=False):
    require(enabled is True and isinstance(raw,bytes) and 0<len(raw)<=MAX_V2_BYTES)
    e=strict_json(raw)
    require(keys(e,('schema','workspace','extensions','sha256')) and _hash(e['sha256']))
    require(_canonical(e)==raw.strip())
    body=_without(e,'sha256')
    require(_digest(body)==e['sha256'])
    return validate_workspace_v2(body)


def assert_workspace_v2_forward(current,next_body):
    """No silently discarded project or extension history."""
    validate_workspace_v2(current);validated=validate_workspace_v2(next_body)
    assert_workspace_v2_forward_validated(current,next_body)
    return validated


def assert_workspace_v2_forward_validated(current,next_body):
    """Internal prefix check, only after both snapshots independently replayed."""
    projects={d['project']['id']:d for d in next_body['workspace']['projects']}
    for d in current['workspace']['projects']:
        target=projects.get(d['project']['id'])
        require(target is not None and _ref(target)==_ref(d) and len(target['history'])>=len(d['history'])
                and _equal(target['history'][:len(d['history'])],d['history']))
    for e in current['extensions']:
        target=next((x for x in next_body['extensions'] if x['project']==e['project']),None)
        require(target is not None and len(target['events'])>=len(e['events']) and _equal(target['events'][:len(e['events'])],e['events']))


def delete_workspace_v2_project(body,project_id,typed_name,updated_at):
    """Pure explicit deletion candidate, not a storage action.

    Preserve all other projects and extensions exactly. Timestamp supplied
    explicitly because JS uses its local clock and Python must not invent a
    deterministic expected value during compare.
    """
    validate_workspace_v2(body)
    require(identifier(project_id) and isinstance(typed_name,str) and timestamp(updated_at))
    d=next((d for d in body['workspace']['projects'] if d['project']['id']==project_id),None)
    require(d is not None and typed_name==d['project']['name'])
    candidate=copy.deepcopy(body)
    w=candidate['workspace']
    w['projects']=[d for d in w['projects'] if d['project']['id']!=project_id]
    if w['selectedId']==project_id:w['selectedId']=None
    w['updatedAt']=updated_at
    candidate['extensions']=[e for e in candidate['extensions'] if e['project']['id']!=project_id]
    validate_workspace_v2(candidate)
    return candidate


def assert_workspace_v2_deletion(current,next_body,project_id,typed_name):
    """Exact typed deletion comparison; never allow unrelated replacement."""
    validated=validate_workspace_v2(next_body)
    expected=delete_workspace_v2_project(current,project_id,typed_name,next_body['workspace']['updatedAt'])
    require(_equal(expected,next_body))
    return validated
