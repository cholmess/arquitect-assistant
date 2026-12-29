"""Explicit unique IfcSpace aggregation ancestry; no elevation inference."""
from collections import Counter,defaultdict
import re

GUID=re.compile(r"[0-3][0-9A-Za-z_$]{21}\Z")
MAX_DEPTH=32


def unique_guid(entity,counts):
    value=getattr(entity,"GlobalId",None)
    return isinstance(value,str) and bool(GUID.fullmatch(value)) and counts[value]==1


def spatial_node(entity):
    return entity is not None and (entity.is_a("IfcSpatialStructureElement") or entity.is_a("IfcSpatialElement") or entity.is_a("IfcProject"))

def identity(entity):
    value=getattr(entity,"GlobalId",None)
    return {"step_id":entity.id(),"guid":value if isinstance(value,str) and len(value)<=22 and value.isprintable() else None,"type":entity.is_a()}


class SpaceAncestry:
    """Resolve ONLY IfcSpace -> [IfcSpace ...] -> IfcBuildingStorey.

    A relationship/name/coordinate guess never acts as ancestry. Conflicting
    nesting or direct-containment statements on spaces block that space.
    Every aggregation hop in an included element is exact STEP+GUID evidence.
    """
    def __init__(self,model,guid_counts,base_edges,max_edges):
        self.guid_counts=guid_counts;self.parents=defaultdict(list);self.competing=set();self.cache={};self.storey_cache={};self.containments=defaultdict(list)
        edges=base_edges
        for rel in model.by_type("IfcRelAggregates"):
            for child in rel.RelatedObjects or ():
                edges+=1
                if edges>max_edges:raise ValueError("Límite agregado de relaciones de ascendencia IFC excedido.")
                if spatial_node(child):self.parents[child.id()].append((rel,rel.RelatingObject))
        try:nests=model.by_type("IfcRelNests")
        except RuntimeError:nests=[]
        for rel in nests:
            for child in rel.RelatedObjects or ():
                edges+=1
                if edges>max_edges:raise ValueError("Límite agregado de relaciones de ascendencia IFC excedido.")
                if spatial_node(child):self.competing.add(child.id())
        # Already counted in base_edges; other relationship semantics are not
        # interchangeable with aggregation. Explicit parallel containment on
        # a space is conservatively unbound even if it appears to agree.
        for rel in model.by_type("IfcRelContainedInSpatialStructure"):
            for child in rel.RelatedElements or ():
                if spatial_node(child):self.competing.add(child.id())
                if child.is_a("IfcElement"):
                    # Keep malformed target=None as a competing declaration;
                    # never silently discard a second containment statement.
                    self.containments[child.id()].append((rel,rel.RelatingStructure))
        self.aggregation_and_nesting_edges=edges-base_edges

    def containment(self,key):
        rows=self.containments.get(key,[])
        if not rows:return "missing_direct_containment",None,None
        if len(rows)!=1:return "ambiguous_direct_containment",None,None
        rel,target=rows[0]
        if target is None:return "missing_containment_target",rel,None
        if not unique_guid(rel,self.guid_counts):return "containment_relationship_guid_unverified",rel,target
        return "unique_containment",rel,target

    def storey_guard(self,storey):
        """The selected storey is the boundary for inclusion, not a license
        to ignore a cycle/competing parent that goes through that boundary.
        Follow only explicit spatial/project aggregate parents above it for
        integrity, never infer that those ancestors add eligible elements.
        An absent parent at the top is allowed (partial IFC exports)."""
        key=storey.id()
        if key in self.storey_cache:return self.storey_cache[key]
        current=storey;seen=set();chain=[]
        def done(reason):
            result={"status":reason,"aggregation_chain":chain}
            self.storey_cache[key]=result
            return result
        while True:
            if current.id() in seen:return done("terminal_storey_ancestry_cycle")
            if len(seen)>=MAX_DEPTH:return done("terminal_storey_ancestry_depth_exceeded")
            seen.add(current.id())
            if not unique_guid(current,self.guid_counts):return done("terminal_storey_ancestor_guid_unverified")
            if current.id() in self.competing:return done("terminal_storey_competing_nesting_or_containment")
            parents=self.parents.get(current.id(),[])
            if not parents:return done("unique_terminal_storey_boundary")
            if len(parents)!=1:return done("terminal_storey_ambiguous_aggregation")
            rel,parent=parents[0]
            if parent is None:return done("terminal_storey_missing_aggregation_parent")
            if not unique_guid(rel,self.guid_counts):return done("terminal_storey_relationship_guid_unverified")
            if not spatial_node(parent) or parent.is_a("IfcSpace") or parent.is_a("IfcSpatialZone"):
                return done("terminal_storey_unsupported_spatial_parent")
            chain.append({"child":identity(current),"aggregation_relationship":identity(rel),"parent":identity(parent)})
            current=parent

    def resolve(self,target):
        key=target.id()
        if key in self.cache:return self.cache[key]
        seen=set();chain=[];current=target
        def done(reason,storey=None):
            result={"status":reason,"aggregation_chain":chain}
            if storey is not None:result["storey"]=identity(storey)
            self.cache[key]=result
            return result
        if not current.is_a("IfcSpace"):return done("not_ifcspace_target")
        while True:
            if current.id() in seen:return done("space_ancestry_cycle")
            if len(seen)>=MAX_DEPTH:return done("space_ancestry_depth_exceeded")
            seen.add(current.id())
            if not unique_guid(current,self.guid_counts):return done("space_or_storey_guid_unverified")
            if current.is_a("IfcBuildingStorey"):
                guard=self.storey_guard(current)
                if guard["status"]!="unique_terminal_storey_boundary":return done(guard["status"])
                return done("unique_explicit_storey_ancestor",current)
            if not current.is_a("IfcSpace"):return done("unsupported_spatial_parent_type")
            if current.id() in self.competing:return done("competing_space_containment_or_nesting")
            parents=self.parents[current.id()]
            if not parents:return done("missing_space_aggregation")
            if len(parents)!=1:return done("ambiguous_space_aggregation")
            rel,parent=parents[0]
            if parent is None:return done("missing_aggregation_parent")
            if not unique_guid(rel,self.guid_counts):return done("aggregation_relationship_guid_unverified")
            if not (parent.is_a("IfcSpace") or parent.is_a("IfcBuildingStorey")):return done("unsupported_spatial_parent_type")
            chain.append({"child":identity(current),"aggregation_relationship":identity(rel),"parent":identity(parent)})
            current=parent

    def census(self,elems):
        counts=Counter();containment_counts=Counter();floors=Counter();classes=defaultdict(Counter);direct=Counter()
        for k,e in elems.items():
            status,_,target=self.containment(k)
            containment_counts[status]+=1
            if status!="unique_containment":continue
            if target.is_a("IfcBuildingStorey"):
                if self.storey_guard(target)["status"]=="unique_terminal_storey_boundary":direct[target.id()]+=1
                continue
            outcome=self.resolve(target);counts[outcome["status"]]+=1
            if outcome["status"]=="unique_explicit_storey_ancestor":
                sid=outcome["storey"]["step_id"];floors[sid]+=1;classes[sid][e.is_a()]+=1
        return counts,floors,classes,containment_counts,direct
