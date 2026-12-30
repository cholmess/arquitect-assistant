"""Independent document metadata acceptance gate for external PDF/DXF deliverables.

An authoritative sheet register and explicit page/layout bindings are mandatory.
Only evidence from configured title-block fields counts. No geometry equivalence,
technical correctness, signature authentication or construction approval.
"""
import base64,csv,io,json,re,math
from collections import Counter
import fitz
from app.core.cad_base import read_document
from app.core.cad_revision import sha,proposal_id
from app.core.plan_compiler import DISCIPLINES

MAX_ROWS=100
MAX_CSV=256*1024
MAX_FILE=15*1024*1024
MAX_PACKAGE=50*1024*1024
HEX=re.compile(r'[0-9a-f]{64}\Z')
TOKEN=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,47}\Z')
PDF_IDENTITY_POLICY='strict-native-literal/v2'
OUTLINE_PDF_IDENTITY_POLICY='strict-native-literal-first-outline/v3'
PDF_POLICY_FIELD='pdf_identity_policy'
SUPPORTED_PDF_IDENTITY_POLICIES=(PDF_IDENTITY_POLICY,OUTLINE_PDF_IDENTITY_POLICY)
OUTLINE_PDF_VISIBILITY='experimental_first_outline_nonintersecting_not_render_proof'
OUTLINE_WITNESS_SCHEMA='experimental-pdf-first-outline-clearance/v1'
PER_SHEET_DXF_SELECTOR='per-sheet-exact/v1'
DXF_SELECTOR_FIELD='dxf_selector_policy'
# Deliberately literal, bounded subset: no wildcard, anonymous or path syntax.
EXACT_DXF_BLOCK=re.compile(r'[A-Za-z0-9_][A-Za-z0-9_. -]{0,79}\Z')
LEGACY_PDF_VISIBILITY='native_text_trace_no_detected_obstruction_not_render_proof'
STRICT_PDF_VISIBILITY='strict_native_literal_glyph_font_paint_raster_checks_not_render_proof'

def token(v):
    return isinstance(v,str) and bool(TOKEN.fullmatch(v)) and v not in ('.','..')

def safe_name(v,ext):
    return isinstance(v,str) and 1<=len(v)<=150 and v.lower().endswith(ext) and all(c.isprintable() for c in v) and not any(c in v for c in ('/','\\'))

def csv_read(raw,required,allowed=None):
    if not raw or len(raw)>MAX_CSV:raise ValueError('CSV vacío o mayor a 256 KB.')
    try:
        reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
        fields=reader.fieldnames or []
        if len(fields)!=len(set(fields)) or not required<=set(fields) or (allowed is not None and set(fields)-allowed):
            raise ValueError('Columnas CSV inválidas.')
        result=[]
        for row in reader:
            if len(result)>=MAX_ROWS or None in row or not all(isinstance(v,str) and len(v)<=250 and v==v.strip() for v in row.values()):
                raise ValueError('Registro CSV inválido o demasiado largo.')
            result.append(row)
        if not result:raise ValueError('CSV sin filas.')
        return result
    except (UnicodeError,csv.Error) as exc:raise ValueError('CSV UTF-8 inválido.') from exc

def expected_register(raw):
    rows=csv_read(raw,{'sheet_id','discipline','sheet_revision'})
    out={}
    for row in rows:
        sid=row['sheet_id'];rev=row['sheet_revision'];disc=row['discipline']
        if not token(sid) or not token(rev) or disc not in DISCIPLINES or sid.casefold() in out:
            raise ValueError('Código, revisión o especialidad de registro inválidos o repetidos.')
        optional={}
        for f in ('pdf_sha256','dxf_sha256'):
            if row.get(f):
                if not HEX.fullmatch(row[f]):raise ValueError('Hash declarado no válido.')
                optional[f]=row[f]
        out[sid.casefold()]={'sheet_id':sid,'discipline':disc,'revision':rev,**optional}
    return out

