"""Inspect only the declarations in exact native first-draft receipts.

No IFC, DXF, PDF, ZIP, plan or template is opened. The receipt does not embed
the mixed recipe's roles, storey/plane, viewport or scale; those cannot be proven.
"""
import math
import re
from fractions import Fraction

from app.core import drawing_production_work_order as ordinary, declared_ifc_native as mixed
from app.core import declared_ifc_tag_labels as tags, declared_ifc_views as views
from app.core import native_pdf_vectors as vectors, native_model_evidence as model
from app.core import plan_compiler as compiler, sheet_profile, large_specialty
from app.core.cad_revision import sha, proposal_id

SCHEMAS=(ordinary.RECEIPT,mixed.RECEIPT,mixed.TAG_RECEIPT)
KIND="native_drawing_draft"
LABEL="Recibo de borrador nativo IFC declarado"
STATUS="received_documentary_review_required"
SCOPE="Sólo se inspeccionó el JSON y su estructura. No se recibieron ni releyeron IFC, DXF, PDF, ZIP, plantilla, orden o plan. Las comprobaciones nativas son declaraciones previas, no verificación actual de fuentes, alcance, visibilidad, diseño, vigencia, autoría o aprobación. Adjuntar conserva únicamente evidencia recibida."
REQ="Recibo nativo: estructura, identidad, alcance o conteos declarados incoherentes."
require=ordinary.require
exact=ordinary.exact
good=ordinary.digest


def identity(obj,cap):
    require(exact(obj,("bytes","sha256")) and type(obj["bytes"]) is int and 0<obj["bytes"]<=cap and good(obj["sha256"]),REQ)


def flags(obj,true,false):
    require(all(obj.get(k) is True for k in true) and all(obj.get(k) is False for k in false),REQ)


def number(v,cap=1e7):
    return type(v) in (int,float) and math.isfinite(v) and abs(v)<=cap


def coord(v,n=2):
    return isinstance(v,list) and len(v)==n and all(number(x) for x in v)


def possible_authored_class(typ):
    # Receipt omits the IFC schema. Require a member of an authored family in
    # at least one supported installed schema, not a claimed original class.
    from app.core.large_specialty_compare import DeclaredIdentities
    from app.core.ifc_product_scope import classes_for, AUTHORED_PROFILE
    for schema in ("IFC2X3","IFC4","IFC4X3"):
        try:
            ancestors=DeclaredIdentities(schema).ancestors(typ)
            if set(classes_for(AUTHORED_PROFILE)).intersection(ancestors):return True
        except ValueError:pass
    return False


