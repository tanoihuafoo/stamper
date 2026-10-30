"""Core generator: source (SVG / image) + Params -> watertight mesh + report.

Phase 2 (web UI) should call ``generate(source, Params(...))`` and use
``Result.mesh`` / ``Result.report`` / ``Result.export(path)``.

Coordinate convention of the output: z=0 is the print bed. The flange (cutter)
or back plate (stamp) lies on the bed, walls rise up, the thin cutting edge is
the top layer. Geometry is mirrored in X by default because the piece is
flipped over to use it, so the clay result reads like the drawing.
"""
from __future__ import annotations

import math
import os
from dataclasses import asdict, dataclass, field, fields

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union

from . import mesh as M
from .svgload import Shape, load_svg

MIN_WALL = 0.8          # 2 perimeters @ 0.4 mm nozzle
MIN_GAP = 1.5           # narrowest clay gap between separate ridges / ridge and wall
A1_BED = (256.0, 256.0, 256.0)
PLA_DENSITY = 1.24      # g/cm3

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


@dataclass
class Params:
    mode: str = "cutter"              # cutter (=cut) | pump | stamp
    size: float | None = None         # outline width (X) in mm; default 110 cutter / 35 stamp
    cut_height: float | None = None   # bed -> cutting edge; default 14 cutter / plate+clay+0.5 stamp
    clay_thickness: float = 3.5
    emboss_depth: float | None = None  # how deep ridges press into clay; default 0.4*clay
    emboss_height: float | None = None  # explicit override of ridge top z (normally computed)
    support_recess: float = 6.0       # support tops this far below the cutting edge
    support_width: float = 1.2
    wall_base: float = 1.6            # cut wall thickness at the bed side
    wall_tip: float = 0.8             # cut wall thickness at the cutting edge
    ridge_base: float = 1.2           # emboss ridge width at the bottom
    ridge_tip: float = 0.8            # emboss ridge width just below the rounded tip
    ridge_round: float = 0.3          # height of the rounded (stepped) ridge tip
    flange_width: float | None = None  # default 4 cutter / 2 stamp
    flange_thickness: float = 2.0
    flange_fillet: float = 1.0        # stepped fillet between flange and wall (0 = none)
    plate_thickness: float | None = None  # stamp mode back plate (= grip), default 6
    backplate: str = "open"           # cutter: open (auto supports) | full | none ; stamp always full
    auto_support: bool = True
    mirror: bool = True
    crop_sector: tuple | None = None  # (centre_deg, span_deg) around outline centroid, 90 = +Y
    step: float = 0.4                 # z step for stepped tapers (mm)
    resolution: float = 0.03          # 2D simplify tolerance (mm)
    threshold: str = "auto"           # image input: auto/otsu | adaptive
    invert: bool = False              # image input: light lines on dark background
    fix_gaps: bool = True             # bridge / trim / fuse clay gaps < MIN_GAP (False = v1.2 behaviour)
    # v1.5 "simplify for stamp size" (all off unless detail_boost=True; then output differs from v1.4)
    detail_boost: bool = False
    thin_width: float = 1.6           # features narrower than this (mm, drawn stroke / peg width) are "thin"
    extra_depth: float = 0.6          # thin features stand this much taller = press deeper (mm)
    min_line_width: float = 1.0       # thin ridges/pegs at least this wide at the tip (mm)
    min_speck_area: float = 0.8       # drop dots / crumbs smaller than this (mm²)
    min_gap_view: float = 1.5         # preview: highlight clay gaps narrower than this (mm)
    boost_eps: float = 0.011          # internal: z offset of the boosted layers (retried if not manifold)
    # stamp-mode extras
    vents: int = 3                    # vent / push-out holes through the back plate (0 = none)
    vent_dia: float = 1.75
    vent_clearance: float = 1.5       # min gap from ridges, pegs, wall, socket
    handle: str = "auto"              # auto (outline < handle_threshold) | on | off
    handle_threshold: float = 50.0
    handle_height: float = 16.0       # handle height without peg
    handle_grip_dia: float = 18.0
    handle_shaft_dia: float = 10.0
    handle_contact_dia: float = 14.0
    peg_dia: float = 6.0
    peg_len: float = 2.6
    handle_clearance: float = 0.2     # socket dia = peg dia + clearance

    @classmethod
    def from_dict(cls, d):
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names and v is not None})

    def resolved(self):
        p = Params(**asdict(self))
        if p.mode == "cut":
            p.mode = "cutter"
        stamp = p.mode in ("stamp", "pump")
        if p.size is None:
            p.size = 35.0 if stamp else 110.0
        if p.flange_width is None:
            p.flange_width = 2.0 if stamp else 4.0
        if p.emboss_depth is None:
            p.emboss_depth = round(0.4 * p.clay_thickness, 3)
        if p.plate_thickness is None:
            p.plate_thickness = 6.0
        if p.mode == "pump":
            # pump: plate stops on the clay surface, every line (outline too) is a ridge
            # standing emboss_depth proud of the plate -> pattern only, clay never cut through
            p.cut_height = p.plate_thickness + p.emboss_depth
            p.emboss_height = p.cut_height
        if p.cut_height is None:
            p.cut_height = (p.plate_thickness + p.clay_thickness + 0.5) if stamp else 14.0
        if stamp:
            p.backplate = "full"
        return p


@dataclass
class Result:
    mesh: object
    report: dict
    warnings: list = field(default_factory=list)
    shapes: list = field(default_factory=list)
    outline: object = None
    handle: object = None             # separate handle mesh (stamp mode) or None
    dropped: list = field(default_factory=list)  # shapes removed as too small (mm coords, meta px_pts)

    def export(self, path, handle_path=None):
        self.mesh.export(path)
        if self.handle is not None:
            import os
            hp = handle_path or os.path.splitext(path)[0] + "_handle.stl"
            self.handle.export(hp)
            return path, hp
        return path


# ----------------------------------------------------------------- helpers
def load_shapes(source, p: Params):
    ext = os.path.splitext(str(source))[1].lower() if isinstance(source, (str, os.PathLike)) else ""
    if ext in IMAGE_EXT:
        from .imgload import load_image
        return load_image(source, method=p.threshold, invert=p.invert), "image"
    return load_svg(source), "svg"


def _to_mm(shapes, p: Params):
    cut = [s for s in shapes if s.kind == "cut"]
    if not cut:
        raise ValueError("no closed outline found for the cutting wall")
    outline = unary_union([Polygon(s.pts).buffer(0) for s in cut])
    minx, miny, maxx, maxy = outline.bounds
    k = p.size / (maxx - minx)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    sx = -k if p.mirror else k

    def tf(pts):
        a = np.asarray(pts, float)
        return np.column_stack([(a[:, 0] - cx) * sx, -(a[:, 1] - cy) * k])

    out = []
    for s in shapes:
        out.append(Shape(pts=tf(s.pts), closed=s.closed, kind=s.kind, filled=s.filled,
                         source=s.source, area=s.area * k * k, meta=s.meta))
    return out, k


