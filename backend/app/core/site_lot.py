"""The lot as people have it: corners from a survey, or the boundary lengths of a deed.

Lengths alone do not fix a shape. Three sides do; four sides and the area leave up
to two, and the architect picks; anything else needs the corners. What was assumed
is returned with the lot, never hidden.
"""
import math
import re

from shapely.geometry import LineString, Polygon

NUMBER = r'\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?'
LENGTH = re.compile(rf'({NUMBER})\s*(?:metros lineales|metros|mts?\b\.?|ml\b|m\b\.?)(?!\s*(?:cuadrad|2|²))')
SIDES = (('N', r'norte'), ('S', r'sur'), ('E', r'oriente|este'), ('O', r'poniente|oeste'))
WAYS = re.compile(r'\b(?:al |por el |lado |deslinde )?(nor[- ]?oriente|nor[- ]?este|nor[- ]?poniente|nor[- ]?oeste|sur[- ]?oriente|sur[- ]?este|sur[- ]?poniente|sur[- ]?oeste|norte|sur|oriente|este|poniente|oeste)\b')
STREET = re.compile(r'\b(calle|pasaje|avenida|av\.|camino|ruta|via publica|vereda|psje)\b')
AREA = re.compile(rf'(?:superficie|area|cabida)[^.;\n]{{0,60}}?({NUMBER})\s*(m2|m²|mts2|metros cuadrados|has?\b|hectareas?)')
RECTANGLE = re.compile(rf'(?:lote|terreno|sitio|predio)[^.;\n]{{0,40}}?({NUMBER})\s*(?:m|metros|mts)?\s*(?:x|por)\s*({NUMBER})\s*(?:m|metros|mts)?\b')
ACCENTS = str.maketrans('áéíóúüñÁÉÍÓÚÜÑ', 'aeiouunAEIOUUN')


def flat(text):
    """Lower case without accents, every character in its place."""
    return ''.join(c if len(c) == 1 else c[0] for c in (ch.lower() for ch in text.translate(ACCENTS)))


def number(text):
    if re.fullmatch(r'\d{1,3}(?:\.\d{3})+(?:,\d+)?', text):
        return float(text.replace('.', '').replace(',', '.'))
    return float(text.replace(',', '.'))


def corners(text):
    """Rows of x, y and sometimes level; None when the text is not a table of corners."""
    rows, best = [], []
    for line in [*text.splitlines(), 'fin de la tabla']:
        body = re.sub(r'^\s*(?:(?:vertice|punto|pto|v|p)?[\s.\-_]*[a-z]?\d{0,3}\s*[:)=\-])', ' ', flat(line)) if re.match(r'^\s*[a-z]', flat(line)) else line
        body = re.sub(r'^\s*(?:vertice|punto|pto|v|p)?[\s.\-_]*[a-z]?\d{0,3}[\s;|]+(?=-?\d)', ' ', flat(body)) if re.match(r'^\s*[a-z]', flat(body)) else body
        body = re.sub(r'\b[xyzne]\s*[:=]', ' ', flat(body))
        parts = [p for p in (re.split(r'[;\t|]+', body) if re.search(r'[;\t|]', body) else re.split(r',\s+|\s+', body.strip()) if not re.fullmatch(r'\s*-?\d+(?:\.\d+)?(?:,-?\d+(?:\.\d+)?){1,3}\s*', body) else body.split(',')) if p.strip()]
        parts = [re.sub(r'\s*m$', '', p.strip()) for p in parts]
        good = 2 <= len(parts) <= 4 and all(re.fullmatch(r'-?(?:' + NUMBER + ')', p) for p in parts)
        if good:
            rows.append([(-1 if p[0] == '-' else 1) * number(p.lstrip('-')) for p in parts])
        elif rows and (line.strip() or len(rows) >= 3):
            best, rows = max(best, rows, key=len), []
    if len(best) < 3 or len({len(r) for r in best}) != 1:
        return None
    wide = len(best[0])
    if wide == 4 or wide == 3 and [r[0] for r in best] == list(range(1, len(best) + 1)):
        best = [r[1:] for r in best]
    if best[0][:2] == best[-1][:2]:
        best.pop()
    return best if 3 <= len(best) <= 40 else None


