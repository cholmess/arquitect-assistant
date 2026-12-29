"""Isolated DXF processing child. Fixed dispatch, data-only framed input."""
import sys,struct,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))

def run():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU,(90,90))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except ImportError:pass
    from app.core.cad_execution import MAX_HEADER,MAX_OUTPUT,MAX_INPUT,MAX_BLOB,MAX_BLOBS
    from app.core import cad_base,anchor_revision,cad_normalization,cad_annotations,cad_scale,cad_revision,schedule_revision,reissue,issue_gate
    from app.core.anchor_drafting import make_overlay
    size=struct.unpack('>I',sys.stdin.buffer.read(4))[0]
    if not 0<size<=MAX_HEADER:raise ValueError('Manifiesto CAD inválido.')
    header=json.loads(sys.stdin.buffer.read(size));sizes=header['sizes']
    if not 1<=len(sizes)<=MAX_BLOBS or any(type(n)!=int or not 0<n<=MAX_BLOB for n in sizes) or sum(sizes)>MAX_INPUT:raise ValueError('Archivos CAD fuera de límites.')
    blobs=[sys.stdin.buffer.read(n) for n in sizes]
    if any(len(b)!=n for b,n in zip(blobs,sizes)) or sys.stdin.buffer.read(1):raise ValueError('Datos CAD incompletos.')
    action=header['action'];o=header['options'];b=blobs[0]
    if action=='issue_gate':
        if len(o['names'])!=len(blobs)-2:raise ValueError('Nombres de archivo no coinciden.')
        result=issue_gate.verify(b,blobs[1],list(zip(o['names'],blobs[2:])),o['config'])
    elif action=='issue_cad_inspect':result=issue_gate.inspect_titleblocks(o['name'],b)
    elif action=='issue_pdf_preview':
        from app.core.coordination_alignment import render_preview
        result=render_preview(b,o['page']).payload()
    elif action in ('legacy_preview','legacy_apply'):
        if len(o['names'])!=len(blobs):raise ValueError('Nombres de archivo no coinciden.')
        docs=list(zip(o['names'],blobs));result=(cad_revision.preview if action=='legacy_preview' else cad_revision.apply)(docs,o['config'])
    elif action in ('legacy_schedule_discover','legacy_schedule_preview','legacy_schedule_apply'):
        if len(o['names'])!=len(blobs)-2:raise ValueError('Nombres de archivo no coinciden.')
        docs=list(zip(o['names'],blobs[2:]));before,current=blobs[:2]
        if action=='legacy_schedule_discover':result=schedule_revision.discover(before,current,docs,o['source_context'])
        elif action=='legacy_schedule_preview':result=schedule_revision.preview_schedule(before,current,docs,o['config'],o['source_context'])
        else:result=schedule_revision.apply_schedule(before,current,docs,o['config'],o['source_context'])
    elif action=='legacy_reissue_inspect':result=reissue.inspect_archive(b)
    elif action in ('legacy_reissue_verify','legacy_reissue_package'):
        if len(o['names'])!=len(blobs)-1:raise ValueError('Nombres de archivo no coinciden.')
        docs=list(zip(o['names'],blobs[1:]));result=(reissue.verify_reissue if action=='legacy_reissue_verify' else reissue.package_reissue)(b,docs,o['config'])
    elif action=='inventory':result=cad_base.inventory(b)
    elif action=='catalog':result=cad_base.cad_catalog(o['name'],b,o['config'])
    elif action=='propose':result=make_overlay(cad_base.cad_catalog(o['name'],b,o['config']),o['rules'])
    elif action=='export':result=cad_base.export_cad_package(o['name'],b,o['config'],o['rules'],o['confirmed'])
    elif action=='schedule_preview':result=cad_base.cad_schedule_proposal(o['name'],b,o['config'],blobs[1],o['templates'])
    elif action=='schedule_export':result=cad_base.cad_schedule_export(o['name'],b,o['config'],blobs[1],o['templates'],o['confirmed'])
    elif action=='overlay_preview':result=cad_base.cad_overlay_preview(o['name'],b,o['unit'],o['level'],o['spec'],o['confirm_coordinates'])
    elif action=='overlay_export':result=cad_base.cad_overlay_export(o['name'],b,o['unit'],o['level'],o['spec'],o['confirm_coordinates'],o['confirmed'])
    elif action=='calibration_lines':result=cad_scale.lines(o['name'],b,o['layer'])
    elif action=='calibration_preview':result=cad_scale.calibrate(o['name'],b,o['request'])
    elif action=='annotation_catalog':result=cad_annotations.annotations(o['name'],b,o['config'])
    elif action=='annotation_propose':result=cad_annotations.annotation_proposal(o['name'],b,o['config'],o['rules'])
    elif action=='annotation_export':result=cad_annotations.annotation_export(o['name'],b,o['config'],o['rules'],o['confirmed'])
    elif action=='standalone_preview':result=cad_annotations.standalone(o['name'],b,o['unit'],o['level'],o['spec'],o['confirm_coordinates'])
    elif action=='standalone_export':result=cad_annotations.standalone_export(o['name'],b,o['unit'],o['level'],o['spec'],o['confirm_coordinates'],o['confirmed'])
    elif action=='normalize_preview':result=cad_normalization.proposal(b)[0]
    elif action=='normalize_export':result=cad_normalization.export(b,o['confirmed'])
    elif action in ('revision_preview','revision_export'):
        args=(o['old_name'],b,o['new_name'],blobs[1],o['recipe'],o['config'],o['revision'])
        result=anchor_revision.reconcile(*args) if action=='revision_preview' else anchor_revision.reissue(*args,o['confirmed'])
    else:raise ValueError('Operación CAD no disponible.')
    if isinstance(result,bytes):
        if len(result)>MAX_OUTPUT:raise ValueError('Salida CAD supera el máximo; divide el alcance.')
        return b'B'+result
    payload=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if len(payload)>MAX_OUTPUT:raise ValueError('Salida CAD supera el máximo.')
    return b'J'+payload

if __name__=='__main__':
    try:sys.stdout.buffer.write(run())
    except ValueError as exc:sys.stdout.buffer.write(b'E'+json.dumps({'error':str(exc)},ensure_ascii=False).encode())
    except Exception:sys.stdout.buffer.write(b'E'+json.dumps({'error':'No se pudo procesar el archivo CAD de forma verificable.'},ensure_ascii=False).encode())
