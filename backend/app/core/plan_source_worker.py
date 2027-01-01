"""Isolated process: one 2D DWG or DXF in, proposed floors out.

DWG files are read by ezdwg (MIT) inside this process. Nothing leaves the
machine. Every length is returned in metres, with the evidence for the unit.
"""
import json
import math
import re
import statistics
import sys
import tempfile
from pathlib import Path

import numpy as np

MAX_FILE = 16 * 1024 * 1024
MAX_ENTITIES, MAX_SEGMENTS, MAX_BACKGROUND, MAX_FLOORS = 150_000, 250_000, 9_000, 8
UNITS = {'mm': .001, 'cm': .01, 'm': 1., 'in': .0254, 'ft': .3048}
DWG_UNITS = {'inches': 'in', 'feet': 'ft', 'millimeters': 'mm', 'centimeters': 'cm', 'meters': 'm'}
INSUNITS = {1: 'in', 2: 'ft', 4: 'mm', 5: 'cm', 6: 'm'}


class InputError(ValueError):
    """Message written for the person who uploaded the drawing."""


def open_drawing(blob, folder):
    import ezdxf
    from ezdxf import recover
    path, notes, units = folder / 'plano.dxf', [], None
    if re.match(rb'AC(1\d{3}|2\.\d\d)', blob[:6]):
        import ezdwg
        source = folder / 'plano.dwg'
        source.write_bytes(blob)
        try:
            units = DWG_UNITS.get(ezdwg.read(str(source)).units)
            done = ezdwg.to_dxf(str(source), str(path), dxf_version='R2010', explode_dimensions=False)
        except Exception as exc:
            raise InputError('No se pudo leer este DWG. Ábrelo en tu programa y guárdalo como DXF 2010 o DWG 2018.') from exc
        lost = {**done.unqueried_by_type}
        for kind, count in done.skipped_by_type.items():
            lost[kind] = lost.get(kind, 0) + count
        if lost:
            notes.append({'code': 'tipos_no_leidos', 'detail': {str(k): int(v) for k, v in lost.items()}})
    elif b'SECTION' in blob[:4096] or blob.startswith(b'AutoCAD Binary DXF'):
        path.write_bytes(blob)
    else:
        raise InputError('El archivo no es un DWG ni un DXF.')
    try:
        doc = ezdxf.readfile(path)
    except (ezdxf.DXFError, UnicodeError, ValueError):
        try:
            doc, _ = recover.readfile(path)
        except Exception as exc:
            raise InputError('El plano está dañado o incompleto. Ábrelo en tu programa y vuelve a guardarlo.') from exc
    return doc, notes, units if path.with_suffix('.dwg').exists() else INSUNITS.get(doc.units)


