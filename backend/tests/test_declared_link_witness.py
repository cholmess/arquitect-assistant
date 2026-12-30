"""Actual native and Office synthetic producer outputs, no fabricated verifier flags."""
import copy
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import ifcopenshell
import pytest

from app.core import declared_link_witness as op, declared_ifc_native as native, release_closure as closure
from test_declared_ifc_literal_tags import labelled
from test_release_docx import inputs, confirmation


def native_receipt(args, ids, tag):
    name, blob, _, decl, template, recipe = args
    model = ifcopenshell.file.from_string(blob.decode())
    model.by_id(ids[1]["step_id"]).Tag = tag
    source = model.to_string().encode()
    inventory = native.views.inventory(name, source)
    inv = json.loads(inventory)
    d = json.loads(decl)
    d.update(source=inv["source"], inventory_sha256=inv["inventory_sha256"])
    d = native.work.canonical(d)
    r = json.loads(recipe)
    r.update(source=inv["source"], inventory_raw=native.work.ident(inventory), declaration_raw=native.work.ident(d))
    catalog = json.loads(native.tag_labels.catalog(name, source))
    r["literal_tag_labels"]["tag_catalog_sha256"] = catalog["catalog_sha256"]
    r["literal_tag_labels"]["labels"][0]["tag"] = tag
    bundle = (name, source, inventory, d, template, native.work.canonical(r))
    plan = native.plan(*bundle)
    p = json.loads(plan)
    archive, receipt = native.execute_with_receipt(*bundle, plan, p["confirmation_sha256"])
    assert native.verify(*bundle, plan, p["confirmation_sha256"], archive) == receipt
    return receipt


def choice(raw):
    r = json.loads(raw)
    sheet = next(s for s in r["sheets"] if s["literal_tag_labels"])
    label = sheet["literal_tag_labels"][0]
    return {k: label[k] for k in ("source_sha256", "view_id", "occurrence", "tag")} | {"sheet_id": sheet["sheet_id"]}


@pytest.fixture(scope="module")
def packet():
    files, contract, mappings = inputs()
    preview = closure.preview(files, contract, mappings)
    assert len(preview["proposals"]) == 3
    archive = closure.export(files, contract, mappings, confirmation(preview))
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        c = z.read("closure-evidence.json")
    # Existing independent native copy verifier, not a new capability of witness.
    receipt, proof = op.ledger.closure_contents(archive)
    assert receipt == json.loads(c)
    args, ids, _ = labelled(False)
    prior = native_receipt(args, ids, "MX-A")
    current = native_receipt(args, ids, "MX-B")
    req = {"schema": op.REQUEST, "closure_receipt_raw": op.wire.ident(c),
           "current_receipt_raw": op.wire.ident(current), "prior_receipt_raw": op.wire.ident(prior),
           "links": [{"canonical_id": "FX-01", "field": "model", "unit": "texto",
                      "current": choice(current), "prior": choice(prior),
                      "declaration_reference": "Synthetic explicit Tag-to-record relation; not design approval"}]}
    return c, current, prior, req


def compare(packet, mutate=lambda r: None, *, prior=True):
    c,n,p,req = packet
    req = copy.deepcopy(req)
    mutate(req)
    return op.compare(c,n,op.wire.canonical(req),p if prior else None)


def test_actual_three_native_roles_and_two_literal_native_receipts(packet):
    raw = compare(packet)
    r = json.loads(raw)
    assert compare(packet) == raw
    assert r["counts"] == {"links":1,"contract_changes":1,"unlinked_contract_changes":0,
                           "prior_links":1,"required_role_literal_declarations":3}
    row = r["rows"][0]
    assert row["current"]["tag"] == "MX-B" and row["prior"]["tag"] == "MX-A"
    assert row["literal_status"] == "prior_and_current_receipt_literals_match"
    assert {v["role"] for v in row["required_roles"]} == {"schedule","spec_register","boq"}
    assert all(v["current_observed_declared"] == "MX-B" for v in row["required_roles"])
    assert all(r[k] is False for k in op.FALSE_FLAGS)
    assert r["report_sha256"] == closure.digest({k:v for k,v in r.items() if k!="report_sha256"})


def test_current_only_does_not_claim_historical_evidence(packet):
    def mutate(req):
        req["prior_receipt_raw"] = None
        req["links"][0]["prior"] = None
    r = json.loads(compare(packet, mutate, prior=False))
    assert r["counts"]["prior_links"] == 0
    assert r["rows"][0]["literal_status"] == "current_receipt_literals_match_prior_not_compared"


@pytest.mark.parametrize("case", ["stale_pin","float_pin","duplicate","unknown_change","wrong_unit","wrong_tag",
                                  "source","guid","step","bool_step","sheet","view","prior_wrong","prior_missing",
                                  "unused_prior","path","approval","casefold"])
