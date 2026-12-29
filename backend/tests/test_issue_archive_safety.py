import io
import json
import struct
import zipfile

import pytest

from app.core.cad_revision import sha
from app.core.issue_assembly import archive, inspect, preview, assemble
from test_issue_assembly import initial, unpack, pack


def test_archive_rejects_many_members_before_materializing_directory(monkeypatch):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        for i in range(200):
            z.writestr(f'entry{i}', b'')
    raw = stream.getvalue()
    def fail(*args, **kwargs):
        pytest.fail('ZipFile initialized before entry-count guard')
    monkeypatch.setattr(zipfile, 'ZipFile', fail)
    with pytest.raises(ValueError, match='Cantidad de entradas'):
        archive(raw)


def test_archive_rejects_forged_count_with_large_central_directory(monkeypatch):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        for i in range(6000):
            z.writestr(f'entry{i:05d}', b'')
    raw = bytearray(stream.getvalue())
    eocd = raw.rfind(b'PK\x05\x06')
    # Dishonest EOCD counts; stdlib ignores these counts while reading the
    # indicated central-directory size, so the size must also be bounded.
    struct.pack_into('<HH', raw, eocd+8, 1, 1)
    def fail(*args, **kwargs):
        pytest.fail('ZipFile initialized before directory-size guard')
    monkeypatch.setattr(zipfile, 'ZipFile', fail)
    with pytest.raises(ValueError, match='Directorio ZIP excesivo'):
        archive(bytes(raw))


def test_manifest_rehashed_non_pdf_cannot_be_carried_forward(initial):
    _, _, old, delta = initial
    data = unpack(old)
    path = next(p for p in data if p.endswith('.pdf'))
    data[path] = b'not a PDF'
    manifest = json.loads(data['manifest.json'])
    for sheet in manifest['sheets']:
        if path in sheet['files']:
            sheet['files'][path] = sha(data[path])
    for level in manifest['levels']:
        for sheet in level['sheets']:
            if path in sheet['files']:
                sheet['files'][path] = sha(data[path])
    data['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(ValueError, match='marcadores DXF/PDF'):
        preview(pack(data), delta)


def test_existing_confirmation_cannot_approve_changed_predecessor_archive(initial):
    _, _, old, delta = initial
    report = preview(old, delta)
    data = unpack(old)
    # Additional allowed metadata can change the ZIP itself without changing
    # the sheet signatures; prior approval must still become stale.
    data['source-schedule.csv'] = b'fixture change'
    changed = pack(data)
    assert preview(changed, delta)['confirmation_sha256'] != report['confirmation_sha256']
    with pytest.raises(ValueError, match='Cambió'):
        assemble(changed, delta, report['confirmation_sha256'])