def _profile(base, tip, rnd, z0, z1, step):
    """[(za, zb, width)] stepped tapered profile with rounded top."""
    h = z1 - z0
    rnd = min(rnd, h / 2) if rnd > 0 else 0
    body = h - rnd
    n = max(1, int(math.ceil(body / step)))
    out = []
    for i in range(n):
        za, zb = z0 + body * i / n, z0 + body * (i + 1) / n
        t = (i + 0.5) / n
        out.append((za, zb, base + (tip - base) * t))
    if rnd > 0:
        r = tip / 2
        m = 3
        for i in range(m):
            za = z0 + body + rnd * i / m
            zb = z0 + body + rnd * (i + 1) / m
            hh = (i + 0.5) / m  # normalised height in cap
            w = tip * math.sqrt(max(0.15, 1 - hh * hh))
            out.append((za, zb, w))
    return out


def _gap_check(foot, wall, min_gap=MIN_GAP, protected=None, locs=None):
    """Narrow clay gaps on the ridge footprint (mm, at the ridge base = the narrowest point).
    Counts (a) pairs of separate ridge pieces (incl. the cut wall) closer than min_gap but not
    touching and (b) holes enclosed by ridges too small to fit a min_gap circle. Corner wedges
    where lines meet at a junction are part of one piece and are not counted.
    protected: geometry of the face (eyes, nose, mouth); gaps touching it are also counted in n_prot.
    locs: optional list; gets one [x, y, gap_mm] (model mm) per counted gap (v1.6.1 UI markers).
    Returns (count, narrowest_gap_mm or None, n_prot)."""
    from shapely.strtree import STRtree
    comps = [g for g in M.polys(foot) if not g.is_empty]
    ridges = list(comps)
    if wall is not None and not wall.is_empty:
        comps.append(wall)
    n, dmin, n_prot = 0, None, 0
    pz = protected.buffer(0.05) if protected is not None and not protected.is_empty else None
    is_p = [pz is not None and pz.contains(g) for g in comps]
    if len(comps) > 1:
        tree = STRtree(comps)
        for i, g in enumerate(comps):
            for j in tree.query(g, predicate="dwithin", distance=min_gap):
                if j <= i:
                    continue
                d = g.distance(comps[j])
                if d > 1e-3:
                    n += 1
                    n_prot += bool(is_p[i] or is_p[j])
                    dmin = d if dmin is None else min(dmin, d)
                    if locs is not None:
                        a, b = nearest_points(g, comps[j])
                        locs.append([round((a.x + b.x) / 2, 2), round((a.y + b.y) / 2, 2), round(d, 2)])
    for g in ridges:
        for h in g.interiors:
            hp = Polygon(h)
            if hp.area > 0 and hp.buffer(-min_gap / 2).is_empty:
                n += 1
                w = 2 * math.sqrt(hp.area / math.pi)
                dmin = w if dmin is None else min(dmin, w)
                if locs is not None:
                    c = hp.representative_point()
                    locs.append([round(c.x, 2), round(c.y, 2), round(w, 2)])
    return n, dmin, n_prot


def _face_zone(areas, rb):
    """Region holding the face (eyes + nose / mouth) that gap fixing must never touch: the
    largest filled dots (>= half the biggest, i.e. the eyes) and a margin around them."""
    if not areas:
        return None
    big = max(g.area for g in areas)
    eyes = [g for g in areas if g.area >= 0.5 * big]
    hull = unary_union(eyes).convex_hull
    minx, miny, maxx, maxy = hull.bounds
    span = max(maxx - minx, maxy - miny)
    eye_d = 2 * math.sqrt(big / math.pi)
    return hull.buffer(max(1.5 * eye_d, 0.4 * span, 3 * rb))