class Collector:
    """Model space as segments, arcs, texts and symbols, blocks opened."""
    def __init__(self, doc):
        self.doc, self.count, self.missing = doc, 0, set()
        self.segments, self.arcs, self.texts, self.dimensions, self.curves = {}, [], [], [], {}
        self.layers, self.contents = {}, {}
        self.hidden = {l.dxf.name.casefold() for l in doc.layers if l.is_off() or l.is_frozen()}
        for entity in doc.modelspace():
            self.add(entity, None, None, 0)

    def add(self, entity, parent, symbol, depth):
        self.count += 1
        if self.count > MAX_ENTITIES:
            raise InputError('El plano tiene demasiados elementos. Deja sólo las plantas de arquitectura y vuelve a cargarlo.')
        kind = entity.dxftype()
        layer = str(entity.dxf.get('layer', '0'))
        if layer == '0' and parent:
            layer = parent
        if layer.casefold() in self.hidden or entity.dxf.get('invisible', 0):
            return
        self.layers[layer] = self.layers.get(layer, 0) + 1
        try:
            if kind == 'INSERT':
                self.insert(entity, layer, symbol, depth)
            elif kind == 'DIMENSION':
                self.dimension(entity)
            elif kind in ('TEXT', 'ATTRIB', 'MTEXT'):
                value = entity.plain_text()
                at = entity.dxf.insert if kind == 'MTEXT' else entity.get_placement()[1]
                height = float(entity.dxf.get('char_height' if kind == 'MTEXT' else 'height', 1) or 1)
                if kind == 'MTEXT':  # its point is a corner of the box: use the middle
                    lines = value.splitlines() or ['']
                    width, tall = max(len(l) for l in lines) * height * .8, len(lines) * height * 1.6
                    corner = int(entity.dxf.get('attachment_point', 1)) - 1
                    turn = math.radians(float(entity.get_rotation()))
                    dx, dy = (.5 - corner % 3 / 2) * width, (corner // 3 / 2 - .5) * tall
                    at = (at[0] + dx * math.cos(turn) - dy * math.sin(turn), at[1] + dx * math.sin(turn) + dy * math.cos(turn))
                else:
                    if entity.dxf.get('halign', 0) == 0:
                        turn = math.radians(float(entity.dxf.get('rotation', 0)))
                        half = len(value) * height * .4
                        at = (at[0] + half * math.cos(turn), at[1] + half * math.sin(turn))
                if value.strip():
                    self.texts.append({'value': value.strip()[:200], 'at': [float(at[0]), float(at[1])], 'height': height, 'layer': layer})
            elif kind in ('LINE', 'LWPOLYLINE', 'POLYLINE', 'ARC', 'CIRCLE', 'ELLIPSE', 'SPLINE', 'SOLID', 'TRACE', '3DFACE', 'MLINE'):
                self.graphic(entity, kind, layer, symbol, depth)
        except (InputError, RecursionError):
            raise
        except Exception:
            self.missing.add(kind)

    def insert(self, entity, layer, symbol, depth):
        name = str(entity.dxf.name)
        block = self.doc.blocks.get(name)
        if block is None or depth >= 8:
            self.missing.add('INSERT')
            return
        if block.block.is_xref or block.block.is_xref_overlay:
            self.missing.add('XREF ' + name[:60])
            return
        content = symbol is None and self.is_content(block)
        items = entity.multi_insert() if entity.mcount > 1 else [entity]
        for item in items:
            # A floor drawn as one block is content, not a symbol.
            own = symbol
            if own is None and not content:
                own = ('bloque', name, layer, self.count)
            for child in item.virtual_entities():
                self.add(child, layer, own, depth + 1)
            for attribute in item.attribs:
                self.add(attribute, layer, own, depth + 1)

    def is_content(self, block):
        """Whether a block holds a drawing: walls, or many parts with symbols."""
        import plan_trace as trace
        key = block.name
        if key not in self.contents:
            walls = sum(trace.role_of(str(e.dxf.get('layer', '0'))) == 'muros' for e in block)
            nested = any(e.dxftype() == 'INSERT' for e in block)
            self.contents[key] = walls >= 8 or trace.role_of(key) is None and (len(block) >= 200 or nested and len(block) >= 20)
        return self.contents[key]

    def dimension(self, entity):
        if entity.dimtype not in (0, 1) or len(self.dimensions) >= 2000:
            return
        measured = float(entity.get_measurement())
        shown = str(entity.dxf.get('text', '') or '')
        factor = float(entity.override().get('dimlfac', 1) or 1)
        written = re.search(r'\d+(?:[.,]\d+)?', shown.replace('<>', ''))
        value = float(written.group().replace(',', '.')) if written else measured * factor
        if measured > 0 and value > 0:
            self.dimensions.append({'drawn': measured, 'shown': value, 'at': [float(v) for v in entity.dxf.defpoint][:2]})

    def graphic(self, entity, kind, layer, symbol, depth):
        if kind in ('LWPOLYLINE', 'POLYLINE', 'MLINE') and (kind == 'MLINE' or entity.has_arc):
            for child in entity.virtual_entities():
                self.add(child, layer, symbol, depth + 1)
            return
        if kind == 'LINE':
            points = [entity.dxf.start, entity.dxf.end]
        elif kind == 'LWPOLYLINE':
            points = list(entity.vertices_in_wcs())
            points += points[:1] if entity.closed else []
        elif kind == 'POLYLINE':
            points = [v.dxf.location for v in entity.vertices] if entity.is_3d_polyline else list(entity.points_in_wcs())
            points += points[:1] if entity.is_closed else []
        elif kind in ('SOLID', 'TRACE', '3DFACE'):
            points = list(entity.wcs_vertices(close=True))
        else:
            points = list(entity.flattening(self.sagitta(entity, kind)))
            if kind == 'ARC':
                a, b = float(entity.dxf.start_angle), float(entity.dxf.end_angle)
                middle = points[len(points) // 2]
                centre = entity.ocs().to_wcs(entity.dxf.center)
                self.arcs.append({'c': [centre[0], centre[1]], 'r': float(entity.dxf.radius), 'sweep': (b - a) % 360 or 360., 'mid': [middle[0], middle[1]], 'layer': layer, 'symbol': symbol})
        flat = [(float(p[0]), float(p[1])) for p in points]
        if any(not math.isfinite(v) or abs(v) > 1e9 for p in flat for v in p):
            return
        target = self.curves if kind in ('ARC', 'CIRCLE', 'ELLIPSE', 'SPLINE') else self.segments
        rows = target.setdefault((layer, symbol), [])
        rows += [(*p, *q) for p, q in zip(flat, flat[1:]) if p != q]
        self.count += len(flat) // 4
        if self.count > MAX_SEGMENTS:
            raise InputError('El plano tiene demasiadas líneas. Deja sólo las plantas de arquitectura y vuelve a cargarlo.')

    @staticmethod
    def sagitta(entity, kind):
        if kind in ('ARC', 'CIRCLE'):
            return max(float(entity.dxf.radius) * .01, 1e-6)
        if kind == 'ELLIPSE':
            return max(entity.dxf.major_axis.magnitude * .01, 1e-6)
        return .01


def choose_unit(drawing, faces, declared, requested):
    import plan_trace as trace
    # A sample is enough to tell centimetres from millimetres.
    sample = faces[:: max(1, len(faces) // 4000)] if len(faces) > 6000 else faces
    scores = {u: round(trace.unit_score(sample, drawing.arcs, f), 3) for u, f in UNITS.items()}
    votes = {}
    for d in drawing.dimensions:  # dimensions are read by people: metres, or the drawing's own unit
        for unit, factor in UNITS.items():
            if abs(d['shown'] - d['drawn'] * factor) <= max(.006, .004 * d['shown']) and factor != 1.:
                votes[unit] = votes.get(unit, 0) + 1
    best = max(UNITS, key=lambda u: (scores[u] + (.5 if votes.get(u, 0) >= 3 else 0) + (.15 if u == declared else 0), u == 'cm'))
    unit = requested or best
    rows = []
    for d in sorted(drawing.dimensions, key=lambda d: -d['drawn'])[:3]:
        rows.append({'shown': round(d['shown'], 4), 'measures_m': round(d['drawn'] * UNITS[unit], 3)})
    return unit, {'declared': declared, 'suggested': best, 'agrees': declared in (None, best), 'dimensions': rows, 'clear': scores[best] > .45}


def assign_roles(drawing, requested):
    """Role of each layer: chosen by the person, by its name, or by its geometry."""
    import plan_trace as trace
    roles = {}
    for name in drawing.layers:
        role = trace.role_of(name)
        roles[name] = {'role': role or 'fondo', 'by': 'nombre' if role else 'sin reconocer'}
    if not any(r['role'] == 'muros' for r in roles.values()):
        best = None
        for name, row in roles.items():
            if row['role'] != 'fondo':
                continue
            lines = [s for (layer, symbol), rows in drawing.segments.items() if layer == name for s in rows]
            if len(lines) < 8:
                continue
            score = max(trace.unit_score(lines[:4000], [], f) for f in UNITS.values()) * math.log(len(lines))
            if best is None or score > best[0]:
                best = (score, name)
        if best and best[0] > .5:
            roles[best[1]] = {'role': 'muros', 'by': 'geometría'}
    for name, role in requested.items():
        if name in roles:
            roles[name] = {'role': role, 'by': 'elegida'}
    return roles


def run(config, blob):
    import plan_trace as trace
    import shapely
    from shapely.affinity import translate
    from shapely.geometry import MultiLineString, Point, box
    from shapely.ops import unary_union
    with tempfile.TemporaryDirectory() as folder:
        doc, notes, declared = open_drawing(blob, Path(folder))
        drawing = Collector(doc)
    if not drawing.segments:
        raise InputError('El plano no tiene líneas en el espacio modelo.')
    roles = assign_roles(drawing, config['layers'])
    role = lambda layer: roles.get(layer, {'role': 'fondo'})['role']

    faces, unnamed, loose, blocks, treads = [], [], [], {}, {True: [], False: []}
    background = []
    for source, curved in ((drawing.segments, False), (drawing.curves, True)):
        for (layer, symbol), rows in source.items():
            kind = role(layer)
            if kind == 'ignorar':
                continue
            named = trace.role_of(symbol[1]) if symbol else None
            if symbol and (named in ('puertas', 'ventanas') or kind in ('puertas', 'ventanas')) and named != 'fondo':
                blocks.setdefault(symbol, {'kind': 'window' if (named or kind) == 'ventanas' else 'door', 'rows': [], 'arcs': []})['rows'] += rows
            elif kind in ('puertas', 'ventanas'):
                loose += [{'kind': 'window' if kind == 'ventanas' else 'door', 'row': r, 'arcs': []} for r in rows] if not curved else []
            elif kind == 'muros' and not curved:
                faces += rows
                continue  # wall faces are shown by the walls themselves and by the background below
            elif kind in ('escaleras', 'fondo') and not curved and not (named == 'fondo'):
                treads[kind == 'escaleras'] += rows
            if not curved and roles.get(layer, {}).get('by') == 'sin reconocer' and named is None:
                unnamed += rows
            background += rows
    curved_walls = sum(len(rows) > 0 for (layer, _), rows in drawing.curves.items() if role(layer) == 'muros')
    unit, evidence = choose_unit(drawing, faces, declared, config['unit'])
    f = UNITS[unit]
    scaled = lambda rows: np.asarray(rows, dtype=float).reshape(-1, 4) * f

    if not faces:
        return {'unit': unit, 'unit_evidence': evidence, 'layers': [{'name': n, 'count': drawing.layers[n], **r} for n, r in sorted(roles.items())], 'floors': [], 'notes': [*notes, {'code': 'sin_muros'}]}
    # Block symbols that are far larger than a door are whole drawings.
    symbols, inserted = [], {}
    arcs = [{**a, 'c': [v * f for v in a['c']], 'mid': [v * f for v in a['mid']], 'r': a['r'] * f} for a in drawing.arcs if role(a['layer']) not in ('ignorar', 'muros')]
    for key, item in blocks.items():
        shape = MultiLineString([[r[:2], r[2:]] for r in scaled(item['rows']).tolist()])
        x0, y0, x1, y1 = shape.bounds
        if max(x1 - x0, y1 - y0) <= 9:
            inserted[key] = {'kind': item['kind'], 'shape': shape, 'arcs': [a for a in arcs if a['symbol'] == key]}
        else:
            loose += [{'kind': item['kind'], 'row': r, 'arcs': []} for r in item['rows']]
    symbols += inserted.values()
    pieces = [{'kind': p['kind'], 'shape': shapely.linestrings(np.asarray(p['row'], dtype=float).reshape(2, 2) * f), 'arcs': []} for p in loose]
    for arc in arcs:
        if arc['symbol'] in inserted:
            continue
        # A quarter circle the size of a leaf is a door, whatever its layer is called.
        if role(arc['layer']) == 'puertas' or 60 <= arc['sweep'] <= 120 and .55 <= arc['r'] <= 1.3 and trace.role_of(arc['layer']) != 'fondo':
            c, m = np.array(arc['c']), np.array(arc['mid'])
            pieces.append({'kind': 'door', 'shape': shapely.linestrings([c, m]), 'arcs': [arc]})
    for kind in ('door', 'window'):
        symbols += trace.clusters([p for p in pieces if p['kind'] == kind])

    among = trace.flights(scaled(faces).tolist())
    walls, openings, gaps = trace.trace(trace.without_treads(scaled(faces).tolist(), among), symbols, scaled(unnamed).tolist())
    if not walls:
        raise InputError('No se reconocieron muros: no hay pares de líneas paralelas a distancia de muro. Revisa la unidad y la capa de muros.')
    texts = [{**t, 'at': [v * f for v in t['at']], 'height': t['height'] * f} for t in drawing.texts if role(t['layer']) != 'ignorar' or trace.floor_rank(t['value']) is not None]

    # Each separate group of walls is one drawing: a floor, or a section.
    bodies = [trace.wall_union([w]) for w in walls]
    joined = unary_union([b.buffer(1.25) for b in bodies])
    groups = [g for g in getattr(joined, 'geoms', [joined])]
    # Detached rooms or piers stay with the drawing that surrounds them.
    groups.sort(key=lambda g: -box(*g.bounds).area)
    frames = []
    for g in groups:
        host = next((x for x in frames if box(*x).intersection(box(*g.bounds)).area > .5 * box(*g.bounds).area), None)
        if host is None:
            frames.append(g.bounds)
    lines = scaled(background)
    everything = np.concatenate([lines, scaled(faces)])
    steps = {k: trace.flights(scaled(v).tolist()) for k, v in treads.items()}
    steps[False] += among
    floors, dropped = [], 0
    for frame in frames:
        area = box(*frame)
        mine = [i for i, b in enumerate(bodies) if area.contains(b.representative_point())]
        length = sum(math.dist(walls[i]['a'], walls[i]['b']) for i in mine)
        if len(mine) < 4 or length < 8:
            dropped += len(mine)
            continue
        renumber = {old: new for new, old in enumerate(mine)}
        own = [walls[i] for i in mine]
        near = area.buffer(6, join_style='mitre')
        captions = [t for t in texts if near.contains(Point(t['at']))]
        titles = sorted(((area.distance(Point(t['at'])), t['value']) for t in captions if trace.floor_rank(t['value']) is not None or trace.NOT_A_PLAN.search(trace.plain(t['value']))), key=lambda r: r[0])
        title = ' '.join(titles[0][1].split())[:60] if titles else ''
        excluded = bool(title and trace.NOT_A_PLAN.search(trace.plain(title)))
        spaces = trace.rooms(own)
        labels, nameless = trace.name_rooms(spaces, captions)
        inside = lambda s: area.contains(Point(s['a'])) and area.contains(Point(s['b']))
        stairs = [s for s in steps[True] if inside(s)] or [s for s in steps[False] if inside(s) and s['width'] >= .75]
        stairs, known = trace.order_flights(stairs, captions)
        view = near if not frames[1:] else area.buffer(1.5, join_style='mitre')
        x0, y0, x1, y1 = view.bounds
        seen = everything[(everything[:, [0, 2]].max(axis=1) >= x0) & (everything[:, [0, 2]].min(axis=1) <= x1) & (everything[:, [1, 3]].max(axis=1) >= y0) & (everything[:, [1, 3]].min(axis=1) <= y1)]
        floors.append({'title': title, 'rank': trace.floor_rank(title) if title else None, 'use': not excluded, 'frame': list(frame), 'walls': own,
                       'openings': [{**o, 'wall': renumber[o['wall']]} for o in openings if o['wall'] in renumber],
                       'gaps': [g for g in gaps if area.contains(Point(g['a']))], 'stairs': stairs, 'stairs_known': known,
                       'labels': labels, 'unnamed': nameless, 'room_count': len(spaces), 'lines': seen, 'lines_cut': len(seen) > MAX_BACKGROUND})
    if not floors:
        raise InputError('Se encontraron pocos muros para formar una planta. Revisa la unidad y qué capa contiene los muros.')
    floors.sort(key=lambda p: (not p['use'], p['rank'] if p['rank'] is not None else 50, -p['frame'][3] if p['rank'] is None else 0, p['frame'][0]))
    if len(floors) > MAX_FLOORS:
        notes.append({'code': 'demasiadas_plantas', 'detail': len(floors)})
        floors = floors[:MAX_FLOORS]

    base, out = None, []
    for n, floor in enumerate(floors):
        solid = trace.wall_union(floor['walls'])
        corner, match = (-solid.bounds[0], -solid.bounds[1]), 1.
        if base is None:
            base = translate(solid, *corner)
        elif floor['use']:
            corner, match = trace.align(base, solid)
        move = lambda p: [round(float(p[0]) + corner[0], 4), round(float(p[1]) + corner[1], 4)]
        rows = floor.pop('lines')
        size = np.hypot(rows[:, 2] - rows[:, 0], rows[:, 3] - rows[:, 1])
        rows = rows[np.sort(np.argsort(-size, kind='stable')[:MAX_BACKGROUND])] + np.array([*corner, *corner])
        x0, y0, x1, y1 = solid.bounds
        doors = [o['width'] for o in floor['openings'] if o['kind'] == 'door']
        name = floor['title'] if trace.floor_rank(floor['title']) is not None else ''
        out.append({'name': re.sub(r'(?i)^\s*planta\s+(de\s+)?(?=\S)', '', name).capitalize()[:40] or f'Piso {n + 1}', 'title': floor['title'], 'use': floor['use'], 'size_m': [round(x1 - x0, 3), round(y1 - y0, 3)], 'fit': round(match, 3),
                    'walls': [{'a': move(w['a']), 'b': move(w['b']), 't': w['t']} for w in floor['walls']],
                    'openings': [{k: v for k, v in {**o, 'p': move(o['p'])}.items()} for o in floor['openings']],
                    'gaps': [{'a': move(g['a']), 'b': move(g['b']), 't': g['t']} for g in floor['gaps']],
                    'stairs': [{**s, 'a': move(s['a']), 'b': move(s['b'])} for s in floor['stairs']], 'stairs_known': floor['stairs_known'],
                    'labels': [{**l, 'at': move(l['at'])} for l in floor['labels']], 'unnamed': [move(p) for p in floor['unnamed']], 'room_count': floor['room_count'],
                    'door_width_m': round(statistics.median(doors), 3) if doors else None,
                    'background': [int(round(v * 1000)) for v in rows.reshape(-1)], 'background_cut': floor['lines_cut']})
    # A floor shows the stair only up to its cut; the floor above shows it whole.
    used = [f for f in out if f['use']]
    reach = lambda f: sum(math.dist(s['a'], s['b']) for s in f['stairs'])
    for lower, upper in zip(used, used[1:]):
        if reach(upper) > reach(lower) + .1:
            lower['stairs'], lower['stairs_known'] = upper['stairs'], upper['stairs_known']
    if used:
        used[-1]['stairs'], used[-1]['stairs_known'] = [], False
    if curved_walls:
        notes.append({'code': 'muros_curvos'})
    if dropped:
        notes.append({'code': 'muros_sueltos', 'detail': dropped})
    if drawing.missing:
        notes.append({'code': 'elementos_no_leidos', 'detail': sorted(drawing.missing)[:12]})
    return {'unit': unit, 'unit_evidence': evidence, 'layers': [{'name': n, 'count': drawing.layers.get(n, 0), **r} for n, r in sorted(roles.items())], 'floors': out, 'notes': notes}


if __name__ == '__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (80, 80))
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024 ** 3, 3 * 1024 ** 3))
    try:
        settings = json.loads(sys.stdin.buffer.readline(65536))
        result = run(settings, sys.stdin.buffer.read(MAX_FILE + 1))
    except InputError as exc:
        result = {'error': str(exc)}
    except Exception:
        result = {'error': 'No se pudo leer este plano. Ábrelo en tu programa y guárdalo como DXF 2010.'}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
