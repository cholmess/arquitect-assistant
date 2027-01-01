"""Rules of a place: what its region fixes by law and what its certificate declares.

Zoning plans have no common machine-readable source, so nothing about a zone is
guessed: it comes from the certificate (CIP) the architect uploads, each figure
with the line it was read from, and it is only used once they confirm it.
"""
import re
import unicodedata

from app.core.pdf_processor import PDFProcessor, parse_chilean_number
from app.core.site_sheet import REGIONS

MAX_FILE = 10 * 1024 * 1024
COMUNAS = {
    'Arica y Parinacota': 'Arica, Camarones, Putre, General Lagos',
    'Tarapacá': 'Iquique, Alto Hospicio, Pozo Almonte, Camiña, Colchane, Huara, Pica',
    'Antofagasta': 'Antofagasta, Mejillones, Sierra Gorda, Taltal, Calama, Ollagüe, San Pedro de Atacama, Tocopilla, María Elena',
    'Atacama': 'Copiapó, Caldera, Tierra Amarilla, Chañaral, Diego de Almagro, Vallenar, Alto del Carmen, Freirina, Huasco',
    'Coquimbo': 'La Serena, Coquimbo, Andacollo, La Higuera, Paihuano, Vicuña, Illapel, Canela, Los Vilos, Salamanca, Ovalle, Combarbalá, Monte Patria, Punitaqui, Río Hurtado',
    'Valparaíso': 'Valparaíso, Casablanca, Concón, Juan Fernández, Puchuncaví, Quintero, Viña del Mar, Isla de Pascua, Los Andes, Calle Larga, Rinconada, San Esteban, La Ligua, Cabildo, Papudo, Petorca, Zapallar, '
                  'Quillota, La Calera, Hijuelas, La Cruz, Nogales, San Antonio, Algarrobo, Cartagena, El Quisco, El Tabo, Santo Domingo, San Felipe, Catemu, Llaillay, Panquehue, Putaendo, Santa María, Quilpué, Limache, Olmué, Villa Alemana',
    'Metropolitana': 'Santiago, Cerrillos, Cerro Navia, Conchalí, El Bosque, Estación Central, Huechuraba, Independencia, La Cisterna, La Florida, La Granja, La Pintana, La Reina, Las Condes, Lo Barnechea, Lo Espejo, Lo Prado, Macul, Maipú, '
                     'Ñuñoa, Pedro Aguirre Cerda, Peñalolén, Providencia, Pudahuel, Quilicura, Quinta Normal, Recoleta, Renca, San Joaquín, San Miguel, San Ramón, Vitacura, Puente Alto, Pirque, San José de Maipo, Colina, Lampa, Tiltil, '
                     'San Bernardo, Buin, Calera de Tango, Paine, Melipilla, Alhué, Curacaví, María Pinto, San Pedro, Talagante, El Monte, Isla de Maipo, Padre Hurtado, Peñaflor',
    "O'Higgins": 'Rancagua, Codegua, Coinco, Coltauco, Doñihue, Graneros, Las Cabras, Machalí, Malloa, Mostazal, Olivar, Peumo, Pichidegua, Quinta de Tilcoco, Rengo, Requínoa, San Vicente de Tagua Tagua, Pichilemu, La Estrella, Litueche, '
                 'Marchigüe, Navidad, Paredones, San Fernando, Chépica, Chimbarongo, Lolol, Nancagua, Palmilla, Peralillo, Placilla, Pumanque, Santa Cruz',
    'Maule': 'Talca, Constitución, Curepto, Empedrado, Maule, Pelarco, Pencahue, Río Claro, San Clemente, San Rafael, Cauquenes, Chanco, Pelluhue, Curicó, Hualañé, Licantén, Molina, Rauco, Romeral, Sagrada Familia, Teno, Vichuquén, '
             'Linares, Colbún, Longaví, Parral, Retiro, San Javier, Villa Alegre, Yerbas Buenas',
    'Ñuble': 'Chillán, Bulnes, Chillán Viejo, El Carmen, Pemuco, Pinto, Quillón, San Ignacio, Yungay, Quirihue, Cobquecura, Coelemu, Ninhue, Portezuelo, Ránquil, Treguaco, San Carlos, Coihueco, Ñiquén, San Fabián, San Nicolás',
    'Biobío': 'Concepción, Coronel, Chiguayante, Florida, Hualpén, Hualqui, Lota, Penco, San Pedro de la Paz, Santa Juana, Talcahuano, Tomé, Lebu, Arauco, Cañete, Contulmo, Curanilahue, Los Álamos, Tirúa, Los Ángeles, Antuco, Cabrero, Laja, '
              'Mulchén, Nacimiento, Negrete, Quilaco, Quilleco, San Rosendo, Santa Bárbara, Tucapel, Yumbel, Alto Biobío',
    'La Araucanía': 'Temuco, Carahue, Cunco, Curarrehue, Freire, Galvarino, Gorbea, Lautaro, Loncoche, Melipeuco, Nueva Imperial, Padre Las Casas, Perquenco, Pitrufquén, Pucón, Saavedra, Teodoro Schmidt, Toltén, Vilcún, Villarrica, Cholchol, '
                    'Angol, Collipulli, Curacautín, Ercilla, Lonquimay, Los Sauces, Lumaco, Purén, Renaico, Traiguén, Victoria',
    'Los Ríos': 'Valdivia, Corral, Lanco, Los Lagos, Máfil, Mariquina, Paillaco, Panguipulli, La Unión, Futrono, Lago Ranco, Río Bueno',
    'Los Lagos': 'Puerto Montt, Calbuco, Cochamó, Fresia, Frutillar, Los Muermos, Llanquihue, Maullín, Puerto Varas, Castro, Ancud, Chonchi, Curaco de Vélez, Dalcahue, Puqueldón, Queilén, Quellón, Quemchi, Quinchao, Osorno, Puerto Octay, '
                 'Purranque, Puyehue, Río Negro, San Juan de la Costa, San Pablo, Chaitén, Futaleufú, Hualaihué, Palena',
    'Aysén': 'Coyhaique, Lago Verde, Aysén, Cisnes, Guaitecas, Cochrane, O\'Higgins, Tortel, Chile Chico, Río Ibáñez',
    'Magallanes': 'Punta Arenas, Laguna Blanca, Río Verde, San Gregorio, Cabo de Hornos, Antártica, Porvenir, Primavera, Timaukel, Natales, Torres del Paine',
}


