import asyncio
import json
import math
import os

import httpx
import pytest
from fastapi import FastAPI

from app.core.plus_feasibility import canonical, context_raw, decode_request, evaluate_raw, screen_raw, sha, MAX_BODY
from app.api.plus_feasibility import mount_if_enabled


def sample():
    return {
        "schema":"edivetra-plus-scenario/v1",
        "site":{"label":"Strip center ficticio","latitude":None,"longitude":None,"lot_reference":None,
                "source_status":"synthetic","source_note":"Supuestos ficticios; sin terreno real.",
                "planned_use":"strip_center","availability":"unknown","zoning_status":"unknown"},
        "geometry":{"width_m":100,"depth_m":80,"setback_left_m":5,"setback_right_m":5,
                    "setback_front_m":5,"setback_back_m":5,"max_coverage_ratio":.55,
                    "max_floor_area_ratio":1.2,"floors":2,"floor_height_m":4,
                    "max_height_m":10,"target_gross_m2":6000},
        "financial_scenarios":[{"label":"Base ficticia","net_leasable_ratio":.8,"occupancy_ratio":.9,
                                "rent_clp_m2_month":10000,"land_cost_clp":650000000,
                                "build_cost_clp_m2_gross":800000,"soft_cost_ratio":.12,
                                "contingency_ratio":.1,"operating_cost_ratio_of_effective_rent":.2,
                                "hurdle_yield_ratio":.09}]
    }


def screen_sample():
    candidate={"id":"demo-1","label":"Lote ficticio","commune":None,"latitude":None,"longitude":None,"area_m2":8000,
               "availability":"unknown","zoning_status":"unknown","asking_land_price_clp":None,"source_status":"synthetic",
               "source_note":"Ficción, sin mercado real.","source_date":None}
    return {"schema":"edivetra-plus-screen-request/v1","candidates":[candidate],
            "criteria":{"commune":None,"max_land_price_clp":1000000000,"min_area_m2":1000,
                        "require_declared_available":True,"require_declared_zoning_reviewed":True}}


def assert_report(raw,report):
    body=json.loads(report)
    assert body["request_sha256"]==sha(raw)
    assert body["report_sha256"]==sha(canonical({k:v for k,v in body.items() if k!="report_sha256"}))
    return body


def test_exact_scenario_geometry_and_declared_economics():
    raw=canonical(sample());out=evaluate_raw(raw);body=assert_report(raw,out)
    assert out==evaluate_raw(raw)
    assert body["schema"]=="edivetra-plus-report/v1" and body["status"]=="scenario_ready"
    assert body["geometry"]["parcel_area_m2"]==8000 and body["geometry"]["gross_floor_area_m2"]==6000
    row=body["economics"]["scenarios"][0]
    assert row["gross_floor_area_m2"]==6000 and row["net_leasable_area_m2"]==4800
    assert row["potential_rent_clp_annual"]==576000000
    assert row["effective_rent_clp_annual"]==518400000 and row["noi_clp_annual"]==414720000
    assert all(body[k] is False for k in ("investment_recommendation","professional_approval","zoning_compliance_verified"))
    assert all(v is False for v in body["site_evidence"].values())
    assert body["site"]["availability"]=="unknown" and body["site"]["zoning_status"]=="unknown"


@pytest.mark.parametrize("key,value,reason",[
    ("availability","operator_declared_unavailable","site_declared_unavailable"),
    ("zoning_status","operator_declared_incompatible","site_declared_incompatible"),
])
def test_known_declared_constraint_blocks_readiness(key,value,reason):
    request=sample();request["site"][key]=value
    raw=canonical(request);body=assert_report(raw,evaluate_raw(raw))
    assert body["status"]=="scenario_blocked" and reason in body["reasons"]
    assert body["investment_recommendation"] is False


