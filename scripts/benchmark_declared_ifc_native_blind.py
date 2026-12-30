"""Engineering reproduction of frozen synthetic M52 operator inputs only.

Explicit research operator choices from the stated brief and observed original
identity/handle inventory. Not blind acceptance; no acceptance oracle or raw
drawings written/published.
"""
import argparse,json,sys,time,io,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.core import declared_ifc_native as op, office_titleblock as tb
from app.core.cad_base import read_document
from app.core.cad_revision import sha
from benchmark_combined_stationery_blind import MODEL,TEMPLATE,MODEL_SHA,TEMPLATE_SHA,selection as stationery_selection

# Explicit observed authored occurrences, not a class selector in product.
ARCH=[
 (62,"2NuyVatoLFjeE0P6x7d4Rq","IfcSlab"),
 (80,"0Lk3vs32XEGAgZRuXpOl8D","IfcWall"),(98,"2XOFu$iG95Q8dVdMPjcKZU","IfcWall"),
 (116,"3VVHcqVfX04ekrS35TbNMs","IfcWall"),(134,"0tJ3t9IOX4Cx6S$puL7JBc","IfcWall"),
 (152,"2XMKu7DbT1JvNWSlnGObgG","IfcWall"),(170,"2WiHPNKer3MeWq0jf$aa_G","IfcWall"),
 (188,"3t0xmROUH8K81sDVMyVa6s","IfcWall"),(206,"0kvdCOwxz3CeRxIBw$znuR","IfcColumn")]
EQUIP=[(224,"1cVajliGD1nRhhYNT$JPA4","IfcSanitaryTerminal"),
       (242,"0fhoFr$r98Fg9iT7GU3qHA","IfcSanitaryTerminal"),(260,"3bwANg4vvFig3IkDbQwZvL","IfcFurniture")]
STOREY={"step_id":31,"guid":"3EUqmq_8D2ZPzj2GdcUKHT"}

def declared(rows):return [{"step_id":s,"guid":g,"type":k} for s,g,k in rows]

