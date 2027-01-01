"""Isolated process: one IFC model in, the measures of each of its elements out.

Every measure comes from the geometry, so two versions are always measured the
same way. A wall counts one face without its openings; a slab, what is seen from
above; a pipe, its length. What has no useful measure is only counted.
"""
import base64
import json
import sys

import numpy as np

# Class (with its subclasses), name and unit. The first match is used.
KINDS = (('IfcWall', 'Muros', 'm²'), ('IfcSlab', 'Losas', 'm²'), ('IfcRoof', 'Cubiertas', 'm²'), ('IfcCovering', 'Revestimientos', 'm²'), ('IfcSpace', 'Recintos', 'm²'),
         ('IfcDoor', 'Puertas', 'm²'), ('IfcWindow', 'Ventanas', 'm²'), ('IfcColumn', 'Pilares', 'm³'), ('IfcBeam', 'Vigas', 'm³'), ('IfcFooting', 'Fundaciones', 'm³'), ('IfcPile', 'Pilotes', 'm³'),
         ('IfcPipeSegment', 'Tuberías', 'm'), ('IfcDuctSegment', 'Ductos', 'm'), ('IfcCableCarrierSegment', 'Canalizaciones', 'm'), ('IfcCableSegment', 'Cables', 'm'), ('IfcRailing', 'Barandas', 'm'),
         ('IfcStair', 'Escaleras', ''), ('IfcRamp', 'Rampas', ''), ('IfcSanitaryTerminal', 'Artefactos sanitarios', ''), ('IfcOutlet', 'Enchufes', ''), ('IfcLightFixture', 'Luminarias', ''), ('IfcSwitchingDevice', 'Interruptores', ''),
         ('IfcElectricDistributionBoard', 'Tableros', ''), ('IfcValve', 'Válvulas', ''), ('IfcFurnishingElement', 'Muebles', ''))


def kind_of(element):
    if element.is_a('IfcSlab') and element.PredefinedType == 'ROOF':
        return 'Cubiertas', 'm²'
    for name, label, unit in KINDS:
        try:
            if element.is_a(name):
                return label, unit
        except RuntimeError:  # A class that this version of the format does not have.
            continue
    return None


def faces(mesh):
    """Area vector of each triangle: its direction is the normal."""
    p = mesh['v'][mesh['f']]
    return np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) / 2


def one_face(vectors):
    """A wall has two big parallel faces; the rest are its ends and the sides of its openings."""
    size = np.linalg.norm(vectors, axis=1)
    side = (size > 1e-9) & (np.abs(vectors[:, 2]) < .2 * size)
    if not side.any():
        return 0.
    size, angle = size[side], np.degrees(np.arctan2(vectors[side, 1], vectors[side, 0])) % 180
    best = max(float(size[np.minimum(np.abs(angle - a), 180 - np.abs(angle - a)) < 3].sum()) for a in np.unique(np.round(angle)))
    total = float(size.sum())
    return (best if best > .5 * total else total) / 2  # A curved wall has no single direction.


def measure(mesh, label, unit, element, scale):
    if unit == 'm³':
        p = mesh['v'][mesh['f']] - mesh['v'][0]
        return abs(float(np.einsum('ij,ij->i', p[:, 0], np.cross(p[:, 1], p[:, 2])).sum())) / 6
    if unit == 'm':
        v = mesh['v'] - mesh['v'].mean(axis=0)
        along = v @ np.linalg.svd(v, full_matrices=False)[2][0]
        return float(np.ptp(along))
    vectors = faces(mesh)
    if label in ('Puertas', 'Ventanas'):
        size = [getattr(element, k, None) for k in ('OverallWidth', 'OverallHeight')]
        if all(size):
            return float(size[0] * size[1]) * scale ** 2
        across = np.ptp(mesh['v'], axis=0)
        return float(np.hypot(across[0], across[1]) * across[2])
    if label == 'Muros' or label == 'Revestimientos' and np.abs(vectors[:, 2]).sum() < np.abs(vectors[:, :2]).sum():
        return one_face(vectors)
    size = np.linalg.norm(vectors, axis=1)
    return float(size[vectors[:, 2] > .2 * size].sum())


def read(f):
    import ifcopenshell.util.unit as unit
    from change_plan_worker import read_meshes
    scale, found = unit.calculate_unit_scale(f), {}
    for mesh in read_meshes(f):
        element = f.by_id(mesh['step'])
        kind = kind_of(element)
        if kind:
            found[mesh['guid']] = [kind[0], kind[1], round(measure(mesh, *kind, element, scale), 4) if kind[1] else None]
    # A stair or a roof may be only the sum of its parts.
    for element in f.by_type('IfcElement'):
        kind = kind_of(element)
        if kind and not kind[1] and element.GlobalId not in found:
            found[element.GlobalId] = [*kind, None]
    return found


def main():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (110, 110))
    resource.setrlimit(resource.RLIMIT_AS, (4 * 1024 ** 3, 4 * 1024 ** 3))
    sys.setrecursionlimit(20000)
    import change_plan_worker
    import model_merge
    try:
        job = json.loads(sys.stdin.buffer.read())
        answer = {'ok': True, 'result': read(model_merge.read(base64.b64decode(job['models']['model'])).f)}
    except (change_plan_worker.InputError, model_merge.InputError) as exc:
        answer = {'ok': False, 'error': str(exc)}
    except Exception:
        answer = {'ok': False, 'error': 'No se pudo medir este modelo.'}
    sys.stdout.write(json.dumps(answer, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
