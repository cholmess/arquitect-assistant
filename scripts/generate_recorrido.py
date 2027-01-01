"""The fictional project of /recorrido, told by the real engine.

    python scripts/generate_recorrido.py           # rewrite the files
    python scripts/generate_recorrido.py --check   # verify the committed story

A house changes three times and a fourth change waits. Every step goes through the shared
office: who proposes, who approves, what was declared, what was asked and not answered, what
the client accepted, what each payment still lacks, and how today differs from the contract drawings. People, dates and amounts are invented; drawings, areas, comparisons and sheets are not.
"""
import argparse
import contextlib
import io
import json
import sys
import tempfile
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
import ifcopenshell
import ifcopenshell.api.root

from app.core import model_versions, shared_builder, shared_client, shared_office
from app.core.drawing_set import compile_set

HOUSE = ROOT / 'frontend/public/examples/casa-dos-pisos/casa-especialidades.ifc'
OUT = ROOT / 'frontend/public/examples/recorrido'
TODAY = date(2026, 12, 28)


def named(f, name):
    return next(e for e in f.by_type('IfcElement') + f.by_type('IfcSpace') if e.Name == name)


# Names an architect would give, for the few elements the story talks about.
NAMES = {'Muro poniente P1 ventana 1': 'Ventanal del estar', 'Muro poniente P1 vano 1': 'Vano del ventanal', 'Tabique dormitorios': 'Tabique entre dormitorios',
         'Clóset 1': 'Clóset principal', 'Tabique escalera P1 puerta 1': 'Puerta de la cocina', 'Tabique escalera P1 vano 1': 'Vano de la cocina'}


def points(f, name):
    name = NAMES.get(name, name)
    return named(f, name).Representation.Representations[0].Items[0].SweptArea.OuterCurve.Points


def move(f, name, axis, old, new):
    """Every corner at `old` goes to `new`."""
    for p in points(f, name):
        at = list(p.Coordinates)
        if abs(at[axis] - old) < 1e-6:
            at[axis] = new
            p.Coordinates = at


def slide(f, name, axis, by):
    """The same piece in another place; its placement may be shared, so it gets its own."""
    piece = next((e for e in f.by_type('IfcElement') if e.Name in (name, NAMES.get(name))))
    at = [0., 0., 0.]
    at[axis] = by
    piece.ObjectPlacement = f.createIfcLocalPlacement(piece.ObjectPlacement, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(at)))


def clear_doors(f):
    """In the example house two doors hit a wall and a closet when they open. Not in this one."""
    for name in ('Muro sur P1 puerta 3', 'Muro sur P1 vano 3'):
        slide(f, name, 0, -.35)
    slide(f, 'Interruptor 1', 0, -.37)  # the first one is beside that door
    slide(f, 'Clóset 1', 0, -.8)


def wider_window(f):
    """The living room window reaches the corner of the garden."""
    for name in ('Muro poniente P1 ventana 1', 'Muro poniente P1 vano 1'):
        move(f, name, 1, 3.0, 4.4)
    named(f, 'Ventanal del estar').OverallWidth = 3.0


def bigger_bedroom(f):
    """The wall between the bedrooms moves 25 cm."""
    old = sorted({p.Coordinates[1] for p in points(f, 'Tabique dormitorios')})
    slide(f, 'Tabique dormitorios', 1, .25)
    slide(f, 'Clóset 1', 1, .25)
    move(f, '201', 1, old[0], old[0] + .25)
    move(f, '202', 1, old[1], old[1] + .25)


def third_bedroom(f):
    """The study becomes a bedroom: a bed comes in and the desk goes."""
    named(f, '203').LongName = 'Dormitorio 3'
    bed = named(f, 'Escritorio')
    bed.Name, bed.GlobalId = 'Cama 3', '2RecorridoCama3Fictici'
    for p, at in zip(points(f, 'Cama 3'), ((9.2, .25), (10.15, .25), (10.15, 2.2), (9.2, 2.2), (9.2, .25))):
        p.Coordinates = at
    bed.Representation.Representations[0].Items[0].Depth = .5


def open_kitchen(f):
    """The kitchen loses its door and its opening grows."""
    move(f, 'Tabique escalera P1 vano 1', 1, 2.1, 1.75)
    named(f, 'Vano de la cocina').Representation.Representations[0].Items[0].Depth = 2.4
    ifcopenshell.api.root.remove_product(f, product=named(f, 'Puerta de la cocina'))


