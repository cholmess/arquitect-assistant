"""Gate of a server that anybody on the Internet can reach. Off unless ARCHITECT_PUBLIC_HOST is set.

The drawing tools were made for one computer and ask nobody's name. Here they
belong to the office: no upload is read before its sender is known. Shared
projects keep their own rules and always ask for the personal key in a header.
The tools also accept it in a cookie that page code cannot read, so they work in
whatever browser has already entered the office.
"""
import os
import re
from http.cookies import CookieError, SimpleCookie

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.core.shared_office import OFFICE

HOST = 'ARCHITECT_PUBLIC_HOST'
SHARED = '/api/v1/shared-office'
# Whoever arrives has no key yet: the status, a new office (asks for the server's key) and an invitation.
OPEN = {('GET', SHARED), ('POST', SHARED + '/offices'), ('POST', SHARED + '/join')}
COOKIE = '__Host-oficina'
ATTRIBUTES = 'Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age='
NAME = re.compile(r'(?=.{4,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}\Z')


def public_host():
    """The configured name, or None. A wrong one stops the server instead of opening it."""
    value = os.getenv(HOST, '')
    if value and not NAME.match(value):
        raise ValueError(f'{HOST} debe ser un nombre de dominio en minúsculas, sin https:// ni barras.')
    return value or None


def cookie_key(headers):
    found = SimpleCookie()
    try:
        found.load('; '.join(headers.get(b'cookie', ())))
    except CookieError:
        return ''
    return found[COOKIE].value if COOKIE in found else ''


class PublicSiteMiddleware:
    def __init__(self, app, host, who):
        self.app, self.host, self.who = app, host, who

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        path = scope['path']
        if path == '/health':  # Only the container asks; the proxy does not publish it.
            return await self.app(scope, receive, send)

        async def refuse(status, detail):
            await JSONResponse({'detail': detail}, status_code=status, headers={'Cache-Control': 'no-store'})(scope, receive, send)

        headers = {}
        for name, value in scope['headers']:
            headers.setdefault(name.lower(), []).append(value.decode('latin-1'))
        if not self.own(scope, headers):
            return await refuse(403, 'Abre esta página por HTTPS, desde su propia dirección.')
        if not path.startswith('/api/v1/'):
            return await refuse(404, 'No existe.')
        if (scope['method'], path) in OPEN:
            return await self.app(scope, receive, send)

        shared = path.startswith(SHARED + '/')
        parts = headers.get(b'authorization', [''])[0].split(' ')
        given = parts[1] if len(parts) == 2 and parts[0].lower() == 'bearer' else ''
        kept = cookie_key(headers)
        me = await run_in_threadpool(self.who, given if shared or given else kept)
        if not me:
            return await refuse(401, 'Tu acceso a esta oficina terminó. Pide un enlace nuevo.' if shared else 'Esta herramienta es para quienes trabajan en la oficina. Entra primero en «Oficina» con tu enlace y vuelve a intentar.')
        if me['company_kind'] != OFFICE:
            if not shared:
                return await refuse(403, 'Esta herramienta es sólo para la oficina de arquitectura.')
            return await self.app(scope, receive, send)

        leaves = path == SHARED + '/leave'
        if not given or kept == given and not leaves:
            return await self.app(scope, receive, send)
        line = f'{COOKIE}=; {ATTRIBUTES}0' if leaves else f'{COOKIE}={given}; {ATTRIBUTES}{365 * 86400}'

        async def remember(message):
            if message['type'] == 'http.response.start':
                message = {**message, 'headers': [*message.get('headers', ()), (b'set-cookie', line.encode('ascii'))]}
            await send(message)
        await self.app(scope, receive, remember)

    def own(self, scope, headers):
        hosts, origins = headers.get(b'host', []), headers.get(b'origin', [])
        return (scope['scheme'] == 'https' and len(hosts) == 1 and hosts[0].lower().removesuffix(':443') == self.host
                and (not origins or origins == ['https://' + self.host])
                and all(v.lower() in ('same-origin', 'none') for v in headers.get(b'sec-fetch-site', ())))
