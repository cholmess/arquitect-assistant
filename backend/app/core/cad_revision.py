"""Bounded, byte-preserving DXF documentation edits. No engineering decisions."""
import hashlib
import io
import json
import re
import zipfile

import ezdxf

MAX_FILES = 12
MAX_BYTES = 15 * 1024 * 1024
MAX_CHANGES = 100
MAX_PAIRS = 400_000
TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
PLAIN = re.compile(r"[\w .,'()/-]{1,80}\Z", re.UNICODE)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate_manifest(config):
    if not isinstance(config, dict):
        raise ValueError("Manifiesto inválido.")
    block, id_tag, label_tag = (config.get(k) for k in ('block', 'id_tag', 'label_tag'))
    if not all(isinstance(x, str) and TOKEN.fullmatch(x) for x in (block,id_tag,label_tag)) or id_tag.upper() == label_tag.upper():
        raise ValueError("Declara bloque, atributo de ID y atributo editable distintos.")
    changes = config.get('changes')
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        raise ValueError("Declara entre 1 y 100 cambios.")
    seen = set()
    for c in changes:
        if not isinstance(c, dict) or set(c) != {'id','before','after'}:
            raise ValueError("Cada cambio requiere ID, texto anterior y texto nuevo.")
        if (not isinstance(c['id'],str) or not TOKEN.fullmatch(c['id']) or c['id'] in seen
                or not all(isinstance(c[k],str) and PLAIN.fullmatch(c[k]) and c[k].strip()==c[k] for k in ('before','after'))
                or c['before']==c['after']):
            raise ValueError("ID repetido, texto no simple o cambio inválido.")
        seen.add(c['id'])
    return block.upper(), id_tag.upper(), label_tag.upper(), changes


