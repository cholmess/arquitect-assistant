"""The document list of each shared project: what has to be delivered, its evidence and who reviewed it.

It is the same record that the browser portfolio keeps, so a project that
somebody had only in their browser can move to the office with its whole
history. The list only grows: a save must contain everything saved before, and
what it adds is signed by whoever saves. Files are never received, only their
names and fingerprints.
"""
import json
import sqlite3
import zlib

from app.core.server_workspace import WorkspaceInputError, canonical_json
from app.core.shared_office import Office, OfficeError, today
from app.core.workspace_extensions_v2 import V2_SCHEMA, assert_workspace_v2_forward_validated, validate_workspace_v2

MAX_DOCUMENTS = 4 * 1024 * 1024
TOLD = 12  # Changes of one save that the history names one by one.
SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(project TEXT PRIMARY KEY REFERENCES projects, office TEXT NOT NULL REFERENCES offices, origin TEXT NOT NULL, rev INTEGER NOT NULL, data BLOB NOT NULL,
  summary TEXT NOT NULL, origin_events INTEGER NOT NULL, origin_last TEXT NOT NULL, UNIQUE(office, origin));
CREATE TRIGGER IF NOT EXISTS documents_kept BEFORE DELETE ON documents BEGIN SELECT RAISE(ABORT, 'documents are kept'); END;
"""


def checked(body):
    """The only project of a list, once its whole history has been replayed."""
    try:
        if not isinstance(body, dict) or body.get('schema') != V2_SCHEMA or len(canonical_json(body)) > MAX_DOCUMENTS:
            raise WorkspaceInputError
        validate_workspace_v2(body)
    except (WorkspaceInputError, RecursionError):
        raise OfficeError('La lista de documentos no es válida o es demasiado grande. No se guardó nada.') from None
    if len(body['workspace']['projects']) != 1:
        raise OfficeError('La lista debe ser de un solo proyecto.')
    return body['workspace']['projects'][0]


def origin(dossier):
    return f"{dossier['project']['id']}|{dossier['project']['createdAt']}"


def extension(body):
    return body['extensions'][0]['events'] if body['extensions'] else []


def summary(dossier):
    """Same counts as the page: required documents, without those that do not apply."""
    needed = [i for i in dossier['items'] if i['archived'] is None and i['required'] and i['status'] != 'not_applicable']
    done = [i for i in needed if i['status'] in ('reviewed', 'submitted')]
    return {'required': len(needed), 'reviewed': len(done), 'received': sum(any(e['revision'] == i['revision'] for e in i['evidence']) for i in needed),
            'owner': dossier['project']['owner'], 'dues': sorted(i['dueDate'] for i in needed if i['dueDate'] and i not in done)}


def added(dossier, entries, journal):
    """What a save adds, for the history of the project."""
    titles = {i['id']: i['title'] for i in dossier['items']}
    found = []
    for e in entries:
        data = e['details']['data']
        row = {'what': e['type'], 'title': titles.get(e['itemId'], '')}
        if e['type'] == 'status_changed':
            row.update(what=data['action'], note=e['details']['summary'])
        elif e['type'] == 'evidence_attached':
            row['file'] = data['evidence']['name']
        elif e['type'] == 'discipline_added':
            row['count'] = len(data['items'])
        found.append(row)
    for e in journal:
        row = {'what': 'milestones' if e['kind'].startswith('milestone') else 'dependencies'}
        if e['kind'] == 'milestone_add':
            row = {'what': 'milestone', 'title': e['payload']['name']}
        found.append(row)
    return {'changes': found[:TOLD], 'more': max(0, len(found) - TOLD)}


class DocumentOffice(Office):
    """An office whose projects also carry their list of documents."""

    def __init__(self, folder):
        super().__init__(folder)
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.executescript(SCHEMA)
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _body(row):
        return json.loads(zlib.decompress(row['data']))

    @staticmethod
    def _keep(db, me, project, body, dossier, rev):
        data, told = zlib.compress(canonical_json(body), 6), json.dumps(summary(dossier))
        if rev > 1:
            db.execute('UPDATE documents SET rev=?, data=?, summary=? WHERE project=?', (rev, data, told, project))
        else:
            db.execute('INSERT INTO documents VALUES(?,?,?,?,?,?,?,?)', (project, me['office'], origin(dossier), rev, data, told, len(dossier['history']) + len(extension(body)), dossier['history'][-1]['at']))

    def documents(self, me, project):
        with self.db() as db:
            self._need(db, me, 'view', project)
            row = db.execute('SELECT * FROM documents WHERE project=?', (project,)).fetchone()
            return {'rev': row['rev'], 'body': self._body(row)} if row else {'rev': 0, 'body': None}

    def save_documents(self, me, project, rev, body):
        """Start the list (rev 0) or add to the one whose revision was read."""
        dossier = checked(body)
        moved = lambda: OfficeError('Otra persona cambió los documentos mientras trabajabas. Ya ves lo último: revisa y repite tu cambio.', 409)
        with self.db(True) as db:
            me, row = self._need(db, me, 'documents', project)
            if row['archived']:
                raise OfficeError('El proyecto está archivado.', 409)
            saved = db.execute('SELECT * FROM documents WHERE project=?', (project,)).fetchone()
            if type(rev) is not int or rev != (saved['rev'] if saved else 0):
                raise moved()
            entries, journal = dossier['history'], extension(body)
            if saved:
                before = self._body(saved)
                try:
                    assert_workspace_v2_forward_validated(before, body)
                except WorkspaceInputError:
                    raise moved() from None
                entries, journal = entries[len(before['workspace']['projects'][0]['history']):], journal[len(extension(before)):]
                if not entries and not journal:
                    return rev
            if any(e['actor'] != me['name'] for e in (*entries, *journal)):
                raise OfficeError('Cada cambio debe quedar a tu nombre. Vuelve a abrir los documentos del proyecto.')
            if not saved and db.execute('SELECT 1 FROM documents WHERE office=? AND origin=?', (me['office'], origin(dossier))).fetchone():
                raise OfficeError('Esa lista de documentos ya está en otro proyecto de la oficina.', 409)
            self._keep(db, me, project, body, dossier, rev + 1)
            if saved:
                self._log(db, me, 'documents.changed', project, **added(dossier, entries, journal))
            else:
                self._log(db, me, 'documents.created', project, count=summary(dossier)['required'])
            return rev + 1

    def move_documents(self, me, body, project=None, name=None):
        """A project that was only in somebody's browser: a new shared project, or the list of one that has none."""
        dossier = checked(body)
        own = dossier['project']
        with self.db(True) as db:
            me, row = self._need(db, me, 'documents' if project else 'manage', project)
            known = db.execute('SELECT project FROM documents WHERE office=? AND origin=?', (me['office'], origin(dossier))).fetchone()
            if known:
                raise OfficeError('Este proyecto ya está en la oficina.', 409, project=known['project'])
            if project is None:
                project = self._create(db, me, {'name': own['name'][:80] if name is None else name, 'due_date': own['dueDate'] or None})
                if own['archivedAt']:
                    db.execute('UPDATE projects SET archived=1 WHERE id=?', (project,))
            elif row['archived']:
                raise OfficeError('El proyecto está archivado.', 409)
            elif db.execute('SELECT 1 FROM documents WHERE project=?', (project,)).fetchone():
                raise OfficeError('Ese proyecto ya tiene su lista de documentos.', 409)
            self._keep(db, me, project, body, dossier, 1)
            self._log(db, me, 'documents.moved', project, name=own['name'], entries=len(dossier['history']) + len(extension(body)), since=own['createdAt'][:10])
            return project

    def state(self, me):
        found = super().state(me)
        day = today().isoformat()
        with self.db() as db:
            kept = {d['project']: d for d in db.execute('SELECT project, origin, rev, summary, origin_events, origin_last FROM documents WHERE office=?', (me['office'],))}
        for p in found['projects']:
            row, p['documents'] = kept.get(p['id']), None
            if row:
                told = json.loads(row['summary'])
                p['documents'] = {'rev': row['rev'], 'required': told['required'], 'reviewed': told['reviewed'], 'received': told['received'], 'owner': told['owner'], 'overdue': sum(d < day for d in told['dues']),
                                  'origin': row['origin'], 'origin_events': row['origin_events'], 'origin_last': row['origin_last']}
        return found
