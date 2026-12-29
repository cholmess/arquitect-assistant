"""Byte-preserving ATTRIB adapter for approved equipment-field closure.

Scope: explicit top-level named INSERT in exactly one declared Model/paper
layout, stable literal equipment ID and mapped literal value/unit attributes.
Reuses cad_revision's strict group-pair parser and native ezdxf audit/re-read.
Never serializes a source drawing or alters coordinates, block schema or IDs.
"""
import math
import re

from app.core import cad_revision

TAG=re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
HANDLE=re.compile(r"[0-9A-Fa-f]{1,16}\Z")


def tag(value):
    return isinstance(value,str) and TAG.fullmatch(value) is not None


def _literal(value):
    from app.core.release_closure import safe_text
    return (safe_text(value,160) and value.isprintable() and
            not any(x in value for x in ("%<",">%","%%","\\")))


def _data_free(entity):
    return not getattr(entity,"has_extension_dict",False) and not any(getattr(entity,k,None) for k in
                   ("xdata","appdata","reactors","extension_dict","proxy_graphic"))


def _finite(values):
    return all(math.isfinite(float(v)) and abs(float(v))<=1e9 for v in values)


def _layer_visible(doc,name):
    try:layer=doc.layers.get(name)
    except Exception:return False
    return not layer.is_off() and not layer.is_frozen() and bool(layer.dxf.plot) and layer.transparency==0


def _visible(doc,entity,parent=None):
    d=entity.dxf
    if d.get("invisible",0) or d.hasattr("transparency"):
        return False
    layer=d.layer
    if parent is not None and layer=="0":layer=parent.dxf.layer
    return _layer_visible(doc,layer)


def _block(doc,name):
    try:b=doc.blocks.get(name)
    except Exception as exc:raise ValueError("Definición de bloque DXF ausente.") from exc
    if (b is None or name.startswith("*") or b.block.dxf.flags & (4|8|16|32|64)
            or b.block.dxf.get("xref_path","") or not _data_free(b.block) or not _data_free(b.block_record)):
        raise ValueError("Bloque externo, dinámico o con dependencias no verificables.")
    return b


def _single_insert(doc,entity):
    d=entity.dxf
    sx,sy,sz=(d.get(k,1) for k in ("xscale","yscale","zscale"))
    return (entity.mcount==1 and d.get("row_count",1)==1 and d.get("column_count",1)==1 and _data_free(entity) and _visible(doc,entity) and
            _finite([sx,sy,sz,d.rotation,*d.insert]) and sx>0 and sy>0 and sz>0
            and math.isclose(sx,sy,rel_tol=1e-9,abs_tol=0) and math.isclose(sx,sz,rel_tol=1e-9,abs_tol=0)
            and d.extrusion.isclose((0,0,1)))


def _text_metadata(attr):
    d=attr.dxf
    if (not _data_free(attr) or getattr(attr,"has_embedded_mtext_entity",False)
            or d.get("attribute_type",1)!=1 or not _literal(d.text) or not tag(d.tag) or not _finite([*d.insert,d.height,d.width,d.rotation,d.oblique])
            or d.height<=0 or d.width<=0 or d.halign not in (0,1,2,4) or d.valign not in (0,1,2,3)
            or d.get("text_generation_flag",0) or d.get("thickness",0)
            or not d.extrusion.isclose((0,0,1))):
        return False
    if d.halign or d.valign:
        return d.hasattr("align_point") and _finite(d.align_point)
    return True


def _eligible_attr(doc,attr,parent):
    return (_text_metadata(attr) and not attr.dxf.flags and _visible(doc,attr,parent)
            and HANDLE.fullmatch(attr.dxf.handle or "") is not None and doc.entitydb.get(attr.dxf.handle) is attr)


def _field_definition(defs,name,doc,parent):
    matching=defs.get(name.casefold(),[])
    if len(matching)!=1:
        raise ValueError("ATTDEF de campo ambiguo o ausente.")
    d=matching[0].dxf
    # Empty definition default is valid; actual instance must be literal.
    default=d.text
    if (not _data_free(matching[0]) or getattr(matching[0],"has_embedded_mtext_entity",False)
            or d.get("attribute_type",1)!=1 or default and not _literal(default) or d.flags or d.halign not in (0,1,2,4)
            or not _visible(doc,matching[0],parent)):
        raise ValueError("ATTDEF oculto, especial o con campo dependiente.")
    return matching[0]


