"""Exact full documentary-contract reissue, local opt-in prototype.

Only existing standalone compiler archives. Replays generated artifact bytes
excluding tightly defined volatile compiler metadata; preserves prior bytes.
"""
import copy,io,json,re,stat,struct,zipfile,zlib
from datetime import datetime
from app.core import draft_contract as dc,release_ledger as ledger
from app.core.cad_revision import sha,proposal_id
from app.core.issue_assembly import MAX_ARCHIVE,MAX_EXPANDED,MAX_JSON,MAX_CENTRAL_DIRECTORY,MAX_SHEETS

MAX_ORIGINS=8
MAX_ENTRIES=MAX_SHEETS*2+MAX_ORIGINS+4
MAX_CONTRACT=2*1024*1024
MANIFEST="contract-reissue-manifest.json"
REVIEW="contract-reissue-review.json"
CURRENT="design-contract.json"
BASELINE="baseline-contract.json"
ART=re.compile(r"planos/[A-Za-z0-9_-]{1,60}/[a-z_]+\.(?:dxf|pdf)\Z")
ORIGIN=re.compile(r"origins/[a-f0-9]{64}\.json\Z")
HASH=re.compile(r"[a-f0-9]{64}\Z")
META={MANIFEST,REVIEW,CURRENT,BASELINE,"review.json","revision-review.json","current-contract.json"}
DT=re.compile(r"[0-9]{7}(?:\.[0-9]{1,16})?\Z")
GUID=re.compile(r"\{[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-4[0-9A-Fa-f]{3}-[89AaBb][0-9A-Fa-f]{3}-[0-9A-Fa-f]{12}\}\Z")
STAMP=re.compile(r"([0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}) @ ([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?\+00:00)\Z")

def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(v):return isinstance(v,str) and HASH.fullmatch(v) is not None
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def jsonpart(b):
    require(0<len(b)<=MAX_JSON,"JSON documental fuera de límite.")
    return ledger.decode(b)
def contractpart(raw):
    require(0<len(raw)<=MAX_CONTRACT,"Raw contract exceeds original 2 MiB limit.")
    return jsonpart(raw)
def read_zip(raw,*,allow_change_order_review=False):
    require(isinstance(raw,bytes) and 22<len(raw)<=MAX_ARCHIVE,"ZIP documental fuera de límite.")
    end=len(raw)-22
    require(raw[end:end+4]==b"PK\x05\x06","Directorio ZIP documental inválido.")
    disk,first,n,total,size,offset,comment=struct.unpack_from("<4H2LH",raw,end+4)
    require(disk==first==comment==0 and n==total and 1<=total<=MAX_ENTRIES and size<=MAX_CENTRAL_DIRECTORY and offset+size==end,"Directorio ZIP documental no admitido.")
    parts={};case_names=set()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist();require(len(infos)==total and sum(i.file_size for i in infos)<=MAX_EXPANDED,"Contenido ZIP fuera de límite.")
            cursor=0
            for i in infos:
                name=i.filename
                require(name==i.orig_filename and name.casefold() not in case_names and (name in META or ART.fullmatch(name) or ORIGIN.fullmatch(name) or (allow_change_order_review is True and name=="change-order-review.json"))
                        and i.compress_type in (0,8) and i.flag_bits==0 and not i.extra and not i.comment and not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG)
                        and 0<i.file_size<=MAX_ARCHIVE and (not name.endswith(".json") or i.file_size<=MAX_JSON),"Miembro ZIP documental inválido.")
                value,cursor=ledger._exact_closure_member(raw,i,cursor,offset);parts[name]=value;case_names.add(name.casefold())
            require(cursor==offset,"Contenido ZIP documental oculto.")
    except (zipfile.BadZipFile,RuntimeError,UnicodeError,struct.error,zlib.error,OverflowError) as e:raise ValueError("ZIP documental inválido.") from e
    return parts