def settle(points):
    """Counter-clockwise, near the origin. Returns the points and what was subtracted."""
    shape = Polygon([p[:2] for p in points])
    if not shape.is_valid or shape.area < 10:
        raise ValueError('Los vértices no forman un terreno cerrado. Revisa su orden.')
    if not shape.exterior.is_ccw:
        points = points[::-1]
    low = [min(p[i] for p in points) for i in (0, 1)]
    away = [math.floor(v) if max(abs(w) for w in low) > 5000 else 0 for v in low]
    return [[round(p[0] - away[0], 3), round(p[1] - away[1], 3), *[round(z, 3) for z in p[2:3]]] for p in points], away


def quadrilateral(south, east, north, west, area):
    """Convex shapes with these sides in this order and this area, scanning the diagonal."""
    def heron(a, b, c):
        s = (a + b + c) / 2
        return math.sqrt(max(0., s * (s - a) * (s - b) * (s - c)))
    low, high = max(abs(south - east), abs(north - west)), min(south + east, north + west)
    if low >= high:
        return [], 0
    size = lambda d: heron(south, east, d) + heron(north, west, d)
    steps = [low + (high - low) * i / 4000 for i in range(1, 4000)]
    values, peak = [size(d) for d in steps], max(map(size, steps))
    if area > peak:  # a deed rounds its lengths
        found = [steps[values.index(peak)]] if area <= peak * 1.02 else []
    else:
        found = []
        for d0, d1, v0, v1 in zip(steps, steps[1:], values, values[1:]):
            if (v0 - area) * (v1 - area) <= 0 and v0 != v1:
                found.append(d0 + (d1 - d0) * (area - v0) / (v1 - v0))
    out = []
    for d in found:
        # Diagonal from the south-west to the north-east corner.
        a = math.acos(max(-1, min(1, (south ** 2 + d ** 2 - east ** 2) / (2 * south * d))))
        b = math.acos(max(-1, min(1, (west ** 2 + d ** 2 - north ** 2) / (2 * west * d))))
        ring = [(0, 0), (south, 0), (d * math.cos(a), d * math.sin(a)), (west * math.cos(a + b), west * math.sin(a + b))]
        shape = Polygon(ring)
        if not shape.is_valid or shape.convex_hull.area > shape.area * 1.001:
            continue
        top = math.atan2(ring[2][1] - ring[3][1], ring[2][0] - ring[3][0]) / 2
        turn = lambda p: [round(p[0] * math.cos(top) + p[1] * math.sin(top), 3), round(-p[0] * math.sin(top) + p[1] * math.cos(top), 3)]
        ring = [turn(p) for p in ring]
        if all(max(math.dist(p, q) for p, q in zip(ring, other)) > .3 for other in out):
            out.append(ring)
    return out[:2], peak


