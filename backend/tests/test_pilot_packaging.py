"""Static contract only; no Docker daemon, external traffic or port binding."""
import importlib.util
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]


def load(file,name):
    spec=importlib.util.spec_from_file_location(name,ROOT/file);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def test_local_pilot_static_contract():
    check=load('scripts/check_pilot_packaging.py','check_pilot_packaging')
    result=check.check(ROOT)
    assert result['native_ingress_mib']==192 and result['host_port']=='127.0.0.1:8080'
    assert result['python_pins']>=len(check.pins(ROOT/'backend/requirements.txt'))


def test_startup_refuses_unsafe_slot_or_remote_storage_override():
    entry=load('deploy/pilot/api_entrypoint.py','pilot_entrypoint')
    base={'ARCHITECT_WORKSPACE_SERVER_ENABLED':'false'}
    assert entry.validate_config(base,1)==(1,1)
    assert entry.validate_config({**base,'ARCHITECT_IFC_MAX_KERNELS':'2'},2)==(1,2)
    assert entry.validate_config({**base,'ARCHITECT_MAX_DOCUMENT_REQUESTS':'2','ARCHITECT_IFC_MAX_KERNELS':'2'},2)==(2,2)
    for config,detected in [
        ({**base,'ARCHITECT_MAX_DOCUMENT_REQUESTS':'2'},2),
        ({**base,'ARCHITECT_IFC_MAX_KERNELS':'2'},1),
        ({**base,'ARCHITECT_IFC_MAX_KERNELS':'3'},2),
        ({**base,'ARCHITECT_WORKSPACE_SERVER_ENABLED':'true'},2),
        ({**base,'ARCHITECT_WORKSPACE_CREDENTIALS_FILE':'/fake/credential.json'},2),
        ({**base,'ARCHITECT_WORKSPACE_DB_PATH':'/fake/data.sqlite'},2),
        ({},2),
    ]:
        with pytest.raises(ValueError):entry.validate_config(config,detected)
    cmd=entry.command()
    assert cmd[cmd.index('--workers')+1]=='1' and '--no-access-log' in cmd and '--no-proxy-headers' in cmd
