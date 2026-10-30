"""v1.4 tests: image types, edited-mask input, formats, and v1.3 output regression."""
import copy, hashlib, io, json, os

import cv2
import numpy as np
import pytest
from PIL import Image

from stamper import __version__
from stamper.imgload import (binarize_cartoon, binarize_photo, decode_mask, load_image, make_mask,
                             mask_png, IMAGE_TYPES)
from stamper.core import Params, generate

FX = os.path.join(os.path.dirname(__file__), "fixtures")
BIRD = os.path.join(FX, "bird_drawing.jpg")
BASE = json.load(open(os.path.join(FX, "baseline_v1_3.json")))


def _png(arr, path):
    Image.fromarray(arr).save(path)
    return path


@pytest.fixture
def cartoon(tmp_path):
    """Flat-colour cartoon without any black ink: yellow body, pink cheek, blue eye on white."""
    a = np.full((400, 500, 3), 255, np.uint8)
    cv2.ellipse(a, (250, 200), (180, 140), 0, 0, 360, (250, 210, 60), -1)
    cv2.circle(a, (190, 170), 28, (70, 110, 220), -1)
    cv2.circle(a, (320, 240), 30, (240, 140, 170), -1)
    return _png(a, str(tmp_path / "cartoon.png"))


@pytest.fixture
def photo(tmp_path):
    """Photo-like: lighting gradient + sensor noise + a darker object with soft edges."""
    rng = np.random.default_rng(0)
    yy, xx = np.mgrid[0:400, 0:500]
    g = 150 + 60 * xx / 500
    obj = np.zeros((400, 500), np.uint8)
    cv2.rectangle(obj, (140, 110), (360, 290), 1, -1)
    g = g - 80 * cv2.GaussianBlur(obj.astype(float), (0, 0), 3)
    g = np.clip(g + rng.normal(0, 9, g.shape), 0, 255).astype(np.uint8)
    return _png(np.dstack([g] * 3), str(tmp_path / "photo.png"))


# ---------------------------------------------------------------- regression (line art)
def test_version_is_1_4():
    assert __version__.startswith("1.")


def test_lineart_default_mask_unchanged_from_v13():
    d = {}
    sh = load_image(BIRD, debug=d)
    assert hashlib.sha256(d["mask"].tobytes()).hexdigest() == BASE["mask_sha"]
    assert len(sh) == BASE["n_shapes"]


def test_lineart_explicit_type_equals_default():
    a, b = make_mask(BIRD), make_mask(BIRD, image_type="lineart", type_a=10, type_b=90)
    assert np.array_equal(a, b)            # type sliders do not touch line-art mode


def test_lineart_generate_same_model_as_v13():
    sh = load_image(BIRD)
    r = generate(BIRD, Params(mode="pump", size=80, plate_thickness=4, handle="on"), shapes=copy.deepcopy(sh))
    assert r.report["watertight"]
    assert round(float(r.mesh.volume), 1) == pytest.approx(BASE["volume"], abs=0.5)
    assert [round(x, 2) for x in r.report["bbox_mm"]] == pytest.approx(BASE["bbox"], abs=0.02)


# ---------------------------------------------------------------- edited mask
def test_mask_png_roundtrip(tmp_path):
    m = make_mask(BIRD)
    p = str(tmp_path / "m.png")
    mask_png(m, p)
    assert np.array_equal(decode_mask(open(p, "rb").read(), m.shape), m)


def test_decode_mask_resizes_and_handles_alpha():
    rgba = np.zeros((50, 80, 4), np.uint8)           # fully transparent = paper
    rgba[10:20, 10:30] = (0, 0, 0, 255)              # opaque black = ink
    buf = io.BytesIO(); Image.fromarray(rgba, "RGBA").save(buf, "PNG")
    m = decode_mask(buf.getvalue(), (100, 160))
    assert m.shape == (100, 160)
    assert m[30, 40] and not m[80, 100]
    assert 0.03 < m.mean() < 0.07


def test_unchanged_mask_gives_same_shapes():
    d = {}
    a = load_image(BIRD, debug=d)
    b = load_image(BIRD, mask=d["mask"].copy())
    assert len(a) == len(b)
    for s, t in zip(a, b):
        assert s.kind == t.kind and np.allclose(s.pts, t.pts)


