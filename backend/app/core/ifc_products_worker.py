"""Local bounded IFC product metadata and explicit placement reader (no geometry kernel)."""
import json
import math
import re
import sys
from decimal import Decimal,localcontext
from collections import Counter, defaultdict
if __package__:
    from .ifc_product_scope import BASE_CLASSES,DEFAULT_PROFILE,AUTHORED_PROFILE,classes_for
else:
    from ifc_product_scope import BASE_CLASSES,DEFAULT_PROFILE,AUTHORED_PROFILE,classes_for

MAX_BYTES = 16 * 1024 * 1024
MAX_PRODUCTS = 3000
MAX_ROOTS = 250000
MAX_EDGES = 400000
MAX_FACTS = 100000
MAX_TEXT = 512
GUID = re.compile(r"[0-3][0-9A-Za-z_$]{21}\Z")
LENGTH_NAMES = {"Width", "Height", "Length", "Depth", "Diameter", "NominalDiameter", "OverallWidth",
                "OverallHeight", "OverallDepth", "Thickness", "NetWidth", "NetHeight"}
SI_PREFIX = {"EXA": 1e18, "PETA": 1e15, "TERA": 1e12, "GIGA": 1e9, "MEGA": 1e6,
             "KILO": 1e3, "HECTO": 1e2, "DECA": 10, None: 1., "DECI": .1, "CENTI": .01,
             "MILLI": .001, "MICRO": 1e-6, "NANO": 1e-9, "PICO": 1e-12,
             "FEMTO": 1e-15, "ATTO": 1e-18}
SPATIAL = ("IfcSpace", "IfcBuildingStorey", "IfcBuilding", "IfcSite")


class ProductInputError(ValueError):
    """Only fixed, user-facing validation messages from our own bounds."""


def valid_value(x):
    return type(x) in (float, int) and math.isfinite(x)


def safe_str(x):
    return x if isinstance(x, str) and len(x) <= MAX_TEXT and all(c.isprintable() for c in x) else None


def by_type(model, cls):
    try:
        return model.by_type(cls)
    except RuntimeError:  # schema does not contain this class
        return []


def entity_ref(entity):
    return {"step_id": entity.id(), "ifc_class": entity.is_a(),
            "guid": safe_str(getattr(entity, "GlobalId", None)),
            "name": safe_str(getattr(entity, "Name", None))}


# IFC conversion factors can be explicitly represented by a length measure
# or a typed ratio in IfcMeasureWithUnit. A name such as FOOT is never a factor.
CONVERSION_FACTOR_TYPES = {
    "IfcLengthMeasure", "IfcPositiveLengthMeasure", "IfcNonNegativeLengthMeasure",
    "IfcRatioMeasure", "IfcPositiveRatioMeasure",
}
DIMENSION_FIELDS = ("LengthExponent","MassExponent","TimeExponent","ElectricCurrentExponent",
                    "ThermodynamicTemperatureExponent","AmountOfSubstanceExponent","LuminousIntensityExponent")
LENGTH_DIMENSION = (1,0,0,0,0,0,0)
MAX_UNIT_CHAIN = 12


