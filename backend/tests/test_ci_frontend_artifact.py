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
    assert 'needs: [backend, backend-remaining, backend-third, frontend-tests, frontend, browser, verify-server-workspace, verify-server-workspace-v2]' in text and 'needs.browser.result' in text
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
    assert set(jobs)=={'backend','backend-remaining','backend-third','frontend-tests','frontend','browser','verify-server-workspace','verify-server-workspace-v2','verify'}
    assert 'python ../scripts/run_backend_shard.py --shard 0' in jobs['backend']
    assert 'python ../scripts/run_backend_shard.py --shard 1' in jobs['backend-remaining']
    assert 'python ../scripts/run_backend_shard.py --shard 2' in jobs['backend-third']
    assert 'BACKEND_C_DIGEST' in jobs['verify'] and 'BACKEND_C_PARTITION' in jobs['verify']
    assert 'BACKEND_A_DIGEST' in jobs['verify'] and 'BACKEND_B_DIGEST' in jobs['verify']
    assert 'test "$((BACKEND_A_SELECTED + BACKEND_B_SELECTED + BACKEND_C_SELECTED))" = "$BACKEND_A_TOTAL"' in jobs['verify']
    assert 'npm test -- --watchAll=false --runInBand' in jobs['frontend-tests']
    assert text.count('npm test -- --watchAll=false --runInBand')==1
    for name in ('frontend-tests','frontend','verify-server-workspace'):
        assert 'npm ci --no-audit --no-fund' in jobs[name]
        assert "node-version: '24'" in jobs[name]
    for name in ('backend','backend-remaining','backend-third','frontend-tests','frontend','verify-server-workspace'):
        assert not re.search(r'^    needs:',jobs[name],re.M)
        assert not re.search(r'^    if:',jobs[name],re.M)
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'false'" in jobs['frontend-tests']
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'false'" in jobs['frontend']
    assert "REACT_APP_ENABLE_SERVER_WORKSPACE: 'true'" in jobs['verify-server-workspace']
    assert 'npm run build' in jobs['frontend'] and 'npm run build' in jobs['verify-server-workspace']
    assert 'npm run build' not in jobs['frontend-tests']
    assert_https_colocation_contract(text)
    assert 'needs: frontend' in jobs['browser']
    assert 'max-parallel: 5' in jobs['browser']
    assert 'group: [coordination-ifc, release-cad, workspace, workspace-v2, native-office]' in jobs['browser']
    assert 'sudo apt-get update' not in jobs['browser']
    assert 'playwright==1.62.0' in (ROOT/'scripts/requirements-smoke.txt').read_text()
    assert 'python -m pip install -r backend/requirements.txt -r scripts/requirements-smoke.txt' in jobs['browser']
    assert jobs['browser'].index('python -m playwright install --with-deps chromium') < jobs['browser'].index('sudo apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa')
    for lang in ('eng','spa'):
        assert f'tesseract --list-langs | grep -Fx {lang}' in jobs['browser']
    for name in ('backend','backend-remaining','backend-third'):
        assert 'sudo apt-get update' in jobs[name]
        assert 'test "$(git rev-parse HEAD)" = "$GITHUB_SHA"' in jobs[name]
        assert 'partition_sha256:' in jobs[name] and 'shard_count:' in jobs[name]
        assert 'tesseract --list-langs | grep -Fx spa' in jobs[name]
        assert 'tesseract --list-langs | grep -Fx eng' in jobs[name]
    assert "needs['frontend-tests'].result" in jobs['verify']
    for name in ('BACKEND_RESULT','BACKEND_REMAINING_RESULT','BACKEND_THIRD_RESULT','FRONTEND_TESTS_RESULT','FRONTEND_RESULT','BROWSER_RESULT','SERVER_WORKSPACE_RESULT','SERVER_WORKSPACE_V2_RESULT'):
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
                   'document_review_declarations','document_review_receipt','receipt_inspector','literal_receipt_inspector','native_draft_receipt']
    assert all(text.count(f'python scripts/smoke_{name}.py')==1 for name in moved)
    # Preserve the native original-analysis browser executable override, and
    # independent strict-source replay on the release shard.
    assert re.search(r"      - name: Original-source CAD analysis and exact gate replay\n"
                     r"        if: matrix.group == 'release-cad'\n        run: \|\n"
                     r"(?:(?!      - name:)[\s\S])*?unset CHROMIUM_PATH\n"
                     r"          python scripts/smoke_gate_source_reverification.py",text)
    assert 'max-parallel: 5' in text
    assert 'group: [coordination-ifc, release-cad, workspace, workspace-v2, native-office]' in text


