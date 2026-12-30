"""Exact synthetic static demo guard, independent of browser installation."""
import json
from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
from smoke_static_guided_demo import STATIC,verify_assets


class StaticMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
        self.links=[]
    def handle_starttag(self,tag,attrs):
        assert tag not in {"script","form","input","iframe","object","embed","base","video","audio"}
        for key,val in attrs:
            assert not key.startswith("on") and val is not None or key in {"open","download"}
            if key=="id":self.ids.append(val)
            if key in {"src","href"}:self.links.append(val)
            assert key not in {"action","srcdoc","srcset","ping"}


def test_complete_static_demo_exact_synthetic_archive_and_no_active_routes():
    verify_assets()
    assert sum(p.stat().st_size for p in STATIC.rglob("*") if p.is_file())<2*1024*1024
    parser=StaticMarkup();parser.feed((STATIC/"index.html").read_text(encoding="utf8"))
    assert len(parser.ids)==len(set(parser.ids))
    assert parser.links
    for value in parser.links:
        url=urlsplit(value)
        assert not url.scheme and not url.netloc and not url.query
        if value.startswith("#"):
            assert url.fragment in parser.ids
        else:
            assert not value.startswith("/") and ".." not in Path(url.path).parts
            assert (STATIC/url.path).is_file()
    config=json.loads((STATIC/"vercel.json").read_text())
    assert config["buildCommand"]=="" and config["installCommand"]=="" and config["outputDirectory"]=="."
    assert "functions" not in config and "rewrites" not in config and "redirects" not in config
    headers={h["key"]:h["value"] for h in config["headers"][0]["headers"]}
    assert all(f"{scope} 'none'" in headers["Content-Security-Policy"] for scope in ("script-src","connect-src","form-action","frame-ancestors"))
    assert headers["X-Robots-Tag"]=="noindex, nofollow"
