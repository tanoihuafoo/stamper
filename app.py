"""Stamper web app: line drawing -> clay cutter / pump stamp STL (+ laser SVG).  Run: python app.py"""
from __future__ import annotations

import copy
import math
import os
import shutil
import tempfile
import threading
import uuid
import webbrowser

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from stamper.core import Params, generate, preview_fixes
from stamper.imgload import IMAGE_TYPES, load_image, mask_png
from stamper import __version__
from stamper.overlay import compare
from stamper import preview as PV
import clay_preview
from stamper.lasersvg import export_laser_svg

HERE = os.path.dirname(os.path.abspath(__file__))
JOBS = os.path.join(tempfile.gettempdir(), "stamper_jobs")
os.makedirs(JOBS, exist_ok=True)
app = Flask(__name__, static_folder=os.path.join(HERE, "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
LOCK = threading.Lock()

# Clay presets. Both start at what พี่ตา rolls today (3-4 mm); tune after real test presses.
CLAY_PRESETS = {"air": {"label": "ดิน air clay", "clay_thickness": 3.5},
                "polymer": {"label": "ดิน polymer", "clay_thickness": 3.5}}


def _f(name, default=None):
    v = request.form.get(name, "")
    try:
        return float(v) if v.strip() != "" else default
    except ValueError:
        abort(400, f"bad number for {name}")


def _slider(name, default=50.0):
    """0..100 UI slider value; missing/blank -> default, out of range -> clamped."""
    v = _f(name, default)
    if v is None or not math.isfinite(v):
        return default
    return min(100.0, max(0.0, v))


def _line_opts():
    t = request.form.get("image_type", "lineart")
    return dict(ink_level=_slider("ink_level"), detail=_slider("detail"),
                invert=request.form.get("invert", "") in ("1", "true", "on", "yes"),
                image_type=t if t in IMAGE_TYPES else "lineart",
                type_a=_slider("type_a"), type_b=_slider("type_b"))


def _boost_opts():
    """v1.5 simplify-for-stamp-size option (mm). Off unless simplify=1 -> identical to v1.4."""
    if request.form.get("simplify", "") not in ("1", "true", "on", "yes"):
        return {}
    def mm(name, default, lo, hi):
        v = _f(name, default)
        return default if v is None or not math.isfinite(v) else min(hi, max(lo, v))
    return dict(detail_boost=True, thin_width=mm("thin_width", 1.6, 0.5, 4.0),
                extra_depth=mm("extra_depth", 0.6, 0.0, 2.0), min_line_width=mm("min_line_width", 1.0, 0.8, 2.0),
                min_speck_area=mm("min_speck_area", 0.8, 0.0, 10.0), min_gap_view=mm("min_gap", 1.5, 0.5, 4.0))


def _edited_mask():
    """Optional edited mask PNG (from the in-browser pen). None = use the auto-trace."""
    m = request.files.get("mask")
    if not m:
        return None
    data = m.read()
    if not data:
        return None
    if not data.startswith(b"\x89PNG"):
        abort(400, "mask must be a PNG")
    return data


def _save_upload():
    f = request.files.get("image")
    if not f or not f.filename:
        abort(400, "no image")
    ext = os.path.splitext(f.filename)[1].lower() or ".png"
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".svg", ".heic", ".heif"):
        abort(400, "unsupported file type")
    jid = uuid.uuid4().hex[:10]
    d = os.path.join(JOBS, jid)
    os.makedirs(d)
    src = os.path.join(d, "input" + ext)
    f.save(src)
    return f, ext, jid, d, src


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/version")
def version():
    return jsonify({"version": __version__})


@app.get("/api/presets")
def presets():
    return jsonify(CLAY_PRESETS)


@app.post("/api/generate")
def api_generate():
    f, ext, jid, d, src = _save_upload()
    lo = _line_opts()
    base = os.path.splitext(os.path.basename(f.filename))[0][:40] or "drawing"
    mode = request.form.get("mode", "pump")
    p = Params(mode="pump" if mode == "pump" else "cutter",
               size=_f("size", 80.0), clay_thickness=_f("clay_thickness", 3.5),
               emboss_depth=_f("emboss_depth"),
               plate_thickness=_f("plate_thickness", 4.0 if mode == "pump" else None),
               handle=request.form.get("handle", "on" if mode == "pump" else "auto"),
               backplate=request.form.get("backplate", "open"), **_boost_opts())
    try:
        with LOCK:  # one heavy job at a time
            debug = {}
            if ext == ".svg":
                shapes = None
            else:
                shapes = load_image(src, debug=debug, mask=_edited_mask(), **lo)
            res = generate(src, p, shapes=copy.deepcopy(shapes) if shapes else None)
            r = p.resolved()
            name = f"{base}_{'pump' if r.mode == 'pump' else 'cut'}_{int(round(r.size))}mm"
            stl = os.path.join(d, name + ".stl")
            hp = os.path.join(d, name + "_handle.stl") if res.handle is not None else None
            res.export(stl, hp)
            out = {"id": jid, "name": name, "stl": f"/files/{jid}/{name}.stl",
                   "handle": f"/files/{jid}/{name}_handle.stl" if hp else None,
                   "warnings": res.warnings, "report": {k: res.report[k] for k in
                   ("mode", "watertight", "pla_grams_solid", "bbox_mm", "z_levels_mm", "n_pegs", "dropped_dots",
                    "narrow_gaps", "narrow_gap_min_mm", "narrow_gap_points_mm", "narrow_gaps_at_dots", "detail_boost", "bridged_gaps", "trimmed_ends", "fused_ticks", "shrunk_ticks", "moved_ticks")
                   if k in res.report}}
            if "handle" in res.report:
                out["report"]["handle"] = res.report["handle"]
            if res.handle is not None:
                out["report"]["handle_grams"] = round(float(res.handle.volume) / 1000 * 1.24, 1)
            clay_preview.render(res, r, os.path.join(d, "clay.png"))
            out["clay"] = f"/files/{jid}/clay.png"
            if shapes:
                kept_px, dropped_px, inf = preview_fixes(shapes, p)   # same 2-D fixes as the model
                compare(src, os.path.join(d, "lines.png"), shapes_px=kept_px, dropped_px=dropped_px, debug=debug,
                        thin_px=inf.get("thin_px", ()), gaps_px=inf.get("gap_px", ()))
                out["lines"] = f"/files/{jid}/lines.png"
    except ValueError as e:
        shutil.rmtree(d, ignore_errors=True)
        return jsonify({"error": str(e)}), 422
    return jsonify(out)


@app.post("/api/lines")
def api_lines():
    """Quick preview: only read the lines from the picture and draw lines.png (no STL)."""
    f, ext, jid, d, src = _save_upload()
    if ext == ".svg":
        shutil.rmtree(d, ignore_errors=True)
        return jsonify({"error": "ไฟล์ SVG ใช้เส้นจากไฟล์โดยตรง ไม่ต้องปรับการอ่านเส้น"}), 422
    lo = _line_opts()
    size = _f("size", 80.0) or 80.0
    try:
        with LOCK:
            debug = {}
            shapes = load_image(src, debug=debug, mask=_edited_mask(), **lo)
            mask_png(debug["mask"], os.path.join(d, "mask.png"))   # for the erase/draw pen
            # same dot dropping + gap fixing (2-D only) as generate()
            mode = request.form.get("mode", "pump")
            pp = Params(mode="pump" if mode == "pump" else "cutter", size=size, **_boost_opts())
            kept, dropped_px, info = preview_fixes(shapes, pp)
            compare(src, os.path.join(d, "lines.png"), shapes_px=kept, dropped_px=dropped_px, debug=debug,
                    thin_px=info.pop("thin_px", ()), gaps_px=info.get("gap_px", ()))
    except ValueError as e:
        shutil.rmtree(d, ignore_errors=True)
        return jsonify({"error": str(e)}), 422
    try:
        os.remove(src)
    except OSError:
        pass
    H, W = debug["mask"].shape
    return jsonify({"id": jid, "lines": f"/files/{jid}/lines.png", "mask": f"/files/{jid}/mask.png",
                    "mask_w": W, "mask_h": H, "image_type": lo["image_type"], "ink_level": lo["ink_level"],
                    "detail": lo["detail"], "invert": lo["invert"],
                    "n_lines": sum(1 for s in kept if s.kind == "emboss" and not s.filled),
                    "n_dots": sum(1 for s in kept if s.filled and s.source != "gap-fill"),
                    "dropped_dots": len(dropped_px), **info})



@app.post("/api/laser_svg")
def api_laser_svg():
    """Mirrored mm SVG for laser rubber engraving. Does not build an STL."""
    f, ext, jid, d, src = _save_upload()
    lo = _line_opts()
    base = os.path.splitext(os.path.basename(f.filename))[0][:40] or "drawing"
    size = _f("size", 80.0) or 80.0
    mode = request.form.get("mode", "pump")
    invert = request.form.get("laser_invert", "") in ("1", "true", "on", "yes")
    border = request.form.get("laser_border", "") in ("1", "true", "on", "yes")
    p = Params(mode="pump" if mode == "pump" else "cutter", size=size,
               mirror=True, **_boost_opts())
    try:
        with LOCK:
            if ext == ".svg":
                shapes = None
                from stamper.core import load_shapes
                shapes, _ = load_shapes(src, p.resolved())
            else:
                shapes = load_image(src, mask=_edited_mask(), **lo)
            res = export_laser_svg(shapes, p, invert=invert, border=border)
            name = f"{base}_laser_{int(round(size))}mm"
            if invert:
                name += "_inv"
            if border:
                name += "_border"
            path = os.path.join(d, name + ".svg")
            with open(path, "w", encoding="utf-8") as out:
                out.write(res.svg)
            preview = None
            try:
                from stamper.lasersvg import preview_png
                prev = os.path.join(d, name + "_preview.png")
                preview_png(res._geom, prev, invert=invert, border=border)
                preview = f"/files/{jid}/{name}_preview.png"
            except Exception:
                preview = None
    except ValueError as e:
        shutil.rmtree(d, ignore_errors=True)
        return jsonify({"error": str(e)}), 422
    return jsonify({
        "id": jid, "name": name,
        "svg": f"/files/{jid}/{name}.svg",
        "preview": preview,
        "width_mm": round(res.width_mm, 2),
        "height_mm": round(res.height_mm, 2),
        "mirrored": True, "inverted": invert, "border": border,
        "warnings": res.warnings,
    })


@app.get("/files/<jid>/<path:fn>")
def files(jid, fn):
    d = os.path.join(JOBS, os.path.basename(jid))
    full = os.path.join(d, os.path.basename(fn))
    if not os.path.isfile(full):
        abort(404)
    attach = request.args.get("dl") == "1" and fn.endswith((".stl", ".svg"))
    kw = {}
    if attach:
        kw["download_name"] = os.path.basename(fn)
    if fn.endswith(".svg"):
        kw["mimetype"] = "image/svg+xml"
    return send_file(full, as_attachment=attach, **kw)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, threaded=True)
