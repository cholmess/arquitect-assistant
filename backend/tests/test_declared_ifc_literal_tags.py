"""Opt-in exact existing IFC occurrence Tag text, typed native artifacts."""
import copy,io,json,zipfile

import ezdxf,fitz,ifcopenshell,pytest

from app.core import declared_ifc_native as op
from app.core import declared_ifc_tag_labels as tags
from test_declared_ifc_native import data


def labelled(combined=True,duplicate=False,nonliteral=False,missing=False):
    args,ids=data(combined);name,blob,_,decl,template,recipe=args
    model=ifcopenshell.file.from_string(blob.decode())
    wall,gear,high,upper=ids
    model.by_id(wall["step_id"]).Tag="WALL-01"
    model.by_id(gear["step_id"]).Tag=None if missing else ("EQ%<FIELD" if nonliteral else "EQ-L01")
    model.by_id(high["step_id"]).Tag="EQ-H01"
    model.by_id(upper["step_id"]).Tag="EQ-L01" if duplicate else "EQ-U01"
    blob=model.to_string().encode();inventory=op.views.inventory(name,blob);inv=json.loads(inventory)
    d=json.loads(decl);d.update(source=inv["source"],inventory_sha256=inv["inventory_sha256"]);decl=op.work.canonical(d)
    cat=json.loads(tags.catalog(name,blob))
    r=json.loads(recipe);r.update(source=inv["source"],inventory_raw=op.work.ident(inventory),declaration_raw=op.work.ident(decl))
    r["literal_tag_labels"]={"schema":tags.LABELS,"tag_catalog_sha256":cat["catalog_sha256"],
                            "labels":[{"view_id":"E","occurrence":gear,"tag":"EQ-L01",
                                       "placement":{"mode":"bbox_center_offset","offset_m":[.2,.5]},"height_m":.12}]}
    return (name,blob,inventory,decl,template,op.work.canonical(r)),ids,cat


@pytest.fixture(scope="module",params=[False,True],ids=["block","combined"])
def completed(request):
    args,ids,cat=labelled(request.param);plan=op.plan(*args);p=json.loads(plan)
    assert p["schema"]==op.TAG_PLAN and p["status"]=="ready_for_exact_native_draft_confirmation"
    out=op.execute(*args,plan,p["confirmation_sha256"])
    return args,ids,cat,plan,p,out


def test_visible_exact_selected_occurrence_tag_in_native_and_pdf(completed):
    args,ids,cat,plan,p,archive=completed
    r=json.loads(op.verify(*args,plan,p["confirmation_sha256"],archive))
    assert r["schema"]==op.TAG_RECEIPT and r["literal_tags_rechecked"] and r["source_plan_reproduced"]
    assert r["counts"]["verified_literal_tag_labels"]==1 and not r["professional_approval"]
    assert p["sheets"][0]["literal_tag_labels"]==[]
    label=p["sheets"][1]["literal_tag_labels"][0]
    assert label["occurrence"]==ids[1] and label["tag"]=="EQ-L01" and label["tag_utf8_sha256"]==op.sha(b"EQ-L01")
    assert label["source_sha256"]==op.sha(args[1])
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        assert json.loads(z.read("manifest.json"))["schema"]==op.TAG_ARCHIVE
        doc=ezdxf.read(io.StringIO(z.read("views/E/E01.dxf").decode()))
        line_count=len(doc.modelspace().query("LINE"));texts=list(doc.modelspace().query("TEXT"))
        assert line_count==p["sheets"][1]["segments"] and len(texts)==1 and texts[0].dxf.text=="EQ-L01"
        assert [t.value for t in texts[0].get_xdata("ARQUITECT")]==[op.sha(args[1]),ids[1]["guid"],ids[1]["step_id"]]
        assert tuple(texts[0].dxf.insert)[:2]==pytest.approx(label["anchor_m"]) and texts[0].dxf.height==pytest.approx(.12)
        with fitz.open(stream=z.read("views/E/E01.pdf"),filetype="pdf") as pdf:
            assert "EQ-L01" in pdf[0].get_text() and "EQ-H01" not in pdf[0].get_text()
        with fitz.open(stream=z.read("views/A/A01.pdf"),filetype="pdf") as pdf:assert "EQ-L01" not in pdf[0].get_text()
    # New label variant does not change selected geometry signatures.
    old=json.loads(args[-1]);old.pop("literal_tag_labels")
    base=json.loads(op.plan(*args[:-1],op.work.canonical(old)))
    assert base["schema"]==op.PLAN and "literal_tag_label_evidence" not in base
    for a,b in zip(base["sheets"],p["sheets"]):
        assert "literal_tag_labels" not in a
        assert a["source_tagged_endpoint_sha256"]==b["source_tagged_endpoint_sha256"] and a["native_model_sha256"]==b["native_model_sha256"]


