import copy,json
import pytest
from app.core import receipt_inspector as inspector, drawing_production_work_order as ordinary, declared_ifc_native as mixed
from app.core.cad_revision import proposal_id
from test_drawing_production_work_order import scenario
from test_declared_ifc_native import data
from test_declared_ifc_literal_tags import labelled

@pytest.fixture(scope="module",params=["ordinary","mixed","labelled"])
def receipt(request):
    if request.param=="ordinary":
        order,files=scenario();raw=ordinary.canonical(order);p=ordinary.plan(raw,files)
        _,r=ordinary.execute_with_receipt(raw,files,p,json.loads(p)["confirmation_sha256"])
    else:
        args=(labelled()[0] if request.param=="labelled" else data()[0]);p=mixed.plan(*args)
        _,r=mixed.execute_with_receipt(*args,p,json.loads(p)["confirmation_sha256"])
    return r,json.loads(r)

def test_actual_worker_receipt_received_only(receipt):
    raw,r=receipt;out=inspector.inspect(raw)
    from app.core import cad_execution
    assert cad_execution.run("receipt_inspect",{},[raw])==out
    assert out["kind"]=="native_drawing_draft"
    assert out["embedded_digest"]["sha256"]==r["receipt_sha256"]
    assert out["declared_status"]=="received_documentary_review_required"
    assert all(out[x] is False for x in ("professional_approval","source_artifact_bytes_reread","authorship_authenticated","current_project_revision_verified"))
    assert out["metrics"][0]["value"]==r["counts"]["verified_sheets"]

def test_coherent_resealed_contradictions_refused(receipt):
    _,r=receipt
    def mutate(f):
        x=copy.deepcopy(r);f(x);x["receipt_sha256"]=proposal_id({k:v for k,v in x.items() if k!="receipt_sha256"})
        with pytest.raises(ValueError):inspector.inspect(ordinary.canonical(x))
    for f in [
        lambda x:x.update(professional_approval=True),
        lambda x:x.update(source_plan_reproduced=1),
        lambda x:x.update(extra="approved"),
        lambda x:x["archive"].update(bytes=1),
        lambda x:x["plan_raw"].update(bytes=True),
        lambda x:x["plan_raw"].update(sha256=x["archive"]["sha256"]),
        lambda x:x["counts"].update(verified_artifacts=1),
        lambda x:x["sheets"][0].update(surprise=True),
        lambda x:x["sheets"][1].update(sheet_id=x["sheets"][0]["sheet_id"]),
        lambda x:x["sheets"][0]["files"].update({"../foreign.dxf":"a"*64}),
        lambda x:x["sheets"][0]["native_pdf_emission" if "source" in x else "pdf_emission"].update(endpoint_multiset_rechecked=1),
    ]:mutate(f)
    if "source" in r:
        mutate(lambda x:x["sheets"][1].update(context_view_ids=["UNKNOWN"]))
        mutate(lambda x:x["sheets"][1].update(view_id=x["sheets"][0]["view_id"]))
        def impossible_context(x):
            n=x["sheets"][0]["segments"];s=x["sheets"][1]
            x["counts"]["source_tagged_segments"]+=n-s["segments"]
            s["segments"]=s["native_pdf_emission"]["line_occurrences"]=n
        mutate(impossible_context)
    if r["schema"]==mixed.TAG_RECEIPT:
        def change(x):x["sheets"][1]["literal_tag_labels"][0].update(source_sha256="a"*64)
        mutate(change)
        mutate(lambda x:x["literal_tag_label_evidence"].update(selected_labels=2))
        mutate(lambda x:x["sheets"][1]["literal_tag_labels"][0].update(anchor_m=[0,0]))
        mutate(lambda x:x["sheets"][1]["literal_tag_labels"][0].update(tag="FAKE"))
        mutate(lambda x:x["sheets"][1]["literal_tag_labels"][0]["occurrence"].update(type="IfcSpace"))
        mutate(lambda x:x["sheets"][1]["literal_tag_labels"][0]["occurrence"].update(step_id=True))

def test_duplicate_key_rejected(receipt):
    raw,_=receipt
    with pytest.raises(ValueError):inspector.inspect(raw[:-1]+b',"professional_approval":false}')


