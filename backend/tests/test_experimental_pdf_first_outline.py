"""Experimental proof only; no strict gate or closure policy integration."""
import io
import json
from pathlib import Path
import zipfile

import fitz
import pytest

from app.core import experimental_pdf_first_outline as outline, pdf_change_proof as proof, issue_gate as gate
from app.core.plan_compiler import compile_plans
from test_native_ifc_compiler import fixture

BOX=[30/400,155/300,190/400,192/300]
NATIVE_BOXES={"code":[301/420,267/297,335/420,275/297],"revision":[301/420,280/297,335/420,288/297]}


def authored(mutation=None):
    with fitz.open() as d:
        page=d.new_page(width=400,height=300)
        page.draw_rect(fitz.Rect(20,120,300,260),width=.5,color=(0,0,0))
        page.insert_text((50,180),"FX-LAV-01 GR-200",fontsize=11)
        page=d[0];refs=page.get_contents()
        stream=b"q 20 40 m 300 40 l 300 180 l 20 180 l 20 40 l .5 w 0 0 0 RG S Q"
        if mutation=="thick":stream=stream.replace(b".5 w",b"8 w")
        if mutation=="crossing":stream=stream.replace(b"20 180 l",b"20 125 l")
        if mutation=="inner":stream=stream.replace(b".5 w",b"30 125 m 250 125 l .5 w")
        if mutation=="filled":stream=stream.replace(b"RG S Q",b"RG B Q")
        if mutation=="cm":stream=stream.replace(b"q ",b"q 1 0 0 1 0 0 cm ")
        if mutation=="dash":stream=stream.replace(b".5 w",b"[2 1] 0 d .5 w")
        if mutation=="cap":stream=stream.replace(b".5 w",b"2 J .5 w")
        if mutation=="join":stream=stream.replace(b".5 w",b"2 j .5 w")
        if mutation=="curve":stream=stream.replace(b"300 180 l",b"300 180 200 140 20 180 c")
        if mutation=="clip":stream=stream.replace(b".5 w",b"W n .5 w")
        if mutation=="group":d.xref_set_key(page.xref,"Group","<< /S /Transparency >>")
        if mutation=="re":stream=b"q 20 40 280 140 re .5 w 0 0 0 RG S Q"
        d.update_stream(refs[0],stream)
        if mutation=="rotation":page.set_rotation(90)
        if mutation=="duplicate_stream":d.xref_set_key(page.xref,"Contents",f"[{refs[0]} 0 R {refs[0]} 0 R {refs[1]} 0 R]")
        if mutation=="later_crossing":page.draw_line((40,174),(220,174),width=15,color=(1,1,1),overlay=True)
        if mutation=="prior_crossing":page.draw_line((40,174),(220,174),width=15,color=(0,0,0),overlay=False)
        if mutation=="crop":page.set_cropbox(fitz.Rect(1,1,399,299))
        if mutation=="userunit":d.xref_set_key(page.xref,"UserUnit","2")
        return d.tobytes()


@pytest.mark.parametrize("kind",[None,"re"])
def test_simple_first_outline_only_experimental(kind):
    with fitz.open(stream=authored(kind),filetype="pdf") as d:
        data,_=proof._page_data(d,1)
        old=proof._read_field(data,BOX)
        assert old["status"]=="visibility_unverified" and old["detail"]=="background_stroke_unverified"
        result=outline.read_field(data,BOX)
        assert result["status"]=="observed" and result["value"]=="FX-LAV-01 GR-200"
        witness=result["outline_witness"]
        assert witness["stroke_seqno"]==0 and witness["minimum_edge_clearance_pt"]>witness["required_clearance_pt"]
        assert witness["rendered_visibility_proven"] is False
        assert proof._read_field(data,BOX)==old


@pytest.mark.parametrize("kind",["thick","crossing","inner","filled","cm","dash","cap","join","curve","clip","group","rotation",
                                 "duplicate_stream","later_crossing","prior_crossing","crop","userunit"])
def test_actual_adversarial_pdf_remains_unverified(kind):
    raw=authored(kind)
    with fitz.open(stream=raw,filetype="pdf") as d:
        data,_=proof._page_data(d,1)
        if data is None:return
        before=proof._read_field(data,BOX)
        after=outline.read_field(data,BOX)
        assert after["status"]!="observed",kind
        assert "outline_witness" not in after and proof._read_field(data,BOX)==before