def assert_https_colocation_contract(text):
    jobs={name:body for name,body in re.findall(r'^  ([a-z0-9-]+):\n(.*?)(?=^  [a-z0-9-]+:\n|\Z)', text.split('jobs:\n',1)[1], re.M|re.S)}
    shared=jobs['verify-server-workspace'];sentinel=jobs['verify-server-workspace-v2']
    assert 'name: optional workspace HTTPS security smoke\n' in shared
    assert 'name: optional V2 workspace HTTPS security smoke\n' in sentinel
    assert re.search(r'^    timeout-minutes: 20$',shared,re.M)
    assert re.search(r'^    needs: verify-server-workspace$',sentinel,re.M)
    assert 'if: ${{ always() }}' in sentinel
    assert 'timeout-minutes: 5' in sentinel and 'uses:' not in sentinel
    assert 'continue-on-error' not in shared and 'continue-on-error' not in sentinel
    # The workflow proof depends on Actions' fail-fast shell semantics.
    assert '    defaults:\n      run:\n        shell: bash\n' in shared
    assert re.findall(r'^\s+shell: (.*)$',shared,re.M)==['bash']
    assert not re.search(r'^\s+shell:',sentinel,re.M)
    assert not re.search(r'^    if:',shared,re.M)
    assert not re.search(r'^        if:',sentinel,re.M)
    assert 'artifact' not in shared and 'cache:' not in shared
    assert shared.count('uses: actions/checkout@')==2
    assert shared.count('ref: ${{ github.sha }}')==2
    assert shared.count('persist-credentials: false')==2
    assert shared.count('path: workspace-v1\n')==1 and shared.count('path: workspace-v2\n')==1
    for name in ('frontend-tests','frontend'):
        assert "REACT_APP_ENABLE_SERVER_WORKSPACE_V2: 'false'" in jobs[name]

    def step(name):
        match=re.search(r'^      - name: '+re.escape(name)+r'\n(.*?)(?=^      - (?:name|uses):|\Z)',shared,re.M|re.S)
        assert match is not None
        body=match[1]
        assert not re.search(r'^        if:',body,re.M),name
        return body
    installs=[step('Install independent V1 backend and signed browser system dependencies'),
              step('Install independent V2 backend and browser using signed runner system dependencies')]
    builds=[step('Build separate exact V1 opted-in SPA'),step('Build separate exact V2 opted-in SPA')]
    for i in (1,2):
        dep=installs[i-1];build=builds[i-1]
        assert 'timeout-minutes: 15' in dep and f'working-directory: workspace-v{i}\n' in dep
        assert 'test "$(git rev-parse HEAD)" = "$GITHUB_SHA"' in dep
        assert 'checkout_status="$(git status --porcelain --untracked-files=all)"\n          test -z "$checkout_status"' in dep
        assert 'python -m pip install -r backend/requirements.txt -r scripts/requirements-smoke.txt' in dep
        assert 'python -m pip check' in dep
        for expr in ('python -m venv','source'):
            assert expr+' "$RUNNER_TEMP/workspace-https-v'+str(i)+'/python' in dep
        assert f'export PLAYWRIGHT_BROWSERS_PATH="$RUNNER_TEMP/workspace-https-v{i}/browser"' in dep
        assert f'export TMPDIR="$RUNNER_TEMP/workspace-https-v{i}/tmp"' in dep
        assert 'export PIP_NO_CACHE_DIR=1' in dep
        assert f'working-directory: workspace-v{i}/frontend' in build
        assert f'export npm_config_cache="$RUNNER_TEMP/workspace-https-v{i}/npm-cache"' in build
        assert 'npm ci --no-audit --no-fund' in build and 'npm run build' in build
        assert f"REACT_APP_ENABLE_SERVER_WORKSPACE: '{'true' if i==1 else 'false'}'" in build
        assert f"REACT_APP_ENABLE_SERVER_WORKSPACE_V2: '{'true' if i==2 else 'false'}'" in build
    assert shared.count('python -m playwright install --with-deps chromium')==1
    assert 'python -m playwright install --with-deps chromium' in installs[0]
    assert 'python -m playwright install chromium' in installs[1]
    assert '--with-deps' not in installs[1]
    expected=[
        ('Required local HTTPS V1 workspace smoke','v1-https',1,'python scripts/smoke_server_workspace_https.py'),
        ('Required V2 adversarial smoke against V1 opted-in SPA','v1-adversarial',1,'V2_EXPECT_V1_REMOTE=1 python scripts/smoke_workspace_v2_adversarial.py'),
        ('Required local HTTPS V2 workspace smoke','v2-https',2,'python scripts/smoke_server_workspace_v2_https.py'),
        ('Required local HTTPS V2 technical principal smoke','v2-principal',2,'python scripts/smoke_server_workspace_v2_principal_https.py'),
    ]
    def run_lines(body):
        # Exact executable statements, not a substring which also accepts
        # commented commands, || true, early exit or set +e.
        return body.split('        run: |\n',1)[1].rstrip().splitlines()
    for name,ident,mode,command in expected:
        body=step(name)
        assert f'id: {ident}' in body and f'working-directory: workspace-v{mode}\n' in body
        lines=[
            f'          source "$RUNNER_TEMP/workspace-https-v{mode}/python/bin/activate"',
            f'          export PLAYWRIGHT_BROWSERS_PATH="$RUNNER_TEMP/workspace-https-v{mode}/browser"',
            f'          export TMPDIR="$RUNNER_TEMP/workspace-https-v{mode}/tmp"',
            '          unset CHROMIUM_PATH',
        ]
        if mode==2:
            lines.append('          export REMOTE_V2_BACKEND="$GITHUB_WORKSPACE/workspace-v2/backend"')
        assert run_lines(body)==lines+['          '+command]
        assert shared.count(command)==1
    proof=step('Require four exact-head HTTPS smoke outcomes')
    assert 'id: https-proof' in proof
    outcome_lines=[]
    for _,ident,_,_ in expected:
        var=ident.upper().replace('-','_')
        assert f"{var}: ${{{{ steps['{ident}'].outcome }}}}" in proof
        outcome_lines.append(f'          test "${var}" = success')
    assert run_lines(proof)==outcome_lines+[
        '          for checkout in workspace-v1 workspace-v2; do',
        '            test "$(git -C "$checkout" rev-parse HEAD)" = "$GITHUB_SHA"',
        '            checkout_status="$(git -C "$checkout" status --porcelain --untracked-files=all)"',
        '            test -z "$checkout_status"',
        '          done',
        """          printf 'sha=%s\\n' "$GITHUB_SHA" >> "$GITHUB_OUTPUT" """.rstrip(),
        """          printf 'modes=v1-https,v1-adversarial,v2-https,v2-principal\\n' >> "$GITHUB_OUTPUT" """.rstrip(),
    ]
    assert "verified_sha: ${{ steps['https-proof'].outputs.sha }}" in shared
    assert "verified_modes: ${{ steps['https-proof'].outputs.modes }}" in shared
    assert "HTTPS_RESULT: ${{ needs['verify-server-workspace'].result }}" in sentinel
    assert "HTTPS_SHA: ${{ needs['verify-server-workspace'].outputs.verified_sha }}" in sentinel
    assert "HTTPS_MODES: ${{ needs['verify-server-workspace'].outputs.verified_modes }}" in sentinel
    assert run_lines(sentinel.rstrip())==[
        '          test "$HTTPS_RESULT" = success',
        '          test "$HTTPS_SHA" = "$GITHUB_SHA"',
        """          test "$HTTPS_MODES" = 'v1-https,v1-adversarial,v2-https,v2-principal'""",
    ]
    aggregate=jobs['verify']
    assert "SERVER_WORKSPACE_RESULT: ${{ needs['verify-server-workspace'].result }}" in aggregate
    assert "SERVER_WORKSPACE_V2_RESULT: ${{ needs['verify-server-workspace-v2'].result }}" in aggregate
    assert not re.search(r'^\s+shell:',aggregate,re.M)
    assert not re.search(r'^        if:',aggregate,re.M)
    assert run_lines(aggregate)[-2:]==['          test "$SERVER_WORKSPACE_RESULT" = success',
                                      '          test "$SERVER_WORKSPACE_V2_RESULT" = success']


