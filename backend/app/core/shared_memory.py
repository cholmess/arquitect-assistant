"""What each office decided about how it designs: typical plans, details and what it keeps correcting.

Nothing enters this memory by itself. When the same correction shows up in two
pieces of work the office is asked, and somebody says yes. Every row belongs to
one office and every query names it. It can be changed and erased; the history
keeps who did it.
"""
import json
import re
import secrets
import sqlite3

from app.core import site_plans, site_types
from app.core.shared_office import OFFICE, OfficeError, clean, now
from app.core.shared_review import ReviewOffice
from app.core.site_lot import flat

PLAN, DETAIL, LESSON = 'planta', 'detalle', 'correccion'
MAX_LESSONS, MAX_SEEN, MAX_READ = 40, 2000, 400
TIMES = 2  # Pieces of work with the same correction before asking.
WORK = re.compile(r'[A-Za-z0-9-]{8,40}\Z')
DULL = set('para como este esta estos estas desde hasta sobre entre falta faltan debe deben tiene tienen menos donde cada todo toda todos todas porque revisar revisa corregir otra otro otras otros'.split())

SCHEMA = """
CREATE TABLE IF NOT EXISTS memory(id TEXT PRIMARY KEY, office TEXT NOT NULL REFERENCES offices, kind TEXT NOT NULL CHECK(kind IN ('planta','detalle','correccion')), key TEXT NOT NULL, body TEXT NOT NULL,
  author TEXT NOT NULL REFERENCES members, at TEXT NOT NULL, UNIQUE(office, kind, key));
CREATE TABLE IF NOT EXISTS memory_seen(office TEXT NOT NULL REFERENCES offices, work TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, member TEXT NOT NULL REFERENCES members, at TEXT NOT NULL, PRIMARY KEY(office, work, key));
CREATE TABLE IF NOT EXISTS memory_declined(office TEXT NOT NULL REFERENCES offices, key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY(office, key, value));
"""


