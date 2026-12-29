"""Licensed external DXF parser sample: adversarial normalization regression.

Source: https://github.com/jscad/sample-files/blob/master/dxf/dxf-parser/floorplan.dxf
License: MIT per https://github.com/jscad/sample-files/blob/master/README.md
No source or derived files redistributed. True architectural scale unknown.

The original benchmark accepted deletion of 24 invalid-owner IDBUFFER
objects. Independent QA found they have retained LAYER_INDEX references.
The expected outcome is now BLOCK, never a normalized file or overlay.
"""
import json,sys,time
from collections import Counter
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.core.cad_execution import run
from app.core.cad_base import parse_document,fingerprints
from app.core.cad_normalization import raw_objects,BUFFER_FIX
from app.core.cad_revision import sha


def benchmark(path):
    source=Path(path).read_bytes()
    digest=sha(source)
    assert digest=='6d761ecb1ab59664425eb1dcc6837a12611536c8e03e3f7855951a76786d159c'
    # Exact known licensed fixture only; no upload or rewrite.
    doc=parse_document(source)
    before=fingerprints(doc)
    audit=doc.audit()
    after=fingerprints(doc)
    _,pairs,records=raw_objects(source)
    targets=set()
    removed=set()
    for fix in audit.fixes:
        match=BUFFER_FIX.fullmatch(fix.message)
        if match:
            handle=match.group(1).upper().encode('ascii')
            targets.add(handle)
            i,j=records[handle]
            removed.update(range(i,j))
    section=kind=b''
    references=Counter()
    for i,(code,value) in enumerate(pairs):
        if code==0:kind=value
        if code==2 and kind==b'SECTION':section=value
        if i not in removed and (320<=code<=369 or 390<=code<=399 or code in (480,481,1005)) and value.strip().upper() in targets:
            references[(section.decode('ascii','replace'),kind.decode('ascii','replace'),code)]+=1
    assert len(targets)==24
    assert references=={('OBJECTS','LAYER_INDEX',360):24}
    start=time.perf_counter()
    try:
        run('normalize_preview',{},[source])
    except ValueError as exc:
        assert 'todavía referenciado' in str(exc),str(exc)
        refusal=str(exc)
    else:
        raise AssertionError('Unsafe normalization accepted retained references.')
    seconds=time.perf_counter()-start
    assert sha(Path(path).read_bytes())==digest
    print(json.dumps({
        'status':'blocked_expected',
        'source_sha256':digest,
        'original_bytes':len(source),
        'audit_fixes':len(audit.fixes),
        'graphical_entities_unchanged_by_in_memory_audit':len(before) if before==after else None,
        'owner_invalid_idbuffers':len(targets),
        'retained_handle_references':[{'section':s,'entity':e,'group_code':c,'count':n} for (s,e,c),n in sorted(references.items())],
        'normalization_preview_seconds':round(seconds,3),
        'refusal':refusal,
        'normalized_bytes_emitted':0,
        'overlay_emitted':False,
        'scope':'Prior graphical fingerprint match did not establish retained metadata integrity. Requires native CAD inspection or a future explicitly read-only workflow. No actual architectural scale validated.'
    },ensure_ascii=False,indent=2))


if __name__=='__main__':benchmark(sys.argv[1])
