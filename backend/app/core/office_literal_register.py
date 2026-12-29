"""Prototype: explicit read-only literal slices, never source conversion/approval.

A new CSV is a derivative of selected stored cells, not an edited original,
not a complete schedule, and not an approved source. No automatic selection,
unit conversion, header interpretation, missing-value reconstruction or formulas.
"""
import copy,csv,io,json,re,math
from bisect import bisect_left
from app.core import release_closure as closure
from app.core.release_xlsx import (read_package,content_types,relationships,xml,q,REL,coordinates,reference,
                                     text_items,column_formats,decode_cell)
from app.core.office_format_triage import file_format
MAX_SELECTED_CELLS=5000
MAX_RANGES=100
MAX_FIELDS=20
MAX_CSV=1024*1024
MAX_REPORT=2*1024*1024
MAX_SELECTION=32*1024
COL=re.compile(r"[A-Z]{1,3}\Z")

def require(ok,detail):
    if not ok:raise ValueError(detail)

def col_number(v):
    require(isinstance(v,str) and COL.fullmatch(v),"Columna literal A–CV no admitida.")
    return coordinates(v+"1")[1]

def validate_request(fmt,request):
    common={"row_ranges","columns"}|({"worksheet"} if fmt=="xlsx" else {"delimiter"})
    require(isinstance(request,dict) and set(request)==common,"Declara hoja/separador, rangos y columnas exactas.")
    if fmt=="xlsx":require(closure.safe_text(request["worksheet"],31),"Hoja explícita inválida.")
    else:require(request["delimiter"] in (",",";"),"CSV requiere separador explícito.")
    ranges=request["row_ranges"];cols=request["columns"]
    require(isinstance(ranges,list) and 1<=len(ranges)<=MAX_RANGES and isinstance(cols,list) and 2<=len(cols)<=MAX_FIELDS,"Fuera de límites de selección literal.")
    selected=[];last=0
    for pair in ranges:
        require(isinstance(pair,list) and len(pair)==2 and all(type(n) is int for n in pair) and last<pair[0]<=pair[1]<=closure.MAX_ROWS+1,"Rangos deben ser inclusivos, ordenados, no solapados y dentro del límite.")
        selected.extend(range(pair[0],pair[1]+1));last=pair[1]
    require(len(selected)*len(cols)<=MAX_SELECTED_CELLS,"Demasiadas celdas seleccionadas.")
    numbers=[];labels=[];ids=[]
    for i,column in enumerate(cols):
        require(isinstance(column,dict) and set(column)=={"column","label","kind"} and closure.safe_text(column["label"]) and column["kind"] in ("id","literal","unit"),"Declara columna y etiqueta de salida exactas.")
        n=col_number(column["column"]);require(1<=n<=closure.MAX_COLUMNS,"Columna supera límite.")
        numbers.append(n);labels.append(column["label"].casefold())
        if column["kind"]=="id":ids.append(i)
    require(len(set(numbers))==len(numbers) and len(set(labels))==len(labels) and len(ids)==1,"Columnas/etiquetas duplicadas o ID no único.")
    return selected,numbers,ids[0]

def bool_attr(node,key):
    value=node.get(key,"0")
    require(value in ("0","1","false","true"),f"Atributo de presentación inválido: {key}.")
    return value in ("1","true")

def dimension_zero(node,key):
    value=node.get(key)
    if value is None:return False
    try:n=float(value)
    except (TypeError,ValueError) as exc:raise ValueError(f"Dimensión de presentación inválida: {key}.") from exc
    require(math.isfinite(n) and n>=0,f"Dimensión de presentación inválida: {key}.")
    return n==0

def rectangle(raw):
    refs=(raw or "").split(":")
    require(len(refs) in (1,2),"Rango de celdas inválido.")
    a,b=coordinates(refs[0]),coordinates(refs[-1])
    require(a[0]<=b[0] and a[1]<=b[1],"Rango de celdas invertido.")
    return a,b

def intersects(a,b,rows,cols):
    ri,ci=bisect_left(rows,a[0]),bisect_left(cols,a[1])
    return ri<len(rows) and rows[ri]<=b[0] and ci<len(cols) and cols[ci]<=b[1]

