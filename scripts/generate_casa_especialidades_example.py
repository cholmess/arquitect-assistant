"""Add a structure and installations to the fictional two-storey house.

    python scripts/generate_casa_especialidades_example.py           # rewrite the file
    python scripts/generate_casa_especialidades_example.py --check   # verify the committed file

Made up to try the specialty sheets. Nothing here was calculated: sizes, slopes
and circuits are only plausible, and must not be copied into a real project.
"""
import argparse
import math
import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
from generate_casa_dos_pisos_example import CLEAR, D, FLOOR, Model, OUTER, W, build

ROOT = Path(__file__).resolve().parents[1]
NAME = 'casa-especialidades.ifc'
OUT = ROOT / 'frontend/public/examples/casa-dos-pisos' / NAME
MM = .001


class House(Model):
    """The finished house, reopened to add elements with the same writer."""
    def __init__(self):
        self.count = 0
        self.f = ifcopenshell.file.from_string(build().decode())
        self.f.by_type('IfcProject')[0].Name = 'Casa de dos pisos con especialidades (ficticia)'
        self.context = self.f.by_type('IfcGeometricRepresentationContext', include_subtypes=False)[0]
        self.axes = self.frame((0, 0, 0))
        self.storeys = [(s, []) for s in self.f.by_type('IfcBuildingStorey')]
        self.systems, self.materials = {}, {}

    def guid(self):
        self.count += 1
        return ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL, f'edivetra-casa-especialidades/{self.count}').hex)

    def system(self, name, kind, circuit=False):
        self.systems[name] = (self.f.create_entity('IfcDistributionCircuit' if circuit else 'IfcDistributionSystem', GlobalId=self.guid(), Name=name, PredefinedType=kind), [])
        return name

    def join(self, item, systems=(), material=None):
        for name in systems:
            self.systems[name][1].append(item)
        if material:
            self.materials.setdefault(material, []).append(item)
        return item

    def rod(self, kind, name, a, b, outline, storey, systems=(), material=None, **extra):
        """Straight element between two points; the outline is drawn across it."""
        d = [q - p for p, q in zip(a, b)]
        size = math.sqrt(sum(v * v for v in d))
        z = [v / size for v in d]
        x = (1, 0, 0) if abs(z[2]) > .9 else (-z[1] / math.hypot(z[0], z[1]), z[0] / math.hypot(z[0], z[1]), 0)
        return self.join(self.solid(kind, name, outline, size, a, z=z, x=x, storey=storey, **extra), systems, material)

    def pipe(self, name, points, diameter, storey, systems, material, nominal=None, kind='Ifc{}Segment', family='Pipe'):
        ring = [(diameter / 2 * math.cos(math.radians(a)), diameter / 2 * math.sin(math.radians(a))) for a in range(0, 360, 15)]
        rows = [self.rod(kind.format(family), f'{name} {n}', a, b, ring, storey, systems, material) for n, (a, b) in enumerate(zip(points, points[1:]), 1)]
        for row in rows if nominal else ():
            value = self.f.createIfcPropertySingleValue('NominalDiameter', None, self.f.createIfcPositiveLengthMeasure(nominal))
            self.f.createIfcRelDefinesByProperties(self.guid(), None, None, None, [row], self.f.createIfcPropertySet(self.guid(), None, 'Pset_PipeSegmentOccurrence', None, [value]))
        for n, p in enumerate(points[1:-1], 1):
            r = diameter * .6
            self.join(self.box(f'Ifc{family}Fitting', f'{name} codo {n}', p[0] - r, p[1] - r, p[0] + r, p[1] + r, p[2] - r, p[2] + r, storey, PredefinedType='BEND'), systems, material)

    def item(self, kind, name, x, y, z, size, storey, systems=(), **extra):
        w, d, h = size
        return self.join(self.box(kind, name, x - w / 2, y - d / 2, x + w / 2, y + d / 2, z, z + h, storey, **extra), systems)

    def text(self):
        for group, items in self.systems.values():
            self.f.createIfcRelAssignsToGroup(self.guid(), None, None, None, items, None, group)
        for name, items in self.materials.items():
            self.f.createIfcRelAssociatesMaterial(self.guid(), None, None, None, items, self.f.createIfcMaterial(name))
        for storey, items in self.storeys:
            if items:
                self.f.createIfcRelContainedInSpatialStructure(self.guid(), None, None, None, items, storey)
        self.f.header.file_name.name = NAME
        self.f.header.file_name.time_stamp = '2026-12-31T00:00:00'
        return self.f.to_string().encode()


