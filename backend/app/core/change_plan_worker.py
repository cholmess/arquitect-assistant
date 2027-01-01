"""Isolated process: two IFC versions in, one drawing per storey of what differs out.

Both versions are cut at the same height. What was there and is gone, what is
new and what stayed are separate shapes, in metres of the project.
"""
import base64
import json
import sys

import numpy as np

MAX_ELEMENTS = 3500
MAX_TRIANGLES = 500_000
MAX_LEVELS = 8
MAX_POINTS = 120_000
CUT = 1.2
SKIP = ('IfcOpeningElement', 'IfcVirtualElement', 'IfcGeographicElement', 'IfcReinforcingElement', 'IfcFeatureElementSubtraction')
# Cut and filled, as in a printed plan. Everything else is drawn as an outline.
SOLID = ('IfcWall', 'IfcColumn', 'IfcChimney', 'IfcPile')
OPENING = ('IfcDoor', 'IfcWindow', 'IfcCurtainWall', 'IfcPlate', 'IfcMember')
# Above or below the reader: told in the list, drawn only when they change.
HIDDEN = ('IfcSlab', 'IfcRoof', 'IfcCovering', 'IfcFooting', 'IfcBeam', 'IfcRailing')
# Pipes and wires have their own sheets; the fixtures of a bathroom belong to the plan.
FIXTURES = ('IfcSanitaryTerminal', 'IfcFlowTerminal')


class InputError(ValueError):
    """Message written for the person who uploaded the model."""


def read_meshes(f):
    import ifcopenshell.geom as geom
    items = [e for e in f.by_type('IfcElement') if e.Representation and not any(e.is_a().startswith(k) for k in SKIP)]
    if len(items) > MAX_ELEMENTS:
        raise InputError(f'El modelo tiene {len(items)} elementos; para dibujar los cambios el máximo es {MAX_ELEMENTS}.')
    settings = geom.settings()
    settings.set('use-world-coords', True)
    settings.set('convert-back-units', False)
    out, triangles = [], 0
    rooms = [s for s in f.by_type('IfcSpace') if s.Representation][:2000]
    iterator = geom.iterator(settings, f, 1, include=[*items, *rooms]) if items or rooms else None
    if iterator is not None and iterator.initialize():
        while True:
            shape = iterator.get()
            e = f.by_id(shape.id)
            v = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
            t = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
            triangles += len(t)
            if triangles > MAX_TRIANGLES:
                raise InputError('El modelo tiene demasiado detalle para dibujar sus cambios.')
            if len(v) and len(t) and np.isfinite(v).all() and np.abs(v).max() < 1e7:
                out.append({'step': e.id(), 'guid': e.GlobalId, 'type': e.is_a(), 'name': e.Name, 'label': getattr(e, 'LongName', None),
                            'service': e.is_a('IfcDistributionElement') and e.is_a() not in FIXTURES,
                            'v': v, 'f': t, 'low': float(v[:, 2].min()), 'high': float(v[:, 2].max())})
            if not iterator.next():
                break
    return out


def section(mesh, z):
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    from plan_geometry import cut_triangles
    lines, _ = cut_triangles(mesh['v'].tolist(), mesh['f'].tolist(), z)
    shape = None  # even-odd: an inner ring is a void
    for p in polygonize(unary_union([LineString(s) for s in lines])) if lines else ():
        shape = p if shape is None else shape.union(p)
    return shape


def seen_from_above(mesh):
    import shapely
    flat = mesh['v'][mesh['f']][:, :, :2]
    a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
    flat = flat[np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-8]
    return shapely.union_all(shapely.polygons(flat)) if len(flat) else None


def treads_of(mesh):
    """The steps of a stair: its level faces, one outline per height."""
    import shapely
    faces, steps = mesh['v'][mesh['f']], {}
    for face in faces:
        a, b = face[1] - face[0], face[2] - face[0]
        if np.ptp(face[:, 2]) < 1e-4 and a[0] * b[1] - a[1] * b[0] > 1e-8:
            steps.setdefault(round(float(face[0, 2]), 2), []).append(shapely.Polygon(face[:, :2]))
    return [shapely.union_all(s) for s in steps.values()] if 2 < len(steps) <= 60 else []


def group_of(kind):
    for name, kinds in (('muro', SOLID), ('vano', OPENING), ('oculto', HIDDEN)):
        if kind.startswith(kinds):
            return name
    return 'objeto'


