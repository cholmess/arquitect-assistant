"""Bounded IFC metadata bridge. No geometry or engineering calculations."""
import csv
import io
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from app.core.cad_revision import PLAIN, TOKEN, sha

MAX_IFC_BYTES = 16 * 1024 * 1024
GUID = re.compile(r"[0-3][0-9A-Za-z_$]{21}\Z")


def inspect_spaces(blob):
    if not blob or len(blob) > MAX_IFC_BYTES:
        raise ValueError("IFC vacío o mayor a 16 MB.")
    try:
        child = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("ifc_worker.py"))],
            input=blob, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
            check=False,
        )
        if child.returncode:
            raise ValueError("No se pudo leer el IFC dentro de los límites del lector.")
        data = json.loads(child.stdout)
        if 'error' in data:
            raise ValueError(data['error'])
        return data
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as exc:
        raise ValueError("No se pudo leer el IFC dentro de los límites del lector.") from exc


def _valid(s):
    return (isinstance(s['guid'], str) and GUID.fullmatch(s['guid'])
            and isinstance(s['id'], str) and TOKEN.fullmatch(s['id'])
            and isinstance(s['label'], str) and PLAIN.fullmatch(s['label'])
            and s['label'].strip() == s['label'])


def prepare_ifc(before, after):
    """Use only persistent GlobalId + unchanged unique Name + explicit LongName."""
    a, b = inspect_spaces(before), inspect_spaces(after)
    if a['schema'] != b['schema']:
        raise ValueError("Las dos versiones IFC deben usar el mismo esquema.")
    old, new = a['spaces'], b['spaces']
    ids_a, ids_b = Counter(s['id'] for s in old), Counter(s['id'] for s in new)
    gids_a, gids_b = Counter(s['guid'] for s in old), Counter(s['guid'] for s in new)
    exclusions = []
    maps = []
    for side, rows, ids, gids in [('baseline',old,ids_a,gids_a),('current',new,ids_b,gids_b)]:
        index = {}
        for s in rows:
            reason = ('invalid_metadata' if not _valid(s) else
                      'duplicate_room_name' if ids[s['id']] != 1 else
                      'duplicate_guid' if gids[s['guid']] != 1 else None)
            if reason:
                exclusions.append({'side':side,'reason':reason,**s})
            else:
                index[s['guid']] = s
        maps.append(index)
    x,y = maps
    good_old,good_new,identities = {},{},{}
    # Never infer deletions/additions from records whose counterpart was excluded;
    # never join reused numbers assigned to a different GUID.
    all_a,all_b = {s['guid'] for s in old},{s['guid'] for s in new}
    for guid in sorted(set(x)|set(y)):
        p,q=x.get(guid),y.get(guid)
        if p and q and p['id']==q['id']:
            good_old[p['id']]=p
            good_new[q['id']]=q
            identities[p['id']]={'guid':guid,'baseline_step_id':p['step_id'],'current_step_id':q['step_id']}
        elif p and not q and guid not in all_b and not ids_b[p['id']]:
            good_old[p['id']]=p
        elif q and not p and guid not in all_a and not ids_a[q['id']]:
            good_new[q['id']]=q
        else:
            exclusions.append({'reason':'identity_not_stable','guid':guid,'baseline':p,'current':q})
    if not good_old or not good_new:
        raise ValueError("IFC sin recintos elegibles: requiere GlobalId persistente, Name único y LongName explícito en ambas versiones.")
    def encode(rows):
        out=io.StringIO(newline='')
        writer=csv.writer(out,lineterminator='\n')
        writer.writerow(['id','label'])
        for k,v in sorted(rows.items()):
            writer.writerow([k,v['label']])
        return out.getvalue().encode()
    return encode(good_old),encode(good_new),{
        'kind':'ifc_space_name_longname',
        'baseline_sha256':sha(before),'current_sha256':sha(after),
        'schema':a['schema'],'baseline_spaces':len(old),'current_spaces':len(new),
        'identities':identities,'excluded':exclusions,
        'all_source_ids':sorted(k for k in set(ids_a)|set(ids_b) if isinstance(k,str) and TOKEN.fullmatch(k)),
        'warning':'Confirma que Name representa el identificador de recinto y LongName su etiqueta. No se infieren identidades espaciales ni se revisa geometría.',
    }
