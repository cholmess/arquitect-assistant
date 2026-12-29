"""Read-only bounded native shape inventory. No approvals, mutations, or inferred mappings."""
import csv,io,json,posixpath,re,stat,struct,zipfile
from collections import Counter
from app.core import release_closure as closure,office_mapping_profile as profiles,cad_revision
from app.core.release_xlsx import (xml, q, REL, PKG, CONTENT, NS, SAFE_PART, MAX_MEMBERS, MAX_UNCOMPRESSED,
                                     MAX_PART, MAX_CENTRAL_DIRECTORY, coordinates, reference, text_items, BASE_REL_TYPES, DEPENDENCY_REL_TYPES, Workbook)
from app.core.release_docx import WORD, WORD_REL_TYPES
W="{"+WORD+"}"
MAX_SELECTION=32*1024
MAX_OUTPUT=512*1024
MAX_SHEETS=64
MAX_TABLES=100
MAX_SHOW=100
SHEET_TYPE=REL+"/worksheet"
SHARED_TYPE=REL+"/sharedStrings"
OFFICE_TYPE=REL+"/officeDocument"
ACTIONS={
 "binary_or_active_part":"El escritor nativo actual no admite partes binarias/activas. Solicita al autor un registro literal separado y verificable; la fuente original no se modifica.",
 "external_relationship":"No se abren destinos externos. Solicita al autor una versión controlada sin dependencias o un registro literal independiente.",
 "defined_names":"El escritor actual considera los nombres definidos una dependencia; solicita un registro literal separado.",
 "unsupported_relationship":"Existe una relación no admitida por el escritor nativo actual. No se evalúa ni se sigue; solicita al autor una fuente literal independiente.",
 "non_scalar_dependencies":"Hay fórmulas, campos, protecciones u otras dependencias. No se propone escritura automática.",
 "no_direct_tables":"No hay tabla directa para declarar columnas. Solicita al autor un registro estructurado; no se infiere texto libre.",
 "merged_or_omitted_table":"La tabla presenta celdas combinadas/omitidas; el escritor exige tabla rectangular exacta.",
 "no_attributed_inserts":"No se observaron INSERT con ATTRIB en alcance directo. No se infiere geometría ni identidad.",
 "unsupported_dxf_native":"El escritor requiere DXF de texto UTF-8 R2007–2018, sin reparación. Solicita exportación autorizada desde CAD, sin deducir atributos.",
 "filename_not_admitted":"El nombre no cumple el contrato de cierre (simple ASCII, extensión admitida). Renombra una copia local antes de mapear; no cambia su contenido.",
 "header_ambiguous":"Declara una fila de encabezados textual, única y no combinada; no se propone una fila automáticamente.",
 "scope_not_verified":"El alcance no es verificable por los adaptadores actuales. Revisa el motivo y usa un registro literal separado si procede.",
 "choose_delimiter":"Elige explícitamente coma o punto y coma antes de inspeccionar filas CSV.",
 "row_identity_not_token":"La columna ID contiene filas ausentes, duplicadas o sin token exacto. Solicita un identificador estable explícito del autor."
}

def require(ok,detail):
    if not ok:raise ValueError(detail)

def safe_label(v):
    # Labels are metadata only; unsupported controls and formula-like strings
    # never become exportable fields. Do not return arbitrary row values.
    return v if closure.safe_text(v) else None

def file_format(name):
    require(isinstance(name,str) and len(name)<=255 and "/" not in name and "\\" not in name and not any(ord(c)<32 for c in name),"Nombre de fuente inválido.")
    fmt=name.rsplit(".",1)[-1].lower()
    require(fmt in {"xlsx","csv","docx","dxf"},"Formato no admitido.")
    return fmt

def valid_request(options,sizes):
    if not isinstance(options,dict) or set(options)!={"name","selection"} or not isinstance(options["selection"],dict) or not isinstance(sizes,list) or len(sizes)!=1 or type(sizes[0]) is not int or not 0<sizes[0]<=closure.MAX_BYTES:return False
    try:file_format(options["name"])
    except ValueError:return False
    return len(json.dumps(options["selection"],ensure_ascii=False,separators=(",",":")).encode())<=MAX_SELECTION

