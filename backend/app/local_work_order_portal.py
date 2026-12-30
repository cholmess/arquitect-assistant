"""Explicit loopback-only documentary operator portal; not mounted by main.py."""
import asyncio,hashlib,hmac,re,struct,threading,time
from pathlib import Path
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request,ClientDisconnect
from starlette.responses import Response,JSONResponse
from starlette.routing import Route
from app.core import documentary_work_order as op,documentary_work_order_composer as composer,release_review_package as package,drawing_production_work_order as drawing,drawing_order_composer as drawing_composer

MAX_SOURCES=32*1024*1024
MAX_BODY=op.MAX_ORDER+MAX_SOURCES+op.MAX_PLAN
MAX_RECEIPT=64*1024
DRAWING_MAX_OUTPUT=32*1024*1024
MAX_COMPOSE_PINS=32*1024
MAX_COMPOSE_BODY=MAX_SOURCES+composer.MAX_CLOSURE_CONFIG+composer.MAX_GATE_CONFIG+composer.MAX_SELECTION+MAX_COMPOSE_PINS
DRAWING_SPEC_MAX=16*1024
DRAWING_PINS_MAX=16*1024
DRAWING_COMPOSE_BODY=MAX_SOURCES+drawing_composer.MAX_INVENTORY+drawing_composer.MAX_CHOICES
UPLOAD_WALL=60
RESPONSE_WALL=30
TOKEN=re.compile(r'[A-Za-z0-9_-]{43}\Z',re.ASCII)
HASH=re.compile(r'[0-9a-f]{64}\Z',re.ASCII)
ASSETS=Path(__file__).with_name('local_work_order_portal_assets')
HEADERS={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
         'Cross-Origin-Resource-Policy':'same-origin','Cross-Origin-Opener-Policy':'same-origin',
         'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"}

class InputError(Exception):
    def __init__(self,status,message):self.status=status;self.message=message

def fail(code,message):return JSONResponse({'detail':message},status_code=code,headers=HEADERS)
def values(request,name):return [v for k,v in request.scope.get('headers',[]) if k.lower()==name.encode('ascii')]
def header(request,name):
    data=values(request,name)
    if len(data)!=1:raise InputError(400,'Cabecera ausente o duplicada.')
    try:return data[0].decode('ascii')
    except UnicodeError:raise InputError(400,'Cabecera no admitida.') from None

def length(request,name,cap,*,allow_zero=False):
    v=header(request,name)
    if not re.fullmatch(r'0|[1-9][0-9]{0,9}',v,re.ASCII):raise InputError(400,'Longitud no admitida.')
    n=int(v)
    if n>cap:raise InputError(413,'Carga excede límite local del operador.')
    if n==0 and not allow_zero:raise InputError(400,'Carga vacía.')
    return n

class FramedBody:
    """Read exact segments under one deadline; no multipart/disk spooling."""
    def __init__(self,request,total):
        self.iterator=request.stream().__aiter__();self.pending=memoryview(b'');self.total=total;self.received=0;self.deadline=time.monotonic()+UPLOAD_WALL
    async def next(self):
        remaining=self.deadline-time.monotonic()
        if remaining<=0:raise InputError(408,'Tiempo de carga local excedido.')
        try:part=await asyncio.wait_for(self.iterator.__anext__(),remaining)
        except asyncio.TimeoutError:raise InputError(408,'Tiempo de carga local excedido.') from None
        except StopAsyncIteration:return None
        self.received+=len(part)
        if self.received>self.total:raise InputError(400,'Datos adicionales no declarados.')
        return part
    async def take(self,n):
        out=bytearray()
        while len(out)<n:
            if not self.pending:
                part=await self.next()
                if part is None:raise InputError(400,'Carga incompleta.')
                self.pending=memoryview(part)
                if not self.pending:continue
            size=min(n-len(out),len(self.pending));out.extend(self.pending[:size]);self.pending=self.pending[size:] if size<len(self.pending) else memoryview(b'')
        return bytes(out)
    async def finish(self):
        if self.pending:raise InputError(400,'Datos adicionales no declarados.')
        while True:
            part=await self.next()
            if part is None:break
            if part:raise InputError(400,'Datos adicionales no declarados.')
        if self.received!=self.total:raise InputError(400,'Carga incompleta.')

async def bounded_thread(fn,*args):
    """Do not release the sole admission while a cancelled task's worker runs."""
    task=asyncio.create_task(run_in_threadpool(fn,*args))
    try:return await asyncio.shield(task)
    except asyncio.CancelledError:
        while not task.done():
            try:await asyncio.shield(task)
            except asyncio.CancelledError:continue
            except Exception:break
        if not task.cancelled():task.exception()
        raise

class AdmittedResponse(Response):
    def __init__(self,data,gate,media_type):super().__init__(data,media_type=media_type,headers=HEADERS);self.gate=gate
    async def __call__(self,scope,receive,send):
        try:await asyncio.wait_for(super().__call__(scope,receive,send),RESPONSE_WALL)
        finally:self.gate.release()


def _run(raw,files,plan,confirm):
    if plan is None:
        result=op.plan(raw,files)
        if not isinstance(result,bytes) or not 0<len(result)<=op.MAX_PLAN:raise ValueError('Plan fuera de límites.')
        return result,'application/json'
    artifact,report=op.execute(raw,files,plan,confirm)
    receipt=op.canonical(report)
    if not isinstance(artifact,bytes) or not 0<len(artifact)<=package.MAX_PACKAGE or not 0<len(receipt)<=MAX_RECEIPT or report['package']!=op.ident(artifact):raise ValueError('Salida de revisión fuera de límites o contradictoria.')
    return struct.pack('>I',len(receipt))+receipt+artifact,'application/octet-stream'



def _drawing_run(raw,files,plan,confirm):
    if plan is None:
        result=drawing.plan(raw,files)
        if not isinstance(result,bytes) or not 0<len(result)<=drawing.MAX_PLAN:raise ValueError('Plan de dibujo fuera de límites.')
        return result,'application/json'
    artifact,receipt=drawing.execute_with_receipt(raw,files,plan,confirm)
    if not isinstance(artifact,bytes) or not 0<len(artifact)<=DRAWING_MAX_OUTPUT or not isinstance(receipt,bytes) or not 0<len(receipt)<=drawing.MAX_RECEIPT:
        raise ValueError('Salida de dibujo supera límites del portal; usa CLI con sus límites.')
    report=drawing.decode(receipt,drawing.MAX_RECEIPT)
    if drawing.canonical(report)!=receipt or report.get('archive')!=drawing.ident(artifact):raise ValueError('Recibo de dibujo contradictorio.')
    return struct.pack('>I',len(receipt))+receipt+artifact,'application/octet-stream'


def _compose(raw_closure,raw_gate,raw_selection,files,confirmation):
    raw,preview=composer.compose_candidate_bytes(raw_closure,raw_gate,raw_selection,files,max_total=MAX_SOURCES)
    if confirmation is None:return op.canonical(preview),'application/json'
    composer.confirm_candidate(preview,confirmation)
    return raw,'application/json'


def _compose_pins(raw_closure,raw_gate,raw_selection,pins_raw):
    pins=op.decode(pins_raw,MAX_COMPOSE_PINS)
    op.require(isinstance(pins,list) and 1<=len(pins)<=31 and all(op.exact(p,("name","bytes","sha256")) and isinstance(p["name"],str) and op.NAME.fullmatch(p["name"]) and type(p["bytes"]) is int and p["bytes"]>0 and isinstance(p["sha256"],str) and HASH.fullmatch(p["sha256"]) for p in pins),"Identidades de transporte de composición inválidas.")
    op.require(len({p["name"].casefold() for p in pins})==len(pins) and len({p["sha256"] for p in pins})==len(pins),"Fuentes de transporte duplicadas o ambiguas.")
    if sum(p["bytes"] for p in pins)>MAX_SOURCES:raise InputError(413,"Fuentes superan 32 MiB del portal local; usa CLI con sus límites.")
    _,_,_,items=composer.validate_source_sizes(raw_closure,raw_gate,raw_selection,{p["name"]:p["bytes"] for p in pins},max_total=MAX_SOURCES)
    op.require([p["name"] for p in pins]==[n for n,_ in items],"Orden de transporte no coincide con selección exacta.")
    return pins

def _drawing_inventory_pins(raw_spec,raw_pins):
    spec=drawing.decode(raw_spec,DRAWING_SPEC_MAX);pins=drawing.decode(raw_pins,DRAWING_PINS_MAX)
    drawing.require(drawing.exact(spec,("models","template","flat_selection","combined_selection")),"Selección de inventario inválida.")
    names=drawing_composer._names(spec["models"],spec["template"])
    drawing_composer._flat(spec["flat_selection"]);drawing_composer._combined(spec["combined_selection"])
    drawing.require(spec["flat_selection"] is None or spec["combined_selection"] is None,"Selecciona un solo modo de papel.")
    drawing.require(isinstance(pins,list) and len(pins)==len(names),"Identidades de inventario inválidas.")
    ids=[drawing.source_identity(x,".dxf" if i==len(names)-1 else ".ifc",drawing_composer.MAX_DXF if i==len(names)-1 else drawing_composer.compiler.MAX_FILE) for i,x in enumerate(pins)]
    drawing.require([x["name"] for x in ids]==names and len({x["sha256"] for x in ids})==len(ids),"Identidades de inventario repetidas o distintas a selección.")
    if sum(x["bytes"] for x in ids)>MAX_SOURCES:raise InputError(413,"Fuentes superan 32 MiB del portal local.")
    drawing.require(sum(x["bytes"] for x in ids[:-1])<=drawing_composer.compiler.MAX_TOTAL,"IFC fuera de límites ordinarios.")
    return spec,ids


def _drawing_inventory(spec,files):
    return drawing_composer.inventory(spec["models"],spec["template"],files,spec["flat_selection"],spec["combined_selection"])


def _drawing_compose(inventory,choices,files,confirmation):
    return drawing_composer.compose(inventory,choices,files,confirmation)


def create_app(token_digest=None,*,port=8765):
    """No valid digest means disabled, even if accidentally served."""
    if type(port) is not int or not 1<=port<=65535:raise ValueError('Puerto local inválido.')
    from app.local_mixed_portal import routes as mixed_routes,MIXED_HEADERS
    from app.local_readiness_portal import routes as readiness_routes,READINESS_HEADERS
    from app.local_mixed_composer_portal import routes as mixed_composer_routes,HEADERS as MIXED_COMPOSE_HEADERS
    from app.local_mixed_revision_portal import routes as mixed_revision_routes,HEADER as MIXED_REVISION_HEADER,ROUTE as MIXED_REVISION_ROUTE
    host=f'127.0.0.1:{port}';origin='http://'+host;gate=threading.BoundedSemaphore(1)
    assets={"/":((ASSETS/'index.html').read_bytes(),'text/html'),"/app.js":((ASSETS/'app.js').read_bytes(),'application/javascript'),"/drawing-compose.js":((ASSETS/'drawing-compose.js').read_bytes(),'application/javascript'),"/mixed-drawing.js":((ASSETS/'mixed-drawing.js').read_bytes(),'application/javascript'),"/readiness.js":((ASSETS/'readiness.js').read_bytes(),'application/javascript'),"/mixed-compose.js":((ASSETS/'mixed-compose.js').read_bytes(),'application/javascript'),"/mixed-revision.js":((ASSETS/'mixed-revision.js').read_bytes(),'application/javascript'),"/style.css":((ASSETS/'style.css').read_bytes(),'text/css')}
    def guard(request,post=False):
        if not isinstance(token_digest,str) or not HASH.fullmatch(token_digest):return fail(404,'Portal local deshabilitado.')
        scope=request.scope;hs=scope.get('headers',[])
        if len(hs)>64 or sum(len(k)+len(v) for k,v in hs)>16*1024:return fail(431,'Cabeceras exceden límites.')
        try:
            if scope.get('scheme')!='http' or scope.get('query_string') or scope.get('client',(None,))[0]!='127.0.0.1' or tuple(scope.get('server') or ())!=('127.0.0.1',port) or header(request,'host')!=host:
                return fail(403,'Acceso exclusivamente local no autorizado.')
            if any(k.lower() in (b'forwarded',b'x-real-ip',b'via') or k.lower().startswith(b'x-forwarded-') for k,v in hs):return fail(403,'No se admite proxy.')
            origins=values(request,'origin')
            if origins and origins!=[origin.encode('ascii')]:return fail(403,'Origen no autorizado.')
            if post:
                if origins!=[origin.encode('ascii')]:return fail(403,'Origen local explícito requerido.')
                auth=header(request,'authorization')
                if not auth.startswith('Bearer ') or not TOKEN.fullmatch(auth[7:]) or not hmac.compare_digest(hashlib.sha256(auth[7:].encode('ascii')).hexdigest(),token_digest):return fail(403,'Acceso local no autorizado.')
            elif values(request,'content-length') not in ([],[b'0']) or any(k.lower() in (b'transfer-encoding',b'content-encoding') for k,v in hs):return fail(400,'Recurso estático no admite cuerpo.')
        except (InputError,TypeError,IndexError,ValueError):return fail(403,'Acceso local no autorizado.')
        if values(request,MIXED_REVISION_HEADER) and request.url.path!=MIXED_REVISION_ROUTE:return fail(400,'Encuadre de comparación no corresponde a esta operación.')
        return None
    async def static(request):
        denied=guard(request)
        if denied is not None:return denied
        data,typ=assets[request.url.path];return Response(data,media_type=typ,headers=HEADERS)
    async def operate(request:Request):
        denied=guard(request,True)
        if denied is not None:return denied
        is_drawing=request.url.path in ('/drawing-plan','/drawing-execute')
        execute=request.url.path in ('/execute','/drawing-execute')
        operator=drawing if is_drawing else op
        max_body=operator.MAX_ORDER+MAX_SOURCES+(operator.MAX_PLAN if execute else 0)
        try:
            if any(values(request,k) for k in ('x-closure-config-length','x-gate-config-length','x-selection-length','x-pins-length','x-drawing-spec-length','x-drawing-inventory-length','x-drawing-choices-length',*MIXED_HEADERS,*READINESS_HEADERS,*MIXED_COMPOSE_HEADERS)):raise InputError(400,'Plan o ejecución no admite declaraciones de composición.')
            if header(request,'content-type')!='application/octet-stream':raise InputError(415,'Carga binaria de longitud exacta requerida.')
            if any(k.lower() in (b'transfer-encoding',b'content-encoding') for k,v in request.scope['headers']):raise InputError(400,'No se admite compresión ni carga sin longitud.')
            total=length(request,'content-length',max_body)
            olen=length(request,'x-order-length',operator.MAX_ORDER)
            plen=length(request,'x-plan-length',operator.MAX_PLAN) if execute else 0
            if execute:
                confirmation=header(request,'x-confirmation-sha256')
                if not HASH.fullmatch(confirmation):raise InputError(400,'Confirmación exacta requerida.')
            elif values(request,'x-plan-length') or values(request,'x-confirmation-sha256'):raise InputError(400,'Plan inicial no admite confirmación ni plan previo.')
            else:confirmation=None
            if not olen+plen<total:raise InputError(400,'Longitudes de carga contradictorias.')
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,'Operador local ocupado. Espera a que termine la operación anterior.')
        transferred=False
        try:
            body=FramedBody(request,total);raw=await body.take(olen)
            _,entries=await bounded_thread(operator.order_inputs,raw);source_total=sum(e['bytes'] for e in entries)
            if source_total>MAX_SOURCES:raise InputError(413,'Fuentes superan 32 MiB del portal local; usa CLI con sus límites.')
            if olen+source_total+plen!=total:raise InputError(400,'Longitudes no coinciden con orden exacta.')
            files={}
            for e in entries:
                b=await body.take(e['bytes'])
                if not hmac.compare_digest(await bounded_thread(op.raw_sha,b),e['sha256']):raise InputError(422,'Fuente exacta no coincide con SHA declarado.')
                files[e['name']]=b
            plan=await body.take(plen) if execute else None
            await body.finish()
            data,typ=await bounded_thread(_drawing_run if is_drawing else _run,raw,files,plan,confirmation)
            response=AdmittedResponse(data,gate,typ);transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except ClientDisconnect:return fail(400,'Carga interrumpida.')
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError) as e:return fail(422,str(e)[:240] or 'Orden no verificable.')
        except Exception:return fail(422,'No se pudo comprobar la orden documental local.')
        finally:
            if not transferred:gate.release()
    async def compose(request:Request):
        denied=guard(request,True)
        if denied is not None:return denied
        confirmed=request.url.path=='/compose'
        try:
            if header(request,'content-type')!='application/octet-stream':raise InputError(415,'Carga binaria de longitud exacta requerida.')
            if any(k.lower() in (b'transfer-encoding',b'content-encoding') for k,v in request.scope['headers']):raise InputError(400,'No se admite compresión ni carga sin longitud.')
            if any(values(request,k) for k in ('x-order-length','x-plan-length','x-drawing-spec-length','x-drawing-inventory-length','x-drawing-choices-length',*MIXED_HEADERS,*READINESS_HEADERS,*MIXED_COMPOSE_HEADERS)):raise InputError(400,'Composición no admite orden, plan ni inventario de dibujo.')
            total=length(request,'content-length',MAX_COMPOSE_BODY)
            clen=length(request,'x-closure-config-length',composer.MAX_CLOSURE_CONFIG);glen=length(request,'x-gate-config-length',composer.MAX_GATE_CONFIG)
            slen=length(request,'x-selection-length',composer.MAX_SELECTION);plen=length(request,'x-pins-length',MAX_COMPOSE_PINS)
            if not clen+glen+slen+plen<total:raise InputError(400,'Longitudes de composición contradictorias.')
            if confirmed:
                confirmation=header(request,'x-confirmation-sha256')
                if not HASH.fullmatch(confirmation):raise InputError(400,'Confirmación de composición exacta requerida.')
            elif values(request,'x-confirmation-sha256'):raise InputError(400,'Vista previa de composición no admite confirmación.')
            else:confirmation=None
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,'Operador local ocupado. Espera a que termine la operación anterior.')
        transferred=False
        try:
            body=FramedBody(request,total)
            raw_closure=await body.take(clen);raw_gate=await body.take(glen);raw_selection=await body.take(slen);pins_raw=await body.take(plen)
            pins=await bounded_thread(_compose_pins,raw_closure,raw_gate,raw_selection,pins_raw)
            if clen+glen+slen+plen+sum(p['bytes'] for p in pins)!=total:raise InputError(400,'Longitudes de composición no coinciden con fuentes exactas.')
            files={}
            for pin in pins:
                b=await body.take(pin['bytes'])
                if not hmac.compare_digest(await bounded_thread(op.raw_sha,b),pin['sha256']):raise InputError(422,'Fuente exacta no coincide con SHA declarado.')
                files[pin['name']]=b
            await body.finish()
            data,typ=await bounded_thread(_compose,raw_closure,raw_gate,raw_selection,files,confirmation)
            response=AdmittedResponse(data,gate,typ);transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except ClientDisconnect:return fail(400,'Carga interrumpida.')
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError,op.csv.Error) as e:return fail(422,str(e)[:240] or 'Composición no verificable.')
        except Exception:return fail(422,'No se pudo comprobar la composición local.')
        finally:
            if not transferred:gate.release()
    async def drawing_compose(request:Request):
        denied=guard(request,True)
        if denied is not None:return denied
        inventory=request.url.path=='/drawing-inventory';confirmed=request.url.path=='/drawing-compose'
        try:
            if header(request,'content-type')!='application/octet-stream':raise InputError(415,'Carga binaria de longitud exacta requerida.')
            if any(k.lower() in (b'transfer-encoding',b'content-encoding') for k,v in request.scope['headers']):raise InputError(400,'No se admite compresión ni carga sin longitud.')
            forbidden=('x-order-length','x-plan-length','x-closure-config-length','x-gate-config-length','x-selection-length',*MIXED_HEADERS,*READINESS_HEADERS,*MIXED_COMPOSE_HEADERS)+(('x-drawing-inventory-length','x-drawing-choices-length') if inventory else ('x-drawing-spec-length','x-pins-length'))
            if any(values(request,k) for k in forbidden):raise InputError(400,'Encuadre de inventario/composición de dibujo inválido.')
            total=length(request,'content-length',MAX_SOURCES+DRAWING_SPEC_MAX+DRAWING_PINS_MAX if inventory else DRAWING_COMPOSE_BODY)
            alen=length(request,'x-drawing-spec-length',DRAWING_SPEC_MAX) if inventory else length(request,'x-drawing-inventory-length',drawing_composer.MAX_INVENTORY)
            blen=length(request,'x-pins-length',DRAWING_PINS_MAX) if inventory else length(request,'x-drawing-choices-length',drawing_composer.MAX_CHOICES)
            if alen+blen>=total:raise InputError(400,'Longitudes contradictorias.')
            if confirmed:
                confirmation=header(request,'x-confirmation-sha256')
                if not HASH.fullmatch(confirmation):raise InputError(400,'Confirmación exacta requerida.')
            elif values(request,'x-confirmation-sha256'):raise InputError(400,'Inventario o candidata no admite confirmación.')
            else:confirmation=None
        except InputError as e:return fail(e.status,e.message)
        if not gate.acquire(False):return fail(429,'Operador local ocupado. Espera a que termine la operación anterior.')
        transferred=False
        try:
            body=FramedBody(request,total);a=await body.take(alen);b=await body.take(blen)
            if inventory:spec,ids=await bounded_thread(_drawing_inventory_pins,a,b)
            else:
                _,ids,_=await bounded_thread(drawing_composer.inventory_inputs,a)
                if sum(x['bytes'] for x in ids)>MAX_SOURCES:raise InputError(413,'Fuentes superan 32 MiB del portal local.')
            if alen+blen+sum(x['bytes'] for x in ids)!=total:raise InputError(400,'Longitudes no coinciden con fuentes declaradas.')
            files={}
            for x in ids:
                raw=await body.take(x['bytes'])
                if not hmac.compare_digest(await bounded_thread(op.raw_sha,raw),x['sha256']):raise InputError(422,'Fuente exacta no coincide con SHA declarado.')
                files[x['name']]=raw
            await body.finish()
            data=await bounded_thread(_drawing_inventory,spec,files) if inventory else await bounded_thread(_drawing_compose,a,b,files,confirmation)
            cap=drawing_composer.MAX_INVENTORY if inventory else drawing_composer.MAX_DIAGNOSTIC
            if not isinstance(data,bytes) or not 0<len(data)<=cap:raise ValueError('Resultado de composición de dibujo fuera de límite.')
            response=AdmittedResponse(data,gate,'application/json');transferred=True;return response
        except InputError as e:return fail(e.status,e.message)
        except ClientDisconnect:return fail(400,'Carga interrumpida.')
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError,OverflowError) as e:return fail(422,str(e)[:240] or 'Composición de dibujo no verificable.')
        except Exception:return fail(422,'No se pudo comprobar la composición local de dibujo.')
        finally:
            if not transferred:gate.release()
    return Starlette(routes=[Route(path,static,methods=['GET']) for path in assets]+[Route('/plan',operate,methods=['POST']),Route('/execute',operate,methods=['POST']),Route('/drawing-plan',operate,methods=['POST']),Route('/drawing-execute',operate,methods=['POST']),Route('/compose-preview',compose,methods=['POST']),Route('/compose',compose,methods=['POST']),Route('/drawing-inventory',drawing_compose,methods=['POST']),Route('/drawing-compose-preview',drawing_compose,methods=['POST']),Route('/drawing-compose',drawing_compose,methods=['POST'])]+mixed_routes(guard,gate)+readiness_routes(guard,gate)+mixed_composer_routes(guard,gate)+mixed_revision_routes(guard,gate))
