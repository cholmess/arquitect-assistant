"""Mandatory browser smokes must use installed Playwright, not developer paths."""
import ast
import importlib.util
from pathlib import Path
import re

import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("smoke_browser_options",ROOT/"scripts/smoke_browser_options.py")
options=importlib.util.module_from_spec(spec);spec.loader.exec_module(options)


def test_default_browser_options_never_assume_local_path(monkeypatch):
    monkeypatch.delenv("CHROMIUM_PATH",raising=False)
    assert options.chromium_options()=={"headless":True}
    assert options.chromium_options(["--no-sandbox"])=={"headless":True,"args":["--no-sandbox"]}
    monkeypatch.setenv("CHROMIUM_PATH","")
    assert options.chromium_options()=={"headless":True}
    monkeypatch.setenv("CHROMIUM_PATH","/explicit/local/chromium")
    assert options.chromium_options(["--no-sandbox"])=={
        "headless":True,"args":["--no-sandbox"],"executable_path":"/explicit/local/chromium"}


def assert_no_implicit_local_browser(script,source,workflow):
    tree=ast.parse(source)
    allowed=(script=="smoke_original_source_analysis.py" and
             re.search(r'export CHROMIUM_PATH="\$\(python -c .*p\.chromium\.executable_path.*\)"\n'
                       r'          python scripts/smoke_original_source_analysis\.py\n'
                       r'          unset CHROMIUM_PATH',workflow) is not None)
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr in ("get","getenv"):
            if node.args and isinstance(node.args[0],ast.Constant) and node.args[0].value=="CHROMIUM_PATH":
                if len(node.args)>1 and not (isinstance(node.args[1],ast.Constant) and node.args[1].value in (None,"")):
                    assert allowed and isinstance(node.args[1],ast.Constant) and node.args[1].value=="/usr/bin/chromium",(
                        f"{script}:{node.lineno}: implicit browser fallback bypasses hosted pinned browser")
        if isinstance(node,ast.keyword) and node.arg=="executable_path" and isinstance(node.value,ast.Constant):
            assert node.value.value in (None,""),f"{script}:{node.lineno}: hardcoded browser"
        if isinstance(node,ast.Dict):
            for k,v in zip(node.keys,node.values):
                if isinstance(k,ast.Constant) and k.value=="executable_path" and isinstance(v,ast.Constant):
                    assert v.value in (None,""),f"{script}:{node.lineno}: hardcoded browser option"


def test_all_mandatory_smokes_no_unbound_developer_browser():
    workflows="\n".join(x.read_text() for x in (ROOT/".github/workflows").glob("*.yml"))
    names=set(re.findall(r"python scripts/(smoke_[a-z0-9_]+\.py)",workflows))
    assert names and "smoke_original_source_analysis.py" in names
    for script in names:
        assert_no_implicit_local_browser(script,(ROOT/"scripts"/script).read_text(),workflows)
    # Both corrected scripts must actually use the default/explicit policy.
    for script in {"smoke_agent_config_export.py","smoke_local_drawing_composer.py","smoke_local_guided_ordinary.py"} & names:
        source=(ROOT/"scripts"/script).read_text()
        assert "from smoke_browser_options import chromium_options" in source
        assert "chromium.launch(**chromium_options(" in source


@pytest.mark.parametrize("source",[
    "p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM_PATH','/tmp/chromium'))",
    "p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'))",
    "p.chromium.launch(executable_path='/tmp/chromium')",
    "args={'executable_path':'/some/browser'}",
])
def test_implicit_developer_browser_regression_rejected(source):
    with pytest.raises(AssertionError):
        assert_no_implicit_local_browser("smoke_new.py",source,"")
