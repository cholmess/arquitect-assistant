"""Isolated process: one IFC in, its structure and installations out, level by level.

Everything returned was modelled: pipe axes, sections and lengths are measured on
the element's own geometry, and a specialty is assigned only from the declared
system or from a class that has a single reading. Nothing is routed, sized or
completed. Coordinates are metres in the building's own axes.
"""
import json
import math
import re
import sys
import unicodedata

import numpy as np
from drawing_set_worker import (EXCLUDED, InputError, OPENINGS, door_swings, dominant_angle, is_type, plan_statements, storeys, true_north, views_basis,
                                wall_polygons)
from plan_geometry import cut_triangles, room_polygon

MAX_ELEMENTS = 8000
MAX_TRIANGLES = 1_000_000
MAX_LEVELS = 8
MAX_ITEMS = 6000
# Declared system type -> service.
SYSTEMS = {
    'DOMESTICCOLDWATER': 'agua_fria', 'DOMESTICHOTWATER': 'agua_caliente', 'WATERSUPPLY': 'agua',
    'SEWAGE': 'alcantarillado', 'WASTEWATER': 'alcantarillado', 'DRAINAGE': 'alcantarillado', 'VENT': 'ventilacion_sanitaria',
    'RAINWATER': 'aguas_lluvias', 'STORMWATER': 'aguas_lluvias', 'GAS': 'gas', 'FUEL': 'combustible', 'OIL': 'combustible',
    'ELECTRICAL': 'electricidad', 'LIGHTING': 'electricidad', 'POWERGENERATION': 'electricidad', 'EARTHING': 'electricidad', 'LIGHTNINGPROTECTION': 'electricidad',
    'AIRCONDITIONING': 'climatizacion', 'VENTILATION': 'ventilacion', 'EXHAUST': 'ventilacion', 'HEATING': 'calefaccion', 'CHILLEDWATER': 'climatizacion',
    'CONDENSERWATER': 'climatizacion', 'REFRIGERATION': 'climatizacion', 'FIREPROTECTION': 'incendio',
    'DATA': 'corrientes_debiles', 'COMMUNICATION': 'corrientes_debiles', 'TELEPHONE': 'corrientes_debiles', 'TV': 'corrientes_debiles',
    'SIGNAL': 'corrientes_debiles', 'SECURITY': 'corrientes_debiles', 'AUDIOVISUAL': 'corrientes_debiles', 'ELECTROACOUSTIC': 'corrientes_debiles',
}
# System names as exporters write them, most specific first; accents removed.
NAMES = [(re.compile(pattern), service) for pattern, service in (
    (r'incendio|\bfire\b|sprinkler|red (humeda|seca)', 'incendio'),
    (r'calefaccion|heating|hydronic|hidronic|radiador', 'calefaccion'),
    (r'refrigera|climatiza|aire acondicionado|air condition|\bhvac\b|chilled', 'climatizacion'),
    (r'agua caliente|hot water|\bacs\b', 'agua_caliente'),
    (r'agua fria|cold water', 'agua_fria'),
    (r'agua potable|potable water', 'agua'),
    (r'ventilacion (sanitaria|de alcantarillado)|^vent\b', 'ventilacion_sanitaria'),
    (r'aguas? lluvias?|pluvial|storm|rain ?water', 'aguas_lluvias'),
    (r'alcantarillad|sanitari[oa]|sanitary|saneamiento|sewage|sewer|waste ?water|residual|servidas|desague|drainage', 'alcantarillado'),
    (r'(supply|return|exhaust|outside) air|aire de |ventilacion|ventilation|extraccion', 'ventilacion'),
    (r'\bgas\b', 'gas'),
    (r'corrientes debiles|\bdatos\b|\bdata\b|telecom|comunicacion|telefon|citofon|cctv|seguridad', 'corrientes_debiles'),
    (r'electric|alumbrado|enchufe|iluminacion|lighting|\bpower\b', 'electricidad'))]
