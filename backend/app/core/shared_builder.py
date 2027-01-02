"""What an architecture office shares with the construction company of a project.

Same rule as with the client: the company never reads the office's own state,
only what is built here. Both sides read the same page, the same deadlines and
the same comparison between the contract drawings and the current ones.

The application states what it can measure: what changed, by how much, who asked
for it, who approved it and whether an answer came on time. It never says whose
fault something is, nor what should be paid, and silence never counts as a yes.
"""
import json
import secrets
import sqlite3
from datetime import date, timedelta

from app.core import brand, model_versions, shared_office as core
from app.core.office_words import day, local
from app.core.shared_client import ProjectOffice, listed, n, number, stamped
from app.core.shared_office import ANSWER_DAYS, BUILDER, CLIENT, OFFICE, OfficeError, clean, now, sheet_changes

MAX_ITEMS = 600  # elements listed in a comparison
# Counted besides being measured.
COUNTED = ('Puertas', 'Ventanas', 'Recintos', 'Pilares', 'Vigas', 'Fundaciones', 'Pilotes')
ORDER = ('Muros', 'Losas', 'Cubiertas', 'Recintos', 'Puertas', 'Ventanas')

SCHEMA = """
CREATE TABLE IF NOT EXISTS builder_access(project TEXT PRIMARY KEY REFERENCES projects, company TEXT NOT NULL REFERENCES companies, model INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, since TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS builder_deliveries(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, version INTEGER NOT NULL, previous INTEGER, message TEXT NOT NULL, due TEXT NOT NULL,
  author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL, expired INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','accepted','objected')),
  decider TEXT REFERENCES members, decided_at TEXT, answered_at TEXT, note TEXT NOT NULL DEFAULT '', UNIQUE(project, number));
CREATE TABLE IF NOT EXISTS builder_changes(project TEXT NOT NULL REFERENCES projects, version INTEGER NOT NULL, delivery TEXT NOT NULL REFERENCES builder_deliveries, title TEXT NOT NULL, reason TEXT NOT NULL, asked_by TEXT NOT NULL, PRIMARY KEY(project, version));
CREATE TABLE IF NOT EXISTS builder_receipts(delivery TEXT NOT NULL REFERENCES builder_deliveries, member TEXT NOT NULL REFERENCES members, what TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(delivery, member, what));
CREATE TABLE IF NOT EXISTS builder_contracts(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, delivery TEXT NOT NULL REFERENCES builder_deliveries, days INTEGER NOT NULL, text TEXT NOT NULL, due TEXT NOT NULL,
  author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL, expired INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','accepted','objected','withdrawn')),
  decider TEXT REFERENCES members, decided_at TEXT, note TEXT NOT NULL DEFAULT '', UNIQUE(project, number));
CREATE TABLE IF NOT EXISTS measures(office TEXT NOT NULL, sha TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(office, sha));
CREATE TABLE IF NOT EXISTS comparisons(office TEXT NOT NULL, before TEXT NOT NULL, after TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(office, before, after));
CREATE TRIGGER IF NOT EXISTS builder_deliveries_fixed BEFORE UPDATE OF id, project, number, version, previous, message, due, author, created_at ON builder_deliveries BEGIN SELECT RAISE(ABORT, 'deliveries are kept'); END;
CREATE TRIGGER IF NOT EXISTS builder_deliveries_decided BEFORE UPDATE ON builder_deliveries WHEN OLD.status='accepted' OR OLD.status='objected' AND NEW.status<>'accepted' BEGIN SELECT RAISE(ABORT, 'decisions are kept'); END;
CREATE TRIGGER IF NOT EXISTS builder_changes_fixed BEFORE UPDATE ON builder_changes BEGIN SELECT RAISE(ABORT, 'changes are kept'); END;
CREATE TRIGGER IF NOT EXISTS builder_receipts_fixed BEFORE UPDATE ON builder_receipts BEGIN SELECT RAISE(ABORT, 'receipts are kept'); END;
CREATE TRIGGER IF NOT EXISTS builder_contracts_fixed BEFORE UPDATE OF id, project, number, delivery, days, text, due, author, created_at ON builder_contracts BEGIN SELECT RAISE(ABORT, 'contracts are kept'); END;
CREATE TRIGGER IF NOT EXISTS builder_contracts_decided BEFORE UPDATE ON builder_contracts WHEN OLD.status<>'open' BEGIN SELECT RAISE(ABORT, 'decisions are kept'); END;
""" + ''.join(f"CREATE TRIGGER IF NOT EXISTS builder_{t}_kept BEFORE DELETE ON builder_{t} BEGIN SELECT RAISE(ABORT, 'kept'); END;\n" for t in ('deliveries', 'changes', 'receipts', 'contracts'))


def figure(value, unit='', sign=False):
    """12.5 -> '12,5 m²'; with sign, '+12,5 m²'."""
    text = f'{abs(value):,.2f}'.rstrip('0').rstrip('.').translate(str.maketrans(',.', '.,'))
    return ('-' if value < 0 else '+' if sign and value else '') + text + (f' {unit}' if unit else '')


def totals(elements):
    """Sum of every kind: {(kind, unit): value}. Counted ones have unit 'un.'."""
    found = {}
    for kind, unit, value in elements.values():
        if value is not None:
            found[kind, unit] = found.get((kind, unit), 0) + value
        if not unit or kind in COUNTED:
            found[kind, 'un.'] = found.get((kind, 'un.'), 0) + 1
    return found


