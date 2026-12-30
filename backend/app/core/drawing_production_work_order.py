"""Local exact-source first native IFC issue plan/confirmation/artifact proof.

Composition only: existing storey metadata, ordinary IFC compiler and isolated
native prior-artifact verifier. No network, design, source mutation or approval.
"""
import io,json,math,re,stat,struct,zipfile,zlib
from collections import Counter
from app.core import plan_compiler as compiler, native_reissue as native, large_specialty, cad_execution, release_ledger
from app.core.cad_base import MAX_DXF
from app.core.native_pdf_vectors import V2
from app.core.issue_assembly import MAX_CENTRAL_DIRECTORY
from app.core.cad_revision import sha,proposal_id

SCHEMA="drawing-production-work-order/v1"
PLAN="drawing-production-work-order-plan/v1"
RECEIPT="drawing-production-work-order-receipt/v1"
MAX_ORDER=512*1024
MAX_PLAN=2*1024*1024
MAX_RECEIPT=128*1024
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\Z",re.ASCII)
HASH=re.compile(r"[a-f0-9]{64}\Z")
LIMITS=("Only declared exact IFC/storey identities, cut planes, source disciplines and native stationery; no alignment or design inferred.",
        "Source storeys are identity evidence only. Ordinary compiler sections/projections use explicit plane/band, not containment or whole-level coverage.",
        "Omissions and warnings remain reviewable; native PDF/DXF endpoint proof is documentary, not pixel/print or engineering equivalence.",
        "Confirmation permits derivative draft only; not professional approval, authenticated authorship, project status, issue or submission.")


def require(ok,msg):
    if not ok:raise ValueError(msg)


