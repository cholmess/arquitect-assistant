"""Offline exact-byte operator plan, confirmed assembly, and receipt replay."""
from collections import Counter
from app.core import contract_full_reissue as full

MAX_RETIRE=32768
MAX_PLAN=256*1024
MAX_RECEIPT=128*1024
SCHEMA='documentary-contract-operator-plan/v1'
RECEIPT='documentary-contract-operator-receipt/v1'


def identity(raw):return {'bytes':len(raw),'sha256':full.sha(raw)}

def checked_inputs(previous,current_raw,delta,retire_raw):
    full.require(all(isinstance(b,bytes) and 0<len(b)<=cap for b,cap in ((previous,full.MAX_ARCHIVE),(current_raw,full.MAX_CONTRACT),(delta,full.MAX_ARCHIVE))), 'Archivos de operador fuera de límites.')
    full.require(retire_raw is None or isinstance(retire_raw,bytes) and 0<len(retire_raw)<=MAX_RETIRE,'Declaración de retiros fuera de límites.')
    current=full.contractpart(current_raw);retire=full.jsonpart(retire_raw) if retire_raw is not None else []
    return current,retire


def plan(previous,current_raw,delta,retire_raw=None):
    current,retired=checked_inputs(previous,current_raw,delta,retire_raw)
    review,prior,old,origins,active,parts,changed,sigs=full.prepare(previous,current,delta,retired)
    # The core review's can_export means retirement confirmation only.
    # Refuse known assembly capacity failures before publishing an operator
    # plan / asking a person to confirm an impossible bounded operation.
    current_sha=full.proposal_id(current)
    projected={current_sha if k in changed else active[k]['origin_contract_sha256'] for k in sigs}
    full.require(len(projected)<=full.MAX_ORIGINS,'Demasiados orígenes históricos activos; prepare un paquete inicial completo nuevo.')
    origin_contracts={**origins,current_sha:current}
    known_bytes=(len(full.canonical(old))+len(full.canonical(current))+len(full.canonical(review))+
                 sum(len(full.canonical(origin_contracts[h])) for h in projected)+
                 sum(len((parts if k in changed else prior)[n]) for k in sigs for n in full.path_names(*k)))
    # Manifest and compression add work; this is a lower bound, not a
    # guarantee of eventual size or CPU capacity.
    full.require(known_bytes<=full.MAX_EXPANDED,'Contenido proyectado excede el límite expandido del operador.')
    full.require(2*len(sigs)+len(projected)+4<=full.MAX_ENTRIES,'Inventario proyectado excede límite de entradas.')
    del prior,old,origins,active,parts,changed,sigs,origin_contracts
    out={'schema':SCHEMA,'status':'documentary_review_required',
         'inputs':{'previous_zip':identity(previous),'current_contract_raw':identity(current_raw),'delta_zip':identity(delta),'retirement_declaration_raw':identity(retire_raw) if retire_raw is not None else None},
         'review':review,'counts':dict(sorted(Counter(a['action'] for a in review['actions']).items())),
         'professional_approval':False,'submission_performed':False,'previous_archive_mutation_performed':False,'automatic_retirement_performed':False,
         'limitations':['Exact local input hashes and standalone compiler replay only; not an authenticated prior issue.',
                        'Review every action and explicitly declare each retirement. Removed sheets are absent only from the new archive; no old file is deleted.',
                        'No design, geometry of a physical building, CAD print fidelity, professional approval or current dossier status verified.']}
    out['operator_confirmation_sha256']=full.proposal_id(out)
    full.require(len(full.canonical(out))<=MAX_PLAN,'Plan de operador excede límite.')
    return full.canonical(out)


