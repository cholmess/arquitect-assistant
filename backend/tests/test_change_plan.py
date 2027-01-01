"""What changed between two versions, drawn on the plan."""
from pathlib import Path

import ifcopenshell
import pytest

from app.core import model_versions

HOUSE = (Path(__file__).resolve().parents[2] / 'frontend/public/examples/casa-dos-pisos/casa-dos-pisos.ifc').read_bytes()

HOUSE_WITH_SERVICES = Path(__file__).resolve().parents[2] / 'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc'


def plan(change):
    f = ifcopenshell.file.from_string(HOUSE.decode())
    change(f)
    return model_versions.plan(HOUSE, f.to_string().encode())['levels']


def named(f, kind, name):
    return next(e for e in f.by_type(kind) if e.Name == name)


def widen(f):
    window = named(f, 'IfcWindow', 'Muro poniente P1 ventana 1')
    for item in (window, window.FillsVoids[0].RelatingOpeningElement):
        for p in item.Representation.Representations[0].Items[0].SweptArea.OuterCurve.Points:
            x, y = p.Coordinates
            p.Coordinates = (x, y + 1. if y > 2.5 else y)


def area(rings):
    total = 0
    for r in rings:
        points = list(zip(r[::2], r[1::2]))
        total += sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(points, points[1:] + points[:1])) / 2
    return abs(total)


def test_a_wider_window_takes_one_metre_of_wall():
    first, second = plan(widen)
    assert [first['name'], second['name']] == ['Primer piso', 'Segundo piso']
    assert area(first['walls_gone']) == pytest.approx(.2, abs=.005) and not first['walls_new']
    assert [e['kind'] for e in first['new']] == ['vano'] and not first['gone']
    assert all(m['box'][1::2] == pytest.approx([3, 4], abs=.01) for m in first['marks']) and len(first['marks']) == 2
    assert not (second['marks'] or second['walls_gone'] or second['walls_new'])


def test_a_partition_that_is_taken_down_and_a_room_that_changes_use():
    def change(f):
        wall = named(f, 'IfcWall', 'Tabique dormitorios')
        ifcopenshell.api.run('root.remove_product', f, product=wall)
        next(s for s in f.by_type('IfcSpace') if s.LongName == 'Cocina').LongName = 'Taller'
    import ifcopenshell.api.root  # noqa: F401
    first, second = plan(change)
    assert area(second['walls_gone']) == pytest.approx(.5, abs=.03) and not second['walls_new']
    room = next(r for r in first['rooms'] if r['text'] == 'Taller')
    assert room['was'] == 'Cocina' and room['guid'] in {m['guid'] for m in first['marks']}


def test_same_model_has_nothing_to_mark():
    for level in plan(lambda f: None):
        assert not (level['marks'] or level['walls_gone'] or level['walls_new'] or level['gone'] or level['new'])
        assert {s['state'] for s in level['swings']} <= {'same'}


def test_the_steps_of_a_stair_are_drawn_and_pipes_are_left_to_their_sheets():
    house = HOUSE_WITH_SERVICES.read_bytes()
    first = model_versions.plan(house, house)['levels'][0]
    assert any(len(e['rings']) > 8 for e in first['same'])
    assert len(first['same']) < 40 and first['extent'][2] < 11


def compared(change):
    f = ifcopenshell.file.from_string(HOUSE.decode())
    change(f)
    blob = f.to_string().encode()
    return model_versions.compare(HOUSE, blob)['items'], model_versions.plan(HOUSE, blob)


def test_a_lower_wall_tells_its_height_and_is_not_drawn_as_demolished():
    def change(f):
        body = named(f, 'IfcWall', 'Muro poniente P1').Representation.Representations[0].Items[0]
        body.Depth = 1.1
    items, drawn = compared(change)
    assert [(i['name'], i['details']) for i in items] == [('Muro poniente P1', [{'what': 'altura', 'before': '2,50 m', 'after': '1,10 m'}])]
    first = drawn['levels'][0]
    assert not first['walls_gone'] and not first['walls_new'] and len(first['marks']) == 1
    front, = drawn['elevations']
    assert front['before'] == [0, 2.5] and front['after'] == [0, 1.1] and front['level'] == 'Primer piso'
    assert front['gone'] and not front['new']


def test_a_higher_sill_is_seen_from_the_front():
    def change(f):
        window = named(f, 'IfcWindow', 'Muro poniente P1 ventana 1')
        for item in (window, window.FillsVoids[0].RelatingOpeningElement):
            body = item.Representation.Representations[0].Items[0]
            x, y, z = body.Position.Location.Coordinates if body.Position else (0., 0., 0.)
            body.Position = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((x, y, z + .3)))
    items, drawn = compared(change)
    assert [(i['name'], i['details']) for i in items] == [('Muro poniente P1 ventana 1', [{'what': 'posición', 'before': '', 'after': 'sube 0,30 m'}])]
    front, = (e for e in drawn['elevations'] if e['guid'] == items[0]['guid'])
    assert front['after'][0] - front['before'][0] == pytest.approx(.3) and any(s['kind'] == 'muro' for s in front['same'])


def test_a_change_that_the_plan_shows_has_no_elevation():
    items, drawn = compared(widen)
    assert {'what': 'ancho', 'before': '1,60 m', 'after': '2,60 m'} in items[0]['details'] and not drawn['elevations']