def swings_of(f, meshes, level):
    """Leaf and arc of each door, by GlobalId."""
    from drawing_set_worker import door_swings
    turn = np.array([[1., 0.], [0., 1.], [0., 0.]])
    found = ((m['guid'], door_swings(f, [m], level['cut'], turn)) for m in meshes if m['type'].startswith('IfcDoor'))
    return {g: [[round(float(c), 3) for xy in line for c in xy[:2]] for line in lines] for g, lines in found if lines}


def shapes_of(meshes, level):
    """Shape of every element that belongs to this plan, by GlobalId."""
    out = {}
    for m in meshes:
        kind = 'recinto' if m['type'] == 'IfcSpace' else 'instalacion' if m['service'] else group_of(m['type'])
        if kind == 'oculto':
            # A slab belongs to the storey that stands on it; a roof, to the one below.
            if not level['z'] - .6 <= m['low'] < level['next'] - .6:
                continue
            shape = seen_from_above(m)
        elif m['low'] < level['cut'] < m['high']:
            shape = section(m, level['cut'])
            if kind in ('objeto', 'instalacion') or shape is None:
                shape = seen_from_above(m)
        elif kind in ('muro', 'recinto') or not level['z'] - .25 <= m['low'] < level['next'] - .25:
            continue
        else:
            shape = seen_from_above(m)
        if shape is not None and not shape.is_empty and shape.area > 1e-5:
            out[m['guid']] = {'kind': kind, 'shape': shape.buffer(0), 'name': m['name'], 'label': m['label'], 'slab': m['type'].startswith('IfcSlab'), 'wall': m['type'].startswith('IfcWall'), 'steps': treads_of(m) if m['type'].startswith('IfcStair') else []}
    return out


class Paths:
    def __init__(self):
        self.points = 0

    def __call__(self, shape, least=1e-4):
        """Rings of a shape as flat [x, y, x, y...] lists, without the last repeated point."""
        found = []
        for p in getattr(shape, 'geoms', [shape]):
            if p.geom_type != 'Polygon' or p.area < least:
                continue
            p = p.simplify(.001)
            for ring in (p.exterior, *p.interiors):
                flat = [round(float(c), 3) for xy in list(ring.coords)[:-1] for c in xy[:2]]
                self.points += len(flat) // 2
                found.append(flat)
        if self.points > MAX_POINTS:
            raise InputError('El modelo tiene demasiado detalle para dibujar sus cambios.')
        return found


def clean(shape, size=.004):
    """Without the hairlines left by comparing two shapes."""
    return shape.buffer(-size, join_style='mitre').buffer(size, join_style='mitre')


def levels_of(f, meshes):
    import ifcopenshell.util.unit as unit
    from drawing_set_worker import storeys
    return storeys(f, unit.calculate_unit_scale(f), meshes)[0]


