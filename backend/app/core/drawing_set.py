"""Architecture sheet set (plans, roof, sections, elevations) from one IFC model.

The worker returns exact view geometry; this module only arranges it on paper
and writes the same primitives to PDF and to editable DXF.
"""
import io
import json
import math
import re
import unicodedata
import zipfile

import ezdxf
import fitz
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import LineString, Polygon, box
from shapely.affinity import translate
from shapely.ops import unary_union
from shapely.strtree import STRtree

from app.core import brand, drawing_areas, drawing_dimensions, drawing_occupancy, site_sheet
from app.core.cad_revision import sha
from app.core.ifc_runtime import IFCWorkerError, run_json_worker

SCHEMA = 'architecture-drawing-set/v1'
MAX_FILE = 16 * 1024 * 1024
PT = 72 / 25.4
PAPERS = {'A3': (420, 297), 'A2': (594, 420), 'A1': (841, 594), 'A0': (1189, 841)}
SCALES = (20, 25, 50, 75, 100, 200, 500)
DETAILS = {'address': 'Dirección', 'owner': 'Propietario', 'architect': 'Arquitecto'}
OPTIONS = {'scale', 'paper', 'cut_height_m', 'sections', 'project', 'office', 'dimensions', 'occupancy', 'site', *DETAILS}
MARGIN, BAND, CAPTION, GAP = 10, 26, 14, 16
NOTE = 2.2  # capital height of the notes above the title block
INK, GREY, LIGHT = (.09, .1, .11), (.42, .44, .46), (.62, .64, .66)
ALERT = (.70, .15, .12)  # what a sheet assumes and nobody has confirmed
TONE, GLASS = (.90, .91, .92), (.88, .91, .93)
# layer: (line weight mm, PDF colour, DXF colour index, dash in paper mm)
LAYERS = {
    'A-VIDRIO': (.05, GLASS, 254, None), 'A-SUPERFICIE': (.05, TONE, 254, None),
    'A-MURO-CORTE': (.5, INK, 7, None), 'A-LOSA-CORTE': (.5, INK, 7, None), 'A-CONTORNO': (.5, INK, 7, None),
    'A-ARISTA': (.25, INK, 7, None), 'A-PUERTA': (.18, INK, 7, None), 'A-VENTANA': (.18, INK, 7, None), 'A-MOBILIARIO': (.13, GREY, 8, None),
    'A-OTROS-CORTE': (.18, INK, 7, None), 'A-PROYECCION': (.13, INK, 7, None), 'A-ESCALERA': (.18, INK, 7, None),
    'A-COTA': (.13, INK, 7, None), 'A-COTA-MARCA': (.3, INK, 7, None), 'A-SUPERFICIE-CONTORNO': (.3, INK, 7, None),
    'A-TEXTO': (.18, INK, 7, None), 'A-NIVEL': (.13, GREY, 8, None), 'A-LINEA-CORTE': (.18, INK, 7, (6, 1.5, 1, 1.5)),
    'A-LAMINA': (.18, INK, 7, None), 'A-SUPUESTO': (.18, ALERT, 1, None), **site_sheet.LAYERS,
}
HALIGN = {'left': TextEntityAlignment.LEFT, 'center': TextEntityAlignment.CENTER, 'right': TextEntityAlignment.RIGHT}


def latin(value, limit=80):
    """Text that both the PDF core font and a CAD font can show."""
    value = unicodedata.normalize('NFC', str(value or '')).replace('\u2013', '-').replace('\u2014', '-').replace('\u2019', "'")
    value = ''.join(c for c in value if c.isprintable())
    return ' '.join(value.encode('latin-1', 'replace').decode('latin-1').split())[:limit]


def validate_options(raw):
    if not isinstance(raw, dict) or set(raw) - OPTIONS:
        raise ValueError('Opciones del juego no válidas.')
    number = lambda v: type(v) in (int, float) and math.isfinite(v)
    scale, paper = raw.get('scale', 'auto'), raw.get('paper', 'auto')
    if scale != 'auto' and scale not in SCALES or isinstance(scale, bool):
        raise ValueError('Escala no disponible.')
    if paper != 'auto' and paper not in PAPERS:
        raise ValueError('Formato de lámina no disponible.')
    height = raw.get('cut_height_m', 1.2)
    if not number(height) or not .3 <= height <= 3:
        raise ValueError('La altura de corte de las plantas debe estar entre 0,3 y 3 m.')
    sections = raw.get('sections', {})
    if not isinstance(sections, dict) or set(sections) - {'A', 'B'} or not all(number(v) and 0 < v < 1e4 for v in sections.values()):
        raise ValueError('La posición de un corte debe ser una distancia en metros.')
    if not isinstance(raw.get('dimensions', True), bool):
        raise ValueError('Opciones del juego no válidas.')
    texts = {}
    for key in ('project', 'office', *DETAILS):
        if not isinstance(raw.get(key, ''), str) or len(raw.get(key, '')) > 80:
            raise ValueError('Los textos de la viñeta admiten hasta 80 caracteres.')
        texts[key] = latin(raw.get(key, ''))
    return {'scale': scale, 'paper': paper, 'cut_height_m': height, 'sections': sections, 'dimensions': raw.get('dimensions', True), 'occupancy': drawing_occupancy.validate(raw.get('occupancy', {})), 'site': site_sheet.validate(raw.get('site')), **texts}


def meters(value):
    text = f'{abs(value):.2f}'.replace('.', ',')
    return ('±' if text == '0,00' else '+' if value > 0 else '-') + text


def compass(facing, north):
    """Side of the building, only when the model states where north is."""
    if not north:
        return None
    angle = math.degrees(math.atan2(north[1], north[0]) - math.atan2(facing[1], facing[0])) % 360
    return ('norte', 'nororiente', 'oriente', 'suroriente', 'sur', 'surponiente', 'poniente', 'norponiente')[round(angle / 45) % 8]


