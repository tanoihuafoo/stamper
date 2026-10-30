"""v1.5 'simplify for stamp size': depth boost, thicken, specks, narrow-gap preview; off = v1.4."""
import copy, hashlib, io, json, os

import numpy as np
import pytest
import trimesh
from shapely.geometry import LineString, Point, Polygon

from stamper import __version__
from stamper.core import (Params, boost_levels, feature_width_mm, generate, narrow_zones, preview_fixes,
                          size_simplify)
from stamper.imgload import load_image
from stamper.svgload import Shape

FX = os.path.join(os.path.dirname(__file__), "fixtures")
CHIN = os.path.join(FX, "chinchilla.png")
B14 = json.load(open(os.path.join(FX, "baseline_v1_4.json")))


@pytest.fixture(scope="module")
def chin():
    return load_image(CHIN)


def _gen(shapes, **kw):
    base = dict(mode="pump", size=80, plate_thickness=4, handle="on")
    base.update(kw)
    return generate("x.png", Params(**base), shapes=copy.deepcopy(shapes))


def _sha(r, tmp_path, name="a.stl"):
    p = str(tmp_path / name); r.export(p)
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def test_version():
    assert __version__ .startswith("1.6")  # bumped in v1.6; STL behaviour unchanged


# ---------------------------------------------------------------- default off = v1.4 (= printed v3)
def test_off_pump_identical_to_v14_and_v3_print(chin, tmp_path):
    sha = _sha(_gen(chin), tmp_path)
    assert sha == B14["chinchilla_pump_80_sha"] == B14["v3_print_file_sha"]


def test_off_cutter_identical_to_v14(chin, tmp_path):
    r = generate("x.png", Params(mode="cutter", size=80), shapes=copy.deepcopy(chin))
    assert _sha(r, tmp_path) == B14["chinchilla_cutter_80_sha"]


def test_off_preview_has_no_simplify_keys(chin):
    _, _, info = preview_fixes(chin, Params(mode="pump", size=80))
    assert "gap_px" not in info and "thin_px" not in info


# ---------------------------------------------------------------- widths / classification
def test_feature_width_peg_and_line():
    disc = Shape(pts=np.asarray(Point(0, 0).buffer(2.0, 64).exterior.coords)[:-1], closed=True, kind="emboss", filled=True)
    assert feature_width_mm(disc, 1.0) == pytest.approx(4.0, abs=0.05)
    bar = Shape(pts=np.array([[0, 0], [10, 0], [10, 1], [0, 1]], float), closed=True, kind="emboss", filled=True)
    assert feature_width_mm(bar, 1.0) == pytest.approx(1.0, abs=0.02)
    ln = Shape(pts=np.array([[0, 0], [10, 0]], float), closed=False, kind="emboss", meta={"width_px": 4.0})
    assert feature_width_mm(ln, 0.25) == pytest.approx(1.0)
    assert feature_width_mm(Shape(pts=np.array([[0, 0], [1, 0]], float), closed=False, kind="emboss"), 1) is None


def test_v3_numbers_toes_ears_thin_eyes_wide(chin):
    """Measured on the Pump 80 v3 design: toe / inner-ear dots 1.37-1.60 mm, all inner lines drawn
    1.14-1.43 mm, eyes 5.5-6.6 mm -> default thin_width 1.6 separates them."""
    from stamper.core import _to_mm
    p = Params(mode="pump", size=80, detail_boost=True).resolved()
    mm, k = _to_mm(copy.deepcopy(chin), p)
    widths = sorted(feature_width_mm(s, k) for s in mm if s.kind == "emboss" and s.filled)
    eyes = widths[-2:]
    assert all(4.0 < w < 6.8 for w in eyes)
    toe_ear = [w for w in widths if 0.65 < w < 1.2]   # inscribed width of the 1.37-1.60 mm (eq. dia) dots
    assert len(toe_ear) >= 6
    kept, specks, thin = size_simplify(mm, p, k)
    eye_shapes = sorted([s for s in kept if s.kind == "emboss" and s.filled], key=lambda s: Polygon(s.pts).area)[-2:]
    assert all(id(s) not in thin for s in eye_shapes)
    lines = [s for s in kept if s.kind == "emboss" and not s.filled]
    assert lines and all(id(s) in thin for s in lines)        # every inner line is < 1.6 mm drawn


def test_specks_removed_by_area():
    p = Params(mode="pump", size=80, detail_boost=True, min_speck_area=0.8).resolved()
    tiny = Shape(pts=np.asarray(Point(0, 0).buffer(0.45, 32).exterior.coords)[:-1], closed=True, kind="emboss", filled=True)   # 0.64 mm²
    ok = Shape(pts=np.asarray(Point(5, 0).buffer(0.7, 32).exterior.coords)[:-1], closed=True, kind="emboss", filled=True)      # 1.5 mm²
    crumb = Shape(pts=np.array([[0, 5], [0.5, 5]]), closed=False, kind="emboss", meta={"width_px": 1.1})                      # 0.55 mm²
    kept, specks, _ = size_simplify([tiny, ok, crumb], p, 1.0)
    assert specks == [tiny, crumb] and kept == [ok]
    p0 = Params(detail_boost=True, min_speck_area=0.0).resolved()
    assert len(size_simplify([tiny, ok, crumb], p0, 1.0)[0]) == 3


# ---------------------------------------------------------------- depth boost / thicken
def test_boost_levels_capped_by_clay():
    p = Params(mode="pump", clay_thickness=3.5, extra_depth=0.6).resolved()
    assert boost_levels(p, 4, 5.4) == pytest.approx((6.0, 2.0))
    p = Params(mode="pump", clay_thickness=2.0, extra_depth=0.6).resolved()       # relief 0.8 -> cap 1.0
    zt, d = boost_levels(p, 4, 4.8)
    assert d == pytest.approx(1.0) and zt == pytest.approx(5.0)