def _fix_gaps(lines, closed, areas, wall, rb, clip, min_gap=MIN_GAP, tip=None, fuse_max=0.5,
              min_dot=MIN_WALL):
    """Close / open up clay gaps < min_gap (at the ridge base) without touching the face.
    Protected (never bridged, trimmed, moved or bridged onto): the face zone only = the eyes
    (largest dots) plus every line / dot lying inside the zone around them (nose, :3 mouth).
    Everything else (fur / body lines, toe / ear / cheek tick pegs) is fixable:
    1) a free line end within min_gap of a face feature is trimmed back along its own polyline
       until it is min_gap clear (the ridge keeps its round end cap);
    2) a tick peg closer than min_gap to another ridge / peg / the wall is fused onto it when the
       gap is <= fuse_max and the fuse makes no small enclosed pocket; otherwise the side facing
       the other ridge is cut away so the gap becomes >= min_gap, keeping only the part where a
       min_dot circle fits. If that would remove more than 40 % of the tick (or leave nothing
       printable, < min_dot equivalent diameter), the whole tick is slid straight away instead
       (<= min_gap); if that is impossible the trimmed tick is used, and if nothing printable is
       left it is dropped;
    3) every clay sliver narrower than min_gap between two different stretches of unprotected
       ridge (line end stopping just short of another line, line alongside the outline, fused
       tick) is filled with a smooth web, built by the caller at every ridge height. Junction
       fillets, webs creating a small enclosed pocket, and webs near the face are skipped;
    4) a free line end still short of something by < min_gap is trimmed back instead.
    Returns dict(lines, fills, n_trim, prot, areas (None = dropped), n_fused, n_shrunk,
    n_gap_dropped, prot_areas)."""
    from shapely.ops import linemerge, substring
    h = rb / 2
    tip = rb if tip is None else tip
    dt = max(0.0, (rb - tip) / 2)
    pocket = 4 * min_gap * min_gap          # enclosed holes smaller than this trap clay
    zone = _face_zone(areas, rb)
    prot = [zone is not None and zone.contains(l) for l in lines]
    prot_a = [zone is not None and zone.buffer(1e-6).contains(a) for a in areas]
    feet = [l.buffer(h, quad_segs=6) for l in lines]
    prot_geom = unary_union([f for f, pr in zip(feet, prot) if pr] + [a for a, pr in zip(areas, prot_a) if pr])
    has_prot = not prot_geom.is_empty
    lines = list(lines)
    areas = list(areas)
    wall_ok = wall is not None and not wall.is_empty
    n_trim = n_fused = n_shrunk = n_drop = n_moved = 0

    def free_end(i, e):
        others = [feet[j] for j in range(len(lines)) if j != i and not prot[j]]
        others += [a for a, pr in zip(areas, prot_a) if a is not None and not pr]
        if wall_ok:
            others.append(wall)
        o = unary_union(others) if others else None
        return o, (o is None or o.distance(e.buffer(h)) > 1e-3)

    # 1) trim free fur ends away from the face
    if has_prot:
        for i, l in enumerate(lines):
            if prot[i] or closed[i]:
                continue
            for at_start in (True, False):
                L = l.length
                e = Point(l.coords[0] if at_start else l.coords[-1])
                gap = prot_geom.distance(e) - h
                if not (1e-3 < gap < min_gap) or not free_end(i, e)[1]:
                    continue
                t, ok = 0.0, False
                while t < L - rb:
                    t += 0.1
                    if prot_geom.distance(l.interpolate(t if at_start else L - t)) - h >= min_gap:
                        ok = True
                        break
                if ok:
                    l = substring(l, t, L) if at_start else substring(l, 0, L - t)
                    n_trim += 1
            lines[i] = l
            feet[i] = l.buffer(h, quad_segs=6)

    def n_pockets(g):
        return sum(1 for q in M.polys(g) for hh in q.interiors if Polygon(hh).area < pocket)

    def web_pieces(U, r):
        """sliver pieces of closing(U) resting on >= 2 separate stretches of U's outline"""
        out = []
        edge = U.boundary
        for g in M.polys(U.buffer(r, quad_segs=8).buffer(-r, quad_segs=8).difference(U).intersection(clip)):
            if g.area < 0.01:
                continue
            touch = edge.intersection(g.buffer(0.01))
            touch = linemerge(touch) if touch.geom_type == "MultiLineString" else touch
            if len([t for t in getattr(touch, "geoms", [touch])
                    if t.geom_type == "LineString" and t.length > 0.05]) >= 2:
                out.append(g)
        return out

    # 2) tick pegs: fuse (gap <= fuse_max, no pocket) or cut back / drop
    fused = [False] * len(areas)
    order = sorted(range(len(areas)), key=lambda k: areas[k].area)
    for i in order:
        a = areas[i]
        if prot_a[i] or a is None:
            continue
        others = [f for f in feet] + [areas[j] for j in range(len(areas)) if j != i and areas[j] is not None]
        if wall_ok:
            others.append(wall)
        other = unary_union(others)
        gap = a.distance(other)
        if gap <= 1e-3 or gap >= min_gap:
            continue
        near_face = has_prot and a.distance(prot_geom) < min_gap
        if gap <= fuse_max and not near_face:
            local = other.intersection(a.buffer(min_gap + 1.0))
            base = unary_union([a, local])
            pcs = [g for g in web_pieces(base, min_gap / 2) if g.distance(a) < 0.02]
            if pcs and n_pockets(unary_union([base] + pcs)) <= n_pockets(base):
                fused[i] = True
                n_fused += 1
                continue
        cut = a.difference(other.buffer(min_gap + 0.06, quad_segs=8))  # margin for simplify
        # keep only the printable core (a min_dot circle must fit everywhere): no thin slivers
        cut = cut.buffer(-min_dot / 2, quad_segs=6).buffer(min_dot / 2, quad_segs=6).intersection(cut) \
            if not cut.is_empty else cut
        cut = max(M.polys(cut), key=lambda q: q.area) if not cut.is_empty else None
        cut_ok = cut is not None and cut.area >= 1e-3 and 2 * math.sqrt(cut.area / math.pi) >= min_dot
        if cut_ok and cut.area >= 0.6 * a.area:   # a small nibble: keep the tick where it is
            areas[i] = cut.simplify(0.02)
            n_shrunk += 1
            continue
        # trimming leaves nothing printable: slide the whole tick straight away from the ridge
        # it nearly touches (keeps its shape; a few tenths of a mm) if that clears everything
        moved = a
        for _ in range(4):
            g2 = moved.distance(other)
            if g2 >= min_gap + 0.05:
                break
            q_a, q_o = nearest_points(moved, other)
            v = np.array([q_a.x - q_o.x, q_a.y - q_o.y]); nv = np.linalg.norm(v)
            if nv < 1e-9:
                c = moved.centroid; v = np.array([c.x - q_o.x, c.y - q_o.y]); nv = np.linalg.norm(v)
            if nv < 1e-9:
                break
            step = (min_gap + 0.08 - g2) / 1.0
            moved = affinity.translate(moved, *(v / nv * step))
        if (moved.distance(other) >= min_gap + 0.04 and clip.contains(moved)
                and not (has_prot and moved.distance(prot_geom) < min_gap)
                and moved.centroid.distance(a.centroid) <= min_gap):
            areas[i] = moved
            n_moved += 1
        elif cut_ok:
            areas[i] = cut.simplify(0.02)
            n_shrunk += 1
        else:
            areas[i] = None
            n_drop += 1

    # 3) webs over the remaining slivers (detected on the tip footprint, see below)
    r = min_gap / 2 + dt
    parts = [l.buffer(tip / 2, quad_segs=6) for l, pr in zip(lines, prot) if not pr]
    parts += [areas[k].buffer(-dt) if dt > 0 else areas[k] for k in range(len(areas)) if fused[k]]
    if wall_ok:
        parts.append(wall.buffer(-dt) if dt > 0 else wall)
    fills = []
    if parts:
        U = unary_union(parts)
        keep_out = unary_union(([prot_geom.buffer(0.3)] if has_prot else []) +
                               [areas[k].buffer(min_gap) for k in range(len(areas))
                                if areas[k] is not None and not fused[k] and not prot_a[k]])
        base_p = n_pockets(U)
        base_parts = [f for f, pr in zip(feet, prot) if not pr] + \
            [a for a in areas if a is not None] + ([wall] if wall_ok else [])
        for g in web_pieces(U, r):
            if not keep_out.is_empty and g.intersects(keep_out):
                continue          # never fill towards the face / an unfused tick
            if n_pockets(U.union(g)) > base_p:
                continue          # would close a small clay pocket
            # keep the web itself min_gap clear of ridges it does not join (no new sliver)
            gb = g.buffer(0.03)
            far = [f for f in base_parts if not f.intersects(gb)]
            if far:
                g = g.difference(unary_union(far).buffer(min_gap + 0.05, quad_segs=8))
                g = max(M.polys(g), key=lambda q: q.area) if not g.is_empty else None
                if g is None or g.area < 0.01:
                    continue
            fills.append(g)

    # 4) a free fur end still stopping 0 < gap < min_gap short of something (its web was refused,
    #    e.g. it would close a small pocket): trim it back along the polyline, max 1/3 of its length
    for i, l in enumerate(lines):
        if prot[i] or closed[i]:
            continue
        changed = False
        for at_start in (True, False):
            L = l.length
            e = Point(l.coords[0] if at_start else l.coords[-1])
            own = feet[i].buffer(0.02)
            others = [feet[j] for j in range(len(lines)) if j != i] + [f for f in fills if not f.intersects(own)]
            others += [a for a in areas if a is not None]
            if wall_ok:
                others.append(wall)
            o = unary_union(others)
            gap = o.distance(e) - h
            if not (1e-3 < gap < min_gap):
                continue
            t, ok = 0.0, False
            while t < L / 3:
                t += 0.1
                if o.distance(l.interpolate(t if at_start else L - t)) - h >= min_gap + 0.05:
                    ok = True
                    break
            if ok:
                l = substring(l, t, L) if at_start else substring(l, 0, L - t)
                n_trim += 1
                changed = True
        if changed:
            lines[i] = l
            feet[i] = l.buffer(h, quad_segs=6)
    return dict(lines=lines, fills=fills, n_trim=n_trim, prot=prot, areas=areas, n_fused=n_fused,
                n_shrunk=n_shrunk, n_moved=n_moved, n_gap_dropped=n_drop, prot_areas=prot_a, prot_geom=prot_geom)