def test_actual_retail_existing_crossing_negative():
    path=Path(__file__).resolve().parents[2]/"frontend/public/examples/retail-mep-pilot/local-017-planos.pdf"
    with fitz.open(path) as d:
        for n in (1,2):
            data,_=proof._page_data(d,n)
            before=proof._read_field(data,[30/400,155/300,190/400,182/300])
            assert before["status"]=="visibility_unverified" and before["detail"]=="background_stroke_unverified"
            assert outline.read_field(data,[30/400,155/300,190/400,182/300])==before


def test_actual_native_sheet_output_reproduces_exact_title_fields():
    # Existing ordinary native generator, fresh public synthetic fixture.
    files,cfg,template=fixture()
    raw=compile_plans(files,cfg,native_template_blob=template)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for row in json.loads(z.read("manifest.json"))["sheets"]:
            pdf=z.read("planos/"+row["discipline"]+".pdf")
            with fitz.open(stream=pdf,filetype="pdf") as doc:
                data,_=proof._page_data(doc,1)
                for field,meta in (("code","sheet_id"),("revision","revision")):
                    region=NATIVE_BOXES[field]
                    old=proof._read_field(data,region,value_validator=gate.token)
                    assert old["status"]=="visibility_unverified" and old["detail"]=="background_stroke_unverified"
                    new=outline.read_field(data,region,value_validator=gate.token)
                    assert new["status"]=="observed" and new["value"]==row["sheet_metadata"][meta]
                    assert new["outline_witness"]["rendered_visibility_proven"] is False
                    assert proof._read_field(data,region,value_validator=gate.token)==old


@pytest.mark.parametrize("key,value",[("F","(external-stream.bin)"),
                                      ("FFilter","/FlateDecode"),
                                      ("FDecodeParms","<< /Predictor 12 >>"),
                                      ("OC","<< /Type /OCG /Name (Hidden) >>"),
                                      ("DecodeParms","<< /Predictor 1 >>"),
                                      ("Filter","[/FlateDecode]")])
def test_later_content_stream_dictionary_must_be_exact(key,value):
    with fitz.open(stream=authored(),filetype="pdf") as d:
        page=d[0];later=page.get_contents()[1]
        if key=="Filter":
            # Use a valid compressed stream for the direct native proof test.
            # The genuinely malformed plaintext/array variant is separately
            # refused before extraction and through the production worker.
            import zlib
            d.update_stream(later,zlib.compress(d.xref_stream(later)),compress=False)
        d.xref_set_key(later,key,value)
        raw=d.tobytes()
    with fitz.open(stream=raw,filetype="pdf") as doc:
        data,_=proof._page_data(doc,1)
        if data is None:return
        before=proof._read_field(data,BOX)
        result=outline.read_field(data,BOX)
        assert result["status"]!="observed"
        assert "outline_witness" not in result
        assert proof._read_field(data,BOX)==before


def test_every_later_stream_has_bounded_exact_inflation_and_total(monkeypatch):
    with fitz.open(stream=authored(),filetype="pdf") as d:
        data,_=proof._page_data(d,1)
        baseline=proof._read_field(data,BOX)
        assert outline.read_field(data,BOX)["status"]=="observed"
        refs=d[0].get_contents()
        first_bytes=len(d.xref_stream_raw(refs[0]))
        first_decoded=len(d.xref_stream(refs[0]))
        # First stream fits; aggregate with later text exceeds either cap.
        monkeypatch.setattr(outline,"MAX_TOTAL_RAW",first_bytes)
        assert outline.read_field(data,BOX)==baseline
        monkeypatch.setattr(outline,"MAX_TOTAL_RAW",16*1024**2)
        monkeypatch.setattr(outline,"MAX_TOTAL_DECODED",first_decoded)
        assert outline.read_field(data,BOX)==baseline