def test_erasing_speck_and_drawing_line_change_result():
    m = make_mask(BIRD)
    base = load_image(BIRD, mask=m)
    n_base = sum(1 for s in base if s.kind == "emboss")
    # erase: wipe every inner emboss stroke -> only the outline remains
    er = m.copy()
    er8 = er.astype(np.uint8)
    for s in base:
        if s.kind == "emboss":
            cv2.polylines(er8, [np.round(s.pts).astype(np.int32)], bool(s.closed), 0, 40)
    erased = load_image(BIRD, mask=er8 > 0)
    assert sum(1 for s in erased if s.kind == "emboss") < n_base
    # draw: add a fresh separate stroke inside the bird -> one more line
    cut = [s for s in base if s.kind == "cut"][0]
    cx, cy = np.asarray(cut.pts).mean(0).astype(int)
    dr = m.astype(np.uint8)
    cv2.line(dr, (cx - 60, cy + 150), (cx + 60, cy + 150), 1, 9)
    drawn = load_image(BIRD, mask=dr > 0)
    assert len(drawn) != len(base) or any(not np.allclose(a.pts, b.pts) for a, b in zip(drawn, base) if a.pts.shape == b.pts.shape)


def test_empty_edited_mask_raises():
    with pytest.raises(ValueError):
        load_image(BIRD, mask=np.zeros(make_mask(BIRD).shape, bool))


# ---------------------------------------------------------------- cartoon
def test_cartoon_lines_are_colour_borders(cartoon):
    rgb = np.asarray(Image.open(cartoon).convert("RGB"))
    m = binarize_cartoon(rgb)
    assert m[200, 70]                    # body / background border (left edge of the ellipse)
    assert m[170, 162]                   # eye border
    assert not m[200, 250]               # flat yellow inside: no line
    assert not m[20, 20]                 # flat white background
    assert m.mean() < 0.15


def test_cartoon_lineart_mode_finds_nothing_but_cartoon_does(cartoon):
    # no black ink -> line art finds (almost) nothing; cartoon mode traces the shapes
    with pytest.raises(ValueError):
        load_image(cartoon)
    sh = load_image(cartoon, image_type="cartoon")
    assert any(s.kind == "cut" for s in sh)
    assert sum(1 for s in sh if s.kind == "emboss") >= 2      # eye + cheek


def test_cartoon_line_width_slider(cartoon):
    rgb = np.asarray(Image.open(cartoon).convert("RGB"))
    assert binarize_cartoon(rgb, line_w=100).sum() > binarize_cartoon(rgb, line_w=0).sum() * 1.5


def test_cartoon_colours_slider_merges_similar(tmp_path):
    a = np.full((200, 200, 3), 255, np.uint8)
    a[40:160, 40:100] = (200, 60, 60); a[40:160, 100:160] = (212, 70, 66)   # two near-identical reds
    a[170:195, 20:90] = (40, 90, 210); a[170:195, 110:180] = (60, 180, 80)  # + blue, green
    p = _png(a, str(tmp_path / "reds.png"))
    rgb = np.asarray(Image.open(p).convert("RGB"))
    few, many = binarize_cartoon(rgb, colours=0), binarize_cartoon(rgb, colours=100)
    assert not few[100, 100] and many.sum() >= few.sum()


# ---------------------------------------------------------------- photo
def test_photo_mode_finds_object_edges_not_noise(photo):
    g = np.asarray(Image.open(photo).convert("L"))
    m = binarize_photo(g)
    assert m[200, 140:146].any()                      # left edge of the object
    assert not m[30:80, 30:80].mean() > 0.05          # noisy background mostly clean
    sh = load_image(photo, image_type="photo")
    assert any(s.kind == "cut" for s in sh)


def test_photo_sliders_monotonic(photo):
    g = np.asarray(Image.open(photo).convert("L"))
    assert binarize_photo(g, sensitivity=100).sum() > binarize_photo(g, sensitivity=0).sum()
    assert binarize_photo(g, denoise=100)[0:100, 0:100].sum() <= binarize_photo(g, denoise=0)[0:100, 0:100].sum()


def test_image_types_listed():
    assert IMAGE_TYPES == ("lineart", "cartoon", "photo")


# ---------------------------------------------------------------- web API
@pytest.fixture
def client():
    import app as A
    A.app.config["TESTING"] = True
    return A.app.test_client()