class Drawing:
    """One view in metres: polygons, lines and texts, each on a named layer."""
    def __init__(self, title, kind, scale=None, note=''):
        self.title, self.kind = title, kind
        self.scale, self.note = scale, note  # its own scale, when it is not the scale of the set
        self.fills, self.paths, self.texts, self.dims = [], [], [], []
        self.turned, self.aligned = [], []  # texts and dimensions that follow a side of the lot
        self.under = {'A-VIDRIO', 'A-SUPERFICIE'}  # fills that go below the lines

    def fill(self, layer, rings):
        self.fills.append((layer, rings))

    def path(self, layer, points, closed=False):
        self.paths.append((layer, [tuple(p) for p in points], closed))

    def text(self, value, at, height, align='center', layer='A-TEXTO'):
        """Height in paper millimetres."""
        self.texts.append((layer, latin(value, 140), tuple(at), height, align))

    def bounds(self, scale):
        points = [p for _, path, _ in self.paths for p in path] + [p for _, rings in self.fills for r in rings for p in r]
        for _, value, (x, y), height, align in self.texts:
            width, h = text_width(value, height) * scale / 1000, height * scale / 1000
            left = x - {'left': 0, 'center': width / 2, 'right': width}[align]
            points += [(left, y), (left + width, y + h)]
        for dim in self.dims:
            lines, _, value, (x, y), _ = drawing_dimensions.parts(dim, scale / 1000, text_width)
            half = (text_width(value, drawing_dimensions.TEXT) / 2 + 1) * scale / 1000
            points += [p for line in lines for p in line] + [(x - half, y - half), (x + half, y + half)]
        for dim in self.aligned:
            lines, _, _, middle, _ = drawing_dimensions.aligned_parts(dim, scale / 1000, text_width)
            points += [middle, *(p for line in lines for p in line)]
        for _, value, (x, y), height, angle in self.turned:
            half, c, s = text_width(value, height) / 2 * scale / 1000, math.cos(math.radians(angle)), math.sin(math.radians(angle))
            up = height * scale / 1000
            points += [(x + way * half * c - side * up * s, y + way * half * s + side * up * c) for way in (-1, 1) for side in (-1, 1)]
        return min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)


def text_width(value, height):
    # Height is the capital height; Helvetica capitals are 0.718 em tall.
    return fitz.get_text_length(value, fontname='helv', fontsize=height * PT / .718) / PT


def room_labels(rooms, scale, avoid=(), furniture=()):
    """Name and number inside each room, never over another label; clear of furniture when it fits."""
    clutter = STRtree(furniture)
    placed, omitted, used = [], [], []
    k = scale / 1000
    rows = []
    for room in rooms:
        lines = [v for v in dict.fromkeys(latin(room.get(key), 40) for key in ('label', 'name')) if v]
        if lines and room.get('area_m2'):
            lines.append(drawing_areas.number(room['area_m2']) + ' m²')
        polygon = Polygon(room['polygon']) if room.get('polygon') else None
        if not lines or polygon is None or not polygon.is_valid or polygon.area < .05:
            omitted.append({'guid': room['guid'], 'reason': 'sin nombre' if not lines else 'contorno no cerrado'})
        else:
            rows.append((polygon.area, room['guid'], polygon, lines))
    for _, guid, polygon, lines in sorted(rows, key=lambda r: r[:2]):
        for size, clear in ((2.5, True), (1.8, True), (2.5, False), (1.8, False)):
            w = (max(text_width(v, size) for v in lines) + 2) * k
            h = (size * (1.9 * len(lines) - .9) + 2) * k
            x0, y0, x1, y1 = polygon.bounds
            center = polygon.centroid
            points = sorted([(center.x, center.y), *((x0 + (x1 - x0) * i / 10, y0 + (y1 - y0) * j / 10) for i in range(1, 10) for j in range(1, 10))],
                            key=lambda p: (math.dist(p, (center.x, center.y)), p))
            spot = next((p for p in points if polygon.contains(b := box(p[0] - w / 2, p[1] - h / 2, p[0] + w / 2, p[1] + h / 2)) and not any(b.intersects(o) for o in (*used, *avoid)) and not (clear and len(clutter.query(b, 'intersects')))), None)
            if spot:
                used.append(box(spot[0] - w / 2, spot[1] - h / 2, spot[0] + w / 2, spot[1] + h / 2))
                top = spot[1] + h / 2 - k
                placed.append((lines, [(spot[0], top - size * k * (1 + 1.9 * i)) for i in range(len(lines))], size))
                break
        else:
            omitted.append({'guid': guid, 'reason': 'la etiqueta no cabe'})
    return placed, omitted


def broken_stairs(view):
    """Stairs cut by a plan end in a break line; what lies past it is not drawn."""
    parts = [p for p in view['open'] if p['type'].startswith('IfcStair')]
    if not parts:
        return view, []
    lines, breaks = [LineString(line) for line in view['lines']], []
    for part in parts:
        ring = Polygon(part['rings'][0])
        path = next((s['path'] for s in view['stairs'] if s['word'] == 'sube' and LineString(s['path']).distance(ring) < 1), None)
        if path is None:
            continue
        (px, py), (qx, qy) = path[-2], path[-1]
        size = math.hypot(qx - px, qy - py)
        ux, uy = (qx - px) / size, (qy - py) / size
        along = [x * ux + y * uy for x, y in ring.exterior.coords]
        across = [-x * uy + y * ux for x, y in ring.exterior.coords]
        near, left, right = min(along), min(across), max(across)
        at = lambda s, t: (s * ux - t * uy, s * uy + t * ux)
        lean = .3 * (right - left)
        past = Polygon([at(near, left - .02), at(near + lean, right + .02), at(max(along) + .8, right + .02), at(max(along) + .8, left - .02)])
        lines = [line.difference(past) for line in lines]
        breaks += [[at(near + d, left - .06), at(near + lean + d, right + .06)] for d in (0, .06)]
    kept = [list(g.coords) for line in lines for g in getattr(line, 'geoms', [line]) if g.length > .005]
    return {**view, 'lines': kept, 'open': [p for p in view['open'] if p not in parts]}, breaks