def _thin_check(geom, min_w, label, warns):
    if geom.is_empty:
        return
    opened = geom.buffer(-min_w / 2 + 0.01).buffer(min_w / 2 - 0.01)
    lost = geom.difference(opened).area
    if lost > 0.02 * geom.area + 0.5:
        warns.append(f"{label}: ~{lost:.1f} mm² of features thinner than {min_w} mm "
                     f"(may not print with a 0.4 mm nozzle)")


def _boost_info(info, p, ln, ar, lines, areas, _closed, fills, thin_ids, n_specks, P, pump, wall, to_px, out):
    """preview extras for the size-simplify option: which features get deeper (thin_px) and where
    clay gaps stay narrower than min_gap_view (gap_px, red), all in picture pixels."""
    tip_t = max(p.ridge_tip, p.min_line_width)
    base_t = max(p.ridge_base, tip_t + (p.ridge_base - p.ridge_tip))
    parts, thin_px = [], []
    for (sp, s), l in zip(ln, lines):
        t = id(s) in thin_ids
        parts.append(l.buffer((base_t if t else p.ridge_base) / 2, quad_segs=6))
        if t:
            thin_px.append(to_px(np.asarray(l.coords)).tolist())
    for (sp, s), a in zip(ar, areas):
        if a is None:
            continue
        parts.append(a)
        if id(s) in thin_ids:
            thin_px.append(to_px(np.asarray(a.exterior.coords)).tolist())
    parts += list(fills)
    if pump:
        parts += [g.exterior.buffer(p.ridge_base / 2) for g in M.polys(P)]
    elif wall is not None:
        parts.append(wall)
    foot = unary_union(parts) if parts else None
    zones = narrow_zones(foot, P, p.min_gap_view)
    info.update(thin_px=thin_px, gap_px=[to_px(np.asarray(z.exterior.coords)).tolist() for z in zones],
                n_thin=len(thin_px), n_narrow=len(zones), specks_removed=n_specks,
                min_gap_mm=p.min_gap_view)


def preview_fixes(shapes_px, params: Params | dict | None = None):
    """Cheap 2-D only version of generate()'s dot dropping + gap fixing, for the line preview.
    Returns (kept_px_shapes incl. 'gap-fill' webs, dropped_px_point_lists, info dict)."""
    if isinstance(params, dict):
        params = Params.from_dict(params)
    p = (params or Params()).resolved()
    cut = [s for s in shapes_px if s.kind == "cut"]
    if not cut:
        raise ValueError("no closed outline found for the cutting wall")
    outline_px = unary_union([Polygon(s.pts).buffer(0) for s in cut])
    minx, miny, maxx, maxy = outline_px.bounds
    k = p.size / (maxx - minx)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    sx = -k if p.mirror else k

    def to_px(a):
        a = np.asarray(a, float)
        return np.column_stack([a[:, 0] / sx + cx, -a[:, 1] / k + cy])
    mm, mm_k = _to_mm(shapes_px, p)
    pump = p.mode == "pump"
    P = unary_union([Polygon(s.pts).buffer(0) for s in mm if s.kind == "cut"]).simplify(p.resolution)
    P = unary_union([Polygon(g.exterior) for g in M.polys(P)])
    if pump:
        inner_face = P.buffer(-p.ridge_base / 2, join_style=1)
        clip = P.buffer(p.ridge_base / 2 + 0.05, join_style=1)
        wall = None
    else:
        inner_face = P.buffer(-p.wall_tip / 2, join_style=1)
        clip = P.buffer(-p.wall_tip / 2 + 0.3, join_style=1)
        wall = P.buffer(p.wall_base, join_style=1).difference(inner_face)
    dropped, emb = [], []
    for s_px, s in zip(shapes_px, mm):
        if s.kind != "emboss":
            continue
        if s.filled and 2 * math.sqrt(max(Polygon(s.pts).buffer(0).area, 0) / math.pi) < MIN_WALL:
            dropped.append(s_px)
            continue
        emb.append((s_px, s))
    thin_ids, n_specks = set(), 0
    if p.detail_boost:
        kept_mm, specks, thin_ids = size_simplify([s for _, s in emb], p, mm_k)
        keep_ids = {id(s) for s in kept_mm}
        dropped += [sp for sp, s in emb if id(s) not in keep_ids]
        n_specks = len(specks)
        emb = [(sp, s) for sp, s in emb if id(s) in keep_ids]
    ln = [(sp, s) for sp, s in emb if not s.filled]
    ar = [(sp, s) for sp, s in emb if s.filled]
    lines = [LineString(np.vstack([s.pts, s.pts[:1]]) if s.closed else s.pts) for _, s in ln]
    closed = [s.closed for _, s in ln]
    if pump:  # the outline is a ridge too
        lines += [LineString(np.asarray(g.exterior.coords)) for g in M.polys(P)]
        closed += [True] * len(M.polys(P))
    areas = [Polygon(s.pts).buffer(0).intersection(clip) for _, s in ar]
    info = dict(bridged_gaps=0, trimmed_ends=0, fused_ticks=0, shrunk_ticks=0, moved_ticks=0,
                mm_per_px=round(mm_k, 5))
    if not p.fix_gaps:
        out = [s for s in shapes_px if s.kind == "cut"] + [sp for sp, _ in emb]
        if p.detail_boost:
            _boost_info(info, p, ln, ar, lines, areas, [s.closed for _, s in ln], [], thin_ids, n_specks,
                        P, pump, wall, to_px, out)
        return out, [s.pts for s in dropped], info
    fx = _fix_gaps(lines, closed, areas, wall, p.ridge_base, clip, tip=p.ridge_tip)
    out = [s for s in shapes_px if s.kind == "cut"]
    for (sp, s), l0, l1 in zip(ln, lines, fx["lines"]):
        out.append(sp if l1 is l0 else Shape(pts=to_px(np.asarray(l1.coords)), closed=False, kind="emboss",
                                             source=sp.source, meta=sp.meta))
    for (sp, s), a1 in zip(ar, fx["areas"]):
        if a1 is None:
            dropped.append(sp)
        else:
            out.append(Shape(pts=to_px(np.asarray(a1.exterior.coords)[:-1]), closed=True, kind="emboss",
                             filled=True, source=sp.source, meta=sp.meta))
    for g in fx["fills"]:
        out.append(Shape(pts=to_px(np.asarray(g.exterior.coords)[:-1]), closed=True, kind="emboss",
                         filled=True, source="gap-fill"))
    info.update(bridged_gaps=len(fx["fills"]), trimmed_ends=fx["n_trim"], fused_ticks=fx["n_fused"],
                shrunk_ticks=fx["n_shrunk"], moved_ticks=fx["n_moved"])
    if p.detail_boost:
        n_ln = len(ln)
        _boost_info(info, p, ln, ar, fx["lines"][:n_ln], fx["areas"], None, fx["fills"], thin_ids, n_specks,
                    P, pump, wall, to_px, out)
    return out, [np.asarray(s.pts) for s in dropped], info