def bindings(raw,register,*,selector_policy=None):
    if selector_policy not in (None,PER_SHEET_DXF_SELECTOR):raise ValueError('Política de selector DXF desconocida.')
    per_sheet=selector_policy==PER_SHEET_DXF_SELECTOR
    fields={'sheet_id','pdf_file','pdf_page','dxf_file','dxf_layout'}
    if per_sheet:fields.add('dxf_block')
    rows=csv_read(raw,fields,fields);out={};pages=set();layouts=set()
    for row in rows:
        sid=row['sheet_id'].casefold()
        if sid not in register or sid in out:raise ValueError('Vínculo con código de lámina desconocido o repetido.')
        pdf=row['pdf_file'];dxf=row['dxf_file'];page=row['pdf_page'];layout=row['dxf_layout']
        if bool(pdf)!=bool(page) or bool(dxf)!=bool(layout):raise ValueError('Cada vínculo debe indicar a la vez archivo y página/layout.')
        if per_sheet:
            block=row['dxf_block']
            if bool(dxf)!=bool(block) or (block and not EXACT_DXF_BLOCK.fullmatch(block)):
                raise ValueError('Cada vínculo DXF requiere bloque literal explícito por lámina, sin comodines; sin DXF, deja el bloque vacío.')
        if pdf:
            if not safe_name(pdf,'.pdf') or not re.fullmatch(r'[1-9][0-9]{0,2}',page):raise ValueError('Vínculo PDF inválido.')
            k=(pdf.casefold(),int(page))
            if k in pages:raise ValueError('Una página PDF no se puede asignar a dos láminas.')
            pages.add(k)
        if dxf:
            if not safe_name(dxf,'.dxf') or not layout or len(layout)>80 or not all(c.isprintable() for c in layout):raise ValueError('Vínculo CAD inválido.')
            k=(dxf.casefold(),layout.casefold())
            if k in layouts:raise ValueError('Un layout CAD no se puede asignar a dos láminas.')
            layouts.add(k)
        out[sid]={**row,'pdf_page':int(page) if page else None}
    return out

def box(v):
    if not isinstance(v,list) or len(v)!=4 or not all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in v) or not (v[0]<v[2] and v[1]<v[3]):
        raise ValueError('Campo PDF requiere caja normalizada x0,y0,x1,y1 entre 0 y 1.')
    return v

def validate(config):
    required={'pdf_code_box','pdf_revision_box','pdf_code_prefix','pdf_revision_prefix','dxf_block','dxf_code_tag','dxf_revision_tag'}
    per_sheet=isinstance(config,dict) and DXF_SELECTOR_FIELD in config
    if per_sheet:
        required=(required-{'dxf_block'})|{DXF_SELECTOR_FIELD}
        if config[DXF_SELECTOR_FIELD]!=PER_SHEET_DXF_SELECTOR:
            raise ValueError('Política de selector DXF desconocida.')
    if isinstance(config,dict) and PDF_POLICY_FIELD in config:
        required.add(PDF_POLICY_FIELD)
        configured_pdf_policy(config)
    if not isinstance(config,dict) or set(config)!=required:raise ValueError('Declara campos de viñeta PDF y bloque/atributos CAD; no mezcles selector global y por lámina.')
    a,b=box(config['pdf_code_box']),box(config['pdf_revision_box'])
    if min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1]):raise ValueError('Las zonas de código y revisión PDF no pueden solaparse.')
    for k in ('pdf_code_prefix','pdf_revision_prefix'):
        p=config[k]
        if not isinstance(p,str) or len(p)>40 or p.strip()!=p or not all(c.isprintable() for c in p):raise ValueError('Prefijo PDF inválido.')
    for k in (('dxf_code_tag','dxf_revision_tag') if per_sheet else ('dxf_block','dxf_code_tag','dxf_revision_tag')):
        v=config[k]
        if not isinstance(v,str) or not 1<=len(v)<=80 or not all(c.isprintable() for c in v) or v.strip()!=v:raise ValueError('Bloque o atributo CAD inválido.')
    if config['dxf_code_tag'].casefold()==config['dxf_revision_tag'].casefold():raise ValueError('Atributos CAD deben ser distintos.')
    return config

