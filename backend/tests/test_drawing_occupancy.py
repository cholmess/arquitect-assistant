"""Occupancy load worked by hand from the table of OGUC 4.2.4."""
import pytest

from app.core.drawing_occupancy import USES, as_csv, dwelling_factor, floor_numbers, guess, schedule, table_rows, tables, validate


def building(*floors, gross=None):
    """floors: (z, [(name, m2), ...])"""
    out = [{'level': f'Piso {n}', 'z': z, 'rooms': [{'id': f'{n}-{i}', 'number': str(i), 'name': name, 'm2': m2} for i, (name, m2) in enumerate(rooms)]} for n, (z, rooms) in enumerate(floors, 1)]
    return {'floors': out, 'gross_m2': gross}


OFFICE = building((0, [('Oficinas', 100), ('Sala de reuniones', 20), ('Bodega', 8), ('Baño', 5), ('Pasillo', 12), ('Cocina', 6)]))


def test_office_adds_each_room_without_circulation_bathrooms_or_kitchen():
    load = schedule(OFFICE, validate({}))
    assert load['mode'] == 'recintos' and not load['pending']
    assert [r['load'] for r in load['floors'][0]['rooms']] == [10, 25, .2, 0, 0, 0]
    assert (load['load'], load['persons']) == (35.2, 36)


def test_person_corrects_a_use_and_counts_fixed_seats():
    load = schedule(OFFICE, validate({'rooms': {'1-1': 'exposicion', '1-2': {'seats': 12}, '1-5': 'educacion_cocina'}}))
    assert [r['load'] for r in load['floors'][0]['rooms']] == [10, 6.67, 12, 0, 0, .4]
    assert load['floors'][0]['rooms'][1]['chosen'] and not load['floors'][0]['rooms'][0]['chosen']
    assert load['persons'] == 30


def test_unknown_room_leaves_the_total_open_instead_of_guessing():
    load = schedule(building((0, [('Oficina', 50), ('Recinto 7', 30)])), validate({}))
    assert load['persons'] is None and load['pending'] == ['falta el uso de 1 recinto en Piso 1']
    assert table_rows(load)[-1][-1] == 'por definir' and 'Uso por definir' in as_csv(load).decode('utf-8-sig')


@pytest.mark.parametrize('area,factor', [(60, 15), (60.01, 20), (140, 20), (140.01, 30)])
def test_dwelling_brackets(area, factor):
    assert dwelling_factor(area) == factor


def test_flats_are_counted_one_by_one_with_the_shop_below():
    flats = building((0, [('Local comercial', 90)]), (3, [('Dormitorio 1', 12), ('Cocina', 8), ('Dormitorio 2', 12), ('Cocina', 7)]), gross=250)
    assert schedule(flats, validate({}))['pending'] == ['falta la superficie útil de cada vivienda']
    load = schedule(flats, validate({'units': [45, 72]}))
    assert [u['load'] for u in load['units']] == [3, 3.6]
    assert (load['load'], load['persons']) == (36.6, 37)


def test_two_kitchens_are_not_taken_for_one_house():
    pair = building((0, [('Dormitorio', 12), ('Cocina', 8), ('Dormitorio', 12), ('Cocina', 8)]), gross=120)
    assert schedule(pair, validate({}))['persons'] is None
    assert schedule(pair, validate({'mode': 'vivienda', 'units': [60, 60]}))['persons'] == 8


def test_house_without_a_measured_area_says_so():
    assert schedule(building((0, [('Dormitorio', 12)])), validate({}))['pending'] == ['falta la superficie útil de la vivienda']


def test_shop_factor_depends_on_the_storey():
    levels = [(-6, [('Tienda', 30)]), (-3, [('Tienda', 30)]), (0, [('Tienda', 30)]), (3, [('Tienda', 30)]), (6, [('Tienda', 30)])]
    load = schedule(building(*levels), validate({}))
    assert floor_numbers(building(*levels)['floors']) == [-2, -1, 1, 2, 3]
    assert [f['rooms'][0]['m2_per_person'] for f in load['floors']] == [5, 3, 3, 3, 5]


@pytest.mark.parametrize('name,use', [('BAÑO 2', 'no_suma'), ('Sala de Espera', 'consultorio_espera'), ('Oficina 3', 'oficinas'), ('Barra', None), ('Sala técnica', None),
                                      ('Hall de acceso', 'no_suma'), ('Dormitorio principal', 'vivienda'), ('Barbería', None), ('Meeting Room', 'reuniones'), ('', None)])
def test_names_are_matched_by_whole_words(name, use):
    assert guess(name) == use


@pytest.mark.parametrize('raw', [[], {'x': 1}, {'mode': 'otro'}, {'mode': []}, {'rooms': {'a': 'nada'}}, {'rooms': {'a': {'seats': 0}}}, {'rooms': {'a': {'seats': True}}}, {'rooms': {'a': []}}, {'units': [True]}, {'units': [1]}, {'units': [float('nan')]}])
def test_bad_choices_are_refused(raw):
    with pytest.raises(ValueError):
        validate(raw)


def test_long_table_is_split_and_every_room_is_kept():
    class Page:
        def __init__(self, title):
            self.title, self.words = title, []
        def text(self, value, *_):
            self.words.append(value)
        def path(self, *_):
            pass
    pages = tables(schedule(building((0, [(f'Oficina {n}', 10) for n in range(70)])), validate({})), 50, Page)
    assert [p.title for p in pages] == [f'Carga de ocupación ({n} de 3)' for n in (1, 2, 3)]
    assert sum(w.startswith('Oficina ') for p in pages for w in p.words) == 70 and pages[-1].words[-1] == '70'


def test_csv_does_not_run_formulas():
    text = as_csv(schedule(building((0, [('=1+1 oficina', 10)])), validate({}))).decode('utf-8-sig')
    assert "'=1+1 oficina" in text


def test_every_factor_is_positive_and_named():
    assert len(USES) == 37 and all(group and name and value > 0 for group, name, value in USES.values())