def test_later_compressed_stream_trailing_data_rejected():
    import zlib
    with fitz.open(stream=authored(),filetype="pdf") as d:
        page=d[0];later=page.get_contents()[1]
        body=d.xref_stream(later)
        # Retain actual text semantics in tolerant readers, but append trailing
        # bytes after the declared complete zlib stream.
        d.update_stream(later,zlib.compress(body)+b"hidden",compress=False)
        d.xref_set_key(later,"Filter","/FlateDecode")
        raw=d.tobytes()
    with fitz.open(stream=raw,filetype="pdf") as doc:
        data,_=proof._page_data(doc,1)
        if data is None:return
        assert outline.read_field(data,BOX)["status"]!="observed"


def test_encrypted_authenticated_pdf_does_not_get_outline_exemption():
    with fitz.open(stream=authored(),filetype="pdf") as d:
        raw=d.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256,user_pw="secret",owner_pw="owner")
    with fitz.open(stream=raw,filetype="pdf") as doc:
        assert doc.authenticate("secret")
        data,_=proof._page_data(doc,1)
        assert data is not None
        result=outline.read_field(data,BOX)
        assert result["status"]!="observed" and "outline_witness" not in result


def test_repaired_pdf_no_outline_exemption():
    # A missing startxref causes the parser to repair this exact synthetic PDF.
    raw=authored();start=raw.rfind(b"startxref")
    assert start>0
    raw=raw[:start]+b"%%EOF\n"
    with fitz.open(stream=raw,filetype="pdf") as doc:
        assert doc.is_repaired
        data,_=proof._page_data(doc,1)
        if data is None:return
        assert outline.read_field(data,BOX)["status"]!="observed"


def test_structural_admission_clean_without_outline_single_and_multiple_pages():
    with fitz.open() as d:
        for value in ("A-101","E-101"):
            p=d.new_page(width=400,height=300)
            p.insert_text((50,180),value,fontsize=11)
        # Explicit direct single reference is a valid ordinary clean page;
        # no plain native resource or rectangle proof is required here.
        ref=d[0].get_contents()[0]
        d.xref_set_key(d[0].xref,"Contents",f"{ref} 0 R")
        raw=d.tobytes()
    with fitz.open(stream=raw,filetype="pdf") as doc:
        for n in (1,2):
            assert outline.admit_pdf_page(doc,n)
            data,_=proof._page_data(doc,n);result=outline.read_field(data,BOX)
            assert result["status"]=="observed" and "outline_witness" not in result
        assert not outline.admit_pdf_page(doc,True) and not outline.admit_pdf_page(doc,3)


@pytest.mark.parametrize("compressed",[False,True])
def test_raw_v3_admission_refuses_filter_array_before_native_render(compressed,monkeypatch):
    import zlib
    with fitz.open(stream=authored(),filetype="pdf") as d:
        later=d[0].get_contents()[1];body=d.xref_stream(later)
        d.update_stream(later,zlib.compress(body) if compressed else body,compress=False)
        d.xref_set_key(later,"Filter","[/FlateDecode]")
        raw=d.tobytes()
    # The bad plaintext mislabeled compressed operand must not be sent to
    # _page_data or any PyMuPDF decoder/drawing API. Even the correctly
    # compressed array form is conservatively excluded by this opt-in policy.
    def no_decode(*args,**kwargs):pytest.fail("Malformed stream must be refused before native decode/render")
    monkeypatch.setattr(fitz.Document,"xref_stream",no_decode)
    monkeypatch.setattr(fitz.Page,"get_drawings",no_decode)
    monkeypatch.setattr(fitz.Page,"get_texttrace",no_decode)
    monkeypatch.setattr(fitz.Page,"get_text",no_decode)
    with fitz.open(stream=raw,filetype="pdf") as doc:
        assert not outline.admit_pdf_page(doc,1)


@pytest.mark.parametrize("key,value",[("F","(external-stream.bin)"),("FFilter","/FlateDecode"),
                                     ("FDecodeParms","<< /Predictor 1 >>"),("OC","<< /Type /OCG /Name (Hidden) >>")])
def test_raw_v3_admission_refuses_later_dictionary_before_native_render(key,value):
    with fitz.open(stream=authored(),filetype="pdf") as d:
        later=d[0].get_contents()[1];d.xref_set_key(later,key,value);raw=d.tobytes()
    with fitz.open(stream=raw,filetype="pdf") as doc:
        assert not outline.admit_pdf_page(doc,1)
