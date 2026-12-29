import copy
import io
import json
import zipfile

import ezdxf
import httpx
import pytest
from ezdxf.enums import TextEntityAlignment
from app.core.cad_base import read_document
from app.core.cad_revision import sha
from app.core.office_titleblock import catalog, preview, export, append_titleblock
from main import app


def fixture(mutator=None, base=(11,7)):
    d=ezdxf.new("R2018");d.units=4
    p=d.layouts.new("A3");p.page_setup(size=(420,297),units="mm")
    d.layers.new("FRAME",dxfattribs={"color":3,"lineweight":35})
    b=d.blocks.new("OFFICE",base_point=base)
    b.add_lwpolyline([(11,7),(111,7),(111,47),(11,47)],close=True,dxfattribs={"layer":"FRAME"})
    b.add_line((11,17),(111,17),dxfattribs={"layer":"FRAME"})
    b.add_circle((20,30),2,dxfattribs={"color":2})
    b.add_arc((30,30),3,0,180)
    t=b.add_text("PROJECT CODE",height=2,dxfattribs={"insert":(20,42)})
    b.add_text("PRIVATE_OLD_TEXT",height=2,dxfattribs={"insert":(20,39)})
    a=b.add_attdef("PROJECT_ID",insert=(20,35),height=2.5,text="OLD_TEMPLATE_VALUE")
    a.set_placement((20,35),align=TextEntityAlignment.MIDDLE_CENTER)
    b.add_attdef("SHEET_NO",insert=(20,11),height=3,text="OLD_SHEET")
    b.add_attdef("SIGNED",insert=(80,11),height=2,text="OLD_SIGNER")
    insert=p.add_blockref("OFFICE",(300,5))
    insert.add_auto_attribs({"PROJECT_ID":"PRIVATE_OLD_PROJECT","SHEET_NO":"PRIVATE_OLD_SHEET","SIGNED":"PRIVATE_PERSON"})
    d.modelspace().add_text("PRIVATE_UNRELATED_MODEL",height=2)
    if mutator:mutator(d,p,b,insert)
    stream=io.StringIO();d.write(stream);blob=stream.getvalue().encode(d.output_encoding)
    req={"schema":"office-native-titleblock/v1","source_sha256":sha(blob),
         "layout":"A3","insert_handle":insert.dxf.handle,"static_text_handles":[t.dxf.handle],
         "fields":[{"tag":"PROJECT_ID","role":"project_code","value":"P-2026"},
                   {"tag":"SHEET_NO","role":"sheet_id","value":"A-01"}],
         "confirm_blank_stationery":True,"confirm_paper_mm":True}
    return blob,req


def test_native_reconstruction_redacts_prior_values():
    blob,req=fixture()
    c=catalog(blob)
    assert c["source_sha256"]==sha(blob) and c["candidates"][0]["candidate_flat_block"]
    assert {f["tag"] for f in c["candidates"][0]["field_tags"]}=={"PROJECT_ID","SHEET_NO","SIGNED"}
    p=preview(blob,req)
    assert p["selected_geometry"]==4 and p["selected_fields"]==2
    assert p["template"]["omitted_unselected_text"]==1 and p["template"]["omitted_unbound_fields"]==1
    z=zipfile.ZipFile(io.BytesIO(export(blob,req,p["confirmation_sha256"])))
    assert set(z.namelist())=={"vineta-nativa.dxf","vineta-revision.json"}
    data=z.read("vineta-nativa.dxf"); report=json.loads(z.read("vineta-revision.json"))
    assert report["verification"]["editable_attributes"]==2
    assert report["verification"]["output_sha256"]==sha(data)
    assert not any(word in data+z.read("vineta-revision.json") for word in (b"PRIVATE_",b"OLD_TEMPLATE",b"OLD_SHEET",b"OLD_SIGNER"))
    d=read_document(data);assert d.units==4 and len(d.modelspace())==0
    layout=d.layouts.get("VIÑETA");i=list(layout.query("INSERT"))[0]
    assert tuple(i.dxf.insert)[:2]==(300,5)
    assert {a.dxf.tag:a.dxf.text for a in i.attribs}=={"PROJECT_ID":"P-2026","SHEET_NO":"A-01"}
    assert tuple(i.attribs[0].dxf.insert)[:2]==(309,33)
    b=d.blocks.get(i.dxf.name)
    assert tuple(b.block.dxf.base_point)[:2]==(11,7)
    assert len(b)==7 and len(b.query("ARC"))==1
    assert b.query("LINE")[0].dxf.color==3 and b.query("LINE")[0].dxf.lineweight==35
    assert any("BORRADOR" in t.dxf.text for t in layout.query("TEXT"))


