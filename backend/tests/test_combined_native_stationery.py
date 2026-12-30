import copy,io,zipfile,json
import ezdxf,fitz,pytest
from app.core import office_titleblock as tb,office_sheet_composition as sheet,plan_compiler as compiler
from app.core.cad_revision import sha
from app.core.native_reissue import inspect_package,preview_reissue,export_reissue
from app.core.native_first_source_evidence import assert_pdf_stationery
from test_native_ifc_compiler import fixture


def combined_template():
    doc=ezdxf.new("R2018");doc.units=4;layout=doc.layouts.new("PAPER");layout.page_setup(size=(420,297),units="mm")
    doc.layers.new("GUIDE",dxfattribs={"plot":0})
    border=layout.add_lwpolyline([(10,10),(410,10),(410,287),(10,287)],close=True)
    outline=layout.add_lwpolyline([(260,10),(410,10),(410,60),(260,60)],close=True)
    grid=layout.add_line((260,35),(410,35))
    static=layout.add_text("OFFICE STATIONERY",height=2.5,dxfattribs={"insert":(20,20)})
    guide=layout.add_lwpolyline([(20,72),(400,72),(400,277),(20,277)],close=True,dxfattribs={"layer":"GUIDE"})
    block=doc.blocks.new("TITLE",base_point=(2,3))
    label=block.add_text("DOCUMENT",height=2,dxfattribs={"insert":(5,48)})
    for tag,pt in [("ID",(31,40)),("REV",(31,25)),("SCALE",(31,10)),("PAPER",(95,10))]:
        block.add_attdef(tag,insert=pt,height=2.5,text="OLD")
    ins=layout.add_blockref("TITLE",(260,10));ins.add_auto_attribs({"ID":"OLD-ID","REV":"OLD","SCALE":"OLD","PAPER":"OLD"})
    f=io.StringIO();doc.write(f);blob=f.getvalue().encode(doc.output_encoding)
    req={"schema":tb.COMBINED_SCHEMA,"source_sha256":sha(blob),"layout":"PAPER","insert_handle":ins.dxf.handle,
         "static_text_handles":[label.dxf.handle],"fields":[{"tag":t,"role":r,"value":v} for t,r,v in
            [("ID","sheet_id","A01"),("REV","revision","R1"),("SCALE","scale","1:50"),("PAPER","paper","A3")]],
         "confirm_blank_stationery":True,"confirm_paper_mm":True,
         "paper_geometry_handles":[border.dxf.handle,outline.dxf.handle,grid.dxf.handle],"paper_static_text_handles":[static.dxf.handle],
         "excluded_paper_handles":[guide.dxf.handle],"confirm_standard_font_substitution":False,"confirm_discard_xdata":False,"declared_paper":"A3"}
    place={"schema":sheet.COMBINED_PLACEMENT,"reserved_rect_mm":[259,9,411,61],"viewport_rect_mm":[20,72,400,277],
           "paper_reserved_rects_mm":[[9,9,411,11],[9,286,411,288],[9,9,11,288],[409,9,411,288],[259,9,411,61],[19,15,200,25]],
           "draft_warning_insert_mm":[20,65],"confirm_reserved_area":True}
    return blob,req,place


def configured():
    files,cfg,_=fixture();blob,req,place=combined_template();preview=tb.preview(blob,req)
    cfg["paper"]="A3"
    cfg["native_titleblock"]={"schema":"ifc-office-template/v1","request":req,"confirmation_sha256":preview["confirmation_sha256"],"placement":place}
    return files,cfg,blob,preview