def parse(data):
    # Restrict format to UTF-8 ASCII DXF R2007+ and strict group-code pairs.
    if not data or len(data)>MAX_BYTES or b'\x00' in data:
        raise ValueError("DXF binario, vacío o demasiado grande.")
    try:
        raw = data.decode('utf-8')
        # Preserve exact LF/CRLF lines for surgical writes; Python's
        # splitlines also recognizes bare CR and Unicode separators, none
        # of which is a supported DXF record delimiter.
        chunks = raw.split("\n")
        lines = [x+"\n" for x in chunks[:-1]] + ([chunks[-1]] if chunks[-1] else [])
        if (raw.splitlines(keepends=True)!=lines or any("\r" in (x[:-2] if x.endswith("\r\n") else x) for x in lines)
                or len(lines)%2 or len(lines)//2 > MAX_PAIRS or ''.join(lines)!=raw):
            raise ValueError("DXF fuera del límite de pares de datos.")
        pairs = [(int(lines[i].strip()),lines[i+1].rstrip('\r\n')) for i in range(0,len(lines),2)]
        if pairs[-1] != (0, 'EOF'):
            raise ValueError("DXF incompleto.")
        doc=ezdxf.read(io.StringIO(raw,newline=None))
        if doc.dxfversion not in {'AC1021','AC1024','AC1027','AC1032'}:
            raise ValueError("Se requiere DXF de texto R2007 a R2018.")
        # Refuse repairs: the application never repairs or silently normalizes drawings.
        audit=doc.audit()
        if audit.errors or audit.fixes:
            raise ValueError("DXF requiere reparación; no se modificará.")
    except (UnicodeError, ValueError, IndexError, ezdxf.DXFError) as exc:
        raise ValueError("DXF de texto UTF-8 inválido, no compatible o requiere reparación.") from exc
    return doc, lines, pairs


def attrib_offsets(pairs):
    """Find raw ATTRIB records by handle, keeping only a unique group 1."""
    by_handle={}
    start=0
    while start<len(pairs):
        end=start+1
        while end<len(pairs) and pairs[end][0]!=0:
            end+=1
        if pairs[start]==(0,'ATTRIB'):
            handles=[v.strip().upper() for k,v in pairs[start+1:end] if k==5]
            values=[i for i in range(start+1,end) if pairs[i][0]==1]
            if len(handles)==1:
                handle=handles[0]
                if handle in by_handle:
                    by_handle[handle]=None
                else:
                    by_handle[handle]=values[0] if len(values)==1 else None
        start=end
    return by_handle


def proposal_id(payload):
    return sha(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())


def scan(files, config):
    block,id_tag,label_tag,changes=validate_manifest(config)
    if not 1<=len(files)<=MAX_FILES or sum(len(data) for _,data in files)>MAX_BYTES:
        raise ValueError("Máximo 12 DXF y 15 MB totales.")
    if len({name.casefold() for name,_ in files})!=len(files):
        raise ValueError("Nombres de archivo repetidos.")
    proposals, blockers, coverage, parsed=[],[],[],{}
    requested = {c['id']:c for c in changes}
    for name,data in files:
        digest=sha(data)
        try:
            doc,lines,pairs=parse(data)
        except ValueError as exc:
            blockers.append({'file':name,'reason':'unsupported_file','detail':str(exc)})
            continue
        parsed[name]=(data,doc,lines,pairs)
        offsets=attrib_offsets(pairs)
        matches={}
        unkeyed=0
        for entity in doc.modelspace().query('INSERT'):
            if entity.dxf.name.upper()!=block:
                continue
            ids=[a for a in entity.attribs if a.dxf.tag.upper()==id_tag]
            if (len(ids)!=1 or not TOKEN.fullmatch(ids[0].dxf.text or '')
                    or ids[0].has_embedded_mtext_entity or ids[0].has_extension_dict):
                unkeyed+=1
                for a in ids:
                    if a.dxf.text in requested:
                        matches.setdefault(a.dxf.text,[]).append((entity,None,'ambiguous_id'))
                continue
            key=ids[0].dxf.text
            if key not in requested:
                continue
            labels=[a for a in entity.attribs if a.dxf.tag.upper()==label_tag]
            label=labels[0] if len(labels)==1 else None
            matches.setdefault(key,[]).append((entity,label,None))
        # Other layouts/nested inserts are intentionally not editable.
        outside=sum(1 for layout in doc.blocks if layout.name.upper()!='*MODEL_SPACE'
                    for e in layout.query('INSERT') if e.dxf.name.upper()==block)
        coverage.append({'file':name,'sha256':digest,'unkeyed_matching_blocks':unkeyed,
                         'matching_blocks_outside_modelspace':outside})
        for key,c in requested.items():
            found=matches.get(key,[])
            if len(found)!=1:
                blockers.append({'file':name,'id':key,'reason':'not_located' if not found else 'duplicate_id'})
                continue
            entity,attr,reason=found[0]
            definition=doc.blocks.get(entity.dxf.name)
            if (reason or not attr or entity.mcount!=1 or definition is None or definition.block.dxf.flags & (4|8|16|32|64)
                    or entity.dxf.name.startswith('*') or entity.has_extension_dict
                    or definition.block_record.has_extension_dict
                    or attr.has_extension_dict or attr.has_embedded_mtext_entity
                    or attr.is_invisible or attr.dxf.halign in (3,5)):
                blockers.append({'file':name,'id':key,'reason':reason or 'unsupported_attribute'})
                continue
            old=attr.dxf.text
            if old!=c['before']:
                blockers.append({'file':name,'id':key,'reason':'already_current' if old==c['after'] else 'unexpected_value','actual':old})
                continue
            handle=attr.dxf.handle.upper()
            offset=offsets.get(handle)
            if offset is None or pairs[offset]!=(1,old):
                blockers.append({'file':name,'id':key,'reason':'raw_attribute_not_unique'})
                continue
            item={'file':name,'sha256':digest,'id':key,'block':block,'id_tag':id_tag,
                  'label_tag':label_tag,'insert_handle':entity.dxf.handle,'attribute_handle':handle,
                  'before':old,'after':c['after'],'position':list(attr.dxf.insert),'group_index':offset}
            item['proposal_id']=proposal_id(item)
            proposals.append(item)
    return {'status':'review_required','proposals':proposals,'blockers':blockers,'coverage':coverage,
            'limitations':['Solo atributos simples del bloque declarado, ID explícito único por archivo y modelspace.',
                           'No identifica textos libres, referencias externas, bloques anidados ni otros formatos.',
                           'No decide cambios de diseño ni comprueba encaje visual o normativa. Revisar cada copia en CAD.']},parsed


def preview(files, config):
    return scan(files,config)[0]


def apply(files, config):
    report,parsed=scan(files,config)
    return apply_selected(report,parsed,config.get('approved_ids'))


def apply_selected(report,parsed,approvals):
    if not isinstance(approvals,list) or not approvals or not all(isinstance(i,str) for i in approvals) or len(set(approvals))!=len(approvals):
        raise ValueError("Selecciona propuestas individuales sin duplicados.")
    by_id={p['proposal_id']:p for p in report['proposals']}
    if not set(approvals)<=by_id.keys():
        raise ValueError("Propuesta obsoleta o no verificable. Recalcula antes de aplicar.")
    selected=[by_id[i] for i in approvals]
    outputs=[]
    for name in sorted({p['file'] for p in selected}):
        original,_,lines,pairs=parsed[name]
        updated=list(lines)
        chosen=[p for p in selected if p['file']==name]
        for p in chosen:
            index=p['group_index']*2+1
            raw=lines[index]
            ending=raw[len(raw.rstrip('\r\n')):]
            updated[index]=p['after']+ending
        data=''.join(updated).encode('utf-8')
        doc,newlines,newpairs=parse(data)
        # Verify exact group-pair diff and the semantic entity value after reopening.
        expected={p['group_index']:p for p in chosen}
        if len(pairs)!=len(newpairs) or any(
            new!=(1,expected[i]['after']) if i in expected else new!=old
            for i,(old,new) in enumerate(zip(pairs,newpairs))
        ):
            raise ValueError("La verificación de integridad de pares DXF falló.")
        for p in chosen:
            entity=doc.entitydb.get(p['attribute_handle'])
            if not entity or entity.dxftype()!='ATTRIB' or entity.dxf.text!=p['after']:
                raise ValueError("La relectura no confirma el atributo editado.")
        outputs.append((name,data,{'source_file':name,'source_sha256':sha(original),
                                   'output_sha256':sha(data),'applied_proposals':chosen}))
    report['applied_ids']=approvals
    report['outputs']=[meta for _,_,meta in outputs]
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
        for i,(name,data,meta) in enumerate(outputs,1):
            meta['copy_path']=f'copies/{i:02d}.dxf'
            z.writestr(meta['copy_path'],data)
        z.writestr('review.json',json.dumps(report,indent=2,ensure_ascii=False))
    return buffer.getvalue()
