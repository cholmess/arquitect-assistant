"""Real opt-in operator path; catalogue does not write or select labels."""
import json
import os
from pathlib import Path
import subprocess
import sys

from app.core import declared_ifc_native as op
from test_declared_ifc_literal_tags import labelled


def test_exact_literal_tag_operator_cli_private_and_unchanged(tmp_path):
    args,_,_=labelled(True);name,blob,inv,decl,template,recipe=args
    source=tmp_path/name;inventory=tmp_path/"inventory.json";declaration=tmp_path/"declaration.json"
    native=tmp_path/"office.dxf";recipe_file=tmp_path/"recipe.json"
    for path,b in zip((source,inventory,declaration,native,recipe_file),(blob,inv,decl,template,recipe)):path.write_bytes(b)
    script=Path(__file__).resolve().parents[2]/"scripts"/"declared_ifc_native.py"
    cat=tmp_path/"tags.json";plan=tmp_path/"plan.json";archive=tmp_path/"draft.zip";receipt=tmp_path/"receipt.json"
    def cli(*args):return subprocess.run([sys.executable,str(script),*map(str,args)],capture_output=True,timeout=60)
    def run(*args):
        r=cli(*args);assert r.returncode==0,r.stderr
    run("tags",source,"--output",cat)
    c=json.loads(cat.read_bytes())
    assert c["catalog_sha256"]==json.loads(recipe)["literal_tag_labels"]["tag_catalog_sha256"] and not c["selection_inferred"]
    assert not archive.exists() and cli("tags",source,"--output",cat).returncode!=0
    common=[source,"--inventory",inventory,"--declaration",declaration,"--template",native,"--recipe",recipe_file]
    run("plan",*common,"--output",plan)
    confirmation=json.loads(plan.read_bytes())["confirmation_sha256"]
    run("execute",*common,"--plan",plan,"--confirm",confirmation,"--output",archive)
    run("verify",*common,"--plan",plan,"--confirm",confirmation,"--artifact",archive,"--output",receipt)
    q=json.loads(receipt.read_bytes())
    assert q["schema"]==op.TAG_RECEIPT and q["counts"]["verified_literal_tag_labels"]==1 and q["source_plan_reproduced"]
    assert all(p.stat().st_mode&0o777==0o600 for p in (cat,plan,archive,receipt))
    assert source.read_bytes()==blob and native.read_bytes()==template
    link=tmp_path/"hardlink.ifc";os.link(source,link)
    assert cli("tags",link,"--output",tmp_path/"bad.json").returncode!=0
    assert not (tmp_path/"bad.json").exists() and not list(tmp_path.glob(".drawing-order-*"))
