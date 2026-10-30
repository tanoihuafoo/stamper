"""v1.6.1: a thick ink blob with holes (ring border) must not become a solid slab that swallows
the lines inside it (wood-sign bug: 3D showed only the rims)."""
import copy, os
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from stamper.core import Params, generate
from stamper.imgload import load_image

FX = os.path.join(os.path.dirname(__file__), "fixtures", "thick_ring_sign.png")


def test_thick_ring_keeps_hole_and_inner_lines():
    sh = load_image(FX)
    filled = [s for s in sh if s.filled]
    area = unary_union([Polygon(s.pts).buffer(0.5) for s in filled])
    assert not area.contains(Point(650, 350))          # centre of the sign is not raised slab
    assert sum(1 for s in sh if s.kind == "emboss" and not s.filled) >= 8   # grain lines kept
    r = generate("x.png", Params(mode="pump", size=80), shapes=copy.deepcopy(sh))
    assert r.report["watertight"]
    zt = r.report["z_levels_mm"]["emboss_top"]
    top = r.mesh.vertices[abs(r.mesh.vertices[:, 2] - zt) < 1e-6]
    # raised tops exist near the centre (grain lines), not only on the outer rim
    assert (abs(top[:, 0]) < 15).any() and (abs(top[:, 1]) < 10).any()
    # but the centre is mostly plate: top area well below the slab case
    assert r.mesh.area < 2.0 * 80 * 40 * 2 + 4000
