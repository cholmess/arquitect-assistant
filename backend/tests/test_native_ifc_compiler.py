import copy
import io
import json
import zipfile

import ezdxf
import fitz
import httpx
import pytest

from app.core.cad_base import read_document
from app.core.cad_revision import sha
from app.core.office_titleblock import preview
from app.core.plan_compiler import compile_plans, PT
from main import app
from test_plan_compiler import inputs


def template(label_y=30):
    d=ezdxf.new("R2018");d.units=4
    p=d.layouts.new("A3");p.page_setup(size=(420,297),units="mm")
    b=d.blocks.new("OFFICE")
    b.add_lwpolyline([(0,0),(100,0),(100,40),(0,40)],close=True)
    b.add_line((0,15),(100,15),dxfattribs={"color":3})
    b.add_arc((80,30),3,0,180)
    b.add_circle((85,30),3)
    label=b.add_text("DOCUMENT",height=2,dxfattribs={"insert":(3,label_y)})
    for tag,pt in [("ID",(3,20)),("REV",(3,7)),("SCALE",(50,7))]:
        b.add_attdef(tag,insert=pt,height=2.5,text="OLD")
    i=p.add_blockref("OFFICE",(300,5));i.add_auto_attribs({"ID":"PRIVATE_OLD","REV":"OLD","SCALE":"OLD"})
    d.modelspace().add_text("PRIVATE_MODEL")
    stream=io.StringIO();d.write(stream);blob=stream.getvalue().encode(d.output_encoding)
    request={"schema":"office-native-titleblock/v1","source_sha256":sha(blob),"layout":"A3","insert_handle":i.dxf.handle,
             "static_text_handles":[label.dxf.handle],"fields":[{"tag":tag,"role":role,"value":value} for tag,role,value in
             [("ID","sheet_id","A01"),("REV","revision","R1"),("SCALE","scale","1:50")]],"confirm_blank_stationery":True,"confirm_paper_mm":True}
    return blob,{"schema":"ifc-office-template/v1","request":request,"confirmation_sha256":preview(blob,request)["confirmation_sha256"],
                 "placement":{"schema":"office-sheet-placement/v1","reserved_rect_mm":[295,2,405,50],"viewport_rect_mm":[15,60,405,250],"confirm_reserved_area":True}}


def fixture():
    files,cfg=inputs();blob,spec=template()
    cfg["native_titleblock"]=spec
    cfg["sheet_profile"]={"schema":"office-sheet-profile/v1","project_code":"P01","project_title":"Project","office":"Studio","purpose":"Review","sheets":[
        {"level":"Nivel 1","discipline":disc,"sheet_id":code,"title":disc,"revision":"R1","date":"2026-12-29","prepared_by":"Office"}
        for disc,code in [("arquitectura","A01"),("alcantarillado","S01")]]}
    return files,cfg,blob


def unpack(data):
    return zipfile.ZipFile(io.BytesIO(data))


def test_native_full_ifc_pair_and_exact_sheet_signatures():
    files,cfg,blob=fixture()
    with unpack(compile_plans(files,cfg,native_template_blob=blob)) as z:
        m=json.loads(z.read("manifest.json"));assert blob not in [z.read(n) for n in z.namelist()]
        for s in m["sheets"]:
            dxf=z.read(f'planos/{s["discipline"]}.dxf')
            doc=read_document(dxf);p=doc.layouts.get("LAMINA")
            assert doc.units==6 and all(l.has_xdata("ARQUITECT") for l in doc.modelspace().query("LINE"))
            i=p.query("INSERT")[0];assert dict((a.dxf.tag,a.dxf.text) for a in i.attribs)=={"ID":s["sheet_metadata"]["sheet_id"],"REV":"R1","SCALE":"1:50"}
            vp=[v for v in p.query("VIEWPORT") if v.dxf.id>1][0]
            assert vp.dxf.center.isclose((210,155,0)) and vp.dxf.view_height==9.5
            assert s["native_titleblock"]["output_sha256"]==sha(dxf)
            with fitz.open(stream=z.read(f'planos/{s["discipline"]}.pdf'),filetype="pdf") as pdf:
                page=pdf[0];txt=page.get_text()
                assert all(t in txt for t in [s["sheet_metadata"]["sheet_id"],"R1","1:50","BORRADOR DOCUMENTAL","DOCUMENT"])
                # Field baseline in exact native paper coordinates (Helvetica substitute).
                word=next(w for w in page.get_text("words") if w[4]==s["sheet_metadata"]["sheet_id"])
                assert abs(word[0]-303*PT)<.02
                assert "PRIVATE" not in txt and b"PRIVATE" not in dxf
                # Native frame start x=300mm, y=292mm in PDF top-origin coordinates.
                assert any(abs(g["rect"].x0-300*PT)<.02 and abs(g["rect"].y1-292*PT)<.02 for g in page.get_drawings())
                # Architecture model line is 5m at 1:50 (100 mm) and in viewport.
                assert any(abs(g["rect"].width-100*PT)<.05 and g["rect"].x0>=15*PT and g["rect"].y1<237*PT for g in page.get_drawings())
    cfg2=copy.deepcopy(cfg);cfg2["sheet_profile"]["sheets"][1]["revision"]="R2"
    with unpack(compile_plans(files,cfg2,native_template_blob=blob)) as z2:
        m2=json.loads(z2.read("manifest.json"))
    a={s["discipline"]:s["content_sha256"] for s in m["sheets"]};b={s["discipline"]:s["content_sha256"] for s in m2["sheets"]}
    assert a["arquitectura"]==b["arquitectura"] and a["alcantarillado"]!=b["alcantarillado"]


