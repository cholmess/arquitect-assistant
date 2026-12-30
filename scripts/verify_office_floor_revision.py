"""Actual original fictional A/B native revision witness, no selective reissue.

Only the built-in Patio Norte fixture; A/ B are generated independently. The
comparison is read-only. Each typed native archive has its own source/plan
and independent verification. Previous A bytes are never used as current B.
"""
import argparse
import collections
import io
import json
import os
from pathlib import Path
import resource
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"scripts"),str(ROOT/"backend")]
from drawing_production_work_order import destination
from generate_mixed_native_training import write_new_private_dir
import generate_office_floor_demo as demo
from verify_office_floor_demo import qa_inputs, oracle
from app.core import declared_ifc_native as native,mixed_plan_revision as revision,native_reissue
from app.core import drawing_production_work_order as work
from app.core.cad_revision import sha


def _source_change(a,b,ia,ib):
    """Exact independently authored literal IFC entity difference oracle."""
    import ifcopenshell
    assert a[demo.MODEL]!=b[demo.MODEL] and a[demo.TEMPLATE]==b[demo.TEMPLATE]
    assert ia["storey"]==ib["storey"] and ia["frame_declaration"]==ib["frame_declaration"]
    prior=ifcopenshell.file.from_string(a[demo.MODEL].decode())
    current=ifcopenshell.file.from_string(b[demo.MODEL].decode())
    marker=next(r for r in ia["authored_shapes"]["EL"] if r["literal_tag"]=="DEMO-L03")
    step=marker["occurrence"]["step_id"];x,y=prior.by_id(step),current.by_id(step)
    assert x.GlobalId==y.GlobalId==marker["occurrence"]["guid"] and x.Tag==y.Tag=="DEMO-L03"
    assert x.is_a()==y.is_a()=="IfcLightFixture"
    px=x.ObjectPlacement.RelativePlacement.Location;py=y.ObjectPlacement.RelativePlacement.Location
    assert px.id()==py.id() and x.ObjectPlacement.id()==y.ObjectPlacement.id()
    assert tuple(py.Coordinates)==(px.Coordinates[0]+1.,px.Coordinates[1],px.Coordinates[2])
    old={e.id():str(e) for e in prior};new={e.id():str(e) for e in current}
    assert old.keys()==new.keys()
    assert [k for k in old if old[k]!=new[k]]==[px.id()]
    assert all(e.GlobalId==current.by_id(e.id()).GlobalId for e in prior.by_type("IfcRoot"))
    for vid in ("AR","EL","EQ"):
        for x,y in zip(ia["authored_shapes"][vid],ib["authored_shapes"][vid]):
            assert x["occurrence"]==y["occurrence"] and x["literal_tag"]==y["literal_tag"]
            if x["occurrence"]["step_id"]!=step:assert x==y
            else:
                p=x["authored_bbox_m"];q=y["authored_bbox_m"]
                assert q==[round(p[0]+1,8),p[1],round(p[2]+1,8),p[3]]
    return marker["occurrence"]


def _bundle(args):
    name,src,inv,decl,tpl,recipe=args
    plan=native.plan(*args);p=json.loads(plan)
    assert p["status"]=="ready_for_exact_native_draft_confirmation" and p["schema"]==native.TAG_PLAN
    return {"source_name":name,"source":src,"inventory":inv,"declaration":decl,"template":tpl,
            "template_name":demo.TEMPLATE,"recipe":recipe,"plan":plan}


def _produce(bundle,args,idx,prior_archive=None):
    p=json.loads(bundle["plan"])
    if prior_archive is None:
        archive,receipt=native.execute_with_receipt(*args,bundle["plan"],p["confirmation_sha256"])
        independently=native.verify(*args,bundle["plan"],p["confirmation_sha256"],archive)
        assert independently==receipt
    else:
        # Only the exact built-in A source/plan can validate supplied A bytes;
        # no use of this historical archive in B production.
        archive=prior_archive;receipt=native.verify(*args,bundle["plan"],p["confirmation_sha256"],archive)
    actual=oracle(archive,p,receipt,idx)
    return archive,receipt,actual