class DxfArtifact:
    def __init__(self,data,mapping):
        self.data=data;self.mapping=mapping
        self.doc,self.lines,self.pairs=cad_revision.parse(data)
        # No field evaluator is available. A field in another layout, block or
        # object can depend on the literal attribute and re-evaluate at open.
        # Refuse even an otherwise valid raw-copy if a field is present.
        if any((code==0 and value.upper() in ("FIELD","FIELDLIST")) or "%<" in value or ">%" in value for code,value in self.pairs):
            raise ValueError("DXF contiene campos/dependencias no verificadas; requiere revisión CAD nativa.")
        self.offsets=cad_revision.attrib_offsets(self.pairs)
        # Record all explicit handle pointers (including XDATA 1005). Editing
        # an attribute referenced from another entity may leave a dependency
        # stale, even though the copied raw pointer is unchanged.
        self.referenced_handles={value.strip().upper() for code,value in self.pairs
                                 if 320<=code<=369 or 390<=code<=399 or code in (480,481,1005)}
        if self.doc.header.get("$ATTDISP",0)!=0:
            raise ValueError("Modo global de visibilidad de atributos no normal.")
        name=mapping["layout"]
        try:self.layout=self.doc.layouts.get(name)
        except KeyError as exc:raise ValueError("Layout DXF declarado no existe.") from exc
        if self.layout.name!=name:
            raise ValueError("Nombre exacto de layout DXF requerido.")
        self.block_name=mapping["block"].casefold()
        self.definition=_block(self.doc,mapping["block"])
        # No nested geometry/attributes or external dependencies in target.
        if any(e.dxftype()=="INSERT" for e in self.definition):
            raise ValueError("Bloque de equipo anidado no editable.")
        if any(e.dxftype() in {"IMAGE","WIPEOUT","OLE2FRAME","PDFUNDERLAY","DWFUNDERLAY","DGNUNDERLAY","ACAD_PROXY_ENTITY","ACAD_TABLE","DIMENSION","MULTILEADER","MLEADER"}
               or getattr(e,"proxy_graphic",None) for e in self.definition):
            raise ValueError("Bloque de equipo con objeto/dependencia visual no verificable.")
        self.defs={}
        for e in self.definition.query("ATTDEF"):
            self.defs.setdefault(e.dxf.tag.casefold(),[]).append(e)
            if (not _data_free(e) or getattr(e,"has_embedded_mtext_entity",False)
                    or e.dxf.get("attribute_type",1)!=1 or e.dxf.text and not _literal(e.dxf.text)):
                raise ValueError("Definición de equipo contiene campo dependiente.")
        if any(len(v)!=1 for v in self.defs.values()):
            raise ValueError("ATTDEF duplicados en definición de equipo.")
        self._check_layout_scope()
        self.ids={}
        for ins in self.layout.query("INSERT"):
            if ins.dxf.name.casefold()!=self.block_name:continue
            attrs={}
            for a in ins.attribs:
                attrs.setdefault(a.dxf.tag.casefold(),[]).append(a)
                # Even unselected attributes cannot contain executable/formula
                # references that may recalculate from a modified attribute.
                if not _data_free(a) or getattr(a,"has_embedded_mtext_entity",False) or a.dxf.get("attribute_type",1)!=1 or a.dxf.text and not _literal(a.dxf.text):
                    raise ValueError("Bloque de equipo contiene campo dependiente o fórmula.")
            if any(len(v)!=1 for v in attrs.values()):
                raise ValueError("ATTRIB duplicados en bloque de equipo.")
            keys=attrs.get(mapping["id_tag"].casefold(),[])
            if len(keys)!=1 or not _literal(keys[0].dxf.text):
                raise ValueError("ID de equipo ausente o ambiguo en bloque declarado.")
            self.ids.setdefault(keys[0].dxf.text,[]).append((ins,attrs))
        self.outside_scope=sum(1 for lay in self.doc.layouts if lay.name!=self.layout.name
                               for e in lay.query("INSERT") if e.dxf.name.casefold()==self.block_name)

    def _check_layout_scope(self):
        # Detect target nested in any reachable block, and xrefs whose contents
        # are absent. Unrelated ordinary nested geometry is not edited.
        seen=set();pending=[(e.dxf.name,0) for e in self.layout.query("INSERT")]
        while pending:
            name,depth=pending.pop();key=name.casefold()
            if key==self.block_name and depth:
                raise ValueError("Bloque declarado también aparece anidado en el layout.")
            marker=(key,bool(depth))
            if marker in seen:continue
            seen.add(marker)
            if len(seen)>2000 or depth>50:
                raise ValueError("Dependencias de bloque DXF demasiado complejas.")
            b=_block(self.doc,name)
            pending.extend((e.dxf.name,depth+1) for e in b.query("INSERT"))

    def _attr(self,ins,attrs,tag_name):
        _field_definition(self.defs,tag_name,self.doc,ins)
        found=attrs.get(tag_name.casefold(),[])
        if len(found)!=1 or not _eligible_attr(self.doc,found[0],ins):
            raise ValueError("ATTRIB ausente, duplicado, invisible, no imprimible o no literal.")
        a=found[0];offset=self.offsets.get(a.dxf.handle.upper())
        if a.dxf.handle.upper() in self.referenced_handles:
            raise ValueError("ATTRIB referenciado por otro registro DXF; dependencia no verificable.")
        if offset is None or self.pairs[offset]!=(1,a.dxf.text):
            raise ValueError("ATTRIB raw no verificable como valor literal único.")
        return a,offset

    def cell(self,local_id,binding):
        matches=self.ids.get(local_id,[])
        if len(matches)!=1:
            raise ValueError("ID de equipo no localizado unívocamente.")
        ins,attrs=matches[0]
        if not _single_insert(self.doc,ins) or HANDLE.fullmatch(ins.dxf.handle or "") is None:
            raise ValueError("INSERT de equipo oculto, array, escala no uniforme o dependiente.")
        identity,_=self._attr(ins,attrs,self.mapping["id_tag"])
        value,offset=self._attr(ins,attrs,binding["attribute_tag"])
        unit_source="declared_fixed_unit";unit_handle=None
        if "unit_tag" in binding:
            u,_=self._attr(ins,attrs,binding["unit_tag"])
            unit=u.dxf.text;unit_source=binding["unit_tag"];unit_handle=u.dxf.handle
        else:unit=binding["fixed_unit"]
        if identity.dxf.text!=local_id:
            raise ValueError("Identidad de equipo cambió.")
        return {"layout":self.layout.name,"block":ins.dxf.name,"insert_handle":ins.dxf.handle,
                "id_attribute_handle":identity.dxf.handle,"attribute_handle":value.dxf.handle,"attribute_tag":value.dxf.tag,
                "unit_attribute_handle":unit_handle,"position":list(value.dxf.insert),
                "observed":value.dxf.text,"observed_unit":unit,"unit_source":unit_source,"group_index":offset,
                "record":ins.dxf.handle,"column":value.dxf.tag,"value_kind":"literal_attrib"}

    def edit_reason(self,binding,new):
        return None if _literal(new) else "dxf_new_value_not_literal"

    def patch(self,proposals):
        chosen={}
        for p in proposals:
            binding=self.mapping["fields"][p["field"]]
            observed=self.cell(p["local_id"],binding)
            if (not _literal(p["new"]) or p["old"]!=observed["observed"]
                    or any(p.get(k)!=v for k,v in observed.items())):
                raise ValueError("Propuesta DXF obsoleta o no literal.")
            idx=observed["group_index"];require_unique=idx not in chosen
            if not require_unique:raise ValueError("Más de un cambio usa el mismo ATTRIB.")
            chosen[idx]=p
        updated=list(self.lines)
        for idx,p in chosen.items():
            raw=updated[2*idx+1];ending=raw[len(raw.rstrip("\r\n")):]
            updated[2*idx+1]=p["new"]+ending
        data="".join(updated).encode("utf-8")
        # Re-read via strict parser and check every raw line including EOL,
        # whitespace and group codes outside exact approved group-1 values.
        check=DxfArtifact(data,self.mapping);allowed_indices={2*k+1 for k in chosen}
        if check.lines!=updated or len(check.lines)!=len(self.lines) or any(
            new!=old for i,(old,new) in enumerate(zip(self.lines,check.lines)) if i not in allowed_indices):
            raise ValueError("Cambio DXF fuera de valores ATTRIB aprobados.")
        for p in proposals:
            reread=check.cell(p["local_id"],self.mapping["fields"][p["field"]])
            expected={k:v for k,v in self.cell(p["local_id"],self.mapping["fields"][p["field"]]).items()}
            expected["observed"]=p["new"]
            if reread!=expected:raise ValueError("Relectura DXF no conserva identidad, geometría y valor.")
        return data