def test_combined_direct_native_source_coordinates_fields_pdf_border_and_warning():
    files,cfg,blob,preview=configured()
    assert preview["selected_geometry"]==3 and preview["selected_labels"]==2 and preview["selected_fields"]==4
    ir=preview["template"];assert len(ir["excluded_paper_entities"])==1 and ir["excluded_paper_entities"][0]["layer"]=="GUIDE"
    data=compiler.compile_plans(files,cfg,native_template_blob=blob)
    parsed=inspect_package(data)
    for level in parsed["manifest"]["levels"]:
        for s in level["sheets"]:
            dxf=parsed["files"][next(n for n in s["files"] if n.endswith(".dxf"))]
            pdf=parsed["files"][next(n for n in s["files"] if n.endswith(".pdf"))]
            doc=ezdxf.read(io.StringIO(dxf.decode()));layout=doc.layouts.get("LAMINA");ins=layout.query("INSERT")[0]
            assert {a.dxf.tag:a.dxf.text for a in ins.attribs}=={"ID":s["sheet_metadata"]["sheet_id"],"REV":"R1","SCALE":"1:50","PAPER":"A3"}
            assert tuple(layout.query("TEXT")[0].dxf.insert)[:2]==(20.,65.)
            # Exact source paper coordinates from source geometry after
            # destination block base-to-origin translation.
            b=doc.blocks.get(ins.dxf.name);dx=ins.dxf.insert.x-b.block.dxf.base_point.x;dy=ins.dxf.insert.y-b.block.dxf.base_point.y
            polylines=[[(round(x+dx,9),round(y+dy,9)) for x,y in e.get_points("xy")] for e in b.query("LWPOLYLINE")]
            assert [(10.,10.),(410.,10.),(410.,287.),(10.,287.)] in polylines
            assert [(260.,10.),(410.,10.),(410.,60.),(260.,60.)] in polylines
            assert len(polylines)==2 and len(b.query("LINE"))==1
            assert s["native_pdf_emission"]["endpoint_multiset_rechecked"] is True
            prepared=sheet.compiler_sheet(cfg["native_titleblock"],sheet.prepare_compiler_template(blob,cfg["native_titleblock"],(420,297)),s["sheet_metadata"],cfg["scale"])
            prepared["content_signature_component"]["view_center_m"]=s["native_titleblock"]["content_signature_component"]["view_center_m"]
            assert_pdf_stationery(pdf,level,s,prepared,cfg)
            with fitz.open(stream=pdf,filetype="pdf") as f:
                text=f[0].get_text();assert "BORRADOR DOCUMENTAL" in text and "OFFICE STATIONERY" in text
                assert "OLD-ID" not in text


@pytest.mark.parametrize("mutation",["missing_exclusion","selected_guide","duplicate","paper_value","paper_format","missing_paper","unknown_handle"])
def test_combined_strict_explicit_partition_and_paper(mutation):
    blob,req,_=combined_template()
    if mutation=="missing_exclusion":req["excluded_paper_handles"]=[]
    elif mutation=="selected_guide":req["paper_geometry_handles"]+=req["excluded_paper_handles"];req["excluded_paper_handles"]=[]
    elif mutation=="duplicate":req["excluded_paper_handles"].append(req["paper_geometry_handles"][0])
    elif mutation=="paper_value":req["fields"][-1]["value"]="A2"
    elif mutation=="paper_format":req["declared_paper"]="A2"
    elif mutation=="missing_paper":req.pop("declared_paper")
    else:req["paper_geometry_handles"].append("FFFF")
    with pytest.raises(ValueError):tb.preview(blob,req)


def test_combined_no_legacy_or_standalone_hybrid_fallback():
    blob,req,placement=combined_template()
    old={k:v for k,v in req.items() if k in {"schema","source_sha256","layout","insert_handle","static_text_handles","fields","confirm_blank_stationery","confirm_paper_mm"}}
    old["schema"]=tb.SCHEMA
    with pytest.raises(ValueError):tb.preview(blob,old) # paper role v1 forbidden
    old["fields"]=old["fields"][:-1]
    with pytest.raises(ValueError,match="No hay geometría"):tb.preview(blob,old)
    p=tb.preview(blob,req)
    with pytest.raises(ValueError,match="compilador IFC"):tb.export(blob,req,p["confirmation_sha256"])
    with pytest.raises(ValueError,match="compilador IFC"):sheet.prepare_sheet(blob,req,p["confirmation_sha256"],placement,{},50)
    files,cfg,blob,_=configured()
    with pytest.raises(ValueError,match="sin overlay"):compiler.compile_plans(files,cfg,{},native_template_blob=blob)


@pytest.mark.parametrize("mutation",["viewport_region","uncovered_border","warning_on_border","legacy_placement"])
def test_combined_regions_and_warning_fail_closed(mutation):
    files,cfg,blob,_=configured();p=cfg["native_titleblock"]["placement"]
    if mutation=="viewport_region":p["paper_reserved_rects_mm"].append([20,72,30,90])
    elif mutation=="uncovered_border":p["paper_reserved_rects_mm"].pop(1)
    elif mutation=="warning_on_border":p["draft_warning_insert_mm"]=[20,287]
    else:cfg["native_titleblock"]["placement"]={k:v for k,v in p.items() if k not in ("paper_reserved_rects_mm","draft_warning_insert_mm")};cfg["native_titleblock"]["placement"]["schema"]=sheet.SCHEMA
    with pytest.raises(ValueError):compiler.compile_plans(files,cfg,native_template_blob=blob)


