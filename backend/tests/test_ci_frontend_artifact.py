"""Local build handoff regression; no Actions credentials/network required."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import zipfile

import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('ci_frontend_artifact',ROOT/'scripts/ci_frontend_artifact.py')
ci=importlib.util.module_from_spec(spec);spec.loader.exec_module(ci)


@pytest.fixture
def checkout(tmp_path):
    frontend=tmp_path/'frontend';frontend.mkdir();(frontend/'package-lock.json').write_text('{"lockfileVersion":3}')
    subprocess.run(['git','init','--quiet',str(tmp_path)],check=True)
    subprocess.run(['git','-C',str(tmp_path),'-c','user.name=CI fixture','-c','user.email=ci@example.invalid','add','frontend/package-lock.json'],check=True)
    subprocess.run(['git','-C',str(tmp_path),'-c','user.name=CI fixture','-c','user.email=ci@example.invalid','commit','-qm','fixture checkout'],check=True)
    sha=subprocess.check_output(['git','-C',str(tmp_path),'rev-parse','HEAD'],text=True).strip()
    build=frontend/'build';(build/'static/js').mkdir(parents=True);(build/'index.html').write_bytes(b'<html>synthetic</html>');(build/'static/js/main.js').write_bytes(b'console.log(1);')
    return tmp_path,sha,build


def test_roundtrip_exact_checkout_lock_and_build_bytes(checkout):
    root,sha,build=checkout;archive=root/'frontend.zip';digest=ci.pack(root,archive,sha)
    assert ci.digest_file(archive)==digest
    shutil.rmtree(build)
    assert ci.restore(root,archive,sha,digest)==2
    assert (build/'index.html').read_bytes()==b'<html>synthetic</html>' and (build/'static/js/main.js').read_bytes()==b'console.log(1);'
    with pytest.raises(ci.ArtifactError,match='overwrite'):ci.restore(root,archive,sha,digest)


def test_wrong_sha_and_tampered_archive_or_lock_fail_before_restore(checkout):
    root,sha,build=checkout;archive=root/'frontend.zip'
    with pytest.raises(ci.ArtifactError,match='checkout SHA'):ci.pack(root,archive,'0'*40)
    digest=ci.pack(root,archive,sha);shutil.rmtree(build)
    with pytest.raises(ci.ArtifactError,match='archive SHA'):ci.restore(root,archive,sha,'0'*64)
    (root/'frontend/package-lock.json').write_text('{"changed":true}')
    with pytest.raises(ci.ArtifactError,match='source/version'):ci.restore(root,archive,sha,digest)
    assert not build.exists()


def test_reject_symlink_and_hidden_in_pack(checkout):
    root,sha,build=checkout;archive=root/'frontend.zip'
    symlink=build/'other.js';symlink.symlink_to(build/'static/js/main.js')
    with pytest.raises(ci.ArtifactError,match='Symlinks'):ci.pack(root,archive,sha)
    symlink.unlink();(build/'.env').write_text('FAKE_TEST_SECRET')
    with pytest.raises(ci.ArtifactError,match='Unsafe artifact path'):ci.pack(root,archive,sha)
    assert not archive.exists()


@pytest.mark.parametrize('mutation',['traversal','extra','member-hash','symlink'])
def test_malformed_archive_fails_closed_even_with_its_new_digest(checkout,mutation):
    root,sha,build=checkout;archive=root/'frontend.zip';ci.pack(root,archive,sha);shutil.rmtree(build)
    with zipfile.ZipFile(archive) as z:parts={n:z.read(n) for n in z.namelist()}
    manifest=json.loads(parts['manifest.json'])
    if mutation=='traversal':
        data=b'bad';name='../escape';manifest['files'].append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()});parts['build/'+name]=data
        parts['manifest.json']=ci.canonical(manifest)
    if mutation=='extra':parts['unexpected.txt']=b'extra'
    if mutation=='member-hash':parts['build/index.html']=b'x'*len(parts['build/index.html'])
    altered=root/'altered.zip'
    with zipfile.ZipFile(altered,'w') as z:
        for n,b in parts.items():
            if mutation=='symlink' and n=='build/index.html':
                info=zipfile.ZipInfo(n);info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(info,b)
            else:ci.zip_member(z,n,b)
    with pytest.raises(ci.ArtifactError):ci.restore(root,altered,sha,ci.digest_file(altered))
    assert not build.exists() and not (root/'frontend/escape').exists()


def test_ci_keeps_all_previous_smokes_pinned_and_aggregate_required():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    required=['coordination','release_ledger','release_session','release_session_adversarial','ledger_dossier','sheet_binding_table','guided_change_sheet','guided_release_adversarial','release_review_package','review_archive_replay','review_archive_receipt','document_review_declarations','document_review_receipt','gate_title_profile','gate_binding_candidates','ifc_products','ifc_product_delta',
              'project_review','project_workspace','original_source_analysis','native_office_reissue','office_profile_closure','guided_native_mapping','gate_capacity_browser','office_format_triage','office_literal_register','office_literal_reverify','manual_literal_operator','pdf_change_fields','pdf_field_ocr',
              'ifc_closure_verification','ifc_authored_scope','ifc_cross_guid','receipt_inspector','gate_source_reverification','literal_receipt_inspector','example_onboarding','contract_milestones','dossier_dependencies',
              'cde_repeat_register','v1_memory_navigation','first_use','retail_templates','server_workspace_https','server_workspace_v2_https','workspace_v2_local','workspace_v2_restore','workspace_v2_release_scope',
              'workspace_v2_adversarial','workspace_v2_master_readiness','portfolio_first_use']
    for name in required:assert text.count(f'python scripts/smoke_{name}.py')==(4 if name == 'ledger_dossier' else 2 if name in {'cde_repeat_register', 'workspace_v2_adversarial'} else 1),name
    assert 'LEDGER_DOSSIER_V2=1 python scripts/smoke_ledger_dossier.py' in text
    ledger_calls = re.findall(r'^\s*(.*python scripts/smoke_ledger_dossier\.py)$', text, re.M)
    assert set(ledger_calls)=={
        'python scripts/smoke_ledger_dossier.py',
        'LEDGER_DOSSIER_V2=1 python scripts/smoke_ledger_dossier.py',
        'LEDGER_DOSSIER_BOUNDED_CHANGE=1 python scripts/smoke_ledger_dossier.py',
        'LEDGER_DOSSIER_BOUNDED_CHANGE=1 LEDGER_DOSSIER_V2=1 python scripts/smoke_ledger_dossier.py',
    }
    assert 'CDE_WORKSPACE_V2=1 python scripts/smoke_cde_repeat_register.py' in text
    assert 'V2_EXPECT_V1_REMOTE=1 python scripts/smoke_workspace_v2_adversarial.py' in text
    assert "LEDGER_NATIVE: '1'" in text and "LEDGER_GATE_BROWSER: '1'" in text
    assert 'fail-fast: false' in text and 'name: backend, frontend and browser' in text and 'if: ${{ always() }}' in text
    assert 'needs: [backend, backend-remaining, frontend-tests, frontend, browser, verify-server-workspace, verify-server-workspace-v2]' in text and 'needs.browser.result' in text
    assert "needs['verify-server-workspace'].result" in text and 'test "$SERVER_WORKSPACE_RESULT" = success' in text
    assert 'actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02' in text
    assert 'actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093' in text
    assert 'artifact-ids: ${{ needs.frontend.outputs.artifact_id }}' in text and 'expected-digest' in text
    assert 'REACT_APP_ENABLE_SERVER_WORKSPACE: \'false\'' in text
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'true'" in text
    assert 'pull_request_target' not in text and 'continue-on-error' not in text and 'secrets.' not in text
    actions=re.findall(r'uses: ([^\s]+)',text)
    assert actions and all(re.fullmatch(r'actions/[a-z-]+@[0-9a-f]{40}',action) for action in actions)
    assert text.count('persist-credentials: false')==text.count('uses: actions/checkout@')
    assert text.count('ref: ${{ github.sha }}')==text.count('uses: actions/checkout@')


def test_ci_critical_path_parallelism_has_no_coverage_shortcut():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    # The job IDs are stable integration boundaries: the artifact producer
    # retains frontend, while independent full Jest remains required.
    jobs={name:body for name,body in re.findall(r'^  ([a-z0-9-]+):\n(.*?)(?=^  [a-z0-9-]+:\n|\Z)', text.split('jobs:\n',1)[1], re.M|re.S)}
    assert set(jobs)=={'backend','backend-remaining','frontend-tests','frontend','browser','verify-server-workspace','verify-server-workspace-v2','verify'}
    assert 'python ../scripts/run_backend_shard.py --shard 0' in jobs['backend']
    assert 'python ../scripts/run_backend_shard.py --shard 1' in jobs['backend-remaining']
    assert 'BACKEND_A_DIGEST' in jobs['verify'] and 'BACKEND_B_DIGEST' in jobs['verify']
    assert 'test "$((BACKEND_A_SELECTED + BACKEND_B_SELECTED))" = "$BACKEND_A_TOTAL"' in jobs['verify']
    assert 'npm test -- --watchAll=false --runInBand' in jobs['frontend-tests']
    assert text.count('npm test -- --watchAll=false --runInBand')==1
    for name in ('frontend-tests','frontend','verify-server-workspace','verify-server-workspace-v2'):
        assert 'npm ci --no-audit --no-fund' in jobs[name]
        assert "node-version: '24'" in jobs[name]
    for name in ('backend','backend-remaining','frontend-tests','frontend','verify-server-workspace','verify-server-workspace-v2'):
        assert not re.search(r'^    needs:',jobs[name],re.M)
        assert not re.search(r'^    if:',jobs[name],re.M)
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'false'" in jobs['frontend-tests']
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'false'" in jobs['frontend']
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'true'" in jobs['verify-server-workspace']
    assert 'npm run build' in jobs['frontend'] and 'npm run build' in jobs['verify-server-workspace']
    assert 'npm run build' not in jobs['frontend-tests']
    # Preserve explicit dependency ceiling and required security checks
    # while reserving post-install time for the opt-in V2 build/smoke.
    v2=jobs['verify-server-workspace-v2']
    assert re.search(r'^    timeout-minutes: 20$',v2,re.M)
    assert re.search(r'^      - name: Install bounded backend and browser dependencies\n        timeout-minutes: 15\n        run: \|$',v2,re.M)
    assert v2.count('python -m playwright install --with-deps chromium')==1
    assert v2.count('python scripts/smoke_server_workspace_v2_https.py')==1
    assert v2.count('python scripts/smoke_server_workspace_v2_principal_https.py')==1
    assert 'needs: frontend' in jobs['browser']
    assert 'max-parallel: 5' in jobs['browser']
    assert 'group: [coordination-ifc, release-cad, workspace, workspace-v2, native-office]' in jobs['browser']
    assert 'sudo apt-get update' not in jobs['browser']
    assert 'playwright==1.62.0' in (ROOT/'scripts/requirements-smoke.txt').read_text()
    assert 'python -m pip install -r backend/requirements.txt -r scripts/requirements-smoke.txt' in jobs['browser']
    assert jobs['browser'].index('python -m playwright install --with-deps chromium') < jobs['browser'].index('sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa')
    for lang in ('eng','spa'):
        assert f'tesseract --list-langs | grep -Fx {lang}' in jobs['browser']
    for name in ('backend','backend-remaining'):
        assert 'sudo apt-get update' in jobs[name]
        assert 'tesseract --list-langs | grep -Fx spa' in jobs[name]
        assert 'tesseract --list-langs | grep -Fx eng' in jobs[name]
    assert "needs['frontend-tests'].result" in jobs['verify']
    for name in ('BACKEND_RESULT','BACKEND_REMAINING_RESULT','FRONTEND_TESTS_RESULT','FRONTEND_RESULT','BROWSER_RESULT','SERVER_WORKSPACE_RESULT','SERVER_WORKSPACE_V2_RESULT'):
        assert f'test "${name}" = success' in jobs['verify']
    assert 'expected-commit "$GITHUB_SHA"' in jobs['frontend']
    assert 'expected-commit "$GITHUB_SHA"' in jobs['browser']
    assert 'expected-digest "$EXPECTED_ARCHIVE_SHA256"' in jobs['browser']
    assert 'artifact-ids: ${{ needs.frontend.outputs.artifact_id }}' in jobs['browser']
    assert 'uses: actions/upload-artifact@' not in jobs['frontend-tests']
    assert 'uses: actions/upload-artifact@' not in jobs['verify-server-workspace']
    # No conditionally skipped mandatory check or checkout credential expansion.
    assert 'permissions:\n  contents: read' in text
    assert 'cache:' not in text and 'restore-keys:' not in text


def test_archived_review_receipts_remain_required_on_workspace_shard():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    match=re.search(r"      - name: Archived review and received-only receipt intake browser\n"
                    r"        if: matrix.group == 'workspace'\n        run: \|\n"
                    r"((?:          python scripts/smoke_[a-z0-9_]+\.py\n)+)",text)
    assert match is not None
    moved=re.findall(r'smoke_([a-z0-9_]+)\.py',match[1])
    assert moved==['release_review_package','review_archive_replay','review_archive_receipt',
                   'document_review_declarations','document_review_receipt','receipt_inspector','literal_receipt_inspector']
    assert all(text.count(f'python scripts/smoke_{name}.py')==1 for name in moved)
    # Preserve the native original-analysis browser executable override, and
    # independent strict-source replay on the release shard.
    assert re.search(r"      - name: Original-source CAD analysis and exact gate replay\n"
                     r"        if: matrix.group == 'release-cad'\n        run: \|\n"
                     r"(?:(?!      - name:)[\s\S])*?unset CHROMIUM_PATH\n"
                     r"          python scripts/smoke_gate_source_reverification.py",text)
    assert 'max-parallel: 5' in text
    assert 'group: [coordination-ifc, release-cad, workspace, workspace-v2, native-office]' in text


def test_optional_v2_remote_runs_only_separately_opted_in_https():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    jobs={name:body for name,body in re.findall(r'^  ([a-z0-9-]+):\n(.*?)(?=^  [a-z0-9-]+:\n|\Z)', text.split('jobs:\n',1)[1], re.M|re.S)}
    for name in ('frontend-tests','frontend','verify-server-workspace'):
        assert "REACT_APP_ENABLE_SERVER_WORKSPACE_V2: 'false'" in jobs[name]
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'false'" in jobs['verify-server-workspace-v2']
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE_V2: 'true'" in jobs['verify-server-workspace-v2']
    assert 'python scripts/smoke_server_workspace_v2_https.py' in jobs['verify-server-workspace-v2']
    assert 'python scripts/smoke_server_workspace_v2_principal_https.py' in jobs['verify-server-workspace-v2']
    assert "needs['verify-server-workspace-v2'].result" in jobs['verify']
    assert 'test "$SERVER_WORKSPACE_V2_RESULT" = success' in jobs['verify']


def test_specialty_receipt_is_required_on_coordination_shard():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    match=re.search(r"      - name: Browser coordination and IFC products / revisions / mixed closure\n"
                    r"        if: matrix.group == 'coordination-ifc'\n        run: \|\n"
                    r"((?:          python scripts/smoke_[a-z0-9_]+\.py\n)+)",text)
    assert match is not None
    assert 'python scripts/smoke_specialty_portable_receipt.py' in match[1]
    assert text.count('python scripts/smoke_specialty_portable_receipt.py')==1
    assert 'python scripts/smoke_full_contract_operator_receipt.py' in match[1]
    assert text.count('python scripts/smoke_full_contract_operator_receipt.py')==1
    assert 'python scripts/smoke_decision_source_binding.py' in match[1]
    assert text.count('python scripts/smoke_decision_source_binding.py')==1


def test_exact_closure_recovery_both_modes_are_required():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    step=text.split('      - name: Durable local v2 activation, exact restore, adversarial CAS and CDE repeat',1)[1].split('      - name:',1)[0]
    assert "if: matrix.group == 'workspace-v2'" in step
    assert '          python scripts/smoke_closure_recovery.py\n' in step
    assert '          CLOSURE_DIRECT_COMBINED=1 python scripts/smoke_closure_recovery.py\n' in step
    assert text.count('python scripts/smoke_closure_recovery.py')==2


def test_applicability_workspace_actions_remain_required():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    step=text.split('      - name: Project review, dossier workspace, sample onboarding and contractual milestones',1)[1].split('      - name:',1)[0]
    assert "if: matrix.group == 'workspace'" in step
    assert 'python scripts/smoke_applicability_actions.py' in step
    assert text.count('python scripts/smoke_applicability_actions.py')==1
    assert 'python scripts/smoke_project_workplan.py' in step
    assert text.count('python scripts/smoke_project_workplan.py')==1


def test_role_target_read_only_smoke_remains_required():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    step=text.split('      - name: Native office titleblock, repeated reissue and PDF field proof',1)[1].split('      - name:',1)[0]
    assert "if: matrix.group == 'native-office'" in step
    assert 'python scripts/smoke_role_target_preflight.py' in step
    assert text.count('python scripts/smoke_role_target_preflight.py')==1