def plain(value):
    value = unicodedata.normalize('NFD', str(value or '').lower())
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in value if not unicodedata.combining(c))).split())


PLACES = {plain(name): (name.strip(), region) for region, names in COMUNAS.items() for name in names.split(',')}


def place(comuna='', address=''):
    """(commune, region) named by the person; the address only when it ends in one."""
    found = PLACES.get(plain(comuna))
    if not found and not plain(comuna):
        parts = [plain(p) for p in re.split(r'[,;\n]', address or '') if plain(p)]
        found = next((PLACES[p] for p in reversed(parts[1:]) if p in PLACES), None)
    return found or (None, None)


# Figures of the lot that the general reader of certificates does not cover.
NUMBER = r'(\d{1,3}(?:[.,]\d{1,2})?)'
EXTRA = {
    'front': ('Antejardín', 'm', re.compile(r'^\W*antejard[ií]n(?:\s+m[ií]nimo)?\s*(?:\(m\))?\s*:\s*' + NUMBER + r'\s*(?:m|mts?|metros)?\.?\s*$', re.I)),
    'setback': ('Distanciamiento mínimo a deslindes', 'm', re.compile(r'^\W*distanciamientos?(?:\s+m[ií]nimos?)?(?:\s+a\s+(?:los\s+)?deslindes?)?\s*:\s*' + NUMBER + r'\s*(?:m|mts?|metros)?\.?\s*$', re.I)),
    'angle': ('Rasante', '°', re.compile(r'^\W*rasantes?\s*:\s*' + NUMBER + r'\s*(?:°|º|grados)?\s*$', re.I)),
    'street': ('Ancho entre líneas oficiales', 'm', re.compile(r'^\W*(?:ancho|distancia)\s+entre\s+l[ií]neas\s+oficiales\s*:\s*' + NUMBER + r'\s*(?:m|mts?|metros)?\.?\s*$', re.I)),
}
RANGE = {'front': (0, 50), 'setback': (0, 50), 'angle': (1, 89), 'street': (2, 200)}
GENERAL = {'superficie_terreno': ('area_m2', 'Superficie del terreno', 'm²'), 'altura_maxima': ('height_m', 'Altura máxima', 'm'),
           'coeficiente_constructibilidad': ('far', 'Coeficiente de constructibilidad', ''), 'porcentaje_ocupacion': ('occupancy_pct', 'Ocupación de suelo', '%')}


def certificate(blob, name):
    """Candidates read from a certificate, each with its page and literal line."""
    if not blob or len(blob) > MAX_FILE:
        raise ValueError('El certificado está vacío o supera 10 MB.')
    reader = PDFProcessor()
    data = reader.extract_file(blob, name)
    if data is None:
        raise ValueError('El documento no parece ser un Certificado de Informaciones Previas.')
    rows, extra = [], data.additional_data
    for field, (key, label, unit) in GENERAL.items():
        seen, value = extra['numeric_evidence'].get(field) or [], getattr(data, field)
        if seen or value is not None:
            line = next((e for e in seen if e.get('value') == value), seen[0] if seen else {})
            rows.append({'key': key, 'label': label, 'unit': unit, 'value': value, 'page': line.get('page'), 'literal': (line.get('literal') or '')[:200],
                         'issue': extra['numeric_extraction_issues'].get(field, '')})
    lines = [line for line in (data.raw_text or '').splitlines() if len(line) < 200]
    for key, (label, unit, pattern) in EXTRA.items():
        hits = [(line.strip(), parse_chilean_number(m.group(1), field='x')) for line in lines for m in [pattern.match(line)] if m]
        hits = [h for h in hits if RANGE[key][0] <= h[1] <= RANGE[key][1]]
        if hits:
            same = len({v for _, v in hits}) == 1
            rows.append({'key': key, 'label': label, 'unit': unit, 'value': hits[0][1] if same else None, 'page': None, 'literal': hits[0][0], 'issue': '' if same else 'El certificado trae valores distintos.'})
    more = reader.extract_additional_data(data.raw_text or '')
    source = ' '.join(v for v in ('CIP', more.get('certificate_number') and 'N° ' + more['certificate_number'], more.get('certificate_date') and 'de ' + more['certificate_date'].replace(' ', ' de ')) if v)
    return {'rows': rows, 'comuna': data.comuna, 'address': data.direccion, 'zone': data.zona, 'rol': data.rol, 'owner': data.nombre_propietario, 'source': source}


def norms(comuna='', address='', blob=None, name=''):
    read = certificate(blob, name) if blob else None
    found = place(comuna, address)
    if not found[0] and read:
        found = place(read['comuna'] or '', read['address'] or '')
    return {'comuna': found[0], 'region': found[1], 'angle_deg': REGIONS.get(found[1]), 'certificate': read}
