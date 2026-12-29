"""Dedicated local-only one-storey documentary specialty draft, not design."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from app.core import large_ifc as core
from app.core.ifc_runtime import IFCWorkerError,_capture_worker,kernel_slot
from app.core.plan_compiler import DISCIPLINES,PAPERS,finite

SCHEMA="large-specialty-draft/v1"
SPACE_SCHEMA="large-specialty-storey-spaces-draft/v1"
MAX_SOURCE=core.MAX_SOURCE
MAX_PACKAGE=48*core.MIB
MAX_CATALOG=2*core.MIB
MAX_CONFIG=4096
WORKER_WALL=90
CAPACITY_POLL=1.0
GUID=re.compile(r"[0-3][0-9A-Za-z_$]{21}\Z")
LEVEL=re.compile(r"[A-Za-z0-9 _.-]{1,40}\Z")
SCALES=(20,25,50,75,100,150,200,250,500)


def validate_request(config):
    keys={"schema","storey_guid","storey_step_id","level","discipline","mode","section_z","band_bottom","band_top","scale","paper","confirm_explicit_storey_scope"}
    if not isinstance(config,dict) or config.get("confirm_explicit_storey_scope") is not True:
        raise ValueError("Confirma alcance exclusivo de elementos directamente contenidos en el nivel IFC explícito.")
    if config.get("schema")==SCHEMA:
        if set(config)!=keys:raise ValueError("Configuración de nivel directo inválida.")
    elif config.get("schema")==SPACE_SCHEMA:
        if set(config)!=keys|{"confirm_explicit_space_ancestry"} or config.get("confirm_explicit_space_ancestry") is not True:
            raise ValueError("Confirma además ascendencia de espacios IFC explícita, única y verificable.")
    else:raise ValueError("Esquema de alcance IFC inválido.")
    if not isinstance(config["storey_guid"],str) or not GUID.fullmatch(config["storey_guid"]) or type(config["storey_step_id"]) is not int or config["storey_step_id"]<=0:
        raise ValueError("Identidad explícita de nivel IFC inválida.")
    if not isinstance(config["level"],str) or not LEVEL.fullmatch(config["level"]):raise ValueError("Nombre de nivel inválido.")
    if not isinstance(config["discipline"],str) or config["discipline"] not in DISCIPLINES-{"arquitectura"} or config["mode"] not in ("section","projection"):
        raise ValueError("Declara especialidad no arquitectónica y modo de geometría existente.")
    z,lo,hi=(config[k] for k in ("section_z","band_bottom","band_top"))
    if not all(finite(v) for v in (z,lo,hi)) or not lo<z<hi or hi-lo>20:
        raise ValueError("Banda y plano de corte explícitos en metros, máximo 20 m.")
    if type(config["scale"]) is not int or config["scale"] not in SCALES or not isinstance(config["paper"],str) or config["paper"] not in PAPERS:
        raise ValueError("Escala/papel no admitidos.")
    return config


def run(name,blob,claimed_sha,config=None,cancel_event=None,*,space_catalog=False):
    if not core.valid_name(name) or not isinstance(blob,(bytes,bytearray)) or not 0<len(blob)<=MAX_SOURCE:
        raise ValueError("Fuente IFC válida de hasta 96 MiB.")
    if not isinstance(claimed_sha,str) or not core.SHA256.fullmatch(claimed_sha) or hashlib.sha256(blob).hexdigest()!=claimed_sha:
        raise ValueError("SHA-256 exacto de fuente no coincide.")
    if type(space_catalog) is not bool or (config is not None and space_catalog):raise ValueError("Catálogo de espacios requiere solicitud independiente.")
    if config is not None:validate_request(config)
    options={"name":name,"source_sha256":claimed_sha,"config":config,"space_catalog":space_catalog}
    payload=json.dumps(options,ensure_ascii=True,allow_nan=False,separators=(",",":"))
    if len(payload)>MAX_CONFIG:raise ValueError("Configuración demasiado extensa.")
    command=[sys.executable,"-E","-s","-B",str(Path(__file__).with_name("large_specialty_worker.py")),str(os.getpid()),payload]
    try:
        with kernel_slot():
            result=_capture_worker(command,blob,WORKER_WALL,1+(MAX_PACKAGE if config is not None else MAX_CATALOG),cancel_event=cancel_event)
        if result[:1]==b"E":
            error=json.loads(result[1:])
            if isinstance(error,dict) and isinstance(error.get("error"),str):raise ValueError(error["error"])
            raise IFCWorkerError("Invalid worker error")
        if config is not None and result[:1]==b"Z":return bytes(result[1:])
        if config is None and result[:1]==b"J":
            data=json.loads(result[1:])
            if isinstance(data,dict):return data
        raise IFCWorkerError("Invalid specialty output")
    except (IFCWorkerError,UnicodeError,RecursionError) as exc:
        raise ValueError("Motor de geometría IFC dedicado no pudo completar el borrador dentro de límites.") from exc
