"""Read existing 2D text DXF, bind explicit room boundaries, append native drafting
entities to verified copies. No DWG conversion, reconstruction of missing walls or
claim of visual/engineering fidelity.
"""
import collections,io,json,math,re,subprocess,sys,tempfile,zipfile
from pathlib import Path
import ezdxf
from ezdxf.lldxf.tagwriter import TagCollector
from shapely.geometry import Polygon,Point,LineString
from app.core.cad_revision import sha,proposal_id
from app.core.draft_contract import key,text,spec_to_ir,append_draft_entities
from app.core.anchor_drafting import make_overlay,schedule_to_rules

MAX_DXF=15*1024*1024
UNITS={'mm':(4,.001),'cm':(5,.01),'m':(6,1.),'in':(1,.0254),'ft':(2,.3048)}
VERSIONS={'AC1015','AC1018','AC1021','AC1024','AC1027','AC1032'}
MAX_BOUNDARIES=2000

def parse_document(blob):
    if not blob or len(blob)>MAX_DXF or b'AutoCAD Binary DXF' in blob[:256] or b'SECTION' not in blob[:512]:
        raise ValueError('Solo DXF de texto, hasta 15 MB.')
    try:
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'source.dxf';p.write_bytes(blob)
            doc=ezdxf.readfile(p)
        if doc.dxfversion not in VERSIONS or len(doc.entitydb)>100_000:raise ValueError('Versión o complejidad DXF no compatible.')
        return doc
    except ValueError:raise
    except Exception as exc:raise ValueError('No se pudo leer DXF de texto válido.') from exc

def read_document(blob):
    doc=parse_document(blob)
    audit=doc.audit()
    if audit.errors or audit.fixes:raise ValueError('DXF requiere reparación; no se modificará automáticamente.')
    return doc

def inventory(blob):
    d=read_document(blob)
    types=collections.Counter((e.dxf.layer,e.dxftype()) for e in d.modelspace())
    layers=[]
    for name in sorted({k[0] for k in types}):
        entities={t:n for (l,t),n in types.items() if l==name}
        closed=sum(1 for e in d.modelspace().query('LWPOLYLINE') if e.dxf.layer==name and e.closed)
        layers.append({'name':name,'entities':entities,'closed_polylines':closed})
    return {'sha256':sha(blob),'dxf_version':d.dxfversion,'insunits':d.units,'layers':layers,
            'modelspace_entities':len(d.modelspace()),'layouts':[l.name for l in d.layouts],
            'limitations':'Inventario de espacio modelo; no se resuelven referencias externas ni se interpretan capas automáticamente.'}

def _polygon(entity,factor):
    if (entity.dxftype()!='LWPOLYLINE' or not entity.closed or entity.has_width or abs(float(entity.dxf.elevation))>1e-6
            or not entity.dxf.extrusion.isclose((0,0,1))):return None
    pts=list(entity.get_points('xyb'))
    if not 3<=len(pts)<=1000 or any(abs(float(b))>1e-9 for _,_,b in pts):return None
    xy=[(round(float(x)*factor,6),round(float(y)*factor,6)) for x,y,_ in pts]
    if not all(math.isfinite(v) and abs(v)<=1e6 for p in xy for v in p):return None
    p=Polygon(xy)
    return p if p.is_valid and p.area>.01 else None

def _planar_tag_point(entity, position, *, ocs):
    # TEXT and INSERT placement coordinates are in object coordinates (OCS),
    # while MTEXT insertion is WCS. In particular a negative Z extrusion
    # reverses X; treating raw coordinates as WCS silently mirrors anchors.
    # Unsupported tilted planes are deliberately omitted.
    try:
        normal=entity.dxf.extrusion
        if not (normal.isclose((0,0,1)) or normal.isclose((0,0,-1))):return None
        p=entity.ocs().to_wcs(position) if ocs else position
        if not all(math.isfinite(float(v)) and abs(float(v))<=1e12 for v in p) or abs(float(p.z))>1e-6:return None
        return p
    except (ValueError,TypeError,OverflowError,ZeroDivisionError):
        return None