def _unit_resolution(unit, seen=None):
    """Validate a bounded length-only unit chain ending in explicit SI metre.

    Decimal uses parsed numeric representations, not original STEP lexemes.
    Reject offset subclasses, cycles, absent/wrong dimensions and unsupported
    numeric selects; no fallback based on unit names or other project units.
    """
    try:
        if unit is None or getattr(unit,"UnitType",None)!="LENGTHUNIT":return None
        seen=set() if seen is None else seen
        step=unit.id()
        if type(step)!=int or step<=0 or step in seen or len(seen)>=MAX_UNIT_CHAIN:return None
        seen=seen|{step}
        if unit.is_a()=="IfcSIUnit" and unit.Name=="METRE":
            f=SI_PREFIX.get(unit.Prefix)
            if f is None:return None
            exact=Decimal(str(f))
            return exact,[{"unit_step_id":step,"ifc_class":"IfcSIUnit","unit_type":"LENGTHUNIT",
                           "name":"METRE","prefix":safe_str(unit.Prefix),"metres_per_unit_decimal":str(exact)}]
        # Exact class excludes IfcConversionBasedUnitWithOffset even when its
        # offset is zero. Non-linear or affine transforms are out of scope.
        if unit.is_a()!="IfcConversionBasedUnit":return None
        dimensions=unit.Dimensions
        if dimensions is None or dimensions.is_a()!="IfcDimensionalExponents" or dimensions.id()<=0:return None
        exponents=tuple(getattr(dimensions,k,None) for k in DIMENSION_FIELDS)
        if any(type(x)!=int for x in exponents) or exponents!=LENGTH_DIMENSION:return None
        conversion=unit.ConversionFactor
        if conversion is None or conversion.is_a()!="IfcMeasureWithUnit" or conversion.id()<=0:return None
        wrapped=conversion.ValueComponent
        if wrapped is None or wrapped.is_a() not in CONVERSION_FACTOR_TYPES:return None
        value=wrapped.wrappedValue
        if not valid_value(value) or value<=0:return None
        component=conversion.UnitComponent
        underlying=_unit_resolution(component,seen)
        if underlying is None:return None
        factor,chain=underlying
        with localcontext() as ctx:
            # Max 12 finite IEEE numbers × <=17 significant parsed digits.
            ctx.prec=256
            result=factor*Decimal(str(value))
        if not result.is_finite() or not Decimal("1e-15")<=result<=Decimal("1e15"):return None
        return result,[{"unit_step_id":step,"ifc_class":"IfcConversionBasedUnit","unit_type":"LENGTHUNIT",
                        "name":safe_str(unit.Name),"dimensions_step_id":dimensions.id(),
                        "dimension_exponents":list(exponents),"conversion_factor_step_id":conversion.id(),
                        "factor_ifc_type":wrapped.is_a(),"factor_raw_numeric_repr":str(value),
                        "component_unit_step_id":component.id(),"metres_per_unit_decimal":str(result)},*chain]
    except (AttributeError,TypeError,ValueError,RuntimeError,ArithmeticError):
        return None


def _resolved(unit,cache=None):
    if cache is None or unit is None:return _unit_resolution(unit)
    try:step=unit.id()
    except (AttributeError,TypeError,RuntimeError):return None
    if step not in cache:cache[step]=_unit_resolution(unit)
    return cache[step]


def unit_factor(unit,seen=None):
    resolved=_unit_resolution(unit,seen)
    return float(resolved[0]) if resolved is not None else None


def exact_unit_factor(unit,seen=None):
    resolved=_unit_resolution(unit,seen)
    return resolved[0] if resolved is not None else None


def project_unit(model,unit_cache=None):
    projects = by_type(model, "IfcProject")
    if len(projects) != 1 or not projects[0].UnitsInContext:
        return None, {"status": "missing_or_ambiguous_project_units"}
    assignment = projects[0].UnitsInContext
    units = [u for u in assignment.Units if getattr(u, "UnitType", None) == "LENGTHUNIT"]
    if len(units) != 1:
        return None, {"status": "missing_or_ambiguous_length_unit", "assignment_step_id": assignment.id()}
    unit = units[0]
    resolved=_resolved(unit,unit_cache)
    factor=float(resolved[0]) if resolved is not None else None
    return unit, {"status": "explicit" if factor else "unsupported_length_unit",
                  "assignment_step_id": assignment.id(), "unit_step_id": unit.id(),
                  "ifc_class": unit.is_a(), "name": safe_str(getattr(unit, "Name", None)),
                  "prefix": safe_str(getattr(unit, "Prefix", None)), "metres_per_unit": factor,
                  **({"conversion_chain":resolved[1],"metres_per_unit_decimal":str(resolved[0])} if resolved is not None and unit.is_a()=="IfcConversionBasedUnit" else {})}


