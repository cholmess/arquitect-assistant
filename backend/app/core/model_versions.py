"""Calls to the isolated process that compares and joins IFC versions."""
import base64
import io
import json
import time
import zipfile

from app.core.ifc_runtime import IFCWorkerError, run_json_worker
from app.core.sheet_print import KIND, fingerprint


class ModelError(ValueError):
    """Message written for the person who uploaded the model."""


class Busy(Exception):
    """The engine is drawing something else."""


def _ask(op, models, worker='model_merge', **extra):
    payload = json.dumps({'op': op, 'models': {k: base64.b64encode(v).decode() for k, v in models.items()}, **extra}).encode()
    for attempt in range(3):
        try:
            answer = run_json_worker(worker, payload)
            break
        except IFCWorkerError as exc:
            raise ModelError('El modelo es demasiado grande o complejo para compararlo.' if exc.reason_code in ('wall_timeout', 'response_too_large') else 'No se pudo leer el modelo IFC.') from exc
        except ValueError as exc:  # No free kernel; each attempt already waits.
            if attempt == 2:
                raise Busy from exc
    if not answer['ok']:
        raise ModelError(answer['error'])
    return answer['result']


def check(blob):
    return _ask('check', {'after': blob})['elements']


def compare(before, after):
    return _ask('compare', {'before': before, 'after': after})


def plan(before, after):
    """What was there, what is new and what stayed, drawn for every storey."""
    return _ask('plan', {'before': before, 'after': after}, 'change_plan')


def quantities(blob):
    """Kind, unit and measure of every element, by GlobalId."""
    return _ask('quantities', {'model': blob}, 'quantities')


def merge(base, proposed, current, choices=None, write=False):
    return _ask('merge', {'base': base, 'proposed': proposed, 'current': current}, choices=choices or {}, write=write)


def sheets(blob):
    """Code, title, family and fingerprint of every sheet, with the default options of the plans screen, and the built areas.
    Two sheets that show the same have the same fingerprint, however the model was written.
    `proposed` marks installations that the program suggests because the model has none."""
    from app.core.drawing_set import compile_set
    from app.core.specialty_set import compile_specialties
    found, areas, reason = [], None, ''
    for build in (compile_set, compile_specialties):
        for attempt in range(20):
            try:
                with zipfile.ZipFile(io.BytesIO(build('modelo.ifc', blob, {}))) as z:
                    manifest = json.loads(z.read('manifest.json'))
                    prints = {s['code']: fingerprint(z.read(s['preview'])) for s in manifest['sheets']}
                found += [{'code': s['code'], 'title': s['title'], 'sha': prints[s['code']], 'family': s.get('specialty') or s.get('kind'), 'proposed': bool(s.get('proposed'))} for s in manifest['sheets']]
                if manifest.get('areas'):
                    areas = {'gross_m2': manifest['areas']['gross_m2'], 'floors': [{'level': f['level'], 'gross_m2': f['gross_m2']} for f in manifest['areas']['floors']]}
                break
            except ValueError as exc:
                reason = reason or str(exc)
                if 'ocupado' not in str(exc):
                    break
                reason = ''
                time.sleep(2)
    return {'sheets': found, 'areas': areas, 'print': KIND} if found else {'error': reason or 'No se pudieron dibujar las láminas.', 'print': KIND}


def plans_pdf(blob):
    """Every sheet of the model in one PDF."""
    import fitz
    from app.core.drawing_set import compile_set
    from app.core.specialty_set import compile_specialties
    with fitz.open() as out:
        for build, name in ((compile_set, 'juego-completo.pdf'), (compile_specialties, 'especialidades.pdf')):
            try:
                with zipfile.ZipFile(io.BytesIO(build('modelo.ifc', blob, {}))) as z, fitz.open(stream=z.read(name), filetype='pdf') as part:
                    out.insert_pdf(part)
            except ValueError as exc:
                if 'ocupado' in str(exc):
                    raise Busy from exc
                if build is compile_set:
                    raise ModelError('No se pudieron dibujar los planos de esta entrega.') from exc
        return out.tobytes(garbage=3, deflate=True)