def dxf_normalized(raw):
    lines=raw.decode("utf-8").splitlines(keepends=True)
    require(len(lines)%2==0,"DXF documental fuera de serialización.")
    section=None;entity=None;dictionary_stamps=0;headers={}
    for i in range(0,len(lines),2):
        code=lines[i].strip();value=lines[i+1].rstrip("\r\n")
        if code=="0" and value=="SECTION":section=lines[i+3].strip();entity=None
        elif code=="0" and value=="ENDSEC":section=None;entity=None
        elif code=="0":entity=value
        if section=="HEADER" and code=="9" and value in ("$TDCREATE","$TDUCREATE","$TDUPDATE","$TDUUPDATE","$FINGERPRINTGUID","$VERSIONGUID"):
            require(value not in headers and i+3<len(lines),"DXF metadata header duplicate.")
            headers[value]=1
            v=lines[i+3].rstrip("\r\n")
            require((GUID.fullmatch(v) and lines[i+2].strip()=="2") if "GUID" in value else
                    (DT.fullmatch(v) and 2000000<=float(v)<=4000000 and lines[i+2].strip()=="40"),"DXF metadata differs from expected type.")
            # The pinned compiler emits TDUCREATE/TDUUPDATE from its fixed
            # template, not the generation clock. Preserve those bytes.
            if value not in ("$TDUCREATE","$TDUUPDATE"):
                lines[i+3]="<volatile-header>"+lines[i+3][len(v):]
        if section=="OBJECTS" and entity=="DICTIONARYVAR" and code=="1" and (stamp:=STAMP.fullmatch(value)):
            # Keep the exact writer version; only the valid UTC clock is
            # volatile. Keep original line ending for the raw comparison.
            datetime.fromisoformat(stamp[2])
            dictionary_stamps+=1;lines[i+1]=stamp[1]+" @ <volatile-ezdxf-stamp>"+lines[i+1][len(value):]
    require(len(headers)==6 and dictionary_stamps==2,"Unexpected compiler volatile DXF fields.")
    # ezdxf emits CLASSES registry records in process-dependent hash order.
    # Canonicalize only that unordered registry: each entire raw record
    # remains exact, unique class name, never reorder model/paper entities.
    ranges=[]
    for i in range(0,len(lines)-3,2):
        if lines[i].strip()=="0" and lines[i+1].strip()=="SECTION" and lines[i+2].strip()=="2" and lines[i+3].strip()=="CLASSES":
            end=next((j for j in range(i+4,len(lines),2) if lines[j].strip()=="0" and lines[j+1].strip()=="ENDSEC"),None)
            require(end is not None,"Missing DXF class registry end.");ranges.append((i+4,end))
    require(len(ranges)==1,"Unexpected compiler class registry.")
    a,b=ranges[0];starts=[i for i in range(a,b,2) if lines[i].strip()=="0"]
    require(starts and starts[0]==a and all(lines[i+1].strip()=="CLASS" and lines[i+2].strip()=="1" for i in starts),"Unexpected DXF class registry record.")
    classes=[(lines[i+3].strip(),lines[i:j]) for i,j in zip(starts,starts[1:]+[b])]
    require(len(set(k for k,_ in classes))==len(classes),"Duplicate DXF class registry entry.")
    lines[a:b]=[line for _,r in sorted(classes,key=lambda x:x[0]) for line in r]
    return "".join(lines).encode()

PDF_ID=rb"(?:<[0-9A-Fa-f]{32}>|\((?:[\x20-\x27\x2a-\x5b\x5d-\x7e]|\\(?:[0-7]{3}|[btnrf()\\])){1,64}\))"
PDF_TRAILER=re.compile(rb"(trailer\n<</Size [0-9]+/Root [0-9]+ 0 R/ID\[)("+PDF_ID+rb")("+PDF_ID+rb")(\]>>\nstartxref\n[0-9]+\n%%EOF\n?)\Z")
def pdf_id_length(token):
    if token.startswith(b"<"):return len(bytes.fromhex(token[1:-1].decode("ascii")))
    body=token[1:-1];i=n=0
    while i<len(body):
        if body[i]==92:
            i+=1
            if 48<=body[i]<=55:
                value=int(body[i:i+3],8)
                require(value<=255,"Invalid PDF ID octal byte.")
                i+=3
            else:i+=1
        else:i+=1
        n+=1
    return n
def pdf_normalized(raw):
    m=PDF_TRAILER.search(raw)
    require(m is not None and pdf_id_length(m[2])==pdf_id_length(m[3])==16,"Unexpected compiler PDF trailer.")
    return raw[:m.start()]+m[1]+b"<"+b"0"*32+b"><"+b"0"*32+b">"+m[4]
