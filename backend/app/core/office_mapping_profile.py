"""Reusable office schema proposal, deliberately separate from prior targets/approval.

All native parsing runs under the existing bounded CAD/document worker in API.
The reusable profile captures structural metadata only; source bytes, prior
filenames, values, IDs, aliases and approval never enter the portable profile.
"""
import copy,io,json,re,zipfile
from collections import defaultdict
from app.core import release_closure as closure,release_ledger as ledger
from app.core.release_xlsx import Workbook
from app.core.release_docx import DocxTable
from app.core.release_dxf import DxfArtifact,tag as dxf_tag

SCHEMA="office-closure-mapping-profile/v1"
MAX_PROFILE=512*1024
MAX_SELECTION=256*1024
MAX_ROLES=4
MAX_SCHEMA_CELLS=20000
HEX=re.compile(r"[a-f0-9]{64}\Z")
FORMATS={"csv","xlsx","docx","dxf"}
ALIAS_POLICY="declare_per_release_no_prior_target_ids"
PROFILE_LIMITATIONS=["Perfil de mapeo estructural, no autorización ni contrato. No conserva IDs, valores, alias concretos o nombres de archivos previos.",
                     "Alias se declaran explícitamente en cada reutilización; la nueva fuente y contrato deben revalidarse. Firma/autoría no autenticadas.",
                     "Columnas/tags y clases escalares verificadas; no garantiza diseño, cumplimiento, fidelidad visual ni editabilidad de valores nuevos."]


class ProfileIssue(ValueError):
    """Fixed schema diagnostics; never expose old target ID/value content."""


def require(ok,reason):
    if not ok:raise ProfileIssue(reason)


def _format(name):
    return name.rsplit(".",1)[-1].lower()


def _keys(x,keys):
    return isinstance(x,dict) and set(x)==set(keys)


def _mapping(role,fmt,m,aliases=None):
    """Validate structural mapping keys independently; no fabricated contract."""
    layout={"csv":{"delimiter","id_column"},"xlsx":{"worksheet","header_row","id_column"},
            "docx":{"table_index","header_row","id_column"},"dxf":{"layout","block","id_tag"}}
    require(role in closure.ROLES and fmt in FORMATS and (role=="native_dxf")== (fmt=="dxf"),"Rol y formato incompatibles.")
    require(_keys(m,{"role","fields"}|layout[fmt]) and m["role"]==role,"Mapeo estructural inválido.")
    fields=m["fields"];require(isinstance(fields,dict) and 1<=len(fields)<=closure.MAX_COLUMNS,"Campos de perfil fuera de límites.")
    if fmt=="csv":require(m["delimiter"] in (",",";"),"Separador CSV no admitido.")
    if fmt=="xlsx":require(closure.safe_text(m["worksheet"],31) and type(m["header_row"]) is int and 1<=m["header_row"]<=closure.MAX_ROWS,"Hoja o encabezado XLSX inválidos.")
    if fmt=="docx":require(type(m["table_index"]) is int and 1<=m["table_index"]<=100 and type(m["header_row"]) is int and 1<=m["header_row"]<=closure.MAX_ROWS,"Tabla o encabezado DOCX inválidos.")
    if fmt=="dxf":
        require(closure.safe_text(m["layout"],64) and closure.safe_text(m["block"],64) and dxf_tag(m["id_tag"]),"Layout, bloque o ID DXF inválidos.")
        id_key=m["id_tag"].casefold()
    else:
        require(closure.safe_text(m["id_column"]),"Columna ID inválida.");id_key=m["id_column"]
    value_key,unit_key=("attribute_tag","unit_tag") if fmt=="dxf" else ("value_column","unit_column")
    values=set();units=set()
    for field,b in fields.items():
        require(closure.token(field) and isinstance(b,dict) and set(b) in ({value_key,"fixed_unit"},{value_key,unit_key}),"Campo/unidad de perfil inválidos.")
        if fmt=="dxf":
            require(dxf_tag(b[value_key]) and (unit_key not in b or dxf_tag(b[unit_key])),"Tag DXF inválido.")
            value=b[value_key].casefold();unit=b.get(unit_key,"").casefold()
        else:
            require(closure.safe_text(b[value_key]) and (unit_key not in b or closure.safe_text(b[unit_key])),"Columna de campo/unidad inválida.")
            value=b[value_key];unit=b.get(unit_key,"")
        require("fixed_unit" not in b or closure.safe_text(b["fixed_unit"]),"Unidad fija inválida.")
        require(value not in values,"Campos comparten una celda de valor.")
        values.add(value)
        if unit_key in b:units.add(unit)
    require(id_key not in values|units and not values&units,"ID, valor y unidad no son independientes.")
    result=copy.deepcopy(m)
    if aliases is not None:
        require(isinstance(aliases,dict) and len(aliases)<=closure.MAX_ROWS and all(closure.token(k) and closure.token(v) for k,v in aliases.items()),"Alias nuevos inválidos.")
        require(len(set(aliases.values()))==len(aliases) and all(k==v or v not in aliases for k,v in aliases.items()),"Alias nuevos colisionan o forman cadenas.")
        result["aliases"]=copy.deepcopy(aliases)
    return result


