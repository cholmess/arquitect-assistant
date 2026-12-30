"""Typed prebuilt native view recipes in the explicit local portal only."""
import hmac,struct
from starlette.requests import ClientDisconnect
from starlette.routing import Route
from app.core import declared_ifc_native as native,drawing_production_work_order as work

MIXED_HEADERS=('x-view-recipe-length','x-view-inventory-length','x-view-declaration-length')


def recipe_pins(raw,inventory,declaration):
    r=work.decode(raw,native.MAX_RECIPE)
    keys={"schema","recipe_id","source","inventory_raw","declaration_raw","native_template",
          "paper","scale","native_titleblock","sheet_profile","view_bindings"}
    work.require(isinstance(r,dict) and set(r) in (keys,keys|{"literal_tag_labels"})
                 and r["schema"]==native.RECIPE and r["inventory_raw"]==work.ident(inventory)
                 and r["declaration_raw"]==work.ident(declaration),"Exact recipe/inventory/declaration bytes required.")
    if "literal_tag_labels" in r:
        labels=r["literal_tag_labels"]
        work.require(work.exact(labels,("schema","tag_catalog_sha256","labels"))
                     and labels["schema"]==native.tag_labels.LABELS
                     and work.digest(labels["tag_catalog_sha256"]) and isinstance(labels["labels"],list)
                     and 1<=len(labels["labels"])<=native.tag_labels.MAX_LABELS,
                     "Explicit bounded literal Tag selection required.")
    source=work.source_identity(r["source"],".ifc",native.compiler.MAX_FILE)
    template=work.source_identity(r["native_template"],".dxf",native.MAX_DXF)
    work.require(source["name"].casefold()!=template["name"].casefold() and source["sha256"]!=template["sha256"],
                 "Source and template must be distinct explicit originals.")
    return source,template


def operate(args,plan,confirmation):
    from app.local_work_order_portal import DRAWING_MAX_OUTPUT
    if plan is None:
        out=native.plan(*args)
        work.require(isinstance(out,bytes) and 0<len(out)<=native.MAX_PLAN,"Typed native plan exceeds local cap.")
        return out,"application/json"
    archive,receipt=native.execute_with_receipt(*args,plan,confirmation)
    work.require(isinstance(archive,bytes) and 0<len(archive)<=DRAWING_MAX_OUTPUT
                 and isinstance(receipt,bytes) and 0<len(receipt)<=native.MAX_RECEIPT,"Typed draft exceeds portal limit; use CLI.")
    r=work.decode(receipt,native.MAX_RECEIPT)
    work.require(work.canonical(r)==receipt and r.get("archive")==work.ident(archive)
                 and r.get("source_plan_reproduced") is True,"Typed draft coordinator receipt contradictory.")
    return struct.pack(">I",len(receipt))+receipt+archive,"application/octet-stream"


def routes(guard,gate):
    # Reuse the SAME shared semaphore including response send/cancellation,
    # deadline/framing and local guard; no duplicate app or network listener.
    from app.local_mixed_composer_portal import HEADERS as MIXED_COMPOSE_HEADERS
    from app.local_work_order_portal import (MAX_SOURCES,HASH,InputError,fail,values,header,length,
                                              FramedBody,bounded_thread,AdmittedResponse)
    from app.local_readiness_portal import READINESS_HEADERS
    async def mixed(request):
        denied=guard(request,True)
        if denied is not None:return denied
        execution=request.url.path=="/mixed-drawing-execute"
        try:
            if any(values(request,k) for k in ("x-order-length","x-closure-config-length","x-gate-config-length","x-selection-length","x-pins-length","x-drawing-spec-length","x-drawing-inventory-length","x-drawing-choices-length",*READINESS_HEADERS,*MIXED_COMPOSE_HEADERS)):
                raise InputError(400,"Typed source-view recipe only.")
            if header(request,"content-type")!="application/octet-stream":raise InputError(415,"Exact binary framing required.")
            if any(k.lower() in (b"transfer-encoding",b"content-encoding") for k,v in request.scope["headers"]):raise InputError(400,"Compressed or unframed body refused.")
            total=length(request,"content-length",MAX_SOURCES+native.MAX_RECIPE+native.views.MAX_JSON+native.views.MAX_DECLARATION+(native.MAX_PLAN if execution else 0))
            rlen=length(request,MIXED_HEADERS[0],native.MAX_RECIPE)
            ilen=length(request,MIXED_HEADERS[1],native.views.MAX_JSON)
            dlen=length(request,MIXED_HEADERS[2],native.views.MAX_DECLARATION)
            plen=length(request,"x-plan-length",native.MAX_PLAN) if execution else 0
            confirmation=header(request,"x-confirmation-sha256") if execution else None
            if execution and not HASH.fullmatch(confirmation):raise InputError(400,"Exact confirmation required.")
            if not execution and (values(request,"x-plan-length") or values(request,"x-confirmation-sha256")):raise InputError(400,"Read-only plan cannot accept confirmation.")
            if rlen+ilen+dlen+plen>=total:raise InputError(400,"Contradictory typed frame lengths.")
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,"Operador local ocupado. Espera a que termine la operación anterior.")
        transferred=False
        try:
            body=FramedBody(request,total)
            recipe,inventory,declaration=await body.take(rlen),await body.take(ilen),await body.take(dlen)
            source,template=await bounded_thread(recipe_pins,recipe,inventory,declaration)
            originals=source["bytes"]+template["bytes"]
            if originals>MAX_SOURCES:raise InputError(413,"Fuentes superan 32 MiB del portal local; usa CLI con sus límites.")
            if rlen+ilen+dlen+originals+plen!=total:raise InputError(400,"Longitudes no coinciden con receta exacta.")
            blob=await body.take(source["bytes"]);tpl=await body.take(template["bytes"])
            for data,pin in ((blob,source),(tpl,template)):
                digest=(await bounded_thread(work.ident,data))["sha256"]
                if not hmac.compare_digest(digest,pin["sha256"]):raise InputError(422,"Fuente exacta no coincide con SHA declarado.")
            plan=await body.take(plen) if execution else None
            await body.finish()
            data,kind=await bounded_thread(operate,(source["name"],blob,inventory,declaration,tpl,recipe),plan,confirmation)
            response=AdmittedResponse(data,gate,kind);transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except ClientDisconnect:return fail(400,"Carga interrumpida.")
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError) as e:return fail(422,str(e)[:240] or "Receta nativa no verificable.")
        except Exception:return fail(422,"No se pudo comprobar la receta nativa local.")
        finally:
            if not transferred:gate.release()
    return [Route(path,mixed,methods=["POST"]) for path in ("/mixed-drawing-plan","/mixed-drawing-execute")]
