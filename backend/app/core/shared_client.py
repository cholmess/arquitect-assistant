"""What an architecture office shares with the client who pays for a project.

The client never reads the office's own state or history. Everything they get is
built here from what the office presented: deliveries, the changes in each one,
the payment plan and its requests. Whatever the client decides is kept and
cannot be edited by either side.
"""
import json
import re
import secrets
import sqlite3
import zlib
from datetime import date, timedelta

from app.core import model_versions
from app.core.model_versions import ARCHITECTURE, SPECIALTIES
from app.core.office_words import amount_text, day, local, tell
from app.core.shared_documents import DocumentOffice
from app.core.shared_office import CLIENT, OFFICE, OfficeError, clean, clean_date, entry_hash, now, sheet_changes, today

ANSWER_DAYS = 7
QUIET_DAYS = 21  # Without a delivery, the client is told how long it has been.
MAX_MILESTONES, MAX_NEEDS, MAX_AMOUNT, MAX_DELAY = 30, 20, 10**13, 3650
CURRENCIES = ('CLP', 'UF')  # UF is kept in hundredths.
ID = re.compile(r'[0-9a-f]{16}\Z')
# Sheets a payment may ask for: how they are recorded, and their name.
FAMILIES = {'plan': 'Plantas', 'roof': 'Planta de cubierta', 'section': 'Cortes', 'elevation': 'Elevaciones', 'site': 'Emplazamiento', 'areas': 'Cuadro de superficies', 'estructura': 'Estructura',
            'agua_potable': 'Agua potable', 'alcantarillado': 'Alcantarillado', 'gas': 'Gas', 'electricidad': 'Electricidad', 'climatizacion': 'Climatización'}
DRAWN_WITH_ARCHITECTURE = ('plan', 'roof', 'section', 'elevation', 'site', 'areas')

SCHEMA = """
CREATE TABLE IF NOT EXISTS client_access(project TEXT PRIMARY KEY REFERENCES projects, company TEXT NOT NULL REFERENCES companies, model INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, since TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS client_deliveries(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, version INTEGER NOT NULL, previous INTEGER, message TEXT NOT NULL,
  changes TEXT, due TEXT NOT NULL, author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL, UNIQUE(project, number));
CREATE TABLE IF NOT EXISTS client_changes(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, delivery TEXT NOT NULL REFERENCES client_deliveries, first INTEGER NOT NULL DEFAULT 0, title TEXT NOT NULL, reason TEXT NOT NULL,
  asked_by TEXT NOT NULL, cost INTEGER, delay INTEGER, replaces TEXT UNIQUE REFERENCES client_changes, answer TEXT NOT NULL DEFAULT '', author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','accepted','objected')), decider TEXT REFERENCES members, decided_at TEXT, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS client_plans(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, currency TEXT NOT NULL, milestones TEXT NOT NULL, author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','accepted','objected','withdrawn')), decider TEXT REFERENCES members, decided_at TEXT, note TEXT NOT NULL DEFAULT '', UNIQUE(project, number));
CREATE TABLE IF NOT EXISTS client_papers(project TEXT NOT NULL REFERENCES projects, need TEXT NOT NULL, title TEXT NOT NULL, note TEXT NOT NULL, author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL,
  receiver TEXT REFERENCES members, received_at TEXT, PRIMARY KEY(project, need));
CREATE TABLE IF NOT EXISTS client_payments(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, milestone TEXT, change TEXT REFERENCES client_changes, title TEXT NOT NULL, amount INTEGER NOT NULL, currency TEXT NOT NULL,
  message TEXT NOT NULL, author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','accepted','objected','withdrawn','paid')),
  checks TEXT, decider TEXT REFERENCES members, decided_at TEXT, note TEXT NOT NULL DEFAULT '', paid_on TEXT, UNIQUE(project, number), CHECK((milestone IS NULL) <> (change IS NULL)));
CREATE TRIGGER IF NOT EXISTS client_deliveries_fixed BEFORE UPDATE ON client_deliveries BEGIN SELECT RAISE(ABORT, 'deliveries are kept'); END;
CREATE TRIGGER IF NOT EXISTS client_changes_fixed BEFORE UPDATE OF id, project, delivery, title, reason, asked_by, cost, delay, replaces, answer, author, created_at ON client_changes BEGIN SELECT RAISE(ABORT, 'changes are kept'); END;
CREATE TRIGGER IF NOT EXISTS client_changes_decided BEFORE UPDATE ON client_changes WHEN OLD.status<>'open' BEGIN SELECT RAISE(ABORT, 'decisions are kept'); END;
CREATE TRIGGER IF NOT EXISTS client_plans_fixed BEFORE UPDATE OF id, project, number, currency, milestones, author, created_at ON client_plans BEGIN SELECT RAISE(ABORT, 'plans are kept'); END;
CREATE TRIGGER IF NOT EXISTS client_plans_decided BEFORE UPDATE ON client_plans WHEN OLD.status<>'open' BEGIN SELECT RAISE(ABORT, 'decisions are kept'); END;
CREATE TRIGGER IF NOT EXISTS client_papers_received BEFORE UPDATE ON client_papers WHEN OLD.received_at IS NOT NULL BEGIN SELECT RAISE(ABORT, 'receipts are kept'); END;
CREATE TRIGGER IF NOT EXISTS client_payments_fixed BEFORE UPDATE OF id, project, number, milestone, change, title, amount, currency, message, author, created_at ON client_payments BEGIN SELECT RAISE(ABORT, 'payments are kept'); END;
CREATE TRIGGER IF NOT EXISTS client_payments_decided BEFORE UPDATE ON client_payments WHEN OLD.status<>'open' AND NOT (OLD.status='accepted' AND NEW.status='paid') BEGIN SELECT RAISE(ABORT, 'decisions are kept'); END;
""" + ''.join(f"CREATE TRIGGER IF NOT EXISTS client_{t}_kept BEFORE DELETE ON client_{t} BEGIN SELECT RAISE(ABORT, 'kept'); END;\n" for t in ('deliveries', 'changes', 'plans', 'papers', 'payments'))

MONEY = ('client.plan', 'client.paper', 'client.payment')
n = lambda count, one, many: f'{count} {one if count == 1 else many}'


