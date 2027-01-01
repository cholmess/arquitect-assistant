"""Circuits of a proposed dwelling, their schedule and their single-line diagram.

Loads and limits are the ones RIC N° 10 states: 100 W per lighting centre and
250 W per outlet when the real load is unknown, never over 90 % of the circuit,
and no more than three circuits behind one residual-current device.
"""
import math

VOLTS = 220
LAMP, OUTLET, FULL = 100, 250, .9
USES = {  # use: (destination, breaker A, conductor mm2, W per point or None, points that one circuit takes)
    'luz': ('Alumbrado', 10, 1.5, LAMP, 14), 'enchufe': ('Enchufes', 16, 2.5, OUTLET, 10), 'cocina': ('Enchufes cocina y lavadero', 16, 2.5, OUTLET, 8),
    'horno': ('Cocina eléctrica', 16, 2.5, None, 1), 'termo': ('Termo eléctrico', 16, 2.5, None, 1), 'clima': ('Climatización', 16, 2.5, None, 3)}
assert all(w is None or n * w <= FULL * amps * VOLTS for _, amps, _, w, n in USES.values())
WIDTH, ROW = 178, 6


def board(points):
    """Group the points in circuits, floor by floor, and give each one its mark on the plan."""
    circuits = []
    for use, (name, amps, wire, watts, most) in USES.items():
        mine, groups = [p for p in points if p['use'] == use], []
        for room in dict.fromkeys(p['room'] for p in mine):
            rows = [p for p in mine if p['room'] is room]
            full = not groups or len(groups[-1]) + len(rows) > most or groups[-1][-1]['room'].level != room.level and len(groups[-1]) >= 4
            if full:
                groups += [rows[i:i + most] for i in range(0, len(rows), most)]
            else:
                groups[-1].extend(rows)
        for rows in groups:
            places = list(dict.fromkeys(p['room'].floor.name for p in rows))
            load = None if watts is None else watts * len(rows)
            circuits.append({'code': f'C{len(circuits) + 1}', 'use': use, 'name': name, 'where': ', '.join(places), 'count': len(rows), 'watts': load, 'amps': None if load is None else round(load / VOLTS, 1),
                             'breaker': amps, 'wire': wire, 'points': rows})
    letters = 'abcdefghijklmnopqrstuvwxyz'
    for circuit in circuits:
        for n, p in enumerate(circuit['points']):
            p['mark'] = circuit['code'] + (' ' + letters[n % 26] if circuit['use'] == 'luz' else '')
    for p in points:
        if p['use'] == 'interruptor':
            p['mark'] = p['lamp']['mark']
    groups = []
    for circuit in circuits:
        last = groups[-1] if groups else None
        if last is None or len(last['circuits']) == 3 or last['sum'] + circuit['breaker'] > 40:
            last = {'code': f'D{len(groups) + 1}', 'circuits': [], 'sum': 0}
            groups.append(last)
        last['circuits'].append(circuit['code'])
        last['sum'] += circuit['breaker']
        circuit['residual'] = last['code']
    for g in groups:
        g['amps'] = 25 if g['sum'] <= 25 else 40
    return {'circuits': circuits, 'residuals': [{'code': g['code'], 'amps': g['amps'], 'circuits': g['circuits']} for g in groups], 'watts': sum(c['watts'] or 0 for c in circuits), 'undefined': sum(c['watts'] is None for c in circuits)}


def number(value, digits=1):
    text = f'{value:.{digits}f}'
    return (text.rstrip('0').rstrip('.') if '.' in text else text).replace('.', ',')


def schedule(d, k, data):
    """Load table, in paper millimetres times k."""
    columns = (('Circuito', 0, 'left'), ('Destino', 17, 'left'), ('Puntos', 91, 'right'), ('W', 106, 'right'), ('A', 118, 'right'), ('Automático', 139, 'right'), ('Diferencial', 158, 'right'), ('Conductor', WIDTH, 'right'))
    for text, x, align in columns:
        d.text(text, (x * k, 0), 1.8, align, 'A-NIVEL')
    y = -2
    rows = [(c['code'], f"{c['name']}, {c['where']}", str(c['count']), 'por definir' if c['watts'] is None else str(c['watts']), '-' if c['amps'] is None else number(c['amps']), f"2x{c['breaker']} A", c['residual'], f"{number(c['wire'])} mm²") for c in data['circuits']]
    rows.append(('Total', 'Potencia instalada' + (f", más {data['undefined']} {'circuitos' if data['undefined'] > 1 else 'circuito'} por definir" if data['undefined'] else ''), '', str(data['watts']), '', '', '', ''))
    d.path('A-LAMINA', [(0, y * k), (WIDTH * k, y * k)])
    for row in rows:
        y -= ROW
        for value, (_, x, align) in zip(row, columns):
            d.text(value if align == 'right' else value[:46], (x * k, (y + 1.9) * k), 2.2, align)
        d.path('X-LINEA', [(0, y * k), (WIDTH * k, y * k)])
    return d