def zip_index(blob):
    """Validate package allocation/paths without reading binary or unknown parts."""
    end=blob.rfind(b"PK\x05\x06",max(0,len(blob)-65557))
    require(end>=0 and end+22<=len(blob),"Directorio OOXML inválido.")
    disk,first,on_disk,total,size,offset,comment=struct.unpack_from("<4H2LH",blob,end+4)
    require(not disk and not first and on_disk==total and 1<=total<=MAX_MEMBERS and size<=MAX_CENTRAL_DIRECTORY and offset+size==end and end+22+comment==len(blob) and blob.startswith(b"PK\x03\x04"),"Directorio OOXML no admitido.")
    z=zipfile.ZipFile(io.BytesIO(blob))
    try:
        entries=z.infolist()
        require(len(entries)==total and sum(x.file_size for x in entries)<=MAX_UNCOMPRESSED,"Paquete OOXML supera límites.")
        names=set()
        for i in entries:
            n=i.filename
            require(n==i.orig_filename and (n=="[Content_Types].xml" or SAFE_PART.fullmatch(n)) and all(x not in ("",".","..") for x in n.split("/")) and n.casefold() not in names and not i.flag_bits&1 and 0<=i.file_size<=MAX_PART and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and i.file_size<=1024*max(i.compress_size,1),"Miembro OOXML no admitido.")
            names.add(n.casefold())
        return z
    except Exception:z.close();raise

def read_xml(z,path):
    require(path in z.namelist(),"Parte OOXML necesaria ausente.")
    require(path.endswith((".xml",".rels")),"Parte de metadatos no XML.")
    return xml(z.read(path))

def rel_index(z):
    """Resolve only bounded internal part names, never dereference external URIs."""
    names=set(z.namelist()); out={}; external=0
    for name in sorted(names):
        if not name.endswith(".rels"):continue
        root=read_xml(z,name)
        require(root.tag=="{"+PKG+"}Relationships","Relaciones OOXML no admitidas.")
        directory,tail=posixpath.split(name)
        if name!="_rels/.rels":
            require(posixpath.basename(directory)=="_rels" and tail[:-5] and posixpath.join(posixpath.dirname(directory),tail[:-5]) in names,"Relación sin propietario.")
        rels={}
        for r in root:
            rid,typ,target,mode=r.get("Id"),r.get("Type"),r.get("Target"),r.get("TargetMode","Internal")
            require(r.tag=="{"+PKG+"}Relationship" and not len(r) and set(r.attrib)<= {"Id","Type","Target","TargetMode"} and rid and typ and target and rid not in rels and mode in ("Internal","External"),"Relación OOXML inválida.")
            if mode=="External":
                external+=1;rels[rid]=(typ,None);continue
            require(not any(c in target for c in "\\:%#?"),"Ruta interna OOXML no admitida.")
            path=posixpath.normpath(target.lstrip("/") if target.startswith("/") else posixpath.join(posixpath.dirname(directory),target))
            require(not path.startswith("../") and path in names and not path.endswith(".rels") and path!="[Content_Types].xml","Destino interno no admitido.")
            rels[rid]=(typ,path)
        out[name]=rels
    return out,external

def mime_index(z):
    root=read_xml(z,"[Content_Types].xml")
    require(root.tag=="{"+CONTENT+"}Types","Tipos OOXML no admitidos.")
    overrides={};defaults={};names=set(z.namelist())
    for x in root:
        typ=x.get("ContentType")
        require(typ and not len(x),"Tipo OOXML inválido.")
        if x.tag=="{"+CONTENT+"}Override":
            name=x.get("PartName","")
            require(name.startswith("/") and name[1:] in names and name[1:].casefold() not in overrides,"Tipo OOXML ambiguo.")
            overrides[name[1:].casefold()]=typ
        elif x.tag=="{"+CONTENT+"}Default":
            ext=x.get("Extension","").casefold()
            require(ext and ext not in defaults,"Tipo OOXML ambiguo.")
            defaults[ext]=typ
        else:raise ValueError("Tipo OOXML no admitido.")
    return {n:overrides.get(n.casefold(),defaults.get(n.rsplit(".",1)[-1].casefold())) for n in names if n!="[Content_Types].xml"}

def package_flags(z,types,rels,external,fmt):
    names=z.namelist();bad=sum(n.lower().endswith((".bin",".vba")) or any(x in n.lower() for x in ("vbaproject","macrosheet","externallink","connections.xml","activex","embeddings/","_xmlsignatures/","customui","querytables/","ctrlprops/")) or any(x in (types.get(n) or "").lower() for x in ("macroenabled","externallink","vba","activex")) for n in names)
    issues=[]
    if bad:issues.append("binary_or_active_part")
    if external:issues.append("external_relationship")
    unsupported=sum(typ not in (BASE_REL_TYPES if fmt=="xlsx" else WORD_REL_TYPES) for relations in rels.values() for typ,_ in relations.values())
    if unsupported:issues.append("unsupported_relationship")
    if fmt=="xlsx" and any(typ in DEPENDENCY_REL_TYPES for relations in rels.values() for typ,_ in relations.values()):issues.append("non_scalar_dependencies")
    return {"members":len(names),"uncompressed_bytes":sum(i.file_size for i in z.infolist()),"relationship_count":sum(map(len,rels.values())),"external_relationships":external,"unsupported_relationships":unsupported,"binary_or_active_parts":bad,
            "printer_settings_parts":sum(n.startswith("xl/printerSettings/") and n.endswith(".bin") for n in names)},issues