def run(directory,literal_tags=False):
    source=(directory/MODEL).read_bytes();template=(directory/TEMPLATE).read_bytes()
    assert sha(source)==MODEL_SHA and sha(template)==TEMPLATE_SHA
    started=time.monotonic()
    inv_raw=op.views.inventory(MODEL,source);inv=json.loads(inv_raw)
    assert len([f for f in inv["storeys"] if f["name"]=="ENTREPISO"])==2
    d=op.work.canonical({"schema":op.views.DECLARATION,"source":inv["source"],"inventory_sha256":inv["inventory_sha256"],
        "frame_declaration":{"reference":"Frozen ENC-M52 declared SI local building axes; no transforms","confirm_project_si_coordinates_no_transform":True},
        "views":[{"view_id":"AR","declared_role":"architecture-cut","storey":STOREY,"mode":"section","plane_z":1.2,"band_bottom":0,"band_top":3,
                 "selected_occurrences":declared(ARCH)},
                {"view_id":"EQ","declared_role":"equipment-projection","storey":STOREY,"mode":"projection","plane_z":1.2,"band_bottom":0,"band_top":1.2,
                 "selected_occurrences":declared(EQUIP)}]})
    # Reuse the exact previously observed combined stationery handles and
    # declared strips, sample values all explicitly from the operator brief.
    choice=stationery_selection(op.work.canonical({"inventory_sha256":inv["inventory_sha256"]}))
    select=choice["template_selection"];req=select["request"];req["source_sha256"]=TEMPLATE_SHA;req["declared_paper"]="A3"
    vals={"project_title":"MIRADOR 52","sheet_id":"M52-AR-101","revision":"R0","scale":"1:50","paper":"A3","purpose":"BORRADOR / REVISION"}
    req["fields"]=[{**f,"value":vals[f["role"]]} for f in req["fields"]]
    preview=op.cad_execution.run("office_titleblock_preview",{"request":req},[template])
    spec={"schema":"ifc-office-template/v1","request":req,"confirmation_sha256":preview["confirmation_sha256"],"placement":select["placement"]}
    profile=choice["sheet_profile"];profile["sheets"].append({"level":"NIVEL ACCESO","discipline":"otra","sheet_id":"M52-EQ-101",
            "title":"Planta de ubicacion de equipos","revision":"R0","date":"2026-12-29","prepared_by":"Research operator"})
    # 'otra' is explicitly only an existing presentation palette/layer role;
    # no discipline assignment or sanitary/electrical system inference.
    recipe_obj={"schema":op.RECIPE,"recipe_id":"M52-TWO-VIEWS-RESEARCH","source":inv["source"],
            "inventory_raw":op.work.ident(inv_raw),"declaration_raw":op.work.ident(d),"native_template":{"name":TEMPLATE,**op.work.ident(template)},
            "paper":"A3","scale":50,"native_titleblock":spec,"sheet_profile":profile,
            "view_bindings":[{"view_id":"AR","palette_role":"arquitectura","sheet_id":"M52-AR-101","context_view_ids":[]},
                             {"view_id":"EQ","palette_role":"otra","sheet_id":"M52-EQ-101","context_view_ids":["AR"]}]}
    if literal_tags:
        cat=json.loads(op.tag_labels.catalog(MODEL,source))
        # Three explicitly observed original Tag values and deliberate local
        # research-operator offsets from emitted equipment bbox midpoints.
        # The product never selects these or chooses a default placement.
        labels=[]
        for occurrence,tag,offset in zip(declared(EQUIP),("EQ-L01","EQ-L02","EQ-M01"),([.5,-.55],[.5,-.55],[.8,-.55])):
            labels.append({"view_id":"EQ","occurrence":occurrence,"tag":tag,
                           "placement":{"mode":"bbox_center_offset","offset_m":offset},"height_m":.12})
        recipe_obj["literal_tag_labels"]={"schema":op.tag_labels.LABELS,"tag_catalog_sha256":cat["catalog_sha256"],"labels":labels}
    recipe=op.work.canonical(recipe_obj)
    args=(MODEL,source,inv_raw,d,template,recipe)
    plan=op.plan(*args);p=json.loads(plan);t_plan=time.monotonic()-started
    result={"scope":"engineering reproduction, not blind acceptance","source_sha256":MODEL_SHA,"template_sha256":TEMPLATE_SHA,
            "status":p["status"],"blockers":p["blockers"],"plan_bytes":len(plan),"plan_sha256":sha(plan),"plan_elapsed_seconds":t_plan,
            "no_entrepiso_selected":all(v["view"]["storey"]==STOREY for v in p["geometry_proof"]["views"]),
            "ambiguous_entrepiso_names":2,"professional_approval":False}
    if p["status"]!="ready_for_exact_native_draft_confirmation":return result
    t=time.monotonic();artifact=op.execute(*args,plan,p["confirmation_sha256"]);result["execute_seconds"]=time.monotonic()-t
    t=time.monotonic();receipt_raw=op.verify(*args,plan,p["confirmation_sha256"],artifact);result["verify_seconds"]=time.monotonic()-t
    receipt=json.loads(receipt_raw)
    assert receipt["source_tagged_endpoints_rechecked"] and receipt["counts"]["verified_artifacts"]==4
    result.update(status=receipt["status"],archive_bytes=len(artifact),archive_sha256=sha(artifact),
                  receipt_sha256=receipt["receipt_sha256"],receipt_raw_sha256=sha(receipt_raw),verified_artifacts=receipt["counts"]["verified_artifacts"],
                  whole_source_worker=p["geometry_proof"]["worker_scope"],
                  views=[{"view_id":v["view"]["view_id"],"status":v["status"],"counts":v["counts"]} for v in p["geometry_proof"]["views"]])
    summaries=[]
    with zipfile.ZipFile(io.BytesIO(artifact)) as z:
        m=json.loads(z.read("manifest.json"))
        for s in m["sheets"]:
            doc=read_document(z.read(s["paths"][0]));layout=doc.layouts.get("LAMINA");ins=layout.query("INSERT")[0]
            attrs={a.dxf.tag:a.dxf.text for a in ins.attribs}
            assert attrs=={"PROYECTO":"MIRADOR 52","LAMINA":s["sheet_metadata"]["sheet_id"],"REVISION":"R0","ESCALA":"1:50","PAPEL":"A3","ESTADO":"BORRADOR / REVISION"}
            assert tuple(layout.query("TEXT")[0].dxf.insert)[:2]==(20.,65.)
            tags={(e.dxf.layer,*[t.value for t in e.get_xdata("ARQUITECT")]) for e in doc.modelspace().query("LINE")}
            assert all(t[1]==MODEL_SHA for t in tags)
            expected=set()
            wanted=[v for v in p["geometry_proof"]["views"] if v["view"]["view_id"] in [s["view_id"],*s["context_view_ids"]]]
            for v in wanted:
                palette="arquitectura" if v["view"]["view_id"]=="AR" else "otra"
                for row in v["selected"]:
                    if row["result"]=="emitted":expected.add((palette+"_"+row["type"].upper(),MODEL_SHA,row["guid"],row["step_id"]))
            assert tags==expected and len(doc.modelspace().query("LINE"))==s["segments"]
            if literal_tags:
                text=list(doc.modelspace().query("TEXT"));wanted_labels=s["literal_tag_labels"]
                assert {e.dxf.text for e in text}=={r["tag"] for r in wanted_labels} and len(text)==len(wanted_labels)
                for e in text:
                    row=next(r for r in wanted_labels if r["tag"]==e.dxf.text)
                    assert [t.value for t in e.get_xdata("ARQUITECT")]==[MODEL_SHA,row["occurrence"]["guid"],row["occurrence"]["step_id"]]
                import fitz
                with fitz.open(stream=z.read(s["paths"][1]),filetype="pdf") as pdf:
                    actual=pdf[0].get_text()
                    assert all(r["tag"] in actual for r in wanted_labels)
                    if s["view_id"]=="AR":assert all(t not in actual for t in ("EQ-L01","EQ-L02","EQ-M01"))
            block=doc.blocks.get(ins.dxf.name)
            assert len([e for e in block if e.dxftype() in ("LINE","LWPOLYLINE")])==5
            summaries.append({"sheet_id":attrs["LAMINA"],"view_id":s["view_id"],"context_view_ids":s["context_view_ids"],
                              "native_model_segments":s["segments"],"source_tagged_occurrences":len(tags),
                              "editable_title_attributes":len(attrs),"pdf_endpoint_multiset_rechecked":s["native_pdf_emission"]["endpoint_multiset_rechecked"],
                              "artifact_hashes":s["files"]})
            if literal_tags:summaries[-1]["literal_tags"]=[r["tag"] for r in s["literal_tag_labels"]]
    assert (directory/MODEL).read_bytes()==source and (directory/TEMPLATE).read_bytes()==template
    result.update(sheets=summaries,source_and_template_unchanged=True,raw_artifacts_published=False)
    if literal_tags:result["verified_literal_tag_labels"]=receipt["counts"]["verified_literal_tag_labels"]
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("directory",type=Path);p.add_argument("--literal-tags",action="store_true");a=p.parse_args()
    print(json.dumps(run(a.directory,a.literal_tags),indent=2,ensure_ascii=False))
