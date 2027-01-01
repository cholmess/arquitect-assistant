"""Generate editable documentary sheets from explicitly supplied IFC geometry."""
import io,json,math,re,zipfile
import ezdxf,fitz
from app.core.cad_revision import sha,proposal_id
from app.core.plan_annotations import place_room_labels
from app.core.sheet_profile import validate_profile,fitted_header,csv_register
from app.core.ifc_runtime import run_json_worker,IFCWorkerError,cached_views,prefetch_views

MAX_FILE=16*1024*1024
MAX_TOTAL=60*1024*1024
DISCIPLINES={'arquitectura','estructura','electricidad','alcantarillado','agua_potable','hvac','calefaccion','ventilacion','gas','telecomunicaciones','residuos','aguas_lluvias','incendios','otra'}
COLORS={'arquitectura':7,'estructura':1,'electricidad':2,'alcantarillado':5,'agua_potable':4,'hvac':3,'calefaccion':30,'ventilacion':90,'gas':42,'telecomunicaciones':200,'residuos':6,'aguas_lluvias':140,'incendios':10,'otra':8}
PDF_COLORS={'arquitectura':(.15,.15,.15),'estructura':(.8,.1,.1),'electricidad':(.8,.45,0),'alcantarillado':(.1,.2,.8),'agua_potable':(0,.5,.7),'hvac':(.1,.5,.1),'calefaccion':(.7,.25,.05),'ventilacion':(0,.45,.35),'gas':(.55,.35,.08),'telecomunicaciones':(.35,.15,.65),'residuos':(.6,.1,.6),'aguas_lluvias':(.1,.4,.6),'incendios':(.8,.1,.1),'otra':(.3,.3,.3)}
PT=72/25.4
PAPERS={'A3':(420,297),'A2':(594,420),'A1':(841,594)}
# Internal-only capability for the source-bound native reissue orchestrator.
_NATIVE_REISSUE_TOKEN=object()

def geometry(blob,cfg):
    if not blob or len(blob)>MAX_FILE:raise ValueError('IFC vacío o mayor a 16 MB.')
    try:
        header=json.dumps(cfg).encode()+b'\n'
        if len(header)>4096:raise ValueError('Configuración IFC demasiado extensa.')
        result=run_json_worker('geometry',header+blob)
        if 'error' in result:raise ValueError(result['error'])
        return result
    except IFCWorkerError as exc:
        raise ValueError('El motor IFC excedió límites o no pudo extraer geometría.') from exc

def finite(v):
    return type(v) in (int,float) and math.isfinite(v) and abs(v)<=1e6

def valid_name(n):
    return isinstance(n,str) and re.fullmatch(r'[\w .()_-]{1,120}\.ifc',n,re.I) and '/' not in n and '\\' not in n

def levels_from_config(config):
    if 'levels' in config:
        levels=config['levels']
        if not isinstance(levels,list) or not 1<=len(levels)<=8:raise ValueError('Declara entre uno y ocho niveles.')
    else:
        levels=[{k:config.get(k) for k in ('level','section_z','band_bottom','band_top')}]
    for level in levels:
        if not isinstance(level,dict) or set(level)!={'level','section_z','band_bottom','band_top'}:
            raise ValueError('Cada nivel requiere nombre, corte y banda.')
        label=level.get('level')
        if not isinstance(label,str) or not re.fullmatch(r'[A-Za-z0-9 _.-]{1,40}',label):
            raise ValueError('Nivel inválido (usa nombre breve simple).')
        z,bottom,top=(level.get(k) for k in ('section_z','band_bottom','band_top'))
        if not all(finite(x) for x in (z,bottom,top)) or not bottom<z<top or top-bottom>20:
            raise ValueError('Define corte dentro de una banda vertical explícita de máximo 20 m.')
    if len({x['level'].casefold() for x in levels})!=len(levels):raise ValueError('Nombres de nivel repetidos.')
    return levels

