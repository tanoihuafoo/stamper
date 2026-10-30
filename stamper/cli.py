"""Command line interface.  python -m stamper INPUT [-o out.stl] [options]"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .core import Params, generate


def build_parser():
    ap = argparse.ArgumentParser(
        prog="stamper",
        description="SVG or line-drawing photo (PNG/JPG) -> printable clay cutter / stamp STL "
                    "(Bambu A1, PLA, 0.4 mm nozzle). All sizes in mm.")
    ap.add_argument("input", help="SVG file, or PNG/JPG photo/scan of a black line drawing")
    ap.add_argument("-o", "--out", help="output .stl (default: <input>_<mode>.stl)")
    ap.add_argument("--mode", choices=["cut", "cutter", "pump", "stamp"], default="cutter",
                    help="cut/cutter = cuts the clay through (flange + sharp wall + recessed ridges); "
                         "pump = pattern only, clay is NOT cut (flat plate, every line incl. outline is a "
                         "rounded ridge emboss-depth tall); stamp = plate + cut wall + emboss")
    ap.add_argument("--size", "--diameter", dest="size", type=float, help="outline width in X (default 110 cutter / 35 stamp)")
    ap.add_argument("--cut-height", type=float, help="bed -> cutting edge (default 14 cutter / plate+clay+0.5 stamp)")
    ap.add_argument("--clay-thickness", type=float, default=3.5)
    ap.add_argument("--emboss-depth", type=float, help="how deep ridges press into the clay (default 0.4 × clay)")
    ap.add_argument("--emboss-height", type=float, help="override ridge top z directly (normally computed)")
    ap.add_argument("--emboss-drop", type=float, help="alias: ridge tip recess below cutting edge (sets emboss height = cut height - drop)")
    ap.add_argument("--support-recess", "--brace-clearance", dest="support_recess", type=float, default=6.0, help="support tops this far below the cutting edge")
    ap.add_argument("--support-height", "--brace-height", dest="support_height", type=float,
                    help="absolute support top z (overrides --support-recess)")
    ap.add_argument("--support-width", "--brace-thickness", dest="support_width", type=float, default=1.2)
    ap.add_argument("--wall-base", "--wall-thickness", dest="wall_base", type=float, default=1.6, help="cut wall thickness at the bed")
    ap.add_argument("--wall-tip", "--wall-tip-thickness", "--wall", dest="wall_tip", type=float, default=0.8, help="cut wall thickness at the cutting edge")
    ap.add_argument("--ridge-base", "--rib-base", "--rib-thickness", dest="ridge_base", type=float, default=1.2)
    ap.add_argument("--ridge-tip", "--rib-tip", "--rib-tip-thickness", "--ridge", dest="ridge_tip", type=float, default=0.8)
    ap.add_argument("--ridge-round", type=float, default=0.3, help="height of the rounded ridge tip (0 = flat)")
    ap.add_argument("--flange-width", "--flange", dest="flange_width", type=float, help="default 4 cutter / 2 stamp")
    ap.add_argument("--flange-thickness", "--flange-thick", dest="flange_thickness", type=float, default=2.0)
    ap.add_argument("--flange-fillet", type=float, default=1.0)
    ap.add_argument("--plate-thickness", type=float, help="stamp mode back plate / grip (default 6)")
    ap.add_argument("--backplate", choices=["open", "full", "none"], default="open",
                    help="cutter: open = auto low supports for floating ridges, full = solid plate, none")
    ap.add_argument("--no-auto-support", action="store_true")
    ap.add_argument("--no-mirror", action="store_true", help="do not mirror (default mirrors so the clay reads like the drawing)")
    ap.add_argument("--crop-sector", nargs=2, type=float, metavar=("CENTRE_DEG", "SPAN_DEG"),
                    help="keep only a pie slice (test piece). 90 = top of the drawing")
    ap.add_argument("--petal-test", type=int, metavar="N",
                    help="shortcut: one petal of an N-petal flower (top petal), = --crop-sector 90 360/N+4")
    ap.add_argument("--threshold", choices=["auto", "otsu", "adaptive"], default="auto", help="image input")
    ap.add_argument("--invert", action="store_true", help="image input: light lines on dark background")
    ap.add_argument("--vents", type=int, default=3, help="stamp: number of vent/push-out holes (default 3)")
    ap.add_argument("--vent-dia", type=float, default=1.75)
    ap.add_argument("--vent-clearance", type=float, default=1.5)
    ap.add_argument("--no-vents", action="store_true")
    ap.add_argument("--handle", choices=["auto", "on", "off"], default="auto",
                    help="stamp: separate press-fit handle STL (auto = outline < 50 mm)")
    ap.add_argument("--handle-height", type=float, default=16.0)
    ap.add_argument("--peg-dia", type=float, default=6.0)
    ap.add_argument("--handle-clearance", type=float, default=0.2, help="socket dia = peg dia + this")
    ap.add_argument("--step", type=float, default=0.4, help="z step for stepped tapers")
    ap.add_argument("--preview", action="store_true", help="also write <out>_iso.png and <out>_top.png")
    ap.add_argument("--report", help="write JSON report here")
    ap.add_argument("--guides", nargs="?", const="", metavar="PATH",
                    help="also write a pair of clay rolling guide bars (height = clay thickness, 10x150 mm); "
                         "default path <out dir>/guides.stl")
    return ap


def args_to_params(a) -> Params:
    p = Params(
        mode=a.mode, size=a.size, cut_height=a.cut_height, clay_thickness=a.clay_thickness,
        emboss_depth=a.emboss_depth, emboss_height=a.emboss_height,
        support_recess=a.support_recess, support_width=a.support_width,
        wall_base=a.wall_base, wall_tip=a.wall_tip, ridge_base=a.ridge_base, ridge_tip=a.ridge_tip,
        ridge_round=a.ridge_round, flange_width=a.flange_width, flange_thickness=a.flange_thickness,
        flange_fillet=a.flange_fillet, plate_thickness=a.plate_thickness, backplate=a.backplate,
        auto_support=not a.no_auto_support, mirror=not a.no_mirror,
        threshold=a.threshold, invert=a.invert, step=a.step,
        vents=0 if a.no_vents else a.vents, vent_dia=a.vent_dia, vent_clearance=a.vent_clearance,
        handle=a.handle, handle_height=a.handle_height, peg_dia=a.peg_dia, handle_clearance=a.handle_clearance)
    r = p.resolved()
    if a.emboss_drop is not None:
        p.emboss_height = r.cut_height - a.emboss_drop
    if a.support_height is not None:
        p.support_recess = r.cut_height - a.support_height
    if a.petal_test:
        p.crop_sector = (90.0, 360.0 / a.petal_test + 4)
    if a.crop_sector:
        p.crop_sector = tuple(a.crop_sector)
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    p = args_to_params(a)
    out = a.out or os.path.splitext(a.input)[0] + f"_{a.mode}.stl"
    res = generate(a.input, p)
    res.export(out)
    r = res.report
    hpath = os.path.splitext(out)[0] + "_handle.stl" if res.handle is not None else None
    print(f"wrote {out}")
    print(f"  watertight={r['watertight']}  volume={r['volume_mm3']} mm³ (~{r['pla_grams_solid']} g PLA)  "
          f"bbox={r['bbox_mm']} mm  triangles={r['triangles']}")
    print(f"  z levels: {r['z_levels_mm']}  auto spokes: {r['auto_spokes']}")
    if "vents" in r:
        print(f"  vents: {r['vents']}")
    if hpath:
        h = res.handle
        print(f"  handle: {hpath} watertight={h.is_watertight} bbox={[round(float(e), 2) for e in h.extents]} "
              f"volume={h.volume:.0f} mm³  {r['handle']}")
    for w in res.warnings:
        print("  WARNING:", w)
    if a.report:
        with open(a.report, "w") as f:
            json.dump({**r, "warnings": res.warnings, "output": out}, f, indent=2)
    if a.guides is not None:
        from .core import make_guides
        gpath = a.guides or os.path.join(os.path.dirname(out) or ".", "guides.stl")
        g = make_guides(a.clay_thickness)
        g.export(gpath)
        print(f"  guides: {gpath} watertight={g.is_watertight} bbox={[round(float(e), 1) for e in g.extents]}")
        if a.preview:
            from .preview import render
            print("  preview:", render(g, os.path.splitext(gpath)[0] + "_iso.png", "iso", "guides.stl"))
    if a.preview:
        from .preview import render_all, render_assembly
        for f in render_all(res.mesh, os.path.splitext(out)[0], os.path.basename(out)):
            print("  preview:", f)
        if res.handle is not None or "vents" in r:
            from .preview import render
            stem = os.path.splitext(out)[0]
            print("  preview:", render(res.mesh, stem + "_back.png", "back", os.path.basename(out) + " (back: vents + socket)"))
            if res.handle is not None:
                print("  preview:", render(res.handle, stem + "_handle_iso.png", "iso", os.path.basename(hpath)))
                print("  preview:", render_assembly(res.mesh, res.handle, r["handle"], stem + "_assembly.png"))
    return 0 if r["watertight"] else 2


if __name__ == "__main__":
    sys.exit(main())
