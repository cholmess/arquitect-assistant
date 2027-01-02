"""History entries told in Spanish, for the PDF and the CSV."""
import csv
import io
from datetime import datetime, timedelta, timezone

ROLES = {'gerencia': 'Gerente general', 'socio': 'Socio', 'arquitecto': 'Arquitecto', 'mandante': 'Mandante', 'constructora': 'Constructora', 'calculista': 'Calculista', 'ito': 'ITO'}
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


def amount_text(value, currency='CLP'):
    if currency == 'UF':  # In hundredths.
        whole, rest = divmod(abs(value), 100)
        return f"{'-' if value < 0 else ''}UF {whole:,}".replace(',', '.') + (f',{rest:02}' if rest else '')
    return pesos(value)


def _terms(d):
    """Cost and days of a change, as the office declared them."""
    parts = [] if d['cost'] is None else [amount_text(d['cost']) if d['cost'] else 'sin costo']
    if d['delay'] is not None:
        parts.append(f"{d['delay']:+} {'día' if abs(d['delay']) == 1 else 'días'}" if d['delay'] else 'sin cambio de plazo')
    return f" ({', '.join(parts)})" if parts else ''


def _tell_client(e):
    who, d, action = e['who'], e['data'], e['action']
    note = f" Nota: {d['note']}" if d.get('note') else ''
    if action == 'client.shared':
        if d['again']:
            return f"{who} {'empezó a' if d['model'] else 'dejó de'} compartir el modelo IFC con {d['company']}."
        return f"{who} compartió el proyecto con {d['company']}."
    if action == 'client.stopped':
        return f"{who} dejó de compartir el proyecto con {d['company']}."
    if action == 'client.person':
        return f"{who} invitó a {d['name']}, de {d['company']}."
    if action == 'client.delivered':
        changes = '; '.join(f"«{c['title']}»{_terms(c)}" for c in d['changes'])
        return f"{who} presentó la entrega {d['number']}: {changes}."
    if action == 'client.received':
        return f"{who} abrió {'los planos' if d['what'] == 'planos' else 'el modelo'} de la entrega {d['number']}."
    if action == 'client.change.accepted':
        return f"{who} dio su visto bueno a «{d['title']}»{_terms(d)}.{note}"
    if action == 'client.change.objected':
        return f"{who} objetó «{d['title']}»{_terms(d)}. Motivo: {d['note']}"
    if action == 'client.change.again':
        return f"{who} volvió a presentar «{d['title']}»{_terms(d)}. Respuesta: {d['answer']}"
    if action.startswith('client.plan.'):
        total = amount_text(d['total'], d['currency'])
        if action == 'client.plan.sent':
            return f"{who} propuso el plan de pagos {d['number']}, por {total}: " + '; '.join(f"{m['title']}, {amount_text(m['amount'], d['currency'])}" for m in d['milestones']) + '.'
        return f"{who} aceptó el plan de pagos {d['number']}, por {total}.{note}" if action == 'client.plan.accepted' else f"{who} objetó el plan de pagos {d['number']}. Motivo: {d['note']}"
    if action == 'client.paper.sent':
        return f"{who} declaró entregado «{d['title']}».{note}"
    if action == 'client.paper.received':
        return f"{who} confirmó que recibió «{d['title']}»."
    if action.startswith('client.payment.'):
        what = f"el estado de pago {d['number']}, «{d['title']}», por {amount_text(d['amount'], d['currency'])}"
        if action == 'client.payment.sent':
            return f'{who} presentó {what}.'
        if action == 'client.payment.accepted':
            missing = f" Lo aceptó aunque faltaba: {' '.join(d['missing'])}" if d['missing'] else ''
            return f'{who} aceptó {what}.{missing}{note}'
        if action == 'client.payment.objected':
            return f"{who} objetó {what}. Motivo: {d['note']}"
        if action == 'client.payment.withdrawn':
            return f'{who} retiró {what}.'
        return f"{who} registró que pagó {what}, el {day(d['on'])}."
    return action


def _tell_builder(e):
    who, d, action = e['who'], e['data'], e['action']
    if action == 'builder.shared':
        if d['again']:
            return f"{who} {'empezó a' if d['model'] else 'dejó de'} compartir el modelo IFC con {d['company']}."
        return f"{who} sumó a {d['company']} como constructora."
    if action == 'builder.stopped':
        return f"{who} dejó de compartir el proyecto con {d['company']}."
    if action == 'builder.person':
        return f"{who} invitó a {d['name']}, de {d['company']}."
    if action == 'builder.delivered':
        changes = '; '.join(f"«{c['title']}»" + (f" (lo pidió {c['asked_by']})" if c['asked_by'] else '') for c in d['changes'])
        return f"{who} entregó a {d['company']} la versión {d['version']}, que es la entrega {d['number']}{f': {changes}' if changes else ''}. Plazo para responder: {day(d['due'])}."
    if action == 'builder.received':
        what = {'vista': 'abrió por primera vez', 'planos': 'descargó los planos de', 'modelo': 'descargó el modelo de'}[d['what']]
        return f"{who} {what} la entrega {d['number']}."
    if action == 'builder.accepted':
        return f"{who} aceptó la entrega {d['number']}." + (f" Nota: {d['note']}" if d['note'] else '')
    if action == 'builder.objected':
        return f"{who} objetó la entrega {d['number']}. Motivo: {d['note']}"
    if action == 'builder.expired':
        return f"Venció sin respuesta {d['what']}. {d['company']} debía responder hasta el {day(d['due'])}. No se da por aceptado."
    rule = f"la entrega {d['delivery']} como plano contratado, con {d['days']} {'día' if d['days'] == 1 else 'días'} para responder"
    if action == 'builder.contract.sent':
        return f"{who} propuso {rule}." + (f" Nota: {d['note']}" if d['note'] else '')
    if action == 'builder.contract.accepted':
        return f"{who} aceptó {rule}." + (f" Nota: {d['note']}" if d['note'] else '')
    if action == 'builder.contract.objected':
        return f"{who} objetó {rule}. Motivo: {d['note']}"
    return action