def test_combined_native_reissue_preserves_unaffected_exact_bytes():
    files,cfg,blob,_=configured();before=compiler.compile_plans(files,cfg,native_template_blob=blob)
    curr=copy.deepcopy(cfg);curr["sheet_profile"]["sheets"][1]["revision"]="R2"
    review=preview_reissue(before,files,files,blob,curr)
    out=export_reissue(before,files,files,blob,curr,review["confirmation_sha256"])
    a,b=inspect_package(before),inspect_package(out)
    arch=a["sheets"][("Nivel 1","arquitectura")];assert arch["files"]==b["sheets"][("Nivel 1","arquitectura")]["files"]
    assert all(a["files"][n]==b["files"][n] for n in arch["files"])


def test_combined_explicit_paper_and_no_legacy_downgrade_or_resealed_border_loss():
    files,cfg,blob,_=configured()
    omitted=copy.deepcopy(cfg);omitted.pop("paper")
    with pytest.raises(ValueError,match="formato de papel explícito"):compiler.compile_plans(files,omitted,native_template_blob=blob)
    before=compiler.compile_plans(files,cfg,native_template_blob=blob)
    with zipfile.ZipFile(io.BytesIO(before)) as z:parts={n:z.read(n) for n in z.namelist()}
    def zip_parts(values):
        f=io.BytesIO()
        with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
            for n,b in values.items():z.writestr(n,b)
        return f.getvalue()
    m=json.loads(parts["manifest.json"]);m.pop("native_pdf_emission_policy")
    for s in [*m["sheets"],*m["levels"][0]["sheets"]]:s.pop("native_pdf_emission")
    with pytest.raises(ValueError,match="sin legado"):inspect_package(zip_parts({**parts,"manifest.json":json.dumps(m).encode()}))
    path="planos/arquitectura.pdf"
    with fitz.open(stream=parts[path],filetype="pdf") as doc:
        page=doc[0];contents=page.get_contents()
        # Remove one stationery line stream, not geometry model vector stream.
        border=next(x for x in contents if b" l" in doc.xref_stream(x) and b"0.15000000" not in doc.xref_stream(x))
        doc.xref_set_key(page.xref,"Contents","["+" ".join(f"{x} 0 R" for x in contents if x!=border)+"]")
        parts[path]=doc.tobytes()
    m=json.loads(parts["manifest.json"])
    for s in [*m["sheets"],*m["levels"][0]["sheets"]]:
        if s["discipline"]=="arquitectura":s["files"][path]=sha(parts[path])
    parts["manifest.json"]=json.dumps(m).encode()
    tampered=zip_parts(parts);inspect_package(tampered)
    curr=copy.deepcopy(cfg);curr["sheet_profile"]["sheets"][1]["revision"]="R2"
    with pytest.raises(ValueError,match="papelería PDF"):preview_reissue(tampered,files,files,blob,curr)


def test_combined_composer_explicit_layers_and_exclusion_no_automatic_template_choice():
    from app.core import drawing_order_composer as compose
    from test_drawing_production_work_order import scenario
    from test_drawing_order_composer import choices_from_order
    order,files=scenario();blob,req,place=combined_template();files["office.dxf"]=blob
    inv=compose.inventory(["arq.ifc","san.ifc"],"office.dxf",files,combined_selection={"layout":"PAPER","layers":["0","GUIDE"]})
    c=choices_from_order(order,inv);r=copy.deepcopy(req);r.pop("source_sha256");r.pop("declared_paper")
    r["fields"]=[{k:v for k,v in f.items() if k!="value"} for f in r["fields"]]
    c["template_selection"]["request"]=r;c["template_selection"]["placement"]=place
    p=json.loads(compose.compose(inv,compose.work.canonical(c),files))
    assert p["status"]=="template_preview_required" and p["candidate_order_emitted"] is False
    assert p["native_layouts"][0]["layout"]["values"]["paper"]=="A3"
    raw=compose.compose(inv,compose.work.canonical(c),files,p["required_template_confirmation_sha256"])
    candidate,_=compose.work.order_inputs(raw)
    assert candidate["compiler_manifest"]["native_titleblock"]["request"]["schema"]==tb.COMBINED_SCHEMA
    c["template_selection"]["request"]["excluded_paper_handles"]=[]
    with pytest.raises(ValueError):compose.compose(inv,compose.work.canonical(c),files,p["required_template_confirmation_sha256"])

