"""Independent native PDF field readback for a verified approved closure.

No OCR, search, image interpretation, plan inference, artifact modification or
professional approval. One explicit normalized displayed-page box per expected
old/new textual field; all input bytes and closure receipt identity are bound.
"""
import math
from collections import Counter, defaultdict

import fitz

from app.core import issue_gate, release_closure, release_ledger

MAX_FILES=12
MAX_FILE=15*1024*1024
MAX_TOTAL=50*1024*1024 # closure ZIP plus PDF inputs
MAX_CONFIG=256*1024
MAX_FIELDS=100
MAX_OUTPUT=8*1024*1024
MAX_PAGES=100
MAX_FIELD_RASTER_PIXELS=500_000
STANDARD_FONTS={"Courier","Courier-Bold","Courier-Oblique","Courier-BoldOblique",
                "Helvetica","Helvetica-Bold","Helvetica-Oblique","Helvetica-BoldOblique",
                "Times-Roman","Times-Bold","Times-Italic","Times-BoldItalic"}
SCHEMA="pdf-change-fields/v1"
BOUNDING_FIELDS={"canonical_id","field","pdf_file","pdf_sha256","page","box"}
OPTIONAL_FIELDS={"prefix","unit_suffix"}


def require(value,message):
    if not value:raise ValueError(message)


def valid_sizes(sizes,inspect_only=False):
    if inspect_only:return isinstance(sizes,list) and len(sizes)==1 and type(sizes[0]) is int and 0<sizes[0]<=release_ledger.MAX_ZIP
    return (isinstance(sizes,list) and 2<=len(sizes)<=MAX_FILES+1
            and all(type(n) is int and n>0 for n in sizes)
            and sizes[0]<=release_ledger.MAX_ZIP and all(n<=MAX_FILE for n in sizes[1:])
            and sum(sizes)<=MAX_TOTAL)


def literal(value,max_len=160,empty=False):
    # Native word extraction joins inter-word whitespace as a single ASCII
    # space. Refuse a declared literal that cannot be compared unambiguously.
    return (isinstance(value,str) and ((empty and value=="") or (
        release_closure.safe_text(value,max_len) and value.isprintable()
        and value==" ".join(value.split()))))


def validate_request(request,contract,receipt_sha):
    require(isinstance(request,dict) and set(request)=={"schema","closure_receipt_sha256","bindings"}
            and request["schema"]==SCHEMA and request["closure_receipt_sha256"]==receipt_sha,
            "Vincula la huella exacta del recibo de cierre aprobado.")
    changes={(c["id"],c["field"]):c for c in contract["changes"]}
    bindings=request["bindings"]
    require(isinstance(bindings,list) and 1<=len(bindings)<=MAX_FIELDS,
            "Declara entre 1 y 100 cajas PDF explícitas.")
    by_page=defaultdict(list);hashes={};out=[]
    for raw in bindings:
        require(isinstance(raw,dict) and BOUNDING_FIELDS<=set(raw) and set(raw)<=BOUNDING_FIELDS|OPTIONAL_FIELDS,
                "Vínculo PDF requiere identidad, campo, archivo, SHA, página y caja explícitos.")
        require(release_closure.token(raw["canonical_id"]) and release_closure.token(raw["field"]),
                "Identidad o campo PDF inválido.")
        key=(raw["canonical_id"],raw["field"])
        require(key in changes,"El vínculo PDF no corresponde a un cambio del contrato confirmado.")
        c=changes[key]
        require(issue_gate.safe_name(raw["pdf_file"],'.pdf') and release_ledger.good_hash(raw["pdf_sha256"])
                and type(raw["page"]) is int and 1<=raw["page"]<=MAX_PAGES,
                "Nombre PDF, SHA exacto o página inválidos.")
        box=issue_gate.box(raw["box"])
        prefix=raw.get("prefix","");suffix=raw.get("unit_suffix","")
        require(literal(prefix,40,True) and literal(suffix,40,True) and (not suffix or suffix==c["unit"]),
                "Prefijo literal o sufijo de unidad no coincide con contrato.")
        require(literal(c["old"]) and literal(c["new"]),
                "Valores del contrato no comparables como texto nativo de una sola línea.")
        name=raw["pdf_file"]
        require(hashes.get(name,raw["pdf_sha256"])==raw["pdf_sha256"],
                "El mismo PDF debe tener una única huella de reimpresión.")
        hashes[name]=raw["pdf_sha256"]
        page_key=(name.casefold(),raw["page"])
        require(not any(min(box[2],other[2])>max(box[0],other[0]) and min(box[3],other[3])>max(box[1],other[1]) for other in by_page[page_key]),
                "No se puede reutilizar ni solapar una caja PDF.")
        by_page[page_key].append(box)
        b={**raw,"prefix":prefix,"unit_suffix":suffix}
        b["binding_sha256"]=release_closure.digest(b)
        out.append(b)
    require(len({name.casefold() for name in hashes})==len(hashes),"Nombres PDF de vínculo repetidos por mayúsculas.")
    return changes,out,hashes