def locator_from(selection,fmt):
    if not selection:return None,None
    require(set(selection) in ({"locator"},{"mapping"},{"mapping","targets"}),"Selección de triage inválida.")
    key="mapping" if "mapping" in selection else "locator";v=selection[key]
    require(isinstance(v,dict),"Declara localizador o mapeo exacto.")
    if key=="mapping":
        mapping=v
        role=mapping.get("role")
        require(isinstance(mapping.get("aliases"),dict),"Declara alias explícitos, incluso un objeto vacío.")
        mapping=profiles._mapping(role,fmt,{k:x for k,x in mapping.items() if k!="aliases"},mapping["aliases"])
        keys={"xlsx":{"worksheet","header_row"},"docx":{"table_index","header_row"},"csv":{"delimiter"},"dxf":{"layout","block"}}[fmt]
        locator={k:mapping[k] for k in keys}
        return locator,mapping
    keys={"xlsx":{"worksheet","header_row"},"docx":{"table_index","header_row"},"csv":{"delimiter"},"dxf":{"layout","block"}}[fmt]
    require(set(v)==keys,"Declara un localizador exacto para el formato.")
    if fmt=="csv":require(v["delimiter"] in (",",";"),"Separador CSV no admitido.")
    if fmt=="xlsx":require(closure.safe_text(v["worksheet"],31) and type(v["header_row"]) is int and 1<=v["header_row"]<=closure.MAX_ROWS,"Localizador XLSX inválido.")
    if fmt=="docx":require(type(v["table_index"]) is int and 1<=v["table_index"]<=MAX_TABLES and type(v["header_row"]) is int and 1<=v["header_row"]<=closure.MAX_ROWS,"Localizador DOCX inválido.")
    if fmt=="dxf":require(closure.safe_text(v["layout"],64) and closure.safe_text(v["block"],64),"Localizador DXF inválido.")
    return v,None

def header_evidence(cells):
    labels=[c["label"] for c in cells if c["label"] is not None]
    counts=Counter(x.casefold() for x in labels)
    return {"cells":cells[:MAX_SHOW],"omitted_cells":max(0,len(cells)-MAX_SHOW),"non_literal_or_empty":sum(c["label"] is None for c in cells),"duplicate_labels":sum(n for n in counts.values() if n>1)}

def identity_evidence(entries):
    counts=Counter(v for _,v in entries if closure.token(v))
    missing=sum(v is None or v=="" for _,v in entries)
    invalid=sum(v is not None and v!="" and not closure.token(v) for _,v in entries)
    duplicate=sum(n for n in counts.values() if n>1)
    coordinates=[coord for coord,v in entries if not closure.token(v) or counts.get(v,0)>1]
    return {"records":len(entries),"token_safe":sum(counts.values()),"missing_or_complex":missing,"non_token":invalid,"duplicate_occurrences":duplicate,
            "sample_issue_coordinates":coordinates[:20],"omitted_issue_coordinates":max(0,len(coordinates)-20),"read_only_counts_not_approval":True}

def excel_scalar(c,shared,allow_numeric=False):
    if c is None or c.find(q("f")) is not None:return None,False
    t=c.get("t","n");value=None;simple=False
    if t=="inlineStr" and c.find(q("is")) is not None:value,simple=text_items(c.find(q("is")))
    if t=="s":
        v=c.find(q("v"))
        if v is not None and (v.text or "").isdigit() and int(v.text)<len(shared):value,simple=shared[int(v.text)]
    if t=="n" and allow_numeric:
        v=c.find(q("v"))
        if v is not None:value=v.text;simple=True
    return value,simple

def word_scalar(c):
    ps=c.findall(W+"p");runs=ps[0].findall(W+"r") if len(ps)==1 else []
    ts=runs[0].findall(W+"t") if len(runs)==1 else []
    if len(ts)!=1 or any(x.tag not in (W+"tcPr",W+"p") for x in c) or any(x.tag not in (W+"pPr",W+"r") for x in ps[0]) or any(x.tag not in (W+"rPr",W+"t") for x in runs[0]):return None
    return ts[0].text

