"""The start page drawing must stay equal to what the plan compiler really emits."""
from pathlib import Path
import runpy
import sys

SCRIPT=Path(__file__).resolve().parents[2]/'scripts/generate_casa_patio_example.py'

def test_committed_example_and_start_page_drawing_match_the_compiler(monkeypatch):
    monkeypatch.setattr(sys,'argv',[str(SCRIPT),'--check'])
    runpy.run_path(str(SCRIPT),run_name='__main__')
