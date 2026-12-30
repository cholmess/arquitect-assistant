"""Optional official SDK interoperability, collected only in the dedicated environment."""
import json
from pathlib import Path
import subprocess
import sys

import pytest
from importlib.metadata import version
assert version("mcp") == "1.26.0", "Install the pinned optional SDK environment"
import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app.core import local_agent_jsonrpc as rpc, change_order
from test_local_agent_jsonrpc import BASE, RAW, COMMANDS, declared_documentary, okay

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/local_agent_mcp.py"


def declared_native():
    # No original files are created or needed: this is deliberately only a
    # valid human-declared metadata order with fictional pins.
    roles = {"fictional-arch.ifc":"arquitectura", "fictional-san.ifc":"alcantarillado"}
    sources = [{"identity":{"name":name,"bytes":10,"sha256":str(i+1)*64},"discipline":role,
                "level_bindings":[{"level":"N1","storey_guid":"0"*21+str(i+1),"storey_step_id":1}]}
               for i,(name,role) in enumerate(roles.items())]
    return {"schema":"drawing-production-work-order/v1","work_order_id":"SYNTHETIC-MCP",
            "frame_declaration":{"reference":"Fictional common coordinates","confirm_common_project_coordinates":True},
            "sources":sources,"native_template":{"name":"fictional.dxf","bytes":10,"sha256":"3"*64},
            "compiler_manifest":{"levels":[{"level":"N1","section_z":1.2,"band_bottom":0,"band_top":3}],
                "scale":50,"paper":"A3","disciplines":roles,"confirm_common_coordinates":True,
                "sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"P01","project_title":"Fictional","office":"Fictional","purpose":"Review",
                    "sheets":[{"level":"N1","discipline":role,"sheet_id":f"S{i+1}","title":role,"revision":"R1","date":"2026-01-01","prepared_by":"Fictional"}
                              for i,role in enumerate(roles.values())]},
                "native_titleblock":{"request":{"source_sha256":"3"*64}}}}