def tag_data(entity,config):
    mode=config['tag_mode']
    if mode=='text':
        if entity.dxftype()=='TEXT':
            p=_planar_tag_point(entity,entity.get_placement()[1],ocs=True);v=entity.dxf.text
        elif entity.dxftype()=='MTEXT':
            p=_planar_tag_point(entity,entity.dxf.insert,ocs=False);v=entity.plain_text()
        else:return None
        if p is None or not isinstance(v,str) or not v.strip() or '\n' in v.strip():return None
        return p.x,p.y,v.strip(),v.strip(),entity.dxf.handle
    if mode=='block':
        if entity.dxftype()!='INSERT' or entity.dxf.name.upper()!=config['tag_block'].upper() or entity.mcount!=1:return None
        p=_planar_tag_point(entity,entity.dxf.insert,ocs=True)
        if p is None:return None
        attrs={k:[a for a in entity.attribs if a.dxf.tag.upper()==config[k].upper() and not a.has_embedded_mtext_entity and not a.has_extension_dict] for k in ('id_tag','label_tag')}
        if any(len(v)!=1 for v in attrs.values()):return None
        return p.x,p.y,attrs['id_tag'][0].dxf.text,attrs['label_tag'][0].dxf.text,entity.dxf.handle
    return None

def xdata_tag(entity,appid):
    if not entity.has_xdata(appid):return None
    values=[v for c,v in entity.get_xdata(appid) if c==1000]
    # Only an explicitly selected XDATA schema containing one JSON pair.
    if len(values)!=1:return None
    try:
        pair=json.loads(values[0])
        if isinstance(pair,list) and len(pair)==2 and all(isinstance(v,str) and v.strip() for v in pair):
            return pair[0],pair[1],entity.dxf.handle
    except (ValueError,TypeError):pass
    return None