# Classes with a single reading; pipes, valves, tanks and heaters have several.
CLASSES = {
    'electricidad': ('IfcOutlet', 'IfcLightFixture', 'IfcLamp', 'IfcSwitchingDevice', 'IfcElectricDistributionBoard', 'IfcElectricDistributionPoint', 'IfcProtectiveDevice',
                     'IfcJunctionBox', 'IfcCableSegment', 'IfcCableFitting', 'IfcCableCarrierSegment', 'IfcCableCarrierFitting', 'IfcElectricGenerator', 'IfcTransformer',
                     'IfcElectricFlowStorageDevice', 'IfcElectricTimeControl'),
    'climatizacion': ('IfcUnitaryEquipment', 'IfcChiller', 'IfcCoil', 'IfcCondenser', 'IfcEvaporator', 'IfcEvaporativeCooler', 'IfcCoolingTower', 'IfcCooledBeam', 'IfcHumidifier'),
    'ventilacion': ('IfcDuctSegment', 'IfcDuctFitting', 'IfcDuctSilencer', 'IfcAirTerminal', 'IfcAirTerminalBox', 'IfcDamper', 'IfcFan', 'IfcAirToAirHeatRecovery'),
    'calefaccion': ('IfcSpaceHeater',), 'incendio': ('IfcFireSuppressionTerminal',),
    'corrientes_debiles': ('IfcCommunicationsAppliance', 'IfcAudioVisualAppliance', 'IfcAlarm'),
    'alcantarillado': ('IfcWasteTerminal', 'IfcInterceptor'),
}
CLASSES = {name: service for service, names in CLASSES.items() for name in names}
PREDEFINED = {('IfcFlowMeter', 'GASMETER'): 'gas', ('IfcFlowMeter', 'WATERMETER'): 'agua', ('IfcFlowMeter', 'ENERGYMETER'): 'electricidad', ('IfcSolarDevice', 'SOLARPANEL'): 'electricidad',
              **{('IfcOutlet', kind): 'corrientes_debiles' for kind in ('AUDIOVISUALOUTLET', 'COMMUNICATIONSOUTLET', 'DATAOUTLET', 'TELEPHONEOUTLET')}}
SYSTEM_PROPERTIES = ('systemclassification', 'systemtype', 'clasificaciondesistema', 'clasificaciondelsistema', 'tipodesistema')
ON_WALL = ('IfcOutlet', 'IfcSwitchingDevice', 'IfcElectricDistributionBoard', 'IfcElectricDistributionPoint')
RUNS = ('IfcPipeSegment', 'IfcDuctSegment', 'IfcCableSegment', 'IfcCableCarrierSegment', 'IfcFlowSegment')
FITTINGS = ('IfcPipeFitting', 'IfcDuctFitting', 'IfcCableFitting', 'IfcCableCarrierFitting', 'IfcFlowFitting')
FRAME_MEMBERS = {'BRACE', 'CHORD', 'COLLAR', 'MEMBER', 'PURLIN', 'RAFTER', 'STRINGER', 'STRUT', 'STUD'}


def plain(value):
    return unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode().lower()


def named_service(value):
    value = plain(value)
    return next((service for pattern, service in NAMES if pattern.search(value)), None)


def effective_class(entity, kind):
    """IFC2X3 occurrences are generic; the type object carries the real class."""
    name = entity.is_a()
    if kind is not None and re.fullmatch(r'Ifc(Flow\w+|EnergyConversionDevice|Distribution\w*Element|BuildingElementProxy)', name) and kind.is_a().endswith('Type'):
        name = kind.is_a()[:-4]
        name = entity.is_a() if name == 'IfcBuildingElementProxy' else name
    return name


def predefined(entity, kind):
    for source in (entity, kind):
        value = getattr(source, 'PredefinedType', None) if source is not None else None
        if value and value not in ('NOTDEFINED', 'USERDEFINED'):
            return str(value)
    return None


def declared_systems(model):
    """Element id -> systems it belongs to, directly or through its ports."""
    found, owner = {}, {}
    for rel in model.by_type('IfcRelNests') if model.schema != 'IFC2X3' else []:
        for part in rel.RelatedObjects:
            if part.is_a('IfcPort'):
                owner[part.id()] = rel.RelatingObject.id()
    for rel in model.by_type('IfcRelConnectsPortToElement'):
        owner[rel.RelatingPort.id()] = rel.RelatedElement.id()
    for rel in model.by_type('IfcRelAssignsToGroup'):
        group = rel.RelatingGroup
        if group is None or not group.is_a('IfcSystem') or group.is_a('IfcStructuralAnalysisModel') or group.is_a() in ('IfcZone', 'IfcBuildingSystem', 'IfcBuiltSystem'):
            continue
        service = SYSTEMS.get(getattr(group, 'PredefinedType', None)) or ('electricidad' if group.is_a('IfcElectricalCircuit') else None)
        how = 'tipo de sistema'
        if service is None:
            how = 'nombre del sistema'
            service = next((s for s in map(named_service, (group.Name, group.ObjectType, getattr(group, 'LongName', None), group.Description)) if s), None)
        row = {'name': (group.Name or getattr(group, 'LongName', None) or 'Sistema sin nombre').strip()[:60], 'service': service, 'how': how,
               'circuit': group.is_a() in ('IfcDistributionCircuit', 'IfcElectricalCircuit')}
        for item in rel.RelatedObjects:
            rows = found.setdefault(owner.get(item.id(), item.id()), [])
            if row not in rows:
                rows.append(row)
    return found


def classify(entity, name, kind, systems, psets):
    """[(service, how it is known)], from the strongest evidence available."""
    found = {}
    for system in systems:
        if system['service']:
            found.setdefault(system['service'], system['how'])
    if not found:
        for group in psets.values():
            for key, value in group.items():
                if isinstance(value, str) and re.sub('[^a-z]', '', plain(key)) in SYSTEM_PROPERTIES and (service := named_service(value)):
                    found.setdefault(service, 'propiedad del elemento')
    if not found:
        service = PREDEFINED.get((name, predefined(entity, kind))) or CLASSES.get(name)
        if service:
            found[service] = 'clase del elemento'
    return list(found.items())


