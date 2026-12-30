"""Two disjoint authored solids, two independent native orders, no overlay."""
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import ezdxf
import fitz
import ifcopenshell


from app.core import declared_ifc_native as op, office_titleblock as tb

SCRIPTS=Path(__file__).resolve().parents[2]/"scripts"


def standalone(directory, source, template, *, storey, occurrence, role, mode, plane,
               frame, sheet, project, view_id, insert_handle, static_handle):
    """Exercise-only explicit choices, separate native CLI plan and verification."""
    out=directory/view_id
    out.mkdir()
    original=source.read_bytes(); paper=template.read_bytes()
    def run(script,*args):
        r=subprocess.run([sys.executable,str(SCRIPTS/script),*map(str,args)],capture_output=True,timeout=60)
        assert r.returncode==0,r.stderr.decode()
    inventory=out/"inventory.json"
    run("declared_ifc_views.py","inventory",source,"--output",inventory)
    inv=json.loads(inventory.read_bytes())
    declaration=out/"views.json"
    declaration.write_bytes(op.work.canonical({"schema":op.views.DECLARATION,"source":inv["source"],
        "inventory_sha256":inv["inventory_sha256"],
        "frame_declaration":{"reference":frame,"confirm_project_si_coordinates_no_transform":True},
        "views":[{"view_id":view_id,"declared_role":role,"storey":storey,"mode":mode,
                  "plane_z":plane,"band_bottom":0,"band_top":3,"selected_occurrences":[occurrence]}]}))
    req={"schema":"office-native-titleblock/v1","source_sha256":op.sha(paper),"layout":"A3",
         "insert_handle":insert_handle,"static_text_handles":[static_handle],
         "fields":[{"tag":tag,"role":r,"value":value} for tag,r,value in
                   [("ID","sheet_id",sheet["sheet_id"]),("REV","revision",sheet["revision"]),("SCALE","scale","1:50")]],
         "confirm_blank_stationery":True,"confirm_paper_mm":True}
    # Test operator explicitly reviews the synthetic exact stationery.
    preview=tb.preview(paper,req)
    recipe=out/"recipe.json"
    recipe.write_bytes(op.work.canonical({"schema":op.RECIPE,"recipe_id":f"EXERCISE-{view_id}",
        "source":inv["source"],"inventory_raw":op.work.ident(inventory.read_bytes()),
        "declaration_raw":op.work.ident(declaration.read_bytes()),
        "native_template":{"name":template.name,**op.work.ident(paper)},"paper":"A3","scale":50,
        "native_titleblock":{"schema":"ifc-office-template/v1","request":req,
             "confirmation_sha256":preview["confirmation_sha256"],
             "placement":{"schema":"office-sheet-placement/v1","reserved_rect_mm":[295,2,405,50],
                          "viewport_rect_mm":[15,60,405,250],"confirm_reserved_area":True}},
        "sheet_profile":{"schema":"office-sheet-profile/v1",**project,"sheets":[sheet]},
        "view_bindings":[{"view_id":view_id,"palette_role":role,"sheet_id":sheet["sheet_id"],"context_view_ids":[]}]}))
    common=[source,"--inventory",inventory,"--declaration",declaration,"--template",template,"--recipe",recipe]
    plan=out/"plan.json"; archive=out/"draft.zip"; receipt=out/"receipt.json"
    run("declared_ifc_native.py","plan",*common,"--output",plan)
    p=json.loads(plan.read_bytes());assert p["status"]=="ready_for_exact_native_draft_confirmation",p["blockers"]
    assert len(p["sheets"])==1 and p["sheets"][0]["context_view_ids"]==[]
    confirm=p["confirmation_sha256"]
    run("declared_ifc_native.py","execute",*common,"--plan",plan,"--confirm",confirm,"--output",archive)
    run("declared_ifc_native.py","verify",*common,"--plan",plan,"--confirm",confirm,"--artifact",archive,"--output",receipt)
    r=json.loads(receipt.read_bytes())
    assert r["source_plan_reproduced"] and r["source_tagged_endpoints_rechecked"]
    assert r["source"]=={"name":source.name,**op.work.ident(original)}
    assert r["counts"]["verified_sheets"]==1 and r["counts"]["verified_artifacts"]==2
    assert not r["professional_approval"] and not r["submission_performed"]
    prefix=f'views/{view_id}/{sheet["sheet_id"]}'
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())=={"manifest.json",prefix+".dxf",prefix+".pdf"}
        doc=ezdxf.read(io.StringIO(z.read(prefix+".dxf").decode()))
        lines=list(doc.modelspace())
        assert len(lines)==p["sheets"][0]["segments"]==r["counts"]["source_tagged_segments"]
        assert all(e.dxftype()=="LINE" and e.dxf.layer==role+"_"+occurrence["type"].upper() for e in lines)
        assert all([t.value for t in e.get_xdata("ARQUITECT")]==[op.sha(original),occurrence["guid"],occurrence["step_id"]] for e in lines)
        attrs={a.dxf.tag:a.dxf.text for a in doc.layouts.get("LAMINA").query("INSERT")[0].attribs}
        assert attrs=={"ID":sheet["sheet_id"],"REV":sheet["revision"],"SCALE":"1:50"}
        with fitz.open(stream=z.read(prefix+".pdf"),filetype="pdf") as pdf:
            text=pdf[0].get_text()
            assert all(s in text for s in (*attrs.values(),"DOCUMENT","BORRADOR"))
    assert source.read_bytes()==original and template.read_bytes()==paper
    return p,r


def test_disjoint_original_sources_can_produce_independent_drafts(tmp_path):
    sys.path.insert(0,str(SCRIPTS))
    from generate_ordinary_native_training import make_ifc,make_template
    # New public synthetic geometry independently declared; no frozen source copied.
    sources=[tmp_path/"wall.ifc",tmp_path/"pipe.ifc"]
    sources[0].write_bytes(make_ifc("wall.ifc","IfcWall",(0.,0.,0.),5.,.2,3.))
    sources[1].write_bytes(make_ifc("pipe.ifc","IfcPipeSegment",(2.,1.,2.),1.,.1,.1))
    template=tmp_path/"paper.dxf";template.write_bytes(make_template())
    plans=[]
    for source,role,kind,mode,plane,view in zip(sources,["arquitectura","alcantarillado"],["IfcWall","IfcPipeSegment"],
                                            ["section","projection"],[1.2,3.0],["AR","SAN"]):
        model=ifcopenshell.open(str(source))
        # The original synthetic authored entities each have one known occurrence.
        floor,=model.by_type("IfcBuildingStorey");entity,=model.by_type(kind)
        p,r=standalone(tmp_path,source,template,storey={"step_id":floor.id(),"guid":floor.GlobalId},
            occurrence={"step_id":entity.id(),"guid":entity.GlobalId,"type":kind},role=role,mode=mode,plane=plane,
            frame="Synthetic declared local SI frame without transform",view_id=view,
            sheet={"level":"Access","discipline":role,"sheet_id":view+"-01","title":view+" documentary",
                   "revision":"R1","date":"2027-01-02","prepared_by":"Exercise operator"},
            project={"project_code":"P1","project_title":"Disjoint synthetic exercise","office":"Exercise","purpose":"Independent drafts"},
            insert_handle="3F",static_handle="3B")
        plans.append(p)
    a,b=(p["sheets"][0] for p in plans)
    assert a["extent_m"][3]<b["extent_m"][1]  # explicitly nonoverlapping Y bounding boxes
    assert a["native_component"]["view_center_m"]!=b["native_component"]["view_center_m"]
    assert [a["segments"],b["segments"]]==[8,4]
