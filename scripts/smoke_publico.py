"""A published server as the people who use it see it, over real HTTPS, before and after losing its data.

SMOKE_SITE is its name, SMOKE_KEY the key that preparar.py showed and SMOKE_ADMIN the command that runs office_admin there.
"""
import json
import os
import re
import shlex
import subprocess
import urllib.error
import urllib.request
import ssl
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE, KEY = os.environ['SMOKE_SITE'], os.environ['SMOKE_KEY']
ADMIN = shlex.split(os.environ['SMOKE_ADMIN'])
HOUSE = ROOT / 'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc'


def admin(*order):
    done = subprocess.run([*ADMIN, *order], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def run():
    errors = []
    with sync_playwright() as p:
        options = {'args': [f'--host-resolver-rules=MAP {SITE} 127.0.0.1', '--no-proxy-server']}
        if os.environ.get('CHROMIUM_PATH'):
            options['executable_path'] = os.environ['CHROMIUM_PATH']
        browser = p.chromium.launch(**options)

        def person():
            # The rehearsal certificate is not from a public authority.
            page = browser.new_context(ignore_https_errors=True, locale='es-CL').new_page()
            page.set_default_timeout(20000)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('console', lambda m: 'Content Security Policy' in m.text and errors.append(m.text))
            return page
        base = f'https://{SITE}'

        stranger = person()
        for path in ('/', '/juego', '/recorrido'):
            stranger.goto(base + path)
            expect(stranger.get_by_role('heading').first).to_be_visible()
        upload = """async () => { const f = new FormData(); f.append('file', new Blob(['x']), 'a.ifc');
            const r = await fetch('/api/v1/drawing-set/generate', {method: 'POST', body: f}); return [r.status, (await r.json()).detail]; }"""
        status, detail = stranger.evaluate(upload)
        assert status == 401 and 'Entra primero en «Oficina»' in detail, (status, detail)

        sofia = person()
        sofia.goto(base + '/oficina')
        sofia.get_by_label('Nombre de la oficina').fill('Estudio Norte')
        sofia.get_by_label('Tu nombre').fill('Sofía Rojas')
        sofia.get_by_label(re.compile('[Cc]lave')).fill(KEY)
        sofia.get_by_role('button', name='Crear oficina').click()
        expect(sofia.get_by_role('link', name='Personas')).to_be_visible()
        status, detail = sofia.evaluate(upload)
        assert status not in (401, 403), (status, detail)  # It reached the tool, which rejects that file.
        assert 'oficina' not in sofia.evaluate('document.cookie')

        sofia.get_by_role('button', name='Nuevo proyecto').click()
        sofia.get_by_label('Nombre del proyecto').fill('Casa Los Robles')
        sofia.get_by_role('button', name='Crear proyecto').click()
        sofia.get_by_role('button', name='Subir el modelo').click()
        sofia.get_by_label('Modelo con tus cambios').set_input_files(HOUSE)
        sofia.get_by_label('Qué cambiaste').fill('Modelo inicial')
        sofia.get_by_label('Por qué').fill('Anteproyecto')
        sofia.get_by_role('button', name='Enviar propuesta').click()
        sofia.get_by_role('button', name='Revisar y decidir').click(timeout=60000)
        sofia.get_by_role('button', name='Aprobar versión 1').click()
        expect(sofia.get_by_role('heading', name='Versión vigente: 1')).to_be_visible(timeout=60000)

        copied = admin('respaldar')
        assert "'oficinas': 1, 'modelos': 1" in copied, copied
        admin('al-dia')
        member = next(line for line in admin('personas').splitlines() if 'Sofía Rojas' in line).split(' | ')[0]
        link = admin('enlace', member).strip()
        other = person()
        other.goto(link)
        other.get_by_role('button', name='Entrar').click()
        expect(other.get_by_role('link', name='Casa Los Robles')).to_be_visible()
        browser.close()
    assert not errors, errors
    print(json.dumps({'sitio': base, 'respaldo': copied.strip()}, ensure_ascii=False))


if __name__ == '__main__':
    run()