def configured_pdf_policy(config):
    if PDF_POLICY_FIELD not in config:return PDF_IDENTITY_POLICY
    if config[PDF_POLICY_FIELD]!=OUTLINE_PDF_IDENTITY_POLICY:
        raise ValueError('Política de identidad PDF explícita desconocida; omite el campo para el control v2 original.')
    return OUTLINE_PDF_IDENTITY_POLICY

def dxf_block_for(config,binding=None):
    if DXF_SELECTOR_FIELD in config and config[DXF_SELECTOR_FIELD]!=PER_SHEET_DXF_SELECTOR:
        raise ValueError('Política de selector DXF desconocida.')
    if config.get(DXF_SELECTOR_FIELD)==PER_SHEET_DXF_SELECTOR:
        block=binding.get('dxf_block') if isinstance(binding,dict) else None
        if not isinstance(block,str) or not EXACT_DXF_BLOCK.fullmatch(block) or block.strip()!=block:
            raise ValueError('Falta selector literal DXF por lámina; no hay bloque predeterminado.')
        return block
    return config['dxf_block']

def pdf_field(page,region,prefix,all_words,traces,paint,*,value_validator=token):
    # Extract full tokens first: clipped extraction silently truncates characters.
    # Normalize against the displayed crop and transform to unrotated text space.
    r=page.rect;display=fitz.Rect(r.x0+region[0]*r.width,r.y0+region[1]*r.height,r.x0+region[2]*r.width,r.y0+region[3]*r.height)
    clip=display*page.derotation_matrix
    words=[w for w in all_words if fitz.Rect(w[:4]).intersects(clip)]
    if len(words)>20:return {'status':'ambiguous','bbox_display_pt':list(display),'words':len(words)}
    if not words:return {'status':'missing_evidence','bbox_display_pt':list(display)}
    if any(not clip.contains(fitz.Rect(w[:4])) for w in words):
        return {'status':'partial_evidence','bbox_display_pt':list(display)}
    groups={}
    for w in words:groups.setdefault((w[5],w[6]),[]).append(w)
    if len(groups)!=1:return {'status':'ambiguous','bbox_display_pt':list(display),'lines':len(groups)}
    raw=' '.join(w[4] for w in words);bbox=fitz.Rect(words[0][:4])
    for w in words[1:]:bbox|=fitz.Rect(w[:4])
    base={'text':raw,'bbox_pt':list(bbox),'bbox_display_pt':list(display),'text_bbox_display_pt':list(bbox*page.rotation_matrix)}
    relevant=[t for t in traces if fitz.Rect(t['bbox']).intersects(bbox)]
    if not relevant or any(t['type'] not in (0,1) or float(t['opacity'])<.99 or t.get('layer')
                           or (t.get('color') and min(t['color'])>=.98 and t.get('colorspace') in (1,3))
                           for t in relevant):
        return {'status':'visibility_unverified',**base}
    # A later intersecting paint operation may conceal text. Bboxes intentionally
    # overestimate coverage; uncertain visibility is review-required, not a pass.
    for t in relevant:
        bounds=fitz.Rect(t['bbox'])
        if any(kind in ('fill-path','fill-image','fill-shade','stroke-path') and fitz.Rect(rect).intersects(bounds)
               for kind,rect in paint[t['seqno']+1:]):
            return {'status':'visibility_unverified',**base}
    for obj in page.annots() or ():
        if obj.rect.intersects(bbox):
            return {'status':'visibility_unverified',**base}
    for obj in page.widgets() or ():
        if obj.rect.intersects(bbox):
            return {'status':'visibility_unverified',**base}
    value=raw
    if prefix:
        if not raw.startswith(prefix+' '):return {'status':'unrecognized',**base}
        value=raw[len(prefix)+1:]
    if not value_validator(value):return {'status':'ambiguous',**base}
    return {'status':'observed','value':value,**base,'visibility':LEGACY_PDF_VISIBILITY}

