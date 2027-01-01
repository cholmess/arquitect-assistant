import json
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.root
import ifcopenshell.guid
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/core'))
from model_merge import InputError, Model, changes, compare, merge, read  # noqa: E402

HOUSE = (Path(__file__).resolve().parents[2] / 'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc').read_text()


def edited(change, text=HOUSE):
    f = ifcopenshell.file.from_string(text)
    change(f)
    return f.to_string()


def renumbered(text):
    """The same model as another program would export it: other numbers, other relation ids."""
    source, target = ifcopenshell.file.from_string(text), ifcopenshell.file(schema='IFC4')
    target.create_entity('IfcPerson')
    for e in sorted(source, key=lambda e: -e.id()):
        target.add(e)
    for rel in target.by_type('IfcRelationship') + target.by_type('IfcPropertySet'):
        rel.GlobalId = ifcopenshell.guid.new()
    return target.to_string()


def walls(f):
    return sorted(f.by_type('IfcWall'), key=lambda w: w.GlobalId)


def doors(f):
    return sorted(f.by_type('IfcDoor'), key=lambda w: w.GlobalId)


def joined(base, proposed, current, choices=None):
    plan, conflicts = merge(read(base), read(proposed), read(current), choices)
    return (None if plan.unresolved else plan.apply()), conflicts


def raise_wall(index, depth):
    def change(f):
        walls(f)[index].Representation.Representations[0].Items[0].Depth = depth
    return change


def rename(kind, index, name):
    def change(f):
        sorted(f.by_type(kind), key=lambda w: w.GlobalId)[index].Name = name
    return change


def remove(pick):
    def change(f):
        item = pick(f)
        for rel in item.FillsVoids if item.is_a('IfcDoor') else ():
            opening = rel.RelatingOpeningElement
            for x in (*opening.VoidsElements, *opening.HasFillings):
                f.remove(x)
            f.remove(opening)
        for rel in f.get_inverse(item):
            if rel.is_a('IfcRelContainedInSpatialStructure'):
                rel.RelatedElements = [x for x in rel.RelatedElements if x != item]
            elif rel.is_a('IfcRelationship'):
                f.remove(rel)
        f.remove(item)
    return change


def window_in(index, name='Ventana nueva'):
    """An opening and its window, as an authoring program adds them to a wall."""
    def change(f):
        wall = walls(f)[index]
        like = f.by_type('IfcWindow')[0]
        hole = like.FillsVoids[0].RelatingOpeningElement
        place = lambda: f.createIfcLocalPlacement(wall.ObjectPlacement, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((.5, 0., .9))))
        opening = f.createIfcOpeningElement(ifcopenshell.guid.new(), None, 'Vano', None, None, place(), hole.Representation)
        window = f.createIfcWindow(ifcopenshell.guid.new(), None, name, None, None, place(), like.Representation)
        f.createIfcRelVoidsElement(ifcopenshell.guid.new(), None, None, None, wall, opening)
        f.createIfcRelFillsElement(ifcopenshell.guid.new(), None, None, None, opening, window)
        next(s for s in wall.ContainedInStructure).RelatedElements += (window,)
        f.createIfcRelDefinesByProperties(ifcopenshell.guid.new(), None, None, None, [window],
                                          f.createIfcPropertySet(ifcopenshell.guid.new(), None, 'Pset_WindowCommon', None, [f.createIfcPropertySingleValue('IsExternal', None, f.createIfcBoolean(True))]))
    return change


def both(*steps):
    return lambda f: [s(f) for s in steps]


def test_same_model_exported_again_has_no_changes():
    again = renumbered(HOUSE)
    assert again != HOUSE
    assert changes(read(HOUSE), read(again)) == {}
    assert compare(read(HOUSE), read(again))['kept_identity'] == 1


def test_comparison_tells_what_changed_in_words():
    def change(f):
        raise_wall(0, 3.1)(f)
        rename('IfcSpace', 0, 'Estudio')(f)
        doors(f)[0].OverallWidth = 1.05
    result = compare(read(HOUSE), read(edited(both(change, window_in(3)))))
    assert result['counts'] == {'added': 1, 'removed': 0, 'modified': 3}
    told = {(i['kind'], i['status'], d['what'], d['after']) for i in result['items'] for d in i['details'] or [{'what': '', 'after': ''}]}
    assert ('Ventana', 'added', '', '') in told and ('Muro', 'modified', 'altura', '3,10 m') in told
    assert ('Recinto', 'modified', 'nombre', 'Estudio') in told and ('Puerta', 'modified', 'ancho', '1,05 m') in told
    assert all(i['storey'] for i in result['items'])
    json.dumps(result)


