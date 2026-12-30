"""Isolated actual received-artifact oracle for a distinct selected IFC draft."""
import ctypes
import os
from pathlib import Path
import resource
import signal
import struct
import sys

if __name__=="__main__":
    try:
        if not (sys.platform.startswith("linux") and len(sys.argv)==2 and sys.argv[1].isdigit()):raise ValueError()
        pid=int(sys.argv[1])
        if pid<=1 or os.getppid()!=pid:raise ValueError()
        if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=pid:raise ValueError()
        resource.setrlimit(resource.RLIMIT_CPU,(90,90))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except Exception:sys.exit(70)

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import large_selected_ifc_native as op, office_titleblock as tb, office_sheet_composition as office
from app.core import native_model_evidence as model_evidence, native_first_source_evidence as first
from app.core.declared_ifc_native_verify_worker import archive_members,actual_tagged
from app.core.cad_base import read_document
from app.core.cad_revision import sha,proposal_id
from app.core.native_pdf_vectors import verify as verify_vectors

require=op.require


def verify_archive(raw,template,p,plan_raw):
    # Reuse only strict physical archive/member and actual model primitives;
    # the expected semantic header is THIS distinct schema, never ordinary.
    files=archive_members(raw,p)
    m=op.work.decode(files["manifest.json"],op.native.legacy.MAX_JSON)
    header=op.manifest_header(p,plan_raw)
    require(op.work.exact(m,(*header,"sheets")) and op.work.canonical({k:m[k] for k in header})==op.work.canonical(header)
            and isinstance(m["sheets"],list) and len(m["sheets"])==len(p["sheets"])==1,
            "Selected native archive differs from exact confirmed plan header.")
    s,expected=m["sheets"][0],p["sheets"][0]
    require(op.work.exact(s,(*expected,"files","native_titleblock","native_pdf_emission")) and
            op.work.canonical({k:s[k] for k in expected})==op.work.canonical(expected),
            "Selected native sheet differs from exact plan signatures.")
    paths=expected["paths"];require(s["files"]=={n:sha(files[n]) for n in paths},"Selected native artifact hash mismatch.")
    spec=p["native_titleblock"];preview=tb.preview(template,spec["request"])
    require(preview["source_sha256"]==p["native_template"]["sha256"]==sha(template)
            and preview["confirmation_sha256"]==spec["confirmation_sha256"]
            and preview["template"]["paper_mm"]==list(op.compiler.PAPERS[p["paper"]]),
            "Independent selected native stationery replay differs.")
    roles={r["role"] for r in preview["template"]["entities"] if r["kind"]=="ATTDEF"}
    purpose=[r for r in preview["template"]["entities"] if r["kind"]=="ATTDEF" and r["role"]=="purpose"]
    require({"sheet_id","revision","scale","purpose"}<=roles and len(purpose)==1 and purpose[0]["value"]==op.PARTIAL_SCOPE
            and s["sheet_metadata"]["purpose"]==op.PARTIAL_SCOPE,"Selected native stationery lacks reviewed visible partial scope.")
    prepared=office.compiler_sheet(spec,(roles,preview),s["sheet_metadata"],p["scale"])
    component=prepared["content_signature_component"];extent=s["extent_m"]
    component["view_center_m"]=[(extent[0]+extent[2])/2,(extent[1]+extent[3])/2]
    require(op.work.canonical(component)==op.work.canonical(s["native_component"]),"Independent native placement differs.")
    audit=s["native_titleblock"]
    audit_keys=("source_dxf_sha256","output_sha256","original_entities_verified","viewport_handle","native_insert_handle",
                "editable_attributes","content_signature_component","template_confirmation_sha256","limitations")
    require(op.work.exact(audit,audit_keys) and op.work.digest(audit["source_dxf_sha256"])
            and audit["output_sha256"]==s["files"][paths[0]]
            and audit["template_confirmation_sha256"]==spec["confirmation_sha256"]
            and op.work.canonical(audit["content_signature_component"])==op.work.canonical(component)
            and audit["limitations"]==["Validación de coordenadas y relectura, no ajuste preciso de texto, apariencia/CTB, impresión, equivalencia visual con PDF, normativa o aprobación."],
            "Selected native titleblock audit contradicted.")
    doc=read_document(files[paths[0]]);layout=doc.layouts.get("LAMINA")
    require(doc.units==6 and tb._paper(layout)==preview["template"]["paper_mm"],"Selected DXF units or paper differ.")
    require(model_evidence.actual_model_sha256(doc,{p["source"]["name"]:p["source"]["sha256"]})==s["native_model_sha256"],
            "Selected native model geometry/class/GUID differs.")
    tagged,count=actual_tagged(doc,p["source"]["sha256"])
    require(tagged==s["source_tagged_endpoint_sha256"] and count==s["segments"]<=op.views.MAX_SEGMENTS,
            "Selected source-tagged endpoint multiset differs (SHA/GUID/STEP/class).")
    vp=office._viewport(layout,component);ins=list(layout.query("INSERT"))
    require(len(ins)==1 and vp.dxf.handle==audit["viewport_handle"] and ins[0].dxf.handle==audit["native_insert_handle"],
            "Selected viewport or titleblock identity differs.")
    office._verify_native(doc,ins[0],prepared["preview"]["template"])
    require(all(a.dxf.layer=="0" for a in ins[0].attribs)
            and all(e.dxf.layer=="0" and (e.dxftype()!="ATTDEF" or e.dxf.text=="")
                    for e in doc.blocks.get(ins[0].dxf.name)),
            "Selected native block layer or editable attribute default changed.")
    attrs=[a.dxf.text for a in ins[0].attribs if a.dxf.tag==purpose[0]["tag"]]
    require(attrs==[op.PARTIAL_SCOPE],"Actual editable partial scope purpose missing.")
    sheet_context={"discipline":s["palette_role"],"sheet_metadata":s["sheet_metadata"],"native_titleblock":audit,
                   "segments":s["segments"]}
    first.assert_paper(doc,layout,sheet_context,prepared)
    marker=verify_vectors(files[paths[1]],doc,component,op.compiler.PAPERS[p["paper"]],expected_palette_only=True)
    require(op.work.canonical(marker)==op.work.canonical(s["native_pdf_emission"]),"Selected PDF endpoint proof differs.")
    v=s["primary_view"]
    # Existing stationery oracle's empty room source is only an adapter for
    # its expected metadata parameters, NOT a second authored IFC source.
    layout_context={"source_models":[{"discipline":"arquitectura","room_labels":[]}],"warnings":[],
                    "level":{"level":s["sheet_metadata"]["level"],"section_z":v["plane_z"],
                             "band_bottom":v["band_bottom"],"band_top":v["band_top"]},"extent_m":extent}
    first.assert_pdf_stationery(files[paths[1]],layout_context,sheet_context,prepared,{"paper":p["paper"],"scale":p["scale"]})
    import fitz
    with fitz.open(stream=files[paths[1]],filetype="pdf") as actual:
        require(op.PARTIAL_SCOPE in actual[0].get_text(),"Actual PDF partial scope purpose missing.")
        if prepared["preview"]["template"]["schema"]!=tb.COMBINED_SCHEMA:
            stationery=op.compiler.generate_pdf([],extent,s["sheet_metadata"]["level"],s["palette_role"],p["scale"],
                v["plane_z"],v["band_bottom"],v["band_top"],p["paper"],sheet_meta=s["sheet_metadata"],native=prepared)
            with fitz.open(stream=stationery,filetype="pdf") as wanted:
                first._assert_combined_pdf_streams(actual,wanted,None,sheet_context)
    r={**op._receipt_header(p,plan_raw,raw),"manifest_sha256":sha(files["manifest.json"]),
       "sheet":{"view_id":s["view_id"],"sheet_id":s["sheet_metadata"]["sheet_id"],"segments":count,
                "source_tagged_endpoint_sha256":tagged,"files":s["files"],"native_pdf_emission":marker},
       "counts":{"verified_sheets":1,"verified_artifacts":2,"source_tagged_segments":count}}
    r["receipt_sha256"]=proposal_id(r)
    result=op.work.canonical(r);require(len(result)<=op.MAX_RECEIPT,"Selected native receipt exceeds cap.")
    return result


