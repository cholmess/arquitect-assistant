"""Explicit UTF-8 decision-source literal evidence; never interpret authorization."""
import re
import unicodedata
from collections import Counter
from app.core import release_closure as closure, office_literal_reverify as replay

MAX_SOURCE=128*1024
MAX_CONTRACT=128*1024
MAX_SELECTION=64*1024
MAX_RECEIPT=256*1024
MAX_LINES=5000
MAX_LINE=4096
NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,123}\.txt',re.I|re.ASCII)
FIELDS=('id','field','old','new','unit')
LIMITATIONS=[
    'Only exact literals in explicitly selected unique physical source lines and exact UTF-8 byte spans are checked.',
    'The operator declares how these literals relate. Negation, ordering, context elsewhere, roles, aliases, authorship and authority are not interpreted.',
    'No contract mutation, source write, technical decision, professional approval, project review or submission is performed. Exact originals are required to replay.',
]

def require(ok,msg):
    if not ok:raise ValueError(msg)

def _json(raw,cap):
    require(isinstance(raw,bytes) and 0<len(raw)<=cap,'JSON outside decision evidence bounds.')
    return replay.strict_decode(raw)

def _contract(raw):
    c=_json(raw,MAX_CONTRACT)
    require(closure.exact_keys(c,('approved','approved_by','approval_ref','changes')) and c['approved'] is True
            and closure.safe_text(c['approved_by']) and closure.safe_text(c['approval_ref']), 'Exact declared closure contract required.')
    require(isinstance(c['changes'],list) and 1<=len(c['changes'])<=closure.MAX_CHANGES,'Invalid declared change count.')
    changes={}
    for d in c['changes']:
        require(closure.exact_keys(d,(*FIELDS,'required_roles')) and closure.token(d['id']) and closure.token(d['field'])
                and all(closure.safe_text(d[k]) for k in ('old','new','unit')) and d['old']!=d['new'], 'Invalid declared change.')
        roles=d['required_roles']
        require(isinstance(roles,list) and bool(roles) and all(isinstance(r,str) and r in closure.ROLES for r in roles)
                and len(set(roles))==len(roles),'Invalid declared roles.')
        k=(d['id'],d['field']);require(k not in changes,'Duplicate canonical change.')
        changes[k]=d
    return c,changes

def _lines(source):
    require(isinstance(source,bytes) and 0<len(source)<=MAX_SOURCE,'Decision text outside 128 KiB bound.')
    try:s=source.decode('utf-8')
    except UnicodeError as e:raise ValueError('Decision text must be exact UTF-8.') from e
    require(all(c in '\n\r\t' or unicodedata.category(c) not in ('Cc','Cf','Cs','Zl','Zp') for c in s)
            and '\r' not in s.replace('\r\n',''),'Unsupported control, bidi, BOM or newline in decision text.')
    result=[];offset=0
    physical=source.split(b'\n')
    if source.endswith(b'\n'):physical.pop()  # terminal delimiter is not another physical line
    require(len(physical)<=MAX_LINES,'Decision has too many lines.')
    for raw in physical:
        line=raw[:-1] if raw.endswith(b'\r') else raw
        require(len(line)<=MAX_LINE,'Decision physical line exceeds 4096 bytes.')
        result.append((offset,line));offset+=len(raw)+1
    return result

def _word(c):return c.isalnum() or c=='_' or unicodedata.category(c).startswith('M')

def _numeric(c):return unicodedata.category(c).startswith('N')


def _joined(text,pos,direction,numeric_edge=False):
    if not 0<=pos<len(text):return False
    c=text[pos]
    # Classification of adjacent punctuation only; do not normalize text,
    # selected value, comparison, byte spans or digest.
    n=unicodedata.normalize('NFKC',c)
    if _word(c) or n in ('-','/','+','−') or unicodedata.category(c)=='Pd':return True
    q=pos+direction;outside=text[q] if 0<=q<len(text) else ''
    if numeric_edge:
        if n in ('±','∓','%','‰','‱','°') or unicodedata.category(c)=='Sc':return True
        # Leading decimals such as .4 and ,4 are one numeric token even with
        # no leading zero. A terminal period after 4 can be prose punctuation.
        if n in ('.',',','٫','٬') and (direction<0 or outside and _numeric(outside)):return True
        if n in ("'","’") and outside and _numeric(outside):return True
    # A terminal period/colon is punctuation, but not a component of a
    # larger token such as 12.5, NODE:ID or ABC.v2.
    if n in ('.',',',':'):
        return bool(outside and (_word(outside) or unicodedata.normalize('NFKC',outside) in ('-','/')))
    return False


