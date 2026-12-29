"""Process isolation for operations on untrusted CAD inputs."""
import json,subprocess,sys,struct,os
from pathlib import Path
from threading import BoundedSemaphore

MAX_HEADER=3*1024*1024
MAX_OUTPUT=100*1024*1024
MAX_INPUT=70*1024*1024
MAX_BLOB=50*1024*1024
MAX_BLOBS=14
# Each decoder can use substantial RAM even on a small upload. This is a
# per-process cap, not a substitute for deployment-wide quotas. Reject rather
# than queue arbitrarily many large uploads behind expensive work.
_WORKER_SLOTS=BoundedSemaphore(2)

def worker_environment():
    # Parsing untrusted CAD does not require API keys, database credentials,
    # auth tokens, or provider secrets from the application process.
    allowed={'PATH','LANG','LANGUAGE','LC_ALL','LC_CTYPE','TMPDIR','TEMP','TMP','SYSTEMROOT','WINDIR'}
    return {**{k:v for k,v in os.environ.items() if k in allowed},
            'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','PYTHONNOUSERSITE':'1'}

def run(action,options,blobs):
    if not 1<=len(blobs)<=MAX_BLOBS or any(not isinstance(b,bytes) or not b or len(b)>MAX_BLOB for b in blobs) or sum(map(len,blobs))>MAX_INPUT:
        raise ValueError('Archivos CAD fuera del límite.')
    header=json.dumps({'action':action,'options':options,'sizes':[len(b) for b in blobs]},ensure_ascii=False,separators=(',',':')).encode()
    if len(header)>MAX_HEADER:raise ValueError('Solicitud CAD demasiado extensa.')
    env=worker_environment()
    if not _WORKER_SLOTS.acquire(blocking=False):
        raise ValueError('Motor CAD ocupado; vuelve a intentar cuando termine otra operación.')
    try:
        p=subprocess.run([sys.executable,str(Path(__file__).with_name('cad_worker.py'))],input=struct.pack('>I',len(header))+header+b''.join(blobs),
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=120,env=env)
    except (OSError,subprocess.TimeoutExpired) as exc:raise ValueError('Motor CAD excedió el tiempo o no se pudo iniciar; divide el alcance o revisa el archivo en CAD.') from exc
    finally:
        _WORKER_SLOTS.release()
    if p.returncode or not p.stdout or len(p.stdout)>MAX_OUTPUT+1:
        raise ValueError('Motor CAD aislado no pudo procesar este archivo de forma verificable.')
    kind,data=p.stdout[:1],p.stdout[1:]
    if kind==b'B':return data
    try:payload=json.loads(data)
    except (UnicodeError,ValueError) as exc:raise ValueError('Respuesta del motor CAD inválida.') from exc
    if kind==b'E':raise ValueError(payload['error'])
    if kind!=b'J':raise ValueError('Respuesta del motor CAD inválida.')
    return payload