def _expected(value,prefix,suffix):
    return " ".join(x for x in (prefix,value,suffix) if x)


def _safe_font_resources(page):
    # Text extraction and trace Unicode are not independent of a malicious
    # ToUnicode map or embedded/custom glyph program. Admit only unmodified
    # standard PDF fonts with the canonical WinAnsi encoding. The page-wide
    # restriction is deliberate: traces identify font names, not resource xrefs.
    doc=page.parent
    fonts=page.get_fonts(full=True)
    if not fonts or len(fonts)>100:return False
    for item in fonts:
        xref=item[0]
        if xref<=0 or item[2]!='Type1' or item[3] not in STANDARD_FONTS:return False
        if set(doc.xref_get_keys(xref))!={'Type','Subtype','BaseFont','Encoding'}:return False
        if (doc.xref_get_key(xref,'Type')!=('name','/Font')
                or doc.xref_get_key(xref,'Subtype')!=('name','/Type1')
                or doc.xref_get_key(xref,'BaseFont')!=('name','/'+item[3])
                or doc.xref_get_key(xref,'Encoding')!=('name','/WinAnsiEncoding')):
            return False
    return True


def _raster_contrast_is_not_uniform(page,bbox):
    # A negative sanity check only. Bounded displayed bbox at 144 dpi;
    # unrelated paint could produce contrast, so this never proves glyphs.
    clip=bbox*page.rotation_matrix
    if not page.rect.contains(clip) or not all(math.isfinite(x) for x in clip):return False
    width,height=math.ceil(clip.width*2)+2,math.ceil(clip.height*2)+2
    if width*height>MAX_FIELD_RASTER_PIXELS:return False
    pix=page.get_pixmap(matrix=fitz.Matrix(2,2),clip=clip,colorspace=fitz.csGRAY,alpha=False,annots=False)
    if not 0<pix.width*pix.height<=MAX_FIELD_RASTER_PIXELS:return False
    samples=pix.samples
    return bool(samples) and max(samples)-min(samples)>=16


def _page_data(doc,page_number):
    if not 1<=page_number<=doc.page_count:return None,{"status":"missing_page"}
    page=doc[page_number-1]
    r=page.rect
    if (not all(math.isfinite(x) for x in r) or not 1<=r.width<=20000 or not 1<=r.height<=20000
            or page.rotation not in (0,90,180,270)):
        return None,{"status":"unsupported_page_geometry"}
    try:
        # Layer defaults can differ between viewers/print configurations.
        if doc.get_ocgs() or doc.xref_get_key(doc.pdf_catalog(),'OCProperties')[0]!='null':
            return None,{'status':'optional_content_unverified'}
        words=page.get_text('words',clip=fitz.INFINITE_RECT(),sort=True)
        traces=page.get_texttrace();paint=page.get_bboxlog();drawings=page.get_drawings(extended=True)
        if len(words)>100_000 or len(traces)>100_000 or len(paint)>200_000 or len(drawings)>100_000:
            return None,{"status":"unsupported_page_complexity"}
        return (page,words,traces,paint,drawings),{"page":page_number,"page_width_pt":r.width,"page_height_pt":r.height,
                                        "page_rotation":page.rotation,"cropbox_pt":list(page.cropbox),"mediabox_pt":list(page.mediabox)}
    except (ValueError,TypeError,RuntimeError,KeyError,AttributeError,IndexError):
        return None,{"status":"unverified_pdf_evidence"}