def number_property(psets, *names):
    for group in psets.values():
        for key, value in group.items():
            if key in names and type(value) in (int, float) and math.isfinite(value) and value > 0:
                return float(value)
    return None


def axis_of(v, f):
    """Straight axis and section of a prism, from the directions its faces look at.

    Side faces are perpendicular to the axis, so it is one of the main directions
    of the face areas: the one a round section turns around, or else the longest.
    Returns None when the element is not a straight run.
    """
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1)
    ok = area > 1e-12
    if not ok.any():
        return None
    unit = n[ok] / area[ok][:, None]
    values, vectors = np.linalg.eigh((unit * area[ok][:, None]).T @ unit)
    pick = int(np.argmax(np.ptp(v @ vectors, axis=0)))
    odd = 0 if values[1] - values[0] >= values[2] - values[1] else 2
    around = vectors[:, [i for i in range(3) if i != odd]]
    facing = unit[np.abs(unit @ vectors[:, odd]) < .15] @ around
    if len({round(math.degrees(math.atan2(y, x)) / 5) for x, y in facing}) >= 8:
        pick = odd
    d = vectors[:, pick]
    d = d if tuple(np.round(d[[2, 0, 1]], 6)) > (0, 0, 0) else -d
    along = v @ d
    lateral = unit[np.abs(unit @ d) < .15]
    if along.max() - along.min() < 1e-4 or not len(lateral) or area[ok][np.abs(unit @ d) < .15].sum() < .5 * area[ok][np.abs(unit @ d) < .95].sum():
        return None
    side = np.cross((0., 0., 1.), d)
    side = side / np.linalg.norm(side) if np.linalg.norm(side) > .05 else lateral[0] / np.linalg.norm(lateral[0])
    side = side - (side @ d) * d
    side /= np.linalg.norm(side)
    other = np.cross(d, side)
    p, q = v @ side, v @ other
    width, depth = p.max() - p.min(), q.max() - q.min()
    middle = (p.max() + p.min()) / 2 * side + (q.max() + q.min()) / 2 * other
    radius = np.hypot(p - (p.max() + p.min()) / 2, q - (q.max() + q.min()) / 2)
    sectors = len({round(math.degrees(math.atan2(y, x)) / 5) for x, y in lateral @ np.stack([side, other], axis=1)})
    length = float(along.max() - along.min())
    # A bent pipe fills far more room around its axis than its own section.
    volume = abs(float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum()) / 6)
    if sectors < 5 and volume > 0 and volume < .02 * width * depth * length:
        return None
    # At the true outer diameter the outermost vertices touch the circle.
    outer = float(2 * radius.max())
    round_section = sectors >= 8 and abs(width - depth) < .12 * max(width, depth)
    return {'a': (middle + along.min() * d).tolist(), 'b': (middle + along.max() * d).tolist(), 'length': length, 'round': bool(round_section),
            'width': outer if round_section else float(width), 'height': outer if round_section else float(depth)}


def closed_volume(v, f):
    """Volume of a closed mesh; None when its faces do not close."""
    _, index = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    g = index.reshape(-1)[f]
    g = g[(g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 0] != g[:, 2])]
    edges = np.concatenate([g[:, [0, 1]], g[:, [1, 2]], g[:, [2, 0]]])
    if not len(edges):
        return None
    forward, count = np.unique(edges, axis=0, return_counts=True)
    backward, other = np.unique(edges[:, ::-1], axis=0, return_counts=True)
    if len(forward) != len(backward) or (forward != backward).any() or (count != other).any():
        return None
    o = v.mean(axis=0)
    a, b, c = (v[f[:, i]] - o for i in range(3))
    return abs(float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum()) / 6)


def silhouette(v, f):
    """Outline of the element seen from above."""
    import shapely
    from shapely.geometry import MultiPoint
    tri = v[f][:, :, :2]
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    tri = tri[np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) > 1e-9]
    if not len(tri):
        return []
    shape = MultiPoint(tri.reshape(-1, 2)).convex_hull if len(tri) > 6000 else shapely.union_all(shapely.polygons(tri)).buffer(.0005, join_style='mitre').buffer(-.0005, join_style='mitre')
    out = []
    for polygon in getattr(shape, 'geoms', [shape]):
        if polygon.geom_type == 'Polygon' and polygon.area > 1e-6:
            polygon = polygon.simplify(.0008)
            out.append([list(r.coords) for r in (polygon.exterior, *polygon.interiors)])
    return out


def cut_shape(mesh, z):
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    lines, _ = cut_triangles(mesh['v'].tolist(), mesh['f'].tolist(), z)
    parts = list(polygonize(unary_union([LineString(s) for s in lines]))) if lines else []
    return unary_union(parts) if parts else None


