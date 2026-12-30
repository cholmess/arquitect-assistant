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
    from app.core.cad_execution import MAX_HEADER,MAX_OUTPUT,MAX_INPUT,MAX_BLOB,MAX_BLOBS,RELEASE_ACTIONS,LEDGER_ACTIONS,MAX_LEDGER_OUTPUT,PDF_CHANGE_ACTIONS,ledger_limits,PROFILE_ACTIONS,MAX_PROFILE_OUTPUT,profile_sizes
    from app.core import cad_base,anchor_revision,cad_normalization,cad_annotations,cad_scale,cad_source_analysis,cad_revision,schedule_revision,reissue,issue_gate
    from app.core.anchor_drafting import make_overlay
    size=struct.unpack('>I',sys.stdin.buffer.read(4))[0]
    if not 0<size<=MAX_HEADER:raise ValueError('Manifiesto CAD inválido.')
    header=json.loads(sys.stdin.buffer.read(size));sizes=header['sizes'];action=header['action']
    if action in LEDGER_ACTIONS:
        limits=ledger_limits(action)
        if header['options']!={} or len(sizes)!=len(limits) or any(type(n)!=int or not 0<=n<=limit for n,limit in zip(sizes,limits)):
            raise ValueError('Archivos de expediente documental fuera del límite.')
    elif action in PROFILE_ACTIONS:
        if not profile_sizes(action,header["options"],sizes):raise ValueError("Archivos de perfil de oficina fuera de límites.")
    elif action=='imported_order_export':
        from app.core.imported_change_order import valid_transport
        if not valid_transport(header['options'],sizes):raise ValueError('Orden importada fuera de los límites.')
    elif action=='issue_gate_binding_candidates':
        from app.core.gate_binding_candidates import valid_transport
        if not valid_transport(header['options'],sizes):raise ValueError('Fuentes del barrido fuera de límites.')
    elif action=='issue_gate_reverify':
        from app.core.gate_source_reverification import valid_sizes
        if not valid_sizes(sizes):raise ValueError('Originales del control fuera de límites.')
    elif action in PDF_CHANGE_ACTIONS:
        from app.core.pdf_change_proof import valid_sizes
        if not valid_sizes(sizes,action=='pdf_change_field_inspect'):raise ValueError('Archivos PDF de cierre fuera de límites.')
    elif action in RELEASE_ACTIONS:
        from app.core.release_closure import MAX_BYTES,MAX_FILES
        if not 1<=len(sizes)<=MAX_FILES or any(type(n)!=int or not 0<=n<=MAX_BYTES for n in sizes):raise ValueError('Archivos de cierre documental fuera del límite.')
    elif not 1<=len(sizes)<=MAX_BLOBS or any(type(n)!=int or not 0<n<=MAX_BLOB for n in sizes) or sum(sizes)>MAX_INPUT:raise ValueError('Archivos CAD fuera de límites.')
    blobs=[sys.stdin.buffer.read(n) for n in sizes]
    if any(len(b)!=n for b,n in zip(blobs,sizes)) or sys.stdin.buffer.read(1):raise ValueError('Datos CAD incompletos.')
    o=header['options'];b=blobs[0]
    if action=='imported_order_export':
        from app.core.imported_change_order import export
        result=export(*blobs,o)
    elif action=='receipt_inspect':
        from app.core import receipt_inspector
        result=receipt_inspector.inspect(b)
    elif action in ('document_review_template','document_review_build'):
        from app.core import document_review_declarations as declarations
        result=declarations.archive_template(b) if action=='document_review_template' else declarations.archive_build(*blobs)
    elif action=='release_review_archive_replay':
        from app.core.release_review_archive import replay
        result=replay(b)
    elif action=='release_ledger_review_package':
        from app.core import release_review_package
        result=release_review_package.build(*blobs)
    elif action in LEDGER_ACTIONS:
        from app.core import release_ledger
        result=release_ledger.template(b) if action=='release_ledger_template' else release_ledger.build(*blobs)
    elif action=='office_mapping_candidates':
        from app.core.office_mapping_candidates import inspect
        result=inspect(o['name'],b,o['selection'])
    elif action in ('manual_literal_instruction','manual_literal_observation'):
        from app.core import manual_literal_operator as manual
        result=manual.instruction(o['source_name'],*blobs) if action=='manual_literal_instruction' else manual.observation(o['source_name'],blobs[0],o['revised_name'],*blobs[1:])
    elif action=='office_format_triage':
        from app.core.office_format_triage import inspect
        result=inspect(o['name'],b,o['selection'])
    elif action=='office_literal_register':
        from app.core.office_literal_register import derive
        data,evidence=derive(o['name'],b,o['selection'])
        result={"csv_utf8":data.decode("utf-8"),"evidence":evidence}
    elif action=='office_literal_reverify':
        from app.core.office_literal_reverify import verify
        result=verify(o['source_name'],o['derivative_name'],*blobs)
    elif action in PROFILE_ACTIONS:
        from app.core import office_mapping_profile
        result=office_mapping_profile.candidate(b) if action=='office_profile_candidate' else office_mapping_profile.apply(b,list(zip(o['names'],blobs[1:])),o['selection'])
    elif action in RELEASE_ACTIONS:
        from app.core import release_closure
        if not isinstance(o['names'],list) or len(o['names'])!=len(blobs):raise ValueError('Nombres de archivo no coinciden.')
        docs=list(zip(o['names'],blobs))
        if action=='release_closure_preview':result=release_closure.preview(docs,o['contract'],o['mappings'])
        elif action=='release_closure_advisory_preview':
            from app.core.release_residual_advisory import preview_with_advisory
            result=preview_with_advisory(docs,o['contract'],o['mappings'])
        else:result=release_closure.export(docs,o['contract'],o['mappings'],o['confirmation'])
    elif action in PDF_CHANGE_ACTIONS:
        from app.core import pdf_change_proof
        if action=='pdf_change_field_inspect':
            if o!={}:raise ValueError('Inspección de cierre inválida.')
            result=pdf_change_proof.inspect_closure(b)
        else:
            if len(o['names'])!=len(blobs)-1:raise ValueError('Nombres PDF no coinciden.')
            if action=='pdf_change_field_corroborate':
                from app.core.pdf_field_ocr import verify as corroborate
                result=corroborate(b,list(zip(o['names'],blobs[1:])),o['request'])
            else:result=pdf_change_proof.verify(b,list(zip(o['names'],blobs[1:])),o['request'])
    elif action=='native_prior_issue_verify':
        from app.core.native_reissue import verify_prior_artifacts
        result=verify_prior_artifacts(b,blobs[1],o['components'])
    elif action=='issue_gate_binding_candidates':
        from app.core.gate_binding_candidates import discover
        result=discover(b,list(zip(o['names'],blobs[1:])),o['config'])
    elif action=='issue_gate_reverify':
        from app.core import gate_source_reverification
        if not isinstance(o,dict) or set(o)!={'names'} or not isinstance(o['names'],list) or len(o['names'])!=len(blobs)-2:
            raise ValueError('Nombres de originales no coinciden.')
        result=gate_source_reverification.reverify(b,blobs[1],list(zip(o['names'],blobs[2:])))
    elif action=='issue_gate':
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
    elif action=='source_analysis_preview':result=cad_source_analysis.preview(o['name'],b)
    elif action=='calibration_lines':result=cad_scale.lines(o['name'],b,o['layer'],o.get('source_analysis'))
    elif action=='calibration_preview':result=cad_scale.calibrate(o['name'],b,o['request'])
    elif action=='annotation_catalog':result=cad_annotations.annotations(o['name'],b,o['config'])
    elif action=='annotation_propose':result=cad_annotations.annotation_proposal(o['name'],b,o['config'],o['rules'])
    elif action=='annotation_export':result=cad_annotations.annotation_export(o['name'],b,o['config'],o['rules'],o['confirmed'])
    elif action=='standalone_preview':result=cad_annotations.standalone(o['name'],b,o['unit'],o['level'],o['spec'],o['confirm_coordinates'])
    elif action=='standalone_export':result=cad_annotations.standalone_export(o['name'],b,o['unit'],o['level'],o['spec'],o['confirm_coordinates'],o['confirmed'])
    elif action in ('office_titleblock_catalog','office_titleblock_flat_catalog','office_titleblock_preview','office_titleblock_export'):
        from app.core import office_titleblock
        if action=='office_titleblock_catalog':result=office_titleblock.catalog(b)
        elif action=='office_titleblock_flat_catalog':result=office_titleblock.flat_catalog(b,o['layout'],o['layer'])
        elif action=='office_titleblock_preview':result=office_titleblock.preview(b,o['request'])
        else:result=office_titleblock.export(b,o['request'],o['confirmed'])
    elif action=='normalize_preview':result=cad_normalization.proposal(b)[0]
    elif action=='normalize_export':result=cad_normalization.export(b,o['confirmed'])
    elif action in ('revision_preview','revision_export'):
        args=(o['old_name'],b,o['new_name'],blobs[1],o['recipe'],o['config'],o['revision'])
        result=anchor_revision.reconcile(*args) if action=='revision_preview' else anchor_revision.reissue(*args,o['confirmed'])
    else:raise ValueError('Operación CAD no disponible.')
    if isinstance(result,bytes):
        limit=MAX_OUTPUT
        if action=='release_ledger_review_package':
            from app.core.release_review_package import MAX_PACKAGE as limit
        elif action=='imported_order_export':
            from app.core.imported_change_order import OUTPUT_CAP as limit
        if len(result)>limit:raise ValueError('Salida CAD supera el máximo; divide el alcance.')
        return b'B'+result
    payload=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if action=='issue_gate_binding_candidates':
        from app.core.gate_binding_candidates import MAX_OUTPUT as output_limit
    elif action=='issue_gate_reverify':
        from app.core.gate_source_reverification import MAX_OUTPUT as output_limit
    elif action in ('document_review_template','document_review_build'):
        from app.core.document_review_declarations import MAX_DECLARATIONS as output_limit
    elif action=="pdf_change_field_corroborate":
        from app.core.pdf_field_ocr import MAX_OUTPUT as output_limit
    elif action=="office_mapping_candidates":
        from app.core.office_mapping_candidates import MAX_OUTPUT as output_limit
    elif action in ("manual_literal_instruction","manual_literal_observation"):
        from app.core.manual_literal_operator import MAX_OUTPUT as output_limit
    elif action in PDF_CHANGE_ACTIONS:
        from app.core.pdf_change_proof import MAX_OUTPUT as output_limit
    else:output_limit=MAX_PROFILE_OUTPUT if action in PROFILE_ACTIONS else MAX_LEDGER_OUTPUT if action in LEDGER_ACTIONS else MAX_OUTPUT
    if len(payload)>output_limit:raise ValueError('Salida documental supera el máximo; divide el alcance.')
    return b'J'+payload

if __name__=='__main__':
    try:sys.stdout.buffer.write(run())
    except ValueError as exc:sys.stdout.buffer.write(b'E'+json.dumps({'error':str(exc)},ensure_ascii=False).encode())
    except Exception:sys.stdout.buffer.write(b'E'+json.dumps({'error':'No se pudo procesar el archivo CAD de forma verificable.'},ensure_ascii=False).encode())
