"""Read-only triage is not native authoring, no raw row values or approval."""
import io,json,zipfile
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.office_format_triage import router
from app.core import office_format_triage as triage,release_closure as closure
from tests.test_office_mapping_profile import release
from tests.test_release_docx import docx_fixture
from tests.test_release_xlsx import fixture,edit_archive


def test_four_native_formats_explicit_mapping_only_no_values():
    files,c,m,_=release("PRIVATE-TARGET","SECRET-OLD","SECRET-NEW")
    for name,b in files:
        start=triage.inspect(name,b)
        assert start["selected_mapping_check"]["status"]=="not_declared"
        assert start["read_only"] and not start["role_inferred"] and not start["approval_inferred"]
        assert start["source_sha256"]==closure.sha(b) and start["selected_mapping_sha256"] is None
        verified=triage.inspect(name,b,{"mapping":m[name]})
        assert verified["selected_mapping_check"]["status"]=="mapped_structure_verified",verified
        assert verified["selected_mapping_sha256"]==closure.digest(m[name])
        assert verified["selected_header_or_tags"]["declared_id_counts"]["token_safe"]==1
        raw=json.dumps(verified)
        assert "SECRET-OLD" not in raw and "PRIVATE-TARGET" not in raw and "approved_by" not in raw and "mappings" not in raw


def test_inventory_noneditable_docx_and_xlsx_without_native_relaxation():
    # Shape from files that fail exact native write.
    word=docx_fixture("merge")
    r=triage.inspect("merged.docx",word)
    assert r["inventory"]["direct_tables"][1]["merged_cells"]>=1
    assert "merged_or_omitted_table" in [x["code"] for x in r["issues"]]
    xlsx=fixture(formula=True)
    r=triage.inspect("formula.xlsx",xlsx,{"locator":{"worksheet":"Equipos","header_row":2}})
    assert r["inventory"]["worksheets"][1]["formula_cells"]==1
    assert "non_scalar_dependencies" in [x["code"] for x in r["issues"]]
    assert [c["label"] for c in r["selected_header_or_tags"]["cells"]]==["ID","Modelo","Unidad","Cantidad","Nota"]
    assert r["selected_mapping_check"]["status"]=="not_declared"


def test_external_url_not_returned_or_dereferenced_binary_metadata_only():
    from docx import Document
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    d=Document();d.add_paragraph("VALUE SHOULD NOT APPEAR")
    d.part.relate_to("https://example.invalid/secret-path",RT.HYPERLINK,is_external=True)
    o=io.BytesIO();d.save(o)
    r=triage.inspect("external.docx",o.getvalue())
    assert r["package"]["external_relationships"]==1
    assert {"external_relationship","no_direct_tables"}<={x["code"] for x in r["issues"]}
    assert "example.invalid" not in json.dumps(r) and "VALUE SHOULD NOT APPEAR" not in json.dumps(r)
    raw=b"AutoCAD Binary DXF\r\n\x1a\x00\x00SECTION\x00\x02HEADER\x00\t$ACADVER\x00\x01AC1009\x00"
    dxf=triage.inspect("legacy.dxf",raw)
    assert dxf["inventory"]=={"binary_header_observed":True,"dxf_version":"AC1009","native_layout_inventory":False}
    assert dxf["selected_mapping_check"]["status"]=="not_declared"


def test_csv_explicit_delimiter_token_ambiguity_and_private_values():
    b=b"ID;Value;Unit\nA B;PRIVATE;u\nDUP;PRIVATE;u\nDUP;PRIVATE;u\n;PRIVATE;u\n"
    r=triage.inspect("source.csv",b);assert r["inventory"]["delimiter_required"]
    m={"role":"boq","delimiter":";","id_column":"ID","fields":{"value":{"value_column":"Value","unit_column":"Unit"}},"aliases":{}}
    r=triage.inspect("source.csv",b,{"mapping":m})
    counts=r["selected_header_or_tags"]["declared_id_counts"]
    assert (counts["records"],counts["non_token"],counts["duplicate_occurrences"],counts["missing_or_complex"])==(4,1,2,1)
    assert r["selected_mapping_check"]["status"]=="mapped_structure_blocked"
    assert r["selected_mapping_sha256"]==closure.digest(m)
    alternate={**m,"fields":{"value":{"value_column":"Value","fixed_unit":"u"}}}
    other=triage.inspect("source.csv",b,{"mapping":alternate})
    assert other["selected_locator"]==r["selected_locator"] and other["selected_mapping_sha256"]==closure.digest(alternate)!=r["selected_mapping_sha256"]
    assert "PRIVATE" not in json.dumps(r) and "DUP" not in json.dumps(r)


def test_package_resource_security_and_untrusted_mapping_no_partial():
    b=fixture()
    bomb=io.BytesIO()
    with zipfile.ZipFile(bomb,"w",zipfile.ZIP_DEFLATED) as z:z.writestr("xl/workbook.xml",b"A"*2_000_000)
    assert triage.inspect("bomb.xlsx",bomb.getvalue())["inventory"]=={}
    bad=edit_archive(b,{"xl/workbook.xml":lambda _:b'<!DOCTYPE x [<!ENTITY a SYSTEM "file:///etc/passwd">]><x>&a;</x>'})
    r=triage.inspect("unsafe.xlsx",bad)
    assert not r["inventory"] and "passwd" not in json.dumps(r)
    dup=io.BytesIO()
    with zipfile.ZipFile(dup,"w") as z:
        z.writestr("xl/workbook.xml",b"<a/>");z.writestr("XL/workbook.xml",b"<b/>")
    assert not triage.inspect("ambiguous.xlsx",dup.getvalue())["inventory"]
    with pytest.raises(ValueError):triage.inspect("source.xlsx",b,{"mapping":{"role":"schedule"}})
    with pytest.raises(ValueError):triage.inspect("source.xlsx",b,{"locator":{"worksheet":"Equipos","header_row":True}})


def test_api_isolated_size_selection_and_server_readonly(monkeypatch):
    # Web process cannot invoke parsers for the uploaded untrusted source.
    def parent_no_parse(*a,**k):raise AssertionError("native parse in web process")
    monkeypatch.setattr(triage,"inspect",parent_no_parse)
    app=FastAPI();app.include_router(router,prefix="/api/v1/office-format-triage")
    client=TestClient(app);url="/api/v1/office-format-triage/inspect"
    r=client.post(url,files={"source":("office.xlsx",fixture())},data={"selection":'{"locator":{"worksheet":"Equipos","header_row":2}}'})
    assert r.status_code==200,r.text
    assert r.headers["cache-control"]=="no-store" and r.json()["read_only"]
    assert client.post(url,files={"source":("big.csv",b"x"*(closure.MAX_BYTES+1))}).status_code==413
    assert client.post(url,files={"source":("a.csv",b"A\nB\n")},data={"selection":'{"locator":{},"locator":{}}'}).status_code==422