def pdf_evidence(doc,page_number,config):
    # Same fail-closed glyph/encoding/paint/clip/transparency policy as
    # approved change-field evidence. Import lazily to avoid dependency cycle
    # (that module also uses the lower-level pdf_field helper above).
    from app.core import pdf_change_proof as proof
    if page_number is None:return {"status":"missing_page"}
    pdf_policy=configured_pdf_policy(config)
    if pdf_policy==OUTLINE_PDF_IDENTITY_POLICY and 1<=page_number<=doc.page_count:
        from app.core import experimental_pdf_first_outline as outline
        # New opt-in only: admit exact internal stream storage before native
        # words/traces/paint extraction. Never interpret unsupported storage
        # through the legacy renderer or silently downgrade the policy.
        if not outline.admit_pdf_page(doc,page_number):
            return {"status":"unverified_pdf_content_stream_storage","page":page_number}
    data,meta=proof._page_data(doc,page_number)
    if data is None:
        return {**meta,**({"page":page_number} if page_number is not None else {})}
    evidence={"status":"observed_fields","page":page_number,
              "page_width_pt":meta["page_width_pt"],"page_height_pt":meta["page_height_pt"],
              "page_rotation":meta["page_rotation"]}
    for field in ("code","revision"):
        item=proof._read_field(data,config["pdf_"+field+"_box"],
                              prefix=config["pdf_"+field+"_prefix"],value_validator=token)
        if item["status"]=="observed":
            item={**item,"visibility":STRICT_PDF_VISIBILITY}
        elif (pdf_policy==OUTLINE_PDF_IDENTITY_POLICY
              and item.get('status')=='visibility_unverified' and item.get('detail')=='background_stroke_unverified'):
            # Only this narrow abstention can invoke the independently tested
            # first-outline proof. Original v2 and change-field proof unchanged.
            from app.core import experimental_pdf_first_outline as outline
            candidate=outline.read_field(data,config['pdf_'+field+'_box'],
                                         prefix=config['pdf_'+field+'_prefix'],value_validator=token)
            if (candidate.get('status')=='observed' and candidate.get('visibility')==OUTLINE_PDF_VISIBILITY
                    and isinstance(candidate.get('outline_witness'),dict)
                    and candidate['outline_witness'].get('schema')==OUTLINE_WITNESS_SCHEMA):
                item=candidate
        evidence[field]=item
    return evidence


def cad_visible(doc,entity,inherit='0'):
    name=entity.dxf.layer if entity.dxf.layer!='0' else inherit
    try:
        layer=doc.layers.get(name)
        return (not entity.dxf.get('invisible',0) and not layer.is_off() and not layer.is_frozen()
                and bool(layer.dxf.get('plot',1)) and layer.transparency==0 and entity.transparency==0)
    except (ValueError,KeyError,AttributeError):
        return False