def test_optional_v2_remote_runs_only_separately_opted_in_https():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    assert_https_colocation_contract(text)


@pytest.mark.parametrize("old,new",[
    ('          python scripts/smoke_server_workspace_v2_principal_https.py\n',''),
    ('id: v2-principal\n','id: v2-principal\n        if: false\n'),
    ('working-directory: workspace-v2/frontend','working-directory: workspace-v1/frontend'),
    ("REACT_APP_ENABLE_SERVER_WORKSPACE_V2: 'true'","REACT_APP_ENABLE_SERVER_WORKSPACE_V2: 'false'"),
    ('python -m playwright install chromium','python -m playwright install --with-deps chromium'),
    ('test "$V2_PRINCIPAL" = success','true'),
    ('test "$HTTPS_SHA" = "$GITHUB_SHA"','true'),
    ('workspace-https-v2/browser','workspace-https-v1/browser'),
    ('python scripts/smoke_server_workspace_v2_principal_https.py','python scripts/smoke_server_workspace_v2_principal_https.py || true'),
    ('python scripts/smoke_server_workspace_v2_https.py','# python scripts/smoke_server_workspace_v2_https.py'),
    ('test "$V2_PRINCIPAL" = success','test "$V2_PRINCIPAL" = success || true'),
    ('test "$HTTPS_SHA" = "$GITHUB_SHA"','test "$HTTPS_SHA" = "$GITHUB_SHA" || true'),
    ('          unset CHROMIUM_PATH\n','          set +e\n          unset CHROMIUM_PATH\n'),
    ('id: v2-https\n','id: v2-https\n        shell: bash {0}\n'),
    ('test "$SERVER_WORKSPACE_RESULT" = success','test "$SERVER_WORKSPACE_RESULT" = success || true'),
    ('test "$SERVER_WORKSPACE_V2_RESULT" = success','test "$SERVER_WORKSPACE_V2_RESULT" = success || true'),
])
def test_optional_shared_https_contract_rejects_mutation(old,new):
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    assert old in text
    with pytest.raises(AssertionError):
        assert_https_colocation_contract(text.replace(old,new))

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
    assert 'python scripts/smoke_local_work_order_portal.py' in match[1]
    assert text.count('python scripts/smoke_local_work_order_portal.py')==1
    assert 'python scripts/smoke_local_drawing_portal.py' in match[1]
    assert text.count('python scripts/smoke_local_drawing_portal.py')==1
    assert 'python scripts/smoke_local_combined_drawing_portal.py' in match[1]
    assert text.count('python scripts/smoke_local_combined_drawing_portal.py')==1
    assert 'python scripts/smoke_local_drawing_composer.py' in match[1]
    assert text.count('python scripts/smoke_local_drawing_composer.py')==1
    assert 'python scripts/smoke_local_guided_ordinary.py' not in match[1]
    assert 'python scripts/smoke_local_native_stationery_profile.py' not in match[1]
    # The mandatory raw drawing composer smoke already executes the exact
    # adversarial exercise, so intentionally do not launch it twice.
    composer=(ROOT/'scripts/smoke_local_drawing_composer.py').read_text()
    assert 'from smoke_local_drawing_composer_adversarial import exercise' in composer
    assert 'exercise(b,files,inv,choice,expected,drawing.canonical(order),ASSETS)' in composer
    assert 'python scripts/smoke_local_drawing_composer_adversarial.py' not in text
    assert 'python scripts/smoke_local_mixed_drawing_portal.py' in match[1]
    assert text.count('python scripts/smoke_local_mixed_drawing_portal.py')==1
    assert 'python scripts/smoke_local_labelled_mixed_drawing_portal.py' in match[1]
    assert text.count('python scripts/smoke_local_labelled_mixed_drawing_portal.py')==1
    assert 'python scripts/smoke_guided_mixed_composer_portal.py' not in match[1]
    assert 'python scripts/smoke_local_mixed_revision_portal.py' not in match[1]
    assert 'python scripts/smoke_local_portal_privacy.py' in match[1]
    assert text.count('python scripts/smoke_local_portal_privacy.py')==1
    assert 'python scripts/smoke_local_readiness_handoff.py' in match[1]
    assert text.count('python scripts/smoke_local_readiness_handoff.py')==1
    assert 'python scripts/smoke_mixed_stationery_profile.py' not in match[1]
    for script in ('smoke_local_portal_composer.py','smoke_local_portal_composer_adversarial.py'):
        assert f'python scripts/{script}' in match[1]
        assert text.count(f'python scripts/{script}')==1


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
    assert 'python scripts/smoke_agent_dossier_handoff.py' in step
    assert text.count('python scripts/smoke_agent_dossier_handoff.py')==1
    assert 'python scripts/smoke_agent_config_export.py' in step
    assert text.count('python scripts/smoke_agent_config_export.py')==1
    assert 'python scripts/smoke_edivetra_brand.py' in step
    assert text.count('python scripts/smoke_edivetra_brand.py')==1
    assert 'python scripts/smoke_local_source_readiness.py' in step
    assert text.count('python scripts/smoke_local_source_readiness.py')==1


