"""A sheet counts as changed only when what it shows has changed."""
import random
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.root
import fitz
import numpy as np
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


WHOLE, PART = 'M10 10H90V90H10Z', 'M30 30H70V70H30Z'


def solid(d, color='#171a1c'):
    return f'<path fill-rule="evenodd" fill="{color}" d="{d}"/>'


def page(*rows):
    return '<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="100pt" viewBox="0 0 100 100">' + ''.join(rows) + '</svg>'


def pixels(one, two):
    def drawn(text):
        with fitz.open(stream=text.encode(), filetype='svg') as doc:
            return np.frombuffer(doc[0].get_pixmap().samples, np.uint8).reshape(-1, 3).astype(int)
    return int((abs(drawn(one) - drawn(two)).max(1) > 60).sum())  # more than the soft edge of a line


@pytest.mark.parametrize('one,two', [
    ((solid(WHOLE), solid(PART, '#ffffff')), (solid(PART, '#ffffff'), solid(WHOLE))),  # a white patch over a wall, or under it
    ((solid(WHOLE + PART),), (solid(WHOLE), solid(PART))),  # a hole, or two solid walls
])
def test_sheets_that_look_different_never_share_a_fingerprint(one, two):
    assert pixels(page(*one), page(*two)) == 1600
    assert fingerprint(page(*one)) != fingerprint(page(*two))


def test_what_is_on_top_counts_only_where_two_colours_meet():
    thick = lambda d, color: f'<path fill="none" stroke="{color}" stroke-width="4" d="{d}"/>'
    red, black, far = thick('M10 50H90', '#d8321f'), thick('M50 10V90', '#171a1c'), thick('M95 5V9', '#171a1c')
    assert fingerprint(page(red, black)) != fingerprint(page(black, red))
    assert fingerprint(page(red, black)) == fingerprint(page(thick('M90 50H30M10 50H30', '#d8321f'), thick('M50 90V10', '#171a1c')))
    assert fingerprint(page(red, far)) == fingerprint(page(far, red))
    # A line that goes on in another colour, and a line whose end only touches the wall.
    assert fingerprint(page(thick('M10 20H50', '#d8321f'), thick('M40 20H80', '#171a1c'))) != fingerprint(page(thick('M40 20H80', '#171a1c'), thick('M10 20H50', '#d8321f')))
    letter = '<use data-text="a" xlink:href="#f" transform="matrix(9,0,0,-9,48,52)" fill="#171a1c"/>'
    shape = '<defs><path id="f" d="M0 0C.1 .1 .2 .2 .5 .5Z"/></defs>'
    assert fingerprint(page(shape, letter, solid(PART, '#ffffff'))) != fingerprint(page(shape, solid(PART, '#ffffff'), letter))
    assert fingerprint(page(shape, letter)) != fingerprint(page(shape.replace('.5 .5', '.5 .7'), letter))


def test_what_is_not_understood_is_told_as_a_change():
    plain = '<g opacity=".5">' + solid(WHOLE) + solid(PART) + '</g>'
    assert fingerprint(page(plain)) != fingerprint(page(plain.replace('.5', '.6')))
    assert fingerprint(page(solid(WHOLE).replace('/>', ' fill-opacity=".5"/>'))) != fingerprint(page(solid(WHOLE)))
    assert fingerprint(page("<rect width='9' height='9'/>")) != fingerprint(page("<rect width='8' height='9'/>"))


def test_a_long_fine_curve_does_not_flatten():
    arc = [(50 + 40 * np.cos(t), 50 + 40 * np.sin(t)) for t in np.linspace(0, .5, 400)]
    path = lambda points: line('M' + ' '.join(f'{x:.4f} {y:.4f}' for x, y in points))
    assert fingerprint(page(path(arc))) != fingerprint(page(path(arc[::399])))
    from app.core.sheet_print import corners
    kept = corners(arc)
    for x, y in arc:
        near = min(abs((b[0] - a[0]) * (a[1] - y) - (a[0] - x) * (b[1] - a[1])) / np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(kept, kept[1:]))
        assert near <= .011


@pytest.mark.parametrize('seed', range(40))
def test_any_order_and_any_cut_agree_with_the_pixels(seed):
    pick, colors = random.Random(seed), ['#171a1c', '#ffffff', '#d8321f']
    items = []
    for _ in range(pick.randint(2, 5)):
        x, y, w, h, c = pick.randrange(0, 55, 5), pick.randrange(0, 55, 5), pick.randrange(15, 45, 5), pick.randrange(15, 45, 5), pick.choice(colors)
        items.append(solid(f'M{x} {y}H{x + w}V{y + h}H{x}Z', c) if pick.random() < .5 else f'<path fill="none" stroke-linecap="round" stroke-width="{pick.choice([1, 2, 4])}" stroke="{c}" d="M{x} {y}L{x + w} {y + h}"/>')
    other = items[:]
    pick.shuffle(other)
    if pixels(page(*items), page(*other)) > 6:
        assert fingerprint(page(*items)) != fingerprint(page(*other))


def test_a_set_that_fails_is_not_told_as_sheets_that_went_away(monkeypatch):
    from app.core import drawing_set, specialty_set
    from app.core.shared_office import sheet_changes
    whole = model_versions.sheets(HOUSE.encode())
    assert whole['failed'] == {} and {'E-01', 'EL-01'} <= {s['code'] for s in whole['sheets']}

    def broken(*_):
        raise ValueError('El modelo tarda demasiado.')
    with monkeypatch.context() as m:
        m.setattr(specialty_set, 'compile_specialties', broken)
        part = model_versions.sheets(HOUSE.encode())
        with fitz.open(stream=model_versions.plans_pdf(HOUSE.encode()), filetype='pdf') as pdf:
            assert 'faltan las láminas de especialidades' in pdf[0].get_text().replace('\n', ' ') and len(pdf) == 1 + len(part['sheets'])
    for pair in ((whole, part), (part, whole), (part, part)):
        found = sheet_changes(*pair)
        assert found['gone'] == found['added'] == found['changed'] == [] and found['same'] == 7
        assert found['unknown'] == [{'part': 'especialidades', 'reason': 'El modelo tarda demasiado.'}]
    with monkeypatch.context() as m:
        m.setattr(drawing_set, 'compile_set', broken)
        found = sheet_changes(whole, model_versions.sheets(HOUSE.encode()))
    assert found['gone'] == [] and found['same'] == len(whole['sheets']) - 7 and [u['part'] for u in found['unknown']] == ['arquitectura']


def test_a_model_without_installations_did_not_fail():
    from app.core.shared_office import sheet_changes
    plain = (Path(__file__).resolve().parents[2] / 'frontend/public/examples/casa-dos-pisos/casa-dos-pisos.ifc').read_bytes()
    found = model_versions.sheets(plain)
    assert found['failed'] == {} and len(found['sheets']) == 7
    gone = sheet_changes(model_versions.sheets(HOUSE.encode()), found)
    assert gone['unknown'] == [] and 'EL-01' in {s['code'] for s in gone['gone']}