def xlsx_inventory(z,types,rels,loc,mapping=None,targets=None,blob=None):
    path="xl/workbook.xml";main=rels.get("_rels/.rels",{})
    require([p for t,p in main.values() if t==OFFICE_TYPE]==[path],"Libro OOXML no admitido.")
    root=read_xml(z,path)
    require(root.tag==q("workbook"),"Libro OOXML inválido.")
    wr=rels.get("xl/_rels/workbook.xml.rels",{});sheets=root.find(q("sheets"))
    require(sheets is not None and 1<=len(sheets)<=MAX_SHEETS,"Número de hojas supera límites.")
    rows=[];header=None;issues=[];names=set();paths=set()
    defs=root.find(q("definedNames"))
    if defs is not None and len(defs):issues.append("defined_names")
    dependencies=0
    for s in sheets:
        name=s.get("name");rid=s.get("{"+REL+"}id");typ,target=wr.get(rid,(None,None))
        require(name and name.casefold() not in names and target and target not in paths and typ==SHEET_TYPE and types.get(target)=="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml","Hoja OOXML ambigua.")
        names.add(name.casefold());paths.add(target)
        sh=read_xml(z,target)
        require(sh.tag==q("worksheet") and len(sh.findall(q("sheetData")))==1,"Hoja OOXML inválida.")
        data=sh.find(q("sheetData"));seen=set();row_ids=set();max_col=0;hidden=0;selected=None;populated=0
        for row in data:
            require(row.tag==q("row") and (row.get("r") or "").isdigit(),"Fila OOXML no admitida.")
            number=int(row.get("r"));require(1<=number<=1048576 and number not in row_ids,"Fila OOXML duplicada.")
            row_ids.add(number);hidden+=row.get("hidden","0") in ("1","true")
            if loc and name==loc["worksheet"] and number==loc["header_row"]:selected=row
            for c in row.findall(q("c")):
                rr,col=coordinates(c.get("r"));require(rr==number and (rr,col) not in seen,"Celda OOXML duplicada.")
                seen.add((rr,col));max_col=max(max_col,col);populated+=any(c.find(q(t)) is not None for t in ("v","is","f"))
        formula=sum(1 for _ in sh.iter(q("f")))
        deps=sum(1 for t in ("dataValidations","tableParts","pivotTableParts","sheetProtection","conditionalFormatting","extLst","drawing","legacyDrawing","oleObjects") if sh.find(".//"+q(t)) is not None)
        dependencies+=formula+deps
        rows.append({"worksheet":safe_label(name),"state":s.get("state","visible"),"row_records":len(row_ids),"last_row":max(row_ids,default=0),"last_column":max_col,"populated_cells":populated,"formula_cells":formula,"merged_ranges":len(list(sh.iter(q("mergeCell")))),"hidden_rows":hidden,"other_dependency_markers":deps})
        if loc and name==loc["worksheet"]:
            require(selected is not None,"Fila declarada no observada.")
            shared=[]
            pool=[p for t,p in wr.values() if t==SHARED_TYPE]
            require(len(pool)<=1 and (not pool or pool[0]),"Cadenas compartidas ambiguas.")
            if pool:
                st=read_xml(z,pool[0]);require(st.tag==q("sst"),"Cadenas compartidas inválidas.")
                shared=[text_items(x) for x in st if x.tag==q("si")]
            cells=[]
            for c in selected.findall(q("c")):
                value,simple=excel_scalar(c,shared)
                label=safe_label(value) if simple else None
                cells.append({"coordinate":c.get("r"),"kind":c.get("t","n"),"label":label})
            header=header_evidence(cells)
            if mapping:
                hits=[c["coordinate"] for c in cells if c["label"]==mapping["id_column"]]
                if len(hits)==1:
                    _,idcol=coordinates(hits[0]);entries=[]
                    for row in data:
                        n=int(row.get("r"))
                        if n<=loc["header_row"]:continue
                        cell=next((c for c in row.findall(q("c")) if coordinates(c.get("r"))[1]==idcol),None)
                        value,simple=excel_scalar(cell,shared,True)
                        entries.append((reference(n,idcol),value if simple else None))
                    header["declared_id_counts"]=identity_evidence(entries)
            if targets is not None:
                header["target_observations"]=xlsx_targets(sh,data,s,loc,mapping,targets,cells,shared,header,blob)
    if loc:require(header is not None,"Hoja declarada no observada.")
    if dependencies or any(root.find(q(t)) is not None for t in ("workbookProtection","externalReferences","extLst")):issues.append("non_scalar_dependencies")
    return {"worksheets":rows,"defined_names":len(defs) if defs is not None else 0},header,issues

def target_requests(selection,fmt,mapping):
    if "targets" not in selection:return None
    targets=selection["targets"]
    require(fmt=="xlsx" and mapping is not None and isinstance(targets,list) and 1<=len(targets)<=closure.MAX_CHANGES,"Objetivos XLSX explícitos y acotados requeridos.")
    seen=set()
    for t in targets:
        require(isinstance(t,dict) and set(t)=={"id","field"} and closure.token(t["id"]) and closure.token(t["field"]) and t["field"] in mapping["fields"],"ID/campo de objetivo XLSX inválido.")
        key=(t["id"],t["field"]);require(key not in seen,"Objetivo XLSX duplicado.");seen.add(key)
    require({t["field"] for t in targets}==set(mapping["fields"]),"Declara objetivos de todos los campos mapeados.")
    ids={t["id"] for t in targets}|set(mapping["aliases"])
    locals_=[mapping["aliases"].get(i,i) for i in ids]
    require(len(set(locals_))==len(locals_),"Colisión de alias/identidades de objetivos.")
    return targets