def test_role_target_read_only_smoke_remains_required():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    step=text.split('      - name: Native office titleblock, repeated reissue and PDF field proof',1)[1].split('      - name:',1)[0]
    assert "if: matrix.group == 'native-office'" in step
    assert 'python scripts/smoke_role_target_preflight.py' in step
    assert text.count('python scripts/smoke_role_target_preflight.py')==1

def test_shared_https_proof_and_sentinel_shell_fail_closed(tmp_path):
    import os,subprocess,textwrap
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    def run_script(name):
        block=re.search(r'^      - name: '+re.escape(name)+r'\n(.*?)(?=^      - (?:name|uses):|^  [a-z0-9-]+:|\Z)',text,re.M|re.S)[1]
        return textwrap.dedent(block.split('        run: |\n',1)[1])
    proof=run_script('Require four exact-head HTTPS smoke outcomes')
    sentinel=run_script('Require exact-head combined HTTPS proof')
    sha='1'*40;output=tmp_path/'output'
    env={**os.environ,'GITHUB_SHA':sha,'GITHUB_OUTPUT':str(output)}
    outcomes={k:'success' for k in ('V1_HTTPS','V1_ADVERSARIAL','V2_HTTPS','V2_PRINCIPAL')}
    for key in outcomes:
        for status in ('skipped','failure','cancelled'):
            result=subprocess.run(['bash','-euo','pipefail','-c',proof],cwd=tmp_path,
                env={**env,**outcomes,key:status},capture_output=True)
            assert result.returncode!=0 and not output.exists()
    first=tmp_path/'workspace-v1'
    subprocess.run(['git','init','--quiet',str(first)],check=True)
    (first/'sentinel.txt').write_text('same exact event tree')
    subprocess.run(['git','-C',str(first),'add','sentinel.txt'],check=True)
    subprocess.run(['git','-C',str(first),'-c','user.name=CI fixture','-c','user.email=ci@example.invalid','commit','-qm','event checkout'],check=True)
    second=tmp_path/'workspace-v2'
    subprocess.run(['git','clone','--quiet',str(first),str(second)],check=True)
    sha=subprocess.check_output(['git','-C',str(first),'rev-parse','HEAD'],text=True).strip()
    env['GITHUB_SHA']=sha
    assert subprocess.run(['bash','-euo','pipefail','-c',proof],cwd=tmp_path,
        env={**env,**outcomes},capture_output=True).returncode==0
    assert output.read_text()==f'sha={sha}\nmodes=v1-https,v1-adversarial,v2-https,v2-principal\n'
    output.unlink()
    (second/'untracked.txt').write_text('unexpected')
    assert subprocess.run(['bash','-euo','pipefail','-c',proof],cwd=tmp_path,
        env={**env,**outcomes},capture_output=True).returncode!=0
    assert not output.exists()
    (second/'untracked.txt').unlink()
    # A failing command substitution returns no stdout. Putting git status
    # inside test -z would swallow the nonzero exit and claim cleanliness.
    index=second/'.git/index'
    old_index=index.read_bytes()
    index.write_bytes(b'broken')
    assert subprocess.check_output(['git','-C',str(second),'rev-parse','HEAD'],text=True).strip()==sha
    result=subprocess.run(['bash','-euo','pipefail','-c',proof],cwd=tmp_path,env={**env,**outcomes},capture_output=True)
    assert result.returncode!=0 and b'fatal:' in result.stderr and not output.exists()
    index.write_bytes(old_index)
    subprocess.run(['git','-C',str(second),'-c','user.name=CI fixture','-c','user.email=ci@example.invalid','commit','--allow-empty','-qm','wrong head'],check=True)
    assert subprocess.run(['bash','-euo','pipefail','-c',proof],cwd=tmp_path,
        env={**env,**outcomes},capture_output=True).returncode!=0
    assert not output.exists()
    valid={'HTTPS_RESULT':'success','HTTPS_SHA':sha,'HTTPS_MODES':'v1-https,v1-adversarial,v2-https,v2-principal'}
    for override in ({},{'HTTPS_RESULT':'failure'},{'HTTPS_RESULT':'skipped'},{'HTTPS_RESULT':'cancelled'},
                     {'HTTPS_SHA':'2'*40},{'HTTPS_SHA':''},{'HTTPS_MODES':'v1-https,v2-https'}):
        result=subprocess.run(['bash','-euo','pipefail','-c',sentinel],cwd=tmp_path,
            env={**env,**valid,**override},capture_output=True)
        assert (result.returncode==0)==(not override)


