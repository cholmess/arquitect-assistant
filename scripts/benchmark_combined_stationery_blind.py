"""Frozen synthetic blind M52 architecture-only subset; no raw outputs committed."""
import argparse,json,sys,time,io
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.core import drawing_order_composer as compose,drawing_production_work_order as work
from app.core.native_reissue import inspect_package
from app.core.cad_revision import sha
from app.core.cad_base import read_document
import fitz

MODEL="mirador52-modelo-A.ifc";TEMPLATE="mirador52-estacioneria-A3.dxf"
MODEL_SHA="00ff014c38796a4481b325e40d81758d47d500ed5bf103995472ea55acf89e96"
TEMPLATE_SHA="93af5fff5fadcbab3ee470a4492455d0ad01a087123c372b3afd71ed578ae3f2"


def selection(inv):
    # Exact research-operator choices from frozen assignment and observed
    # handles. Not a product-generated selection, not professional approval.
    return {"schema":compose.CHOICES,"inventory_sha256":json.loads(inv)["inventory_sha256"],"work_order_id":"M52-AR-SUBSET-RESEARCH",
       "frame_declaration":{"reference":"Frozen ENC-M52 single IFC local building axes; no intermodel alignment","confirm_common_project_coordinates":True},
       "sources":[{"name":MODEL,"discipline":"arquitectura","level_bindings":[{"level":"NIVEL ACCESO","storey_guid":"3EUqmq_8D2ZPzj2GdcUKHT","storey_step_id":31}]}],
       "levels":[{"level":"NIVEL ACCESO","section_z":1.2,"band_bottom":0,"band_top":3}],"scale":50,"paper":"A3","room_tags":False,
       "sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"M52","project_title":"MIRADOR 52","office":"Equipo M52","purpose":"BORRADOR / REVISION",
                        "sheets":[{"level":"NIVEL ACCESO","discipline":"arquitectura","sheet_id":"M52-AR-101","title":"Planta arquitectonica","revision":"R0","date":"2026-12-29","prepared_by":"Research operator"}]},
       "template_selection":{"name":TEMPLATE,"sample_sheet_id":"M52-AR-101",
           "request":{"schema":compose.COMBINED,"layout":"A3_APAISADO","insert_handle":"49","static_text_handles":["3D","3F","41","43","45","47"],
                 "fields":[{"tag":t,"role":r} for t,r in [("PROYECTO","project_title"),("LAMINA","sheet_id"),("REVISION","revision"),("ESCALA","scale"),("PAPEL","paper"),("ESTADO","purpose")]],
                 "confirm_blank_stationery":True,"confirm_paper_mm":True,"paper_geometry_handles":["34","35","36","37","38"],"paper_static_text_handles":["51"],"excluded_paper_handles":["39"],
                 "confirm_standard_font_substitution":False,"confirm_discard_xdata":False},
           "placement":{"schema":"office-sheet-placement-combined/v1","reserved_rect_mm":[269,9,411,63],"viewport_rect_mm":[20,72,400,277],
                 "paper_reserved_rects_mm":[[9,9,411,11],[9,286,411,288],[9,9,11,288],[409,9,411,288],[269,9,411,63],[19,15,240,26]],
                 "draft_warning_insert_mm":[20,65],"confirm_reserved_area":True}}}


