"""Bind selected CAD documentation edits to independently provided PDF reprints.

Evidence only: no release approval, no plot fidelity, no engineering validation.
"""
import io
import json
import re
import zipfile
from collections import defaultdict

import fitz
from app.core.cad_revision import MAX_BYTES, MAX_FILES, TOKEN, PLAIN, parse, proposal_id, sha

MAX_ARCHIVE_BYTES = 18 * 1024 * 1024
MAX_REVIEW_BYTES = 4 * 1024 * 1024
MAX_PDF_BYTES = 50 * 1024 * 1024
MAX_PAGES = 100
MAX_LINES = 100_000
MAX_PROPOSALS = 1200
HEX = re.compile(r'[0-9a-f]{64}\Z')
COPY = re.compile(r'copies/\d{2}\.dxf\Z')


def safe_name(value, suffix):
    return isinstance(value,str) and 0<len(value)<=180 and not any(c in value for c in ('/','\\','\x00','\r','\n')) and value.lower().endswith(suffix)


def inspect_archive(blob):
    if not blob or len(blob)>MAX_ARCHIVE_BYTES:
        raise ValueError("ZIP de revisión vacío o demasiado grande.")
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            members=z.infolist()
            keys=[x.filename for x in members]
            if (len(keys)>MAX_FILES+1 or len(set(keys))!=len(keys) or 'review.json' not in keys
                    or any(k!='review.json' and not COPY.fullmatch(k) for k in keys)
                    or any(m.flag_bits&1 for m in members)
                    or sum(m.file_size for m in members if m.filename!='review.json')>MAX_BYTES
                    or z.getinfo('review.json').file_size>MAX_REVIEW_BYTES):
                raise ValueError("Estructura o tamaño del ZIP de revisión no compatible.")
            report=json.loads(z.read('review.json'))
            outputs=report['outputs']
            applied=report['applied_ids']
            proposals=report['proposals']
            blockers=report['blockers']
            if (not isinstance(outputs,list) or not 1<=len(outputs)<=MAX_FILES
                    or not isinstance(applied,list) or not 1<=len(applied)<=MAX_PROPOSALS
                    or not isinstance(proposals,list) or not 1<=len(proposals)<=MAX_PROPOSALS
                    or not isinstance(blockers,list) or len(blockers)>MAX_PROPOSALS):
                raise ValueError("Registro de edición inválido.")
            def valid_proposal(p):
                return (isinstance(p,dict) and isinstance(p.get('proposal_id'),str)
                        and p['proposal_id']==proposal_id({k:v for k,v in p.items() if k!='proposal_id'})
                        and safe_name(p.get('file'),'.dxf')
                        and isinstance(p.get('sha256'),str) and HEX.fullmatch(p['sha256'])
                        and all(isinstance(p.get(k),str) and TOKEN.fullmatch(p[k]) for k in ('id','block','id_tag','label_tag','insert_handle','attribute_handle'))
                        and all(isinstance(p.get(k),str) and PLAIN.fullmatch(p[k]) and p[k].strip()==p[k] for k in ('before','after'))
                        and p['before']!=p['after'])
            if not all(valid_proposal(p) for p in proposals):
                raise ValueError("Huella de propuesta no coincide.")
            by_id={p['proposal_id']:p for p in proposals}
            if len(by_id)!=len(proposals) or len(set(applied))!=len(applied) or not set(applied)<=by_id.keys():
                raise ValueError("Selección de propuestas inválida.")
            seen_files=set();seen_paths=set();seen_ids=set();verified=[]
            for output in outputs:
                name=output['source_file'];path=output['copy_path'];items=output['applied_proposals']
                if (not safe_name(name,'.dxf') or name.casefold() in seen_files or path in seen_paths or path not in keys
                        or not COPY.fullmatch(path) or not isinstance(items,list) or not items):
                    raise ValueError("Copia declarada inválida.")
                seen_files.add(name.casefold());seen_paths.add(path)
                data=z.read(path)
                if sha(data)!=output['output_sha256']:
                    raise ValueError("Una copia DXF no coincide con su huella.")
                doc,_,_=parse(data)
                groups=defaultdict(list)
                for ins in doc.modelspace().query('INSERT'):
                    groups[ins.dxf.name.upper()].append(ins)
                for p in items:
                    pid=p['proposal_id']
                    if pid not in applied or pid in seen_ids or by_id[pid]!=p or p['file']!=name or p['sha256']!=output['source_sha256']:
                        raise ValueError("Propuesta aplicada no coincide con selección.")
                    seen_ids.add(pid)
                    matches=[]
                    for ins in groups[p['block']]:
                        attrs=[a for a in ins.attribs if a.dxf.tag.upper()==p['id_tag']]
                        if any(a.dxf.text==p['id'] for a in attrs):
                            matches.append((ins,attrs))
                    if len(matches)!=1 or len(matches[0][1])!=1:
                        raise ValueError("ID de recinto no único en la copia.")
                    ins,attrs=matches[0]
                    labels=[a for a in ins.attribs if a.dxf.tag.upper()==p['label_tag']]
                    if (ins.dxf.handle!=p['insert_handle'] or len(labels)!=1 or labels[0].dxf.handle!=p['attribute_handle']
                            or labels[0].dxf.text!=p['after'] or labels[0].is_invisible or labels[0].has_embedded_mtext_entity
                            or labels[0].has_extension_dict or attrs[0].has_embedded_mtext_entity or attrs[0].has_extension_dict):
                        raise ValueError("No se confirma el atributo seleccionado en la copia.")
                verified.append({'source_file':name,'copy_path':path,'output_sha256':sha(data),'applied_proposals':items})
            if seen_paths!=set(keys)-{'review.json'} or seen_ids!=set(applied):
                raise ValueError("Faltan copias o propuestas; el registro no coincide.")
            return {'archive_sha256':sha(blob),'outputs':verified,'unselected_proposals':len(proposals)-len(applied),'reported_blockers':len(blockers)}
    except ValueError:
        raise
    except (KeyError,TypeError,AttributeError,RuntimeError,zipfile.BadZipFile,UnicodeError,OverflowError) as exc:
        raise ValueError("ZIP de revisión inválido.") from exc


