"""Reproduce exact original and derivative; compare canonical semantic proof."""
import copy,json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.office_format_triage import router
from app.core import office_literal_register as literal,office_literal_reverify as reverify,release_closure as closure
from tests.test_office_literal_register import workbook,req


def encode(proof):
    return json.dumps(proof,ensure_ascii=False).encode()

def reseal(proof):
    proof["report_sha256"]=closure.digest({k:v for k,v in proof.items() if k!="report_sha256"})
    return proof

SOURCE=b"ID,Value,Unit\nEQ-1,Model-A,u\nEQ-2,Model-B,u\nEQ-3,Model-C,u\n"
REQUEST={"delimiter":",","row_ranges":[[2,3]],"columns":[{"column":"A","label":"ID","kind":"id"},{"column":"B","label":"Model","kind":"literal"},{"column":"C","label":"Unit","kind":"unit"}]}

@pytest.fixture
def example():
    derived,proof=literal.derive("original.csv",SOURCE,REQUEST)
    return derived,proof

def check(source,derived,proof,source_name="original.csv"):
    return reverify.verify(source_name,"new-derivative-name.csv",source,derived,proof if isinstance(proof,bytes) else encode(proof))

def assert_blocked(r,reason):
    assert r["status"]=="literal_derivative_reverification_blocked" and not r["reverified"] and r["failure"]==reason
    assert r["verified_counts"] is None and not r["derived_register_adopted"] and not r["professional_approval_inferred"]
    assert r["reverification_sha256"]==closure.digest({k:v for k,v in r.items() if k!="reverification_sha256"})


def test_exact_original_and_derivative_semantic_proof_reproduced(example):
    derived,proof=example
    a=check(SOURCE,derived,proof)
    assert a["reverified"] and all(a["checks"].values()) and a["verified_counts"]=={"selected_rows":2,"selected_columns":3,"selected_cells":6}
    assert a["source_authority_authenticated"] is False and a["professional_approval_inferred"] is False and a["native_writeback_performed"] is False
    raw=json.dumps(proof,indent=2,sort_keys=True,ensure_ascii=False).encode()
    b=check(SOURCE,derived,raw)
    assert b["reverified"] and b["declared_proof"]==a["declared_proof"] and b["reproduced_proof"]==a["reproduced_proof"]
    assert b["uploaded_proof_bytes_sha256"]!=a["uploaded_proof_bytes_sha256"] and b["reverification_sha256"]!=a["reverification_sha256"]
    assert b["reverification_sha256"]==closure.digest({k:v for k,v in b.items() if k!="reverification_sha256"})
    assert check(SOURCE,derived,raw)==b

def test_native_xlsx_reverification():
    source=workbook();derived,proof=literal.derive("original.xlsx",source,req())
    r=check(source,derived,proof,"original.xlsx")
    assert r["reverified"] and r["verified_counts"]["selected_cells"]==6


def test_source_mismatch_filename_mismatch_and_derivative_lexical_bytes(example):
    derived,proof=example
    assert_blocked(check(SOURCE+b"\n",derived,proof),"source_bytes_mismatch")
    assert_blocked(check(SOURCE,derived,proof,"renamed-original.csv"),"source_name_mismatch")
    # Same CSV semantic records, different exact bytes (BOM, CRLF, extra quoting).
    for changed in (b"\xef\xbb\xbf"+derived,derived.replace(b"\n",b"\r\n"),derived.replace(b"EQ-1",b'"EQ-1"')):
        assert_blocked(check(SOURCE,changed,proof),"derivative_sha_mismatch")


def test_resealed_mismatched_csv_or_scope_still_detected(example):
    derived,proof=example
    changed=derived.replace(b"Model-A",b"Fake")
    proof["derived_csv_sha256"]=closure.sha(changed);reseal(proof)
    r=check(SOURCE,changed,proof)
    assert_blocked(r,"rederived_csv_bytes_mismatch")
    assert r["checks"]["proof_integrity"] and r["checks"]["derivative_declared_sha_match"] and r["checks"]["scope_reproduced"]
    _,other=literal.derive("original.csv",SOURCE,{**REQUEST,"row_ranges":[[3,4]]})
    other["derived_csv_sha256"]=closure.sha(derived);reseal(other)
    r=check(SOURCE,derived,other)
    assert_blocked(r,"rederived_csv_bytes_mismatch")

def test_resealed_cell_evidence_tamper_reproduces_csv_but_not_semantics(example):
    derived,proof=example
    proof["cell_provenance"][0]["cells"][1]["value_sha256"]="0"*64
    reseal(proof);r=check(SOURCE,derived,proof)
    assert_blocked(r,"semantic_provenance_mismatch")
    assert r["checks"]["derivative_bytes_reproduced"] and not r["checks"]["semantic_provenance_reproduced"]

