"""Build the fictional permit file: a house with faults, a certificate and an acta.

    python scripts/generate_expediente_example.py           # rewrite the files
    python scripts/generate_expediente_example.py --check   # verify the committed files

Everything is invented. No municipality, person or address is real, and both
documents say so on the page. The house is the two-storey example without one
bedroom window and with one room unnamed, so that the review has work to do.
"""
import argparse
import textwrap
from pathlib import Path

import fitz
import ifcopenshell
import ifcopenshell.api.root

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'frontend/public/examples/casa-dos-pisos/casa-dos-pisos.ifc'
OUT = ROOT / 'frontend/public/examples/expediente'
BANNER = 'DOCUMENTO FICTICIO PARA PROBAR LA APLICACIÓN. NO LO EMITIÓ NINGUNA MUNICIPALIDAD.'

CERTIFICATE = ['CERTIFICADO DE INFORMACIONES PREVIAS', 'Certificado N° 1000/2026', 'Municipalidad de Ejemplo (ficticia), Dirección de Obras Municipales', 'Fecha: 2 de noviembre de 2026', '',
               'Comuna: Ejemplo', 'Dirección: Calle Inventada 123', 'Rol: 00000-000', 'Zona: Z-1', '',
               'NORMAS URBANÍSTICAS', 'Superficie del terreno: 361,00 m2', 'Altura máxima: 9,00 m', 'Coeficiente de constructibilidad: 0,60', 'Porcentaje de ocupación: 40%', 'Antejardín: 3,00 m', 'Rasante: 70°', 'Ancho entre líneas oficiales: 12,00 m']

ACTA = ['MUNICIPALIDAD DE EJEMPLO (FICTICIA)', 'DIRECCIÓN DE OBRAS MUNICIPALES', '', 'ACTA DE OBSERVACIONES N° 45/2026', 'Expediente N° 312/2026', 'Fecha: 15 de diciembre de 2026', 'Propiedad: Calle Inventada 123', '',
        'Revisados los antecedentes, se formulan las siguientes observaciones:', '', 'I. PLANOS',
        '1. Antejardín: el proyecto considera 3,00 m. Por enfrentar una vía colectora, el plan regulador exige un mínimo de 5,00 m. Corregir el emplazamiento.',
        '2. Dormitorio 2 no cuenta con ventana que permita luz y aire desde el exterior. Art. 4.1.2 de la OGUC.',
        '3. La fachada con vano hacia el deslinde poniente no cumple el distanciamiento mínimo de la tabla del artículo 2.6.3 de la OGUC.',
        '4. Falta indicar el acceso peatonal y el acceso vehicular en el plano de emplazamiento. Art. 5.1.6 N° 7.',
        '5. Falta indicar el destino de un recinto del segundo piso.',
        '6. Aclarar la altura libre de piso a cielo de los dormitorios. Art. 4.1.1.', '',
        'II. ANTECEDENTES',
        '7. Falta la individualización del propietario en la viñeta de los planos.',
        '8. Adjuntar la patente vigente del arquitecto.',
        '9. Acompañar el certificado de factibilidad de agua potable y alcantarillado.',
        '10. Aclarar cómo se conducen las aguas lluvias dentro del predio.', '',
        'El interesado dispone de un plazo de 60 días para subsanar o aclarar las observaciones (art. 1.4.9 de la OGUC).', '', 'Director de Obras Municipales (personaje ficticio)']


def house():
    """Deterministic: it only removes things from a committed model."""
    f = ifcopenshell.open(str(SOURCE))
    window = next(w for w in f.by_type('IfcWindow') if w.Name == 'Muro norte P2 ventana 1')
    ifcopenshell.api.root.remove_product(f, product=window.FillsVoids[0].RelatingOpeningElement)
    ifcopenshell.api.root.remove_product(f, product=window)
    next(s for s in f.by_type('IfcSpace') if s.Name == '205').LongName = None
    f.by_type('IfcProject')[0].Name = 'Casa Inventada (ficticia)'
    f.header.file_name.name = 'casa-con-observaciones.ifc'
    return f.to_string().encode()


def page(lines):
    with fitz.open() as doc:
        sheet, y = doc.new_page(width=612, height=792), 90
        sheet.insert_text((60, 46), BANNER, fontsize=8.5, fontname='hebo', color=(.72, .2, .13))
        sheet.draw_line((60, 54), (552, 54), color=(.72, .2, .13), width=.6)
        for n, line in enumerate(lines):
            strong = line.isupper() or n == 0
            for part in textwrap.wrap(line, 92 if not strong else 70) or ['']:
                sheet.insert_text((60, y), part, fontsize=12 if strong else 10.5, fontname='hebo' if strong else 'helv')
                y += 15
            y += 3
        doc.set_metadata({'title': 'Documento ficticio', 'creator': 'Ejemplo'})
        return doc.tobytes(garbage=3, deflate=True, no_new_id=True)


def words(data):
    with fitz.open(stream=data, filetype='pdf') as doc:
        return [p.get_text() for p in doc]


def files():
    return {'casa-con-observaciones.ifc': house(), 'certificado-ficticio.pdf': page(CERTIFICATE), 'acta-ficticia.pdf': page(ACTA)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    made = files()
    if parser.parse_args().check:
        for name, data in made.items():
            old = (OUT / name).read_bytes()
            same = old == data if name.endswith('.ifc') else words(old) == words(data)
            assert same, f'{name} differs from its generator'
        print('PASS: permit file example matches its generator')
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in made.items():
        (OUT / name).write_bytes(data)
        print(OUT / name, len(data))


if __name__ == '__main__':
    main()