def structure(m, first, second, roof):
    f, concrete = m.f, 'Hormigón armado'
    bearing = [w for w in f.by_type('IfcWall') if w.Name.startswith(('Muro', 'Tabique escalera'))]
    flag = f.createIfcPropertySet(m.guid(), None, 'Pset_WallCommon', None, [f.createIfcPropertySingleValue('LoadBearing', None, f.createIfcBoolean(True))])
    f.createIfcRelDefinesByProperties(m.guid(), None, None, None, bearing, flag)
    rect = lambda b, h: [(-b / 2, -h / 2), (b / 2, -h / 2), (b / 2, h / 2), (-b / 2, h / 2)]
    for level, z in ((first, 0), (second, FLOOR)):
        top = z + CLEAR
        m.rod('IfcBeam', f'Viga estar {top:.1f}', (OUTER, 3.6, top - .15), (7.3, 3.6, top - .15), rect(.2, .3), level, material=concrete)
        m.rod('IfcBeam', f'Viga transversal {top:.1f}', (5.25, 3.7, top - .125), (5.25, D - OUTER, top - .125), rect(.15, .25), level, material=concrete)
    for n, x in enumerate((1.1, 6.1), 1):
        m.box('IfcColumn', f'Pilar terraza {n}', x - .1, -2.1, x + .1, -1.9, -.05, 2.3, first)
        m.join(m.storeys[0][1][-1], material=concrete)
        m.join(m.box('IfcFooting', f'Zapata {n}', x - .35, -2.35, x + .35, -1.65, -.75, -.35, first, PredefinedType='PAD_FOOTING'), material=concrete)
    m.rod('IfcBeam', 'Viga terraza', (1.0, -2, 2.4), (6.2, -2, 2.4), rect(.2, .2), first, material=concrete)
    for name, a, b in (('sur', (-.1, .1), (W + .1, .1)), ('norte', (-.1, D - .1), (W + .1, D - .1)), ('poniente', (.1, .3), (.1, D - .3)), ('oriente', (W - .1, .3), (W - .1, D - .3)), ('escalera', (7.35, .3), (7.35, D - .3))):
        m.rod('IfcFooting', f'Cimiento {name}', (*a, -.5), (*b, -.5), rect(.4, .6), first, material=concrete, PredefinedType='STRIP_FOOTING')
    line = lambda a, b: f.createIfcPolyline([f.createIfcCartesianPoint(a), f.createIfcCartesianPoint(b)])
    us = [f.createIfcGridAxis(t, line((x, -3.), (x, D + 1)), True) for t, x in (('1', .1), ('2', 5.25), ('3', 7.35), ('4', W - .1))]
    vs = [f.createIfcGridAxis(t, line((-1., y), (W + 1, y)), True) for t, y in (('A', .1), ('B', 3.6), ('C', D - .1))]
    grid = f.create_entity('IfcGrid', GlobalId=m.guid(), Name='Ejes', ObjectPlacement=f.createIfcLocalPlacement(None, m.axes), UAxes=us, VAxes=vs)
    first[1].append(grid)


def water(m, first, second):
    cold, hot = m.system('Agua fría', 'DOMESTICCOLDWATER'), m.system('Agua caliente', 'DOMESTICHOTWATER')
    ppr = 'PPR'
    under, wall = -.3, .6
    m.item('IfcFlowMeter', 'Medidor', 9.0, -2.6, under - .1, (.4, .25, .2), first, [cold], PredefinedType='WATERMETER')
    m.pipe('AF arranque', [(9.0, -2.45, under), (9.0, 5.0, under), (9.0, 5.0, wall)], 25 * MM, first, [cold], ppr, 25 * MM)
    m.item('IfcValve', 'Llave de paso general', 9.0, -.6, under - .05, (.12, .12, .1), first, [cold], PredefinedType='ISOLATING')
    m.pipe('AF baño 1', [(9.0, 5.0, wall), (9.0, 6.3, wall), (7.8, 6.3, wall)], 20 * MM, first, [cold], ppr, 20 * MM)
    m.pipe('AF calefón', [(9.0, 5.0, wall), (10.05, 5.0, wall), (10.05, 4.0, wall), (10.05, 4.0, 1.3)], 20 * MM, first, [cold], ppr, 20 * MM)
    m.pipe('AF cocina', [(9.0, .9, under), (9.4, .9, under), (9.4, .9, wall)], 20 * MM, first, [cold], ppr, 20 * MM)
    m.pipe('AF montante', [(9.0, 6.3, wall), (9.0, 6.3, FLOOR + wall)], 20 * MM, first, [cold], ppr, 20 * MM)
    m.pipe('AF baño 2', [(9.0, 6.3, FLOOR + wall), (7.8, 6.3, FLOOR + wall)], 20 * MM, second, [cold], ppr, 20 * MM)
    m.pipe('AF ducha 2', [(9.0, 6.3, FLOOR + wall), (9.7, 6.3, FLOOR + wall)], 20 * MM, second, [cold], ppr, 20 * MM)
    m.pipe('AC salida calefón', [(9.9, 3.8, 1.3), (9.9, 3.8, wall), (9.9, 5.9, wall), (7.7, 5.9, wall), (7.7, 6.5, wall)], 20 * MM, first, [hot], ppr, 20 * MM)
    m.pipe('AC cocina', [(9.9, 3.8, wall), (9.9, .9, wall), (9.5, .9, wall)], 20 * MM, first, [hot], ppr, 20 * MM)
    m.pipe('AC montante', [(9.3, 5.9, wall), (9.3, 5.9, FLOOR + wall)], 20 * MM, first, [hot], ppr, 20 * MM)
    m.pipe('AC baño 2', [(9.3, 5.9, FLOOR + wall), (7.7, 5.9, FLOOR + wall), (7.7, 6.5, FLOOR + wall)], 20 * MM, second, [hot], ppr, 20 * MM)
    return cold, hot


