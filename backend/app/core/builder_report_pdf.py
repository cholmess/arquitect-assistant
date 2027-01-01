"""What was contracted, what was delivered and who answered in time, as a PDF for both companies."""
import io

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, SimpleDocTemplate, Spacer

from app.core import brand
from app.core.office_report_pdf import HEAD, LATE, MUTED, PAD, SMALL, TITLE, table, text
from app.core.office_words import day
from app.core.shared_builder import figure

STATUS = {'open': 'Sin respuesta', 'accepted': 'Aceptada', 'objected': 'Objetada'}
WHAT = {'vista': 'la abrió', 'planos': 'descargó los planos', 'modelo': 'descargó el modelo'}
n = lambda count, one, many: f'{count} {one if count == 1 else many}'


def answered(d):
    if d['decided_at']:
        return f"{STATUS[d['status']]} por {d['decider']} el {day(d['decided_at'])}." + (f" {d['note']}" if d['note'] else '')
    if not d['current']:
        return 'La reemplazó otra entrega sin que se respondiera.'
    return f"Sin respuesta. Venció hace {n(d['days_late'], 'día', 'días')}." if d['days_late'] > 0 else f"Puede responder hasta el {day(d['due'])}."


def compared(c):
    """The contract against the current drawings. The client's report says the same."""
    if not c:
        return []
    story = [text(c['verdict'])]
    story += [text(c[k], LATE) for k in ('reason', 'unmeasured') if c.get(k)]
    if c['state'] == 'ready':
        if not c['identity']:
            story.append(text('La mayoría de los elementos cambió de identidad al exportar: el detalle por elemento no es confiable. Las cantidades sí.', LATE))
        rows = [[text('Superficie edificada'), *(text(figure(c['gross'][k], 'm²')) for k in ('before', 'after')), text(figure(round(c['gross']['after'] - c['gross']['before'], 2), 'm²', True))]] if c['gross'] else []
        rows += [[text(q['kind']), text(figure(q['before'], q['unit'])), text(figure(q['after'], q['unit'])), text(figure(q['diff'], q['unit'], True))] for q in c['quantities']]
        if rows:
            story += [text('Cuánto varía', HEAD), table(['', 'Contratado', 'Actual', 'Diferencia'], rows, (66, 36, 36, 36))]
        if c['changes']:
            story.append(text('Cambios desde el contrato', HEAD))
        for x in c['changes']:
            story.append(KeepTogether([text(f"Versión {x['version']}. {x['title']}" + (f". {x['reason']}" if x['reason'] else '')), table(['', ''], [[text(f['what'], SMALL), text(f['text'])] for f in x['facts']], (28, 146)), Spacer(1, 8)]))
    return story


def build(found):
    out, contract, c = io.BytesIO(), found['contract'], found['comparison']
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm, title=found['name'], author=brand.NAME)
    story = [text(found['name'], TITLE), text(f"{found['office_name']} y {found['company']}, al {day(found['today'])}", SMALL), Spacer(1, 10)]
    if not found['intact']:
        story.append(text('Atención: el historial no coincide con su huella. Alguien alteró la base de datos.', LATE))
    story.append(text(f"Plano contratado: entrega {contract['delivery']}. {contract['decider']} lo aceptó el {day(contract['decided_at'])}. Cada parte tiene {n(contract['days'], 'día', 'días')} para responder." if contract else 'Las partes todavía no acuerdan cuál es el plano contratado.'))
    story += compared(c)
    if found['deliveries']:
        story += [text('Entregas', HEAD), table(['Entrega', 'Quién la recibió', 'Respuesta'], [[text(f"{d['number']}, {day(d['created_at'])}"), text('. '.join(f"{r['who']} {WHAT[r['what']]} el {day(r['at'])}" for r in d['receipts']) or 'Nadie la ha abierto.'), text(answered(d))] for d in found['deliveries']], (30, 76, 68))]
    sides = ((found['office_name'], found['punctuality']['oficina']), (found['company'], found['punctuality']['constructora']))
    story.append(KeepTogether([text('Respuestas a tiempo', HEAD), table(['', 'Debía responder', 'A tiempo', 'Con atraso', 'Sin responder, vencidas', 'En plazo'], [[text(name), *(text(s[k]) for k in ('asked', 'on_time', 'late', 'missed', 'waiting'))] for name, s in sides], (54, 26, 20, 22, 32, 20))]))
    if found['questions']:
        rows = []
        for q in found['questions']:
            said = ' '.join(f"{r['author']}, {day(r['at'])}: {r['text']}" for r in q['replies'] if r['text'])
            late = next((r['days_late'] for r in reversed(q['replies']) if r['kind'] == 'answered'), 0)
            state = 'Cerrada' if q['status'] == 'closed' else 'Respondida' + (f" con {n(late, 'día', 'días')} de atraso" if late else '') if q['status'] == 'answered' else f"Venció hace {n(q['days_late'], 'día', 'días')}" if q['days_late'] > 0 else f"Hasta el {day(q['due'])}"
            rows.append([text(f"{q['author']}, {day(q['created_at'])}", SMALL), text(q['text'] + (f' {said}' if said else '')), text(state, LATE if q['status'] == 'open' and q['days_late'] > 0 else SMALL)])
        story += [text('Consultas', HEAD), table(['De', 'Consulta y respuestas', 'Estado'], rows, (34, 104, 36))]
    shown = found['events'][:200]
    if shown:
        story += [text('Historial', HEAD), table(['Cuándo', 'Qué pasó'], [[text(day(e['at']), SMALL), text(e['text'])] for e in shown], (24, 150))]
        if len(found['events']) > len(shown):
            story.append(text(f"Hay {len(found['events']) - len(shown)} movimientos anteriores en el historial en CSV.", SMALL))
    story += [Spacer(1, 14), text('Mide diferencias entre modelos y plazos de respuesta registrados. No dice de quién es la responsabilidad, si la obra está bien hecha ni cuánto corresponde pagar. La falta de respuesta no significa aceptación.', SMALL)]

    def foot(canvas, d):
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm + PAD, 9 * mm, f'{brand.NAME}. Las huellas del historial coinciden.' if found['intact'] else brand.NAME)
        canvas.drawRightString(A4[0] - 18 * mm - PAD, 9 * mm, f'{d.page}')
    doc.build(story, onFirstPage=foot, onLaterPages=foot)
    return out.getvalue()