def _safe_scalar(value,blank=False):
    return (value=="" and blank) or closure.safe_text(value)


def _schema(name,blob,mapping):
    """Independently inspect exact selected schema and every mapped scalar.

    Return structural metadata, aggregate inspection evidence, local IDs only
    for the in-memory alias validation. No row values enter signatures.
    """
    require(isinstance(blob,bytes) and 0<len(blob)<=closure.MAX_BYTES and isinstance(name,str) and closure.FILE.fullmatch(name),"Archivo fuera de límites o nombre no admitido.")
    fmt=_format(name);role=mapping["role"];_mapping(role,fmt,{k:v for k,v in mapping.items() if k!="aliases"})
    fields=mapping["fields"];ids=set();blanks=0
    if fmt=="dxf":
        book=DxfArtifact(blob,mapping)
        require(book.definition.name==mapping["block"] and book.layout.name==mapping["layout"],"Nombre literal de bloque/layout DXF cambió.")
        tags=sorted(e.dxf.tag for e in book.definition.query("ATTDEF"))
        require(len(tags)<=closure.MAX_COLUMNS and all(dxf_tag(t) for t in tags),"Schema ATTDEF no admitido.")
        needed={mapping["id_tag"]}|{b["attribute_tag"] for b in fields.values()}|{b["unit_tag"] for b in fields.values() if "unit_tag" in b}
        require(needed<=set(tags),"ATTDEF literal declarado ausente o con otra escritura.")
        require(1<=len(book.ids)<=closure.MAX_ROWS and len(book.ids)*len(fields)<=MAX_SCHEMA_CELLS,"Límite de registros/atributos DXF excedido o no hay registros.")
        shapes=set()
        for identity,matches in book.ids.items():
            require(closure.token(identity) and len(matches)==1,"ID de equipo ausente, no token o duplicado en layout.")
            ins,attrs=matches[0]
            shape=tuple(sorted(v[0].dxf.tag for v in attrs.values()))
            require(len(shape)<=closure.MAX_COLUMNS and all(dxf_tag(t) for t in shape) and needed<=set(shape),"Tags literales de instancia incompatibles.")
            shapes.add(shape)
            require(len(shapes)==1,"Instancias de bloque tienen distintos esquemas ATTRIB.")
            for b in fields.values():book.cell(identity,b) # validates ID/value/unit visibility, literal raw offset, dependencies
            ids.add(identity)
        signature={"format":fmt,"layout":book.layout.name,"block":book.definition.name,"definition_tags":tags,
                   "instance_tags":list(next(iter(shapes))),"outside_layout_presence":bool(book.outside_scope)}
        return signature,{"rows_checked":len(ids),"mapped_cells_checked":len(ids)*len(fields),"blank_value_cells":0,
                          "outside_layout_occurrences":book.outside_scope},ids
    book=None
    if fmt=="xlsx":
        book=Workbook(blob,mapping["worksheet"],mapping["header_row"]);rows=book.rows
        require(book.worksheet==mapping["worksheet"] and not book.formulas,"Hoja XLSX oculta/dependiente o libro de sólo lectura.")
    elif fmt=="docx":
        book=DocxTable(blob,mapping["table_index"],mapping["header_row"]);rows=book.rows
        require(not book.read_only_reasons,"Documento Word dependiente, protegido o no modificable.")
    else:
        _,rows,_=closure.parse_csv(blob,mapping["delimiter"])
    headers=rows[0]
    require(1<=len(headers)<=closure.MAX_COLUMNS and all(closure.safe_text(h) for h in headers) and len({h.casefold() for h in headers})==len(headers),"Encabezado vacío, ambiguo o duplicado.")
    needed={mapping["id_column"]}|{b["value_column"] for b in fields.values()}|{b["unit_column"] for b in fields.values() if "unit_column" in b}
    require(needed<=set(headers),"Falta columna literal del mapa estructural.")
    require(1<=len(rows)-1<=closure.MAX_ROWS and (len(rows)-1)*len(needed)<=MAX_SCHEMA_CELLS,"Límite de filas/celdas mapeadas excedido o no hay registros.")
    indexes={h:headers.index(h) for h in needed};kinds=defaultdict(set)
    mandatory={mapping["id_column"]}|{b["unit_column"] for b in fields.values() if "unit_column" in b}
    for i,row in enumerate(rows[1:],1):
        identity=row[indexes[mapping["id_column"]]]
        require(closure.token(identity) and identity not in ids,"ID tabular no token, ausente o duplicado.")
        ids.add(identity)
        for col,j in indexes.items():
            value=row[j]
            require(_safe_scalar(value,blank=col not in mandatory),"Texto mapeado inseguro o unidad/ID ausente.")
            if book:
                cell=book.cell(i,j)
                if value=="" and col not in mandatory:
                    # True empty scalar is not a structural drift nor an
                    # authorized target; hidden/merged/complex blank isn't safe.
                    require(cell.kind=="blank" and cell.reason in ("","empty_scalar"),"Celda mapeada vacía pero oculta/ambigua/no escalar.")
                    blanks+=1;continue
                require(cell.writable and not book.edit_reason(i,j,value),"Celda mapeada oculta, dependiente o no escalar modificable.")
                kinds[col].add(cell.kind)
            elif value=="":blanks+=1
            else:kinds[col].add("text")
    require(all(kinds[c] for c in needed),"Columna mapeada completamente vacía; esquema de escalares sin evidencia.")
    signature={"format":fmt,"headers":headers,"mapped_scalar_kinds":{c:sorted(kinds[c]) for c in sorted(needed)}}
    if fmt=="csv":signature["delimiter"]=mapping["delimiter"]
    elif fmt=="xlsx":signature.update(worksheet=book.worksheet,header_row=book.header_row)
    else:signature.update(table_index=book.table_index,header_row=book.header_row)
    return signature,{"rows_checked":len(ids),"mapped_cells_checked":len(ids)*len(needed),"blank_value_cells":blanks},ids


