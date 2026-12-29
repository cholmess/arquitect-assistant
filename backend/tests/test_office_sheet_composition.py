import copy
import io

import ezdxf
import pytest

from app.core.cad_base import read_document, fingerprints
from app.core.cad_revision import sha
from app.core.office_titleblock import preview
from app.core.office_sheet_composition import prepare_sheet, compose_generated_dxf, DRAFT
from test_office_titleblock import fixture

PLACEMENT={"schema":"office-sheet-placement/v1","reserved_rect_mm":[295,2,405,50],
           "viewport_rect_mm":[15,60,405,250],"confirm_reserved_area":True}
VALUES={"project_code":"P-01","sheet_id":"A-01"}


def prepared(values=None, placement=None, **kw):
    blob,req=fixture()
    return prepare_sheet(blob,req,preview(blob,req)["confirmation_sha256"],placement or PLACEMENT,values or VALUES,kw.get("scale",50))


def drawing(scale=50,rect=(15,60,405,250),draft=True,overlap=False,units=6,locked=True):
    doc=ezdxf.new("R2018");doc.units=units
    m=doc.modelspace();line=m.add_line((0,0),(2,4))
    doc.appids.new("EVIDENCE");line.set_xdata("EVIDENCE",[(1000,"KEEP")])
    p=doc.layouts.new("LAMINA");p.page_setup(size=(420,297),margins=(0,0,0,0),units="mm")
    p.add_lwpolyline([(5,1),(415,1),(415,292),(5,292)],close=True)
    if draft:p.add_text(DRAFT,dxfattribs={"insert":(15,270),"height":3})
    if overlap:p.add_text("IFC GENERIC",dxfattribs={"insert":(290,10),"height":3})
    x1,y1,x2,y2=rect
    v=p.add_viewport(center=((x1+x2)/2,(y1+y2)/2),size=(x2-x1,y2-y1),view_center_point=(1,2),view_height=(y2-y1)*scale/1000)
    if locked:v.dxf.flags |= 16384
    stream=io.StringIO();doc.write(stream);return stream.getvalue().encode(doc.output_encoding)


def test_composition_keeps_every_existing_entity_and_viewport():
    p=prepared();source=drawing();digest=sha(source)
    out,report=compose_generated_dxf(source,p)
    assert sha(source)==digest==report["source_dxf_sha256"]
    before=fingerprints(read_document(source));after=fingerprints(read_document(out))
    assert all(after[h]==v for h,v in before.items())
    d=read_document(out);i=d.layouts.get("LAMINA").query("INSERT")[0]
    assert {a.dxf.tag:a.dxf.text for a in i.attribs}=={"PROJECT_ID":"P-01","SHEET_NO":"A-01"}
    assert report["editable_attributes"]==2 and report["output_sha256"]==sha(out)
    assert b"PRIVATE_" not in out and d.units==6


def test_sheet_signature_tracks_content_not_sample_values():
    b,r=fixture();p=preview(b,r)
    a=prepare_sheet(b,r,p["confirmation_sha256"],PLACEMENT,VALUES,50)
    r2=copy.deepcopy(r);r2["fields"][0]["value"]="SAMPLE"
    p2=preview(b,r2)
    same=prepare_sheet(b,r2,p2["confirmation_sha256"],PLACEMENT,VALUES,50)
    changed=prepare_sheet(b,r,p["confirmation_sha256"],PLACEMENT,{**VALUES,"sheet_id":"A-02"},50)
    assert a["content_signature_component"]==same["content_signature_component"]
    assert a["content_signature_component"]!=changed["content_signature_component"]
    assert a["original_confirmation_sha256"]!=same["original_confirmation_sha256"]


@pytest.mark.parametrize("kwargs,pattern",[
    ({"scale":100},"Escala"),({"rect":(15,30,405,255)},"Viewport"),
    ({"draft":False},"borrador"),({"overlap":True},"invade"),({"units":4},"metros"),({"locked":False},"bloqueado")])
def test_unsafe_target_fails_closed(kwargs,pattern):
    with pytest.raises(ValueError,match=pattern):compose_generated_dxf(drawing(**kwargs),prepared())


def test_explicit_values_placement_confirmation_and_bounds():
    b,r=fixture()
    with pytest.raises(ValueError,match="Confirma"):prepare_sheet(b,r,"0"*64,PLACEMENT,VALUES,50)
    with pytest.raises(ValueError,match="superponen"):prepared(placement={**PLACEMENT,"viewport_rect_mm":[15,30,405,250]})
    with pytest.raises(ValueError,match="excede"):prepared(values={**VALUES,"sheet_id":"X"*100})
    with pytest.raises(ValueError,match="explícitos"):prepared(values={"project_code":"P-01"})
    with pytest.raises(ValueError,match="firma"):prepared(values={**VALUES,"sheet_id":"SIGNED"})


def test_actual_default_compiler_is_rejected_without_reallocating_window():
    from app.core.plan_compiler import generate_dxf
    data=generate_dxf([], (0,0,2,4), "N1", "ARQUITECTURA", 50)
    with pytest.raises(ValueError,match="Viewport|márgenes"):
        compose_generated_dxf(data,prepared())


@pytest.mark.parametrize("mutator",[
    lambda v:setattr(v.dxf,"flags",v.dxf.flags|1),
    lambda v:setattr(v.dxf,"flags",v.dxf.flags|2),
    lambda v:setattr(v.dxf,"flags",v.dxf.flags|0x20000),
    lambda v:setattr(v,"frozen_layers",["0"]),
    lambda v:setattr(v.dxf,"render_mode",1),
])
def test_viewport_hidden_clipped_perspective_or_shaded_refused(mutator):
    doc=read_document(drawing());vp=[v for v in doc.layouts.get("LAMINA").query("VIEWPORT") if v.dxf.id>1][0]
    mutator(vp);out=io.StringIO();doc.write(out)
    with pytest.raises(ValueError,match="Viewport"):
        compose_generated_dxf(out.getvalue().encode(doc.output_encoding),prepared())


def test_viewport_model_center_signature_bound():
    p=prepared();p["content_signature_component"]["view_center_m"]=[2,3]
    with pytest.raises(ValueError,match="Centro"):
        compose_generated_dxf(drawing(),p)


def test_titleblock_stroke_envelope_must_fit_reserved_area():
    with pytest.raises(ValueError,match="excede"):
        prepared(placement={**PLACEMENT,"reserved_rect_mm":[300,2,405,50]})