def _literal(line,base,value):
    s=line.decode('utf-8');hits=[];start=0
    while True:
        i=s.find(value,start)
        if i<0:break
        j=i+len(value);start=i+1
        if not _joined(s,i-1,-1,_numeric(value[0])) and not _joined(s,j,1,_numeric(value[-1])):hits.append((i,j))
    require(len(hits)==1,'Literal missing or ambiguous on selected physical line.')
    i,j=hits[0];a=base+len(s[:i].encode('utf-8'));b=base+len(s[:j].encode('utf-8'))
    return {'start_byte':a,'end_byte_exclusive':b,'literal_sha256':closure.sha(value.encode('utf-8'))}

def bind(name,source,contract_raw,selection_raw):
    require(isinstance(name,str) and NAME.fullmatch(name),'Simple .txt source filename required.')
    lines=_lines(source);counts=Counter(raw for _,raw in lines);contract,changes=_contract(contract_raw)
    selection=_json(selection_raw,MAX_SELECTION)
    require(closure.exact_keys(selection,('schema','source_sha256','contract_raw_sha256','relation_declared','approved_by_line','approval_ref_line','changes'))
            and selection['schema']=='decision-source-selection/v1' and selection['relation_declared'] is True
            and selection['source_sha256']==closure.sha(source) and selection['contract_raw_sha256']==closure.sha(contract_raw), 'Decision selection stale or undeclared.')
    require(isinstance(selection['changes'],list) and len(selection['changes'])==len(changes),'Complete exact selected change inventory required.')
    selected={};used_lines=set()
    def evidence(n,vals):
        require(type(n) is int and 1<=n<=len(lines) and n not in used_lines,'Unique explicit physical line required for every selected assertion.')
        base,line=lines[n-1]
        require(bool(line) and counts[line]==1,'Selected physical line is empty or duplicated in source.')
        spans={k:_literal(line,base,v) for k,v in vals.items()}
        ordered=sorted((r['start_byte'],r['end_byte_exclusive']) for r in spans.values())
        require(all(a[1]<=b[0] for a,b in zip(ordered,ordered[1:])),'Selected literals overlap; source relation ambiguous.')
        used_lines.add(n)
        return {'physical_line':n,'line_start_byte':base,'line_end_byte_exclusive':base+len(line),
                'line_sha256':closure.sha(line),'literals':spans}
    by=evidence(selection['approved_by_line'],{'approved_by':contract['approved_by']})
    ref=evidence(selection['approval_ref_line'],{'approval_ref':contract['approval_ref']})
    for row in selection['changes']:
        require(closure.exact_keys(row,('id','field','physical_line')) and closure.token(row['id']) and closure.token(row['field']), 'Invalid explicit selected change identity.')
        key=(row['id'],row['field'])
        require(key in changes and key not in selected,'Unknown or duplicate selected canonical change.')
        selected[key]=evidence(row['physical_line'],{k:changes[key][k] for k in FIELDS})
    report={'schema':'decision-source-binding/v1','status':'declared_decision_literals_observed_review_required',
            'source_name':name,'source_sha256':closure.sha(source),'source_bytes':len(source),
            'contract_raw_sha256':closure.sha(contract_raw),'contract_sha256':closure.digest(contract),
            'selection_raw_sha256':closure.sha(selection_raw),'selection':selection,
            'approved_by_evidence':by,'approval_ref_evidence':ref,
            'changes':[{'id':k[0],'field':k[1],'evidence':selected[k]} for k in sorted(selected)],
            'selected_change_count':len(selected),'selected_literal_count':2+5*len(selected),
            'source_modified':False,'contract_modified':False,'authority_authenticated':False,
            'authorization_semantically_verified':False,'full_source_context_verified':False,
            'roles_and_aliases_source_verified':False,'professional_approval_authenticated':False,
            'engineering_verified':False,'project_reviewed':False,'submitted':False,'limitations':list(LIMITATIONS)}
    report['receipt_sha256']=closure.digest(report)
    require(len(replay.canonical(report))<=MAX_RECEIPT,'Decision evidence receipt exceeds bound.')
    return report

def verify(name,source,contract_raw,selection_raw,receipt_raw):
    received=_json(receipt_raw,MAX_RECEIPT)
    expected=bind(name,source,contract_raw,selection_raw)
    require(replay.canonical(received)==replay.canonical(expected),'Decision evidence does not reproduce from exact selected originals.')
    return expected
