"""Canonical direct-IFC modelspace evidence (no overlay operations).

The expected multiset comes from independently extracted source geometry.
Actual modelspace is re-read in isolated CAD worker. Handle, order, file hash and
STEP id are deliberately not content identity; source hashes are separately
checked against historical source bindings. This is not a CAD plot equivalence.
"""
import math

from app.core.cad_revision import proposal_id
from app.core import office_titleblock as tb


def _number(value):
    v=float(value)
    if not math.isfinite(v) or abs(v)>1e9:raise ValueError("Coordenada de modelo previa fuera de límites.")
    rounded=round(v,9)
    return 0.0 if rounded==0 else rounded


def _point(value):
    if len(value) not in (2,3) or len(value)==3 and abs(float(value[2]))>1e-9:
        raise ValueError("Modelo IFC directo previo debe ser plano XY.")
    return [_number(value[0]),_number(value[1])]


def _line(layer,guid,a,b):
    # Direction is immaterial for a continuous IFC line; duplicates retained.
    return ["LINE",layer,guid,*sorted((_point(a),_point(b)))]


def _label(guid,value,at,height):
    return ["TEXT","ARQUITECTURA_ROOM_TAGS",guid,value,_point(at),_number(height)]


def _hash(records):
    # Sorting retains multiplicity; no source file hash, handles or STEP id.
    return proposal_id({"schema":"native-ifc-model-evidence/v1","entities":sorted(records)})


def expected_model_sha256(elements,labels):
    records=[]
    for e in elements:
        layer=e['discipline']+'_'+e['type'].upper()
        records.extend(_line(layer,str(e['guid'] or ''),a,b) for a,b in e['segments'])
    for room in labels:
        x,y=room['anchor_m'];h=room['text_height_m']
        for value,delta in [(room['name'],.65*h),(room['label'],-.65*h)]:
            records.append(_label(str(room['guid']),value,(x,y+delta),h))
    return _hash(records)


def _actual_source(e,source_bindings):
    if not e.has_xdata("ARQUITECT") or set(e.xdata.data)!={"ARQUITECT"}:
        raise ValueError("Entidad IFC previa sin procedencia original exclusiva ARQUITECT.")
    tags=list(e.get_xdata("ARQUITECT"))
    if ([t.code for t in tags]!=[1000,1000,1071] or tags[0].value not in source_bindings.values()
            or not isinstance(tags[1].value,str) or not isinstance(tags[2].value,int) or tags[2].value<=0):
        raise ValueError("Procedencia de entidad IFC previa no coincide con fuentes históricas.")
    return tags[1].value


def _appearance(doc,e,kind):
    from app.core.plan_compiler import COLORS
    tb._no_extras(e,allow_source_xdata=True)
    d=e.dxf;name=d.layer
    if kind=="TEXT":
        if name!="ARQUITECTURA_ROOM_TAGS":raise ValueError("Capa de etiqueta previa no coincide.")
        expected_color=7
    else:
        candidates=[disc for disc in COLORS if name.startswith(disc+"_")]
        if len(candidates)!=1:raise ValueError("Capa IFC previa no identificada.")
        expected_color=COLORS[candidates[0]]
    layer=doc.layers.get(name)
    if (layer.is_off() or layer.is_frozen() or not layer.dxf.plot or layer.transparency!=0 or layer.dxf.color!=expected_color
            or layer.dxf.linetype.casefold()!="continuous" or layer.dxf.lineweight!=-3 or layer.dxf.hasattr("true_color")
            or d.get("color",256)!=256 or d.hasattr("true_color") or d.get("linetype","BYLAYER").casefold()!="bylayer"
            or d.get("lineweight",-1)!=-1 or d.get("ltscale",1)!=1):
        raise ValueError("Apariencia/capa de entidad de modelo IFC previa cambió.")


def actual_model_sha256(doc,source_bindings):
    records=[]
    if doc.units!=6:raise ValueError("Modelo IFC previo debe estar en metros.")
    for e in doc.modelspace():
        kind=e.dxftype()
        if kind not in ("LINE","TEXT"):raise ValueError("Modelo IFC previo contiene geometría ajena.")
        guid=_actual_source(e,source_bindings);_appearance(doc,e,kind)
        d=e.dxf
        if kind=="LINE":
            records.append(_line(d.layer,guid,d.start,d.end))
        else:
            style=doc.styles.get(d.style).dxf
            if (d.style.casefold()!="standard" or str(style.font).casefold() not in ("txt","txt.shx","")
                    or style.bigfont or style.height or style.flags or style.generation_flags or style.oblique or style.width!=1.0
                    or d.halign!=1 or d.valign!=2 or d.rotation or d.oblique or d.width!=1
                    or d.get("text_generation_flag",0) or _point(d.insert)!=_point(d.align_point)):
                raise ValueError("Etiqueta IFC previa no conserva geometría/estilo de compilación.")
            records.append(_label(guid,d.text,d.align_point,d.height))
    return _hash(records)
