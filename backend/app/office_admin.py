"""What whoever runs the server does by hand: python -m app.office_admin <orden>

respaldar           copia ahora los proyectos compartidos y revisa la copia
vigilar             respalda una vez al día, mientras el servidor funcione
al-dia              falla si no hay una copia revisada de las últimas 26 horas
revisar ARCHIVO     comprueba que una copia esté completa
restaurar ARCHIVO   la deja como datos del servidor; sólo si todavía no hay datos
personas            quiénes pueden administrar cada oficina
enlace ID           enlace nuevo para una de ellas, si perdió su acceso
"""
import hashlib
import os
import shutil
import sqlite3
import sys
import time
import zlib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app.core.public_site import public_host
from app.core.shared_builder import SiteOffice
from app.core.shared_office import OFFICE, PERMISSIONS, entry_hash

KEEP = 14
FILE = 'oficina.sqlite'
SPARE = 1024 ** 3  # The copies never take the last GB that the projects need.


def folders():
    return Path(os.environ['ARCHITECT_SHARED_OFFICE_DIR']), Path(os.environ['ARCHITECT_BACKUP_DIR'])


def check(path):
    """Open a copy as a restore would: the file, every model and the chain of the history."""
    if not Path(path).is_file():
        raise ValueError('No existe ese archivo.')
    with closing(sqlite3.connect(f'{Path(path).resolve().as_uri()}?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        if [r[0] for r in db.execute('PRAGMA integrity_check')] != ['ok'] or db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('La base de datos está dañada.')
        models = 0
        for row in db.execute('SELECT sha, data FROM models'):
            models += 1
            if hashlib.sha256(zlib.decompress(row['data'])).hexdigest() != row['sha']:
                raise ValueError('Hay un modelo dañado.')
        last = {}
        for e in db.execute('SELECT * FROM events ORDER BY seq'):
            if e['previous'] != last.get(e['office'], '') or entry_hash(e) != e['hash']:
                raise ValueError('El historial no calza con sus huellas.')
            last[e['office']] = e['hash']
        return {'oficinas': len(last), 'modelos': models}


def copies(folder):
    return sorted(folder.glob('oficina-*.sqlite'))


def backup():
    """The server may keep working: SQLite copies one consistent moment."""
    source, target = folders()
    source /= FILE
    if not source.exists():
        return None
    if shutil.disk_usage(target).free < source.stat().st_size + SPARE:
        raise ValueError('Queda muy poco disco para otra copia. Amplía el disco o saca copias antiguas.')
    done = target / f"oficina-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.sqlite"
    draft = target / 'copiando.tmp'
    draft.unlink(missing_ok=True)
    try:
        os.close(os.open(draft, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600))
        with closing(sqlite3.connect(source, timeout=60)) as live, closing(sqlite3.connect(draft)) as copy:
            live.backup(copy)
        found = check(draft)
        with open(draft, 'rb+') as f:
            os.fsync(f.fileno())
        draft.rename(done)
    finally:
        draft.unlink(missing_ok=True)
    for old in copies(target)[:-KEEP]:
        old.unlink()
    return done, found


def age():
    """Seconds since the last checked copy, or None if there is none."""
    found = copies(folders()[1])
    return time.time() - found[-1].stat().st_mtime if found else None


def current():
    """Whether the copies are up to date. Before the first office there is nothing to copy."""
    source, old = folders()[0] / FILE, age()
    return old < 26 * 3600 if old is not None else not source.exists() or time.time() - source.stat().st_ctime < 2 * 3600


def watch(pause=900):
    while True:
        old = age()
        if old is None or old > 24 * 3600:
            try:
                made = backup()
                if made:
                    print('Respaldo revisado:', made[0].name, made[1], flush=True)
            except (ValueError, OSError, sqlite3.Error, zlib.error) as exc:
                print('NO SE PUDO RESPALDAR:', exc, file=sys.stderr, flush=True)
        time.sleep(pause)


def restore(path):
    check(path)
    folder = folders()[0]
    target = folder / FILE
    if target.exists():
        raise ValueError(f'Ya hay datos en {target}. Detén el servidor y mueve ese archivo antes de restaurar; así no se pierde nada.')
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    draft = folder / 'restaurando.tmp'
    shutil.copyfile(path, draft)
    draft.chmod(0o600)
    draft.rename(target)


def managers(db):
    roles = [role for (kind, role), may in PERMISSIONS.items() if kind == OFFICE and 'people' in may]
    return db.execute(f"SELECT m.*, c.name AS company_name, o.name AS office_name FROM members m JOIN companies c ON c.id=m.company JOIN offices o ON o.id=m.office "
                      f"WHERE m.active=1 AND c.kind=? AND m.role IN ({','.join('?' * len(roles))})", (OFFICE, *roles)).fetchall()


def link(member):
    """Only for whoever manages an office, and written in its history."""
    office = SiteOffice(folders()[0])
    with office.db(True) as db:
        other = next((m for m in managers(db) if m['id'] == member), None)
        if not other:
            raise ValueError('Esa persona no administra ninguna oficina. Mira la lista con «personas».')
        office._log(db, {'office': other['office'], 'id': None, 'name': 'Quien administra el servidor', 'role': 'servidor', 'company_name': ''}, 'member.link', name=other['name'])
        return f"https://{public_host()}/oficina#entrar={office._invite(db, member)}"


def main(args):
    order, rest = (args[0], args[1:]) if args else ('', [])
    if (order, len(rest)) not in {('respaldar', 0), ('vigilar', 0), ('al-dia', 0), ('revisar', 1), ('restaurar', 1), ('personas', 0), ('enlace', 1)}:
        print(__doc__)
        return 2
    os.umask(0o077)
    try:
        if order == 'respaldar':
            made = backup()
            print(f'Copia revisada: {made[0]} {made[1]}' if made else 'Todavía no hay datos que respaldar.')
        elif order == 'vigilar':
            watch()
        elif order == 'al-dia':
            return 0 if current() else 1
        elif order == 'revisar':
            print('Copia completa:', check(rest[0]))
        elif order == 'restaurar':
            restore(rest[0])
            print('Datos restaurados. Ya puedes iniciar el servidor.')
        elif order == 'personas':
            with SiteOffice(folders()[0]).db() as db:
                for m in managers(db):
                    print(m['id'], m['name'], m['role'], m['office_name'], sep=' | ')
        else:
            print(link(rest[0]))
    except (ValueError, OSError, sqlite3.Error, zlib.error) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