def _target(t,mapping,status,coordinate=None):
    return {"id":t["id"],"field":t["field"],"local_id":mapping["aliases"].get(t["id"],t["id"]),"status":status,"coordinate":coordinate}


def _formula_ranges(data):
    # Only formula marker and declared rectangle metadata; never formula text,
    # cached results or evaluation. Shared followers require unique master.
    ranges=[];masters={};followers=[];direct=[]
    def inside(pos,rect):
        a,b=rect;return a[0]<=pos[0]<=b[0] and a[1]<=pos[1]<=b[1]
    for row in data:
        require(all(c.tag==q("c") for c in row),"Contenido de fila ambiguo.")
        for cell in row:
            pos=coordinates(cell.get("r"));fs=cell.findall(q("f"));require(len(fs)<=1,"Fórmula ambigua.")
            if not fs:continue
            f=fs[0];kind=f.get("t","normal");require(kind in ("normal","shared","array","dataTable") and not len(f),"Tipo de fórmula ambiguo.")
            rect=None
            if f.get("ref") is not None:
                refs=f.get("ref").split(":");require(len(refs) in (1,2),"Rango de fórmula inválido.")
                a,b=coordinates(refs[0]),coordinates(refs[-1]);rect=(a,b)
                require(a[0]<=b[0] and a[1]<=b[1] and inside(pos,rect),"Rango de fórmula ambiguo.")
                require(not any(a[0]<=y[0] and x[0]<=b[0] and a[1]<=y[1] and x[1]<=b[1] for x,y in ranges),"Rangos de fórmula solapados.")
                ranges.append(rect);require(len(ranges)<=1000,"Demasiados rangos de fórmula.")
            elif kind in ("array","dataTable") or kind=="shared" and (f.text or "").strip():
                raise ValueError("Fórmula de rango sin alcance verificable.")
            if kind!="shared" and rect is None:direct.append(pos)
            if kind=="shared":
                si=f.get("si","");require(si.isascii() and si.isdecimal() and len(si)<=10,"Identidad de fórmula compartida inválida.")
                si=int(si)
                if rect is not None:
                    require(si not in masters and bool((f.text or "").strip()),"Maestro de fórmula compartida ambiguo.");masters[si]=rect
                else:followers.append((si,pos))
    require(all(si in masters and inside(pos,masters[si]) for si,pos in followers),"Fórmula compartida sin maestro inequívoco.")
    require(len(direct)*len(ranges)<=2000000,"Comparación de rangos de fórmula fuera de límites.")
    require(not any(inside(pos,rect) for pos in direct for rect in ranges),"Fórmula independiente dentro de rango de otra fórmula.")
    return lambda r,c:any(inside((r,c),rect) for rect in ranges)


def xlsx_targets(sh,data,sheet,loc,mapping,targets,cells,shared,header,blob):
    """Observe exact selected cell kind only after strict native readback."""
    unknown=lambda:[_target(t,mapping,"target_scope_unverified") for t in targets]
    counts=header.get("declared_id_counts")
    if (sheet.get("state","visible")!="visible" or len(data)>closure.MAX_ROWS+1 or header["omitted_cells"] or header["non_literal_or_empty"] or header["duplicate_labels"]
            or not counts or counts["missing_or_complex"] or counts["non_token"] or counts["duplicate_occurrences"]
            or sh.find(q("mergeCells")) is not None or any(c.get("hidden","0") in ("1","true") for c in sh.iter(q("col")))
            or any(sh.find(".//"+q(t)) is not None for t in ("tableParts","pivotTableParts","extLst","sheetProtection","dataValidations","conditionalFormatting","drawing","legacyDrawing","oleObjects"))):
        return unknown()
    try:
        # Workbook parses formula markers without evaluating them and rejects
        # ambiguous native OOXML, presentation flags and invalid shared/style cells.
        book=Workbook(blob,loc["worksheet"],loc["header_row"])
        governed=_formula_ranges(data)
        by_label={c["label"]:coordinates(c["coordinate"])[1] for c in cells}
        require(by_label==dict(zip(book.headers,book.columns)) and not book.hidden_columns and not book.merge_ranges,"Encabezado nativo distinto u oculto.")
        needed={mapping["id_column"]}|{b["value_column"] for b in mapping["fields"].values()}|{b["unit_column"] for b in mapping["fields"].values() if "unit_column" in b}
        require(needed<=set(by_label) and not any(governed(loc["header_row"],c) for c in by_label.values()),"Encabezado dependiente o incompleto.")
        idcol=by_label[mapping["id_column"]];rows={}
        for n in range(loc["header_row"]+1,loc["header_row"]+len(book.rows)):
            c=book.cells.get((n,idcol))
            require(c is not None and c.writable and not book.hidden(n,idcol) and not governed(n,idcol) and closure.token(c.value) and c.value not in rows,"ID nativo ambiguo, ausente u oculto.")
            rows[c.value]=n
        require(len(rows)==counts["records"] and all(local in rows and (canonical==local or canonical not in rows) for canonical,local in mapping["aliases"].items()),"Identidad de fila o alias ambiguo.")
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,zipfile.BadZipFile,RuntimeError,struct.error,OverflowError):
        return unknown()
    result=[]
    for t in targets:
        identity=t["id"];local=mapping["aliases"].get(identity,identity)
        if local not in rows or (local!=identity and identity in rows):
            result.append(_target(t,mapping,"target_scope_unverified"));continue
        n=rows[local];binding=mapping["fields"][t["field"]];col=by_label[binding["value_column"]]
        cell=book.cells.get((n,col));coordinate=reference(n,col);unit_ok=True
        if "unit_column" in binding:
            u=by_label[binding["unit_column"]];unit=book.cells.get((n,u))
            unit_ok=unit is not None and unit.writable and closure.safe_text(unit.value) and not book.hidden(n,u) and not governed(n,u)
        if book.hidden(n,col) or not unit_ok or governed(n,col) and (cell is None or cell.kind!="formula"):
            result.append(_target(t,mapping,"target_scope_unverified"));continue
        if cell is not None and cell.kind=="formula":kind="formula_observed"
        elif cell is not None and cell.writable and cell.kind in ("shared","inline","numeric") and closure.safe_text(cell.value):kind="literal_scalar_observed"
        else:kind="nonliteral_or_empty_observed"
        result.append(_target(t,mapping,kind,coordinate))
    return result