def test_impossible_geometry_no_silent_reduction():
    request=sample();request["geometry"]["max_height_m"]=3
    raw=canonical(request);body=assert_report(raw,evaluate_raw(raw))
    assert body["status"]=="scenario_blocked"
    assert body["geometry"]["rectangles"]["footprint"] is None
    assert body["geometry"]["gross_floor_area_m2"] is None
    assert body["economics"]["status"]=="blocked"
    assert body["economics"]["scenarios"][0]["yield_on_cost_ratio"] is None or body["economics"]["scenarios"][0]["yield_on_cost_ratio"]==0


@pytest.mark.parametrize("bad",[
    b'{"schema":"x","schema":"edivetra-plus-scenario/v1"}',
    b'{"latitude":NaN}',
    b'{"latitude":Infinity}',
    b'[]',
    b'\xff',
    b' '* (MAX_BODY+1),
])
def test_malformed_raw_rejected(bad):
    with pytest.raises((ValueError,UnicodeError)):evaluate_raw(bad)


@pytest.mark.parametrize("literal",[
    "0.000999999999999999999", "1.00000000000000000001", "1e-400", "1e400",
    "9.99999999999999999999", "0."+"0"*130+"1", "1e"+"9"*120,
])
def test_raw_json_numbers_do_not_round_before_validation(literal):
    with pytest.raises(ValueError,match="sin redondear"):
        decode_request(('{"number":'+literal+'}').encode())


def test_exact_equivalent_decimal_forms_preserve_scenario_values_and_raw_identity():
    raw=canonical(sample())
    equivalent=raw.replace(b'"max_coverage_ratio":0.55',b'"max_coverage_ratio":5.500e-1')
    assert equivalent!=raw
    original=json.loads(evaluate_raw(raw));replayed=assert_report(equivalent,evaluate_raw(equivalent))
    assert original["geometry"]==replayed["geometry"] and original["economics"]==replayed["economics"]
    assert original["request_sha256"]!=replayed["request_sha256"]
    assert decode_request(b'{"number":0.001000}')=={"number":.001}
    assert decode_request(b'{"number":0.30000000000000004}')=={"number":0.30000000000000004}


def test_raw_polygon_and_editable_retail_requests_reject_hidden_subgrid_rounding():
    from app.core.plus_feasibility import polygon_scenario_raw, retail_layout_raw, retail_concept_export_raw
    from test_plus_polygon_envelope import scenario, rect
    from test_plus_retail_layout import site, program
    from app.core.plus_feasibility import sha as digest
    req=sample();req["schema"]="edivetra-plus-polygon-scenario/v1"
    req["geometry"]=scenario(parcel=rect(.001,0,40,30))
    req["geometry"]["parcel_vertices_m"][0][0]=.001
    raw=canonical(req)
    good=json.loads(polygon_scenario_raw(raw));assert good["geometry"]["status"]=="scenario_ready"
    bad=raw.replace(b'[0.001,0]',b'[0.000999999999999999999,0]',1);assert bad!=raw
    with pytest.raises(ValueError,match="sin redondear"):polygon_scenario_raw(bad)
    endpoint="/api/v1/plus-feasibility/polygon-scenario"
    # Raw first-party route must fail before a report or artifact is emitted.
    response=asyncio.run(_http(True,"POST",endpoint,content=bad,headers={"content-type":"application/json"}))
    assert response.status_code==422
    for schema,producer,path in [("edivetra-plus-retail-layout-request/v1",retail_layout_raw,"retail-layout"),
                                 ("edivetra-plus-retail-concept-export-request/v1",retail_concept_export_raw,"retail-concept-export")]:
        request={"schema":schema,"source_status":"synthetic","parent_scenario_sha256":digest(b"fictional"),
                 "geometry":site(),"program":program(unit_frontage_m=4.0)}
        raw=canonical(request);assert producer(raw)
        bad=raw.replace(b'"unit_frontage_m":4.0',b'"unit_frontage_m":4.00000000000000000001',1);assert bad!=raw
        with pytest.raises(ValueError,match="sin redondear"):producer(bad)
        response=asyncio.run(_http(True,"POST","/api/v1/plus-feasibility/"+path,content=bad,headers={"content-type":"application/json"}))
        assert response.status_code==422 and response.headers.get("content-type","").startswith("application/json")


