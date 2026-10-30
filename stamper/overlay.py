"""Debug comparison image: original | ink the script kept (dropped grey/colour in red) | lines used."""
from __future__ import annotations
import numpy as np


def compare(src, out_png, shapes_px=None, dropped_px=(), title="", debug=None, method="auto", thin_px=(), gaps_px=()):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    import glob
    import os
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for fp in glob.glob(os.path.join(here, "fonts", "*.ttf")) + glob.glob("/usr/share/fonts/truetype/sand-box/google/Sarabun/Sarabun-Regular.ttf"):
        font_manager.fontManager.addfont(fp)
    plt.rcParams["font.family"] = ["Sarabun", "DejaVu Sans"]
    from .imgload import load_image
    d = {}
    shapes = load_image(src, method=method, debug=d) if shapes_px is None else shapes_px
    if debug:
        d = debug
    rgb, gray, mask = d["rgb"], d["gray"], d["mask"]
    H, W = gray.shape
    fig, ax = plt.subplots(1, 3, figsize=(18, 7.2), dpi=110)
    ax[0].imshow(rgb); ax[0].set_title("ต้นฉบับ / original")
    # kept ink black, dropped non-white (shading/colour) red
    vis = np.full((H, W, 3), 255, np.uint8)
    dropped = (gray < 240) & ~mask
    vis[dropped] = (235, 120, 120)
    vis[mask] = (0, 0, 0)
    ax[1].imshow(vis); ax[1].set_title("หมึกที่เก็บ (ดำ) / ที่ตัดทิ้ง (แดง)")
    faded = (255 - (255 - rgb.astype(float)) * 0.25).astype(np.uint8)
    ax[2].imshow(faded)
    lab = set()
    for s in shapes:
        p = np.asarray(s.pts)
        if s.kind == "cut":
            q = np.vstack([p, p[:1]]); ax[2].plot(q[:, 0], q[:, 1], "-", color="#d62728", lw=2.2,
                                                  label=None if "cut" in lab else "ผนังตัด / outline"); lab.add("cut")
        elif s.filled and s.source == "gap-fill":
            q = np.vstack([p, p[:1]]); ax[2].fill(q[:, 0], q[:, 1], color="#9467bd",
                                                  label=None if "web" in lab else "เชื่อมช่องแคบ / gap web"); lab.add("web")
        elif s.filled:
            q = np.vstack([p, p[:1]]); ax[2].fill(q[:, 0], q[:, 1], color="#2ca02c",
                                                  label=None if "peg" in lab else "หมุด / dot"); lab.add("peg")
        else:
            q = np.vstack([p, p[:1]]) if s.closed else p
            ax[2].plot(q[:, 0], q[:, 1], "-", color="#1f77b4", lw=1.6,
                       label=None if "rid" in lab else "สันกดลาย / ridge"); lab.add("rid")
    for p in dropped_px:
        p = np.asarray(p); q = np.vstack([p, p[:1]])
        ax[2].fill(q[:, 0], q[:, 1], color="#ff7f0e", label=None if "drop" in lab else "ตัดทิ้ง (เล็กเกิน)"); lab.add("drop")
    for p in thin_px:   # v1.5: details that get pressed deeper
        p = np.asarray(p)
        ax[2].plot(p[:, 0], p[:, 1], "-", color="#0b7a75", lw=3.2, alpha=.85,
                   label=None if "thin" in lab else "กดลึกขึ้น / deeper"); lab.add("thin")
    for p in gaps_px:   # v1.5: clay gaps narrower than the minimum
        p = np.asarray(p)
        ax[2].fill(p[:, 0], p[:, 1], color="#e8202a", alpha=.9,
                   label=None if "gap" in lab else "ช่องแคบเกิน / gap too narrow"); lab.add("gap")
    ax[2].legend(loc="lower right", fontsize=9)
    ax[2].set_title("เส้นที่สคริปต์ใช้ / lines used")
    ys, xs = np.nonzero(mask)
    m = 0.06 * max(np.ptp(xs), np.ptp(ys))
    x0, x1, y0, y1 = max(0, xs.min() - m), min(W, xs.max() + m), max(0, ys.min() - m), min(H, ys.max() + m)
    for a in ax:
        a.set_xlim(x0, x1); a.set_ylim(y1, y0); a.axis("off")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    if title:
        fig.suptitle(title, fontsize=14)
    fig.savefig(out_png)
    plt.close(fig)