def canonical(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def ident(raw):return {"bytes":len(raw),"sha256":sha(raw)}
def exact(o,keys):return isinstance(o,dict) and set(o)==set(keys)
def token(v):return isinstance(v,str) and bool(NAME.fullmatch(v))
def digest(v):return isinstance(v,str) and bool(HASH.fullmatch(v))


def decode(raw,cap):
    require(isinstance(raw,bytes) and 0<len(raw)<=cap,"JSON de orden/plan fuera de límites.")
    text=raw.decode("utf-8");depth=0;quoted=escaped=False
    for ch in text:
        if quoted:
            if escaped:escaped=False
            elif ch=="\\":escaped=True
            elif ch=='"':quoted=False
        elif ch=='"':quoted=True
        elif ch in "[{":depth+=1;require(depth<=32,"JSON demasiado profundo.")
        elif ch in "]}":depth-=1;require(depth>=0,"JSON inválido.")
    require(depth==0 and not quoted,"JSON inválido.")
    def floating(v):
        n=float(v);require(math.isfinite(n),"Número JSON no finito.");return n
    def integer(v):
        require(len(v)<=16,"Entero JSON fuera de límite.");return int(v)
    def reject(_):raise ValueError("Constante JSON no finita.")
    value=json.loads(text,object_pairs_hook=release_ledger.pairs,parse_float=floating,parse_int=integer,parse_constant=reject)
    canonical(value)
    return value


def source_identity(o,ext,cap):
    require(exact(o,("name","bytes","sha256")) and token(o["name"]) and o["name"].lower().endswith(ext)
            and type(o["bytes"]) is int and 0<o["bytes"]<=cap and digest(o["sha256"]),"Identidad de fuente inválida.")
    return o


def order_inputs(raw):
    order=decode(raw,MAX_ORDER)
    require(exact(order,("schema","work_order_id","frame_declaration","sources","native_template","compiler_manifest"))
            and order["schema"]==SCHEMA and token(order["work_order_id"]),"Orden de producción documental inválida.")
    frame=order["frame_declaration"]
    require(exact(frame,("reference","confirm_common_project_coordinates")) and frame["confirm_common_project_coordinates"] is True
            and isinstance(frame["reference"],str) and 0<len(frame["reference"].strip())<=250 and frame["reference"].isprintable(),
            "Declara referencia y confirma explícitamente las coordenadas comunes; no se infieren.")
    cfg=order["compiler_manifest"]
    required={"levels","scale","paper","disciplines","confirm_common_coordinates","sheet_profile","native_titleblock"}
    require(isinstance(cfg,dict) and set(cfg) in (required,required|{"room_tags"})
            and ("room_tags" not in cfg or type(cfg["room_tags"]) is bool),"Sólo manifest IFC nativo directo explícito.")
    levels=compiler.levels_from_config(cfg)
    labels={l["level"] for l in levels}
    sources=order["sources"]
    require(isinstance(sources,list) and 1<=len(sources)<=6,"Declara 1–6 fuentes IFC exactas.")
    inputs=[]
    for s in sources:
        require(exact(s,("identity","discipline","level_bindings")) and isinstance(s["discipline"],str)
                and s["discipline"] in compiler.DISCIPLINES,"Rol IFC explícito inválido.")
        inputs.append(source_identity(s["identity"],".ifc",compiler.MAX_FILE))
        rows=s["level_bindings"]
        require(isinstance(rows,list) and len(rows)==len(labels),"Cada fuente requiere vínculo de nivel explícito.")
        for b in rows:
            require(exact(b,("level","storey_guid","storey_step_id")) and isinstance(b["level"],str)
                    and b["level"] in labels and isinstance(b["storey_guid"],str)
                    and large_specialty.GUID.fullmatch(b["storey_guid"]) and type(b["storey_step_id"]) is int
                    and 0<b["storey_step_id"]<=2147483647,"Vínculo de nivel IFC inválido.")
        require({b["level"] for b in rows}==labels and len({b["storey_guid"] for b in rows})==len(rows)
                and len({b["storey_step_id"] for b in rows})==len(rows),"Niveles IFC duplicados o ausentes.")
    template=source_identity(order["native_template"],".dxf",MAX_DXF)
    require(sum(i["bytes"] for i in inputs)<=compiler.MAX_TOTAL,"Fuentes IFC fuera del límite ordinario.")
    inputs.append(template)
    require(len({i["name"].casefold() for i in inputs})==len(inputs) and len({i["sha256"] for i in inputs})==len(inputs),
            "Fuentes duplicadas o ambiguas.")
    roles={s["identity"]["name"]:s["discipline"] for s in sources}
    require(cfg["disciplines"]==roles,"Especialidades declaradas no coinciden con manifiesto.")
    compiler.validate([(n,b"x") for n in roles],cfg)
    from app.core.sheet_profile import validate_profile
    sheets=validate_profile(cfg["sheet_profile"],labels,compiler.DISCIPLINES)
    # No silent sparse output in this work-order recipe. Existing direct
    # compiler APIs remain available for explicit ad hoc partial planning.
    require(sheets is not None and set(sheets)=={(l,d) for l in labels for d in roles.values()},
            "Registra explícitamente todas las combinaciones nivel/especialidad de esta orden.")
    require(isinstance(cfg["native_titleblock"],dict) and isinstance(cfg["native_titleblock"].get("request"),dict)
            and cfg["native_titleblock"]["request"].get("source_sha256")==template["sha256"],
            "Viñeta nativa no coincide con fuente DXF declarada.")
    return order,inputs


def checked(raw,files):
    order,entries=order_inputs(raw)
    require(isinstance(files,dict) and set(files)=={i["name"] for i in entries},"Se requieren sólo fuentes exactas declaradas.")
    for i in entries:
        b=files[i["name"]]
        require(isinstance(b,bytes) and ident(b)=={"bytes":i["bytes"],"sha256":i["sha256"]},"Fuente exacta cambió.")
    models=[(s["identity"]["name"],files[s["identity"]["name"]]) for s in order["sources"]]
    return order,models,files[order["native_template"]["name"]]


def level_evidence(order,files):
    rows=[];blocked=[]
    for s in order["sources"]:
        source=s["identity"];name=source["name"]
        try:
            catalog=large_specialty.run(name,files[name],source["sha256"],space_catalog=True)
            require(catalog["source"]=={"filename":name,"sha256":source["sha256"]}
                    and catalog["source_step_identity_inventory_verified"] is True,"Catálogo de fuente no coincide.")
            available={x["step_id"]:x for x in catalog["storeys"]}
            for b in s["level_bindings"]:
                actual=available.get(b["storey_step_id"])
                require(actual is not None and actual["guid"]==b["storey_guid"] and actual["guid_unique"] is True
                        and actual["terminal_storey_guard"]["status"]=="unique_terminal_storey_boundary"
                        and isinstance(actual["placement_origin_m"],list) and len(actual["placement_origin_m"])==3,
                        "Nivel IFC exacto ausente, ambiguo o sin ubicación explícita.")
                rows.append({"source":source,"discipline":s["discipline"],"level_binding":b,
                             "source_storey_name":actual["name"],"source_storey_origin_m":actual["placement_origin_m"],
                             "unit_evidence":catalog["unit_evidence"],"ifc_schema":catalog["ifc_schema"],
                             "source_step_entities":catalog["source_step_entities"],
                             "terminal_ancestry_sha256":proposal_id(actual["terminal_storey_guard"])})
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError) as exc:
            blocked.append({"source":name,"reason":str(exc)[:240] or "Catálogo IFC no disponible."})
    return rows,blocked