def build(folder=None):
    """The files of /recorrido. With a folder, its office stays there, to be used."""
    clock = {'now': ''}
    shared_office.now = shared_client.now = shared_builder.now = lambda: clock['now'] + '+00:00'
    shared_office.today = shared_client.today = lambda: date.fromisoformat(clock['now'][:10])
    at = lambda when: clock.update(now=when + ':00')
    with contextlib.nullcontext(folder) if folder else tempfile.TemporaryDirectory() as folder:
        Path(folder).chmod(0o700)
        office = shared_builder.SiteOffice(folder)
        at('2026-11-02T13:00')
        people = {'Sofía Rojas': office.who(office.create('Estudio Norte', 'Sofía Rojas', 'socio'))}
        sofia = people['Sofía Rojas']
        for name in ('Ana Díaz', 'Benjamín Soto'):
            people[name] = office.who(office.join(office.invite(sofia, name, 'arquitecto')))
        ana, ben = people['Ana Díaz'], people['Benjamín Soto']
        project = office.create_project(sofia, {'name': 'Casa Los Robles', 'stage': 'Proyecto de ejecución', 'lead': ana['id'], 'due_title': 'Planos finales para la obra', 'due_date': '2027-01-15'})
        model = ifcopenshell.file.from_string(HOUSE.read_text())
        clear_doors(model)
        for old, new in NAMES.items():
            named(model, old).Name = new
        text = lambda: model.to_string().encode()

        def draw():
            while job := office.undrawn():
                office.drawn(job[0], job[1], model_versions.sheets(job[2]))

        def approve(proposal, version):
            office.approve(sofia, proposal, version, {}, '')
            draw()

        approve(office.propose(ana, project, 0, 'Modelo inicial', 'Anteproyecto aceptado por el mandante.', text()), 0)

        # The client reads only what the office presents, and answers it.
        office.share(sofia, project, {'name': 'Familia Vidal'})
        marta = office.who(office.join(office.invite_client(sofia, project, 'Marta Vidal')))
        seen = lambda: office.client_project(marta, project)

        def deliver(message, sent, answered):
            at(sent)
            unsent = office.client_project(sofia, project)['office']
            office.deliver(sofia, project, {'version': unsent['version'], 'message': message, 'changes': unsent['unsent']})
            at(answered)
            for c in seen()['deliveries'][0]['changes']:
                office.decide_change(marta, c['id'], {'ok': True})

        def bill(title, amount, **what):
            office.request_payment(sofia, project, {'amount': amount, **what})
            return next(p['id'] for p in seen()['payments'] if p['title'] == title)
        deliver('Este es el anteproyecto completo.', '2026-11-03T13:10', '2026-11-04T22:15')
        sheets = lambda *names: [{'kind': 'sheets', 'family': k} for k in names]
        at('2026-11-04T22:20')
        office.propose_plan(sofia, project, {'currency': 'UF', 'milestones': [
            {'title': 'Anteproyecto', 'amount': 9000, 'needs': sheets('plan', 'elevation')},
            {'title': 'Planos para construir', 'amount': 16000, 'needs': [*sheets('plan', 'section', 'elevation'), {'kind': 'paper', 'title': 'Memoria de cálculo firmada'}]}]})
        at('2026-11-05T12:00')
        office.decide_plan(marta, seen()['new_plan']['id'], {'ok': True})
        first, final = (m['id'] for m in seen()['plan']['milestones'])
        at('2026-11-05T14:30')
        paid = bill('Anteproyecto', 9000, milestone=first)
        at('2026-11-06T13:00')
        office.decide_payment(marta, paid, {'ok': True, 'missing': []})
        office.pay(marta, paid, {'on': '2026-11-06'})

        # The construction company signs with the first drawings; later changes are compared with them.
        at('2026-11-06T14:00')
        office.share_builder(sofia, project, {'name': 'Constructora Litre'})
        pablo = office.who(office.join(office.invite_builder(sofia, project, 'Pablo Reyes')))
        site = lambda: office.builder_project(pablo, project)

        def hand_over(message, sent, answered):
            at(sent)
            unsent = office.builder_project(sofia, project)['office']
            office.deliver_builder(ana, project, {'version': unsent['version'], 'message': message, 'changes': unsent['unsent']})
            at(answered)
            office.decide_builder(pablo, site()['deliveries'][0]['id'], {'ok': True})
        hand_over('Los planos con que se firma el contrato.', '2026-11-06T14:30', '2026-11-06T19:10')
        office.propose_contract(sofia, project, {'delivery': site()['deliveries'][0]['id'], 'days': 7})
        at('2026-11-07T13:00')
        office.decide_contract(pablo, site()['new_contract']['id'], {'ok': True})

        for version, (edit, who, title, reason, asked, cost, delay, sent, done) in enumerate((
            (wider_window, ana, 'Ventana del estar hasta la esquina', 'Quiere ver el jardín completo desde el comedor.', 'Mandante', 1_850_000, 6, '2026-11-09T14:20', '2026-11-10T15:05'),
            (bigger_bedroom, ben, 'Dormitorio principal más grande', 'La cama y los veladores no caben con el clóset.', 'Mandante', 420_000, 2, '2026-11-23T18:40', '2026-11-24T12:30'),
            (third_bedroom, ana, 'El estudio pasa a ser dormitorio', 'La familia crece y trabajará en el estar.', 'Mandante', 0, 0, '2026-12-07T13:10', '2026-12-09T13:45')), 1):
            edit(model)
            at(sent)
            proposal = office.propose(who, project, version, title, reason, text(), asked, cost, delay)
            at(done)
            approve(proposal, version)
            if version == 2:
                deliver('Los dos cambios que pediste, dibujados.', '2026-11-25T13:00', '2026-11-26T21:40')
                hand_over('La ventana del estar y el dormitorio principal, ya aprobados por el mandante.', '2026-11-27T13:30', '2026-11-30T12:15')
        deliver('El estudio ya figura como dormitorio.', '2026-12-10T13:00', '2026-12-11T20:05')
        hand_over('El estudio pasa a dormitorio. No cambia la obra gruesa.', '2026-12-14T12:30', '2026-12-15T13:40')
        at('2026-12-15T14:20')
        window = next(c for d in seen()['deliveries'] for c in d['changes'] if c['cost'] == 1_850_000)
        bill(window['title'], 2_150_000, change=window['id'])
        current = text()

        open_kitchen(model)
        at('2026-12-16T14:00')
        waiting = office.propose(ben, project, 4, 'Cocina abierta al pasillo', 'El vano propuesto deja pasar los muebles y la luz.', text(), 'Constructora', 2_400_000, 10)
        at('2026-12-17T12:10')
        office.ask_builder(pablo, project, {'text': 'La ventana del estar creció a tres metros. ¿Qué dintel lleva? Sin ese dato no podemos pedir el fierro.', 'days': 7})
        at('2026-12-21T13:00')
        bill('Planos para construir', 16000, milestone=final)
        at(f'{TODAY}T13:00')
        office.expire()
        draw()
        while job := office.unmeasured():
            kind, group, key, blob = job
            value = {'elements': model_versions.quantities(blob)} if kind == 'measure' else model_versions.compare(*blob)
            value.pop('touched', None)
            office.measured(kind, group, key, value)
        state = next(p for p in office.state(sofia)['projects'] if p['id'] == project)
        detail = office.project(sofia, project)
        told = lambda d, **extra: {**{k: d[k] for k in ('number', 'title', 'reason', 'asked_by', 'cost', 'delay', 'author', 'created_at', 'changes', 'sheets')}, **extra}
        steps = [told(v, approver=v['approver'], plan=office.plan(sofia, project, v['number'] - 1, v['number']) if v['number'] > 1 else None) for v in reversed(detail['versions'])]
        proposal = next(p for p in detail['proposals'] if p['status'] == 'open')
        history = office.history(sofia, project, limit=100)
        page = seen()
        client = {'company': page['company'], 'person': marta['name'], 'plan': {k: page['plan'][k] for k in ('currency', 'total')}, 'paid': page['paid'],
                  'payments': [{k: p[k] for k in ('number', 'title', 'extra', 'amount', 'currency', 'status', 'created_at', 'paid_on', 'checks')} for p in page['payments']]}
        work = site()
        question, compared = work['questions'][0], work['comparison']
        builder = {'company': work['company'], 'person': pablo['name'], 'contract': {k: work['contract'][k] for k in ('delivery', 'decider', 'decided_at', 'days')}, 'punctuality': work['punctuality'],
                   'question': {k: question[k] for k in ('author', 'owner', 'text', 'days', 'due', 'created_at')},
                   'comparison': {k: compared[k] for k in ('verdict', 'now', 'gross', 'quantities', 'changes')}}
        story = {'fictional': True, 'today': TODAY.isoformat(), 'office': 'Estudio Norte', 'project': {k: state[k] for k in ('name', 'stage', 'lead_name', 'due_title', 'due_date', 'version', 'approved')},
                 'versions': steps, 'waiting': told(proposal, base=proposal['base'], plan=office.proposal_plan(sofia, waiting)), 'client': client, 'builder': builder,
                 'events': [{k: e[k] for k in ('at', 'who', 'text') if k in e} for e in history['events']]}
    with zipfile.ZipFile(io.BytesIO(compile_set('casa-los-robles.ifc', current, {'project': 'Casa Los Robles (proyecto ficticio)', 'office': 'Estudio Norte'}))) as pack:
        manifest = json.loads(pack.read('manifest.json'))
        sheets = {f"{s['code']}.svg": pack.read(s['preview']) for s in manifest['sheets']}
    story['sheets'] = [{'code': s['code'], 'title': s['title']} for s in manifest['sheets']]
    story['areas'] = manifest['areas']['floors']
    return {'historia.json': json.dumps(story, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode(), 'casa-los-robles.ifc': current, **sheets}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    files = build()
    if parser.parse_args().check:
        assert json.loads((OUT / 'historia.json').read_bytes()) == json.loads(files['historia.json']), 'the fictional project differs from its generator'
        print('PASS: the fictional project matches its generator')
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (OUT / name).write_bytes(data)
        print(name, len(data))


if __name__ == '__main__':
    main()
