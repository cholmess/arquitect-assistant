"""A sheet counts as changed only when what it shows has changed."""
import random
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.root
import pytest
from tests.test_model_merge import renumbered

from app.core import model_versions
from app.core.sheet_print import fingerprint

HOUSE = (Path(__file__).resolve().parents[2] / 'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc').read_text()


def svg(*rows):
    return '<svg><defs><path id="font_1_2" d="M0 0C1 1 2 2 3 3Z"/></defs>' + ''.join(rows) + '</svg>'


def line(d, color='#171a1c'):
    return f'<path fill="none" stroke="{color}" d="{d}"/>'


@pytest.mark.parametrize('same', [
    'M10 0V5H0V0H10', 'M0 5V0H10V5H0', 'M0 0H4 10V5H0V0', 'M4 0H10V5H0V0H4', 'M0 0L10 0 10 5 0 5Z'])
def test_the_same_outline_from_another_corner(same):
    assert fingerprint(svg(line('M0 0H10V5H0V0'))) == fingerprint(svg(line(same)))


@pytest.mark.parametrize('other', ['M0 0H10V5.1H0V0', 'M0 0H10V5H0', 'M0 0H10V5H0V0M1 1H2', 'M0 0L10 5'])
def test_another_outline_is_another_sheet(other):
    assert fingerprint(svg(line('M0 0H10V5H0V0'))) != fingerprint(svg(line(other)))


def test_order_colour_letters_and_curves():
    one, two = line('M0 0L10 5'), line('M0 5H10')
    assert fingerprint(svg(one, two)) == fingerprint(svg(two, one)) == fingerprint(svg(line('M10 5L5 2.5 0 0M0 5H4M4 5H10')))
    assert fingerprint(svg(one)) != fingerprint(svg(line('M0 0L10 5', '#d8321f')))
    letter = lambda c, x: f'<use data-text="{c}" xlink:href="#font_1_2" transform="matrix(9,0,0,-9,{x},3)" fill="#171a1c"/>'
    assert fingerprint(svg(letter('a', 1), letter('b', 5))) == fingerprint(svg(letter('b', 5), letter('a', 1)))
    assert fingerprint(svg(letter('a', 1))) != fingerprint(svg(letter('b', 1))) and fingerprint(svg(letter('a', 1))) != fingerprint(svg(letter('a', 2)))
    assert fingerprint(svg(line('M0 0C1 1 2 2 3 3'))) != fingerprint(svg(line('M0 0C1 1 2 3 3 3')))


def test_many_cuts_of_the_same_ring():
    ring, pick = [(0, 0), (30, 0), (30, 10), (22.5, 17.3), (0, 20)], random.Random(3)
    want = fingerprint(svg(line('M' + ' L'.join(f'{x} {y}' for x, y in ring) + 'Z')))
    for _ in range(40):
        points = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            points += [a] + ([((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)] if pick.random() < .5 else [])
        turn = pick.randrange(len(points))
        points = points[turn:] + points[:turn]
        points = points[::-1] if pick.random() < .5 else points
        assert fingerprint(svg(line('M' + ' L'.join(f'{x:g} {y:g}' for x, y in points) + 'Z'))) == want


def prints(text):
    return {s['code']: s['sha'] for s in model_versions.sheets(text.encode())['sheets']}


def test_a_kitchen_opening_does_not_change_the_roof_or_the_facades():
    f = ifcopenshell.file.from_string(HOUSE)
    hole = next(e for e in f.by_type('IfcOpeningElement') if e.Name == 'Tabique escalera P1 vano 1')
    hole.Representation.Representations[0].Items[0].Depth = 2.4
    for p in hole.Representation.Representations[0].Items[0].SweptArea.OuterCurve.Points:
        x, y = p.Coordinates
        p.Coordinates = (x, 1.75 if abs(y - 2.1) < 1e-6 else y)
    ifcopenshell.api.root.remove_product(f, product=next(e for e in f.by_type('IfcDoor') if e.Name == 'Tabique escalera P1 puerta 1'))
    before, after = prints(HOUSE), prints(f.to_string())
    changed = {code for code in before if before[code] != after[code]}
    assert 'A-01' in changed and not changed & {'A-02', 'A-03', 'A-05', 'A-06', 'A-07'}


def test_the_same_model_exported_again_changes_no_sheet():
    assert prints(HOUSE) == prints(renumbered(HOUSE))