def single_line(d, k, data):
    """From the service to every circuit, top to bottom."""
    step = 21
    names = [c for g in data['residuals'] for c in g['circuits']]
    by_code = {c['code']: c for c in data['circuits']}
    place = {code: (n + .5) * step for n, code in enumerate(names)}
    middle = len(names) * step / 2
    line = lambda *p: d.path('EL-RED', [(x * k, y * k) for x, y in p])
    say = lambda text, x, y, align='left', size=2, layer='A-TEXTO': d.text(text, (x * k, y * k), size, align, layer)

    def breaker(x, y, residual=False):
        """Gap closed by a slanted blade; the residual one carries a ring."""
        line((x, y), (x - 1.8, y - 4))
        d.path('EL-RED-EQUIPO', [((x - .7) * k, (y + .7) * k), ((x + .7) * k, (y - .7) * k)])
        d.path('EL-RED-EQUIPO', [((x - .7) * k, (y - .7) * k), ((x + .7) * k, (y + .7) * k)])
        if residual:
            ring = [((x + 1.1 * math.cos(math.radians(a))) * k, (y - 6 + 1.6 * math.sin(math.radians(a))) * k) for a in range(0, 360, 20)]
            d.path('EL-RED-EQUIPO', ring, True)
        return y - 4
    line((middle, 2), (middle, -10))
    say('Empalme, por definir', middle + 3, -.5)
    say('Alimentador por calcular, mínimo 4 mm²', middle + 3, -4, size=1.8, layer='A-NIVEL')
    y = breaker(middle, -10)
    say('General, por calcular, mínimo 25 A', middle + 3, -12.5)
    line((middle, y), (middle, -18))
    heads = [sum(place[c] for c in g['circuits']) / len(g['circuits']) for g in data['residuals']]
    line((min(heads + [middle]), -18), (max(heads + [middle]), -18))
    for g, x in zip(data['residuals'], heads):
        line((x, -18), (x, -22))
        y = breaker(x, -22, True)
        line((x, y), (x, -35))
        say(f"{g['code']} 2x{g['amps']} A", x + 3, -25)
        say('30 mA', x + 3, -28.2, size=1.8, layer='A-NIVEL')
        line((min(place[c] for c in g['circuits']), -35), (max(place[c] for c in g['circuits']), -35)) if len(g['circuits']) > 1 else None
        for code in g['circuits']:
            c, x0 = by_code[code], place[code]
            line((x0, -35), (x0, -39))
            y = breaker(x0, -39)
            line((x0, y), (x0, -54))
            say(f"2x{c['breaker']} A", x0 + 2.2, -42)
            say(f"{number(c['wire'])} mm²", x0 + 2.2, -47, size=1.8, layer='A-NIVEL')
            say('Ø20', x0 + 2.2, -50, size=1.8, layer='A-NIVEL')
            say(code, x0, -58.5, 'center', 2.5)
            words, rows = c['name'].split(), ['']
            for word in words:
                if len(rows[-1]) + len(word) > 12 and rows[-1]:
                    rows.append('')
                rows[-1] = f'{rows[-1]} {word}'.strip()
            for n, text in enumerate(rows):
                say(text, x0, -62 - 2.9 * n, 'center', 1.8, 'A-NIVEL')
    right = len(names) * step + 12
    d.path('A-LAMINA', [(-2 * k, -7 * k), (right * k, -7 * k), (right * k, -52.5 * k), (-2 * k, -52.5 * k)], True)
    say('Tablero de distribución', 0, -11, size=1.8, layer='A-NIVEL')
    return d
