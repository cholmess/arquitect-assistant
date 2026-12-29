"""Opt-in, byte-surgical repair for precisely identified orphan DXF OBJECTS metadata.

No graphic entity, table, block, layout, or header bytes are rewritten. Unknown
audit fixes, dangling references, unstable fingerprints, parse errors or timeout
are refused. Original input is always included unchanged in the export.
"""
import io,json,re,zipfile
from app.core.cad_base import parse_document,read_document,fingerprints
from app.core.cad_revision import sha,proposal_id,MAX_PAIRS

MAX_FIXES=200
DICT_FIX=re.compile(r'Removed invalid key (.+) in DICTIONARY\(#([0-9A-Fa-f]+)\)\.\Z')
BUFFER_FIX=re.compile(r'Deleted IDBUFFER\(#([0-9A-Fa-f]+)\) entity with invalid owner handle #0\.\Z')

def raw_objects(blob):
    if b'\x00' in blob:raise ValueError('DXF binario o codificación no compatible.')
    # split ONLY on LF; preserve each pair's exact original bytes, including CRLF.
    raw=blob.split(b'\n')
    lines=[x+b'\n' for x in raw[:-1]]+([raw[-1]] if raw[-1] else [])
    if len(lines)%2 or len(lines)//2>MAX_PAIRS:raise ValueError('Pares DXF fuera de límite.')
    try:pairs=[(int(lines[i].strip()),lines[i+1].rstrip(b'\r\n')) for i in range(0,len(lines),2)]
    except ValueError as exc:raise ValueError('Pares DXF inválidos.') from exc
    if not pairs or pairs[-1]!=(0,b'EOF'):raise ValueError('DXF no termina en EOF.')
    sections=[i+2 for i,p in enumerate(pairs[:-1]) if p==(0,b'SECTION') and pairs[i+1]==(2,b'OBJECTS')]
    if len(sections)!=1:raise ValueError('Sección OBJECTS ausente o ambigua.')
    first=sections[0];end=next((i for i in range(first,len(pairs)) if pairs[i]==(0,b'ENDSEC')),None)
    if end is None or any(p==(0,b'SECTION') for p in pairs[first:end]):raise ValueError('Sección OBJECTS inválida.')
    records={};i=first
    while i<end:
        if pairs[i][0]!=0:raise ValueError('Registro OBJECTS inválido.')
        j=i+1
        while j<end and pairs[j][0]!=0:j+=1
        handles=[v.strip().upper() for k,v in pairs[i+1:j] if k==5]
        if len(handles)==1:
            if handles[0] in records:raise ValueError('Handle de objeto repetido.')
            records[handles[0]]=(i,j)
        i=j
    return lines,pairs,records

