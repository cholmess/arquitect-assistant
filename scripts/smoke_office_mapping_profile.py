"""Actual browser and bounded worker, three synthetic repeated office releases.
Standalone panel/router mount: production integration is independent.
"""
import json,os,socket,subprocess,sys,tempfile,threading,time
from pathlib import Path
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend"),str(ROOT/"backend/tests")]
from app.api.office_mapping_profile import router
from app.core import release_closure as closure,release_ledger as ledger
from test_office_mapping_profile import release,emitted

LABELS={"schedule":"Cuadro de equipos","boq":"Presupuesto","spec_register":"Especificaciones","native_dxf":"Plano DXF nativo"}

def build(root,entry_code=None):
    frontend=ROOT/"frontend";modules=frontend/"node_modules";component=frontend/"src/components/OfficeMappingProfile.js"
    entry=root/"entry.jsx";entry.write_text(entry_code or f"""
import React from 'react';
import {{createRoot}} from 'react-dom/client';
import OfficeMappingProfile from {json.dumps(str(component))};
createRoot(document.getElementById('root')).render(<OfficeMappingProfile onApplyMappings={{(m,ctx)=>{{document.getElementById('handoff').textContent=JSON.stringify({{m,files:ctx.files.map(f=>f.name),report:ctx.report}});}}}}/>);
""")
    (root/"index.html").write_text('<!doctype html><html lang="es"><meta charset="utf-8"><div id="root"></div><pre id="handoff"></pre><script src="/bundle.js"></script></html>')
    config={"mode":"production","devtool":False,"entry":str(entry),"output":{"path":str(root),"filename":"bundle.js"},"resolve":{"modules":[str(modules),"node_modules"]},"module":{"rules":[{"test":None,"exclude":None,"use":{"loader":str(modules/"babel-loader"),"options":{"presets":[str(modules/"@babel/preset-react")]}}}]},"optimization":{"minimize":False}}
    js=f"const webpack=require({json.dumps(str(modules/'webpack'))});const c={json.dumps(config)};c.module.rules[0].test=/\\.jsx?$/;c.module.rules[0].exclude=/node_modules/;webpack(c,(e,s)=>{{if(e||s.hasErrors()){{console.error(e||s.toString({{all:false,errors:true}}));process.exitCode=1;}}}});"
    subprocess.run(["node","-e",js],check=True,cwd=frontend)

def get_download(page,name):
    with page.expect_download(timeout=20000) as info:page.get_by_role("button",name=name,exact=True).click()
    raw=Path(info.value.path()).read_bytes()
    return raw,json.loads(raw)

