"""v1.6.1: narrow ridge gaps -> located markers in the report, red rings on clay preview, Thai UI banner, v1.6.1 header."""
import os, sys
import numpy as np
from shapely.geometry import Polygon, box
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from stamper.core import _gap_check


def test_gap_check_reports_locations():
    foot = box(0, 0, 10, 1).union(box(0, 2, 10, 3))        # two ridges 1.0 mm apart
    locs = []
    n, dmin, _ = _gap_check(foot, None, locs=locs)
    assert n == 1 and len(locs) == 1 and abs(dmin - 1.0) < 1e-6
    x, y, g = locs[0]
    assert 0 <= x <= 10 and abs(y - 1.5) < 1e-6 and g == 1.0
    assert _gap_check(foot, None)[:2] == (n, dmin)          # old call signature unchanged
    far = box(0, 0, 10, 1).union(box(0, 4, 10, 5)); l2 = []
    assert _gap_check(far, None, locs=l2)[0] == 0 and l2 == []


def test_generate_api_has_gap_points_and_ui_banner():
    import app as A
    A.app.config["TESTING"] = True
    c = A.app.test_client()
    chin = os.path.join(HERE, "samples", "chinchilla_pump80_v3.png")
    r = c.post("/api/generate", data={"size": "60", "mode": "pump", "image": (open(chin, "rb"), "c.png")},
               content_type="multipart/form-data")
    assert r.status_code == 200, r.data[:300]
    rep = r.get_json()["report"]
    assert rep["narrow_gaps"] == len(rep["narrow_gap_points_mm"])
    assert r.get_json()["stl"]                              # export never blocked
    html = open(os.path.join(HERE, "static", "index.html"), encoding="utf-8").read()
    js = open(os.path.join(HERE, "static", "app.js"), encoding="utf-8").read()
    assert 'v1.6.1</small>' in html and 'id="gapWarn"' in html
    assert "สันนูนใกล้กันเกินไป" in js and "ดินอาจติด" in js