def test_site_extra_or_unpaired_coordinate_rejected():
    s=sample();s["site"]["latitude"]=-33.5
    with pytest.raises(ValueError):evaluate_raw(canonical(s))
    s["site"]["longitude"]=-70.6;s["site"]["verified"]=True
    with pytest.raises(ValueError):evaluate_raw(canonical(s))


def test_screen_does_not_rank_missing_or_claim_source_verified():
    raw=canonical(screen_sample());b=assert_report(raw,screen_raw(raw))
    assert b["schema"]=="plus-candidate-screen/v1"
    assert b["candidates"][0]["status"]=="needs_information"
    assert b["ranked"] is False and b["roi_estimated"] is False


def test_attributed_actual_context_not_land_selection():
    b=json.loads(context_raw())
    assert b["source"]["license"]=="CC-BY-SA-4.0" and len(b["communes"])==6
    assert next(r for r in b["communes"] if r["commune"]=="Santiago")["resident_population_count"]==438856
    assert all(b[k] is False for k in ("ranked","land_inventory","sales_prediction","actual_site_geometry"))


async def _http(enabled,method,path,**kwargs):
    app=FastAPI();mount_if_enabled(app,enabled)
    import httpx
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=kwargs.pop("peer",("127.0.0.1",23456))),
                                 base_url="http://127.0.0.1:8769") as client:
        return await client.request(method,path,**kwargs)


def test_default_unmounted_and_opt_in_exact_response_header():
    path="/api/v1/plus-feasibility/evaluate"
    assert asyncio.run(_http(False,"POST",path,json=sample())).status_code==404
    r=asyncio.run(_http(True,"POST",path,json=sample()))
    assert r.status_code==200 and r.headers["x-plus-report-sha256"]==sha(r.content)
    assert r.headers["cache-control"]=="no-store"


@pytest.mark.parametrize("kwargs",[
    {"headers":{"Origin":"https://outside.example"}},
    {"headers":{"Host":"outside.example"}},
    {"headers":{"X-Forwarded-For":"127.0.0.1"}},
    {"peer":("192.0.2.10",23456)},
])
def test_opt_in_reject_nonlocal_origin_host_forwarding_peer(kwargs):
    r=asyncio.run(_http(True,"POST","/api/v1/plus-feasibility/evaluate",json=sample(),**kwargs))
    assert r.status_code==403


def test_body_cap_before_parse_and_content_type():
    path="/api/v1/plus-feasibility/evaluate"
    r=asyncio.run(_http(True,"POST",path,content=b"x"*(MAX_BODY+1),headers={"content-type":"application/json"}))
    assert r.status_code==413
    r=asyncio.run(_http(True,"POST",path,content=b"{}"))
    assert r.status_code==415


def test_context_and_screen_are_also_opt_in():
    for enabled,expected in [(False,404),(True,200)]:
        r=asyncio.run(_http(enabled,"GET","/api/v1/plus-feasibility/context"))
        assert r.status_code==expected
        if enabled:assert r.headers["x-plus-report-sha256"]==sha(r.content)
        r=asyncio.run(_http(enabled,"POST","/api/v1/plus-feasibility/screen",json=screen_sample()))
        assert r.status_code==expected


def test_transit_explicit_local_request_separate_from_scenario_and_source():
    from app.core.plus_feasibility import transit_raw
    req={"schema":"edivetra-plus-transit-request/v1","latitude":-33.41655,"longitude":-70.5972}
    raw=canonical(req)
    body=json.loads(transit_raw(raw))
    assert body["schema"]=="edivetra-plus-transit-report/v1" and body["request_sha256"]==sha(raw)
    assert body["reference"]["source"]["sample_count"]==36
    assert len(body["reference"]["references"])==3
    assert body["reference"]["site_recommendation"] is None
    assert body["reference"]["complete_transit_inventory"] is False
    path="/api/v1/plus-feasibility/transit"
    assert asyncio.run(_http(False,"POST",path,json=req)).status_code==404
    response=asyncio.run(_http(True,"POST",path,content=raw,headers={"content-type":"application/json"}))
    assert response.status_code==200 and response.content==transit_raw(raw)
    assert response.headers["x-plus-report-sha256"]==sha(response.content)
    assert asyncio.run(_http(True,"POST",path,json=req,peer=("192.0.2.10",23456))).status_code==403
    assert asyncio.run(_http(True,"POST",path,json={**req,"site_id":"x"})).status_code==422
    outside=json.loads(transit_raw(canonical({**req,"latitude":-34})))["reference"]
    assert outside["status"]=="outside_sample_bbox" and outside["references"]==[]