def cad_catalog(name,blob,config):
    if not isinstance(name,str) or not re.fullmatch(r'[\w .()_-]{1,120}\.dxf',name,re.I):raise ValueError('Nombre DXF inválido.')
    base={'level','unit','confirm_units','boundary_layer','tag_mode'}
    if isinstance(config,dict) and 'boundary_mode' in config:base.add('boundary_mode')
    if not isinstance(config,dict) or not base<=set(config) or config['confirm_units'] is not True or config['unit'] not in UNITS:
        raise ValueError('Confirma unidad, nivel y capa de recintos.')
    level=key(config['level']);mode=config['tag_mode'];layer=config['boundary_layer'];code,factor=UNITS[config['unit']]
    boundary_mode=config.get('boundary_mode','closed_polylines')
    if boundary_mode not in ('closed_polylines','line_loops') or (boundary_mode=='line_loops' and mode=='xdata_pair'):
        raise ValueError('Lazos de líneas requieren etiqueta en capa o bloque declarado, no XDATA del contorno.')
    expected=base|({'xdata_appid'} if mode=='xdata_pair' else {'tag_layer'} if mode=='text' else {'tag_layer','tag_block','id_tag','label_tag'} if mode=='block' else set())
    if mode not in ('xdata_pair','text','block') or set(config)!=expected or not isinstance(layer,str):raise ValueError('Esquema de identidad CAD inválido.')
    if mode=='block' and (not all(isinstance(config[k],str) and config[k] for k in ('tag_block','id_tag','label_tag')) or config['id_tag'].casefold()==config['label_tag'].casefold()):raise ValueError('Esquema de atributos inválido.')
    d=read_document(blob)
    if d.units not in (0,code):raise ValueError('Unidad declarada contradice $INSUNITS.')
    if layer not in d.layers:raise ValueError('Capa de contorno no existe.')
    if mode in ('text','block') and config['tag_layer'] not in d.layers:raise ValueError('Capa de identidad no existe.')
    boundaries=[];omitted=[]
    if boundary_mode=='closed_polylines':
        for e in d.modelspace():
            if e.dxf.layer!=layer:continue
            p=_polygon(e,factor)
            if p is None:
                omitted.append({'handle':e.dxf.handle,'reason':'not_closed_straight_planar_boundary'});continue
            boundaries.append((e.dxf.handle,p,e))
            if len(boundaries)>MAX_BOUNDARIES:raise ValueError('Demasiados recintos; divide la capa.')
    else:
        from shapely.ops import polygonize_full,unary_union
        lines=[]
        for e in d.modelspace():
            if e.dxf.layer!=layer:continue
            if e.dxftype()!='LINE' or abs(e.dxf.start.z)>1e-6 or abs(e.dxf.end.z)>1e-6:
                omitted.append({'handle':e.dxf.handle,'reason':'nonplanar_or_not_line'});continue
            points=[(round(e.dxf.start.x*factor,6),round(e.dxf.start.y*factor,6)),(round(e.dxf.end.x*factor,6),round(e.dxf.end.y*factor,6))]
            if points[0]==points[1] or not all(math.isfinite(v) and abs(v)<=1e6 for p in points for v in p):
                omitted.append({'handle':e.dxf.handle,'reason':'invalid_line'});continue
            lines.append(LineString(points))
        if len(lines)>20000:raise ValueError('Demasiadas líneas de contorno.')
        # No artificial closing/tolerance bridging. Node the supplied exact linework.
        polygons,cuts,dangles,invalid=polygonize_full(unary_union(lines))
        for kind,items in [('unclosed_cut',cuts),('dangling_line',dangles),('invalid_ring',invalid)]:
            for item in items.geoms:
                omitted.append({'handle':'LOOP-'+proposal_id(list(item.coords) if hasattr(item,'coords') else item.wkt)[:16],'reason':kind})
        for p in polygons.geoms:
            if not p.is_valid or p.area<=.01 or p.interiors:
                omitted.append({'handle':'LOOP-'+proposal_id(p.wkt)[:16],'reason':'ambiguous_or_nested_loop'});continue
            h='LOOP-'+proposal_id(sorted((round(x,6),round(y,6)) for x,y in p.exterior.coords))[:16]
            boundaries.append((h,p,None))
        if len(boundaries)>MAX_BOUNDARIES:raise ValueError('Demasiados recintos; divide la capa.')
    # Overlapping interiors are ambiguous, not interpreted as rooms.
    from shapely.strtree import STRtree
    tree=STRtree([p for _,p,_ in boundaries])
    ambiguous=set()
    for i,(h,p,e) in enumerate(boundaries):
        for j in tree.query(p,predicate='intersects'):
            if int(j)<=i:continue
            other,q,f=boundaries[int(j)]
            if p.intersection(q).area>1e-7:ambiguous.update([h,other])
    tags={};tag_counts=collections.Counter()
    if mode!='xdata_pair':
        for ent in d.modelspace():
            if ent.dxf.layer!=config['tag_layer']:continue
            tag=tag_data(ent,config)
            if not tag:continue
            x,y,rid,label,handle=tag;tag_counts[rid]+=1;loc=Point(x*factor,y*factor)
            matches=[boundaries[int(j)][0] for j in tree.query(loc,predicate='within')]
            if len(matches)==1:tags.setdefault(matches[0],[]).append((rid,label,handle))
            else:omitted.append({'handle':handle,'reason':'tag_not_inside_unique_boundary'})
    else:
        for ent in d.modelspace():
            if ent.dxf.layer!=layer:continue
            tag=xdata_tag(ent,config['xdata_appid'])
            if tag:tag_counts[tag[0]]+=1
    proposed=[]
    for handle,p,e in boundaries:
        if handle in ambiguous:
            omitted.append({'handle':handle,'reason':'overlapping_room_polygon'});continue
        candidates=[xdata_tag(e,config['xdata_appid'])] if mode=='xdata_pair' else tags.get(handle,[])
        if len(candidates)!=1 or not candidates[0]:
            omitted.append({'handle':handle,'reason':'no_unique_room_tag'});continue
        rid,label,tag_handle=candidates[0]
        try:text(rid,80);text(label,80)
        except ValueError:
            omitted.append({'handle':handle,'reason':'invalid_room_text'});continue
        proposed.append((handle,p,rid,label,tag_handle))
    anchors=[];digest=sha(blob)
    for handle,p,rid,label,tag_handle in proposed:
        if tag_counts[rid]!=1:
            omitted.append({'handle':handle,'reason':'duplicate_room_id'});continue
        interior=p.representative_point()
        rec={'level':level,'guid':handle,'source_kind':'DXF','step_id':0,'name':rid,'label':label,
             'source_file':name,'source_sha256':digest,'position_m':[round(interior.x,6),round(interior.y,6)],
             'polygon_m':[[round(x,6),round(y,6)] for x,y in p.exterior.coords],'section_area_m2':round(p.area,3),'tag_handle':tag_handle}
        rec['anchor_id']=proposal_id({'level':level,'handle':handle,'tag_handle':tag_handle,'source_sha256':digest,'position_m':rec['position_m'],'polygon_m':rec['polygon_m']})
        anchors.append(rec)
    anchors.sort(key=lambda a:(a['name'],a['guid']));omitted.sort(key=lambda a:(str(a['handle']),a['reason']))
    rec={'status':'anchor_catalog_review_required','source_file':name,'source_sha256':digest,'source_kind':'DXF','levels':[{'level':level}],'units':config['unit'],
         'anchors':anchors,'omitted':omitted,'limitations':['Solo contornos rectos cerrados o lazos exactos de líneas de capa de recinto declarada y etiquetas explícitas únicas. No cierra brechas de muros ni interpreta planos automáticamente.',
             'Handles ligados a hash exacto del DXF, no identificadores IFC. Punto interior no implica ubicación válida de ingeniería.']}
    rec['catalog_sha256']=proposal_id(rec);return rec