def _glyphs_match(page,region,words,traces):
    """Confirm each extracted word has exact, single native glyph evidence.

    PDF text extraction may merge overlaid duplicate text, or expose words not
    corresponding to one visible native span. Count characters by the actual
    trace bbox centers in each selected word, retaining multiplicity.
    Horizontal source text only; page-level rotations remain supported.
    """
    r=page.rect
    clip=fitz.Rect(r.x0+region[0]*r.width,r.y0+region[1]*r.height,
                   r.x0+region[2]*r.width,r.y0+region[3]*r.height)*page.derotation_matrix
    selected=[w for w in words if fitz.Rect(w[:4]).intersects(clip)]
    if not selected or len(selected)>20:return False
    for w in selected:
        wr=fitz.Rect(w[:4]);chars=[];previous_right=None
        for tr in traces:
            if not fitz.Rect(tr['bbox']).intersects(wr):continue
            if ('dir' not in tr or abs(tr['dir'][0]-1)>1e-6 or abs(tr['dir'][1])>1e-6
                    or tr.get('wmode',0)!=0):return False
            for char in tr['chars']:
                code,_,origin,bounds=char
                b=fitz.Rect(bounds)
                center=fitz.Point((b.x0+b.x1)/2,(b.y0+b.y1)/2)
                if wr.contains(center):
                    val=chr(code)
                    if not val.isspace():
                        if (not clip.contains(b) or not all(math.isfinite(x) for x in b)
                                or b.width<.5 or b.height<2
                                or previous_right is not None and b.x0<previous_right-.25):return False
                        previous_right=b.x1
                        chars.append(val)
        if "".join(chars)!=w[4]:
            return False
    return True


def _rgb(value):
    if not isinstance(value,(list,tuple)) or len(value) not in (1,3) or not all(isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=1 for v in value):
        return None
    return tuple(value)*3 if len(value)==1 else tuple(value)


def _luminance(rgb):
    def srgb(v):return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    return sum(w*srgb(v) for w,v in zip((.2126,.7152,.0722),rgb))


def _contrast(a,b):
    x,y=sorted((_luminance(a),_luminance(b)))
    return (y+.05)/(x+.05)


def _extra_visibility(bbox,traces,paint,drawings):
    """Conservative guards for clip paths and non-obvious contrast failures.

    Extended drawing extraction does not reliably bind a clip stack to a
    text span's sequence. Only rectangular clips enclosing the selected
    text are admitted. Any other clipping/group uncertainty blocks rather
    than claiming rendered visibility.
    """
    for op in drawings:
        if op.get("type")=="clip":
            items=op.get("items",[])
            if (len(items)!=1 or items[0][0]!="re" or not fitz.Rect(items[0][1]).contains(bbox)
                    or not fitz.Rect(op["scissor"]).contains(bbox)):
                return "clip_scope_unverified"
        # A transparency group that reports Normal/opacity 1 may be a
        # luminosity/alpha soft mask, not visible background paint. Sequence
        # extraction cannot prove its relationship to text. Fail closed even
        # for an apparently opaque group.
        if op.get("type")=="group":
            return "transparency_group_unverified"
    relevant=[t for t in traces if fitz.Rect(t["bbox"]).intersects(bbox)]
    for t in relevant:
        rgb=_rgb(t.get("color"))
        if rgb is None:return "text_color_unverified"
        bounds=fitz.Rect(t["bbox"])
        if any(kind in ("fill-image","fill-shade") and fitz.Rect(rect).intersects(bounds)
               for kind,rect in paint[:t["seqno"]]):
            return "background_image_or_shading_unverified"
        # Check any prior intersecting simple fill; no attempt at exact
        # compositing or polygon hit-testing, so a low/unknown contrast is
        # review-required even if its bbox overestimates actual overlap.
        fills=[op for op in drawings if op.get("fill") is not None and op.get("seqno",1e20)<t["seqno"]
               and fitz.Rect(op["rect"]).intersects(bounds)]
        if not fills and _contrast(rgb,(1,1,1))<2:
            return "text_contrast_unverified"
        for op in fills:
            fill=_rgb(op.get("fill"))
            if fill is None or _contrast(rgb,fill)<2:
                return "background_text_contrast_unverified"
        if any(kind=="stroke-path" and fitz.Rect(rect).intersects(bounds)
               for kind,rect in paint[:t["seqno"]]):
            return "background_stroke_unverified"
    return None