def cad_evidence(doc,layout_name,config,*,binding=None):
    if not layout_name or layout_name not in doc.layouts:return {'status':'missing_layout'}
    layout=doc.layouts.get(layout_name)
    block=dxf_block_for(config,binding)
    hits=[e for e in layout.query('INSERT') if e.dxf.name.casefold()==block.casefold()]
    if len(hits)!=1:return {'status':'ambiguous_titleblock' if hits else 'missing_titleblock','layout':layout_name,'matches':len(hits)}
    e=hits[0]
    if e.mcount!=1:return {'status':'ambiguous_titleblock','layout':layout_name,'matches':e.mcount}
    if doc.blocks.get(e.dxf.name).block.is_xref or doc.blocks.get(e.dxf.name).block.is_xref_overlay:
        return {'status':'unresolved_titleblock_reference','layout':layout_name,'block_handle':e.dxf.handle}
    if e.has_extension_dict or doc.blocks.get(e.dxf.name).block_record.has_extension_dict:
        return {'status':'unsupported_dynamic_titleblock','layout':layout_name,'block_handle':e.dxf.handle}
    if not cad_visible(doc,e):return {'status':'hidden_titleblock','layout':layout_name,'block_handle':e.dxf.handle}
    result={'status':'observed_fields','layout':layout_name,'block':e.dxf.name,'block_handle':e.dxf.handle}
    for field,tag in (('code',config['dxf_code_tag']),('revision',config['dxf_revision_tag'])):
        attrs=[a for a in e.attribs if a.dxf.tag.casefold()==tag.casefold()]
        if len(attrs)!=1:
            result[field]={'status':'ambiguous' if attrs else 'missing_evidence','matches':len(attrs)};continue
        a=attrs[0];value=a.dxf.text
        if a.is_invisible or not cad_visible(doc,a,e.dxf.layer) or a.has_embedded_mtext_entity or a.has_extension_dict or not token(value):
            result[field]={'status':'unrecognized','attribute_handle':a.dxf.handle};continue
        result[field]={'status':'observed','value':value,'text':value,'attribute_handle':a.dxf.handle,'tag':a.dxf.tag}
    return result

def evaluate_format(expected,evidence,fmt):
    problems=[]
    if evidence['status']!='observed_fields':return [evidence['status']]
    for f,wanted in (('code',expected['sheet_id']),('revision',expected['revision'])):
        value=evidence[f]
        if value['status']!='observed':problems.append(f'{f}_{value["status"]}')
        elif value['value']!=wanted:problems.append(f'{f}_mismatch')
    if expected.get(fmt+'_sha256') and evidence.get('file_sha256')!=expected[fmt+'_sha256']:problems.append('file_hash_mismatch')
    return problems

def _issued_layout(doc,layout,config,declared_blocks):
    inserts=layout.query('INSERT')
    if config.get(DXF_SELECTOR_FIELD)==PER_SHEET_DXF_SELECTOR:
        tags={config['dxf_code_tag'].casefold(),config['dxf_revision_tag'].casefold()}
        # Coverage only: never infer a selector from tags or inventory. Other
        # relevant model layouts must remain visible even with distinct blocks.
        has_title=any(e.dxf.name.casefold() in declared_blocks or
                      any(a.dxf.tag.casefold() in tags for a in e.attribs) or
                      any(a.dxf.tag.casefold() in tags for a in doc.blocks.get(e.dxf.name).query('ATTDEF'))
                      for e in inserts)
    else:
        has_title=any(e.dxf.name.casefold()==config['dxf_block'].casefold() for e in inserts)
    visible_paper=not layout.is_modelspace and any(e.dxftype()!='VIEWPORT' or e.dxf.get('id',1)>1 for e in layout)
    return has_title or visible_paper