def path_names(level,discipline):return (f"planos/{level}/{discipline}.dxf",f"planos/{level}/{discipline}.pdf")
def archive_artifacts(parts):return {n for n in parts if ART.fullmatch(n)}
def validate_sheet(parts,ir,level,disc,records):
    d,p=path_names(level,disc)
    require(d in parts and p in parts,"Missing documentary sheet.")
    try:
        identical=(dxf_normalized(parts[d])==dxf_normalized(dc.dxf_sheet(ir,level,disc,records)) and
                   pdf_normalized(parts[p])==pdf_normalized(dc.pdf_sheet(ir,level,disc,records)))
    except (IndexError,UnicodeError,OverflowError) as e:raise ValueError("Invalid compiler artifact byte structure.") from e
    require(identical,"Artifact differs from exact compiler replay (except declared volatile metadata).")
    try:
        native=dc.ezdxf.read(io.StringIO(parts[d].decode("utf-8")))
        with dc.fitz.open(stream=parts[p],filetype="pdf") as pdf:
            require(pdf.page_count==1 and not pdf.is_repaired and not pdf.needs_pass and not pdf.is_encrypted,"Supplied PDF is not exact readable compiler output.")
        require(len(native.modelspace())==sum(len(r["primitives"]) for r in records) and all(e.has_xdata("ARQUITECT_DRAFT") for e in native.modelspace()),"Supplied DXF native re-read differs.")
    except (dc.ezdxf.DXFError,RuntimeError,UnicodeError) as exc:raise ValueError("Supplied compiler artifact cannot be reopened.") from exc
    return {d:sha(parts[d]),p:sha(parts[p])}

def indexed(spec):
    require(len(canonical(spec))<=MAX_CONTRACT,"Contract exceeds original 2 MiB limit.")
    ir,sigs=dc.sheet_signatures(spec)
    require(len(sigs)<=MAX_SHEETS,"Too many sheets for existing assembly limit.")
    return ir,sigs,{(l,d):r for l,d,r in dc.sheets_for(ir)}

def inspect_initial(parts):
    require({CURRENT,"review.json"}<=set(parts),"Initial contract archive metadata missing.")
    spec=contractpart(parts[CURRENT]);review=jsonpart(parts["review.json"]);expected=dc.preview_spec(spec)
    ir,sigs,records=indexed(spec)
    require(set(parts)=={CURRENT,"review.json"}|{n for l,d in sigs for n in path_names(l,d)},"Initial contract archive inventory mismatch.")
    require(isinstance(review,dict) and isinstance(review.get("sheets"),list),"Invalid prior review.")
    by={(s["level"],s["discipline"]):s for s in review["sheets"]}
    require(len(by)==len(review["sheets"]) and set(by)==set(sigs),"Prior sheet inventory differs.")
    for s,record in zip(expected["sheets"],dc.sheets_for(ir)):
        l,d,recs=record;files=validate_sheet(parts,ir,l,d,recs)
        s["files"]=files;s["entity_count"]=sum(len(r["primitives"]) for r in recs)
    require(canonical(review)==canonical(expected),"Prior initial review differs from compiler.")
    origin=ir["spec_sha256"]
    return spec,{origin:spec},{k:{"level":k[0],"discipline":k[1],"sheet_signature":v["signature"],"origin_contract_sha256":origin,
                            "origin_revision":ir["revision"],"files":by[k]["files"]} for k,v in sigs.items()}

def known_revisions(contracts):
    labels={}
    for h,s in contracts.items():
        label=s["revision"]
        require(label not in labels or labels[label]==h,"Known revision label reused for a different contract.")
        labels[label]=h

def review_for(old,current,report,previous_sha,delta_sha,retired):
    removed=sorted([s["level"],s["discipline"]] for s in report["sheets"] if s["status"]=="removed_sheet_review")
    require(isinstance(retired,list) and all(isinstance(k,list) and len(k)==2 and k in removed for k in retired) and len(set(tuple(k) for k in retired))==len(retired),"Invalid explicit retirement declaration.")
    actions=[{"level":s["level"],"discipline":s["discipline"],"action":{
              "regenerate":"include_verified_delta","new_sheet":"include_verified_delta",
              "retain_previous_sheet":"preserve_exact_prior_bytes","removed_sheet_review":"retired_review_required"}[s["status"]]} for s in report["sheets"]]
    review={"schema":"documentary-contract-full-reissue-preview/v2","status":"documentary_review_required","can_export":sorted(retired)==removed,
            "previous_archive_sha256":previous_sha,"delta_archive_sha256":delta_sha,
            "baseline_contract_sha256":proposal_id(old),"current_contract_sha256":proposal_id(current),
            "baseline_revision":old["revision"],"current_revision":current["revision"],
            "retirement_required":removed,"explicit_retirement":sorted(retired),"actions":actions,"approval_inferred":False}
    review["confirmation_sha256"]=proposal_id(review)
    return review