def test_explicit_link_failures(packet, case):
    def mutate(req):
        l=req["links"][0]
        if case=="stale_pin":req["current_receipt_raw"]["sha256"]="0"*64
        elif case=="float_pin":req["current_receipt_raw"]["bytes"]=float(req["current_receipt_raw"]["bytes"])
        elif case=="duplicate":req["links"].append(copy.deepcopy(l))
        elif case=="unknown_change":l["field"]="wrong"
        elif case=="wrong_unit":l["unit"]="m"
        elif case=="wrong_tag":l["current"]["tag"]="MX-A"
        elif case=="source":l["current"]["source_sha256"]="0"*64
        elif case=="guid":l["current"]["occurrence"]["guid"]="0"*22
        elif case=="step":l["current"]["occurrence"]["step_id"]+=1
        elif case=="bool_step":l["current"]["occurrence"]["step_id"]=True
        elif case=="sheet":l["current"]["sheet_id"]="A01"
        elif case=="view":l["current"]["view_id"]="A"
        elif case=="prior_wrong":l["prior"]["tag"]="MX-B"
        elif case=="prior_missing":req["prior_receipt_raw"]=None
        elif case=="unused_prior":l["prior"]=None
        elif case=="path":req["path"]="/etc/passwd"
        elif case=="approval":l["approved"]=True
        elif case=="casefold":l["current"]["tag"]="mx-b"
    with pytest.raises(ValueError):compare(packet,mutate)


@pytest.mark.parametrize("case", ["closure_role_missing","closure_wrong_value","native_flag","native_tag_missing","native_label_source","native_count","native_approval","duplicate_json"])
def test_rehashed_contradictions_still_rejected(packet,case):
    c,n,p,req = packet
    req=copy.deepcopy(req)
    if case.startswith("closure"):
        r=json.loads(c)
        if case=="closure_role_missing":r["verification"]["coverage"].pop()
        else:r["verification"]["coverage"][0]["observed"]="MX-A"
        r["verification"]["preview_sha256"]=closure.digest({k:v for k,v in r["verification"].items() if k!="preview_sha256"})
        r["receipt_sha256"]=closure.digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        c=op.wire.canonical(r);req["closure_receipt_raw"]=op.wire.ident(c)
    elif case=="duplicate_json":
        n=n.replace(b'{',b'{"schema":"wrong",',1);req["current_receipt_raw"]=op.wire.ident(n)
    else:
        r=json.loads(n);s=next(s for s in r["sheets"] if s["literal_tag_labels"])
        if case=="native_flag":r["literal_tags_rechecked"]=False
        elif case=="native_tag_missing":s["literal_tag_labels"]=[]
        elif case=="native_label_source":s["literal_tag_labels"][0]["source_sha256"]="0"*64
        elif case=="native_count":r["counts"]["verified_literal_tag_labels"]+=1
        elif case=="native_approval":r["professional_approval"]=True
        r["receipt_sha256"]=closure.digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        n=op.wire.canonical(r);req["current_receipt_raw"]=op.wire.ident(n)
    with pytest.raises(ValueError):op.compare(c,n,op.wire.canonical(req),p)


def test_cli_exact_replay_and_symlink_refusal(packet,tmp_path):
    c,n,p,req=packet
    paths=[tmp_path/x for x in ("office.json","current.json","prior.json","request.json")]
    for dest,b in zip(paths,(c,n,p,op.wire.canonical(req))):dest.write_bytes(b)
    script=Path(__file__).resolve().parents[2]/"scripts"/"declared_link_witness.py"
    cmd=[sys.executable,str(script),str(paths[0]),str(paths[1]),str(paths[3]),"--prior-native-receipt",str(paths[2])]
    ok=subprocess.run(cmd,capture_output=True,check=True)
    assert ok.stdout==compare(packet)
    alt=tmp_path/"alias.json";alt.symlink_to(paths[1])
    cmd[3]=str(alt)
    bad=subprocess.run(cmd,capture_output=True)
    assert bad.returncode and not bad.stdout
    assert [x.read_bytes() for x in paths]==[c,n,p,op.wire.canonical(req)]


@pytest.mark.parametrize("replacement,unit", [("MX-Z","texto"),("MX-B","unidades")])
def test_valid_but_incompatible_actual_closure_receipt(packet,replacement,unit):
    _,n,p,req=packet
    contract={"approved":True,"approved_by":"Synthetic operator","approval_ref":"TEST",
              "changes":[{"id":"FX-01","field":"model","old":"MX-A","new":replacement,
                          "unit":unit,"required_roles":["schedule"]}]}
    files=[("schedule.csv",b"ID,Value\nFX-01,MX-A\n")]
    maps={"schedule.csv":{"role":"schedule","delimiter":",","id_column":"ID","aliases":{},
                          "fields":{"model":{"value_column":"Value","fixed_unit":unit}}}}
    preview=closure.preview(files,contract,maps)
    archive=closure.export(files,contract,maps,confirmation(preview))
    with zipfile.ZipFile(io.BytesIO(archive)) as z:c=z.read("closure-evidence.json")
    op.receipt_inspector.closure_receipt(json.loads(c))
    req=copy.deepcopy(req);req["closure_receipt_raw"]=op.wire.ident(c)
    with pytest.raises(ValueError):op.compare(c,n,op.wire.canonical(req),p)
