"""Receipt-only selected historical/current review declarations; no source replay."""
import re
from collections import Counter
from app.core import mixed_historical_current_review as review, mixed_plan_revision as revision
from app.core import declared_ifc_native as native, declared_ifc_views as views, sheet_profile
from app.core import drawing_production_work_order as work

KIND='mixed_historical_current_review'
LABEL='Recibo de revisión histórica/actual · artefactos seleccionados'
STATUS='historical_current_documentary_review_reproduced'
SCOPE=('Paquete seleccionado de revisión histórica/actual, no emisión actual ni reemisión nativa. Los miembros HISTORICAL no son bytes de fuente actual. '
       'Sólo se inspeccionó el JSON y su estructura; no se recibieron ni releyeron las fuentes, los dos ZIP nativos, la comparación, el plan, los recibos de origen ni el ZIP de revisión. '
       'Las reproducciones y elecciones de origen son declaraciones previas; no se verifica elegibilidad histórica, geometría, cobertura, vigencia, revisión del proyecto, autoría, diseño o aprobación. Adjuntar conserva únicamente evidencia recibida.')
REQ='Recibo de revisión histórica/actual: estructura, orígenes o alcance declarado incoherente.'
TRUE=('both_original_bundles_reverified','selected_package_member_bytes_reverified','exact_review_archive_bytes_reproduced')
FALSE=('historical_bytes_are_current_source','current_issue','native_reissue_supported','professional_approval','authorship_authenticated','alignment_verified','geometry_outside_selection_compared','source_replaced','retirement_performed','submission_performed')
ORIGIN_FIELDS=('source','plan_raw','archive_raw','receipt_raw','receipt_sha256','inventory_raw','declaration_raw','recipe_raw','native_template','manifest_sha256','source_plan_and_native_artifacts_reverified')
MEMBER_FIELDS=('name','origin','original_member_path','bytes','sha256','source','plan_raw','receipt_raw','receipt_sha256','archive_raw')