def _inspect_schema(name,blob,mapping):
    try:return _schema(name,blob,mapping)
    except ProfileIssue:raise
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RuntimeError,zipfile.BadZipFile) as exc:
        raise ProfileIssue("Formato o estructura no verificable por adaptador determinista.") from exc


def _role_profile(name,blob,declared):
    fmt=_format(name);role=declared["role"]
    mapping=_mapping(role,fmt,{k:v for k,v in declared.items() if k!="aliases"})
    signature,stats,_=_inspect_schema(name,blob,mapping)
    return {"format":fmt,"mapping":mapping,"schema_signature":signature,"schema_sha256":closure.digest(signature),
            "aliases_policy":ALIAS_POLICY},stats


def candidate(closure_zip):
    """Only produce a reusable candidate after actual isolated closure reread."""
    receipt,_=ledger.closure_contents(closure_zip)
    roles={};observations=[];blockers=[]
    # Same already verified immutable ZIP; output bytes remain in worker only.
    with zipfile.ZipFile(io.BytesIO(closure_zip)) as archive:
        for name,m in sorted(receipt["mappings"].items()):
            role=m["role"];blob=archive.read("copies/"+name)
            try:
                p,stats=_role_profile(name,blob,m);roles[role]=p
                observations.append({"role":role,"format":p["format"],"prior_aliases_present":bool(m["aliases"]),**stats})
            except ProfileIssue as exc:blockers.append({"role":role,"reason":str(exc)})
    provenance={"closure_zip_sha256":closure.sha(closure_zip),"verified_receipt_sha256":receipt["receipt_sha256"],
                "actual_output_copies_reread":True,"approval_inherited":False}
    if blockers:return {"status":"profile_candidate_blocked","profile":None,"provenance":provenance,"observations":observations,"blockers":blockers}
    require(1<=len(roles)<=MAX_ROLES,"Roles de perfil fuera de límites.")
    profile={"schema":SCHEMA,"roles":roles,"limitations":list(PROFILE_LIMITATIONS)}
    profile["profile_sha256"]=closure.digest(profile)
    _validate_profile(profile)
    return {"status":"profile_candidate_available","profile":profile,"provenance":provenance,"observations":observations,"blockers":[]}


