"""Human-guided alignment of PDF page previews. Visual coordination, not clash detection."""
import base64
import hashlib
import io
import math
from dataclasses import dataclass

import fitz
from PIL import Image, ImageChops, ImageOps

MAX_SIDE = 1800


@dataclass
class Preview:
    image: Image.Image
    png: bytes
    fingerprint: str
    file_sha256: str
    page: int

    def payload(self):
        return {'png_base64': base64.b64encode(self.png).decode('ascii'), 'width': self.image.width,
                'height': self.image.height, 'fingerprint': self.fingerprint, 'file_sha256': self.file_sha256, 'page': self.page}


def render_preview(content: bytes, page_number: int):
    if not content.startswith(b'%PDF-'):
        raise ValueError('Archivo PDF inválido.')
    with fitz.open(stream=content, filetype='pdf') as doc:
        if doc.needs_pass or not 1 <= page_number <= doc.page_count:
            raise ValueError('Página no disponible o PDF protegido.')
        page = doc[page_number - 1]
        width, height = page.rect.width, page.rect.height
        if not (math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0):
            raise ValueError('Tamaño de página inválido.')
        scale = min(3.0, MAX_SIDE/max(width,height))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale,scale), colorspace=fitz.csGRAY, alpha=False)
        image = Image.frombytes('L',(pix.width,pix.height),pix.samples)
        output = io.BytesIO()
        image.save(output, format='PNG')
        png = output.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    fingerprint = hashlib.sha256(f'{digest}:{page_number}:'.encode()+png).hexdigest()
    return Preview(image, png, fingerprint, digest, page_number)


def _points(anchors, size):
    if not isinstance(anchors, list) or len(anchors) != 3:
        raise ValueError('Marca exactamente tres puntos correspondientes en cada plano.')
    points = []
    for point in anchors:
        if (not isinstance(point, list) or len(point) != 2 or any(type(v) not in (float, int) for v in point)
                or any(not math.isfinite(v) or not 0 <= v <= 1 for v in point)):
            raise ValueError('Puntos inválidos; deben estar dentro de la página.')
        points.append(complex(point[0]*size[0], point[1]*size[1]))
    first, second, third = points
    baseline = second-first
    diagonal = math.hypot(*size)
    if abs(baseline) < diagonal*0.08:
        raise ValueError('Los dos primeros puntos están demasiado cerca; usa ejes o esquinas alejados.')
    # Third point must be independent of baseline to expose wrong scale/rotation/alignment.
    altitude = abs(((third-first)/baseline).imag)*abs(baseline)
    if altitude < diagonal*0.04:
        raise ValueError('El tercer punto debe estar claramente fuera de la línea de los dos primeros.')
    return points


def solve_similarity(base_size, moving_size, base_anchors, moving_anchors):
    base = _points(base_anchors,base_size)
    moving = _points(moving_anchors,moving_size)
    factor = (base[1]-base[0])/(moving[1]-moving[0])
    translation = base[0] - factor*moving[0]
    residual = abs(factor*moving[2]+translation-base[2])
    tolerance = max(3.0, math.hypot(*base_size)*0.003)
    if not 0.1 <= abs(factor) <= 10:
        raise ValueError('Escala de alineación fuera del rango visual permitido.')
    if residual > tolerance:
        return {'status':'alignment_rejected','residual_px':round(residual,2),'tolerance_px':round(tolerance,2),
                'reason':'El tercer punto no coincide con la transformación; revisa nivel, escala y puntos correspondientes.'}
    # PIL transform maps output/base coordinates back to input/moving coordinates.
    inverse = 1/factor
    shift = -translation/factor
    inverse_affine = (inverse.real,-inverse.imag,shift.real,inverse.imag,inverse.real,shift.imag)
    return {'status':'alignment_preview_ready','residual_px':round(residual,2),'tolerance_px':round(tolerance,2),
            'scale':round(abs(factor),6),'rotation_deg':round(math.degrees(math.atan2(factor.imag,factor.real)),3),
            'inverse_affine':inverse_affine}


def overlay_previews(base, moving, base_anchors, moving_anchors, base_fingerprint, moving_fingerprint):
    if base.fingerprint != base_fingerprint or moving.fingerprint != moving_fingerprint:
        raise ValueError('Los planos o páginas han cambiado; vuelve a cargar las vistas y marcar los puntos.')
    result = solve_similarity(base.image.size,moving.image.size,base_anchors,moving_anchors)
    result.update({'base_fingerprint':base.fingerprint,'moving_fingerprint':moving.fingerprint,
                   'base_file_sha256':base.file_sha256,'moving_file_sha256':moving.file_sha256,
                   'base_page':base.page,'moving_page':moving.page,'base_anchors':base_anchors,'moving_anchors':moving_anchors,
                   'limitations':['Superposición 2D de páginas rasterizadas; requiere inspección humana.',
                                  'El tercer punto solo comprueba la alineación local; no verifica correspondencia global, cotas, geometría real, interferencias físicas ni normativa.',
                                  'No se infieren dimensiones constructivas del tamaño de píxel.']})
    if result['status'] != 'alignment_preview_ready':
        return result
    warped = moving.image.transform(base.image.size,Image.Transform.AFFINE,result.pop('inverse_affine'),resample=Image.Resampling.BILINEAR,fillcolor=255)
    b = ImageOps.colorize(base.image,black=(20,65,230),white='white')
    m = ImageOps.colorize(warped,black=(230,85,20),white='white')
    merged = ImageChops.multiply(b,m)
    buffer=io.BytesIO(); merged.save(buffer,format='PNG')
    result['png_base64']=base64.b64encode(buffer.getvalue()).decode('ascii')
    result['width'],result['height']=merged.size
    return result