def test_context_manifest_tamper_fails_closed(tmp_path,monkeypatch):
    import app.core.plus_feasibility as core
    import shutil
    shutil.copy(core._CONTEXT/"comunas_sample.csv",tmp_path/"comunas_sample.csv")
    m=json.loads((core._CONTEXT/"manifest.json").read_bytes())
    m["publisher"]="Attribution forged";(tmp_path/"manifest.json").write_text(json.dumps(m))
    monkeypatch.setattr(core,"_CONTEXT",tmp_path)
    with pytest.raises(ValueError,match="Manifiesto"):core.context_raw()
    assert asyncio.run(_http(True,"GET","/api/v1/plus-feasibility/context")).status_code==404
@pytest.mark.parametrize("site",["cross-site","same-site","none","invalid"])
def test_foreign_browser_fetch_metadata_without_origin_blocks(site):
    for method,path,data in [
        ("POST","evaluate",sample()),
        ("POST","screen",screen_sample()),
        ("GET","context",None),
    ]:
        kwargs={"headers":{"Sec-Fetch-Site":site}}
        if data is not None:kwargs["json"]=data
        r=asyncio.run(_http(True,method,"/api/v1/plus-feasibility/"+path,**kwargs))
        assert r.status_code==403


def test_duplicate_fetch_metadata_and_content_type_rejected():
    route="/api/v1/plus-feasibility/evaluate"
    for headers,status in [
        ([("Content-Type","application/json"),("Content-Type","text/plain")],400),
        ([("Content-Type","application/json"),("Content-Type","application/json")],400),
        ([("Content-Type","application/json"),("Sec-Fetch-Site","same-origin"),("Sec-Fetch-Site","cross-site")],403),
    ]:
        r=asyncio.run(_http(True,"POST",route,headers=headers,content=canonical(sample())))
        assert r.status_code==status
    # Explicit browser same-origin metadata, no Origin on GET is legitimate.
    for method,path,data in [("POST","evaluate",sample()),("GET","context",None)]:
        kwargs={"headers":{"Sec-Fetch-Site":"same-origin"}}
        if data is not None:kwargs["json"]=data
        r=asyncio.run(_http(True,method,"/api/v1/plus-feasibility/"+path,**kwargs))
        assert r.status_code==200


def test_retail_concept_export_opt_in_exact_zip_and_lock():
    from app.api import plus_feasibility as api
    import zipfile,io
    geometry=sample()["geometry"]
    program={"unit_count":4,"unit_frontage_m":6,"unit_depth_m":14,"aisle_depth_m":3,"parking_rectangle":None}
    req={"schema":"edivetra-plus-retail-concept-export-request/v1","source_status":"synthetic",
         "parent_scenario_sha256":"a"*64,"geometry":geometry,"program":program}
    raw=canonical(req);path="/api/v1/plus-feasibility/retail-concept-export"
    kwargs={"content":raw,"headers":{"content-type":"application/json"}}
    assert asyncio.run(_http(False,"POST",path,**kwargs)).status_code==404
    assert asyncio.run(_http(True,"POST",path,peer=("192.0.2.10",1234),**kwargs)).status_code==403
    assert api._EXPORT_LOCK.acquire(blocking=False)
    try:assert asyncio.run(_http(True,"POST",path,**kwargs)).status_code==429
    finally:api._EXPORT_LOCK.release()
    response=asyncio.run(_http(True,"POST",path,**kwargs))
    assert response.status_code==200 and response.headers["content-type"]=="application/zip"
    assert response.headers["x-plus-report-sha256"]==sha(response.content)
    assert response.headers["x-plus-request-sha256"]==sha(raw)
    assert response.headers["cache-control"]=="no-store"
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert sorted(z.namelist())==["manifest.json","retail-concept.dxf","retail-concept.pdf"]
        manifest=json.loads(z.read("manifest.json"))
        assert manifest["parent_scenario_sha256"]=="a"*64 and manifest["source_status"]=="synthetic"
        assert manifest["professional_approval"] is False and manifest["submission_performed"] is False
    invalid=asyncio.run(_http(True,"POST",path,json={**req,"source_status":"verified"}))
    assert invalid.status_code==422 and "application/zip" not in invalid.headers["content-type"]
    blocked=asyncio.run(_http(True,"POST",path,json={**req,"program":{**program,"unit_count":100}}))
    assert blocked.status_code==422 and "application/zip" not in blocked.headers["content-type"]
    assert api._EXPORT_LOCK.acquire(blocking=False);api._EXPORT_LOCK.release()