def text_of(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def checked(work):
    try:
        return work()
    except ValueError as exc:
        raise OfficeError(str(exc)) from None


def words(text):
    """What a correction is about, without endings: 'cotas' and 'cota' are the same word."""
    return {w.rstrip('s')[:5] for w in re.findall(r'[a-z]{4,}', flat(text)) if w not in DULL}


def alike(a, b):
    both = len(a & b)
    return both >= 2 and both / len(a | b) >= .5


def plan_name(plan):
    return plan['name'] or f"{'Casa' if plan['kind'] == 'casas' else 'Departamento'} de {site_types.NAMES[plan['bedrooms']]}"


def same_plan(a, b):
    return {k: v for k, v in a.items() if k != 'name'} == {k: v for k, v in b.items() if k != 'name'}


def shown(key, value):
    label, _, _, _, unit = site_types.DETAILS[key]
    return f"{label}, {f'{value:g}'.replace('.', ',')} {unit}"


class MemoryOffice(ReviewOffice):
    """An office that remembers how it designs."""

    def __init__(self, folder):
        super().__init__(folder)
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    @staticmethod
    def _kept(db, office, kind=None):
        return [{**dict(r), 'body': json.loads(r['body'])} for r in db.execute('SELECT m.*, p.name AS who FROM memory m JOIN members p ON p.id=m.author WHERE m.office=? AND (? IS NULL OR m.kind=?) ORDER BY m.at DESC, m.rowid DESC', (office, kind, kind))]

    def _typical(self, rows):
        out = []
        for r in rows:
            plan = {'id': r['id'], **r['body'], 'who': r['who'], 'at': r['at']}
            try:
                plan['view'] = site_types.drawing(site_types.dwelling(r['body']['bedrooms'], None, r['body']['kind'], {'plans': [r['body']]}))
            except ValueError as exc:  # kept by an older version with other limits
                plan['problem'] = str(exc)
            out.append(plan)
        return out

    def _suggestions(self, db, me, kept):
        """Corrections repeated in different pieces of work that nobody has decided about."""
        declined = {(r['key'], r['value']) for r in db.execute('SELECT key, value FROM memory_declined WHERE office=?', (me['office'],))}
        plans, details = [r['body'] for r in kept if r['kind'] == PLAN], {r['key']: r['body'] for r in kept if r['kind'] == DETAIL}
        out = []
        for r in db.execute("""SELECT s.key, s.value, COUNT(*) AS times, MAX(s.at) AS at, GROUP_CONCAT(DISTINCT p.name) AS who FROM memory_seen s JOIN members p ON p.id=s.member
                               WHERE s.office=? GROUP BY s.key, s.value HAVING COUNT(*)>=? ORDER BY times DESC, at DESC""", (me['office'], TIMES)):
            value = json.loads(r['value'])
            if (r['key'], r['value']) in declined:
                continue
            row = {'key': r['key'], 'value': value, 'times': r['times'], 'who': r['who'].split(',')}
            if r['key'] in site_types.DETAILS:
                if details.get(r['key'], site_types.DETAILS[r['key']][1]) != value:
                    out.append({**row, 'kind': DETAIL, 'text': shown(r['key'], value), 'before': details.get(r['key'], site_types.DETAILS[r['key']][1])})
            elif not any(same_plan(value, p) for p in plans):
                out.append({**row, 'kind': PLAN, 'text': plan_name(value), 'view': self._typical([{'id': '', 'body': value, 'who': '', 'at': ''}])[0].get('view')})
        return out + self._lessons(db, me, [words(r['body']) for r in kept if r['kind'] == LESSON] + [words(json.loads(v)) for k, v in declined if k == LESSON])

    def _lessons(self, db, me, known):
        """The same remark made by the office about different proposals or projects. Other companies' words stay out."""
        rows = db.execute("""SELECT text, project, place, who, at FROM (
            SELECT o.text, o.project, COALESCE(o.proposal, 'v' || o.version) AS place, m.name AS who, o.created_at AS at FROM observations o JOIN projects p ON p.id=o.project JOIN members m ON m.id=o.author JOIN companies c ON c.id=m.company
              WHERE p.office=? AND c.kind=? AND o.client=0 AND o.builder=0 AND o.engineer=0
            UNION ALL SELECT r.note, r.project, r.id, m.name, r.decided_at FROM proposals r JOIN projects p ON p.id=r.project JOIN members m ON m.id=r.decider WHERE p.office=? AND r.status='rejected' AND r.note<>'')
            ORDER BY at DESC LIMIT ?""", (me['office'], OFFICE, me['office'], MAX_READ)).fetchall()
        groups = []
        for r in rows:
            about = words(r['text'])
            group = next((g for g in groups if alike(g['about'], about)), None)
            if group:
                group['rows'].append(r)
            elif len(about) >= 2:
                groups.append({'about': about, 'rows': [r]})
        out = []
        for g in groups:
            places = {(r['project'], r['place']) for r in g['rows']}
            if len(places) >= TIMES and not any(alike(g['about'], k) for k in known):
                text = g['rows'][0]['text']
                out.append({'kind': LESSON, 'key': LESSON, 'value': text, 'text': text, 'times': len(places), 'who': sorted({r['who'] for r in g['rows']})})
        return out

    def memory(self, me):
        with self.db() as db:
            me, _ = self._need(db, me, 'view')
            kept = self._kept(db, me['office'])
            return {'office': me['office'], 'can': self.may(me, 'propose'), 'plans': self._typical([r for r in kept if r['kind'] == PLAN]),
                    'details': {r['key']: {'id': r['id'], 'value': r['body'], 'who': r['who'], 'at': r['at']} for r in kept if r['kind'] == DETAIL},
                    'lessons': [{'id': r['id'], 'text': r['body'], 'who': r['who'], 'at': r['at']} for r in kept if r['kind'] == LESSON],
                    'suggestions': self._suggestions(db, me, kept), 'catalog': site_types.catalog()}

    def remember(self, me, raw):
        """Keep something, or change what is kept: a detail by its key, a plan or a correction by its id."""
        kind, old = raw.get('kind'), raw.get('id')
        if kind == PLAN:
            plan = raw.get('plan')
            if not isinstance(plan, dict):
                raise OfficeError('Falta la planta.')
            if plan.get('drawing') is not None and raw.get('orient') is True:  # just read from a drawing
                drawing = checked(lambda: site_plans.oriented(plan['drawing'], 'casas' if plan.get('kind') == 'casas' else 'departamentos'))
                plan = {**plan, 'drawing': drawing, 'bedrooms': site_plans.resolve(drawing, 'casas' if plan.get('kind') == 'casas' else 'departamentos')['bedrooms']}
            body = checked(lambda: site_types.clean_plan(plan))
            body['name'] = clean(plan.get('name'), 'el nombre de la planta', 60)
            told = f'la planta «{body["name"]}»'
        elif kind == DETAIL:
            key = raw.get('key')
            if key not in site_types.DETAILS:
                raise OfficeError('Ese detalle no existe.')
            if raw.get('value') is None:
                raise OfficeError('Falta la medida.')
            body = checked(lambda: site_types.clean_details({key: raw['value']}))[key]
            told = shown(key, body)
        elif kind == LESSON:
            body = clean(raw.get('text'), 'la corrección', 1000)
            told = 'una corrección'  # its words can be erased; the history can't
        else:
            raise OfficeError('Elige qué recordar.')
        with self.db(True) as db:
            me, _ = self._need(db, me, 'propose')
            kept = self._kept(db, me['office'], kind)
            if kind == DETAIL:
                row = next((r for r in kept if r['key'] == key), None)
            else:
                row = next((r for r in kept if r['id'] == old), None)
                if old is not None and not row:
                    raise OfficeError('Otra persona ya borró esto de la memoria.', 404)
                if any(r is not row and (r['body']['name'].casefold() == body['name'].casefold() if kind == PLAN else r['body'] == body) for r in kept):
                    raise OfficeError('La oficina ya tiene una planta con ese nombre.' if kind == PLAN else 'La oficina ya recuerda esa corrección.', 409)
                if not row and len(kept) >= (site_types.MAX_PLANS if kind == PLAN else MAX_LESSONS):
                    raise OfficeError('La memoria está llena. Borra lo que ya no usan.')
            if row:
                if row['body'] != body:
                    db.execute('UPDATE memory SET body=?, author=?, at=? WHERE id=? AND office=?', (text_of(body), me['id'], now(), row['id'], me['office']))
                    self._log(db, me, 'memory.changed', what=told)
                return row['id']
            found = secrets.token_hex(8)
            db.execute('INSERT INTO memory VALUES(?,?,?,?,?,?,?)', (found, me['office'], kind, key if kind == DETAIL else found, text_of(body), me['id'], now()))
            self._log(db, me, 'memory.saved', what=told)
            return found

    def forget(self, me, item):
        with self.db(True) as db:
            me, _ = self._need(db, me, 'propose')
            row = next((r for r in self._kept(db, me['office']) if r['id'] == item), None)
            if not row:
                raise OfficeError('Eso ya no está en la memoria.', 404)
            db.execute('DELETE FROM memory WHERE id=? AND office=?', (item, me['office']))
            # What was seen goes too, or the same would be suggested at once.
            if row['kind'] == DETAIL:
                db.execute('DELETE FROM memory_seen WHERE office=? AND key=?', (me['office'], row['key']))
            elif row['kind'] == PLAN:
                for s in db.execute('SELECT work, key, value FROM memory_seen WHERE office=? AND key=?', (me['office'], f"plan:{row['body']['kind']}:{row['body']['bedrooms']}")).fetchall():
                    if same_plan(json.loads(s['value']), row['body']):
                        db.execute('DELETE FROM memory_seen WHERE office=? AND work=? AND key=?', (me['office'], s['work'], s['key']))
            else:
                db.execute('INSERT OR IGNORE INTO memory_declined VALUES(?,?,?)', (me['office'], LESSON, text_of(row['body'])))
            name = {PLAN: lambda b: f"la planta «{b['name']}»", DETAIL: lambda b: shown(row['key'], b), LESSON: lambda b: 'una corrección'}[row['kind']](row['body'])
            self._log(db, me, 'memory.erased', what=name)

    def saw(self, me, work, style):
        """The measures somebody ended up using in one piece of work: only those that differ from the office's count as corrections."""
        if not isinstance(work, str) or not WORK.match(work):
            raise OfficeError('El encargo no es válido.')
        style = checked(lambda: site_types.clean_style(style))
        with self.db(True) as db:
            me, _ = self._need(db, me, 'propose')
            kept = self._kept(db, me['office'])
            plans, details = [r['body'] for r in kept if r['kind'] == PLAN], {r['key']: r['body'] for r in kept if r['kind'] == DETAIL}
            found = {k: v for k, v in style['details'].items() if v != details.get(k, site_types.DETAILS[k][1])}
            start = site_types.catalog()['plans']
            for p in style['plans'][:1]:  # the one that was used
                if not any(same_plan(p, q) for q in (*plans, *start)):
                    found[f"plan:{p['kind']}:{p['bedrooms']}"] = {**p, 'name': ''}
            db.execute('DELETE FROM memory_seen WHERE office=? AND work=?', (me['office'], work))
            db.executemany('INSERT INTO memory_seen VALUES(?,?,?,?,?,?)', [(me['office'], work, k, text_of(v), me['id'], now()) for k, v in found.items()])
            db.execute('DELETE FROM memory_seen WHERE office=? AND rowid NOT IN (SELECT rowid FROM memory_seen WHERE office=? ORDER BY at DESC, rowid DESC LIMIT ?)', (me['office'], me['office'], MAX_SEEN))
            db.execute('UPDATE offices SET rev=rev+1 WHERE id=?', (me['office'],))
            return [s for s in self._suggestions(db, me, kept) if s['key'] in found]

    def decline(self, me, key, value):
        """The office does not want to be asked about this again."""
        with self.db(True) as db:
            me, _ = self._need(db, me, 'propose')
            asked = next((s for s in self._suggestions(db, me, self._kept(db, me['office'])) if s['key'] == key and s['value'] == value), None)
            if not asked:
                raise OfficeError('Esa sugerencia ya no está.', 404)
            db.execute('INSERT OR IGNORE INTO memory_declined VALUES(?,?,?)', (me['office'], key, text_of(value)))
            db.execute('UPDATE offices SET rev=rev+1 WHERE id=?', (me['office'],))

    def memory_file(self, me):
        """Everything the office taught, to keep or take elsewhere."""
        found, office = self.memory(me), me['company_name']
        plain = lambda r: {k: v for k, v in r.items() if k not in ('id', 'view', 'problem')}
        return {'schema': 'trazavera-memoria/v1', 'oficina': office, 'fecha': now(), 'plantas': [plain(p) for p in found['plans']],
                'detalles': [{'clave': k, 'nombre': site_types.DETAILS[k][0], 'unidad': site_types.DETAILS[k][4], **plain(d)} for k, d in found['details'].items()], 'correcciones': [plain(r) for r in found['lessons']]}

    def state(self, me):
        found = super().state(me)
        if me['company_kind'] == OFFICE:
            with self.db() as db:
                kept = self._kept(db, me['office'])
                found['memory'] = {'lessons': [{'id': r['id'], 'text': r['body']} for r in kept if r['kind'] == LESSON], 'suggestions': len(self._suggestions(db, me, kept))}
        return found
