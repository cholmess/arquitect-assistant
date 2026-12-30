"""Receipt-only declaration inspection of an imported controlled-order delta.

No baseline, order, preview, ZIP or native artifact is accessed or replayed.
"""
from collections import Counter
import re
from app.core import imported_change_order as op,draft_contract as dc,contract_full_reissue as full

KIND='imported_order_native_delta'
LABEL='Recibo de delta nativo de orden importada'
SCHEMA='imported-draft-order-delta-receipt/v1'
STATUS='changed_native_documentary_review_required'
SCOPE=('Sólo láminas modificadas declaradas, no emisión completa. Las láminas conservadas son declaraciones sin verificación de bytes previos y las retiradas requieren revisión, no eliminación. '
       'Sólo se inspeccionó el JSON y su estructura; no se recibieron ni releyeron contrato base, orden, vista previa, ZIP, DXF ni PDF. '
       'La reproducción nativa es una declaración previa, no verificación actual de fuente, vigencia, revisión del proyecto, autoría, diseño o aprobación. Adjuntar conserva únicamente evidencia recibida.')
REQ='Recibo de delta importado: estructura, alcance o tamaños declarados incoherentes.'


def inspect(blob):
    from app.core.receipt_inspector import exact,good,require,result,metric,ref
    from app.core.local_agent_jsonrpc import decode,canonical,ident
    r=decode(blob,op.RECEIPT_CAP)
    fields=('schema','status','baseline_raw','order_raw','preview_raw','confirmation_sha256','delta_sha256','archive','members','sheet_actions','native_delta_replayed','complete_issue','prior_sheet_bytes_verified','professional_approval','originals_modified','submission_performed','limitations','receipt_sha256')
    require(exact(r,fields) and r['schema']==SCHEMA and r['status']==STATUS and r['limitations']==op.LIMITATIONS and canonical(r)==blob and good(r['receipt_sha256']) and ident(canonical({k:v for k,v in r.items() if k!='receipt_sha256'}))['sha256']==r['receipt_sha256'],REQ)
    require(r['native_delta_replayed'] is True and all(r[k] is False for k in ('complete_issue','prior_sheet_bytes_verified','professional_approval','originals_modified','submission_performed')),REQ)
    def pin(value,cap,minimum=1):
        require(exact(value,('bytes','sha256')) and type(value['bytes']) is int and minimum<=value['bytes']<=cap and good(value['sha256']),REQ)
    for k,cap,minimum in (('baseline_raw',op.BASE_CAP,1),('order_raw',op.ORDER_CAP,1),('preview_raw',op.PREVIEW_CAP,1),('archive',full.MAX_ARCHIVE,23)):pin(r[k],cap,minimum)
    require(good(r['confirmation_sha256']) and good(r['delta_sha256']),REQ)
    actions=r['sheet_actions'];require(isinstance(actions,list) and 1<=len(actions)<=8*len(dc.DISCIPLINES),REQ)
    seen=set();levels=set();counts=Counter();names={'change-order-review.json','current-contract.json','revision-review.json'}
    for a in actions:
        require(exact(a,('level','discipline','status')) and isinstance(a['level'],str) and dc.key(a['level']) and a['discipline'] in dc.DISCIPLINES and a['status'] in ('regenerate','retain_previous_sheet','removed_sheet_review'),REQ)
        key=(a['level'],a['discipline']);require(key not in seen,REQ);seen.add(key);levels.add(a['level']);counts[a['status']]+=1
        if a['status']=='regenerate':
            require(re.fullmatch(r'[A-Za-z0-9_-]{1,48}',a['level']) is not None,REQ)
            names.update(full.path_names(*key))
    require(len(levels)<=8 and actions==sorted(actions,key=lambda a:(a['level'],a['discipline'])) and 1<=counts['regenerate'] and counts['regenerate']+counts['retain_previous_sheet']<=full.MAX_SHEETS,REQ)
    m=r['members'];require(exact(m,names) and len({n.casefold() for n in names})==len(names),REQ)
    for n in names:
        cap=full.MAX_CONTRACT if n=='current-contract.json' else full.MAX_JSON if n.endswith('.json') else full.MAX_ARCHIVE
        pin(m[n],cap,5 if n.endswith('.pdf') else 1)
    # The producer deliberately emits a stored-only ZIP: no extra/comment,
    # simple local + central records, no descriptor, no compression. This is
    # exact feasibility arithmetic on declarations, not actual ZIP inspection.
    require(r['archive']['bytes']==22+sum(76+2*len(n)+m[n]['bytes'] for n in names),REQ)
    refs=[ref(label,r[k]['sha256']) for label,k in (('Contrato base crudo declarado','baseline_raw'),('Orden cruda declarada','order_raw'),('Vista previa cruda declarada','preview_raw'),('ZIP delta declarado','archive'))]
    refs.extend([ref('Confirmación semántica declarada',r['confirmation_sha256']),ref('Delta semántico declarado',r['delta_sha256']),*[ref(n,m[n]['sha256']) for n in sorted(names)]])
    metrics=[metric('Láminas modificadas declaradas',counts['regenerate']),metric('Láminas conservadas declaradas',counts['retain_previous_sheet']),metric('Láminas retiradas por revisar',counts['removed_sheet_review']),metric('Artefactos DXF/PDF declarados',2*counts['regenerate'])]
    return result(KIND,LABEL,r,'receipt_sha256',STATUS,metrics,refs,SCOPE)
