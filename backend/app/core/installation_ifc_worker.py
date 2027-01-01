"""Isolated process: proposed installations in, one IFC4 with nothing else out.

It shares the coordinates and the storeys of the architecture it was made for, so
a specialist opens both together and corrects this one in their own program.
"""
import json
import math
import sys

from plan_source_ifc_worker import Model

SYSTEMS = {'agua_fria': ('Agua fría', 'DOMESTICCOLDWATER'), 'agua_caliente': ('Agua caliente', 'DOMESTICHOTWATER'), 'alcantarillado': ('Alcantarillado', 'SEWAGE'), 'ventilacion_sanitaria': ('Ventilación de alcantarillado', 'VENT'),
           'gas': ('Gas', 'GAS'), 'electricidad': ('Electricidad', 'ELECTRICAL'), 'climatizacion': ('Climatización', 'AIRCONDITIONING'), 'ventilacion': ('Ventilación', 'EXHAUST')}


def run(data, seed):
    draft = {'project': data['project'], 'north_deg': None if not data['true_north'] else math.degrees(math.atan2(*data['true_north']))}
    m, f = Model(draft, seed), None
    f = m.f
    c, s = math.cos(math.radians(data['angle_deg'])), math.sin(math.radians(data['angle_deg']))
    world = lambda p: (p[0] * c - p[1] * s, p[0] * s + p[1] * c, *p[2:])
    storeys = [m.storey(level['name'], level['z']) for level in data['levels']]
    systems, materials = {}, {}
    for item in data['items']:
        storey, extra = storeys[item['level']], {}
        if item['predefined']:
            extra['PredefinedType'] = item['predefined']
        axis = item.get('axis')
        if axis:
            a, b = world(axis['a']), world(axis['b'])
            size = math.dist(a, b)
            z = [(q - p) / size for p, q in zip(a, b)]
            flat = math.hypot(z[0], z[1])
            x = (1., 0., 0.) if flat < .1 else (-z[1] / flat, z[0] / flat, 0.)
            r = axis['width'] / 2
            ring = [(r * math.cos(math.radians(t)), r * math.sin(math.radians(t))) for t in range(0, 360, 15)]
            made = m.solid(item['class'], item['name'], [ring], size, a, z=z, x=x, storey=storey, **extra)
            if item['nominal']:
                value = f.createIfcPropertySingleValue('NominalDiameter', None, f.createIfcPositiveLengthMeasure(item['nominal'] / 1000))
                f.createIfcRelDefinesByProperties(m.guid(), None, None, None, [made], f.createIfcPropertySet(m.guid(), None, 'Pset_PipeSegmentOccurrence', None, [value]))
        else:
            made = m.solid(item['class'], item['name'], [[world(p) for p in item['shape'][0][0]]], item['high'] - item['low'], (0, 0, item['low']), storey=storey, **extra)
        made.GlobalId = item['guid']
        made.Description = 'Propuesta automática para revisar'
        for service in item['services']:
            key = (service, item['circuit'].split(' ')[0] if service == 'electricidad' else '')
            systems.setdefault(key, []).append(made)
        if item['material']:
            materials.setdefault(item['material'], []).append(made)
    for (service, circuit), items in sorted(systems.items()):
        name, kind = SYSTEMS[service]
        group = f.create_entity('IfcDistributionCircuit' if circuit else 'IfcDistributionSystem', GlobalId=m.guid(), Name=circuit or name, PredefinedType=kind)
        f.createIfcRelAssignsToGroup(m.guid(), None, None, None, items, None, group)
    for name, items in sorted(materials.items()):
        f.createIfcRelAssociatesMaterial(m.guid(), None, None, None, items, f.createIfcMaterial(name))
    text = m.text()
    return text.replace('modelo-desde-plano.ifc', 'instalaciones-propuestas.ifc', 1)


if __name__ == '__main__':
    import hashlib
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (50, 50))
    resource.setrlimit(resource.RLIMIT_AS, (3 * 1024 ** 3, 3 * 1024 ** 3))
    try:
        raw = sys.stdin.buffer.read()
        result = {'ifc': run(json.loads(raw), hashlib.sha256(raw).hexdigest())}
    except Exception:
        result = {'error': 'No se pudo escribir el IFC de las instalaciones propuestas.'}
    print(json.dumps(result, ensure_ascii=False))
