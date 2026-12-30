"""Fixed isolated received-artifact verifier for typed source-view native ZIP."""
import ctypes
import io
import json
import os
from pathlib import Path
import resource
import signal
import stat
import struct
import sys
import zipfile
import zlib

def require(ok,message):
    if not ok:raise ValueError(message)


if __name__=="__main__":
    try:
        require(sys.platform.startswith("linux") and len(sys.argv)==2 and sys.argv[1].isdigit(),"Unverified native verifier parent.")
        pid=int(sys.argv[1]);require(pid>1 and os.getppid()==pid,"Native verifier parent changed.")
        require(ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)==0 and os.getppid()==pid,"Native verifier parent guard unavailable.")
        resource.setrlimit(resource.RLIMIT_CPU,(90,90));resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except Exception:sys.exit(70)

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import declared_ifc_native as op, office_titleblock as tb, office_sheet_composition as office
from app.core import native_model_evidence as model_evidence, native_first_source_evidence as first
from app.core import release_ledger, declared_ifc_tag_labels as tag_labels
from app.core.cad_base import read_document
from app.core.cad_revision import sha,proposal_id
from app.core.native_pdf_vectors import verify as verify_vectors
from app.core.issue_assembly import MAX_CENTRAL_DIRECTORY


def archive_members(raw,p):
    expected={"manifest.json",*[n for s in p["sheets"] for n in s["paths"]]}
    require(isinstance(raw,bytes) and 22<len(raw)<=op.MAX_ARCHIVE and 3<=len(expected)<=2*op.views.MAX_VIEWS+1,
            "Native view archive length/member cap invalid.")
    end=len(raw)-22;require(raw.startswith(b"PK\x03\x04") and raw[end:end+4]==b"PK\x05\x06","Native view ZIP framing invalid.")
    disk,first_disk,on_disk,n,size,offset,comment=struct.unpack_from("<4H2LH",raw,end+4)
    require(disk==first_disk==comment==0 and on_disk==n==len(expected) and 0<size<=MAX_CENTRAL_DIRECTORY and offset+size==end,
            "Native view ZIP directory invalid.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            require(len(infos)==n and sum(i.file_size for i in infos)<=op.MAX_EXPANDED,"Native view ZIP expansion cap.")
            cursor=0;files={}
            for x in infos:
                name=x.filename
                require(name in expected and name not in files and name==x.orig_filename and x.flag_bits==0
                        and not x.extra and not x.comment and not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG)
                        and x.compress_type in (0,8) and 0<x.file_size<=op.MAX_ARCHIVE
                        and (name!="manifest.json" or x.file_size<=op.legacy.MAX_JSON),"Unexpected native view ZIP member.")
                value,cursor=release_ledger._exact_closure_member(raw,x,cursor,offset)
                files[name]=value
            require(set(files)==expected and cursor==offset,"Hidden or missing native view ZIP member.")
            return files
    except (zipfile.BadZipFile,RuntimeError,UnicodeError,OverflowError,struct.error,zlib.error) as e:
        raise ValueError("Native view archive malformed.") from e


def actual_tagged(doc,source_sha,labels_verified=False):
    records=[]
    for e in doc.modelspace():
        if labels_verified and e.dxftype()=="TEXT":continue
        require(e.dxftype()=="LINE" and e.has_xdata("ARQUITECT") and set(e.xdata.data)=={"ARQUITECT"},
                "Native source-view model contains untagged or foreign geometry.")
        tags=list(e.get_xdata("ARQUITECT"))
        require([t.code for t in tags]==[1000,1000,1071] and tags[0].value==source_sha
                and isinstance(tags[1].value,str) and op.views.GUID.fullmatch(tags[1].value) and type(tags[2].value) is int and 0<tags[2].value<=2147483647,
                "Native source-view SHA/GUID/STEP identity invalid.")
        records.append([e.dxf.layer,*[t.value for t in tags],*sorted((model_evidence._point(e.dxf.start),model_evidence._point(e.dxf.end)))])
        require(len(records)<=op.MAX_SEGMENTS,"Native source-view actual segment cap exceeded.")
    return proposal_id(sorted(records)),len(records)