def _read_field(data,region,*,prefix="",value_validator=None):
    page,words,traces,paint,drawings=data
    try:
        # Reuse the established gate's displayed-crop derotation, complete
        # tokens/single-line requirement, native trace and paint/annotation
        # visibility checks. Default gate title-token validation is unchanged.
        # Bound raw selected words before constructing evidence strings.
        r=page.rect;clip=fitz.Rect(r.x0+region[0]*r.width,r.y0+region[1]*r.height,
                                 r.x0+region[2]*r.width,r.y0+region[3]*r.height)*page.derotation_matrix
        selected=[w for w in words if fitz.Rect(w[:4]).intersects(clip)]
        if any(len(w[4])>160 for w in selected) or sum(len(w[4]) for w in selected)>256:
            return {"status":"unsupported_field_complexity"}
        ev=issue_gate.pdf_field(page,region,prefix,words,traces,paint,
                               value_validator=value_validator or (lambda v:literal(v,256)))
        if ev["status"]=="observed":
            reason=_extra_visibility(fitz.Rect(ev["bbox_pt"]),traces,paint,drawings)
            if reason:
                ev={**ev,"status":"visibility_unverified","detail":reason};ev.pop("value",None)
            elif page.parent.xref_get_key(page.xref,"Annots") not in (("null","null"),("array","[]")):
                # Link/unsupported annotation appearance streams can be omitted
                # by annots()/widgets() and vary by PDF viewer or print mode.
                ev={**ev,"status":"visibility_unverified","detail":"annotation_appearance_unverified"};ev.pop("value",None)
            elif not _safe_font_resources(page):
                ev={**ev,"status":"visibility_unverified","detail":"font_encoding_unverified"};ev.pop("value",None)
            elif not _glyphs_match(page,region,words,traces):
                ev={**ev,"status":"ambiguous_native_glyphs"};ev.pop("value",None)
            elif not _raster_contrast_is_not_uniform(page,fitz.Rect(ev["bbox_pt"])):
                ev={**ev,"status":"visibility_unverified","detail":"raster_contrast_or_budget_unverified"};ev.pop("value",None)
        return ev
    except (ValueError,TypeError,RuntimeError,KeyError,AttributeError,IndexError,OverflowError):
        return {"status":"unverified_pdf_evidence"}


def inspect_closure(closure_zip):
    require(isinstance(closure_zip,bytes) and valid_sizes([len(closure_zip)],True),"ZIP de cierre máximo 16 MB.")
    receipt,_=release_ledger.closure_contents(closure_zip)
    return {"status":"verified_closure_fields_available","closure_archive_sha256":release_closure.sha(closure_zip),
            "closure_receipt_sha256":receipt["receipt_sha256"],"contract_sha256":release_closure.digest(receipt["contract"]),
            "changes":[{"canonical_id":c["id"],"field":c["field"],"old":c["old"],"new":c["new"],"unit":c["unit"],
                        "pdf_literal_supported":literal(c["old"]) and literal(c["new"])} for c in receipt["contract"]["changes"]],
            "professional_approval":False}


