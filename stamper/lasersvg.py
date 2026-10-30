"""Laser rubber-stamp SVG export (v1.6).

Mirrored left-right SVG in real millimetres for diode engraving (e.g. xTool M2).
Convention: black filled regions = parts that stay raised (ink-bearing). Optional
invert swaps that so the background is black (practical for XCS fill-engrave of
the background). Closed filled paths only — open strokes are buffered to polygons.

Does not change STL / clay geometry.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import unary_union

from .core import Params, preview_fixes, _to_mm
from .svgload import Shape

# Laser-only defaults (STL clay sizes stay untouched).
LASER_MIN_WIDTH = 0.4     # mm — warn / thicken below this
LASER_MIN_GAP = 0.4       # mm — warn only
LASER_STROKE = 0.5        # mm — default buffer width for open strokes
LASER_MARGIN = 1.0        # mm padding around content
BORDER_PAD = 2.0          # mm outer frame inset from content bbox when border on


@dataclass
class LaserSvgResult:
    svg: str
    width_mm: float
    height_mm: float
    warnings: list
    n_paths: int
    mirrored: bool = True
    inverted: bool = False
    border: bool = False


def _ring(coords, close=True):
    """SVG path subpath from Nx2 coords (already closed or not)."""
    a = np.asarray(coords, float)
    if len(a) < 2:
        return ""
    if close and len(a) > 2 and np.allclose(a[0], a[-1]):
        a = a[:-1]
    parts = [f"M {a[0, 0]:.3f} {a[0, 1]:.3f}"]
    for x, y in a[1:]:
        parts.append(f"L {x:.3f} {y:.3f}")
    if close:
        parts.append("Z")
    return " ".join(parts)


def _poly_d(g):
    """Even-odd path `d` for a Polygon / MultiPolygon (exteriors + holes)."""
    parts = []
    geoms = list(g.geoms) if isinstance(g, MultiPolygon) else [g]
    for p in geoms:
        if p.is_empty or p.area < 1e-6:
            continue
        parts.append(_ring(p.exterior.coords))
        for h in p.interiors:
            parts.append(_ring(h.coords))
    return " ".join(p for p in parts if p)


def _stroke_width(s: Shape, k: float, default: float) -> float:
    """Drawn stroke width in mm from shape meta, else default."""
    wpx = (s.meta or {}).get("width_px")
    if wpx is not None and k > 0:
        return max(float(wpx) * k, 0.05)
    return default


def build_laser_geom(shapes_mm, k, stroke_mm=LASER_STROKE, min_width=LASER_MIN_WIDTH,
                     min_gap=LASER_MIN_GAP):
    """Union of raised (ink) regions in mm coords. Returns (geom, warnings)."""
    warns = []
    parts = []
    thin = 0
    for s in shapes_mm:
        if s.kind == "cut":
            continue  # outer cut wall is clay-only; use border=True for a rectangular frame
        if s.kind != "emboss":
            continue
        if s.filled and s.closed and len(s.pts) >= 3:
            poly = Polygon(s.pts).buffer(0)
            if poly.is_empty or poly.area < 1e-6:
                continue
            # ensure minimum feature width for filled dots / bars
            w = None
            try:
                from .core import feature_width_mm
                w = feature_width_mm(s, 1.0)  # already in mm
            except Exception:
                w = None
            if w is not None and w < min_width:
                grow = (min_width - w) / 2
                poly = poly.buffer(grow, quad_segs=8)
                thin += 1
            parts.append(poly)
        else:
            # open (or unfilled closed) stroke -> filled capsule
            if len(s.pts) < 2:
                continue
            w = _stroke_width(s, k, stroke_mm)
            if w < min_width:
                thin += 1
                w = min_width
            ls = LineString(s.pts)
            if ls.length < 1e-6:
                continue
            parts.append(ls.buffer(w / 2, quad_segs=8, cap_style=1, join_style=1))
    if thin:
        warns.append(
            f"laser: thickened {thin} feature(s) to ≥ {min_width} mm "
            f"(diode engraving may lose thinner lines)"
        )
    if not parts:
        raise ValueError("no emboss lines/areas found for laser SVG")
    geom = unary_union(parts)
    # gap warnings between disjoint pieces
    polys = list(geom.geoms) if isinstance(geom, MultiPolygon) else ([geom] if not geom.is_empty else [])
    if len(polys) >= 2:
        narrow = 0
        for i, a in enumerate(polys):
            for b in polys[i + 1:]:
                d = a.distance(b)
                if 0 < d < min_gap:
                    narrow += 1
        if narrow:
            warns.append(
                f"laser: {narrow} gap(s) between raised regions narrower than {min_gap} mm "
                f"— may merge or clog when engraved"
            )
    return geom, warns


def _svg_doc(inner, w, h, margin=LASER_MARGIN):
    """SVG with origin top-left, y down, real mm size. Content already in that space."""
    W = w + 2 * margin
    H = h + 2 * margin
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{W:.3f}mm" height="{H:.3f}mm" '
        f'viewBox="0 0 {W:.3f} {H:.3f}">\n'
        f'  <!-- Stamper laser SVG: black = raised (ink); mirrored for stamp use -->\n'
        f'{inner}'
        f'</svg>\n'
    )


def render_svg(geom, invert=False, border=False, margin=LASER_MARGIN, border_pad=BORDER_PAD):
    """Build SVG string. geom is in centred mm coords (y up from _to_mm).

    We flip Y for SVG (y down) and shift so content sits in [margin, margin+size].
    """
    if geom.is_empty:
        raise ValueError("empty laser geometry")
    minx, miny, maxx, maxy = geom.bounds
    # optional rectangular outer frame (raised when not inverted)
    if border:
        pad = border_pad
        frame = Polygon([
            (minx - pad, miny - pad), (maxx + pad, miny - pad),
            (maxx + pad, maxy + pad), (minx - pad, maxy + pad),
        ])
        # thin raised border ring (~stroke width) around content
        ring = frame.difference(frame.buffer(-LASER_STROKE))
        geom = unary_union([geom, ring])
        minx, miny, maxx, maxy = geom.bounds

    w = maxx - minx
    h = maxy - miny

    def to_svg_xy(pts):
        a = np.asarray(pts, float)
        # shift to [0,w]×[0,h] then flip Y, then add margin
        x = a[:, 0] - minx + margin
        y = (maxy - a[:, 1]) + margin   # flip: SVG y down
        return np.column_stack([x, y])

    def transform_poly(p: Polygon) -> Polygon:
        ext = to_svg_xy(p.exterior.coords)
        holes = [to_svg_xy(h.coords) for h in p.interiors]
        return Polygon(ext, holes)

    geoms = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    transformed = [transform_poly(p) for p in geoms if not p.is_empty]
    design = unary_union(transformed)

    W = w + 2 * margin
    H = h + 2 * margin
    lines = []
    if invert:
        # black full plate with design as holes (even-odd) → fill-engrave removes bg
        outer = Polygon([(0, 0), (W, 0), (W, H), (0, H)])
        d_parts = [_ring(outer.exterior.coords)]
        for p in (list(design.geoms) if isinstance(design, MultiPolygon) else [design]):
            if p.is_empty:
                continue
            d_parts.append(_ring(p.exterior.coords))
            for hole in p.interiors:
                d_parts.append(_ring(hole.coords))
        d = " ".join(d_parts)
        lines.append(f'  <path fill="#000000" fill-rule="evenodd" d="{d}"/>\n')
    else:
        d = _poly_d(design)
        lines.append(f'  <path fill="#000000" fill-rule="evenodd" d="{d}"/>\n')

    return _svg_doc("".join(lines), w, h, margin), W, H


def export_laser_svg(shapes_px, params: Params | dict | None = None, *,
                     invert=False, border=False,
                     stroke_mm=LASER_STROKE, min_width=LASER_MIN_WIDTH,
                     min_gap=LASER_MIN_GAP) -> LaserSvgResult:
    """From pixel/SVG shapes (same as generate input) -> mirrored mm SVG."""
    p = Params.from_dict(params) if not isinstance(params, Params) else copy.deepcopy(params)
    # Force mirror for ink stamp; ignore detail_boost depth (2-D only). Keep size/mode for outline.
    p.mirror = True
    p = p.resolved()

    # Same 2-D cleanup as the clay preview (gap bridge etc.), but we only need kept shapes.
    kept, _dropped, _info = preview_fixes(copy.deepcopy(shapes_px), p)
    mm, k = _to_mm(kept, p)
    geom, warns = build_laser_geom(mm, k, stroke_mm=stroke_mm, min_width=min_width,
                                   min_gap=min_gap)
    svg, W, H = render_svg(geom, invert=invert, border=border)
    n = 1  # single compound path
    if invert:
        warns.append("laser: invert on — black background is engraved away; design stays raised")
    else:
        warns.append("laser: black = raised (ink). In XCS, engrave the non-black area "
                     "(or re-export with invert on to fill-engrave the background)")
    out = LaserSvgResult(svg=svg, width_mm=W, height_mm=H, warnings=warns,
                         n_paths=n, mirrored=True, inverted=invert, border=border)
    out._geom = geom  # for preview_png; not part of public API contract
    return out


def export_laser_svg_from_source(source, params: Params | dict | None = None,
                                 shapes=None, **kw) -> LaserSvgResult:
    """Load source if needed, then export."""
    from .core import load_shapes
    p = Params.from_dict(params) if not isinstance(params, Params) else params
    if shapes is None:
        shapes, _ = load_shapes(source, p.resolved() if hasattr(p, 'resolved') else Params.from_dict(p).resolved())
    return export_laser_svg(shapes, p, **kw)


def preview_png(geom, path: str, invert=False, border=False, margin=LASER_MARGIN,
                border_pad=BORDER_PAD, scale: float = 10.0):
    """Raster preview of the same geometry render_svg would emit. Black = raised."""
    from PIL import Image, ImageDraw

    g = geom
    minx, miny, maxx, maxy = g.bounds
    if border:
        pad = border_pad
        frame = Polygon([
            (minx - pad, miny - pad), (maxx + pad, miny - pad),
            (maxx + pad, maxy + pad), (minx - pad, maxy + pad),
        ])
        ring = frame.difference(frame.buffer(-LASER_STROKE))
        g = unary_union([g, ring])
        minx, miny, maxx, maxy = g.bounds
    w, h = maxx - minx, maxy - miny
    W, H = w + 2 * margin, h + 2 * margin
    pw, ph = max(1, int(round(W * scale))), max(1, int(round(H * scale)))

    def to_px(coords):
        a = np.asarray(coords, float)
        x = (a[:, 0] - minx + margin) * scale
        y = (maxy - a[:, 1] + margin) * scale
        return list(map(tuple, np.column_stack([x, y])))

    img = Image.new("RGB", (pw, ph), (255, 255, 255))
    mask = Image.new("L", (pw, ph), 0)
    md = ImageDraw.Draw(mask)

    def paint_poly(poly, fill=255):
        if poly.is_empty or poly.area < 1e-9:
            return
        # exterior
        layer = Image.new("L", (pw, ph), 0)
        ld = ImageDraw.Draw(layer)
        ext = to_px(poly.exterior.coords)
        if len(ext) >= 3:
            ld.polygon(ext, outline=fill, fill=fill)
        for hole in poly.interiors:
            hc = to_px(hole.coords)
            if len(hc) >= 3:
                ld.polygon(hc, outline=0, fill=0)
        # OR into mask
        m = np.array(mask)
        m = np.maximum(m, np.array(layer))
        mask.paste(Image.fromarray(m))

    geoms = list(g.geoms) if isinstance(g, MultiPolygon) else [g]
    for poly in geoms:
        paint_poly(poly)

    if invert:
        # black plate with design punched white
        out = Image.new("RGB", (pw, ph), (0, 0, 0))
        white = Image.new("RGB", (pw, ph), (255, 255, 255))
        out.paste(white, (0, 0), mask)
        out.save(path)
    else:
        black = Image.new("RGB", (pw, ph), (0, 0, 0))
        img.paste(black, (0, 0), mask)
        img.save(path)
    return path


def svg_preview_png(svg_text: str, path: str, scale: float = 8.0):
    """Fallback: rasterise by re-export is preferred; this parses viewBox only for blank card."""
    # Kept for API compatibility — prefer preview_png from geometry.
    import re
    from PIL import Image, ImageDraw
    m = re.search(r'viewBox="0 0 ([0-9.]+) ([0-9.]+)"', svg_text)
    if not m:
        raise ValueError("no viewBox")
    W, H = float(m.group(1)), float(m.group(2))
    # crude path fill: draw all M...Z polygons black (no even-odd) — ok for thumbnails
    pw, ph = max(1, int(W * scale)), max(1, int(H * scale))
    img = Image.new("RGB", (pw, ph), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    for dm in re.finditer(r'\bd="([^"]+)"', svg_text):
        tokens = dm.group(1).replace(",", " ").split()
        i, cmd, cur = 0, None, []
        polys = []
        while i < len(tokens):
            tok = tokens[i]
            if tok in ("M", "L", "Z", "z"):
                cmd = tok; i += 1
                if cmd in ("Z", "z"):
                    if len(cur) >= 3: polys.append(cur)
                    cur = []
                continue
            try:
                x, y = float(tok), float(tokens[i + 1])
            except (ValueError, IndexError):
                i += 1; continue
            pt = (x * scale, y * scale)
            if cmd == "M":
                if len(cur) >= 3: polys.append(cur)
                cur = [pt]; cmd = "L"
            elif cmd == "L":
                cur.append(pt)
            i += 2
        if len(cur) >= 3: polys.append(cur)
        # even-odd via successive XOR on a 1-bit mask
        if not polys: continue
        mask = Image.new("1", (pw, ph), 0)
        for poly in polys:
            layer = Image.new("1", (pw, ph), 0)
            ImageDraw.Draw(layer).polygon(poly, outline=1, fill=1)
            mb, lb = bytearray(mask.tobytes()), bytearray(layer.tobytes())
            for j in range(len(mb)):
                mb[j] ^= lb[j]
            mask = Image.frombytes("1", (pw, ph), bytes(mb))
        img.paste((0, 0, 0), (0, 0), mask.convert("L"))
    img.save(path)
    return path
