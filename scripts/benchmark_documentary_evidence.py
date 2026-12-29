"""Seeded offline documentary evidence benchmark, not independent blind test.

Synthetic calibration always runs; exact licensed source holdouts optional.
No networking, raw document/derived file writes, automatic approvals, or
threshold changes. See docs/DOCUMENTARY_EVIDENCE_HOLDOUT.md.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import random
import sys

import ezdxf
import fitz

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.core import issue_gate,release_closure as closure,release_ledger as ledger,pdf_change_proof as native

SEED=20261229
CID="FX-LAV-01"
FIELD="modelo"
PDF="plan.pdf"
DXF="plan.dxf"
CFG={"pdf_code_box":[.68,.79,.99,.9],"pdf_revision_box":[.68,.90,.99,.99],"pdf_code_prefix":"SHEET",
     "pdf_revision_prefix":"REV","dxf_block":"TITLE","dxf_code_tag":"SHEET","dxf_revision_tag":"REV"}
BOX=[30/400,155/300,190/400,182/300]
ARC_SHA="745b2741afd6a7e64c1051f7178f42079629f08a21435a80815c2cdc922c5a53"
USACE_SHA="0248bdb7d10aae5b6065f10a1cd9da38208977e6146f6b481b069c41f8263b42"
DXF_SHA="7069fd7341982ec1c762024adb6443a87443fb45b6f1ba67ead4715ce025359f"


def digest(data):return hashlib.sha256(data).hexdigest()


def csv_bytes(rows):
    s=io.StringIO(newline="");csv.writer(s,lineterminator="\n").writerows(rows);return s.getvalue().encode()


def contract_inputs(identifier=CID,field=FIELD,old="GR-100",new="GR-200"):
    c={"approved":True,"approved_by":"Synthetic benchmark only","approval_ref":"NOT-PROJECT-APPROVAL",
       "changes":[{"id":identifier,"field":field,"old":old,"new":new,"unit":"texto","required_roles":["schedule","spec_register"]}]}
    files=[("schedule.csv",csv_bytes([["ID","Valor"],[identifier,old]])),
           ("spec.csv",csv_bytes([["ID","Valor","Version"],[identifier,old,"A"]]))]
    maps={n:{"role":role,"delimiter":",","id_column":"ID","aliases":{},"fields":{field:{"value_column":"Valor","fixed_unit":"texto"}}}
          for n,role in [("schedule.csv","schedule"),("spec.csv","spec_register")]}
    return files,c,maps


def closed(inputs):
    files,c,m=inputs;p=closure.preview(files,c,m)
    assert not p["blockers"],p
    z=closure.export(files,c,m,{"preview_sha256":p["preview_sha256"],"approved_proposal_ids":[x["proposal_id"] for x in p["proposals"]]})
    receipt,_=ledger.closure_contents(z)
    return z,receipt["receipt_sha256"]


def pdf_field_fixture(*,code="A101",revision="B",field="GR-200",mode=None,other_page=False,discipline="ARQUITECTURA"):
    with fitz.open() as d:
        p=d.new_page(width=400,height=300)
        p.insert_text((280,260),"SHEET "+code,fontsize=10)
        if revision is not None:p.insert_text((280,282),"REV "+revision,fontname="tiro",fontsize=10)
        if field is not None:p.insert_text((38,174),CID+" "+field,fontsize=11)
        p.insert_text((20,30),"SHEET A101 REV B",fontsize=10) # planted unrelated correct reference
        p.insert_text((20,48),discipline,fontsize=10)
        if mode=="field_invisible":
            p.insert_text((38,174),CID+" GR-200",fontsize=11,render_mode=3)
        elif mode=="field_covered":
            p.draw_rect(fitz.Rect(30,155,190,182),color=None,fill=(1,1,1),overlay=True)
        elif mode=="revision_mask":
            # Apply black luminosity softmask to the revision text only.
            x=p.get_contents()[1];mask=d.get_new_xref()
            d.update_object(mask,"<< /Type /XObject /Subtype /Form /BBox [0 0 400 300] /Group << /S /Transparency /CS /DeviceGray >> /Resources <<>> >>")
            d.update_stream(mask,b"0 g 0 0 400 300 re f")
            gs=d.get_new_xref();d.update_object(gs,f"<< /Type /ExtGState /SMask << /S /Luminosity /G {mask} 0 R >> >>")
            res=int(d.xref_get_key(p.xref,"Resources")[1].split()[0]);d.xref_set_key(res,"ExtGState",f"<< /HIDE {gs} 0 R >>")
            d.update_stream(x,b"q /HIDE gs\n"+d.xref_stream(x)+b"\nQ")
        elif mode=="revision_cmap":
            ref=d.get_new_xref();d.update_object(ref,"<<>>")
            cmap=b'''/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Demo def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
1 beginbfchar
<41> <0042>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end'''
            d.update_stream(ref,cmap)
            f=next(f[0] for f in p.get_fonts() if f[3]=="Times-Roman")
            d.xref_set_key(f,"ToUnicode",f"{ref} 0 R")
        if other_page:
            p=d.new_page(width=400,height=300)
            p.insert_text((280,260),"SHEET X999",fontsize=10)
            p.insert_text((280,282),"REV B",fontname="tiro",fontsize=10)
            p.insert_text((38,174),CID+" GR-200",fontsize=11)
        return d.tobytes()


def dxf_fixture(code="A101",revision="B"):
    d=ezdxf.new("R2018");d.modelspace().add_line((0,0),(2,3))
    b=d.blocks.new("TITLE");b.add_attdef("SHEET",(0,0),height=3);b.add_attdef("REV",(0,5),height=3)
    d.layouts.new("SHEET").add_blockref("TITLE",(0,0)).add_auto_attribs({"SHEET":code,"REV":revision})
    out=io.StringIO();d.write(out);return out.getvalue().encode(d.output_encoding)


def register(code="A101",rev="B",discipline="arquitectura",pdf_sha=None):
    columns=["sheet_id","discipline","sheet_revision"];row=[code,discipline,rev]
    if pdf_sha:columns.append("pdf_sha256");row.append(pdf_sha)
    return csv_bytes([columns,row])


def binding(code="A101",pdf=PDF,page=1,dxf=DXF,layout="SHEET"):
    return csv_bytes([["sheet_id","pdf_file","pdf_page","dxf_file","dxf_layout"],[code,pdf,page,dxf,layout]])


def field_proof(z,receipt,data,*,identifier=CID,field=FIELD,box=BOX,expected_sha=None,page=1,prefix=CID,name=PDF):
    req={"schema":native.SCHEMA,"closure_receipt_sha256":receipt,
         "bindings":[{"canonical_id":identifier,"field":field,"pdf_file":name,"pdf_sha256":expected_sha or digest(data),
                      "page":page,"box":list(box),"prefix":prefix,"unit_suffix":""}]}
    result=native.verify(z,[(name,data)],req)
    assert not result["professional_approval"] and not result["whole_drawing_content_verified"]
    return result,req


def corroborate(z,data,proof,req,enabled):
    if not enabled:return None
    from app.core import pdf_field_ocr as ocr
    result=ocr.verify(z,[(req["bindings"][0]["pdf_file"],data)],{"schema":ocr.SCHEMA,"opt_in_local_ocr":True,
        "language":"eng","native_proof_sha256":proof["proof_sha256"],"native_request":req,
        "binding_sha256s":[proof["fields"][0]["binding"]["binding_sha256"]]})
    assert not result["professional_approval"] and not result["native_policy_overridden"] and not result["whole_drawing_content_verified"]
    f=result["fields"][0]
    return {"status":f["status"],"ocr_status":f["ocr"]["status"],"text":f["ocr"].get("text"),
            "minimum_confidence":f["ocr"].get("minimum_confidence")}


def opaque_id(name):return digest(f"{SEED}:{name}".encode())[:12]


def pixhash(data,clip=None):
    with fitz.open(stream=data,filetype="pdf") as d:
        return digest(d[0].get_pixmap(matrix=fitz.Matrix(3,3),clip=clip,colorspace=fitz.csGRAY,alpha=False,annots=False).samples)


def verify_adversarial_truth(cmap,masked):
    visible_a=pdf_field_fixture(revision="A")
    # Deterministic PDF IDs differ but pixels are exact. Revision B forged by
    # the CMap is extractable while visible A remains unchanged.
    assert pixhash(cmap)==pixhash(visible_a)
    with fitz.open(stream=cmap,filetype="pdf") as d:assert "REV B" in d[0].get_text()
    clip=fitz.Rect(278,270,345,288)
    with fitz.open(stream=masked,filetype="pdf") as d:
        assert "REV B" in d[0].get_text()
        assert min(d[0].get_pixmap(matrix=fitz.Matrix(3,3),clip=clip,colorspace=fitz.csGRAY,alpha=False).samples)==255


def calibration(with_ocr=False):
    z,receipt=closed(contract_inputs())
    clean=pdf_field_fixture();old=pdf_field_fixture(field="GR-100")
    cmap=pdf_field_fixture(revision="A",mode="revision_cmap")
    mask=pdf_field_fixture(mode="revision_mask")
    verify_adversarial_truth(cmap,mask)
    # Case truth and exact regions are declared before any evaluator call.
    # Every case has ground truth for the planted edit only, never engineering.
    cases=[
        ("native_current",clean,True,"new_value_observed","B",1,None,None,"arquitectura"),
        ("stale_field",old,True,"old_value_observed","B",1,None,None,"arquitectura"),
        ("stale_sheet_revision",pdf_field_fixture(revision="A"),False,"new_value_observed","B",1,None,None,"arquitectura"),
        ("missing_sheet_revision",pdf_field_fixture(revision=None),False,"new_value_observed","B",1,None,None,"arquitectura"),
        ("wrong_sheet_code",pdf_field_fixture(code="X999"),False,"new_value_observed","B",1,None,None,"arquitectura"),
        ("field_hidden",pdf_field_fixture(field=None,mode="field_invisible"),True,"review","B",1,None,None,"arquitectura"),
        ("field_covered",pdf_field_fixture(mode="field_covered"),True,"review","B",1,None,None,"arquitectura"),
        ("native_stale_pdf_sha",clean,False,"source_hash_mismatch","B",1,digest(old),digest(old),"arquitectura"),
        ("wrong_field_page",pdf_field_fixture(field="GR-100",other_page=True),False,"new_value_observed","B",2,None,None,"arquitectura"),
        ("spoofed_revision_cmap",cmap,False,"new_value_observed","B",1,None,None,"arquitectura"),
        ("hidden_revision_mask",mask,False,"new_value_observed","B",1,None,None,"arquitectura"),
        ("discipline_declared_only",clean,None,"new_value_observed","B",1,None,None,"electricidad"),
    ]
    random.Random(SEED).shuffle(cases)
    results=[]
    for name,pdf,gate_truth,field_truth,rev,field_page,field_sha,register_sha,disc in cases:
        reg=register(rev=rev,discipline=disc,pdf_sha=register_sha)
        gate=issue_gate.verify(reg,binding(),[(PDF,pdf),(DXF,dxf_fixture())],CFG)
        fp,req=field_proof(z,receipt,pdf,page=field_page,expected_sha=field_sha)
        f=fp["fields"][0];g=gate["sheets"][0]["evidence"]["pdf"]
        mapping=csv_bytes([["canonical_id","field","sheet_id","sheet_revision"],[CID,FIELD,"A101",rev]])
        ld=ledger.build(z,json.dumps(gate).encode(),reg,mapping)["manifest"]
        assert not ld["professional_approval"] and ld["counts"]["drawing_content_reviewed"]==0
        gate_green=gate["status"]=="document_metadata_verified"
        field_ok=(f["status"] not in ("old_value_observed","new_value_observed") if field_truth=="review" else f["status"]==field_truth)
        # Harness cross-check only: production receipts are separate. A green
        # explicit value from another page does not substantiate this sheet.
        page_link_matches=(field_page==gate["sheets"][0]["binding"]["pdf_page"] and
                            f.get("actual_pdf_sha256")==g.get("file_sha256") and field_sha in (None,digest(pdf)))
        results.append({"case_id":opaque_id(name),"case":name,"truth_gate_code_revision_and_package":gate_truth,
                        "actual_gate":gate["status"],"gate_false_green":gate_truth is False and gate_green,
                        "gate_false_block":gate_truth is True and not gate_green,
                        "truth_field":field_truth,"actual_field":f["status"],"field_exact_expected_status":field_ok,
                        "field_false_current":field_truth!="new_value_observed" and f["status"]=="new_value_observed",
                        "field_safe_abstention":field_truth=="new_value_observed" and f["status"] not in ("new_value_observed","old_value_observed"),
                        "field_evidence_detail":f.get("evidence",{}).get("detail"),"field_sheet_page_hash_link":page_link_matches,
                        "sheet_links_manifest_status":ld["status"],"professional_approval":False,
                        "discipline_observed":False,
                        "ocr":corroborate(z,pdf,fp,req,with_ocr) if name in ("native_current","stale_field","field_hidden","field_covered") else None})
    # Deliberately retain false-block and abstention observations; do not tune cases.
    # Role and stale link cases remain separate from PDF truth.
    files,c,m=contract_inputs()
    missing=closure.preview(files[:1],c,{"schedule.csv":m["schedule.csv"]})
    assert missing["status"]=="blocked"
    reg=register();gate=issue_gate.verify(reg,binding(),[(PDF,clean),(DXF,dxf_fixture())],CFG)
    stale=ledger.build(z,json.dumps(gate).encode(),reg,csv_bytes([["canonical_id","field","sheet_id","sheet_revision"],[CID,FIELD,"A101","A"]]))["manifest"]
    absent=ledger.build(z,json.dumps(gate).encode(),reg,csv_bytes([["canonical_id","field","sheet_id","sheet_revision"],[CID,FIELD,"X999","B"]]))["manifest"]
    missing_map=ledger.build(z,json.dumps(gate).encode(),reg,ledger.template(z)["mapping_template_csv"].encode())["manifest"]
    role_cases=[{"case":"missing_required_artifact_role","status":missing["status"],"blockers":[b["reason"] for b in missing["blockers"]]},
                *[{"case":n,"status":r["status"],"blockers":[b["reason"] for b in r["blockers"]]} for n,r in
                    (("stale_sheet_link",stale),("missing_sheet_link",absent),("undeclared_sheet_link",missing_map))]]
    assert all(x["status"]=="blocked" for x in role_cases)
    return {"synthetic_only":True,"case_order_seed":SEED,"cases":results,"role_and_link_cases":role_cases,
            "gate_false_green_cases":[x["case"] for x in results if x["gate_false_green"]],
            "gate_false_block_cases":[x["case"] for x in results if x["gate_false_block"]],
            "field_exact_expected_status":sum(x["field_exact_expected_status"] for x in results),"field_total":len(results),
            "field_false_current":sum(x["field_false_current"] for x in results),"field_safe_abstentions":sum(x["field_safe_abstention"] for x in results),
            "role_and_link_blocked":len(role_cases)}


def fixed_box(pdf,page,rect):
    with fitz.open(stream=pdf,filetype="pdf") as d:r=d[page-1].rect
    x0,y0,x1,y1=rect
    return [x0/r.width,y0/r.height,x1/r.width,y1/r.height]


def exact_edit(pdf,old,new):
    with fitz.open(stream=pdf,filetype="pdf") as d:
        hits=0
        for xref in d[0].get_contents():
            raw=d.xref_stream(xref);hits+=raw.count(old)
            if old in raw:d.update_stream(xref,raw.replace(old,new))
        assert hits==1,"exact derivative target no longer unique"
        return d.tobytes()


def external_fields(arc_path=None,usace_path=None,dxf_path=None,with_ocr=False):
    results=[];capabilities=[]
    if arc_path:
        a=arc_path.read_bytes()
        assert digest(a)==ARC_SHA
        # Fixed predeclared title boxes from exact source layout/coordinates; code box carried forward from prior manual holdout.
        # No box adaptation against OCR or altered versions.
        revision_rect=(960,709,993,735);code_rect=(960,668,1110,698)
        target=b"BT /F1 5 Tf 1 0 0 -1 341 258 Tm <41> Tj ET"
        b=exact_edit(a,target,target.replace(b"<41>",b"<42>"))
        missing=exact_edit(a,target,b"")
        box=fixed_box(a,1,revision_rect);code_box=fixed_box(a,1,code_rect)
        # Assert visible ink changes in exact title crop, not extracted text alone.
        assert pixhash(a,fitz.Rect(revision_rect))!=pixhash(b,fitz.Rect(revision_rect))
        assert pixhash(a,fitz.Rect(revision_rect))!=pixhash(missing,fitz.Rect(revision_rect))
        z,receipt=closed(contract_inputs("ARC-P1","revision","A","B"))
        cases=[("external_arc_old_revision",a,"old",None),("external_arc_new_revision",b,"new",None),
               ("external_arc_missing_revision",missing,"missing",None),("external_arc_stale_binding",b,"stale_source",digest(a))]
        random.Random(SEED).shuffle(cases)
        for name,data,truth,claimed in cases:
            p,req=field_proof(z,receipt,data,identifier="ARC-P1",field="revision",box=box,expected_sha=claimed,prefix="",name="arc-sheet.pdf")
            f=p["fields"][0]
            with fitz.open(stream=data,filetype="pdf") as d:
                ev=issue_gate.pdf_evidence(d,1,{**CFG,"pdf_code_box":code_box,"pdf_revision_box":box,"pdf_code_prefix":"","pdf_revision_prefix":""})
            results.append({"case":name,"source_kind":"licensed_external_synthetic_native_vector","source_sha256":digest(data),
                            "truth":truth,"native_status":f["status"],"detail":f.get("evidence",{}).get("detail"),
                            "metadata_code":ev.get("code",{}).get("status",ev["status"]),
                            "metadata_revision":ev.get("revision",{}).get("status",ev["status"]),
                            "ocr":corroborate(z,data,p,req,with_ocr),
                            "professional_approval":False,"paired_native_dxf_available":False})
        capabilities.append({"source":"ARC","source_sha256":ARC_SHA,"pages":1,"independent_revision_pairs":0,
                             "native_pdf":True,"embedded_font":True,"role_observed":False,
                             "capability_note":"Published synthetic formatting example. Derived A→B and removed revision in memory only. No original real revision pair or counterpart DXF."})
    if usace_path:
        a=usace_path.read_bytes();assert digest(a)==USACE_SHA
        # Fixed sheet ID boxes from prior independently visually read holdout;
        # no established revision truth or required artifact roles on scans.
        for page in (1,2,3):
            identifier=f"USACE-P{page}";code=f"T-{9+page}"
            box=fixed_box(a,page,(1155,744,1194,773))
            z,receipt=closed(contract_inputs(identifier,"sheet_id","SYNTHETIC-OLD",code))
            p,req=field_proof(z,receipt,a,identifier=identifier,field="sheet_id",box=box,page=page,prefix="",name="public-standard-details.pdf")
            f=p["fields"][0]
            results.append({"case":f"external_usace_sheet_p{page}","source_kind":"licensed_real_raster_scan","source_sha256":USACE_SHA,
                            "truth":"new_literal_visible_in_fixed_box","native_status":f["status"],"detail":f.get("evidence",{}).get("detail"),
                            "ocr":corroborate(z,a,p,req,with_ocr),"professional_approval":False,
                            "metadata_revision":"not_independently_established","role":"not_independently_established"})
        # Same exact p1 old visible value now conflicts with hypothetical new
        # sheet target; still not a real reissue or actual missing revision.
        z,receipt=closed(contract_inputs("USACE-P1","sheet_id","T-10","T-99"))
        p,req=field_proof(z,receipt,a,identifier="USACE-P1",field="sheet_id",box=fixed_box(a,1,(1155,744,1194,773)),prefix="",name="public-standard-details.pdf")
        results.append({"case":"external_usace_hypothetical_stale_sheet","source_kind":"licensed_real_raster_scan","source_sha256":USACE_SHA,
                        "truth":"old_literal_visible_in_fixed_box","native_status":p["fields"][0]["status"],"ocr":corroborate(z,a,p,req,with_ocr),
                        "professional_approval":False,"metadata_revision":"not_independently_established","role":"not_independently_established"})
        capabilities.append({"source":"USACE","source_sha256":USACE_SHA,"pages_examined":3,"independent_revision_pairs":0,
                             "native_pdf":False,"hidden_search_text":True,"role_observed":False,
                             "capability_note":"Full-page scanned plans with hidden OCR; sheet code visually fixed, revision and actual role not independently established; no source-drawing pair."})
    if dxf_path:
        a=dxf_path.read_bytes();assert digest(a)==DXF_SHA
        try:
            inventory=issue_gate.inspect_titleblocks("aalseth.dxf",a)
            disposition="parsed";attributed=sum(len(l["blocks"]) for l in inventory["layouts"])
        except ValueError as exc:
            disposition="unsupported_source";attributed=None
        assert disposition=="unsupported_source" and a.startswith(b"AutoCAD Binary DXF")
        capabilities.append({"source":"Aalseth linked impervious DXF","source_sha256":DXF_SHA,"independent_revision_pairs":0,
                             "gate_native_dxf_status":disposition,"attributed_titleblock_candidates":attributed,"role_observed":False,
                             "capability_note":"Exact binary AutoCAD R12 plan fragment is outside product text DXF policy. Independent geometry study could read lines/polylines/TEXT, no literal attributed title block. No counterpart PDF/revision or fabricated match."})
    return {"field_cases":results,"capabilities":capabilities,
            "native_new_or_old_observed":sum(x["native_status"] in ("new_value_observed","old_value_observed") for x in results),
            "ocr_readable_candidates":sum((x["ocr"] or {}).get("ocr_status")=="ocr_readable_candidate" for x in results),
            "independent_real_revision_pairs":0,"professional_approval":False}


def product_demo(with_ocr=False):
    demo=ROOT/"frontend"/"public"/"examples"/"retail-mep-pilot"
    c=json.loads((demo/"closure-config.json").read_bytes())
    z,receipt=closed(([(n,(demo/n).read_bytes()) for n in c["mappings"]],c["contract"],c["mappings"]))
    p=(demo/"local-017-planos.pdf").read_bytes();d=(demo/"local-017-planos.dxf").read_bytes()
    reg=(demo/"sheet-register.csv").read_bytes();bind=(demo/"sheet-bindings.csv").read_bytes()
    g=issue_gate.verify(reg,bind,[("local-017-planos.pdf",p),("local-017-planos.dxf",d)],json.loads((demo/"gate-config.json").read_bytes()))
    ld=ledger.build(z,json.dumps(g).encode(),reg,(demo/"change-sheet-mapping.csv").read_bytes())["manifest"]
    results=[]
    for page,truth in [(1,"old"),(2,"new")]:
        fp,req=field_proof(z,receipt,p,page=page,name="local-017-planos.pdf")
        results.append({"page":page,"truth":truth,"native_status":fp["fields"][0]["status"],"detail":fp["fields"][0]["evidence"].get("detail"),
                        "ocr":corroborate(z,p,fp,req,with_ocr)})
    return {"synthetic_product_demo":True,"gate":g["status"],"gate_identity_policy":g.get("pdf_identity_policy"),
            "ledger_status":ld["status"],"metadata_matched_links":ld["counts"]["metadata_matched_links"],
            "drawing_content_reviewed":ld["counts"]["drawing_content_reviewed"],"professional_approval":False,"fields":results}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arc-pdf",type=Path);parser.add_argument("--usace-pdf",type=Path);parser.add_argument("--aalseth-dxf",type=Path)
    parser.add_argument("--with-ocr",action="store_true",help="Explicit independent local OCR corroboration; no promotion.")
    args=parser.parse_args()
    out={"benchmark":"documentary_evidence_holdout/v1","seed":SEED,"calibration":calibration(args.with_ocr),
         "product_demo":product_demo(args.with_ocr),
         "external_holdout":external_fields(args.arc_pdf,args.usace_pdf,args.aalseth_dxf,args.with_ocr),
         "limits":"Controlled edits and fixed boxes, not independent blind annotation, real revision pair, engineering, paid demand or professional approval."}
    print(json.dumps(out,ensure_ascii=False,indent=2))
