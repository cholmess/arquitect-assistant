"""Build the fictional two-storey house used to try the complete sheet set.

    python scripts/generate_casa_dos_pisos_example.py           # rewrite the file
    python scripts/generate_casa_dos_pisos_example.py --check   # verify the committed file

Original synthetic model, not a real site or design: walls with true openings,
slabs, a stair, a gable roof, rooms and furniture, in IFC4 metres.
"""
import argparse
import math
import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid

ROOT = Path(__file__).resolve().parents[1]
NAME = 'casa-dos-pisos.ifc'
OUT = ROOT / 'frontend/public/examples/casa-dos-pisos' / NAME
W, D, OUTER, INNER = 10.4, 7.2, .2, .1
FLOOR, CLEAR = 2.7, 2.5  # floor to floor and wall height


class Model:
    """Small deterministic IFC4 writer: identical input gives identical bytes."""
    def __init__(self):
        self.count = 0
        self.f = f = ifcopenshell.file(schema='IFC4')
        self.axes = self.frame((0, 0, 0))
        north = f.createIfcDirection((math.sin(math.radians(12)), math.cos(math.radians(12))))
        self.context = f.createIfcGeometricRepresentationContext(None, 'Model', 3, 1e-5, self.axes, north)
        units = f.createIfcUnitAssignment([f.createIfcSIUnit(None, 'LENGTHUNIT', None, 'METRE'), f.createIfcSIUnit(None, 'PLANEANGLEUNIT', None, 'RADIAN')])
        project = f.createIfcProject(self.guid(), None, 'Casa de dos pisos (ficticia)', None, None, None, None, [self.context], units)
        site = f.createIfcSite(self.guid(), None, 'Sitio ficticio')
        self.building = f.createIfcBuilding(self.guid(), None, 'Casa')
        self.aggregate(project, [site])
        self.aggregate(site, [self.building])
        self.storeys = []

    def guid(self):
        self.count += 1
        return ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL, f'edivetra-casa-dos-pisos/{self.count}').hex)

    def aggregate(self, parent, children):
        self.f.createIfcRelAggregates(self.guid(), None, None, None, parent, children)

    def frame(self, origin, z=(0, 0, 1), x=(1, 0, 0)):
        f = self.f
        numbers = lambda v: tuple(round(float(n), 6) for n in v)
        return f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(numbers(origin)), f.createIfcDirection(numbers(z)), f.createIfcDirection(numbers(x)))

    def storey(self, name, elevation):
        s = self.f.createIfcBuildingStorey(self.guid(), None, name, None, None, self.f.createIfcLocalPlacement(None, self.frame((0, 0, elevation))), None, None, 'ELEMENT', float(elevation))
        self.storeys.append((s, []))
        return self.storeys[-1]

    def solid(self, kind, name, points, depth, origin=(0, 0, 0), z=(0, 0, 1), x=(1, 0, 0), storey=None, placement=None, **extra):
        """Extrude a closed outline drawn on the plane (origin, x, z cross x) along z."""
        f = self.f
        points = [f.createIfcCartesianPoint((round(float(a), 6), round(float(b), 6))) for a, b in [*points, points[0]]]
        body = f.createIfcExtrudedAreaSolid(f.createIfcArbitraryClosedProfileDef('AREA', None, f.createIfcPolyline(points)), self.frame(origin, z, x), f.createIfcDirection((0., 0., 1.)), float(depth))
        shape = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(self.context, 'Body', 'SweptSolid', [body])])
        item = f.create_entity(kind, GlobalId=self.guid(), Name=name, ObjectPlacement=f.createIfcLocalPlacement(None, placement or self.axes), Representation=shape, **extra)
        if storey:
            if kind == 'IfcSpace':
                self.aggregate(storey[0], [item])
            else:
                storey[1].append(item)
        return item

    def box(self, kind, name, x0, y0, x1, y1, z0, z1, storey, **extra):
        return self.solid(kind, name, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z1 - z0, (0, 0, z0), storey=storey, **extra)

    def wall(self, name, x0, y0, x1, y1, z0, z1, storey, openings=()):
        """openings: (kind, start, end, sill, head[, hinge, side]) along the long axis."""
        wall = self.box('IfcWall', name, x0, y0, x1, y1, z0, z1, storey)
        along = x1 - x0 > y1 - y0
        thickness = (y1 - y0) if along else (x1 - x0)
        for n, (kind, start, end, sill, head, *swing) in enumerate(openings, 1):
            place = lambda a, b, t0, t1: (a, y0 + t0, b, y0 + t1) if along else (x0 + t0, a, x0 + t1, b)
            hole = self.box('IfcOpeningElement', f'{name} vano {n}', *place(start, end, -.05, thickness + .05), z0 + sill, z0 + head, None)
            self.f.createIfcRelVoidsElement(self.guid(), None, None, None, wall, hole)
            if kind == 'window':
                part = self.box('IfcWindow', f'{name} ventana {n}', *place(start, end, thickness / 2 - .03, thickness / 2 + .03), z0 + sill, z0 + head, storey, OverallHeight=float(head - sill), OverallWidth=float(end - start))
            else:
                # Leaf in its own frame: x along the door, y towards the side it opens to.
                hinge, side = swing
                width, middle = end - start, thickness / 2
                if along:
                    origin, x_axis = ((start, y0 + middle, z0), (1, 0, 0)) if side > 0 else ((end, y0 + middle, z0), (-1, 0, 0))
                else:
                    origin, x_axis = ((x0 + middle, end, z0), (0, -1, 0)) if side > 0 else ((x0 + middle, start, z0), (0, 1, 0))
                part = self.solid('IfcDoor', f'{name} puerta {n}', [(0, -.02), (width, -.02), (width, .02), (0, .02)], head, storey=storey, placement=self.frame(origin, x=x_axis),
                                  OverallHeight=float(head), OverallWidth=float(width), OperationType='SINGLE_SWING_LEFT' if hinge == 'left' else 'SINGLE_SWING_RIGHT')
            self.f.createIfcRelFillsElement(self.guid(), None, None, None, hole, part)
        return wall

    def text(self):
        self.aggregate(self.building, [s for s, _ in self.storeys])
        for storey, items in self.storeys:
            if items:
                self.f.createIfcRelContainedInSpatialStructure(self.guid(), None, None, None, items, storey)
        self.f.header.file_name.name = NAME
        self.f.header.file_name.time_stamp = '2026-12-31T00:00:00'
        return self.f.to_string().encode()


