"""SVG loading + classification of paths into cut / emboss / support.

Classification priority per element (inherits from parent <g> too):
  1. id / class / inkscape:label containing 'cut', 'emboss', 'support'
     (aliases: 'outline'->cut, 'ridge','line','art'->emboss, 'brace'->support)
  2. stroke (or fill if no stroke) colour: red-ish -> cut, blue-ish -> support,
     anything else (black ...) -> emboss   [only when colour classification is
     unambiguous, i.e. at least one red or blue element exists]
  3. default: the largest closed path (by area) is the cut outline, everything
     else is emboss.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import numpy as np
from svgpathtools import Document
from svgpathtools.path import Line

SVG_NS = "{http://www.w3.org/2000/svg}"
KIND_WORDS = {
    "cut": "cut", "outline": "cut", "cutter": "cut",
    "emboss": "emboss", "ridge": "emboss", "art": "emboss", "line": "emboss",
    "support": "support", "brace": "support",
}

NAMED = {"red": (255, 0, 0), "blue": (0, 0, 255), "black": (0, 0, 0),
         "green": (0, 128, 0), "lime": (0, 255, 0), "white": (255, 255, 255),
         "navy": (0, 0, 128), "crimson": (220, 20, 60), "darkred": (139, 0, 0)}


@dataclass
class Shape:
    pts: np.ndarray            # Nx2 points (SVG user units, y down)
    closed: bool
    kind: str | None = None    # cut / emboss / support / None (=auto)
    filled: bool = False       # explicit non-none fill -> solid area (emboss)
    source: str = ""           # element id / tag for messages
    area: float = 0.0
    meta: dict = field(default_factory=dict)


def _style(el):
    d = {}
    st = el.get("style")
    if st:
        for kv in st.split(";"):
            if ":" in kv:
                k, v = kv.split(":", 1)
                d[k.strip()] = v.strip()
    for k in ("stroke", "fill"):
        if el.get(k) is not None and k not in d:
            d[k] = el.get(k).strip()
    return d


def parse_color(s):
    if not s:
        return None
    s = s.strip().lower()
    if s in ("none", "transparent") or s.startswith("url("):
        return None
    if s in NAMED:
        return NAMED[s]
    m = re.fullmatch(r"#([0-9a-f]{3})", s)
    if m:
        return tuple(int(c * 2, 16) for c in m.group(1))
    m = re.fullmatch(r"#([0-9a-f]{6})", s)
    if m:
        h = m.group(1)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgb\(\s*(\d+)%?\s*,\s*(\d+)%?\s*,\s*(\d+)%?\s*\)", s)
    if m:
        return tuple(int(x) for x in m.groups())
    return None


def color_kind(rgb):
    if rgb is None:
        return None
    r, g, b = rgb
    if r > 150 and g < 110 and b < 110:
        return "cut"
    if b > 150 and r < 110 and g < 160:
        return "support"
    return None


def _word_kind(el):
    txt = " ".join(filter(None, [el.get("id"), el.get("class"),
                                 el.get("{http://www.inkscape.org/namespaces/inkscape}label")])).lower()
    for tok in re.split(r"[^a-z]+", txt):
        if tok in KIND_WORDS:
            return KIND_WORDS[tok]
    return None


def _sample_path(path, tol=0.25):
    """Polyline approximation of an svgpathtools Path (continuous)."""
    pts = []
    for seg in path:
        if isinstance(seg, Line):
            ts = [0.0]
        else:
            try:
                L = seg.length(error=1e-3)
            except Exception:
                L = abs(seg.end - seg.start) * 2
            n = max(4, int(np.ceil(L / tol)))
            ts = list(np.linspace(0, 1, n, endpoint=False))
        for t in ts:
            p = seg.point(t)
            pts.append((p.real, p.imag))
    p = path[-1].end
    pts.append((p.real, p.imag))
    a = np.asarray(pts, float)
    # drop consecutive duplicates
    keep = np.r_[True, np.linalg.norm(np.diff(a, axis=0), axis=1) > 1e-9]
    return a[keep]


def _poly_area(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def load_svg(src) -> list[Shape]:
    """src: file path, or SVG text (str/bytes)."""
    import io
    import os
    import tempfile
    if isinstance(src, bytes):
        src = src.decode("utf-8")
    if isinstance(src, str) and src.lstrip().startswith("<"):
        fd, tmp = tempfile.mkstemp(suffix=".svg")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(src)
        path = tmp
    else:
        path = str(src)
    doc = Document(path)
    root = doc.tree.getroot()
    parent = {c: p for p in root.iter() for c in p}

    def inherited(el, fn):
        while el is not None:
            v = fn(el)
            if v is not None:
                return v
            el = parent.get(el)
        return None

    shapes: list[Shape] = []
    from svgpathtools.document import CONVERSIONS, flattened_paths
    skipped = []

    def safe(conv, tag):
        def f(el):
            try:
                return conv(el)
            except Exception:
                skipped.append(el.get("id") or tag)
                return ""
        return f
    conv = {k: safe(v, k) for k, v in CONVERSIONS.items()}
    for fpath in flattened_paths(root, path_conversions=conv):
        el = getattr(fpath, "element", None)
        if el is None or len(fpath) == 0:
            continue
        tag = el.tag.replace(SVG_NS, "")
        st = inherited(el, lambda e: _style(e) or None) or {}
        stroke = inherited(el, lambda e: _style(e).get("stroke"))
        fill = inherited(el, lambda e: _style(e).get("fill"))
        wk = inherited(el, _word_kind)
        ck = color_kind(parse_color(stroke)) or (color_kind(parse_color(fill)) if not parse_color(stroke) else None)
        fill_explicit = fill is not None and parse_color(fill) is not None
        stroke_rgb = parse_color(stroke)
        fill_rgb = parse_color(fill) if fill is not None else (0, 0, 0)  # SVG default fill = black
        if stroke_rgb is None and (fill_rgb is None or min(fill_rgb) > 200):
            continue  # invisible or white background shape
        if tag == "rect" and "%" in (el.get("width", "") + el.get("height", "")):
            continue  # full-page background rect
        for sub in fpath.continuous_subpaths():
            if len(sub) == 0:
                continue
            pts = _sample_path(sub)
            if len(pts) < 2:
                continue
            closed = (np.linalg.norm(pts[0] - pts[-1]) < 1e-6 * max(1, np.ptp(pts))) or tag in (
                "circle", "ellipse", "rect", "polygon")
            if closed and np.linalg.norm(pts[0] - pts[-1]) < 1e-9:
                pts = pts[:-1]
            if closed and len(pts) < 3:
                closed = False
            s = Shape(pts=pts, closed=closed, filled=fill_explicit and closed,
                      source=el.get("id") or tag,
                      area=_poly_area(pts) if closed else 0.0)
            s.meta = {"word_kind": wk, "color_kind": ck, "stroke": stroke, "fill": fill}
            shapes.append(s)
    classify(shapes)
    return shapes


def classify(shapes: list[Shape]):
    """Assign .kind to every shape (see module docstring)."""
    if any(s.meta.get("word_kind") for s in shapes):
        for s in shapes:
            s.kind = s.meta.get("word_kind")
    elif any(s.meta.get("color_kind") for s in shapes):
        for s in shapes:
            s.kind = s.meta.get("color_kind")
    for s in shapes:
        if s.kind == "cut" and not s.closed:
            s.kind = "emboss"  # an open path cannot be a cutting outline
    if not any(s.kind == "cut" for s in shapes):
        closed = [s for s in shapes if s.closed and s.kind is None] or [s for s in shapes if s.closed]
        if closed:
            max(closed, key=lambda s: s.area).kind = "cut"
    for s in shapes:
        if s.kind is None:
            s.kind = "emboss"
        if s.kind == "cut":
            s.filled = False
    return shapes