def validate(files,config):
    if not 1<=len(files)<=6 or sum(len(b) for _,b in files)>MAX_TOTAL or len({n.casefold() for n,_ in files})!=len(files):
        raise ValueError('Máximo seis IFC distintos y 60 MB totales.')
    if not all(valid_name(n) for n,_ in files):raise ValueError('Nombre IFC no compatible.')
    if not isinstance(config,dict) or config.get('confirm_common_coordinates') is not True:
        raise ValueError('Confirma que los modelos están en el mismo sistema de coordenadas del proyecto.')
    levels_from_config(config)
    if config.get('scale') not in (20,25,50,75,100,150,200,250,500):raise ValueError('Escala no compatible.')
    if config.get('paper','A3') not in PAPERS:raise ValueError('Formato de lámina no compatible.')
    mapping=config.get('disciplines')
    if not isinstance(mapping,dict) or set(mapping)!={n for n,_ in files} or not all(v in DISCIPLINES for v in mapping.values()) or len(set(mapping.values()))!=len(mapping) or 'arquitectura' not in mapping.values():
        raise ValueError('Declara una especialidad distinta por archivo, incluida arquitectura.')
    return mapping

def bounds(elements):
    pts=[p for e in elements for seg in e['segments'] for p in seg]
    if not pts:return None
    return [min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)]

def overlaps(a,b):
    return a and b and max(a[0],b[0])<=min(a[2],b[2]) and max(a[1],b[1])<=min(a[3],b[3])

def generate_dxf(elements,extent,level,disc,scale,paper_size='A3',labels=(),overlay=None,operations=(),sheet_meta=None,native=None):
    pw,ph=PAPERS[paper_size];vw,vh=pw-30,ph-72
    rect=native['content_signature_component']['viewport_rect_mm'] if native else [15,30,pw-15,ph-42]
    vw,vh=rect[2]-rect[0],rect[3]-rect[1]
    doc=ezdxf.new('R2018');doc.units=6 # meters
    doc.appids.new('ARQUITECT')
    msp=doc.modelspace()
    for e in elements:
        layer=e['discipline']+'_'+e['type'].upper()
        if layer not in doc.layers:doc.layers.new(layer,dxfattribs={'color':COLORS[e['discipline']]})
        for a,b in e['segments']:
            line=msp.add_line(a,b,dxfattribs={'layer':layer})
            line.set_xdata('ARQUITECT',[(1000,e['source_sha256']),(1000,str(e['guid'] or '')),(1071,e['step_id'])])
    if labels:
        from ezdxf.enums import TextEntityAlignment
        doc.layers.new('ARQUITECTURA_ROOM_TAGS',dxfattribs={'color':7})
        for r in labels:
            x,y=r['anchor_m'];h=r['text_height_m']
            for text,dy in [(r['name'],.65*h),(r['label'],-.65*h)]:
                ent=msp.add_text(text,dxfattribs={'layer':'ARQUITECTURA_ROOM_TAGS','height':h})
                ent.set_placement((x,y+dy),align=TextEntityAlignment.MIDDLE_CENTER)
                ent.set_xdata('ARQUITECT',[(1000,r['source_sha256']),(1000,str(r['guid'])),(1071,r['step_id'])])
    if operations:
        from app.core.draft_contract import append_draft_entities
        append_draft_entities(doc,msp,overlay,operations)
    # A3 paper space uses millimetres; viewport height in model-space metres.
    paper=doc.layouts.new('LAMINA')
    paper.page_setup(size=(pw,ph),margins=(0,0,0,0) if native else (5,5,5,5),units='mm')
    if native:
        from app.core.office_sheet_composition import DRAFT
        paper.add_text(DRAFT,dxfattribs={'insert':native['content_signature_component'].get('draft_warning_insert_mm',(15,ph-10)),'height':2.5})
    else:paper.add_lwpolyline([(5,5),(pw-5,5),(pw-5,ph-5),(5,ph-5)],close=True)
    if sheet_meta and not native:
        for (value,size),y in zip(fitted_header(sheet_meta,scale,pw,PT),(ph-14,ph-21,ph-28,ph-35)):
            paper.add_text(value,dxfattribs={'insert':(15,y),'height':size/PT})
    elif not native:
        paper.add_text(f'{disc.upper()} | {level} | 1:{scale}',dxfattribs={'insert':(15,ph-19),'height':5})
        paper.add_text('BORRADOR DOCUMENTAL - REVISION PROFESIONAL',dxfattribs={'insert':(15,ph-28),'height':3})
    if not native:paper.add_text(f'IFC existente / Modelo en metros / Papel {paper_size} mm',dxfattribs={'insert':(15,12),'height':3})
    cx=(extent[0]+extent[2])/2;cy=(extent[1]+extent[3])/2
    vp=paper.add_viewport(center=((rect[0]+rect[2])/2,(rect[1]+rect[3])/2),size=(vw,vh),view_center_point=(cx,cy),view_height=vh*scale/1000)
    vp.dxf.flags |= 16384 # lock zoom in viewport
    out=io.StringIO();doc.write(out)
    data=out.getvalue().encode('utf-8')
    check=ezdxf.read(io.StringIO(data.decode()))
    assert len(check.modelspace().query('LINE'))==sum(len(e['segments']) for e in elements) and check.units==6
    assert len(check.modelspace())==sum(len(e['segments']) for e in elements)+2*len(labels)+sum(len(r['primitives']) for r in operations)
    assert sum(e.has_xdata('ARQUITECT_DRAFT') for e in check.modelspace())==sum(len(r['primitives']) for r in operations)
    assert any(math.isclose(v.dxf.view_height,vh*scale/1000) for v in check.layouts.get('LAMINA').query('VIEWPORT'))
    return data

