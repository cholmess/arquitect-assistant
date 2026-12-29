"""Bounded local/isolated wrapper; exact provenance and submitted instruction bytes."""
from app.core import manual_literal_change as core,office_literal_reverify as replay,office_literal_register as literal,release_closure as closure
from app.core.office_format_triage import file_format
MAX_PLAN=128*1024
MAX_CHANGE=16*1024
MAX_OUTPUT=256*1024

def require(ok,msg):
    if not ok:raise ValueError(msg)

def valid_transport(action,options,sizes):
    names=('source_name',) if action=='manual_literal_instruction' else ('source_name','revised_name')
    limits=(closure.MAX_BYTES,replay.MAX_PROOF,MAX_CHANGE) if action=='manual_literal_instruction' else (closure.MAX_BYTES,closure.MAX_BYTES,MAX_PLAN)
    if not isinstance(options,dict) or set(options)!=set(names) or len(sizes)!=len(limits) or not all(type(n) is int and 0<n<=limit for n,limit in zip(sizes,limits)):return False
    try:return all(file_format(options[name]) in ('csv','xlsx') and closure.safe_text(options[name],255) for name in names)
    except (ValueError,TypeError):return False

def instruction(name,source,proof_blob,change_blob):
    require(valid_transport('manual_literal_instruction',{'source_name':name},list(map(len,(source,proof_blob,change_blob)))),'Archivos de instrucción fuera de límites.')
    proof=replay.strict_decode(proof_blob);replay.validate_proof(proof)
    _,reproduced=literal.derive(name,source,proof['selection'])
    require(replay.canonical(proof)==replay.canonical(reproduced),'La procedencia no reproduce exactamente la fuente original.')
    change=replay.strict_decode(change_blob)
    report=core.propose(name,source,proof['selection'],change)
    result={'schema':'manual-literal-instruction-transport/v1','proof_file_sha256':closure.sha(proof_blob),'change_file_sha256':closure.sha(change_blob),'instruction':report}
    result['transport_sha256']=closure.digest(result)
    require(len(replay.canonical(report))<=MAX_PLAN,'Instrucción supera límite.')
    return result

def observation(name,source,revised_name,revised,plan_blob):
    require(valid_transport('manual_literal_observation',{'source_name':name,'revised_name':revised_name},list(map(len,(source,revised,plan_blob)))),'Archivos de observación fuera de límites.')
    report=core.verify(name,source,revised_name,revised,plan_blob)
    result={'schema':'manual-literal-observation-transport/v1','instruction_file_sha256':closure.sha(plan_blob),'original_source_bytes':len(source),'current_source_bytes':len(revised),'observation':report}
    result['transport_sha256']=closure.digest(result)
    return result