def fingerprints(doc):
    """Normalised exported tags for existing graphical entities (model, paper, blocks).
    Includes owned ATTRIB entities, excludes table/object dictionaries and header metadata.
    """
    entities={}
    for block in doc.blocks:
        for e in block:
            for obj in [e,*getattr(e,'attribs',[])]:
                h=obj.dxf.handle
                if not h:raise ValueError('Entidad original sin handle verificable.')
                collector=TagCollector(dxfversion=doc.dxfversion,optional=False)
                obj.export_dxf(collector)
                entities[h]=proposal_id([(t.code,repr(t.value)) for t in collector.tags])
    return entities

def _read_saved(data):
    return read_document(data)

def append_cad_copy(blob,spec,discipline,unit):
    ir=spec_to_ir(spec,require_architecture=False)
    codes,factor=UNITS[unit]
    doc=read_document(blob)
    if doc.units not in (0,codes):raise ValueError('Incompatibilidad de unidades al editar copia.')
    before=fingerprints(doc);layouts=[l.name for l in doc.layouts]
    records=[r for r in ir['operations'] if r['discipline']==discipline]
    if not records:raise ValueError('No hay operaciones de esta especialidad.')
    prefix='ARQ_'+ir['spec_sha256'][:8].upper()+'_'
    if any(l.dxf.name.upper().startswith(prefix) for l in doc.layers) or any(b.name.upper().startswith(prefix) for b in doc.blocks):
        raise ValueError('El prefijo reservado de esta revisión ya existe; no se sobrescribe.')
    append_draft_entities(doc,doc.modelspace(),ir,records,units_per_m=1/factor,layer_prefix=prefix+'L_',block_prefix=prefix+'B_')
    out=io.StringIO();doc.write(out)
    try:data=out.getvalue().encode(doc.output_encoding)
    except (AttributeError,UnicodeError) as exc:raise ValueError('Codificación DXF de salida no compatible.') from exc
    check=_read_saved(data)
    after=fingerprints(check)
    if any(after.get(k)!=v for k,v in before.items()) or [l.name for l in check.layouts]!=layouts or check.units!=doc.units:
        raise ValueError('No se preservaron las etiquetas normalizadas de todas las entidades originales; copia bloqueada.')
    new=[e for e in check.modelspace() if e.dxf.handle not in before]
    if len(new)!=sum(len(r['primitives']) for r in records) or not all(e.has_xdata('ARQUITECT_DRAFT') for e in new):
        raise ValueError('Entidades añadidas no verificables en la copia.')
    return data,{'source_sha256':sha(blob),'output_sha256':sha(data),'original_graphical_entities_verified':len(before),
                 'added_modelspace_entities':len(new),'discipline':discipline,'layer_prefix':prefix,'dxf_version':check.dxfversion}