def drainage(m, first, second):
    waste, rain = m.system('Alcantarillado', 'SEWAGE'), m.system('Aguas lluvias', 'STORMWATER')
    pvc = 'PVC sanitario'
    at = lambda x, y, z0, x0, y0, slope: (x, y, z0 - slope * (abs(x - x0) + abs(y - y0)))
    # Main run falls 2 % to the inspection chamber in the garden.
    start = (8.7, 6.0, -.35)
    main = [start, at(8.7, -1.5, -.35, 8.7, 6.0, .02)]
    m.pipe('UD colector', main, 110 * MM, first, [waste], pvc, 110 * MM)
    m.item('IfcDistributionChamberElement', 'Cámara de inspección 1', 8.7, -1.8, -1.1, (.6, .6, 1.1), first, [waste], PredefinedType='INSPECTIONCHAMBER')
    m.pipe('Lavamanos 1', [(7.8, 5.5, -.31), at(8.7, 5.5, -.31, 7.8, 5.5, .03)], 50 * MM, first, [waste], pvc, 50 * MM)
    m.pipe('Cocina', [(9.6, .5, -.44), at(8.7, .5, -.44, 9.6, .5, .03)], 75 * MM, first, [waste], pvc, 75 * MM)
    m.pipe('Descarga', [(8.7, 6.0, FLOOR - .3), start], 110 * MM, first, [waste], pvc, 110 * MM)
    m.pipe('WC 2', [(8.7, 6.6, FLOOR - .28), (8.7, 6.0, FLOOR - .292)], 110 * MM, second, [waste], pvc, 110 * MM)
    m.pipe('Lavamanos 2', [(7.8, 6.0, FLOOR - .265), (8.7, 6.0, FLOOR - .292)], 50 * MM, second, [waste], pvc, 50 * MM)
    m.item('IfcWasteTerminal', 'Pileta ducha 2', 9.7, 6.0, FLOOR - .1, (.12, .12, .1), second, [waste], PredefinedType='FLOORTRAP')
    m.pipe('Ducha 2', [(9.7, 6.0, FLOOR - .262), (8.7, 6.0, FLOOR - .292)], 50 * MM, second, [waste], pvc, 50 * MM)
    for n, x in enumerate((-.1, W + .1), 1):
        m.pipe(f'Bajada de aguas lluvias {n}', [(x, -.1, 5.2), (x, -.1, 0)], 75 * MM, first, [rain], pvc, 75 * MM)


def gas(m, first, cold, hot):
    net, copper = m.system('Gas', 'GAS'), 'Cobre tipo L'
    m.item('IfcFlowMeter', 'Medidor de gas', 10.7, 1.0, .5, (.3, .35, .4), first, [net], PredefinedType='GASMETER')
    m.pipe('Gas principal', [(10.7, 1.2, .4), (10.7, 4.0, .4), (10.15, 4.0, .4), (10.15, 4.0, 1.3)], 22.2 * MM, first, [net], copper)
    m.pipe('Gas cocina', [(10.7, 1.7, .4), (10.0, 1.7, .4)], 15.9 * MM, first, [net], copper)
    m.item('IfcValve', 'Llave de corte', 10.4, 1.7, .35, (.08, .08, .1), first, [net], PredefinedType='GASTAP')
    m.item('IfcBoiler', 'Calefón', 10.0, 3.9, 1.3, (.35, .3, .7), first, [net, cold, hot], PredefinedType='WATER')


