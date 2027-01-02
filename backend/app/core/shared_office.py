"""Shared projects of an architecture office: people, roles, proposals and history.

One SQLite file holds every model version, so a version and its history entry
are saved together or not at all. Nothing approved is ever overwritten: an
earlier version comes back as a new one. History entries are chained by hash and
the database refuses to change or delete them.

Permissions belong to a kind of company and a role in it. Everything here is for
members of the architecture office: nobody from another company has 'view', so
they are refused by default. shared_client.py builds what the client gets, and
shared_builder.py what the construction company gets.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
import unicodedata
import zlib
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.core import brand, model_versions, sheet_print
from app.core.office_words import tell

OFFICE, CLIENT, BUILDER, ENGINEER, INSPECTOR = 'oficina', 'mandante', 'constructora', 'calculista', 'ito'
PARTIES = ('client', 'builder', 'engineer')  # Columns of an observation: with whom the office shares it.
PERMISSIONS = {
    (OFFICE, 'gerencia'): frozenset({'view', 'comment', 'documents', 'report', 'people', 'manage', 'deliver', 'bill'}),
    (OFFICE, 'socio'): frozenset({'view', 'comment', 'documents', 'report', 'people', 'manage', 'propose', 'approve', 'download', 'deliver', 'bill'}),
    (OFFICE, 'arquitecto'): frozenset({'view', 'comment', 'documents', 'propose', 'download'}),
    (CLIENT, 'mandante'): frozenset(),
    (BUILDER, 'constructora'): frozenset(),
    (ENGINEER, 'calculista'): frozenset(),
    (INSPECTOR, 'ito'): frozenset(),
}
# What the person in charge of one project may also do there.
LEAD = frozenset({'manage', 'approve', 'deliver'})
STAGES = ('Anteproyecto', 'Permiso de edificación', 'Proyecto de ejecución', 'Obra', 'Recepción final')
INVITE_DAYS = 7
ANSWER_DAYS = 7  # Proposed deadline; whoever observes may choose another.
MAX_MODEL = 16 * 1024 * 1024
MAX_PROJECTS, MAX_MEMBERS, MAX_OPEN, MAX_SESSIONS = 200, 100, 50, 10
# Declared by whoever proposes: who asked for the change, its cost in pesos and its days.
DECLARED = ("asked_by TEXT NOT NULL DEFAULT ''", 'cost INTEGER', 'delay INTEGER')
MAX_PLANS = 24  # drawings of changes kept in memory
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}\Z')

SCHEMA = """
CREATE TABLE IF NOT EXISTS offices(id TEXT PRIMARY KEY, name TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS companies(id TEXT PRIMARY KEY, office TEXT NOT NULL REFERENCES offices, name TEXT NOT NULL, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS members(id TEXT PRIMARY KEY, office TEXT NOT NULL REFERENCES offices, company TEXT NOT NULL REFERENCES companies, name TEXT NOT NULL,
  role TEXT NOT NULL, projects TEXT, active INTEGER NOT NULL DEFAULT 1, joined_at TEXT);
CREATE TABLE IF NOT EXISTS keys(hash TEXT PRIMARY KEY, member TEXT NOT NULL REFERENCES members, kind TEXT NOT NULL CHECK(kind IN ('invite','session')), created_at TEXT NOT NULL, expires_at TEXT);
CREATE TABLE IF NOT EXISTS models(office TEXT NOT NULL, sha TEXT NOT NULL, data BLOB NOT NULL, PRIMARY KEY(office, sha));
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, office TEXT NOT NULL REFERENCES offices, name TEXT NOT NULL, stage TEXT NOT NULL, lead TEXT REFERENCES members,
  due_title TEXT NOT NULL DEFAULT '', due_date TEXT, archived INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS versions(project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, sha TEXT NOT NULL, author TEXT NOT NULL, approver TEXT NOT NULL, proposal TEXT,
  title TEXT NOT NULL, changes TEXT, sheets TEXT, created_at TEXT NOT NULL, PRIMARY KEY(project, number));
CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, base INTEGER NOT NULL, sha TEXT NOT NULL, author TEXT NOT NULL,
  title TEXT NOT NULL, reason TEXT NOT NULL, status TEXT NOT NULL, changes TEXT, touched TEXT, sheets TEXT, created_at TEXT NOT NULL, decided_at TEXT, decider TEXT, note TEXT NOT NULL DEFAULT '', version INTEGER);
CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects, number INTEGER NOT NULL, proposal TEXT REFERENCES proposals, version INTEGER,
  author TEXT NOT NULL, owner TEXT NOT NULL, text TEXT NOT NULL, days INTEGER NOT NULL, due TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('open','answered','closed')), expired INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, client INTEGER NOT NULL DEFAULT 0, builder INTEGER NOT NULL DEFAULT 0, engineer INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS observations_open ON observations(status, expired, due);
