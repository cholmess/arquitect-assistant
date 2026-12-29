import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location("check_office_from_scratch",Path(__file__).resolve().parents[2]/"scripts/check_office_from_scratch.py")
bundle=importlib.util.module_from_spec(spec);spec.loader.exec_module(bundle)

def test_exact_cold_office_zip_has_only_eight_synthetic_originals():
    raw=bundle.STATIC_ZIP.read_bytes()
    files=bundle.verify(raw)
    assert len(files)==8 and not any(n.endswith(".json") for n in files)
    assert "No se incluyen configuraciones" in files["LEEME-PRUEBA.txt"].decode()
    with pytest.raises(AssertionError):bundle.verify(raw+b"x")
    with pytest.raises(AssertionError):bundle.verify(bundle.deterministic_zip({**files,"solution.json":b"{}"}))