def test_stale_hash_and_review_confirmation_rejected():
    b,r=fixture();p=preview(b,r)
    with pytest.raises(ValueError,match="obsoleta"):preview(b+b"\n",r)
    with pytest.raises(ValueError,match="cambiado"):export(b,r,"0"*64)
    modified=copy.deepcopy(r);modified["fields"][0]["value"]="P-2027"
    with pytest.raises(ValueError,match="cambiado"):export(b,modified,p["confirmation_sha256"])
    with pytest.raises(ValueError,match="obsoleta"):preview(b,{**r,"confirm_blank_stationery":False})


@pytest.mark.parametrize("mutator,pattern",[
    (lambda d,p,b,i: b.add_blockref(d.blocks.new("nested").name,(0,0)),"no soportado"),
    (lambda d,p,b,i: setattr(i.dxf,"xscale",2),"escala unitaria"),
    (lambda d,p,b,i: setattr(i.attribs[0].dxf,"align_point",(350,55)),"desplazado"),
    (lambda d,p,b,i: setattr(p.dxf_layout.dxf,"plot_paper_units",0),"papel mm"),
    (lambda d,p,b,i: b.add_mtext("Unsupported"),"no soportado"),
    (lambda d,p,b,i: b.add_line((0,0),(1000,0)),"fuera del formato"),
    (lambda d,p,b,i: d.layers.get("FRAME").off(),"ocultas"),
])
def test_unsupported_geometry_fail_closed(mutator,pattern):
    b,r=fixture(mutator)
    with pytest.raises(ValueError,match=pattern):
        preview(b,r)


def test_explicit_field_policy_no_signatures_or_duplicate_mapping():
    b,r=fixture()
    signed=copy.deepcopy(r);signed["fields"].append({"tag":"SIGNED","role":"prepared_by","value":"Someone"})
    with pytest.raises(ValueError,match="firma"):preview(b,signed)
    duplicate=copy.deepcopy(r);duplicate["fields"][1]["role"]="project_code"
    with pytest.raises(ValueError,match="repetida"):preview(b,duplicate)
    unknown=copy.deepcopy(r);unknown["fields"][1]["tag"]="OTHER"
    with pytest.raises(ValueError,match="no localizada"):preview(b,unknown)


def test_append_existing_paper_requires_matching_format_and_confirmation():
    b,r=fixture();p=preview(b,r)
    target=ezdxf.new("R2018");layout=target.layouts.new("TARGET");layout.page_setup(size=(297,210),units="mm")
    with pytest.raises(ValueError,match="no coincide"):append_titleblock(target,layout,p)
    layout.page_setup(size=(420,297),units="mm")
    with pytest.raises(ValueError,match="verificada"):append_titleblock(target,layout,{**p,"confirmation_sha256":"x"})
    assert append_titleblock(target,layout,p).dxftype()=="INSERT"


