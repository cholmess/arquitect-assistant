import io

import ezdxf
import pytest

from app.core.cad_annotations import annotations
from app.core.cad_base import cad_catalog, tag_data


def blob(doc):
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode(doc.output_encoding)


def drawing():
    doc = ezdxf.new('R2018')
    doc.units = 4
    doc.layers.new('ROOMS')
    doc.layers.new('LABELS')
    return doc


def test_mirrored_text_is_reported_in_wcs_not_ocs():
    doc = drawing()
    entity = doc.modelspace().add_text('Room', dxfattribs={
        'insert': (100, 200, 0), 'extrusion': (0, 0, -1),
        'layer': 'LABELS',
    })
    assert tuple(entity.ocs().to_wcs(entity.dxf.insert)) == (-100, 200, 0)
    result = annotations('fixture.dxf', blob(doc), {
        'level': 'N1', 'unit': 'mm', 'tag_layer': 'LABELS',
        'confirm_units': True,
    })
    assert len(result['anchors']) == 1
    assert result['anchors'][0]['at_raw'] == [-100, 200]
    assert result['anchors'][0]['at_m'] == pytest.approx([-0.1, 0.2])


def test_room_identity_with_mirrored_insert_does_not_swap_to_adjacent_room():
    doc = drawing()
    msp = doc.modelspace()
    # Two equally valid rooms mirrored about x=0.
    msp.add_lwpolyline([(-1000, 0), (0, 0), (0, 1000), (-1000, 1000)],
                       close=True, dxfattribs={'layer': 'ROOMS'})
    msp.add_lwpolyline([(0, 0), (1000, 0), (1000, 1000), (0, 1000)],
                       close=True, dxfattribs={'layer': 'ROOMS'})
    doc.blocks.new('ROOM_ID')
    entity = msp.add_blockref('ROOM_ID', (500, 500, 0), dxfattribs={
        'extrusion': (0, 0, -1), 'layer': 'LABELS',
    })
    entity.add_attrib('ID', 'W-01')
    entity.add_attrib('LABEL', 'West room')
    result = cad_catalog('fixture.dxf', blob(doc), {
        'level': 'N1', 'unit': 'mm', 'confirm_units': True,
        'boundary_layer': 'ROOMS', 'tag_mode': 'block',
        'tag_layer': 'LABELS', 'tag_block': 'ROOM_ID',
        'id_tag': 'ID', 'label_tag': 'LABEL',
    })
    assert len(result['anchors']) == 1
    assert result['anchors'][0]['name'] == 'W-01'
    assert result['anchors'][0]['position_m'] == pytest.approx([-0.5, 0.5])


@pytest.mark.parametrize('kind', ['TEXT', 'MTEXT'])
def test_tilted_text_planes_are_omitted(kind):
    doc = drawing()
    msp = doc.modelspace()
    attrs = {'insert': (100, 0, 0), 'extrusion': (1, 0, 0),
             'layer': 'LABELS'}
    entity = msp.add_text('Room', dxfattribs=attrs) if kind == 'TEXT' else msp.add_mtext('Room', dxfattribs=attrs)
    assert tag_data(entity, {'tag_mode': 'text'}) is None


def test_mtext_wcs_insertion_is_not_mirrored():
    doc = drawing()
    entity = doc.modelspace().add_mtext('Room', dxfattribs={
        'insert': (100, 200, 0), 'extrusion': (0, 0, -1),
        'layer': 'LABELS',
    })
    assert tag_data(entity, {'tag_mode': 'text'})[:2] == (100, 200)


def test_duplicate_room_id_in_ambiguous_room_is_not_unique():
    doc = drawing()
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (1000, 0), (1000, 1000), (0, 1000)],
                       close=True, dxfattribs={'layer': 'ROOMS'})
    msp.add_lwpolyline([(1000, 0), (2000, 0), (2000, 1000), (1000, 1000)],
                       close=True, dxfattribs={'layer': 'ROOMS'})
    for value, where in [('R', (500, 500)), ('R', (1500, 500)), ('S', (1600, 500))]:
        msp.add_text(value, dxfattribs={'insert': where, 'layer': 'LABELS'})
    result = cad_catalog('fixture.dxf', blob(doc), {
        'level': 'N1', 'unit': 'mm', 'confirm_units': True,
        'boundary_layer': 'ROOMS', 'tag_mode': 'text', 'tag_layer': 'LABELS'
    })
    assert not result['anchors']
    assert any(x['reason'] == 'duplicate_room_id' for x in result['omitted'])


def test_calibrated_mirrored_text_overlay_returns_correct_source_wcs():
    import zipfile
    from app.core.cad_annotations import annotation_proposal, annotation_export
    from app.core.cad_base import read_document
    from app.core.cad_scale import calibrate
    from app.core.cad_revision import sha
    from test_cad_annotations import rules
    doc = drawing()
    msp = doc.modelspace()
    h1 = msp.add_line((0, 0), (100, 0)).dxf.handle
    h2 = msp.add_line((0, 0), (0, 50)).dxf.handle
    msp.add_text('Mirrored anchor', dxfattribs={
        'insert': (100, 50, 0), 'extrusion': (0, 0, -1),
        'layer': 'LABELS',
    })
    source = blob(doc)
    req = {'schema': 'cad-scale/v1', 'source_sha256': sha(source), 'references': [
        {'handle': h1, 'length_m': 2.54, 'source_ref': 'Fixture horizontal'},
        {'handle': h2, 'length_m': 1.27, 'source_ref': 'Fixture vertical'},
    ]}
    certificate = calibrate('fixture.dxf', source, req)
    config = {'level': 'N1', 'unit': 'calibrated', 'tag_layer': 'LABELS',
              'confirm_units': True, 'calibration': {'request': req,
              'confirmation_sha256': certificate['confirmation_sha256']}}
    cat = annotations('fixture.dxf', source, config)
    assert cat['anchors'][0]['at_m'] == pytest.approx([-2.54, 1.27])
    request = rules(cat)
    request['rule']['offset_m'] = [.254, 0]
    review = annotation_proposal('fixture.dxf', source, config, request)
    output = annotation_export('fixture.dxf', source, config, request, review['confirmation_sha256'])
    with zipfile.ZipFile(io.BytesIO(output)) as z:
        assert z.read('original/base.dxf') == source
        d = read_document(z.read('overlays/electricidad.dxf'))
        assert tuple(d.modelspace().query('INSERT')[0].dxf.insert)[:2] == pytest.approx((-90, 50))
    # Review is bound to exact source bytes; no stale calibration accepted.
    with pytest.raises(ValueError, match='coincide'):
        annotations('fixture.dxf', source+b'\n', config)
