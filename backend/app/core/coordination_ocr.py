"""Resource-bounded local OCR for scanned PDF pages; no external document transfer."""
from collections import defaultdict
from math import sqrt

import fitz
import pytesseract
from PIL import Image
from pytesseract import Output

MAX_OCR_PAGES = 8
MAX_PIXELS = 9_000_000
MAX_SIDE = 4000
OCR_TIMEOUT_SECONDS = 12


def available_language():
    langs = set(pytesseract.get_languages(config=''))
    for language in ('spa+eng', 'spa', 'eng'):
        if all(part in langs for part in language.split('+')):
            return language
    return None


def extract_ocr_lines(page, language):
    """Return OCR lines, coordinates in unrotated PDF points and word confidence minimum."""
    rect = page.rect
    if rect.width <= 0 or rect.height <= 0:
        return []
    scale = min(2.5, MAX_SIDE/max(rect.width, rect.height), sqrt(MAX_PIXELS/(rect.width*rect.height)))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False)
    if pix.width * pix.height > MAX_PIXELS + 2 * MAX_SIDE:
        raise ValueError('Raster OCR supera el límite de tamaño.')
    image = Image.frombytes('L', (pix.width, pix.height), pix.samples)
    data = pytesseract.image_to_data(image, lang=language, config='--psm 11', output_type=Output.DICT, timeout=OCR_TIMEOUT_SECONDS)
    grouped = defaultdict(list)
    for i, word in enumerate(data['text']):
        if not word.strip():
            continue
        try:
            confidence = float(data['conf'][i])
        except (ValueError, TypeError):
            continue
        if confidence < 0:
            continue
        x, y = data['left'][i], data['top'][i]
        grouped[(data['block_num'][i], data['par_num'][i], data['line_num'][i])].append((word, x, y, x+data['width'][i], y+data['height'][i], confidence))
    lines = []
    for words in grouped.values():
        bounds = fitz.Rect(min(w[1] for w in words)/scale + rect.x0, min(w[2] for w in words)/scale + rect.y0,
                           max(w[3] for w in words)/scale + rect.x0, max(w[4] for w in words)/scale + rect.y0)
        bounds = bounds * page.derotation_matrix
        lines.append((' '.join(w[0] for w in words), [round(v, 2) for v in bounds], round(min(w[5] for w in words), 1)))
    return lines
