"""Outer ASGI request limits for document workflows, before form parsing.

This is intentionally not a tenant quota, ingress limit, or shared queue.
No request body is copied, buffered, persisted or replayed by this middleware.
"""
import os
from threading import Lock

from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.ifc_runtime import _detected_default,MAX_KERNELS

MIB = 1024 * 1024
FALLBACK_LIMIT = 100 * MIB
# Independent of individual API/file checks: includes multipart boundary/fields.
# Scope includes descendants (including alternate/added endpoints) but not
# unrelated sibling paths. Largest current request is two 48 MiB issue ZIPs.
ROUTE_LIMITS = {
    '/api/v1/upload': settings.max_file_size + 4*MIB,
    # Experimental cabida requests contain declared metadata, not original
    # files. Bound JSON admission before parsing/recalculation/ReportLab.
    '/api/v1/calculate': 1*MIB,
    '/api/v1/validate': 1*MIB,
    '/api/v1/reports': 4*MIB,
    '/api/v1/coordination': 54*MIB,
    '/api/v1/cad-revision': 72*MIB,
    '/api/v1/plan-compiler': 68*MIB,
    '/api/v1/plan-compiler/order/import-preview': 3*MIB,
    '/api/v1/plan-compiler/order/import-export': 3*MIB,
    # Native stationery adds up to 15 MiB; repeated native reissue takes
    # previous 48 MiB ZIP + two independently bounded 60 MiB IFC versions +
    # 15 MiB stationery + 2 MiB manifest and multipart overhead.
    '/api/v1/plan-compiler/generate': 84*MIB,
    '/api/v1/plan-compiler/generate-hybrid': 84*MIB,
    '/api/v1/plan-compiler/native-reissue/inspect': 52*MIB,
    '/api/v1/plan-compiler/native-reissue/preview': 192*MIB,
    '/api/v1/plan-compiler/native-reissue/export': 192*MIB,
    '/api/v1/drawing-set': 18*MIB,
    '/api/v1/specialty-set': 18*MIB,
    '/api/v1/plan-source': 18*MIB,
    '/api/v1/site-design': 18*MIB,
    '/api/v1/shared-office/models': 18*MIB,
    '/api/v1/permit-file': 18*MIB,
    '/api/v1/cad-base': 24*MIB,
    '/api/v1/anchor-revision': 40*MIB,
    '/api/v1/issue-assembly': 100*MIB,
    '/api/v1/project-reissue': 84*MIB,
    '/api/v1/issue-gate': 56*MIB,
    '/api/v1/release-closure': 16*MIB,
    '/api/v1/office-mapping-profile': 20*MIB,
    '/api/v1/office-format-triage': 2*MIB,
    '/api/v1/office-format-triage/mapping-candidates': 2*MIB,
    '/api/v1/office-format-triage/reverify': 5*MIB,
    '/api/v1/office-format-triage/manual-instruction': 4*MIB,
    '/api/v1/office-format-triage/manual-observation': 3*MIB,
    '/api/v1/release-ledger': 30*MIB,
    '/api/v1/release-ledger/review-package': 34*MIB,
    '/api/v1/release-ledger/review-archive-replay': 43*MIB,
    '/api/v1/release-ledger/document-review-template': 43*MIB,
    '/api/v1/release-ledger/document-review-build': 45*MIB,
    '/api/v1/receipt-inspect': 9*MIB,
    '/api/v1/ifc-products': 22*MIB,
    '/api/v1/ifc-product-delta': 40*MIB,
    '/api/v1/ifc-closure-verification': 54*MIB,
    '/api/v1/ifc-cross-guid': 40*MIB,
    '/api/v1/project-review': 56*MIB,
}
# Full IFC compilation/reconciliation can prefetch two native kernels within
# one document request. Admitting a second such request would allocate only
# half of what it needs and can fail after the 15s kernel wait. Reserve the
# ENTIRE document budget before multipart parsing for these routes. Anchor
# export's optional build flag is in the body, so treat it conservatively.
HEAVY_ROUTES = frozenset({
    '/api/v1/drawing-set/generate',
    '/api/v1/specialty-set/generate',
    '/api/v1/site-design/model',
    '/api/v1/permit-file/build',
    '/api/v1/plan-compiler/generate',
    '/api/v1/plan-compiler/generate-hybrid',
    '/api/v1/plan-compiler/anchors/export',
    '/api/v1/plan-compiler/anchors/schedule/export',
    '/api/v1/plan-compiler/native-reissue/preview',
    '/api/v1/plan-compiler/native-reissue/export',
    '/api/v1/ifc-closure-verification/verify',
    '/api/v1/ifc-cross-guid/candidates',
    '/api/v1/ifc-cross-guid/declare',
    '/api/v1/issue-gate/change-fields/ocr-corroborate',
    '/api/v1/project-reissue/preview',
    '/api/v1/project-reissue/export',
    '/api/v1/anchor-revision/preview',
    '/api/v1/anchor-revision/export',
})
HEAVY_PREFIXES = ('/api/v1/cad-revision/reissue', '/api/v1/cad-base/reissue', '/api/v1/native-reissue')



def _default_slots():
    try:
        configured=os.getenv('ARCHITECT_MAX_DOCUMENT_REQUESTS')
        if configured is not None:
            return max(1,min(2,int(configured)))
    except ValueError:
        pass
    return min(_detected_default(),MAX_KERNELS)


