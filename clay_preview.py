"""Picture of what the clay looks like after pressing, in the same orientation as the drawing."""
from __future__ import annotations
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

CLAY = (232, 220, 200)
TABLE = (247, 245, 240)


def _poly_px(g, tf):
    return [tf(x, y) for x, y in np.asarray(g.exterior.coords)]


def render(res, p, path, px_per_mm=10, margin_mm=8):
    """res: stamper Result, p: resolved Params."""
    sx = -1.0 if p.mirror else 1.0          # undo the tool mirror -> drawing orientation
    shapes = res.shapes
    P = res.outline
    pump = p.mode == "pump"
    minx, miny, maxx, maxy = P.bounds
    pad = margin_mm + (6 if pump else 0)
    W = int((maxx - minx + 2 * pad) * px_per_mm)
    H = int((maxy - miny + 2 * pad) * px_per_mm)

    def tf(x, y):
        x = x * sx
        lo = -maxx if sx < 0 else minx
        return ((x - lo + pad) * px_per_mm, (maxy - y + pad) * px_per_mm)

    img = Image.new("RGB", (W, H), TABLE)
    # clay body
    body = Image.new("L", (W, H), 0)
    db = ImageDraw.Draw(body)
    if pump:
        r = 4 * px_per_mm
        db.rounded_rectangle([px_per_mm * 2, px_per_mm * 2, W - px_per_mm * 2, H - px_per_mm * 2], r, fill=255)
    else:
        for g in getattr(P, "geoms", [P]):
            db.polygon(_poly_px(g, tf), fill=255)
    shadow = body.filter(ImageFilter.GaussianBlur(px_per_mm * 0.8))
    img.paste((205, 198, 186), (int(px_per_mm * 0.5), int(px_per_mm * 0.7)), shadow)
    img.paste(CLAY, (0, 0), body)

    # grooves: ridge footprint at the clay surface
    w_mm = (p.ridge_tip + p.ridge_base) / 2
    lines, areas = [], []
    for s in shapes:
        if s.kind != "emboss":
            continue
        if s.filled:
            areas.append(Polygon(s.pts).buffer(0))
        else:
            pts = np.vstack([s.pts, s.pts[:1]]) if s.closed else s.pts
            lines.append(LineString(pts))
    groove = unary_union([l.buffer(w_mm / 2, quad_segs=6) for l in lines] + areas)
    if not pump:
        groove = groove.intersection(P.buffer(-p.wall_tip / 2))
    gm = Image.new("L", (W, H), 0)
    dg = ImageDraw.Draw(gm)
    # big polygons first: a hole only erases its own polygon, smaller pieces inside it come later
    for g in sorted(getattr(groove, "geoms", [groove]), key=lambda q: -q.area):
        if g.is_empty or g.geom_type != "Polygon":
            continue
        dg.polygon(_poly_px(g, tf), fill=255)
        for h in g.interiors:
            dg.polygon([tf(x, y) for x, y in h.coords], fill=0)
    o = max(1, int(px_per_mm * 0.25))
    dark = tuple(int(c * 0.72) for c in CLAY)
    light = tuple(min(255, int(c * 1.06)) for c in CLAY)
    hi = Image.new("L", (W, H), 0); hi.paste(gm, (o, o))
    img.paste(light, (0, 0), Image.fromarray(np.minimum(np.asarray(hi), 255 - np.asarray(gm)).astype(np.uint8)))
    img.paste(dark, (0, 0), gm.filter(ImageFilter.GaussianBlur(0.6)))
    # cut edge line
    if not pump:
        de = ImageDraw.Draw(img)
        for g in getattr(P, "geoms", [P]):
            de.line(_poly_px(g, tf), fill=(196, 182, 160), width=max(1, px_per_mm // 4))
    # v1.6.1: red rings where ridges are closer than MIN_GAP (clay may stick)
    pts = (getattr(res, "report", None) or {}).get("narrow_gap_points_mm") or []
    if pts:
        dr = ImageDraw.Draw(img)
        rr = 2.2 * px_per_mm
        for x, y, *_ in pts:
            cx, cy = tf(x, y)
            dr.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(214, 40, 40), width=max(2, px_per_mm // 4))
    img.save(path)
    return path
