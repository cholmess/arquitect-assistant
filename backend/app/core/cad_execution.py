"""Process isolation for operations on untrusted CAD inputs."""
import json,subprocess,sys,struct,os
from pathlib import Path
from threading import BoundedSemaphore

MAX_HEADER=3*1024*1024
MAX_OUTPUT=100*1024*1024
MAX_INPUT=70*1024*1024
MAX_BLOB=50*1024*1024
MAX_BLOBS=14
RELEASE_ACTIONS={'release_closure_preview','release_closure_advisory_preview','release_closure_export'}
LEDGER_ACTIONS={'release_ledger_template','release_ledger_build','release_ledger_review_package','release_review_archive_replay','document_review_template','document_review_build','receipt_inspect'}
PDF_CHANGE_ACTIONS={'pdf_change_field_verify','pdf_change_field_inspect','pdf_change_field_corroborate'}
PROFILE_ACTIONS={'office_profile_candidate','office_profile_apply','office_format_triage','office_mapping_candidates','office_literal_register','office_literal_reverify','manual_literal_instruction','manual_literal_observation'}
MAX_PROFILE_OUTPUT=2*1024*1024
MAX_LEDGER_OUTPUT=16*1024*1024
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

def ledger_limits(action):
    from app.core.release_ledger import MAX_ZIP,MAX_JSON,MAX_MAPPING
    from app.core.issue_gate import MAX_CSV
    if action in ('document_review_template','document_review_build'):
        from app.core.release_review_archive import MAX_ARCHIVE
        from app.core.document_review_declarations import MAX_DECLARATIONS
        return (MAX_ARCHIVE,) if action=='document_review_template' else (MAX_ARCHIVE,MAX_DECLARATIONS)
    if action=='receipt_inspect':return (MAX_JSON,)
    if action=='release_review_archive_replay':
        from app.core.release_review_archive import MAX_ARCHIVE
        return (MAX_ARCHIVE,)
    if action=='release_ledger_review_package':
        from app.core.release_review_package import LIMITS
        return LIMITS
    return (MAX_ZIP,) if action=='release_ledger_template' else (MAX_ZIP,MAX_JSON,MAX_CSV,MAX_MAPPING)


def profile_sizes(action,options,sizes):
    if action=="office_mapping_candidates":
        from app.core.office_mapping_candidates import valid_request
        return valid_request(options,sizes)
    if action in ("manual_literal_instruction","manual_literal_observation"):
        from app.core.manual_literal_operator import valid_transport
        return valid_transport(action,options,sizes)
    if action=="office_format_triage":
        from app.core.office_format_triage import valid_request
        return valid_request(options,sizes)
    if action=="office_literal_register":
        from app.core.office_literal_register import valid_transport
        return valid_transport(options,sizes)
    if action=="office_literal_reverify":
        from app.core.office_literal_reverify import valid_transport
        return valid_transport(options,sizes)
    from app.core.office_mapping_profile import MAX_PROFILE,MAX_SELECTION,MAX_ROLES
    from app.core.release_ledger import MAX_ZIP
    from app.core.release_closure import MAX_BYTES
    if not isinstance(sizes,list) or not all(type(n)==int and n>0 for n in sizes):return False
    if action=="office_profile_candidate":return options=={} and len(sizes)==1 and sizes[0]<=MAX_ZIP
    return (isinstance(options,dict) and set(options)=={"names","selection"} and isinstance(options["names"],list)
            and isinstance(options["selection"],dict) and 2<=len(sizes)<=MAX_ROLES+1 and len(options["names"])==len(sizes)-1
            and sizes[0]<=MAX_PROFILE and all(n<=MAX_BYTES for n in sizes[1:])
            and len(json.dumps(options["selection"],ensure_ascii=False,separators=(",",":")).encode())<=MAX_SELECTION)