def generate_pdf(elements,extent,level,disc,scale,z,bottom,top,paper_size='A3',labels=(),overlay=None,operations=(),sheet_meta=None,native=None,*,exact_native_vectors=False):
    pw,ph=PAPERS[paper_size];vw,vh=pw-30,ph-72
    rect=native['content_signature_component']['viewport_rect_mm'] if native else [15,30,pw-15,ph-42]
    vw,vh=rect[2]-rect[0],rect[3]-rect[1]
    PAGE_W,PAGE_H=pw*PT,ph*PT
    minx,miny,maxx,maxy=extent; factor=1000*PT/scale
    left=rect[0]*PT;top_y=(ph-rect[3])*PT
    if (maxx-minx)*factor>vw*PT or (maxy-miny)*factor>vh*PT:
        raise ValueError('Geometría no cabe en el papel a la escala declarada. Elige una escala más pequeña o limita el modelo.')
    offset_x=left+(vw*PT-(maxx-minx)*factor)/2
    offset_y=top_y+(vh*PT-(maxy-miny)*factor)/2
    def point(xy):return (offset_x+(xy[0]-minx)*factor,offset_y+(maxy-xy[1])*factor)
    with fitz.open() as doc:
        page=doc.new_page(width=PAGE_W,height=PAGE_H)
        if native:
            from app.core.office_sheet_composition import draw_template_pdf
            draw_template_pdf(page,native,PT)
        else:
            page.draw_rect(fitz.Rect(5*PT,5*PT,PAGE_W-5*PT,PAGE_H-5*PT),color=(.25,.25,.25),width=.6)
            page.draw_line((5*PT,37*PT),(PAGE_W-5*PT,37*PT),color=(.25,.25,.25),width=.4)
            page.draw_line((5*PT,(ph-24)*PT),(PAGE_W-5*PT,(ph-24)*PT),color=(.25,.25,.25),width=.4)
            if sheet_meta:
                for (value,size),y in zip(fitted_header(sheet_meta,scale,pw,PT),(13,20,27,34)):
                    page.insert_text((left,y*PT),value,fontsize=size)
            else:
                page.insert_text((left,16*PT),f'{disc.upper()}  |  {level}  |  1:{scale}',fontsize=15)
                page.insert_text((left,24*PT),f'BORRADOR DOCUMENTAL - corte arquitectura {z:g} m / banda {bottom:g} a {top:g} m',fontsize=9)
                page.insert_text((left,31*PT),'Geometria IFC existente. Sin diseno, verificacion de interferencias ni aprobacion profesional.',fontsize=9)
        for discipline in sorted({e['discipline'] for e in elements} if not exact_native_vectors else set()):
            shape=page.new_shape()
            for e in elements:
                if e['discipline']!=discipline:continue
                for a,b in e['segments']:shape.draw_line(point(a),point(b))
            shape.finish(closePath=False,color=PDF_COLORS[discipline],width=.7 if discipline=='arquitectura' else .85)
            shape.commit()
        if exact_native_vectors:
            if not native or overlay is not None or operations:raise ValueError('Vectores exactos solo para emisión IFC nativa directa.')
            from app.core.native_pdf_vectors import append_explicit_lines
            append_explicit_lines(doc,page,elements,point,PDF_COLORS)
        for room in labels:
            x,y=point(room['anchor_m']);font=room['font_pt']
            for text,dy in [(room['name'],-.25*font),(room['label'],1.05*font)]:
                w=fitz.get_text_length(text,fontname='helv',fontsize=font)
                page.insert_text((x-w/2,y+dy),text,fontsize=font,color=(.12,.12,.12))
        if operations:
            from app.core.draft_contract import draw_draft_records
            draw_draft_records(page,point,overlay,operations,factor)
        if not native:
            # Compact legend separate from drawing region.
            for i,discipline in enumerate(sorted({e['discipline'] for e in elements}|{r['discipline'] for r in operations})):
                x=(105+i*65)*PT; y=(ph-17)*PT
                page.draw_line((x,y),(x+12*PT,y),color=PDF_COLORS[discipline],width=1.4)
                page.insert_text((x+15*PT,y+2),discipline,fontsize=8)
            y=(ph-15)*PT
            page.draw_line((left,y),(left+factor,y),color=(0,0,0),width=1)
            page.insert_text((left,y+10),'1 m a escala nominal - imprimir 100%',fontsize=8)
            page.insert_text((PAGE_W-155*PT,y+10),'DXF: metros / coordenadas del proyecto',fontsize=8)
        return doc.tobytes()

