"""Exact public original neutral starter ZIP; stdlib check, no native workers."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RELATIVE=Path('examples/neutral-stationery')
NAME='edivetra-papeleria-neutra.zip'
MAX_ZIP=256*1024
PINS={
    'LEEME.md':(3462,'6d6f56dcf5d0eecb2281f4f4969ae4e58cd2e9ce76cc6b57b6b5f4d5211b860d'),
    'edivetra-neutral-a1.dxf':(27550,'05b5f0dac82e475480a900b5239f4931eeb32064f97e4137a2a8811f2353da6b'),
    'edivetra-neutral-a2.dxf':(27570,'23906305e5cc320c3f5294af2a0d0a17477aaf57373fdd99ed5114593dc8f233'),
    'edivetra-neutral-a3-block.dxf':(26875,'3f30fbc1cc2b8cdf6ba191bbcae0e12f7cdb4f65347c72942860df153de37f1b'),
    'edivetra-neutral-a3.dxf':(27552,'8e3122a8f8ae60a8d04c290a2e7d64d8fe9f7a7717e11e7db96edfec87ab74b1'),
    'manifest.json':(18796,'3ed6b3426267d61ee9909d2d83c790ed928422f4be40b7d88c0f451e5bd473f0'),
}
ZIP_PIN=(132521,'40abda02972ea4ee3923c65e53bacc871193701274e57548368ef0783187323f')
# Same explicitly fixed metadata/order generator as existing public training ZIPs.
deterministic_zip=runpy.run_path(str(ROOT/'scripts/check_native_training_downloads.py'))['deterministic_zip']


def sha(b):return hashlib.sha256(b).hexdigest()
def ident(b):return {'bytes':len(b),'sha256':sha(b)}
def require(ok,msg):
    if not ok:raise ValueError(msg)


def validate_members(files):
    require(tuple(sorted(files))==tuple(PINS),'Neutral starter member inventory differs')
    for name,raw in files.items():require((len(raw),sha(raw))==PINS[name],'Neutral starter member differs: '+name)
    d=json.loads(files['manifest.json'])
    require(set(d)=={'schema','kind','templates','source_only','operator_confirmation_performed','plan_performed','professional_approval','limitations'}
            and d['schema']=='edivetra-neutral-stationery-starter/v1' and d['kind']=='original_synthetic_blank_stationery' and d['source_only'] is True
            and all(d[k] is False for k in ('operator_confirmation_performed','plan_performed','professional_approval')),'Starter is not unconfirmed original-only data')
    require(len(d['templates'])==4 and {x['name'] for x in d['templates']}=={k for k in PINS if k.endswith('.dxf')},'Unexpected original template inventory')
    for t in d['templates']:
        req=t['selection_candidate'];place=t['placement_candidate'];combined=t['compatible_route']=='combined_native_paper'
        require(t['professional_approval'] is False and t['sha256']==sha(files[t['name']])==req['source_sha256'] and t['bytes']==len(files[t['name']]),'Template/source identity differs')
        require(req['schema']==('office-native-titleblock-combined/v1' if combined else 'office-native-titleblock/v1')
                and req['confirm_blank_stationery'] is False and req['confirm_paper_mm'] is False and place['confirm_reserved_area'] is False
                and all(set(f)=={'tag','role'} for f in req['fields']) and len(req['fields'])==(13 if combined else 12), 'Unexpected preconfirmed or valued selection')
        if combined:require(req['confirm_standard_font_substitution'] is False and req['confirm_discard_xdata'] is False,'Unexpected combined confirmation')
        else:require(t['compatible_route']=='block_only' and t['name']=='edivetra-neutral-a3-block.dxf','Unexpected block-only template')
    require(b'confirmation_sha256' not in files['manifest.json'],'Starter manifest contains confirmation digest')


def verify(raw):
    require(type(raw) is bytes and 0<len(raw)<=MAX_ZIP and (len(raw),sha(raw))==ZIP_PIN,'Neutral starter archive bytes differ from reviewed pin')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(tuple(z.namelist())==tuple(PINS),'Neutral starter ZIP inventory differs')
        require(all(i.file_size<=MAX_ZIP and i.compress_type==zipfile.ZIP_STORED and i.flag_bits==0 and i.date_time==(1980,1,1,0,0,0)
                    and i.create_system==3 and i.external_attr==0o100600<<16 for i in z.infolist()),'Neutral starter ZIP metadata differs')
        require(z.testzip() is None,'Neutral starter ZIP CRC differs')
        files={n:z.read(n) for n in PINS}
    validate_members(files);require(deterministic_zip(files)==raw,'Neutral starter ZIP not deterministic')
    return {**ident(raw),'members':{n:ident(b) for n,b in files.items()}}


def read_sources(root=ROOT):
    directory=root/RELATIVE
    require(directory.is_dir() and not directory.is_symlink() and {p.name for p in directory.iterdir()}==set(PINS),'Neutral starter original inventory differs')
    files={}
    for name,(size,_) in PINS.items():
        p=directory/name;require(p.is_file() and not p.is_symlink() and p.stat().st_size==size,'Original starter size differs')
        files[name]=p.read_bytes()
    validate_members(files);return files


def verify_directory(public):
    directory=public/RELATIVE
    require(directory.is_dir() and not directory.is_symlink() and {p.name for p in directory.iterdir()}=={NAME},'Neutral starter static download inventory differs')
    path=directory/NAME;require(path.is_file() and not path.is_symlink() and path.stat().st_size==ZIP_PIN[0],'Neutral starter static download missing or wrong size')
    return verify(path.read_bytes())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--generate',type=Path,help='Write exact ZIP to a new file, never overwrite');p.add_argument('--check-build',action='store_true');a=p.parse_args()
    try:
        raw=deterministic_zip(read_sources());expected=verify(raw)
        require(verify_directory(ROOT/'frontend/public')==expected,'Static ZIP differs from original source files')
        if a.generate is not None:
            with a.generate.open('xb') as f:f.write(raw)
        if a.check_build:require(verify_directory(ROOT/'frontend/build')==expected,'Built starter differs')
        print(json.dumps(expected,indent=2))
    except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile) as exc:p.exit(1,'Neutral starter verification failed: '+str(exc)[:200]+'\n')
    return 0


if __name__=='__main__':sys.exit(main())