@pytest.fixture(scope="module")
def actual_combined():
    files,cfg,blob,_=configured();data=compiler.compile_plans(files,cfg,native_template_blob=blob);parsed=inspect_package(data)
    level=parsed["manifest"]["levels"][0];s=level["sheets"][0]
    prepared=sheet.compiler_sheet(cfg["native_titleblock"],sheet.prepare_compiler_template(blob,cfg["native_titleblock"],(420,297)),s["sheet_metadata"],cfg["scale"])
    return files,cfg,blob,data,parsed,level,s,prepared


def _pdf_mutation(pdf,kind):
    with fitz.open(stream=pdf,filetype="pdf") as doc:
        page=doc[0];contents=page.get_contents()
        border=next(x for x in contents if b" l" in doc.xref_stream(x) and b"0.15000000" not in doc.xref_stream(x))
        model=contents[-1]
        if kind=="clip":
            old=doc.xref_stream(border);before=page.get_pixmap().samples
            doc.update_stream(border,b"q 0 0 0.001 0.001 re W n\n"+old+b"\nQ")
            assert before!=doc[0].get_pixmap().samples and any(x["type"]=="clip" for x in doc[0].get_drawings(extended=True))
        elif kind=="model_clip":
            old=doc.xref_stream(model);doc.update_stream(model,b"q 0 0 0.001 0.001 re W n\n"+old+b"\nQ")
        elif kind=="font":
            font=page.get_fonts(full=True)[0][0];doc.xref_set_key(font,"ToUnicode","null")
            # A resource dictionary with unsupported extra keys is already
            # outside the exact plain Type1 profile (even if null).
            doc.xref_set_key(font,"Custom","/Unknown")
        elif kind=="resources":
            resources=int(doc.xref_get_key(page.xref,"Resources")[1].split()[0])
            doc.xref_set_key(resources,"ExtGState","<< /Unexpected << /ca 0 /CA 0 >> >>")
        elif kind=="extra_stream":
            x=doc.get_new_xref();doc.update_object(x,"<<>>");doc.update_stream(x,b"q Q\n")
            doc.xref_set_key(page.xref,"Contents","["+" ".join(f"{x} 0 R" for x in [*contents,x])+"]")
        return doc.tobytes()


@pytest.mark.parametrize("kind",["clip","model_clip","font","resources","extra_stream"])
def test_actual_combined_pdf_rejects_hidden_or_unadmitted_streams(actual_combined,kind):
    files,cfg,blob,data,parsed,level,s,prepared=actual_combined
    pdf=parsed["files"][next(n for n in s["files"] if n.endswith(".pdf"))]
    bad=_pdf_mutation(pdf,kind)
    with pytest.raises(ValueError):assert_pdf_stationery(bad,level,s,prepared,cfg)


def test_combined_rehashed_clipped_border_cannot_be_historically_copied(actual_combined):
    files,cfg,blob,data,parsed,level,s,prepared=actual_combined
    with zipfile.ZipFile(io.BytesIO(data)) as z:parts={n:z.read(n) for n in z.namelist()}
    path=next(n for n in s["files"] if n.endswith(".pdf"));parts[path]=_pdf_mutation(parts[path],"clip")
    m=json.loads(parts["manifest.json"])
    for q in [*m["sheets"],*m["levels"][0]["sheets"]]:
        if path in q["files"]:q["files"][path]=sha(parts[path])
    parts["manifest.json"]=json.dumps(m).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items():z.writestr(n,b)
    tampered=out.getvalue();inspect_package(tampered)
    curr=copy.deepcopy(cfg);curr["sheet_profile"]["sheets"][1]["revision"]="R2"
    with pytest.raises(ValueError,match="papelería PDF"):preview_reissue(tampered,files,files,blob,curr)


