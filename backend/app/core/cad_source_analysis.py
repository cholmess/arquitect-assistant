"""Narrow, explicit original-source analysis, not repair or CAD certification."""
import math
from collections import Counter
from app.core.cad_base import parse_document, fingerprints, valid_cad_name
from app.core.cad_normalization import raw_objects, MAX_FIXES, DICT_FIX, BUFFER_FIX
from app.core.cad_revision import sha, proposal_id
from ezdxf.lldxf.tagwriter import TagCollector

MAX_REFERENCES = 2000

def _tags(entity, version):
    c = TagCollector(dxfversion=version, optional=False)
    entity.export_dxf(c)
    return [(t.code, repr(t.value)) for t in c.tags]

def _state(doc):
    # Layout names alone miss changed block records or layout properties.
    origin = tuple(doc.header.get('$INSBASE', (0., 0., 0.)))
    if len(origin) != 3 or not all(math.isfinite(v) and abs(v) <= 1e9 for v in origin):
        raise ValueError('Punto base de fuente no compatible.')
    return {
        'graphics': fingerprints(doc),
        'layouts': [(l.name, _tags(l.dxf_layout, doc.dxfversion)) for l in doc.layouts],
        'blocks': [(b.name, _tags(b.block_record, doc.dxfversion)) for b in doc.blocks],
        'layers': [_tags(l, doc.dxfversion) for l in doc.layers],
        'units': doc.units, 'version': doc.dxfversion, 'insbase': origin,
    }

def _inspect(name, blob):
    if not valid_cad_name(name):
        raise ValueError('Nombre DXF inválido.')
    doc = parse_document(blob)
    before = _state(doc)
    audit = doc.audit()
    if audit.errors or len(audit.fixes) > MAX_FIXES:
        raise ValueError('Errores de auditoría o demasiadas correcciones; revisión CAD nativa necesaria.')
    if _state(doc) != before:
        raise ValueError('Auditoría modificaría gráficos, layouts, capas, unidades o punto base; análisis bloqueado.')
    warnings = []
    refs = []
    if audit.fixes:
        _, pairs, records = raw_objects(blob)
        removed = set()
        buffers = set()
        for fix in audit.fixes:
            if int(fix.code) != 202:
                raise ValueError('Corrección no soportada para análisis de fuente original.')
            m = DICT_FIX.fullmatch(fix.message)
            if m:
                key, handle = m.groups()
                slot = records.get(handle.upper().encode('ascii'))
                if slot is None:
                    raise ValueError('Diccionario no localizable en OBJECTS.')
                i, j = slot
                encoded = key.encode(doc.output_encoding)
                hits = [x for x in range(i+1, j-1) if pairs[x] == (3, encoded) and pairs[x+1][0] in (350, 360)]
                if pairs[i] != (0,b'DICTIONARY') or len(hits) != 1:
                    raise ValueError('Clave de diccionario no localizable de forma unívoca.')
                indices = {hits[0], hits[0]+1}
                warnings.append({'kind':'invalid_dictionary_key','handle':handle,'key':key,'target':pairs[hits[0]+1][1].decode('ascii','replace')})
            else:
                m = BUFFER_FIX.fullmatch(fix.message)
                if not m:
                    raise ValueError('Corrección no soportada para análisis de fuente original.')
                handle = m.group(1).upper().encode('ascii')
                slot = records.get(handle)
                if slot is None:
                    raise ValueError('IDBUFFER no localizable en OBJECTS.')
                i,j = slot
                owners = [v.strip() for k,v in pairs[i+1:j] if k == 330]
                if pairs[i] != (0,b'IDBUFFER') or not owners or owners[0] != b'0':
                    raise ValueError('Propietario de IDBUFFER no verificable.')
                indices = set(range(i,j))
                buffers.add(handle)
                warnings.append({'kind':'invalid_owner_idbuffer','handle':handle.decode('ascii')})
            if removed & indices:
                raise ValueError('Correcciones ambiguas o superpuestas.')
            removed.update(indices)
        section = kind = handle = b''
        for i,(code,value) in enumerate(pairs):
            if code == 0:
                kind,handle = value,b''
            if code == 2 and kind == b'SECTION':
                section = value
            if code == 5:
                handle = value
            if i in removed or not (320<=code<=369 or 390<=code<=399 or code in (480,481,1005)) or value.strip().upper() not in buffers:
                continue
            # Only this precise index reference has been encountered in the
            # licensed sample. Any other dependency may affect anchor meaning.
            slot = records.get(handle.strip().upper())
            if section != b'OBJECTS' or kind != b'LAYER_INDEX' or code != 360 or slot is None or not slot[0] < i < slot[1]:
                raise ValueError('Referencia a metadatos fuera de índice de capa; análisis bloqueado.')
            refs.append({'kind':'retained_layer_index_reference','section':'OBJECTS','entity_type':'LAYER_INDEX','handle':handle.decode('ascii','replace'),'target':value.strip().decode('ascii'),'group_code':code})
            if len(refs) > MAX_REFERENCES:
                raise ValueError('Demasiadas referencias a metadatos; análisis bloqueado.')
    # Never consume the auditor's mutated document for analysis. Reparse the
    # byte-identical source and verify the relevant graphical state is stable.
    original = parse_document(blob)
    if _state(original) != before:
        raise ValueError('Lectura de fuente no reproducible; análisis bloqueado.')
    layers = Counter((e.dxf.layer,e.dxftype()) for e in original.modelspace() if e.dxftype() in ('TEXT','MTEXT','LINE'))
    report = {
        'schema':'cad-original-analysis/v1','status':'original_source_analysis_review_required',
        'source_file':name,'source_sha256':sha(blob),'source_bytes':len(blob),
        'units':before['units'],'dxf_version':before['version'],'insbase':list(before['insbase']),
        'layouts':[l.name for l in original.layouts],
        'graphical_entities_checked':len(before['graphics']),
        'graphical_fingerprint_sha256':proposal_id(before['graphics']),
        'metadata_warnings':warnings,'reference_warnings':refs,
        'anchor_layers':[{'layer':layer,'entity_type':kind,'count':n} for (layer,kind),n in sorted(layers.items())],
        'limitations':['Solo lectura de posiciones de anotaciones y líneas WCS de fuente original; no reparación ni normalización.',
                       'Advertencias de metadatos y referencias permanecen intactas. No garantiza visualización, compatibilidad CAD, geometría, escala real ni integridad total.',
                       'Sin XREF externos; no se producen copias editadas ni se resuelve un recinto o ubicación de ingeniería. Solo overlay separado tras confirmación adicional.'],
    }
    report['confirmation_sha256'] = proposal_id(report)
    return report, original

def preview(name, blob):
    return _inspect(name, blob)[0]

def read_source(name, blob, certificate):
    if not isinstance(certificate,dict) or set(certificate) != {'source_sha256','confirmation_sha256','confirm_analysis_only'} or certificate['confirm_analysis_only'] is not True or certificate['source_sha256'] != sha(blob):
        raise ValueError('Confirma explícitamente el análisis de la fuente exacta sin reparación.')
    p, original = _inspect(name,blob)
    if certificate['confirmation_sha256'] != p['confirmation_sha256']:
        raise ValueError('Confirmación de análisis de fuente obsoleta.')
    return original,p