def test_three_shard_aggregate_rejects_wrong_or_incomplete_exact_proof():
    import os,subprocess
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    body=text.split('  verify:\n',1)[1].split('        run: |\n',1)[1]
    script='\n'.join(line[10:] for line in body.splitlines())
    env={**os.environ,**{k:'success' for k in ('BACKEND_RESULT','BACKEND_REMAINING_RESULT','BACKEND_THIRD_RESULT',
          'FRONTEND_TESTS_RESULT','FRONTEND_RESULT','BROWSER_RESULT','SERVER_WORKSPACE_RESULT','SERVER_WORKSPACE_V2_RESULT')}}
    for i,k in enumerate('ABC'):
        env.update({f'BACKEND_{k}_SHARD':str(i),f'BACKEND_{k}_SHARD_COUNT':'3',
                    f'BACKEND_{k}_TOTAL':'12',f'BACKEND_{k}_SELECTED':'4',f'BACKEND_{k}_EXECUTED':'4',
                    f'BACKEND_{k}_DIGEST':'a'*64,f'BACKEND_{k}_PARTITION':'b'*64})
    def run(e):
        return subprocess.run(['bash','-e','-c',script],env=e,capture_output=True,timeout=5).returncode
    assert run(env)==0
    for k,v in {'BACKEND_THIRD_RESULT':'skipped','BACKEND_REMAINING_RESULT':'cancelled','BACKEND_RESULT':'failure',
                'BACKEND_C_SHARD':'1','BACKEND_C_SHARD_COUNT':'2','BACKEND_C_DIGEST':'c'*64,
                'BACKEND_A_PARTITION':'','BACKEND_C_PARTITION':'c'*64,'BACKEND_C_TOTAL':'13',
                'BACKEND_C_EXECUTED':'3','BACKEND_C_SELECTED':'0','BACKEND_A_SELECTED':'04',
                'BROWSER_RESULT':'failure','SERVER_WORKSPACE_V2_RESULT':'skipped'}.items():
        assert run({**env,k:v})!=0,k
    assert run({**env,'BACKEND_C_SELECTED':'5','BACKEND_C_EXECUTED':'5'})!=0


def test_rebalanced_native_operator_smokes_remain_exactly_once():
    text=(ROOT/'.github/workflows/ci.yml').read_text()
    required={
        'Guided mixed native composer independent portal': ('release-cad',(
            'smoke_guided_mixed_composer_portal.py',)),
        'Repeated ordinary and mixed native operator independent portals': ('workspace-v2',(
            'smoke_local_guided_ordinary.py','smoke_local_native_stationery_profile.py',
            'smoke_local_mixed_revision_portal.py','smoke_mixed_stationery_profile.py')),
    }
    for name,(group,scripts) in required.items():
        step=text.split(f'      - name: {name}\n',1)[1].split('      - name:',1)[0]
        assert step.startswith(f"        if: matrix.group == '{group}'\n        run: |\n")
        assert step.splitlines()[2:]==[f'          python scripts/{script}' for script in scripts]
        assert all(text.count(f'python scripts/{script}')==1 for script in scripts)
