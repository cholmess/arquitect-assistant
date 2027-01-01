"""Isolated process: compare two IFC versions, or join two changes of a third one."""
import base64
import json
import sys


def main():
    sys.setrecursionlimit(20000)
    from model_merge import InputError, compare, merge, read
    try:
        job = json.loads(sys.stdin.buffer.read())
        models = {k: read(base64.b64decode(v)) for k, v in job['models'].items()}
        if job['op'] == 'check':
            model = models['after']
            result = {'elements': sum(e.is_a('IfcElement') for e in model.objects.values()), 'schema': model.f.schema}
            if not result['elements']:
                raise InputError('El modelo no trae elementos de construcción.')
        elif job['op'] == 'compare':
            if models['before'].f.schema != models['after'].f.schema:
                raise InputError('Las dos versiones usan distintas versiones del formato IFC. Exporta en la misma que la versión vigente.')
            result = compare(models['before'], models['after'])
        else:
            plan, conflicts = merge(models['base'], models['proposed'], models['current'], job.get('choices'))
            result = {'conflicts': conflicts, 'pending': len(plan.unresolved)}
            if not plan.unresolved and job.get('write'):
                # The comparison needs the current model as it was, before writing into it.
                text = plan.apply()
                result['ifc'] = text
                result['compare'] = compare(read(base64.b64decode(job['models']['current'])), read(text))
        answer = {'ok': True, 'result': result}
    except InputError as exc:
        answer = {'ok': False, 'error': str(exc)}
    sys.stdout.write(json.dumps(answer, ensure_ascii=False))


if __name__ == '__main__':
    main()