def _validate_profile(profile):
    require(_keys(profile,{"schema","roles","limitations","profile_sha256"}) and profile["schema"]==SCHEMA and
            isinstance(profile["roles"],dict) and 1<=len(profile["roles"])<=MAX_ROLES and profile["limitations"]==PROFILE_LIMITATIONS and
            isinstance(profile["profile_sha256"],str) and HEX.fullmatch(profile["profile_sha256"]) is not None and
            closure.digest({k:v for k,v in profile.items() if k!="profile_sha256"})==profile["profile_sha256"],
            "Perfil/hash estructural no admitido.")
    require(len(json.dumps(profile,ensure_ascii=False,separators=(",",":")).encode())<=MAX_PROFILE,"Perfil supera límite de tamaño.")
    for role,p in profile["roles"].items():
        require(_keys(p,{"format","mapping","schema_signature","schema_sha256","aliases_policy"}) and p["aliases_policy"]==ALIAS_POLICY and p["format"] in FORMATS,
                "Entrada de rol del perfil inválida.")
        fmt=p["format"];_mapping(role,fmt,p["mapping"])
        s=p["schema_signature"]
        require(isinstance(s,dict) and isinstance(p["schema_sha256"],str) and HEX.fullmatch(p["schema_sha256"]) is not None and closure.digest(s)==p["schema_sha256"],
                "Firma de esquema no coincide.")
        extra={"csv":{"delimiter"},"xlsx":{"worksheet","header_row"},"docx":{"table_index","header_row"},"dxf":{"layout","block","definition_tags","instance_tags","outside_layout_presence"}}[fmt]
        require(_keys(s,{"format"}|extra|({"headers","mapped_scalar_kinds"} if fmt!="dxf" else set())) and s["format"]==fmt,"Campos de firma estructural inválidos.")
        if fmt=="dxf":
            require(type(s["outside_layout_presence"]) is bool and all(isinstance(s[k],list) and 1<=len(s[k])<=closure.MAX_COLUMNS and len(set(s[k]))==len(s[k]) and all(dxf_tag(t) for t in s[k]) for k in ("definition_tags","instance_tags")),
                    "Tags de firma estructural inválidos.")
            require(s["layout"]==p["mapping"]["layout"] and s["block"]==p["mapping"]["block"],"Firma de layout/bloque no coincide.")
        else:
            require(isinstance(s["headers"],list) and 1<=len(s["headers"])<=closure.MAX_COLUMNS and all(closure.safe_text(h) for h in s["headers"]) and
                    len({h.casefold() for h in s["headers"]})==len(s["headers"]) and isinstance(s["mapped_scalar_kinds"],dict),
                    "Firma de encabezado inválida.")
            needed={p["mapping"]["id_column"]}|{b["value_column"] for b in p["mapping"]["fields"].values()}|{b["unit_column"] for b in p["mapping"]["fields"].values() if "unit_column" in b}
            require(set(s["mapped_scalar_kinds"])==needed and needed<=set(s["headers"]) and
                    all(isinstance(v,list) and 1<=len(v)<=4 and all(k in ({"text"} if fmt!="xlsx" else {"numeric","shared","inline"}) for k in v) for v in s["mapped_scalar_kinds"].values()),
                    "Tipos escalares de firma inválidos.")
            require(all(s[k]==p["mapping"][k] for k in extra),"Firma no coincide con localizador declarado.")
    return profile


