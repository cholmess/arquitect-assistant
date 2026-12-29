"""Bounded CIP process admission and transport (shared primitive with IFC)."""
import json
import sys
import tempfile
from pathlib import Path
from threading import BoundedSemaphore

from app.core.config import settings
from app.core.ifc_runtime import _capture_worker,IFCWorkerError,IFC_ENV

_GATE=BoundedSemaphore(1)
WALL_SECONDS=45
MAX_OUTPUT=16*1024*1024


class CIPBusy(Exception):
    pass


def execute(action,blob,extension):
    if action not in ('extract','validate') or extension not in ('.pdf','.jpg','.jpeg','.png'):
        raise ValueError('Formato de archivo no soportado')
    if len(blob)>settings.max_file_size:
        raise ValueError('Archivo demasiado grande.')
    if not _GATE.acquire(blocking=False):
        raise CIPBusy('Lector CIP ocupado; vuelve a intentar en unos segundos.')
    try:
        header=json.dumps({'action':action,'extension':extension,'size':len(blob)}).encode()+b'\n'
        # pytesseract may use temporary input/output files. Isolate those in a
        # private, request-scoped directory and remove them even on timeout.
        with tempfile.TemporaryDirectory(prefix='cip-') as directory:
            command=[sys.executable,'-E','-s','-B',str(Path(__file__).with_name('cip_worker.py'))]
            env={**IFC_ENV,'PATH':'/usr/local/bin:/usr/bin:/bin','TMPDIR':directory}
            raw=_capture_worker(command,header+blob,WALL_SECONDS,MAX_OUTPUT,env=env)
        result=json.loads(raw)
        if not isinstance(result,dict):
            raise ValueError('Respuesta CIP inválida.')
        if 'value_error' in result:
            raise ValueError(result['value_error'])
        if 'error' in result:
            raise RuntimeError(result['error'])
        return result
    except IFCWorkerError as exc:
        raise ValueError('El lector CIP excedió límites o no pudo procesar el archivo.') from exc
    except (UnicodeError,json.JSONDecodeError,RecursionError) as exc:
        raise ValueError('Respuesta CIP inválida.') from exc
    finally:
        _GATE.release()
