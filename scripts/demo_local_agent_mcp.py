#!/usr/bin/env python3
"""Synthetic local MCP client demonstration. stdout only; no derivative operation."""
import argparse
from importlib.metadata import version
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core import local_agent_jsonrpc as rpc

# Public fictional baseline: coordinates are explicit teaching data, not a
# real project or a suggested technical solution. No file input or discovery.
BASELINE = {"schema":"draft-contract/v1","project":"Synthetic MCP demonstration","revision":"A","units":"m",
            "paper":"A3","scale":50,"levels":["N1"],"symbols":{},"operations":[
                {"id":"A-1","kind":"wall","level":"N1","discipline":"arquitectura","source_ref":"Fictional declared baseline",
                 "start":[0,0],"end":[5,0],"thickness":0.2},
                {"id":"E-1","kind":"polyline","level":"N1","discipline":"electricidad","source_ref":"Fictional declared baseline",
                 "points":[[1,1],[2,1]],"closed":False}]}
SOURCE_REF = "Operator-declared synthetic demonstration change"


def require(ok):
    if not ok:
        raise ValueError("Unexpected or invalid local MCP result.")


def verified_tool(result, name, inputs):
    require(not result.isError and len(result.content)==1 and result.content[0].type=="text")
    raw=result.content[0].text.encode("utf-8", "strict")
    body=rpc.decode(raw,rpc.MAX_REPLY)
    require(raw==rpc.canonical(body) and set(body)=={"schema","tool","inputs","data","limitations","result_sha256",*rpc.FLAGS}
            and body["schema"]==rpc.RESULT_SCHEMA and body["tool"]==name
            and body["inputs"]=={k:rpc.ident(v.encode("utf-8")) for k,v in inputs.items()}
            and body["limitations"]==rpc.LIMITS and all(body[k] is False for k in rpc.FLAGS)
            and body["result_sha256"]==rpc.ident(rpc.canonical({k:v for k,v in body.items() if k!="result_sha256"}))["sha256"])
    return body


async def demo(commands, revision):
    require(version("mcp")=="1.26.0")
    from datetime import timedelta
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    import anyio

    # Limit caller input before launching a local SDK process; the actual
    # command grammar and declaration checks remain in the six existing tools.
    require(0<len(commands.encode("utf-8"))<=rpc.MAX_COMMANDS and 0<len(revision.encode("utf-8"))<=48)
    baseline_json=rpc.canonical(BASELINE).decode("utf-8")
    params=StdioServerParameters(command=sys.executable,args=["-B",str(ROOT/"scripts/local_agent_mcp.py")],
                                env={"PYTHONDONTWRITEBYTECODE":"1"})
    expected=[(t["name"],t["input_schema"]) for t in rpc.capabilities()["tools"]]
    seen=[]

    async def discover(session):
        hello=await session.initialize()
        require(hello.serverInfo.name=="edivetra-local-preview" and hello.capabilities.tools is not None
                and hello.capabilities.prompts is None and hello.capabilities.resources is None)
        tools=(await session.list_tools()).tools
        require([(t.name,t.inputSchema) for t in tools]==expected and all(t.annotations.readOnlyHint is True and
                t.annotations.destructiveHint is False and t.annotations.openWorldHint is False for t in tools))
        seen.append([t.name for t in tools])

    async def call(session,name,args):
        return verified_tool(await session.call_tool(name,args,read_timeout_seconds=timedelta(seconds=30)),name,args)

    with anyio.fail_after(60):
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                await discover(session)
                parsed=await call(session,"parse_controlled_change",{"commands":commands})
                base=await call(session,"preview_draft_contract",{"contract_json":baseline_json})
                prepared=await call(session,"prepare_controlled_change",{"baseline_json":baseline_json,"revision":revision,
                                                                           "source_ref":SOURCE_REF,"commands":commands})
        data=prepared["data"]
        require(data["status"]=="proposed_change_order_review_required" and data["baseline_sha256"]==base["data"]["spec_sha256"]
                and data["order"]["baseline_sha256"]==data["baseline_sha256"] and data["order"]["revision"]==revision
                and data["proposed_contract"]["revision"]==revision)
        order_json=rpc.canonical(data["order"]).decode("utf-8")
        # Independent *process* and exact original declaration replay, same
        # deterministic validator (not an independent engineering algorithm).
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                await discover(session)
                replay=await call(session,"preview_declared_change_order",{"baseline_json":baseline_json,"order_json":order_json})
        require(replay["data"]==data and seen[0]==seen[1])
    result={"schema":"edivetra-mcp-synthetic-handoff/v1","synthetic_only":True,"tools_discovered":seen[0],
            "literal_commands":commands,"commands_result_sha256":parsed["result_sha256"],
            "baseline_preview_result_sha256":base["result_sha256"],"prepared_result_sha256":prepared["result_sha256"],
            "replayed_result_sha256":replay["result_sha256"],"fresh_process_same_validator_replayed":True,
            "review":data,"handoff":{"baseline_json":baseline_json,"baseline_raw":rpc.ident(baseline_json.encode()),
                "order_json":order_json,"order_raw":rpc.ident(order_json.encode())},
            "manual_review_required":True,"professional_approval":False,"execution_performed":False,
            "derivatives_written":False,"source_files_read":False,"submission_performed":False}
    result["handoff_sha256"]=rpc.ident(rpc.canonical(result))["sha256"]
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commands",required=True,help="Explicit controlled commands for fictional A-1 and E-1, metres only.")
    parser.add_argument("--revision",default="B",help="Explicit new fictional revision, default B.")
    args=parser.parse_args()
    try:
        import anyio
        value=anyio.run(demo,args.commands,args.revision)
        raw=rpc.canonical(value)
        require(len(raw)<=rpc.MAX_REPLY)
        sys.stdout.buffer.write(raw+b"\n")
        return 0
    except Exception:
        print("Synthetic MCP demo refused: check the pinned environment and explicit supported command/revision.",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