def view_drawing(view, model, scale, dimensions=True):
    """Turn worker geometry into a drawing with its annotations."""
    k = scale / 1000  # metres per paper millimetre
    kind = view['kind']
    breaks = []
    if kind == 'plan':
        view, breaks = broken_stairs(view)
    names = {i: compass(v['facing'], model['true_north']) for v in model['views'] if v['kind'] == 'elevation' for i in [v['number']]}
    if len(set(names.values())) < 4:
        names = {}
    title = {'plan': lambda: 'Planta ' + view['level']['name'], 'roof': lambda: 'Planta de cubierta',
             'section': lambda: f"Corte {view['mark']}-{view['mark']}'",
             'elevation': lambda: 'Elevación ' + (names.get(view['number']) or str(view['number']))}[kind]()
    d = Drawing(latin(title, 70), kind, note='N.P.T. ' + meters(view['level']['z']) if kind == 'plan' else '')
    for rings in view.get('glass', []):
        d.fill('A-VIDRIO', rings)
    for part in view['filled']:
        d.fill('A-MURO-CORTE' if part['group'] == 'muros' else 'A-LOSA-CORTE', part['rings'])
    for part in view['open']:
        name = part['type']
        layer = 'A-PUERTA' if name.startswith('IfcDoor') else 'A-VENTANA' if name.startswith(('IfcWindow', 'IfcCurtainWall', 'IfcPlate', 'IfcMember')) else \
            'A-MOBILIARIO' if name.startswith(('IfcFurni', 'IfcSystemFurniture', 'IfcSanitary', 'IfcFlowTerminal')) else 'A-OTROS-CORTE'
        for ring in part['rings']:
            d.path(layer, ring[:-1] if ring[0] == ring[-1] else ring, ring[0] == ring[-1])
    for line in view['lines']:
        d.path('A-PROYECCION', line)
    for line in view['edges']:
        d.path('A-ARISTA', line)
    for ring in view['outline']:
        d.path('A-CONTORNO', ring[:-1], True)
    if not d.paths and not d.fills:
        return None, []
    omitted = []
    x0, y0, x1, y1 = d.bounds(scale)
    if kind == 'plan':
        a, b = model['sections']['A']['position'], model['sections']['B']['position']
        chains, lost, used = drawing_dimensions.around(view, (x0, y0, x1, y1), k, text_width) if dimensions else ([], [], [0] * 4)
        d.dims += drawing_dimensions.sidestep(chains, {'x': b, 'y': a}, k, text_width)
        fx0, fy0, fx1, fy1 = (max(12, u + 4) * k for u in used)
        lines_a, lines_b = ((x0 - fx0, a), (x1 + fx1, a)), ((b, y0 - fy0), (b, y1 + fy1))
        solids = unary_union([Polygon(p['rings'][0], p['rings'][1:]) for p in view['filled']])
        clutter = [LineString(line) for line in view['lines'] + view['edges']] + [LineString(r) for p in view['open'] for r in p['rings']] + [LineString(p) for p in view['swings']]
        for line in breaks:
            d.path('A-ESCALERA', line)
        for stair in view['stairs']:
            path = stair['path']
            clutter.append(LineString(path).buffer(1.5 * k).exterior)
            d.path('A-ESCALERA', path)
            (px, py), (qx, qy) = path[-2], path[-1]
            size = math.hypot(qx - px, qy - py) or 1
            ux, uy = (qx - px) / size, (qy - py) / size
            d.fill('A-ESCALERA', [[(qx, qy), (qx - (2.6 * ux + .8 * uy) * k, qy - (2.6 * uy - .8 * ux) * k), (qx - (2.6 * ux - .8 * uy) * k, qy - (2.6 * uy + .8 * ux) * k)]])
            sx, sy = path[0]
            ring = [(sx + .8 * k * math.cos(t * math.pi / 8), sy + .8 * k * math.sin(t * math.pi / 8)) for t in range(16)]
            d.path('A-ESCALERA', ring, True)
            vx, vy = path[1][0] - sx, path[1][1] - sy
            size = math.hypot(vx, vy) or 1
            word = box(-text_width(stair['word'], 1.8) / 2 * k - k, -.9 * k, text_width(stair['word'], 1.8) / 2 * k + k, .9 * k)
            reach = 3.6 + (text_width(stair['word'], 1.8) / 2 + 1) * abs(vx / size) + 1.2 * abs(vy / size)
            wx, wy = sx - vx / size * reach * k, sy - vy / size * reach * k
            if not any(translate(word, wx, wy).intersects(shape) for shape in [solids]):
                d.text(stair['word'], (wx, wy - .9 * k), 1.8)
                clutter.append(translate(word, wx, wy))
        placed, omitted = room_labels(view['rooms'], scale, (LineString(lines_a), LineString(lines_b)), clutter)
        if dimensions:
            labels = [box(min(p[0] for p in points) - max(text_width(v, size) for v in lines) / 2 * k - k, min(p[1] for p in points) - k,
                          max(p[0] for p in points) + max(text_width(v, size) for v in lines) / 2 * k + k, max(p[1] for p in points) + (size + 1) * k) for lines, points, size in placed]
            clear, tight = drawing_dimensions.inside(view['rooms'], solids, clutter, [*labels, LineString(lines_a), LineString(lines_b)], k, text_width)
            d.dims += clear
            omitted += [{'level': view['level']['name'], 'reason': f'la cota {v} no cabe'} for v in lost] + [{'level': view['level']['name'], 'reason': f'no cabe una cota interior de {latin(v, 40)}'} for v in tight]
        x0, y0, x1, y1 = x0 - fx0 + 12 * k, y0 - fy0 + 12 * k, x1 + fx1 - 12 * k, y1 + fy1 - 12 * k
        far = 12 * k
        for points in view['swings']:
            d.path('A-PUERTA', points)
        for lines, points, size in placed:
            for i, (value, point) in enumerate(zip(lines, points)):
                d.text(value, point, size if i == 0 else size * .85, layer='A-TEXTO' if i == 0 else 'A-NIVEL')
        # Section lines with the arrow pointing to what the section shows.
        for points, look, mark in ((((x0 - far, a), (x1 + far, a)), (0, 1), 'A'), (((b, y0 - far), (b, y1 + far)), (-1, 0), 'B')):
            d.path('A-LINEA-CORTE', points)
            for p, suffix in zip(points, ('', "'")):
                side = (abs(look[1]), abs(look[0]))
                tip = (p[0] + look[0] * 3.5 * k, p[1] + look[1] * 3.5 * k)
                d.fill('A-TEXTO', [[(p[0] - side[0] * 1.8 * k, p[1] - side[1] * 1.8 * k), (p[0] + side[0] * 1.8 * k, p[1] + side[1] * 1.8 * k), tip]])
                out = -1 if p == points[0] else 1
                at = (p[0] + out * side[0] * 4.5 * k, p[1] - 1.5 * k) if side[0] else (p[0], p[1] + (out * 4.5 - 1.5) * k)
                d.text(mark + suffix, at, 3.5)
        if not names and view['id'] == 'plan-0':
            near = lambda c, cut: c + 14 * k if abs(c - cut) < 12 * k else c
            cx, cy = near((x0 + x1) / 2, b), near((y0 + y1) / 2, a)
            for number, (px, py), look in ((1, (cx, y0 - 12 * k), (0, 1)), (2, (x1 + 12 * k, cy), (-1, 0)), (3, (cx, y1 + 12 * k), (0, -1)), (4, (x0 - 12 * k, cy), (1, 0))):
                side = (abs(look[1]), abs(look[0]))
                d.path('A-TEXTO', [(px - side[0] * 2 * k, py - side[1] * 2 * k), (px + side[0] * 2 * k, py + side[1] * 2 * k), (px + look[0] * 3 * k, py + look[1] * 3 * k)], True)
                d.text(f'Elev. {number}', (px - look[0] * 2 * k, py - look[1] * 5 * k - 1.1 * k) if look[1] else (px - look[0] * 2.5 * k, py - 1.1 * k), 2.2, 'center' if look[1] else 'right' if look[0] > 0 else 'left')
        if model['true_north']:
            turn = math.radians(model['angle_deg'])
            nx, ny = model['true_north']
            size = math.hypot(nx, ny)
            nx, ny = (nx * math.cos(turn) + ny * math.sin(turn)) / size, (-nx * math.sin(turn) + ny * math.cos(turn)) / size
            c = (x1 + far + 16 * k, y1 - 2 * k)
            tip, tail = (c[0] + nx * 6 * k, c[1] + ny * 6 * k), (c[0] - nx * 6 * k, c[1] - ny * 6 * k)
            d.path('A-TEXTO', [tail, tip])
            d.fill('A-TEXTO', [[tip, (c[0] + ny * 2 * k, c[1] - nx * 2 * k), c]])
            d.text('N', (tip[0] + nx * 3.5 * k, tip[1] + ny * 3.5 * k - 1.25 * k), 2.5)
    if kind == 'roof':
        for slope in view['slopes']:
            (x, y), (ux, uy) = slope['at'], slope['direction']
            half = min(9 * k, math.sqrt(slope['area']) * .3)
            tail, tip = (x - ux * half, y - uy * half), (x + ux * half, y + uy * half)
            d.path('A-TEXTO', [tail, tip])
            d.fill('A-TEXTO', [[tip, (tip[0] - (2.6 * ux + .8 * uy) * k, tip[1] - (2.6 * uy - .8 * ux) * k), (tip[0] - (2.6 * ux - .8 * uy) * k, tip[1] - (2.6 * uy + .8 * ux) * k)]])
            label = f"{slope['percent']:.0f} %"
            d.text(label, (x + (abs(uy) * (text_width(label, 2.2) / 2 + 2)) * k, y + (abs(ux) * 1.6 - abs(uy) * 1.1) * k), 2.2)
        if dimensions and view['outline']:
            made, lost = drawing_dimensions.outline([[r] for r in view['outline']], Polygon(), (x0, y0, x1, y1), k, text_width)
            d.dims += made
            omitted += [{'level': 'Cubierta', 'reason': f'la cota {v} no cabe'} for v in lost]
    if kind in ('section', 'elevation') and dimensions:
        solids = unary_union([Polygon(p['rings'][0], p['rings'][1:]) for p in view['filled']])
        shapes = [r for r in view['outline']] or [p['rings'][0] for p in view['filled']]
        low, high = min((p[1] for r in shapes for p in r), default=y0), max((p[1] for r in shapes for p in r), default=y1)
        if kind == 'section':
            # The ridge may only be seen beyond the cut: both sections give the same height.
            high = max([high, *(p[1] for line in view['edges'] + view['lines'] for p in line)])
        stops = drawing_dimensions.distinct([low, high, *(l['z'] for l in model['storeys'] if low < l['z'] < high)], .02)
        rows = ([stops] if len(stops) > 2 else []) + [stops[:1] + stops[-1:]]
        for n, row in enumerate(rows):
            made, lost = drawing_dimensions.chain('y', row, x1 + (drawing_dimensions.FIRST + n * drawing_dimensions.ROW) * k, {'*': x1}, 1, k, text_width)
            d.dims += made
            omitted += [{'level': d.title, 'reason': f'la cota {v} no cabe'} for v in lost]
        if kind == 'section' and view.get('ground'):
            d.path('A-TERRENO-NATURAL', view['ground'])
        if kind == 'section' and not solids.is_empty:
            d.dims += drawing_dimensions.heights(solids, [l['z'] for l in model['levels']], [LineString(line) for line in view['lines'] + view['edges']] + [LineString(r) for p in view['open'] for r in p['rings']], solids.bounds, k, text_width)
    if kind in ('section', 'elevation'):
        last = {}
        for level in model['storeys']:
            side = 'left' if level['z'] - last.get('left', -math.inf) >= 7 * k else 'right' if not dimensions and level['z'] - last.get('right', -math.inf) >= 7 * k else None
            if side is None:
                omitted.append({'level': level['name'], 'reason': 'la cota de nivel no cabe'})
                continue
            last[side] = level['z']
            out = -1 if side == 'left' else 1
            edge = (x0 if side == 'left' else x1) + out * 3 * k
            d.path('A-NIVEL', [(edge, level['z']), (edge + out * 24 * k, level['z'])])
            d.text(meters(level['z']), (edge + out * 24 * k, level['z'] + 1 * k), 2.2, 'left' if side == 'left' else 'right')
            d.text(level['name'][:22], (edge + out * 24 * k, level['z'] - 3.2 * k), 1.8, 'left' if side == 'left' else 'right', 'A-NIVEL')
    return d, omitted