def inspect_full(parts):
    require({CURRENT,MANIFEST,REVIEW,BASELINE}<=set(parts),"Full v2 contract archive metadata missing; produce a new standalone initial issue for older archives.")
    spec=contractpart(parts[CURRENT]);m=jsonpart(parts[MANIFEST])
    fields={"schema","status","current_contract_sha256","current_revision","baseline_contract_sha256","baseline_revision","previous_archive_sha256","delta_archive_sha256","confirmation_sha256","active_sheets","retired_sheets","origins","approval_inferred","manifest_sha256"}
    require(isinstance(m,dict) and set(m)==fields and m["schema"]=="documentary-contract-full-reissue/v2" and m["status"]=="documentary_review_required" and m["approval_inferred"] is False,"Prior full documentary manifest invalid.")
    ledger.checked_hash(m,"manifest_sha256")
    baseline=contractpart(parts[BASELINE]);indexed(baseline)
    require(m["baseline_contract_sha256"]==proposal_id(baseline) and m["baseline_revision"]==baseline["revision"],"Immediate baseline contract manifest mismatch.")
    diff=dc.compare_contracts(baseline,spec)
    require(all(digest(m[k]) for k in ("current_contract_sha256","previous_archive_sha256","delta_archive_sha256","confirmation_sha256")) and m["previous_archive_sha256"]!=m["delta_archive_sha256"] and m["current_contract_sha256"]==proposal_id(spec) and m["current_revision"]==spec["revision"],"Current contract manifest mismatch.")
    ir,sigs,_=indexed(spec)
    require(isinstance(m["origins"],list) and 1<=len(m["origins"])<=MAX_ORIGINS and len(set(m["origins"]))==len(m["origins"]) and all(digest(x) for x in m["origins"]),"Origin inventory invalid.")
    require(m["origins"]==sorted(m["origins"]) and {"origins/"+h+".json" for h in m["origins"]}<=set(parts),"Origin inventory missing or unordered.")
    origins={h:contractpart(parts["origins/"+h+".json"]) for h in m["origins"]}
    require(all(proposal_id(s)==h and s["project"]==spec["project"] for h,s in origins.items()),"Origin contract hash/project mismatch.")
    indexes={h:indexed(s) for h,s in origins.items()}
    known_revisions({**origins,proposal_id(baseline):baseline,proposal_id(spec):spec})
    require(isinstance(m["active_sheets"],list),"Active sheet inventory invalid.")
    active={}
    for s in m["active_sheets"]:
        require(isinstance(s,dict) and set(s)=={"level","discipline","sheet_signature","origin_contract_sha256","origin_revision","files"},"Active sheet evidence invalid.")
        k=(s["level"],s["discipline"]);h=s["origin_contract_sha256"];require(k not in active and k in sigs and h in indexes,"Active sheet origin invalid.")
        oi,os,orec=indexes[h]
        require(k in os and os[k]["signature"]==sigs[k]["signature"]==s["sheet_signature"] and s["origin_revision"]==oi["revision"],"Historical sheet not same explicit current content signature.")
        require(s["files"]==validate_sheet(parts,oi,*k,orec[k]),"Origin artifact hash mismatch.");active[k]=s
    require(set(active)==set(sigs) and {s["origin_contract_sha256"] for s in active.values()}==set(origins),"Active/origin inventory mismatch.")
    require(set(parts)=={CURRENT,BASELINE,MANIFEST,REVIEW}|{"origins/"+h+".json" for h in origins}|{n for l,d in sigs for n in path_names(l,d)},"Full archive inventory mismatch.")
    retired=m["retired_sheets"]
    require(isinstance(retired,list) and all(isinstance(k,list) and len(k)==2 and isinstance(k[0],str) and isinstance(k[1],str) and tuple(k) not in active and dc.key(k[0]) and k[1] in dc.DISCIPLINES for k in retired) and len(set(tuple(k) for k in retired))==len(retired) and retired==sorted(retired),"Retired declaration invalid.")
    review=jsonpart(parts[REVIEW])
    require(all(parts[k]==canonical(v) for k,v in {CURRENT:spec,BASELINE:baseline,MANIFEST:m,REVIEW:review,**{"origins/"+h+".json":v for h,v in origins.items()}}.items()),"Full compiler metadata is not canonical.")
    expected=review_for(baseline,spec,diff,m["previous_archive_sha256"],m["delta_archive_sha256"],retired)
    require(expected["can_export"] and canonical(review)==canonical(expected)
            and m["confirmation_sha256"]==expected["confirmation_sha256"],"Prior assembly review or retirement does not reproduce from exact immediate baseline contract.")
    history={(a["level"],a["discipline"]):a["action"] for a in expected["actions"]}
    require(set(history)==set(active)|{tuple(k) for k in retired}
            and all(history[k]==("include_verified_delta" if row["origin_contract_sha256"]==m["current_contract_sha256"] else "preserve_exact_prior_bytes") for k,row in active.items()),"Prior action/origin evidence incoherent.")
    return spec,origins,active