def draw(before, after, touched):
    from shapely.ops import unary_union
    old, new = read_meshes(before), read_meshes(after)
    if not new:
        raise InputError('El motor no pudo leer la geometría del modelo.')
    levels = levels_of(after, new)
    for l in levels_of(before, old):  # a storey that was removed still shows what it lost
        if all(abs(l['z'] - o['z']) > .5 for o in levels):
            levels.append(l)
    levels.sort(key=lambda l: l['z'])
    top = max(m['high'] for m in [*old, *new]) + 1
    path, out = Paths(), []
    for i, level in enumerate(levels[:MAX_LEVELS]):
        level = {**level, 'cut': level['z'] + CUT, 'next': levels[i + 1]['z'] if i + 1 < len(levels) else top}
        a, b = shapes_of(old, level), shapes_of(new, level)
        kinds = {s['kind'] for s in (*a.values(), *b.values())}
        if 'muro' not in kinds or not kinds & {'vano', 'recinto'}:  # an attic has gables, not a plan
            continue
        def solids(side):
            found = [s['shape'] for s in side.values() if s['kind'] == 'muro']
            return unary_union([s.buffer(.0005, join_style='mitre') for s in found]).buffer(-.0005, join_style='mitre') if found else unary_union([])
        walls, was = solids(b), solids(a)
        gone, fresh = clean(was.difference(walls)), clean(walls.difference(was))
        same, lost, added, marks, rooms = [], [], [], [], []
        for guid in sorted(a.keys() | b.keys()):
            x, y = a.get(guid), b.get(guid)
            kind = (y or x)['kind']
            if kind == 'recinto':
                continue
            equal = x and y and x['shape'].symmetric_difference(y['shape']).area < 1e-4
            if kind != 'muro':
                if equal:
                    if kind not in ('oculto', 'instalacion'):
                        same.append({'kind': kind, 'rings': [*path(y['shape']), *(ring for step in y['steps'] for ring in path(step))]})
                else:
                    parts = (x and x['shape'], y and y['shape'])
                    if kind == 'vano' and x and y:  # a wider window keeps the part it already had
                        parts = (x['shape'].difference(y['shape']), y['shape'].difference(x['shape']))
                        same.append({'kind': kind, 'rings': path(y['shape'].intersection(x['shape']))})
                    for part, bag in zip(parts, (lost, added)):
                        if part is not None and not part.is_empty:
                            bag.append({'kind': kind, 'guid': guid, 'rings': path(part)})
            if not equal or guid in touched:
                # Where to point in the plan: the part that changed, or the whole element.
                part = clean(y['shape'].symmetric_difference(x['shape'])) if x and y and not equal else (y or x)['shape']
                box = (part if not part.is_empty else (y or x)['shape']).bounds
                marks.append({'guid': guid, 'box': [round(float(v), 3) for v in box]})
        arcs, past = swings_of(after, new, level), swings_of(before, old, level)
        swings = [{'guid': g, 'path': line, 'state': state} for side, other, state in ((arcs, past, 'new'), (past, arcs, 'gone')) for g, lines in sorted(side.items()) for line in lines if line not in other.get(g, [])]
        swings += [{'guid': g, 'path': line, 'state': 'same'} for g, lines in sorted(arcs.items()) for line in lines if line in past.get(g, [])]
        for guid, room in sorted(b.items()):
            if room['kind'] != 'recinto':
                continue
            at = room['shape'].representative_point()
            c = room['shape'].centroid
            at = c if room['shape'].contains(c) else at
            text = ' '.join(str(room['label'] or room['name'] or '').split())[:40]
            other = a.get(guid)
            previous = ' '.join(str(other['label'] or other['name'] or '').split())[:40] if other else ''
            rooms.append({'guid': guid, 'text': text, 'at': [round(at.x, 3), round(at.y, 3)], 'area_m2': round(room['shape'].area, 2),
                          **({'was': previous} if other and previous != text else {}),
                          **({'was_m2': round(other['shape'].area, 2)} if other and abs(other['shape'].area - room['shape'].area) > .05 else {})})
            if guid in touched and not any(m['guid'] == guid for m in marks):
                moved = clean(room['shape'].symmetric_difference(other['shape'])) if other else room['shape']
                marks.append({'guid': guid, 'box': [round(float(v), 3) for v in (room['shape'] if moved.is_empty else moved).bounds]})
        # A terrace: the slab that goes out of the walls.
        inside = unary_union([s['shape'] for s in (*a.values(), *b.values()) if s['wall']]).convex_hull.buffer(.05)
        for guid, s in sorted(b.items()):
            outside = s['shape'].difference(inside) if s['kind'] == 'oculto' and s['slab'] else None
            if outside is not None and outside.area > .5 and guid in a and a[guid]['shape'].symmetric_difference(s['shape']).area < 1e-4:
                same.append({'kind': 'objeto', 'rings': path(outside)})
        seen = unary_union([s['shape'] for s in (*a.values(), *b.values()) if s['kind'] not in ('oculto', 'instalacion')])
        out.append({'name': level['name'], 'z': level['z'], 'extent': [round(float(v), 3) for v in seen.bounds],
                    'walls': path(walls.intersection(was) if not was.is_empty else walls), 'walls_gone': path(gone), 'walls_new': path(fresh),
                    'same': same, 'gone': lost, 'new': added, 'rooms': rooms, 'marks': marks, 'swings': swings})
    if not out:
        raise InputError('Ningún piso tiene muros que dibujar.')
    return {'levels': out, 'cut_height_m': CUT}


def main():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (110, 110))
    resource.setrlimit(resource.RLIMIT_AS, (4 * 1024 ** 3, 4 * 1024 ** 3))
    sys.setrecursionlimit(20000)
    import model_merge
    try:
        job = json.loads(sys.stdin.buffer.read())
        before, after = (model_merge.read(base64.b64decode(job['models'][k])) for k in ('before', 'after'))
        answer = {'ok': True, 'result': draw(before.f, after.f, set(model_merge.changes(before, after)))}
    except (InputError, model_merge.InputError) as exc:
        answer = {'ok': False, 'error': str(exc)}
    except Exception:
        answer = {'ok': False, 'error': 'No se pudo dibujar este cambio.'}
    sys.stdout.write(json.dumps(answer, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
