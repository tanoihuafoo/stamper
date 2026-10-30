"""Matplotlib previews (isometric + top) of a trimesh mesh – no GPU needed."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402


def _shade(mesh, light=(0.4, -0.6, 0.9), base=(0.93, 0.90, 0.84)):
    n = mesh.face_normals
    l = np.asarray(light, float)
    l /= np.linalg.norm(l)
    d = np.clip(n @ l, 0, 1)
    k = 0.35 + 0.65 * d
    return np.column_stack([np.outer(k, base), np.ones(len(k))])


def render(mesh, path, view="iso", title=None, size_px=1000):
    fig = plt.figure(figsize=(size_px / 100, size_px / 100), dpi=100)
    ax = fig.add_subplot(111, projection="3d")
    # split big flat triangles so matplotlib's painter sorting doesn't streak
    import trimesh
    lo0, hi0 = mesh.bounds
    max_edge = max(float((hi0 - lo0).max()) / 60, 0.5)
    try:
        v, f = trimesh.remesh.subdivide_to_size(mesh.vertices, mesh.faces, max_edge=max_edge, max_iter=6)
        mesh = trimesh.Trimesh(v, f, process=False)
    except Exception:
        pass
    tris = mesh.vertices[mesh.faces]
    if view == "top":
        light = (0.3, 0.5, 1.0)
    elif view == "back":
        light = (0.4, -0.6, -0.9)
    else:
        light = (0.5, -0.7, 0.8)
    fc = _shade(mesh, light)
    pc = Poly3DCollection(tris, facecolors=fc, edgecolors=fc, linewidths=0.2)
    ax.add_collection3d(pc)
    lo, hi = mesh.bounds
    c = (lo + hi) / 2
    ext = np.maximum(hi - lo, 1e-3)
    r = ext[:2].max() / 2
    ax.set_xlim(c[0] - r, c[0] + r)
    ax.set_ylim(c[1] - r, c[1] + r)
    ax.set_zlim(lo[2], lo[2] + max(ext[2], 1e-3))
    ax.set_box_aspect((1, 1, max(ext[2], 1e-3) / (2 * r)), zoom=(1.35 if ext[2] < r else 0.85) if view != "top" else 1.25)
    if view == "top":
        ax.view_init(elev=90, azim=-90)
        ax.set_proj_type("ortho")
    elif view == "back":
        ax.view_init(elev=-40, azim=-55)
    elif view == "side":
        ax.view_init(elev=8, azim=-60)
    else:
        ax.view_init(elev=35, azim=-55)
    ax.set_axis_off()
    if title:
        ax.set_title(title, fontsize=11)
    plt.subplots_adjust(0, 0, 1, 0.96)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


def render_all(mesh, stem, title=""):
    out = []
    for v in ("iso", "top"):
        out.append(render(mesh, f"{stem}_{v}.png", v, f"{title} ({v})"))
    return out


def render_assembly(stamp, handle, info, path):
    """Stamp as used (face down) with the handle plugged into its back."""
    import trimesh
    s = stamp.copy()
    s.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))   # flip: face down
    s.apply_translation([0, 0, -s.bounds[0][2]])
    h = handle.copy()
    h.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))   # peg down
    cx, cy = info["socket_centre"]
    cy = -cy                                   # flipped about X
    h.apply_translation([cx, cy, s.bounds[1][2] + info["peg_len"] - h.bounds[0][2] - info["peg_len"]])
    both = trimesh.util.concatenate([s, h])
    return render(both, path, "iso", "assembly (in use: face down, handle up)")