def run(action,options,blobs,*,gate_output_limit=None):
    runtime=sys.modules.get("app.core.ifc_runtime")
    local_comparison=bool(runtime and getattr(runtime,"in_local_comparison_group",lambda:False)())
    if local_comparison and action!="office_titleblock_preview":
        raise ValueError("Acción no admitida en comparación local aislada.")
    if gate_output_limit is not None and (action!="issue_gate" or type(gate_output_limit) is not int or not 0<gate_output_limit<=MAX_OUTPUT):
        raise ValueError("Límite local de control documental inválido.")
    release=action in RELEASE_ACTIONS
    ledger=action in LEDGER_ACTIONS
    pdf_change=action in PDF_CHANGE_ACTIONS
    profile=action in PROFILE_ACTIONS
    if profile and (not all(isinstance(b,bytes) for b in blobs) or not profile_sizes(action,options,[len(b) for b in blobs])):
        raise ValueError("Archivos de perfil de oficina fuera de límites.")
    imported_export=action=='imported_order_export'
    if imported_export:
        from app.core.imported_change_order import valid_transport
        if not all(isinstance(b,bytes) for b in blobs) or not valid_transport(options,[len(b) for b in blobs]):
            raise ValueError('Orden importada fuera de los límites.')
    gate_candidates=action=='issue_gate_binding_candidates'
    if gate_candidates:
        from app.core.gate_binding_candidates import valid_transport
        if not all(isinstance(b,bytes) for b in blobs) or not valid_transport(options,[len(b) for b in blobs]):
            raise ValueError('Fuentes del barrido fuera de límites.')
    gate_reverify=action=='issue_gate_reverify'
    if gate_reverify:
        from app.core.gate_source_reverification import valid_sizes
        if (not isinstance(options,dict) or set(options)!={'names'} or not isinstance(options['names'],list)
                or len(options['names'])!=len(blobs)-2 or not all(isinstance(n,str) and 1<=len(n)<=150 for n in options['names'])
                or not all(isinstance(b,bytes) for b in blobs) or not valid_sizes([len(b) for b in blobs])):
            raise ValueError('Originales del control fuera de límites.')
    if pdf_change:
        from app.core.pdf_change_proof import valid_sizes
        if not all(isinstance(b,bytes) for b in blobs) or not valid_sizes([len(b) for b in blobs],action=='pdf_change_field_inspect'):
            raise ValueError('Archivos PDF de cierre fuera de límites.')
    if ledger:
        limits=ledger_limits(action)
        if options!={} or len(blobs)!=len(limits) or any(not isinstance(b,bytes) or len(b)>limit for b,limit in zip(blobs,limits)):
            raise ValueError('Archivos de expediente documental fuera del límite.')
    if release:
        from app.core.release_closure import MAX_BYTES,MAX_FILES
        # Empty tabular files must survive transport unchanged so preview can
        # return the same explicit blocked-row/invalid-file evidence as before.
        if not 1<=len(blobs)<=MAX_FILES or any(not isinstance(b,bytes) or len(b)>MAX_BYTES for b in blobs):
            raise ValueError('Archivos de cierre documental fuera del límite.')
    elif not ledger and not profile and (not 1<=len(blobs)<=MAX_BLOBS or any(not isinstance(b,bytes) or not b or len(b)>MAX_BLOB for b in blobs) or sum(map(len,blobs))>MAX_INPUT):
        raise ValueError('Archivos CAD fuera del límite.')
    header=json.dumps({'action':action,'options':options,'sizes':[len(b) for b in blobs]},ensure_ascii=False,separators=(',',':')).encode()
    if len(header)>MAX_HEADER:raise ValueError('Solicitud CAD demasiado extensa.')
    if not _WORKER_SLOTS.acquire(blocking=False):
        raise ValueError('Motor CAD ocupado; vuelve a intentar cuando termine otra operación.')
    if imported_export:
        from app.core.imported_change_order import OUTPUT_CAP as limit
    elif gate_candidates:
        from app.core.gate_binding_candidates import MAX_OUTPUT as limit
    elif gate_reverify:
        from app.core.gate_source_reverification import MAX_OUTPUT as limit
    elif action=='release_ledger_review_package':
        from app.core.release_review_package import MAX_PACKAGE as limit
    elif action in ('document_review_template','document_review_build'):
        from app.core.document_review_declarations import MAX_DECLARATIONS as limit
    elif action=="office_mapping_candidates":
        from app.core.office_mapping_candidates import MAX_OUTPUT as limit
    elif action in ("manual_literal_instruction","manual_literal_observation"):
        from app.core.manual_literal_operator import MAX_OUTPUT as limit
    elif gate_output_limit is not None:limit=gate_output_limit
    elif profile:limit=MAX_PROFILE_OUTPUT
    elif action=="pdf_change_field_corroborate":
        from app.core.pdf_field_ocr import MAX_OUTPUT as limit
    elif pdf_change:
        from app.core.pdf_change_proof import MAX_OUTPUT as limit
    else:limit=MAX_LEDGER_OUTPUT if ledger else MAX_OUTPUT
    try:
        command=[sys.executable,str(Path(__file__).with_name('cad_worker.py'))]
        request=struct.pack('>I',len(header))+header+b''.join(blobs)
        if local_comparison or release or ledger or pdf_change or profile or gate_reverify or gate_candidates or imported_export or gate_output_limit is not None:
            # Use the bounded streaming pipe transport already used by IFC:
            # actual stdout bytes are capped before allocation/JSON decoding in
            # the web process, with a fixed environment and process-group cleanup.
            from app.core.ifc_runtime import _capture_worker,IFCWorkerError
            try:
                raw=_capture_worker([sys.executable,'-E','-s','-B',command[1]],request,120,limit+1,**({"env":worker_environment()} if local_comparison else {}))
            except IFCWorkerError as exc:
                raise ValueError('Motor documental aislado excedió límites o no pudo procesar el archivo.') from exc
        else:
            p=subprocess.run(command,input=request,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=120,env=worker_environment())
            if p.returncode:raise ValueError('Motor CAD aislado no pudo procesar este archivo de forma verificable.')
            raw=p.stdout
    except (OSError,subprocess.TimeoutExpired) as exc:raise ValueError('Motor CAD excedió el tiempo o no se pudo iniciar; divide el alcance o revisa el archivo en CAD.') from exc
    finally:
        _WORKER_SLOTS.release()
    if not raw or len(raw)>limit+1:
        raise ValueError('Motor CAD aislado no pudo procesar este archivo de forma verificable.')
    kind,data=raw[:1],raw[1:]
    if kind==b'B':
        if (ledger and action!='release_ledger_review_package') or action=='release_closure_advisory_preview' or pdf_change or profile or gate_reverify or gate_candidates or gate_output_limit is not None:raise ValueError('Respuesta del motor documental inválida.')
        return bytes(data)
    try:payload=json.loads(data)
    except (UnicodeError,ValueError) as exc:raise ValueError('Respuesta del motor CAD inválida.') from exc
    if kind==b'E':raise ValueError(payload['error'])
    if kind!=b'J' or action in ('release_ledger_review_package','imported_order_export'):raise ValueError('Respuesta del motor CAD inválida.')
    return payload
