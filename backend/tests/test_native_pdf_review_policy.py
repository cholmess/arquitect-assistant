"""Versioned explicit native PDF prior/after evidence, never historical promotion."""
import json,io,zipfile
import pytest
from app.core.native_reissue import inspect_package,preview_reissue,export_reissue,PDF_REVIEW_POLICY,PDF_ACTION_FIELDS
from app.core.native_pdf_vectors import V2,LEGACY
from app.core.cad_revision import proposal_id
from test_native_reissue import initial,changed,mutate_zip

def legacy_first(archive):
    def mutate(fs):
        m=json.loads(fs['manifest.json']);m.pop('native_pdf_emission_policy')
        for s in [*m['sheets'],*(s for l in m['levels'] for s in l['sheets'])]:s.pop('native_pdf_emission')
        fs['manifest.json']=json.dumps(m).encode()
    return mutate_zip(archive,mutate)

@pytest.fixture(scope='module')
def mixed():
    archive,files,cfg,template=initial();old=legacy_first(archive);cur=changed(cfg);review=preview_reissue(old,files,files,template,cur)
    result=export_reissue(old,files,files,template,cur,review['confirmation_sha256']);return old,result,review,files,cur,template

def test_policy_preview_and_exact_copy_never_promoted(mixed):
    old,result,review,files,cur,t=mixed;a=inspect_package(old);b=inspect_package(result);r={x['discipline']:x for x in review['actions']}
    assert review['native_pdf_review_policy']==b['manifest']['native_pdf_review_policy']==PDF_REVIEW_POLICY
    assert r['arquitectura']['before_native_pdf_endpoint_status']=='legacy_unverified' and r['arquitectura']['after_native_pdf_endpoint_status']=='legacy_copy_unverified'
    assert r['alcantarillado']['after_native_pdf_endpoint_status']=='v2_check_required_on_generation'
    for sid,s in a['sheets'].items():
        if sid[1]=='arquitectura':assert all(a['files'][p]==b['files'][p] for p in s['files'])
    n=changed(cur,'R3','arquitectura');r2=preview_reissue(result,files,files,t,n);a2={x['discipline']:x for x in r2['actions']}
    assert a2['alcantarillado']['before_native_pdf_endpoint_status']=='prior_v2_rechecked' and a2['alcantarillado']['after_native_pdf_endpoint_status']=='v2_prior_rechecked_copy'
    assert a2['arquitectura']['after_native_pdf_endpoint_status']=='v2_check_required_on_generation'


def reseal(fs,edit):
    m=json.loads(fs['manifest.json']);r=json.loads(fs['native-reissue-review.json']);edit(m,r)
    r.pop('confirmation_sha256');d=proposal_id(r);r['confirmation_sha256']=d;m['native_reissue_confirmation_sha256']=d
    regenerated={x['discipline'] for x in r['actions'] if x['action'] in ('regenerated','added')}
    for s in [*m['sheets'],*(s for l in m['levels'] for s in l['sheets'])]:
        if s['discipline'] in regenerated:s['artifact_origin']['reference_sha256']=d
    fs['manifest.json']=json.dumps(m).encode();fs['native-reissue-review.json']=json.dumps(r).encode()

@pytest.mark.parametrize('case',['manifest_policy_missing','review_policy_missing','status_removed','legacy_promoted','regeneration_already_proven','legacy_after_schema_wrong','manifest_downgrade_all_fields_stay'])
def test_rehashed_contradictions_rejected(mixed,case):
    _,result,*_=mixed
    def edit(m,r):
        a=next(a for a in r['actions'] if a['discipline']=='arquitectura');b=next(a for a in r['actions'] if a['discipline']=='alcantarillado')
        if case=='manifest_policy_missing':m.pop('native_pdf_review_policy')
        elif case=='review_policy_missing':r.pop('native_pdf_review_policy')
        elif case=='status_removed':a.pop('before_native_pdf_endpoint_status')
        elif case=='legacy_promoted':a.update(before_native_pdf_emission_schema=V2,before_native_pdf_endpoint_status='prior_v2_rechecked',after_native_pdf_emission_schema=V2,after_native_pdf_endpoint_status='v2_prior_rechecked_copy')
        elif case=='regeneration_already_proven':b['after_native_pdf_endpoint_status']='v2_prior_rechecked_copy'
        elif case=='legacy_after_schema_wrong':a['after_native_pdf_emission_schema']=V2
        else:m.pop('native_pdf_review_policy');r.pop('native_pdf_review_policy')
    with pytest.raises(ValueError,match='PDF'):inspect_package(mutate_zip(result,lambda fs:reseal(fs,edit)))


def test_historical_report_without_policy_or_action_fields_still_readable(mixed):
    _,result,*_=mixed
    def old(m,r):
        m.pop('native_pdf_review_policy');r.pop('native_pdf_review_policy')
        for a in r['actions']:
            for k in PDF_ACTION_FIELDS:a.pop(k,None)
    # Coherently stripped history not authenticated: old review remains
    # readable with existing per-sheet legacy/v2 proof only. Never upgrades.
    parsed=inspect_package(mutate_zip(result,lambda fs:reseal(fs,old)))
    assert 'native_pdf_review_policy' not in parsed['manifest'] and parsed['sheets'][('Nivel 1','arquitectura')]['native_pdf_emission']['schema']==LEGACY