def projected(report):
    # Actual sheet/model geometry signatures and full source report digests
    # from bounded compiler; expose omission classes and counts, no raw mesh.
    sheets=[]
    for s in report["sheets"]:
        sheets.append({**{k:s[k] for k in ("level","discipline","content_sha256","native_model_sha256","file_prefix","segments","element_count","room_labels","sheet_metadata")},
                       "native_layout":native._native_component(s)})
    levels=[]
    for l in report["levels"]:
        models=[]
        for r in l["source_models"]:
            models.append({**{k:r[k] for k in ("file","sha256","discipline","mode","schema","input_elements","included_elements","triangles","segments","input_rooms","extent_m")},
                           "source_report_sha256":proposal_id(r),
                           "omissions":dict(sorted(Counter(x["reason"] for x in r["omitted"]).items())),
                           "room_omissions":dict(sorted(Counter(x["reason"] for x in r["room_omissions"]).items()))})
        levels.append({"level":l["level"],"extent_m":l["extent_m"],"warnings":l["warnings"],"source_models":models})
    return {"sheets":sheets,"levels":levels,"unused_sheet_register":report.get("unused_sheet_register",[])}


def prepare(raw,files,cache=None):
    order,models,template=checked(raw,files)
    cfg=order["compiler_manifest"]
    evidence,blocked=level_evidence(order,files)
    report=None;projection=None
    if not blocked:
        try:
            report=native._compile(models,cfg,template,cache if cache is not None else {},preview=True)
            projection=projected(report)
            from app.core.native_first_source_evidence import expected as source_tags
            for level in report["levels"]:
                for sheet in level["sheets"]:
                    counts=source_tags(level,sheet["discipline"])
                    require(sum(n for k,n in counts.items() if k[0]=="LINE")==sheet["segments"]
                            and sum(n for k,n in counts.items() if k[0]=="TEXT")==2*sheet["room_labels"],
                            "Inventario de procedencia emitida no reproduce lámina.")
            expected={(r["level"],r["discipline"]) for r in cfg["sheet_profile"]["sheets"]}
            actual={native.identity(s) for s in report["sheets"]}
            if actual!=expected or projection["unused_sheet_register"]:
                blocked.append({"reason":"La orden no produjo todas las láminas explícitamente declaradas; no se ofrece paquete parcial.",
                                "missing_sheets":[list(k) for k in sorted(expected-actual)]})
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError) as exc:
            blocked.append({"reason":str(exc)[:240] or "Compilación previa no disponible."})
    p={"schema":PLAN,"status":"blocked" if blocked else "ready_for_exact_drawing_confirmation",
       "work_order_id":order["work_order_id"],"order_raw":ident(raw),"source_identities":[s["identity"] for s in order["sources"]],
       "native_template":order["native_template"],"compiler_manifest_sha256":proposal_id(cfg),
       "frame_declaration":order["frame_declaration"],"declared_sheet_format":{"paper":cfg["paper"],"scale":cfg["scale"],"room_tags":cfg.get("room_tags",True)},"source_level_evidence":evidence,
       "projection":projection,"blockers":blocked,"professional_approval":False,"design_inferred":False,
       "alignment_verified":False,"submission_performed":False,"limitations":list(LIMITS)}
    p["confirmation_sha256"]=proposal_id(p)
    data=canonical(p);require(len(data)<=MAX_PLAN,"Plan de producción excede límite.")
    return data,order,models,template,report


def plan(raw,files):return prepare(raw,files)[0]