def polygon_sample():
    request=sample();request["schema"]="edivetra-plus-polygon-scenario/v1"
    request["geometry"]={"parcel_vertices_m":[[0,0],[40,0],[40,30],[0,30]],
        "footprint_vertices_m":[[5,5],[25,5],[25,20],[5,20]],"setback_m":3,
        "max_coverage_ratio":.5,"max_floor_area_ratio":1,"floors":2,
        "floor_height_m":3,"max_height_m":6}
    return request


def test_polygon_scenario_exact_report_and_economics():
    from app.core.plus_feasibility import polygon_scenario_raw
    req=polygon_sample();raw=canonical(req);result=polygon_scenario_raw(raw)
    body=assert_report(raw,result);assert result==polygon_scenario_raw(raw)
    assert body["schema"]=="edivetra-plus-polygon-report/v1"
    assert body["status"]=="scenario_ready" and body["reasons"]==[]
    assert body["geometry"]["gross_floor_area_m2"]==600
    row=body["economics"]["scenarios"][0]
    assert row["gross_floor_area_m2"]==600 and row["net_leasable_area_m2"]==480
    assert row["noi_clp_annual"]==41472000
    assert all(v is False for v in body["site_evidence"].values())
    assert all(body[k] is False for k in ("professional_approval","investment_recommendation","zoning_compliance_verified"))


def test_polygon_scenario_blocks_footprint_and_economics_without_repair():
    from app.core.plus_feasibility import polygon_scenario_raw
    req=polygon_sample();req["geometry"]["setback_m"]=10
    req["site"]["availability"]="operator_declared_unavailable"
    raw=canonical(req);body=assert_report(raw,polygon_scenario_raw(raw))
    assert body["status"]=="scenario_blocked"
    assert body["reasons"]==["geometry_blocked","economics_blocked","site_declared_unavailable"]
    assert body["geometry"]["polygons"]["accepted_footprint"] is None
    assert body["economics"]["status"]=="blocked"


def test_polygon_route_opt_in_local_exact_and_reject_malformed():
    from app.core.plus_feasibility import polygon_scenario_raw
    path="/api/v1/plus-feasibility/polygon-scenario"
    req=polygon_sample();raw=canonical(req)
    assert asyncio.run(_http(False,"POST",path,json=req)).status_code==404
    response=asyncio.run(_http(True,"POST",path,content=raw,headers={"content-type":"application/json"}))
    assert response.status_code==200 and response.content==polygon_scenario_raw(raw)
    assert response.headers["x-plus-report-sha256"]==sha(response.content)
    assert response.headers["cache-control"]=="no-store"
    assert asyncio.run(_http(True,"POST",path,json=req,peer=("192.0.2.10",23456))).status_code==403
    assert asyncio.run(_http(True,"POST",path,json=req,headers={"Origin":"https://outside.example"})).status_code==403
    assert asyncio.run(_http(True,"POST",path,json=sample())).status_code==422
    assert asyncio.run(_http(True,"POST",path,json={**req,"source_verified":True})).status_code==422
