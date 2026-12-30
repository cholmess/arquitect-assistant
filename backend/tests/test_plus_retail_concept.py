import copy
import hashlib
import io
import json
import math
import zipfile

import ezdxf
import fitz
import pytest

from app.core import plus_retail_concept as op
from app.core.plus_retail_layout import evaluate_retail_layout
from test_plus_retail_layout import site, program


PARENT = hashlib.sha256(b"synthetic parent report fixture").hexdigest()


def export(site, program):
    return op.export_retail_concept(site,program,"synthetic",PARENT)


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),
                      allow_nan=False).encode("utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unzip(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert set(z.namelist())=={"manifest.json","retail-concept.dxf","retail-concept.pdf"}
        assert len(z.namelist())==3
        assert sum(i.file_size for i in z.infolist())<=2*1024*1024
        return {name:z.read(name) for name in z.namelist()}


def expected_rects(report):
    mass=report["site_envelope"]["rectangles"]
    layout=report["rectangles"]
    out=[("PLUS_PARCEL","PARCELA",mass["parcel"]),
         ("PLUS_ENVELOPE","ENVOLVENTE",mass["envelope"]),
         ("PLUS_BUILDING","HUELLA EDIFICIO",mass["footprint"])]
    out.extend(("PLUS_UNIT",f"U{u['unit_index']:03d}",u) for u in layout["units"])
    out.append(("PLUS_AISLE","BANDA PEATONAL",layout["aisle"]))
    if layout["parking"]:
        out.append(("PLUS_PARKING","ESTACIONAMIENTO DECLARADO",layout["parking"]))
    return out


def independent_artifact_read(parts,report):
    expected=expected_rects(report)
    manifest=json.loads(parts["manifest.json"])
    t=manifest["pdf_display_transform"]
    doc=ezdxf.read(io.StringIO(parts["retail-concept.dxf"].decode()))
    assert doc.units==6
    lines=list(doc.modelspace().query("LWPOLYLINE"))
    text=list(doc.modelspace().query("TEXT"))
    assert len(lines)==len(expected)
    assert len(text)+len(lines)==len(doc.modelspace())
    assert [e.dxf.text for e in text][:len(expected)]==[label for _,label,_ in expected]
    assert all(e.dxf.layer=="PLUS_ANNOTATION" and e.dxf.height>0 for e in text)
    assert op.WARNING in {e.dxf.text for e in text}
    source_status_line="ORIGEN DECLARADO: "+op.SOURCE_STATUS_TEXT[manifest["source_status"]]
    parent_line="ESCENARIO PADRE SHA256 DECLARADO (NO REVALIDADO) "+manifest["parent_scenario_sha256"]
    assert {source_status_line,parent_line} <= {e.dxf.text for e in text}
    for e,(layer,_,r) in zip(lines,expected):
        x,y,w,d=(r[k] for k in ("x","y","width","depth"))
        assert e.dxf.layer==layer and e.closed
        assert list(map(tuple,e.get_points("xy")))==[(x,y),(x+w,y),(x+w,y+d),(x,y+d)]
    with fitz.open(stream=parts["retail-concept.pdf"],filetype="pdf") as pdf:
        p=pdf[0]
        assert len(pdf)==1+math.ceil(len(expected)/46)
        # Independently derive the transform from actual paper and known
        # declared plot margins; the manifest is a second cross-check.
        W,H=p.rect.width,p.rect.height
        parcel=report["site_envelope"]["rectangles"]["parcel"]
        s=min((W-100)/parcel["width"],(H-260)/parcel["depth"])
        ox=50+((W-100)-s*parcel["width"])/2
        oy=75+((H-260)-s*parcel["depth"])/2
        assert s==pytest.approx(t["uniform_pt_per_local_m"],abs=0.002)
        assert ox==pytest.approx(t["origin_x_pt"],abs=0.002)
        assert oy==pytest.approx(t["origin_y_pt"],abs=0.002)
        drawings=p.get_drawings()
        assert len(drawings)==len(expected)
        for d,(_,_,r) in zip(drawings,expected):
            x,y,w,h=(r[k] for k in ("x","y","width","depth"))
            assert d["type"]=="s" and len(d["items"])==1
            assert d["items"][0][0]=="re"
            bounds=tuple(d["items"][0][1])
            assert bounds==pytest.approx((ox+x*s,H-oy-(y+h)*s,ox+(x+w)*s,H-oy-y*s),abs=.002)
        inventory="\n".join(page.get_text() for page in list(pdf)[1:])
        for _,label,r in expected:
            assert label+" / " in inventory
            assert " / ".join(str(r[k]) for k in ("x","y","width","depth")) in inventory
        for page in pdf:
            text=page.get_text()
            assert op.WARNING in text and manifest["assumptions_sha256"] in text and "METROS" in text
            assert source_status_line in text and parent_line in text
            # Warning is actual printed nontransparent text at the visible top.
            spans=[span for b in page.get_text("dict")["blocks"] for line in b.get("lines",[]) for span in line["spans"]]
            warning=next(s for s in spans if s["text"]==op.WARNING)
            assert 0<=warning["bbox"][0]<warning["bbox"][2]<=page.rect.width
            assert 0<=warning["bbox"][1]<warning["bbox"][3]<=page.rect.height
            assert warning["size"]>=16


def test_actual_editable_package_independent_read_and_exact_provenance():
    s=site()
    p=program(parking_rectangle={"x_m":0,"y_m":4,"width_m":2,"depth_m":5})
    original=copy.deepcopy((s,p))
    report=evaluate_retail_layout(s,p)
    before=ezdxf.options.write_fixed_meta_data_for_testing
    archive=export(s,p)
    assert len(archive)<=op.MAX_BYTES and (s,p)==original
    assert ezdxf.options.write_fixed_meta_data_for_testing is before
    parts=unzip(archive)
    manifest=json.loads(parts["manifest.json"])
    assert manifest["schema"]==op.SCHEMA
    assert manifest["source_status"]=="synthetic" and manifest["parent_scenario_sha256"]==PARENT
    assert manifest["assumptions"]=={"site":s,"program":p}
    assert manifest["assumptions_sha256"]==sha(canonical(manifest["assumptions"]))
    assert manifest["layout_sha256"]==sha(canonical(report))
    assert manifest["manifest_sha256"]==sha(canonical({k:v for k,v in manifest.items() if k!="manifest_sha256"}))
    assert manifest["counts"]=={"rectangles":8,"units":3,"parking_rectangles":1}
    assert manifest["editable_dxf_geometry_reread"] and manifest["pdf_rectangles_reread"]
    assert all(manifest[k] is False for k in ("source_cad_bim_read","survey_verified","georeferencing_verified",
                                             "professional_approval","submission_performed"))
    for name in ["retail-concept.dxf","retail-concept.pdf"]:
        assert manifest["artifacts"][name]=={"bytes":len(parts[name]),"sha256":sha(parts[name])}
    independent_artifact_read(parts,report)
    # Writer metadata may vary in DXF; actual geometry and PDF are deterministic.
    again=unzip(export(s,p))
    assert again["retail-concept.pdf"]==parts["retail-concept.pdf"]
    independent_artifact_read(again,report)


def test_one_hundred_units_and_complete_paginated_inventory_without_invented_parking():
    s=site(width_m=10,depth_m=5,setback_left_m=0,setback_right_m=0,
           setback_front_m=0,setback_back_m=0)
    p=program(unit_count=100,unit_frontage_m=.1,unit_depth_m=4.999,aisle_depth_m=.001)
    report=evaluate_retail_layout(s,p)
    parts=unzip(export(s,p))
    independent_artifact_read(parts,report)
    m=json.loads(parts["manifest.json"])
    assert m["counts"]=={"rectangles":104,"units":100,"parking_rectangles":0}
    with fitz.open(stream=parts["retail-concept.pdf"],filetype="pdf") as doc:
        assert len(doc)==4


@pytest.mark.parametrize("s,p",[
    (site(),program(unit_count=100)),
    (site(max_height_m=1),program()),
    (site(),program(parking_rectangle={"x_m":2,"y_m":4,"width_m":1,"depth_m":1})),
    (site(),program(unit_frontage_m=False)),
    (site(),program(rotation=90)),
])
def test_blocked_or_malformed_never_calls_any_writer(monkeypatch,s,p):
    def bad(*_a,**_k):pytest.fail("invalid layout entered writer")
    monkeypatch.setattr(op,"_dxf",bad)
    monkeypatch.setattr(op,"_pdf",bad)
    with pytest.raises(ValueError):
        export(s,p)


def test_subresolution_rectangle_refuses_export_without_changing_scale(monkeypatch):
    s=site(width_m=10000,depth_m=10000,setback_left_m=0,setback_right_m=0,
           setback_front_m=0,setback_back_m=0)
    p=program(unit_count=1,unit_frontage_m=.001,unit_depth_m=.001,aisle_depth_m=.001)
    assert evaluate_retail_layout(s,p)["status"]=="layout_ready"
    monkeypatch.setattr(op,"_dxf",lambda *_:pytest.fail("nonrepresentable diagram entered writer"))
    with pytest.raises(ValueError,match="representable"):
        export(s,p)


def test_actual_corrupted_dxf_and_pdf_are_refused(monkeypatch):
    make_dxf=op._dxf
    def bad_dxf(*args):
        raw=make_dxf(*args)
        doc=ezdxf.read(io.StringIO(raw.decode()))
        m=doc.modelspace()
        m.delete_entity(list(m.query("LWPOLYLINE"))[0])
        out=io.StringIO();doc.write(out)
        return out.getvalue().encode(doc.output_encoding)
    monkeypatch.setattr(op,"_dxf",bad_dxf)
    with pytest.raises(ValueError,match="DXF conceptual"):
        export(site(),program())
    monkeypatch.setattr(op,"_dxf",make_dxf)
    make_pdf=op._pdf
    def bad_pdf(*args):
        with fitz.open(stream=make_pdf(*args),filetype="pdf") as pdf:
            pdf[0].draw_rect(fitz.Rect(10,10,20,20))
            return pdf.tobytes()
    monkeypatch.setattr(op,"_pdf",bad_pdf)
    with pytest.raises(ValueError,match="PDF conceptual"):
        export(site(),program())


def test_exact_input_digest_changes_for_new_declared_dimension():
    a=unzip(export(site(),program()))
    b=unzip(export(site(),program(unit_frontage_m=3.9)))
    ma,mb=[json.loads(x["manifest.json"]) for x in (a,b)]
    assert ma["assumptions_sha256"]!=mb["assumptions_sha256"]
    assert ma["layout_sha256"]!=mb["layout_sha256"]


@pytest.mark.parametrize("kind",["bulged_edge","hidden_layer","hidden_annotation"])
def test_edited_native_geometry_or_visibility_refused(monkeypatch,kind):
    make=op._dxf
    def edit(*args):
        doc=ezdxf.read(io.StringIO(make(*args).decode()))
        if kind=="bulged_edge":
            line=doc.modelspace().query("LWPOLYLINE")[0]
            points=list(line.get_points("xyseb"))
            points[0]=(*points[0][:4],.5)
            line.set_points(points,format="xyseb")
        elif kind=="hidden_layer":
            doc.layers.get("PLUS_PARCEL").off()
        else:
            doc.modelspace().query("TEXT")[0].dxf.invisible=1
        out=io.StringIO();doc.write(out)
        return out.getvalue().encode(doc.output_encoding)
    monkeypatch.setattr(op,"_dxf",edit)
    with pytest.raises(ValueError,match="DXF conceptual"):
        export(site(),program())


@pytest.mark.parametrize("kind",["extra_stamp","clipped_geometry","extra_inventory"])
def test_altered_pdf_semantics_refused(monkeypatch,kind):
    make=op._pdf
    def edit(*args):
        with fitz.open(stream=make(*args),filetype="pdf") as doc:
            if kind=="extra_stamp":
                doc[0].insert_text((50,200),"APROBADO")
            elif kind=="clipped_geometry":
                xref=doc[0].get_contents()[0]
                doc.update_stream(xref,b"q 0 0 0 0 re W n\n"+doc.xref_stream(xref)+b"\nQ")
            else:
                doc[1].insert_text((50,700),"CAMBIO NO DECLARADO")
            return doc.tobytes()
    monkeypatch.setattr(op,"_pdf",edit)
    with pytest.raises(ValueError,match="PDF conceptual"):
        export(site(),program())


@pytest.mark.parametrize("status,parent",[
    ("approved",PARENT),("verified",PARENT),("Synthetic",PARENT),
    (False,PARENT),(None,PARENT),([],PARENT),
    ("synthetic",None),("synthetic",True),("synthetic","abc"),
    ("synthetic","A"*64),("synthetic","z"*64),("operator_declared","a"*64+"\n"),
])
def test_invalid_explicit_provenance_refused_before_layout_or_writer(monkeypatch,status,parent):
    monkeypatch.setattr(op,"evaluate_retail_layout",lambda *_:pytest.fail("invalid provenance entered layout"))
    with pytest.raises(ValueError):
        op.export_retail_concept(site(),program(),status,parent)


def test_provenance_has_no_default():
    with pytest.raises(TypeError):
        op.export_retail_concept(site(),program())
    with pytest.raises(TypeError):
        op.export_retail_concept(site(),program(),"synthetic")


def test_declared_operator_status_and_parent_hash_visible_but_not_authenticated():
    s,p=site(),program()
    parent=hashlib.sha256(b"different declared parent").hexdigest()
    raw=op.export_retail_concept(s,p,"operator_declared",parent)
    parts=unzip(raw)
    m=json.loads(parts["manifest.json"])
    assert m["source_status"]=="operator_declared" and m["parent_scenario_sha256"]==parent
    assert m["professional_approval"] is False and m["survey_verified"] is False
    assert any("parent report is not supplied or revalidated" in x for x in m["limitations"])
    independent_artifact_read(parts,evaluate_retail_layout(s,p))
    a=json.loads(unzip(export(s,p))["manifest.json"])
    assert m["assumptions_sha256"]==a["assumptions_sha256"]
    assert m["layout_sha256"]==a["layout_sha256"]
    assert m["manifest_sha256"]!=a["manifest_sha256"]


@pytest.mark.parametrize("format",["DXF","PDF"])
def test_mislabelled_source_or_parent_refused(monkeypatch,format):
    name="_dxf" if format=="DXF" else "_pdf"
    original=getattr(op,name)
    def wrong(*args):
        return original(*args[:-2],"operator_declared","a"*64)
    monkeypatch.setattr(op,name,wrong)
    with pytest.raises(ValueError,match=f"{format} conceptual"):
        export(site(),program())