def as_dimension(owner, scope, name, value, source, project_length, explicit_unit=None,unit_cache=None):
    if not valid_value(value):
        return None
    unit = explicit_unit if explicit_unit is not None else project_length
    resolved=_resolved(unit,unit_cache)
    exact_factor=resolved[0] if resolved is not None else None
    factor=float(exact_factor) if exact_factor is not None else None
    converted = value * factor if factor is not None else None
    if converted is not None and not math.isfinite(converted):
        converted = None
    # Exact semantic label, never infer size from custom property or geometric context.
    named_dimension=name in LENGTH_NAMES
    return {"scope": scope, "owner_step_id": owner.id(), "name": name,
            "semantic_status":"named_dimension" if named_dimension else "other_typed_length",
            "raw_value": value, "raw_numeric_repr":str(value), "metres_per_unit_decimal":str(exact_factor) if exact_factor is not None else None, "value_m": converted,
            "value_status":("positive" if value>0 else "non_positive_length") if named_dimension else "typed_finite_value",
            "unit_status": ("explicit_property_unit" if explicit_unit is not None else "explicit_project_unit") if factor else "unresolved",
            "unit_step_id": unit.id() if unit is not None else None,
            **({"unit_conversion_chain":resolved[1]} if resolved is not None and unit.is_a()=="IfcConversionBasedUnit" else {}), **source}


def facts(owner, scope, property_definitions, project_length, type_rel_id=None,unit_cache=None):
    result = []
    omitted_labels = invalid_values = 0
    for attr in ("OverallWidth", "OverallHeight"):
        raw=getattr(owner,attr,None)
        if raw is None:continue
        v = as_dimension(owner, scope, attr, raw,
                         {"kind": "attribute", "value_step_id": owner.id(), "type_relation_step_id": type_rel_id,
                          "value_ifc_type":"IfcPositiveLengthMeasure"}, project_length,unit_cache=unit_cache)
        if v:result.append(v)
        else:invalid_values+=1
    for rel_id, definition in property_definitions:
        props = []
        if definition.is_a("IfcElementQuantity"):
            props = [q for q in definition.Quantities if q.is_a("IfcQuantityLength")]
        elif definition.is_a("IfcPropertySet"):
            props = [q for q in definition.HasProperties if q.is_a("IfcPropertySingleValue")
                     and q.NominalValue is not None and q.NominalValue.is_a() in ("IfcLengthMeasure", "IfcPositiveLengthMeasure", "IfcNonNegativeLengthMeasure")]
        for prop in props:
            label=safe_str(prop.Name)
            if not label:
                omitted_labels+=1
                continue
            is_quantity=prop.is_a("IfcQuantityLength")
            value = prop.LengthValue if is_quantity else prop.NominalValue.wrappedValue
            v = as_dimension(owner, scope, label, value, {
                "kind": "quantity_length" if is_quantity else "property_length",
                "value_ifc_type": "IfcLengthMeasure" if is_quantity else prop.NominalValue.is_a(),
                "set_step_id": definition.id(), "set_name": safe_str(definition.Name), "value_step_id": prop.id(),
                "property_relation_step_id": rel_id, "type_relation_step_id": type_rel_id
            }, project_length, prop.Unit,unit_cache)
            if v:result.append(v)
            else:invalid_values+=1
    if len(result) > 200:
        raise ProductInputError("Límite de hechos dimensionales por producto excedido.")
    return result,omitted_labels,invalid_values