@pytest.mark.parametrize("change",["wrong_tag","wrong_catalog","wrong_guid","omitted","duplicate_label","out_of_view","bad_height","foreign_view"])
def test_malformed_or_unselected_literal_choice_rejected(change):
    args,ids,cat=labelled();r=json.loads(args[-1]);cfg=r["literal_tag_labels"];row=cfg["labels"][0]
    if change=="wrong_tag":row["tag"]="INVENTED"
    elif change=="wrong_catalog":cfg["tag_catalog_sha256"]="0"*64
    elif change=="wrong_guid":row["occurrence"]["guid"]=ids[0]["guid"]
    elif change=="omitted":row.update(occurrence=ids[2],tag="EQ-H01")
    elif change=="duplicate_label":cfg["labels"].append(copy.deepcopy(row))
    elif change=="out_of_view":row["placement"]={"mode":"absolute_xy","anchor_m":[999,999]}
    elif change=="bad_height":row["height_m"]=.001
    else:row["view_id"]="A"
    with pytest.raises(ValueError):op.plan(*args[:-1],op.work.canonical(r))


@pytest.mark.parametrize("flags",["duplicate","nonliteral","missing"])
def test_source_tag_duplicate_or_unsupported_refuses_catalogue_choice(flags):
    args,ids,cat=labelled(**{flags:True})
    candidate=next(r for r in cat["rows"] if r["step_id"]==ids[1]["step_id"])
    assert candidate["status"]!="explicit_choice_required"
    with pytest.raises(ValueError,match="missing, nonliteral, ambiguous"):op.plan(*args)


def test_conservative_layout_no_overlap_or_outside_viewport():
    component={"viewport_rect_mm":[15,60,405,250],"view_center_m":[0,0],"scale":50}
    label={"tag":"EQ-L01","height_m":.12,"anchor_m":[0,0]}
    with pytest.raises(ValueError,match="collide"):tags.validate_layout([label,{**label,"tag":"EQ-L02"}],component)
    with pytest.raises(ValueError,match="outside"):tags.validate_layout([{**label,"anchor_m":[9.7,0]}],component)


