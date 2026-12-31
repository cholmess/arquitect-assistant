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
from shapely.strtree import STRtree

from app.core.cad_revision import sha
from app.core.ifc_runtime import IFCWorkerError, run_json_worker

SCHEMA = 'architecture-drawing-set/v1'
MAX_FILE = 16 * 1024 * 1024
PT = 72 / 25.4
PAPERS = {'A3': (420, 297), 'A2': (594, 420), 'A1': (841, 594), 'A0': (1189, 841)}
SCALES = (20, 25, 50, 75, 100, 200, 500)
OPTIONS = {'scale', 'paper', 'cut_height_m', 'sections', 'project', 'office'}
MARGIN, BAND, CAPTION, GAP = 10, 26, 14, 16
INK, GREY, LIGHT = (.09, .1, .11), (.42, .44, .46), (.62, .64, .66)
# layer: (line weight mm, PDF colour, DXF colour index, dash in paper mm)
LAYERS = {
    'A-MURO-CORTE': (.5, INK, 7, None), 'A-LOSA-CORTE': (.5, INK, 7, None), 'A-CONTORNO': (.4, INK, 7, None),
    'A-PUERTA': (.25, INK, 7, None), 'A-VENTANA': (.25, INK, 7, None), 'A-MOBILIARIO': (.13, GREY, 8, None),
    'A-OTROS-CORTE': (.25, INK, 7, None), 'A-PROYECCION': (.18, INK, 7, None),
    'A-TEXTO': (.18, INK, 7, None), 'A-NIVEL': (.13, GREY, 8, None), 'A-LINEA-CORTE': (.18, INK, 7, (6, 1.5, 1, 1.5)),
    'A-LAMINA': (.18, INK, 7, None),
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
    texts = {}
    for key in ('project', 'office'):
        if not isinstance(raw.get(key, ''), str) or len(raw.get(key, '')) > 80:
            raise ValueError('El nombre del proyecto y de la oficina admiten hasta 80 caracteres.')
        texts[key] = latin(raw.get(key, ''))
    return {'scale': scale, 'paper': paper, 'cut_height_m': height, 'sections': sections, **texts}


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
    def __init__(self, title, kind):
        self.title, self.kind = title, kind
        self.fills, self.paths, self.texts = [], [], []

    def fill(self, layer, rings):
        self.fills.append((layer, rings))

    def path(self, layer, points, closed=False):
        self.paths.append((layer, [tuple(p) for p in points], closed))

    def text(self, value, at, height, align='center', layer='A-TEXTO'):
        """Height in paper millimetres."""
        self.texts.append((layer, latin(value), tuple(at), height, align))

    def bounds(self, scale):
        points = [p for _, path, _ in self.paths for p in path] + [p for _, rings in self.fills for r in rings for p in r]
        for _, value, (x, y), height, align in self.texts:
            width, h = text_width(value, height) * scale / 1000, height * scale / 1000
            left = x - {'left': 0, 'center': width / 2, 'right': width}[align]
            points += [(left, y), (left + width, y + h)]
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


def view_drawing(view, model, scale):
    """Turn worker geometry into a drawing with its annotations."""
    k = scale / 1000  # metres per paper millimetre
    kind = view['kind']
    names = {i: compass(v['facing'], model['true_north']) for v in model['views'] if v['kind'] == 'elevation' for i in [v['number']]}
    if len(set(names.values())) < 4:
        names = {}
    title = {'plan': lambda: 'Planta ' + view['level']['name'], 'roof': lambda: 'Planta de cubierta',
             'section': lambda: f"Corte {view['mark']}-{view['mark']}'",
             'elevation': lambda: 'Elevación ' + (names.get(view['number']) or str(view['number']))}[kind]()
    d = Drawing(latin(title, 70), kind)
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
    for ring in view['outline']:
        d.path('A-CONTORNO', ring[:-1], True)
    if not d.paths and not d.fills:
        return None, []
    omitted = []
    x0, y0, x1, y1 = d.bounds(scale)
    if kind == 'plan':
        a, b = model['sections']['A']['position'], model['sections']['B']['position']
        far = 12 * k
        placed, omitted = room_labels(view['rooms'], scale, (LineString([(x0 - far, a), (x1 + far, a)]), LineString([(b, y0 - far), (b, y1 + far)])),
                                      [LineString(line) for line in view['lines']] + [LineString(r) for p in view['open'] for r in p['rings']] + [LineString(p) for p in view['swings']])
        for points in view['swings']:
            d.path('A-PUERTA', points)
        for lines, points, size in placed:
            for i, (value, point) in enumerate(zip(lines, points)):
                d.text(value, point, size, layer='A-TEXTO' if i == 0 else 'A-NIVEL')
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
            for number, (px, py), look in ((1, (cx, y0 - 8 * k), (0, 1)), (2, (x1 + 8 * k, cy), (-1, 0)), (3, (cx, y1 + 8 * k), (0, -1)), (4, (x0 - 8 * k, cy), (1, 0))):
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
    if kind in ('section', 'elevation'):
        last = {}
        for level in model['storeys']:
            side = 'left' if level['z'] - last.get('left', -math.inf) >= 7 * k else 'right' if level['z'] - last.get('right', -math.inf) >= 7 * k else None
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


def pack(drawings, scale, paper):
    """Place drawings on sheets at one scale; None when one does not fit."""
    pw, ph = PAPERS[paper]
    width, height = pw - 2 * MARGIN - 16, ph - 2 * MARGIN - BAND - 12
    sheets = []
    for d in drawings:
        x0, y0, x1, y1 = d.bounds(scale)
        w, h = (x1 - x0) * 1000 / scale, (y1 - y0) * 1000 / scale + CAPTION
        if w > width or h > height:
            return None
        item = {'drawing': d, 'bounds': (x0, y0, x1, y1), 'w': w, 'h': h}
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
    left, bottom = MARGIN + 8, MARGIN + BAND + 6
    for sheet in sheets:
        heights = [max(i['h'] for i in r) for r in sheet['rows']]
        space = (height - sum(heights)) / (len(heights) + 1)
        y = bottom + height
        for row, h in zip(sheet['rows'], heights):
            y -= space + h
            gap = (width - sum(i['w'] for i in row)) / (len(row) + 1)
            x = left + gap
            for item in row:
                item['at'] = (x, y + CAPTION)  # paper mm of the lower left of the drawing
                x += item['w'] + gap
    return sheets


def layout(model, options):
    """Smallest paper where every drawing fits; 1:50, or 1:100 beyond 50 m."""
    e = model['extent']
    automatic = (100, 200, 500) if max(e[2] - e[0], e[3] - e[1]) > 50 else (50, 100, 200, 500)
    for scale in automatic if options['scale'] == 'auto' else (options['scale'],):
        rows = [view_drawing(v, model, scale) for v in model['views']]
        drawings = [d for d, _ in rows if d]
        omitted = [o for _, group in rows for o in group]
        fits = [(paper, sheets) for paper in (PAPERS if options['paper'] == 'auto' else (options['paper'],)) if (sheets := pack(drawings, scale, paper))]
        if fits:
            # At most two sheets of sections and two of elevations when a larger paper allows it.
            grouped = lambda sheets: len(sheets) <= sum(d.kind in ('plan', 'roof') for d in drawings) + 4
            paper = next((p for p, sheets in fits if grouped(sheets) and p != 'A0'), fits[0][0])
            return scale, paper, pack(drawings, scale, paper), omitted
    if options['scale'] == 'auto':
        raise ValueError('El edificio no cabe en el formato elegido. Usa un formato mayor.')
    raise ValueError(f"El edificio no cabe a escala 1:{options['scale']} en {'A0' if options['paper'] == 'auto' else options['paper']}. Elige otra escala o formato.")


def band(sheet, project, office, scale, paper):
    """Title block primitives in paper millimetres."""
    pw, ph = PAPERS[paper]
    y = MARGIN + BAND
    lines = [((MARGIN, MARGIN), (pw - MARGIN, MARGIN)), ((pw - MARGIN, MARGIN), (pw - MARGIN, ph - MARGIN)), ((pw - MARGIN, ph - MARGIN), (MARGIN, ph - MARGIN)),
             ((MARGIN, ph - MARGIN), (MARGIN, MARGIN)), ((MARGIN, y), (pw - MARGIN, y))]
    c1, c2, c3 = MARGIN + (pw - 2 * MARGIN) * .36, pw - MARGIN - 92, pw - MARGIN - 46
    lines += [((x, MARGIN), (x, y)) for x in (c1, c2, c3)]

    def fitted(value, size, width):
        while value and text_width(value, size) > width:
            if size > 2.2:
                size -= .2
            else:
                value = value[:-4].rstrip() + '...' if len(value) > 6 else ''
        return value, size
    texts = []
    for x, right, label, value, size, foot in ((MARGIN + 6, c1, 'Proyecto', project, 4, office or 'Borrador para revisión profesional'), (c1 + 6, c2, 'Contenido', sheet['title'], 4, 'Borrador para revisión profesional' if office else ''),
                                               (c2 + 6, c3, 'Escala', f'1:{scale}', 4, f'{paper}, imprimir al 100 %'), (c3 + 6, pw - MARGIN, 'Lámina', sheet['code'], 8, '')):
        texts.append((label, (x, y - 6.5), 1.7, GREY))
        value, size = fitted(value, size, right - x - 4)
        texts.append((value, (x, y - (13.5 if size < 6 else 18)), size, INK))
        if foot:
            foot, small = fitted(foot, 2, right - x - 4)
            texts.append((foot, (x, MARGIN + 5), small, GREY))
    return lines, texts


def captions(item, scale):
    x, y = item['at']
    w = max(item['w'] * .3, text_width(item['drawing'].title, 3.2) + 16)
    return ((x, y - 6), (x + w, y - 6)), [(item['drawing'].title, (x, y - 11.5), 3.2, 'left', INK), (f'1:{scale}', (x + w, y - 11.5), 2.2, 'right', GREY)]


def write_pdf(doc, sheet, project, office, scale, paper):
    pw, ph = PAPERS[paper]
    page = doc.new_page(width=pw * PT, height=ph * PT)
    f = 1000 / scale

    def text(value, at, height, align, color):
        if value:
            x = at[0] - {'left': 0, 'center': .5, 'right': 1}[align] * text_width(value, height)
            page.insert_text((x * PT, (ph - at[1]) * PT), value, fontsize=height * PT / .718, fontname='helv', color=color)
    for item in [i for r in sheet['rows'] for i in r]:
        d, (x0, y0, _, _), (ax, ay) = item['drawing'], item['bounds'], item['at']
        point = lambda p: fitz.Point((ax + (p[0] - x0) * f) * PT, (ph - ay - (p[1] - y0) * f) * PT)
        for layer in sorted({p[0] for p in d.paths}, key=lambda name: LAYERS[name][0]):
            weight, color, _, dash = LAYERS[layer]
            for closed in (False, True):
                shape = page.new_shape()
                rows = [p for name, p, c in d.paths if name == layer and c == closed]
                for points in rows:
                    shape.draw_polyline([point(p) for p in (points + points[:1] if closed else points)])
                if rows:
                    shape.finish(color=color, width=weight * PT, lineCap=1, lineJoin=1, closePath=False, dashes='[' + ' '.join(f'{v * PT:.2f}' for v in dash) + '] 0' if dash else None)
                    shape.commit()
        for layer, rings in d.fills:
            shape = page.new_shape()
            for ring in rings:
                shape.draw_polyline([point(p) for p in ring] + [point(ring[0])])
            shape.finish(color=INK, fill=INK, width=.05 * PT, even_odd=True, closePath=False)
            shape.commit()
        for layer, value, at, height, align in d.texts:
            text(value, (ax + (at[0] - x0) * f, ay + (at[1] - y0) * f), height, align, LAYERS[layer][1])
        rule, rows = captions(item, scale)
        page.draw_line(*[fitz.Point(p[0] * PT, (ph - p[1]) * PT) for p in rule], color=INK, width=.35 * PT)
        for value, at, height, align, color in rows:
            text(value, at, height, align, color)
    lines, texts = band(sheet, project, office, scale, paper)
    for a, b in lines:
        page.draw_line(fitz.Point(a[0] * PT, (ph - a[1]) * PT), fitz.Point(b[0] * PT, (ph - b[1]) * PT), color=INK, width=.18 * PT)
    for value, at, height, color in texts:
        text(value, at, height, 'left', color)


def write_dxf(sheet, project, office, scale, paper):
    """Drawings in metres in model space; the sheet is a layout with one viewport each."""
    pw, ph = PAPERS[paper]
    doc = ezdxf.new('R2018')
    doc.units = 6
    doc.header['$LTSCALE'] = 1
    doc.header['$LWDISPLAY'] = 1
    doc.styles.new('EDIVETRA', dxfattribs={'font': 'arial.ttf'})
    doc.linetypes.add('EDV_CORTE', pattern=[10 * scale / 1000, 6 * scale / 1000, -1.5 * scale / 1000, 1 * scale / 1000, -1.5 * scale / 1000], description='Linea de corte')
    for name, (weight, _, color, dash) in LAYERS.items():
        doc.layers.new(name, dxfattribs={'color': color, 'lineweight': round(weight * 100), **({'linetype': 'EDV_CORTE'} if dash else {})})
    doc.layers.new('A-VENTANA-GRAFICA', dxfattribs={'color': 8, 'plot': 0})
    msp, lay = doc.modelspace(), doc.layouts.new('LAMINA')
    # Dashes are already sized for this scale; the viewport must not scale them again.
    doc.header['$PSLTSCALE'] = 0
    lay.dxf_layout.dxf.layout_flags = 0
    lay.page_setup(size=(pw, ph), margins=(0, 0, 0, 0), units='mm')
    doc.layouts.delete('Layout1')

    def text(space, value, at, height, align, layer):
        if value:
            space.add_text(value, height=height, dxfattribs={'layer': layer, 'style': 'EDIVETRA'}).set_placement(at, align=HALIGN[align])
    shift = 0.
    for n, item in enumerate(i for r in sheet['rows'] for i in r):
        d, (x0, y0, x1, y1), (ax, ay) = item['drawing'], item['bounds'], item['at']
        dx = shift - x0 if n else 0.  # the first drawing keeps its coordinates
        shift = x1 + dx + 5
        item['model_offset_m'] = [round(dx, 4), 0]
        move = lambda p: (p[0] + dx, p[1])
        for layer, rings in d.fills:
            hatch = msp.add_hatch(dxfattribs={'layer': layer, 'color': 256})
            for i, ring in enumerate(rings):
                hatch.paths.add_polyline_path([move(p) for p in ring], is_closed=True, flags=1 if i == 0 else 16)
                msp.add_lwpolyline([move(p) for p in (ring[:-1] if ring[0] == ring[-1] else ring)], close=True, dxfattribs={'layer': layer})
        for layer, points, closed in d.paths:
            if len(points) == 2:
                msp.add_line(move(points[0]), move(points[1]), dxfattribs={'layer': layer})
            else:
                msp.add_lwpolyline([move(p) for p in points], close=closed, dxfattribs={'layer': layer})
        for layer, value, at, height, align in d.texts:
            text(msp, value, move(at), height * scale / 1000, align, layer)
        w, h = item['w'], item['h'] - CAPTION
        viewport = lay.add_viewport(center=(ax + w / 2, ay + h / 2), size=(w + 1, h + 1), view_center_point=((x0 + x1) / 2 + dx, (y0 + y1) / 2), view_height=(h + 1) * scale / 1000)
        viewport.dxf.layer = 'A-VENTANA-GRAFICA'
        viewport.dxf.flags |= 16384
        rule, rows = captions(item, scale)
        lay.add_line(*rule, dxfattribs={'layer': 'A-LAMINA', 'lineweight': 35})
        for value, at, height, align, color in rows:
            text(lay, value, at, height, align, 'A-TEXTO' if color == INK else 'A-NIVEL')
    lines, texts = band(sheet, project, office, scale, paper)
    for a, b in lines:
        lay.add_line(a, b, dxfattribs={'layer': 'A-LAMINA'})
    for value, at, height, color in texts:
        text(lay, value, at, height, 'left', 'A-TEXTO' if color == INK else 'A-NIVEL')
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
    header = json.dumps({'cut_height_m': options['cut_height_m'], 'sections': options['sections']}).encode() + b'\n'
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
    scale, paper, sheets, omitted = layout(model, options)
    project, office = options['project'] or latin(model['project']), options['office']
    files, records = {}, []
    with fitz.open() as whole:
        for n, sheet in enumerate(sheets, 1):
            sheet['code'] = f'A-{n:02}'
            titles = [i['drawing'].title for r in sheet['rows'] for i in r]
            sheet['title'] = titles[0] if len(titles) == 1 else ('Cortes' if sheet['group'] == 'section' else 'Elevaciones')
            base = f"{sheet['code']}-{slug(sheet['title'])}"
            write_pdf(whole, sheet, project, office, scale, paper)
            files[f'pdf/{base}.pdf'] = None
            files[f'dxf/{base}.dxf'] = write_dxf(sheet, project, office, scale, paper)
            files[f'vista-previa/{base}.svg'] = whole[n - 1].get_svg_image(text_as_path=True).encode()
            records.append({'code': sheet['code'], 'title': sheet['title'], 'kind': sheet['group'] if not sheet['group'].startswith('plan') else sheet['rows'][0][0]['drawing'].kind,
                            'drawings': titles, 'pdf': f'pdf/{base}.pdf', 'dxf': f'dxf/{base}.dxf', 'preview': f'vista-previa/{base}.svg',
                            'model_offsets_m': [i['model_offset_m'] for r in sheet['rows'] for i in r]})
        whole.set_metadata({'title': project, 'creator': 'Edivetra'})
        for n, record in enumerate(records):
            with fitz.open() as one:
                one.insert_pdf(whole, from_page=n, to_page=n)
                files[record['pdf']] = one.tobytes(garbage=3, deflate=True)
        files['juego-completo.pdf'] = whole.tobytes(garbage=3, deflate=True)
    manifest = {
        'schema': SCHEMA, 'status': 'borrador_para_revision_profesional', 'source': {'file': latin(name, 120), 'sha256': sha(blob), 'ifc_schema': model['schema']},
        'project': project, 'office': office, 'scale': scale, 'paper': paper, 'paper_mm': PAPERS[paper], 'cut_height_m': options['cut_height_m'],
        'levels': model['levels'], 'skipped_levels': model['skipped_levels'], 'sections': model['sections'],
        'true_north': model['true_north'], 'rotation_deg': model['angle_deg'], 'sheets': records,
        'counts': {'elements': model['elements'], 'triangles': model['triangles']},
        'omitted_elements': model['omitted'], 'omitted_labels': omitted,
        'files': {k: sha(v) for k, v in files.items()},
        'limitations': [
            'Dibujo de la geometría del modelo. No incluye cotas, superficies, terreno, deslindes ni rasantes.',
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
