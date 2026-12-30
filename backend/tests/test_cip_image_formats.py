import io
import pytest
from PIL import Image
from app.core.pdf_processor import PDFProcessor

def image_bytes(fmt):
    with Image.new("RGB",(10,10),"white") as image:
        stream=io.BytesIO();image.save(stream,format=fmt);return stream.getvalue()

def test_only_jpeg_png_and_declared_extension(monkeypatch):
    calls=[]
    monkeypatch.setattr("pytesseract.image_to_string",lambda image,lang,timeout: calls.append(image.format) or "synthetic")
    parser=PDFProcessor()
    assert parser.extract_text_from_image(image_bytes("PNG"),"PNG")=="synthetic"
    assert parser.extract_text_from_image(image_bytes("JPEG"),"JPEG")=="synthetic"
    with pytest.raises(ValueError):parser.extract_text_from_image(image_bytes("PNG"),"JPEG")
    with pytest.raises(ValueError):parser.extract_text_from_image(image_bytes("GIF"))
    with pytest.raises(ValueError):parser.extract_text_from_image(image_bytes("TIFF"),"PNG")
    assert calls==["PNG","JPEG"]
