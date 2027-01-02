"""Whoever reviews a project from outside: the structural engineer and the technical inspector of the works.

The engineer has a page of their own, with what touches the structure since the
version they last got. The inspector reads the same page as the office and the
builder, reviews every delivery and may ask either of them. Both have deadlines,
counted with the same rule as everybody else's, and silence is never a yes.

Which elements are structural is what the model says. When it does not say, the
element is listed apart instead of being left out.
"""
import json
import secrets
import sqlite3
from datetime import date, timedelta

from app.core import brand, model_versions, shared_office as core
from app.core.shared_builder import SiteOffice, timed
from app.core.shared_client import listed, number, stamped
from app.core.shared_office import ANSWER_DAYS, ENGINEER, INSPECTOR, OFFICE, OfficeError, clean, now, sheet_changes

MAX_ITEMS = 600
CALLED = {ENGINEER: 'el calculista', INSPECTOR: 'el ITO'}
EVENTS = {ENGINEER: 'engineer', INSPECTOR: 'builder.inspector'}  # The inspector's are part of the builder's page.

SCHEMA = """
CREATE TABLE IF NOT EXISTS review_access(project TEXT NOT NULL REFERENCES projects, kind TEXT NOT NULL CHECK(kind IN ('calculista','ito')), company TEXT NOT NULL REFERENCES companies, model INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, since TEXT NOT NULL, PRIMARY KEY(project, kind));
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, kind TEXT NOT NULL, number INTEGER NOT NULL, version INTEGER NOT NULL, previous INTEGER, message TEXT NOT NULL DEFAULT '', told TEXT NOT NULL DEFAULT '[]', changes TEXT,
  due TEXT NOT NULL, author TEXT NOT NULL REFERENCES members, created_at TEXT NOT NULL, expired INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','accepted','objected')),
  decider TEXT REFERENCES members, decided_at TEXT, answered_at TEXT, note TEXT NOT NULL DEFAULT '', UNIQUE(project, kind, number));
CREATE TABLE IF NOT EXISTS review_receipts(review TEXT NOT NULL REFERENCES reviews, member TEXT NOT NULL REFERENCES members, what TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(review, member, what));
CREATE TRIGGER IF NOT EXISTS reviews_fixed BEFORE UPDATE OF id, project, kind, number, version, previous, message, told, changes, due, author, created_at ON reviews BEGIN SELECT RAISE(ABORT, 'reviews are kept'); END;
CREATE TRIGGER IF NOT EXISTS reviews_decided BEFORE UPDATE ON reviews WHEN OLD.status='accepted' OR OLD.status='objected' AND NEW.status<>'accepted' BEGIN SELECT RAISE(ABORT, 'decisions are kept'); END;
CREATE TRIGGER IF NOT EXISTS reviews_kept BEFORE DELETE ON reviews BEGIN SELECT RAISE(ABORT, 'kept'); END;
CREATE TRIGGER IF NOT EXISTS review_receipts_fixed BEFORE UPDATE ON review_receipts BEGIN SELECT RAISE(ABORT, 'kept'); END;
CREATE TRIGGER IF NOT EXISTS review_receipts_kept BEFORE DELETE ON review_receipts BEGIN SELECT RAISE(ABORT, 'kept'); END;
"""


def structural(items):
    """What touches the structure, and how much of it is only possible. An entry without the mark is as good as unknown."""
    found = [i for i in items if i.get('structure') is not False]
    return found, sum(i.get('structure') is None for i in found)


