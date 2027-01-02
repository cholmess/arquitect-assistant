"""A lot drawn in Google Earth: KML or KMZ in, its outline in metres, its place and the heights it may bring."""
import io
import math
import re
import zipfile
import zlib
from xml.etree import ElementTree

import numpy as np
import shapely
from shapely.geometry import Polygon

from app.core.site_geometry import Ground, thin

MAX_TEXT, MAX_POINTS = 16 * 1024 * 1024, 60000


def text_of(blob):
    if blob[:2] != b'PK':
        return blob
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            inner = next((i for i in z.infolist() if i.filename.lower().endswith('.kml')), None)
            if inner is None:
                raise ValueError('El KMZ no trae un archivo KML.')
            with z.open(inner) as f:
                out = f.read(MAX_TEXT + 1)
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError) as exc:
        raise ValueError('No se pudo abrir el KMZ. Expórtalo de nuevo como KML.') from exc
    if len(out) > MAX_TEXT:
        raise ValueError('El KMZ es demasiado grande. Exporta sólo el terreno.')
    return out


def coordinates(text):
    """[[longitude, latitude, altitude]] of a coordinates element."""
    out = []
    for word in (text or '').split():
        try:
            v = [float(p) for p in word.split(',')[:3] if p != '']
        except ValueError:
            continue
        if len(v) >= 2 and all(map(math.isfinite, v)) and abs(v[0]) <= 180 and abs(v[1]) <= 85:
            out.append([v[0], v[1], v[2] if len(v) > 2 else 0.])
    return out


def metres(points, latitude, longitude):
    """Degrees to metres around a place, good to millimetres at the size of a lot."""
    a, e2, p = 6378137., .00669437999014, math.radians(latitude)
    w = math.sqrt(1 - e2 * math.sin(p) ** 2)
    east, north = math.radians(1) * a / w * math.cos(p), math.radians(1) * a * (1 - e2) / w ** 3
    points = np.asarray(points, float)
    return np.column_stack([(points[:, 0] - longitude) * east, (points[:, 1] - latitude) * north, points[:, 2]])


def read(blob):
    source = text_of(blob)
    if re.search(rb'<!\s*(DOCTYPE|ENTITY)', source, re.I) or b'\x00' in source[:400]:
        raise ValueError('El archivo KML no es válido. Expórtalo de nuevo desde Google Earth.')
    try:
        root = ElementTree.fromstring(source)
    except (ElementTree.ParseError, ValueError, LookupError) as exc:
        raise ValueError('El archivo KML no es válido. Expórtalo de nuevo desde Google Earth.') from exc
    name = lambda e: e.tag.rsplit('}', 1)[-1] if isinstance(e.tag, str) else ''
    rings, heights = [], []
    for mark in (e for e in root.iter() if name(e) == 'Placemark'):
        title = next((c.text.strip() for c in mark if name(c) == 'name' and c.text and c.text.strip()), 'Sin nombre')[:80]
        for shape in (e for e in mark.iter() if name(e) in ('Polygon', 'LineString', 'Point')):
            over = any(name(c) == 'altitudeMode' and (c.text or '').strip().startswith('relative') for c in shape)
            kind = name(shape)
            if kind == 'Polygon':
                outer = next((e for e in shape.iter() if name(e) == 'outerBoundaryIs'), None)
                points = coordinates(next((e.text for e in outer.iter() if name(e) == 'coordinates'), '')) if outer is not None else []
            else:
                points = coordinates(next((e.text for e in shape.iter() if name(e) == 'coordinates'), ''))
            if not over:
                heights += [p for p in points if p[2]]  # Google Earth writes 0 in what is drawn on the ground
            if len(heights) > MAX_POINTS:
                raise ValueError('El archivo trae demasiados puntos. Exporta sólo el terreno.')
            if kind == 'Polygon' and len(points) > 3:
                rings.append((title, points))
            elif kind == 'LineString' and len(points) > 3:
                flat = metres(points, points[0][1], points[0][0])[:, :2]
                length = np.hypot(*np.diff(flat, axis=0).T).sum()
                if np.hypot(*(flat[-1] - flat[0])) < .1 * length:  # an outline drawn as a path, nearly closed
                    rings.append((title, points))
    found = []
    for title, points in rings:
        lon, lat = ((min(p[i] for p in points) + max(p[i] for p in points)) / 2 for i in (0, 1))
        shape = Polygon(metres(points, lat, lon)[:, :2]).buffer(0)
        if shape.geom_type != 'Polygon' or not 30 <= shape.area <= 1e6:
            continue
        tolerance, simple = .05, shape.simplify(.05)
        while len(simple.exterior.coords) > 41 and tolerance < 3:
            tolerance *= 1.5
            simple = shape.simplify(tolerance)
        if len(simple.exterior.coords) > 41:
            continue
        ring = np.array(simple.exterior.coords)[:-1]
        ring = ring if simple.exterior.is_ccw else ring[::-1]
        row = {'layer': title, 'area_m2': round(simple.area, 2), 'away': [0, 0], 'place': {'latitude': round(lat, 6), 'longitude': round(lon, 6)}, 'shape': simple}
        corners = None
        if len(heights) >= 3:
            near = metres(heights, lat, lon)
            near = near[shapely.contains_xy(simple.buffer(40), near[:, :2])]
            near = near[np.unique(np.round(near[:, :2], 2), axis=0, return_index=True)[1]] if len(near) else near
            if len(near) >= 3 and np.linalg.matrix_rank(near[:, :2] - near[0, :2], tol=1.) == 2:
                kept = thin(near)
                away = np.linalg.norm(kept[:, None, :2] - ring[None], axis=2)
                order = np.argsort(away, axis=0)[:4]
                weight = 1 / np.maximum(np.take_along_axis(away, order, axis=0), 1e-6)
                corners = (kept[order, 2] * weight).sum(axis=0) / weight.sum(axis=0)
                inside = shapely.contains_xy(shapely.MultiPoint(kept[:, :2]).convex_hull, ring)
                if inside.any():
                    corners = np.where(inside, Ground(kept[:3, :2], kept[:3, 2].tolist(), relief=kept.tolist()).z(ring), corners)
                row['relief'] = [[round(float(v), 3) for v in p] for p in kept]
        row['points'] = [[round(float(x), 3), round(float(y), 3), *([] if corners is None else [round(float(corners[i]), 2)])] for i, (x, y) in enumerate(ring)]
        found.append(row)
    if not found:
        raise ValueError('El archivo no trae un polígono del tamaño de un terreno. En Google Earth, dibuja el contorno con «Añadir polígono» y guárdalo como KML o KMZ.')
    found.sort(key=lambda r: -r.pop('shape').area)
    return {'lots': found[:6], 'unit': 'm', 'unit_assumed': False, 'levels': len(heights) if any('relief' in r for r in found[:6]) else 0, 'levels_written': False, 'notes': [], 'earth': True}