def sheet_notes(sheet, model, paper):
    """Lines for the foot of a sheet whose model came from a 2D plan."""
    kinds = {i['drawing'].kind for r in sheet['rows'] for i in r}
    if kinds & {'site', 'rasantes'}:  # measured on the outline, the roof and the heights of the building
        kinds |= {'plan', 'roof', 'elevation'}
    width, lines = PAPERS[paper][0] - 2 * MARGIN - 12, []
    for confirmed, title, color in ((False, 'SUPUESTO, SIN CONFIRMAR: ', ALERT), (True, 'Indicado por el arquitecto, no figura en el plano de origen: ', GREY)):
        texts = [s['text'] for s in (model.get('origin') or {}).get('statements', []) if s['confirmed'] == confirmed and kinds & set(s['views'])]
        line = title
        for word in latin(' '.join(texts), 2000).split() if texts else ():
            if text_width(line + word, NOTE) > width:
                lines.append((line.rstrip(), color))
                line = ''
            line += word + ' '
        if texts:
            lines.append((line.rstrip(), color))
    return lines


def note_height(model, paper):
    """Room every sheet keeps for its notes, so that all drawings share one scale."""
    if not (model.get('origin') or {}).get('statements'):
        return 0
    every = {'rows': [[{'drawing': Drawing('', kind)}] for kind in ('plan', 'roof', 'section', 'elevation', 'areas')]}
    return 4 * len(sheet_notes(every, model, paper)) + 2


