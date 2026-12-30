"""Explicit read-only mixed source-view composition, local portal only."""
import hmac
from starlette.requests import ClientDisconnect
from starlette.routing import Route
from app.core import mixed_native_composer as composer,drawing_production_work_order as work

HEADERS=("x-mixed-compose-spec-length","x-mixed-compose-pins-length","x-mixed-compose-inventory-length","x-mixed-compose-choices-length")
SPEC=16*1024
PINS=32*1024


def spec_pins(a,b):
    s=work.decode(a,SPEC);pins=work.decode(b,PINS)
    work.require(work.exact(s,("source","template","include_tag_catalog","flat_selection","combined_selection"))
                 and type(s["include_tag_catalog"]) is bool,"Explicit mixed source/template and Tag inspection choice required.")
    names=composer.ordinary._names([s["source"]],s["template"])
    composer.ordinary._flat(s["flat_selection"]);composer.ordinary._combined(s["combined_selection"])
    work.require(s["flat_selection"] is None or s["combined_selection"] is None,"Only one stationery inventory mode.")
    work.require(isinstance(pins,list) and len(pins)==2,"Exact IFC/template source pins required.")
    ids=[work.source_identity(pins[0],".ifc",composer.compiler.MAX_FILE),work.source_identity(pins[1],".dxf",composer.native.MAX_DXF)]
    work.require([i["name"] for i in ids]==names and ids[0]["sha256"]!=ids[1]["sha256"],"Ambiguous source pins.")
    return s,ids


def worker(inventory,a,b,ids,data,spec,confirmation):
    source,template=ids
    if inventory:return composer.inventory(source["name"],data[0],template["name"],data[1],
        include_tag_catalog=spec["include_tag_catalog"],flat_selection=spec["flat_selection"],combined_selection=spec["combined_selection"])
    return composer.compose(source["name"],data[0],template["name"],data[1],a,b,confirmation)


def routes(guard,gate):
    from app.local_work_order_portal import (MAX_SOURCES,HASH,InputError,fail,values,header,length,
                                              FramedBody,bounded_thread,AdmittedResponse)
    from app.local_mixed_portal import MIXED_HEADERS
    from app.local_readiness_portal import READINESS_HEADERS
    async def operate(request):
        denied=guard(request,True)
        if denied is not None:return denied
        inventory=request.url.path=="/mixed-inventory";confirmed=request.url.path=="/mixed-compose"
        try:
            forbidden=("x-order-length","x-plan-length","x-closure-config-length","x-gate-config-length","x-selection-length","x-pins-length",
                       "x-drawing-spec-length","x-drawing-inventory-length","x-drawing-choices-length",*MIXED_HEADERS,*READINESS_HEADERS,*(HEADERS[2:] if inventory else HEADERS[:2]))
            if any(values(request,k) for k in forbidden):raise InputError(400,"Mixed composer framing only.")
            if header(request,"content-type")!="application/octet-stream":raise InputError(415,"Exact binary framing required.")
            if any(k.lower() in (b"transfer-encoding",b"content-encoding") for k,v in request.scope["headers"]):raise InputError(400,"Compressed or unframed body refused.")
            cap_a,cap_b=(SPEC,PINS) if inventory else (composer.MAX_BUNDLE,composer.MAX_CHOICES)
            total=length(request,"content-length",MAX_SOURCES+cap_a+cap_b)
            alen=length(request,HEADERS[0 if inventory else 2],cap_a);blen=length(request,HEADERS[1 if inventory else 3],cap_b)
            if alen+blen>=total:raise InputError(400,"Contradictory mixed composer lengths.")
            confirmation=header(request,"x-confirmation-sha256") if confirmed else None
            if confirmed and not HASH.fullmatch(confirmation):raise InputError(400,"Exact composition confirmation required.")
            if not confirmed and values(request,"x-confirmation-sha256"):raise InputError(400,"Read-only inventory/preview cannot be confirmed.")
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,"Operador local ocupado. Espera a que termine la operación anterior.")
        transferred=False
        try:
            body=FramedBody(request,total);a,b=await body.take(alen),await body.take(blen)
            if inventory:spec,ids=await bounded_thread(spec_pins,a,b)
            else:
                _,source,template,_=await bounded_thread(composer.inventory_inputs,a);ids=[source,template];spec=None
            originals=sum(x["bytes"] for x in ids)
            if originals>MAX_SOURCES:raise InputError(413,"Originales superan 32 MiB del portal local.")
            if alen+blen+originals!=total:raise InputError(400,"Longitudes no coinciden con fuentes exactas.")
            data=[]
            for pin in ids:
                raw=await body.take(pin["bytes"])
                if not hmac.compare_digest((await bounded_thread(work.ident,raw))["sha256"],pin["sha256"]):raise InputError(422,"Fuente exacta no coincide con SHA declarado.")
                data.append(raw)
            await body.finish()
            result=await bounded_thread(worker,inventory,a,b,ids,data,spec,confirmation)
            work.require(isinstance(result,bytes) and 0<len(result)<=composer.MAX_BUNDLE,"Mixed composition result outside cap.")
            response=AdmittedResponse(result,gate,"application/json");transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except ClientDisconnect:return fail(400,"Carga interrumpida.")
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError) as e:return fail(422,str(e)[:240] or "Composición de vistas no verificable.")
        except Exception:return fail(422,"No se pudo comprobar la composición local de vistas.")
        finally:
            if not transferred:gate.release()
    return [Route(path,operate,methods=["POST"]) for path in ("/mixed-inventory","/mixed-compose-preview","/mixed-compose")]
