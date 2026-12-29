"""Independent closure ZIP framing/readback adversaries (synthetic only)."""
import io
import struct
import zipfile

import pytest
from app.core import release_ledger as ledger,release_closure as closure
from tests.test_release_ledger import fixture,native_fixture
from tests.test_release_dxf import mixed_inputs
from tests.test_release_closure import confirm


def eocd(blob):
    end=blob.rfind(b"PK\x05\x06")
    return end,struct.unpack_from("<L",blob,end+16)[0]


def hidden_local_record(blob):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:z.writestr("undeclared.pdf",b"%PDF-SYNTHETIC HIDDEN")
    hidden=out.getvalue();_,hidden_offset=eocd(hidden);local=hidden[:hidden_offset]
    end,offset=eocd(blob)
    changed=bytearray(blob[:offset]+local+blob[offset:])
    struct.pack_into("<L",changed,end+len(local)+16,offset+len(local))
    return bytes(changed)


def trailing_deflate_payload(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:last=max(z.infolist(),key=lambda i:i.header_offset)
    assert last.compress_type==zipfile.ZIP_DEFLATED
    end,offset=eocd(blob);tail=b"synthetic concealed data after deflate"
    raw=bytearray(blob[:offset]+tail+blob[offset:])
    struct.pack_into("<L",raw,last.header_offset+18,last.compress_size+len(tail))
    cursor=offset+len(tail)
    count=struct.unpack_from("<H",blob,end+10)[0]
    for _ in range(count):
        assert raw[cursor:cursor+4]==b"PK\x01\x02"
        nl,el,cl=struct.unpack_from("<3H",raw,cursor+28)
        if raw[cursor+46:cursor+46+nl].decode()==last.filename:
            struct.pack_into("<L",raw,cursor+20,last.compress_size+len(tail))
        cursor+=46+nl+el+cl
    struct.pack_into("<L",raw,end+len(tail)+16,offset+len(tail))
    return bytes(raw)


@pytest.mark.parametrize("tamper",[hidden_local_record,trailing_deflate_payload])
def test_stdlib_central_members_look_clean_but_hidden_payload_rejected(tamper):
    c,g,r,m=fixture();changed=tamper(c)
    with zipfile.ZipFile(io.BytesIO(c)) as original,zipfile.ZipFile(io.BytesIO(changed)) as z:
        assert z.namelist()==original.namelist()
        assert all(z.read(n)==original.read(n) for n in z.namelist())
    # Previously ledger.build accepted the exact mutated closure and emitted
    # a fresh self-consistent ledger that could preserve the concealed bytes.
    with pytest.raises(ValueError,match="ocult"):
        ledger.build(changed,g,r,m)


def test_local_crc_contradiction_despite_valid_central_crc_rejected():
    c,g,r,m=fixture();bad=bytearray(c)
    struct.pack_into("<L",bad,14,struct.unpack_from("<L",bad,14)[0]^1)
    with zipfile.ZipFile(io.BytesIO(bad)) as z:assert z.read(z.namelist()[0])
    with pytest.raises(ValueError,match="Metadatos locales"):ledger.build(bytes(bad),g,r,m)


def test_archive_comment_not_preserved_as_hidden_private_payload():
    c,g,r,m=fixture();raw=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(c)) as old,zipfile.ZipFile(raw,"w",zipfile.ZIP_STORED) as new:
        for n in old.namelist():new.writestr(n,old.read(n))
        new.comment=b"SYNTHETIC UNDECLARED PAYLOAD"
    with pytest.raises(ValueError,match="Directorio"):ledger.build(raw.getvalue(),g,r,m)


@pytest.mark.parametrize("factory",[fixture,native_fixture])
def test_valid_generated_and_legacy_stored_archive_exact_source_binding(factory):
    c,g,r,m=factory();stored=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(c)) as old,zipfile.ZipFile(stored,"w",zipfile.ZIP_STORED) as new:
        for n in old.namelist():new.writestr(n,old.read(n))
    raw=stored.getvalue()
    assert ledger.closure_contents(raw)==ledger.closure_contents(c)
    assert raw!=c
    result=ledger.build(raw,g,r,m)["manifest"]
    assert result["source_bindings"]["closure_archive_sha256"]==closure.sha(raw)
    assert result["professional_approval"] is False


def test_native_original_and_copy_exact_bytes_survive_strict_readback():
    files,contract,mappings=mixed_inputs()
    raw=closure.export(files,contract,mappings,confirm(closure.preview(files,contract,mappings)))
    receipt,_=ledger.closure_contents(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name,desc in receipt["native_dxf_sources"].items():
            assert z.read(desc["path"])==dict(files)[name]
            assert closure.sha(z.read(desc["path"]))==desc["sha256"]
            assert closure.sha(z.read("copies/"+name))==receipt["outputs"][name]["sha256"]
