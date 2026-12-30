"""Isolated selected-occurrence mesh preparation from original exact IFC."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import struct
import sys

# Arm before any native imports or input reads, like the existing dedicated
# selected-space worker. No caller-selected executable or inherited site.
if __name__=="__main__":
    try:
        if not (sys.platform.startswith("linux") and len(sys.argv)==3 and sys.argv[1].isdigit()):raise ValueError()
        expected=int(sys.argv[1])
        if expected<=1 or os.getppid()!=expected:raise ValueError()
        if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=expected:raise ValueError()
        resource.setrlimit(resource.RLIMIT_CPU,(75,75))
        resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
    except Exception:sys.exit(70)

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import large_selected_ifc_views as api, large_specialty_worker as dedicated
from app.core.space_membership_worker import worklist
from app.core.space_membership_worklist import MAX_REPORT
from app.core.cad_revision import proposal_id
from app.core.plan_geometry import validate_vertices,cut_triangles,band_outline
from app.core.large_selected_worker_errors import SelectedWorkerRejection

require=api.require


def extract(model,v,wanted):
    """Only represented exact selected original occurrence objects in include."""
    selected=[];omitted=[];elements=[];triangles=segments=0
    def omit(step,reason,n=0):
        omitted.append({**api.ident(wanted[step]),"reason":reason,"mesh_triangles":n})
    for step,m in sorted(wanted.items()):
        entity=model.by_id(step)
        require(entity is not None and entity.is_a()==m["type"] and entity.GlobalId==m["guid"]
                and (entity.Representation is not None)==m["representation_declared"],
                "Selected native entity differs from replayed source evidence.")
        if m["representation_declared"]:selected.append(entity)
        else:omit(step,"no_representation")
    if selected:
        import ifcopenshell.geom
        settings=ifcopenshell.geom.settings()
        settings.set("use-world-coords",True);settings.set("convert-back-units",False)
        iterator=ifcopenshell.geom.iterator(settings,model,1,include=selected)
        by_id={e.id():e for e in selected};seen=set()
        if iterator.initialize():
            while True:
                # Keep shape and its geometry alive during native buffer reads.
                shape=iterator.get();step=shape.id
                require(step in by_id and step not in seen,"Kernel geometry outside exact requested source occurrence set.")
                seen.add(step);verts=shape.geometry.verts;faces=shape.geometry.faces
                require(len(verts)%3==len(faces)%3==0,"Selected native mesh not verifiable.")
                count=len(faces)//3;triangles+=count
                if triangles>api.MAX_TRIANGLES:raise SelectedWorkerRejection("triangle_limit")
                vs=[tuple(verts[i:i+3]) for i in range(0,len(verts),3)]
                fs=[tuple(faces[i:i+3]) for i in range(0,len(faces),3)]
                try:
                    if not vs or not fs or not validate_vertices(vs) or any(
                        not 0<=p<len(vs) for face in fs for p in face
                    ):raise ValueError()
                    low,high=min(p[2] for p in vs),max(p[2] for p in vs)
                    if v["mode"]=="section":
                        z=v["plane_z"];intersects=low-1e-6<=z<=high+1e-6
                        lines,coplanar=cut_triangles(vs,fs,z) if intersects else ([],0)
                    else:
                        lo,hi=v["band_bottom"],v["band_top"];intersects=low<=hi and high>=lo
                        lines=band_outline(vs,fs,lo,hi) if intersects else []
                        coplanar=0
                except MemoryError:raise
                except Exception:
                    omit(step,"unsupported_geometry",count)
                else:
                    segments+=len(lines)
                    if segments>api.MAX_SEGMENTS:raise SelectedWorkerRejection("segment_limit")
                    if lines:
                        elements.append({**api.ident(wanted[step]),"segments":lines,"mesh_triangles":count,
                                         "coplanar_faces_skipped":coplanar})
                    else:omit(step,"outside_declared_cut_or_band" if not intersects else
                              "coplanar_or_no_section" if coplanar else "no_extracted_segments",count)
                if not iterator.next():break
        for e in selected:
            if e.id() not in seen:omit(e.id(),"kernel_no_output")
    require(len(elements)+len(omitted)==len(wanted),"Selected population not accounted.")
    return {"selected_iterator_count":len(selected),"triangles":triangles,"segments":segments,
            "elements":sorted(elements,key=lambda x:x["step_id"]),"omitted":sorted(omitted,key=lambda x:x["step_id"])}


def main():
    options=json.loads(sys.argv[2])
    require(api.work.exact(options,("source","inventory_sha256")) and api.work.exact(options["source"],("name","bytes","sha256"))
            and api.work.digest(options["inventory_sha256"]),"Invalid isolated selected source request.")
    header=sys.stdin.buffer.read(4)
    require(len(header)==4,"Missing bounded declaration framing.")
    size=struct.unpack("!I",header)[0]
    require(0<size<=api.MAX_DECLARATION,"Selected declaration outside local cap.")
    decl=sys.stdin.buffer.read(size);require(len(decl)==size,"Truncated selected declaration.")
    raw=sys.stdin.buffer.read(api.MAX_SOURCE+1);src=api.source(options["source"]["name"],raw)
    require(src==options["source"],"Exact original source changed.")
    require(b"\x00" not in raw and raw.count(b"#")<=dedicated.MAX_MARKERS,"Source STEP markers exceed bound.")
    text=raw.decode("utf-8-sig");del raw
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"),
            "Only exact STEP text admitted.")
    declared=dedicated.declared_step_ids(text)
    import ifcopenshell
    model=ifcopenshell.file.from_string(text);del text
    parsed=model.wrapped_data.entity_names()
    require(len(parsed)==len(declared) and set(parsed)==declared,"Parsed STEP inventory differs.")
    count=len(declared);del declared,parsed
    report=worklist(model,{"filename":src["name"],"sha256":src["sha256"]},count)
    require(len(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode())<=MAX_REPORT,
            "Replayed source worklist exceeds metadata cap.")
    inv=api.work.decode(api.inventory_from_worklist(src,report),api.MAX_INVENTORY);del report
    if inv["inventory_sha256"]!=options["inventory_sha256"]:raise SelectedWorkerRejection("source_inventory_changed")
    c,_,wanted=api.selection(inv,decl)
    result={"schema":api.WORKER,"source":src,"inventory_sha256":inv["inventory_sha256"],
            "declaration_raw":api.work.ident(decl),"source_step_entities":count,
            "unit_evidence_sha256":proposal_id(inv["unit_evidence"]),**extract(model,c["view"],wanted)}
    result["result_sha256"]=proposal_id(result)
    body=api.work.canonical(result)
    if len(body)>api.MAX_REPLY:raise SelectedWorkerRejection("worker_reply_limit")
    sys.stdout.buffer.write(b"J"+body)


if __name__=="__main__":
    try:main()
    except SelectedWorkerRejection as exc:sys.stdout.buffer.write(b"E"+api.work.canonical({"reason_code":exc.reason_code}))
    except MemoryError:sys.stdout.buffer.write(b'E{"reason_code":"memory_error"}')
    except ValueError:sys.stdout.buffer.write(b'E{"reason_code":"worker_rejected"}')
    except Exception:sys.stdout.buffer.write(b'E{"reason_code":"unknown"}')
