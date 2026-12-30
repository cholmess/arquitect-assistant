"""Inventory-only prior selection worklist, never a new declaration."""
from collections import Counter, defaultdict

from app.core import large_selected_ifc_views as views

work=views.work
require=work.require
proposal_id=views.proposal_id
REQUEST="large-selected-ifc-selection-transfer-request/v1"
REPORT="large-selected-ifc-selection-transfer-worklist/v2"
ANCESTRY_ABSTENTION="large-selected-ifc-authored-storey-ancestry-abstention/v1"
MAX_REQUEST=4096
MAX_REPORT=4*1024**2
LIMITATIONS=[
    "Supplied canonical inventory records and prior declaration only. Original IFC bytes were not reread or authenticated; hashes bind supplied records, not source truth.",
    "Candidate requires a unique exact GUID/class and authored storey and membership ancestry. Source-local STEP may differ; GUID continuity is not proof of object equivalence.",
    "No geometry, alignment, frame, engineering, or revision equality comparison. Missing means not observed in supplied inventory, not deleted.",
    "No selection or new declaration is generated. Individually review each candidate and explicitly declare fresh source, storey, role, frame, cut/band and plan. No approval or prior decisions transfer.",
]


def _storey_ref(ref):
    require(work.exact(ref,("step_id","guid")) and views._step(ref["step_id"]) and views._guid(ref["guid"]),
            "Exact storey GUID/STEP required.")
    return ref


def _chain(chain,start,terminal=None):
    require(isinstance(chain,list) and len(chain)<=31 and (terminal is None or bool(chain)),
            "Malformed authored aggregation chain.")
    current=start; steps={start["step_id"]}; semantic=[]
    for hop in chain:
        require(work.exact(hop,("child","aggregation_relationship","parent")),"Malformed ancestry hop.")
        child,rel,parent=(views._identity(hop[k],unique=True) for k in ("child","aggregation_relationship","parent"))
        require(child==current and rel["type"]=="IfcRelAggregates"
                and parent["step_id"] not in steps and parent["step_id"]!=rel["step_id"],
                "Inconsistent authored ancestry.")
        steps.add(parent["step_id"]);current=parent
        semantic.append({k:{p:hop[k][p] for p in ("guid","type")} for k in hop})
    if terminal is not None:require(current==terminal,"Ancestry does not end at chosen storey.")
    return semantic