def pack(drawings, scale, paper, reserved=0):
    """Place drawings on sheets at one scale; None when one does not fit."""
    pw, ph = PAPERS[paper]
    width, height = pw - 2 * MARGIN - 16, ph - 2 * MARGIN - BAND - 12 - reserved
    sheets = []
    for d in drawings:
        own = d.scale or scale
        x0, y0, x1, y1 = d.bounds(own)
        w, h = (x1 - x0) * 1000 / own, (y1 - y0) * 1000 / own + CAPTION
        if w > width or h > height:
            return None
        item = {'drawing': d, 'bounds': (x0, y0, x1, y1), 'w': w, 'h': h, 'scale': own}
        group = 'plan' + str(len(sheets)) if d.kind in ('plan', 'roof') else d.kind
        sheet = sheets[-1] if sheets and sheets[-1]['group'] == group else None
        if sheet:
            row = sheet['rows'][-1]
            if sum(i['w'] + GAP for i in row) + w <= width and max(h, *(i['h'] for i in row)) + sum(max(i['h'] for i in r) + GAP for r in sheet['rows'][:-1]) <= height:
                row.append(item)
                continue
            if sum(max(i['h'] for i in r) + GAP for r in sheet['rows']) + h <= height:
                sheet['rows'].append([item])
                continue
        sheets.append({'group': group, 'rows': [[item]]})
    left, bottom = MARGIN + 8, MARGIN + BAND + 6 + reserved
    for sheet in sheets:
        heights = [max(i['h'] for i in r) for r in sheet['rows']]
        space = (height - sum(heights)) / (len(heights) + 1)
        y, edge = bottom + height, None
        for row, h in zip(sheet['rows'], heights):
            y -= space + h
            free = width - sum(i['w'] for i in row)
            gap = free / (len(row) + 1)
            if sheet['group'] == 'areas' and edge is not None and free >= edge + GAP * (len(row) - 1):
                # Tables line up on the left with the row above.
                x, gap = left + edge, GAP if len(row) == 1 else min(edge, (free - edge) / (len(row) - 1))
            else:
                x, edge = left + gap, gap if edge is None else edge
            for item in row:
                item['at'] = (x, y + CAPTION)  # paper mm of the lower left of the drawing
                x += item['w'] + gap
    return sheets


def area_drawings(model, scale):
    small = next((s for s in (100, 200, 500, 1000) if s >= 2 * scale), 1000)
    schemes = [drawing_areas.scheme(v, small, lambda title: Drawing(latin(title, 70), 'areas', small), text_width) for v in model['views'] if v['kind'] == 'plan']
    new = lambda title: Drawing(title, 'areas', note='sin escala')
    return drawing_areas.tables(model['areas'], scale, new) + [d for d in schemes if d] + drawing_occupancy.tables(model['occupancy'], scale, new)


def site_sheets(model, options, scale, paper, reserved):
    """The site at the largest usual scale that fits the paper of the set."""
    new = lambda title, kind, own, note='': Drawing(latin(title, 70), kind, own, note)
    for own in site_sheet.SCALES:
        if sheets := pack(site_sheet.drawings(model, options['site'], scale, own, new, text_width), scale, paper, reserved):
            return sheets
    return None


def layout(model, options):
    """Smallest paper where every drawing fits; 1:50, or 1:100 beyond 50 m."""
    e = model['extent']
    automatic = (100, 200, 500) if max(e[2] - e[0], e[3] - e[1]) > 50 else (50, 100, 200, 500)
    for scale in automatic if options['scale'] == 'auto' else (options['scale'],):
        rows = [view_drawing(v, model, scale, options['dimensions']) for v in model['views']]
        drawings = [d for d, _ in rows if d] + area_drawings(model, scale)
        omitted = [o for _, group in rows for o in group]
        fits = {paper: sheets for paper in (PAPERS if options['paper'] == 'auto' else (options['paper'],)) if (sheets := pack(drawings, scale, paper, note_height(model, paper)))}
        if list(fits) == ['A0'] and scale == 50 and options['scale'] == options['paper'] == 'auto':
            continue  # 1:100 on a common paper reads better than a nearly empty A0
        if fits and options['site']:
            fits = {paper: lot + sheets for paper, sheets in fits.items() if (lot := site_sheets(model, options, scale, paper, note_height(model, paper)))}
            if not fits:
                raise ValueError('El terreno no cabe en el formato elegido. Usa un formato mayor.')
        if fits:
            # At most two sheets of sections and two of elevations when a larger paper allows it.
            grouped = lambda sheets: sum(s['group'] not in ('areas', 'site', 'rasantes') for s in sheets) <= sum(d.kind in ('plan', 'roof') for d in drawings) + 4
            paper = next((p for p, sheets in fits.items() if grouped(sheets) and p != 'A0'), next(iter(fits)))
            return scale, paper, fits[paper], omitted
    if options['scale'] == 'auto':
        raise ValueError('El edificio no cabe en el formato elegido. Usa un formato mayor.')
    raise ValueError(f"El edificio no cabe a escala 1:{options['scale']} en {'A0' if options['paper'] == 'auto' else options['paper']}. Elige otra escala o formato.")