def read(text):
    """What the text says about the lot, or None. {shapes, edges, area_m2, notes, exact}"""
    low = flat(text)
    found = AREA.search(low)
    area = None if not found else number(found[1]) * (1e4 if found[2].startswith('h') else 1)
    table = corners(text)
    if table:
        points, away = settle(table)
        notes = [f'Se restó {away[0]} al este y {away[1]} al norte para trabajar cerca del origen.'] if any(away) else []
        drawn = Polygon([p[:2] for p in points]).area
        if area and abs(drawn - area) > .01 * area:
            notes.append(f'Los vértices encierran {drawn:.1f} m² y el texto declara {area:.1f} m².'.replace('.', ','))
        return {'shapes': [points], 'edges': None, 'area_m2': area, 'notes': notes, 'exact': True, 'quote': ''}
    sides = {}
    marks = [m for m in WAYS.finditer(low)]
    for m, after in zip(marks, [*marks[1:], None]):
        clause = low[m.end():after.start() if after else min(len(low), m.end() + 260)]
        clause = re.split(r'\n\s*\n|superficie|\bcabida', clause)[0]
        lengths = [number(v) for v in LENGTH.findall(clause)]
        word = re.sub(r'[- ]', '', m[1])
        if lengths and word not in sides:
            sides[word] = {'lengths': lengths, 'street': bool(STREET.search(clause)), 'broken': 'quebrad' in clause or 'curv' in clause, 'quote': text[m.start():after.start() if after else m.end() + len(clause)].strip()[:200]}
    quote = ' '.join(s['quote'] for s in sides.values())[:600]
    if len(sides) >= 3:
        if any(len(s['lengths']) > 1 or s['broken'] for s in sides.values()) or len(sides) > 4:
            raise ValueError('Estos deslindes tienen quiebros o más de cuatro lados, y los largos solos no definen la forma. Pega los vértices o carga el plano del loteo o la topografía en DWG o DXF.')
        names = {w: n for n, words in SIDES for w in words.split('|')}
        cardinal = {names.get(w): s for w, s in sides.items()}
        row = lambda s: {'kind': 'calle' if s['street'] else 'vecino', 'width_m': None, 'setback_m': None}
        if len(sides) == 3:
            (a, b, c) = [s['lengths'][0] for s in sides.values()]
            if a + b <= c or b + c <= a or a + c <= b:
                raise ValueError('Con esos tres largos no se cierra un triángulo. Revisa los deslindes.')
            x = (a * a + c * c - b * b) / (2 * a)
            return {'shapes': [[[0., 0.], [round(a, 3), 0.], [round(x, 3), round(math.sqrt(c * c - x * x), 3)]]], 'edges': [row(s) for s in sides.values()], 'area_m2': area, 'notes': ['Triángulo armado con los tres largos; su orientación es aproximada.'], 'exact': True, 'quote': quote}
        if set(cardinal) != {'N', 'S', 'E', 'O'}:
            names = {'nororiente': 'N', 'noreste': 'N', 'suroriente': 'E', 'sureste': 'E', 'surponiente': 'S', 'suroeste': 'S', 'norponiente': 'O', 'noroeste': 'O'}
            cardinal = {names.get(w): s for w, s in sides.items()}
            if set(cardinal) != {'N', 'S', 'E', 'O'}:
                raise ValueError('No pude ordenar los deslindes. Escríbelos como Norte, Sur, Oriente y Poniente, o pega los vértices.')
        order = [cardinal[k] for k in 'SENO']
        s, e, n, w = [v['lengths'][0] for v in order]
        edges = [row(v) for v in order]
        if area:
            shapes, peak = quadrilateral(s, e, n, w, area)
            if not shapes:
                raise ValueError(f'Con esos largos no se llega a {area:.2f} m²: el máximo es {peak:.2f} m². Revisa los deslindes y la superficie.'.replace('.', ','))
            notes = ['Los cuatro largos y la superficie dejan dos formas posibles. Elige la que calza con el plano del loteo.'] if len(shapes) > 1 else []
            return {'shapes': shapes, 'edges': edges, 'area_m2': area, 'notes': notes + ['El norte es aproximado: los deslindes no traen ángulos.'], 'exact': len(shapes) == 1, 'quote': quote}
        if abs(s - n) <= .02 * s and abs(e - w) <= .02 * e:
            return {'shapes': [[[0., 0.], [s, 0.], [s, e], [0., e]]], 'edges': edges, 'area_m2': None, 'notes': ['Falta la superficie: se supuso un rectángulo.'], 'exact': False, 'quote': quote}
        raise ValueError('Falta la superficie del terreno: con los cuatro largos solos la forma queda abierta.')
    box = RECTANGLE.search(low)
    if box:
        a, b = number(box[1]), number(box[2])
        if a * b >= 10:
            street = {'kind': 'calle', 'width_m': None, 'setback_m': None}
            side = {'kind': 'vecino', 'width_m': None, 'setback_m': None}
            return {'shapes': [[[0., 0.], [a, 0.], [a, b], [0., b]]], 'edges': [street, side, dict(side), dict(side)], 'area_m2': None, 'notes': [f'Se supuso un rectángulo con {box[1]} m de frente a la calle.'], 'exact': False, 'quote': text[box.start():box.end()]}
    return None
