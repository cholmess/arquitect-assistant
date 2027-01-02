"""Specialty sheets (structure and installations) from what one IFC already holds.

The worker measures the modelled elements; this module draws them over a quiet
architectural background, explains every symbol on the sheet and adds up what is
drawn. It only routes or completes an installation when asked for a proposal, which
comes from installation_proposal and is marked as such on every sheet.
"""
import csv
import io
import json
import math
import zipfile

import fitz
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.core import brand, installation_circuits, installation_proposal
from app.core.cad_revision import sha
from app.core.drawing_set import (ALERT, DETAILS, GREY, INK, LAYERS as BASE, MAX_FILE, PAPERS, Drawing, latin, pack, room_labels, slug, text_width,
                                  validate_options, write_dxf, write_pdf)
from app.core.ifc_runtime import IFCWorkerError, run_json_worker

SCHEMA = 'specialty-drawing-set/v1'
PALE, SOFT = (.84, .85, .855), (.66, .68, .69)
rgb = lambda value: tuple(round(int(value[i:i + 2], 16) / 255, 3) for i in (1, 3, 5))
DASH, DOT = (3, 1.5, 3, 1.5), (6, 1.5, .8, 1.5)
# service: (name, layer, colour, DXF colour index, dash). Colours follow the studio palette.
SERVICES = {
    'agua': ('Agua potable', 'AP-RED', rgb('#007a9e'), 4, None),
    'agua_fria': ('Agua fría', 'AP-FRIA', rgb('#007a9e'), 4, None),
    'agua_caliente': ('Agua caliente', 'AP-CALIENTE', rgb('#b3400d'), 1, None),
    'alcantarillado': ('Alcantarillado', 'AL-RED', rgb('#1f3fbf'), 5, None),
    'ventilacion_sanitaria': ('Ventilación de alcantarillado', 'AL-VENTILACION', rgb('#1f3fbf'), 5, DASH),
    'aguas_lluvias': ('Aguas lluvias', 'AL-LLUVIAS', rgb('#1a6699'), 4, DOT),
    'gas': ('Gas', 'GA-RED', rgb('#8c5914'), 34, None),
    'combustible': ('Combustible', 'GA-COMBUSTIBLE', rgb('#8c5914'), 34, DASH),
    'electricidad': ('Electricidad', 'EL-RED', rgb('#b86800'), 30, None),
    'climatizacion': ('Climatización', 'CL-CLIMA', rgb('#1a801a'), 3, None),
    'ventilacion': ('Ventilación', 'CL-VENTILACION', rgb('#007359'), 94, None),
    'calefaccion': ('Calefacción', 'CL-CALEFACCION', rgb('#b3400d'), 1, None),
    'corrientes_debiles': ('Corrientes débiles', 'OT-DEBILES', rgb('#5926a6'), 6, None),
    'incendio': ('Protección contra incendios', 'OT-INCENDIO', rgb('#cc1a1a'), 1, None),
    'sin_clasificar': ('Sin sistema declarado', 'OT-SIN-CLASIFICAR', rgb('#5f6568'), 8, None),
}
# Sheet family: code prefix, title, and one drawing per group of services.
# Water and sewage never share a sheet, nor cold and hot water a plan (RIDAA art. 50, f and g).
FAMILIES = [
    ('estructura', 'E', 'Estructura', None),
    ('agua_potable', 'AP', 'Agua potable', [('Agua fría', ('agua', 'agua_fria')), ('Agua caliente', ('agua_caliente',))]),
    ('alcantarillado', 'AL', 'Alcantarillado', [('Alcantarillado', ('alcantarillado', 'ventilacion_sanitaria', 'aguas_lluvias'))]),
    ('gas', 'G', 'Gas', [('Gas', ('gas', 'combustible'))]),
    ('electricidad', 'EL', 'Electricidad', [('Electricidad', ('electricidad',))]),
    ('climatizacion', 'CL', 'Climatización', [('Climatización', ('climatizacion', 'ventilacion', 'calefaccion'))]),
    ('otras', 'OT', 'Otras instalaciones', [('Otras instalaciones', ('corrientes_debiles', 'incendio', 'sin_clasificar'))]),
]
LAYERS = {
    **{k: BASE[k] for k in ('A-TEXTO', 'A-NIVEL', 'A-LAMINA')},
    'X-MURO': (.13, PALE, 254, None), 'X-LINEA': (.09, SOFT, 9, None), 'X-TEXTO': (.13, GREY, 8, None),
    'E-MURO': (.35, INK, 7, None), 'E-PILAR': (.35, INK, 7, None), 'E-VIGA': (.3, INK, 7, DASH), 'E-FUNDACION': (.3, INK, 7, None), 'E-ELEMENTO': (.25, INK, 7, None),
    'E-LOSA': (.13, GREY, 8, None), 'E-EJE': (.13, GREY, 8, (8, 1.5, 1, 1.5)),
    'A-SUPUESTO': BASE['A-SUPUESTO'], 'EL-ENCHUFES': (.35, SERVICES['electricidad'][2], 30, DASH),
    **{layer: (.5, color, index, dash) for _, layer, color, index, dash in SERVICES.values()},
    **{layer + '-EQUIPO': (.25, color, index, None) for _, layer, color, index, _ in SERVICES.values()},
}
NOUNS = {
    'IfcOutlet': 'Enchufe', 'IfcSwitchingDevice': 'Interruptor', 'IfcLightFixture': 'Luminaria', 'IfcLamp': 'Luminaria', 'IfcElectricDistributionBoard': 'Tablero',
    'IfcElectricDistributionPoint': 'Tablero', 'IfcProtectiveDevice': 'Protección', 'IfcJunctionBox': 'Caja de derivación', 'IfcFlowMeter': 'Medidor', 'IfcValve': 'Llave o válvula',
    'IfcPump': 'Bomba', 'IfcTank': 'Estanque', 'IfcBoiler': 'Calentador o caldera', 'IfcFan': 'Extractor o ventilador', 'IfcAirTerminal': 'Rejilla o difusor', 'IfcUnitaryEquipment': 'Equipo de clima',
    'IfcDistributionChamberElement': 'Cámara', 'IfcWasteTerminal': 'Pileta o desagüe', 'IfcInterceptor': 'Interceptor', 'IfcSanitaryTerminal': 'Artefacto sanitario', 'IfcSpaceHeater': 'Radiador o calefactor',
    'IfcFireSuppressionTerminal': 'Rociador o boca de incendio', 'IfcDamper': 'Templador', 'IfcElectricAppliance': 'Artefacto eléctrico', 'IfcSolarDevice': 'Panel solar', 'IfcAlarm': 'Alarma',
    'IfcCommunicationsAppliance': 'Equipo de comunicaciones', 'IfcAudioVisualAppliance': 'Equipo audiovisual', 'IfcStackTerminal': 'Terminal de ventilación',
}
SYMBOLS = {'IfcOutlet': 'enchufe', 'IfcSwitchingDevice': 'interruptor', 'IfcLightFixture': 'luz', 'IfcLamp': 'luz', 'IfcElectricDistributionBoard': 'tablero', 'IfcElectricDistributionPoint': 'tablero',
           'IfcFlowMeter': 'medidor', 'IfcValve': 'llave', 'IfcJunctionBox': 'caja', 'IfcFan': 'ventilador', 'IfcAirTerminal': 'rejilla', 'IfcWasteTerminal': 'pileta'}