def electricity(m, first, second):
    light, plugs, force, link = (m.system(n, k, True) for n, k in (('C1', 'LIGHTING'), ('C2', 'ELECTRICAL'), ('C3', 'ELECTRICAL'), ('Alimentador', 'ELECTRICAL')))
    m.item('IfcElectricDistributionBoard', 'TDA', 7.23, 1.4, 1.4, (.1, .4, .5), first, [link], PredefinedType='DISTRIBUTIONBOARD')
    for storey, z, lamps, switches, outlets in (
        (first, 0, [(2, 2), (4.6, 2), (3, 5.4), (6.3, 1.2), (8.8, 1.7), (8.8, 5)], [(6.4, .23), (7.43, 2.1), (7.63, 3.23)],
         [(.23, 1), (.23, 5.2), (2.4, 6.97), (5, 6.97), (7.27, .7)]),
        (second, FLOOR, [(2.6, 1.9), (2.6, 5.3), (6.3, 1.6), (8.8, 1.7), (8.8, 5)], [(5.17, 2.4), (5.17, 4.9), (7.43, 2.1), (7.63, 3.23)],
         [(.23, .8), (.23, 3.2), (.23, 4.6), (.23, 6.7), (10.17, 2.8), (5.33, .7)])):
        for n, (x, y) in enumerate(lamps, 1):
            m.item('IfcLightFixture', f'Centro {n}', x, y, z + 2.42, (.2, .2, .08), storey, [light], PredefinedType='POINTSOURCE')
        for n, (x, y) in enumerate(switches, 1):
            m.item('IfcSwitchingDevice', f'Interruptor {n}', x, y, z + 1.1, (.06, .06, .1), storey, [light], PredefinedType='TOGGLESWITCH')
        for n, (x, y) in enumerate(outlets, 1):
            m.item('IfcOutlet', f'Enchufe {n}', x, y, z + .3, (.06, .06, .1), storey, [plugs], PredefinedType='POWEROUTLET')
    for n, (x, y) in enumerate([(10.17, 1.3), (8.2, .23), (7.43, 4.2)], 1):
        m.item('IfcOutlet', f'Enchufe cocina {n}', x, y, 1.1, (.06, .06, .1), first, [force], PredefinedType='POWEROUTLET')
    m.item('IfcOutlet', 'Red estar', .23, 5.6, .3, (.06, .06, .1), first, PredefinedType='DATAOUTLET')
    m.pipe('Canalización C1', [(7.23, 1.4, 1.9), (7.23, 1.4, 2.45), (6.3, 1.4, 2.45), (6.3, 2, 2.45), (2, 2, 2.45)], 20 * MM, first, [light], 'PVC conduit', kind='Ifc{}Segment', family='CableCarrier')


def air(m, first, second, roof):
    split, extract = m.system('Climatización', 'AIRCONDITIONING'), m.system('Extracción baños', 'EXHAUST')
    m.item('IfcUnitaryEquipment', 'Split estar', .32, 3.9, 2.0, (.24, .8, .3), first, [split], PredefinedType='SPLITSYSTEM')
    m.item('IfcUnitaryEquipment', 'Condensadora', -.6, 3.9, 0, (.35, .85, .65), first, [split], PredefinedType='AIRCONDITIONINGUNIT')
    copper = 'Cobre aislado'
    m.pipe('Línea frigorífica', [(-.42, 3.9, .4), (-.15, 3.9, .4), (-.15, 3.9, 2.1), (.2, 3.9, 2.1)], 30 * MM, first, [split], copper)
    rect = [(-.1, -.05), (.1, -.05), (.1, .05), (-.1, .05)]
    z = FLOOR + 2.4
    m.item('IfcAirTerminal', 'Rejilla baño', 8.2, 4.6, z - .1, (.25, .25, .05), second, [extract], PredefinedType='GRILLE')
    m.rod('IfcDuctSegment', 'Ducto extracción', (8.2, 4.6, z), (W + .1, 4.6, z), rect, second, [extract], 'Acero galvanizado')
    m.item('IfcFan', 'Extractor', 9.6, 4.6, z - .1, (.3, .3, .2), second, [extract])


def make():
    m = House()
    first, second, roof = m.storeys
    structure(m, first, second, roof)
    cold, hot = water(m, first, second)
    drainage(m, first, second)
    gas(m, first, cold, hot)
    electricity(m, first, second)
    air(m, first, second, roof)
    return m.text()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    data = make()
    if parser.parse_args().check:
        assert OUT.read_bytes() == data, f'{NAME} differs from its generator'
        print('PASS: specialty example matches its generator')
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(data)
    print(OUT, len(data))


if __name__ == '__main__':
    main()
