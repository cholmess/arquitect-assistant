"""A permit file from the model to the answer of an acta: sheets, documents, review and edits."""
import io
import json
import re
import zipfile

from app.core import permit_acta, permit_documents
from app.core.drawing_set import DETAILS, MAX_FILE, compile_set, validate_options
from app.core.ifc_runtime import IFCWorkerError, run_json_worker
from app.core.permit_review import review

GUID = re.compile(r'[0-9A-Za-z_$]{22}')
SHAPES = {'add_window': {'room', 'wall'}, 'remove_window': {'window'}, 'rename_room': {'room', 'name'}}


def worker(config, blob):
    if not blob or len(blob) > MAX_FILE:
        raise ValueError('El IFC está vacío o supera 16 MB.')
    try:
        result = run_json_worker('permit', json.dumps(config).encode() + b'\n' + blob)
    except IFCWorkerError as exc:
        raise ValueError('El modelo tarda demasiado o supera la memoria disponible. Exporta sólo arquitectura, con menos detalle.') from exc
    if 'error' in result:
        raise ValueError(result['error'])
    return result


def sheets_of(manifest):
    return [{'code': s['code'], 'title': s['title'], 'drawings': s['drawings'], 'sha': manifest['files'][s['preview']]} for s in manifest['sheets']]


def listed(rows):
    """Sheets of every set, only as the listing names them."""
    short = lambda v, n: isinstance(v, str) and 0 < len(v) <= n
    if not isinstance(rows, list) or not 1 <= len(rows) <= 200 or any(
            not isinstance(r, dict) or not short(r.get('code'), 20) or not short(r.get('title'), 200) or not isinstance(r.get('drawings'), list)
            or len(r['drawings']) > 20 or not all(short(d, 200) for d in r['drawings']) for r in rows):
        raise ValueError('Las láminas del listado no son válidas.')
    return rows


def listing(data):
    """The same listing with the sheets of every set, once they are all drawn."""
    details = {k: data['details'].get(k, '') for k in ('project', *DETAILS)}
    if any(not isinstance(v, str) or len(v) > 200 for v in details.values()):
        raise ValueError('Los datos del expediente no son válidos.')
    return permit_documents.listing(listed(data['sheets']), details)


def build(name, blob, raw):
    """The architecture set with its review and the documents that go with it."""
    options = validate_options(raw)
    package = compile_set(name, blob, raw)
    facts = worker({}, blob)
    source = zipfile.ZipFile(io.BytesIO(package))
    manifest = json.loads(source.read('manifest.json'))
    found = review(manifest, facts, options)
    details = {'project': manifest['project'], **{k: options[k] for k in DETAILS}}
    extra = {
        'documentos/listado-de-documentos-y-planos.docx': permit_documents.listing(manifest['sheets'], details),
        'documentos/declaracion-del-propietario-borrador.docx': permit_documents.declaration(details),
        'documentos/especificaciones-tecnicas-borrador.docx': permit_documents.specifications(facts, details),
        'documentos/cuadro-normativo.docx': permit_documents.norms_table(found, details),
        'revision.json': json.dumps({**found, 'sheets': sheets_of(manifest)}, ensure_ascii=False, indent=2).encode()}
    out = io.BytesIO(package)
    with zipfile.ZipFile(out, 'a', zipfile.ZIP_DEFLATED) as z:
        for path, data in extra.items():
            z.writestr(path, data)
    return out.getvalue()


def correct(blob, edits):
    """Apply approved edits to the model; the worker recomputes each one from it."""
    if not isinstance(edits, list) or not 1 <= len(edits) <= 60:
        raise ValueError('No hay correcciones que aplicar.')
    clean = []
    for edit in edits:
        keys = SHAPES.get(edit.get('op')) if isinstance(edit, dict) else None
        if not keys or set(edit) != {'op', *keys} or any(not isinstance(edit[k], str) or k != 'name' and not GUID.fullmatch(edit[k]) for k in keys):
            raise ValueError('Una corrección no es válida.')
        if 'name' in keys:
            edit = {**edit, 'name': ' '.join(''.join(c for c in edit['name'] if c.isprintable()).split())}
            if not 2 <= len(edit['name']) <= 60:
                raise ValueError('El nombre de un recinto debe tener entre 2 y 60 letras.')
        clean.append(edit)
    return worker({'edits': clean}, blob)


def respond(data):
    """Answers, and the letter that carries them."""
    items = data['items']
    if not isinstance(items, list) or not 1 <= len(items) <= permit_acta.MAX_ITEMS or any(i['action'] not in permit_acta.ACTIONS or len(i['text']) > permit_acta.MAX_ITEM or len(i.get('reply') or '') > 4000 for i in items):
        raise ValueError('Revisa las respuestas del acta.')
    rows, changed = permit_acta.answers(items, data['before'], data['after'])
    return {'rows': rows, 'changed': changed, 'deadline': permit_acta.deadline(data['acta'].get('date')), 'docx': permit_documents.response(data['acta'], rows, changed, data['details'])}