@pytest.mark.parametrize("case",["formula","hidden_row","hidden_col","merge","dup","unicode_formula"])
def test_stale_resealed_original_with_unsafe_selected_cells_abstains(case):
    source=workbook();derived,proof=literal.derive("original.xlsx",source,req())
    altered=workbook(case)
    proof["source_sha256"]=closure.sha(altered);proof["source_bytes"]=len(altered);reseal(proof)
    r=check(altered,derived,proof,"original.xlsx")
    assert_blocked(r,"source_scope_no_longer_admitted")
    assert r["checks"]["source_bytes_match"] and r["checks"]["proof_integrity"] and not r["checks"]["scope_reproduced"]


def test_rehashed_formula_anchor_outside_slice_with_selected_cache_is_not_literal():
    from tests.test_office_literal_register_independent import workbook as base,request,rewrite
    source=base();derived,proof=literal.derive("original.xlsx",source,request())
    altered=rewrite(source,b'<c r="B1" t="inlineStr"><is><t>value</t></is></c>',
                    b'<c r="B1"><f t="array" ref="B1:B3">ROW(B1:B3)</f><v>1</v></c>')
    proof["source_sha256"]=closure.sha(altered);proof["source_bytes"]=len(altered);reseal(proof)
    r=check(altered,derived,proof,"original.xlsx")
    assert_blocked(r,"source_scope_no_longer_admitted")
    assert r["checks"]["proof_integrity"] and r["checks"]["source_bytes_match"] and not r["checks"]["scope_reproduced"]


def test_proof_self_hash_mismatch_and_schema_tamper(example):
    derived,proof=example
    p=copy.deepcopy(proof);p["selection_sha256"]="1"*64
    assert_blocked(check(SOURCE,derived,p),"proof_integrity_mismatch")
    for mut in [
        lambda p:p.update(approved=True),
        lambda p:p.update(source_modified=True),
        lambda p:p.update(selected_rows=True),
        lambda p:p["inventory"].update(extra="unknown"),
        lambda p:p["cell_provenance"][0]["cells"][0].update(output_column=True),
        lambda p:p["cell_provenance"][0]["cells"][0].update(source_coordinate="R9C9"),
        lambda p:p["cell_provenance"][0]["cells"][0].update(extra="unknown"),
    ]:
        p=copy.deepcopy(proof);mut(p);reseal(p)
        assert_blocked(check(SOURCE,derived,p),"proof_invalid_or_unsupported")


@pytest.mark.parametrize("bad",[
    b'{"schema":"a","schema":"b"}',b'{"nest":{"x":1,"x":2}}',
    b'{"v":NaN}',b'{"v":1.0}',b'{"v":12345678901234567890}',
    b'{"value":"\\ud800"}',b'['*40+b'0'+b']'*40,
    b'{"v":1,}',b'\xff',
])
def test_malformed_or_duplicate_json_not_admitted(example,bad):
    derived,_=example
    assert_blocked(check(SOURCE,derived,bad),"proof_invalid_or_unsupported")


def test_maximum_selected_cell_count_proof_still_within_limits():
    source=("ID,Value\n"+"".join(f"EQ-{i},X\n" for i in range(1,2501))).encode()
    req={"delimiter":",","row_ranges":[[2,2501]],"columns":[{"column":"A","label":"ID","kind":"id"},{"column":"B","label":"Value","kind":"literal"}]}
    d,p=literal.derive("original.csv",source,req)
    r=check(source,d,p)
    assert r["reverified"] and r["verified_counts"]["selected_cells"]==5000


def test_multipart_worker_exact_bounds_and_no_parent_parser(monkeypatch,example):
    derived,proof=example
    def parent_no_read(*a,**kw):raise AssertionError("parent must not parse or rederive")
    monkeypatch.setattr(reverify,"verify",parent_no_read);monkeypatch.setattr(reverify,"strict_decode",parent_no_read)
    app=FastAPI();app.include_router(router,prefix="/api/v1/office-format-triage")
    c=TestClient(app);url="/api/v1/office-format-triage/reverify"
    files={"source":("original.csv",SOURCE),"derivative":("derivative.csv",derived),"proof":("proof.json",encode(proof))}
    r=c.post(url,files=files)
    assert r.status_code==200 and r.json()["reverified"] and r.headers["cache-control"]=="no-store",r.text
    files["derivative"]=("derivative.csv",derived+b"\n")
    r=c.post(url,files=files);assert r.status_code==200;assert_blocked(r.json(),"derivative_sha_mismatch")
    files["proof"]=("proof.json",b"x"*(reverify.MAX_PROOF+1))
    assert c.post(url,files=files).status_code==413