def confirmed(raw,files,plan_raw,confirmation,cache=None):
    require(isinstance(plan_raw,bytes) and 0<len(plan_raw)<=MAX_PLAN,"Plan de producción fuera de límites.")
    parsed=decode(plan_raw,MAX_PLAN)
    require(isinstance(parsed,dict) and parsed.get("schema")==PLAN and parsed.get("order_raw")==ident(raw),
            "Orden, fuentes o plan cambiaron; prepara un plan nuevo.")
    require(parsed.get("status")=="ready_for_exact_drawing_confirmation" and digest(confirmation)
            and parsed.get("confirmation_sha256")==confirmation
            and proposal_id({k:v for k,v in parsed.items() if k!="confirmation_sha256"})==confirmation,
            "Revisa y confirma el plan exacto sin bloqueos.")
    p,order,models,template,report=prepare(raw,files,cache)
    require(p==plan_raw,"Orden, fuentes o plan cambiaron; prepara un plan nuevo.")
    return parsed,order,models,template,report


def strict_first_archive(raw):
    require(isinstance(raw,bytes) and 22<len(raw)<=native.MAX_ARCHIVE,"ZIP de producción fuera de límites.")
    end=len(raw)-22
    require(raw[end:end+4]==b"PK\x05\x06","Directorio ZIP de producción inválido.")
    disk,first,n,total,size,offset,comment=struct.unpack_from("<4H2LH",raw,end+4)
    require(disk==first==comment==0 and n==total and 4<=total<=2*native.MAX_SHEETS+2
            and size<=MAX_CENTRAL_DIRECTORY and offset+size==end,"Directorio ZIP fuera de límites.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            require(len(infos)==total and sum(x.file_size for x in infos)<=native.MAX_EXPANDED,"ZIP expandido fuera de límites.")
            names=set();cursor=0
            for x in infos:
                name=x.filename
                require(name==x.orig_filename and name.casefold() not in names and (name in ("manifest.json","sheet-register.csv") or native.PLAN.fullmatch(name))
                        and x.flag_bits==0 and not x.extra and not x.comment and not x.is_dir()
                        and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and x.compress_type in (0,8)
                        and 0<x.file_size<=native.MAX_ARCHIVE and (name!="manifest.json" or x.file_size<=native.MAX_JSON),
                        "Miembro de primera producción inválido.")
                b,cursor=release_ledger._exact_closure_member(raw,x,cursor,offset)
                if name=="manifest.json":decode(b,native.MAX_JSON)
                del b
                names.add(name.casefold())
            require(cursor==offset,"ZIP contiene datos locales ocultos.")
    except (zipfile.BadZipFile,RuntimeError,UnicodeError,OverflowError,struct.error,zlib.error) as e:
        raise ValueError("ZIP de producción inválido.") from e
    return native.inspect_package(raw)


def verify_output(output,p,order,models,template,preview,plan_raw):
    parsed=strict_first_archive(output);m=parsed["manifest"];cfg=order["compiler_manifest"]
    keys={"status","config","levels","sheets","limitations","native_pdf_emission_policy","sheet_profile_sha256","unused_sheet_register"}
    if len(cfg["levels"])==1:keys|={"source_models","extent_m","warnings"}
    require(set(m)==keys,"Manifiesto de primera producción contiene alcance o afirmaciones no admitidas.")
    require(m["sheet_profile_sha256"]==proposal_id(cfg["sheet_profile"]),"Perfil de láminas no corresponde a la orden exacta.")
    if len(cfg["levels"])==1:
        require(all(canonical(m[k])==canonical(m["levels"][0][k]) for k in ("source_models","extent_m","warnings")),
                "Inventarios de nivel de primera producción contradictorios.")
    expected_limitations=preview["limitations"]+["PDF IFC nativo directo v2: extremos y multiplicidad de trazos de modelo DXF re-leídos a tolerancia de papel; no equivalencia de píxeles, CTB ni aprobación. Las copias históricas pueden conservar PDF legado expresamente no verificado."]
    require(m["limitations"]==expected_limitations,"Declaraciones de alcance de primera producción cambiaron.")
    sheet_keys={"level","discipline","content_sha256","file_prefix","files","segments","element_count","room_labels","overlay_operation_ids","sheet_metadata","native_titleblock","native_model_sha256","native_pdf_emission"}
    audit_keys={"source_dxf_sha256","output_sha256","original_entities_verified","viewport_handle","native_insert_handle","editable_attributes","content_signature_component","template_confirmation_sha256","limitations"}
    for sheet in parsed["sheets"].values():
        require(set(sheet)==sheet_keys and sheet["overlay_operation_ids"]==[] and set(sheet["native_titleblock"])==audit_keys
                and digest(sheet["native_titleblock"]["source_dxf_sha256"])
                and sheet["native_titleblock"]["limitations"]==["Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación."],
                "Lámina de primera producción contiene declaraciones no admitidas.")
    require(all(set(l)=={"level","source_models","sheets","extent_m","warnings"} for l in m["levels"]),
            "Declaración de nivel no admitida.")
    require(canonical(m["config"])==canonical(cfg) and parsed["source_bindings"]=={n:sha(b) for n,b in models}
            and m.get("native_pdf_emission_policy")==V2,"Paquete no corresponde a la orden/fuentes exactas.")
    require(canonical(projected(m))==canonical(p["projection"]),"Inventario, alcance o firmas de láminas no reproducen el plan.")
    baseline={native.identity(s):s for s in preview["sheets"]}
    require(set(baseline)==set(parsed["sheets"]) and all(native._same_manifest_sheet(parsed["sheets"][k],v)
            and parsed["sheets"][k].get("native_model_sha256")==v["native_model_sha256"]
            and native.pdf_emission_schema(parsed["sheets"][k])==V2 for k,v in baseline.items()),
            "Firmas nativas de producción no reproducen la vista previa exacta.")
    check=cad_execution.run("native_prior_issue_verify",{"components":[{"level":k[0],"discipline":k[1],
            "component":native._native_component(s),"model_sha256":s["native_model_sha256"],"exact_first_source_tags":True} for k,s in baseline.items()]},[output,template])
    require(check.get("verified_sheets")==len(baseline),"No se pudieron verificar todos los artefactos nativos producidos.")
    receipt={"schema":RECEIPT,"status":"received_documentary_review_required","work_order_id":order["work_order_id"],
             "order_raw":p["order_raw"],"plan_raw":ident(plan_raw),"confirmation_sha256":p["confirmation_sha256"],
             "source_identities":p["source_identities"],"native_template":p["native_template"],
             "archive":ident(output),"manifest_sha256":sha(parsed["files"]["manifest.json"]),
             "sheets":[{"level":s["level"],"discipline":s["discipline"],"sheet_id":s["sheet_metadata"]["sheet_id"],
                        "sheet_revision":s["sheet_metadata"]["revision"],"content_sha256":s["content_sha256"],
                        "native_model_sha256":s["native_model_sha256"],"pdf_emission":s["native_pdf_emission"],
                        "files":s["files"]} for s in parsed["sheets"].values()],
             "counts":{"verified_sheets":len(baseline),"verified_artifacts":2*len(baseline),
                       "model_line_occurrences":sum(s["segments"] for s in baseline.values())},
             "source_plan_reproduced":True,"native_artifacts_semantically_rechecked":True,"exact_emitted_source_tags_rechecked":True,
             "archive_bytes_reproduced":False,"pre_titleblock_source_dxf_hash_reproduced":False,"professional_approval":False,"authorship_authenticated":False,
             "design_inferred":False,"alignment_verified":False,"submission_performed":False,"limitations":list(LIMITS)}
    receipt["receipt_sha256"]=proposal_id(receipt)
    data=canonical(receipt);require(len(data)<=MAX_RECEIPT,"Recibo de producción excede límite.")
    return data


def execute_with_receipt(raw,files,plan_raw,confirmation):
    cache={}
    p,order,models,template,preview=confirmed(raw,files,plan_raw,confirmation,cache)
    output=compiler.compile_plans(models,order["compiler_manifest"],geometry_cache=cache,native_template_blob=template)
    # Publish no package if independent native artifact check fails; return
    # its actual receipt, not a second expensive verification/replay.
    receipt=verify_output(output,p,order,models,template,preview,plan_raw)
    return output,receipt


def execute(raw,files,plan_raw,confirmation):
    # Keep the CLI/test caller's original bytes-only contract.
    return execute_with_receipt(raw,files,plan_raw,confirmation)[0]


def verify(raw,files,plan_raw,confirmation,output):
    p,order,models,template,preview=confirmed(raw,files,plan_raw,confirmation)
    return verify_output(output,p,order,models,template,preview,plan_raw)