def xlsx_slice(blob,worksheet,rows,columns):
    _,parts,_=read_package(blob);types=content_types(parts);rels=relationships(parts)
    require(types.get("xl/workbook.xml")=="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml","Sólo XLSX sin macros.")
    root=xml(parts["xl/workbook.xml"]);wr=rels.get("xl/_rels/workbook.xml.rels",{})
    protection=root.find(q("workbookProtection"));ext=root.find(q("extLst"))
    require(root.tag==q("workbook") and root.find(q("externalReferences")) is None and (protection is None or not protection.attrib and not len(protection)),"Libro protegido, externo o ambiguo.")
    # Exact LibreOffice calculation-string syntax extension, inert for direct
    # literal reads; never evaluate formulas. All other workbook extensions
    # remain unsupported, as do extensions on the selected worksheet.
    if ext is not None:
        require(len(root.findall(q("extLst")))==1 and not ext.attrib and len(ext)==1 and ext[0].tag==q("ext") and ext[0].attrib=={"uri":"{7626C862-2A13-11E5-B345-FEFF819CDC9F}"} and len(ext[0])==1
                and ext[0][0].tag=="{http://schemas.libreoffice.org/}extCalcPr" and ext[0][0].attrib=={"stringRefSyntax":"CalcA1ExcelA1"} and not len(ext[0][0]),"Extensión de libro no admitida para lectura literal.")
    sheets=root.find(q("sheets"));require(sheets is not None and len(root.findall(q("sheets")))==1,"Libro sin hojas inequívocas.")
    paths=set();names=set();sheet_ids=set();chosen=None;sheet_roots={}
    for s in sheets:
        name=s.get("name");rid=s.get("{"+REL+"}id");typ,path=wr.get(rid,(None,None));sid=s.get("sheetId","")
        require(s.tag==q("sheet") and name and name.casefold() not in names and path not in paths and sid.isascii() and sid.isdecimal() and 1<=int(sid)<=4294967295 and int(sid) not in sheet_ids and s.get("state","visible") in ("visible","hidden","veryHidden")
                and typ==REL+"/worksheet" and types.get(path)=="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml","Hojas ambiguas.")
        paths.add(path);names.add(name.casefold());sheet_ids.add(int(sid));sh=xml(parts[path]);require(sh.tag==q("worksheet") and len(sh.findall(q("sheetData")))==1,"Hoja no verificable.")
        sheet_roots[path]=sh
        if name==worksheet:
            require(s.get("state","visible")=="visible","Hoja oculta no admitida.");chosen=path
    require(chosen is not None,"Hoja literal no encontrada.")
    sh=sheet_roots[chosen]
    require(all(sh.find(".//"+q(t)) is None for t in ("sheetProtection","extLst","oleObjects","drawing","legacyDrawing","conditionalFormatting","tableParts","pivotTableParts")),"Hoja protegida o con presentación/dependencias no verificables.")
    sheet_dir,sheet_leaf=chosen.rsplit("/",1)
    chosen_rels=rels.get(sheet_dir+"/_rels/"+sheet_leaf+".rels",{})
    require(not any(t in (REL+"/table",REL+"/pivotTable",REL+"/pivotCacheDefinition",REL+"/pivotCacheRecords") for t,_ in chosen_rels.values()),
            "Hoja con tabla o caché de cálculo no admitida.")
    # A zero default height/width may hide otherwise ordinary stored cells.
    sheet_formats=sh.findall(q("sheetFormatPr"))
    require(len(sheet_formats)<=1,"Presentación de hoja ambigua.")
    for f in sheet_formats:
        require(not bool_attr(f,"zeroHeight") and not dimension_zero(f,"defaultRowHeight") and not dimension_zero(f,"defaultColWidth") and not dimension_zero(f,"baseColWidth"),
                "Hoja con filas o columnas ocultas por defecto.")
    # The selected region may deliberately exclude formulas elsewhere. Never
    # read their cached results, and do not rewrite the workbook.
    pool_paths=[p for t,p in wr.values() if t==REL+"/sharedStrings"]
    require(len(pool_paths)<=1,"Cadenas compartidas ambiguas.")
    shared=[]
    if pool_paths:
        pool=xml(parts[pool_paths[0]])
        require(pool.tag==q("sst") and all(x.tag==q("si") for x in pool),"Cadenas compartidas inválidas.")
        shared=[text_items(x) for x in pool]
        refs=sum(c.get("t")=="s" for r in sheet_roots.values() for c in r.iter(q("c")))
        for key,n in (("count",refs),("uniqueCount",len(shared))):
            require(key not in pool.attrib or pool.get(key)==str(n),"Conteo de cadenas compartidas no coincide.")
    formats=column_formats(parts,wr)
    merges=[];hidden=[];column_intervals=[]
    for m in sh.iter(q("mergeCell")):
        a,b=rectangle(m.get("ref"));merges.append((a,b))
    for x in sh.iter(q("col")):
        try:a,b=int(x.get("min")),int(x.get("max"))
        except (ValueError,TypeError) as exc:raise ValueError("Rango de columna inválido.") from exc
        require(1<=a<=b<=16384,"Rango de columna inválido.");column_intervals.append((a,b))
        if bool_attr(x,"hidden") or dimension_zero(x,"width"):hidden.append((a,b))
    require(len(column_intervals)<=1000,"Demasiados rangos de columnas.")
    ordered=sorted(column_intervals)
    require(all(ordered[i-1][1]<ordered[i][0] for i in range(1,len(ordered))),"Rangos de columnas solapados.")
    require(len(merges)<=1000 and len(hidden)<=1000,"Demasiados rangos de presentación.")
    nodes={};observed_rows=set();hidden_rows=set();seen=set();data=sh.find(q("sheetData"));rowset=set(rows);colset=set(columns)
    all_formulas=0;sorted_cols=sorted(columns)
    for row in data:
        require(row.tag==q("row") and (row.get("r") or "").isdigit(),"Fila inválida.")
        n=int(row.get("r"));require(1<=n<=1048576 and n not in observed_rows,"Fila duplicada o ambigua.")
        observed_rows.add(n)
        if bool_attr(row,"hidden") or dimension_zero(row,"ht"):hidden_rows.add(n)
        require(all(c.tag==q("c") for c in row),"Contenido de fila ambiguo.")
        for c in row.findall(q("c")):
            r,k=coordinates(c.get("r"));require(r==n and (r,k) not in seen,"Coordenada duplicada.")
            seen.add((r,k))
            formulas=c.findall(q("f"));require(len(formulas)<=1,"Fórmula de celda ambigua.")
            if formulas:
                all_formulas+=1
                f=formulas[0];kind=f.get("t","normal")
                require(kind in ("normal","shared","array","dataTable"),"Tipo de fórmula desconocido.")
                if f.get("ref") is not None:
                    a,b=rectangle(f.get("ref"))
                    require(a[0]<=r<=b[0] and a[1]<=k<=b[1],"Ancla fuera del rango de fórmula.")
                    require(not intersects(a,b,rows,sorted_cols),"Rango de fórmula/caché intersecta la selección.")
                elif kind in ("array","dataTable") or (kind=="shared" and (f.text or "").strip()):
                    raise ValueError("Fórmula de rango sin alcance verificable.")
            if r in rowset and k in colset:nodes[(r,k)]=c
    result=[]
    for r in rows:
        out=[]
        for k in columns:
            ref=reference(r,k);node=nodes.get((r,k))
            require(node is not None and r not in hidden_rows and not any(a<=k<=b for a,b in hidden) and not any(a[0]<=r<=b[0] and a[1]<=k<=b[1] for a,b in merges),f"Celda seleccionada ausente, oculta o combinada: {ref}.")
            cell=decode_cell(node,shared,formats)
            require(cell.writable and cell.kind in ("shared","inline","numeric") and closure.safe_text(cell.value),f"Celda seleccionada no es literal escalar seguro: {ref}.")
            out.append((ref,cell.value,"raw_numeric_lexical" if cell.kind=="numeric" else "literal_text"))
        result.append(out)
    return result,{"source_row_records":len(observed_rows),"last_source_row":max(observed_rows,default=0),"formula_cells_outside_selection":all_formulas,"merged_ranges_outside_selection":len(merges),
                   "selected_worksheet":worksheet,"numeric_values_are_stored_lexical_not_visual_format":True}

