"""Calls to the isolated process that compares and joins IFC versions."""
import base64
import io
import json
import time
import zipfile

from app.core.ifc_runtime import IFCWorkerError, run_json_worker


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


def merge(base, proposed, current, choices=None, write=False):
    return _ask('merge', {'base': base, 'proposed': proposed, 'current': current}, choices=choices or {}, write=write)


def sheets(blob):
    """Code, title and fingerprint of every sheet, with the default options of the plans screen."""
    from app.core.drawing_set import compile_set
    from app.core.specialty_set import compile_specialties
    found, reason = [], ''
    for build in (compile_set, compile_specialties):
        for attempt in range(20):
            try:
                with zipfile.ZipFile(io.BytesIO(build('modelo.ifc', blob, {}))) as z:
                    manifest = json.loads(z.read('manifest.json'))
                found += [{'code': s['code'], 'title': s['title'], 'sha': manifest['files'][s['preview']]} for s in manifest['sheets']]
                break
            except ValueError as exc:
                reason = reason or str(exc)
                if 'ocupado' not in str(exc):
                    break
                reason = ''
                time.sleep(2)
    return {'sheets': found} if found else {'error': reason or 'No se pudieron dibujar las láminas.'}