def verify_archive(raw,template,p,plan_raw):
    files=archive_members(raw,p)
    m=op.work.decode(files["manifest.json"],op.legacy.MAX_JSON)
    header=op.manifest_header(p,plan_raw)
    require(isinstance(m,dict) and set(m)==set(header)|{"sheets"} and op.work.canonical({k:v for k,v in m.items() if k!="sheets"})==op.work.canonical(header)
            and isinstance(m["sheets"],list) and len(m["sheets"])==len(p["sheets"]),"Native view archive does not reproduce exact confirmed plan header.")
    spec=p["native_titleblock"];preview=tb.preview(template,spec["request"])
    require(preview["source_sha256"]==p["native_template"]["sha256"]==sha(template)
            and preview["confirmation_sha256"]==spec["confirmation_sha256"] and preview["template"]["paper_mm"]==list(op.compiler.PAPERS[p["paper"]]),
            "Independent native template replay differs.")
    roles={r["role"] for r in preview["template"]["entities"] if r["kind"]=="ATTDEF"}
    require({"sheet_id","revision","scale"}<=roles,"Native template lacks fixed sheet identity roles.")
    checked=[]
    audit_keys={"source_dxf_sha256","output_sha256","original_entities_verified","viewport_handle","native_insert_handle",
                "editable_attributes","content_signature_component","template_confirmation_sha256","limitations"}
    for s,expected in zip(m["sheets"],p["sheets"]):
        require(isinstance(s,dict) and set(s)==set(expected)|{"files","native_titleblock","native_pdf_emission"}
                and op.work.canonical({k:s[k] for k in expected})==op.work.canonical(expected),"Native view sheet differs from source-plan signatures.")
        paths=expected["paths"];require(s["files"]=={x:sha(files[x]) for x in paths},"Native view sheet member hash mismatch.")
        prepared=office.compiler_sheet(spec,(roles,preview),s["sheet_metadata"],p["scale"])
        component=prepared["content_signature_component"];extent=s["extent_m"]
        component["view_center_m"]=[(extent[0]+extent[2])/2,(extent[1]+extent[3])/2]
        require(op.work.canonical(component)==op.work.canonical(s["native_component"]),"Independent native sheet placement differs.")
        audit=s["native_titleblock"]
        require(isinstance(audit,dict) and set(audit)==audit_keys and op.work.digest(audit["source_dxf_sha256"])
                and audit["output_sha256"]==s["files"][paths[0]] and audit["template_confirmation_sha256"]==spec["confirmation_sha256"]
                and op.work.canonical(audit["content_signature_component"])==op.work.canonical(component)
                and audit["limitations"]==["Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación."],
                "Native view titleblock audit contradicted.")
        doc=read_document(files[paths[0]]);layout=doc.layouts.get("LAMINA")
        require(doc.units==6 and tb._paper(layout)==preview["template"]["paper_mm"],"Native view DXF units or paper differ.")
        labelled=p["schema"]==op.TAG_PLAN
        labels=s["literal_tag_labels"] if labelled else []
        actual_model=(tag_labels.verify_dxf(doc,labels,p["source"]) if labelled else
                      model_evidence.actual_model_sha256(doc,{p["source"]["name"]:p["source"]["sha256"]}))
        require(actual_model==s["native_model_sha256"],"Native view model geometry/class/GUID differs.")
        tagged,count=actual_tagged(doc,p["source"]["sha256"],labels_verified=labelled)
        require(tagged==s["source_tagged_endpoint_sha256"] and count==s["segments"],"Native view source-tagged endpoint multiset differs (SHA/GUID/STEP/class).")
        vp=office._viewport(layout,component);ins=list(layout.query("INSERT"))
        require(len(ins)==1 and vp.dxf.handle==audit["viewport_handle"] and ins[0].dxf.handle==audit["native_insert_handle"],"Native viewport or titleblock handle differs.")
        office._verify_native(doc,ins[0],prepared["preview"]["template"])
        # This distinct first-draft format always emits a neutral single
        # generated block, including block-only stationery. The older
        # historical composition oracle intentionally permits resolved
        # equivalent layer appearance and ignores ATTDEF default text.
        # Neither is acceptable for this exact editable first-draft proof.
        require(all(a.dxf.layer=="0" for a in ins[0].attribs)
                and all(e.dxf.layer=="0" and (e.dxftype()!="ATTDEF" or e.dxf.text=="")
                        for e in doc.blocks.get(ins[0].dxf.name)),
                "Native view block layer or editable attribute default changed.")
        legacy_sheet={"discipline":s["palette_role"],"sheet_metadata":s["sheet_metadata"],"native_titleblock":audit,"segments":s["segments"]}
        first.assert_paper(doc,layout,legacy_sheet,prepared)
        marker=verify_vectors(files[paths[1]],doc,component,op.compiler.PAPERS[p["paper"]],expected_palette_only=True)
        require((op.work.canonical(marker)==op.work.canonical(s["native_pdf_emission"]) if labelled else marker==s["native_pdf_emission"]),
                "Native source-view PDF endpoint evidence differs.")
        v=s["primary_view"]
        # Existing first-native PDF stationery oracle accepts an empty rooms
        # source report. Here this is solely an oracle adapter, not an IFC
        # source/discipline inventory or a fabricated manifest.
        layout_context={"source_models":[{"discipline":"arquitectura","room_labels":[]}],"warnings":[],
                        "level":{"level":s["sheet_metadata"]["level"],"section_z":v["plane_z"],"band_bottom":v["band_bottom"],"band_top":v["band_top"]},
                        "extent_m":extent}
        if labels:
            # The exact native stationery frame is independently rebuilt
            # without any model geometry, then explicit Tag text is emitted
            # as a distinct suffix. Strict raw streams/resource grammar and
            # visible text origin, viewport and paint are checked alongside
            # the independently re-read unchanged model endpoint multiset.
            frame=op.compiler.generate_pdf([],extent,s["sheet_metadata"]["level"],s["palette_role"],
                p["scale"],v["plane_z"],v["band_bottom"],v["band_top"],p["paper"],
                sheet_meta=s["sheet_metadata"],native=prepared)
            tag_labels.validate_layout(labels,component)
            tag_labels.verify_pdf(files[paths[1]],frame,labels,component,op.compiler.PAPERS[p["paper"]],s["segments"])
        else:
            first.assert_pdf_stationery(files[paths[1]],layout_context,legacy_sheet,prepared,{"paper":p["paper"],"scale":p["scale"]})
            if prepared["preview"]["template"]["schema"]!=tb.COMBINED_SCHEMA:
                # For this typed archive both stationery modes use the same
                # plain generated PDF grammar (no labels, overlays or transforms).
                # Apply the strict raw stream/resource oracle as well as the
                # semantic endpoint and text proof. A clipping operator can hide
                # a border while leaving MuPDF's extracted geometry unchanged.
                import fitz
                stationery=op.compiler.generate_pdf([],extent,s["sheet_metadata"]["level"],s["palette_role"],
                    p["scale"],v["plane_z"],v["band_bottom"],v["band_top"],p["paper"],
                    sheet_meta=s["sheet_metadata"],native=prepared)
                with fitz.open(stream=files[paths[1]],filetype="pdf") as actual,fitz.open(stream=stationery,filetype="pdf") as wanted:
                    first._assert_combined_pdf_streams(actual,wanted,None,legacy_sheet)
        verified_sheet={"view_id":s["view_id"],"context_view_ids":s["context_view_ids"],"sheet_id":s["sheet_metadata"]["sheet_id"],
                        "source_tagged_endpoint_sha256":tagged,"segments":count,"files":s["files"],"native_pdf_emission":marker}
        if labelled:verified_sheet["literal_tag_labels"]=labels
        checked.append(verified_sheet)
    receipt={"schema":op.TAG_RECEIPT if p["schema"]==op.TAG_PLAN else op.RECEIPT,"status":"received_documentary_review_required","source":p["source"],"native_template":p["native_template"],
             "recipe_raw":p["recipe_raw"],"inventory_raw":p["inventory_raw"],"declaration_raw":p["declaration_raw"],
             "plan_raw":op.work.ident(plan_raw),"archive":op.work.ident(raw),"confirmation_sha256":p["confirmation_sha256"],
             "manifest_sha256":sha(files["manifest.json"]),"geometry_proof_sha256":p["geometry_proof"]["proof_sha256"],"sheets":checked,
             "counts":{"verified_sheets":len(checked),"verified_artifacts":2*len(checked),"source_tagged_segments":sum(x["segments"] for x in checked)},
             "source_tagged_endpoints_rechecked":True,"native_artifacts_semantically_rechecked":True,"source_plan_reproduced":False,
             "pre_titleblock_source_dxf_hash_reproduced":False,"archive_bytes_reproduced":False,
             "professional_approval":False,"authorship_authenticated":False,"alignment_verified":False,"design_inferred":False,
             "legacy_reissue_compatible":False,"submission_performed":False,"limitations":op.LIMITATIONS}
    if p["schema"]==op.TAG_PLAN:
        receipt["literal_tag_label_evidence"]=p["literal_tag_label_evidence"]
        receipt["literal_tags_rechecked"]=True
        receipt["counts"]["verified_literal_tag_labels"]=sum(len(s["literal_tag_labels"]) for s in checked)
    receipt["receipt_sha256"]=proposal_id(receipt)
    out=op.work.canonical(receipt);require(len(out)<=op.MAX_RECEIPT,"Native view receipt cap exceeded.")
    return out