@pytest.mark.parametrize("mutation",["default_approval","other_layer","attribute_layer"])
def test_combined_native_block_must_retain_blank_definition_and_exact_layer(actual_combined,mutation):
    _,cfg,blob,data,parsed,level,s,prepared=actual_combined
    dxf=parsed["files"][next(n for n in s["files"] if n.endswith(".dxf"))]
    doc=ezdxf.read(io.StringIO(dxf.decode()));ins=doc.layouts.get("LAMINA").query("INSERT")[0]
    b=doc.blocks.get(ins.dxf.name)
    if mutation=="default_approval":b.query("ATTDEF")[0].dxf.text="APPROVED OLD"
    else:
        doc.layers.new("UNEXPECTED",dxfattribs={"color":7})
        if mutation=="other_layer":b.query("LINE")[0].dxf.layer="UNEXPECTED"
        else:ins.attribs[0].dxf.layer="UNEXPECTED"
    with pytest.raises(ValueError,match="combinad"):sheet._verify_native(doc,ins,prepared["preview"]["template"])

def test_actual_combined_with_ifc_room_text_reproduces_exact_stream_order():
    import ifcopenshell,ifcopenshell.api,numpy as np
    from test_plan_compiler import box_ifc
    files,cfg,blob,_=configured()
    model=ifcopenshell.file.from_string(box_ifc(width=4).decode())
    ctx=model.by_type("IfcGeometricRepresentationSubContext")[0]
    room=ifcopenshell.api.run("root.create_entity",model,ifc_class="IfcSpace",name="R-01");room.LongName="Bodega"
    rep=ifcopenshell.api.run("geometry.add_wall_representation",model,context=ctx,length=5,height=3,thickness=4)
    ifcopenshell.api.run("geometry.assign_representation",model,product=room,representation=rep)
    ifcopenshell.api.run("geometry.edit_object_placement",model,product=room,matrix=np.eye(4),is_si=True)
    files[0]=(files[0][0],model.to_string().encode())
    result=inspect_package(compiler.compile_plans(files,cfg,native_template_blob=blob))
    assert all(s["room_labels"]==1 for s in result["manifest"]["sheets"])
    for name,data in result["files"].items():
        if name.endswith(".pdf"):
            with fitz.open(stream=data,filetype="pdf") as p:assert "R-01" in p[0].get_text() and "Bodega" in p[0].get_text()

@pytest.mark.parametrize("attribute,value",[("color",0),("lineweight",-2),("linetype","BYBLOCK")])
def test_combined_direct_paper_rejects_unparented_byblock_style(attribute,value):
    blob,req,_=combined_template();doc=ezdxf.read(io.StringIO(blob.decode()))
    layout=doc.layouts.get("PAPER");e=doc.entitydb[req["paper_geometry_handles"][0]]
    doc.layers.new("COLORED",dxfattribs={"color":1,"lineweight":70});e.dxf.layer="COLORED"
    setattr(e.dxf,attribute,value)
    from ezdxf.addons.drawing.properties import RenderContext
    ctx=RenderContext(doc);ctx.set_current_layout(layout)
    if attribute=="color":assert ctx.resolve_all(e).color=="#000000" and tb._appearance(doc,e)["color"]==1
    if attribute=="lineweight":assert ctx.resolve_all(e).lineweight==.25 and tb._appearance(doc,e)["lineweight"]==70
    stream=io.StringIO();doc.write(stream);blob=stream.getvalue().encode(doc.output_encoding);req["source_sha256"]=sha(blob)
    with pytest.raises(ValueError,match="BYBLOCK"):tb.preview(blob,req)


def test_combined_envelope_diagnostic_binds_actual_handle_and_exact_reviewed_regions():
    blob,request,placement=combined_template();preview=tb.preview(blob,request)
    values={f["role"]:f["value"] for f in request["fields"]}
    # Remove top reserved strip only: previous generic refusal still applies.
    placement["paper_reserved_rects_mm"].pop(1)
    with pytest.raises(sheet.CombinedPlacementError) as exc:
        sheet._prepare_verified_preview(preview,preview["confirmation_sha256"],placement,values,50)
    d=exc.value.diagnostic
    assert d["reason"]=="entity_envelope_outside_reserved_area"
    assert d["source_sha256"]==sha(blob) and d["paper_mm"]==[420,297]
    assert d["entity"]=={"handle":request["paper_geometry_handles"][0],"type":"LWPOLYLINE","scope":"paper"}
    assert d["coordinate_frame"]=="paper_mm_xy_lower_left"
    from shapely.affinity import translate
    ir=preview["template"];r=next(x for x in ir["entities"] if x["source_handle"]==d["entity"]["handle"])
    assert d["observed_bbox_mm"]==list(translate(sheet._shape(r),ir["insertion_mm"][0]-ir["block_base"][0],ir["insertion_mm"][1]-ir["block_base"][1]).bounds)
    assert [a["rect_mm"] for a in d["regions"] if a["region"]=="papel"]==placement["paper_reserved_rects_mm"]
    assert d["allowed_region_indices"]==list(range(1,len(placement["paper_reserved_rects_mm"])+1))
    assert "Handle "+d["entity"]["handle"] in str(exc.value)
    assert "OFFICE STATIONERY" not in json.dumps(d) and "OLD-ID" not in json.dumps(d)
    # Same original and explicitly corrected region: unchanged positive rule.
    placement["paper_reserved_rects_mm"].insert(1,[9,286,411,288])
    assert sheet._prepare_verified_preview(preview,preview["confirmation_sha256"],placement,values,50)["preview"]["source_sha256"]==sha(blob)