def _actual_sheet(archive,paths,source):
    """Independent actual DXF endpoints+Tags and PDF vector/word observations."""
    import ezdxf
    import fitz
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        dxf,pdf=(z.read(k) for k in paths)
    lines=collections.defaultdict(list);labels={}
    doc=ezdxf.read(io.StringIO(dxf.decode()))
    for e in doc.modelspace():
        source_sha,guid,step=(x.value for x in e.get_xdata("ARQUITECT"));assert source_sha==source
        if e.dxftype()=="LINE":
            ends=tuple(sorted((tuple(e.dxf.start),tuple(e.dxf.end))))
            lines[guid].append((e.dxf.layer,step,ends))
        elif e.dxftype()=="TEXT":
            assert guid not in labels;labels[guid]=(e.dxf.text,tuple(e.dxf.insert),e.dxf.height,step)
        else:raise AssertionError("Unexpected model-space entity")
    with fitz.open(stream=pdf,filetype="pdf") as p:
        assert len(p)==1
        paths=p[0].get_drawings();words=p[0].get_text("words")
    return {"raw_dxf":dxf,"raw_pdf":pdf,"lines":{k:sorted(v) for k,v in lines.items()},
            "labels":labels,"pdf_vector_records":paths,"pdf_word_records":words}


def verify_revision_pair(prior_archive=None):
    started=time.monotonic();af=demo.files("A");bf=demo.files("B")
    args_a,ia=qa_inputs(af);args_b,ib=qa_inputs(bf)
    marker=_source_change(af,bf,ia,ib)
    a,b=_bundle(args_a),_bundle(args_b);ap,bp=json.loads(a["plan"]),json.loads(b["plan"])
    pairing=work.canonical({"schema":revision.PAIRING,"prior_plan":work.ident(a["plan"]),"current_plan":work.ident(b["plan"]),
                            "confirm_same_project_frame_no_transform":True,
                            "view_pairs":[{"prior_view_id":v,"current_view_id":v} for v in ("AR","EL","EQ")]})
    # Exact read-only independent plan replay first, before any current draft.
    report_raw=revision.compare(a,b,pairing);report=json.loads(report_raw)
    assert report["counts"]=={"paired_views":3,"comparable_selected_scope_pairs":3,"scope_abstained_pairs":0,
                              "unpaired_prior_views":0,"unpaired_current_views":0}
    assert not any(report[k] for k in ("archive_reissue_supported","sheet_bytes_unchanged_verified","model_unchanged_verified",
                                        "drawing_written","professional_approval","alignment_verified","source_replaced"))
    assert report["current_draft_separate_generation_and_review_required"]
    rr={r["prior_view_id"]:r for r in report["view_pairs"]}
    for vid,count in (("AR",12),("EQ",6)):
        assert rr[vid]["selected_status_counts"]=={"same_observed_selected_endpoints":count}
        assert rr[vid]["presentation"]["changed_components"]==[]
    assert rr["EL"]["selected_status_counts"]=={"same_observed_selected_endpoints":5,"changed_observed_selected_endpoints":1}
    changed,= [x for x in rr["EL"]["selected_rows"] if x["status"]=="changed_observed_selected_endpoints"]
    assert changed["guid"]==marker["guid"] and changed["type"]==marker["type"]
    assert changed["label_observation"]["changed_fields"]==["emitted_bbox_m","anchor_m"]
    assert rr["EL"]["presentation"]["sheet_metadata_changed_fields"]==["revision"]
    for vid in ("EL","EQ"):
        ctx=rr[vid]["context_comparison"]
        assert ctx["status"]=="same_declared_context_pairing_order"
        assert ctx["paired_context_observations"][0]["selected_status_counts"]=={"same_observed_selected_endpoints":12}
        assert ctx["context_sheet_content_equivalence_verified"] is False

    aa,ar,asheets=_produce(a,args_a,ia,prior_archive)
    ba,br,bsheets=_produce(b,args_b,ib)
    assert aa!=ba and asheets==bsheets
    # The existing direct-IFC reissue rejects this typed archive; don't
    # convert paths or rewrite manifests to bypass the separate contract.
    try:native_reissue.inspect_package(aa)
    except ValueError:legacy_refused=True
    else:raise AssertionError("Unexpected mixed archive compatibility")
    try:native.verify(*args_b,b["plan"],bp["confirmation_sha256"],aa)
    except ValueError:prior_as_current_refused=True
    else:raise AssertionError("Prior source native bytes admitted as current")
    summaries=[]
    for s,t in zip(ap["sheets"],bp["sheets"]):
        vid=s["view_id"];assert vid==t["view_id"] and s["paths"]==t["paths"]
        x=_actual_sheet(aa,s["paths"],ap["source"]["sha256"])
        y=_actual_sheet(ba,t["paths"],bp["source"]["sha256"])
        changed_guid=[k for k in sorted(x["lines"]) if x["lines"][k]!=y["lines"][k]]
        labels_changed=[k for k in sorted(x["labels"]) if x["labels"][k]!=y["labels"][k]]
        expected=[marker["guid"]] if vid=="EL" else []
        assert x["lines"].keys()==y["lines"].keys() and x["labels"].keys()==y["labels"].keys()
        assert changed_guid==expected and labels_changed==expected
        same_dxf=x["raw_dxf"]==y["raw_dxf"];same_pdf=x["raw_pdf"]==y["raw_pdf"]
        # Different exact source binding in every current DXF. Do not treat
        # an independently regenerated visually identical PDF as retained.
        assert not same_dxf
        vector_equal=x["pdf_vector_records"]==y["pdf_vector_records"]
        words_equal=x["pdf_word_records"]==y["pdf_word_records"]
        assert vector_equal==(vid!="EL") and words_equal==(vid!="EL")
        summaries.append({"view":vid,"selected_status_counts":rr[vid]["selected_status_counts"],
                          "changed_actual_model_endpoint_occurrences":len(changed_guid),
                          "changed_actual_label_positions":len(labels_changed),
                          "same_observed_pdf_vector_records":vector_equal,"same_observed_pdf_word_records":words_equal,
                          "prior_current_dxf_bytes_equal_observed":same_dxf,"prior_current_pdf_bytes_equal_observed":same_pdf,
                          "prior_dxf_sha256":sha(x["raw_dxf"]),"current_dxf_sha256":sha(y["raw_dxf"]),
                          "prior_pdf_sha256":sha(x["raw_pdf"]),"current_pdf_sha256":sha(y["raw_pdf"])})
    result={"synthetic_only":True,"actual_source_entities_changed":1,"paired_views":3,
            "changed_decorative_marker":"DEMO-L03","prior_archive_exactly_reverified":prior_archive is not None,
            "both_archives_independently_verified":True,"legacy_reissue_refused":legacy_refused,
            "prior_archive_as_current_refused":prior_as_current_refused,
            "current_generated_fresh":True,"retained_prior_native_artifacts":0,
            "prior_native_artifacts":6,"current_native_artifacts":6,"sheets":summaries,
            "prior_archive_bytes":len(aa),"current_archive_bytes":len(ba),"wall_seconds":round(time.monotonic()-started,2),
            "professional_approval":False,"rendered_equivalence_verified":False,"archive_reissue_supported":False}
    def files(src,bundle,archive,receipt):
        return src|{k+".json":bundle[k] for k in ("inventory","declaration","recipe","plan")}|{"native-demo.zip":archive,"native-demo-receipt.json":receipt}
    return {"pairing.json":pairing,"revision-register.json":report_raw,"revision-aggregate.json":work.canonical(result)},files(af,a,aa,ar),files(bf,b,ba,br)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    try:
        check=destination(a.out,work.require);os.close(check)
        available=int(next(x.split()[1] for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")))//1024
        if available<3072:raise ValueError("Insufficient local RAM; defer synthetic QA.")
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,)*2);resource.setrlimit(resource.RLIMIT_CPU,(90,90))
        report,prior,current=verify_revision_pair()
        write_new_private_dir(a.out,report)
        write_new_private_dir(a.out/"prior",prior);write_new_private_dir(a.out/"current",current)
        print(report["revision-aggregate.json"].decode())
    except (ValueError,OSError,TypeError,KeyError,AssertionError) as exc:p.exit(1,"Synthetic A/B revision QA refused: "+str(exc)[:240]+"\n")


if __name__=="__main__":main()