def _inventory(raw):
    i=work.decode(raw,views.MAX_INVENTORY)
    require(work.exact(i,("schema","status","source","ifc_schema","source_step_entities","unit_evidence",
                         "membership_worklist_sha256","storeys","spaces","nonopening_elements","counts",
                         "geometry_evaluated","selection_inferred","professional_approval","limitations","inventory_sha256"))
            and i["schema"]==views.INVENTORY and i["status"]=="explicit_occurrence_selection_required"
            and i["inventory_sha256"]==proposal_id({k:v for k,v in i.items() if k!="inventory_sha256"})
            and work.canonical(i)==raw and all(i[k] is False for k in ("geometry_evaluated","selection_inferred","professional_approval"))
            and i["limitations"]==views.LIMITATIONS and work.digest(i["membership_worklist_sha256"]),
            "Exact canonical unconfirmed source inventory required.")
    src=i["source"]
    require(work.exact(src,("name","bytes","sha256")) and isinstance(src["name"],str) and views.compiler.valid_name(src["name"])
            and type(src["bytes"]) is int and 0<src["bytes"]<=views.MAX_SOURCE and work.digest(src["sha256"]),
            "Invalid source inventory identity.")
    require(all(isinstance(i[k],list) and len(i[k])<=views.MAX_ELEMENTS for k in ("storeys","spaces","nonopening_elements")),
            "Inventory population invalid.")
    require(type(i["source_step_entities"]) is int and i["source_step_entities"]>0, "Invalid STEP population.")
    floors={};spaces={};idx=defaultdict(list);steps={};containment_targets={}
    # The same authored relationship has exactly one parent, and a claimed
    # unique ancestry cannot give one child two different parent witnesses.
    # Validate these across all supplied eligible chains, not only the chosen floor.
    import ifcopenshell
    try:schema=ifcopenshell.schema_by_name(i["ifc_schema"])
    except (RuntimeError,TypeError) as exc:raise ValueError("Unknown declared IFC schema.") from exc
    relation_parents={};child_parents={};terminal_roots=set();types={}
    def ancestors(typ):
        if typ not in types:
            try:
                node=schema.declaration_by_name(typ);seen=set()
                while node is not None:
                    require(hasattr(node,"supertype") and node.name() not in seen and len(seen)<64,"Invalid declared IFC entity class.")
                    seen.add(node.name());node=node.supertype()
                require(typ in seen,"Invalid declared IFC entity class.");types[typ]=seen
            except RuntimeError as exc:raise ValueError("Unknown declared IFC entity class.") from exc
        return types[typ]
    def observe_chain(chain,start,terminal=None):
        semantic=_chain(chain,start,terminal)
        for hop in chain:
            child,rel,parent=(hop[k] for k in ("child","aggregation_relationship","parent"))
            if terminal is None:
                kinds=ancestors(parent["type"])
                require(not kinds&{"IfcSpace","IfcSpatialZone"} and bool(kinds&{"IfcProject","IfcSpatialStructureElement","IfcSpatialElement"}),
                        "Unsupported declared terminal ancestry parent.")
            else:
                require(child["type"]=="IfcSpace" and parent["type"] in ("IfcSpace","IfcBuildingStorey"),"Unsupported declared space ancestry parent.")
            c,r,p=(node["step_id"] for node in (child,rel,parent))
            require(c!=r and relation_parents.setdefault(r,p)==p and child_parents.setdefault(c,(r,p))==(r,p),
                    "Contradictory declared aggregation relationship or child ancestry.")
        if terminal is None:terminal_roots.add(chain[-1]["parent"]["step_id"] if chain else start["step_id"])
        return semantic
    def record(row):
        info=views._identity(views.ident(row),unique=False)
        old=steps.setdefault(info["step_id"],info)
        require(old==info,"Contradictory STEP identity.")
    for f in i["storeys"]:
        require(work.exact(f,("step_id","guid","name","placement_origin_m","eligible_explicit_storey","terminal_storey_guard"))
                and views._step(f["step_id"]) and f["step_id"] not in floors
                and type(f["eligible_explicit_storey"]) is bool,"Invalid storey inventory.")
        floors[f["step_id"]]=f
        record({**views._storey_ref(f),"type":"IfcBuildingStorey"})
        if f["eligible_explicit_storey"]:
            _storey_ref(views._storey_ref(f));g=f["terminal_storey_guard"]
            require(work.exact(g,("status","aggregation_chain")) and g["status"]=="unique_terminal_storey_boundary",
                    "Unverified terminal storey.")
            observe_chain(g["aggregation_chain"],{**views._storey_ref(f),"type":"IfcBuildingStorey"})
            for h in g["aggregation_chain"]:
                for node in h.values():record(node)
    for s in i["spaces"]:
        require(work.exact(s,(*views.IDENTITY,"storey","aggregation_chain"))
                and views._identity(views.ident(s),unique=True)["type"]=="IfcSpace"
                and s["step_id"] not in spaces and s["step_id"] not in floors,"Invalid authored space.")
        ref=_storey_ref(s["storey"])
        require(ref["step_id"] in floors and views._storey_ref(floors[ref["step_id"]])==ref,"Unknown space storey.")
        ancestry=observe_chain(s["aggregation_chain"],views.ident(s),{**ref,"type":"IfcBuildingStorey"})
        spaces[s["step_id"]]=(s,ancestry);record(s)
        for h in s["aggregation_chain"]:
            for node in h.values():record(node)
    require(not terminal_roots.intersection(child_parents),"Contradictory declared terminal ancestry boundary.")
    counts=Counter();elements=set()
    for r in i["nonopening_elements"]:
        require(work.exact(r,(*views.IDENTITY,"identity_unique","representation_declared","membership","storey","space",
                              "containment_relationship","reason")) and type(r["identity_unique"]) is bool
                and type(r["representation_declared"]) is bool and r["step_id"] not in elements
                and r["step_id"] not in spaces and r["step_id"] not in floors,"Invalid occurrence inventory.")
        record(r);elements.add(r["step_id"]);idx[r["guid"]].append(r)
        kind=r["membership"]
        require(kind in (*views.MEMBERSHIP,"unresolved"),"Unknown membership kind.")
        counts[kind]+=1
        if kind=="unresolved":
            require(isinstance(r["reason"],str) and bool(r["reason"]) and r["storey"] is None and r["space"] is None,
                    "Unresolved occurrence cannot claim authored scope.")
            continue
        ref=_storey_ref(r["storey"])
        require(ref["step_id"] in floors and views._storey_ref(floors[ref["step_id"]])==ref
                and r["identity_unique"] is True and views._guid(r["guid"]) and r["reason"] is None,
                "Occurrence membership not evidenced.")
        rel=views._identity(r["containment_relationship"],unique=True)
        require(rel["type"]=="IfcRelContainedInSpatialStructure","Invalid containment relationship.")
        record(rel)
        target=r["storey"] if kind==views.MEMBERSHIP[0] else r["space"]
        require(isinstance(target,dict) and views._step(target.get("step_id")), "Missing containment target.")
        require(containment_targets.setdefault(rel["step_id"],target["step_id"])==target["step_id"],
                "Containment relationship has contradictory targets.")
        if kind==views.MEMBERSHIP[0]:require(r["space"] is None,"Direct membership contradicts space.")
        else:
            s=r["space"]
            require(work.exact(s,(*views.IDENTITY,"ancestry_sha256")) and views._step(s["step_id"])
                    and s["step_id"] in spaces,"Missing authored space witness.")
            witness,_=spaces[s["step_id"]]
            require(views.ident(s)==views.ident(witness) and s["ancestry_sha256"]==proposal_id(witness)
                    and witness["storey"]==ref,"Inconsistent authored space witness.")
    c=i["counts"]
    require(work.exact(c,("nonopening_elements","opening_elements_excluded","membership"))
            and type(c["nonopening_elements"]) is int and 0<len(elements)==c["nonopening_elements"]
            and type(c["opening_elements_excluded"]) is int and c["opening_elements_excluded"]>=0
            and work.canonical(c["membership"])==work.canonical(dict(counts)),"Inventory counts inconsistent.")
    # Include visible storey, space and relation nodes in uniqueness check.
    guidsteps=defaultdict(set)
    for step,r in steps.items():guidsteps[r["guid"]].add(step)
    return i,idx,floors,spaces,guidsteps