FITTINGS = ('IfcPipeFitting', 'IfcDuctFitting', 'IfcCableFitting', 'IfcCableCarrierFitting', 'IfcFlowFitting')
STRUCTURE = {'muro': 'Muro estructural', 'pilar': 'Pilar', 'viga': 'Viga', 'elemento': 'Elemento estructural', 'losa': 'Losa', 'fundacion': 'Fundación', 'pilote': 'Pilote'}
NOTE = {True: 'Dibuja sólo la estructura que trae el modelo. No es un cálculo estructural: lo hace y lo firma un profesional competente.',
        False: 'Dibuja sólo lo que trae el modelo. No es un proyecto de la instalación: lo hace y lo firma quien esté autorizado para esta especialidad.'}
PROPOSED = {'agua_potable': 'agua potable', 'alcantarillado': 'alcantarillado', 'gas': 'gas', 'electricidad': 'electricidad', 'climatizacion': 'climatización'}
WARNING = 'PROPUESTA AUTOMÁTICA PARA REVISAR. No es un proyecto de la instalación: lo corrige, calcula y firma el especialista autorizado.'
BOARD = 'cuadros'  # where the load table and the single-line diagram go among the plans
LEGEND = 92  # paper mm
MAX_ROWS = 24


def comma(value, digits=2):
    return f'{value:.{digits}f}'.replace('.', ',')


def trim(value):
    text = comma(value, 1)
    return text[:-2] if text.endswith(',0') else text


def cm(value):
    return trim(value * 100)


def section(item):
    """Section as it is written on a sheet, in centimetres for structure and millimetres for pipes."""
    axis = item.get('axis')
    if item.get('nominal') and not item['role']:
        return 'Ø' + trim(item['nominal'])
    if not axis:
        return ''
    if item['role']:
        if item.get('profile'):
            return item['profile']
        return 'Ø' + cm(axis['width']) if axis['round'] else f"{cm(axis['width'])}/{cm(axis['height'])}"
    if axis['round']:
        return 'Ø ext. ' + trim(axis['width'] * 1000)
    return f"{round(axis['width'] * 1000)}x{round(axis['height'] * 1000)}"


def size_label(item):
    """Footings and columns are named by plan sizes; beams by width and depth."""
    if item['role'] in ('fundacion', 'pilote', 'pilar') and item['shape'] and not item.get('profile'):
        axis = item.get('axis')
        if axis and (axis['vertical'] or axis['length'] < 2 * axis['width']) or not axis:
            if axis and axis['round']:
                return 'Ø' + cm(axis['width'])
            corners = Polygon(item['shape'][0][0]).minimum_rotated_rectangle.exterior.coords
            sides = sorted((math.dist(corners[0], corners[1]), math.dist(corners[1], corners[2])))
            text = f'{cm(sides[0])}x{cm(sides[1])}'
            return text + (f" h={cm(item['high'] - item['low'])}" if item['role'] == 'fundacion' else '')
    return section(item)


def noun(item):
    if item.get('text'):
        return item['text']
    if item['role']:
        if item['role'] == 'losa' and item['level'] == -1:
            return 'Radier o losa de piso'
        if item['role'] == 'fundacion':
            return {'PAD_FOOTING': 'Zapata', 'STRIP_FOOTING': 'Cimiento corrido', 'PILE_CAP': 'Cabezal'}.get(item['predefined'], 'Fundación')
        return STRUCTURE[item['role']]
    if item['class'] in NOUNS:
        special = {'GASMETER': 'Medidor de gas', 'WATERMETER': 'Medidor de agua', 'ENERGYMETER': 'Medidor eléctrico', 'INSPECTIONCHAMBER': 'Cámara de inspección', 'DATAOUTLET': 'Toma de datos',
                   'TELEPHONEOUTLET': 'Toma de teléfono', 'AUDIOVISUALOUTLET': 'Toma audiovisual', 'COMMUNICATIONSOUTLET': 'Toma de comunicaciones', 'WATER': 'Calentador de agua'}
        return special.get(item['predefined'], NOUNS[item['class']])
    return item['name'] or 'Elemento sin nombre'


def is_run(item):
    return not item['role'] and item['class'].endswith('Segment')


def quantity_rows(items):
    """[(key, description, material, units, metres, volume, example)] of one drawing, in reading order."""
    rows = {}
    for item in items:
        if item['class'] in FITTINGS:
            continue
        service = item['services'][0] if item['services'] else ''
        if is_run(item):
            family = item.get('family') or {'IfcDuctSegment': 'Ducto', 'IfcCableSegment': 'Cable', 'IfcCableCarrierSegment': 'Canalización'}.get(item['class'], SERVICES[service][0])
            text = f"{family} {section(item) or 'sin diámetro'}" if not item.get('proposed') or item['nominal'] else f'{family}, Ø por calcular'
        elif item['role'] == 'losa':
            text = noun(item) + (f" e={cm(item['thickness'])}" if item['thickness'] else '')
        elif item['role']:
            text = f'{noun(item)} {size_label(item)}'.strip()
        else:
            text = noun(item)
        key = (service, text, item['material'])
        row = rows.setdefault(key, {'service': service, 'text': text, 'material': item['material'], 'units': 0, 'metres': 0., 'volume': 0., 'example': item, 'unmeasured': 0})
        row['units'] += 1
        axis = item.get('axis')
        if axis and (is_run(item) or item['role'] in ('viga', 'elemento') or item['role'] == 'fundacion' and axis['length'] >= 2 * axis['width']):
            row['metres'] += axis['length']
        elif is_run(item):
            row['unmeasured'] += 1
        if item.get('volume'):
            row['volume'] += item['volume']
        elif item['role']:
            row['unmeasured'] += 1
    order = list(SERVICES)
    roles = list(STRUCTURE)
    return sorted(rows.values(), key=lambda r: (order.index(r['service']) if r['service'] else roles.index(r['example']['role']), not is_run(r['example']), r['text'], r['material']))