def number(value, what, limit, least=None):
    if value is None:
        return None
    if type(value) is not int or abs(value) > limit or least is not None and value < least:
        raise OfficeError(f'{what} no es válido.')
    return value


def listed(value, what, limit):
    if not isinstance(value, list) or len(value) > limit or not all(isinstance(v, dict) for v in value):
        raise OfficeError(f'{what} no es válido.')
    return value


def stamped(found):
    """What an outsider sees, with a counter that moves only when that changes."""
    return {**found, 'rev': zlib.crc32(json.dumps(found, sort_keys=True).encode()) or 1}


class ProjectOffice(DocumentOffice):
    """An office that also deals with the client of each project."""

    def __init__(self, folder):
        super().__init__(folder)
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.executescript(SCHEMA)
            if 'version' not in {c[1] for c in db.execute('PRAGMA table_info(client_changes)')}:  # offices created before it
                db.execute('ALTER TABLE client_changes ADD COLUMN version INTEGER')
            db.execute("CREATE TRIGGER IF NOT EXISTS client_changes_version BEFORE UPDATE OF version ON client_changes BEGIN SELECT RAISE(ABORT, 'changes are kept'); END")
            db.commit()
        finally:
            db.close()

    # Who may enter.
    def _access(self, db, project):
        return db.execute('SELECT a.*, c.name AS company_name FROM client_access a JOIN companies c ON c.id=a.company WHERE a.project=?', (project,)).fetchone()

    def _sees(self, db, me, row):
        access = self._access(db, row['id'])
        return bool(access and access['active'] and access['company'] == me['company'] and me['company_kind'] == CLIENT and (me['projects'] is None or row['id'] in json.loads(me['projects'])))

    def _side(self, db, me, project, action=None):
        """Whoever asks, the project and whether they come from the client.
        The office needs `action`; None is for what only the client does."""
        fresh = self._member(db, me['id'])
        if not fresh or not fresh['active']:
            raise OfficeError('Tu acceso terminó.', 401)
        if fresh['company_kind'] == OFFICE:
            if action is None:
                raise OfficeError('Sólo el mandante puede hacerlo.', 403)
            return (*self._need(db, me, action, project), False)
        row = db.execute('SELECT * FROM projects WHERE id=? AND office=?', (project, me['office'])).fetchone()
        if not row or not self._sees(db, fresh, row):
            raise OfficeError('Este proyecto no existe o no tienes acceso.', 404)
        return fresh, row, True

    def _client(self, db, me, project):
        """Only for the client of this project."""
        me, row, _ = self._side(db, me, project)
        return me, row

    def _shared(self, db, project):
        access = self._access(db, project)
        if not access or not access['active']:
            raise OfficeError('Primero comparte el proyecto con su mandante.', 409)
        return access

    def _item(self, db, table, item, what='Esto'):
        row = db.execute(f'SELECT * FROM {table} WHERE id=?', (item if isinstance(item, str) else '',)).fetchone()
        if not row:
            raise OfficeError(f'{what} no existe.', 404)
        return row

    def share(self, me, project, raw):
        """Name the client of a project, choose whether they get the model, or stop sharing."""
        with self.db(True) as db:
            me, row = self._need(db, me, 'people', project)
            access = self._access(db, project)
            if raw.get('active') is False:
                if access and access['active']:
                    db.execute('UPDATE client_access SET active=0 WHERE project=?', (project,))
                    self._log(db, me, 'client.stopped', project, company=access['company_name'])
                return
            model = int(raw['model'] is True) if 'model' in raw else access['model'] if access else 0
            if raw.get('name') is not None:
                name = clean(raw['name'], 'el nombre del mandante')
                found = db.execute('SELECT * FROM companies WHERE office=? AND kind=? AND name=?', (me['office'], CLIENT, name)).fetchone()
                company = found['id'] if found else secrets.token_hex(8)
                if not found:
                    db.execute('INSERT INTO companies VALUES(?,?,?,?)', (company, me['office'], name, CLIENT))
            elif access:
                name, company = access['company_name'], access['company']
            else:
                raise OfficeError('Falta el nombre del mandante.')
            if access and access['company'] != company and any(db.execute(f'SELECT 1 FROM {t} WHERE project=? LIMIT 1', (project,)).fetchone() for t in ('client_deliveries', 'client_plans')):
                raise OfficeError(f"Este proyecto ya tiene entregas o pagos con {access['company_name']}. Crea otro proyecto para un mandante distinto.", 409)
            if access and (access['company'], access['model'], access['active']) == (company, model, 1):
                return
            db.execute('INSERT INTO client_access VALUES(?,?,?,1,?) ON CONFLICT(project) DO UPDATE SET company=excluded.company, model=excluded.model, active=1', (project, company, model, now()))
            self._log(db, me, 'client.shared', project, company=name, model=bool(model), again=bool(access and access['active'] and access['company'] == company))

    def invite_client(self, me, project, name):
        name = clean(name, 'el nombre de la persona')
        with self.db(True) as db:
            me, _ = self._need(db, me, 'people', project)
            access = self._shared(db, project)
            self._room(db, me)
            member = secrets.token_hex(8)
            db.execute('INSERT INTO members(id,office,company,name,role) VALUES(?,?,?,?,?)', (member, me['office'], access['company'], name, 'mandante'))
            self._log(db, me, 'client.person', project, name=name, company=access['company_name'])
            return self._invite(db, member)

    # Deliveries and the client's approval of each change.
    def _unsent(self, db, project, last):
        """Approved versions the client has not received. The first delivery is one single thing."""
        if not last:
            v = db.execute('SELECT v.* FROM versions v JOIN projects p ON p.id=v.project AND p.version=v.number WHERE p.id=?', (project,)).fetchone()
            return [{'version': v['number'], 'title': 'Primera entrega', 'reason': '', 'asked_by': '', 'cost': None, 'delay': None}] if v else []
        return [{'version': v['number'], 'title': v['title'], 'reason': v['reason'] or '', 'asked_by': v['asked_by'] or '', 'cost': v['cost'], 'delay': v['delay']} for v in db.execute(
            'SELECT v.number, v.title, r.reason, r.asked_by, r.cost, r.delay FROM versions v LEFT JOIN proposals r ON r.id=v.proposal WHERE v.project=? AND v.number>? ORDER BY v.number', (project, last['version']))]

    def _last(self, db, project):
        return db.execute('SELECT * FROM client_deliveries WHERE project=? ORDER BY number DESC LIMIT 1', (project,)).fetchone()

    def _change(self, raw):
        return {'title': clean(raw.get('title'), 'qué cambia', 80), 'reason': clean(raw.get('reason') or '', 'la explicación', 600, required=False), 'asked_by': clean(raw.get('asked_by') or '', 'quién lo pidió', 80, required=False),
                'cost': number(raw.get('cost'), 'El costo', MAX_AMOUNT), 'delay': number(raw.get('delay'), 'El plazo', MAX_DELAY)}

    def deliver(self, me, project, raw):
        """Present the current version, telling every change since the last delivery."""
        message = clean(raw.get('message') or '', 'el mensaje', 1000, required=False)
        days = number(raw.get('days', ANSWER_DAYS), 'El plazo de respuesta', 90, 1) or ANSWER_DAYS
        items = listed(raw.get('changes'), 'El detalle de los cambios', 1000)
        items = [(i.get('version'), self._change(i)) for i in items]

        def check(db):
            person, row = self._need(db, me, 'deliver', project)
            self._shared(db, project)
            last = self._last(db, project)
            unsent = self._unsent(db, project, last)
            if not unsent:
                raise OfficeError('El mandante ya tiene la versión vigente.' if last else 'El proyecto todavía no tiene una versión aprobada.', 409)
            # Nothing that changed since the last delivery may be left out.
            if raw.get('version') != row['version'] or [i for i, _ in items] != [u['version'] for u in unsent]:
                raise OfficeError('Mientras preparabas la entrega se aprobó otra versión. Vuelve a revisarla.', 409)
            return person, row, last
        with self.db() as db:
            person, row, last = check(db)
            models = [self._load(db, person['office'], self._version(db, project, v)['sha']) for v in (last['version'], row['version'])] if last else None
        changes = None
        if models:
            changes = model_versions.compare(*models)
            changes.pop('touched')
        with self.db(True) as db:
            person, row, before = check(db)
            if (before and before['id']) != (last and last['id']):
                raise OfficeError('Otra persona ya presentó una entrega. Vuelve a revisarla.', 409)
            delivery, sequence, due = secrets.token_hex(8), (last['number'] if last else 0) + 1, (today() + timedelta(days=days)).isoformat()
            db.execute('INSERT INTO client_deliveries VALUES(?,?,?,?,?,?,?,?,?,?)', (delivery, project, sequence, row['version'], last['version'] if last else None, message, json.dumps(changes, ensure_ascii=False) if changes else None, due, person['id'], now()))
            for version, c in items:
                self._add_change(db, person, project, delivery, c, version, first=not last)
            self._log(db, person, 'client.delivered', project, number=sequence, version=row['version'], message=message, due=due, changes=[c for _, c in items])
        return sequence

    def _add_change(self, db, me, project, delivery, c, version, first=False, replaces=None, answer=''):
        db.execute('INSERT INTO client_changes(id,project,delivery,first,title,reason,asked_by,cost,delay,replaces,answer,author,created_at,version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (secrets.token_hex(8), project, delivery, int(first), c['title'], c['reason'], c['asked_by'], c['cost'], c['delay'], replaces, answer, me['id'], now(), version))

    def present_again(self, me, change, raw):
        """An objected change, with an answer and perhaps another cost or term."""
        found, answer = self._change(raw), clean(raw.get('answer'), 'tu respuesta', 600)
        with self.db(True) as db:
            old = self._item(db, 'client_changes', change, 'Ese cambio')
            me, _ = self._need(db, me, 'deliver', old['project'])
            self._shared(db, old['project'])
            if old['status'] != 'objected' or db.execute('SELECT 1 FROM client_changes WHERE replaces=?', (change,)).fetchone():
                raise OfficeError('Sólo se vuelve a presentar un cambio objetado.', 409)
            self._add_change(db, me, old['project'], old['delivery'], found, old['version'], bool(old['first']), change, answer)
            self._log(db, me, 'client.change.again', old['project'], **found, answer=answer)

    def _verdict(self, raw):
        if type(raw.get('ok')) is not bool:
            raise OfficeError('Falta tu decisión.')
        return ('accepted' if raw['ok'] else 'objected'), clean(raw.get('note') or '', 'el motivo', 600, required=not raw['ok'])

    def _decide(self, db, me, table, item, status, note, **more):
        fields = {'status': status, 'note': note, 'decider': me['id'], 'decided_at': now(), **more}
        db.execute(f"UPDATE {table} SET {','.join(k + '=?' for k in fields)} WHERE id=?", (*fields.values(), item))

    def decide_change(self, me, change, raw):
        status, note = self._verdict(raw)
        with self.db(True) as db:
            row = self._item(db, 'client_changes', change, 'Ese cambio')
            me, _ = self._client(db, me, row['project'])
            if row['status'] != 'open':
                raise OfficeError('Este cambio ya tiene respuesta.', 409)
            self._decide(db, me, 'client_changes', change, status, note)
            self._log(db, me, f'client.change.{status}', row['project'], title=row['title'], cost=row['cost'], delay=row['delay'], note=note)

    def delivery(self, me, delivery, what=None):
        """Models of a delivery for whoever may open it: (project, number, before, after, office)."""
        with self.db(True) as db:
            row = self._item(db, 'client_deliveries', delivery, 'Esa entrega')
            me, project, client = self._side(db, me, row['project'], 'view')
            if what == 'modelo' and not (self._access(db, row['project'])['model'] if client else self.may(me, 'download', project)):
                raise OfficeError('La oficina no comparte el modelo de este proyecto.' if client else 'Tu rol no descarga modelos.', 403)
            if client and what:
                seen = db.execute("SELECT 1 FROM events WHERE project=? AND action='client.received' AND member=? AND json_extract(data,'$.number')=? AND json_extract(data,'$.what')=?", (project['id'], me['id'], row['number'], what)).fetchone()
                if not seen:
                    self._log(db, me, 'client.received', project['id'], number=row['number'], what=what)
            sha = lambda v: self._version(db, project['id'], v)['sha']
            after = sha(row['version'])
            return {'name': project['name'], 'number': row['number'], 'office': me['office'], 'before': sha(row['previous']) if row['previous'] else None, 'after': after,
                    'model': self._load(db, me['office'], after) if what else None}

    def delivery_drawing(self, me, delivery):
        found = self.delivery(me, delivery)
        if not found['before']:
            raise OfficeError('La primera entrega no tiene una anterior con qué compararla.', 404)
        return self._drawn_change(found['office'], found['before'], found['after'])

    def change_drawing(self, me, change):
        """One change alone: the version that brought it against the one before, with its elements."""
        with self.db() as db:
            row = self._item(db, 'client_changes', change, 'Ese cambio')
            me, project, _ = self._side(db, me, row['project'], 'view')
            if row['first'] or not row['version'] or row['version'] < 2:
                raise OfficeError('Este cambio no tiene una versión anterior con qué compararse.', 404)
            before, after = (self._version(db, project['id'], v) for v in (row['version'] - 1, row['version']))
        changes = json.loads(after['changes']) if after['changes'] else None
        return {**self._drawn_change(me['office'], before['sha'], after['sha']), 'items': changes['items'] if changes else []}

    # Payment plan.
    def _plans(self, db, project):
        """The agreed plan and the one that waits, if any."""
        agreed = db.execute("SELECT * FROM client_plans WHERE project=? AND status='accepted' ORDER BY number DESC LIMIT 1", (project,)).fetchone()
        last = db.execute('SELECT * FROM client_plans WHERE project=? ORDER BY number DESC LIMIT 1', (project,)).fetchone()
        return agreed, last if last and last['status'] in ('open', 'objected') else None

    def propose_plan(self, me, project, raw):
        """Propose what is paid and against what. It rules only once the client agrees."""
        currency = raw.get('currency')
        if currency not in CURRENCIES:
            raise OfficeError('Elige pesos o UF.')
        rows = listed(raw.get('milestones'), 'El plan de pagos', MAX_MILESTONES)
        if not rows:
            raise OfficeError('El plan necesita al menos un pago.')
        with self.db(True) as db:
            me, _ = self._need(db, me, 'bill', project)
            self._shared(db, project)
            agreed, waiting = self._plans(db, project)
            known = {m['id']: m for p in (agreed, waiting) if p for m in json.loads(p['milestones'])}
            # A paper that changes its name is another paper: the old receipt does not count for it.
            papers = {x['id']: x['title'] for m in known.values() for x in m['needs'] if x['kind'] == 'paper'}
            used, milestones = set(), []

            def keep(value, valid):
                value = value if isinstance(value, str) and ID.match(value) and valid and value not in used else secrets.token_hex(8)
                used.add(value)
                return value
            for raw_row in rows:
                needs, seen = [], set()
                for x in listed(raw_row.get('needs', []), 'Lo que pide cada pago', MAX_NEEDS):
                    if x.get('kind') == 'paper':
                        title = clean(x.get('title'), 'el nombre del documento')
                        needs.append({'kind': 'paper', 'id': keep(x.get('id'), papers.get(x.get('id') if isinstance(x.get('id'), str) else '') == title), 'title': title})
                    elif x.get('kind') == 'sheets' and isinstance(x.get('family'), str) and x['family'] in FAMILIES:
                        if x['family'] not in seen:
                            needs.append({'kind': 'sheets', 'family': x['family']})
                        seen.add(x['family'])
                    else:
                        raise OfficeError('Lo que pide cada pago no es válido.')
                amount = number(raw_row.get('amount'), 'El monto de cada pago', MAX_AMOUNT, 1)
                if amount is None:
                    raise OfficeError('Cada pago necesita un monto.')
                value = raw_row.get('id')
                milestones.append({'id': keep(value, isinstance(value, str) and value in known), 'title': clean(raw_row.get('title'), 'el nombre de cada pago'), 'amount': amount, 'needs': needs})
            # What was already requested keeps its place in the plan.
            new = {m['id']: m for m in milestones}
            for p in db.execute("SELECT DISTINCT milestone FROM client_payments WHERE project=? AND milestone IS NOT NULL AND status IN ('open','accepted','paid')", (project,)):
                old = known[p['milestone']]
                if agreed['currency'] != currency or p['milestone'] not in new or new[p['milestone']]['amount'] != old['amount']:
                    raise OfficeError(f"«{old['title']}» ya tiene un cobro: mantén su monto y su moneda.", 409)
            if waiting and waiting['status'] == 'open':
                db.execute("UPDATE client_plans SET status='withdrawn' WHERE id=?", (waiting['id'],))
            sequence = db.execute('SELECT COUNT(*) FROM client_plans WHERE project=?', (project,)).fetchone()[0] + 1
            db.execute('INSERT INTO client_plans(id,project,number,currency,milestones,author,created_at) VALUES(?,?,?,?,?,?,?)', (secrets.token_hex(8), project, sequence, currency, json.dumps(milestones, ensure_ascii=False), me['id'], now()))
            self._log(db, me, 'client.plan.sent', project, number=sequence, currency=currency, total=sum(m['amount'] for m in milestones), milestones=[{'title': m['title'], 'amount': m['amount']} for m in milestones])

    def decide_plan(self, me, plan, raw):
        status, note = self._verdict(raw)
        with self.db(True) as db:
            row = self._item(db, 'client_plans', plan, 'Ese plan')
            me, _ = self._client(db, me, row['project'])
            if row['status'] != 'open':
                raise OfficeError('Este plan ya tiene respuesta o fue reemplazado.', 409)
            self._decide(db, me, 'client_plans', plan, status, note)
            self._log(db, me, f'client.plan.{status}', row['project'], number=row['number'], currency=row['currency'], total=sum(m['amount'] for m in json.loads(row['milestones'])), note=note)

    def paper(self, me, project, raw):
        """The office declares that it handed over a document the plan asks for."""
        note = clean(raw.get('note') or '', 'la nota', 400, required=False)
        with self.db(True) as db:
            me, _ = self._need(db, me, 'bill', project)
            self._shared(db, project)
            agreed, _ = self._plans(db, project)
            need = next((x for m in json.loads(agreed['milestones']) for x in m['needs'] if x['kind'] == 'paper' and x['id'] == raw.get('need')), None) if agreed else None
            if not need:
                raise OfficeError('El plan acordado no pide ese documento.', 404)
            if db.execute('SELECT 1 FROM client_papers WHERE project=? AND need=?', (project, need['id'])).fetchone():
                raise OfficeError('Ese documento ya figura como entregado.', 409)
            db.execute('INSERT INTO client_papers(project,need,title,note,author,created_at) VALUES(?,?,?,?,?,?)', (project, need['id'], need['title'], note, me['id'], now()))
            self._log(db, me, 'client.paper.sent', project, title=need['title'], note=note)

    def receive_paper(self, me, project, raw):
        with self.db(True) as db:
            me, _ = self._client(db, me, project)
            row = db.execute('SELECT * FROM client_papers WHERE project=? AND need=?', (project, raw.get('need') if isinstance(raw.get('need'), str) else '')).fetchone()
            if not row or row['received_at']:
                raise OfficeError('Ese documento no espera tu confirmación.', 409)
            db.execute('UPDATE client_papers SET receiver=?, received_at=? WHERE project=? AND need=?', (me['id'], now(), project, row['need']))
            self._log(db, me, 'client.paper.received', project, title=row['title'])

    # Payment requests.
    def request_payment(self, me, project, raw):
        message = clean(raw.get('message') or '', 'el mensaje', 600, required=False)
        amount = number(raw.get('amount'), 'El monto', MAX_AMOUNT, 1)
        if amount is None:
            raise OfficeError('Falta el monto.')
        with self.db(True) as db:
            me, _ = self._need(db, me, 'bill', project)
            self._shared(db, project)
            milestone = change = None
            if raw.get('change') is not None:
                row = self._item(db, 'client_changes', raw['change'], 'Ese cambio')
                if row['project'] != project:
                    raise OfficeError('Ese cambio no existe.', 404)
                change, title, currency = row['id'], row['title'], 'CLP'
            else:
                agreed, _ = self._plans(db, project)
                found = next((m for m in json.loads(agreed['milestones']) if m['id'] == raw.get('milestone')), None) if agreed else None
                if not found:
                    raise OfficeError('Elige un pago del plan que acordaron.', 409)
                milestone, title, currency = found['id'], found['title'], agreed['currency']
            sequence = db.execute('SELECT COUNT(*) FROM client_payments WHERE project=?', (project,)).fetchone()[0] + 1
            db.execute('INSERT INTO client_payments(id,project,number,milestone,change,title,amount,currency,message,author,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (secrets.token_hex(8), project, sequence, milestone, change, title, amount, currency, message, me['id'], now()))
            self._log(db, me, 'client.payment.sent', project, number=sequence, title=title, amount=amount, currency=currency, message=message)

    def _payment(self, db, me, payment, client):
        row = self._item(db, 'client_payments', payment, 'Ese estado de pago')
        me, project = self._client(db, me, row['project']) if client else self._need(db, me, 'bill', row['project'])
        return me, project, row

    def withdraw_payment(self, me, payment):
        with self.db(True) as db:
            me, project, row = self._payment(db, me, payment, False)
            if row['status'] != 'open':
                raise OfficeError('Este estado de pago ya tiene respuesta.', 409)
            db.execute("UPDATE client_payments SET status='withdrawn' WHERE id=?", (payment,))
            self._log(db, me, 'client.payment.withdrawn', project['id'], number=row['number'], title=row['title'], amount=row['amount'], currency=row['currency'])

    def decide_payment(self, me, payment, raw):
        status, note = self._verdict(raw)
        with self.db(True) as db:
            me, project, row = self._payment(db, me, payment, True)
            if row['status'] != 'open':
                raise OfficeError('Este estado de pago ya tiene respuesta.', 409)
            checks = self._checks(db, row, self._facts(db, project['id']))
            missing = [c['text'] for c in checks if c['ok'] is not True]
            # What was missing may have changed since the page was read.
            if status == 'accepted' and missing and raw.get('missing') != missing:
                raise OfficeError('Cambió lo que falta para este pago. Revísalo de nuevo.', 409)
            self._decide(db, me, 'client_payments', payment, status, note, checks=json.dumps(checks, ensure_ascii=False))
            self._log(db, me, f'client.payment.{status}', project['id'], number=row['number'], title=row['title'], amount=row['amount'], currency=row['currency'], note=note, missing=missing)

    def pay(self, me, payment, raw):
        on = clean_date(raw.get('on'))
        if not on or date.fromisoformat(on) > today():
            raise OfficeError('La fecha del pago no puede ser futura.')
        with self.db(True) as db:
            me, project, row = self._payment(db, me, payment, True)
            if row['status'] != 'accepted':
                raise OfficeError('Primero da tu conformidad a este estado de pago.', 409)
            db.execute("UPDATE client_payments SET status='paid', paid_on=? WHERE id=?", (on, payment))
            self._log(db, me, 'client.payment.paid', project['id'], number=row['number'], title=row['title'], amount=row['amount'], currency=row['currency'], on=on)

    def _facts(self, db, project):
        """What the client has received so far, against which payments are compared."""
        last = self._last(db, project)
        drawn = json.loads(self._version(db, project, last['version'])['sheets'] or 'null') if last else None
        live = db.execute('SELECT * FROM client_changes c WHERE project=? AND NOT EXISTS(SELECT 1 FROM client_changes x WHERE x.replaces=c.id)', (project,)).fetchall()
        return {'last': last, 'drawn': drawn, 'changes': live, 'papers': {p['need']: p for p in db.execute('SELECT * FROM client_papers WHERE project=?', (project,))},
                'payments': db.execute('SELECT * FROM client_payments WHERE project=? ORDER BY number', (project,)).fetchall(), 'agreed': self._plans(db, project)[0]}

    @staticmethod
    def _need_state(need, facts):
        """ok is True or False, or None when it can't be told.
        It only says whether something is there: nobody here reads if it is complete or well done."""
        if need['kind'] == 'paper':
            p = facts['papers'].get(need['id'])
            if not p:
                return {'ok': False, 'text': f"{need['title']}: no figura como entregado."}
            if not p['received_at']:
                return {'ok': None, 'text': f"{need['title']}: la oficina dice que lo entregó el {day(p['created_at'])}. Falta que el mandante confirme que lo recibió."}
            return {'ok': True, 'text': f"{need['title']}: recibido el {day(p['received_at'])}."}
        name, last, drawn = FAMILIES[need['family']], facts['last'], facts['drawn']
        if not last:
            return {'ok': False, 'text': f'{name}: todavía no hay ninguna entrega.'}
        if drawn is None:
            return {'ok': None, 'text': f"{name}: se están dibujando las láminas de la entrega {last['number']}."}
        if 'error' in drawn:
            return {'ok': None, 'text': f"{name}: no se pudieron dibujar las láminas de la entrega {last['number']}."}
        if (ARCHITECTURE if need['family'] in DRAWN_WITH_ARCHITECTURE else SPECIALTIES) in (drawn.get('failed') or {}):
            return {'ok': None, 'text': f"{name}: no se pudo dibujar esa parte de la entrega {last['number']}, así que no se sabe si trae láminas."}
        found = [s for s in drawn['sheets'] if s.get('family') == need['family']]
        own = [s['code'] for s in found if not s.get('proposed')]
        if own:
            return {'ok': True, 'text': f"{name}: en la entrega {last['number']} ({', '.join(own)})."}
        # Sheets that the program proposes by itself are not the architect's work.
        return {'ok': False, 'text': f"{name}: la entrega {last['number']} no trae láminas." + (' Lo que se ve es una propuesta automática, no un proyecto.' if found else '')}

    def _checks(self, db, payment, facts):
        money = lambda v: amount_text(v, payment['currency'])
        same = [p for p in facts['payments'] if p['number'] < payment['number'] and p['status'] in ('open', 'accepted', 'paid') and (p['milestone'], p['change']) == (payment['milestone'], payment['change'])]
        asked = payment['amount'] + sum(p['amount'] for p in same)
        before = ' Suma los cobros anteriores por lo mismo.' if same else ''
        if payment['change']:
            c = next((c for c in facts['changes'] if c['id'] == payment['change']), None)
            if c is None:  # Presented again after this request.
                return [{'ok': False, 'text': 'El cambio fue objetado y se volvió a presentar. Este cobro es por la propuesta anterior.'}]
            found = [{'ok': c['status'] == 'accepted', 'text': {'accepted': f"El cambio tiene visto bueno desde el {day(c['decided_at'])}." if c['decided_at'] else '', 'open': 'El cambio todavía no tiene visto bueno.', 'objected': 'El cambio fue objetado.'}[c['status']]}]
            if c['cost'] is None:
                return found + [{'ok': False, 'text': 'El cambio se presentó sin decir su costo.'}]
            fits = asked <= c['cost']
            return found + [{'ok': fits, 'text': f"Cobra {money(asked)}{'.' if fits else ', pero'} {'El' if fits else 'el'} cambio se presentó por {money(c['cost'])}.{before}"}]
        m = next((m for m in json.loads(facts['agreed']['milestones']) if m['id'] == payment['milestone']), None) if facts['agreed'] else None
        if not m:
            return [{'ok': False, 'text': 'Este pago ya no está en el plan acordado.'}]
        found = [{**self._need_state(x, facts), 'kind': x['kind']} for x in m['needs']]
        if not m['needs']:
            found.append({'ok': None, 'text': 'El plan no pide nada a cambio de este pago.'})
        if any(x['kind'] == 'sheets' for x in m['needs']):
            for status, words in (('open', 'sin visto bueno'), ('objected', 'con objeciones sin resolver')):
                count = sum(c['status'] == status for c in facts['changes'])
                if count:
                    found.append({'ok': False, 'text': f"Hay {n(count, 'cambio', 'cambios')} {words}."})
            if facts['changes'] and all(c['status'] == 'accepted' for c in facts['changes']):
                found.append({'ok': True, 'text': 'Todo lo presentado tiene visto bueno.'})
        fits = asked <= m['amount']
        found.append({'ok': fits, 'text': f"Cobra {money(asked)}{' de' if fits else ', más que'} los {money(m['amount'])} acordados.{before}"})
        return found

    # Questions: the observations of the office, with the client on the other side.
    def ask_office(self, me, project, raw):
        text = clean(raw.get('text'), 'la pregunta', 1000)
        days = number(raw.get('days', ANSWER_DAYS), 'El plazo de respuesta', 90, 1) or ANSWER_DAYS
        with self.db(True) as db:
            me, row = self._client(db, me, project)
            return self._observe(db, me, project, self._speaks(db, row, self._last(db, project)), text, days, client=True)

    def _speaks(self, db, row, last):
        """Who answers for the office: whoever is in charge, or presented the last delivery, or a partner."""
        people = [row['lead'], last and last['author'], *(m['id'] for m in db.execute("SELECT m.id FROM members m JOIN companies c ON c.id=m.company WHERE m.office=? AND m.active=1 AND c.kind=? AND m.role='socio' ORDER BY m.rowid", (row['office'], OFFICE)))]
        owner = next((o for o in (self._member(db, p) for p in people if p) if o['active']), None)
        if not owner:
            raise OfficeError('La oficina no tiene a nadie que pueda responder.', 409)
        return owner

    def reply_office(self, me, question, kind, text):
        kind, text = self._reply_input(kind, text)
        self.expire()
        with self.db(True) as db:
            row = db.execute('SELECT * FROM observations WHERE id=? AND client=1', (question,)).fetchone()
            if not row:
                raise OfficeError('Esa pregunta no existe.', 404)
            me, project = self._client(db, me, row['project'])
            self._reply(db, me, project, row, kind, text, True)

    # What the client sees. The office reads exactly the same.
    def _view(self, db, row, bill=True):
        project, day_now = row['id'], today()
        access, facts = self._access(db, project), self._facts(db, project)
        names = {m['id']: m['name'] for m in db.execute('SELECT id,name FROM members WHERE office=?', (row['office'],))}
        signed = lambda r: {'status': r['status'], 'decider': names.get(r['decider'], ''), 'decided_at': r['decided_at'], 'note': r['note'], 'author': names[r['author']], 'created_at': r['created_at']}
        replaced = {c['replaces']: c['id'] for c in db.execute('SELECT id, replaces FROM client_changes WHERE project=? AND replaces IS NOT NULL', (project,))}
        live = {c['id'] for c in facts['changes']}
        drawn = {v['number']: json.loads(v['sheets']) if v['sheets'] else None for v in db.execute('SELECT number, sheets FROM versions WHERE project=?', (project,))}
        deliveries, every = [], db.execute('SELECT * FROM client_changes WHERE project=? ORDER BY created_at, rowid', (project,)).fetchall()
        for d in db.execute('SELECT * FROM client_deliveries WHERE project=? ORDER BY number DESC', (project,)):
            mine = [c for c in every if c['delivery'] == d['id']]
            waits = any(c['status'] == 'open' for c in mine)
            sheets, late = drawn[d['version']], (day_now - date.fromisoformat(d['due'])).days
            deliveries.append({'id': d['id'], 'number': d['number'], 'author': names[d['author']], 'created_at': d['created_at'], 'message': d['message'], 'due': d['due'], 'days_late': late if waits else None, 'first': d['previous'] is None,
                               'diff': json.loads(d['changes']) if d['changes'] else None, 'sheets': sheets['sheets'] if sheets and 'sheets' in sheets else None, 'sheets_error': (sheets or {}).get('error', ''), 'sheets_failed': (sheets or {}).get('failed') or {},
                               'sheet_changes': sheet_changes(drawn[d['previous']], sheets) if d['previous'] else None,
                               'areas': {'now': (sheets or {}).get('areas'), 'before': (drawn.get(d['previous']) or {}).get('areas')},
                               'changes': [{'id': c['id'], 'title': c['title'], 'reason': c['reason'], 'asked_by': c['asked_by'], 'cost': c['cost'], 'delay': c['delay'], 'first': bool(c['first']), 'drawn': not c['first'] and (c['version'] or 0) > 1, 'answer': c['answer'],
                                            'replaced': c['id'] in replaced, 'replaces': c['replaces'], **signed(c)} for c in mine]})
        said = [c for c in facts['changes'] if not c['first']]
        accepted, pending = ([c for c in said if c['status'] == s] for s in ('accepted', 'open'))
        add = lambda rows: {'changes': len(rows), 'priced': sum(c['cost'] is not None for c in rows), 'cost': sum(c['cost'] or 0 for c in rows), 'delay': sum(c['delay'] or 0 for c in rows)}
        found = {'id': project, 'name': row['name'], 'stage': row['stage'], 'archived': bool(row['archived']), 'lead_name': names.get(row['lead'], ''), 'due_title': row['due_title'], 'due_date': row['due_date'],
                 'days_late': (day_now - date.fromisoformat(row['due_date'])).days if row['due_date'] else None, 'company': access['company_name'], 'model': bool(access['model']), 'active': bool(access['active']),
                 'people': [{'id': m['id'], 'name': m['name'], 'joined_at': m['joined_at']} for m in db.execute('SELECT * FROM members WHERE company=? AND active=1 ORDER BY rowid', (access['company'],)) if m['projects'] is None or project in json.loads(m['projects'])],
                 'deliveries': deliveries, 'accepted': add(accepted), 'pending': add(pending), 'questions': self._observations(db, project, names, client=True), 'plan': None, 'new_plan': None, 'payments': None}
        if bill:
            agreed, waiting = self._plans(db, project)
            live_payments = [p for p in facts['payments'] if p['status'] in ('open', 'accepted', 'paid')]

            def shown(plan):
                milestones = json.loads(plan['milestones'])
                for m in milestones:
                    mine = [p for p in live_payments if p['milestone'] == m['id']]
                    m.update(asked=sum(p['amount'] for p in mine), paid=sum(p['amount'] for p in mine if p['status'] == 'paid'),
                             needs=[{**x, **({'title': FAMILIES[x['family']]} if x['kind'] == 'sheets' else {'sent': x['id'] in facts['papers'], 'received': bool(facts['papers'].get(x['id']) and facts['papers'][x['id']]['received_at'])}), **self._need_state(x, facts)} for x in m['needs']])
                return {'id': plan['id'], 'number': plan['number'], 'currency': plan['currency'], 'total': sum(m['amount'] for m in milestones), 'milestones': milestones, **signed(plan)}
            found.update(plan=shown(agreed) if agreed else None, new_plan=shown(waiting) if waiting else None, payments=[
                {'id': p['id'], 'number': p['number'], 'title': p['title'], 'extra': p['change'] is not None, 'amount': p['amount'], 'currency': p['currency'], 'message': p['message'], 'paid_on': p['paid_on'],
                 'checks': json.loads(p['checks']) if p['checks'] else self._checks(db, p, facts) if p['status'] == 'open' else [], **signed(p)} for p in reversed(facts['payments'])])
            found['paid'] = {c: sum(p['amount'] for p in facts['payments'] if p['status'] == 'paid' and p['currency'] == c) for c in CURRENCIES}
        found['waiting'] = self._waiting(found)
        found['alerts'] = self._alerts(found, facts, day_now)
        return found

    @staticmethod
    def _waiting(v):
        """What needs an answer from the client."""
        found = [{'kind': 'change', 'id': c['id'], 'title': c['title'], 'due': d['due'], 'days_late': d['days_late']} for d in v['deliveries'] for c in d['changes'] if c['status'] == 'open']
        if v['new_plan'] and v['new_plan']['status'] == 'open':
            found.append({'kind': 'plan', 'id': v['new_plan']['id'], 'title': 'Plan de pagos'})
        found += [{'kind': 'payment', 'id': p['id'], 'title': p['title'], 'amount': p['amount'], 'currency': p['currency'], 'number': p['number'], 'missing': sum(c['ok'] is not True for c in p['checks'])} for p in v['payments'] or [] if p['status'] == 'open']
        if v['plan']:
            found += [{'kind': 'paper', 'id': x['id'], 'title': x['title']} for m in v['plan']['milestones'] for x in m['needs'] if x['kind'] == 'paper' and x['sent'] and not x['received']]
        return found

    @staticmethod
    def _alerts(v, facts, day_now):
        """Facts in plain words, without judging anybody."""
        found, last = [], v['deliveries'][0] if v['deliveries'] else None
        if (v['days_late'] or 0) > 0:
            found.append(f"La entrega «{v['due_title'] or 'próxima'}» era para el {day(v['due_date'])} y lleva {n(v['days_late'], 'día', 'días')} de atraso.")
        if last:
            quiet = (day_now - local(last['created_at']).date()).days
            if quiet > QUIET_DAYS and not v['archived']:
                found.append(f'La última entrega fue hace {quiet} días.')
            now_m2, before_m2 = ((last['areas'][k] or {}).get('gross_m2') for k in ('now', 'before'))
            if now_m2 and before_m2 and abs(now_m2 - before_m2) >= .5:
                shown = lambda x: f'{x:.1f}'.replace('.', ',')
                found.append(f"La superficie construida pasó de {shown(before_m2)} a {shown(now_m2)} m² en la entrega {last['number']}.")
        silent = sum(c['cost'] is None or c['delay'] is None for c in facts['changes'] if c['status'] == 'open' and not c['first'])
        if silent:
            found.append(f"{n(silent, 'cambio por revisar no dice', 'cambios por revisar no dicen')} su costo o su plazo.")
        missed = sum(q['status'] == 'open' and q['days_late'] > 0 for q in v['questions'])
        if missed:
            found.append(f"La oficina no respondió a tiempo {n(missed, 'pregunta', 'preguntas')}.")
        return found

    def _client_events(self, db, row, bill=True):
        """Only what concerns the client, and whether the whole history is intact."""
        return self._events_of(db, row, self._access(db, row['id']), 'client', () if bill else MONEY)

    def _events_of(self, db, row, access, side, hidden=()):
        """The history of a project as another company may read it: `side` is how its entries are marked."""
        people = {m['id'] for m in db.execute('SELECT id FROM members WHERE company=?', (access['company'],))}
        intact, previous, found = True, '', []
        for e in db.execute('SELECT * FROM events WHERE office=? ORDER BY seq', (row['office'],)):
            intact = intact and e['previous'] == previous and entry_hash(e) == e['hash']
            previous, action = e['hash'], e['action']
            if e['project'] not in (None, row['id']) or action.startswith(hidden):
                continue
            data = json.loads(e['data'])
            if e['project'] and action.startswith(side + '.') or e['project'] and action.startswith('observation.') and data.get(side) or action.startswith('member.') and (e['member'] in people or data.get('company') == access['company']):
                entry = {'at': e['at'], 'who': e['who'], 'role': e['role'], 'company': e['company'], 'action': action, 'data': data, 'project': row['name']}
                found.append({**entry, 'text': tell(entry)})
        return intact, found[::-1]

    def client_project(self, me, project):
        """The page of one project, for its client or for the office that wants to see it as they do."""
        self.expire()
        with self.db() as db:
            me, row, client = self._side(db, me, project, 'view')
            bill = client or self.may(me, 'bill', row)
            own = {}
            if not client:
                last = self._last(db, project)
                own = {'office': {'can': sorted(a for a in ('people', 'deliver', 'bill') if self.may(me, a, row)), 'version': row['version'], 'unsent': self._unsent(db, project, last),
                                  'companies': [c['name'] for c in db.execute('SELECT name FROM companies WHERE office=? AND kind=? ORDER BY name COLLATE NOCASE', (me['office'], CLIENT))], 'families': FAMILIES}}
                if not self._access(db, project):
                    return {'company': None, **own}
            intact, events = self._client_events(db, row, bill)
            return {**self._view(db, row, bill), **own, 'intact': intact, 'events': [{k: e[k] for k in ('at', 'who', 'company', 'text')} for e in events[:500]]}

    def client_record(self, me, project):
        """Everything above without limits, for the PDF and the CSV."""
        self.expire()
        with self.db() as db:
            me, row, client = self._side(db, me, project, 'view')
            self._shared(db, project)
            bill = client or self.may(me, 'bill', row)
            intact, events = self._client_events(db, row, bill)
            office = db.execute('SELECT name FROM offices WHERE id=?', (me['office'],)).fetchone()['name']
            return {**self._view(db, row, bill), 'office_name': office, 'today': today().isoformat(), 'intact': intact, 'events': events}

    def state(self, me):
        if me['company_kind'] != OFFICE:
            return self.client_state(me)
        found = super().state(me)
        with self.db() as db:
            for p in found['projects']:
                access = self._access(db, p['id'])
                p['client'] = None
                if access and access['active']:
                    live = self._facts(db, p['id'])['changes']
                    count = lambda s: sum(c['status'] == s for c in live)
                    p['client'] = {'company': access['company_name'], 'open': count('open'), 'objected': count('objected'), 'unsent': len(self._unsent(db, p['id'], self._last(db, p['id'])))}
            found['clients'] = [{'id': m['id'], 'name': m['name'], 'company': m['company_name'], 'joined': bool(m['joined_at'])} for m in db.execute(
                'SELECT m.*, c.name AS company_name FROM members m JOIN companies c ON c.id=m.company WHERE m.office=? AND m.active=1 AND c.kind=? ORDER BY c.name COLLATE NOCASE, m.name COLLATE NOCASE', (me['office'], CLIENT))]
        return found

    def rev(self, me):
        # The office's counter would tell a client how much goes on inside.
        return super().rev(me) if me['company_kind'] == OFFICE else self.client_state(me)['rev']

    def client_state(self, me):
        self.expire()
        with self.db() as db:
            fresh = self._member(db, me['id'])
            office = db.execute('SELECT name FROM offices WHERE id=?', (me['office'],)).fetchone()['name']
            projects = []
            for row in db.execute('SELECT * FROM projects WHERE office=? ORDER BY archived, name COLLATE NOCASE', (me['office'],)).fetchall():
                if self._sees(db, fresh, row):
                    view = self._view(db, row)
                    for d in view['deliveries']:
                        d.pop('diff')
                    projects.append(view)
        found = {'client': True, 'office': office, 'today': today().isoformat(), 'me': {'id': fresh['id'], 'name': fresh['name'], 'company': fresh['company_name']}, 'projects': projects}
        return stamped(found)

    def undrawn(self):
        """Also every version the client received: payments are compared with its sheets."""
        found = super().undrawn()
        if found:
            return found
        with self.db() as db:
            row = db.execute('SELECT v.sha, j.office FROM client_deliveries d JOIN versions v ON v.project=d.project AND v.number=d.version JOIN projects j ON j.id=d.project WHERE v.sheets IS NULL LIMIT 1').fetchone()
            return (row['office'], row['sha'], self._load(db, row['office'], row['sha'])) if row else None
