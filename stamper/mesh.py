"""shapely 2D -> manifold3d solids -> trimesh."""
from __future__ import annotations

import manifold3d as m3d
import numpy as np
import trimesh
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry


def polys(g: BaseGeometry):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if isinstance(g, MultiPolygon):
        return list(g.geoms)
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) for p in polys(p)]


def cross_section(g):
    contours = []
    for p in polys(g):
        if p.area < 1e-6:
            continue
        contours.append(np.asarray(p.exterior.coords)[:-1])
        contours.extend(np.asarray(h.coords)[:-1] for h in p.interiors)
    if not contours:
        return None
    return m3d.CrossSection(contours, m3d.FillRule.EvenOdd)


def prism(g, z0, z1):
    cs = cross_section(g)
    if cs is None or z1 <= z0:
        return None
    return m3d.Manifold.extrude(cs, z1 - z0).translate((0, 0, z0))


def union(solids):
    solids = [s for s in solids if s is not None and not s.is_empty()]
    if not solids:
        return m3d.Manifold()
    return m3d.Manifold.batch_boolean(solids, m3d.OpType.Add)


def to_trimesh(man):
    mm = man.to_mesh()
    v = np.asarray(mm.vert_properties)[:, :3]
    f = np.asarray(mm.tri_verts)
    return trimesh.Trimesh(vertices=v, faces=f, process=True)