def band(sheet, project, office, scale, paper, details=None):
    """Title block primitives in paper millimetres."""
    pw, ph = PAPERS[paper]
    y = MARGIN + BAND
    lines = [((MARGIN, MARGIN), (pw - MARGIN, MARGIN)), ((pw - MARGIN, MARGIN), (pw - MARGIN, ph - MARGIN)), ((pw - MARGIN, ph - MARGIN), (MARGIN, ph - MARGIN)),
             ((MARGIN, ph - MARGIN), (MARGIN, MARGIN)), ((MARGIN, y), (pw - MARGIN, y))]
    given = [(label, details[key]) for key, label in DETAILS.items() if (details or {}).get(key)]
    c1, c2, c3 = MARGIN + (pw - 2 * MARGIN) * (.27 if given else .36), pw - MARGIN - 92, pw - MARGIN - 46
    c0 = c1  # the optional column with address, owner and architect
    if given:
        c1 = MARGIN + (pw - 2 * MARGIN) * .52
    lines += [((x, MARGIN), (x, y)) for x in sorted({c0, c1, c2, c3})]

    def fitted(value, size, width):
        while value and text_width(value, size) > width:
            if size > 2.2:
                size -= .2
            else:
                value = value[:-4].rstrip() + '...' if len(value) > 6 else ''
        return value, size
    texts = []
    for x, right, label, value, size, foot in ((MARGIN + 6, c0, 'Proyecto', project, 4, office or 'Borrador para revisión profesional'), (c1 + 6, c2, 'Contenido', sheet['title'], 4, 'Borrador para revisión profesional' if office else ''),
                                               (c2 + 6, c3, 'Escala', 'Indicada' if any(i['drawing'].scale for r in sheet['rows'] for i in r) else f'1:{scale}', 4, f'{paper}, imprimir al 100 %'), (c3 + 6, pw - MARGIN, 'Lámina', sheet['code'], 8, '')):
        texts.append((label, (x, y - 6.5), 1.7, GREY))
        value, size = fitted(value, size, right - x - 4)
        texts.append((value, (x, y - (13.5 if size < 6 else 18)), size, INK))
        if foot:
            foot, small = fitted(foot, 2, right - x - 4)
            texts.append((foot, (x, MARGIN + 5), small, GREY))
    for n, (label, value) in enumerate(given):
        value, small = fitted(value, 2.4, c1 - c0 - 32)
        texts += [(label, (c0 + 6, y - 7 - 6.5 * n), 1.7, GREY), (value, (c0 + 28, y - 7 - 6.5 * n), small, INK)]
    notes = sheet.get('notes', [])
    texts += [(value, (MARGIN + 6, y + 2.5 + 4 * (len(notes) - 1 - n)), NOTE, color) for n, (value, color) in enumerate(notes)]
    return lines, texts


def captions(item, scale):
    x, y = item['at']
    d = item['drawing']
    aside = d.note if d.note == 'sin escala' else f"{d.note + '   ' if d.note else ''}1:{d.scale or scale}"
    w = max(item['w'] * .3, text_width(d.title, 3.2) + text_width(aside, 2.2) + 8)
    return ((x, y - 6), (x + w, y - 6)), [(d.title, (x, y - 11.5), 3.2, 'left', INK), (aside, (x + w, y - 11.5), 2.2, 'right', GREY)]


def write_pdf(doc, sheet, project, office, scale, paper, layers=LAYERS, details=None):
    pw, ph = PAPERS[paper]
    page = doc.new_page(width=pw * PT, height=ph * PT)

    def text(value, at, height, align, color, angle=0):
        if value and angle not in (0, 90):  # centred on the point, along its line
            x, y = at[0] * PT, (ph - at[1]) * PT
            start = fitz.Point(x - text_width(value, height) / 2 * PT, y + height / 2 * PT)
            page.insert_text(start, value, fontsize=height * PT / .718, fontname='helv', color=color, morph=(fitz.Point(x, y), fitz.Matrix(angle)))
        elif value and angle:  # centred on the point and read from the right
            x, y = at[0] + height / 2, at[1] - text_width(value, height) / 2
            page.insert_text((x * PT, (ph - y) * PT), value, fontsize=height * PT / .718, fontname='helv', color=color, rotate=90)
        elif value:
            x = at[0] - {'left': 0, 'center': .5, 'right': 1}[align] * text_width(value, height)
            page.insert_text((x * PT, (ph - at[1]) * PT), value, fontsize=height * PT / .718, fontname='helv', color=color)
    for item in [i for r in sheet['rows'] for i in r]:
        d, (x0, y0, _, _), (ax, ay) = item['drawing'], item['bounds'], item['at']
        f = 1000 / (d.scale or scale)
        point = lambda p: fitz.Point((ax + (p[0] - x0) * f) * PT, (ph - ay - (p[1] - y0) * f) * PT)

        def fill(rows):
            for layer, rings in rows:
                shape = page.new_shape()
                for ring in rings:
                    shape.draw_polyline([point(p) for p in ring] + [point(ring[0])])
                shape.finish(color=layers[layer][1], fill=layers[layer][1], width=.05 * PT, even_odd=True, closePath=False)
                shape.commit()

        def draw(layer, rows, closed=False):
            weight, color, _, dash = layers[layer]
            shape = page.new_shape()
            for points in rows:
                shape.draw_polyline([point(p) for p in (points + points[:1] if closed else points)])
            if rows:
                shape.finish(color=color, width=weight * PT, lineCap=1, lineJoin=1, closePath=False, dashes='[' + ' '.join(f'{v * PT:.2f}' for v in dash) + '] 0' if dash else None)
                shape.commit()
        fill([row for row in d.fills if row[0] in d.under])
        for layer in sorted({p[0] for p in d.paths}, key=lambda name: (layers[name][0], name)):  # by name too, so that the same model always leaves the same line on top
            for closed in (False, True):
                draw(layer, [p for name, p, c in d.paths if name == layer and c == closed], closed)
        fill([row for row in d.fills if row[0] not in d.under])
        for dim in [*d.dims, *d.aligned]:
            thin, ticks, value, (x, y), angle = (drawing_dimensions.parts if isinstance(dim, dict) else drawing_dimensions.aligned_parts)(dim, 1 / f, text_width)
            draw('A-COTA', [list(line) for line in thin])
            draw('A-COTA-MARCA', [list(line) for line in ticks])
            height = drawing_dimensions.TEXT
            at = (ax + (x - x0) * f, ay + (y - y0) * f)
            text(value, at if angle else (at[0], at[1] - height / 2), height, 'center', layers['A-COTA'][1], angle)
        for layer, value, (x, y), height, angle in d.turned:
            at = (ax + (x - x0) * f, ay + (y - y0) * f)
            text(value, at if angle else (at[0], at[1] - height / 2), height, 'center', layers[layer][1], angle)
        for layer, value, at, height, align in d.texts:
            text(value, (ax + (at[0] - x0) * f, ay + (at[1] - y0) * f), height, align, layers[layer][1])
        rule, rows = captions(item, scale)
        page.draw_line(*[fitz.Point(p[0] * PT, (ph - p[1]) * PT) for p in rule], color=INK, width=.35 * PT)
        for value, at, height, align, color in rows:
            text(value, at, height, align, color)
    lines, texts = band(sheet, project, office, scale, paper, details)
    for a, b in lines:
        page.draw_line(fitz.Point(a[0] * PT, (ph - a[1]) * PT), fitz.Point(b[0] * PT, (ph - b[1]) * PT), color=INK, width=.18 * PT)
    for value, at, height, color in texts:
        text(value, at, height, 'left', color)


