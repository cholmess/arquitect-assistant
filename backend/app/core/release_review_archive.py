"""Read-only replay of exact deterministic review ZIP, never approval."""
import io,json,struct,zipfile
from app.core import release_review_package as package,release_ledger as ledger,release_closure as closure

MAX_ARCHIVE=package.MAX_PACKAGE
MAX_MANIFEST=32*1024

def require(ok,msg):
    if not ok:raise ValueError(msg)

def members(raw):
    require(isinstance(raw,bytes) and 22<len(raw)<=MAX_ARCHIVE,"Paquete de revisión fuera de límites.")
    end=len(raw)-22
    require(raw[end:end+4]==b"PK\x05\x06","Directorio ZIP no admitido.")
    disk,first,n,total,size,offset,comment=struct.unpack_from("<4H2LH",raw,end+4)
    require(disk==first==comment==0 and n==total==7 and 0<size<=4096 and offset+size==end,"Directorio ZIP no admitido.")
    bounds=(*package.LIMITS,package.MAX_CHECKLIST,MAX_MANIFEST)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            require(tuple(i.filename for i in infos)==package.ALL_MEMBERS,"Inventario ZIP exacto no coincide.")
            pos=0
            for i,limit in zip(infos,bounds):
                require(i.header_offset==pos and i.compress_type==zipfile.ZIP_STORED and i.flag_bits==0 and not i.extra and not i.comment
                        and 0<i.file_size<=limit and i.file_size==i.compress_size,"Miembro ZIP no admitido.")
                require(pos+30<=offset and raw[pos:pos+4]==b"PK\x03\x04","Cabecera local ZIP inválida.")
                _,flags,method,_,_,crc,compressed,uncompressed,name_len,extra_len=struct.unpack_from("<5H3I2H",raw,pos+4)
                name=i.filename.encode("ascii");start=pos+30+name_len+extra_len
                require(flags==method==extra_len==0 and name_len==len(name) and raw[pos+30:pos+30+name_len]==name
                        and crc==i.CRC and compressed==uncompressed==i.file_size and start+i.file_size<=offset,"Miembro local ZIP contradictorio.")
                pos=start+i.file_size
            require(pos==offset and sum(i.file_size for i in infos)<=MAX_ARCHIVE,"ZIP contiene registros o bytes no declarados.")
            return {i.filename:z.read(i) for i in infos}
    except (zipfile.BadZipFile,RuntimeError,struct.error) as e:raise ValueError("ZIP de revisión inválido.") from e

def replay(raw):
    parts=members(raw)
    # The deterministic original writer rebuilds the ledger, pending human
    # CSV, self-hashes and every exact byte of the seven-member envelope.
    generated=package.build(*(parts[n] for n in package.INPUT_MEMBERS))
    require(raw==generated,"El paquete no coincide con la reproducción exacta vigente; conserva el original y solicita una nueva emisión de revisión.")
    m=json.loads(parts[package.MANIFEST_NAME])
    report={"schema":"release-review-archive-replay/v1","status":"review_archive_reproduced_blocked" if m["status"]=="documentary_review_blocked" else "review_archive_reproduced_pending",
            "archive_sha256":closure.sha(raw),"archive_bytes":len(raw),"package_manifest_sha256":m["package_manifest_sha256"],"ledger_manifest_sha256":m["ledger_manifest_sha256"],
            "exact_archive_bytes_reproduced":True,"counts":m["counts"],"members":[{"name":n,"bytes":len(parts[n]),"sha256":closure.sha(parts[n])} for n in package.ALL_MEMBERS],
            "gate_originals_reread":False,"current_project_revision_verified":False,"authorship_authenticated":False,"professional_approval":False,"submission_performed":False,
            "limitations":["Sólo se reprodujo el paquete aportado; no se autentica al emisor ni se verifica vigencia del proyecto.",
                           "No se aportan ni releen los PDF/DXF originales vinculados por el control. No se revisó contenido de planos.",
                           "El estado bloqueado o pendiente se conserva; no se adjunta, aprueba ni presenta automáticamente."]}
    report["replay_sha256"]=ledger.digest(report)
    return report