def differences(before, after):
    """Only what varies, in reading order."""
    rank = lambda k: (ORDER.index(k[0]) if k[0] in ORDER else len(ORDER), k[0], k[1] != 'un.')
    rows = [{'kind': k[0], 'unit': k[1], 'before': round(before.get(k, 0), 2), 'after': round(after.get(k, 0), 2)} for k in sorted(before.keys() | after.keys(), key=rank)]
    return [{**r, 'diff': round(r['after'] - r['before'], 2)} for r in rows if abs(r['after'] - r['before']) >= .02]


def timed(kinds, questions, rows):
    """How each side kept its deadlines. `rows` are (side, item, when it was answered, whether nobody has to answer it any more)."""
    sides = {k: {'asked': 0, 'on_time': 0, 'late': 0, 'missed': 0, 'waiting': 0, 'worst': 0} for k in kinds}

    def add(side, answered, days_late):
        s = sides[side]
        s['asked'] += 1
        s['worst'] = max(s['worst'], days_late)
        s['waiting' if not answered and days_late <= 0 else 'missed' if not answered else 'late' if days_late > 0 else 'on_time'] += 1
    for q in questions:
        pending = True  # A question asked again has a new deadline.
        for r in q['replies']:
            if r['kind'] == 'answered':
                add(q['owes'], True, r['days_late'])
                pending = False
            elif r['kind'] == 'again':
                pending = True
            elif r['kind'] == 'closed' and pending:
                late = (local(r['at']).date() - date.fromisoformat(q['due'])).days
                if late > 0:  # Closed by whoever asked, before its deadline, is nobody's delay.
                    add(q['owes'], False, late)
                pending = False
        if pending:
            add(q['owes'], False, q['days_late'])
    for side, item, answered, gone in rows:
        if answered:
            add(side, True, (local(answered).date() - date.fromisoformat(item['due'])).days)
        elif not gone:
            add(side, False, (core.today() - date.fromisoformat(item['due'])).days)
        elif item['expired']:
            add(side, False, 1)
    return sides