def model_geometry_config(levels,disc,room_tags=True):
    mode='section' if disc in ('arquitectura','estructura') else 'projection'
    views=[{'mode':mode,'z':level['section_z'],'bottom':level['band_bottom'],'top':level['band_top']} for level in levels]
    return {'views':views,'include_rooms':disc=='arquitectura' and room_tags is True}


def compile_plans(files,config,overlay_spec=None,confirmed_overlay_sha256=None,*,preview_only=False,only_sheets=None,geometry_cache=None,native_template_blob=None,_native_reissue_token=None):
    mapping=validate(files,config)
    levels=levels_from_config(config)
    profile=config.get('sheet_profile');sheet_meta_by_id=validate_profile(profile,{l['level'] for l in levels},DISCIPLINES)
    native_spec=config.get('native_titleblock')
    native_validated=None
    if 'native_titleblock' in config or native_template_blob is not None:
        if profile is None or ((preview_only or only_sheets is not None) and _native_reissue_token is not _NATIVE_REISSUE_TOKEN):
            raise ValueError('Viñeta nativa requiere registro de oficina y generación completa inicial; no reemisión.')
        from app.core.office_sheet_composition import prepare_compiler_template
        native_validated=prepare_compiler_template(native_template_blob,native_spec,PAPERS[config.get('paper','A3')])
        if native_validated[1]["template"]["schema"]=="office-native-titleblock-combined/v1" and config.get("paper")!=native_validated[1]["template"]["declared_paper"]:
            raise ValueError("Papelería combinada requiere formato de papel explícito igual a plantilla.")
    overlay=None
    if overlay_spec is not None:
        if native_validated and native_validated[1]["template"]["schema"]=="office-native-titleblock-combined/v1":
            raise ValueError("Papelería combinada sólo en compilador IFC nativo directo sin overlay.")
        from app.core.draft_contract import spec_to_ir
        overlay=spec_to_ir(overlay_spec,require_architecture=False)
        actual={name:sha(blob) for name,blob in files}
        if any(actual.get(name)!=digest for name,digest in overlay['source_bindings'].items()):
            raise ValueError('Contrato anclado a una versión IFC distinta o fuente faltante.')
        if overlay['spec_sha256']!=confirmed_overlay_sha256 or overlay['scale']!=config['scale'] or overlay['paper']!=config.get('paper','A3') or set(overlay['levels'])!={l['level'] for l in levels}:
            raise ValueError('Confirma el contrato; sus niveles, escala y papel deben coincidir exactamente con el proyecto IFC.')
    batches=[{'reports':[],'by_disc':{},'labels':[]} for _ in levels]
    # Reuse the caller's request-local cache (including preview → export).
    if geometry_cache is None:geometry_cache={}
    geometry_configs=[model_geometry_config(levels,mapping[name],config.get('room_tags',True)) for name,_ in files]
    prefetch_views(geometry,[(data,cfg) for (_,data),cfg in zip(files,geometry_configs)],geometry_cache)
    for (name,data),geometry_config in zip(files,geometry_configs):
        disc=mapping[name]
        mode=geometry_config['views'][0]['mode']
        digest=sha(data)
        models=cached_views(geometry,data,geometry_config,geometry_cache)
        for model,batch in zip(models,batches):
            elements=[{**e,'discipline':disc,'source_sha256':digest} for e in model['elements']]
            batch['by_disc'][disc]=elements
            room_labels,room_omissions=place_room_labels([{**r,'source_sha256':digest} for r in model['rooms']],config['scale'])
            if disc=='arquitectura':batch['labels']=room_labels
            batch['reports'].append({'file':name,'sha256':digest,'discipline':disc,'mode':mode,'schema':model['schema'],'input_elements':model['input_elements'],
                            'included_elements':len(elements),'triangles':model['triangles'],'segments':model['segments'],'omitted':model['omitted'],
                            'extent_m':bounds(elements),'input_rooms':model['input_rooms'],'room_labels':room_labels,'room_omissions':model['room_omissions']+room_omissions,'provenance':[{'guid':e['guid'],'step_id':e['step_id'],'type':e['type'],'segments':len(e['segments']),'coplanar_faces_skipped':e['coplanar_faces_skipped']} for e in elements]})
    all_sheets=[];files_out=[];level_reports=[];total=0
    for i,(level,batch) in enumerate(zip(levels,batches),1):
        by_disc=batch['by_disc'];reports=batch['reports'];warnings=[]
        base=by_disc['arquitectura']
        if not base:
            if len(levels)==1:raise ValueError('La arquitectura no produjo secciones al nivel declarado.')
            level_reports.append({'level':level,'source_models':reports,'sheets':[],'extent_m':None,'warnings':[{'reason':'architecture_no_section'}]})
            continue
        base_bounds=bounds(base);all_elements=[]
        for disc,els in by_disc.items():
            if disc!='arquitectura' and not overlaps(bounds(els),base_bounds):
                warnings.append({'discipline':disc,'reason':'empty_or_disjoint_extent_no_overlay'})
                continue
            all_elements.extend(els)
        extent=bounds(all_elements)
        level_ops=[r for r in overlay['operations'] if r['level']==level['level']] if overlay else []
        if level_ops:
            from app.core.draft_contract import extent as draft_extent
            ob=draft_extent(level_ops,overlay['library'],overlay['scale'])
            if not overlaps(ob,base_bounds):raise ValueError('El contrato documental no coincide con la extensión IFC del nivel. Revisa coordenadas.')
            extent=[min(extent[0],ob[0]),min(extent[1],ob[1]),max(extent[2],ob[2]),max(extent[3],ob[3])]
        placed=[]
        for room in batch['labels']:
            x0,y0,x1,y1=room['box_m']
            if extent[0]<=x0 and extent[1]<=y0 and x1<=extent[2] and y1<=extent[3]:
                placed.append(room)
            else:
                warnings.append({'reason':'room_label_outside_sheet_geometry','guid':room['guid']})
        sheets=[]
        overlay_disc={r['discipline'] for r in level_ops}
        for disc in sorted(set(by_disc)|overlay_disc,key=lambda d:(d!='arquitectura',d)):
            ops=[r for r in level_ops if r['discipline']=='arquitectura' or r['discipline']==disc]
            own=by_disc.get(disc,[])
            has_model=overlaps(bounds(own),base_bounds)
            if disc!='arquitectura' and not has_model and disc not in overlay_disc:continue
            elements=base if disc=='arquitectura' else base+(own if has_model else [])
            total+=sum(len(e['segments']) for e in elements)
            if total>250_000:raise ValueError('Paquete supera 250000 segmentos de salida; divide los niveles.')
            prefix='planos' if len(levels)==1 else f'planos/nivel-{i:02}'
            paper=config.get('paper','A3');pw,ph=PAPERS[paper]
            sheet_meta=sheet_meta_by_id.get((level['level'],disc))
            if profile is not None and not sheet_meta:raise ValueError(f'Falta registro de lámina para {level["level"]} / {disc}.')
            native=None
            if native_validated:
                from app.core.office_sheet_composition import compiler_sheet
                native=compiler_sheet(native_spec,native_validated,sheet_meta,config['scale'])
                native['content_signature_component']['view_center_m']=[(extent[0]+extent[2])/2,(extent[1]+extent[3])/2]
                rect=native['content_signature_component']['viewport_rect_mm']
                vw,vh=rect[2]-rect[0],rect[3]-rect[1]
            else:
                vw,vh=pw-30,ph-72
                if sheet_meta:fitted_header(sheet_meta,config['scale'],pw,PT)
            if (extent[2]-extent[0])*1000/config['scale']>(vw-1 if native else vw) or (extent[3]-extent[1])*1000/config['scale']>(vh-1 if native else vh):
                raise ValueError('Geometría no cabe en el viewport a la escala declarada.')
            signature_payload={'schema':'ifc-document-sheet/v1','level':level,'discipline':disc,'paper':paper,'scale':config['scale'],'extent':extent,'path_prefix':prefix,
                'elements':[{k:e[k] for k in ('discipline','type','guid','segments')} for e in elements],
                'labels':[{k:v for k,v in r.items() if k not in ('source_sha256','step_id')} for r in placed],
                'operations':ops,'symbols':{p['name']:overlay['library'][p['name']] for r in ops for p in r['primitives'] if p['kind']=='symbol'}}
            if sheet_meta:signature_payload['sheet_metadata']=sheet_meta
            if native:signature_payload['native_titleblock']=native['content_signature_component']
            signature=proposal_id(signature_payload)
            native_model_sha256=None
            if native and overlay is None:
                from app.core.native_model_evidence import expected_model_sha256
                native_model_sha256=expected_model_sha256(elements,placed)
            paths={};native_audit=None;pdf_emission=None
            if not preview_only and (only_sheets is None or (level['level'],disc) in only_sheets):
                dxf=generate_dxf(elements,extent,level['level'],disc,config['scale'],paper,placed,overlay,ops,sheet_meta,native)
                if native:
                    from app.core.office_sheet_composition import compose_generated_dxf
                    dxf,native_audit=compose_generated_dxf(dxf,native)
                exact_native=bool(native and overlay is None)
                pdf=generate_pdf(elements,extent,level['level'],disc,config['scale'],level['section_z'],level['band_bottom'],level['band_top'],paper,placed,overlay,ops,sheet_meta,native,exact_native_vectors=exact_native)
                if exact_native:
                    from app.core.native_pdf_vectors import verify
                    from app.core.cad_base import read_document
                    pdf_emission=verify(pdf,read_document(dxf),native['content_signature_component'],PAPERS[paper])
                    if native["preview"]["template"]["schema"]=="office-native-titleblock-combined/v1":
                        from app.core.native_first_source_evidence import assert_pdf_stationery
                        assert_pdf_stationery(pdf,{"level":level,"extent_m":extent,"warnings":warnings,"source_models":reports},
                                              {"discipline":disc,"sheet_metadata":sheet_meta,"segments":sum(len(e["segments"]) for e in elements)},native,config)

                paths={f'{prefix}/{disc}.dxf':dxf,f'{prefix}/{disc}.pdf':pdf}
                files_out.extend(paths.items())
            sheets.append({'level':level['level'],'discipline':disc,'content_sha256':signature,'file_prefix':prefix,'files':{k:sha(v) for k,v in paths.items()},'segments':sum(len(e['segments']) for e in elements),'element_count':len(elements),'room_labels':len(placed),'overlay_operation_ids':[r['id'] for r in ops],**({'sheet_metadata':sheet_meta} if sheet_meta else {}),**({'native_titleblock':native_audit or {'content_signature_component':native['content_signature_component']}} if native else {}),**({'native_model_sha256':native_model_sha256} if native_model_sha256 else {}),**({'native_pdf_emission':pdf_emission} if pdf_emission else {})})
        all_sheets.extend(sheets)
        level_reports.append({'level':level,'source_models':reports,'sheets':sheets,'extent_m':extent,'warnings':warnings})
    if not all_sheets:raise ValueError('No se generaron secciones de arquitectura en los niveles declarados.')
    record={'status':'documentary_draft_review_required','config':config,'levels':level_reports,'sheets':all_sheets,'limitations':[
            'Solo intersección geométrica con un plano horizontal y siluetas proyectadas dentro de una banda vertical. No simbología técnica, detalles ocultos, centros de tubería, cotas ni diseño de instalaciones.',
            'Coordenadas de proyecto IFC en metros, no georreferenciación ni prueba de alineación. Confirmación de coordenadas por usuario; solapamiento de extensiones no garantiza registro.',
            'Etiquetas IfcSpace con Name/LongName explícitos y polígono de corte cerrado; se omiten si no caben o se solapan. No evalúa áreas oficiales ni verifica interferencias de etiquetas con otras entidades.',
            'Mallas y curvas aproximadas, elementos omitidos enumerados. No se afirma cobertura completa ni conformidad normativa.',
            'PDF A3/A2/A1 a escala nominal al imprimir 100%; DXF editable en modelspace y layout de papel nominal; no DWG nativo ni impresión CAD verificada. Revisión profesional obligatoria antes de usar o emitir.']}
    if native_validated:
        record['limitations'].append('Viñeta nativa: reconstrucción de subset autorizado, PDF vector con sustitución Helvetica y arcos aproximados; no equivalencia visual/CTB CAD ni reemisión sin fuente confirmada. La plantilla original no se guarda en el paquete.')
    if native_validated and overlay is None and not preview_only:
        from app.core.native_pdf_vectors import V2
        record['native_pdf_emission_policy']=V2
        record['limitations'].append('PDF IFC nativo directo v2: extremos y multiplicidad de trazos de modelo DXF re-leídos a tolerancia de papel; no equivalencia de píxeles, CTB ni aprobación. Las copias históricas pueden conservar PDF legado expresamente no verificado.')
    if profile is not None:
        used={(s['level'],s['discipline']) for s in all_sheets}
        record['sheet_profile_sha256']=proposal_id(profile)
        record['unused_sheet_register']=[v for k,v in sheet_meta_by_id.items() if k not in used]
    if overlay:
        record['overlay_spec_sha256']=overlay['spec_sha256']
        record['overlay_operations']=[{k:r[k] for k in ('id','level','discipline','kind','source_ref','operation_sha256')} for r in overlay['operations']]
        record['limitations'].append('Operaciones del contrato son geometría documental separada, sin edición IFC ni comprobación automática de conexión, colisión o registro.')
    if len(levels)==1:
        record.update({k:level_reports[0][k] for k in ('source_models','extent_m','warnings')})
    if preview_only:return record
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for path,data in files_out:z.writestr(path,data)
        z.writestr('manifest.json',json.dumps(record,ensure_ascii=False,indent=2))
        if profile is not None:
            default_origin={'revision':overlay['revision'],'source_sha256':next(iter(overlay['source_bindings'].values())) if len(overlay['source_bindings'])==1 else ''} if overlay else None
            z.writestr('sheet-register.csv',csv_register(all_sheets,default_origin))
        if overlay:z.writestr('overlay-contract.json',json.dumps(overlay_spec,ensure_ascii=False,indent=2))
    return out.getvalue()