def test_boost_makes_thin_details_deeper_eyes_unchanged(chin):
    r = _gen(chin, detail_boost=True)
    assert r.report["watertight"]
    b = r.report["detail_boost"]
    assert b["thin_relief_mm"] == pytest.approx(2.0) and b["relief_mm"] == pytest.approx(1.4)
    assert b["n_thin_lines"] > 10 and b["n_thin_pegs"] >= 6
    m = r.mesh
    assert m.bounds[1][2] == pytest.approx(6.0, abs=1e-3)         # 4 plate + 2.0 relief
    # eyes stay at the normal height: no vertex above 5.45 over the eye centres
    from stamper.core import _to_mm
    mm, _ = _to_mm(copy.deepcopy(chin), Params(mode="pump", size=80).resolved())
    eyes = sorted([s for s in mm if s.kind == "emboss" and s.filled], key=lambda s: Polygon(s.pts).area)[-2:]
    hi = m.vertices[m.vertices[:, 2] > 5.45][:, :2]
    for e in eyes:
        c = Polygon(e.pts).centroid
        assert np.min(np.hypot(hi[:, 0] - c.x, hi[:, 1] - c.y)) > 1.5
    assert len(hi) > 100                                           # but thin lines do rise


def test_min_line_width_thickens_thin_ridges(chin):
    def area_at(r, z):
        sec = r.mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        return sum(Polygon(p).area for p in sec.discrete)          # rough: outer rings only
    a08 = area_at(_gen(chin, detail_boost=True, min_line_width=0.8), 5.6)
    a12 = area_at(_gen(chin, detail_boost=True, min_line_width=1.2), 5.6)
    assert a12 > a08 * 1.25


def test_boost_cutter_mode_keeps_floor(chin):
    r = generate("x.png", Params(mode="cutter", size=80, detail_boost=True), shapes=copy.deepcopy(chin))
    z = r.report["z_levels_mm"]
    assert r.report["watertight"] and r.report["detail_boost"]["thin_relief_mm"] <= 3.5 - 1.0 + 1e-6
    assert r.mesh.bounds[1][2] <= z["cutting_edge"] + 1e-6


# ---------------------------------------------------------------- narrow gaps
def test_narrow_zones_between_close_lines():
    region = Polygon([(-5, -5), (25, -5), (25, 10), (-5, 10)])
    two = LineString([(0, 0), (20, 0)]).buffer(0.6).union(LineString([(0, 2.2), (20, 2.2)]).buffer(0.6))   # 1.0 mm gap
    z = narrow_zones(two, region, 1.5)
    assert z and sum(g.area for g in z) > 15
    far = LineString([(0, 0), (20, 0)]).buffer(0.6).union(LineString([(0, 4.2), (20, 4.2)]).buffer(0.6))   # 3.0 mm
    assert narrow_zones(far, region, 1.5) == []


def test_preview_reports_gaps_and_thin_in_pixels(chin):
    _, _, info = preview_fixes(chin, Params(mode="pump", size=80, detail_boost=True))
    assert info["n_narrow"] == len(info["gap_px"]) > 0 and info["n_thin"] > 0
    pts = np.vstack([np.asarray(g) for g in info["gap_px"]])
    assert pts.min() >= -2 and pts.max() <= 514                    # chinchilla.png is 512 px
    _, _, wide = preview_fixes(chin, Params(mode="pump", size=80, detail_boost=True, min_gap_view=0.5))
    assert wide["n_narrow"] <= info["n_narrow"]
    # toes (bottom of the picture) are among the flagged places
    assert any(np.asarray(g)[:, 1].mean() > 380 for g in info["gap_px"])


def test_bigger_stamp_fewer_narrow_gaps(chin):
    n80 = preview_fixes(chin, Params(mode="pump", size=80, detail_boost=True))[2]["n_narrow"]
    n160 = preview_fixes(chin, Params(mode="pump", size=160, detail_boost=True))[2]["n_narrow"]
    assert n160 < n80                                              # physical-size aware


# ---------------------------------------------------------------- API
@pytest.fixture
def client():
    import app as A
    A.app.config["TESTING"] = True
    return A.app.test_client()


def _post(client, url, **form):
    data = {k: str(v) for k, v in form.items()}
    data["image"] = (open(CHIN, "rb"), "chinchilla.png")
    return client.post(url, data=data, content_type="multipart/form-data")


def test_api_lines_simplify_on_off(client):
    off = _post(client, "/api/lines", size=80).get_json()
    assert "gap_px" not in off and off["mm_per_px"] > 0
    on = _post(client, "/api/lines", size=80, simplify=1, min_gap=1.5).get_json()
    assert on["n_narrow"] > 0 and on["gap_px"] and on["n_thin"] > 0 and "thin_px" not in on


def test_api_generate_simplify_and_clamps(client):
    j = _post(client, "/api/generate", size=60, mode="pump", simplify=1, extra_depth=99, thin_width=99).get_json()
    b = j["report"]["detail_boost"]
    assert j["report"]["watertight"] and b["thin_width_mm"] == 4.0
    assert b["thin_relief_mm"] <= 3.5 - 1.0 + 1e-6
    j1 = _post(client, "/api/generate", size=60, mode="pump", simplify=1, thin_width=-5).get_json()
    assert "detail_boost" not in j1["report"]                      # 0.5 mm: nothing that thin
    j0 = _post(client, "/api/generate", size=60, mode="pump").get_json()
    assert "detail_boost" not in j0["report"]
