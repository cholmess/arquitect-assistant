"""What was presented, approved and charged in one project, as a PDF for its client."""
import io

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Spacer

from app.core import brand
from app.core.builder_report_pdf import compared
from app.core.office_report_pdf import HEAD, LATE, MUTED, PAD, SMALL, TITLE, table, text
from app.core.office_words import amount_text, day

STATUS = {'open': 'Espera respuesta', 'accepted': 'Visto bueno', 'objected': 'Objetado'}
PAID = {'open': 'Por revisar', 'accepted': 'Conforme, sin pagar', 'objected': 'Objetado', 'withdrawn': 'Retirado', 'paid': 'Pagado'}
MARK = {True: 'Cumple', False: 'No cumple', None: 'Por confirmar'}
# Sheets and documents are only looked for: being there is not being complete or well done.
THERE = {'sheets': {**MARK, True: 'Hay láminas', False: 'Falta'}, 'paper': {**MARK, True: 'Recibido', False: 'Falta'}}
n = lambda count, one, many: f'{count} {one if count == 1 else many}'


def days(value):
    return 'No dice' if value is None else '0' if not value else f'{value:+}'


def totals(found):
    a = found['accepted']
    cost = amount_text(a['cost']) + ('' if a['priced'] == a['changes'] else f" en los {a['priced']} que dicen su costo")
    return f"{n(a['changes'], 'cambio con visto bueno', 'cambios con visto bueno')}" + (f': {cost}, {days(a["delay"])} días.' if a['changes'] else '.')


def build(found):
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm, title=found['name'], author=brand.NAME)
    story = [text(found['name'], TITLE), text(f"{found['office_name']} para {found['company']}, al {day(found['today'])}", SMALL), Spacer(1, 10), text(f"Etapa: {found['stage']}."), text(totals(found))]
    if found['pending']['changes']:
        story.append(text(f"{n(found['pending']['changes'], 'cambio espera', 'cambios esperan')} respuesta."))
    story += [text(a, LATE) for a in found['alerts']]
    if not found['intact']:
        story.insert(2, text('Atención: el historial no coincide con su huella. Alguien alteró la base de datos.', LATE))
    for p in (p for p in found['payments'] or [] if p['status'] == 'open'):
        story += [text(f"Estado de pago {p['number']} por revisar: {p['title']}, {amount_text(p['amount'], p['currency'])}", HEAD),
                  table(['Qué se comparó', 'Resultado'], [[text(c['text']), text(THERE.get(c.get('kind'), MARK)[c['ok']], LATE if c['ok'] is False else SMALL)] for c in p['checks']], (140, 34))]
        if any(c.get('kind') for c in p['checks']):
            story.append(text('Sólo se mira si la última entrega trae láminas de cada tipo y si el mandante confirmó que recibió los documentos. No se revisa si están completos ni bien hechos.', SMALL))
    if found['deliveries']:
        story.append(text('Entregas y cambios', HEAD))
        rows = []
        for d in found['deliveries']:
            for c in d['changes']:
                who = f"{STATUS[c['status']]}" + (f", {c['decider']}, {day(c['decided_at'])}" if c['decided_at'] else '') + (f". {c['note']}" if c['note'] else '')
                rows.append([text(f"{d['number']}, {day(d['created_at'])}", SMALL), text(c['title'] + (f". {c['reason']}" if c['reason'] else '')), text(c['asked_by'] or ('' if c['first'] else 'No dice')),
                             text('' if c['first'] else 'No dice' if c['cost'] is None else amount_text(c['cost'])), text('' if c['first'] else days(c['delay'])), text(who)])
        story.append(table(['Entrega', 'Cambio', 'Lo pidió', 'Costo', 'Días', 'Respuesta'], rows, (22, 54, 26, 24, 13, 35)))
    if found['plan']:
        plan = found['plan']
        story += [text(f"Plan de pagos: {amount_text(plan['total'], plan['currency'])}", HEAD), text(f"Aceptado por {plan['decider']} el {day(plan['decided_at'])}.", SMALL),
                  table(['Pago', 'Monto', 'Cobrado', 'Pagado', 'A cambio de'], [[text(m['title']), *(text(amount_text(m[k], plan['currency'])) for k in ('amount', 'asked', 'paid')), text(' '.join(x['text'] for x in m['needs']) or 'Nada')] for m in plan['milestones']], (40, 26, 26, 26, 56))]
    if found['payments']:
        story += [text('Estados de pago', HEAD), table(['N.º', 'Por', 'Monto', 'Estado'], [[text(p['number']), text(p['title']), text(amount_text(p['amount'], p['currency'])),
                  text(PAID[p['status']] + (f" el {day(p['paid_on'])}" if p['paid_on'] else '') + (f". {p['note']}" if p['note'] else ''))] for p in found['payments']], (12, 66, 32, 64))]
    works = found.get('works')
    if works:
        story += [text(f"Lo contratado con {works['company']}", HEAD), text(f"Plano contratado: la entrega {works['delivery']} a {works['company']}, que {works['decider']} aceptó el {day(works['decided_at'])}. Las entregas que se nombran aquí son las que recibió esa empresa.", SMALL), *compared(works['comparison'])]
    shown = found['events'][:200]
    if shown:
        story += [text('Historial', HEAD), table(['Cuándo', 'Qué pasó'], [[text(day(e['at']), SMALL), text(e['text'])] for e in shown], (24, 150))]
        if len(found['events']) > len(shown):
            story.append(text(f"Hay {len(found['events']) - len(shown)} movimientos anteriores en el historial en CSV.", SMALL))
    story += [Spacer(1, 14), text('Compara documentos y montos declarados por la oficina con las entregas registradas. No evalúa si las láminas y los documentos están completos, la calidad del diseño ni la ejecución de la obra.', SMALL)]

    def foot(canvas, d):
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm + PAD, 9 * mm, f'{brand.NAME}. Las huellas del historial coinciden.' if found['intact'] else brand.NAME)
        canvas.drawRightString(A4[0] - 18 * mm - PAD, 9 * mm, f'{d.page}')
    doc.build(story, onFirstPage=foot, onLaterPages=foot)
    return out.getvalue()