class SiteOffice(ProjectOffice):
    """An office that also works with whoever builds each project."""

    def __init__(self, folder):
        super().__init__(folder)
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    # Who may enter.
    def _works(self, db, project):
        return db.execute('SELECT a.*, c.name AS company_name FROM builder_access a JOIN companies c ON c.id=a.company WHERE a.project=?', (project,)).fetchone()

    def _builds(self, db, me, row):
        access = self._works(db, row['id'])
        return bool(access and access['active'] and access['company'] == me['company'] and me['company_kind'] == BUILDER and (me['projects'] is None or row['id'] in json.loads(me['projects'])))

    def _seat(self, db, me, project, action=None):
        """Whoever asks, the project and whether they come from another company. None is for what only the builder does;
        'reply', for what any other company does."""
        fresh = self._member(db, me['id'])
        if not fresh or not fresh['active']:
            raise OfficeError('Tu acceso terminó.', 401)
        if fresh['company_kind'] == OFFICE:
            if action in (None, 'reply'):
                raise OfficeError('Sólo la constructora puede hacerlo.', 403)
            return (*self._need(db, me, action, project), False)
        row = db.execute('SELECT * FROM projects WHERE id=? AND office=?', (project, me['office'])).fetchone()
        if row and self._builds(db, fresh, row):
            return fresh, row, True
        if not row or not self._watches(db, fresh, row):
            raise OfficeError('Este proyecto no existe o no tienes acceso.', 404)
        if action is None:
            raise OfficeError('Sólo la constructora puede hacerlo.', 403)
        return fresh, row, True

    def _watches(self, db, me, row):
        """Whether somebody else may read the builder's page. See shared_review."""
        return False

    def _downloads(self, db, me, project):
        return bool(self._works(db, project)['model'])

    def _delivered(self, db, me, project):
        """Called inside the same transaction as each delivery."""

    def _answers(self, db, me, row, access, owner):
        """Who must answer a question. Another company may leave it to the office to choose."""
        if me['company_kind'] != OFFICE and owner is None:
            return self._speaks(db, row, self._sent(db, row['id']))
        found = self._member(db, owner) if isinstance(owner, str) else None
        if not found or not found['active'] or found['company'] == me['company'] or found['company'] not in self._companies(db, row['id']):
            raise OfficeError('Elige quién debe responder.')
        return found

    def _companies(self, db, project):
        """Companies that answer on this page, besides the office."""
        return {self._works(db, project)['company']}

    def _working(self, db, project):
        access = self._works(db, project)
        if not access or not access['active']:
            raise OfficeError('Primero suma a la constructora de este proyecto.', 409)
        return access

    def share_builder(self, me, project, raw):
        """Name the construction company, choose whether they get the model, or stop sharing."""
        with self.db(True) as db:
            me, _ = self._need(db, me, 'people', project)
            access = self._works(db, project)
            if raw.get('active') is False:
                if access and access['active']:
                    db.execute('UPDATE builder_access SET active=0 WHERE project=?', (project,))
                    self._log(db, me, 'builder.stopped', project, company=access['company_name'])
                return
            model = int(raw['model'] is True) if 'model' in raw else access['model'] if access else 0
            if raw.get('name') is not None:
                name = clean(raw['name'], 'el nombre de la constructora')
                found = db.execute('SELECT * FROM companies WHERE office=? AND kind=? AND name=?', (me['office'], BUILDER, name)).fetchone()
                company = found['id'] if found else secrets.token_hex(8)
                if not found:
                    db.execute('INSERT INTO companies VALUES(?,?,?,?)', (company, me['office'], name, BUILDER))
            elif access:
                name, company = access['company_name'], access['company']
            else:
                raise OfficeError('Falta el nombre de la constructora.')
            if access and access['company'] != company and self._sent(db, project):
                raise OfficeError(f"Este proyecto ya tiene entregas a {access['company_name']}. Crea otro proyecto para una constructora distinta.", 409)
            if access and (access['company'], access['model'], access['active']) == (company, model, 1):
                return
            db.execute('INSERT INTO builder_access VALUES(?,?,?,1,?) ON CONFLICT(project) DO UPDATE SET company=excluded.company, model=excluded.model, active=1', (project, company, model, now()))
            self._log(db, me, 'builder.shared', project, company=name, model=bool(model), again=bool(access and access['active'] and access['company'] == company))

    def invite_builder(self, me, project, name):
        name = clean(name, 'el nombre de la persona')
        with self.db(True) as db:
            me, _ = self._need(db, me, 'people', project)
            access = self._working(db, project)
            self._room(db, me)
            member = secrets.token_hex(8)
            db.execute('INSERT INTO members(id,office,company,name,role) VALUES(?,?,?,?,?)', (member, me['office'], access['company'], name, 'constructora'))
            self._log(db, me, 'builder.person', project, name=name, company=access['company_name'])
            return self._invite(db, member)

    # Deliveries: which drawings the builder got, when, and what they answered.
    def _sent(self, db, project):
        """The delivery that rules now."""
        return db.execute('SELECT * FROM builder_deliveries WHERE project=? ORDER BY number DESC LIMIT 1', (project,)).fetchone()

    def _agreed(self, db, project):
        """The contract that both accepted, and the proposal that waits, if any."""
        agreed = db.execute("SELECT * FROM builder_contracts WHERE project=? AND status='accepted' ORDER BY number DESC LIMIT 1", (project,)).fetchone()
        last = db.execute('SELECT * FROM builder_contracts WHERE project=? ORDER BY number DESC LIMIT 1', (project,)).fetchone()
        return agreed, last if last and last['status'] in ('open', 'objected') else None

    def _days(self, db, project):
        """Days to answer: the same for both, and it changes only if both agree."""
        agreed = self._agreed(db, project)[0]
        return agreed['days'] if agreed else ANSWER_DAYS

    def deliver_builder(self, me, project, raw):
        """Send the current version, telling every change since the last one they got."""
        message = clean(raw.get('message') or '', 'el mensaje', 1000, required=False)
        items = [(i.get('version'), {'title': clean(i.get('title'), 'qué cambia', 80), 'reason': clean(i.get('reason') or '', 'la explicación', 600, required=False), 'asked_by': clean(i.get('asked_by') or '', 'quién lo pidió', 80, required=False)})
                 for i in listed(raw.get('changes'), 'El detalle de los cambios', 1000)]
        with self.db(True) as db:
            me, row = self._need(db, me, 'deliver', project)
            access, last = self._working(db, project), self._sent(db, project)
            unsent = self._unsent(db, project, last)
            if not unsent:
                raise OfficeError('La constructora ya tiene la versión vigente.' if last else 'El proyecto todavía no tiene una versión aprobada.', 409)
            if raw.get('version') != row['version'] or [v for v, _ in items] != [u['version'] for u in unsent]:
                raise OfficeError('Mientras preparabas la entrega se aprobó otra versión. Vuelve a revisarla.', 409)
            delivery, sequence, due = secrets.token_hex(8), (last['number'] if last else 0) + 1, (core.today() + timedelta(days=self._days(db, project))).isoformat()
            db.execute('INSERT INTO builder_deliveries(id,project,number,version,previous,message,due,author,created_at) VALUES(?,?,?,?,?,?,?,?,?)', (delivery, project, sequence, row['version'], last['version'] if last else None, message, due, me['id'], now()))
            db.executemany('INSERT INTO builder_changes VALUES(?,?,?,?,?,?)', [(project, v, delivery, c['title'], c['reason'], c['asked_by']) for v, c in items])
            self._log(db, me, 'builder.delivered', project, company=access['company_name'], number=sequence, version=row['version'], message=message, due=due, changes=[c for _, c in items])
            self._delivered(db, me, project)
        return sequence

    def _receive(self, db, me, delivery, what):
        """Once per person: the first time they open or download something."""
        if db.execute('INSERT OR IGNORE INTO builder_receipts VALUES(?,?,?,?)', (delivery['id'], me['id'], what, now())).rowcount:
            self._log(db, me, 'builder.received', delivery['project'], number=delivery['number'], what=what)

    def decide_builder(self, me, delivery, raw):
        """An objection is also a question to the office, with its deadline."""
        status, note = self._verdict(raw)
        with self.db(True) as db:
            row = self._item(db, 'builder_deliveries', delivery, 'Esa entrega')
            me, project, _ = self._seat(db, me, row['project'])
            last = self._sent(db, project['id'])
            if last['id'] != row['id']:
                raise OfficeError(f"La reemplazó la entrega {last['number']}. Responde esa.", 409)
            if row['status'] == 'accepted' or row['status'] == status:
                raise OfficeError('Esta entrega ya tiene respuesta.', 409)
            # The deadline is met by the first answer, even if it was an objection.
            self._decide(db, me, 'builder_deliveries', delivery, status, note, answered_at=row['answered_at'] or now())
            self._log(db, me, f'builder.{status}', project['id'], number=row['number'], note=note)
            if status == 'objected':
                self._observe(db, me, project['id'], self._speaks(db, project, row), note, self._days(db, project['id']), version=row['version'], builder=True)

    def builder_delivery(self, me, delivery, what=None):
        with self.db(True) as db:
            row = self._item(db, 'builder_deliveries', delivery, 'Esa entrega')
            me, project, builder = self._seat(db, me, row['project'], 'view')
            if what == 'modelo' and not (self._downloads(db, me, row['project']) if builder else self.may(me, 'download', project)):
                raise OfficeError('La oficina no comparte el modelo de este proyecto.' if builder else 'Tu rol no descarga modelos.', 403)
            if builder and what:
                self._receive(db, me, row, what)
            sha = lambda v: self._version(db, project['id'], v)['sha']
            after = sha(row['version'])
            return {'name': project['name'], 'number': row['number'], 'office': me['office'], 'before': sha(row['previous']) if row['previous'] else None, 'after': after, 'model': self._load(db, me['office'], after) if what else None}

    def builder_drawing(self, me, delivery):
        found = self.builder_delivery(me, delivery)
        if not found['before']:
            raise OfficeError('La primera entrega no tiene una anterior con qué compararla.', 404)
        return self._drawn_change(found['office'], found['before'], found['after'])

    def contract_drawing(self, me, project):
        """What differs today from the contract drawings, drawn."""
        with self.db() as db:
            me, row, _ = self._seat(db, me, project, 'view')
            pair = self._pair(db, row)
        return self._drawn_pair(me, pair)

    def client_contract_drawing(self, me, project):
        with self.db() as db:
            me, row, _ = self._side(db, me, project, 'view')
            pair = self._pair(db, row)
        return self._drawn_pair(me, pair)

    def _drawn_pair(self, me, pair):
        if not pair or pair[0]['sha'] == pair[1]['sha']:
            raise OfficeError('No hay diferencias que dibujar.', 404)
        return self._drawn_change(me['office'], pair[0]['sha'], pair[1]['sha'])

    # The contract: which delivery it was signed with, and how many days each side has to answer.
    def propose_contract(self, me, project, raw):
        text = clean(raw.get('note') or '', 'la nota', 400, required=False)
        days = number(raw.get('days', ANSWER_DAYS), 'El plazo de respuesta', 90, 1) or ANSWER_DAYS
        with self.db(True) as db:
            me, row = self._need(db, me, 'view', project)
            if not self.may(me, 'bill', row):
                raise OfficeError('El plano contratado lo propone un socio o el gerente general.', 403)
            access = self._working(db, project)
            delivery = self._item(db, 'builder_deliveries', raw.get('delivery'), 'Esa entrega')
            if delivery['project'] != project:
                raise OfficeError('Esa entrega no existe.', 404)
            agreed, waiting = self._agreed(db, project)
            if agreed and (agreed['delivery'], agreed['days']) == (delivery['id'], days):
                raise OfficeError('Eso ya está acordado.', 409)
            if waiting and waiting['status'] == 'open':
                db.execute("UPDATE builder_contracts SET status='withdrawn' WHERE id=?", (waiting['id'],))
            count = db.execute('SELECT COUNT(*) FROM builder_contracts WHERE project=?', (project,)).fetchone()[0]
            due = (core.today() + timedelta(days=self._days(db, project))).isoformat()
            db.execute('INSERT INTO builder_contracts(id,project,number,delivery,days,text,due,author,created_at) VALUES(?,?,?,?,?,?,?,?,?)', (secrets.token_hex(8), project, count + 1, delivery['id'], days, text, due, me['id'], now()))
            self._log(db, me, 'builder.contract.sent', project, company=access['company_name'], delivery=delivery['number'], days=days, due=due, note=text)

    def decide_contract(self, me, contract, raw):
        status, note = self._verdict(raw)
        with self.db(True) as db:
            row = self._item(db, 'builder_contracts', contract, 'Esa propuesta')
            me, project, _ = self._seat(db, me, row['project'])
            if row['status'] != 'open':
                raise OfficeError('Esta propuesta ya no espera respuesta.', 409)
            self._decide(db, me, 'builder_contracts', contract, status, note)
            self._log(db, me, f'builder.contract.{status}', project['id'], delivery=self._item(db, 'builder_deliveries', row['delivery'])['number'], days=row['days'], note=note)

    # Questions in both directions, with the same rule for both.
    def ask_builder(self, me, project, raw):
        text = clean(raw.get('text'), 'la consulta', 1000)
        with self.db(True) as db:
            me, row, _ = self._seat(db, me, project, 'deliver')
            access, last, least = self._working(db, project), self._sent(db, project), self._days(db, project)
            days = number(raw.get('days', least), 'El plazo de respuesta', 90, 1) or least
            if days < least:
                raise OfficeError(f"El plazo es de {n(least, 'día', 'días')} para ambas partes. Puedes dar más, no menos.")
            owner = self._answers(db, me, row, access, raw.get('owner'))
            return self._observe(db, me, project, owner, text, days, version=last['version'] if last else None, builder=True)

    def reply_builder(self, me, question, kind, text):
        kind, text = self._reply_input(kind, text)
        self.expire()
        with self.db(True) as db:
            row = db.execute('SELECT * FROM observations WHERE id=? AND builder=1', (question,)).fetchone()
            if not row:
                raise OfficeError('Esa consulta no existe.', 404)
            me, project, _ = self._seat(db, me, row['project'], 'reply')
            self._reply(db, me, project, row, kind, text, self._member(db, row['author'])['company'] == me['company'])

    def expire(self):
        """Also deliveries and contracts that nobody answered in time. Nothing is accepted by silence."""
        super().expire()
        late = """SELECT 'builder_deliveries' AS source, d.id, d.project, d.due, d.number, p.office, a.company FROM builder_deliveries d JOIN projects p ON p.id=d.project JOIN builder_access a ON a.project=d.project
              WHERE d.status='open' AND d.expired=0 AND d.due<? AND NOT EXISTS(SELECT 1 FROM builder_deliveries x WHERE x.project=d.project AND x.number>d.number)
            UNION ALL SELECT 'builder_contracts', d.id, d.project, d.due, d.number, p.office, a.company FROM builder_contracts d JOIN projects p ON p.id=d.project JOIN builder_access a ON a.project=d.project WHERE d.status='open' AND d.expired=0 AND d.due<?"""
        limit = (core.today().isoformat(),) * 2
        with self.db() as db:
            if not db.execute(late, limit).fetchone():
                return
        with self.db(True) as db:
            for row in db.execute(late, limit).fetchall():
                db.execute(f"UPDATE {row['source']} SET expired=1 WHERE id=?", (row['id'],))
                self._log(db, {'office': row['office'], 'id': None, 'name': brand.NAME, 'role': 'registro automático', 'company_name': ''}, 'builder.expired', row['project'], due=row['due'],
                          what=f"la entrega {row['number']}" if row['source'] == 'builder_deliveries' else 'el acuerdo sobre el plano contratado', company=db.execute('SELECT name FROM companies WHERE id=?', (row['company'],)).fetchone()['name'])

    # The contract drawings against the current ones.
    def _pair(self, db, row):
        """Versions of the contract and of the last delivery, once there is a contract."""
        agreed, last = self._agreed(db, row['id'])[0], self._sent(db, row['id'])
        return agreed and (self._version(db, row['id'], self._item(db, 'builder_deliveries', agreed['delivery'])['version']), self._version(db, row['id'], last['version']))

    def _span(self, db, project, pair):
        """Every version between both, each one with its predecessor."""
        return db.execute('SELECT * FROM versions WHERE project=? AND number BETWEEN ? AND ? ORDER BY number', (project, pair[0]['number'], pair[1]['number'])).fetchall()

    def unmeasured(self):
        """Next thing the comparison needs: ('measure', office, sha, blob) or ('compare', office, (before, after), blobs)."""
        with self.db() as db:
            for row in db.execute("SELECT p.* FROM projects p WHERE EXISTS(SELECT 1 FROM builder_contracts c WHERE c.project=p.id AND c.status='accepted')").fetchall():
                pair, office = self._pair(db, row), row['office']
                if pair[0]['sha'] == pair[1]['sha']:
                    continue
                key = tuple(v['sha'] for v in pair)
                if not db.execute('SELECT 1 FROM comparisons WHERE office=? AND before=? AND after=?', (office, *key)).fetchone():
                    return 'compare', office, key, [self._load(db, office, s) for s in key]
                for v in self._span(db, row['id'], pair):
                    if not db.execute('SELECT 1 FROM measures WHERE office=? AND sha=?', (office, v['sha'])).fetchone():
                        return 'measure', office, v['sha'], self._load(db, office, v['sha'])

    def measured(self, kind, office, key, value):
        text = json.dumps(value, ensure_ascii=False)
        with self.db(True) as db:
            if kind == 'measure':
                db.execute('INSERT OR IGNORE INTO measures VALUES(?,?,?)', (office, key, text))
            else:
                db.execute('INSERT OR IGNORE INTO comparisons VALUES(?,?,?,?)', (office, *key, text))
            db.execute('UPDATE offices SET rev=rev+1 WHERE id=?', (office,))

    def undrawn(self):
        """Also what the builder received: its areas are compared with the contract's."""
        found = super().undrawn()
        if found:
            return found
        with self.db() as db:
            row = db.execute('SELECT v.sha, j.office FROM builder_deliveries d JOIN versions v ON v.project=d.project AND v.number=d.version JOIN projects j ON j.id=d.project WHERE v.sheets IS NULL LIMIT 1').fetchone()
            return (row['office'], row['sha'], self._load(db, row['office'], row['sha'])) if row else None

    def _client_said(self, db, project):
        """Versions that the client approved: {version: (who, when)}. None if the project has no client here."""
        if not self._access(db, project):
            return None
        rows = db.execute('SELECT * FROM client_changes WHERE project=? ORDER BY rowid', (project,)).fetchall()
        later, names, found = {c['replaces']: c for c in rows if c['replaces']}, {m['id']: m['name'] for m in db.execute('SELECT id, name FROM members')}, {}
        for d in db.execute('SELECT * FROM client_deliveries WHERE project=? ORDER BY number', (project,)):
            told = [c for c in rows if c['delivery'] == d['id'] and not c['replaces']]
            # A delivery tells one change per version; the first one tells everything at once.
            pairs = zip(range(d['previous'] + 1, d['version'] + 1), told) if d['previous'] else ((v, told[0]) for v in range(1, d['version'] + 1))
            for version, c in pairs:
                while c['id'] in later:
                    c = later[c['id']]
                if c['status'] == 'accepted':
                    found[version] = (names[c['decider']], c['decided_at'])
        return found

    def _comparison(self, db, row, names, full=True):
        """What differs from the contract, measured. None until both accepted one."""
        pair, project = self._pair(db, row), row['id']
        if not pair:
            return None
        agreed, last = self._agreed(db, project)[0], self._sent(db, project)
        base = self._item(db, 'builder_deliveries', agreed['delivery'])
        found = {'contract': base['number'], 'now': last['number'], 'state': 'same', 'reason': ''}
        if pair[0]['sha'] == pair[1]['sha']:
            return {**found, 'verdict': f"La entrega {last['number']} es el plano contratado." if base['id'] == last['id'] else f"La entrega {last['number']} es igual al plano contratado, que es la entrega {base['number']}."}
        load = lambda table, where, *key: (lambda r: json.loads(r['data']) if r else None)(db.execute(f'SELECT data FROM {table} WHERE office=? AND {where}', (row['office'], *key)).fetchone())
        net, span = load('comparisons', 'before=? AND after=?', pair[0]['sha'], pair[1]['sha']), self._span(db, project, pair)
        measures = {v['number']: load('measures', 'sha=?', v['sha']) for v in span}
        if net is None or None in measures.values():
            return {**found, 'state': 'pending', 'verdict': f"Se está midiendo qué cambió entre la entrega {base['number']}, la contratada, y la {last['number']}."}
        if 'error' in net:
            return {**found, 'state': 'error', 'reason': net['error'], 'verdict': 'No se pudo comparar con el plano contratado.'}
        unmeasured = next((m['error'] for m in measures.values() if 'error' in m), '')
        sums = {} if unmeasured else {k: totals(m['elements']) for k, m in measures.items()}
        areas = [(json.loads(v['sheets'] or 'null') or {}).get('areas') or {} for v in pair]
        gross = [a.get('gross_m2') for a in areas]
        counts, kept = net['counts'], {i['guid'] for i in net['items']}
        changed = [words for words in (counts['modified'] and n(counts['modified'], 'elemento es distinto', 'elementos son distintos'), counts['added'] and n(counts['added'], 'se agregó', 'se agregaron'), counts['removed'] and n(counts['removed'], 'se sacó', 'se sacaron')) if words]
        varied = all(gross) and abs(gross[1] - gross[0]) >= .01
        verdict = f"La entrega {last['number']} no es igual al plano contratado, que es la entrega {base['number']}: " + (', '.join(changed) or 'cambian datos del modelo, sin elementos visibles') + '.'
        if all(gross):
            verdict += f" La superficie edificada {f'pasa de {figure(gross[0])} a {figure(gross[1])} m²' if varied else f'no varía: {figure(gross[1])} m²'}."
        found.update(state='ready', verdict=verdict, counts=counts, gross={'before': gross[0], 'after': gross[1]} if all(gross) else None, unmeasured=unmeasured,
                     # A program that renames every element on export leaves nothing to follow one by one.
                     identity=net.get('kept_identity') is None or net['kept_identity'] >= .5)
        if not full:
            return found
        floors = {f['level']: f['gross_m2'] for f in areas[0].get('floors', ())}
        found['floors'] = [{'level': f['level'], 'before': floors[f['level']], 'after': f['gross_m2']} for f in areas[1].get('floors', ()) if floors.get(f['level']) is not None and f['gross_m2'] is not None]
        found['items'], found['more'] = net['items'][:MAX_ITEMS], max(0, len(net['items']) - MAX_ITEMS)
        found['quantities'] = differences(sums[pair[0]['number']], sums[pair[1]['number']]) if sums else []
        said, told = self._client_said(db, project), {c['version']: c for c in db.execute('SELECT * FROM builder_changes WHERE project=?', (project,))}
        deliveries, found['changes'] = {d['id']: d for d in db.execute('SELECT * FROM builder_deliveries WHERE project=?', (project,))}, []
        for v in span[1:]:
            c, items = told[v['number']], json.loads(v['changes'])['items'] if v['changes'] else []
            still, delivery = [i for i in items if i['guid'] in kept], deliveries[c['delivery']]
            varies = differences(sums[v['number'] - 1], sums[v['number']]) if sums else []
            facts = [{'what': 'Contrato', 'text': 'Se deshizo después: hoy lo que tocaba está como en el plano contratado.' if items and not still else
                      f"No está en el plano contratado. {n(len(still), 'elemento que tocó sigue distinto', 'elementos que tocó siguen distintos')}." if items else 'Cambió datos del modelo, sin elementos visibles.'},
                     {'what': 'Cantidades', 'text': 'No se pudieron medir.' if unmeasured else ', '.join(f"{r['kind']} {figure(r['diff'], r['unit'], True)}" for r in varies) + '.' if varies else 'No varían.'},
                     {'what': 'Lo pidió', 'text': f"{c['asked_by']}, según declaró la oficina." if c['asked_by'] else 'La oficina no declaró quién lo pidió.'},
                     {'what': 'Lo aprobó', 'text': f"{names[v['approver']]}, en la oficina, el {day(v['created_at'])}." + ('' if said is None else f" {said[v['number']][0]}, por el mandante, el {day(said[v['number']][1])}." if v['number'] in said else ' No hay visto bueno del mandante registrado.')},
                     {'what': 'Entrega', 'text': f"Llegó en la entrega {delivery['number']}, el {day(delivery['created_at'])}. {self._answer(delivery, last, names)}"}]
            found['changes'].append({'version': v['number'], 'delivery': delivery['number'], 'title': c['title'], 'reason': c['reason'], 'undone': bool(items) and not still, 'elements': [i['name'] or i['kind'] for i in still[:12]], 'quantities': varies, 'facts': facts})
        return found

    @staticmethod
    def _answer(d, last, names):
        """What the builder said about a delivery, in one sentence."""
        if d['status'] == 'open':
            late = (core.today() - date.fromisoformat(d['due'])).days
            if d['id'] != last['id']:
                return 'La reemplazó otra entrega antes de que la constructora respondiera.'
            return f"La constructora no ha respondido: el plazo venció hace {n(late, 'día', 'días')}. No se da por aceptada." if late > 0 else f"La constructora puede responder hasta el {day(d['due'])}."
        late = (local(d['answered_at']).date() - date.fromisoformat(d['due'])).days
        delay = f", con {n(late, 'día', 'días')} de atraso" if late > 0 else ''
        if d['answered_at'] != d['decided_at']:
            return f"La constructora la objetó el {day(d['answered_at'])}{delay}, y {names[d['decider']]} la aceptó el {day(d['decided_at'])}."
        return f"{names[d['decider']]} la {'aceptó' if d['status'] == 'accepted' else 'objetó'} el {day(d['decided_at'])}{delay}."

    # Deadlines, counted the same way for both.
    def _punctuality(self, db, project, questions):
        last = self._sent(db, project)
        return timed((OFFICE, BUILDER), questions, [(BUILDER, d, d['answered_at'], d['id'] != last['id']) for d in db.execute('SELECT * FROM builder_deliveries WHERE project=?', (project,))]
                     + [(BUILDER, c, c['decided_at'], c['status'] == 'withdrawn') for c in db.execute('SELECT * FROM builder_contracts WHERE project=?', (project,))])

    def _site(self, db, row, full=True):
        """The page of the builder. The office reads exactly the same."""
        project, day_now = row['id'], core.today()
        access = self._works(db, project)
        names = {m['id']: m['name'] for m in db.execute('SELECT id,name FROM members WHERE office=?', (row['office'],))}
        signed = lambda r: {'status': r['status'], 'decider': names.get(r['decider'], ''), 'decided_at': r['decided_at'], 'note': r['note'], 'author': names[r['author']], 'created_at': r['created_at'], 'due': r['due'],
                            'days_late': (day_now - date.fromisoformat(r['due'])).days if r['status'] == 'open' else None}
        drawn = {v['number']: json.loads(v['sheets']) if v['sheets'] else None for v in db.execute('SELECT number, sheets FROM versions WHERE project=?', (project,))}
        changes, receipts, deliveries = {}, {}, []
        for c in db.execute('SELECT * FROM builder_changes WHERE project=? ORDER BY version', (project,)):
            changes.setdefault(c['delivery'], []).append({k: c[k] for k in ('title', 'reason', 'asked_by')})
        for r in db.execute('SELECT r.* FROM builder_receipts r JOIN builder_deliveries d ON d.id=r.delivery JOIN members m ON m.id=r.member WHERE d.project=? AND m.company=? ORDER BY r.at, r.rowid', (project, access['company'])):
            receipts.setdefault(r['delivery'], []).append({'who': names[r['member']], 'what': r['what'], 'at': r['at']})
        rows = db.execute('SELECT * FROM builder_deliveries WHERE project=? ORDER BY number DESC', (project,)).fetchall()
        of = {d['version']: d['number'] for d in rows}
        for d in rows:
            sheets = drawn[d['version']]
            deliveries.append({'id': d['id'], 'number': d['number'], 'message': d['message'], 'first': d['previous'] is None, 'current': d['id'] == rows[0]['id'], 'changes': changes.get(d['id'], []), 'receipts': receipts.get(d['id'], []),
                               'sheets': sheets['sheets'] if sheets and 'sheets' in sheets else None, 'sheets_error': (sheets or {}).get('error', ''), 'sheets_failed': (sheets or {}).get('failed') or {}, 'sheet_changes': sheet_changes(drawn[d['previous']], sheets) if d['previous'] else None,
                               'areas': {'now': (sheets or {}).get('areas')}, **signed(d)})
        agreed, waiting = self._agreed(db, project)
        shown = lambda c: c and {'id': c['id'], 'delivery': next(d['number'] for d in rows if d['id'] == c['delivery']), 'delivery_id': c['delivery'], 'days': c['days'], 'text': c['text'], **signed(c)}
        questions = self._observations(db, project, names, builder=True)
        for q in questions:
            q['delivery'] = of.get(q.pop('version'))
        found = {'id': project, 'name': row['name'], 'stage': row['stage'], 'archived': bool(row['archived']), 'lead_name': names.get(row['lead'], ''), 'due_title': row['due_title'], 'due_date': row['due_date'],
                 'days_late': (day_now - date.fromisoformat(row['due_date'])).days if row['due_date'] else None, 'company': access['company_name'], 'model': bool(access['model']), 'active': bool(access['active']), 'days': agreed['days'] if agreed else ANSWER_DAYS,
                 'people': [{'id': m['id'], 'name': m['name'], 'joined_at': m['joined_at']} for m in db.execute('SELECT * FROM members WHERE company=? AND active=1 ORDER BY rowid', (access['company'],)) if m['projects'] is None or project in json.loads(m['projects'])],
                 'deliveries': deliveries, 'contract': shown(agreed), 'new_contract': shown(waiting), 'questions': questions, 'punctuality': self._punctuality(db, project, questions), 'comparison': self._comparison(db, row, names, full)}
        due = lambda x: {'due': x['due'], 'days_late': x['days_late']}
        found['waiting'] = [{'kind': 'delivery', 'id': d['id'], 'title': f"entrega {d['number']}", **due(d)} for d in deliveries if d['current'] and d['status'] == 'open']
        if waiting and waiting['status'] == 'open':
            found['waiting'].append({'kind': 'contract', 'id': waiting['id'], 'title': 'plano contratado', **due(found['new_contract'])})
        found['waiting'] += [{'kind': 'question', 'id': str(q['number']), 'title': q['text'], **due(q)} for q in questions if q['status'] == 'open' and q['owes'] == BUILDER]
        return found

    def _builder_events(self, db, row):
        return self._events_of(db, row, self._works(db, row['id']), 'builder')

    def builder_project(self, me, project):
        """The page of one project, for its builder or for the office that wants to see it as they do."""
        self.expire()
        with self.db(True) as db:
            me, row, builder = self._seat(db, me, project, 'view')
            own = {}
            if builder:
                # Opening the page shows the last delivery, and that is worth a record.
                last = self._sent(db, project)
                if last:
                    self._receive(db, me, last, 'vista')
            else:
                can = [a for a in ('people', 'deliver') if self.may(me, a, row)] + ['contract'] * self.may(me, 'bill', row)
                own = {'office': {'can': can, 'version': row['version'], 'unsent': [{k: u[k] for k in ('version', 'title', 'reason', 'asked_by')} for u in self._unsent(db, project, self._sent(db, project))],
                                  'companies': [c['name'] for c in db.execute('SELECT name FROM companies WHERE office=? AND kind=? ORDER BY name COLLATE NOCASE', (me['office'], BUILDER))]}}
                if not self._works(db, project):
                    return {'company': None, **own}
            intact, events = self._builder_events(db, row)
            return {**self._site(db, row), **own, 'intact': intact, 'events': [{k: e[k] for k in ('at', 'who', 'company', 'text')} for e in events[:500]]}

    def builder_record(self, me, project):
        """Everything above without limits, for the PDF and the CSV."""
        self.expire()
        with self.db() as db:
            me, row, _ = self._seat(db, me, project, 'view')
            self._working(db, project)
            intact, events = self._builder_events(db, row)
            office = db.execute('SELECT name FROM offices WHERE id=?', (me['office'],)).fetchone()['name']
            return {**self._site(db, row), 'office_name': office, 'today': core.today().isoformat(), 'intact': intact, 'events': events}

    # The client also reads how far the work is from what was contracted.
    def _works_for_client(self, db, project, full=True):
        """The comparison that the office and the builder read, and what reached the builder without the client's approval."""
        row = db.execute('SELECT * FROM projects WHERE id=?', (project,)).fetchone()
        agreed = self._agreed(db, project)[0]
        if not agreed:
            return None
        names, last, pair, said = {m['id']: m['name'] for m in db.execute('SELECT id,name FROM members WHERE office=?', (row['office'],))}, self._sent(db, project), self._pair(db, row), self._client_said(db, project) or {}
        titles = [c['title'] for c in db.execute('SELECT * FROM builder_changes WHERE project=? AND version>? AND version<=? ORDER BY version', (project, pair[0]['number'], pair[1]['number'])) if c['version'] not in said]
        return {'company': self._works(db, project)['company_name'], 'delivery': self._item(db, 'builder_deliveries', agreed['delivery'])['number'], 'decider': names[agreed['decider']], 'decided_at': agreed['decided_at'],
                'answer': [last['status'], last['decided_at']], 'unapproved': titles, 'comparison': self._comparison(db, row, names, full)}

    def _with_works(self, db, found, full=True):
        works = found['works'] = self._works_for_client(db, found['id'], full)
        if works and works['unapproved']:
            titles = works['unapproved']
            found['alerts'] = [*found['alerts'], f"Desde el contrato, {works['company']} recibió {n(len(titles), 'cambio', 'cambios')} sin tu visto bueno: {', '.join(titles[:5])}{f' y {len(titles) - 5} más' if len(titles) > 5 else ''}."]
        return found

    def client_project(self, me, project):
        found = super().client_project(me, project)
        if not found['company']:
            return found
        with self.db() as db:
            return self._with_works(db, found)

    def client_record(self, me, project):
        found = super().client_record(me, project)
        with self.db() as db:
            return self._with_works(db, found)

    def client_state(self, me):
        found = super().client_state(me)
        found.pop('rev')
        with self.db() as db:
            for p in found['projects']:
                self._with_works(db, p, False)
        return stamped(found)

    def state(self, me):
        if me['company_kind'] == BUILDER:
            return self.builder_state(me)
        found = super().state(me)
        if me['company_kind'] != OFFICE:
            return found
        with self.db() as db:
            for p in found['projects']:
                access, p['builder'] = self._works(db, p['id']), None
                if access and access['active']:
                    last, (_, waiting) = self._sent(db, p['id']), self._agreed(db, p['id'])
                    late = (core.today() - date.fromisoformat(last['due'])).days if last and last['status'] == 'open' else 0
                    p['builder'] = {'company': access['company_name'], 'delivery': last['number'] if last else None, 'status': last['status'] if last else '', 'days_late': late, 'unsent': len(self._unsent(db, p['id'], last)), 'contract_objected': bool(waiting and waiting['status'] == 'objected')}
            found['builders'] = [{'id': m['id'], 'name': m['name'], 'company': m['company_name'], 'joined': bool(m['joined_at'])} for m in db.execute(
                'SELECT m.*, c.name AS company_name FROM members m JOIN companies c ON c.id=m.company WHERE m.office=? AND m.active=1 AND c.kind=? ORDER BY c.name COLLATE NOCASE, m.name COLLATE NOCASE', (me['office'], BUILDER))]
        return found

    def rev(self, me):
        return self.builder_state(me)['rev'] if me['company_kind'] == BUILDER else super().rev(me)

    def builder_state(self, me):
        self.expire()
        with self.db() as db:
            fresh = self._member(db, me['id'])
            office = db.execute('SELECT name FROM offices WHERE id=?', (me['office'],)).fetchone()['name']
            projects = [self._site(db, row, False) for row in db.execute('SELECT * FROM projects WHERE office=? ORDER BY archived, name COLLATE NOCASE', (me['office'],)).fetchall() if self._builds(db, fresh, row)]
        found = {'builder': True, 'office': office, 'today': core.today().isoformat(), 'me': {'id': fresh['id'], 'name': fresh['name'], 'company': fresh['company_name']}, 'projects': projects}
        return stamped(found)