def _route_path(scope):
    path=scope.get('path','')
    root=scope.get('root_path','').rstrip('/')
    if root and (path==root or path.startswith(root+'/')):
        path=path[len(root):]
    return path


def _heavy_route(scope):
    path=_route_path(scope).rstrip('/')
    return path in HEAVY_ROUTES or any(path==p or path.startswith(p+'/') for p in HEAVY_PREFIXES)


def _route_limit(scope,limits):
    if scope['type']!='http' or scope['method'] not in ('POST','PUT','PATCH'):
        return None
    path=_route_path(scope)
    for prefix,limit in sorted(limits.items(),key=lambda item:-len(item[0])):
        if path==prefix or path.startswith(prefix+'/'):
            return limit
    # New multipart upload routes are never silently unguarded.
    for name,value in scope.get('headers',[]):
        if name.lower()==b'content-type' and value.split(b';',1)[0].strip().lower()==b'multipart/form-data':
            return FALLBACK_LIMIT
    return None


def _declared_length(headers,limit):
    values=[v.strip() for k,v in headers if k.lower()==b'content-length']
    if not values:
        return None
    if len(values)!=1 or not values[0] or not values[0].isdigit() or any(k.lower()==b'transfer-encoding' for k,_ in headers):
        raise ValueError('Content-Length inválido o ambiguo.')
    # Compare decimal lengths without unbounded int conversion (Python's own
    # integer conversion threshold is substantially larger than the allowed body).
    digits=values[0].lstrip(b'0') or b'0'
    ceiling=str(limit).encode('ascii')
    if len(digits)>len(ceiling) or (len(digits)==len(ceiling) and digits>ceiling):
        return limit+1
    return int(digits)


def _response(status,detail):
    headers={'Cache-Control':'no-store'}
    if status==429:
        headers['Retry-After']='5'
    return JSONResponse({'detail':detail},status_code=status,headers=headers)


def _oversize(limit):
    return (413,f'Solicitud demasiado grande. Máximo {limit/MIB:g} MiB incluidos archivos y formulario.')


class WeightedAdmission:
    """Atomic whole-request permit accounting, no partial reservation or queue."""
    def __init__(self,capacity):
        if type(capacity) is not int or capacity<1:
            raise ValueError('Document admission requires positive integer capacity')
        self.capacity=capacity
        self.available=capacity
        self.lock=Lock()

    def try_acquire(self,weight):
        with self.lock:
            if not 1<=weight<=self.available:
                return False
            self.available-=weight
            return True

    def release(self,weight):
        with self.lock:
            if not 1<=weight<=self.capacity-self.available:
                raise RuntimeError('Document admission released more permits than acquired')
            self.available+=weight


class DocumentAdmissionMiddleware:
    def __init__(self,app,*,slots=None,limits=None):
        self.app=app
        self.limits=ROUTE_LIMITS if limits is None else limits
        self.gate=WeightedAdmission(_default_slots() if slots is None else slots)

    async def __call__(self,scope,receive,send):
        limit=_route_limit(scope,self.limits)
        if limit is None:
            await self.app(scope,receive,send)
            return
        try:
            declared=_declared_length(scope.get('headers',[]),limit)
        except ValueError as exc:
            await _response(400,str(exc))(scope,receive,send)
            return
        if declared is not None and declared>limit:
            await _response(*_oversize(limit))(scope,receive,send)
            return
        weight=self.gate.capacity if _heavy_route(scope) else 1
        if not self.gate.try_acquire(weight):
            await _response(429,'Motor documental ocupado; vuelve a intentar en unos segundos.')(scope,receive,send)
            return
        received=0
        finished=False
        rejected=None
        response_started=False
        replacement_sent=False

        async def bounded_receive():
            nonlocal received,finished,rejected
            if rejected:
                # Raise the parser's own exception class: supported Starlette
                # versions close partially spooled files on MultiPartException.
                # Let FastAPI unwind normally and replace its generic 400 below.
                raise MultiPartException(rejected[1])
            message=await receive()
            if message['type']=='http.request':
                received+=len(message.get('body',b''))
                if received>limit:
                    rejected=_oversize(limit)
                elif declared is not None and (received>declared or (not message.get('more_body',False) and received!=declared)):
                    rejected=(400,'El tamaño recibido no coincide con Content-Length.')
                elif not message.get('more_body',False):
                    finished=True
            elif message['type']=='http.disconnect' and not finished:
                rejected=(400,'La carga se interrumpió antes de completarse.')
            if rejected:
                raise MultiPartException(rejected[1])
            return message

        async def bounded_send(message):
            nonlocal response_started,replacement_sent
            if rejected and not response_started:
                if not replacement_sent:
                    await _response(*rejected)(scope,receive,send)
                    replacement_sent=True
                return
            if message['type']=='http.response.start':
                response_started=True
            # If an app has already sent its headers before consuming the
            # body we cannot retroactively change them. Current document routes
            # always parse the full input before beginning their response.
            await send(message)

        try:
            try:
                await self.app(scope,bounded_receive,bounded_send)
            except MultiPartException:
                if rejected is None or response_started:
                    raise
                if not replacement_sent:
                    await _response(*rejected)(scope,receive,send)
                    replacement_sent=True
        finally:
            # Includes app errors, cancellation, disconnected clients, and
            # successful processing/export. No queued unbounded uploads.
            self.gate.release(weight)