def test_native_first_issue_only_and_fail_closed():
    files,cfg,blob=fixture()
    with pytest.raises(ValueError,match="original"):compile_plans(files,cfg)
    with pytest.raises(ValueError,match="reemisión"):compile_plans(files,cfg,native_template_blob=blob,preview_only=True)
    with pytest.raises(ValueError,match="reemisión"):compile_plans(files,cfg,native_template_blob=blob,only_sheets={("Nivel 1","arquitectura")})
    bad=copy.deepcopy(cfg);bad["native_titleblock"]["confirmation_sha256"]="0"*64
    with pytest.raises(ValueError,match="Confirmación"):compile_plans(files,bad,native_template_blob=blob)
    bad=copy.deepcopy(cfg);bad["native_titleblock"]["placement"]["viewport_rect_mm"]=[15,60,80,250]
    with pytest.raises(ValueError,match="no cabe"):compile_plans(files,bad,native_template_blob=blob)


@pytest.mark.asyncio
async def test_api_optional_template():
    files,cfg,blob=fixture()
    multipart=[("files",(name,data,"application/octet-stream")) for name,data in files]+[("native_template",("template.dxf",blob,"application/octet-stream"))]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
        r=await c.post("/api/v1/plan-compiler/generate",files=multipart,data={"manifest":json.dumps(cfg)})
        assert r.status_code==200,r.text
        assert zipfile.is_zipfile(io.BytesIO(r.content))


def test_actual_pdf_text_outside_reserved_area_is_rejected():
    files,cfg,_=fixture()
    blob,spec=template(label_y=43)
    cfg["native_titleblock"]=spec
    # The geometry envelope gives a 2mm label at 48mm up to 50mm,
    # but Helvetica ascender extends above that exact region.
    with pytest.raises(ValueError,match="Texto de viñeta no verificable"):
        compile_plans(files,cfg,native_template_blob=blob)


def test_required_pdf_text_cannot_be_invisible_white():
    files,cfg,blob=fixture();doc=read_document(blob)
    ins=doc.layouts.get("A3").query("INSERT")[0]
    doc.blocks.get(ins.dxf.name).query("ATTDEF")[0].dxf.true_color=0xffffff
    ins.attribs[0].dxf.true_color=0xffffff
    out=io.StringIO();doc.write(out);blob=out.getvalue().encode(doc.output_encoding)
    req=cfg["native_titleblock"]["request"];req["source_sha256"]=sha(blob)
    cfg["native_titleblock"]["confirmation_sha256"]=preview(blob,req)["confirmation_sha256"]
    with pytest.raises(ValueError,match="contraste"):
        compile_plans(files,cfg,native_template_blob=blob)


def test_native_physical_paper_origin_and_view_center_are_bound():
    files,cfg,blob=fixture()
    with unpack(compile_plans(files,cfg,native_template_blob=blob)) as z:
        m=json.loads(z.read("manifest.json"));s=m["sheets"][0]
        d=read_document(z.read("planos/arquitectura.dxf"));p=d.layouts.get("LAMINA")
        assert p.dxf_layout.dxf.limmin.isclose((0,0,0))
        assert p.dxf_layout.dxf.limmax.isclose((420,297,0))
        assert p.dxf_layout.dxf.left_margin==p.dxf_layout.dxf.bottom_margin==0
        component=s["native_titleblock"]["content_signature_component"]
        vp=[v for v in p.query("VIEWPORT") if v.dxf.id>1][0]
        assert vp.dxf.view_center_point.isclose((*component["view_center_m"],0))
        assert component["view_center_m"]==[(m["extent_m"][0]+m["extent_m"][2])/2,(m["extent_m"][1]+m["extent_m"][3])/2]


def test_original_source_template_parser_is_worker_only(monkeypatch):
    from app.core import office_titleblock
    files,cfg,blob=fixture()
    monkeypatch.setattr(office_titleblock,"preview",lambda *_:pytest.fail("Original titleblock parsed in web process"))
    assert zipfile.is_zipfile(io.BytesIO(compile_plans(files,cfg,native_template_blob=blob)))