def run(directory):
    files={n:(directory/n).read_bytes() for n in (MODEL,TEMPLATE)}
    assert sha(files[MODEL])==MODEL_SHA and sha(files[TEMPLATE])==TEMPLATE_SHA
    started=time.monotonic();inventory=compose.inventory([MODEL],TEMPLATE,files,combined_selection={"layout":"A3_APAISADO","layers":["M52_MARCO","M52_VINETAS","M52_GUIA_NO_IMPRIMIR"]})
    choices=work.canonical(selection(inventory));r=json.loads(compose.compose(inventory,choices,files))
    assert r["status"]=="template_preview_required",r
    ir=r["template_preview"]["template"]
    assert ir["excluded_paper_entities"]==[{"handle":"39","kind":"LWPOLYLINE","layer":"M52_GUIA_NO_IMPRIMIR"}]
    # Benchmark explicitly supplies confirmation after research declarations;
    # no claim of real client confirmation.
    order=compose.compose(inventory,choices,files,r["required_template_confirmation_sha256"])
    plan=work.plan(order,files);p=json.loads(plan)
    result={"source_sha256":MODEL_SHA,"template_sha256":TEMPLATE_SHA,"scope":"architecture-only research subset of frozen synthetic M52 task",
            "full_two_role_request_satisfied":False,"equipment_sheet_generated":False,"ambiguous_entrepiso_selected":False,
            "status":p["status"],"blockers":p["blockers"],"professional_approval":False,
            "plan_bytes":len(plan),"plan_elapsed_seconds":time.monotonic()-started}
    if p["status"]!="ready_for_exact_drawing_confirmation":return result
    start=time.monotonic();artifact=work.execute(order,files,plan,p["confirmation_sha256"]);result["execute_seconds"]=time.monotonic()-start
    start=time.monotonic();receipt=json.loads(work.verify(order,files,plan,p["confirmation_sha256"],artifact));result["verify_seconds"]=time.monotonic()-start
    parsed=inspect_package(artifact);s=parsed["manifest"]["sheets"][0]
    assert len(parsed["sheets"])==1 and s["sheet_metadata"]["sheet_id"]=="M52-AR-101"
    dxf=parsed["files"][next(n for n in s["files"] if n.endswith(".dxf"))];pdf=parsed["files"][next(n for n in s["files"] if n.endswith(".pdf"))]
    doc=read_document(dxf);ins=doc.layouts.get("LAMINA").query("INSERT")[0]
    attrs={a.dxf.tag:a.dxf.text for a in ins.attribs};block=list(doc.blocks.get(ins.dxf.name))
    # Independent coordinate oracle on the selected original direct paper
    # geometry vs native block entities transformed back to paper position.
    orig=read_document(files[TEMPLATE]);layout=orig.layouts.get("A3_APAISADO")
    def canon(kind,e,dx=0.,dy=0.):
        if kind=="LWPOLYLINE":return (kind,tuple((round(x+dx,8),round(y+dy,8)) for x,y in e.get_points("xy")),bool(e.closed))
        if kind=="LINE":return (kind,tuple(round(e.dxf.start[i]+(dx,dy)[i],8) for i in (0,1)),tuple(round(e.dxf.end[i]+(dx,dy)[i],8) for i in (0,1)))
        if kind=="TEXT":return (kind,e.dxf.text,tuple(round(e.dxf.insert[i]+(dx,dy)[i],8) for i in (0,1)))
    base=doc.blocks.get(ins.dxf.name).block.dxf.base_point
    dx,dy=ins.dxf.insert.x-base.x,ins.dxf.insert.y-base.y
    expected=[canon(e.dxftype(),e) for e in layout if e.dxf.handle in {"34","35","36","37","38","51"}]
    actual=[canon(e.dxftype(),e,dx,dy) for e in block if e.dxftype() in ("LINE","LWPOLYLINE","TEXT")]
    from collections import Counter
    assert Counter(expected)<=Counter(actual)
    assert len([x for x in block if x.dxftype() in ("LINE","LWPOLYLINE")])==5
    assert attrs=={"PROYECTO":"MIRADOR 52","LAMINA":"M52-AR-101","REVISION":"R0","ESCALA":"1:50","PAPEL":"A3","ESTADO":"BORRADOR / REVISION"}
    warning=doc.layouts.get("LAMINA").query("TEXT")[0]
    assert warning.dxf.text=="BORRADOR DOCUMENTAL - REVISION PROFESIONAL" and tuple(warning.dxf.insert)[:2]==(20.,65.)
    with fitz.open(stream=pdf,filetype="pdf") as f:
        text=f[0].get_text()
        assert all(v in text for v in attrs.values()) and "BORRADOR DOCUMENTAL" in text
        assert "MIRADOR 52  /  ESTACIONERIA DE OFICINA" in text
        assert "PENDIENTE" not in text
    assert all((directory/n).read_bytes()==b for n,b in files.items())
    result.update(status=receipt["status"],archive_bytes=len(artifact),verified_artifacts=receipt["counts"]["verified_artifacts"],
                  verified_model_lines=receipt["counts"]["model_line_occurrences"],selected_paper_records_exact_coordinates=len(expected),
                  editable_attributes=len(attrs),native_pdf_emission=s["native_pdf_emission"],
                  source_tags_exact=receipt["exact_emitted_source_tags_rechecked"],
                  template_original_bytes_unchanged=True,nonprinting_guide_excluded=True,
                  source_levels_observed=[{"name":x["name"],"step_id":x["step_id"],"guid":x["guid"]} for x in json.loads(inventory)["sources"][0]["storeys"]])
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("directory",type=Path);a=p.parse_args()
    print(json.dumps(run(a.directory),indent=2,ensure_ascii=False))