def verify(register_csv,bindings_csv,files,config):
    config=validate(config);expected=expected_register(register_csv);selector=config.get(DXF_SELECTOR_FIELD)
    mapping=bindings(bindings_csv,expected,selector_policy=selector)
    declared_blocks={m['dxf_block'].casefold() for m in mapping.values() if m.get('dxf_block')}
    if (not 1<=len(files)<=12 or len({n.casefold() for n,_ in files})!=len(files)
            or any(len(b)>MAX_FILE for _,b in files) or sum(len(b) for _,b in files)>MAX_PACKAGE):
        raise ValueError('Adjunta hasta 12 PDF/DXF, sin nombres repetidos.')
    inputs={};pdf_docs={};cad_docs={};errors={}
    try:
        for name,data in files:
            if not (safe_name(name,'.pdf') or safe_name(name,'.dxf')):raise ValueError('Solo PDF o DXF de texto.')
            inputs[name.casefold()]={'filename':name,'sha256':sha(data)}
            try:
                if name.lower().endswith('.pdf'):
                    if len(data)>15*1024*1024 or not data.startswith(b'%PDF-'):raise ValueError
                    doc=fitz.open(stream=data,filetype='pdf')
                    if doc.needs_pass or doc.is_encrypted or doc.is_repaired or not 1<=doc.page_count<=100:doc.close();raise ValueError
                    pdf_docs[name.casefold()]=doc
                else:
                    doc=read_document(data)
                    if len(doc.layouts)>101:raise ValueError
                    cad_docs[name.casefold()]=doc
            except Exception:errors[name.casefold()]='unsupported_or_unverified_file'
        results=[];used_pages=set();used_layouts=set()
        for sid,e in expected.items():
            m=mapping.get(sid);item={'expected':e,'binding':m,'evidence':{},'issues':[]}
            for fmt in ('pdf','dxf'):
                name=m.get(fmt+'_file') if m else None
                if not name:ev={'status':'missing_binding'}
                elif name.casefold() not in inputs:ev={'status':'missing_file','filename':name}
                else:
                    k=name.casefold()
                    if k in errors:ev={'status':errors[k]}
                    elif fmt=='pdf':
                        used_pages.add((k,m['pdf_page']));ev=pdf_evidence(pdf_docs[k],m['pdf_page'],config)
                    else:
                        used_layouts.add((k,m['dxf_layout'].casefold()));ev=cad_evidence(cad_docs[k],m['dxf_layout'],config,binding=m)
                    ev.update({'filename':inputs[k]['filename'],'file_sha256':inputs[k]['sha256']})
                item['evidence'][fmt]=ev
                item['issues'] += [{'format':fmt,'reason':p} for p in evaluate_format(e,ev,fmt)]
            item['status']='metadata_verified' if not item['issues'] else 'review_required';results.append(item)
        unmapped=[];inventory=[]
        for k,d in pdf_docs.items():
            inventory.append({**inputs[k],'format':'pdf','status':'parsed','page_count':d.page_count})
            unmapped.extend({'filename':inputs[k]['filename'],'page':i} for i in range(1,d.page_count+1) if (k,i) not in used_pages)
        for k,d in cad_docs.items():
            eligible=[]
            # Empty model/paperspace without titleblock is not an issued sheet;
            # report non-empty named layouts or modelspace holding selected block.
            for l in d.layouts:
                if _issued_layout(d,l,config,declared_blocks):
                    eligible.append(l.name)
                    if (k,l.name.casefold()) not in used_layouts:unmapped.append({'filename':inputs[k]['filename'],'layout':l.name})
            inventory.append({**inputs[k],'format':'dxf','status':'parsed','layouts':[l.name for l in d.layouts],'issued_layouts':eligible})
        failed=[inputs[k] for k in errors]
        inventory.extend({**inputs[k],'format':'pdf' if inputs[k]['filename'].lower().endswith('.pdf') else 'dxf','status':'unsupported'} for k in errors)
        counts=Counter(r['status'] for r in results)
        result={'status':'document_metadata_verified' if counts['review_required']==0 and not unmapped and not failed else 'document_metadata_review_required',
                'pdf_identity_policy':configured_pdf_policy(config),
                'register_sha256':sha(register_csv),'bindings_sha256':sha(bindings_csv),'bindings_source_base64':base64.b64encode(bindings_csv).decode('ascii'),'config':config,'input_files':list(inputs.values()),'artifact_inventory':inventory,'sheets':results,
                'counts':{'expected':len(results),'metadata_verified':counts['metadata_verified'],'review_required':counts['review_required'],'unmapped_pages_layouts':len(unmapped),'unsupported_files':len(failed)},
                'unmapped':unmapped,'unsupported':failed,
                'limitations':['Compara código y revisión en campos explícitos y hash de archivo cuando se aporta. No demuestra que PDF y CAD representen la misma geometría o que el contenido técnico sea correcto.',
                               'Política PDF estricta v2: texto nativo completo de una línea, fuentes estándar WinAnsi, glifos únicos, trazas, clips/grupos/transparencias, anotaciones, contraste y comprobación raster negativa acotada. La política se abstiene ante incertidumbre; no demuestra visibilidad renderizada. Sin OCR ni inferencia por nombre. CAD requiere un solo bloque de título visible e imprimible, atributos simples y layout seleccionado.',
                               'Especialidad/rol se declara en el registro, no se observa ni se autentica en la viñeta.',
                               'Los layouts CAD no vinculados se informan si incluyen el bloque declarado o contenido visible de papel; el modelspace auxiliar sin ese bloque no se trata como lámina.',
                               'El recibo conserva los bytes de vínculos y un inventario de páginas/layouts para revalidar coherencia interna; sus hashes no autentican autoría y sin los PDF/DXF no prueban el inventario de forma independiente.',
                               'No se aprueba diseño, construcción, firma, normativa ni emisión contractual; revisar discrepancias y documentos profesionalmente.']}
        if configured_pdf_policy(config)==OUTLINE_PDF_IDENTITY_POLICY:
            result['limitations'][1]='Política PDF v3 explícita: conserva todas las comprobaciones estrictas v2; sólo admite testigo acotado de contorno inicial exacto no intersectante ante abstención por caja de trazo de fondo, con fuentes/flujo internos y glifos completos. No demuestra visibilidad renderizada; sin OCR ni inferencia. Admisión acotada de almacenamiento interno antes de extraer texto/trazas; testigo posterior a extracción bajo trabajador existente, no aislamiento de ingestión. CAD requiere un solo bloque de título visible e imprimible, atributos simples y layout seleccionado.'
        if selector==PER_SHEET_DXF_SELECTOR:
            result['limitations'][3]='Cada vínculo DXF exige un bloque literal por lámina. Los layouts CAD no vinculados se informan si contienen un bloque declarado en el paquete o una inserción con atributos/definiciones de los tags declarados, o contenido visible de papel. Este inventario no infiere selectores ni verifica metadatos.'
        result['report_sha256']=proposal_id(result);return result
    finally:
        for d in pdf_docs.values():d.close()

