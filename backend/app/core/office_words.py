"""History entries told in Spanish, for the PDF and the CSV."""
import csv
import io
from datetime import datetime, timedelta, timezone

ROLES = {'gerencia': 'Gerente general', 'socio': 'Socio', 'arquitecto': 'Arquitecto'}
FIELDS = {'name': 'nombre', 'stage': 'etapa', 'lead': 'a cargo', 'due_title': 'próxima entrega', 'due_date': 'fecha de entrega', 'archived': 'archivado'}


def local(at):
    moment = datetime.fromisoformat(at)
    try:
        from zoneinfo import ZoneInfo
        return moment.astimezone(ZoneInfo('America/Santiago'))
    except Exception:  # A system without time zone data.
        return moment.astimezone(timezone(timedelta(hours=-4)))


def day(at):
    if len(at) > 10:
        at = local(at).date().isoformat()
    y, m, d = at.split('-')
    return f'{d}-{m}-{y}'


def pesos(value):
    return f"{'-' if value < 0 else ''}${abs(value):,}".replace(',', '.')


def price(d):
    """Who asked for a change and what it costs, as declared. Older entries do not say."""
    cost, delay = d.get('cost'), d.get('delay')
    parts = [f"Lo pidió: {d['asked_by']}" if d.get('asked_by') else '', f'Costo declarado: {pesos(cost) if cost else "ninguno"}' if cost is not None else '',
             f"Plazo: {delay:+d} {'día' if abs(delay) == 1 else 'días'}" if delay else '']
    return ''.join(f' {p}.' for p in parts if p)


def tell(e):
    who, d = e['who'], e['data']
    shown = lambda k, v: 'sí' if v is True or k == 'archived' and v == 1 else 'no' if k == 'archived' else day(v) if k == 'due_date' and v else v or 'nada'
    action = e['action']
    if action == 'office.created':
        return f'{who} creó la oficina.'
    if action == 'member.invited':
        return f"{who} invitó a {d['name']} como {ROLES[d['role']].lower()}."
    if action == 'member.joined':
        return f'{who} entró desde un equipo nuevo.'
    if action == 'member.link':
        return f"{who} creó un enlace de acceso para {d['name']}."
    if action == 'member.removed':
        return f"{who} quitó el acceso a {d['name']}."
    if action == 'member.role':
        return f"{who} cambió el rol de {d['name']}: de {ROLES[d['before']].lower()} a {ROLES[d['after']].lower()}."
    if action == 'project.created':
        return f'{who} creó el proyecto.'
    if action == 'project.changed':
        return f'{who} cambió ' + '; '.join(f"{FIELDS[k]}: de {shown(k, d['before'][k])} a {shown(k, v)}" for k, v in d['after'].items()) + '.'
    if action == 'proposal.created':
        return f"{who} propuso «{d['title']}». Motivo: {d['reason'].rstrip('.')}.{price(d)}"
    if action == 'proposal.approved':
        whose = 'su propia propuesta' if d['own'] else f"la propuesta de {d['author']}"
        joined = ', unida a los cambios ya aprobados' if d['joined'] else ''
        note = f" Nota: {d['note']}" if d['note'] else ''
        pending = d['unanswered']
        pending = f" Tenía {pending} {'observación' if pending == 1 else 'observaciones'} sin responder." if pending else ''
        return f"{who} aprobó {whose} «{d['title']}»{joined}. Es la versión {d['version']}.{price(d)}{pending}{note}"
    if action == 'proposal.rejected':
        return f"{who} rechazó la propuesta de {d['author']} «{d['title']}». Motivo: {d['note']}"
    if action == 'proposal.withdrawn':
        return f"{who} retiró su propuesta «{d['title']}»."
    if action == 'version.received':
        return f"{who} descargó la versión {d['version']}."
    if action == 'version.restored':
        return f"{who} volvió a la versión {d['source']}, que ahora es la {d['version']}. Motivo: {d['note']}"
    if action == 'observation.created':
        about = f" sobre «{d['title']}»" if d['title'] else f" sobre la versión {d['version']}" if d['version'] else ''
        return f"{who} hizo la observación {d['number']}{about}: «{d['text']}». Responde {d['owner']}, hasta el {day(d['due'])}."
    if action == 'observation.answered':
        late = f" con {d['days_late']} {'día' if d['days_late'] == 1 else 'días'} de atraso" if d['days_late'] else ''
        return f"{who} respondió{late} la observación {d['number']}: «{d['text']}»"
    if action == 'observation.comment':
        return f"{who} comentó la observación {d['number']}: «{d['text']}»"
    if action == 'observation.again':
        return f"{who} pidió otra respuesta a la observación {d['number']}, hasta el {day(d['due'])}: «{d['text']}»"
    if action == 'observation.closed':
        return f"{who} cerró la observación {d['number']}{'' if d['answered'] else ' sin que se respondiera'}." + (f" Motivo: {d['text']}" if d['text'] else '')
    if action == 'observation.expired':
        return f"Venció sin respuesta la observación {d['number']} de {d['author']}: «{d['text']}». Debía responder {d['owner']} hasta el {day(d['due'])}."
    return action


def history_csv(events):
    out = io.StringIO()
    rows = csv.writer(out, delimiter=';')
    rows.writerow(['Fecha y hora (Chile)', 'Persona', 'Rol', 'Empresa', 'Proyecto', 'Qué pasó'])
    safe = lambda v: "'" + v if v[:1] in '=+-@\t\r' else v  # Never a spreadsheet formula.
    for e in events:
        rows.writerow([local(e['at']).strftime('%d-%m-%Y %H:%M'), *map(safe, (e['who'], ROLES.get(e['role'], e['role']), e['company'], e['project'], tell(e)))])
    return '\ufeff' + out.getvalue()