def write_dxf(sheet, project, office, scale, paper, layers=LAYERS, details=None):
    """Drawings in metres in model space; the sheet is a layout with one viewport each."""
    pw, ph = PAPERS[paper]
    doc = ezdxf.new('R2018')
    doc.units = 6
    doc.header['$LTSCALE'] = 1
    doc.header['$LWDISPLAY'] = 1
    doc.styles.new(brand.NAME.upper(), dxfattribs={'font': 'arial.ttf'})
    for name, (weight, _, color, dash) in layers.items():
        linetype = {}
        if dash:
            linetype = {'linetype': 'EDV_' + name.replace('-', '_')}
            doc.linetypes.add(linetype['linetype'], pattern=[sum(dash) * scale / 1000, *((-v if i % 2 else v) * scale / 1000 for i, v in enumerate(dash))], description=name)
        doc.layers.new(name, dxfattribs={'color': color, 'lineweight': round(weight * 100), **linetype})
    # Tones keep their value when the office plots with a black-only pen table.
    for name in {layer for r in sheet['rows'] for i in r for layer, _ in i['drawing'].fills if layers[layer][1] != INK}:
        doc.layers.get(name).rgb = tuple(round(255 * v) for v in layers[name][1])
    doc.layers.new('A-VENTANA-GRAFICA', dxfattribs={'color': 8, 'plot': 0})
    for own in {i['drawing'].scale or scale for r in sheet['rows'] for i in r if i['drawing'].dims or i['drawing'].aligned}:
        k = own / 1000
        # Architectural ticks, comma decimals and paper sizes held at the drawing scale.
        doc.dimstyles.new(f'EDV_{own}', dxfattribs={
            'dimtxsty': brand.NAME.upper(), 'dimtxt': drawing_dimensions.TEXT, 'dimscale': k, 'dimtsz': drawing_dimensions.TICK, 'dimgap': .8, 'dimexo': 1.5, 'dimexe': 1.5, 'dimfxlon': 1, 'dimfxl': drawing_dimensions.REACH,
            'dimtad': 1, 'dimtih': 0, 'dimtoh': 0, 'dimtix': 1, 'dimtofl': 1, 'dimdec': 2, 'dimzin': 0, 'dimdsep': ord(','), 'dimlfac': 1, 'dimclrd': 256, 'dimclre': 256, 'dimclrt': 256, 'dimtmove': 2})
    msp, lay = doc.modelspace(), doc.layouts.new('LAMINA')
    # Dashes are already sized for this scale; the viewport must not scale them again.
    doc.header['$PSLTSCALE'] = 0
    lay.dxf_layout.dxf.layout_flags = 0
    lay.page_setup(size=(pw, ph), margins=(0, 0, 0, 0), units='mm')
    doc.layouts.delete('Layout1')

    def text(space, value, at, height, align, layer):
        if value:
            space.add_text(value, height=height, dxfattribs={'layer': layer, 'style': brand.NAME.upper()}).set_placement(at, align=HALIGN[align])
    shift = 0.
    for n, item in enumerate(i for r in sheet['rows'] for i in r):
        d, (x0, y0, x1, y1), (ax, ay) = item['drawing'], item['bounds'], item['at']
        dx = shift - x0 if n else 0.  # the first drawing keeps its coordinates
        shift = x1 + dx + 5
        item['model_offset_m'] = [round(dx, 4), 0]
        move = lambda p: (p[0] + dx, p[1])
        for layer, rings in d.fills:
            hatch = msp.add_hatch(color=256, dxfattribs={'layer': layer})
            for i, ring in enumerate(rings):
                hatch.paths.add_polyline_path([move(p) for p in ring], is_closed=True, flags=1 if i == 0 else 16)
                msp.add_lwpolyline([move(p) for p in (ring[:-1] if ring[0] == ring[-1] else ring)], close=True, dxfattribs={'layer': layer})
        for layer, points, closed in d.paths:
            style = {'layer': layer, **({'ltscale': d.scale / scale} if d.scale and layers[layer][3] else {})}
            if len(points) == 2:
                msp.add_line(move(points[0]), move(points[1]), dxfattribs=style)
            else:
                msp.add_lwpolyline([move(p) for p in points], close=closed, dxfattribs=style)
        for layer, value, at, height, align in d.texts:
            text(msp, value, move(at), height * (d.scale or scale) / 1000, align, layer)
        own = d.scale or scale
        for dim in d.dims:
            _, _, _, middle, angle = drawing_dimensions.parts(dim, own / 1000, text_width)
            place = (lambda s, t: move((s, t))) if dim['axis'] == 'x' else (lambda s, t: move((t, s)))
            start = dim['starts'] or (dim['at'], dim['at'])
            msp.add_linear_dim(base=place(dim['a'], dim['at']), p1=place(dim['a'], start[0]), p2=place(dim['b'], start[1]), angle=angle, dimstyle=f'EDV_{own}',
                               location=move(middle) if dim['text'] else None, text_rotation=angle if dim['text'] else None,
                               override={} if dim['starts'] else {'dimse1': 1, 'dimse2': 1}, dxfattribs={'layer': 'A-COTA'}).render()
        for a, b, way, away in d.aligned:
            left = (b[0] - a[0]) * way[1] - (b[1] - a[1]) * way[0] > 0
            msp.add_aligned_dim(p1=move(a), p2=move(b), distance=away * own / 1000 * (1 if left else -1), dimstyle=f'EDV_{own}',
                                override={} if away else {'dimse1': 1, 'dimse2': 1}, dxfattribs={'layer': 'A-COTA'}).render()
        for layer, value, at, height, angle in d.turned:
            msp.add_text(value, height=height * own / 1000, rotation=angle, dxfattribs={'layer': layer, 'style': brand.NAME.upper()}).set_placement(move(at), align=TextEntityAlignment.MIDDLE_CENTER)
        w, h = item['w'], item['h'] - CAPTION
        viewport = lay.add_viewport(center=(ax + w / 2, ay + h / 2), size=(w + 1, h + 1), view_center_point=((x0 + x1) / 2 + dx, (y0 + y1) / 2), view_height=(h + 1) * own / 1000)
        viewport.dxf.layer = 'A-VENTANA-GRAFICA'
        viewport.dxf.flags |= 16384
        rule, rows = captions(item, scale)
        lay.add_line(*rule, dxfattribs={'layer': 'A-LAMINA', 'lineweight': 35})
        for value, at, height, align, color in rows:
            text(lay, value, at, height, align, 'A-TEXTO' if color == INK else 'A-NIVEL')
    lines, texts = band(sheet, project, office, scale, paper, details)
    for a, b in lines:
        lay.add_line(a, b, dxfattribs={'layer': 'A-LAMINA'})
    for value, at, height, color in texts:
        text(lay, value, at, height, 'left', {INK: 'A-TEXTO', ALERT: 'A-SUPUESTO'}.get(color, 'A-NIVEL'))
    doc.layouts.set_active_layout('LAMINA')
    out = io.StringIO()
    doc.write(out)
    return out.getvalue().encode('utf-8')


