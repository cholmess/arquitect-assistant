"""Publish exact synthetic LUMEN replay assets; no real/customer inputs or network.

Run locally from repository root with backend dependencies installed. The
explicit confirmation in this script applies solely to the reviewed public
synthetic fixture; this is not an authorization or automatic operator workflow.
"""
import copy
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import fitz

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from tests.test_documentary_work_order import lumen
from app.core import documentary_work_order as op
from check_office_from_scratch import STATIC_ZIP

OUT=ROOT/"frontend/public/demo/assets/documentary"


def generate():
    raw,files=lumen()
    exact_plan=op.plan(raw,files)
    plan=json.loads(exact_plan)
    assert plan["status"]=="ready_for_exact_derivative_confirmation"
    # Distinct blocked recipe, same source originals, only mapping declaration changed.
    blocked=copy.deepcopy(json.loads(raw))
    blocked["work_order_id"]="LUMEN-sin-vinculo"
    missing=b"canonical_id,field,sheet_id,sheet_revision\nLUM-CTRL-08,modelo_controlador,,\n"
    blocked["sources"]["change_sheet_mapping"]={"name":"mapping.csv",**op.ident(missing)}
    blocked_bytes=op.plan(op.canonical(blocked),{**files,"mapping.csv":missing})
    blocked_plan=json.loads(blocked_bytes)
    assert blocked_plan["status"]=="blocked_manual_review_required"
    archive,receipt=op.execute(raw,files,exact_plan,plan["confirmation_sha256"])
    assert receipt["status"]=="human_drawing_review_required" and receipt["counts"]["drawing_content_reviewed"]==0
    assert receipt["package"]==op.ident(archive)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        ledger=z.read("expediente-cambio.json")
        with zipfile.ZipFile(io.BytesIO(z.read("cierre-documental.zip"))) as closure:
            csv=closure.read("copies/cotizacion-lumen.csv")
    # Exact source page raster, not invented content, for the manual observation.
    with fitz.open(stream=files["laminas-lumen.pdf"],filetype="pdf") as pdf:
        text=pdf[0].get_text()
        assert "DEMO-PRISMA-4" in text and "LUM-E101" in text
        pix=pdf[0].get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False)
        page_png=pix.tobytes("png")
    values={"source-lumen.zip":STATIC_ZIP.read_bytes(),"orden.json":raw,"plan.json":exact_plan,"plan-bloqueado.json":blocked_bytes,"paquete-revision-documental.zip":archive,"recibo-operador.json":op.canonical(receipt),"expediente-cambio.json":ledger,"cotizacion-original.csv":files["cotizacion-lumen.csv"],"cotizacion-copia.csv":csv,"lamina-original-p1.png":page_png}
    OUT.mkdir(parents=True,exist_ok=True)
    for name,b in values.items():(OUT/name).write_bytes(b)
    summary={"schema":"edivetra-static-documentary-witness/v1","synthetic":True,"precomputed":True,"live_processing":False,"source":{"repository_path":"frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip",**op.ident(values["source-lumen.zip"])},"case":"LUMEN 12","change":json.loads(raw)["contract"]["changes"][0],"counts":receipt["counts"],"plan_status":plan["status"],"blocked_status":blocked_plan["status"],"receipt_status":receipt["status"],"professional_approval":False,"submission_performed":False,"drawing_content_reviewed":False,"manual_observation":{"page":1,"sheet":"LUM-E101","revision":"D","visible_original_literal":"DEMO-PRISMA-4","expected_literal":"DEMO-PRISMA-5","automated_detection":False},"artifacts":{n:op.ident(b) for n,b in values.items()}}
    (OUT/"manifest.json").write_bytes(op.canonical(summary))
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=="__main__":generate()