def _aliases(aliases,ids):
    for canonical,local in aliases.items():
        require(local in ids,"Alias nuevo apunta a ID no observado en la fuente.")
        require(canonical==local or canonical not in ids,"Alias y su ID canónico aparecen simultáneamente.")


def apply(profile_blob,files,selection):
    """Reinspect new files per explicit role. Proposal only, no approval."""
    require(isinstance(profile_blob,bytes) and 0<len(profile_blob)<=MAX_PROFILE,"Perfil vacío o supera límite.")
    try:profile=_validate_profile(ledger.decode(profile_blob))
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError) as exc:
        raise ProfileIssue("Perfil portable inválido o hash/estructura no coinciden.") from exc
    require(isinstance(selection,dict) and set(selection)==set(profile["roles"]) and len(json.dumps(selection,ensure_ascii=False,separators=(",",":")).encode())<=MAX_SELECTION,"Selecciona explícitamente un archivo y alias nuevos por cada rol del perfil dentro del límite.")
    require(isinstance(files,list) and len(files)==len(selection)<=MAX_ROLES,"Número de fuentes distinto de roles declarados.")
    require(all(isinstance(n,str) and closure.FILE.fullmatch(n) and isinstance(b,bytes) and 0<len(b)<=closure.MAX_BYTES for n,b in files),"Fuente nueva fuera de límites.")
    byname=dict(files);require(len(byname)==len(files) and len({n.casefold() for n,_ in files})==len(files),"Nombres nuevos duplicados.")
    selected=[]
    for role,s in selection.items():
        require(_keys(s,{"file","aliases"}) and isinstance(s["file"],str) and s["file"] in byname and isinstance(s["aliases"],dict),"Selección de rol/alias nueva inválida.")
        selected.append(s["file"])
    require(len(set(selected))==len(files) and set(selected)==set(byname),"Una fuente por rol, no se reutiliza un archivo entre roles.")
    require(len({closure.sha(b) for _,b in files})==len(files),"Fuentes nuevas idénticas entre roles.")
    proposal={};observations=[];blockers=[]
    for role,p in sorted(profile["roles"].items()):
        s=selection[role];name=s["file"];blob=byname[name]
        try:
            require(_format(name)==p["format"],"Formato de fuente nueva distinto del perfil.")
            mapping=_mapping(role,p["format"],p["mapping"],s["aliases"])
            signature,stats,ids=_inspect_schema(name,blob,mapping)
            require(closure.digest(signature)==p["schema_sha256"],"Deriva estructural: encabezados, localizador, tipos escalares o tags distintos.")
            _aliases(mapping["aliases"],ids)
            proposal[name]=mapping
            observations.append({"role":role,"file":name,"source_sha256":closure.sha(blob),"schema_sha256":p["schema_sha256"],
                                 "status":"structural_signature_matches","reused_field_bindings":len(mapping["fields"]),"reused_locator_bindings":len(mapping)-3,"new_alias_declarations":len(mapping["aliases"]),**stats})
        except ProfileIssue as exc:blockers.append({"role":role,"file":name,"reason":str(exc)})
    report={"status":"profile_reuse_blocked" if blockers else "mapping_proposal_requires_new_approved_contract",
            "profile_sha256":profile["profile_sha256"],"mappings":None if blockers else proposal,
            "observations":observations,"blockers":blockers,"new_contract_required":True,"approval_inherited":False,
            "proposal_only":True,"effort_proxy":{"required_role_selections":len(selection),"reused_field_bindings":sum(o["reused_field_bindings"] for o in observations),
                                                "reused_locator_bindings":sum(o["reused_locator_bindings"] for o in observations),
                                                "new_alias_declarations":sum(o["new_alias_declarations"] for o in observations)},
            "limitations":["No se infieren IDs, valores, unidades de fila, contrato ni aprobación. Verifica nuevos valores/unidades y roles con Cierre de cambios.",
                           "La firma corresponde a esquema y escalares del alcance elegido, no a fidelidad visual, geometría, normativa ni tiempo humano ahorrado."]}
    report["mapping_proposal_sha256"]=closure.digest(report)
    return report