def _unique_ancestry(r,spaces,guids):
    nodes=[r["containment_relationship"],r["storey"]]
    if r["space"] is not None:
        s,_=spaces[r["space"]["step_id"]]
        nodes.extend(n for hop in s["aggregation_chain"] for n in hop.values())
    return all(len(guids[n["guid"]])==1 for n in nodes)


def _scope(r,spaces):
    return (r["membership"],r["storey"]["guid"],None if r["space"] is None else
            (r["space"]["guid"],spaces[r["space"]["step_id"]][1]))



def _ancestry_abstention(prior_chain,current_chain):
    """Explain already validated ordered terminal chains, never match ancestors.

    STEP renumbering is not a semantic difference. A missing index is not an
    asserted removed/created node. One bounded witness, independent of row count.
    """
    differences=[]
    for index in range(max(len(prior_chain),len(current_chain))):
        if index>=len(current_chain):
            cats=["prior_hop_not_observed_at_current_index"]
        elif index>=len(prior_chain):
            cats=["current_hop_not_observed_at_prior_index"]
        else:
            a,b=prior_chain[index],current_chain[index];cats=[]
            for key,label in (("child","child"),("aggregation_relationship","aggregation_relationship"),("parent","parent")):
                if a[key]["guid"]!=b[key]["guid"]:cats.append(label+"_guid_changed")
                # Both relationship nodes were already validated as IfcRelAggregates.
                if key!="aggregation_relationship" and a[key]["type"]!=b[key]["type"]:cats.append(label+"_class_changed")
        if cats:differences.append({"hop_index":index,"categories":cats})
    require(bool(differences),"Ancestry abstention requires an actual semantic chain difference.")
    return {"schema":ANCESTRY_ABSTENTION,"comparison":"ordered_hops_from_storey_no_equivalence",
            "prior_chain":prior_chain,"current_chain":current_chain,"differences":differences}