def proposal(blob):
    doc=parse_document(blob);before=fingerprints(doc);units=doc.units;layouts=[l.name for l in doc.layouts];version=doc.dxfversion
    audit=doc.audit()
    if audit.errors:raise ValueError('DXF contiene errores de auditoría; requiere revisión nativa.')
    if len(audit.fixes)>MAX_FIXES:raise ValueError('Demasiadas correcciones de auditoría; revisión nativa necesaria.')
    if fingerprints(doc)!=before or [l.name for l in doc.layouts]!=layouts or doc.units!=units:
        raise ValueError('Auditoría modificaría entidades gráficas o layouts; no se autoriza normalización.')
    changes=[];remove=set();deleted_handles=set()
    if audit.fixes:
        lines,pairs,records=raw_objects(blob)
        for fix in audit.fixes:
            if int(fix.code)!=202:raise ValueError('Corrección no soportada; se requiere reparación en CAD nativo.')
            m=DICT_FIX.fullmatch(fix.message)
            if m:
                k,h=m.groups();handle=h.upper().encode('ascii')
                if handle not in records:raise ValueError('No se localizó diccionario exacto en OBJECTS.')
                i,j=records[handle]
                try:key_bytes=k.encode(doc.output_encoding)
                except UnicodeError as exc:raise ValueError('Clave no representable exactamente.') from exc
                if pairs[i]!=(0,b'DICTIONARY'):raise ValueError('Tipo de diccionario no soportado.')
                hits=[x for x in range(i+1,j-1) if pairs[x]==(3,key_bytes) and pairs[x+1][0] in (350,360)]
                if len(hits)!=1:raise ValueError('Clave de objeto no localizable de forma unívoca.')
                indices={hits[0],hits[0]+1}
                change={'kind':'remove_invalid_dictionary_key','handle':h,'key':k,'target':pairs[hits[0]+1][1].decode('ascii','replace')}
            else:
                m=BUFFER_FIX.fullmatch(fix.message)
                if not m:raise ValueError('Corrección no soportada; se requiere reparación en CAD nativo.')
                h=m.group(1);handle=h.upper().encode('ascii')
                if handle not in records:raise ValueError('IDBUFFER no encontrado exactamente.')
                i,j=records[handle]
                owners=[v.strip() for k,v in pairs[i+1:j] if k==330]
                # first 330 is owner; other 330 entries are IDBUFFER payload
                if pairs[i]!=(0,b'IDBUFFER') or not owners or owners[0]!=b'0':
                    raise ValueError('Propietario de IDBUFFER no verificable.')
                indices=set(range(i,j));deleted_handles.add(handle);change={'kind':'remove_orphan_idbuffer','handle':h,'owner':'0'}
            if remove&indices:raise ValueError('Correcciones de objeto superpuestas.')
            remove.update(indices);change['group_pairs_removed']=len(indices);changes.append(change)
        # The ezdxf audit may classify an object as orphaned by owner while
        # another entity still points to it (notably XDATA code 1005). A
        # byte-preserving graphical fingerprint does not prove referenced
        # metadata stays valid. Refuse deletion if any retained DXF handle
        # pointer references the removed object.
        for i,(code,value) in enumerate(pairs):
            if i not in remove and (320<=code<=369 or 390<=code<=399 or code in (480,481,1005)) and value.strip().upper() in deleted_handles:
                raise ValueError('Objeto huérfano todavía referenciado por otro registro DXF; requiere reparación CAD nativa.')
        candidate=b''.join(lines[2*i]+lines[2*i+1] for i in range(len(pairs)) if i not in remove)
    else:candidate=blob
    checked=read_document(candidate);after=fingerprints(checked)
    if after!=before or checked.units!=units or checked.dxfversion!=version or [l.name for l in checked.layouts]!=layouts:
        raise ValueError('Normalización no preserva huellas gráficas/formatos; bloqueada.')
    report={'status':'normalization_review_required' if changes else 'already_strict','source_sha256':sha(blob),'normalized_sha256':sha(candidate),'changes':changes,
            'removed_bytes':len(blob)-len(candidate),'original_graphical_entities_verified':len(before),'graphical_fingerprint_sha256':proposal_id(before),
            'units':units,'dxf_version':version,'layouts':layouts,
            'limitations':['Solo elimina metadatos huérfanos específicamente identificados en OBJECTS, con bytes de entidades gráficas y huellas preservados. No repara geometría u otros objetos.',
                           'Metadatos no gráficos eliminados pueden ser relevantes para software propietario. No garantiza fidelidad visual completa ni compatibilidad CAD nativa; conservar original y revisar copia.']}
    report['confirmation_sha256']=proposal_id(report)
    return report,candidate

def export(blob,confirmed):
    report,candidate=proposal(blob)
    if confirmed!=report['confirmation_sha256']:raise ValueError('La propuesta de normalización cambió; vuelve a confirmar.')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('original/base.dxf',blob);z.writestr('normalizado/base.dxf',candidate)
        z.writestr('normalization-review.json',json.dumps(report,ensure_ascii=False,indent=2))
    return out.getvalue()