def test_actual_receipt_rejects_duplicate_member_digests_and_ordinary_budgets(receipt):
    _,r=receipt
    def rejected(x):
        x["receipt_sha256"]=proposal_id({k:v for k,v in x.items() if k!="receipt_sha256"})
        with pytest.raises(ValueError):inspector.inspect(ordinary.canonical(x))
    x=copy.deepcopy(r);f=x["sheets"][0]["files"];a,b=list(f);f[a]=f[b];rejected(x)
    x=copy.deepcopy(r);f=x["sheets"][0]["files"];f[next(iter(f))]=x["manifest_sha256"];rejected(x)
    if r["schema"]!=ordinary.RECEIPT:return
    x=copy.deepcopy(r)
    for s in x["sheets"]:s["pdf_emission"]["line_occurrences"]=200000
    x["counts"]["model_line_occurrences"]=sum(s["pdf_emission"]["line_occurrences"] for s in x["sheets"])
    rejected(x)
    x=copy.deepcopy(r);base=next(s for s in x["sheets"] if s["discipline"]=="arquitectura");own=next(s for s in x["sheets"] if s["discipline"]!="arquitectura")
    own["pdf_emission"]["line_occurrences"]=base["pdf_emission"]["line_occurrences"]
    x["counts"]["model_line_occurrences"]=sum(s["pdf_emission"]["line_occurrences"] for s in x["sheets"])
    rejected(x)
    # Package under 250k but the specialty's own lines exceed its worker cap.
    own["pdf_emission"]["line_occurrences"]=base["pdf_emission"]["line_occurrences"]+100001
    x["counts"]["model_line_occurrences"]=sum(s["pdf_emission"]["line_occurrences"] for s in x["sheets"])
    rejected(x)


def test_singular_context_no_positive_integer_witness_rejected_and_cycle_admitted(receipt):
    _,r=receipt
    if r["schema"]!=mixed.RECEIPT:return
    matrix=[[1,1,0,0,1],[0,1,0,1,1],[1,0,1,1,1],[0,0,0,1,1],[0,1,0,1,1]]
    def reseal(a,b):
        x=copy.deepcopy(r);x["sheets"]=[]
        for i,(row,n) in enumerate(zip(a,b)):
            s=copy.deepcopy(r["sheets"][0]);vid=f"V{i}";sid=f"S{i}"
            s.update(view_id=vid,sheet_id=sid,context_view_ids=[f"V{j}" for j,v in enumerate(row) if v and j!=i],segments=n)
            s["native_pdf_emission"]["line_occurrences"]=n
            s["files"]={f"views/{vid}/{sid}.dxf":ordinary.sha(f"dxf-{i}".encode()),f"views/{vid}/{sid}.pdf":ordinary.sha(f"pdf-{i}".encode())}
            x["sheets"].append(s)
        x["counts"].update(verified_sheets=len(b),verified_artifacts=2*len(b),source_tagged_segments=sum(b))
        x["receipt_sha256"]=proposal_id({k:v for k,v in x.items() if k!="receipt_sha256"})
        return ordinary.canonical(x)
    with pytest.raises(ValueError):inspector.inspect(reseal(matrix,[7,6,5,3,6]))
    # An exact plausible positive primary witness (1,2,3,4,5) must remain
    # admitted structurally, despite a singular context coefficient matrix.
    b=[sum(v*q for v,q in zip(row,[1,2,3,4,5])) for row in matrix]
    assert inspector.inspect(reseal(matrix,b))["kind"]=="native_drawing_draft"
    with pytest.raises(ValueError):inspector.inspect(reseal([[1,0],[0,1]],[60000,60000]))
    assert inspector.inspect(reseal([[1,1],[1,1]],[50000,50000]))["kind"]=="native_drawing_draft"

def test_context_cycles_require_positive_integer_witness():
    from app.core.native_draft_receipt_inspection import primary_counts
    def row(id,ctx,n):return {"view_id":id,"context_view_ids":ctx,"segments":n}
    primary_counts([row("A",["B"],10),row("B",["A"],10)])
    with pytest.raises(ValueError):primary_counts([row("A",["B"],10),row("B",["A"],11)])
    with pytest.raises(ValueError):primary_counts([row("A",["B"],3),row("B",["C"],3),row("C",["A"],3)])