def build():
    m = Model()
    first, second, roof = m.storey('Primer piso', 0), m.storey('Segundo piso', FLOOR), m.storey('Cubierta', 2 * FLOOR)
    m.box('IfcSlab', 'Radier', 0, 0, W, D, -.2, 0, first)
    m.box('IfcSlab', 'Terraza', 1, -2.2, 6.2, 0, -.2, -.05, first)
    slab = m.box('IfcSlab', 'Losa segundo piso', 0, 0, W, D, CLEAR, FLOOR, second)
    void = m.box('IfcOpeningElement', 'Vano escalera', 6.3, 3.2, 7.3, D - OUTER, CLEAR - .05, FLOOR + .05, None)
    m.f.createIfcRelVoidsElement(m.guid(), None, None, None, slab, void)
    m.box('IfcSlab', 'Losa cielo', 0, 0, W, D, FLOOR + CLEAR, 2 * FLOOR, roof)
    for storey, z, label in ((first, 0, 'P1'), (second, FLOOR, 'P2')):
        ground = z == 0
        m.wall(f'Muro sur {label}', 0, 0, W, OUTER, z, z + CLEAR, storey, [('window', 1.2, 4.2, 0, 2.2), ('window', 4.5, 5.9, 0, 2.2), ('door', 6.55, 7.5, 0, 2.2, 'left', 1), ('window', 8.3, 9.7, .9, 2.2)] if ground
               else [('window', 1.2, 3.0, .4, 2.2), ('window', 4.5, 5.9, .4, 2.2), ('window', 8.0, 9.7, .9, 2.2)])
        m.wall(f'Muro norte {label}', 0, D - OUTER, W, D, z, z + CLEAR, storey, [('window', 1.2, 3.6, .9, 2.2), ('window', 8.6, 9.4, 1.4, 2.2)] if ground
               else [('window', 1.2, 3.0, .9, 2.2), ('window', 6.45, 7.15, .9, 2.2), ('window', 8.6, 9.4, 1.4, 2.2)])
        m.wall(f'Muro poniente {label}', 0, OUTER, OUTER, D - OUTER, z, z + CLEAR, storey, [('window', 1.4, 3.0, .9, 2.2)] if ground else [])
        m.wall(f'Muro oriente {label}', W - OUTER, OUTER, W, D - OUTER, z, z + CLEAR, storey, [('window', 1.0, 2.6, .9, 2.2)])
        m.wall(f'Tabique escalera {label}', 7.3, OUTER, 7.4, D - OUTER, z, z + CLEAR, storey, [('door', 2.1, 2.9, 0, 2.1, 'left', 1)])
        m.wall(f'Tabique servicio {label}', 7.4, 3.1, W - OUTER, 3.2, z, z + CLEAR, storey, [('door', 7.6, 8.3, 0, 2.1, 'right', 1)])
    m.wall('Tabique dormitorios', OUTER, 3.55, 5.2, 3.65, FLOOR, FLOOR + CLEAR, second)
    m.wall('Tabique pasillo', 5.2, OUTER, 5.3, D - OUTER, FLOOR, FLOOR + CLEAR, second, [('door', 2.5, 3.3, 0, 2.1, 'right', -1), ('door', 3.9, 4.7, 0, 2.1, 'left', -1)])
    # Stair: 15 risers of 18 cm, drawn as one stepped flight with a sloped soffit
    steps = [(3.2, 0)]
    for i in range(14):
        steps += [(3.2 + i * .26, (i + 1) * .18), (3.2 + (i + 1) * .26, (i + 1) * .18)]
    end = 3.2 + 14 * .26
    steps += [(end, 14 * .18 - .3), (3.2 + .42, 0)]
    m.solid('IfcStair', 'Escalera', steps, .96, (6.32, 0, 0), z=(1, 0, 0), x=(0, 1, 0), storey=first)
    # Gable roof: ridge along x, 30 degrees, 50 cm eaves
    slope, t, eave, base = math.tan(math.radians(30)), .16, .5, 2 * FLOOR
    ridge = base + slope * D / 2
    for name, sign in (('Faldón sur', 1), ('Faldón norte', -1)):
        y = lambda v: v if sign > 0 else D - v
        section = [(y(-eave), base - slope * eave), (y(D / 2), ridge), (y(D / 2), ridge + t / math.cos(math.radians(30))), (y(-eave), base - slope * eave + t / math.cos(math.radians(30)))]
        m.solid('IfcRoof', name, section, W + 2 * .4, (-.4, 0, 0), z=(1, 0, 0), x=(0, 1, 0), storey=roof)
    for name, x in (('Tímpano poniente', 0), ('Tímpano oriente', W - OUTER)):
        m.solid('IfcWall', name, [(0, base), (D, base), (D / 2, ridge)], OUTER, (x, 0, 0), z=(1, 0, 0), x=(0, 1, 0), storey=roof)
    m.box('IfcChimney', 'Chimenea', .35, 4.3, .95, 4.9, 0, ridge + .6, first)
    rooms = [(first, 0, '101', 'Estar comedor', (.2, .2, 6.2, 7)), (first, 0, '102', 'Cocina', (7.4, .2, 10.2, 3.1)), (first, 0, '103', 'Baño y lavadero', (7.4, 3.2, 10.2, 7)),
             (second, FLOOR, '201', 'Dormitorio 1', (.2, .2, 5.2, 3.55)), (second, FLOOR, '202', 'Dormitorio 2', (.2, 3.65, 5.2, 7)), (second, FLOOR, '203', 'Estudio', (7.4, .2, 10.2, 3.1)),
             (second, FLOOR, '204', 'Baño', (7.4, 3.2, 10.2, 7)), (second, FLOOR, '205', 'Pasillo', (5.3, .2, 7.3, 3.1))]
    for storey, z, number, label, (x0, y0, x1, y1) in rooms:
        m.box('IfcSpace', number, x0, y0, x1, y1, z, z + CLEAR, storey, LongName=label)
    furniture = [(first, 0, 'Sofá', 1.2, 4.9, 1.95, 6.7, .7), (first, 0, 'Mesa de centro', 2.5, 5.3, 3.1, 6.3, .4), (first, 0, 'Comedor', 2.2, 1.6, 4.4, 2.5, .75),
                 *[(first, 0, f'Silla {i}', x, y, x + .42, y + .42, .45) for i, (x, y) in enumerate([(2.4, 1.1), (3.1, 1.1), (3.8, 1.1), (2.4, 2.58), (3.1, 2.58), (3.8, 2.58)], 1)],
                 (first, 0, 'Mueble cocina', 9.6, .2, 10.2, 3.1, .9), (first, 0, 'Mueble bajo ventana', 7.6, .2, 9.6, .8, .9),
                 (second, FLOOR, 'Cama 1', .25, 1.2, 2.25, 2.8, .5), (second, FLOOR, 'Cama 2', .25, 5.1, 2.25, 6.5, .5), (second, FLOOR, 'Clóset 1', 3.2, 2.95, 5.15, 3.5, 2.3),
                 (second, FLOOR, 'Escritorio', 9.5, .5, 10.15, 2.6, .75)]
    for storey, z, name, x0, y0, x1, y1, h in furniture:
        m.box('IfcFurnishingElement', name, x0, y0, x1, y1, z, z + h, storey)
    for storey, z in ((first, 0), (second, FLOOR)):
        for name, x0, y0, x1, y1, h in (('WC', 8.5, 6.35, 8.9, 7, .4), ('Lavamanos', 7.5, 6.5, 8.1, 7, .85), ('Ducha', 9.3, 5.6, 10.2, 7, .1)):
            m.box('IfcSanitaryTerminal', name, x0, y0, x1, y1, z, z + h, storey)
    return m.text()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    data = build()
    if parser.parse_args().check:
        assert OUT.read_bytes() == data, f'{NAME} differs from its generator'
        print('PASS: two-storey example matches its generator')
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(data)
    print(OUT, len(data))


if __name__ == '__main__':
    main()
