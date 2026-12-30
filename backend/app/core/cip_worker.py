"""Private legacy CIP parser process; no network or persistence required."""
import json
import sys


def run():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(30,30))
    resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))
    # Delay native imports until ceilings are installed.
    from pdf_processor import PDFProcessor
    header=json.loads(sys.stdin.buffer.readline(512))
    size=header['size']
    if type(size) is not int or size<0:
        raise ValueError('Tamaño CIP inválido.')
    file_content=sys.stdin.buffer.read(size+1)
    if len(file_content)!=size:
        raise ValueError('Carga CIP incompleta.')
    processor=PDFProcessor()
    filename=header['extension']
    if header['action']=='extract':
        return {'certificate_data':processor.process_file(file_content,filename).model_dump()}
    if header['action']!='validate':
        raise ValueError('Operación CIP inválida.')
    if filename=='.pdf':
        text=processor.extract_text_from_pdf(file_content)
    else:
        text=processor.extract_text_from_image(file_content, "PNG" if filename==".png" else "JPEG")
    valid=processor.validate_certificate_format(text)
    return {'valid':valid,'preview_data':processor.extract_certificate_data(text).model_dump() if valid else {}}


if __name__=='__main__':
    try:
        print(json.dumps(run(),ensure_ascii=False,allow_nan=False))
    except ValueError as exc:
        print(json.dumps({'value_error':str(exc)},ensure_ascii=False))
    except Exception:
        print(json.dumps({'error':'No se pudo procesar el certificado dentro de los límites del lector CIP.'}))