# ----------------------------------------------------------------- v1.5 simplify for stamp size
def feature_width_mm(s, k):
    """Physical width (mm) of an emboss feature: drawn stroke width for lines (image input),
    twice the largest inscribed radius for filled pegs. None when unknown (SVG lines)."""
    if s.filled:
        g = Polygon(s.pts).buffer(0)
        if g.is_empty:
            return 0.0
        lo, hi = 0.0, math.sqrt(g.area)          # bisection on erosion = inscribed circle
        for _ in range(18):
            mid = (lo + hi) / 2
            if g.buffer(-mid).is_empty:
                hi = mid
            else:
                lo = mid
        return 2 * lo
    w = s.meta.get("width_px") if s.meta else None
    return None if w is None else float(w) * k


def size_simplify(shapes_mm, p, k):
    """-> (kept_shapes, specks, thin_ids). Specks: pegs smaller than min_speck_area and short
    isolated crumbs (length x width < min_speck_area). Thin: emboss features narrower than
    thin_width (SVG lines without width info count as thin: every ridge is only ~1.2 mm)."""
    kept, specks, thin = [], [], set()
    for s in shapes_mm:
        if s.kind != "emboss" or s.source in ("pump-outline", "gap-fill"):
            kept.append(s)
            continue
        w = feature_width_mm(s, k)
        if s.filled:
            area = Polygon(s.pts).buffer(0).area
        else:
            ln = LineString(np.vstack([s.pts, s.pts[:1]]) if s.closed else s.pts).length
            area = ln * (w if w else p.ridge_base)
        if area < p.min_speck_area:
            specks.append(s)
            continue
        if w is None or w < p.thin_width:
            thin.add(id(s))
        kept.append(s)
    return kept, specks, thin


def boost_levels(p, z_base, Ze):
    """Top z of boosted thin features: extra_depth above Ze, but the total press depth stays at
    least 1 mm short of the clay thickness so the clay never gets cut through."""
    depth0 = p.emboss_depth
    depth = min(depth0 + max(0.0, p.extra_depth), max(depth0, p.clay_thickness - 1.0))
    return Ze + (depth - depth0), depth


def narrow_zones(foot, region, min_gap):
    """Clay areas narrower than min_gap between ridges (closing minus the ridges), inside region."""
    if foot is None or foot.is_empty or min_gap <= 0:
        return []
    r = min_gap / 2
    closed = foot.buffer(r, quad_segs=6).buffer(-r, quad_segs=6)
    z = closed.difference(foot.buffer(0.02)).intersection(region)
    return [g for g in M.polys(z) if g.area > 0.03]


# ----------------------------------------------------------------- main
def generate(source, params: Params | dict | None = None, shapes=None) -> Result:
    """See _generate. With detail_boost, two ridge profiles meet; in rare spots a slab edge can
    coincide exactly and leave a non-manifold edge, so retry with a different layer offset."""
    if isinstance(params, dict):
        params = Params.from_dict(params)
    params = params or Params()
    if not params.detail_boost:
        return _generate(source, params, shapes)
    import copy as _copy
    res = None
    for eps in (params.boost_eps, 0.023, 0.037, 0.051):
        q = Params(**{**asdict(params), "boost_eps": eps})
        res = _generate(source, q, _copy.deepcopy(shapes) if shapes is not None else None)
        if res.report.get("watertight"):
            break
    return res


