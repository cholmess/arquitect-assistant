"""What the structural engineer got, what touched the structure and what they answered, as a PDF for them and for the office."""
import io

from reportlab.platypus import KeepTogether, Spacer

from app.core.builder_report_pdf import WHAT, asked, finish, history, n, sheet, timing
from app.core.office_report_pdf import HEAD, LATE, SMALL, TITLE, table, text
from app.core.office_words import day

SHOWN = 60


def answered(r):
    if r['decided_at']:
        return f"{'Sin observaciones' if r['status'] == 'accepted' else 'Observada'} por {r['decider']} el {day(r['decided_at'])}." + (f" {r['note']}" if r['note'] else '')
    if not r['current']:
        return 'La reemplazó otra revisión sin que se respondiera.'
    return f"Sin respuesta. Venció hace {n(r['days_late'], 'día', 'días')}." if (r['days_late'] or 0) > 0 else f"Puede responder hasta el {day(r['due'])}."


def detail(item):
    told = '; '.join(f"{d['what']}" + (f" de {d['before']} a {d['after']}" if d['before'] else f": {d['after']}" if d['after'] else '') for d in item['details'])
    return {'added': 'Se agrega', 'removed': 'Se saca'}.get(item['status'], told or 'Cambia')


def build(found):
    out = io.BytesIO()
    doc = sheet(out, found)
    story = [text(found['name'], TITLE), text(f"Revisión estructural. {found['office_name']} y {found['company']}, al {day(found['today'])}", SMALL), Spacer(1, 10)]
    if not found['intact']:
        story.append(text('Atención: el historial no coincide con su huella. Alguien alteró la base de datos.', LATE))
    if not found['deliveries']:
        story.append(text('La oficina todavía no envía una versión a revisar.'))
    for r in found['deliveries']:
        seen = '. '.join(f"{x['who']} {WHAT[x['what']]} el {day(x['at'])}" for x in r['receipts']) or 'Nadie la ha abierto'
        block = [text(f"Revisión {r['number']}, versión {r['version']}", HEAD), text(f"La envió {r['author']} el {day(r['created_at'])}. {seen}.", SMALL), text(answered(r), LATE) if (r['days_late'] or 0) > 0 else text(answered(r))]
        told = [[text(c['title'] + (f". {c['reason']}" if c['reason'] else '')), text(n(c['elements'], 'elemento', 'elementos') if c['elements'] else 'No la toca')] for c in r['told']] if not r['first'] else []
        if told:
            block.append(table(['Cambio', 'Toca o puede tocar la estructura'], told, (120, 54)))
        story.append(KeepTogether(block))
        if r['changes'] and r['changes']['items']:
            items = r['changes']['items']
            story += [Spacer(1, 6), table(['Elemento', 'Piso', 'Qué cambia', 'Según el modelo'], [[text(i['name'] or i['kind']), text(i['storey']), text(detail(i)), text('Estructural' if i.get('structure') else 'No dice', SMALL)] for i in items[:SHOWN]], (52, 30, 62, 30))]
            if len(items) + r['changes']['more'] > SHOWN:
                story.append(text(f"Hay {len(items) + r['changes']['more'] - SHOWN} más, en la página del proyecto.", SMALL))
    story += [timing([(found['office_name'], found['punctuality']['oficina']), (found['company'], found['punctuality']['calculista'])]), *asked(found), *history(found)]
    story += [Spacer(1, 14), text('Registra qué versiones se revisaron y qué respondió cada parte. No reemplaza la memoria de cálculo ni los planos firmados, y la falta de respuesta no significa aprobación.', SMALL)]
    finish(doc, story, found)
    return out.getvalue()
