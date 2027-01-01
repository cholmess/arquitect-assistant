"""What probar.sh runs: the whole application on this computer, with the fictional project and one access per role.

Never for a server: /accesos lets whoever uses this computer enter as anybody of the fictional office.
"""
import hashlib
import html
import os
import shutil
import sys
import threading
import warnings
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'scripts')]
MANAGER = 'Tomás Fuentes'
ROLES = {
    'gerencia': ('Gerente general', 'Ve los atrasos, lo que espera aprobación y los pagos. No cambia los planos.'),
    'socio': ('Socia', 'Aprueba los cambios, le presenta las entregas al mandante y a la constructora, y cobra.'),
    'arquitecto': ('Equipo de arquitectura', 'Propone cambios al modelo y responde observaciones.'),
    'mandante': ('Mandante', 'Ve qué cambió, cuánto cuesta y qué le cobran, y lo acepta o lo objeta.'),
    'constructora': ('Constructora', 'Recibe los planos y compara lo contratado con lo actual.'),
}


def web_hash():
    """Every file that ends up in the screens."""
    found = hashlib.sha256()
    web = ROOT / 'frontend'
    for path in sorted([*(web / 'src').rglob('*'), *(web / 'public').rglob('*'), *web.glob('*.json'), *web.glob('*.mjs'), web / 'index.html']):
        if path.is_file() and path.name != '.DS_Store':
            found.update(str(path.relative_to(web)).encode() + b'\0' + hashlib.sha256(path.read_bytes()).digest())
    return found.hexdigest()


def seed(folder):
    from app.core import shared_builder, shared_client, shared_office
    import generate_recorrido
    clocks = [(m, name, getattr(m, name)) for m in (shared_office, shared_client, shared_builder) for name in ('now', 'today') if hasattr(m, name)]
    draft = folder / 'datos-preparando'
    shutil.rmtree(draft, ignore_errors=True)
    draft.mkdir(mode=0o700)
    generate_recorrido.build(draft)
    for module, name, real in clocks:  # The story has its own calendar; from here on, today is today.
        setattr(module, name, real)
    office = shared_builder.SiteOffice(draft)
    with office.db() as db:
        partner = dict(office._member(db, db.execute("SELECT id FROM members WHERE role='socio'").fetchone()['id']))
    office.join(office.invite(partner, MANAGER, 'gerencia'))
    shutil.rmtree(folder / 'datos', ignore_errors=True)
    draft.rename(folder / 'datos')


PAGE = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Accesos de prueba</title>
<style>body{{margin:0;background:#f6f4ef;color:#1d1d1b;font:17px/1.5 system-ui,sans-serif}}main{{max-width:760px;margin:0 auto;padding:56px 24px}}h1{{font-weight:500;font-size:34px;line-height:1.2;margin:0 0 12px}}
p{{margin:0 0 12px;color:#55534d}}ul{{list-style:none;margin:36px 0;padding:0;border-top:1px solid #cfcbc0}}li{{border-bottom:1px solid #cfcbc0}}li a{{display:block;padding:18px 0;color:inherit;text-decoration:none}}
li a:hover strong,li a:focus-visible strong{{text-decoration:underline}}strong{{font-weight:600}}small{{display:block;font-size:15px;color:#55534d}}</style>
<main><h1>¿Como quién quieres entrar?</h1><p>La casa, las personas y los montos son ficticios. Puedes cambiar lo que quieras.</p><ul>{people}</ul>
<p>Cada navegador recuerda a una persona a la vez. Para ver a dos al mismo tiempo, abre la segunda en una ventana privada.</p><p><a href="/">Ir a la portada</a> · <a href="/juego">Dibujar los planos de un modelo</a></p></main></html>"""


def application(folder):
    os.environ['ARCHITECT_SHARED_OFFICE_DIR'] = str(folder / 'datos')
    for name in ('ARCHITECT_SHARED_OFFICE_SETUP_SHA256', 'ARCHITECT_PUBLIC_HOST'):
        os.environ.pop(name, None)
    os.environ.setdefault('ARCHITECT_IFC_MAX_KERNELS', '2')
    warnings.filterwarnings('ignore', message='Field name "register"')
    from fastapi import HTTPException
    from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
    from app.api.shared_office import office
    from main import app
    web = (folder / 'web').resolve()
    app.router.routes = [r for r in app.router.routes if getattr(r, 'path', None) != '/']

    @app.get('/accesos', include_in_schema=False)
    def people():
        with office().db() as db:
            found = db.execute('SELECT m.id, m.name, m.role, c.name AS company FROM members m JOIN companies c ON c.id=m.company WHERE m.active=1 ORDER BY m.rowid').fetchall()
        found = sorted(found, key=lambda m: list(ROLES).index(m['role']))
        said = lambda m: f'<strong>{html.escape(m["name"])}</strong> · {ROLES[m["role"]][0]}, {html.escape(m["company"])}<small>{ROLES[m["role"]][1]}</small>'
        return HTMLResponse(PAGE.format(people=''.join(f'<li><a href="/accesos/{m["id"]}">{said(m)}</a></li>' for m in found)), headers={'Cache-Control': 'no-store'})

    @app.get('/accesos/{member}', include_in_schema=False)
    def enter(member: str):
        with office().db(True) as db:
            if not db.execute('SELECT 1 FROM members WHERE id=? AND active=1', (member,)).fetchone():
                raise HTTPException(404)
            return RedirectResponse(f'/oficina#entrar={office()._invite(db, member)}', 303, headers={'Cache-Control': 'no-store'})

    @app.get('/{rest:path}', include_in_schema=False)
    def screens(rest: str):
        if rest.startswith('api/'):
            raise HTTPException(404)
        asked = (web / rest).resolve()
        if asked.is_file() and asked.is_relative_to(web):
            return FileResponse(asked)
        return FileResponse(web / 'index.html', headers={'Cache-Control': 'no-cache'})
    return app


def serve(folder, port):
    import uvicorn
    site = f'http://localhost:{port}/accesos'

    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                print(f'\nLista: {site}\nDeja esta ventana abierta. Para cerrar la aplicación: Control + C.', flush=True)
                if not os.getenv('SIN_NAVEGADOR'):
                    threading.Thread(target=webbrowser.open, args=(site,), daemon=True).start()
    Server(uvicorn.Config(application(folder), host='127.0.0.1', port=port, log_level='warning')).run()


def main(order, folder, *rest):
    folder = Path(folder)
    stamp = folder / 'web.sha256'
    if order == 'web-al-dia':
        return 0 if stamp.is_file() and stamp.read_text() == web_hash() else 1
    if order == 'web-lista':
        stamp.write_text(web_hash())
    elif order == 'datos':
        seed(folder)
    elif order == 'servir':
        serve(folder, int(rest[0]))
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