def inspect_prior(raw):
    parts=read_zip(raw)
    spec,origins,active=inspect_full(parts) if MANIFEST in parts else inspect_initial(parts)
    return parts,spec,origins,active

def validate_delta(parts,old,current):
    ir,sigs,records=indexed(current);report=dc.compare_contracts(old,current)
    changed={(s["level"],s["discipline"]) for s in report["sheets"] if s["status"] in ("regenerate","new_sheet")}
    require(set(parts)=={"revision-review.json","current-contract.json"}|{n for l,d in changed for n in path_names(l,d)},"Delta archive inventory mismatch.")
    require(canonical(contractpart(parts["current-contract.json"]))==canonical(current),"Current delta contract differs.")
    expected=copy.deepcopy(report)
    for s in expected["sheets"]:
        k=(s["level"],s["discipline"])
        if k in changed:s["files"]=validate_sheet(parts,ir,*k,records[k])
    require(canonical(jsonpart(parts["revision-review.json"]))==canonical(expected),"Delta review does not reproduce.")
    return report,changed,sigs

def prepare(previous,current,delta,retired):
    prior,old,origins,active=inspect_prior(previous);parts=read_zip(delta)
    report,changed,sigs=validate_delta(parts,old,current)
    known={**origins,proposal_id(old):old}
    if BASELINE in prior:
        older=contractpart(prior[BASELINE]);known[proposal_id(older)]=older
    require(current["revision"] not in {s["revision"] for s in known.values()},"Current revision reuses a known previous revision label; declare a new revision.")
    review=review_for(old,current,report,sha(previous),sha(delta),retired)
    return review,prior,old,origins,active,parts,changed,sigs

def preview(previous,current,delta,retired):return prepare(previous,current,delta,retired)[0]

def export(previous,current,delta,retired,confirmed_sha):
    r,prior,baseline,origins,active,parts,changed,sigs=prepare(previous,current,delta,retired)
    require(r["can_export"] and confirmed_sha==r["confirmation_sha256"],"Confirm exact current assembly and each removed sheet explicitly.")
    current_sha=proposal_id(current);origins={**origins,current_sha:current}
    output={CURRENT:canonical(current),BASELINE:canonical(baseline)};new=[]
    for k,s in sorted(sigs.items()):
        if k in changed:
            files={n:sha(parts[n]) for n in path_names(*k)}
            row={"level":k[0],"discipline":k[1],"sheet_signature":s["signature"],"origin_contract_sha256":current_sha,"origin_revision":current["revision"],"files":files}
            output.update({n:parts[n] for n in files})
        else:
            row=active[k];require(row["sheet_signature"]==s["signature"],"Retained sheet signature differs.")
            output.update({n:prior[n] for n in row["files"]})
        new.append(row)
    used=sorted({s["origin_contract_sha256"] for s in new});require(len(used)<=MAX_ORIGINS,"Too many historical origins; produce a fresh full contract issue.")
    for h in used:output["origins/"+h+".json"]=canonical(origins[h])
    m={"schema":"documentary-contract-full-reissue/v2","status":"documentary_review_required","current_contract_sha256":current_sha,"current_revision":current["revision"],"baseline_contract_sha256":proposal_id(baseline),"baseline_revision":baseline["revision"],
       "previous_archive_sha256":r["previous_archive_sha256"],"delta_archive_sha256":r["delta_archive_sha256"],"confirmation_sha256":confirmed_sha,
       "active_sheets":new,"retired_sheets":sorted(retired),"origins":used,"approval_inferred":False}
    m["manifest_sha256"]=proposal_id(m);output[MANIFEST]=canonical(m);output[REVIEW]=canonical(r)
    require(len(output)<=MAX_ENTRIES and sum(map(len,output.values()))<=MAX_EXPANDED,"Full contract archive outside limits.")
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,allowZip64=False) as z:
        for name,data in sorted(output.items()):z.writestr(zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0)),data,compress_type=zipfile.ZIP_DEFLATED)
    result=out.getvalue();require(len(result)<=MAX_ARCHIVE,"Full contract ZIP exceeds cap.")
    # Exact final archive readback with unchanged prior and delta bytes.
    require(read_zip(result)==output,"Generated archive readback differs.")
    return result