@pytest.mark.parametrize('export', [str, renumbered])
def test_two_people_change_different_things_and_nothing_is_lost(export):
    mine = export(edited(both(raise_wall(0, 3.1), window_in(3))))
    other = edited(both(rename('IfcSpace', 0, 'Estudio'), remove(lambda f: doors(f)[0]), raise_wall(5, 2.2)))
    text, conflicts = joined(HOUSE, mine, other)
    assert conflicts == []
    f = ifcopenshell.file.from_string(text)
    assert walls(f)[0].Representation.Representations[0].Items[0].Depth == 3.1
    assert walls(f)[5].Representation.Representations[0].Items[0].Depth == 2.2
    assert sorted(f.by_type('IfcSpace'), key=lambda s: s.GlobalId)[0].Name == 'Estudio'
    window = next(w for w in f.by_type('IfcWindow') if w.Name == 'Ventana nueva')
    assert window.FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement == walls(f)[3]
    assert window.ObjectPlacement.PlacementRelTo == walls(f)[3].ObjectPlacement
    assert window.ContainedInStructure and window.IsDefinedBy
    assert len(f.by_type('IfcDoor')) == 6 and len(f.by_type('IfcWindow')) == 15
    # Joining in the other order describes the same building.
    swapped, _ = joined(HOUSE, other, mine)
    assert changes(read(text), read(swapped)) == {}
    # Only what the two people changed is different from where they started.
    assert set(compare(read(HOUSE), read(text))['touched']) == set(compare(read(HOUSE), read(mine))['touched']) | set(compare(read(HOUSE), read(other))['touched'])


def test_different_data_of_one_element_is_joined():
    text, conflicts = joined(HOUSE, edited(raise_wall(0, 3.1)), edited(rename('IfcWall', 0, 'Muro cortafuego')))
    wall = walls(ifcopenshell.file.from_string(text))[0]
    assert conflicts == [] and wall.Name == 'Muro cortafuego' and wall.Representation.Representations[0].Items[0].Depth == 3.1


def test_same_change_twice_is_no_conflict():
    text, conflicts = joined(HOUSE, edited(raise_wall(0, 3.1)), renumbered(edited(raise_wall(0, 3.1))))
    assert conflicts == [] and walls(ifcopenshell.file.from_string(text))[0].Representation.Representations[0].Items[0].Depth == 3.1


def test_same_wall_changed_twice_waits_for_a_choice():
    mine, other = edited(both(raise_wall(0, 3.1), raise_wall(1, 2.9))), edited(raise_wall(0, 2.1))
    text, conflicts = joined(HOUSE, mine, other)
    assert text is None and [c['conflict'] for c in conflicts] == ['both_changed'] and conflicts[0]['kind'] == 'Muro'
    guid = conflicts[0]['guid']
    for choice, depth in (('proposal', 3.1), ('current', 2.1)):
        text, _ = joined(HOUSE, mine, other, {guid: choice})
        f = ifcopenshell.file.from_string(text)
        assert [w.Representation.Representations[0].Items[0].Depth for w in walls(f)[:2]] == [depth, 2.9]


def wall_and_its_holes(index):
    def change(f):
        wall = walls(f)[index]
        for rel in wall.HasOpenings:
            opening = rel.RelatedOpeningElement
            for fill in opening.HasFillings:
                remove(lambda _, x=fill.RelatedBuildingElement: x if not x.is_a('IfcDoor') else x)(f) if fill.RelatedBuildingElement.is_a('IfcDoor') else (remove(lambda _, x=fill.RelatedBuildingElement: x)(f))
        for rel in wall.HasOpenings:
            opening = rel.RelatedOpeningElement
            f.remove(rel)
            f.remove(opening)
        remove(lambda f: walls(f)[index])(f)
    return change


def test_window_added_to_a_wall_that_was_removed():
    mine, other = edited(window_in(3)), edited(wall_and_its_holes(3))
    guid = walls(ifcopenshell.file.from_string(HOUSE))[3].GlobalId
    text, conflicts = joined(HOUSE, mine, other)
    assert text is None and [(c['guid'], c['conflict'], c['current']) for c in conflicts] == [(guid, 'removed_in_current', 'removed')]
    kept = ifcopenshell.file.from_string(joined(HOUSE, mine, other, {guid: 'proposal'})[0])
    window = next(w for w in kept.by_type('IfcWindow') if w.Name == 'Ventana nueva')
    assert window.FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement.GlobalId == guid
    dropped = joined(HOUSE, mine, other, {guid: 'current'})[0]
    assert changes(read(other), read(dropped)) == {}


def test_wall_removed_while_somebody_added_a_window_to_it():
    mine, other = edited(wall_and_its_holes(3)), edited(window_in(3))
    guid = walls(ifcopenshell.file.from_string(HOUSE))[3].GlobalId
    text, conflicts = joined(HOUSE, mine, other)
    assert text is None and [(c['guid'], c['conflict']) for c in conflicts] == [(guid, 'removed_in_proposal')]
    assert changes(read(other), read(joined(HOUSE, mine, other, {guid: 'current'})[0])) == {}
    assert changes(read(mine), read(joined(HOUSE, mine, other, {guid: 'proposal'})[0])) == {}


def test_what_hangs_from_a_moved_wall_follows_it():
    def move(f):
        wall = walls(f)[3]
        wall.ObjectPlacement.RelativePlacement = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((2., 0., 0.)))
    text, conflicts = joined(HOUSE, edited(window_in(3)), edited(move))
    f = ifcopenshell.file.from_string(text)
    import ifcopenshell.util.placement as placement
    window = next(w for w in f.by_type('IfcWindow') if w.Name == 'Ventana nueva')
    assert conflicts == [] and placement.get_local_placement(window.ObjectPlacement)[0, 3] == pytest.approx(2.5)


