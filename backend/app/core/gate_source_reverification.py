"""Explicit exact-source replay of strict PDF/DXF sheet identity receipt.

Reproduces the existing gate on the caller-supplied exact original input set,
register, embedded binding bytes and declared config. Not a signature, current
authority-register assertion, role inference, rendering/engineering proof or
permission to issue. No source files persisted or modified by this module.
"""
import base64
import binascii
import json
import math

from app.core import issue_gate as gate, release_ledger as ledger

MAX_RECEIPT=8*1024*1024
MAX_TOTAL=50*1024*1024 # Includes receipt and register; fits existing admission.
MAX_OUTPUT=256*1024
FIELDS={'status','pdf_identity_policy','register_sha256','bindings_sha256','bindings_source_base64',
        'config','input_files','artifact_inventory','sheets','counts','unmapped','unsupported','limitations','report_sha256'}


def require(ok,message):
    if not ok:raise ValueError(message)


def valid_sizes(sizes):
    return (isinstance(sizes,list) and 3<=len(sizes)<=14 and all(type(n) is int and n>0 for n in sizes)
            and sizes[0]<=MAX_RECEIPT and sizes[1]<=gate.MAX_CSV
            and all(n<=gate.MAX_FILE for n in sizes[2:]) and sum(sizes)<=MAX_TOTAL)


def _bounded_decode(raw):
    # Explicit depth/finite bounds prior to any semantic replay, including
    # numeric overflow that Python's default JSON float parser can turn to inf.
    text=raw.decode('utf-8-sig')
    depth=0;quoted=False;escaped=False
    for char in text:
        if quoted:
            if escaped:escaped=False
            elif char=='\\':escaped=True
            elif char=='"':quoted=False
        elif char=='"':quoted=True
        elif char in '[{':
            depth+=1;require(depth<=32,'JSON de control demasiado profundo.')
        elif char in ']}':
            depth-=1;require(depth>=0,'JSON de control inválido.')
    require(depth==0 and not quoted,'JSON de control inválido.')
    def finite(value):
        v=float(value);require(math.isfinite(v),'Número JSON no finito.');return v
    def forbidden(value):raise ValueError('Constante JSON no admitida.')
    return json.loads(text,object_pairs_hook=ledger.pairs,parse_constant=forbidden,parse_float=finite)


def _canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')


def reverify(receipt_raw,register_raw,files):
    require(isinstance(receipt_raw,bytes) and isinstance(register_raw,bytes)
            and isinstance(files,list) and all(isinstance(f,tuple) and len(f)==2 and isinstance(f[1],bytes) for f in files)
            and valid_sizes([len(receipt_raw),len(register_raw),*[len(b) for _,b in files]]),
            'Máximo 12 PDF/DXF de 15 MB, recibo 8 MB, registro 256 KB y 50 MB de entradas totales.')
    receipt=_bounded_decode(receipt_raw)
    require(isinstance(receipt,dict) and set(receipt)==FIELDS and receipt.get('pdf_identity_policy') in gate.SUPPORTED_PDF_IDENTITY_POLICIES,
            'Sólo se admite un recibo de control PDF/DXF con política estricta vigente. Repite controles históricos.')
    # Do not use compatibility coercion of old reserialized integral floats:
    # replay requires the exact canonical report digest, not reconstructed data.
    ledger.checked_hash(receipt,'report_sha256')
    require(gate.sha(register_raw)==receipt['register_sha256'],
            'El registro actual no coincide byte por byte con el recibo.')
    # Compare authoritative supplied register and embedded binding consistency,
    # inventory, evidence schema/coordinates and aggregate state first.
    expected=gate.expected_register(register_raw)
    ledger.gate_report_contents(receipt,expected)
    encoded=receipt['bindings_source_base64']
    try:bindings=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error) as exc:raise ValueError('Bytes de vínculos inválidos.') from exc
    require(0<len(bindings)<=gate.MAX_CSV and gate.sha(bindings)==receipt['bindings_sha256'],
            'Vínculos embebidos no coinciden con su hash.')
    # Exact filenames (not basename normalization, not just casefold names).
    by_name={}
    for name,data in files:
        require(gate.safe_name(name,'.pdf') or gate.safe_name(name,'.dxf'),'Nombre original PDF/DXF no válido.')
        require(name.casefold() not in by_name,'Nombre original duplicado.')
        by_name[name.casefold()]=(name,data)
    declared=receipt['input_files']
    require(set(by_name)=={f['filename'].casefold() for f in declared},
            'El conjunto de originales no coincide; faltan o sobran PDF/DXF.')
    ordered=[];sources=[]
    for f in declared:
        name,data=by_name[f['filename'].casefold()]
        require(name==f['filename'] and gate.sha(data)==f['sha256'],
                'Nombre o SHA-256 de archivo original no coincide con el recibo.')
        ordered.append((name,data));sources.append({'filename':name,'sha256':f['sha256'],'bytes':len(data)})
    # Re-run actual strict parser on exact original bytes. Use the declared
    # original file order, deterministic inventory order, config and bindings.
    reproduced=gate.verify(register_raw,bindings,ordered,receipt['config'])
    require(reproduced['report_sha256']==receipt['report_sha256'] and _canonical(reproduced)==_canonical(receipt),
            'La relectura de las fuentes no reproduce exactamente el recibo. Repite el control original.')
    result={'schema':'gate-source-reverification/v1',
            'status':'strict_gate_report_reproduced',
            'gate_status':reproduced['status'],
            'pdf_identity_policy':reproduced['pdf_identity_policy'],
            'source_artifact_bytes_reread':True,
            'report_semantically_reproduced':True,
            'register_authority_authenticated':False,
            'current_project_revision_verified':False,
            'authorship_authenticated':False,
            'professional_approval':False,
            'whole_drawing_content_verified':False,
            'source_bindings':{'receipt_file_sha256':gate.sha(receipt_raw),
                               'gate_report_sha256':receipt['report_sha256'],
                               'replayed_report_sha256':reproduced['report_sha256'],
                               'register_sha256':gate.sha(register_raw),'bindings_sha256':gate.sha(bindings),
                               'config_sha256':ledger.digest(receipt['config'])},
            'input_files':sources,
            'counts':reproduced['counts'],
            'limitations':['Reproduce exactamente el recibo estricto con los bytes suministrados, no autentica quién o cuándo lo generó.',
                           'Coincidencia puede reproducir pendientes o archivos no verificables; no convierte un control con pendientes en estado conforme.',
                           'El registro y vínculos/configuración siguen siendo declaraciones; no demuestra autoridad, alcance completo, visibilidad renderizada, equivalencia geométrica, diseño ni aprobación de emisión.']}
    result['proof_sha256']=ledger.digest(result)
    return result