def main():
    prefix=sys.stdin.buffer.read(4);require(len(prefix)==4,"Native view verification header missing.")
    n=struct.unpack("!I",prefix)[0];require(0<n<=op.MAX_PLAN+1024,"Native view verification header cap.")
    raw=sys.stdin.buffer.read(n);require(len(raw)==n,"Native view verification header truncated.")
    h=op.work.decode(raw,op.MAX_PLAN+1024)
    require(op.work.exact(h,("plan","plan_raw","sizes")) and isinstance(h["sizes"],list) and len(h["sizes"])==2
            and all(type(x) is int and x>0 for x in h["sizes"]) and h["sizes"][0]<=op.MAX_DXF and h["sizes"][1]<=op.MAX_ARCHIVE,
            "Native view verification framing invalid.")
    p=h["plan"];plan_raw=op.work.canonical(p)
    require(op.work.ident(plan_raw)==h["plan_raw"] and p["schema"] in (op.PLAN,op.TAG_PLAN) and p["status"]=="ready_for_exact_native_draft_confirmation"
            and p["confirmation_sha256"]==proposal_id({k:v for k,v in p.items() if k!="confirmation_sha256"}),"Native view verification plan invalid.")
    template=sys.stdin.buffer.read(h["sizes"][0]);archive=sys.stdin.buffer.read(h["sizes"][1])
    require(len(template)==h["sizes"][0] and len(archive)==h["sizes"][1] and not sys.stdin.buffer.read(1),"Native view verification data truncated or extra.")
    sys.stdout.buffer.write(b"J"+verify_archive(archive,template,p,plan_raw))


if __name__=="__main__":
    try:main()
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as e:
        sys.stdout.buffer.write(b"E"+op.work.canonical({"error":str(e)[:240]}))
    except Exception:
        sys.stdout.buffer.write(b"E"+op.work.canonical({"error":"Native view verification could not complete within bounds."}))
