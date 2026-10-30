"""v1.6 mirrored laser SVG export. STL / clay path unchanged from v1.5."""
import copy, hashlib, io, os, re

import numpy as np
import pytest
from shapely.geometry import Point, Polygon

from stamper import __version__
from stamper.core import Params, generate
from stamper.imgload import load_image
from stamper.lasersvg import (LASER_MIN_WIDTH, build_laser_geom, export_laser_svg,
                              preview_png, render_svg)
from stamper.svgload import Shape

FX = os.path.join(os.path.dirname(__file__), "fixtures")
CHIN = os.path.join(FX, "chinchilla.png")
B14 = __import__("json").load(open(os.path.join(FX, "baseline_v1_4.json")))


@pytest.fixture(scope="module")
def chin():
    return load_image(CHIN)


def test_version_1_6():
    assert __version__ .startswith("1.6")


def test_stl_unchanged_with_laser_module(chin, tmp_path):
    """Importing lasersvg must not alter pump STL bytes vs v1.4/v1.5 baseline."""
    r = generate("x.png", Params(mode="pump", size=80, plate_thickness=4, handle="on"),
                 shapes=copy.deepcopy(chin))
    p = str(tmp_path / "a.stl"); r.export(p)
    sha = hashlib.sha256(open(p, "rb").read()).hexdigest()
    assert sha == B14["chinchilla_pump_80_sha"]


def test_svg_has_mm_size_and_viewbox(chin):
    res = export_laser_svg(chin, Params(mode="pump", size=80))
    assert 'width="' in res.svg and "mm" in res.svg
    assert re.search(r'width="[0-9.]+mm"', res.svg)
    assert re.search(r'height="[0-9.]+mm"', res.svg)
    assert re.search(r'viewBox="0 0 [0-9.]+ [0-9.]+"', res.svg)
    assert 'fill="#000000"' in res.svg
    assert 'fill-rule="evenodd"' in res.svg
    assert abs(res.width_mm - res.height_mm) < 40  # roughly stamp-sized
    assert res.mirrored is True
    assert res.inverted is False


def test_svg_is_mirrored(chin):
    """With mirror on, X of content is flipped vs mirror off."""
    from stamper.core import preview_fixes, _to_mm
    kept, _, _ = preview_fixes(copy.deepcopy(chin), Params(mode="pump", size=80, mirror=True).resolved())
    mm_on, _ = _to_mm(copy.deepcopy(kept), Params(mode="pump", size=80, mirror=True).resolved())
    mm_off, _ = _to_mm(copy.deepcopy(kept), Params(mode="pump", size=80, mirror=False).resolved())
    # pick a distinctive filled eye: largest filled emboss
    def biggest(mm):
        filled = [s for s in mm if s.kind == "emboss" and s.filled]
        return max(filled, key=lambda s: Polygon(s.pts).area)
    a, b = biggest(mm_on), biggest(mm_off)
    assert np.allclose(a.pts[:, 0], -b.pts[:, 0], atol=0.05)
    # export always forces mirror=True
    res = export_laser_svg(chin, Params(mode="pump", size=80, mirror=False))
    assert res.mirrored is True


def test_invert_and_border(chin):
    a = export_laser_svg(chin, Params(mode="pump", size=80), invert=False, border=False)
    b = export_laser_svg(chin, Params(mode="pump", size=80), invert=True, border=False)
    c = export_laser_svg(chin, Params(mode="pump", size=80), invert=False, border=True)
    assert a.inverted is False and b.inverted is True
    assert b.svg.count("M ") >= a.svg.count("M ")  # outer plate + design
    assert c.width_mm > a.width_mm and c.height_mm > a.height_mm
    assert c.border is True


def test_thin_features_thickened_and_warned():
    # hairline open stroke 0.1 mm wide at k=1
    ln = Shape(pts=np.array([[0.0, 0.0], [10.0, 0.0]]), closed=False, kind="emboss",
               meta={"width_px": 0.1})
    # need a cut outline for _to_mm — build_laser_geom works in mm directly
    geom, warns = build_laser_geom([ln], k=1.0, stroke_mm=0.1, min_width=0.4, min_gap=0.4)
    assert not geom.is_empty
    # buffered width ~0.4
    minx, miny, maxx, maxy = geom.bounds
    assert (maxy - miny) >= 0.39
    assert any("thickened" in w for w in warns)


def test_api_laser_svg(chin):
    from app import app
    client = app.test_client()
    import io
    from PIL import Image
    # use fixture png bytes
    data = open(CHIN, "rb").read()
    r = client.post("/api/laser_svg", data={
        "image": (io.BytesIO(data), "chin.png"),
        "mode": "pump", "size": "80",
        "laser_invert": "1", "laser_border": "1",
        "ink_level": "50", "detail": "50",
    }, content_type="multipart/form-data")
    assert r.status_code == 200, r.get_json()
    j = r.get_json()
    assert j["svg"].endswith(".svg")
    assert j["inverted"] is True and j["border"] is True
    assert j["width_mm"] > 10 and j["height_mm"] > 10
    assert j["mirrored"] is True
    # download
    svg = client.get(j["svg"] + "?dl=1")
    assert svg.status_code == 200
    body = svg.data.decode("utf-8")
    assert body.lstrip().startswith("<?xml") and "mm" in body
    if j.get("preview"):
        prev = client.get(j["preview"])
        assert prev.status_code == 200 and prev.data[:8] == b"\x89PNG\r\n\x1a\n"


def test_preview_png_writes(chin, tmp_path):
    res = export_laser_svg(chin, Params(mode="pump", size=40), border=True)
    out = tmp_path / "p.png"
    preview_png(res._geom, str(out), invert=False, border=True)
    assert out.stat().st_size > 500
    assert open(out, "rb").read(8) == b"\x89PNG\r\n\x1a\n"