@pytest.mark.parametrize("change",["label_text","label_anchor","label_source","label_xdata_step","label_removed","extra_label","label_pdf_hidden","label_pdf_removed","locked_label_layer","off_label_layer","frozen_label_layer","invisible_label","bad_align","extra_xdata","style_flags","nonboolean_marker"])
def test_resealed_literal_tag_artifact_tampering_refused(completed,change):
    args,ids,cat,plan,p,archive=completed
    with zipfile.ZipFile(io.BytesIO(archive)) as z:parts={n:z.read(n) for n in z.namelist()}
    m=json.loads(parts["manifest.json"]);s=m["sheets"][1]
    if change=="nonboolean_marker":
        path=s["paths"][1]
        s["native_pdf_emission"]["endpoint_multiset_rechecked"]=1
    elif change.startswith("label_pdf"):
        path=s["paths"][1]
        with fitz.open(stream=parts[path],filetype="pdf") as pdf:
            contents=pdf[0].get_contents();last=contents[-1]
            if change=="label_pdf_hidden":pdf.update_stream(last,b"q 0 0 0 0 re W n\n"+pdf.xref_stream(last)+b"\nQ")
            else:pdf.xref_set_key(pdf[0].xref,"Contents","["+" ".join(f"{x} 0 R" for x in contents[:-1])+"]")
            parts[path]=pdf.tobytes()
    else:
        path=s["paths"][0];doc=ezdxf.read(io.StringIO(parts[path].decode()));label=doc.modelspace().query("TEXT")[0]
        if change=="label_text":label.dxf.text="INVENTED"
        elif change=="label_anchor":label.dxf.insert=(label.dxf.insert.x+.2,label.dxf.insert.y,0)
        elif change=="label_source":label.set_xdata("ARQUITECT",[(1000,"0"*64),(1000,ids[1]["guid"]),(1071,ids[1]["step_id"])])
        elif change=="label_xdata_step":label.set_xdata("ARQUITECT",[(1000,op.sha(args[1])),(1000,ids[1]["guid"]),(1071,ids[1]["step_id"]+1)])
        elif change=="label_removed":doc.modelspace().delete_entity(label)
        elif change=="locked_label_layer":doc.layers.get(tags.LAYER).lock()
        elif change=="off_label_layer":doc.layers.get(tags.LAYER).off()
        elif change=="frozen_label_layer":doc.layers.get(tags.LAYER).freeze()
        elif change=="invisible_label":label.dxf.invisible=1
        elif change=="bad_align":label.dxf.halign=1;label.dxf.align_point=(0,0,0)
        elif change=="extra_xdata":doc.appids.new("OTHER");label.set_xdata("OTHER",[(1000,"test")])
        elif change=="style_flags":doc.styles.get("Standard").dxf.flags=1
        else:doc.modelspace().add_text("EXTRA",dxfattribs={"insert":(0,0),"height":.12,"layer":tags.LAYER})
        f=io.StringIO();doc.write(f);parts[path]=f.getvalue().encode(doc.output_encoding)
        s["native_titleblock"]["output_sha256"]=op.sha(parts[path])
    s["files"][path]=op.sha(parts[path]);parts["manifest.json"]=op.work.canonical(m)
    f=io.BytesIO()
    with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    with pytest.raises(ValueError):op.verify_isolated(f.getvalue(),args[4],p,plan)

def test_exact_duplicate_outside_authored_profile_refuses_global_tag():
    args,ids,_=labelled(False)
    model=ifcopenshell.file.from_string(args[1].decode())
    proxy=model.create_entity("IfcBuildingElementProxy",GlobalId=ifcopenshell.guid.new(),Name="Excluded proxy",Tag="EQ-L01")
    blob=model.to_string().encode()
    catalog=json.loads(tags.catalog(args[0],blob))
    assert not any(r["step_id"]==proxy.id() for r in catalog["rows"])
    item=next(r for r in catalog["rows"] if r["step_id"]==ids[1]["step_id"])
    assert item["global_exact_occurrences"]==2 and item["status"]=="ambiguous_occurrence_tag"
    inventory=op.views.inventory(args[0],blob);inv=json.loads(inventory)
    decl=json.loads(args[3]);decl.update(source=inv["source"],inventory_sha256=inv["inventory_sha256"])
    d=op.work.canonical(decl);recipe=json.loads(args[-1])
    recipe.update(source=inv["source"],inventory_raw=op.work.ident(inventory),declaration_raw=op.work.ident(d))
    recipe["literal_tag_labels"]["tag_catalog_sha256"]=catalog["catalog_sha256"]
    with pytest.raises(ValueError,match="missing, nonliteral, ambiguous"):
        op.plan(args[0],blob,inventory,d,args[4],op.work.canonical(recipe))


def test_exact_anchor_declaration_change_revokes_prior_confirmation_even_at_same_position():
    args,_,_=labelled(True)
    before=op.plan(*args);p=json.loads(before)
    anchor=p["sheets"][1]["literal_tag_labels"][0]["anchor_m"]
    recipe=json.loads(args[-1]);row=recipe["literal_tag_labels"]["labels"][0]
    row["placement"]={"mode":"absolute_xy","anchor_m":anchor}
    modified=(*args[:-1],op.work.canonical(recipe))
    after=op.plan(*modified);q=json.loads(after)
    assert q["sheets"][1]["literal_tag_labels"][0]["anchor_m"]==anchor
    assert q["confirmation_sha256"]!=p["confirmation_sha256"]
    with pytest.raises(ValueError,match="inputs changed"):
        op.execute(*modified,before,p["confirmation_sha256"])