def verify(closure_zip,files,request):
    require(valid_sizes([len(closure_zip),*[len(b) for _,b in files]]),
            "Máximo 12 PDF de 15 MB y 50 MB de entradas totales con cierre.")
    require(all(isinstance(b,bytes) and issue_gate.safe_name(n,'.pdf') for n,b in files)
            and len({n.casefold() for n,_ in files})==len(files),
            "Nombres PDF simples, únicos y exactos.")
    require(isinstance(closure_zip,bytes),"ZIP de cierre requerido.")
    # Actual table/native DXF outputs (and original DXF when applicable) are
    # independently re-read, not merely accepted from a self-declared receipt.
    receipt,_=release_ledger.closure_contents(closure_zip)
    changes,bindings,hashes=validate_request(request,receipt["contract"],receipt["receipt_sha256"])
    names={n:b for n,b in files}
    require(set(names)<=set(hashes),"No incluyas PDF que no tengan una caja explícitamente vinculada.")
    inputs={n:{"filename":n,"sha256":release_closure.sha(b),"bytes":len(b)} for n,b in files}
    require(len({x['sha256'] for x in inputs.values()})==len(inputs),"No dupliques el mismo PDF con otros nombres.")
    docs={};errors={};last_key=None;last_data=None;rows=[None]*len(bindings);inventory=[]
    try:
        for name,data in names.items():
            if inputs[name]["sha256"]!=hashes[name]:
                errors[name]="source_hash_mismatch";continue
            try:
                if not data.startswith(b'%PDF-'):raise ValueError()
                d=fitz.open(stream=data,filetype='pdf')
                if d.needs_pass or d.is_encrypted or d.is_repaired or not 1<=d.page_count<=MAX_PAGES:
                    d.close();raise ValueError()
                docs[name]=d
            except Exception:errors[name]="unsupported_pdf_source"
        for row_index,b in sorted(enumerate(bindings),key=lambda pair:(pair[1]["pdf_file"],pair[1]["page"])):
            c=changes[(b["canonical_id"],b["field"])];name=b["pdf_file"]
            old=_expected(c["old"],b["prefix"],b["unit_suffix"])
            new=_expected(c["new"],b["prefix"],b["unit_suffix"])
            row={"binding":b,"expected":{"old":c["old"],"new":c["new"],"unit":c["unit"],"old_text":old,"new_text":new},
                 "actual_pdf_sha256":inputs.get(name,{}).get("sha256")}
            if name not in names:ev={"status":"missing_pdf_file"}
            elif name in errors:ev={"status":errors[name]}
            else:
                key=(name,b["page"])
                if key!=last_key:last_data=_page_data(docs[name],b["page"]);last_key=key
                data,meta=last_data
                ev={**meta,**_read_field(data,b["box"])} if data is not None else meta
            row["evidence"]=ev
            if ev["status"]!="observed":row["status"]=ev["status"]
            elif ev["value"]==new:row["status"]="new_value_observed"
            elif ev["value"]==old:row["status"]="old_value_observed"
            else:row["status"]="conflicting_value"
            rows[row_index]=row
        for name,actual in inputs.items():
            used={b["page"] for b in bindings if b["pdf_file"]==name}
            if name in docs:
                pages=docs[name].page_count
                inventory.append({**actual,"status":"parsed","page_count":pages,
                                  "unexamined_pages":[i for i in range(1,pages+1) if i not in used]})
            else:inventory.append({**actual,"status":errors.get(name,"unsupported_pdf_source")})
        mapped={(b["canonical_id"],b["field"]) for b in bindings}
        unmapped=[{"canonical_id":key[0],"field":key[1]} for key in sorted(changes.keys()-mapped)]
        counts=Counter(r["status"] for r in rows)
        result={"schema":"pdf-change-field-proof/v1",
                "status":"declared_pdf_fields_current" if counts["new_value_observed"]==len(rows) and not unmapped else "pdf_fields_review_required",
                "professional_approval":False,"whole_drawing_content_verified":False,
                "source_bindings":{"closure_archive_sha256":release_closure.sha(closure_zip),"closure_receipt_sha256":receipt["receipt_sha256"],
                                   "contract_sha256":release_closure.digest(receipt["contract"]),"request_sha256":release_closure.digest(request)},
                "approval":{"declared_by":receipt["contract"]["approved_by"],"reference":receipt["contract"]["approval_ref"],"identity_verified":False},
                "input_files":inventory,"fields":rows,"unmapped_changes":unmapped,
                "counts":{"mapped_fields":len(rows),"new_value_observed":counts["new_value_observed"],"old_value_observed":counts["old_value_observed"],
                          "review_required":len(rows)-counts["new_value_observed"],"unmapped_changes":len(unmapped)},
                "limitations":["Solo texto nativo de una línea dentro de cajas explícitas; compara tokens y separadores de palabras simples sin normalizar valores, mayúsculas, números ni unidades.",
                               "Hash obligatorio del PDF reimpreso, cierre exacto releído. No prueba cuándo ni quién reimprimió el PDF, correspondencia técnica de la lámina ni completitud del alcance declarado.",
                               "Campo sin evidencia, parcial, duplicado, oculto, cubierto o con texto conflictivo requiere revisión. Clips no rectangulares o que no contienen el campo, grupos de transparencia y contraste incierto se bloquean conservadoramente; se admiten fuentes estándar WinAnsi sin mapas personalizados, sin capas opcionales ni anotaciones de apariencia incierta y con contraste raster mínimo acotado. Ni trazas ni raster prueban visibilidad renderizada en toda condición.",
                               "Sin OCR, búsqueda fuera de caja, inferencia gráfica, equivalencia PDF/DXF, diseño de instalaciones, normativa ni aprobación de emisión."]}
        result["proof_sha256"]=release_closure.digest(result)
        return result
    finally:
        for d in docs.values():d.close()