def checked_plan(previous,current_raw,delta,retire_raw,plan_raw,confirmation):
    full.require(isinstance(plan_raw,bytes) and 0<len(plan_raw)<=MAX_PLAN,'Plan exacto fuera de límites.')
    expected=plan(previous,current_raw,delta,retire_raw)
    full.require(plan_raw==expected,'El plan no corresponde a los bytes exactos actuales; vuelve a preparar la revisión.')
    p=full.jsonpart(plan_raw)
    full.require(p['review']['can_export'] is True and isinstance(confirmation,str) and confirmation==p['operator_confirmation_sha256'],'Confirma el plan exacto y todos los retiros explícitos antes de ensamblar.')
    return p


def assemble(previous,current_raw,delta,retire_raw,plan_raw,confirmation):
    p=checked_plan(previous,current_raw,delta,retire_raw,plan_raw,confirmation)
    current,retire=checked_inputs(previous,current_raw,delta,retire_raw)
    return full.export(previous,current,delta,retire,p['review']['confirmation_sha256'])


def verify(previous,current_raw,delta,retire_raw,plan_raw,confirmation,output):
    full.require(isinstance(output,bytes) and 0<len(output)<=full.MAX_ARCHIVE,'Archivo completo fuera de límites.')
    regenerated=assemble(previous,current_raw,delta,retire_raw,plan_raw,confirmation)
    full.require(output==regenerated,'El ZIP completo no coincide con reproducción exacta del ensamblaje confirmado.')
    del regenerated
    parts,current,origins,active=full.inspect_prior(output)
    manifest=full.jsonpart(parts[full.MANIFEST]);review=full.jsonpart(parts[full.REVIEW]);p=full.jsonpart(plan_raw)
    # Independent member-byte witness, not a claim of authored source truth.
    previous_parts=full.read_zip(previous);delta_parts=full.read_zip(delta)
    kept=changed=0
    for act in review['actions']:
        key=(act['level'],act['discipline']);names=full.path_names(*key)
        if act['action']=='preserve_exact_prior_bytes':
            full.require(all(parts[n]==previous_parts[n] for n in names),'Artefacto previo conservado difiere.');kept+=1
        elif act['action']=='include_verified_delta':
            full.require(all(parts[n]==delta_parts[n] for n in names),'Artefacto delta difiere.');changed+=1
        else:full.require(act['action']=='retired_review_required' and key not in active and all(n not in parts for n in names),'Retiro incoherente.')
    full.require(kept+changed==len(active),'Inventario activo incoherente.')
    receipt={'schema':RECEIPT,'status':'documentary_review_required','operator_plan_file':identity(plan_raw),'operator_confirmation_sha256':confirmation,
             'inputs':p['inputs'],'full_archive':identity(output),'manifest_sha256':manifest['manifest_sha256'],'core_confirmation_sha256':review['confirmation_sha256'],
             'baseline_revision':manifest['baseline_revision'],'current_revision':manifest['current_revision'],'current_contract_sha256':manifest['current_contract_sha256'],
             'counts':{'active_sheets':len(active),'prior_sheets_preserved':kept,'delta_sheets_included':changed,'active_origin_contracts':len(origins),'retired_sheets':len(manifest['retired_sheets'])},
             'explicit_retirement':manifest['retired_sheets'],'full_archive_bytes_reproduced':True,'active_origin_artifacts_replayed':True,'prior_delta_member_bytes_compared':True,
             'professional_approval':False,'authorship_authenticated':False,'current_project_revision_verified':False,'submission_performed':False,'design_inferred':False,'previous_archive_mutation_performed':False,
             'limitations':['Exact bytes reproduced from supplied local archives and declared standalone contracts; a self-digest is not a signature or authenticated history.',
                            'Active origin compiler replay and prior/delta byte comparison are bounded documentary checks, not physical design, general CAD/PDF visual equivalence or professional approval.',
                            'Keep exact inputs, plan and output separately; attach as received evidence only.']}
    receipt['receipt_sha256']=full.proposal_id(receipt)
    full.require(len(full.canonical(receipt))<=MAX_RECEIPT,'Recibo de operador fuera de límite.')
    return full.canonical(receipt)