def csv_slice(blob,delimiter,rows,columns):
    require(b"\x00" not in blob,"CSV con bytes no admitidos.")
    text=blob.decode("utf-8-sig")
    # Standard csv strict=True still accepts quotes inside unquoted tokens.
    # Reject ambiguous framing while preserving ragged records and valid
    # embedded quotes/newlines; selected values are validated separately.
    state="start"
    for c in text:
        if state=="quoted":
            if c=='"':state="after_quote"
        elif state=="after_quote":
            if c=='"':state="quoted"
            elif c in (delimiter,"\r","\n"):state="start"
            else:raise ValueError("Texto después de comilla CSV.")
        elif c in (delimiter,"\r","\n"):state="start"
        elif c=='"':
            require(state=="start","Comilla CSV fuera de campo.");state="quoted"
        else:state="unquoted"
    require(state!="quoted","Comilla CSV sin cierre.")
    reader=csv.reader(io.StringIO(text,newline=""),delimiter=delimiter,strict=True)
    source=[]
    for row in reader:
        require(len(source)<=closure.MAX_ROWS and len(row)<=closure.MAX_COLUMNS,"CSV supera límites.")
        source.append(row)
    out=[]
    for i in rows:
        require(i<=len(source),f"Registro CSV seleccionado ausente: {i}.")
        row=source[i-1];result=[]
        for k in columns:
            ref=f"R{i}C{k}"
            require(k<=len(row) and closure.safe_text(row[k-1]),f"Campo CSV no literal seguro: {ref}.")
            result.append((ref,row[k-1],"literal_text"))
        out.append(result)
    return out,{"source_row_records":len(source),"last_source_row":len(source),"coordinate_basis":"CSV logical records (not physical text lines)"}