def pdf_lines(name,blob,remaining):
    if not blob.startswith(b'%PDF-'):
        raise ValueError("Cabecera PDF inválida.")
    lines=defaultdict(list);count=0;digest=sha(blob);blank=[]
    with fitz.open(stream=blob,filetype='pdf') as pdf:
        if pdf.needs_pass or not 1<=pdf.page_count<=remaining:
            raise ValueError("PDF protegido, vacío o exceso de páginas.")
        for i,page in enumerate(pdf,1):
            n=0
            for block in page.get_text('dict',flags=fitz.TEXTFLAGS_TEXT).get('blocks',[]):
                for line in block.get('lines',[]):
                    text=''.join(s['text'] for s in line['spans']).strip()
                    if not text:continue
                    n+=1;count+=1
                    if count>MAX_LINES:
                        raise ValueError("Límite de líneas PDF excedido.")
                    if len(text)>240:continue
                    normalized=' '.join(text.split())
                    lines[normalized].append({'file':name,'sha256':digest,'page':i,'text':text,'bbox_pt':[round(v,2) for v in line['bbox']]})
            if not n:blank.append(i)
        return lines,pdf.page_count,blank


def verify_reissue(blob,files,mapping):
    inventory=inspect_archive(blob)
    source_names={x['source_file'] for x in inventory['outputs']}
    if (not isinstance(mapping,dict) or not set(mapping)<=source_names
            or not all(safe_name(v,'.pdf') for v in mapping.values()) or len(set(mapping.values()))!=len(mapping)):
        raise ValueError("Elige un PDF distinto por cada copia DXF que quieras vincular.")
    if (not 1<=len(files)<=MAX_FILES or sum(len(data) for _,data in files)>MAX_PDF_BYTES
            or len({n.casefold() for n,_ in files})!=len(files) or not all(safe_name(n,'.pdf') for n,_ in files)
            or set(mapping.values())!={n for n,_ in files}):
        raise ValueError("Los PDF cargados deben coincidir exactamente con los vínculos declarados.")
    index={};pdf_inventory=[];remaining=MAX_PAGES
    for name,data in files:
        lines,pages,blank=pdf_lines(name,data,remaining);remaining-=pages
        index[name]=lines
        pdf_inventory.append({'file':name,'sha256':sha(data),'pages':pages,'pages_without_native_text':blank})
    results=[]
    for output in inventory['outputs']:
        pdf=mapping.get(output['source_file'])
        for p in output['applied_proposals']:
            r={'source_file':output['source_file'],'dxf_sha256':output['output_sha256'],'proposal_id':p['proposal_id'],
               'id':p['id'],'before':p['before'],'after':p['after'],'pdf':pdf,'evidence_new':[],'evidence_old':[]}
            if not pdf:
                r['status']='pdf_not_assigned'
            else:
                # Exact same-line association only, no proximity guessing or OCR.
                def match(label):
                    n=' '.join(label.split())
                    hits=[]
                    for sep in (' ',': ',' - ',' | '):
                        hits.extend(index[pdf].get(p['id']+sep+n,[]))
                    return hits
                new,old=match(p['after']),match(p['before'])
                r['evidence_new']=new[:10];r['evidence_old']=old[:10]
                r['new_count']=len(new);r['old_count']=len(old)
                if len(new)==1 and not old:r['status']='new_pair_found'
                elif new and old:r['status']='mixed_pairs'
                elif len(new)>1 or len(old)>1:r['status']='ambiguous_pairs'
                elif old:r['status']='old_pair_found'
                else:r['status']='pair_not_located'
            results.append(r)
    summary=dict(sorted((s,sum(r['status']==s for r in results)) for s in set(r['status'] for r in results)))
    return {'status':'human_review_required','archive_sha256':inventory['archive_sha256'],'pdfs':pdf_inventory,
            'mapping':mapping,'results':results,'summary':summary,'unselected_proposals':inventory['unselected_proposals'],
            'reported_blockers':inventory['reported_blockers'],'limitations':[
              'Coincidencias exactas de texto nativo en una línea, no prueba de visibilidad, posición, impresión correcta, correspondencia espacial ni ausencia de otros textos obsoletos.',
              'ZIP aportado por el usuario: huellas y atributos coherentes, no autenticación de origen o aprobación. Sin original no se verifica la totalidad de otros cambios.',
              'PDF sin par localizado requiere revisión: puede usar textos separados, geometría de fuente, escaneo u otro formato. No es una falla confirmada.',
              'Los cambios no seleccionados, casos bloqueados y planos sin vínculo requieren revisión. No autoriza emisión ni sustituye CAD o revisión profesional.']}


def package_reissue(blob,files,mapping):
    report=verify_reissue(blob,files,mapping)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('cad/revision.zip',blob)
        for i,(name,data) in enumerate(files,1):
            path=f'pdf/{i:02d}.pdf'
            z.writestr(path,data)
            next(x for x in report['pdfs'] if x['file']==name)['package_path']=path
        z.writestr('reissue-review.json',json.dumps(report,ensure_ascii=False,indent=2))
    return buf.getvalue()