@pytest.mark.parametrize("case",["clearance","warning_intersection","warning_outside"])
def test_combined_diagnostics_preserve_exact_rejection_rules(case):
    blob,request,placement=combined_template();preview=tb.preview(blob,request)
    values={f["role"]:f["value"] for f in request["fields"]}
    if case=="clearance":placement["paper_reserved_rects_mm"].append([20,71.5,30,80])
    elif case=="warning_intersection":placement["draft_warning_insert_mm"]=[20,287]
    else:placement["draft_warning_insert_mm"]=[419,65]
    spec={"schema":"ifc-office-template/v1","request":request,"confirmation_sha256":preview["confirmation_sha256"],"placement":placement}
    with pytest.raises(sheet.CombinedPlacementError) as exc:
        sheet.compiler_sheet(spec,(set(values),preview),values,50)
    d=exc.value.diagnostic
    assert d["source_sha256"]==sha(blob)
    if case=="clearance":
        assert d["reason"]=="viewport_clearance" and d["required_clearance_mm"]==1 and d["measured_clearance_mm"]==0
        assert d["regions"]==[{"region":"papel","index":7,"rect_mm":[20,71.5,30,80]},
                              {"region":"viewport","index":0,"rect_mm":placement["viewport_rect_mm"]}]
    else:
        assert d["reason"]==("draft_warning_intersection" if case=="warning_intersection" else "draft_warning_outside_paper")
        assert d["draft_warning_insert_mm"]==placement["draft_warning_insert_mm"] and len(d["observed_bbox_mm"])==4
        assert d["regions"] and "entity" not in d


def test_pdf_actual_glyph_diagnostic_never_exposes_literal_text():
    blob,request,placement=combined_template();preview=tb.preview(blob,request)
    values={f["role"]:f["value"] for f in request["fields"]}
    prepared=sheet._prepare_verified_preview(preview,preview["confirmation_sha256"],placement,values,50)
    # Exercise downstream independent glyph-fit guard directly, without
    # bypassing it in production: a too-small rectangle for the paper label.
    prepared["content_signature_component"]["paper_reserved_rects_mm"][-1]=[19,15,21,25]
    with fitz.open() as pdf:
        page=pdf.new_page(width=420*compiler.PT,height=297*compiler.PT)
        with pytest.raises(sheet.CombinedPlacementError) as exc:
            sheet.draw_template_pdf(page,prepared,compiler.PT)
    d=exc.value.diagnostic
    assert d["reason"]=="pdf_text_unverified_or_outside_reserved_area"
    assert d["entity"]=={"handle":request["paper_static_text_handles"][0],"type":"TEXT","scope":"paper"}
    assert d["bounds_method"]=="pdf_extracted_character_bbox" and len(d["observed_bbox_mm"])==4
    assert d["observed_bbox_mm"][2]>21
    assert "OFFICE STATIONERY" not in json.dumps(d) and "OFFICE STATIONERY" not in str(exc.value)


def test_legacy_reservation_error_text_and_type_unchanged():
    from test_native_ifc_compiler import template
    blob,spec=template()
    p=tb.preview(blob,spec["request"])
    vals={f["role"]:f["value"] for f in spec["request"]["fields"]}
    placement=copy.deepcopy(spec["placement"])
    placement["reserved_rect_mm"]=[409,0,420,5]
    with pytest.raises(ValueError) as exc:
        sheet._prepare_verified_preview(p,p["confirmation_sha256"],placement,vals,50)
    assert type(exc.value)==ValueError
    assert str(exc.value)=="Geometría o envolvente de texto excede el área reservada de viñeta/papel."
