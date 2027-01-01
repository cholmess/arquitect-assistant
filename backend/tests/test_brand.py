import json
from pathlib import Path

from app.core import brand

ROOT = Path(__file__).resolve().parents[2]
# Pages without a build step carry the name by hand.
STATIC = ('README.md', 'frontend/public/demo/index.html', 'backend/app/local_work_order_portal_assets/index.html', 'backend/app/local_large_selected_portal_assets/index.html')


def test_every_place_uses_one_name():
    screen = json.loads((ROOT / 'frontend/src/brand.json').read_text())
    assert screen['name'] == brand.NAME and screen['title'].startswith(brand.NAME)
    for page in STATIC:
        assert brand.NAME in (ROOT / page).read_text(), page
