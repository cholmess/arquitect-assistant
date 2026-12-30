"""Public synthetic training inputs; no private fixtures or preconfirmation."""
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import ezdxf
import fitz
import ifcopenshell
import pytest

from app.core import declared_ifc_native as op

SCRIPT=Path(__file__).resolve().parents[2]/"scripts"/"generate_mixed_native_training.py"


def generate(path,*extra):
    return subprocess.run([sys.executable,str(SCRIPT),"--out",str(path),*extra],capture_output=True,timeout=60)


def test_new_private_training_directory_has_originals_only_and_declared_identities(tmp_path):
    target=tmp_path/"training";r=generate(target);assert r.returncode==0,r.stderr
    assert {x.name for x in target.iterdir()}=={"training-mixed.ifc","training-paper.dxf","SOURCE-INDEX.json","LEEME.md"}
    assert target.stat().st_mode&0o777==0o700 and all(x.stat().st_mode&0o777==0o600 for x in target.iterdir())
    files={x.name:x.read_bytes() for x in target.iterdir()}
    index=json.loads(files["SOURCE-INDEX.json"])
    assert index["source"]=={"name":"training-mixed.ifc",**op.work.ident(files["training-mixed.ifc"])}
    assert index["template"]=={"name":"training-paper.dxf",**op.work.ident(files["training-paper.dxf"])}
    assert index["template_request_choices"]["confirm_blank_stationery"] is False
    assert index["template_request_choices"]["confirm_paper_mm"] is False
    assert index["placement_choices"]["confirm_reserved_area"] is False
    assert "Tu tarea" in files["LEEME.md"].decode()
    model=ifcopenshell.file.from_string(files["training-mixed.ifc"].decode())
    assert len(model.by_type("IfcElement"))==3
    assert [model.by_id(r["step_id"]).Tag for r in index["equipment"]]==["DEMO-E01","DEMO-E02"]
    assert all(model.by_id(r["step_id"]).GlobalId==r["guid"] for r in [index["wall"],*index["equipment"]])
    doc=ezdxf.read(io.StringIO(files["training-paper.dxf"].decode()))
    assert doc.units==4 and not len(doc.modelspace()) and not doc.layers.get("TRAIN_GUIDE").dxf.plot
    assert generate(target).returncode!=0
    assert files=={x.name:x.read_bytes() for x in target.iterdir()}
    link=tmp_path/"existing-link";link.symlink_to(target,target_is_directory=True)
    assert generate(link).returncode!=0
    # Parent symlinks and upward traversal never create a new directory;
    # an existing dangling symlink is also not a valid destination.
    parent_link=tmp_path/"parent-link";parent_link.symlink_to(target,target_is_directory=True)
    assert generate(parent_link/"new").returncode!=0 and not (target/"new").exists()
    assert generate(target/".."/"traversal").returncode!=0 and not (tmp_path/"traversal").exists()
    dangling=tmp_path/"dangling";dangling.symlink_to(tmp_path/"absent",target_is_directory=True)
    assert generate(dangling).returncode!=0 and dangling.is_symlink() and not (tmp_path/"absent").exists()
    assert files=={x.name:x.read_bytes() for x in target.iterdir()}


def test_actual_unconfirmed_exemplars_then_separate_review_plan_execute_verify(tmp_path):
    target=tmp_path/"exemplars";r=generate(target,"--exemplars");assert r.returncode==0,r.stderr
    paths={x.name:x.read_bytes() for x in target.iterdir()}
    assert len(paths)==10 and not any(n.endswith((".zip",".pdf")) or "plan.json" in n or "receipt" in n for n in paths)
    source=paths["training-mixed.ifc"];template=paths["training-paper.dxf"]
    inventory=op.views.inventory("training-mixed.ifc",source);assert inventory==paths["inventory.example.json"]
    assert op.tag_labels.catalog("training-mixed.ifc",source)==paths["tags.example.json"]
    d=paths["views.example.json"];raw=paths["recipe.UNCONFIRMED.json"]
    with pytest.raises(ValueError):op.plan("training-mixed.ifc",source,inventory,d,template,raw)
    recipe=json.loads(raw);preview=json.loads(paths["template-preview.UNCONFIRMED.json"])
    # Explicit test-only review of the exact preview; the generator never
    # supplies the confirmation itself or executes a source plan.
    assert preview["source_sha256"]==op.sha(template)
    assert recipe["native_titleblock"]["request"]["source_sha256"]==op.sha(template)
    recipe["native_titleblock"]["confirmation_sha256"]=preview["confirmation_sha256"]
    args=("training-mixed.ifc",source,inventory,d,template,op.work.canonical(recipe))
    plan=op.plan(*args);p=json.loads(plan)
    assert p["schema"]==op.TAG_PLAN and p["status"]=="ready_for_exact_native_draft_confirmation"
    assert [s["segments"] for s in p["sheets"]]==[8,16]
    assert [len(s["literal_tag_labels"]) for s in p["sheets"]]==[0,2]
    with pytest.raises(ValueError):op.execute(*args,plan,"0"*64)
    artifact=op.execute(*args,plan,p["confirmation_sha256"]);receipt=json.loads(op.verify(*args,plan,p["confirmation_sha256"],artifact))
    assert receipt["counts"]=={"source_tagged_segments":24,"verified_artifacts":4,"verified_literal_tag_labels":2,"verified_sheets":2}
    assert not receipt["professional_approval"] and not receipt["submission_performed"]
    with zipfile.ZipFile(io.BytesIO(artifact)) as z:
        assert set(z.namelist())=={"manifest.json","views/AR/TRAIN-A01.dxf","views/AR/TRAIN-A01.pdf","views/EQ/TRAIN-E01.dxf","views/EQ/TRAIN-E01.pdf"}
        for view,sid,expected in [("AR","TRAIN-A01",set()),("EQ","TRAIN-E01",{"DEMO-E01","DEMO-E02"})]:
            doc=ezdxf.read(io.StringIO(z.read(f"views/{view}/{sid}.dxf").decode()))
            labels={e.dxf.text for e in doc.modelspace().query("TEXT")}
            assert labels==expected
            with fitz.open(stream=z.read(f"views/{view}/{sid}.pdf"),filetype="pdf") as pdf:
                text=pdf[0].get_text();assert {tag for tag in ["DEMO-E01","DEMO-E02"] if tag in text}==expected
    assert paths=={x.name:x.read_bytes() for x in target.iterdir()}