def word_grid(row):
    p=row.find(W+"trPr");before=p.find(W+"gridBefore") if p is not None else None;after=p.find(W+"gridAfter") if p is not None else None
    cells=row.findall(W+"tc");merged=0
    for c in cells:
        pr=c.find(W+"tcPr")
        if pr is not None and (pr.find(W+"gridSpan") is not None or pr.find(W+"vMerge") is not None or pr.find(W+"hMerge") is not None):merged+=1
    return cells,merged,bool(before is not None or after is not None)

def word_inventory(z,types,rels,loc,mapping=None):
    path="word/document.xml"
    require([p for t,p in rels.get("_rels/.rels",{}).values() if t==OFFICE_TYPE]==[path],"Documento OOXML no admitido.")
    root=read_xml(z,path);body=root.find(W+"body")
    require(root.tag==W+"document" and body is not None,"Documento OOXML inválido.")
    tables=body.findall(W+"tbl");require(len(tables)<=MAX_TABLES,"Número de tablas supera límites.")
    info=[];issues=[];header=None
    if not tables:issues.append("no_direct_tables")
    for i,t in enumerate(tables,1):
        grid=t.find(W+"tblGrid");rows=t.findall(W+"tr");width=len(grid) if grid is not None else 0
        merges=omits=nonrect=0
        for j,r in enumerate(rows,1):
            cells,merged,omitted=word_grid(r);merges+=merged;omits+=omitted;nonrect+=len(cells)!=width
            if loc and i==loc["table_index"] and j==loc["header_row"]:
                h=[]
                for k,c in enumerate(cells,1):
                    # Direct one-cell literal only; complex header remains unsupported.
                    value=safe_label(word_scalar(c)) if not merged and not omitted else None
                    h.append({"coordinate":f"T{i}:R{j}C{k}","kind":"text" if value is not None else "complex_or_empty","label":value})
                header=header_evidence(h)
                if mapping:
                    matches=[k for k,x in enumerate(h) if x["label"]==mapping["id_column"]]
                    if len(matches)==1:
                        col=matches[0];entries=[]
                        for ri,rr in enumerate(rows[j:],j+1):
                            cc,mm,oo=word_grid(rr)
                            value=word_scalar(cc[col]) if not mm and not oo and col<len(cc) else None
                            entries.append((f"T{i}:R{ri}C{col+1}",value))
                        header["declared_id_counts"]=identity_evidence(entries)
        if merges or omits or nonrect:issues.append("merged_or_omitted_table")
        info.append({"table_index":i,"row_records":len(rows),"grid_columns":width,"merged_cells":merges,"rows_with_omitted_columns":omits,"nonrectangular_rows":nonrect})
    if loc:require(header is not None,"Tabla/fila declarada no observada.")
    dependencies=sum(1 for tag in ("fldSimple","fldChar","instrText","ins","del","object","altChunk","sdt") if root.find(".//"+W+tag) is not None)
    settings=[p for typ,p in rels.get("word/_rels/document.xml.rels",{}).values() if typ==REL+"/settings"]
    if len(settings)==1 and settings[0]:
        sr=read_xml(z,settings[0]);dependencies+=sum(sr.find(".//"+W+t) is not None for t in ("documentProtection","writeProtection","trackRevisions"))
    elif len(settings)>1:dependencies+=1
    if dependencies:issues.append("non_scalar_dependencies")
    return {"direct_tables":info,"direct_paragraphs":len(body.findall(W+"p")),"dependency_markers":dependencies},header,issues