def _generate(source, params: Params | dict | None = None, shapes=None) -> Result:
    if isinstance(params, dict):
        params = Params.from_dict(params)
    p = (params or Params()).resolved()
    warns = []
    if shapes is None:
        shapes, kind = load_shapes(source, p)
    else:
        kind = "shapes"
    shapes, scale = _to_mm(shapes, p)

    stamp = p.mode in ("stamp", "pump")
    pump = p.mode == "pump"
    H = p.cut_height
    z_base = p.plate_thickness if stamp else 0.0           # floor the walls/ridges grow from
    emboss_recess = p.clay_thickness - p.emboss_depth
    Ze = p.emboss_height if p.emboss_height is not None else H - emboss_recess
    Zs = H - p.support_recess

    # ---- sanity checks
    for name in ("wall_base", "wall_tip", "ridge_base", "ridge_tip", "support_width"):
        v = getattr(p, name)
        if v < MIN_WALL:
            warns.append(f"--{name.replace('_', '-')} {v} mm < {MIN_WALL} mm (2 perimeters)")
    if p.emboss_depth >= p.clay_thickness:
        warns.append("emboss depth >= clay thickness: ridges would cut through the clay")
    if Ze > H:
        warns.append("emboss ridges are taller than the cutting edge")
    if not pump and p.emboss_height is not None and abs((H - Ze) - emboss_recess) > 1e-6:
        warns.append(f"emboss tip recess {H - Ze:.2f} mm differs from clay-emboss_depth = {emboss_recess:.2f} mm")
    if not stamp and p.support_recess < p.clay_thickness + 2.0:
        warns.append(f"support tops only {p.support_recess} mm below the edge (< clay {p.clay_thickness} + 2 mm): may touch clay")
    if not stamp and Zs <= p.flange_thickness:
        warns.append(f"support top z={Zs:.1f} is not above the flange ({p.flange_thickness}); raise --cut-height")
    if p.mode == "stamp" and H - p.plate_thickness < p.clay_thickness:
        warns.append("stamp wall above plate is lower than the clay thickness: the plate will squash the clay")
    if p.mode == "cutter" and H - p.flange_thickness < p.clay_thickness + 1.0:
        warns.append(f"cut wall only {H - p.flange_thickness:.1f} mm above the flange (< clay + 1 mm): may not cut through")
    if Ze <= z_base:
        raise ValueError("emboss top is below the floor: increase --cut-height or reduce --clay-thickness")

    cut_shapes = [s for s in shapes if s.kind == "cut"]
    P = unary_union([Polygon(s.pts).buffer(0) for s in cut_shapes]).simplify(p.resolution)
    if P.geom_type == "MultiPolygon":
        warns.append(f"{len(P.geoms)} separate cut outlines – each gets its own wall")
    # drop holes of the outline (only the outer edge is a cutting wall)
    P = unary_union([Polygon(g.exterior) for g in M.polys(P)])

    if pump:
        # outline becomes a rounded ridge like every other line; no cutting wall
        shapes = shapes + [Shape(pts=np.asarray(g.exterior.coords)[:-1], closed=True, kind="emboss",
                                 source="pump-outline") for g in M.polys(P)]
        inner_face = P.buffer(-p.ridge_base / 2, join_style=1)
        clip = P.buffer(p.ridge_base / 2 + 0.05, join_style=1)
        solids = []
        wall_foot = P.exterior.buffer(p.ridge_base / 2)
    else:
        inner_face = P.buffer(-p.wall_tip / 2, join_style=1)        # vertical inner face
        clip = P.buffer(-p.wall_tip / 2 + 0.3, join_style=1)        # ridges fuse 0.3 mm into wall
        solids = []

        # ---- cutting wall: inner face vertical, outer face tapers wall_base -> wall_tip
        z_w0 = (p.plate_thickness if stamp else p.flange_thickness)
        solids.append(M.prism(P.buffer(-p.wall_tip / 2 + p.wall_base, join_style=1).difference(inner_face), 0, z_w0 + 0.01))
        for za, zb, w in _profile(p.wall_base, p.wall_tip, 0, z_w0, H, p.step):
            ring = P.buffer(-p.wall_tip / 2 + w, join_style=1).difference(inner_face)
            solids.append(M.prism(ring.simplify(p.resolution), za, zb))
        wall_foot = P.buffer(-p.wall_tip / 2 + p.wall_base, join_style=1).difference(inner_face)
        _thin_check(P.buffer(p.wall_tip / 2).difference(inner_face), MIN_WALL - 0.05, "cut wall tip", warns)

    # ---- flange / back plate
    if pump:
        outer_flange = P.buffer(p.ridge_base / 2 + p.flange_width, join_style=1)
    else:
        outer_flange = P.buffer(-p.wall_tip / 2 + p.wall_base + p.flange_width, join_style=1)
    if stamp or p.backplate == "full":
        base = outer_flange
    else:
        base = outer_flange.difference(inner_face)
    tb = p.plate_thickness if stamp else p.flange_thickness
    solids.append(M.prism(base, 0, tb))
    if p.flange_fillet > 0 and not pump:
        n = max(1, int(round(p.flange_fillet / 0.25)))
        for i in range(n):
            w = p.flange_fillet * (1 - (i + 0.5) / n)
            ring = P.buffer(-p.wall_tip / 2 + p.wall_base + w, join_style=1).difference(inner_face)
            solids.append(M.prism(ring, tb + i * p.flange_fillet / n, tb + (i + 1) * p.flange_fillet / n))

    # ---- emboss ridges
    dropped = []
    keep = []
    for s in shapes:
        if s.kind == "emboss" and s.filled:
            eq = 2 * math.sqrt(max(Polygon(s.pts).buffer(0).area, 0) / math.pi)
            if eq < MIN_WALL:
                dropped.append(s)
                continue
        keep.append(s)
    shapes = keep
    thin_ids, n_specks = set(), 0
    if p.detail_boost:
        shapes, specks, thin_ids = size_simplify(shapes, p, scale)
        n_specks = len(specks)
        if specks:
            warns.append(f"simplify: removed {n_specks} speck(s) smaller than {p.min_speck_area} mm²")
    emb = [s for s in shapes if s.kind == "emboss"]
    sup = [s for s in shapes if s.kind == "support"]
    lines, areas, outside = [], [], 0
    for s in emb:
        if s.filled:
            g = Polygon(s.pts).buffer(0)
            areas.append(g)
        else:
            g = LineString(np.vstack([s.pts, s.pts[:1]]) if s.closed else s.pts)
            lines.append(g)
        if not g.intersects(clip):
            outside += 1
    if outside:
        warns.append(f"{outside} emboss path(s) lie completely outside the outline and were dropped")
    # ---- close / open up clay gaps < MIN_GAP (never touching the face)
    wall_ring = None if pump else P.buffer(p.wall_base, join_style=1).difference(inner_face)
    line_shapes = [s for s in emb if not s.filled]
    area_shapes = [s for s in emb if s.filled]
    area_thin = [id(s) in thin_ids for s in area_shapes]
    bridges, n_trimmed, n_fused, n_shrunk, n_gap_dropped, n_moved = [], 0, 0, 0, 0, 0
    _prot = [False] * len(lines)
    face_geom = None
    if p.fix_gaps and (lines or areas):
        old_lines = lines
        fx = _fix_gaps(lines, [s.closed for s in line_shapes], [a.intersection(clip) for a in areas],
                       wall_ring, p.ridge_base, clip, tip=p.ridge_tip)
        lines, bridges, n_trimmed, _prot = fx["lines"], fx["fills"], fx["n_trim"], fx["prot"]
        n_fused, n_shrunk, n_gap_dropped = fx["n_fused"], fx["n_shrunk"], fx["n_gap_dropped"]
        n_moved = fx["n_moved"]
        face_geom = fx["prot_geom"]
        repl = {id(s): Shape(pts=np.asarray(l.coords), closed=False, kind=s.kind, filled=s.filled,
                             source=s.source, area=s.area, meta=s.meta)
                for s, l, o in zip(line_shapes, lines, old_lines) if l is not o}
        new_areas, new_thin = [], []
        for s, a0, a1, th in zip(area_shapes, areas, fx["areas"], area_thin):
            if a1 is None:
                repl[id(s)] = None
                dropped.append(s)
            else:
                new_areas.append(a1)
                new_thin.append(th)
                if not a1.equals(a0.intersection(clip)):
                    repl[id(s)] = Shape(pts=np.asarray(a1.exterior.coords)[:-1], closed=True, kind=s.kind,
                                        filled=True, source=s.source, area=a1.area, meta=s.meta)
        areas, area_thin = new_areas, new_thin
        shapes = [repl.get(id(s), s) for s in shapes]
        shapes = [s for s in shapes if s is not None]
        if n_trimmed:
            warns.append(f"trimmed {n_trimmed} line end(s) back to keep a {MIN_GAP} mm gap (round ends kept)")
        if n_shrunk:
            warns.append(f"cut back {n_shrunk} tick(s) on the side facing another line to keep a {MIN_GAP} mm gap")
        if n_moved:
            warns.append(f"moved {n_moved} tick(s) slightly away from the line next to them to keep a {MIN_GAP} mm gap")
    if dropped:
        warns.append(f"dropped {len(dropped)} dot(s) smaller than {MIN_WALL} mm (too small to print)"
                     + (f" incl. {n_gap_dropped} tick(s) too close to another line" if n_gap_dropped else ""))
    n_pegs = len(areas)
    area_u = unary_union(areas).intersection(clip) if areas else None
    fill_u = unary_union(bridges) if bridges else None
    if bridges:
        shapes = shapes + [Shape(pts=np.asarray(b.exterior.coords)[:-1], closed=True, kind="emboss", filled=True,
                                 source="gap-fill", area=b.area) for b in bridges]
        warns.append(f"bridged {len(bridges)} narrow gap(s) < {MIN_GAP} mm where line ends almost touched"
                     + (f" (incl. {n_fused} tick(s) fused on)" if n_fused else ""))
    line_u = unary_union(lines) if lines else None
    foot = []
    base_foot = unary_union(([line_u.buffer(p.ridge_base / 2, quad_segs=6)] if line_u is not None else [])
                            + ([area_u] if area_u is not None else [])) if fill_u is not None else None
    # v1.5: thin features are built only by their own (taller) profile below; the normal layers
    # leave them out (but still use them to shape the gap webs) so no slab is built twice
    split = p.detail_boost and bool(thin_ids)
    if split:
        nl = [l for s, l in zip(line_shapes, lines) if id(s) not in thin_ids]
        na = [a for a, th in zip(areas, area_thin) if not th]
        line_n = unary_union(nl) if nl else None
        area_n = unary_union(na).intersection(clip) if na else None
    for za, zb, w in _profile(p.ridge_base, p.ridge_tip, p.ridge_round, z_base, Ze, p.step):
        parts = []
        if line_u is not None:
            parts.append(line_u.buffer(w / 2, quad_segs=6))
        if area_u is not None:
            shrink = (p.ridge_base - w) / 2
            parts.append(area_u.buffer(-shrink) if shrink > 0 else area_u)
        g = unary_union(parts)
        g_out = g
        if split:
            shrink = (p.ridge_base - w) / 2
            g_out = unary_union(([line_n.buffer(w / 2, quad_segs=6)] if line_n is not None else [])
                                + ([area_n.buffer(-shrink) if shrink > 0 else area_n] if area_n is not None else []))
        if fill_u is not None:
            # same web at every height: re-close this layer's (narrower) ridges, limited to the gap zone
            rw = MIN_GAP / 2 + max(0.0, (p.ridge_base - w) / 2)
            zone = fill_u.buffer(max(0.0, (p.ridge_base - w) / 2) + 0.02).intersection(fill_u.union(base_foot))
            gw = g.union(wall_ring) if wall_ring is not None else g   # cut mode: close onto the wall too
            web = gw.buffer(rw, quad_segs=8).buffer(-rw, quad_segs=8).intersection(zone)
            web = [q for q in M.polys(web) if q.area > 0.02]           # drop hairline slivers
            g = unary_union([g_out] + [q.buffer(0.005, join_style=2) for q in web])
            g = unary_union([Polygon(q.exterior, [h for h in q.interiors if Polygon(h).area > 0.02])
                             for q in M.polys(g) if q.area > 0.02])
        elif split:
            g = g_out
        g = g.intersection(clip).simplify(p.resolution)
        if not foot:
            foot = g
        if not g.is_empty:
            solids.append(M.prism(g, za, zb))
    boost_rep = None
    if p.detail_boost:
        clip_i = clip
        t_lines = [l for s, l in zip(line_shapes, lines) if id(s) in thin_ids]
        t_areas = [a for a, th in zip(areas, area_thin) if th]
        if t_lines or t_areas:
            Zt, depth_t = boost_levels(p, z_base, Ze)
            tip_t = max(p.ridge_tip, p.min_line_width)
            base_t = max(p.ridge_base, tip_t + (p.ridge_base - p.ridge_tip))
            tl_u = unary_union(t_lines) if t_lines else None
            # pegs: grow small ones so their tip is still >= min_line_width
            ta = []
            for a in t_areas:
                w0 = feature_width_mm(Shape(pts=np.asarray(a.exterior.coords)[:-1], closed=True, kind="emboss", filled=True), 1.0)
                grow = max(0.0, (base_t - w0) / 2)
                ta.append(a.buffer(grow, quad_segs=6) if grow > 0 else a)
            ta_u = unary_union(ta).intersection(clip) if ta else None
            first = None
            # layer boundaries offset 0.011 mm from the normal ridge layers so no two slabs share an
            # edge at the same height (that would make a non-manifold 4-face edge after the union)
            eps = p.boost_eps
            for za, zb, w in _profile(base_t, tip_t, p.ridge_round, z_base, Zt - eps, p.step):
                za = za + eps if za > z_base + 1e-9 else za
                zb = zb + eps
                parts = []
                if tl_u is not None:
                    parts.append(tl_u.buffer(w / 2, quad_segs=6))
                if ta_u is not None:
                    sh_ = (base_t - w) / 2
                    parts.append(ta_u.buffer(-sh_) if sh_ > 0 else ta_u)
                g = unary_union(parts).intersection(clip_i).simplify(p.resolution)
                g = unary_union([q.buffer(eps * 0.4, join_style=2) for q in M.polys(g) if q.area > 0.02])  # no slivers, overlap not touch
                if g.is_empty:
                    continue
                if first is None:
                    first = g
                solids.append(M.prism(g, za, zb))
            if first is not None:
                foot = first if not foot else unary_union([foot, first])
            boost_rep = dict(n_thin_lines=len(t_lines), n_thin_pegs=len(t_areas), thin_width_mm=p.thin_width,
                             relief_mm=round(p.emboss_depth, 3), thin_relief_mm=round(depth_t, 3),
                             thin_tip_mm=round(tip_t, 3), thin_base_mm=round(base_t, 3), specks_removed=n_specks)
            warns.append(f"simplify: {len(t_lines) + len(t_areas)} thin detail(s) < {p.thin_width} mm pressed "
                         f"{depth_t:.2f} mm deep instead of {p.emboss_depth:.2f} mm, at least {tip_t:.2f} mm wide")
    narrow_gaps, narrow_min, narrow_prot = 0, None, 0
    narrow_locs = []
    if foot:
        _thin_check(foot, MIN_WALL - 0.05, "emboss ridges", warns)
        narrow_gaps, narrow_min, narrow_prot = _gap_check(foot, wall_ring, protected=face_geom, locs=narrow_locs)
        if narrow_gaps:
            warns.append(f"narrow gaps: {narrow_gaps} place(s) where ridges are closer than {MIN_GAP} mm "
                         f"(narrowest {narrow_min:.2f} mm); clay may stick there"
                         + (f" ({narrow_prot} next to the eyes / face, left as drawn)" if narrow_prot else ""))

    # ---- supports (explicit + automatic)
    sup_geoms = []
    for s in sup:
        g = LineString(np.vstack([s.pts, s.pts[:1]]) if s.closed else s.pts)
        sup_geoms.append(g.buffer(p.support_width / 2).intersection(clip))
    auto_spokes = 0
    if not stamp and p.backplate == "open" and p.auto_support and foot:
        connected = unary_union([wall_foot] + sup_geoms)
        islands = [g for g in M.polys(foot) if not g.buffer(0.05).intersects(connected)]
        # merge islands that touch each other
        islands = M.polys(unary_union([g.buffer(0.01) for g in islands]))
        while islands:
            # pick the island closest to the connected structure
            islands.sort(key=lambda g: g.distance(connected))
            isl = islands.pop(0)
            a, b = nearest_points(isl, connected)
            spokes = [LineString([a, b])]
            # second spoke on the opposite side for larger islands
            c = isl.centroid
            if isl.length > 15:
                v = np.array([c.x - a.x, c.y - a.y])
                if np.linalg.norm(v) > 1e-6:
                    v = v / np.linalg.norm(v)
                    far = LineString([(c.x, c.y), (c.x + v[0] * 1e3, c.y + v[1] * 1e3)])
                    hit = far.intersection(P.exterior)
                    if not hit.is_empty:
                        hp = nearest_points(Point(c.x, c.y), hit)[1]
                        start = nearest_points(isl.exterior, hp)[0]
                        spokes.append(LineString([start, hp]))
            for sp in spokes:
                ext = affinity.scale(sp, 1.0 + 1.0 / max(sp.length, 0.5), 1.0 + 1.0 / max(sp.length, 0.5))
                g = ext.buffer(p.support_width / 2).intersection(clip)
                sup_geoms.append(g)
                auto_spokes += 1
            connected = unary_union([connected, isl] + sup_geoms)
    elif not stamp and p.backplate == "none" and foot:
        connected = wall_foot
        n_isl = sum(1 for g in M.polys(foot) if not g.buffer(0.05).intersects(connected))
        if n_isl:
            warns.append(f"backplate=none: {n_isl} emboss island(s) are not attached to anything (separate loose parts)")
    for g in sup_geoms:
        solids.append(M.prism(g, z_base, min(Zs, Ze)))

    solid = M.union(solids)
    extra_rep = {}
    handle = None
    if stamp or p.backplate == "full":
        from .stampext import apply_stamp_extras
        if not stamp:
            p_h = Params(**{**asdict(p), "handle": "off", "plate_thickness": tb})
        else:
            p_h = p
        solid, handle = apply_stamp_extras(solid, p_h, inner_face, foot if foot else None, warns, extra_rep)

    # ---- optional crop (test piece)
    if p.crop_sector:
        cdeg, span = p.crop_sector
        c = P.centroid
        R = 2 * max(P.bounds[2] - P.bounds[0], P.bounds[3] - P.bounds[1])
        angs = np.radians(np.linspace(cdeg - span / 2, cdeg + span / 2, 64))
        wedge = Polygon([(c.x, c.y)] + [(c.x + R * math.cos(t), c.y + R * math.sin(t)) for t in angs])
        # keep the wedge, but only up to one flange width outside the outline part inside it
        region = wedge.intersection(P.intersection(wedge).buffer(p.wall_base + p.flange_width + 0.3))
        solid = solid ^ M.prism(region, -1, H + 10)

    tm = M.to_trimesh(solid)
    # keep only pieces that are not tiny crumbs (crop can leave slivers)
    bodies = tm.split(only_watertight=False)
    if len(bodies) > 1:
        big = [b for b in bodies if abs(b.volume) > 2.0]
        # zero-volume shells are boolean-union artefacts, not printable pieces: drop silently
        n_frag = sum(1 for b in bodies if 1e-3 < abs(b.volume) <= 2.0)
        if n_frag:
            warns.append(f"removed {n_frag} tiny fragment(s) < 2 mm³")
        import trimesh
        tm = trimesh.util.concatenate(big)
        if len(big) > 1:
            warns.append(f"mesh has {len(big)} separate bodies")

    ext = tm.bounds[1] - tm.bounds[0]
    if any(e > b for e, b in zip(ext, A1_BED)):
        warns.append("model is larger than the Bambu A1 bed (256×256×256 mm)")
    rep = {
        "input": kind,
        "mode": p.mode,
        "watertight": bool(tm.is_watertight),
        "winding_consistent": bool(tm.is_winding_consistent),
        "volume_mm3": round(float(tm.volume), 1),
        "pla_grams_solid": round(float(tm.volume) / 1000 * PLA_DENSITY, 1),
        "bbox_mm": [round(float(e), 2) for e in ext],
        "triangles": int(len(tm.faces)),
        "z_levels_mm": {
            "flange_or_plate_top": tb,
            "support_top": round(min(Zs, Ze), 2) if sup_geoms else None,
            "emboss_top": round(Ze, 2),
            "cutting_edge": round(H, 2),
            "emboss_recess_from_edge": round(H - Ze, 2),
        },
        "n_emboss_paths": len(emb),
        "n_pegs": n_pegs,
        "dropped_dots": len(dropped),
        "narrow_gaps": narrow_gaps,
        "narrow_gaps_at_dots": narrow_prot,
        "bridged_gaps": len(bridges),
        "trimmed_ends": n_trimmed,
        "fused_ticks": n_fused,
        "shrunk_ticks": n_shrunk,
        "moved_ticks": n_moved,
        "narrow_gap_min_mm": round(narrow_min, 2) if narrow_min is not None else None,
        "narrow_gap_points_mm": narrow_locs,
        "n_support_paths": len(sup),
        "auto_spokes": auto_spokes,
        "scale_mm_per_unit": round(scale, 5),
        "params": asdict(p),
    }
    if boost_rep is not None:
        rep["detail_boost"] = boost_rep
    rep.update(extra_rep)
    return Result(mesh=tm, report=rep, warnings=warns, shapes=shapes, outline=P, handle=handle, dropped=dropped)


def make_guides(clay_thickness=3.5, length=150.0, width=10.0, gap=10.0):
    """Pair of clay rolling guide bars (height = clay thickness), side by side for printing."""
    import manifold3d as m3d
    bars = []
    for i in range(2):
        b = m3d.Manifold.cube((width, length, clay_thickness)).translate((i * (width + gap), 0, 0))
        bars.append(b)
    tm = M.to_trimesh(M.union(bars))
    tm.apply_translation(-tm.bounds.mean(axis=0) * [1, 1, 0])
    return tm
