"""Isolated process: one DWG or DXF in, the outlines that can be the lot and its levels out."""
import json
import math
import re
import sys
import tempfile
from pathlib import Path

from plan_source_worker import INSUNITS, InputError, open_drawing
from site_geometry import Ground, thin

FACTORS = {'mm': .001, 'cm': .01, 'm': 1., 'in': .0254, 'ft': .3048}
NAMES = re.compile(r'deslinde|predio|lote|terreno|propiedad|limite|poligono|sitio|parcela', re.I)
SPOTS = re.compile(r'cota|nivel|punto|topo|elev|curva', re.I)
LEVEL = re.compile(r'[+]?(-?\d{1,4}[.,]\d{1,3})(?: ?m)?')
MAX_FILE, MAX_ROWS = 16 * 1024 * 1024, 60000


def run(settings, blob):
    import numpy as np
    from shapely.geometry import LineString, MultiPoint, Point, Polygon
    from shapely.ops import polygonize
    import shapely
    with tempfile.TemporaryDirectory() as folder:
        doc, notes, unit = open_drawing(blob, Path(folder))
        unit = settings.get('unit') or unit
        rings, lines, levels, rising, written, count = [], {}, [], [], [], 0
        space = [e for e in doc.modelspace()]
        for e in space:
            if e.dxftype() == 'INSERT' and len(e.block() or ()) <= 2000 and e.dxf.insert.z == 0:
                try:
                    space += [v for v in e.virtual_entities() if v.dxftype() != 'INSERT']
                except Exception:
                    continue
            count += 1
            if count > MAX_ROWS:
                raise InputError('El plano tiene demasiados elementos. Deja sólo el terreno, sus calles y sus curvas de nivel.')
            kind, layer = e.dxftype(), e.dxf.layer
            if kind in ('LWPOLYLINE', 'POLYLINE'):
                if kind == 'LWPOLYLINE':
                    z = e.dxf.elevation
                    points = [(*p[:2], z) for p in e.get_points('xy')] if not e.has_arc else [(v.x, v.y, z) for v in e_path(e)]
                elif e.is_2d_polyline or e.is_3d_polyline:
                    points = [tuple(v.dxf.location) for v in e.vertices]
                else:
                    continue
                if any(p[2] for p in points):
                    rising.append(points)
                closed = e.closed if kind == 'LWPOLYLINE' else e.is_closed
                if len(points) >= 3 and (closed or math.dist(points[0][:2], points[-1][:2]) < 1e-6 * max(1, abs(points[0][0]))):
                    rings.append((layer, [p[:2] for p in points]))
                elif len(points) > 1:
                    lines.setdefault(layer, []).append([p[:2] for p in points])
            elif kind == 'LINE':
                a, b = e.dxf.start, e.dxf.end
                if a.z or b.z:
                    rising.append([tuple(a), tuple(b)])
                lines.setdefault(layer, []).append([(a.x, a.y), (b.x, b.y)])
            elif kind == 'POINT' and e.dxf.location.z:
                levels.append(tuple(e.dxf.location))
            elif kind == 'INSERT' and e.dxf.insert.z:
                levels.append(tuple(e.dxf.insert))
            elif kind == '3DFACE':
                levels += [tuple(v) for v in e.wcs_vertices() if v.z]
            elif kind == 'SPLINE' and any(v[2] for v in e.control_points):
                levels += [tuple(v) for v in e.flattening(.1, segments=4)]
            elif kind == 'TEXT' and SPOTS.search(layer) and (found := LEVEL.fullmatch(e.dxf.text.strip())):
                # Surveys often write the level next to a flat point.
                written.append((e.dxf.insert.x, e.dxf.insert.y, float(found[1].replace(',', '.'))))
    for layer, group in lines.items():
        if NAMES.search(layer) and len(group) <= 2000:
            snapped = shapely.node(shapely.multilinestrings([LineString([(round(x, 3), round(y, 3)) for x, y in g]) for g in group if len({(round(x, 3), round(y, 3)) for x, y in g}) > 1]))
            rings += [(layer, list(p.exterior.coords)[:-1]) for p in polygonize(snapped)]
    if not rings:
        raise InputError('El plano no tiene ninguna polilínea cerrada que pueda ser el terreno. Cierra la polilínea del deslinde y vuelve a cargarlo.')
    factor = FACTORS.get(unit)
    guess = factor is None
    if guess:  # no units in the file: the usual ones for a lot plan are metres
        unit, factor = 'm', 1.
    found = []
    for layer, ring in rings:
        shape = Polygon(ring).buffer(0)
        if shape.geom_type != 'Polygon' or not 30 <= shape.area * factor ** 2 <= 1e6:
            continue
        simple = shape.simplify(.02 / factor)
        tolerance = .02
        while len(simple.exterior.coords) > 41 and tolerance < 1:
            tolerance *= 1.5
            simple = shape.simplify(tolerance / factor)
        if len(simple.exterior.coords) > 41 or any(simple.symmetric_difference(o['shape']).area < .01 * simple.area for o in found):
            continue
        found.append({'layer': layer, 'shape': simple, 'named': bool(NAMES.search(layer))})
    if not found:
        raise InputError('Ninguna polilínea cerrada tiene el tamaño de un terreno. Revisa las unidades del plano.')
    found.sort(key=lambda o: (not o['named'], -o['shape'].area))
    for line in rising:  # a long straight stretch of a contour line counts all along
        levels += shapely.get_coordinates(LineString(line).segmentize(4 / factor), include_z=True).tolist() if len(line) > 1 else line
    told = len(levels) < 3 and len(written) >= 3
    if told:  # written levels are metres whatever the unit of the drawing
        levels = [(x, y, z / factor) for x, y, z in written]
    sample = np.array(levels, float) if len(levels) >= 3 else None
    out = []
    for o in found[:6]:
        ring = list(o['shape'].exterior.coords)[:-1]
        if not o['shape'].exterior.is_ccw:
            ring = ring[::-1]
        heights, relief = None, []
        if sample is not None:
            near = np.linalg.norm(sample[:, None, :2] - np.array(ring)[None], axis=2)
            if len(sample) <= 200000 and (near.min(axis=0) * factor < 15).all():
                order = np.argsort(near, axis=0)[:4]
                weight = 1 / np.maximum(np.take_along_axis(near, order, axis=0), 1e-6)
                heights = (sample[order, 2] * weight).sum(axis=0) / weight.sum(axis=0) * factor
                around = sample[shapely.contains_xy(o['shape'].buffer(15 / factor), sample[:, :2])] * factor
                if len(around) >= 3:
                    kept = thin(around)
                    surface = Ground(around[:3, :2], around[:3, 2].tolist(), relief=thin(around, 2000).tolist()) if np.linalg.matrix_rank(around[:, :2] - around[0, :2]) == 2 else None
                    if surface is not None:
                        corners = np.array(ring) * factor
                        inside = shapely.contains_xy(shapely.MultiPoint(around[:, :2]).convex_hull, corners)
                        heights = np.where(inside, surface.z(corners), heights)
                        relief = [[round(float(v), 3) for v in p] for p in kept]
        out.append({'layer': o['layer'][:80], 'area_m2': round(o['shape'].area * factor ** 2, 2),
                    'points': [[round(x * factor, 3), round(y * factor, 3), *([] if heights is None else [round(float(heights[i]), 2)])] for i, (x, y) in enumerate(ring)],
                    **({'relief': relief} if heights is not None and relief else {})})
    return {'lots': out, 'unit': unit, 'unit_assumed': guess, 'levels': 0 if sample is None else len(sample), 'levels_written': told, 'notes': notes}


def e_path(e):
    from ezdxf.path import make_path
    return make_path(e).flattening(.05)


if __name__ == '__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (50, 50))
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024 ** 3, 3 * 1024 ** 3))
    try:
        settings = json.loads(sys.stdin.buffer.readline(65536))
        result = run(settings, sys.stdin.buffer.read(MAX_FILE + 1))
    except InputError as exc:
        result = {'error': str(exc)}
    except Exception:
        result = {'error': 'No se pudo leer el terreno de este plano. Guárdalo como DXF 2010 con el deslinde en una polilínea cerrada.'}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