CREATE TABLE IF NOT EXISTS replies(id INTEGER PRIMARY KEY AUTOINCREMENT, observation TEXT NOT NULL REFERENCES observations, author TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, days_late INTEGER NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, office TEXT NOT NULL, project TEXT, at TEXT NOT NULL, member TEXT, who TEXT NOT NULL, role TEXT NOT NULL, company TEXT NOT NULL,
  action TEXT NOT NULL, data TEXT NOT NULL, previous TEXT NOT NULL, hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_office ON events(office, seq);
CREATE TRIGGER IF NOT EXISTS events_fixed BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_kept BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS observations_kept BEFORE DELETE ON observations BEGIN SELECT RAISE(ABORT, 'observations are kept'); END;
CREATE TRIGGER IF NOT EXISTS observations_fixed BEFORE UPDATE OF project, number, proposal, version, author, owner, text, created_at ON observations BEGIN SELECT RAISE(ABORT, 'observations are kept'); END;
CREATE TRIGGER IF NOT EXISTS replies_fixed BEFORE UPDATE ON replies BEGIN SELECT RAISE(ABORT, 'observations are kept'); END;
CREATE TRIGGER IF NOT EXISTS replies_kept BEFORE DELETE ON replies BEGIN SELECT RAISE(ABORT, 'observations are kept'); END;
CREATE TRIGGER IF NOT EXISTS versions_kept BEFORE DELETE ON versions BEGIN SELECT RAISE(ABORT, 'versions are kept'); END;
CREATE TRIGGER IF NOT EXISTS versions_fixed BEFORE UPDATE OF project, number, sha, author, approver, proposal, title, changes, created_at ON versions BEGIN SELECT RAISE(ABORT, 'versions are kept'); END;
"""


class OfficeError(ValueError):
    """Message written for the person who asked."""

    def __init__(self, message, status=422, **extra):
        super().__init__(message)
        self.status, self.extra = status, extra


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def today():
    """Calendar day in Chile, which decides whether a delivery is late."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo('America/Santiago')).date()
    except Exception:  # A system without time zone data.
        return (datetime.now(timezone.utc) - timedelta(hours=4)).date()


def clean_amount(value, what, limit):
    """A whole number that somebody declared, or nothing. It may be a saving."""
    if value is None:
        return None
    if type(value) is not int or abs(value) > limit:
        raise OfficeError(f'{what} no es un número válido.')
    return value


def key_hash(token):
    return hashlib.sha256(token.encode('utf-8', 'surrogatepass')).hexdigest()


def clean(value, what, limit=80, required=True):
    if not isinstance(value, str):
        raise OfficeError(f'Falta {what}.')
    value = unicodedata.normalize('NFC', value)
    value = ' '.join(''.join(c if c.isprintable() else ' ' for c in value).split())
    if required and not value:
        raise OfficeError(f'Falta {what}.')
    if len(value) > limit:
        raise OfficeError(f'{what[:1].upper()}{what[1:]} admite hasta {limit} caracteres.')
    return value


def clean_date(value):
    if value in (None, ''):
        return None
    try:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise OfficeError('La fecha no es válida.') from None


def entry_hash(row):
    return hashlib.sha256(json.dumps([row[k] for k in ('office', 'project', 'at', 'member', 'who', 'role', 'company', 'action', 'data', 'previous')], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def party(row):
    """With whom an observation is, when it is not only among the office: part of its history entries."""
    return {k: True for k in PARTIES if row[k]}


def declared(row):
    """Who asked, why and what it costs, in the words of whoever proposed it."""
    return {k: row[k] if row else None for k in ('reason', 'asked_by', 'cost', 'delay')}


class Office:
    def __init__(self, folder):
        folder = Path(folder)
        if not folder.is_absolute():
            raise OfficeError('La carpeta de proyectos compartidos debe ser una ruta absoluta.', 503)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise OfficeError('La carpeta de proyectos compartidos debe ser privada del servicio (permisos 0700).', 503)
        self.plans = {}
        self.path = folder / 'oficina.sqlite'
        if not self.path.exists():
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.executescript(SCHEMA)
            for table, columns in (('proposals', DECLARED), ('observations', tuple(f'{k} INTEGER NOT NULL DEFAULT 0' for k in PARTIES))):  # offices created before these
                known = {c[1] for c in db.execute(f'PRAGMA table_info({table})')}
                for column in columns:
                    if column.split()[0] not in known:
                        db.execute(f'ALTER TABLE {table} ADD COLUMN {column}')
            for table in ('proposals', 'versions'):  # fingerprints of another kind cannot be compared, and what failed may work now: drawn again
                db.execute(f"UPDATE {table} SET sheets=NULL WHERE sheets IS NOT NULL AND (json_extract(sheets,'$.print') IS NOT ? OR json_extract(sheets,'$.error') IS NOT NULL OR COALESCE(json_extract(sheets,'$.failed'),'{{}}')<>'{{}}')", (sheet_print.KIND,))
            db.commit()
        finally:
            db.close()

    @contextmanager
    def db(self, write=False):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.execute('COMMIT')
        except BaseException:
            if db.in_transaction:
                db.execute('ROLLBACK')
            raise
        finally:
            db.close()

    # People.
    def _log(self, db, me, action, project=None, **data):
        last = db.execute('SELECT hash FROM events WHERE office=? ORDER BY seq DESC LIMIT 1', (me['office'],)).fetchone()
        row = {'office': me['office'], 'project': project, 'at': now(), 'member': me['id'], 'who': me['name'], 'role': me['role'], 'company': me['company_name'], 'action': action,
               'data': json.dumps(data, ensure_ascii=False, sort_keys=True), 'previous': last['hash'] if last else ''}
        row['hash'] = entry_hash(row)
        db.execute(f"INSERT INTO events({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))
        db.execute('UPDATE offices SET rev=rev+1 WHERE id=?', (me['office'],))

    def _member(self, db, member):
        return db.execute('SELECT m.*, c.name AS company_name, c.kind AS company_kind FROM members m JOIN companies c ON c.id=m.company WHERE m.id=?', (member,)).fetchone()

    def _key(self, db, member, kind, expires=None):
        token = secrets.token_urlsafe(32)
        db.execute('INSERT INTO keys VALUES(?,?,?,?,?)', (key_hash(token), member, kind, now(), expires))
        return token

    def create(self, name, person, role):
        name, person = clean(name, 'el nombre de la oficina'), clean(person, 'tu nombre')
        if role not in ('socio', 'gerencia'):
            raise OfficeError('Quien crea la oficina debe ser socio o gerente general.')
        office, company, member = (secrets.token_hex(8) for _ in range(3))
        with self.db(True) as db:
            db.execute('INSERT INTO offices(id,name,created_at) VALUES(?,?,?)', (office, name, now()))
            db.execute('INSERT INTO companies VALUES(?,?,?,?)', (company, office, name, OFFICE))
            db.execute('INSERT INTO members(id,office,company,name,role,joined_at) VALUES(?,?,?,?,?,?)', (member, office, company, person, role, now()))
            self._log(db, self._member(db, member), 'office.created', name=name)
            return self._key(db, member, 'session')

    def join(self, invite):
        """One use: the invitation becomes the session of whoever opens it first."""
        gone = OfficeError('Este enlace ya se usó o venció. Pide uno nuevo a tu oficina.', 410)
        if not isinstance(invite, str) or not TOKEN.match(invite):
            raise gone
        with self.db(True) as db:
            row = db.execute("SELECT * FROM keys WHERE hash=? AND kind='invite'", (key_hash(invite),)).fetchone()
            me = row and self._member(db, row['member'])
            if not me or not me['active'] or row['expires_at'] < now():
                raise gone
            db.execute('DELETE FROM keys WHERE hash=?', (row['hash'],))
            old = db.execute("SELECT hash FROM keys WHERE member=? AND kind='session' ORDER BY created_at DESC, rowid DESC LIMIT -1 OFFSET ?", (me['id'], MAX_SESSIONS - 1)).fetchall()
            db.executemany('DELETE FROM keys WHERE hash=?', [(k['hash'],) for k in old])
            db.execute('UPDATE members SET joined_at=COALESCE(joined_at,?) WHERE id=?', (now(), me['id']))
            self._log(db, me, 'member.joined')
            return self._key(db, me['id'], 'session')

    def who(self, token):
        if not isinstance(token, str) or not TOKEN.match(token):
            return None
        with self.db() as db:
            row = db.execute("SELECT member FROM keys WHERE hash=? AND kind='session'", (key_hash(token),)).fetchone()
            me = row and self._member(db, row['member'])
            return dict(me) if me and me['active'] else None

    def leave(self, token):
        with self.db(True) as db:
            db.execute("DELETE FROM keys WHERE hash=? AND kind='session'", (key_hash(token),))

    @staticmethod
    def may(me, action, project=None):
        allowed = PERMISSIONS.get((me['company_kind'], me['role']), frozenset())
        if project is not None:
            if me['projects'] is not None and project['id'] not in json.loads(me['projects']):
                return False
            if project['lead'] == me['id'] and me['company_kind'] == OFFICE:
                allowed = allowed | LEAD
        return action in allowed

    def _need(self, db, me, action, project=None):
        # The role may have changed since the request began.
        fresh = self._member(db, me['id'])
        if not fresh or not fresh['active']:
            raise OfficeError('Tu acceso a esta oficina terminó.', 401)
        if project is not None:
            project = db.execute('SELECT * FROM projects WHERE id=? AND office=?', (project, me['office'])).fetchone()
            if not project or not self.may(fresh, 'view', project):
                raise OfficeError('Este proyecto no existe o no tienes acceso.', 404)
        if not self.may(fresh, action, project):
            raise OfficeError({'approve': 'Sólo un socio o el arquitecto a cargo puede aprobar.', 'propose': 'Tu rol no propone cambios.', 'download': 'Tu rol no descarga modelos.',
                               'people': 'Sólo un socio o el gerente general administra a las personas.', 'report': 'El resumen es para socios y gerencia.',
                               'deliver': 'Sólo un socio, el gerente general o el arquitecto a cargo le presenta algo a otra empresa.', 'bill': 'Los pagos los ven un socio o el gerente general.'}.get(action, 'Tu rol no permite este cambio.'), 403)
        return fresh, project

    def invite(self, me, name, role):
        name = clean(name, 'el nombre de la persona')
        if (OFFICE, role) not in PERMISSIONS:
            raise OfficeError('Elige el rol de la persona.')
        with self.db(True) as db:
            me, _ = self._need(db, me, 'people')
            self._room(db, me)
            member = secrets.token_hex(8)
            company = db.execute('SELECT id FROM companies WHERE office=? AND kind=?', (me['office'], OFFICE)).fetchone()['id']
            db.execute('INSERT INTO members(id,office,company,name,role) VALUES(?,?,?,?,?)', (member, me['office'], company, name, role))
            self._log(db, me, 'member.invited', name=name, role=role)
            return self._invite(db, member)

    def _room(self, db, me):
        if db.execute('SELECT COUNT(*) FROM members WHERE office=? AND active=1', (me['office'],)).fetchone()[0] >= MAX_MEMBERS:
            raise OfficeError('La oficina llegó al máximo de personas.')

    def _invite(self, db, member):
        db.execute("DELETE FROM keys WHERE member=? AND kind='invite'", (member,))
        return self._key(db, member, 'invite', (datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)).isoformat(timespec='seconds'))

    def link(self, me, member):
        """A new link for somebody, or for another computer of mine."""
        with self.db(True) as db:
            other = self._member(db, member)
            if member != me['id']:
                me = self._need(db, me, 'people')[0]
            if not other or other['office'] != me['office'] or not other['active']:
                raise OfficeError('Esa persona no está en la oficina.', 404)
            # With a link the office could enter and approve in the client's name.
            if member != me['id'] and other['company_kind'] != OFFICE and other['joined_at']:
                raise OfficeError('Esta persona ya entró: el enlace para otro equipo lo crea ella misma. Si perdió su acceso, quítala e invítala de nuevo.', 409)
            self._log(db, me, 'member.link', name=other['name'], **self._outside(other))
            return self._invite(db, member)

    @staticmethod
    def _outside(other):
        return {} if other['company_kind'] == OFFICE else {'company': other['company_name']}

    def change_member(self, me, member, role=None, active=None):
        with self.db(True) as db:
            me, _ = self._need(db, me, 'people')
            other = self._member(db, member)
            if not other or other['office'] != me['office'] or not other['active']:
                raise OfficeError('Esa persona no está en la oficina.', 404)
            if role is not None and ((OFFICE, role) not in PERMISSIONS or other['company_kind'] != OFFICE):
                raise OfficeError('Elige el rol de la persona.')
            leaves = active is False or role is not None and 'people' not in PERMISSIONS[(OFFICE, role)]
            if leaves and self.may(other, 'people'):
                rest = [m for m in db.execute('SELECT id FROM members WHERE office=? AND active=1 AND joined_at IS NOT NULL AND id<>?', (me['office'], member)) if self.may(self._member(db, m['id']), 'people')]
                if not rest:
                    raise OfficeError('Debe quedar al menos un socio o gerente general con acceso.')
            if active is False:
                db.execute('UPDATE members SET active=0 WHERE id=?', (member,))
                db.execute('DELETE FROM keys WHERE member=?', (member,))
                db.execute('UPDATE projects SET lead=NULL WHERE lead=?', (member,))
                self._log(db, me, 'member.removed', name=other['name'], **self._outside(other))
            elif role is not None and role != other['role']:
                db.execute('UPDATE members SET role=? WHERE id=?', (role, member))
                self._log(db, me, 'member.role', name=other['name'], before=other['role'], after=role)

    # Projects.
    def _details(self, db, me, raw, current=None):
        """Only the fields that were sent, checked."""
        found = {}
        if 'name' in raw or current is None:
            found['name'] = clean(raw.get('name'), 'el nombre del proyecto')
        if 'stage' in raw or current is None:
            found['stage'] = raw.get('stage', STAGES[0])
            if found['stage'] not in STAGES:
                raise OfficeError('Elige la etapa del proyecto.')
        if 'lead' in raw or current is None:
            found['lead'] = raw.get('lead') or None
            if found['lead']:
                lead = self._member(db, found['lead'])
                if not lead or lead['office'] != me['office'] or not lead['active'] or not self.may(lead, 'propose'):
                    raise OfficeError('El proyecto debe quedar a cargo de un socio o arquitecto de la oficina.')
        if 'due_title' in raw or current is None:
            found['due_title'] = clean(raw.get('due_title', ''), 'la próxima entrega', required=False)
        if 'due_date' in raw or current is None:
            found['due_date'] = clean_date(raw.get('due_date'))
        if 'archived' in raw:
            found['archived'] = int(raw['archived'] is True)
        return found

    def create_project(self, me, raw):
        with self.db(True) as db:
            me, _ = self._need(db, me, 'manage')
            return self._create(db, me, raw)

    def _create(self, db, me, raw):
        if db.execute('SELECT COUNT(*) FROM projects WHERE office=? AND archived=0', (me['office'],)).fetchone()[0] >= MAX_PROJECTS:
            raise OfficeError('La oficina llegó al máximo de proyectos abiertos. Archiva los terminados.')
        found = self._details(db, me, raw)
        project = secrets.token_hex(8)
        db.execute('INSERT INTO projects(id,office,name,stage,lead,due_title,due_date,created_at) VALUES(?,?,?,?,?,?,?,?)',
                   (project, me['office'], found['name'], found['stage'], found['lead'], found['due_title'], found['due_date'], now()))
        self._log(db, me, 'project.created', project, **self._told(db, found))
        return project

    def _told(self, db, found):
        told = {k: v for k, v in found.items() if k != 'lead'}
        if 'lead' in found:
            told['lead'] = self._member(db, found['lead'])['name'] if found['lead'] else ''
        return told

    def change_project(self, me, project, raw):
        with self.db(True) as db:
            me, current = self._need(db, me, 'manage', project)
            found = {k: v for k, v in self._details(db, me, raw, current).items() if current[k] != v}
            if found:
                before = self._told(db, {k: current[k] for k in found})
                db.execute(f"UPDATE projects SET {','.join(k + '=?' for k in found)} WHERE id=?", (*found.values(), project))
                self._log(db, me, 'project.changed', project, before=before, after=self._told(db, found))

    # Models.
    def _store(self, db, office, blob):
        sha = hashlib.sha256(blob).hexdigest()
        db.execute('INSERT OR IGNORE INTO models VALUES(?,?,?)', (office, sha, zlib.compress(blob, 6)))
        return sha

    def _load(self, db, office, sha):
        blob = zlib.decompress(db.execute('SELECT data FROM models WHERE office=? AND sha=?', (office, sha)).fetchone()['data'])
        if hashlib.sha256(blob).hexdigest() != sha:
            raise OfficeError('Una versión guardada está dañada. Recupera la copia de seguridad.', 503)
        return blob

    def _version(self, db, project, number):
        row = db.execute('SELECT * FROM versions WHERE project=? AND number=?', (project, number)).fetchone()
        if not row:
            raise OfficeError('Esa versión no existe.', 404)
        return row

    def version_file(self, me, project, number):
        with self.db(True) as db:
            me, row = self._need(db, me, 'download', project)
            version = self._version(db, project, number)
            self._log(db, me, 'version.received', project, version=number)
            return row['name'], self._load(db, me['office'], version['sha'])

    def _proposal(self, db, me, proposal, action='view'):
        row = db.execute('SELECT * FROM proposals WHERE id=?', (proposal,)).fetchone()
        if not row:
            raise OfficeError('Esa propuesta no existe.', 404)
        me, project = self._need(db, me, action, row['project'])
        return me, project, row

    def proposal_file(self, me, proposal):
        with self.db() as db:
            me, project, row = self._proposal(db, me, proposal, 'download')
            return project['name'], self._load(db, me['office'], row['sha'])

    def propose(self, me, project, base, title, reason, blob, asked_by='', cost=None, delay=None):
        title, reason = clean(title, 'qué cambiaste'), clean(reason, 'por qué lo cambiaste', 400)
        asked_by, cost, delay = clean(asked_by, 'quién pidió el cambio', required=False), clean_amount(cost, 'El costo', 10**12), clean_amount(delay, 'El plazo', 3650)
        if not blob or len(blob) > MAX_MODEL:
            raise OfficeError('El IFC debe pesar entre 1 byte y 16 MB.', 413 if blob else 422)
        with self.db() as db:
            _, row = self._need(db, me, 'propose', project)
            if row['archived']:
                raise OfficeError('El proyecto está archivado.', 409)
            if type(base) is not int or base < 0 or base > row['version'] or not base and row['version']:
                raise OfficeError('Elige la versión desde la que trabajaste.')
            before = self._load(db, me['office'], self._version(db, project, base)['sha']) if base else None
        if before is None:
            elements, changes = model_versions.check(blob), None
        else:
            changes = model_versions.compare(before, blob)
            elements = changes['elements']
            if not changes['touched']:
                raise OfficeError(f'El archivo es igual a la versión {base}. Revisa que hayas exportado tus cambios.')
        touched = changes.pop('touched') if changes else []
        with self.db(True) as db:
            me, row = self._need(db, me, 'propose', project)
            if not base and row['version']:
                raise OfficeError('El proyecto ya recibió su primer modelo. Parte de la versión vigente.', 409)
            if db.execute("SELECT COUNT(*) FROM proposals WHERE project=? AND status='open'", (project,)).fetchone()[0] >= MAX_OPEN:
                raise OfficeError('El proyecto tiene demasiadas propuestas abiertas.')
            number = db.execute('SELECT COUNT(*) FROM proposals WHERE project=?', (project,)).fetchone()[0] + 1
            proposal = secrets.token_hex(8)
            db.execute('INSERT INTO proposals(id,project,number,base,sha,author,title,reason,status,changes,touched,created_at,asked_by,cost,delay) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (proposal, project, number, base, self._store(db, me['office'], blob), me['id'], title, reason, 'open', json.dumps(changes, ensure_ascii=False) if changes else None, json.dumps(touched), now(), asked_by, cost, delay))
            self._log(db, me, 'proposal.created', project, number=number, title=title, reason=reason, base=base, elements=elements, counts=changes['counts'] if changes else None, asked_by=asked_by, cost=cost, delay=delay)
        return proposal

    def _three(self, db, me, project, row):
        """The common version, the proposal and the current version."""
        load = lambda sha: self._load(db, me['office'], sha)
        return load(self._version(db, project['id'], row['base'])['sha']), load(row['sha']), load(self._version(db, project['id'], project['version'])['sha'])

    def preview(self, me, proposal, choices=None):
        """What approving would do now. Nothing is saved."""
        with self.db() as db:
            me, project, row = self._proposal(db, me, proposal)
            if row['status'] != 'open':
                raise OfficeError('La propuesta ya se resolvió.', 409)
            if row['base'] == project['version']:
                return {'version': project['version'], 'state': 'direct', 'conflicts': []}
            if not row['base']:
                return {'version': project['version'], 'state': 'blocked', 'conflicts': [], 'reason': 'El proyecto ya recibió su primer modelo. Parte de la versión vigente.'}
            models = self._three(db, me, project, row)
        try:
            found = model_versions.merge(*models, choices=choices)
        except model_versions.ModelError as exc:
            return {'version': project['version'], 'state': 'blocked', 'conflicts': [], 'reason': str(exc)}
        return {'version': project['version'], 'state': 'conflict' if found['conflicts'] else 'joined', 'conflicts': found['conflicts']}

    def updated_file(self, me, proposal):
        """The proposal on top of the current version, to keep working on it."""
        with self.db() as db:
            me, project, row = self._proposal(db, me, proposal, 'download')
            if row['base'] == project['version'] or not row['base']:
                return project['name'], self._load(db, me['office'], row['sha'])
            models = self._three(db, me, project, row)
        found = model_versions.merge(*models, write=True)
        if found['pending']:
            raise OfficeError('La propuesta choca con la versión vigente. Quien aprueba debe elegir primero.', 409)
        return project['name'], found['ifc'].encode()

    def approve(self, me, proposal, version, choices, note):
        note = clean(note or '', 'la nota', 400, required=False)
        if not isinstance(choices, dict) or any(v not in ('proposal', 'current') for v in choices.values()):
            raise OfficeError('Las decisiones sobre los elementos en conflicto no son válidas.')
        moved = lambda: OfficeError('Mientras revisabas se aprobó otra versión. Vuelve a revisar la propuesta.', 409)
        with self.db() as db:
            me, project, row = self._proposal(db, me, proposal, 'approve')
            if row['status'] != 'open':
                raise OfficeError('La propuesta ya se resolvió.', 409)
            if project['version'] != version:
                raise moved()
            direct = row['base'] == version
            if not direct and not row['base']:
                raise OfficeError('El proyecto ya recibió su primer modelo. Parte de la versión vigente.', 409)
            models = None if direct else self._three(db, me, project, row)
        settled = []
        if direct:
            changes = json.loads(row['changes']) if row['changes'] else None
        else:
            found = model_versions.merge(*models, choices=choices, write=True)
            if found['pending']:
                raise OfficeError('Falta elegir en los elementos que ambos cambiaron.', 409, conflicts=found['conflicts'])
            changes, blob = found['compare'], found['ifc'].encode()
            changes.pop('touched')
            settled = [{'kind': c['kind'], 'name': c['name'], 'storey': c['storey'], 'choice': c['choice']} for c in found['conflicts']]
        with self.db(True) as db:
            me, project, row = self._proposal(db, me, proposal, 'approve')
            if row['status'] != 'open' or project['version'] != version:
                raise moved()
            sha = row['sha'] if direct else self._store(db, me['office'], blob)
            number = version + 1
            db.execute('INSERT INTO versions(project,number,sha,author,approver,proposal,title,changes,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                       (project['id'], number, sha, row['author'], me['id'], proposal, row['title'], json.dumps(changes, ensure_ascii=False) if changes else None, now()))
            db.execute('UPDATE projects SET version=? WHERE id=?', (number, project['id']))
            db.execute("UPDATE proposals SET status='approved', decided_at=?, decider=?, note=?, version=? WHERE id=?", (now(), me['id'], note, number, proposal))
            self._log(db, me, 'proposal.approved', project['id'], number=row['number'], title=row['title'], reason=row['reason'], asked_by=row['asked_by'], cost=row['cost'], delay=row['delay'], author=self._member(db, row['author'])['name'], own=row['author'] == me['id'],
                      base=row['base'], version=number, joined=not direct, settled=settled, unanswered=db.execute("SELECT COUNT(*) FROM observations WHERE proposal=? AND status='open'", (proposal,)).fetchone()[0], note=note, sha256=sha, counts=changes['counts'] if changes else None)
        return number

    def close(self, me, proposal, note, withdraw=False):
        note = clean(note or '', 'el motivo', 400, required=not withdraw)
        with self.db(True) as db:
            me, project, row = self._proposal(db, me, proposal, 'view' if withdraw else 'approve')
            if withdraw and row['author'] != me['id']:
                raise OfficeError('Sólo quien la propuso puede retirarla.', 403)
            if row['status'] != 'open':
                raise OfficeError('La propuesta ya se resolvió.', 409)
            status = 'withdrawn' if withdraw else 'rejected'
            db.execute('UPDATE proposals SET status=?, decided_at=?, decider=?, note=? WHERE id=?', (status, now(), me['id'], note, proposal))
            self._log(db, me, f'proposal.{status}', project['id'], number=row['number'], title=row['title'], author=self._member(db, row['author'])['name'], note=note)

    def restore(self, me, project, number, version, note):
        """An earlier version becomes the current one, as a new version."""
        note = clean(note, 'el motivo', 400)
        with self.db() as db:
            me, row = self._need(db, me, 'approve', project)
            if row['version'] != version or number == version:
                raise OfficeError('La versión vigente cambió. Vuelve a revisarla.', 409)
            source, current = self._version(db, project, number), self._version(db, project, version)
            if source['sha'] == current['sha']:
                raise OfficeError('Esa versión es igual a la vigente.')
            models = [self._load(db, me['office'], x['sha']) for x in (current, source)]
        changes = model_versions.compare(*models)
        changes.pop('touched')
        with self.db(True) as db:
            me, row = self._need(db, me, 'approve', project)
            if row['version'] != version:
                raise OfficeError('La versión vigente cambió. Vuelve a revisarla.', 409)
            title = f'Vuelta a la versión {number}'
            db.execute('INSERT INTO versions(project,number,sha,author,approver,title,changes,sheets,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                       (project, version + 1, source['sha'], me['id'], me['id'], title, json.dumps(changes, ensure_ascii=False), source['sheets'], now()))
            db.execute('UPDATE projects SET version=? WHERE id=?', (version + 1, project))
            self._log(db, me, 'version.restored', project, version=version + 1, source=number, note=note, sha256=source['sha'], counts=changes['counts'])
        return version + 1

    def compare(self, me, project, before, after):
        with self.db() as db:
            me, _ = self._need(db, me, 'view', project)
            rows = [self._version(db, project, n) for n in (before, after)]
            models = [self._load(db, me['office'], r['sha']) for r in rows]
        found = model_versions.compare(*models)
        found.pop('touched')
        return {**found, 'sheets': sheet_changes(*(json.loads(r['sheets']) if r['sheets'] else None for r in rows))}

    def plan(self, me, project, before, after):
        """The difference between two versions, drawn."""
        with self.db() as db:
            me, _ = self._need(db, me, 'view', project)
            pair = [self._version(db, project, n)['sha'] for n in (before, after)]
        return self._drawn_change(me['office'], *pair)

    def proposal_plan(self, me, proposal):
        """What a proposal changes in the version it started from, drawn."""
        with self.db() as db:
            me, project, row = self._proposal(db, me, proposal)
            if not row['base']:
                raise OfficeError('El primer modelo no tiene con qué compararse.', 409)
            pair = self._version(db, project['id'], row['base'])['sha'], row['sha']
        return self._drawn_change(me['office'], *pair)

    def _drawn_change(self, office, before, after):
        key = (office, before, after)
        if key not in self.plans:
            with self.db() as db:
                models = [self._load(db, office, sha) for sha in (before, after)]
            found = model_versions.plan(*models)
            while len(self.plans) >= MAX_PLANS:  # the oldest drawing goes first
                self.plans.pop(next(iter(self.plans)), None)
            self.plans[key] = found
        return self.plans[key]

    # Observations: a question with somebody in charge and a deadline.
    def observe(self, me, project, raw):
        text = clean(raw.get('text'), 'la observación', 1000)
        days = raw.get('days', ANSWER_DAYS)
        if type(days) is not int or not 1 <= days <= 90:
            raise OfficeError('El plazo debe ser de 1 a 90 días.')
        with self.db(True) as db:
            me, row = self._need(db, me, 'comment', project)
            proposal = version = None
            if raw.get('proposal') is not None:
                proposal = db.execute('SELECT * FROM proposals WHERE id=? AND project=?', (raw['proposal'] if isinstance(raw['proposal'], str) else '', project)).fetchone()
                if not proposal:
                    raise OfficeError('Esa propuesta no existe.', 404)
            elif row['version']:
                version = row['version']
            owner = raw.get('owner') or (proposal['author'] if proposal else row['lead'])
            other = self._member(db, owner) if isinstance(owner, str) else None
            if not other or other['office'] != me['office'] or not other['active'] or other['company_kind'] != OFFICE:
                raise OfficeError('Elige quién debe responder.')
            return self._observe(db, me, project, other, text, days, proposal, version)

    def _observe(self, db, me, project, owner, text, days, proposal=None, version=None, client=False, builder=False, engineer=False):
        number = db.execute('SELECT COUNT(*) FROM observations WHERE project=?', (project,)).fetchone()[0] + 1
        due = (today() + timedelta(days=days)).isoformat()
        found = secrets.token_hex(8)
        db.execute("INSERT INTO observations(id,project,number,proposal,version,author,owner,text,days,due,status,created_at,client,builder,engineer) VALUES(?,?,?,?,?,?,?,?,?,?,'open',?,?,?,?)",
                   (found, project, number, proposal['id'] if proposal else None, version, me['id'], owner['id'], text, days, due, now(), int(client), int(builder), int(engineer)))
        self._log(db, me, 'observation.created', project, number=number, text=text, owner=owner['name'], days=days, due=due, title=proposal['title'] if proposal else '', version=version, **party({'client': client, 'builder': builder, 'engineer': engineer}))
        return found

    def reply(self, me, observation, kind, text):
        """kind: 'reply' from anyone, and it answers when it comes from whoever is in charge;
        'again' asks for another answer with a new deadline; 'close' ends it."""
        kind, text = self._reply_input(kind, text)
        self.expire()
        with self.db(True) as db:
            row = db.execute('SELECT * FROM observations WHERE id=?', (observation,)).fetchone()
            if not row:
                raise OfficeError('Esa observación no existe.', 404)
            me, project = self._need(db, me, 'comment', row['project'])
            # Nobody closes a question of another company.
            self._reply(db, me, project, row, kind, text, self.may(me, 'approve', project) and self._member(db, row['author'])['company'] == me['company'])

    @staticmethod
    def _reply_input(kind, text):
        if kind not in ('reply', 'again', 'close'):
            raise OfficeError('La respuesta no es válida.')
        return kind, clean(text or '', 'la respuesta' if kind == 'reply' else 'el motivo', 1000, required=kind != 'close')

    def _reply(self, db, me, project, row, kind, text, judge):
        if row['status'] == 'closed':
            raise OfficeError('La observación ya está cerrada.', 409)
        owner = self._member(db, row['owner'])
        told = {'number': row['number'], 'owner': owner['name'], 'text': text, **party(row)}
        if kind == 'reply':
            # Between companies, whoever answers does it for theirs.
            answers = row['status'] == 'open' and (me['id'] == row['owner'] or bool(party(row)) and me['company'] == owner['company'])
            late = (today() - date.fromisoformat(row['due'])).days
            if answers:
                db.execute("UPDATE observations SET status='answered' WHERE id=?", (row['id'],))
            action, extra = ('observation.answered', {'days_late': max(0, late)}) if answers else ('observation.comment', {})
        else:
            if me['id'] != row['author'] and not judge:
                raise OfficeError('Sólo quien observó o quien aprueba puede hacerlo.', 403)
            if kind == 'again':
                if row['status'] != 'answered':
                    raise OfficeError('La observación todavía espera su primera respuesta.', 409)
                due = (today() + timedelta(days=row['days'])).isoformat()
                db.execute("UPDATE observations SET status='open', expired=0, due=? WHERE id=?", (due, row['id']))
                action, extra = 'observation.again', {'due': due}
            else:
                db.execute("UPDATE observations SET status='closed' WHERE id=?", (row['id'],))
                action, extra = 'observation.closed', {'answered': row['status'] == 'answered'}
        db.execute('INSERT INTO replies(observation,author,kind,text,days_late,at) VALUES(?,?,?,?,?,?)', (row['id'], me['id'], action.split('.')[1], text, extra.get('days_late', 0), now()))
        self._log(db, me, action, project['id'], **told, **extra)

    def expire(self):
        """Write down, once, every observation whose deadline passed with no answer."""
        query = "SELECT o.*, p.office FROM observations o JOIN projects p ON p.id=o.project WHERE o.status='open' AND o.expired=0 AND o.due<? ORDER BY o.due, o.rowid"
        day = today().isoformat()
        with self.db() as db:
            if not db.execute(query + ' LIMIT 1', (day,)).fetchone():
                return
        with self.db(True) as db:
            for row in db.execute(query, (day,)).fetchall():
                db.execute('UPDATE observations SET expired=1 WHERE id=?', (row['id'],))
                self._log(db, {'office': row['office'], 'id': None, 'name': brand.NAME, 'role': 'registro automático', 'company_name': ''}, 'observation.expired', row['project'],
                          number=row['number'], text=row['text'], owner=self._member(db, row['owner'])['name'], author=self._member(db, row['author'])['name'], due=row['due'], days=row['days'], **party(row))

    def _observations(self, db, project, names, only_open=False, client=False, builder=False, engineer=False):
        day, found = today(), []
        titles = {p['id']: p for p in db.execute('SELECT id,number,title FROM proposals WHERE project=?', (project,))}
        sides = {m['id']: m['kind'] for m in db.execute('SELECT m.id, c.kind FROM members m JOIN companies c ON c.id=m.company JOIN projects p ON p.office=m.office WHERE p.id=?', (project,))}
        for o in db.execute("SELECT * FROM observations WHERE project=? AND (status='open' OR ?=0) AND client>=? AND builder>=? AND engineer>=? ORDER BY status='closed', status<>'open', due, number", (project, int(only_open), int(client), int(builder), int(engineer))):
            about = titles.get(o['proposal'])
            found.append({'id': o['id'], 'number': o['number'], 'proposal': o['proposal'], 'proposal_title': about['title'] if about else '', 'version': o['version'], 'author': names[o['author']], 'author_id': o['author'],
                          'owner': names[o['owner']], 'owner_id': o['owner'], 'text': o['text'], 'days': o['days'], 'due': o['due'], 'days_late': (day - date.fromisoformat(o['due'])).days, 'status': o['status'], 'client': bool(o['client']), 'builder': bool(o['builder']), 'engineer': bool(o['engineer']), 'by': sides[o['author']], 'owes': sides[o['owner']],
                          'created_at': o['created_at'], **({} if only_open else {'replies': [{'author': names[x['author']], 'kind': x['kind'], 'text': x['text'], 'days_late': x['days_late'], 'at': x['at']} for x in db.execute('SELECT * FROM replies WHERE observation=? ORDER BY id', (o['id'],))]})})
        return found

    # Sheets that a change affects, drawn in the background.
    def undrawn(self):
        """Next model whose sheets are missing: (office, sha, where it is used)."""
        with self.db() as db:
            # What waits for a decision first, and with it the version it starts from.
            row = db.execute("""SELECT p.sha, j.office, p.status<>'open' AS later FROM proposals p JOIN projects j ON j.id=p.project WHERE p.sheets IS NULL
              UNION ALL SELECT v.sha, j.office, v.number<>j.version AND NOT EXISTS(SELECT 1 FROM proposals p WHERE p.project=v.project AND p.status='open' AND p.base=v.number)
                FROM versions v JOIN projects j ON j.id=v.project WHERE v.sheets IS NULL ORDER BY later LIMIT 1""").fetchone()
            return (row['office'], row['sha'], self._load(db, row['office'], row['sha'])) if row else None

    def drawn(self, office, sha, sheets):
        text = json.dumps(sheets, ensure_ascii=False)
        with self.db(True) as db:
            for table in ('proposals', 'versions'):
                db.execute(f'UPDATE {table} SET sheets=? WHERE sha=? AND project IN (SELECT id FROM projects WHERE office=?)', (text, sha, office))
            db.execute('UPDATE offices SET rev=rev+1 WHERE id=?', (office,))

    # What each person sees.
    def rev(self, me):
        self.expire()
        with self.db() as db:
            return db.execute('SELECT rev FROM offices WHERE id=?', (me['office'],)).fetchone()['rev']

    def state(self, me):
        self.expire()
        with self.db() as db:
            office = db.execute('SELECT * FROM offices WHERE id=?', (me['office'],)).fetchone()
            fresh = self._member(db, me['id'])
            names = {m['id']: m['name'] for m in db.execute('SELECT id,name FROM members WHERE office=?', (me['office'],))}
            pending = {m['member'] for m in db.execute("SELECT member FROM keys WHERE kind='invite' AND expires_at>=?", (now(),))}
            day = today()
            projects = []
            for p in db.execute('SELECT * FROM projects WHERE office=? ORDER BY archived, name COLLATE NOCASE', (me['office'],)):
                if not self.may(fresh, 'view', p):
                    continue
                waiting = db.execute("SELECT id,number,title,author,created_at FROM proposals WHERE project=? AND status='open' ORDER BY created_at, rowid", (p['id'],)).fetchall()
                last = db.execute('SELECT at, who, action FROM events WHERE project=? ORDER BY seq DESC LIMIT 1', (p['id'],)).fetchone()
                approved = db.execute('SELECT created_at, title, approver FROM versions WHERE project=? AND number=?', (p['id'], p['version'])).fetchone()
                late = (day - date.fromisoformat(p['due_date'])).days if p['due_date'] else None
                sums = db.execute("SELECT COUNT(*) AS n, COUNT(cost) AS priced, SUM(cost) AS cost, SUM(delay) AS delay FROM proposals WHERE project=? AND status='approved' AND base>0", (p['id'],)).fetchone()
                projects.append({'approved': {'changes': sums['n'], 'priced': sums['priced'], 'cost': sums['cost'] or 0, 'delay': sums['delay'] or 0}, 'id': p['id'], 'name': p['name'], 'stage': p['stage'], 'lead': p['lead'], 'lead_name': names.get(p['lead'], ''), 'due_title': p['due_title'], 'due_date': p['due_date'],
                                 'days_late': late, 'archived': bool(p['archived']), 'version': p['version'], 'version_at': approved['created_at'] if approved else None, 'version_title': approved['title'] if approved else '',
                                 'waiting': [{**{k: w[k] for k in ('id', 'number', 'title', 'created_at')}, 'author': names[w['author']]} for w in waiting], 'last': dict(last) if last else None, 'observations': self._observations(db, p['id'], names, True),
                                 'can': sorted(a for a in ('manage', 'approve', 'propose', 'download', 'comment', 'deliver', 'documents') if self.may(fresh, a, p))})
            return {'rev': office['rev'], 'office': office['name'], 'today': day.isoformat(), 'stages': STAGES,
                    'me': {'id': fresh['id'], 'name': fresh['name'], 'role': fresh['role'], 'can': sorted(PERMISSIONS.get((fresh['company_kind'], fresh['role']), ()))},
                    'members': [{'id': m['id'], 'name': m['name'], 'role': m['role'], 'joined': bool(m['joined_at']), 'invited': m['id'] in pending}
                                for m in db.execute('SELECT m.* FROM members m JOIN companies c ON c.id=m.company WHERE m.office=? AND m.active=1 AND c.kind=? ORDER BY m.name COLLATE NOCASE', (me['office'], OFFICE))],
                    'projects': projects}

    def project(self, me, project):
        with self.db() as db:
            me, row = self._need(db, me, 'view', project)
            # People who left still sign what they did.
            names = {m['id']: m['name'] for m in db.execute('SELECT id,name FROM members WHERE office=?', (me['office'],))}
            parse = lambda text: json.loads(text) if text else None
            told = {p['id']: p for p in db.execute('SELECT id, reason, asked_by, cost, delay, base FROM proposals WHERE project=?', (project,))}
            drawn = {v['number']: parse(v['sheets']) for v in db.execute('SELECT number, sheets FROM versions WHERE project=?', (project,))}
            versions = [{'number': v['number'], 'title': v['title'], 'author': names[v['author']], 'approver': names[v['approver']], 'created_at': v['created_at'], 'changes': parse(v['changes']), **declared(told.get(v['proposal'])),
                         'sheets': sheet_changes(drawn.get(v['number'] - 1), drawn[v['number']]), 'sha256': v['sha'],
                         'received': [r['who'] for r in db.execute("SELECT DISTINCT who FROM events WHERE project=? AND action='version.received' AND json_extract(data,'$.version')=? AND member<>?", (project, v['number'], v['author']))]}
                        for v in db.execute('SELECT * FROM versions WHERE project=? ORDER BY number DESC', (project,))]
            rows = db.execute("SELECT * FROM proposals WHERE project=? ORDER BY status<>'open', created_at DESC, rowid DESC LIMIT 200", (project,)).fetchall()
            touched = {r['id']: set(json.loads(r['touched'])) for r in rows if r['status'] == 'open'}
            proposals = []
            for r in rows:
                shared = [{'number': o['number'], 'author': names[o['author']], 'elements': len(touched[r['id']] & touched[o['id']])} for o in rows if r['id'] in touched and o['id'] in touched and o['id'] != r['id'] and touched[r['id']] & touched[o['id']]]
                proposals.append({'id': r['id'], 'number': r['number'], 'base': r['base'], 'author': names[r['author']], 'mine': r['author'] == me['id'], 'title': r['title'], 'status': r['status'], **declared(r),
                                  'changes': parse(r['changes']), 'created_at': r['created_at'], 'decided_at': r['decided_at'], 'decider': names.get(r['decider'], ''), 'note': r['note'], 'version': r['version'],
                                  'sheets': sheet_changes(drawn.get(r['base']), parse(r['sheets'])) if r['base'] else None, 'overlaps': shared})
            return {'id': project, 'version': row['version'], 'versions': versions, 'proposals': proposals, 'observations': self._observations(db, project, names)}

    def history(self, me, project=None, before=None, limit=100, since=None):
        self.expire()
        with self.db() as db:
            me, _ = self._need(db, me, 'view', project)
            names = {p['id']: p['name'] for p in db.execute('SELECT * FROM projects WHERE office=?', (me['office'],)) if self.may(me, 'view', p)}
            # Fees are not for every architect of the office.
            hidden = () if self.may(me, 'bill') else ('client.plan', 'client.paper', 'client.payment')
            intact, previous, found = True, '', []
            for e in db.execute('SELECT * FROM events WHERE office=? ORDER BY seq', (me['office'],)):
                intact = intact and e['previous'] == previous and entry_hash(e) == e['hash']
                previous = e['hash']
                if (project is None or e['project'] == project) and (e['project'] is None or e['project'] in names) and not e['action'].startswith(hidden) and (before is None or e['seq'] < before) and (since is None or e['at'] >= since):
                    found.append({'seq': e['seq'], 'at': e['at'], 'who': e['who'], 'role': e['role'], 'company': e['company'], 'action': e['action'], 'data': json.loads(e['data']), 'project_id': e['project'], 'project': names.get(e['project'], '')})
            found.reverse()
            for e in found[:limit]:
                e['text'] = tell(e)
            return {'intact': intact, 'events': found[:limit], 'more': len(found) > limit}

    def report(self, me, days):
        """State of every project and what happened in the last days."""
        if days not in (7, 30, 90):
            raise OfficeError('El período debe ser de 7, 30 o 90 días.')
        with self.db() as db:
            self._need(db, me, 'report')
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec='seconds')
        state, history = self.state(me), self.history(me, limit=10**9, since=since)
        open_projects = [p for p in state['projects'] if not p['archived']]
        at = datetime.now(timezone.utc)
        waiting = sorted(({**w, 'project': p['name'], 'project_id': p['id'], 'lead': p['lead_name'], 'days': (at - datetime.fromisoformat(w['created_at'])).days} for p in open_projects for w in p['waiting']), key=lambda w: w['created_at'])
        unanswered = sorted(({**o, 'project': p['name'], 'project_id': p['id']} for p in open_projects for o in p['observations']), key=lambda o: o['due'])
        with self.db() as db:
            times = [(datetime.fromisoformat(r['decided_at']) - datetime.fromisoformat(r['created_at'])).total_seconds() / 3600 for r in db.execute(
                "SELECT r.* FROM proposals r JOIN projects p ON p.id=r.project WHERE p.office=? AND r.status IN ('approved','rejected') AND r.decided_at>=?", (me['office'], since))]
        count = lambda *actions: sum(e['action'] in actions for e in history['events'])
        for p in open_projects:
            p['approved'] = sum(e['action'] in ('proposal.approved', 'version.restored') and e['project_id'] == p['id'] for e in history['events'])
        return {'office': state['office'], 'days': days, 'today': state['today'], 'projects': open_projects, 'waiting': waiting, 'unanswered': unanswered, 'expired': count('observation.expired'), 'late': [p['id'] for p in open_projects if (p['days_late'] or 0) > 0],
                'approved': count('proposal.approved', 'version.restored'), 'rejected': count('proposal.rejected'), 'proposed': count('proposal.created'),
                'decision_hours': round(sum(times) / len(times), 1) if times else None, 'intact': history['intact'], 'events': history['events']}


def sheet_changes(before, after):
    """Sheets that differ between two drawn versions; None while they are being drawn.
    A set that could not be drawn in one of them is `unknown`: none of its sheets counts as added, gone or equal."""
    if before is None or after is None:
        return None
    if 'error' in before or 'error' in after:
        return {'error': before.get('error') or after['error']}
    lost = {**(before.get('failed') or {}), **(after.get('failed') or {})}
    old, new = ({s['code']: s for s in x['sheets'] if s.get('part') not in lost} for x in (before, after))
    row = lambda s: {'code': s['code'], 'title': s['title']}
    return {'changed': [row(s) for k, s in new.items() if k in old and old[k]['sha'] != s['sha']], 'added': [row(s) for k, s in new.items() if k not in old],
            'gone': [row(s) for k, s in old.items() if k not in new], 'same': sum(k in old and old[k]['sha'] == s['sha'] for k, s in new.items()),
            'unknown': [{'part': part, 'reason': reason} for part, reason in lost.items()]}
