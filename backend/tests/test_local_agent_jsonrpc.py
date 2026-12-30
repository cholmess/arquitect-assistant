"""Read-only local agent adapter. All inputs below are public synthetic declarations."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest
from app.core import local_agent_jsonrpc as rpc, change_order, draft_contract
from app.core import documentary_work_order as documentary, drawing_production_work_order as drawing

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "local_agent_jsonrpc.py"
BASE = {
    "schema": "draft-contract/v1", "project": "Synthetic local agent", "revision": "A", "units":"m",
    "paper":"A3", "scale":50, "levels":["N1"], "symbols":{},
    "operations":[
        {"id":"A-1","kind":"wall","level":"N1","discipline":"arquitectura",
         "source_ref":"Fictional declaration","start":[0,0],"end":[5,0],"thickness":0.2},
        {"id":"E-1","kind":"polyline","level":"N1","discipline":"electricidad",
         "source_ref":"Fictional declaration","points":[[1,1],[2,1]],"closed":False},
    ],
}
COMMANDS = "MOVE E-1 DX 0.25 DY 0.5"
RAW = rpc.canonical(BASE).decode()


def method(method, params, id=1):
    return rpc.canonical({"jsonrpc":"2.0","id":id,"method":method,"params":params})


def tool(name, args, id=2):
    return method("edivetra/tools/call", {"name":name,"arguments":args}, id)


def call(name, args):
    raw, _ = rpc.dispatch(tool(name,args), True)
    return json.loads(raw)


def okay(name,args):
    r=call(name,args); assert "error" not in r,r
    result=r["result"]
    assert result["tool"]==name and result["schema"]==rpc.RESULT_SCHEMA
    assert all(result[k] is False for k in rpc.FLAGS)
    assert result["result_sha256"]==rpc.ident(rpc.canonical({k:v for k,v in result.items() if k!="result_sha256"}))["sha256"]
    return result


def declared_documentary():
    def pin(name,i):return {"name":name,"bytes":123,"sha256":hashlib.sha256(str(i).encode()).hexdigest()}
    return {
      "schema":documentary.SCHEMA,"work_order_id":"DEMO-DECLARATION",
      "contract":{"approved":True,"approved_by":"Synthetic declaration","approval_ref":"DEMO-REF",
                  "changes":[{"id":"EQ-1","field":"model","old":"A","new":"B","unit":"text","required_roles":["schedule"]}]},
      "mappings":{"nonexistent.csv":{"role":"schedule","delimiter":",","id_column":"ID","fields":{"model":{"value_column":"MODEL","fixed_unit":"text"}},"aliases":{}}},
      "gate_config":{"pdf_code_box":[.62,.79,.99,.90],"pdf_revision_box":[.62,.90,.99,.99],"pdf_code_prefix":"CODIGO","pdf_revision_prefix":"REV","dxf_block":"MARCO_ENTREGA","dxf_code_tag":"CODIGO","dxf_revision_tag":"REVISION"},
      "sources":{"closure":[pin("nonexistent.csv",1)],"sheets":[pin("nonexistent.pdf",2),pin("nonexistent.dxf",3)],"register":pin("registro.csv",4),"bindings":pin("bindings.csv",5),"change_sheet_mapping":pin("mapping.csv",6)},
      "manual_obligations":[]
    }


def test_exact_literal_tools_match_existing_core_and_never_mutate():
    original=copy.deepcopy(BASE)
    assert okay("parse_controlled_change",{"commands":COMMANDS})["data"]["actions"]==change_order.parse_controlled_language(COMMANDS)
    assert okay("preview_draft_contract",{"contract_json":RAW})["data"]==draft_contract.preview_spec(BASE)
    expected_order=change_order.make_controlled_order(BASE,"B","Synthetic decision",COMMANDS)
    expected=change_order.apply_order(BASE,expected_order)
    out=okay("prepare_controlled_change",{"baseline_json":RAW,"revision":"B","source_ref":"Synthetic decision","commands":COMMANDS})
    assert out["data"]==expected
    assert out["inputs"]["baseline_json"]==rpc.ident(RAW.encode())
    assert out["data"]["proposed_contract"]["operations"][1]["points"]==[[1.25,1.5],[2.25,1.5]]
    assert okay("preview_declared_change_order",{"baseline_json":RAW,"order_json":rpc.canonical(expected_order).decode()})["data"]==expected
    assert BASE==original


def test_declared_pins_only_no_sources_or_worker_invocation(monkeypatch):
    from test_drawing_production_work_order import scenario
    from app.core import cad_execution
    # Existing small public synthetic test factory produces a native-order
    # declaration. Do not pass any original source bytes to the agent adapter.
    native,_=scenario()
    doc=declared_documentary()
    # No worker calls for these two declaration-only methods.
    monkeypatch.setattr(cad_execution,"run",lambda *a,**k:pytest.fail("Unexpected worker execution"))
    monkeypatch.setattr(socket,"socket",lambda *a,**k:pytest.fail("Unexpected socket"))
    d=okay("validate_documentary_order",{"order_json":rpc.canonical(doc).decode()})
    assert d["data"]=={"status":"declaration_schema_valid_sources_not_read","declared_source_count":6,
        "declared_source_bytes":738,"declared_change_count":1,"required_roles":["schedule"],"manual_obligation_count":0,
        "next_required_action":"separate_local_exact_source_plan_and_human_review"}
    n=okay("validate_native_drawing_order",{"order_json":rpc.canonical(native).decode()})
    assert n["data"]["declared_ifc_count"]==2 and n["data"]["declared_sheet_count"]==2
    assert n["data"]["status"]=="declaration_schema_valid_sources_not_read"
    # A syntactically valid SHA is not a verified source; no names leaked.
    assert "nonexistent" not in json.dumps(d)
    bad=copy.deepcopy(doc);bad["sources"]["register"]["name"]="../../etc/passwd.csv"
    assert call("validate_documentary_order",{"order_json":rpc.canonical(bad).decode()})["error"]["code"]==-32602


@pytest.mark.parametrize("commands",[
    "Mueve todos los muros",
    "MOVE E-1 DX 0 DY 0",
    "MOVE E-1 DX "+("9"*400)+" DY 1",
    "MOVE E-1 DX 0."+("0"*400)+"1 DY 1",
    "REMOVE ..",
    "ROTATION E-1 361",
    "ESPESOR A-1 -1",
    "LABEL E-1 \"text\u0085hidden\"",
])
def test_invalid_literal_commands_fail_closed(commands):
    r=call("parse_controlled_change",{"commands":commands})
    assert r["error"]["code"]==-32602 and "result" not in r


def test_core_rejects_stale_duplicate_or_unsupported_design_actions():
    args={"baseline_json":RAW,"revision":"B","source_ref":"Synthetic decision","commands":COMMANDS}
    assert call("prepare_controlled_change",{**args,"commands":"MOVE X DX 1 DY 0"})["error"]["code"]==-32602
    assert call("prepare_controlled_change",{**args,"commands":COMMANDS+"\n"+COMMANDS})["error"]["code"]==-32602
    order=change_order.make_controlled_order(BASE,"B","Synthetic decision",COMMANDS)
    order["actions"][0]["expected_operation_sha256"]="0"*64
    assert call("preview_declared_change_order",{"baseline_json":RAW,"order_json":rpc.canonical(order).decode()})["error"]["code"]==-32602
    bound={**BASE,"source_bindings":{"unknown.ifc":"a"*64}}
    assert call("preview_draft_contract",{"contract_json":rpc.canonical(bound).decode()})["error"]["code"]==-32602


def test_protocol_errors_and_closed_tool_surface():
    listed=json.loads(rpc.dispatch(method("edivetra/tools/list",{}),True)[0])["result"]
    assert listed["mcp"] is False and len(listed["tools"])==6
    assert all(t["read_only"] and t["input_schema"]["additionalProperties"] is False for t in listed["tools"])
    for name in ("execute","export_order","read_file","open","shell","tools/list","__import__"):
        r=call(name,{"path":"/etc/passwd"})
        assert r["error"]["code"]==-32602 and "/etc/passwd" not in json.dumps(r)
    assert call("parse_controlled_change",{"commands":COMMANDS,"path":"/etc/passwd"})["error"]["code"]==-32602
    assert json.loads(rpc.dispatch(tool("parse_controlled_change",{"commands":COMMANDS}),False)[0])["error"]["code"]==-32000
    assert json.loads(rpc.dispatch(method("initialize",{}),False)[0])["error"]["code"]==-32601
    for bad in [
        b'{"jsonrpc":"2.0","id":1,"id":2,"method":"edivetra/tools/list","params":{}}',
        b'{"jsonrpc":"2.0","id":1,"method":"edivetra/tools/list","params":{"x":NaN}}',
        b'{"jsonrpc":"2.0","id":1,"method":"edivetra/tools/list","params":{"x":1e-1000}}',
        b'['*33+b']'*33,b'\xff',b'{"x":"\\ud800"}',
    ]:
        r=json.loads(rpc.dispatch(bad,True)[0]);assert r["id"] is None and r["error"]["code"]==-32700
    assert json.loads(rpc.dispatch(b'[]',True)[0])["error"]["code"]==-32600
    assert json.loads(rpc.dispatch(method("edivetra/tools/list",{},id=True),True)[0])["error"]["code"]==-32600
    assert json.loads(rpc.dispatch(method("edivetra/initialize",{"protocol":"mcp"}),False)[0])["error"]["code"]==-32602
    assert call("preview_draft_contract",{"contract_json":'{"a":1,"a":2}'})["error"]["code"]==-32602
    assert call("preview_draft_contract",{"contract_json":"x"*(rpc.MAX_CONTRACT+1)})["error"]["code"]==-32602


def test_bounded_stream_overflow_and_process_session_limits(monkeypatch):
    inbound=io.BytesIO(b"x"*(rpc.MAX_WIRE+1)+b"\n"+method("edivetra/initialize",{"protocol":rpc.PROTOCOL})+b"\n")
    out=io.BytesIO();rpc.serve(inbound,out);lines=out.getvalue().splitlines()
    assert len(lines)==1 and json.loads(lines[0])["error"]["code"]==-32700
    monkeypatch.setattr(rpc,"MAX_CALLS",2)
    out=io.BytesIO();rpc.serve(io.BytesIO((method("edivetra/initialize",{"protocol":rpc.PROTOCOL})+b"\n")*3),out)
    assert len(out.getvalue().splitlines())==2
    monkeypatch.setattr(rpc,"MAX_REPLY",150)
    assert json.loads(rpc.dispatch(method("edivetra/tools/list",{}),True)[0])["error"]["code"]==-32001


def test_actual_stdio_process_handshake_and_read_only_tool_no_files_created(tmp_path):
    data=b"\n".join([
        method("edivetra/initialize",{"protocol":rpc.PROTOCOL},1),
        method("edivetra/tools/list",{},2),
        tool("prepare_controlled_change",{"baseline_json":RAW,"revision":"B","source_ref":"Synthetic decision","commands":COMMANDS},3),
        tool("validate_documentary_order",{"order_json":rpc.canonical(declared_documentary()).decode()},4),
        tool("write_file",{"path":"out.dxf"},5),
        b'{"bad":NaN}',
    ])+b"\n"
    env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"PYTHONDONTWRITEBYTECODE":"1"}
    p=subprocess.run([sys.executable,"-B",str(SCRIPT)],input=data,capture_output=True,cwd=tmp_path,env=env,timeout=30)
    assert p.returncode==0,p.stderr.decode("utf-8",errors="replace")
    replies=[json.loads(line) for line in p.stdout.splitlines()]
    assert len(replies)==6 and [r["id"] for r in replies]==[1,2,3,4,5,None]
    assert replies[0]["result"]["protocol"]==rpc.PROTOCOL and replies[1]["result"]["mcp"] is False
    assert replies[2]["result"]["data"]["status"]=="proposed_change_order_review_required"
    assert replies[3]["result"]["data"]["status"]=="declaration_schema_valid_sources_not_read"
    assert replies[4]["error"]["code"]==-32602 and replies[5]["error"]["code"]==-32700
    assert not list(tmp_path.iterdir())
