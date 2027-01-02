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


# The two sets of a model are drawn apart, and one may fail while the other comes out.
ARCHITECTURE, SPECIALTIES = 'arquitectura', 'especialidades'


def sheets(blob):
    """Code, title, family and fingerprint of every sheet, with the default options of the plans screen, and the built areas.
    Two sheets that show the same have the same fingerprint, however the model was written.
    `proposed` marks installations that the program suggests because the model has none.
    `failed` says which set could not be drawn and why: its sheets are unknown, not absent."""
    from app.core.drawing_set import compile_set
    from app.core.specialty_set import NoSpecialties, compile_specialties
    found, areas, failed = [], None, {}
    for part, build in ((ARCHITECTURE, compile_set), (SPECIALTIES, compile_specialties)):
        for attempt in range(20):
            try:
                with zipfile.ZipFile(io.BytesIO(build('modelo.ifc', blob, {}))) as z:
                    manifest = json.loads(z.read('manifest.json'))
                    prints = {s['code']: fingerprint(z.read(s['preview'])) for s in manifest['sheets']}
                found += [{'code': s['code'], 'title': s['title'], 'sha': prints[s['code']], 'family': s.get('specialty') or s.get('kind'), 'part': part, 'proposed': bool(s.get('proposed'))} for s in manifest['sheets']]
                if manifest.get('areas'):
                    areas = {'gross_m2': manifest['areas']['gross_m2'], 'floors': [{'level': f['level'], 'gross_m2': f['gross_m2']} for f in manifest['areas']['floors']]}
                failed.pop(part, None)
                break
            except NoSpecialties:
                failed.pop(part, None)
                break
            except ValueError as exc:
                failed[part] = str(exc)
                if 'ocupado' not in str(exc):
                    break
                time.sleep(2)
            except Exception:
                failed[part] = 'El programa no pudo terminar el dibujo.'
                break
    if not found:
        return {'error': next(iter(failed.values()), 'No se pudieron dibujar las láminas.'), 'print': KIND}
    return {'sheets': found, 'areas': areas, 'failed': failed, 'print': KIND}


def plans_pdf(blob):
    """Every sheet of the model in one PDF. If the specialties could not be drawn, its first page says so."""
    import fitz
    from app.core.drawing_set import compile_set
    from app.core.specialty_set import NoSpecialties, compile_specialties
    with fitz.open() as out:
        for build, name in ((compile_set, 'juego-completo.pdf'), (compile_specialties, 'especialidades.pdf')):
            try:
                with zipfile.ZipFile(io.BytesIO(build('modelo.ifc', blob, {}))) as z, fitz.open(stream=z.read(name), filetype='pdf') as part:
                    out.insert_pdf(part)
            except NoSpecialties:
                continue
            except ValueError as exc:
                if 'ocupado' in str(exc):
                    raise Busy from exc
                if build is compile_set:
                    raise ModelError('No se pudieron dibujar los planos de esta entrega.') from exc
                page = out.new_page(0, width=out[0].rect.width, height=out[0].rect.height)
                page.insert_textbox(page.rect + (60, 60, -60, -60), f'Este PDF está incompleto: faltan las láminas de especialidades.\n\nNo se pudieron dibujar. {exc}\n\nQue falten aquí no significa que la entrega no las tenga.', fontsize=18, fontname='helv')
        return out.tobytes(garbage=3, deflate=True)
