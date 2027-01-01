"""The trial of probar.sh, already running, as whoever downloaded it uses it: every role, and the engine behind a change and a set of plans."""
import io
import os
import re
import urllib.request
import uuid
import zipfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = f"http://localhost:{os.environ.get('PUERTO', '8123')}"
HOUSE = ROOT / 'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc'
SEES = {'Tomás Fuentes': 'Estudio Norte', 'Sofía Rojas': 'Estudio Norte', 'Ana Díaz': 'Estudio Norte', 'Benjamín Soto': 'Estudio Norte', 'Marta Vidal': None, 'Pablo Reyes': None, 'Elena Mora': None, 'Iván Pérez': None}


def plans():
    edge = uuid.uuid4().hex
    data = (f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="casa.ifc"\r\n\r\n'.encode() + HOUSE.read_bytes() + f'\r\n--{edge}--\r\n'.encode())
    asked = urllib.request.Request(BASE + '/api/v1/drawing-set/generate', data, {'Content-Type': f'multipart/form-data; boundary={edge}'})
    with urllib.request.urlopen(asked, timeout=300) as answer, zipfile.ZipFile(io.BytesIO(answer.read())) as pack:
        assert any(n.endswith('.pdf') for n in pack.namelist()), pack.namelist()


def run():
    shots, errors = os.environ.get('SCREENSHOT_DIR'), []
    with sync_playwright() as p:
        options = {'executable_path': os.environ['CHROMIUM_PATH']} if os.environ.get('CHROMIUM_PATH') else {}
        browser = p.chromium.launch(**options)

        def enter(name):
            page = browser.new_context(viewport={'width': 1280, 'height': 860}, locale='es-CL').new_page()
            page.set_default_timeout(30000)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(BASE + '/accesos')
            if shots and name == 'Sofía Rojas':
                page.screenshot(path=f'{shots}/accesos.png')
            page.get_by_role('link', name=re.compile(name)).click()
            page.get_by_role('button', name='Entrar').click()
            expect(page.get_by_role('heading', name=SEES[name] or 'Casa Los Robles').first).to_be_visible()
            expect(page.get_by_text('Casa Los Robles').first).to_be_visible()
            if shots:
                page.screenshot(path=f"{shots}/{name.split()[0]}.png")
            return page
        pages = {name: enter(name) for name in SEES}
        # The same link works again: it makes a new access each time.
        enter('Marta Vidal')
        sofia = pages['Sofía Rojas']
        sofia.get_by_role('link', name='Casa Los Robles').first.click()
        sofia.get_by_role('button', name='Revisar y decidir').first.click()
        sofia.get_by_role('button', name='Aprobar versión 5').click()
        expect(sofia.get_by_role('heading', name='Versión vigente: 5')).to_be_visible(timeout=120000)
        for path in ('/', '/juego', '/recorrido'):
            sofia.goto(BASE + path)
            expect(sofia.get_by_role('heading').first).to_be_visible()
        browser.close()
    plans()
    assert not errors, errors
    print('PASS: the trial works for every role')


if __name__ == '__main__':
    run()
