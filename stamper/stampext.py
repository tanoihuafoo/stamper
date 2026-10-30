"""Stamp-mode extras: vent holes through the back plate and a press-fit handle."""
from __future__ import annotations

import math

import manifold3d as m3d
import numpy as np
from shapely.geometry import Point
from shapely.ops import polylabel, unary_union

from . import mesh as M


def place_socket(inner_face, socket_r, min_wall=1.5):
    """Centre of the handle socket: pole of inaccessibility of the inner area."""
    region = max(M.polys(inner_face), key=lambda g: g.area)
    c = polylabel(region, tolerance=0.05)
    if region.exterior.distance(c) < socket_r + min_wall:
        return None
    return c


def place_vents(allowed, n, r, keepout=None):
    """Farthest-point sampling of up to n vent centres inside `allowed` (already shrunk)."""
    if allowed is None or allowed.is_empty or n <= 0:
        return []
    minx, miny, maxx, maxy = allowed.bounds
    stepxy = max(0.25, min(maxx - minx, maxy - miny) / 120)
    xs = np.arange(minx, maxx + stepxy, stepxy)
    ys = np.arange(miny, maxy + stepxy, stepxy)
    import shapely
    gx, gy = np.meshgrid(xs, ys)
    pts = shapely.points(gx.ravel(), gy.ravel())
    inside = shapely.contains(allowed, pts)
    cand = np.column_stack([gx.ravel()[inside], gy.ravel()[inside]])
    if len(cand) == 0:
        return []
    # start with the candidate most "open" (furthest from the region edge)
    edge = allowed.boundary
    dedge = shapely.distance(edge, shapely.points(cand[:, 0], cand[:, 1]))
    chosen = [cand[int(np.argmax(dedge))]]
    while len(chosen) < n:
        d = np.min(np.linalg.norm(cand[:, None, :] - np.asarray(chosen)[None, :, :], axis=2), axis=1)
        score = d + 0.25 * dedge          # spread apart, mildly prefer open spots
        i = int(np.argmax(score))
        if d[i] < 4 * r:                  # no more well-separated spot
            break
        chosen.append(cand[i])
    return [tuple(map(float, c)) for c in chosen]


def handle_mesh(contact_dia=14.0, grip_dia=18.0, shaft_dia=10.0, height=16.0,
                peg_dia=6.0, peg_len=2.6, segs=96):
    """Revolved handle printed standing on its flat grip end (z=0).
    Bottom: flat mushroom cap (grip). Top: flat contact disc + press-fit peg."""
    rg, rs, rc, rp = grip_dia / 2, shaft_dia / 2, contact_dia / 2, peg_dia / 2
    cap = max(3.0, height * 0.2)
    fl = rc - rs                        # 45° flare to contact disc
    disc = 1.6
    z_flare0 = height - disc - fl
    prof = [(0, 0), (rg - 0.6, 0), (rg, 0.6)]          # small 45° chamfer at bed (no elephant foot)
    # rounded top edge of cap, radius 1.5
    rr = 1.5
    for t in np.linspace(0, math.pi / 2, 7):
        prof.append((rg - rr + rr * math.cos(t), cap - rr + rr * math.sin(t)))
    # cap underside slopes in to the shaft (shrinks upward -> no overhang)
    neck_z = cap + (rg - rs) * 0.8
    prof.append((rs, neck_z))
    prof.append((rs, max(neck_z, z_flare0)))
    prof.append((rc, max(neck_z, z_flare0) + fl))      # 45° flare out (overhang = 45°)
    prof.append((rc, height))
    prof.append((rp, height))
    prof.append((rp, height + peg_len - 0.4))
    prof.append((rp - 0.4, height + peg_len))          # chamfered peg tip
    prof.append((0, height + peg_len))
    cs = m3d.CrossSection([np.asarray(prof, float)], m3d.FillRule.Positive)
    man = m3d.Manifold.revolve(cs, segs)
    return M.to_trimesh(man)


def apply_stamp_extras(solid, p, inner_face, foot, warns, rep):
    """Cut socket + vents into the stamp solid; return (solid, handle_mesh_or_None)."""
    vent_r = p.vent_dia / 2
    size = max(inner_face.bounds[2] - inner_face.bounds[0], inner_face.bounds[3] - inner_face.bounds[1])
    want_handle = p.handle == "on" or (p.handle == "auto" and size < p.handle_threshold)
    handle = None
    socket_geom = None
    keepout = None
    rep["handle"] = None
    if want_handle:
        sock_r = p.peg_dia / 2 + p.handle_clearance / 2
        c = place_socket(inner_face, sock_r)
        depth = min(p.peg_len + 0.4, p.plate_thickness - 2.0)
        if c is None or depth < 1.5:
            warns.append("handle: no room for a socket in the back plate (outline too small or plate too thin)")
        else:
            socket_geom = Point(c.x, c.y).buffer(sock_r, quad_segs=24)
            solid = solid - M.prism(socket_geom, -1, depth)
            # handle contact disc must sit on the plate's flat back
            region = max(M.polys(inner_face), key=lambda g: g.area)
            room = region.exterior.distance(c) + p.wall_base   # back plate extends under the wall
            contact = min(p.handle_contact_dia, 2 * room)
            grip = max(contact, p.handle_grip_dia)
            shaft = min(p.handle_shaft_dia, contact - 2)
            peg_len = depth - 0.4
            keepout = Point(c.x, c.y).buffer(contact / 2)   # handle foot covers this on the back
            handle = handle_mesh(contact, grip, shaft, p.handle_height, p.peg_dia, peg_len)
            rep["handle"] = {"socket_centre": [round(c.x, 2), round(c.y, 2)],
                             "socket_dia": round(2 * sock_r, 2), "socket_depth": round(depth, 2),
                             "peg_dia": p.peg_dia, "peg_len": round(peg_len, 2),
                             "contact_dia": round(contact, 1), "grip_dia": round(grip, 1),
                             "height_incl_peg": round(p.handle_height + peg_len, 2),
                             "watertight": bool(handle.is_watertight)}
    vents = []
    if p.vents > 0:
        cl = p.vent_clearance + vent_r
        allowed = inner_face.buffer(-cl)
        if foot is not None and not foot.is_empty:
            allowed = allowed.difference(foot.buffer(cl))
        if keepout is not None:
            allowed = allowed.difference(keepout.buffer(cl))
        vents = place_vents(allowed, p.vents, vent_r)
        if not vents:
            warns.append("vents: no valid spot found (≥ clearance from ridges/wall/socket)")
        elif len(vents) < p.vents:
            warns.append(f"vents: only {len(vents)} of {p.vents} could be placed with enough spacing")
        if vents:
            holes = unary_union([Point(x, y).buffer(vent_r, quad_segs=12) for x, y in vents])
            solid = solid - M.prism(holes, -1, p.plate_thickness + 1)
    rep["vents"] = [[round(x, 2), round(y, 2)] for x, y in vents]
    return solid, handle