def slug(value):
    value = unicodedata.normalize('NFKD', value.lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', value).strip('-')[:48] or 'lamina'


def extract(blob, options):
    if not blob or len(blob) > MAX_FILE:
        raise ValueError('El IFC está vacío o supera 16 MB.')
    header = json.dumps({'cut_height_m': options['cut_height_m'], 'sections': options['sections'], 'site': options['site'] and {k: v for k, v in options['site'].items() if k != 'areas'}}).encode() + b'\n'
    try:
        model = run_json_worker('drawing_set', header + blob)
    except IFCWorkerError as exc:
        raise ValueError('El modelo tarda demasiado o supera la memoria disponible. Exporta sólo arquitectura, con menos detalle.') from exc
    if 'error' in model:
        raise ValueError(model['error'])
    return model


def compile_set(name, blob, raw_options):
    options = validate_options(raw_options)
    model = extract(blob, options)
    model['areas'] = drawing_areas.schedule(model)
    model['occupancy'] = drawing_occupancy.schedule(model['areas'], options['occupancy'])
    scale, paper, sheets, omitted = layout(model, options)
    details = {key: options[key] for key in DETAILS}
    project, office = options['project'] or latin(model['project']), options['office']
    files, records = {}, []
    with fitz.open() as whole:
        for n, sheet in enumerate(sheets, 1):
            sheet['code'] = f'A-{n:02}'
            titles = [i['drawing'].title for r in sheet['rows'] for i in r]
            sheet['title'] = titles[0] if len(titles) == 1 else {'section': 'Cortes', 'areas': 'Superficies y carga de ocupación', 'site': 'Emplazamiento', 'rasantes': 'Rasantes y distanciamientos'}.get(sheet['group'], 'Elevaciones')
            sheet['notes'] = sheet_notes(sheet, model, paper)
            base = f"{sheet['code']}-{slug(sheet['title'])}"
            write_pdf(whole, sheet, project, office, scale, paper, details=details)
            files[f'pdf/{base}.pdf'] = None
            files[f'dxf/{base}.dxf'] = write_dxf(sheet, project, office, scale, paper, details=details)
            files[f'vista-previa/{base}.svg'] = whole[n - 1].get_svg_image(text_as_path=True).encode()
            records.append({'code': sheet['code'], 'title': sheet['title'], 'kind': sheet['group'] if not sheet['group'].startswith('plan') else sheet['rows'][0][0]['drawing'].kind,
                            'drawings': titles, 'pdf': f'pdf/{base}.pdf', 'dxf': f'dxf/{base}.dxf', 'preview': f'vista-previa/{base}.svg',
                            'model_offsets_m': [i['model_offset_m'] for r in sheet['rows'] for i in r]})
        whole.set_metadata({'title': project, 'creator': brand.NAME})
        for n, record in enumerate(records):
            with fitz.open() as one:
                one.insert_pdf(whole, from_page=n, to_page=n)
                files[record['pdf']] = one.tobytes(garbage=3, deflate=True)
        files['juego-completo.pdf'] = whole.tobytes(garbage=3, deflate=True)
    files['superficies.csv'] = drawing_areas.as_csv(model['areas'])
    files['carga-de-ocupacion.csv'] = drawing_occupancy.as_csv(model['occupancy'])
    comparison = site_sheet.figures(model['site'], options['site'], model['areas']) if options['site'] else None
    if comparison:
        files['distanciamientos-y-rasantes.csv'] = site_sheet.as_csv(comparison)
    manifest = {
        'schema': SCHEMA, 'status': 'borrador_para_revision_profesional', 'source': {'file': latin(name, 120), 'sha256': sha(blob), 'ifc_schema': model['schema']},
        'project': project, 'office': office, 'scale': scale, 'paper': paper, 'paper_mm': PAPERS[paper], 'cut_height_m': options['cut_height_m'],
        'areas': model['areas'], 'occupancy': model['occupancy'], 'dimensions': options['dimensions'],
        'levels': model['levels'], 'skipped_levels': model['skipped_levels'], 'sections': model['sections'],
        'true_north': model['true_north'], 'rotation_deg': model['angle_deg'], 'sheets': records,
        'counts': {'elements': model['elements'], 'triangles': model['triangles']},
        'omitted_elements': model['omitted'], 'omitted_services': model['services'], 'omitted_labels': omitted,
        'site': None if comparison is None else {'rule': site_sheet.SOURCE, 'declared': options['site'], 'fences_not_measured': model['site']['fences'], 'height': model['site']['height'], 'profiles': len(model['site']['profiles']),
                                                 **comparison, 'zoning_compliance_verified': False, 'professional_approval': False},
        'site_context': site_sheet.context(model), 'origin': model['origin'],
        'files': {k: sha(v) for k, v in files.items()},
        'limitations': [
            *(site_sheet.LIMITS if comparison else ['Dibujo de la geometría del modelo. No incluye terreno, deslindes ni rasantes.']),
            'La carga de ocupación aplica la tabla de OGUC 4.2.4. La vivienda se calcula por unidad y los demás destinos por recinto, con su superficie interior y sin circulaciones, baños ni cocinas (DDU 137). El uso se propone por el nombre del recinto y debe confirmarlo un profesional.',
            'La tabla no fija cómo redondear: aquí se suman decimales y sólo el total sube al entero siguiente.',
            'Las cotas miden la geometría modelada, sin distinguir obra gruesa de terminaciones.',
            'La superficie edificada llega a la cara exterior de los muros y descuenta los vacíos reconocidos en las losas. No descuenta ductos cerrados ni zonas de menos de 1,60 m de altura, y no suma lo cubierto y abierto, que se informa aparte.',
            'Los muros y las losas en corte se unen y se rellenan; no se distinguen capas ni materiales.',
            'Las curvas se dibujan con tramos rectos.',
            'Los nombres de las elevaciones usan el norte declarado en el modelo; sin norte declarado se numeran.',
            'Si el edificio está girado respecto de los ejes del modelo, todo el juego se dibuja girado por rotation_deg.',
            'Borrador para revisión profesional. No acredita cumplimiento normativo.'],
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(files, key=lambda p: (p != 'juego-completo.pdf', p)):
            z.writestr(path, files[path])
        z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    return out.getvalue()