def rings_of(shape):
    return [[[list(p) for p in r.coords] for r in (g.exterior, *g.interiors)] for g in getattr(shape, 'geoms', [shape]) if g.geom_type == 'Polygon' and g.area > 1e-5]


def treads(mesh, top):
    """Horizontal faces of a flight up to the cut height, one outline per step."""
    import shapely
    tri = mesh['v'][mesh['f']]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flat = (n[:, 2] > 1e-6) & (np.hypot(n[:, 0], n[:, 1]) < .02 * np.abs(n[:, 2])) & (tri[:, 0, 2] <= top)
    out = []
    for z in sorted(set(np.round(tri[flat][:, 0, 2], 3)))[:60]:
        out += rings_of(shapely.union_all(shapely.polygons(tri[flat & (np.abs(tri[:, 0, 2] - z) < .002)][:, :, :2])))
    return [r for rings in out for r in rings[:1]]


def grids(model, scale, turn):
    """Straight axes of the model's grids with their tags."""
    import ifcopenshell.util.placement as placement
    out = []
    for grid in model.by_type('IfcGrid'):
        frame = np.array(placement.get_local_placement(grid.ObjectPlacement), dtype=float) if grid.ObjectPlacement else np.eye(4)
        for axis in [*(grid.UAxes or ()), *(grid.VAxes or ()), *(grid.WAxes or ())]:
            curve = axis.AxisCurve
            points = None
            if curve.is_a('IfcPolyline') and len(curve.Points) == 2:
                points = [p.Coordinates for p in curve.Points]
            elif curve.is_a('IfcIndexedPolyCurve') and len(curve.Points.CoordList) == 2:
                points = curve.Points.CoordList
            elif curve.is_a('IfcTrimmedCurve') and curve.BasisCurve.is_a('IfcLine'):
                ends = [next((t for t in side if hasattr(t, 'is_a') and t.is_a('IfcCartesianPoint')), None) for side in (curve.Trim1, curve.Trim2)]
                if all(ends):
                    points = [p.Coordinates for p in ends]
                else:
                    line = curve.BasisCurve
                    direction = np.array(line.Dir.Orientation.DirectionRatios, dtype=float)
                    direction = direction / np.linalg.norm(direction) * line.Dir.Magnitude
                    values = [next((float(t.wrappedValue) for t in side if hasattr(t, 'wrappedValue')), None) for side in (curve.Trim1, curve.Trim2)]
                    if None not in values:
                        points = [np.array(line.Pnt.Coordinates, dtype=float) + t * direction for t in values]
            if points is None or not axis.AxisTag:
                continue
            world = [(frame @ np.array([*map(float, p), *[0.] * (3 - len(p)), 1.]))[:3] * scale @ turn for p in points]
            out.append({'tag': str(axis.AxisTag).strip()[:6], 'a': world[0].tolist(), 'b': world[1].tolist()})
    return out


def material_name(entity):
    import ifcopenshell.util.element as element
    material = element.get_material(entity, should_skip_usage=True)
    if material is None:
        return ''
    names = [material.Name] if material.is_a('IfcMaterial') else [m.Name for m in element.get_materials(entity) or []]
    names = list(dict.fromkeys(n.strip() for n in names if n and n.strip()))
    return names[0][:40] if len(names) == 1 else ''


def structural_role(entity, name, kind, psets):
    """Role in the structure, only for classes or flags that declare it."""
    import ifcopenshell.util.element as element
    if is_type(name, 'IfcBeam'):
        return 'viga'
    if is_type(name, 'IfcColumn'):
        return 'pilar'
    if is_type(name, 'IfcFooting'):
        return 'fundacion'
    if is_type(name, 'IfcPile'):
        return 'pilote'
    if is_type(name, 'IfcWall') and any(group.get('LoadBearing') is True for group in psets.values()):
        return 'muro'
    if is_type(name, 'IfcSlab') and not any(group.get('LoadBearing') is False for group in psets.values()) and predefined(entity, kind) not in ('LANDING', 'ROOF'):
        return 'losa'
    if is_type(name, 'IfcMember') and predefined(entity, kind) in FRAME_MEMBERS:
        parent = element.get_aggregate(entity)
        return None if parent is not None and parent.is_a() in ('IfcCurtainWall', 'IfcRailing', 'IfcStair', 'IfcRamp') else 'elemento'
    return None


def profile_name(entity):
    """Commercial name of the section, such as IPE 200, when the model gives one."""
    import ifcopenshell.util.element as element
    material = element.get_material(entity, should_skip_usage=True)
    if material is not None and material.is_a('IfcMaterialProfileSet'):
        for row in material.MaterialProfiles or ():
            if row.Profile is not None and row.Profile.ProfileName and not row.Profile.is_a('IfcRectangleProfileDef'):
                return row.Profile.ProfileName.strip()[:24]
    return ''


