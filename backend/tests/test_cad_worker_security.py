import subprocess

import pytest

from app.core.cad_execution import run, _WORKER_SLOTS


def test_worker_does_not_inherit_application_secret(monkeypatch):
    monkeypatch.setenv('TEST_APP_SECRET', 'sensitive-fixture')
    class Result:
        returncode = 0
        stdout = b'J{"ok":true}'
    def fake_run(*args, **kwargs):
        assert 'TEST_APP_SECRET' not in kwargs['env']
        assert kwargs['env']['OPENBLAS_NUM_THREADS'] == '1'
        assert kwargs['stderr'] == subprocess.DEVNULL
        return Result()
    monkeypatch.setattr(subprocess, 'run', fake_run)
    assert run('inventory', {}, [b'fixture']) == {'ok': True}


def test_worker_saturation_rejected_without_spawn(monkeypatch):
    monkeypatch.setattr(subprocess, 'run', lambda *args, **kwargs: pytest.fail('worker spawned when saturated'))
    assert _WORKER_SLOTS.acquire(blocking=False)
    assert _WORKER_SLOTS.acquire(blocking=False)
    try:
        with pytest.raises(ValueError, match='ocupado'):
            run('inventory', {}, [b'fixture'])
    finally:
        _WORKER_SLOTS.release()
        _WORKER_SLOTS.release()


def test_worker_slot_released_on_timeout(monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired('fixture', 1)
    monkeypatch.setattr(subprocess, 'run', fail)
    with pytest.raises(ValueError, match='tiempo'):
        run('inventory', {}, [b'fixture'])
    assert _WORKER_SLOTS.acquire(blocking=False)
    assert _WORKER_SLOTS.acquire(blocking=False)
    _WORKER_SLOTS.release()
    _WORKER_SLOTS.release()
