"""Area schedule of a set: one scheme per floor, the table, and a CSV."""
import csv
import io

from shapely.geometry import Polygon

from app.core import drawing_dimensions

TABLE_ROWS, ROW = 30, 5.6


def number(value):
    whole, cents = f'{value:.2f}'.split('.')
    return f'{int(whole):,}'.replace(',', '.') + ',' + cents


def schedule(model):
    """Areas per floor. Totals add the rounded figures, so that the table adds up."""
    floors = []
    for index, view in enumerate(v for v in model['views'] if v['kind'] == 'plan'):
        floor = view['floor']
        rooms = [{'id': r.get('guid') or f'{index}-{n}', 'number': r.get('name') or '', 'name': r.get('label') or r.get('name') or 'Recinto sin nombre', 'm2': round(r['area_m2'], 2)} for n, r in enumerate(view['rooms']) if r.get('area_m2')]
        floors.append({'level': view['level']['name'], 'z': view['level']['z'], 'gross_m2': None if floor['gross_m2'] is None else round(floor['gross_m2'], 2),
                       'rooms': sorted(rooms, key=lambda r: (r['number'] == '', r['number'], r['name'])), 'rooms_m2': round(sum(r['m2'] for r in rooms), 2),
                       'voids_m2': round(sum(Polygon(v[0], v[1:]).area for v in floor['voids']), 2),
                       'patios_m2': round(sum(Polygon(v[0], v[1:]).area for v in floor['patios']), 2),
                       'open_covered_m2': round(sum(Polygon(v[0], v[1:]).area for v in floor['open_covered']), 2),
                       'rooms_from_walls': floor['rooms_from_walls'], 'notes': floor['notes']})
    known = [f['gross_m2'] for f in floors if f['gross_m2'] is not None]
    return {'floors': floors, 'gross_m2': round(sum(known), 2) if known and len(known) == len(floors) else None}


def table_rows(areas):
    """(kind, number, name, value) in reading order."""
    rows = []
    for floor in areas['floors']:
        rows.append(('floor', '', floor['level'], ''))
        rows += [('room', r['number'] if r['number'] != r['name'] else '', r['name'], number(r['m2'])) for r in floor['rooms']]
        if floor['voids_m2']:
            rows.append(('note', '', 'Vacíos descontados', number(floor['voids_m2'])))
        if floor['open_covered_m2']:
            rows.append(('note', '', 'Cubierto y abierto, sin sumar', number(floor['open_covered_m2'])))
        rows.append(('sum', '', 'Superficie edificada', '-' if floor['gross_m2'] is None else number(floor['gross_m2'])))
    rows.append(('total', '', 'Total superficie edificada', '-' if areas['gross_m2'] is None else number(areas['gross_m2'])))
    return rows


def tables(areas, scale, new):
    """The table as drawings on paper, split when it is long. new(title) makes one."""
    rows, out, chunk, header = table_rows(areas), [], [], None
    chunks = []
    for row in rows:
        if row[0] == 'floor':
            header = row
        if len(chunk) >= TABLE_ROWS and row[0] != 'total':
            chunks.append(chunk)
            chunk = [] if row[0] == 'floor' or header is None else [(*header[:2], header[2] + ' (continúa)', '')]
        chunk.append(row)
    chunks.append(chunk)
    k = scale / 1000
    for n, chunk in enumerate(chunks):
        d = new('Cuadro de superficies' + (f' ({n + 1} de {len(chunks)})' if len(chunks) > 1 else ''))
        w, y = 122, 0.
        d.text('N°', (0, y * k), 1.8, 'left', 'A-NIVEL')
        d.text('Recinto', (16 * k, y * k), 1.8, 'left', 'A-NIVEL')
        d.text('m²', (w * k, y * k), 1.8, 'right', 'A-NIVEL')
        for kind, code, name, value in chunk:
            y -= ROW * (1.5 if kind in ('floor', 'total') else 1)
            strong = kind in ('floor', 'sum', 'total')
            size = 3 if kind in ('floor', 'total') else 2.3
            layer = 'A-NIVEL' if kind == 'note' else 'A-TEXTO'
            d.text(code[:10], (0, y * k), 2.3, 'left', 'A-NIVEL')
            d.text(name[:44], ((0 if kind in ('floor', 'total') else 16) * k, y * k), size, 'left', layer)
            d.text(value, (w * k, y * k), size, 'right', layer)
            d.path('A-TEXTO' if strong else 'A-NIVEL', [(0, (y - 1.7) * k), (w * k, (y - 1.7) * k)])
        out.append(d)
    return out


def scheme(view, scale, new, width):
    """Outline of one floor with its built area, voids and patios."""
    floor = view['floor']
    if not floor['contour']:
        return None
    k = scale / 1000
    d = new('Esquema ' + view['level']['name'])
    holes = floor['voids'] + floor['patios']
    shape = Polygon()
    for rings in floor['contour']:
        shape = shape.union(Polygon(rings[0], rings[1:]))
    for rings in holes:
        shape = shape.difference(Polygon(rings[0], rings[1:]))
        d.path('A-SUPERFICIE-CONTORNO', rings[0][:-1], True)
        x0, y0, x1, y1 = Polygon(rings[0]).bounds
        d.path('A-SUPERFICIE-CONTORNO', [(x0, y0), (x1, y1)])
        d.path('A-SUPERFICIE-CONTORNO', [(x0, y1), (x1, y0)])
    for polygon in getattr(shape, 'geoms', [shape]):
        if polygon.geom_type == 'Polygon':
            d.fill('A-SUPERFICIE', [list(r.coords) for r in (polygon.exterior, *polygon.interiors)])
    for rings in floor['contour']:
        d.path('A-SUPERFICIE-CONTORNO', rings[0][:-1], True)
    if shape.is_empty:
        return None
    at = shape.representative_point() if not shape.contains(shape.centroid) else shape.centroid
    d.text(number(round(floor['gross_m2'], 2)) + ' m²', (at.x, at.y - 1.7 * k), 3.5)
    x0, y0, x1, y1 = d.bounds(scale)
    d.dims, _ = drawing_dimensions.outline(floor['contour'], Polygon(), (x0, y0, x1, y1), k, width)
    return d


def as_csv(areas):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';', lineterminator='\r\n')
    writer.writerow(['Piso', 'Número', 'Recinto', 'Superficie m²'])
    # A leading formula sign would run as a formula in a spreadsheet.
    safe = lambda v: "'" + v if v[:1] in ('=', '+', '-', '@', '\t') else v
    for floor in areas['floors']:
        for room in floor['rooms']:
            writer.writerow([safe(floor['level']), safe(room['number']), safe(room['name']), number(room['m2'])])
        for key, label in (('voids_m2', 'Vacíos descontados'), ('open_covered_m2', 'Cubierto y abierto, sin sumar')):
            if floor[key]:
                writer.writerow([safe(floor['level']), '', label, number(floor[key])])
        writer.writerow([safe(floor['level']), '', 'Superficie edificada', '' if floor['gross_m2'] is None else number(floor['gross_m2'])])
    writer.writerow(['Total', '', 'Superficie edificada', '' if areas['gross_m2'] is None else number(areas['gross_m2'])])
    return out.getvalue().encode('utf-8-sig')