def transfer(prior_inventory_raw,prior_declaration_raw,current_inventory_raw,request_raw):
    """Return bounded candidate worklist only; no original source or geometry read."""
    require(all(isinstance(raw,bytes) and 0<len(raw)<=cap for raw,cap in (
        (prior_inventory_raw,views.MAX_INVENTORY),(prior_declaration_raw,views.MAX_DECLARATION),
        (current_inventory_raw,views.MAX_INVENTORY))),"Transfer input outside per-record cap.")
    req=work.decode(request_raw,MAX_REQUEST)
    require(work.exact(req,("schema","prior_inventory","prior_declaration","current_inventory","current_storey","confirm_candidate_review_only"))
            and req["schema"]==REQUEST and req["confirm_candidate_review_only"] is True
            and all(work.canonical(req[k])==work.canonical(work.ident(raw)) for k,raw in (
                ("prior_inventory",prior_inventory_raw),("prior_declaration",prior_declaration_raw),
                ("current_inventory",current_inventory_raw))),"Exact supplied inputs and explicit candidate-only review required.")
    try:
        old,oi,of,os,og=_inventory(prior_inventory_raw)
        new,ni,nf,ns,ng=_inventory(current_inventory_raw)
        dec,_,selected=views.selection(old,prior_declaration_raw)
        current_storey=_storey_ref(req["current_storey"])
        prior_storey=dec["view"]["storey"]
        require(current_storey["step_id"] in nf and views._storey_ref(nf[current_storey["step_id"]])==current_storey
                and nf[current_storey["step_id"]]["eligible_explicit_storey"] is True
                and len(ng[current_storey["guid"]])==1 and len(og[prior_storey["guid"]])==1,
                "Explicit current authored eligible storey must be unique.")
        prior_terminal=of[prior_storey["step_id"]]["terminal_storey_guard"]["aggregation_chain"]
        current_terminal=nf[current_storey["step_id"]]["terminal_storey_guard"]["aggregation_chain"]
        require(all(len(guids[node["guid"]])==1 for chain,guids in ((prior_terminal,og),(current_terminal,ng))
                    for hop in chain for node in hop.values()),"Chosen authored terminal ancestry is ambiguous.")
        same_terminal=_chain(prior_terminal,{**prior_storey,"type":"IfcBuildingStorey"})==_chain(current_terminal,{**current_storey,"type":"IfcBuildingStorey"})
        witness=None if same_terminal or current_storey["guid"]!=prior_storey["guid"] else _ancestry_abstention(prior_terminal,current_terminal)
        rows=[]
        for p in sorted(selected.values(),key=lambda x:x["step_id"]):
            g=p["guid"];matches=ni.get(g,[])
            row={"prior_occurrence":{**views.ident(p),"membership":p["membership"],"storey":p["storey"],"space":p["space"]},"current_candidate":None,"individual_confirmation_required":True}
            require(len(oi[g])==len(og[g])==1 and _unique_ancestry(p,os,og),"Prior selected GUID or membership ambiguous.")
            if current_storey["guid"]!=prior_storey["guid"]:status="chosen_storey_guid_differs"
            elif not same_terminal:status="authored_storey_ancestry_changed"
            elif not matches:status="guid_not_observed"
            elif len(matches)!=1 or len(ng[g])!=1 or matches[0]["identity_unique"] is not True:status="ambiguous_guid"
            else:
                r=matches[0]
                if r["type"]!=p["type"]:status="class_changed"
                elif r["membership"] not in views.MEMBERSHIP or not _unique_ancestry(r,ns,ng):status="membership_unresolved"
                elif r["storey"]!=current_storey:status="other_authored_storey"
                elif _scope(p,os)!=_scope(r,ns):status="authored_membership_scope_changed"
                else:
                    status="candidate_requires_individual_review"
                    row["current_candidate"]={**views.ident(r),"membership":r["membership"],"storey":r["storey"],
                                              "space":r["space"],"containment_relationship":r["containment_relationship"]}
                    row["containment_relationship_guid_changed"]=p["containment_relationship"]["guid"]!=r["containment_relationship"]["guid"]
            row["status"]=status;rows.append(row)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("Malformed inventory or declaration.") from exc
    report={"schema":REPORT,"status":"individual_candidate_review_required","inputs":{
        "prior_inventory":work.ident(prior_inventory_raw),"prior_declaration":work.ident(prior_declaration_raw),
        "current_inventory":work.ident(current_inventory_raw),"request":work.ident(request_raw)},
        "prior_source_record":old["source"],"current_source_record":new["source"],"prior_storey":prior_storey,
        "current_storey":current_storey,"storey_ancestry_abstention":witness,"rows":rows,"counts":dict(sorted(Counter(r["status"] for r in rows).items())),
        "original_sources_reread":False,"selection_created":False,"geometry_compared":False,"alignment_verified":False,
        "professional_approval":False,"limitations":LIMITATIONS}
    report["report_sha256"]=proposal_id(report)
    raw=work.canonical(report);require(len(raw)<=MAX_REPORT,"Transfer worklist exceeds report cap.")
    return raw