def cad_preview_pdf(blob):
    """Bounded vector preview of local DXF copy, not native CAD plot fidelity."""
    try:
        p=subprocess.run([sys.executable,str(Path(__file__).with_name('cad_preview_worker.py'))],input=blob,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if p.returncode or not p.stdout.startswith(b'%PDF-') or len(p.stdout)>20*1024*1024:return None
        return p.stdout
    except (OSError,subprocess.TimeoutExpired):return None

def export_cad_package(name,blob,config,request,confirmation_sha256):
    catalogue=cad_catalog(name,blob,config)
    proposal=make_overlay(catalogue,request)
    if proposal['confirmation_sha256']!=confirmation_sha256:raise ValueError('Propuesta cambiada: confirma el catálogo y regla actuales.')
    from app.core.anchor_revision import baseline_recipe
    return write_cad_package(blob,config,proposal,{"reissue-recipe.json":json.dumps(baseline_recipe(catalogue,config,proposal),ensure_ascii=False,indent=2)})

def write_cad_package(blob,config,proposal,extra_files=None):
    spec=proposal['overlay_contract'];reports=[];out=io.BytesIO()
    if spec.get('source_bindings',{}).get(proposal.get('source_file',next(iter(spec.get('source_bindings',{})),'')))!=sha(blob):
        raise ValueError('Contrato vinculado a otra fuente CAD.')
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as archive:
        # Original bytes for user comparison are retained in the bundle.
        archive.writestr('original/base.dxf',blob)
        for disc in sorted({o['discipline'] for o in spec['operations']}):
            data,report=append_cad_copy(blob,spec,disc,config['unit'])
            path=f'planos/{disc}.dxf';archive.writestr(path,data);report['path']=path
            preview=cad_preview_pdf(data)
            if preview:
                path=f'vistas/{disc}.pdf';archive.writestr(path,preview);report['preview_pdf']={'path':path,'sha256':sha(preview),'status':'fit_page_preview_only'}
            else:report['preview_pdf']={'status':'renderer_unavailable_or_unverified'}
            reports.append(report)
        for path,data in (extra_files or {}).items():archive.writestr(path,data)
        archive.writestr('review.json',json.dumps({'status':'human_review_required','proposal':proposal,'outputs':reports,'limitations':[
            'DXF reserializado; verificadas etiquetas normalizadas de entidades originales en modelo, layouts y bloques. No es preservación byte a byte, ni garantía de objetos no gráficos, estilos, XREF, plot o CAD nativo.',
            'PDF si disponible es vista documental ajustada a página, no impresión a escala ni aprobación; verifica en CAD. No DWG ni inferencia de diseño.']},ensure_ascii=False,indent=2))
    return out.getvalue()


def cad_schedule_proposal(name,blob,config,rows,templates):
    return schedule_to_rules(cad_catalog(name,blob,config),rows,templates)

def cad_schedule_export(name,blob,config,rows,templates,confirmed):
    r=cad_schedule_proposal(name,blob,config,rows,templates)
    if confirmed!=r['confirmation_sha256']:raise ValueError('Cuadro o dibujo CAD cambiado; revisa propuesta actual.')
    extra={'schedule-review.json':json.dumps(r,ensure_ascii=False,indent=2),'source-schedule.csv':rows,'placement-templates.json':json.dumps(templates,ensure_ascii=False,indent=2)}
    if not r['schedule_blockers']:
        from app.core.anchor_revision import baseline_recipe
        extra['reissue-recipe.json']=json.dumps(baseline_recipe(cad_catalog(name,blob,config),config,r['placement_proposal']),ensure_ascii=False,indent=2)
    return write_cad_package(blob,config,r['placement_proposal'],extra)


def cad_overlay_preview(name,blob,unit,level,spec,confirm_coordinates):
    """Bind a documented operation contract to a specific existing CAD drawing."""
    if not valid_cad_name(name) or unit not in UNITS or confirm_coordinates is not True:
        raise ValueError('Confirma unidades y coordenadas comunes del contrato y CAD.')
    level=key(level);doc=read_document(blob)
    if doc.units not in (0,UNITS[unit][0]):raise ValueError('Unidad declarada contradice $INSUNITS.')
    if not isinstance(spec,dict):raise ValueError('Contrato inválido.')
    bindings=spec.get('source_bindings',{})
    digest=sha(blob)
    if bindings and bindings!={name:digest}:raise ValueError('Contrato ligado a otra fuente CAD/BIM.')
    spec={**spec,'source_bindings':{name:digest}}
    ir=spec_to_ir(spec,require_architecture=False)
    if ir['levels']!=[level]:raise ValueError('El contrato debe declarar exactamente el nivel de este dibujo CAD.')
    result={'status':'cad_overlay_review_required','source_file':name,'source_sha256':digest,'unit':unit,'level':level,'overlay_contract':spec,
            'operations':[{k:r[k] for k in ('id','discipline','kind','source_ref','operation_sha256')} for r in ir['operations']],
            'limitations':['El autor confirma coordenadas comunes. No se verifica identidad espacial ni interferencias. Se añadirán solo entidades documentales a copias CAD.']}
    result['confirmation_sha256']=proposal_id(result)
    return result

def valid_cad_name(name):
    return isinstance(name,str) and re.fullmatch(r'[\w .()_-]{1,120}\.dxf',name,re.I)

def cad_overlay_export(name,blob,unit,level,spec,confirm_coordinates,confirmed):
    proposal=cad_overlay_preview(name,blob,unit,level,spec,confirm_coordinates)
    if proposal['confirmation_sha256']!=confirmed:raise ValueError('El contrato o la fuente cambiaron.')
    return write_cad_package(blob,{'unit':unit},proposal)