def _tell_review(e):
    who, d = e['who'], e['data']
    kind, action = e['action'].rsplit('.', 1)
    engineer = kind == 'engineer'
    what, note = f"la {'revisión' if engineer else 'entrega'} {d.get('number')}", f" Nota: {d['note']}" if d.get('note') else ''
    if action == 'shared':
        if d['again']:
            return f"{who} {'empezó a' if d['model'] else 'dejó de'} compartir el modelo IFC con {d['company']}."
        return f"{who} sumó a {d['company']} como {'calculista' if engineer else 'ITO'}."
    if action == 'stopped':
        return f"{who} dejó de compartir el proyecto con {d['company']}."
    if action == 'person':
        return f"{who} invitó a {d['name']}, de {d['company']}."
    if action == 'sent':
        titles = ', '.join(f'«{t}»' for t in d['changes'])
        return f"{who} envió a {d['company']} la versión {d['version']}, que es {what}{f'. Tocan o pueden tocar la estructura: {titles}' if titles else ''}. Plazo para responder: {day(d['due'])}."
    if action == 'received':
        return f"{who} {dict(vista='abrió por primera vez', planos='descargó los planos de', modelo='descargó el modelo de')[d['what']]} {what}."
    if action == 'accepted':
        return f"{who}, {'calculista' if engineer else 'ITO'}, revisó {what} sin observaciones.{note}"
    if action == 'objected':
        return f"{who}, {'calculista' if engineer else 'ITO'}, observó {what}. Motivo: {d['note']}"
    if action == 'expired':
        return f"Venció sin respuesta {what}. {d['company']} debía {'responderla' if engineer else 'revisarla'} hasta el {day(d['due'])}. No se da por revisada."
    return e['action']


DOCUMENT = {'item_added': 'agregó «{title}»', 'item_edited': 'editó «{title}»', 'item_archived': 'archivó «{title}»', 'evidence_attached': 'adjuntó «{file}» a «{title}»', 'applicable': 'declaró que «{title}» aplica',
            'not_applicable': 'declaró que «{title}» no aplica', 'reviewed': 'revisó «{title}»', 'submitted': 'registró la presentación de «{title}»', 'review_required': 'pidió corregir «{title}»', 'reopen': 'reabrió «{title}»',
            'discipline_added': 'sumó {count} documentos de una especialidad', 'project_edited': 'actualizó los datos de la lista', 'project_archived': 'archivó la lista', 'project_restored': 'reabrió la lista',
            'milestone': 'creó el hito «{title}»', 'milestones': 'actualizó los hitos', 'dependencies': 'actualizó qué documento depende de otro'}


def _tell_documents(e):
    who, d = e['who'], e['data']
    if e['action'] == 'documents.moved':
        return f"{who} pasó a la oficina el proyecto «{d['name']}», que tenía en su navegador desde el {day(d['since'])}, con {d['entries']} {'registro' if d['entries'] == 1 else 'registros'} de su historial."
    if e['action'] == 'documents.created':
        return f"{who} creó la lista de documentos, con {d['count']} requeridos."
    told = [DOCUMENT[c['what']].format(**c) + (f": {c['note'].rstrip('.')}" if c.get('note') else '') for c in d['changes']]
    return f"{who} {'; '.join(told)}{f'; y {d['more']} cambios más' if d['more'] else ''}."


def tell(e):
    who, d = e['who'], e['data']
    shown = lambda k, v: 'sí' if v is True or k == 'archived' and v == 1 else 'no' if k == 'archived' else day(v) if k == 'due_date' and v else v or 'nada'
    action = e['action']
    if action.startswith('client.'):
        return _tell_client(e)
    if action.startswith('documents.'):
        return _tell_documents(e)
    if action.startswith(('engineer.', 'builder.inspector.')):
        return _tell_review(e)
    if action.startswith('builder.'):
        return _tell_builder(e)
    if action.startswith('memory.'):
        does = {'memory.saved': 'guardó en la memoria de la oficina', 'memory.changed': 'cambió en la memoria de la oficina', 'memory.erased': 'borró de la memoria de la oficina'}[action]
        return f"{who} {does}: {d['what'].rstrip('.')}."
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