@pytest.mark.asyncio
async def test_isolated_api():
    b,r=fixture();files={"file":("office.dxf",b)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
        c=await client.post("/api/v1/cad-base/office-titleblock/catalog",files=files)
        assert c.status_code==200,c.text
        q=await client.post("/api/v1/cad-base/office-titleblock/preview",files=files,data={"request":json.dumps(r)})
        assert q.status_code==200,q.text
        denied=await client.post("/api/v1/cad-base/office-titleblock/export",files=files,data={"request":json.dumps(r),"confirmation_sha256":"wrong"})
        assert denied.status_code==422
        e=await client.post("/api/v1/cad-base/office-titleblock/export",files=files,data={"request":json.dumps(r),"confirmation_sha256":q.json()["confirmation_sha256"]})
        assert e.status_code==200,e.text
        assert zipfile.is_zipfile(io.BytesIO(e.content))


def flat_fixture():
    d=ezdxf.new("R2018");layout=d.layouts.new("SHEET");layout.page_setup(size=(420,297),units="mm")
    d.layers.new("TITLE",dxfattribs={"color":7})
    d.styles.new("OFFICE",dxfattribs={"font":"Arial.ttf"})
    d.appids.new("SOURCE_FIXTURE")
    geom=layout.add_line((200,5),(410,5),dxfattribs={"layer":"TITLE"})
    geom.set_xdata("SOURCE_FIXTURE",[(1000,"META_PRIVATE")])
    label=layout.add_text("DRAWING",height=3,dxfattribs={"insert":(201,9),"layer":"TITLE","style":"OFFICE"})
    field=layout.add_text("PRIVATE_VALUE",height=5,dxfattribs={"insert":(230,15),"layer":"TITLE","style":"OFFICE"})
    layout.add_text("PRIVATE_UNSELECTED",height=3,dxfattribs={"insert":(230,20),"layer":"TITLE"})
    d.modelspace().add_line((10,10),(20,20))
    stream=io.StringIO();d.write(stream);blob=stream.getvalue().encode(d.output_encoding)
    req={"schema":"office-native-titleblock-flat/v1","source_sha256":sha(blob),"layout":"SHEET",
         "geometry_handles":[geom.dxf.handle],"static_text_handles":[label.dxf.handle],
         "fields":[{"source_handle":field.dxf.handle,"tag":"SHEET","role":"sheet_id","value":"A-101"}],
         "confirm_blank_stationery":True,"confirm_paper_mm":True,"confirm_discard_xdata":True,
         "confirm_standard_font_substitution":True}
    return blob,req


def test_flat_paper_selection_native_attributes_and_opt_ins():
    from app.core.office_titleblock import flat_catalog
    b,r=flat_fixture();c=catalog(b)
    assert c["candidates"]==[] and c["flat_layouts"][-1]["layout"]=="SHEET"
    f=flat_catalog(b,"SHEET","TITLE");assert len(f["entities"])==4
    with pytest.raises(ValueError,match="extendidos"):preview(b,{**r,"confirm_discard_xdata":False})
    with pytest.raises(ValueError,match="Standard"):preview(b,{**r,"confirm_standard_font_substitution":False})
    p=preview(b,r);assert p["template"]["font_substitutions"]==2 and p["template"]["discarded_entity_xdata"]==1
    z=zipfile.ZipFile(io.BytesIO(export(b,r,p["confirmation_sha256"])))
    data=z.read("vineta-nativa.dxf");report=z.read("vineta-revision.json")
    assert b"PRIVATE" not in data+report
    doc=read_document(data);i=list(doc.layouts.get("VIÑETA").query("INSERT"))[0]
    assert len(doc.modelspace())==0 and len(doc.blocks.get(i.dxf.name))==3
    assert i.attribs[0].dxf.tag=="SHEET" and i.attribs[0].dxf.text=="A-101"
    assert tuple(i.attribs[0].dxf.insert)[:2]==(230,15)
    assert doc.styles.has_entry("Standard") and not doc.styles.has_entry("OFFICE")
    assert not doc.appids.has_entry("SOURCE_FIXTURE")


@pytest.mark.asyncio
async def test_flat_catalog_api():
    b,r=flat_fixture();files={"file":("office.dxf",b)}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        cl=await c.post("/api/v1/cad-base/office-titleblock/flat-catalog",files=files,data={"layout":"SHEET","layer":"TITLE"})
        assert cl.status_code==200,cl.text
        p=await c.post("/api/v1/cad-base/office-titleblock/preview",files=files,data={"request":json.dumps(r)})
        assert p.status_code==200,p.text
        e=await c.post("/api/v1/cad-base/office-titleblock/export",files=files,data={"request":json.dumps(r),"confirmation_sha256":p.json()["confirmation_sha256"]})
        assert e.status_code==200,e.text


@pytest.mark.parametrize("mutator,pattern", [
    (lambda d,p,b,i:setattr(p.dxf_layout.dxf,"plot_type",0),"papel mm"),
    (lambda d,p,b,i:(setattr(p.dxf_layout.dxf,"standard_scale_type",0),setattr(p.dxf_layout.dxf,"plot_layout_flags",p.dxf_layout.dxf.plot_layout_flags|16)),"papel mm"),
    (lambda d,p,b,i:p.page_setup(size=(420,297),margins=(5,5,5,5),units="mm"),"márgenes"),
    (lambda d,p,b,i:setattr(d.layers.get("FRAME"),"transparency",1.0),"transparentes"),
    (lambda d,p,b,i:b.add_arc((30,30),3,0,0),"Arco"),
    (lambda d,p,b,i:setattr(b.query("TEXT")[0].dxf,"text","V°B°"),"firma"),
    (lambda d,p,b,i:setattr(b.query("TEXT")[0].dxf,"text","REVISADO"),"firma"),
])
def test_source_paper_appearance_approval_and_arc_ambiguity_fail_closed(mutator,pattern):
    b,r=fixture(mutator)
    with pytest.raises(ValueError,match=pattern):
        preview(b,r)


def test_static_label_cannot_repeat_prior_attribute_value():
    b,r=fixture(lambda d,p,b,i:setattr(b.query("TEXT")[0].dxf,"text",i.attribs[0].dxf.text))
    with pytest.raises(ValueError,match="valor previo"):
        preview(b,r)