def test_element_changes_class_and_keeps_its_relations():
    def change(f):
        ifcopenshell.api.root.reassign_class(f, product=walls(f)[3], ifc_class='IfcCurtainWall')
    mine = edited(change)
    text, conflicts = joined(HOUSE, mine, edited(rename('IfcWall', 3, 'Fachada')))
    f = ifcopenshell.file.from_string(text)
    wall = f.by_type('IfcCurtainWall')[0]
    assert conflicts == [] and wall.Name == 'Fachada' and wall.ContainedInStructure
    assert len(wall.HasOpenings) == len(walls(ifcopenshell.file.from_string(HOUSE))[3].HasOpenings)


def test_systems_types_styles_and_layers_travel_with_the_new_element():
    def change(f):
        wall = walls(f)[2]
        item = wall.Representation.Representations[0].Items[0]
        item.Depth = 3.3
        colour = f.createIfcSurfaceStyleShading(f.createIfcColourRgb(None, .8, .2, .1))
        f.createIfcStyledItem(item, [f.createIfcSurfaceStyle('Ladrillo', 'BOTH', [colour])])
        f.createIfcPresentationLayerAssignment('A-MURO', None, [wall.Representation.Representations[0]])
        kind = f.createIfcWallType(ifcopenshell.guid.new(), None, 'Albañilería 15', PredefinedType='STANDARD')
        f.createIfcRelDefinesByType(ifcopenshell.guid.new(), None, None, None, [wall, walls(f)[4]], kind)
        pipe = f.by_type('IfcPipeSegment')[0]
        system = f.createIfcDistributionSystem(ifcopenshell.guid.new(), None, 'Riego')
        f.createIfcRelAssignsToGroup(ifcopenshell.guid.new(), None, None, None, [pipe], None, system)
    text, conflicts = joined(HOUSE, edited(change), edited(rename('IfcWall', 2, 'Otro')))
    f = ifcopenshell.file.from_string(text)
    wall = walls(f)[2]
    item = wall.Representation.Representations[0].Items[0]
    assert conflicts == [] and item.StyledByItem[0].Styles[0].Name == 'Ladrillo'
    assert [x.Name for x in f.by_type('IfcPresentationLayerAssignment')] == ['A-MURO']
    assert len(f.by_type('IfcWallType')) == 1 and wall.IsTypedBy[0].RelatingType == walls(f)[4].IsTypedBy[0].RelatingType
    assert 'Riego' in {r.RelatingGroup.Name for r in f.by_type('IfcPipeSegment')[0].HasAssignments}


def test_moved_to_two_storeys_is_a_conflict():
    def to(name):
        def change(f):
            wall = walls(f)[0]
            for r in wall.ContainedInStructure:
                r.RelatedElements = [x for x in r.RelatedElements if x != wall]
            storey = next((s for s in f.by_type('IfcBuildingStorey') if s.Name == name), None) or f.by_type('IfcBuilding')[0]
            f.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, [wall], storey)
        return change
    f = ifcopenshell.file.from_string(HOUSE)
    now = walls(f)[0].ContainedInStructure[0].RelatingStructure.Name
    first, second = [s.Name for s in f.by_type('IfcBuildingStorey') if s.Name != now][:2]
    mine, other = edited(to(first)), edited(to(second))
    _, conflicts = joined(HOUSE, mine, other)
    assert [c['conflict'] for c in conflicts] == ['both_changed']
    merged = ifcopenshell.file.from_string(joined(HOUSE, mine, other, {conflicts[0]['guid']: 'proposal'})[0])
    assert [r.RelatingStructure.Name for r in walls(merged)[0].ContainedInStructure] == [first]


def test_data_of_a_door_whose_opening_was_filled_in():
    """Somebody closes the opening and leaves the door loose; the door keeps the new data of the other."""
    def close(f):
        for rel in doors(f)[0].FillsVoids:
            opening = rel.RelatingOpeningElement
            for x in opening.VoidsElements:
                f.remove(x)
            f.remove(rel)
            f.remove(opening)
    for one, two in ((close, rename('IfcDoor', 0, 'P-01')), (rename('IfcDoor', 0, 'P-01'), close)):
        text, conflicts = joined(HOUSE, edited(one), edited(two))
        door = doors(ifcopenshell.file.from_string(text))[0]
        assert conflicts == [] and door.Name == 'P-01' and not door.FillsVoids


def test_other_units_are_refused():
    def change(f):
        next(u for u in f.by_type('IfcSIUnit') if u.UnitType == 'LENGTHUNIT').Prefix = 'MILLI'
    with pytest.raises(InputError, match='unidades'):
        joined(HOUSE, edited(change), HOUSE)


def test_unreadable_or_repeated_identities():
    with pytest.raises(InputError):
        read('esto no es un IFC')
    with pytest.raises(InputError, match='repite'):
        read(edited(lambda f: setattr(walls(f)[0], 'GlobalId', walls(f)[1].GlobalId)))