def placement(product, factor):
    """Compose standard local placements, no mapped geometry/fallback or georeferencing."""
    if factor is None:
        return {"status": "unit_unresolved"}
    import numpy as np
    chain, seen, steps = [], set(), []
    obj = getattr(product, "ObjectPlacement", None)
    if obj is None:
        return {"status": "missing"}
    try:
        while obj:
            if obj.is_a() != "IfcLocalPlacement" or obj.id() in seen or len(seen) >= 64:
                raise ValueError
            seen.add(obj.id())
            a = obj.RelativePlacement
            if a is None or a.is_a() not in ("IfcAxis2Placement3D", "IfcAxis2Placement2D"):
                raise ValueError
            coords = a.Location.Coordinates
            two = a.is_a() == "IfcAxis2Placement2D"
            if len(coords) != (2 if two else 3) or not all(valid_value(v) and abs(v) <= 1e9 for v in coords):
                raise ValueError
            origin = np.array((*coords, 0.) if two else coords, dtype=float)
            ref = a.RefDirection
            axis = None if two else a.Axis
            x = np.array(ref.DirectionRatios if ref else ((1., 0.) if two else (1., 0., 0.)), dtype=float)
            if two and x.shape == (2,):
                x = np.array((*x, 0.))
            z = np.array(axis.DirectionRatios if axis else (0., 0., 1.), dtype=float)
            if x.shape != (3,) or z.shape != (3,) or not np.isfinite(x).all() or not np.isfinite(z).all():
                raise ValueError
            xn, zn = np.linalg.norm(x), np.linalg.norm(z)
            if not (1e-12 < xn < 1e12 and 1e-12 < zn < 1e12):
                raise ValueError
            x, z = x/xn, z/zn
            x = x - np.dot(x, z) * z
            if np.linalg.norm(x) < 1e-10:
                raise ValueError
            x /= np.linalg.norm(x)
            y = np.cross(z, x)
            t = np.eye(4); t[:3, :3] = np.column_stack([x, y, z]); t[:3, 3] = origin
            chain.append(t)
            steps.append({"local_placement_step_id": obj.id(), "relative_placement_step_id": a.id(),
                          "location_step_id": a.Location.id(), "ref_direction_step_id": ref.id() if ref else None,
                          "axis_step_id": axis.id() if axis else None, "ifc_default_axes": not ref or (not two and not axis)})
            obj = obj.PlacementRelTo
        transform = np.eye(4)
        for t in reversed(chain):
            transform = transform @ t
        xyz = transform[:3, 3] * factor
        if not np.isfinite(xyz).all() or max(abs(v) for v in xyz) > 1e5:
            raise ValueError
        upright = bool(np.allclose(transform[:3, 2], [0., 0., 1.], rtol=0, atol=1e-8))
        rotation = math.degrees(math.atan2(transform[1, 0], transform[0, 0])) if upright else None
        return {"status": "explicit_local_chain", "origin_m": xyz.tolist(), "upright_xy": upright,
                "rotation_deg": rotation, "chain": steps}
    except (ValueError, AttributeError, TypeError, OverflowError, ArithmeticError):
        return {"status": "unsupported_or_invalid_placement"}