def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);build(root);app=FastAPI();app.include_router(router,prefix="/api/v1/office-mapping-profile")
        app.mount("/",StaticFiles(directory=root,html=True),name="standalone")
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="warning"));thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        try:
            with sync_playwright() as p:
                opts={"headless":True}
                if os.environ.get("CHROMIUM_PATH"):opts["executable_path"]=os.environ["CHROMIUM_PATH"]
                browser=p.chromium.launch(**opts);page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                page.goto(f"http://127.0.0.1:{port}/")
                files,c,m,_=release("OLD","MODEL-A","MODEL-B");prior=root/"old.zip";prior.write_bytes(emitted(files,c,m))
                page.get_by_label("ZIP cierre anterior").set_input_files(str(prior));page.get_by_role("button",name="Verificar cierre y proponer perfil").click()
                page.get_by_text("Perfil candidato de 4 roles",exact=False).wait_for(timeout=30000)
                raw,profile=get_download(page,"Descargar sólo perfil portable");assert profile["profile_sha256"]==closure.digest({k:v for k,v in profile.items() if k!="profile_sha256"})
                assert b"PRIVATE_APPROVER" not in raw and b"OLD" not in raw and b"MODEL-A" not in raw and b"MODEL-B" not in raw
                portable=root/"profile.json";portable.write_bytes(raw)
                results=[]
                for i in range(1,4):
                    # Fresh import and fresh selections even if exact profile bytes same.
                    # File inputs may skip same-file change, so load independently named copy.
                    fresh=root/f"new-profile-{i}.json";fresh.write_bytes(raw)
                    page.get_by_label("Perfil portable JSON").set_input_files(str(fresh))
                    files,c,m,selection=release(f"STORE-{i}","MODEL-C","MODEL-D")
                    for n,b in files:(root/n).write_bytes(b)
                    for role,s in selection.items():
                        page.get_by_label("Nueva fuente "+LABELS[role]).set_input_files(str(root/s["file"]))
                        page.get_by_label("Alias nuevos "+LABELS[role],exact=True).fill("\n".join(k+"\t"+v for k,v in s["aliases"].items()))
                        page.get_by_role("checkbox",name="Confirmo archivo y alias nuevos: "+LABELS[role]).check()
                    page.get_by_role("button",name="Reverificar esquema y proponer mapeos").click()
                    page.get_by_text("Esquema exacto verificado en 4 nuevas fuentes",exact=False).wait_for(timeout=30000)
                    proof_raw,proof=get_download(page,"Descargar evidencia exacta de propuesta")
                    assert proof["mapping_proposal_sha256"]==closure.digest({k:v for k,v in proof.items() if k!="mapping_proposal_sha256"})
                    _,maps=get_download(page,"Descargar sólo mapeos propuestos");assert maps==m==proof["mappings"]
                    assert proof["new_contract_required"] and not proof["approval_inherited"] and "contract" not in proof
                    assert proof["effort_proxy"]=={"required_role_selections":4,"reused_field_bindings":4,"reused_locator_bindings":11,"new_alias_declarations":3}
                    page.get_by_role("button",name="Reutilizar estos mapeos en cierre actual").click()
                    handoff=json.loads(page.locator("#handoff").text_content());assert handoff["m"]==m and sorted(handoff["files"])==sorted(m) and handoff["report"]==proof
                    # Independent fresh synthetic approval/preview/confirm and actual outputs.
                    output=emitted(files,c,maps);_,verified=ledger.closure_contents(output)
                    assert not verified["blockers"] and not verified["proposals"] and len(verified["coverage"])==4
                    results.append({"repeat":i,"effort_proxy":proof["effort_proxy"],"native_output_cells_rechecked":len(verified["coverage"])})
                    # Editing files/aliases clears previous offer and requires new role confirmation.
                    page.get_by_label("Alias nuevos Presupuesto",exact=True).fill("P-X\tB-X")
                    assert page.get_by_role("button",name="Descargar sólo mapeos propuestos").count()==0
                    assert page.get_by_role("button",name="Reverificar esquema y proponer mapeos").is_disabled()
                # Drift is blocked (no mappings, no callback), evidence remains downloadable.
                csv_path=root/selection["boq"]["file"];csv_path.write_bytes(csv_path.read_bytes().replace(b"Modelo",b"Modelo cambiado"))
                changed=root/"drift.csv";changed.write_bytes(csv_path.read_bytes())
                page.get_by_label("Nueva fuente Presupuesto").set_input_files(str(changed))
                page.get_by_label("Alias nuevos Presupuesto",exact=True).fill("\n".join(k+"\t"+v for k,v in selection["boq"]["aliases"].items()))
                page.get_by_role("checkbox",name="Confirmo archivo y alias nuevos: Presupuesto").check()
                page.get_by_role("button",name="Reverificar esquema y proponer mapeos").click()
                page.get_by_text("Propuesta bloqueada; no hay mapeo parcial.").wait_for(timeout=30000)
                _,blocked=get_download(page,"Descargar evidencia exacta de propuesta");assert blocked["mappings"] is None
                assert page.get_by_role("button",name="Reutilizar estos mapeos en cierre actual").count()==0
                browser.close()
                print(json.dumps({"scope":"Actual Chromium synthetic repeat, no human ROI","repeats":results,"drift_blocked":True,"stale_offer_cleared":True},indent=2))
        finally:server.should_exit=True;thread.join(timeout=8)
if __name__=="__main__":run()