def storey_of(entity):
    import ifcopenshell.util.element as element
    parent = element.get_container(entity)
    for _ in range(6):
        if parent is None or parent.is_a('IfcBuildingStorey'):
            return parent
        parent = element.get_aggregate(parent)
    return None


def wall_face(point, walls, reach=.3):
    """Point on the wall that holds a fixture and the direction to the room, from the wall at its own height."""
    from shapely.geometry import LineString, Point
    p = Point(point)
    if walls is None or walls.is_empty or walls.distance(p) > reach:
        return None
    best = None
    for ring in [r for g in getattr(walls, 'geoms', [walls]) for r in (g.exterior, *g.interiors)]:
        for a, b in zip(ring.coords, ring.coords[1:]):
            size = math.dist(a, b)
            if size < 1e-4:
                continue
            distance = LineString([a, b]).distance(p)
            # At a corner both sides are as near; the one that faces the fixture wins, then the longest.
            t = ((p.x - a[0]) * (b[0] - a[0]) + (p.y - a[1]) * (b[1] - a[1])) / size ** 2
            rank = (round(distance, 2), not -.02 <= t <= 1.02, -size)
            if best is None or rank < best[0]:
                t = min(1., max(0., t))
                best = (rank, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), ((a[1] - b[1]) / size, (b[0] - a[0]) / size))
    _, face, out = best
    if walls.contains(Point(face[0] + out[0] * .005, face[1] + out[1] * .005)):
        out = (-out[0], -out[1])
    return {'at': [round(v, 4) for v in face], 'out': [round(v, 4) for v in out]}


def joined(shape, ends):
    """Lines from each pipe end that reaches a fitting to the point where their axes meet."""
    v = shape['v']
    low, high = v.min(axis=0) - .03, v.max(axis=0) + .03
    near = [(p, d) for p, d in ends if (p >= low).all() and (p <= high).all()]
    if len(near) < 2:
        return []
    centre = np.mean([p for p, _ in near], axis=0)
    m = sum(np.eye(3) - np.outer(d, d) for _, d in near)
    r = sum((np.eye(3) - np.outer(d, d)) @ (p - centre) for p, d in near)
    meet = centre + np.linalg.lstsq(m, r, rcond=.01)[0]
    if (meet < low - .1).any() or (meet > high + .1).any():
        meet = centre
    return [[p.tolist(), meet.tolist()] for p, _ in near]


def site_of_works(model, level, meshes, rooms, clean):
    """What a proposal needs to know of a level: free wall at two heights, openings and the fixtures already placed."""
    import ifcopenshell.util.element as element
    z, cut = level['z'], level['cut']
    out = {'openings': [], 'fixtures': [], 'heights': {}}
    for key, above in (('walls_low', .3), ('walls_high', 1.1)):
        walls = wall_polygons(meshes, round(z + above, 3) + .013)
        out[key] = [[clean(r) for r in rings] for rings in rings_of(walls)] if walls is not None else []
    for room in rooms:
        if room['low'] <= cut <= room['high']:
            out['heights'][room['guid']] = round(room['high'] - room['low'], 4)
    for mesh in meshes:
        if is_type(mesh['type'], *OPENINGS) and mesh['low'] < z + 2 and mesh['high'] > z + .5:
            box = clean([mesh['v'][:, :2].min(axis=0), mesh['v'][:, :2].max(axis=0)])
            out['openings'].append({'door': is_type(mesh['type'], 'IfcDoor'), 'box': box, 'shape': [clean(r) for rings in silhouette(mesh['v'], mesh['f']) for r in rings[:1]], 'low': round(mesh['low'] - z, 3)})
        elif is_type(mesh['type'], 'IfcFurnishingElement', 'IfcFurniture', 'IfcSystemFurniture', 'IfcSanitaryTerminal', 'IfcFlowTerminal', 'IfcElectricAppliance', 'IfcBuildingElementProxy') and z - .3 <= mesh['low'] < cut:
            entity = model.by_id(mesh['step'])
            kind = element.get_type(entity)
            shape = [clean(r) for rings in silhouette(mesh['v'], mesh['f']) for r in rings[:1]]
            if shape:
                out['fixtures'].append({'guid': mesh['guid'], 'class': effective_class(entity, kind), 'predefined': predefined(entity, kind), 'name': ' '.join(filter(None, (entity.Name, getattr(kind, 'Name', None))))[:80],
                                        'shape': shape, 'height': round(mesh['high'] - z, 3)})
    return out


class NothingToDraw(InputError):
    """The model was read well and has no specialties, which is not a failure."""