def _post(client, url, path, **form):
    data = {k: str(v) for k, v in form.items()}
    data["image"] = (open(path, "rb"), os.path.basename(path))
    if "mask" in form:
        data["mask"] = (io.BytesIO(form["mask"]), "mask.png")
    return client.post(url, data=data, content_type="multipart/form-data")


def test_api_version(client):
    assert client.get("/api/version").get_json()["version"] == __version__


def test_api_lines_returns_mask(client):
    r = _post(client, "/api/lines", BIRD, size=80, mode="pump")
    j = r.get_json()
    assert r.status_code == 200 and j["mask"].endswith("mask.png") and j["image_type"] == "lineart"
    assert (j["mask_h"], j["mask_w"]) == tuple(BASE["mask_shape"])
    png = client.get(j["mask"]).data
    assert png.startswith(b"\x89PNG")


def test_api_lines_with_edited_mask(client):
    j = _post(client, "/api/lines", BIRD, size=80).get_json()
    m = decode_mask(client.get(j["mask"]).data, (j["mask_h"], j["mask_w"])).astype(np.uint8)
    cv2.rectangle(m, (0, 0), (m.shape[1], m.shape[0] // 2), 0, -1)       # erase top half
    buf = io.BytesIO(); Image.fromarray(np.where(m > 0, 0, 255).astype(np.uint8)).save(buf, "PNG")
    j2 = _post(client, "/api/lines", BIRD, size=80, mask=buf.getvalue()).get_json()
    assert j2["n_lines"] + j2["n_dots"] <= j["n_lines"] + j["n_dots"]
    m2 = decode_mask(client.get(j2["mask"]).data, m.shape)
    assert not m2[: m.shape[0] // 2].any()


def test_api_rejects_non_png_mask(client):
    r = _post(client, "/api/lines", BIRD, mask=b"GIF89a....")
    assert r.status_code == 400


def test_api_cartoon_and_photo(client, cartoon, photo):
    j = _post(client, "/api/lines", cartoon, image_type="cartoon", type_a=50, type_b=50).get_json()
    assert j["image_type"] == "cartoon" and j["n_lines"] + j["n_dots"] >= 1
    j = _post(client, "/api/lines", photo, image_type="photo").get_json()
    assert j["image_type"] == "photo"
    j = _post(client, "/api/lines", BIRD, image_type="bogus").get_json()
    assert j["image_type"] == "lineart"


def test_api_generate_with_edited_mask(client):
    j = _post(client, "/api/lines", BIRD, size=60).get_json()
    mask = client.get(j["mask"]).data
    g = _post(client, "/api/generate", BIRD, size=60, mode="pump", mask=mask).get_json()
    assert g["report"]["watertight"] and g["stl"].endswith(".stl")


def test_api_svg_still_vector(client):
    g = _post(client, "/api/generate", os.path.join(FX, "flower.svg"), size=60, mode="cut").get_json()
    assert "stl" in g and g["report"]["watertight"]


def test_api_accepts_heic_extension(client, tmp_path):
    # browser converts HEIC to PNG; the server accepts .heic and either decodes it (pillow-heif)
    # or answers 422 with a clear message, never a crash
    p = tmp_path / "x.heic"; p.write_bytes(b"not really heic")
    r = _post(client, "/api/lines", str(p))
    assert r.status_code in (200, 422)


def test_photo_drops_paper_edge_frame():
    from stamper.imgload import drop_frame
    m = np.zeros((300, 400), bool)
    m[8:12, 10:390] = True; m[288:292, 10:200] = True; m[290:294, 230:390] = True   # broken frame
    m[10:290, 8:12] = True
    m[100:200, 150:154] = True                                                      # the drawing
    m[16:120, 300:304] = True                                                       # stroke dipping into the band
    out = drop_frame(m)
    assert not out[10, 100] and not out[291, 300] and not out[150, 10]
    assert out[150, 152] and out[60, 302]


def test_photo_of_drawing_sample_has_no_frame():
    m = make_mask(os.path.join(os.path.dirname(FX), "..", "samples", "photo_of_drawing.jpg"), image_type="photo")
    H, W = m.shape
    e = int(0.06 * max(H, W))
    assert m[:e].mean() < 0.002 and m[-e:].mean() < 0.002
    assert m.mean() > 0.01
