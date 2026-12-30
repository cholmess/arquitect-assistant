"""Exact imported controlled-order preview and separately confirmed verified delta."""
import io,struct,zipfile
from app.core.local_agent_jsonrpc import decode,ident,canonical
from app.core import change_order,contract_full_reissue as full

BASE_CAP=2*1024*1024
ORDER_CAP=256*1024
PREVIEW_CAP=8*1024*1024
RECEIPT_CAP=128*1024
OUTPUT_CAP=full.MAX_ARCHIVE+RECEIPT_CAP+4
REVIEW_MEMBER='change-order-review.json'
LIMITATIONS=["Only changed/new documentary sheets are included; retained and removed sheets are review declarations, not included prior bytes or deletion.",
             "Exact native compiler replay excludes narrowly declared volatile DXF/PDF writer metadata; no professional approval, design verification, authorship authentication, whole issue or submission."]
ALLOWED={'translate','replace_path','set_rotation','set_thickness','set_text','remove'}

def require(ok):
    if not ok:raise ValueError('Orden importada inválida, obsoleta o no controlada.')

def review(base_raw,order_raw,baseline_sha256,order_sha256):
    bp,op=ident(base_raw),ident(order_raw)
    require(bp['sha256']==baseline_sha256 and op['sha256']==order_sha256)
    base=decode(base_raw,BASE_CAP);order=decode(order_raw,ORDER_CAP)
    require(isinstance(order,dict) and set(order)=={'schema','baseline_sha256','revision','actions'} and order['schema']=='draft-change-order/v1' and isinstance(order['actions'],list) and all(isinstance(a,dict) and isinstance(a.get('action'),str) and a['action'] in ALLOWED for a in order['actions']))
    proposed=change_order.apply_order(base,order)
    body=canonical({'schema':'imported-draft-order-review/v1','baseline_raw':bp,'order_raw':op,'review':proposed,
                    'preview_only':True,'professional_approval':False,'execution_performed':False,'derivatives_written':False})
    require(len(body)<=PREVIEW_CAP)
    return body,base,order,proposed

def valid_transport(options,sizes):
    return (isinstance(options,dict) and set(options)=={'baseline_sha256','order_sha256','preview_sha256','confirmation_sha256','confirm_documentary_copy'}
            and options['confirm_documentary_copy'] is True and all(full.digest(options[k]) for k in ('baseline_sha256','order_sha256','preview_sha256','confirmation_sha256'))
            and isinstance(sizes,list) and len(sizes)==2 and all(type(n) is int and 0<n<=cap for n,cap in zip(sizes,(BASE_CAP,ORDER_CAP))))

def verify_archive(raw,base,proposed):
    parts=full.read_zip(raw,allow_change_order_review=True)
    require(REVIEW_MEMBER in parts and canonical(full.jsonpart(parts[REVIEW_MEMBER]))==canonical(proposed))
    # Existing strict delta oracle independently reproduces each emitted native
    # member, opens DXF/PDF and validates the complete changed-sheet inventory.
    report,changed,_=full.validate_delta({k:v for k,v in parts.items() if k!=REVIEW_MEMBER},base,proposed['proposed_contract'])
    require(bool(changed))
    return parts,report

def export(base_raw,order_raw,options):
    require(valid_transport(options,[len(base_raw),len(order_raw)]))
    preview,base,order,proposed=review(base_raw,order_raw,options['baseline_sha256'],options['order_sha256'])
    require(ident(preview)['sha256']==options['preview_sha256'] and proposed['confirmation_sha256']==options['confirmation_sha256'])
    require(any(s['status'] in ('new_sheet','regenerate') for s in proposed['delta']['sheets']))
    raw=change_order.export_order(base,order,options['confirmation_sha256'])
    parts=full.read_zip(raw,allow_change_order_review=True)
    # Stored-only transport enables exact bounded browser member verification;
    # preserve native and JSON member bytes, never reserialize those members.
    require(sum(map(len,parts.values()))<full.MAX_ARCHIVE)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_STORED) as z:
        for name,data in sorted(parts.items()):
            info=zipfile.ZipInfo(name);info.external_attr=0o100600<<16;z.writestr(info,data)
    archive=stream.getvalue();parts,report=verify_archive(archive,base,proposed)
    receipt={'schema':'imported-draft-order-delta-receipt/v1','status':'changed_native_documentary_review_required',
             'baseline_raw':ident(base_raw),'order_raw':ident(order_raw),'preview_raw':ident(preview),
             'confirmation_sha256':proposed['confirmation_sha256'],'delta_sha256':report['diff_sha256'],
             'archive':ident(archive),'members':{k:ident(v) for k,v in parts.items()},
             'sheet_actions':[{'level':s['level'],'discipline':s['discipline'],'status':s['status']} for s in report['sheets']],
             'native_delta_replayed':True,'complete_issue':False,'prior_sheet_bytes_verified':False,
             'professional_approval':False,'originals_modified':False,'submission_performed':False,'limitations':LIMITATIONS}
    receipt['receipt_sha256']=ident(canonical(receipt))['sha256'];rb=canonical(receipt)
    require(len(rb)<=RECEIPT_CAP and len(archive)<=full.MAX_ARCHIVE)
    return struct.pack('>I',len(rb))+rb+archive
