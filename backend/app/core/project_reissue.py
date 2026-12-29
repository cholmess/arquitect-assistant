"""Integrated prior-issue → revised source → full draft issue.

The browser need not extract recipes or download/reupload intermediate ZIPs.
Authoritative recomputation on export, no cross-request geometry or file storage.
"""
from app.core.issue_assembly import inspect,prepare,assemble_prepared
from app.core.anchor_revision import reconcile,export_reconciled
from app.core.cad_revision import proposal_id,sha

def inspect_project(previous):
    old=inspect(previous)
    return {'project':old['contract']['project'],'revision':old['contract']['revision'],'archive_sha256':old['archive_sha256'],
            'source_file':old['recipe']['source_file'],'source_sha256':old['recipe']['source_sha256'],
            'config':old['recipe']['config'],'sheets':[{'level':s['level'],'discipline':s['discipline'],'content_sha256':s['content_sha256'],
                'artifact_origin':s.get('artifact_origin',{'revision':old['contract']['revision'],'source_sha256':old['recipe']['source_sha256']})} for s in old['sheets'].values()]}

def compute(previous,old_name,old_blob,new_name,new_blob,config,revision,geometry_cache=None):
    old=inspect(previous)
    if old_name!=old['recipe']['source_file'] or sha(old_blob)!=old['recipe']['source_sha256']:
        raise ValueError('La fuente original no coincide con el archivo requerido por la emisión previa.')
    result=reconcile(old_name,old_blob,new_name,new_blob,old['recipe'],config,revision,geometry_cache=geometry_cache)
    # Verify the previous issue represents the same baseline that the recipe reproduces.
    expected={(s['level'],s['discipline']):s['before_content_sha256'] for s in result['sheet_delta'] if s['before_content_sha256']}
    actual={k:s['content_sha256'] for k,s in old['sheets'].items()}
    if expected!=actual:raise ValueError('La emisión previa no coincide con el contenido de la receta reproducida.')
    report={'status':'integrated_issue_review_required','previous_archive_sha256':old['archive_sha256'],'previous_revision':old['contract']['revision'],
            'current_revision':revision,'project':old['contract']['project'],'review':result,
            'counts':{'retained':sum(s['status']=='keep_prior' for s in result['sheet_delta']),
                      'regenerate':sum(s['status']=='regenerate' for s in result['sheet_delta']),
                      'new':sum(s['status']=='new' for s in result['sheet_delta']),
                      'retired_review':sum(s['status']=='not_reissued' for s in result['sheet_delta'])},
            'limitations':['Se conserva la procedencia de láminas previas copiadas byte a byte. La comparación cubre contenido documental representado, no todo el modelo.',
                           'Retiradas se reportan y quedan fuera del paquete activo. Conserva la emisión anterior. No es aprobación técnica.']}
    report['confirmation_sha256']=proposal_id(report)
    return report

def export(previous,old_name,old_blob,new_name,new_blob,config,revision,confirmed):
    cache={}
    report=compute(previous,old_name,old_blob,new_name,new_blob,config,revision,geometry_cache=cache)
    if report['confirmation_sha256']!=confirmed:raise ValueError('Cambió la propuesta integrada; vuelve a confirmar.')
    if not report['review']['can_export']:raise ValueError('Corrige todas las selecciones y colocaciones actuales antes de emitir.')
    delta=export_reconciled(report['review'],new_name,new_blob,cache)
    return assemble_prepared(prepare(previous,delta))