class ReviewOffice(SiteOffice):
    """An office whose projects are also read by an engineer and an inspector."""

    def __init__(self, folder):
        super().__init__(folder)
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    # Who may enter.
    def _reviewer(self, db, project, kind):
        return db.execute('SELECT a.*, c.name AS company_name FROM review_access a JOIN companies c ON c.id=a.company WHERE a.project=? AND a.kind=?', (project, kind)).fetchone()

    def _reviews(self, db, me, row, kind):
        access = self._reviewer(db, row['id'], kind)
        return bool(access and access['active'] and access['company'] == me['company'] and me['company_kind'] == kind and (me['projects'] is None or row['id'] in json.loads(me['projects'])))

    def _watches(self, db, me, row):
        access = self._works(db, row['id'])
        return bool(access and access['active'] and self._reviews(db, me, row, INSPECTOR))

    def _downloads(self, db, me, project):
        return bool(self._reviewer(db, project, INSPECTOR)['model']) if me['company_kind'] == INSPECTOR else super()._downloads(db, me, project)

    def _companies(self, db, project):
        access = self._reviewer(db, project, INSPECTOR)
        return super()._companies(db, project) | ({access['company']} if access and access['active'] else set())

    def _desk(self, db, me, project, action=None):
        """Whoever asks for the engineer's page. None is for what only the engineer does."""
        fresh = self._member(db, me['id'])
        if not fresh or not fresh['active']:
            raise OfficeError('Tu acceso terminó.', 401)
        if fresh['company_kind'] == OFFICE:
            if action is None:
                raise OfficeError('Sólo el calculista puede hacerlo.', 403)
            return (*self._need(db, me, action, project), False)
        row = db.execute('SELECT * FROM projects WHERE id=? AND office=?', (project, me['office'])).fetchone()
        if not row or not self._reviews(db, fresh, row, ENGINEER):
            raise OfficeError('Este proyecto no existe o no tienes acceso.', 404)
        return fresh, row, True

    def _with(self, db, project, kind):
        access = self._reviewer(db, project, kind)
        if not access or not access['active']:
            raise OfficeError(f"Primero suma {CALLED[kind].replace('el ', 'al ', 1)} de este proyecto.", 409)
        return access

    def share_review(self, me, project, kind, raw):
        """Name the reviewer of a project, choose whether they get the model, or stop sharing."""
        called = CALLED[kind].replace('el ', 'del ', 1)
        with self.db(True) as db:
            me, _ = self._need(db, me, 'people', project)
            if kind == INSPECTOR and raw.get('active') is not False:
                self._working(db, project)
            access = self._reviewer(db, project, kind)
            if raw.get('active') is False:
                if access and access['active']:
                    db.execute('UPDATE review_access SET active=0 WHERE project=? AND kind=?', (project, kind))
                    self._log(db, me, f'{EVENTS[kind]}.stopped', project, company=access['company_name'])
                return
            model = int(raw['model'] is True) if 'model' in raw else access['model'] if access else 0
            if raw.get('name') is not None:
                name = clean(raw['name'], f'el nombre {called}')
                found = db.execute('SELECT * FROM companies WHERE office=? AND kind=? AND name=?', (me['office'], kind, name)).fetchone()
                company = found['id'] if found else secrets.token_hex(8)
                if not found:
                    db.execute('INSERT INTO companies VALUES(?,?,?,?)', (company, me['office'], name, kind))
            elif access:
                name, company = access['company_name'], access['company']
            else:
                raise OfficeError(f'Falta el nombre {called}.')
            if access and access['company'] != company and self._last_review(db, project, kind):
                raise OfficeError(f"Este proyecto ya tiene revisiones de {access['company_name']}. Crea otro proyecto para trabajar con alguien distinto.", 409)
            if access and (access['company'], access['model'], access['active']) == (company, model, 1):
                return
            db.execute('INSERT INTO review_access VALUES(?,?,?,?,1,?) ON CONFLICT(project, kind) DO UPDATE SET company=excluded.company, model=excluded.model, active=1', (project, kind, company, model, now()))
            self._log(db, me, f'{EVENTS[kind]}.shared', project, company=name, model=bool(model), again=bool(access and access['active'] and access['company'] == company))
            if kind == INSPECTOR:
                self._delivered(db, me, project)

    def invite_review(self, me, project, kind, name):
        name = clean(name, 'el nombre de la persona')
        with self.db(True) as db:
            me, _ = self._need(db, me, 'people', project)
            access = self._with(db, project, kind)
            self._room(db, me)
            member = secrets.token_hex(8)
            db.execute('INSERT INTO members(id,office,company,name,role) VALUES(?,?,?,?,?)', (member, me['office'], access['company'], name, kind))
            self._log(db, me, f'{EVENTS[kind]}.person', project, name=name, company=access['company_name'])
            return self._invite(db, member)

    # Reviews.
    def _last_review(self, db, project, kind):
        return db.execute('SELECT * FROM reviews WHERE project=? AND kind=? ORDER BY number DESC LIMIT 1', (project, kind)).fetchone()

    def _review(self, db, me, project, kind, sequence, version, previous, days, message='', told=(), changes=None):
        due = (core.today() + timedelta(days=days)).isoformat()
        db.execute('INSERT INTO reviews(id,project,kind,number,version,previous,message,told,changes,due,author,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                   (secrets.token_hex(8), project, kind, sequence, version, previous, message, json.dumps(told, ensure_ascii=False), json.dumps(changes, ensure_ascii=False) if changes else None, due, me['id'], now()))
        return due

    def _delivered(self, db, me, project):
        """What the builder got last is also for the inspector to review."""
        access, last = self._reviewer(db, project, INSPECTOR), self._sent(db, project)
        before = self._last_review(db, project, INSPECTOR)
        if access and access['active'] and last and (not before or before['number'] < last['number']):
            self._review(db, me, project, INSPECTOR, last['number'], last['version'], last['previous'], self._days(db, project))

    def _pending_structure(self, db, project, last):
        """Approved versions the engineer has not received, and what each one touches."""
        found = self._unsent(db, project, last)
        if not last:
            return [{'version': u['version'], 'title': u['title'], 'reason': '', 'elements': 0, 'unsure': 0} for u in found]
        rows = {v['number']: json.loads(v['changes'])['items'] if v['changes'] else [] for v in db.execute('SELECT number, changes FROM versions WHERE project=? AND number>?', (project, last['version']))}
        out = []
        for u in found:
            items, unsure = structural(rows[u['version']])
            out.append({'version': u['version'], 'title': u['title'], 'reason': u['reason'], 'elements': len(items), 'unsure': unsure})
        return out

    def send_engineer(self, me, project, raw):
        """Ask the engineer to review the current version. What does not touch the structure is told as such, by the model."""
        message = clean(raw.get('message') or '', 'el mensaje', 1000, required=False)
        days = self._at_least(raw)
        told = {i.get('version'): {'title': clean(i.get('title'), 'qué cambia', 80), 'reason': clean(i.get('reason') or '', 'la explicación', 600, required=False)} for i in listed(raw.get('changes'), 'El detalle de los cambios', 1000) if type(i.get('version')) is int}

        def check(db):
            person, row = self._need(db, me, 'deliver', project)
            access, last = self._with(db, project, ENGINEER), self._last_review(db, project, ENGINEER)
            unsent = self._pending_structure(db, project, last)
            if not unsent:
                raise OfficeError('El calculista ya tiene la versión vigente.' if last else 'El proyecto todavía no tiene una versión aprobada.', 409)
            if raw.get('version') != row['version'] or set(told) != {u['version'] for u in unsent}:
                raise OfficeError('Mientras preparabas el envío se aprobó otra versión. Vuelve a revisarlo.', 409)
            return person, row, access, last, unsent
        with self.db() as db:
            person, row, _, last, _ = check(db)
            models = [self._load(db, person['office'], self._version(db, project, v)['sha']) for v in (last['version'], row['version'])] if last else None
        changes = None
        if models:
            items, unsure = structural(model_versions.compare(*models)['items'])
            changes = {'counts': {s: sum(i['status'] == s for i in items) for s in ('added', 'removed', 'modified')}, 'items': items[:MAX_ITEMS], 'more': max(0, len(items) - MAX_ITEMS), 'unsure': unsure}
        with self.db(True) as db:
            person, row, access, before, unsent = check(db)
            if (before and before['id']) != (last and last['id']):
                raise OfficeError('Otra persona ya envió una revisión. Vuelve a revisarla.', 409)
            sequence = (last['number'] if last else 0) + 1
            # Every change is named, and the model says which ones touch the structure.
            named = [{**told[u['version']], 'version': u['version'], 'elements': u['elements'], 'unsure': u['unsure']} for u in unsent]
            due = self._review(db, person, project, ENGINEER, sequence, row['version'], last['version'] if last else None, days, message, named, changes)
            self._log(db, person, 'engineer.sent', project, company=access['company_name'], number=sequence, version=row['version'], message=message, due=due, changes=[c['title'] for c in named if c['elements']] if last else [])
        return sequence

    @staticmethod
    def _at_least(raw):
        days = number(raw.get('days', ANSWER_DAYS), 'El plazo de respuesta', 90, 1) or ANSWER_DAYS
        if days < ANSWER_DAYS:
            raise OfficeError(f'El plazo es de {ANSWER_DAYS} días para ambas partes. Puedes dar más, no menos.')
        return days

    def decide_review(self, me, kind, review, raw):
        """An objection is also a question, with its deadline: to the office, or to the builder if the inspector says so."""
        status, note = self._verdict(raw)
        with self.db(True) as db:
            row = self._item(db, 'reviews', review, 'Esa revisión')
            if row['kind'] != kind:
                raise OfficeError('Esa revisión no existe.', 404)
            if kind == ENGINEER:
                me, project, _ = self._desk(db, me, row['project'])
            else:
                me, project, _ = self._seat(db, me, row['project'], 'view')
                if me['company_kind'] != INSPECTOR:
                    raise OfficeError('Sólo el ITO puede hacerlo.', 403)
            last = self._last_review(db, project['id'], kind)
            if last['id'] != row['id']:
                raise OfficeError(f"La reemplazó la {'revisión' if kind == ENGINEER else 'entrega'} {last['number']}. Responde esa.", 409)
            if row['status'] == 'accepted' or row['status'] == status:
                raise OfficeError('Esta revisión ya tiene respuesta.', 409)
            self._decide(db, me, 'reviews', review, status, note, answered_at=row['answered_at'] or now())
            self._log(db, me, f'{EVENTS[kind]}.{status}', project['id'], number=row['number'], note=note)
            if status == 'objected' and kind == ENGINEER:
                self._observe(db, me, project['id'], self._speaks(db, project, row), note, ANSWER_DAYS, version=row['version'], engineer=True)
            elif status == 'objected':
                owner = self._answers(db, me, project, None, raw.get('owner'))
                self._observe(db, me, project['id'], owner, note, self._days(db, project['id']), version=row['version'], builder=True)

    def _seen(self, db, me, review, what):
        if db.execute('INSERT OR IGNORE INTO review_receipts VALUES(?,?,?,?)', (review['id'], me['id'], what, now())).rowcount:
            self._log(db, me, 'engineer.received', review['project'], number=review['number'], what=what)

    def engineer_file(self, me, review, what=None):
        with self.db(True) as db:
            row = self._item(db, 'reviews', review, 'Esa revisión')
            if row['kind'] != ENGINEER:
                raise OfficeError('Esa revisión no existe.', 404)
            me, project, outside = self._desk(db, me, row['project'], 'view')
            if what == 'modelo' and not (self._reviewer(db, row['project'], ENGINEER)['model'] if outside else self.may(me, 'download', project)):
                raise OfficeError('La oficina no comparte el modelo de este proyecto.' if outside else 'Tu rol no descarga modelos.', 403)
            if outside and what:
                self._seen(db, me, row, what)
            sha = lambda v: self._version(db, project['id'], v)['sha']
            return {'name': project['name'], 'number': row['number'], 'office': me['office'], 'changes': json.loads(row['changes']) if row['changes'] else None, 'before': sha(row['previous']) if row['previous'] else None, 'after': sha(row['version']), 'model': self._load(db, me['office'], sha(row['version'])) if what else None}

    def engineer_drawing(self, me, review):
        found = self.engineer_file(me, review)
        if not found['before']:
            raise OfficeError('La primera revisión no tiene una anterior con qué compararla.', 404)
        plan = self._drawn_change(found['office'], found['before'], found['after'])
        if found['changes']['more']:
            return plan
        # The whole change is drawn; only what may be structural is pointed at.
        mine = {i['guid'] for i in found['changes']['items']}
        return {**plan, 'levels': [{**level, 'marks': [m for m in level['marks'] if m['guid'] in mine]} for level in plan['levels']], 'elevations': [e for e in plan.get('elevations', ()) if e['guid'] in mine]}

    # Questions between the office and the engineer.
    def ask_engineer(self, me, project, raw):
        text, days = clean(raw.get('text'), 'la consulta', 1000), self._at_least(raw)
        with self.db(True) as db:
            me, row, outside = self._desk(db, me, project, 'deliver')
            access, last = self._with(db, project, ENGINEER), self._last_review(db, project, ENGINEER)
            owner = self._speaks(db, row, last) if outside else self._member(db, raw['owner']) if isinstance(raw.get('owner'), str) else None
            if not owner or not owner['active'] or not outside and owner['company'] != access['company']:
                raise OfficeError('Elige quién debe responder.')
            return self._observe(db, me, project, owner, text, days, version=last['version'] if last else None, engineer=True)

    def reply_engineer(self, me, question, kind, text):
        kind, text = self._reply_input(kind, text)
        self.expire()
        with self.db(True) as db:
            row = db.execute('SELECT * FROM observations WHERE id=? AND engineer=1', (question,)).fetchone()
            if not row:
                raise OfficeError('Esa consulta no existe.', 404)
            me, project, _ = self._desk(db, me, row['project'])
            self._reply(db, me, project, row, kind, text, self._member(db, row['author'])['company'] == me['company'])

    def expire(self):
        super().expire()
        late = """SELECT r.*, p.office, c.name AS company_name FROM reviews r JOIN projects p ON p.id=r.project JOIN review_access a ON a.project=r.project AND a.kind=r.kind AND a.active=1 JOIN companies c ON c.id=a.company
              WHERE r.status='open' AND r.expired=0 AND r.due<? AND NOT EXISTS(SELECT 1 FROM reviews x WHERE x.project=r.project AND x.kind=r.kind AND x.number>r.number)"""
        day = (core.today().isoformat(),)
        with self.db() as db:
            if not db.execute(late, day).fetchone():
                return
        with self.db(True) as db:
            for row in db.execute(late, day).fetchall():
                db.execute('UPDATE reviews SET expired=1 WHERE id=?', (row['id'],))
                self._log(db, {'office': row['office'], 'id': None, 'name': brand.NAME, 'role': 'registro automático', 'company_name': ''}, f"{EVENTS[row['kind']]}.expired", row['project'], number=row['number'], due=row['due'], company=row['company_name'])

    def undrawn(self):
        found = super().undrawn()
        if found:
            return found
        with self.db() as db:
            row = db.execute('SELECT v.sha, j.office FROM reviews d JOIN versions v ON v.project=d.project AND v.number=d.version JOIN projects j ON j.id=d.project WHERE v.sheets IS NULL LIMIT 1').fetchone()
            return (row['office'], row['sha'], self._load(db, row['office'], row['sha'])) if row else None

    # Pages.
    def _people(self, db, company, project):
        return [{'id': m['id'], 'name': m['name'], 'joined_at': m['joined_at']} for m in db.execute('SELECT * FROM members WHERE company=? AND active=1 ORDER BY rowid', (company,)) if m['projects'] is None or project in json.loads(m['projects'])]

    def _signed(self, r, names, last):
        waits = r['status'] == 'open' and r['id'] == last['id']
        return {'id': r['id'], 'number': r['number'], 'current': r['id'] == last['id'], 'status': r['status'], 'decider': names.get(r['decider'], ''), 'decided_at': r['decided_at'], 'note': r['note'], 'author': names[r['author']], 'created_at': r['created_at'], 'due': r['due'],
                'days_late': (core.today() - date.fromisoformat(r['due'])).days if waits else None}

    def _rows(self, db, project, kind):
        return db.execute('SELECT * FROM reviews WHERE project=? AND kind=? ORDER BY number DESC', (project, kind)).fetchall()

    def _clock(self, kind, rows, stopped):
        return [(kind, r, r['answered_at'], r['id'] != rows[0]['id'] or stopped) for r in rows]

    def _punctuality(self, db, project, questions):
        found, access = super()._punctuality(db, project, [q for q in questions if q['owes'] != INSPECTOR]), self._reviewer(db, project, INSPECTOR)
        if access:
            rows = self._rows(db, project, INSPECTOR)
            found |= timed((INSPECTOR,), [q for q in questions if q['owes'] == INSPECTOR], self._clock(INSPECTOR, rows, not access['active']))
        return found

    def _site(self, db, row, full=True):
        """The builder's page, with the inspector's reviews for everybody who reads it."""
        found, access = super()._site(db, row, full), self._reviewer(db, row['id'], INSPECTOR)
        found['inspector'] = None
        if not access:
            return found
        names, rows = {m['id']: m['name'] for m in db.execute('SELECT id,name FROM members WHERE office=?', (row['office'],))}, self._rows(db, row['id'], INSPECTOR)
        signed = {r['number']: self._signed(r, names, rows[0]) for r in rows}
        for d in found['deliveries']:
            d['review'] = signed.get(d['number'])
        due = lambda x: {'due': x['due'], 'days_late': x['days_late']}
        waiting = [{'kind': 'review', 'id': r['id'], 'title': f"entrega {r['number']}", **due(r)} for r in signed.values() if r['status'] == 'open' and r['current'] and access['active']]
        waiting += [{'kind': 'question', 'id': str(q['number']), 'title': q['text'], **due(q)} for q in found['questions'] if q['status'] == 'open' and q['owes'] == INSPECTOR]
        found['inspector'] = {'company': access['company_name'], 'active': bool(access['active']), 'model': bool(access['model']), 'people': self._people(db, access['company'], row['id']), 'waiting': waiting}
        return found

    def builder_project(self, me, project):
        found = super().builder_project(me, project)
        if 'office' in found:
            with self.db() as db:
                found['office']['inspectors'] = [c['name'] for c in db.execute('SELECT name FROM companies WHERE office=? AND kind=? ORDER BY name COLLATE NOCASE', (me['office'], INSPECTOR))]
        return found

    def _bench(self, db, row, full=True):
        """The engineer's page. The office reads exactly the same."""
        project, access, rows = row['id'], self._reviewer(db, row['id'], ENGINEER), self._rows(db, row['id'], ENGINEER)
        names = {m['id']: m['name'] for m in db.execute('SELECT id,name FROM members WHERE office=?', (row['office'],))}
        drawn = {v['number']: json.loads(v['sheets']) if v['sheets'] else None for v in db.execute('SELECT number, sheets FROM versions WHERE project=?', (project,))}
        receipts, reviews = {}, []
        for r in db.execute('SELECT r.* FROM review_receipts r JOIN reviews d ON d.id=r.review WHERE d.project=? ORDER BY r.at, r.rowid', (project,)):
            receipts.setdefault(r['review'], []).append({'who': names[r['member']], 'what': r['what'], 'at': r['at']})
        for r in rows:
            sheets, changes = drawn[r['version']], json.loads(r['changes']) if r['changes'] else None
            if changes and not full:
                changes = {k: changes[k] for k in ('counts', 'unsure')}
            reviews.append({'message': r['message'], 'version': r['version'], 'first': r['previous'] is None, 'told': json.loads(r['told']), 'changes': changes, 'receipts': receipts.get(r['id'], []),
                            'sheets': sheets['sheets'] if sheets and 'sheets' in sheets else None, 'sheets_error': (sheets or {}).get('error', ''), 'sheets_failed': (sheets or {}).get('failed') or {}, 'sheet_changes': sheet_changes(drawn[r['previous']], sheets) if r['previous'] else None, 'areas': {'now': (sheets or {}).get('areas')}, **self._signed(r, names, rows[0])})
        questions, of = self._observations(db, project, names, engineer=True), {r['version']: r['number'] for r in rows}
        for q in questions:
            q['review'] = of.get(q.pop('version'))
        due = lambda x: {'due': x['due'], 'days_late': x['days_late']}
        waiting = [{'kind': 'review', 'id': r['id'], 'title': f"revisión {r['number']}", **due(r)} for r in reviews if r['current'] and r['status'] == 'open']
        waiting += [{'kind': 'question', 'id': str(q['number']), 'title': q['text'], **due(q)} for q in questions if q['status'] == 'open' and q['owes'] == ENGINEER]
        return {'id': project, 'name': row['name'], 'stage': row['stage'], 'archived': bool(row['archived']), 'lead_name': names.get(row['lead'], ''), 'due_title': row['due_title'], 'due_date': row['due_date'], 'days_late': (core.today() - date.fromisoformat(row['due_date'])).days if row['due_date'] else None,
                'company': access['company_name'], 'model': bool(access['model']), 'active': bool(access['active']), 'days': ANSWER_DAYS, 'people': self._people(db, access['company'], project), 'deliveries': reviews, 'questions': questions, 'waiting': waiting,
                'punctuality': timed((OFFICE, ENGINEER), questions, self._clock(ENGINEER, rows, not access['active']))}

    def engineer_project(self, me, project):
        self.expire()
        with self.db(True) as db:
            me, row, outside = self._desk(db, me, project, 'view')
            own, last = {}, self._last_review(db, project, ENGINEER)
            if outside:
                if last:
                    self._seen(db, me, last, 'vista')
            else:
                own = {'office': {'can': [a for a in ('people', 'deliver') if self.may(me, a, row)], 'version': row['version'], 'unsent': self._pending_structure(db, project, last),
                                  'companies': [c['name'] for c in db.execute('SELECT name FROM companies WHERE office=? AND kind=? ORDER BY name COLLATE NOCASE', (me['office'], ENGINEER))]}}
                if not self._reviewer(db, project, ENGINEER):
                    return {'company': None, **own}
            intact, events = self._events_of(db, row, self._reviewer(db, project, ENGINEER), 'engineer')
            return {**self._bench(db, row), **own, 'intact': intact, 'events': [{k: e[k] for k in ('at', 'who', 'company', 'text')} for e in events[:500]]}

    def engineer_record(self, me, project):
        self.expire()
        with self.db() as db:
            me, row, _ = self._desk(db, me, project, 'view')
            access = self._with(db, project, ENGINEER)
            intact, events = self._events_of(db, row, access, 'engineer')
            office = db.execute('SELECT name FROM offices WHERE id=?', (me['office'],)).fetchone()['name']
            return {**self._bench(db, row), 'office_name': office, 'today': core.today().isoformat(), 'intact': intact, 'events': events}

    def state(self, me):
        if me['company_kind'] in (ENGINEER, INSPECTOR):
            return self.review_state(me)
        found = super().state(me)
        if me['company_kind'] != OFFICE:
            return found
        with self.db() as db:
            for p in found['projects']:
                access, p['engineer'] = self._reviewer(db, p['id'], ENGINEER), None
                if access and access['active']:
                    last = self._last_review(db, p['id'], ENGINEER)
                    unsent = self._pending_structure(db, p['id'], last)
                    late = (core.today() - date.fromisoformat(last['due'])).days if last and last['status'] == 'open' else 0
                    p['engineer'] = {'company': access['company_name'], 'number': last['number'] if last else None, 'status': last['status'] if last else '', 'days_late': late, 'unsent': len(unsent), 'touching': [u['title'] for u in unsent if u['elements']]}
            people = lambda kind: [{'id': m['id'], 'name': m['name'], 'company': m['company_name'], 'joined': bool(m['joined_at'])} for m in db.execute(
                'SELECT m.*, c.name AS company_name FROM members m JOIN companies c ON c.id=m.company WHERE m.office=? AND m.active=1 AND c.kind=? ORDER BY c.name COLLATE NOCASE, m.name COLLATE NOCASE', (me['office'], kind))]
            found['engineers'], found['inspectors'] = people(ENGINEER), people(INSPECTOR)
        return found

    def rev(self, me):
        return self.review_state(me)['rev'] if me['company_kind'] in (ENGINEER, INSPECTOR) else super().rev(me)

    def review_state(self, me):
        self.expire()
        engineer = me['company_kind'] == ENGINEER
        with self.db() as db:
            fresh, projects = self._member(db, me['id']), []
            office = db.execute('SELECT name FROM offices WHERE id=?', (me['office'],)).fetchone()['name']
            for row in db.execute('SELECT * FROM projects WHERE office=? ORDER BY archived, name COLLATE NOCASE', (me['office'],)).fetchall():
                if engineer and self._reviews(db, fresh, row, ENGINEER):
                    projects.append(self._bench(db, row, False))
                elif not engineer and self._watches(db, fresh, row):
                    page = self._site(db, row, False)
                    projects.append({**page, 'waiting': page['inspector']['waiting']})
        return stamped({'engineer' if engineer else 'inspector': True, 'office': office, 'today': core.today().isoformat(), 'me': {'id': fresh['id'], 'name': fresh['name'], 'company': fresh['company_name']}, 'projects': projects})