def valid_transport(options,sizes):
    if not isinstance(options,dict) or set(options)!={"name","selection"} or not isinstance(options["selection"],dict) or not isinstance(sizes,list) or len(sizes)!=1 or type(sizes[0]) is not int or not 0<sizes[0]<=closure.MAX_BYTES:return False
    try:
        fmt=file_format(options["name"])
        if fmt not in ("xlsx","csv") or not closure.safe_text(options["name"],255):return False
        validate_request(fmt,options["selection"])
        return len(json.dumps(options["selection"],ensure_ascii=False,separators=(",",":")).encode())<=MAX_SELECTION
    except (ValueError,TypeError,RecursionError):return False

def derive(name,blob,request):
    fmt=file_format(name)
    require(fmt in ("xlsx","csv") and closure.safe_text(name,255) and isinstance(blob,bytes) and 0<len(blob)<=closure.MAX_BYTES,"Sólo fuente XLSX/CSV acotada.")
    rows,cols,id_idx=validate_request(fmt,request)
    cells,stats=(xlsx_slice(blob,request["worksheet"],rows,cols) if fmt=="xlsx" else csv_slice(blob,request["delimiter"],rows,cols))
    seen=set();out=io.StringIO(newline="");writer=csv.writer(out,lineterminator="\n")
    writer.writerow([x["label"] for x in request["columns"]])
    evidence=[]
    for ri,row in enumerate(cells,2):
        values=[v for _,v,_ in row]
        identity=values[id_idx]
        require(closure.token(identity) and identity not in seen,f"ID literal no token o duplicado en fila seleccionada {rows[ri-2]}.")
        seen.add(identity);writer.writerow(values)
        evidence.append({"output_row":ri,"source_row":rows[ri-2],"cells":[{"output_column":j,"source_coordinate":coord,"stored_kind":kind,"value_sha256":closure.sha(v.encode("utf-8"))} for j,(coord,v,kind) in enumerate(row,1)]})
    csv_bytes=out.getvalue().encode("utf-8")
    require(len(csv_bytes)<=MAX_CSV,"CSV derivado supera límite.")
    # Independent CSV parse verifies lossless serialization, not professional identity.
    require(list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"),newline=""),strict=True))[1:]==[[v for _,v,_ in row] for row in cells],"Serialización CSV no coincide.")
    report={"schema":"office-literal-register/v1","source_name":name,"source_sha256":closure.sha(blob),"source_bytes":len(blob),"selection":copy.deepcopy(request),
            "selection_sha256":closure.digest(request),"derived_csv_sha256":closure.sha(csv_bytes),"selected_rows":len(rows),"selected_columns":len(cols),
            "selected_cells":len(rows)*len(cols),"inventory":stats,"cell_provenance":evidence,"source_modified":False,"source_approval_inferred":False,"derived_register_approved":False,
            "labels_are_user_declarations":True,"no_unit_conversion":True,"limitations":["Sólo celdas almacenadas del alcance explícito, no todo el documento, sin fórmula ni geometría.","Identificadores y etiquetas de salida no autentican equivalencia profesional. El CSV separado requiere revisión/adopción expresa antes de usarse como registro de trabajo.","No se copian fórmulas, estilos, encabezados combinados, contenidos fuera del rango ni valores visualmente formateados."]}
    report["report_sha256"]=closure.digest(report)
    require(len(json.dumps({"csv_utf8":csv_bytes.decode("utf-8"),"evidence":report},ensure_ascii=False,separators=(",",":")).encode())<=MAX_REPORT,"Evidencia derivada supera límite.")
    return csv_bytes,report
