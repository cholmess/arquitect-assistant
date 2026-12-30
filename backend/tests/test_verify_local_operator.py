"""Read-only local admin preflight, never launch an operator."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("local_preflight",ROOT/"scripts/verify_local_operator.py")
tool=importlib.util.module_from_spec(spec);spec.loader.exec_module(tool)


@pytest.mark.parametrize("env",[{"HTTPS_PROXY":"SECRET"},{"ssh_connection":"SECRET"},{"GIT_DIR":"/wrong"},
                                {"PYTHONPATH":"SECRET"},{"LD_PRELOAD":"SECRET"},{"PIP_PROXY":"SECRET"}])
def test_no_proxy_remote_or_path_overrides(env,monkeypatch):
    monkeypatch.setattr(tool.sys,"flags",SimpleNamespace(isolated=True,dont_write_bytecode=True,no_site=True))
    with pytest.raises(RuntimeError,match="proxy") as e:tool.local_environment(env)
    assert "SECRET" not in str(e.value)


def test_requires_isolation(monkeypatch):
    monkeypatch.setattr(tool.sys,"flags",SimpleNamespace(isolated=False,dont_write_bytecode=True,no_site=False))
    with pytest.raises(RuntimeError,match="-I -B"):tool.local_environment({})


@pytest.fixture
def checkout(tmp_path,monkeypatch):
    for k in list(os.environ):
        if k.startswith("GIT_"):monkeypatch.delenv(k,raising=False)
    def git(*args):
        return subprocess.check_output(["git","-C",str(tmp_path),*args],stderr=subprocess.DEVNULL).decode().strip()
    git("init")
    (tmp_path/"backend/app").mkdir(parents=True);(tmp_path/"scripts").mkdir();(tmp_path/"deploy/pilot").mkdir(parents=True)
    (tmp_path/"backend/app/module.py").write_bytes(b"x = 1\n")
    (tmp_path/"scripts/launch.py").write_bytes(b"pass\n")
    (tmp_path/"deploy/pilot/python-requirements.lock").write_bytes(b"sample==1.0\n")
    (tmp_path/".gitignore").write_text("__pycache__/\n*.pyc\n.env\n")
    git("add",".");git("-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","test")
    rev=git("rev-parse","HEAD")
    monkeypatch.setattr(tool,"ROOT",tmp_path)
    return tmp_path,rev,git


def test_exact_source_but_wrong_rev_and_changed_bytes_rejected(checkout):
    root,rev,git=checkout
    r=tool.verify_checkout(rev);assert r["checkout_revision"]==rev and r["exact_application_files"]==3
    with pytest.raises(RuntimeError,match="HEAD"):tool.verify_checkout("0"*40)
    path=root/"backend/app/module.py";path.write_bytes(b"x = 2\n")
    with pytest.raises(RuntimeError,match="limpio"):tool.verify_checkout(rev)
    git("update-index","--assume-unchanged","backend/app/module.py")
    with pytest.raises(RuntimeError,match="assume-unchanged"):tool.verify_checkout(rev)


def test_ignored_bytecode_and_dotenv_both_rejected(checkout):
    root,rev,_=checkout;cache=root/"backend/app/__pycache__";cache.mkdir();p=cache/"module.pyc";p.write_bytes(b"unsafe")
    with pytest.raises(RuntimeError,match="Extras ignorados"):tool.verify_checkout(rev)
    p.unlink();(root/".env").write_bytes(b"secret")
    with pytest.raises(RuntimeError,match=r"\.env") as e:tool.verify_checkout(rev)
    assert "secret" not in str(e.value)


def test_raw_blob_guard_even_without_git_index(checkout):
    root,rev,_=checkout;p=root/"backend/app/module.py";expected=tool.git("rev-parse",rev+":backend/app/module.py").decode().strip()
    assert tool.source_blob(Path("backend/app/module.py"),expected)==len(p.read_bytes())
    p.write_bytes(b"x = 999\n")
    with pytest.raises(RuntimeError,match="Bytes de fuente"):tool.source_blob(Path("backend/app/module.py"),expected)
    p.unlink();p.symlink_to(root/"scripts/launch.py")
    with pytest.raises(RuntimeError,match="Enlace simbólico"):tool.source_blob(Path("backend/app/module.py"),expected)


def test_unsupported_platform_and_python(monkeypatch):
    monkeypatch.setattr(tool.sys,"platform","win32")
    with pytest.raises(RuntimeError,match="Linux"):tool.verify_python()
    monkeypatch.setattr(tool.sys,"platform","linux");monkeypatch.setattr(tool.platform,"machine",lambda:"aarch64")
    with pytest.raises(RuntimeError,match="Linux"):tool.verify_python()
    monkeypatch.setattr(tool.platform,"machine",lambda:"x86_64");monkeypatch.setattr(tool.sys,"version_info",(3,11,0))
    with pytest.raises(RuntimeError,match="3.12.16"):tool.verify_python()


def test_pinned_environment_missing_and_duplicate(tmp_path,monkeypatch):
    monkeypatch.setattr(tool.sys,"platform","linux")
    monkeypatch.setattr(tool.platform,"machine",lambda:"x86_64")
    monkeypatch.setattr(tool.sys,"version_info",(3,12,16))
    monkeypatch.setattr(tool.sys,"executable",str(tmp_path/"bin/python"))
    (tmp_path/"lib/python3.12/site-packages").mkdir(parents=True)
    (tmp_path/"pyvenv.cfg").write_text("include-system-site-packages = false\n")
    monkeypatch.setattr(tool,"ROOT",tmp_path)
    lock=tmp_path/tool.LOCK;lock.parent.mkdir(parents=True);lock.write_bytes(b"sample-package==1.2\n")
    monkeypatch.setattr(tool.metadata,"distributions",lambda **_:[SimpleNamespace(metadata={"Name":"Sample_Package"},version="1.1")])
    with pytest.raises(RuntimeError,match="sample-package"):tool.verify_python()
    d=SimpleNamespace(metadata={"Name":"sample-package"},version="1.2")
    monkeypatch.setattr(tool.metadata,"distributions",lambda **_:[d,d])
    with pytest.raises(RuntimeError,match="duplicados"):tool.verify_python()
    monkeypatch.setattr(tool.metadata,"distributions",lambda **_:[d])
    assert tool.verify_python()["exact_pinned_dependency_versions"]==1


def test_no_launch_and_capacity_review(monkeypatch):
    calls=[]
    monkeypatch.setattr(tool,"local_environment",lambda _:None)
    monkeypatch.setattr(tool,"verify_checkout",lambda rev:{"checkout_revision":rev,"exact_application_files":1})
    monkeypatch.setattr(tool,"verify_python",lambda:{"exact_pinned_dependency_versions":1})
    monkeypatch.setattr(tool,"memory_cpu",lambda:{"recommended_capacity_observed":False})
    monkeypatch.setattr(tool,"probe_imports",lambda:calls.append("imports_only"))
    monkeypatch.setattr(tool,"ocr_capability",lambda:{"spanish":False})
    r=tool.verify("a"*40,9876)
    assert calls==["imports_only"] and r["status"]=="capacity_review_required"
    assert r["service_started"] is False and r["network_operations_requested"] is False and r["customer_data_read"] is False
    assert "--enable-local-portal --port 9876" in r["launch_after_admin_review"]
    with pytest.raises(RuntimeError,match="Puerto"):tool.verify("a"*40,80)


def test_missing_ocr_is_optional(monkeypatch):
    def absent(*args,**kwargs):raise RuntimeError("missing")
    monkeypatch.setattr(tool,"run",absent)
    assert tool.ocr_capability()=={"tesseract_listed":False,"english":False,"spanish":False,"recognition_not_tested":True}


def test_replace_refs_do_not_substitute_reviewed_commit(checkout):
    root,old,git=checkout
    (root/"backend/app/module.py").write_text("x = 999\n")
    git("add",".");git("-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","other")
    new=git("rev-parse","HEAD")
    git("update-ref","HEAD",old);git("replace",old,new)
    assert git("rev-parse","HEAD")==old
    with pytest.raises(RuntimeError,match="Índice no limpio"):tool.verify_checkout(old)


def test_checkout_never_executes_clean_filter_or_path_override(checkout,monkeypatch):
    root,_,git=checkout
    attrs=root/".gitattributes";attrs.write_text("backend/app/module.py filter=benign\n")
    git("add",".");git("-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","attributes")
    rev=git("rev-parse","HEAD")
    marker=root.parent/"local-filter-marker"
    git("config","filter.benign.clean",f"sh -c 'printf marker > {marker}; cat'")
    fake=root.parent/"fake-tools";fake.mkdir()
    fake_git=fake/"git";fake_git.write_text(f"#!/bin/sh\nprintf marker > {marker}\n");fake_git.chmod(0o700)
    monkeypatch.setenv("PATH",str(fake))
    assert tool.verify_checkout(rev)["checkout_revision"]==rev
    (root/"backend/app/module.py").write_text("changed\n")
    with pytest.raises(RuntimeError,match="limpio"):tool.verify_checkout(rev)
    assert not marker.exists()


def test_rejects_ignored_outside_application_without_opening(checkout):
    root,rev,_=checkout
    p=root/"extra.pyc";p.write_text("customer data not to read")
    with pytest.raises(RuntimeError,match="Extras ignorados"):tool.verify_checkout(rev)


def test_rejects_executable_pth_without_loading(tmp_path,monkeypatch):
    monkeypatch.setattr(tool.sys,"executable",str(tmp_path/"bin/python"))
    (tmp_path/"pyvenv.cfg").write_text("include-system-site-packages = false\n")
    site=tmp_path/"lib/python3.12/site-packages";site.mkdir(parents=True)
    marker=tmp_path/"startup-marker"
    (site/"hook.pth").write_text(f"import pathlib; pathlib.Path({str(marker)!r}).write_text('marker')\n")
    with pytest.raises(RuntimeError,match="hooks"):tool.virtual_site()
    assert not marker.exists()


def test_audit_denies_external_read_write_and_process(tmp_path):
    site=tmp_path/"site";site.mkdir();app=tmp_path/"app";app.mkdir()
    secret=tmp_path/"customer.ifc";secret.write_bytes(b"do not read")
    marker=tmp_path/"marker"
    prefix=tool.IMPORT_PROBE.split("import uvicorn,ezdxf",1)[0]
    for action in [f"open({str(secret)!r},'rb').read()",f"open({str(marker)!r},'wb').write(b'x')",
                   "import subprocess; subprocess.Popen(['/usr/bin/true'])","import socket; socket.socket()"]:
        with pytest.raises(RuntimeError,match="no completada"):
            tool.run(sys.executable,"-I","-B","-S","-c",prefix+"\n"+action,str(site),str(app))
    assert not marker.exists()