def amount(row):
    if row['example']['role']:
        return f"{comma(row['volume'])} m3" if row['volume'] and not row['unmeasured'] else f"{row['units']} u"
    if is_run(row['example']):
        return f"{comma(row['metres'])} m" if not row['unmeasured'] else f"{row['units']} u"
    return f"{row['units']} u"


class Sheet:
    """One plan being drawn, in metres, with paper sizes given in millimetres."""
    def __init__(self, title, scale, family):
        self.d, self.k, self.used = Drawing(latin(title, 70), family), scale / 1000, []
        self.d.under = {'X-MURO'}

    def circle(self, layer, at, radius, start=0, end=360):
        steps = max(8, round((end - start) / 15))
        r = radius * self.k
        points = [(at[0] + r * math.cos(math.radians(start + (end - start) * i / steps)), at[1] + r * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]
        self.d.path(layer, points[:-1] if end - start == 360 else points, end - start == 360)
        return points

    def label(self, value, points, size=1.8, layer='X-TEXTO', align='center', force=False):
        """Text at the first free place; nothing when every place is taken."""
        w, h = (text_width(latin(value), size) + .8) * self.k, (size + .8) * self.k
        for x, y in points:
            left = x - {'left': .4 * self.k, 'center': w / 2, 'right': w - .4 * self.k}[align]
            place = box(left, y - .4 * self.k, left + w, y - .4 * self.k + h)
            if force or not any(place.intersects(o) for o in self.used):
                self.used.append(place)
                self.d.text(value, (x, y), size, align, layer)
                return True
        return False

    def symbol(self, name, layer, at, out=(0, 1)):
        """Symbols of SEC's RIC 18 annex for electricity; plain ones, always explained, for the rest.

        `out` points from the wall towards the room.
        """
        k, d = self.k, self.d
        side = (-out[1], out[0])
        p = lambda along, away: (at[0] + (side[0] * along + out[0] * away) * k, at[1] + (side[1] * along + out[1] * away) * k)
        arc = lambda r, away, a, b: [p(r * math.cos(math.radians(t)), away - r * math.sin(math.radians(t))) for t in range(a, b + 1, 15)]
        if name in ('enchufe', 'toma'):
            dome = arc(1.3, 2.1, 0, 180)
            d.path(layer, [p(0, 0), p(0, .8)])
            d.path(layer, [p(-1.3, 2.1), p(-2.6, 2.1)])
            d.fill(layer, [dome]) if name == 'enchufe' else d.path(layer, dome, True)
        elif name == 'interruptor':
            self.circle(layer, p(0, .7), .7)
            d.path(layer, [p(-.7, .7), p(-.7, 3.2), p(.7, 3.2)])
        elif name == 'luz':
            self.circle(layer, at, 1.7)
            q = 1.7 * math.sqrt(.5)
            d.path(layer, [p(-q, -q), p(q, q)])
            d.path(layer, [p(-q, q), p(q, -q)])
        elif name == 'tablero':
            d.fill(layer, [[p(-2.5, 0), p(2.5, 0), p(2.5, 1.8), p(-2.5, 1.8)]])
        elif name == 'medidor':
            d.path(layer, [p(-1.8, -1.8), p(1.8, -1.8), p(1.8, 1.8), p(-1.8, 1.8)], True)
            d.text('M', (at[0], at[1] - .9 * k), 1.8, 'center', layer)
        elif name == 'llave':
            d.path(layer, [p(-1.6, -.9), p(1.6, .9), p(1.6, -.9), p(-1.6, .9)], True)
        elif name == 'caja':
            d.fill(layer, [self.circle(layer, at, .8)])
        elif name == 'ventilador':
            self.circle(layer, at, 1.9)
            self.circle(layer, p(-.75, 0), .7)
            self.circle(layer, p(.75, 0), .7)
        elif name == 'rejilla':
            d.path(layer, [p(-1.7, -1.7), p(1.7, -1.7), p(1.7, 1.7), p(-1.7, 1.7)], True)
            d.path(layer, [p(-1.7, -1.7), p(1.7, 1.7)])
            d.path(layer, [p(-1.7, 1.7), p(1.7, -1.7)])
        elif name == 'pileta':
            self.circle(layer, at, 1.4)
            self.circle(layer, at, .5)
        elif name == 'vertical':
            self.circle(layer, at, 1.3)
            d.fill(layer, [self.circle(layer, at, .4)])
        elif name == 'pendiente':
            d.fill(layer, [[p(-.7, -1), p(.7, -1), p(0, 1)]])


def background(sheet, level, furniture):
    d = sheet.d
    for rings in level['walls']:
        d.fill('X-MURO', rings)
        for ring in rings:
            d.path('X-LINEA', ring[:-1], True)
    for ring in level['lines'] + (level['furniture'] if furniture else []):
        d.path('X-LINEA', ring[:-1], True)
    for points in level['swings']:
        d.path('X-LINEA', points)


def add_shape(sheet, layer, item):
    for rings in item['shape']:
        for ring in rings:
            sheet.d.path(layer, ring[:-1], True)


def along_labels(a, b, k, width=0):
    """Places beside a strip for a horizontal text, from the middle outwards: [(point, align)]."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    flat, half = abs(dx) > abs(dy), width / 2
    out = []
    for t in (.5, .35, .65, .2, .8):
        x, y = a[0] + dx * t, a[1] + dy * t
        out += [((x, y + half + 1.2 * k), 'center'), ((x, y - half - 3 * k), 'center')] if flat else [((x + half + 1.4 * k, y - .9 * k), 'left'), ((x - half - 1.4 * k, y - .9 * k), 'right')]
    return out


def draw_installation(sheet, items, services):
    d, k = sheet.d, sheet.k
    runs, omitted = [], []
    for item in items:
        service = next(s for s in item['services'] if s in services)
        layer = item.get('layer') or SERVICES[service][1]
        axis = item.get('axis')
        if is_run(item):
            if item.get('quiet'):  # a drop to a device: measured, not drawn
                continue
            if not axis:
                add_shape(sheet, layer, item)
                continue
            if item['shape'] and axis['width'] > 1.5 * k:  # a duct wide enough to show both sides
                add_shape(sheet, layer + '-EQUIPO', item)
            if axis['vertical']:
                if axis['length'] >= .4:
                    sheet.symbol('vertical', SERVICES[service][1] + '-EQUIPO', axis['a'])
                    sheet.used.append(Point(axis['a'][:2]).buffer(1.4 * k))
                    runs.append((item, SERVICES[service][1], axis))
                continue
            d.path(layer, [axis['a'][:2], axis['b'][:2]])
            sheet.used.append(LineString([axis['a'][:2], axis['b'][:2]]).buffer(.3 * k))
            if not item.get('mute'):
                runs.append((item, layer, axis))
        elif item['class'] in FITTINGS:
            for a, b in item['joints']:
                if math.dist(a, b) > .001:
                    d.path(layer, [a, b])
            if not item['joints']:
                add_shape(sheet, layer + '-EQUIPO', item)
        else:
            layer += '-EQUIPO'
            name = SYMBOLS.get(item['class'])
            at, out = item['at'], None
            if name in ('enchufe', 'interruptor', 'tablero'):
                at, out = (item['wall']['at'], item['wall']['out']) if item['wall'] else (at, None)
                if name == 'enchufe' and item['predefined'] not in (None, 'POWEROUTLET'):
                    name = 'toma'
            if name:
                sheet.symbol(name, layer, at, out or item.get('turn') or (0, 1))
                centre = (at[0] + (out or (0, 0))[0] * 1.5 * k, at[1] + (out or (0, 0))[1] * 1.5 * k)
                sheet.used.append(Point(centre).buffer(2.2 * k))
                if item['circuit']:
                    x, y = centre
                    inward = ()
                    if item.get('proposed') and out:  # into the room, clear of the run along the wall
                        side = 'left' if out[0] > .5 else 'right' if out[0] < -.5 else 'center'
                        inward = (((x + out[0] * 2.8 * k, y + (-.8 if side != 'center' else 3.2 if out[1] > 0 else -4.8) * k), side),)
                    any(sheet.label(item.get('mark') or item['circuit'], [p], 1.6, layer, align) for p, align in (*inward,
                        ((x + 2.8 * k, y - .8 * k), 'left'), ((x - 2.8 * k, y - .8 * k), 'right'), ((x, y + 2.8 * k), 'center'), ((x, y - 4.2 * k), 'center')))
            else:
                add_shape(sheet, layer, item)
                outline = unary_union([Polygon(r[0]) for r in item['shape']]) if item['shape'] else Point(at).buffer(.05)
                sheet.used.append(outline.envelope)
                x0, y0, x1, y1 = outline.bounds
                text = item.get('label') or (item['name'] or noun(item))[:28]
                if not (sheet.label(text, [(x1 + 1 * k, (y0 + y1) / 2 - .9 * k), (x1 + 1 * k, y1), (x1 + 1 * k, y0 - 2 * k)], 1.8, layer, 'left')
                        or sheet.label(text, [((x0 + x1) / 2, y1 + 1 * k), ((x0 + x1) / 2, y0 - 2.8 * k)], 1.8, layer)):
                    omitted.append({'guid': item['guid'], 'reason': 'el nombre no cabe'})
    told = []
    for item, layer, axis in sorted(runs, key=lambda r: -r[2]['length']):
        a, b = axis['a'], axis['b']
        text = section(item)
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        plan = math.dist(a[:2], b[:2])
        # Drains state the slope that the modelled pipe really has.
        if not axis['vertical'] and {'alcantarillado', 'aguas_lluvias'} & set(item['services']) and plan > .3 and abs(a[2] - b[2]) / plan > .0005:
            text += f' i={comma(abs(a[2] - b[2]) / plan * 100, 1)} %'
            down = (b[0] - a[0], b[1] - a[1]) if b[2] < a[2] else (a[0] - b[0], a[1] - b[1])
            t = .72 if b[2] < a[2] else .28
            sheet.symbol('pendiente', layer + '-EQUIPO', (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), (down[0] / plan, down[1] / plan))
        if not axis['vertical'] and plan < 5 * k or any(text == t and math.dist(middle, p) < 25 * k for t, p in told):
            continue
        places = [((a[0] + 2 * k, a[1] - .9 * k), 'left'), ((a[0] - 2 * k, a[1] - .9 * k), 'right'), ((a[0], a[1] + 2 * k), 'center'), ((a[0], a[1] - 3.8 * k), 'center')] if axis['vertical'] else along_labels(a, b, k, axis['width'] if item['shape'] and axis['width'] > 1.5 * k else 0)
        if any(sheet.label(text, [point], 1.8, layer + '-EQUIPO', align) for point, align in places):
            told.append((text, middle))
        elif not (item.get('proposed') and axis['length'] < 20 * k):  # the legend already gives the size of a short proposed run
            omitted.append({'guid': item['guid'], 'reason': 'el diámetro no cabe'})
    return omitted


def draw_structure(sheet, index, items, grid, extent):
    d, k, omitted = sheet.d, sheet.k, []
    layers = {'muro': 'E-MURO', 'pilar': 'E-PILAR', 'viga': 'E-VIGA', 'elemento': 'E-ELEMENTO', 'losa': 'E-LOSA', 'fundacion': 'E-FUNDACION', 'pilote': 'E-FUNDACION'}
    for item in items:
        layer = layers[item['role']]
        cuts = item.get('cuts', {}).get(str(index))
        for rings in cuts or ():
            d.fill(layer, rings)
            sheet.used.append(Polygon(rings[0]).buffer(.5 * k))
        if not cuts:
            add_shape(sheet, layer, item)
            if item['role'] == 'viga':
                sheet.used += [Polygon(rings[0]) for rings in item['shape']]
    x0, y0, x1, y1 = extent
    over = 9 * k
    for axis in grid:
        a, b = axis['a'][:2], axis['b'][:2]
        size = math.dist(a, b)
        if size < .1:
            continue
        # A grid drawn far beyond the building is shown up to a margin around it.
        inside = LineString([a, b]).intersection(box(x0 - over, y0 - over, x1 + over, y1 + over))
        if inside.geom_type != 'LineString' or inside.length < .1:
            continue
        a, b = inside.coords[0], inside.coords[-1]
        ux, uy = (b[0] - a[0]) / inside.length, (b[1] - a[1]) / inside.length
        d.path('E-EJE', [a, b])
        sheet.used.append(LineString([a, b]))
        for p, way in ((a, -1), (b, 1)):
            c = (p[0] + ux * way * 3.5 * k, p[1] + uy * way * 3.5 * k)
            sheet.circle('E-LOSA', c, 3.5)
            d.text(axis['tag'], (c[0], c[1] - 1.25 * k), 2.5, 'center', 'A-TEXTO')
            sheet.used.append(Point(c).buffer(3.5 * k))
    prefix = {'viga': 'V ', 'pilar': 'P ', 'fundacion': '', 'pilote': 'Pilote ', 'elemento': ''}
    told = []
    for item in sorted(items, key=lambda i: -(i.get('axis') or {}).get('length', 0)):
        if item['role'] in ('muro', 'losa'):
            continue
        axis, text = item.get('axis'), prefix[item['role']] + size_label(item)
        if item['role'] == 'fundacion':
            text = {'Zapata': 'Z ', 'Cimiento corrido': 'C '}.get(noun(item), 'F ') + size_label(item)
        if not text.strip() or item['role'] == 'elemento' and any(text == t and math.dist(item['at'], p) < 40 * k for t, p in told):
            continue
        lying = axis and not axis['vertical'] and axis['length'] >= 2 * axis['width']
        if lying:
            places = along_labels(axis['a'], axis['b'], k, axis['width'])
        else:
            xs, ys = [p[0] for r in item['shape'] for p in r[0]], [p[1] for r in item['shape'] for p in r[0]]
            places = [((max(xs) + k, min(ys) - 2.4 * k), 'left'), ((max(xs) + k, max(ys) + .6 * k), 'left'), ((min(xs) - k, max(ys) + .6 * k), 'right'), ((min(xs) - k, min(ys) - 2.4 * k), 'right')]
        if any(sheet.label(text, [p], 2, 'A-TEXTO', align) for p, align in places):
            told.append((text, item['at']))
        else:
            omitted.append({'guid': item['guid'], 'reason': 'la sección no cabe'})
    for item in items:
        if item['role'] == 'losa' and item['thickness'] and item['shape']:
            polygon = max((Polygon(r[0], r[1:]).buffer(0) for r in item['shape']), key=lambda p: p.area)
            c = polygon.representative_point()
            bx0, by0, bx1, by1 = polygon.bounds
            spots = [(c.x, c.y)] + [(bx0 + (bx1 - bx0) * i / 8, by0 + (by1 - by0) * j / 8) for i in (4, 3, 5, 2, 6) for j in (4, 3, 5, 2, 6)]
            if not sheet.label(f"{'Radier' if index == -1 else 'Losa'} e={cm(item['thickness'])}", [p for p in spots if polygon.contains(Point(p))], 2, 'A-NIVEL'):
                omitted.append({'guid': item['guid'], 'reason': 'el espesor no cabe'})
    return omitted


def wrapped(value, size, width):
    lines, current = [], ''
    for word in value.split():
        if current and (text_width(f'{current} {word}', size) > width or len(current) + len(word) > 78):  # latin() cuts at 80
            lines.append(current)
            current = word
        else:
            current = f'{current} {word}'.strip()
    return lines + [current]


def legend(sheet, model, items, index, structure, contour, vertical, at_top, left, proposed=None):
    """Every symbol on the plan with its meaning and what adds up on this level."""
    d, k = sheet.d, sheet.k
    x, y, right = left, at_top, left + LEGEND * k
    d.text('Simbología y cantidades', (x, y - 3 * k), 3, 'left')
    y -= 5 * k
    d.path('A-LAMINA', [(x, y), (right, y)])
    rows = quantity_rows(items)
    counted = {(r['service'], r['text'], r['material']): amount(r) for r in quantity_rows([i for i in items if i['level'] == index])}
    for row in rows[:MAX_ROWS]:
        item, service = row['example'], row['service']
        middle, c = y - 3.6 * k, (x + 7 * k, y - 3.6 * k)
        if structure:
            layer = {'muro': 'E-MURO', 'pilar': 'E-PILAR', 'viga': 'E-VIGA', 'elemento': 'E-ELEMENTO', 'losa': 'E-LOSA', 'fundacion': 'E-FUNDACION', 'pilote': 'E-FUNDACION'}[item['role']]
            w = 1.2 if item['role'] in ('pilar', 'pilote') else 6
            shape = [(c[0] - w * k, middle - 1.2 * k), (c[0] + w * k, middle - 1.2 * k), (c[0] + w * k, middle + 1.2 * k), (c[0] - w * k, middle + 1.2 * k)]
            d.fill(layer, [shape]) if item.get('cuts') else d.path(layer, shape, True)
        elif is_run(item):
            d.path(item.get('layer') or SERVICES[service][1], [(c[0] - 6 * k, middle), (c[0] + 6 * k, middle)])
        else:
            layer = SERVICES[service][1] + '-EQUIPO'
            name = SYMBOLS.get(item['class'])
            name = 'toma' if name == 'enchufe' and item['predefined'] not in (None, 'POWEROUTLET') else name
            if name:
                sheet.symbol(name, layer, (c[0], c[1] - (1.5 * k if name in ('enchufe', 'toma', 'interruptor') else .9 * k if name == 'tablero' else 0)))
            else:
                d.path(layer, [(c[0] - 3 * k, middle - 1.4 * k), (c[0] + 3 * k, middle - 1.4 * k), (c[0] + 3 * k, middle + 1.4 * k), (c[0] - 3 * k, middle + 1.4 * k)], True)
                if len(item.get('label') or '') in (2, 4):
                    d.text(item['label'], (c[0], middle - .7 * k), 1.4, 'center', layer)
        quantity = counted.get((service, row['text'], row['material']), 'en otro nivel')
        text = row['text'] + (', ' + row['material'] if row['material'] and structure is False else '')
        room = LEGEND - 17 - text_width(quantity, 2.2) - 3
        while text_width(text, 2.2) > room:
            text = text[:-5].rstrip(' ,.') + '...'
        d.text(text, (x + 17 * k, middle - 1.1 * k), 2.2, 'left')
        d.text(quantity, (right, middle - 1.1 * k), 2.2, 'right')
        y -= 7.2 * k
        d.path('X-LINEA', [(x, y), (right, y)])
    extra = []
    if len(rows) > MAX_ROWS:
        extra.append(f'Hay {len(rows) - MAX_ROWS} filas más en cubicacion.csv.')
    for name, text, shown in (('vertical', 'Tramo vertical, sube o baja de piso', vertical), ('pendiente', 'Sentido de la pendiente', any('i=' in t[1] for t in d.texts))):
        if shown and not structure:
            services = [i['services'][0] for i in items if is_run(i)] or [items[0]['services'][0]]
            sheet.symbol(name, SERVICES[services[0]][1] + '-EQUIPO', (x + 7 * k, y - 3.6 * k), (1, 0))
            d.text(text, (x + 17 * k, y - 4.7 * k), 2.2, 'left')
            y -= 7.2 * k
    if structure:
        extra.append('Secciones en cm, ancho/alto. Volumen de la geometría, sin descontar encuentros entre elementos.')
    elif any(is_run(i) for i in items):
        extra.append('Largos medidos en el eje de cada tramo, sin piezas de unión ni pérdidas.')
    if any('Ø ext.' in r['text'] for r in rows):
        extra.append('Ø ext.: diámetro exterior medido, porque el modelo no declara el nominal.')
    if not structure and any(i['class'] in SYMBOLS for i in items):
        extra.append('Los símbolos no están a escala.')
    if contour:
        extra.append('De fondo, sólo el contorno del edificio: este nivel no tiene muros.')
    if not structure and any(i['services'] == ['sin_clasificar'] for i in items):
        extra.append('El modelo no dice a qué sistema pertenecen estos elementos.')
    y -= 5 * k
    notes = [(text, 'A-NIVEL') for text in extra]
    if proposed is not None:
        assumed = ' '.join(s['text'] for s in (model.get('statements') or {}).get('statements', ()) if not s['confirmed'])
        notes = [(WARNING, 'A-SUPUESTO')] + ([(latin(f'SUPUESTO, SIN CONFIRMAR: {assumed}'), 'A-SUPUESTO')] if assumed else []) + notes + [(text, 'A-NIVEL') for text in proposed]
    else:
        notes.append((NOTE[structure], 'A-NIVEL'))
    for text, layer in notes:
        for line in wrapped(text, 1.8, LEGEND):
            d.text(line, (x, y), 1.8, 'left', layer)
            y -= 3 * k
        y -= 1.2 * k


def north(sheet, model, at):
    if not model['true_north']:
        return
    k, d = sheet.k, sheet.d
    nx, ny = model['true_north']
    turn, size = math.radians(model['angle_deg']), math.hypot(nx, ny)
    nx, ny = (nx * math.cos(turn) + ny * math.sin(turn)) / size, (-nx * math.sin(turn) + ny * math.cos(turn)) / size
    tip, tail = (at[0] + nx * 6 * k, at[1] + ny * 6 * k), (at[0] - nx * 6 * k, at[1] - ny * 6 * k)
    d.path('A-TEXTO', [tail, tip])
    d.fill('A-TEXTO', [[tip, (at[0] + ny * 2 * k, at[1] - nx * 2 * k), at]])
    d.text('N', (tip[0] + nx * 3.5 * k, tip[1] + ny * 3.5 * k - 1.25 * k), 2.5)


def plans(model):
    """[(family, level index, title, services or None, items)] that have something to show."""
    out = []
    for family, _, title, groups in FAMILIES:
        for index in range(-1, len(model['levels'])):
            if groups is None:
                items = [i for i in model['items'] if i['role'] and index in i['levels']]
                if all(i['role'] == 'losa' for i in items):
                    continue
                name = 'Fundaciones' if index == -1 else f"Estructura, cielo de {model['levels'][index]['name']}"
                out.append((family, index, name, None, items))
                continue
            for name, services in groups:
                items = [i for i in model['items'] if index in i['levels'] and set(services) & set(i['services'])]
                if items:
                    out.append((family, index, f"{name}, {model['levels'][index]['name']}", services, items))
        if family == 'electricidad' and (model.get('proposal') or {}).get('board'):
            out.append((family, BOARD, 'Cuadro de cargas y diagrama unilineal', services, []))
    return out


def within(items, services):
    """Elements seen only as members of this plan's services."""
    return items if services is None else [{**i, 'services': [s for s in i['services'] if s in services]} for i in items]


def draw(model, plan, scale):
    family, index, title, services, items = plan
    proposal = model.get('proposal') or {}
    proposed = family in proposal.get('families', ())
    if index == BOARD:
        return [fill(Drawing(name, family, note='sin escala'), scale / 1000, proposal['board']) for name, fill in (('Cuadro de cargas', installation_circuits.schedule), ('Diagrama unilineal', installation_circuits.single_line))], []
    title += ', propuesta' if proposed else ''
    level = model['levels'][max(index, 0)]
    sheet = Sheet(title, scale, family)
    k = sheet.k
    background(sheet, level, services is not None)
    everything = [p for v in model['levels'] for r in v['walls'] for p in r[0]] + [p for v in model['levels'] for r in v['lines'] for p in r]
    everything += [p for i in items for r in i['shape'] for p in r[0]] + [i['axis'][e][:2] for i in items if i.get('axis') for e in 'ab']
    extent = (min(p[0] for p in everything), min(p[1] for p in everything), max(p[0] for p in everything), max(p[1] for p in everything))
    rooms = []
    if services is None:
        omitted = draw_structure(sheet, index, items, model['grid'], extent)
    else:
        lines = [LineString([i['axis']['a'][:2], i['axis']['b'][:2]]) for i in items if i.get('axis') and not i['axis']['vertical']]
        marks = [Point(i['at']).buffer(3 * k) for i in items if not is_run(i)]
        placed, rooms = room_labels([{**r, 'area_m2': None} for r in level['rooms']], scale, lines + marks, [LineString(r) for r in level['lines'] + level['furniture'] if len(r) > 1])
        for texts, points, size in placed:
            sheet.d.text(texts[0], points[0], min(size, 2.2), 'center', 'X-TEXTO')
            sheet.used.append(box(points[0][0] - 12 * k, points[0][1] - .5 * k, points[0][0] + 12 * k, points[0][1] + 3 * k))
        omitted = draw_installation(sheet, items, services)
    x0, y0, x1, y1 = sheet.d.bounds(scale)
    left = x1 + 14 * k
    north(sheet, model, (left + (LEGEND - 7) * k, y1 + 2 * k))
    vertical = any(is_run(i) and not i.get('quiet') and i.get('axis') and i['axis']['vertical'] and i['axis']['length'] >= .4 for i in items)
    legend(sheet, model, within(items, services), index, services is None, level['contour'], vertical, y1 - 12 * k if model['true_north'] else y1, left, proposal['criteria'][family] if proposed else None)
    return sheet.d, omitted + rooms


def layout(model, options):
    """One scale and one paper for the whole specialty set."""
    chosen = plans(model)
    points = [p for v in model['levels'] for r in v['walls'] for p in r[0]] or [i['at'] for i in model['items']]
    span = max(max(p[a] for p in points) - min(p[a] for p in points) for a in (0, 1))
    scales = ((100, 200, 500) if span > 50 else (50, 100, 200, 500)) if options['scale'] == 'auto' else (options['scale'],)
    for scale in scales:
        drawn = [(plan, *draw(model, plan, scale)) for plan in chosen]
        papers = PAPERS if options['paper'] == 'auto' else (options['paper'],)
        groups = {}
        for plan, d, _ in drawn:
            groups.setdefault((plan[0], plan[1]), []).extend(d if isinstance(d, list) else [d])
        for paper in papers:
            if options['paper'] == 'auto' and options['scale'] == 'auto' and paper == 'A0' and scale != scales[-1]:
                continue
            packed = [(key, pack(rows, scale, paper)) for key, rows in groups.items()]
            if all(sheets for _, sheets in packed):
                return scale, paper, packed, [o for _, _, rows in drawn for o in rows]
    if options['scale'] == 'auto':
        raise ValueError('El edificio no cabe en el formato elegido. Usa un formato mayor.')
    raise ValueError(f"El edificio no cabe a escala 1:{options['scale']} en {'A0' if options['paper'] == 'auto' else options['paper']}. Elige otra escala o formato.")


class NoSpecialties(ValueError):
    """The model was read well and only has architecture: nothing failed."""


def extract(blob, options, propose=False):
    if not blob or len(blob) > MAX_FILE:
        raise ValueError('El IFC está vacío o supera 16 MB.')
    try:
        model = run_json_worker('specialty_set', json.dumps({'cut_height_m': options['cut_height_m'], 'propose': propose}).encode() + b'\n' + blob)
    except IFCWorkerError as exc:
        raise ValueError('El modelo tarda demasiado o supera la memoria disponible. Expórtalo con menos detalle.') from exc
    if 'error' in model:
        raise (NoSpecialties if model.get('nothing') else ValueError)(model['error'])
    return model


def table(rows):
    """CSV that Excel opens in Spanish: semicolons, decimal comma and no live formulas."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';', lineterminator='\r\n')
    for row in rows:
        writer.writerow([comma(v, 3) if isinstance(v, float) else "'" + v if isinstance(v, str) and v[:1] in ('=', '+', '-', '@', '\t') else v for v in row])
    return b'\xef\xbb\xbf' + out.getvalue().encode()


def quantities(model):
    """Each element once, in the first specialty that holds it."""
    seen, rows = set(), [['Especialidad', 'Nivel', 'Elemento', 'Material', 'Unidades', 'Largo (m)', 'Volumen (m3)', 'Sin medir']]
    names = {f[0]: f[2] for f in FAMILIES}
    for family, index, _, services, items in plans(model):
        if index == BOARD:
            continue
        fresh = [i for i in within(items, services) if i['level'] == index and i['guid'] not in seen]
        seen |= {i['guid'] for i in fresh}
        for r in quantity_rows(fresh):
            rows.append([names[family], 'Fundaciones' if index == -1 else model['levels'][index]['name'], r['text'], r['material'], r['units'], r['metres'] or '', r['volume'] or '', r['unmeasured'] or ''])
    return table(rows)


def register(model):
    """Where each drawn element came from and why it was put in its specialty."""
    rows = [['GUID', 'Clase IFC', 'Nombre', 'Especialidad', 'Sistema en el modelo', 'Cómo se reconoció', 'Nivel']]
    for i in sorted(model['items'], key=lambda i: (i['services'], i['level'], i['class'], i['guid'])):
        rows.append([i['guid'], i['class'], i['name'], 'Estructura' if i['role'] else ', '.join(SERVICES[s][0] for s in i['services']), ', '.join(i['systems']), i['evidence'],
                     'Fundaciones' if i['level'] == -1 else model['levels'][i['level']]['name']])
    return table(rows)


def complete(model, choices, seed):
    """Add a proposal for each installation the model does not bring; say why when there is none."""
    brought = {s for i in model['items'] for s in i['services']}
    wanted = [f for f, services in installation_proposal.FAMILY.items() if not brought & set(services)]
    if not wanted:
        model['proposal'] = {'families': [], 'reason': 'El modelo ya trae todas las instalaciones.'}
        return
    try:
        items, report = installation_proposal.propose(model, choices, seed, wanted)
    except installation_proposal.NotProposed as exc:
        if not plans(model):
            raise ValueError(str(exc)) from exc
        model['proposal'] = {'families': [], 'reason': str(exc)}
        return
    model['items'] += items
    model['proposal'] = report


def proposed_ifc(model, project):
    """The proposal alone, as the installations model that goes with this architecture."""
    keys = ('guid', 'class', 'predefined', 'name', 'services', 'circuit', 'material', 'nominal', 'low', 'high', 'level', 'axis', 'shape')
    items = [{k: i.get(k) for k in keys} for i in model['items'] if i.get('proposed') and not i.get('given')]
    data = {'project': project, 'true_north': model['true_north'], 'angle_deg': model['angle_deg'], 'levels': [{k: v[k] for k in ('name', 'z')} for v in model['levels']], 'items': items}
    try:
        result = run_json_worker('installation_ifc', json.dumps(data).encode())
    except IFCWorkerError as exc:
        raise ValueError('No se pudo escribir el IFC de las instalaciones propuestas.') from exc
    if 'error' in result:
        raise ValueError(result['error'])
    return result['ifc'].encode()


def compile_specialties(name, blob, raw_options):
    if isinstance(raw_options, dict) and {'sections', 'dimensions', 'occupancy', 'site'} & set(raw_options):
        raise ValueError('Opciones del juego no válidas.')
    choices = None
    if isinstance(raw_options, dict) and 'propose' in raw_options:
        choices = installation_proposal.validate(raw_options['propose'])
        raw_options = {k: v for k, v in raw_options.items() if k != 'propose'}
    options = validate_options(raw_options)
    model = extract(blob, options, choices is not None)
    if choices is not None:
        complete(model, choices, sha(blob))
    scale, paper, packed, omitted = layout(model, options)
    project, office = options['project'] or latin(model['project']), options['office']
    details = {key: options[key] for key in DETAILS}
    meta = {f[0]: f for f in FAMILIES}
    proposal = model.get('proposal') or {'families': []}
    files, records, count = {}, [], {}
    with fitz.open() as whole:
        for (family, index), sheets in packed:
            _, prefix, family_title, _ = meta[family]
            for sheet in sheets:
                count[family] = count.get(family, 0) + 1
                sheet['code'] = f'{prefix}-{count[family]:02}'
                titles = [i['drawing'].title for r in sheet['rows'] for i in r]
                sheet['title'] = titles[0] if len(titles) == 1 else 'Cuadro de cargas y diagrama unilineal, propuesta' if index == BOARD else latin(f"{family_title}, {model['levels'][index]['name']}{', propuesta' if family in proposal['families'] else ''}")
                if index == BOARD:
                    sheet['notes'] = [(WARNING, ALERT)]
                base = f"{sheet['code']}-{slug(sheet['title'])}"
                write_pdf(whole, sheet, project, office, scale, paper, layers=LAYERS, details=details)
                files[f'pdf/{base}.pdf'] = None
                files[f'dxf/{base}.dxf'] = write_dxf(sheet, project, office, scale, paper, layers=LAYERS, details=details)
                files[f'vista-previa/{base}.svg'] = whole[-1].get_svg_image(text_as_path=True).encode()
                records.append({'code': sheet['code'], 'title': sheet['title'], 'specialty': family, 'specialty_title': family_title, 'proposed': family in proposal['families'], 'drawings': titles,
                                'pdf': f'pdf/{base}.pdf', 'dxf': f'dxf/{base}.dxf', 'preview': f'vista-previa/{base}.svg', 'model_offsets_m': [i['model_offset_m'] for r in sheet['rows'] for i in r]})
        whole.set_metadata({'title': f'{project}, especialidades', 'creator': brand.NAME})
        for n, record in enumerate(records):
            with fitz.open() as one:
                one.insert_pdf(whole, from_page=n, to_page=n)
                files[record['pdf']] = one.tobytes(garbage=3, deflate=True)
        files['especialidades.pdf'] = whole.tobytes(garbage=3, deflate=True)
    if proposal['families']:
        files['instalaciones-propuestas.ifc'] = proposed_ifc(model, project)
    files['cubicacion.csv'], files['elementos.csv'] = quantities(model), register(model)
    present = {r['specialty'] for r in records}
    manifest = {
        'schema': SCHEMA, 'status': 'borrador_para_revision_profesional', 'source': {'file': latin(name, 120), 'sha256': sha(blob), 'ifc_schema': model['schema']},
        'project': project, 'office': office, 'scale': scale, 'paper': paper, 'paper_mm': PAPERS[paper], 'cut_height_m': options['cut_height_m'],
        'levels': [{k: v[k] for k in ('name', 'z', 'cut')} for v in model['levels']], 'true_north': model['true_north'], 'rotation_deg': model['angle_deg'], 'sheets': records,
        'absent_specialties': [f[2] for f in FAMILIES if f[0] not in present and f[0] != 'otras'],
        'unclassified_elements': sum(i['services'] == ['sin_clasificar'] for i in model['items']),
        'counts': {'elements': model['elements'], 'drawn': len(model['items']), 'triangles': model['triangles']},
        'omitted_elements': model['omitted'], 'omitted_labels': omitted,
        'proposal': proposal,
        'files': {k: sha(v) for k, v in files.items()},
        'limitations': [
            *(['Las especialidades marcadas como propuesta se trazaron automáticamente desde la arquitectura. Son un punto de partida: las corrige, calcula y firma el especialista autorizado.'] if proposal['families'] else []),
            f"Dibuja los elementos que el modelo trae. No diseña, dimensiona ni completa ninguna {'otra ' if proposal['families'] else ''}instalación ni estructura.",
            'La especialidad sale del sistema declarado, de una propiedad del elemento o de una clase IFC sin ambigüedad; elementos.csv dice cuál se usó. Lo demás queda sin clasificar.',
            'No incluye memorias de cálculo, isométricos ni armaduras' + ('.' if proposal.get('board') else ', cuadros de cargas ni diagramas unilineales.'),
            'La estructura muestra las vigas y losas que quedan sobre el corte de cada nivel; los muros se incluyen sólo si el modelo los marca como estructurales.',
            'Largos medidos sobre el eje, sin piezas de unión. Volúmenes geométricos, sin descontar encuentros.',
            'Borrador para revisión profesional. No acredita cumplimiento normativo.'],
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(files, key=lambda p: (p != 'especialidades.pdf', p)):
            z.writestr(path, files[path])
        z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    return out.getvalue()