def inspect(blob):
    from app.core.receipt_inspector import exact,good,require,result,metric,ref
    r=work.decode(blob,review.MAX_PLAN)
    fields=('schema','status','archive_raw','plan_raw','manifest_raw','comparison_raw','origin_bundles','counts',*TRUE,'members',*FALSE,'limitations','receipt_sha256')
    require(exact(r,fields) and r['schema']==review.RECEIPT and r['status']==STATUS and r['limitations']==review.LIMITATIONS and work.canonical(r)==blob and good(r['receipt_sha256']) and review.proof_id({k:v for k,v in r.items() if k!='receipt_sha256'})==r['receipt_sha256'],REQ)
    require(all(r[k] is True for k in TRUE) and all(r[k] is False for k in FALSE),REQ)
    def pin(x,cap,minimum=1):
        require(exact(x,('bytes','sha256')) and type(x['bytes']) is int and minimum<=x['bytes']<=cap and good(x['sha256']),REQ)
    for k,cap,minimum in (('archive_raw',review.MAX_PACKAGE,23),('plan_raw',review.MAX_PLAN,1),('manifest_raw',review.MAX_MANIFEST,1),('comparison_raw',revision.MAX_REPORT,1)):pin(r[k],cap,minimum)
    bundles=r['origin_bundles'];require(exact(bundles,review.ORIGINS),REQ)
    total=0
    for origin in review.ORIGINS:
        b=bundles[origin];require(exact(b,ORIGIN_FIELDS) and b['source_plan_and_native_artifacts_reverified'] is True and good(b['receipt_sha256']) and good(b['manifest_sha256']),REQ)
        work.source_identity(b['source'],'.ifc',native.compiler.MAX_FILE);require(native.compiler.valid_name(b['source']['name']),REQ)
        work.source_identity(b['native_template'],'.dxf',native.MAX_DXF)
        for k,cap,minsize in (('plan_raw',native.MAX_PLAN,1),('archive_raw',native.MAX_ARCHIVE,23),('receipt_raw',native.MAX_RECEIPT,1),('inventory_raw',views.MAX_JSON,1),('declaration_raw',views.MAX_DECLARATION,1),('recipe_raw',native.MAX_RECIPE,1)):pin(b[k],cap,minsize)
        total+=sum(b[k]['bytes'] for k in ('source','native_template','plan_raw','inventory_raw','declaration_raw','recipe_raw'))
    require(total<revision.MAX_TOTAL,REQ) # missing pairing raw must be nonempty
    c=r['counts'];require(exact(c,('view_pairs','requested_current','requested_historical','blocked_historical_choices','planned_members')) and all(type(v) is int and v>=0 for v in c.values()) and 1<=c['view_pairs']<=views.MAX_VIEWS and c['requested_current']+c['requested_historical']==c['view_pairs'] and c['blocked_historical_choices']==0 and c['planned_members']==2*c['view_pairs'],REQ)
    members=r['members'];require(isinstance(members,list) and len(members)==c['planned_members'],REQ)
    seen_names=set();seen_views=set();seen_sheets=set();actual=Counter();size=22+76+2*len(review.MANIFEST)+r['manifest_raw']['bytes']
    for i in range(0,len(members),2):
        a,p=members[i:i+2]
        require(exact(a,MEMBER_FIELDS) and exact(p,MEMBER_FIELDS) and a['origin'] in review.ORIGINS and p['origin']==a['origin'],REQ)
        origin=a['origin'];b=bundles[origin]
        path=a['original_member_path'];require(isinstance(path,str),REQ)
        match=re.fullmatch(r'views/([^/]+)/([^/]+)\.dxf',path);require(match is not None,REQ)
        view,sheet=match.groups();require(views.TOKEN.fullmatch(view) and sheet_profile.ident(sheet)==sheet and p['original_member_path']==native.sheet_paths(view,sheet)[1],REQ)
        vk=(origin,view.casefold());sk=(origin,sheet.casefold());require(vk not in seen_views and sk not in seen_sheets,REQ);seen_views.add(vk);seen_sheets.add(sk);actual[origin]+=1
        for member in (a,p):
            require(member['name']==origin.lower()+'/'+member['original_member_path'] and member['name'].casefold() not in seen_names,REQ)
            seen_names.add(member['name'].casefold())
            require(all(work.canonical(member[k])==work.canonical(b[k]) for k in ('source','plan_raw','receipt_raw','receipt_sha256','archive_raw')),REQ)
            pin({'bytes':member['bytes'],'sha256':member['sha256']},review.MAX_PACKAGE,5 if member is p else 1)
            size+=76+2*len(member['name'])+member['bytes']
    require(actual['CURRENT']==c['requested_current'] and actual['HISTORICAL']==c['requested_historical'] and size==r['archive_raw']['bytes'],REQ)
    metrics=[metric(label,c[k]) for label,k in (('Pares de vistas declarados','view_pairs'),('Pares CURRENT declarados','requested_current'),('Pares HISTORICAL declarados','requested_historical'),('Miembros DXF/PDF declarados','planned_members'))]
    refs=[ref(label,r[k]['sha256']) for label,k in (('ZIP de revisión declarado','archive_raw'),('Plan de revisión declarado','plan_raw'),('Manifiesto de revisión declarado','manifest_raw'),('Comparación declarada','comparison_raw'))]
    for origin in review.ORIGINS:
        b=bundles[origin]
        refs.extend(ref(origin+' · '+label,b[k]['sha256']) for label,k in (('IFC fuente','source'),('Plantilla nativa','native_template'),('Inventario','inventory_raw'),('Declaración','declaration_raw'),('Receta','recipe_raw'),('Plan nativo','plan_raw'),('ZIP nativo','archive_raw'),('Recibo nativo crudo','receipt_raw')))
        refs.extend((ref(origin+' · Recibo nativo interno',b['receipt_sha256']),ref(origin+' · Manifiesto nativo',b['manifest_sha256'])))
    refs.extend(ref(m['name'],m['sha256']) for m in members)
    return result(KIND,LABEL,r,'receipt_sha256',STATUS,metrics,refs,SCOPE)