def main():
    prefix=sys.stdin.buffer.read(4);require(len(prefix)==4,"Missing selected native verification frame.")
    n=struct.unpack("!I",prefix)[0];require(0<n<=op.MAX_PLAN+1024,"Selected native verification frame exceeds cap.")
    header=sys.stdin.buffer.read(n);require(len(header)==n,"Truncated selected native verification frame.")
    h=op.work.decode(header,op.MAX_PLAN+1024)
    require(op.work.exact(h,("plan","plan_raw","sizes")) and isinstance(h["sizes"],list) and len(h["sizes"])==2
            and all(type(x) is int and x>0 for x in h["sizes"]) and h["sizes"][0]<=op.MAX_DXF
            and h["sizes"][1]<=op.MAX_ARCHIVE,"Selected verification frame invalid.")
    p=h["plan"];plan_raw=op.work.canonical(p)
    require(p["schema"]==op.PLAN and p["status"]=="ready_for_exact_selected_native_confirmation"
            and op.work.ident(plan_raw)==h["plan_raw"] and p["confirmation_sha256"]==proposal_id(
            {k:v for k,v in p.items() if k!="confirmation_sha256"})
            and p["geometry_proof"]["schema"]==op.views.PLAN
            and p["geometry_proof"]["status"]=="ready_for_selected_native_preparation"
            and p["geometry_proof_raw"]==op.work.ident(op.work.canonical(p["geometry_proof"]))
            and p["geometry_proof"]["proof_sha256"]==proposal_id({k:v for k,v in p["geometry_proof"].items() if k!="proof_sha256"})
            and all(p["geometry_proof"][k]==p[k] for k in ("source","inventory_raw","declaration_raw"))
            and p["sheets"][0]["segments"]==p["geometry_proof"]["counts"]["segments"]
            and p["sheets"][0]["primary_view"]==p["geometry_proof"]["view"],
            "Exact selected native preparation plan invalid.")
    template=sys.stdin.buffer.read(h["sizes"][0]);archive=sys.stdin.buffer.read(h["sizes"][1])
    require(len(template)==h["sizes"][0] and len(archive)==h["sizes"][1] and not sys.stdin.buffer.read(1),
            "Selected native verification data truncated or extra.")
    sys.stdout.buffer.write(b"J"+verify_archive(archive,template,p,plan_raw))


if __name__=="__main__":
    try:main()
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,OSError,RecursionError) as exc:
        sys.stdout.buffer.write(b"E"+op.work.canonical({"error":str(exc)[:240]}))
    except Exception:sys.stdout.buffer.write(b'E{"error":"Bounded selected native verification did not complete."}')