def extract(model,profile=DEFAULT_PROFILE):
    classes=classes_for(profile)
    metadata_only=profile==AUTHORED_PROFILE
    roots = by_type(model, "IfcRoot")
    if len(roots) > MAX_ROOTS:
        raise ProductInputError("Modelo demasiado complejo para registro de productos.")
    counts = Counter(getattr(r, "GlobalId", None) for r in roots)
    candidates = {}
    for cls in classes:
        for product in by_type(model, cls):
            candidates[product.id()] = product
            if len(candidates) > MAX_PRODUCTS:
                raise ProductInputError("Máximo 3000 productos por modelo; divide la fuente.")
    direct, parent, types, props, refs, boundaries = (defaultdict(list) for _ in range(6))
    edges = 0
    for cls, related, target, index in (
        ("IfcRelContainedInSpatialStructure","RelatedElements","RelatingStructure",direct),
        ("IfcRelAggregates","RelatedObjects","RelatingObject",parent),
        ("IfcRelDefinesByType","RelatedObjects","RelatingType",types),
        ("IfcRelDefinesByProperties","RelatedObjects","RelatingPropertyDefinition",props),
        ("IfcRelReferencedInSpatialStructure","RelatedElements","RelatingStructure",refs),
    ):
        for rel in by_type(model, cls):
            t = getattr(rel, target, None)
            if not t:
                continue
            for entity in getattr(rel, related, ()) or ():
                edges += 1
                if edges > MAX_EDGES:
                    raise ProductInputError("Límite de relaciones IFC excedido.")
                keep = entity.id() in candidates or (index is parent and any(entity.is_a(s) for s in SPATIAL))
                if keep:
                    # IFC4 IfcPropertySetDefinitionSet is non-entity list in some producers; skip ambiguous select.
                    if hasattr(t, "is_a") and t.id() > 0:
                        index[entity.id()].append((rel.id(), t))
    for rel in by_type(model, "IfcRelSpaceBoundary"):
        e = rel.RelatedBuildingElement
        if e and e.id() in candidates and rel.RelatingSpace:
            edges += 1
            if edges > MAX_EDGES:
                raise ProductInputError("Límite de relaciones IFC excedido.")
            boundaries[e.id()].append((rel.id(), rel.RelatingSpace))
    unit_cache={}
    project_length, unit_report = project_unit(model,unit_cache)
    factor = unit_report.get("metres_per_unit")
    rows, fact_count = [], 0

    def identity(e):
        g = getattr(e, "GlobalId", None)
        return "unique" if isinstance(g, str) and GUID.fullmatch(g) and counts[g] == 1 else "invalid_or_ambiguous"

    def relationship_rows(items):
        return [{"relation_step_id": rid, "target": {**entity_ref(e), "identity_status": identity(e)}} for rid, e in sorted(items, key=lambda x:(x[0],x[1].id()))]

    def level_path(entity):
        path, visited = [], set()
        while entity is not None:
            if entity.id() in visited or len(visited) >= 32:
                return None, path, "invalid_or_ambiguous_spatial_ancestry"
            visited.add(entity.id())
            if entity.is_a("IfcBuildingStorey"):
                return entity, path, "explicit"
            rels = parent.get(entity.id(), [])
            if len(rels) != 1:
                return None, path, "missing_or_ambiguous_spatial_ancestry"
            rid, ancestor = rels[0]
            if not any(ancestor.is_a(s) for s in SPATIAL):
                return None, path, "unsupported_spatial_ancestry"
            path.append({"relation_step_id": rid, "from_step_id": entity.id(), "to_step_id": ancestor.id()})
            entity = ancestor
        return None, path, "missing_spatial_ancestry"

    for step, product in sorted(candidates.items()):
        containment = direct.get(step, [])
        room = storey = None
        ancestry = []
        spatial_status = "missing_containment"
        if len(containment) == 1:
            _, spatial = containment[0]
            room = spatial if spatial.is_a("IfcSpace") else None
            if any(spatial.is_a(s) for s in SPATIAL):
                storey, ancestry, spatial_status = level_path(spatial)
            else:
                spatial_status = "unsupported_spatial_containment"
        elif containment:
            spatial_status = "ambiguous_containment"
        t = types.get(step, [])
        type_refs = relationship_rows(t)
        for ref, (_, typ) in zip(type_refs, sorted(t,key=lambda x:(x[0],x[1].id()))):
            ref["target"].update({"element_type":safe_str(getattr(typ,"ElementType",None)),
                                  "predefined_type":safe_str(getattr(typ,"PredefinedType",None)),
                                  "operation_type":safe_str(getattr(typ,"OperationType",None)),
                                  "construction_type":safe_str(getattr(typ,"ConstructionType",None))})
        dimensions,omitted_labels,invalid_values = facts(product, "occurrence", props.get(step, []), project_length,unit_cache=unit_cache)
        # Preserve every type assignment as evidence; only a unique one is used for dimensions.
        if len(t) == 1:
            rid, typ = t[0]
            type_sets = [(None, definition) for definition in getattr(typ, "HasPropertySets", ()) or ()]
            type_facts,type_omitted,type_invalid=facts(typ, "type", type_sets, project_length, rid,unit_cache)
            dimensions += type_facts;omitted_labels+=type_omitted;invalid_values+=type_invalid
        fact_count += len(dimensions)
        if fact_count > MAX_FACTS:
            raise ProductInputError("Límite de hechos dimensionales excedido.")
        p = {**entity_ref(product), "identity_status": identity(product),
             "tag": safe_str(getattr(product, "Tag", None)), "description": safe_str(getattr(product, "Description", None)),
             "object_type": safe_str(getattr(product, "ObjectType", None)),
             "predefined_type": safe_str(getattr(product, "PredefinedType", None)),
             "type_status": "explicit" if len(t)==1 else "missing_or_ambiguous",
             "type_assignments": type_refs,
             "omitted_length_labels":omitted_labels,"invalid_length_values":invalid_values,
             "dimensions": sorted(dimensions, key=lambda d:(d["scope"],d["value_step_id"],d["name"],d.get("property_relation_step_id") or 0)),
             "spatial": {"status": spatial_status, "containment": relationship_rows(containment),
                         "storey": {**entity_ref(storey),"identity_status":identity(storey)} if storey else None,
                         "room": {**entity_ref(room),"identity_status":identity(room)} if room else None,
                         "storey_ancestry": ancestry,
                         "space_boundaries": relationship_rows(boundaries.get(step,[])),
                         "spatial_references": relationship_rows(refs.get(step,[]))},
             "placement": {"status":"not_requested_metadata_scope"} if metadata_only else placement(product, factor)}
        rows.append(p)
    report={"ifc_schema":model.schema, "length_unit":unit_report, "product_classes":list(classes),
            "products":rows}
    if metadata_only:
        observed=by_type(model,"IfcElement")
        excluded=Counter(e.is_a() for e in observed if e.id() not in candidates)
        report.update(scope_profile=profile,scope_coverage={"observed_ifc_elements":len(observed),"included_occurrences":len(candidates),
                      "excluded_occurrences":sum(excluded.values()),"excluded_classes":dict(sorted(excluded.items())),
                      "placement_extraction_requested":False})
    return report


