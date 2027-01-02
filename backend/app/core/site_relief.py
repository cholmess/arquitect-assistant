"""The shape of the ground: points with a level, contour lines, slopes, and a rough estimate from public data."""
import io
import math
import urllib.error
import urllib.request

import numpy as np
import shapely
from shapely.geometry import Polygon

from app.core.site_geometry import MAX_POINTS, Ground, level_lines
TILES = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'  # public, some 30 m between real measurements in Chile
ZOOM, GRID = 14, 10.
EARTH = 'Las alturas vienen de un archivo de Google Earth o GPS: dan una idea del suelo, pero no reemplazan un levantamiento topográfico.'
DECLARED = 'El suelo es una pendiente pareja declarada: una topografía mostraría sus desniveles reales.'
ESTIMATED = 'Relieve estimado con datos públicos de elevación, con una medida cada 30 m aprox.: no reemplaza un levantamiento topográfico.'


def check(raw):
    """Points of the ground besides the corners of the lot."""
    number = lambda v: type(v) in (int, float) and math.isfinite(v) and abs(v) <= 1e7
    if not isinstance(raw, list) or len(raw) > MAX_POINTS or any(not isinstance(p, list) or len(p) != 3 or not all(map(number, p)) for p in raw):
        raise ValueError('Los puntos del relieve no son válidos. Vuelve a cargar la topografía.')
    return [[float(v) for v in p] for p in raw]


def grid(ring, step):
    """Points inside a shape, and the area each stands for."""
    shape = Polygon(ring)
    x0, y0, x1, y1 = shape.bounds
    xs, ys = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step))
    at = np.column_stack([xs.ravel(), ys.ravel()])
    return at[shapely.contains_xy(shape, at)]


def steepness(ground, at, reach=2.5):
    """Slope of the ground around each point, as a fraction."""
    east, north = np.array([reach, 0.]), np.array([0., reach])
    return np.hypot(ground.z(at + east) - ground.z(at - east), ground.z(at + north) - ground.z(at - north)) / (2 * reach)


def describe(points, levels, relief):
    """What is drawn and told about the ground of a lot."""
    shape = Polygon(points)
    ground = Ground(points, levels, relief=relief)
    at = grid(points, max(1., math.sqrt(shape.area / 1500)))
    z = np.concatenate([ground.z(at), levels])
    slope = steepness(ground, at[shapely.contains_xy(shape.buffer(-2.5), at)]) if shape.buffer(-2.5).area > 20 else np.zeros(1)
    if not len(slope):
        slope = np.zeros(1)
    return {'contours': level_lines(ground, shape, float(z.min()), float(z.max())), 'low_m': round(float(z.min()), 2), 'high_m': round(float(z.max()), 2),
            'slope_pct': round(100 * float(slope.mean()), 1), 'steep_pct': round(100 * float(np.percentile(slope, 95)), 1)}


TOLD = {'estimado': ESTIMATED, 'mapa': EARTH, 'declarado': DECLARED}
TOWARD = {'norte': 0, 'nororiente': 45, 'oriente': 90, 'suroriente': 135, 'sur': 180, 'surponiente': 225, 'poniente': 270, 'norponiente': 315}


def plane(points, slope_pct, toward, north_deg=None):
    """The corners of a lot on an even slope that goes down towards a side of the compass. Its lowest corner is level 0."""
    if type(slope_pct) not in (int, float) or not 0 <= slope_pct <= 100 or toward not in TOWARD:
        raise ValueError('Indica una pendiente entre 0 y 100 % y hacia dónde baja.')
    turn = math.radians(north_deg or 0)
    east, north = math.sin(math.radians(TOWARD[toward])), math.cos(math.radians(TOWARD[toward]))
    x, y = east * math.cos(turn) - north * math.sin(turn), east * math.sin(turn) + north * math.cos(turn)
    down = [p[0] * x + p[1] * y for p in points]
    return [[float(p[0]), float(p[1]), round((max(down) - d) * slope_pct / 100, 2)] for p, d in zip(points, down)]


# --- public data -------------------------------------------------------------