def run():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (170, 170))
    resource.setrlimit(resource.RLIMIT_AS, (4 * 1024 ** 3, 4 * 1024 ** 3))
    import ifcopenshell
    import ifcopenshell.geom as geom
    import ifcopenshell.util.element as element
    import ifcopenshell.util.unit as unit
    config = json.loads(sys.stdin.buffer.readline(4096))
    raw = sys.stdin.buffer.read(16 * 1024 * 1024 + 1)
    text = raw.decode('utf-8-sig')
    if len(raw) > 16 * 1024 * 1024 or not text.lstrip().startswith('ISO-10303-21;') or not text.rstrip().endswith('END-ISO-10303-21;'):
        raise InputError('El archivo no es un IFC STEP completo.')
    model = ifcopenshell.file.from_string(text)
    products = [e for e in model.by_type('IfcElement') if not any(e.is_a(k) for k in EXCLUDED if k != 'IfcGeographicElement' or model.schema != 'IFC2X3')]
    drawable = [e for e in products if e.Representation]
    if len(drawable) > MAX_ELEMENTS:
        raise InputError(f'El modelo tiene {len(drawable)} elementos con geometría; el máximo es {MAX_ELEMENTS}.')
    if not model.by_type('IfcBuildingStorey'):
        raise InputError('El modelo no declara niveles (IfcBuildingStorey). Expórtalo con sus pisos.')
    scale = unit.calculate_unit_scale(model)
    systems = declared_systems(model)

    # What each element is, before touching geometry.
    wanted, unread = {}, []
    for e in products:
        kind = element.get_type(e)
        name = effective_class(e, kind)
        psets = element.get_psets(e, psets_only=True)
        rows = systems.get(e.id(), [])
        role = structural_role(e, name, kind, psets)
        services = [] if role else classify(e, name, kind, rows, psets)
        if not role and not services:
            if not e.is_a('IfcDistributionElement') or name in ('IfcSanitaryTerminal', 'IfcElectricAppliance', 'IfcMedicalDevice') or e.is_a('IfcDistributionControlElement') and not rows:
                continue
            services = [('sin_clasificar', 'sin sistema declarado')]
        row = {'step': e.id(), 'guid': e.GlobalId, 'class': name, 'predefined': predefined(e, kind), 'name': (e.Name or getattr(kind, 'Name', None) or '').strip()[:60],
               'tag': (e.Tag or '').strip()[:20], 'role': role, 'services': [s for s, _ in services], 'evidence': services[0][1] if services else 'clase del elemento' if role != 'muro' else 'muro declarado estructural',
               'systems': list(dict.fromkeys(s['name'] for s in rows)), 'circuit': next((s['name'] for s in rows if s['circuit'] and len(s['name']) <= 8), ''),
               'material': material_name(e), 'nominal': number_property(psets, 'NominalDiameter')}
        if row['nominal']:
            row['nominal'] = round(row['nominal'] * scale * 1000, 1)
        if role in ('viga', 'pilar', 'elemento'):
            row['profile'] = profile_name(e)
        if not e.Representation:
            unread.append({'guid': e.GlobalId, 'type': name, 'reason': 'sin geometría propia'})
            continue
        wanted[e.id()] = row
    propose = config.get('propose') is True
    if not propose and not any(r['services'] or r['role'] not in (None, 'losa') for r in wanted.values()):
        raise NothingToDraw('El modelo sólo trae arquitectura: no tiene vigas, pilares, fundaciones ni muros marcados como estructurales, y tampoco tuberías, ductos, cables ni artefactos de una instalación.')
    if len(wanted) > MAX_ITEMS:
        raise InputError(f'El modelo tiene {len(wanted)} elementos de especialidades; el máximo es {MAX_ITEMS}.')

    settings = geom.settings()
    settings.set('use-world-coords', True)
    settings.set('convert-back-units', False)
    spaces = [s for s in model.by_type('IfcSpace') if s.Representation][:2000]
    meshes, rooms, triangles = [], [], 0
    iterator = geom.iterator(settings, model, 1, include=[*drawable, *spaces])
    if iterator.initialize():
        while True:
            shape = iterator.get()
            entity = model.by_id(shape.id)
            v = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
            f = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
            triangles += len(f)
            if triangles > MAX_TRIANGLES:
                raise InputError('El modelo supera 1.000.000 de triángulos. Expórtalo con menos detalle.')
            if len(v) and len(f) and np.isfinite(v).all() and np.abs(v).max() < 1e7:
                row = {'step': entity.id(), 'guid': entity.GlobalId, 'type': entity.is_a(), 'v': v, 'f': f, 'low': float(v[:, 2].min()), 'high': float(v[:, 2].max())}
                if entity.is_a('IfcSpace'):
                    rooms.append({**row, 'name': entity.Name, 'label': entity.LongName})
                else:
                    meshes.append(row)
            if not iterator.next():
                break
    done = {m['step'] for m in meshes}
    unread += [{'guid': r['guid'], 'type': r['class'], 'reason': 'geometría no compatible'} for i, r in wanted.items() if i not in done]

    angle = dominant_angle(meshes)
    e1, e2, up = views_basis(angle)
    axes = np.stack([e1, e2, up], axis=1)
    turned = [{**m, 'v': m['v'] @ axes} for m in meshes]
    by_step = {m['step']: m for m in turned}
    height = config['cut_height_m']
    found, _ = storeys(model, scale, [*meshes, *rooms])
    levels = []
    for level in found:
        cut = round(level['z'] + height, 4)
        walls = wall_polygons(turned, cut)
        if walls is not None and walls.area >= .01 and any(m['low'] < cut < m['high'] for m in [m for m in meshes if is_type(m['type'], *OPENINGS)] + rooms):
            levels.append({'name': level['name'], 'z': level['z'], 'cut': cut, 'walls': walls})
    if not levels:  # a model with structure or installations only
        for level in found:
            cut = round(level['z'] + height, 4)
            levels.append({'name': level['name'], 'z': level['z'], 'cut': cut, 'walls': wall_polygons(turned, cut)})
    import ifcopenshell.util.placement as placement
    declared = {}
    for storey in model.by_type('IfcBuildingStorey'):
        z = [float(placement.get_local_placement(storey.ObjectPlacement)[2][3]) * scale] if storey.ObjectPlacement else []
        z = z[0] if z and (z[0] or not storey.Elevation) else float(storey.Elevation or 0) * scale
        declared[storey.id()] = ((storey.Name or storey.LongName or 'Nivel').strip()[:60], z)
    home = {i: (s.id() if (s := storey_of(model.by_id(i))) is not None else None) for i in wanted}
    # A level without rooms, such as a roof, gets its own plan when equipment is placed on it.
    for storey, (name, z) in sorted(declared.items(), key=lambda r: r[1][1]):
        placed = [by_step[i]['low'] for i, h in home.items() if h == storey and i in by_step and wanted[i]['services']]
        under = [l['cut'] for l in levels if l['z'] < z]
        if placed and all(abs(z - l['z']) > 1.5 for l in levels) and (not under or np.median(placed) > max(under) + .8):
            levels.append({'name': name, 'z': round(z, 4), 'cut': round(z + height, 4), 'walls': None})
    levels.sort(key=lambda l: l['z'])
    if not levels:
        raise InputError('Ningún nivel del modelo tiene elementos que dibujar.')
    if len(levels) > MAX_LEVELS:
        raise InputError(f'El modelo tiene {len(levels)} niveles; el máximo es {MAX_LEVELS}.')
    outline = None
    for level in levels:
        if level['walls'] is not None:
            outline = level['walls'].envelope if outline is None else outline.union(level['walls'].envelope)

    def nearest(z):
        return min(range(len(levels)), key=lambda i: (abs(levels[i]['z'] - z), i))

    def below(z):
        """Level whose cut plane is the last one under z; -1 under the first."""
        return max((i for i, l in enumerate(levels) if l['cut'] <= z), default=-1)
    clean = lambda points: [[round(float(x), 4), round(float(y), 4)] for x, y, *_ in points]
    ends = {}
    for i, row in wanted.items():
        mesh = by_step.get(i)
        if mesh is None or (row['services'] and row['class'] not in RUNS) or row['role'] in ('muro', 'losa'):
            continue
        run_axis = axis_of(mesh['v'], mesh['f'])
        if run_axis:
            row['axis'] = run_axis
            if row['services']:
                a, b = np.array(run_axis['a']), np.array(run_axis['b'])
                d = (b - a) / max(run_axis['length'], 1e-9)
                for service in row['services']:
                    ends.setdefault(service, []).extend([(a, d), (b, d)])
    items, slices = [], {}
    for i, row in wanted.items():
        mesh = by_step.get(i)
        if mesh is None:
            continue
        low, high = mesh['low'], mesh['high']
        middle = (low + high) / 2
        v, f = mesh['v'], mesh['f']
        item = {k: row[k] for k in row if k not in ('step', 'axis')}
        item.update(low=round(low, 4), high=round(high, 4), at=clean([(v[:, :2].min(axis=0) + v[:, :2].max(axis=0)) / 2])[0])
        crossed = [n for n, l in enumerate(levels) if low < l['cut'] < high]
        if row['role']:
            if row['role'] in ('pilar', 'muro', 'elemento') and crossed:
                item['level'], item['levels'] = crossed[0], crossed
                item['cuts'] = {str(n): [[clean(r) for r in rings] for rings in rings_of(s)] for n in crossed if (s := cut_shape(mesh, levels[n]['cut'])) is not None}
            elif row['role'] == 'losa' and high <= levels[0]['z'] + .3:
                item['level'], item['levels'] = -1, [-1]  # ground slab
            elif row['role'] in ('fundacion', 'pilote'):
                item['level'], item['levels'] = -1, [-1]
            else:
                item['level'] = below(middle)
                item['levels'] = [item['level']]
            volume = closed_volume(v, f)
            item['volume'] = None if volume is None else round(volume, 5)
            if row['role'] == 'losa':
                item['thickness'] = None
                tri = v[f]
                n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
                flat = np.abs(n[:, 2]) > .999 * np.linalg.norm(n, axis=1)
                heights = np.unique(np.round(tri[flat][:, 0, 2], 3)) if flat.any() else []
                if len(heights) == 2:
                    item['thickness'] = round(float(heights[1] - heights[0]), 4)
        else:
            storey = home[i]
            own = nearest(declared[storey][1]) if storey is not None else max(0, below(high))
            item['level'], item['levels'] = own, sorted({own, *(n for n, l in enumerate(levels) if low < l['z'] - .3 and high > l['z'] + .1)})
        axis = row.get('axis')
        if axis:
            a, b = axis['a'], axis['b']
            item['axis'] = {'a': [round(x, 4) for x in a], 'b': [round(x, 4) for x in b], 'length': round(axis['length'], 4), 'round': axis['round'], 'width': round(axis['width'], 4), 'height': round(axis['height'], 4),
                            'vertical': abs(b[2] - a[2]) > .8 * axis['length']}
        if row['class'] in ON_WALL:
            z = round(middle, 1) + .013
            if z not in slices:
                slices[z] = wall_polygons(turned, z)
            item['wall'] = wall_face(item['at'], slices[z])
        if row['class'] in FITTINGS:
            item['joints'] = [clean(s) for service in row['services'][:1] for s in joined(mesh, ends.get(service, ()))]
        item['shape'] = [[clean(r) for r in rings] for rings in silhouette(v, f)] if not (axis and axis['round'] and row['services']) else []
        items.append(item)
    if not items and not propose:
        raise InputError('El motor no pudo leer la geometría de los elementos de especialidad.')

    # Quiet background: what a reader needs to place an installation in the house.
    grounds = []
    turn = np.stack([e1, e2], axis=1)
    doors = [m for m in meshes if is_type(m['type'], 'IfcDoor')]
    for level in levels:
        ground = {'name': level['name'], 'z': level['z'], 'cut': level['cut'], 'walls': [], 'lines': [], 'furniture': [], 'swings': [], 'rooms': [], 'contour': level['walls'] is None}
        z, cut = level['z'], level['cut']
        if level['walls'] is not None:
            ground['walls'] = [[clean(r) for r in rings] for rings in rings_of(level['walls'])]
            for mesh in turned:
                kind = mesh['type']
                if mesh['step'] in wanted:
                    continue
                if is_type(kind, *OPENINGS, 'IfcPlate', 'IfcMember') and mesh['low'] < cut < mesh['high']:
                    shape = cut_shape(mesh, cut)
                    ground['lines'] += [clean(r) for rings in rings_of(shape) for r in rings] if shape is not None else []
                elif is_type(kind, 'IfcStair', 'IfcRamp') and z - .3 <= mesh['low'] < cut:
                    ground['lines'] += [clean(r) for r in treads(mesh, cut)]
                elif is_type(kind, 'IfcFurnishingElement', 'IfcFurniture', 'IfcSystemFurniture', 'IfcSanitaryTerminal', 'IfcFlowTerminal', 'IfcElectricAppliance') and z - .3 <= mesh['low'] < cut:
                    ground['furniture'] += [clean(r) for rings in silhouette(mesh['v'], mesh['f']) for r in rings]
            ground['swings'] = [clean(p) for p in door_swings(model, doors, cut, turn)]
            for room in rooms:
                if room['low'] <= cut <= room['high']:
                    segments, _ = cut_triangles((room['v'] @ axes).tolist(), room['f'].tolist(), cut)
                    ground['rooms'].append({'guid': room['guid'], 'name': room['name'], 'label': room['label'], 'polygon': room_polygon(segments)})
        elif outline is not None:
            ground['lines'] = [clean(r) for rings in rings_of(outline) for r in rings]
        grounds.append(ground)
    if sum(len(r) for g in grounds for r in g['lines'] + g['furniture']) + sum(len(r) for i in items for rings in i['shape'] for r in rings) > 250_000:
        raise InputError('Las láminas superan 250.000 puntos. Exporta el modelo con menos detalle.')
    project = (model.by_type('IfcProject') or [None])[0]
    building = (model.by_type('IfcBuilding') or [None])[0]
    name = next((n.strip() for n in (getattr(project, 'LongName', None), getattr(project, 'Name', None), getattr(building, 'Name', None)) if n and n.strip()), 'Proyecto')
    proposal = {}
    if propose:
        for level, ground in zip(levels, grounds):
            ground.update(site_of_works(model, level, turned, rooms, clean))
        proposal = {'top': round(max((m['high'] for m in meshes), default=0.), 4), 'statements': plan_statements(model)}
    return {**proposal, 'schema': model.schema, 'project': name[:80], 'levels': grounds, 'items': items, 'grid': grids(model, scale, axes), 'angle_deg': angle, 'true_north': true_north(model),
            'elements': len(drawable), 'triangles': triangles, 'omitted': unread}


if __name__ == '__main__':
    try:
        result = run()
    except InputError as exc:
        result = {'error': str(exc), 'nothing': isinstance(exc, NothingToDraw)}
    except Exception:
        result = {'error': 'El motor no pudo leer este modelo. Revisa que el IFC abra en tu programa y vuelve a exportarlo.'}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