def test_official_stdio_client_handshake_closed_tools_and_exact_parity(tmp_path):
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-B",str(SCRIPT)], cwd=tmp_path,
                                       env={"PYTHONDONTWRITEBYTECODE":"1"})
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                hello = await session.initialize()
                assert hello.serverInfo.name == "edivetra-local-preview" and hello.capabilities.tools is not None
                assert hello.capabilities.resources is None and hello.capabilities.prompts is None
                listed = (await session.list_tools()).tools
                expected = rpc.capabilities()["tools"]
                assert [(t.name,t.inputSchema) for t in listed] == [(t["name"],t["input_schema"]) for t in expected]
                assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint and not t.annotations.openWorldHint for t in listed)
                explicit_order=change_order.make_controlled_order(BASE,"B","Synthetic decision",COMMANDS)
                args = {"parse_controlled_change":{"commands":COMMANDS},"preview_draft_contract":{"contract_json":RAW},
                        "prepare_controlled_change":{"baseline_json":RAW,"revision":"B","source_ref":"Synthetic decision","commands":COMMANDS},
                        "preview_declared_change_order":{"baseline_json":RAW,"order_json":rpc.canonical(explicit_order).decode()},
                        "validate_documentary_order":{"order_json":rpc.canonical(declared_documentary()).decode()},
                        "validate_native_drawing_order":{"order_json":rpc.canonical(declared_native()).decode()}}
                for tool,values in args.items():
                    result = await session.call_tool(tool,values)
                    assert not result.isError,(tool,result)
                    assert len(result.content)==1 and result.content[0].text==rpc.canonical(okay(tool,values)).decode()
                # Malformed, unknown, oversized and path requests must never echo
                # malicious values or become an action. Test still-live session.
                for tool,values in [("read_file",{"path":"PRIVATE-HOST-PATH"}),("execute",{}),
                                    ("parse_controlled_change",{"commands":COMMANDS,"path":"PRIVATE-HOST-PATH"}),
                                    ("parse_controlled_change",{"commands":"x"*(rpc.MAX_COMMANDS+1)}),
                                    ("preview_draft_contract",{"contract_json":'{"a":1,"a":2}'}),
                                    ("preview_draft_contract",{"contract_json":"è"*(rpc.MAX_CONTRACT//2+1)}),
                                    ("prepare_controlled_change",{**args["prepare_controlled_change"],"commands":"PRIVATE-HOST-PATH"})]:
                    result=await session.call_tool(tool,values)
                    assert result.isError and "PRIVATE-HOST-PATH" not in result.content[0].text
                result=await session.call_tool("parse_controlled_change",args["parse_controlled_change"])
                assert not result.isError
    anyio.run(run)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("line",[b"x"*(rpc.MAX_WIRE+1)+b"\n",b'{"jsonrpc":"2.0","id":1,"id":2,"method":"ping"}\n',
                                  b'{"jsonrpc":"2.0","method":"ping","id":true}\n',b'['*33+b']'*33+b'\n',b'\xff\n'], ids=["oversize","duplicate-key","boolean-id","depth","invalid-utf8"])
def test_bad_outer_frame_closes_without_reflecting_payload(tmp_path,line):
    process=subprocess.run([sys.executable,"-B",str(SCRIPT)],input=line,capture_output=True,cwd=tmp_path,timeout=15)
    assert not process.stdout and b"Traceback" not in process.stderr and len(process.stderr)<256
    assert not list(tmp_path.iterdir())


def test_strict_sdk_stream_adapters_frame_count_and_wire_bounds():
    import io
    import runpy
    import mcp.types as types
    adapter=runpy.run_path(str(SCRIPT),run_name="test_adapter")
    async def run():
        ping=b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
        src=io.BytesIO(ping*(rpc.MAX_CALLS+1))
        reader=adapter["BoundedInput"](src,types,anyio)
        assert len([line async for line in reader])==rpc.MAX_CALLS
        assert src.read()==ping  # The 65th frame was not drained or parsed.
        dest=io.BytesIO();writer=adapter["BoundedOutput"](dest,anyio)
        await writer.write('{}\n');await writer.flush()
        with pytest.raises(anyio.ClosedResourceError):await writer.write('x'*(rpc.MAX_REPLY+1)+'\n')
        assert dest.getvalue()==b'{}\n'
    anyio.run(run)


def test_actual_public_demo_fresh_process_replay_manual_handoff_only(tmp_path):
    demo=SCRIPT.with_name("demo_local_agent_mcp.py")
    command=[sys.executable,"-B",str(demo),"--commands","MOVE E-1 DX 0.25 DY 0.5"]
    result=subprocess.run(command,capture_output=True,cwd=tmp_path,timeout=65)
    assert result.returncode==0,result.stderr.decode()
    body=rpc.decode(result.stdout[:-1],rpc.MAX_REPLY)
    assert result.stdout==rpc.canonical(body)+b"\n" and body["schema"]=="edivetra-mcp-synthetic-handoff/v1"
    assert body["synthetic_only"] and body["fresh_process_same_validator_replayed"] and body["manual_review_required"]
    assert all(body[k] is False for k in ("professional_approval","execution_performed","derivatives_written","source_files_read","submission_performed"))
    handoff=body["handoff"]
    for kind in ("baseline","order"):
        assert handoff[kind+"_raw"]==rpc.ident(handoff[kind+"_json"].encode())
    baseline,order=(json.loads(handoff[k+"_json"]) for k in ("baseline","order"))
    assert body["review"]==change_order.apply_order(baseline,order)
    assert body["review"]["evidence"][0]["after"]["points"]==[[1.25,1.5],[2.25,1.5]]
    assert body["handoff_sha256"]==rpc.ident(rpc.canonical({k:v for k,v in body.items() if k!="handoff_sha256"}))["sha256"]
    assert not list(tmp_path.iterdir())
    for args in (["--commands","EXECUTE /private/path"],["--commands","MOVE UNKNOWN DX 1 DY 1"],
                 ["--commands","MOVE E-1 DX 1 DY 1","--revision","A"]):
        rejected=subprocess.run([sys.executable,"-B",str(demo),*args],capture_output=True,cwd=tmp_path,timeout=65)
        assert rejected.returncode!=0 and rejected.stdout==b"" and b"/private/path" not in rejected.stderr
    assert not list(tmp_path.iterdir())