def _integer_feasible(rows, reduced, lows, highs):
    """Small bounded integer feasibility proof; no source geometry replay.

    Retain only necessary equations from receipt context. Interval tightening
    uses original and exact-rational-eliminated rows. Search a bounded number
    of integer boxes; abstain rather than accept unresolved feasibility.
    """
    equations=list(rows)
    for r in reduced:
        denominator=math.lcm(*(v.denominator for v in r))
        eq=[int(v*denominator) for v in r]
        if any(eq[:-1]):equations.append((eq[:-1],eq[-1]))
    n=len(lows);remaining=2048

    def propagate(lo,hi):
        for _ in range(32):
            changed=False
            if sum(lo)>views.MAX_SEGMENTS:return False
            for i in range(n):
                bound=min(hi[i],views.MAX_SEGMENTS-(sum(lo)-lo[i]))
                if bound<lo[i]:return False
                changed|=bound!=hi[i];hi[i]=bound
            for a,b in equations:
                terms=[(v*lo[i],v*hi[i]) if v>=0 else (v*hi[i],v*lo[i]) for i,v in enumerate(a)]
                low_total=sum(x[0] for x in terms);high_total=sum(x[1] for x in terms)
                if not low_total<=b<=high_total:return False
                fixed=sum(a[i]*lo[i] for i in range(n) if lo[i]==hi[i])
                divisor=math.gcd(*(abs(a[i]) for i in range(n) if lo[i]!=hi[i]))
                if divisor and (b-fixed)%divisor:return False
                for i,v in enumerate(a):
                    if not v:continue
                    # These are safe bounds using the interval snapshot above,
                    # even when an earlier variable was tightened this pass.
                    x=b-(high_total-terms[i][1]);y=b-(low_total-terms[i][0])
                    if v<0:x,y,v=-y,-x,-v
                    low=max(lo[i],-((-x)//v));high=min(hi[i],y//v)
                    if low>high:return False
                    changed|=low!=lo[i] or high!=hi[i];lo[i]=low;hi[i]=high
            if not changed:return True
        return True  # bounded, necessary intervals; search still proves a witness

    def search(lo,hi):
        nonlocal remaining
        remaining-=1
        require(remaining>=0,"Recibo nativo: factibilidad de conteos de vistas no verificable dentro de límites.")
        if not propagate(lo,hi):return False
        # Fast exact witness for common underdetermined context systems.
        if sum(lo)<=views.MAX_SEGMENTS and all(sum(a[i]*lo[i] for i in range(n))==b for a,b in equations):return True
        open_vars=[i for i in range(n) if lo[i]<hi[i]]
        if not open_vars:return False
        i=min(open_vars,key=lambda j:hi[j]-lo[j]);mid=(lo[i]+hi[i])//2
        h=hi.copy();h[i]=mid
        if search(lo.copy(),h):return True
        l=lo.copy();l[i]=mid+1
        return search(l,hi.copy())

    require(search(lows.copy(),highs.copy()),REQ)


def primary_counts(sheets):
    # Each sheet total = its strictly positive primary count + the primary
    # counts of explicitly named context views, never their recursive context.
    ids=[s["view_id"] for s in sheets];n=len(ids);rows=[]
    for s in sheets:
        require(all(v in ids for v in s["context_view_ids"]),REQ)
        seen={s["view_id"],*s["context_view_ids"]}
        rows.append(([int(v in seen) for v in ids],s["segments"]))
    lows=[max(1,len(s.get("literal_tag_labels",[]))) for s in sheets];highs=[s["segments"] for s in sheets]
    for _ in range(n*n):
        changed=False
        for a,b in rows:
            idx=[i for i,x in enumerate(a) if x]
            require(sum(lows[i] for i in idx)<=b<=sum(highs[i] for i in idx),REQ)
            for i in idx:
                low=max(lows[i],b-sum(highs[j] for j in idx if j!=i))
                high=min(highs[i],b-sum(lows[j] for j in idx if j!=i))
                require(low<=high,REQ);changed|=(low!=lows[i] or high!=highs[i]);lows[i]=low;highs[i]=high
        if not changed:break
    # Rational elimination catches contradictory systems and non-integral
    # unique counts. Singular systems also need a positive integer witness.
    m=[[Fraction(x) for x in [*a,b]] for a,b in rows];rank=0
    for j in range(n):
        k=next((k for k in range(rank,n) if m[k][j]),None)
        if k is None:continue
        m[rank],m[k]=m[k],m[rank];x=m[rank][j];m[rank]=[v/x for v in m[rank]]
        for k in range(n):
            if k!=rank:
                x=m[k][j];m[k]=[a-x*b for a,b in zip(m[k],m[rank])]
        rank+=1
    for row in m:
        require(any(row[:-1]) or row[-1]==0,REQ)
        nonzero=[i for i,x in enumerate(row[:-1]) if x]
        if len(nonzero)==1:
            i=nonzero[0];value=row[-1]/row[i];require(value.denominator==1 and lows[i]<=value<=highs[i],REQ)
    _integer_feasible(rows,m,lows,highs)


def label(row,vid,source,keys,steps,guids,tagids,boxes):
    require(exact(row,("view_id","occurrence","tag","tag_utf8_sha256","source_sha256","placement","emitted_bbox_m","anchor_m","height_m"))
            and row["view_id"]==vid and row["source_sha256"]==source and tags.literal(row["tag"])
            and sha(row["tag"].encode())==row["tag_utf8_sha256"],REQ)
    r=row["occurrence"];require(exact(r,views.IDENTITY) and type(r["step_id"]) is int and 0<r["step_id"]<=2147483647
            and isinstance(r["guid"],str) and large_specialty.GUID.fullmatch(r["guid"])
            and isinstance(r["type"],str) and re.fullmatch(r"Ifc[A-Za-z0-9]{1,79}",r["type"]) and possible_authored_class(r["type"]),REQ)
    step=r["step_id"];guid=r["guid"];tag=row["tag"];identity_tuple=(step,guid,r["type"],tag)
    require(step not in keys and tag.casefold() not in keys and steps.get(step,identity_tuple)==identity_tuple
            and guids.get(guid,identity_tuple)==identity_tuple and tagids.get(tag.casefold(),identity_tuple)==identity_tuple,REQ)
    steps[step]=guids[guid]=tagids[tag.casefold()]=identity_tuple;keys.update((step,tag.casefold()))
    b=row["emitted_bbox_m"];a=row["anchor_m"];h=row["height_m"];p=row["placement"]
    require(coord(b,4) and b[0]<=b[2] and b[1]<=b[3] and (b[0]!=b[2] or b[1]!=b[3])
            and coord(a) and number(h,1) and 0<h<=1,REQ)
    mid=[(b[0]+b[2])/2,(b[1]+b[3])/2]
    if exact(p,("mode","anchor_m")) and p["mode"]=="absolute_xy" and coord(p["anchor_m"]):
        desired=p["anchor_m"]
    elif exact(p,("mode","offset_m")) and p["mode"]=="bbox_center_offset" and coord(p["offset_m"]) and all(abs(v)<=5 for v in p["offset_m"]):
        desired=[mid[i]+p["offset_m"][i] for i in range(2)]
    else:raise ValueError(REQ)
    require(all(abs(a[i]-mid[i])<=5+1e-9 and a[i]==model._number(desired[i]) for i in range(2)) and h==model._number(h),REQ)
    x,y=a;box=[x-.1*h,y-.5*h,x+(len(tag)*1.5+.1)*h,y+1.5*h]
    require(all(box[2]<b[0] or b[2]<box[0] or box[3]<b[1] or b[3]<box[1] for b in boxes),REQ);boxes.append(box)


def inspect(r):
    schema=r["schema"];require(schema in SCHEMAS and r["status"]==STATUS,REQ)
    is_mixed=schema!=ordinary.RECEIPT;labelled=schema==mixed.TAG_RECEIPT
    common=("schema","status","native_template","plan_raw","archive","confirmation_sha256","manifest_sha256","sheets","counts",
            "source_plan_reproduced","native_artifacts_semantically_rechecked","archive_bytes_reproduced","pre_titleblock_source_dxf_hash_reproduced",
            "professional_approval","authorship_authenticated","design_inferred","alignment_verified","submission_performed","limitations","receipt_sha256")
    variant=(("source","recipe_raw","inventory_raw","declaration_raw","geometry_proof_sha256","source_tagged_endpoints_rechecked","legacy_reissue_compatible") if is_mixed
             else ("work_order_id","order_raw","source_identities","exact_emitted_source_tags_rechecked"))
    if labelled:variant+=("literal_tag_label_evidence","literal_tags_rechecked")
    require(exact(r,common+variant) and good(r["receipt_sha256"]) and r["receipt_sha256"]==proposal_id({k:v for k,v in r.items() if k!="receipt_sha256"}),REQ)
    true=["source_plan_reproduced","native_artifacts_semantically_rechecked","source_tagged_endpoints_rechecked" if is_mixed else "exact_emitted_source_tags_rechecked"]
    false=["archive_bytes_reproduced","pre_titleblock_source_dxf_hash_reproduced","professional_approval","authorship_authenticated","design_inferred","alignment_verified","submission_performed"]
    if is_mixed:false.append("legacy_reissue_compatible")
    if labelled:true.append("literal_tags_rechecked")
    flags(r,true,false)
    require(r["limitations"]==(mixed.LIMITATIONS if is_mixed else list(ordinary.LIMITS)),REQ)
    for k in ("confirmation_sha256","manifest_sha256"):require(good(r[k]),REQ)
    identity(r["plan_raw"],ordinary.MAX_PLAN);identity(r["archive"],mixed.MAX_ARCHIVE)
    ordinary.source_identity(r["native_template"],".dxf",ordinary.MAX_DXF)
    if is_mixed:
        sources=[ordinary.source_identity(r["source"],".ifc",compiler.MAX_FILE)]
        for k,cap in (("recipe_raw",mixed.MAX_RECIPE),("inventory_raw",views.MAX_JSON),("declaration_raw",views.MAX_DECLARATION)):identity(r[k],cap)
        require(good(r["geometry_proof_sha256"]),REQ)
    else:
        require(ordinary.token(r["work_order_id"]) and isinstance(r["source_identities"],list) and 1<=len(r["source_identities"])<=6,REQ)
        sources=[ordinary.source_identity(x,".ifc",compiler.MAX_FILE) for x in r["source_identities"]]
        require(len({s["name"].casefold() for s in sources})==len(sources) and sum(s["bytes"] for s in sources)<=compiler.MAX_TOTAL,REQ)
        identity(r["order_raw"],ordinary.MAX_ORDER)
    require(all(compiler.valid_name(s["name"]) for s in sources) and len({x["sha256"] for x in [*sources,r["native_template"]]})==len(sources)+1,REQ)
    raws=[*sources,r["native_template"],r["plan_raw"],r["archive"],*[r[k] for k in (("recipe_raw","inventory_raw","declaration_raw") if is_mixed else ("order_raw",))]]
    require(len({x["sha256"] for x in raws})==len(raws),REQ)
    sheets=r["sheets"];require(isinstance(sheets,list) and 1<=len(sheets)<=(8 if is_mixed else 48),REQ)
    c=r["counts"];segment_key="source_tagged_segments" if is_mixed else "model_line_occurrences"
    countkeys=("verified_sheets","verified_artifacts",segment_key)+(("verified_literal_tag_labels",) if labelled else ())
    require(exact(c,countkeys) and all(type(v) is int and v>=0 for v in c.values())
            and c["verified_sheets"]==len(sheets) and c["verified_artifacts"]==2*len(sheets),REQ)
    codes=set();vids=set();paths=set();level_roles=set();prefix_levels={};levels={};total=0;label_total=0
    raw_digests={x["sha256"] for x in raws}
    require(r["manifest_sha256"] not in raw_digests,REQ);raw_digests.add(r["manifest_sha256"])
    counts_by_level={}
    steps={};guids={};tagids={}
    for s in sheets:
        if is_mixed:
            fields=("view_id","context_view_ids","sheet_id","source_tagged_endpoint_sha256","segments","files","native_pdf_emission")+(("literal_tag_labels",) if labelled else ())
            require(exact(s,fields) and isinstance(s["view_id"],str) and views.TOKEN.fullmatch(s["view_id"]) and good(s["source_tagged_endpoint_sha256"]),REQ)
            vid=s["view_id"];require(vid.casefold() not in vids,REQ);vids.add(vid.casefold())
            marker=s["native_pdf_emission"];n=s["segments"];expected=mixed.sheet_paths(vid,sheet_profile.ident(s["sheet_id"]))
            ctx=s["context_view_ids"];require(isinstance(ctx,list) and len(ctx)<len(sheets) and all(isinstance(v,str) and views.TOKEN.fullmatch(v) and v.casefold()!=vid.casefold() for v in ctx) and len({v.casefold() for v in ctx})==len(ctx),REQ)
            if labelled:
                ls=s["literal_tag_labels"];require(isinstance(ls,list) and len(ls)<=tags.MAX_LABELS and len(ls)<=n,REQ)
                keys=set();boxes=[]
                for l in ls:label(l,vid,sources[0]["sha256"],keys,steps,guids,tagids,boxes)
                label_total+=len(ls)
        else:
            require(exact(s,("level","discipline","sheet_id","sheet_revision","content_sha256","native_model_sha256","pdf_emission","files"))
                    and good(s["content_sha256"]) and good(s["native_model_sha256"]) and isinstance(s["level"],str)
                    and re.fullmatch(r"[A-Za-z0-9 _.-]{1,40}",s["level"]) and s["discipline"] in compiler.DISCIPLINES,REQ)
            sheet_profile.ident(s["sheet_revision"])
            level=s["level"];role=s["discipline"];key=(level.casefold(),role)
            require(key not in level_roles and levels.setdefault(level.casefold(),level)==level,REQ);level_roles.add(key)
            marker=s["pdf_emission"];n=marker["line_occurrences"]
            counts_by_level.setdefault(level,{})[role]=n
            require(isinstance(s["files"],dict) and len(s["files"])==2,REQ)
            dxfs=[x for x in s["files"] if x.endswith(".dxf")];require(len(dxfs)==1,REQ)
            path=dxfs[0];match=re.fullmatch(r"(planos(?:/nivel-0[1-8])?)/"+re.escape(role)+r"\.dxf",path);require(match,REQ)
            prefix=match.group(1);require(prefix_levels.setdefault(prefix,level)==level and levels.setdefault(("prefix",level),prefix)==prefix,REQ)
            expected=[path,path[:-4]+".pdf"]
        code=sheet_profile.ident(s["sheet_id"]).casefold();require(code not in codes,REQ);codes.add(code)
        require(vectors.valid_marker(marker,n) and exact(s["files"],expected) and all(good(v) for v in s["files"].values())
                and not paths.intersection(x.casefold() for x in expected),REQ)
        # Each supplied native artifact includes a distinct sheet ID and is
        # a format-specific file, so repeated exact byte hashes cannot form
        # the distinct generated members declared here.
        for digest in s["files"].values():
            require(digest not in raw_digests,REQ);raw_digests.add(digest)
        paths.update(x.casefold() for x in expected);total+=n
    require(total==c[segment_key] and total<=mixed.MAX_SEGMENTS,REQ)
    if is_mixed:
        primary_counts(sheets)
        if labelled:
            heights=[l["height_m"] for s in sheets for l in s["literal_tag_labels"]]
            require(any(all(1.5<=h*1000/scale<=6 for h in heights) for scale in (20,25,50,75,100,150,200,250,500)),REQ)
        if labelled:
            e=r["literal_tag_label_evidence"];require(exact(e,("schema","tag_catalog_sha256","authored_register_sha256","global_exact_tag_index_sha256","selected_labels","limitations"))
                and e["schema"]==tags.LABELS and all(good(e[k]) for k in ("tag_catalog_sha256","authored_register_sha256","global_exact_tag_index_sha256"))
                and e["limitations"]==tags.LIMITATIONS and type(e["selected_labels"]) is int and 1<=label_total<=tags.MAX_LABELS
                and e["selected_labels"]==c["verified_literal_tag_labels"]==label_total,REQ)
    else:
        require(len(prefix_levels)<=8 and ((len(prefix_levels)==1 and set(prefix_levels)=={"planos"}) or set(prefix_levels)=={f"planos/nivel-{i:02}" for i in range(1,len(prefix_levels)+1)})
                and all((v.casefold(),"arquitectura") in level_roles for v in prefix_levels.values())
                and len({role for _,role in level_roles})==len(sources)
                and len(level_roles)==len(prefix_levels)*len(sources),REQ)
        # Ordinary direct specialty sheets always include the architecture
        # base plus strictly nonempty own-source lines. Each source's whole
        # multi-level extraction is bounded to 100k lines.
        own= {}
        for counts in counts_by_level.values():
            base=counts["arquitectura"]
            for role,n in counts.items():
                value=n if role=="arquitectura" else n-base
                require(value>0,REQ)
                own[role]=own.get(role,0)+value
        require(all(n<=views.MAX_SEGMENTS for n in own.values()),REQ)
    metadata=["manifest.json"] if is_mixed else ["manifest.json","sheet-register.csv"]
    require(r["archive"]["bytes"]>=22+sum(76+2*len(n)+1 for n in [*paths,*metadata]),REQ)
    from app.core.receipt_inspector import result,metric,ref
    metrics=[metric("Láminas declaradas",c["verified_sheets"]),metric("Artefactos declarados",c["verified_artifacts"]),metric("Trazos declarados",total)]
    if labelled:metrics.append(metric("Tags literales declarados",label_total))
    refs=[ref("IFC declarado",s["sha256"]) for s in sources]
    refs+=[ref("Plantilla declarada",r["native_template"]["sha256"]),ref("Plan declarado",r["plan_raw"]["sha256"]),ref("ZIP declarado",r["archive"]["sha256"]),ref("Manifiesto declarado",r["manifest_sha256"]),ref("Confirmación declarada",r["confirmation_sha256"])]
    refs += [ref(label,r[k]["sha256"]) for label,k in ((("Receta declarada","recipe_raw"),("Inventario declarado","inventory_raw"),("Vistas declaradas","declaration_raw")) if is_mixed else (("Orden declarada","order_raw"),))]
    if is_mixed:refs.append(ref("Prueba geométrica declarada",r["geometry_proof_sha256"]))
    return result(KIND,LABEL,r,"receipt_sha256",STATUS,metrics,refs,SCOPE)