def stable_tag(value):
    # Exact parsed Tag only; no case-folding, normalization, trimming or
    # alias inference. Abstain on whitespace-edge/empty or unsupported text.
    return value if safe_str(value) and value.strip()==value and bool(value) else None


def global_tag_index(model,register):
    """Count occurrence Tags across all IfcProduct, including IfcProxy.

    IfcTypeProduct.Tag belongs to the separate type namespace.
    """
    wanted={stable_tag(p["tag"]) for p in register["products"]}
    wanted.discard(None)
    index={tag:{"count":0,"examples":[]} for tag in sorted(wanted)}
    products=by_type(model,"IfcProduct")
    if len(products)>MAX_ROOTS:raise ProductInputError("Límite de ocurrencias para índice Tag excedido.")
    for e in sorted(products,key=lambda x:x.id()):
        tag=stable_tag(getattr(e,"Tag",None))
        if tag not in index:continue
        entry=index[tag];entry["count"]+=1
        if len(entry["examples"])<4:
            entry["examples"].append({**entity_ref(e),"in_scope":False})
    included={p["step_id"] for p in register["products"]}
    for value in index.values():
        value["examples"].sort(key=lambda r:r["step_id"])
        for row in value["examples"]:row["in_scope"]=row["step_id"] in included
    return {"ifc_elements_scanned":sum(e.is_a("IfcElement") for e in products),"ifc_products_scanned":len(products),"tags":index}


def main(profile=DEFAULT_PROFILE,identity_index=False):
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU,(30,30))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except ImportError:
        pass
    import ifcopenshell
    raw = sys.stdin.buffer.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:
        raise ProductInputError("IFC vacío o supera 16 MB.")
    source=raw.decode("utf-8-sig")
    if not source.lstrip().startswith("ISO-10303-21;") or not source.rstrip().endswith("END-ISO-10303-21;"):
        raise ProductInputError("Solo IFC STEP de texto.")
    model=ifcopenshell.file.from_string(source)
    result=extract(model,profile)
    if identity_index:result={"register":result,"identity_index":global_tag_index(model,result)}
    payload=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    if len(payload)>40*1024*1024:
        raise ProductInputError("Registro de productos supera el límite de salida.")
    sys.stdout.buffer.write(payload)

def run_worker(profile=DEFAULT_PROFILE,identity_index=False):
    try:
        main(profile,identity_index)
    except ProductInputError as exc:
        print(json.dumps({"error":str(exc)}, ensure_ascii=False))
    except Exception:
        print(json.dumps({"error":"IFC STEP inválido o extracción de productos no compatible."}))


if __name__ == "__main__":
    run_worker()