def geographic(east, north, zone):
    """Latitude and longitude of a UTM point of the southern hemisphere (WGS84)."""
    a, f, k0 = 6378137., 1 / 298.257223563, .9996
    e2 = f * (2 - f)
    ep, x, m = e2 / (1 - e2), east - 5e5, (north - 1e7) / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu) + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu) + 151 * e1 ** 3 / 96 * math.sin(6 * mu)
    c, t = ep * math.cos(p) ** 2, math.tan(p) ** 2
    n = a / math.sqrt(1 - e2 * math.sin(p) ** 2)
    r = a * (1 - e2) / (1 - e2 * math.sin(p) ** 2) ** 1.5
    d = x / (n * k0)
    lat = p - n * math.tan(p) / r * (d ** 2 / 2 - (5 + 3 * t + 10 * c - 4 * c ** 2 - 9 * ep) * d ** 4 / 24)
    lon = (d - (1 + 2 * t + c) * d ** 3 / 6 + (5 - 2 * c + 28 * t - 3 * c ** 2 + 8 * ep + 24 * t ** 2) * d ** 5 / 120) / math.cos(p)
    return math.degrees(lat), math.degrees(lon) + zone * 6 - 183


def tile(x, y):
    """One square of public heights, in metres."""
    from PIL import Image
    try:
        with urllib.request.urlopen(TILES.format(z=ZOOM, x=x, y=y), timeout=15) as answer:
            blob = answer.read(2_000_000)
        rgb = np.asarray(Image.open(io.BytesIO(blob)).convert('RGB'), float)
    except (OSError, urllib.error.URLError, ValueError) as exc:
        raise ValueError('No se pudo consultar los datos públicos de elevación desde este servidor. Carga una topografía o escribe la pendiente.') from exc
    return rgb[:, :, 0] * 256 + rgb[:, :, 1] + rgb[:, :, 2] / 256 - 32768


def estimate(points, latitude=None, longitude=None, zone=None, north_deg=None, fetch=tile, away=(0, 0)):
    """Levels for the corners of a lot and points around it, from its place on the map."""
    points = np.asarray([p[:2] for p in points], float)
    centre = (points.min(axis=0) + points.max(axis=0)) / 2
    if zone is not None:
        if not isinstance(away, (list, tuple)) or len(away) != 2 or any(type(v) not in (int, float) or not abs(v) <= 1e7 for v in away):
            away = (0, 0)
        place = centre + np.asarray(away, float)
        if zone not in (12, 18, 19) or not (1.5e5 < place[0] < 8.5e5 and 3.5e6 < place[1] < 8.2e6):
            raise ValueError('El terreno no está en coordenadas UTM de Chile. Indica su latitud y longitud.')
        latitude, longitude = geographic(*place, zone)
    elif type(latitude) not in (int, float) or type(longitude) not in (int, float) or not (-57 < latitude < -17 and -110 < longitude < -66):
        raise ValueError('Indica la latitud y la longitud del centro del terreno, dentro de Chile. Ej.: -33,0153, -71,5500.')
    x0, y0, x1, y1 = *(points.min(axis=0) - 2 * GRID), *(points.max(axis=0) + 2 * GRID)
    step = max(GRID, math.sqrt((x1 - x0) * (y1 - y0) / 200))
    xs, ys = np.meshgrid(np.arange(x0, x1 + step, step), np.arange(y0, y1 + step, step))
    at = np.concatenate([points, np.column_stack([xs.ravel(), ys.ravel()])])
    turn, rel = math.radians(north_deg or 0), at - centre  # the top of the drawing looks north unless told otherwise
    east, north = rel[:, 0] * math.cos(turn) + rel[:, 1] * math.sin(turn), -rel[:, 0] * math.sin(turn) + rel[:, 1] * math.cos(turn)
    lat = latitude + north / 110950
    lon = longitude + east / (111320 * math.cos(math.radians(latitude)))
    size = 256 * 2 ** ZOOM
    px = (lon + 180) / 360 * size - .5
    py = (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * size - .5
    squares, z = {}, np.zeros(len(at))
    for i, (u, v) in enumerate(zip(px, py)):
        a, b = math.floor(u), math.floor(v)
        for dx in (0, 1):
            for dy in (0, 1):
                key = ((a + dx) // 256, (b + dy) // 256)
                if key not in squares:
                    if len(squares) >= 9:
                        raise ValueError('El terreno es demasiado grande para esta estimación.')
                    squares[key] = fetch(*key)
                z[i] += squares[key][(b + dy) % 256, (a + dx) % 256] * (1 - abs(u - a - dx)) * (1 - abs(v - b - dy))
    if not np.isfinite(z).all() or z.min() < -50:
        raise ValueError('No hay datos públicos de elevación para ese lugar.')
    n = len(points)
    out = [[round(float(v), 2) for v in (*p, h)] for p, h in zip(at, z)]
    return {'lot': [[float(p[0]), float(p[1]), out[i][2]] for i, p in enumerate(points)], 'relief': out[n:][:MAX_POINTS]}