def inspect_register(raw):
    rows=list(expected_register(raw).values())
    out=io.StringIO(newline='');w=csv.writer(out,lineterminator='\n')
    w.writerow(['sheet_id','pdf_file','pdf_page','dxf_file','dxf_layout'])
    for row in rows:w.writerow([row['sheet_id'],'','','',''])
    return {'register_sha256':sha(raw),'sheets':rows,'binding_template_csv':out.getvalue()}

def inspect_titleblocks(name,blob):
    if not safe_name(name,'.dxf'):raise ValueError('Se requiere DXF de texto.')
    doc=read_document(blob);result=[];count=0
    for layout in doc.layouts:
        blocks=[]
        for e in layout.query('INSERT'):
            if not e.attribs or not cad_visible(doc,e):continue
            if doc.blocks.get(e.dxf.name).block.is_xref or doc.blocks.get(e.dxf.name).block.is_xref_overlay:continue
            count+=1
            if count>200:raise ValueError('Demasiados bloques con atributos; selecciona un archivo de plantilla o divide el dibujo.')
            attributes=[]
            for a in e.attribs:
                if len(attributes)>=40:raise ValueError('Demasiados atributos en bloque de título.')
                if not a.is_invisible and cad_visible(doc,a,e.dxf.layer) and not a.has_embedded_mtext_entity and not a.has_extension_dict:
                    attributes.append({'tag':a.dxf.tag,'value':a.dxf.text[:120],'handle':a.dxf.handle})
            if attributes:blocks.append({'name':e.dxf.name,'handle':e.dxf.handle,'attributes':attributes,'multiple_insertion':e.mcount!=1})
        result.append({'layout':layout.name,'blocks':blocks})
    return {'filename':name,'file_sha256':sha(blob),'layouts':result,'limitations':['Bloques con atributos simples visibles; no se infiere cuál es la viñeta. Selecciona explícitamente bloque y etiquetas de código/revisión.']}