def tabular_csv(blob,loc,mapping=None):
    if not loc:return {"delimiter_required":True},None,["choose_delimiter"]
    require(b"\x00" not in blob,"CSV con bytes no admitidos.")
    text=blob.decode("utf-8-sig")
    reader=csv.reader(io.StringIO(text,newline=""),delimiter=loc["delimiter"],strict=True)
    rows=[]
    for row in reader:
        require(len(rows)<=closure.MAX_ROWS and len(row)<=closure.MAX_COLUMNS,"CSV supera límites de filas/columnas.")
        rows.append(row)
    require(bool(rows),"CSV vacío.")
    h=header_evidence([{"coordinate":reference(1,k),"kind":"text","label":safe_label(v)} for k,v in enumerate(rows[0],1)])
    if mapping and rows[0].count(mapping["id_column"])==1:
        col=rows[0].index(mapping["id_column"])
        h["declared_id_counts"]=identity_evidence([(reference(i,col+1),r[col] if col<len(r) else None) for i,r in enumerate(rows[1:],2)])
    return {"row_records":len(rows)-1,"header_width":len(rows[0]),"ragged_rows":sum(len(r)!=len(rows[0]) for r in rows[1:])},h,[]

def dxf_inventory(blob,loc,mapping=None):
    if blob.startswith(b"AutoCAD Binary DXF\r\n\x1a\x00"):
        marker=re.search(rb"\$ACADVER\x00\x01(AC[0-9]{4})\x00",blob[:4096])
        return {"binary_header_observed":True,"dxf_version":marker[1].decode("ascii") if marker else None,
                "native_layout_inventory":False},None,["unsupported_dxf_native"]
    # Modern native parser also rejects repairs; fallback for unsupported legacy
    # versions reads only exact group-code pairs, not a CAD model.
    try:doc,_,pairs=cad_revision.parse(blob)
    except ValueError:
        require(b"\x00" not in blob,"DXF no textual.")
        # Legacy codepages are not guessed. Only ASCII DXF group-code and
        # fixed structural tokens are examined; arbitrary text is never decoded.
        lines=blob.split(b"\n")
        if lines[-1]==b"":lines.pop()
        require(len(lines)%2==0 and len(lines)//2<=cad_revision.MAX_PAIRS,"Pares DXF fuera de límites.")
        lines=[line.removesuffix(b"\r") for line in lines]
        require(not any(b"\r" in line for line in lines),"Separadores DXF no admitidos.")
        pairs=[(int(lines[i].strip()),lines[i+1]) for i in range(0,len(lines),2)]
        require(pairs and pairs[-1]==(0,b"EOF"),"DXF incompleto.")
        version=next((pairs[i+1][1].decode("ascii") for i,x in enumerate(pairs[:-1]) if x==(9,b"$ACADVER") and pairs[i+1][0]==1),None)
        in_entities=False;entity_records=Counter()
        for i,x in enumerate(pairs):
            if x==(0,b"SECTION") and i+1<len(pairs):in_entities=pairs[i+1]==(2,b"ENTITIES")
            elif x==(0,b"ENDSEC"):in_entities=False
            elif in_entities and x[0]==0 and x[1] in (b"INSERT",b"ATTRIB",b"ATTDEF"):entity_records[x[1].decode("ascii")]+=1
        tags=("INSERT","ATTRIB","ATTDEF")
        flags=["unsupported_dxf_native"]+(["no_attributed_inserts"] if entity_records["ATTRIB"]==0 else [])
        return {"dxf_version":safe_label(version),"native_layout_inventory":False,"raw_record_counts":{k:sum(x==(0,k.encode("ascii")) for x in pairs) for k in tags},
                "raw_entities_records":{k:entity_records[k] for k in tags}},None,flags
    layouts=[];header=None;total=0
    require(len(doc.layouts)<=MAX_SHEETS and len(doc.blocks)<=5000,"DXF supera límites de layouts/bloques.")
    for l in doc.layouts:
        grouped={}
        for ins in l.query("INSERT"):
            key=ins.dxf.name;g=grouped.setdefault(key,{"instances":0,"attributed_instances":0,"tags":set()})
            g["instances"]+=1;attrs=ins.attribs
            if attrs:g["attributed_instances"]+=1;total+=1
            for a in attrs:
                if safe_label(a.dxf.tag):g["tags"].add(a.dxf.tag)
                require(len(g["tags"])<=MAX_SHOW,"DXF supera límite de tags.")
        require(len(grouped)<=MAX_SHOW,"DXF supera límite de grupos en layout.")
        blocks=[{"block":safe_label(k),"instances":g["instances"],"attributed_instances":g["attributed_instances"],"observed_tags":sorted(g["tags"])} for k,g in sorted(grouped.items())]
        layouts.append({"layout":safe_label(l.name),"insert_groups":blocks})
        if loc and l.name==loc["layout"]:
            block=grouped.get(loc["block"]);require(block is not None,"Bloque literal no observado en layout.")
            header={"observed_tags":sorted(block["tags"]),"instances":block["instances"],"attributed_instances":block["attributed_instances"]}
            if mapping:
                entries=[]
                for ins in l.query("INSERT"):
                    if ins.dxf.name!=loc["block"]:continue
                    attrs=[a for a in ins.attribs if a.dxf.tag==mapping["id_tag"]]
                    entries.append(("INSERT "+str(ins.dxf.handle),attrs[0].dxf.text if len(attrs)==1 else None))
                header["declared_id_counts"]=identity_evidence(entries)
    if loc:require(header is not None,"Layout/bloque literal no observado.")
    return {"dxf_version":doc.dxfversion,"native_layout_inventory":True,"layouts":layouts},header,[] if total else ["no_attributed_inserts"]

def inspect(name,blob,selection=None):
    selection={} if selection is None else selection
    require(valid_request({"name":name,"selection":selection},[len(blob)]),"Fuente fuera de límites.")
    fmt=file_format(name);loc,mapping=locator_from(selection,fmt);targets=target_requests(selection,fmt,mapping)
    issues=[];package=None
    if not closure.FILE.fullmatch(name):issues.append("filename_not_admitted")
    try:
        if fmt in ("xlsx","docx"):
            with zip_index(blob) as z:
                types=mime_index(z);rels,ext=rel_index(z);package,flags=package_flags(z,types,rels,ext,fmt);issues+=flags
                shape,header,local=xlsx_inventory(z,types,rels,loc,mapping,targets,blob) if fmt=="xlsx" else word_inventory(z,types,rels,loc,mapping)
        elif fmt=="csv":shape,header,local=tabular_csv(blob,loc,mapping)
        else:shape,header,local=dxf_inventory(blob,loc,mapping)
        issues+=local
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,csv.Error,zipfile.BadZipFile,RuntimeError,struct.error,OverflowError) as exc:
        # Never reflect untrusted row/part text; native adapter fallback later.
        shape={};header=None;issues.append("scope_not_verified")
    if isinstance(header,dict) and ("non_literal_or_empty" in header) and (header["non_literal_or_empty"] or header["duplicate_labels"]):issues.append("header_ambiguous")
    id_counts=header.get("declared_id_counts") if isinstance(header,dict) else None
    if id_counts and (id_counts["missing_or_complex"] or id_counts["non_token"] or id_counts["duplicate_occurrences"]):issues.append("row_identity_not_token")
    check={"status":"not_declared","reason":"Selecciona explicitamente un mapeo completo; inventario no implica editabilidad."}
    if mapping is not None:
        try:
            if "scope_not_verified" in issues:raise profiles.ProfileIssue("Inventario del localizador fuera de límites o no verificable.")
            signature,stats,ids=profiles._inspect_schema(name,blob,mapping)
            profiles._aliases(mapping["aliases"],ids)
            check={"status":"mapped_structure_verified","schema_sha256":closure.digest(signature),"counts":stats,"reason":"Sólo estructura del alcance declarado; contrato, valores futuros y aprobación no verificados."}
        except profiles.ProfileIssue as exc:
            check={"status":"mapped_structure_blocked","reason":str(exc)}
            issues.append("scope_not_verified")
    target_report=None
    if targets is not None:
        observations=header.pop("target_observations",None) if isinstance(header,dict) else None
        target_report={"request_sha256":closure.digest(targets),"observations":observations if observations is not None else [_target(t,mapping,"target_scope_unverified") for t in targets],"cell_kind_only":True,"formula_evaluated":False,"writeability_verified":False,"required_role_removed":False}
    result={"schema":"office-format-triage/v1","format":fmt,"source_sha256":closure.sha(blob),"source_bytes":len(blob),"package":package,"inventory":shape,"selected_locator":loc,"selected_mapping_sha256":closure.digest(mapping) if mapping is not None else None,"selected_header_or_tags":header,"selected_mapping_check":check,"issues":[{"code":k,"next_action":ACTIONS[k]} for k in sorted(set(issues))],"read_only":True,"approval_inferred":False,"role_inferred":False,"source_modified":False}
    if target_report is not None:result["selected_target_observations"]=target_report
    require(len(json.dumps(result,ensure_ascii=False,separators=(",",":")).encode())<=MAX_OUTPUT,"Inventario supera límites de salida; reduce alcance.")
    return result
