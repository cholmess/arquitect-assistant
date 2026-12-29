"""Local process boundary for parsing IFC STEP metadata, without geometry."""
import json
import sys

def run():
    # Fail closed if this host cannot enforce the worker resource ceilings.
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(10,10))
    resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))
    import ifcopenshell
    raw=sys.stdin.buffer.read(16*1024*1024+1)
    if len(raw)>16*1024*1024:
        raise ValueError
    text=raw.decode('utf-8-sig')
    if not text.lstrip().startswith('ISO-10303-21;') or not text.rstrip().endswith('END-ISO-10303-21;'):
        raise ValueError
    model=ifcopenshell.file.from_string(text)
    spaces=model.by_type('IfcSpace')
    if len(spaces)>2000:
        return {'error':'Máximo 2000 IfcSpace por versión.'}
    return {'schema':model.schema,'spaces':[
        {'guid':s.GlobalId,'id':s.Name,'label':s.LongName,'step_id':s.id()} for s in spaces
    ]}
if __name__=='__main__':
    try:
        print(json.dumps(run(),ensure_ascii=False))
    except Exception:
        print(json.dumps({'error':'IFC STEP no compatible o inválido; se requiere IfcOpenShell local.'}))
