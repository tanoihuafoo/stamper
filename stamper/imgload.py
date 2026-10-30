"""Raster (photo / scan of a black line drawing) -> centre-line shapes.

Pipeline: grey -> flat-field (divide by blurred background, fixes uneven
lighting) -> Otsu (or adaptive) threshold -> small-blob / speck cleanup ->
outer outline = centre line of the outermost closed stroke (silhouette of the
largest ink component, eroded by half a stroke width) -> skeletonize the rest
-> trace skeleton graph into polylines -> simplify.
Filled blobs (e.g. an eye dot) that are much thicker than the typical stroke are
kept as filled areas instead of being skeletonised.

Returned Shapes use pixel units, y down (same convention as SVG user units).
"""
from __future__ import annotations

import cv2
import numpy as np
from shapely.geometry import LineString, Polygon
from skimage.morphology import skeletonize

from .svgload import Shape, classify


def _load_gray(src, max_px=2000):
    from PIL import Image, ImageOps
    if str(src).lower().endswith((".heic", ".heif")):
        try:  # optional server-side fallback; the browser normally converts HEIC to PNG first
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:
            raise ValueError("HEIC needs converting in the browser first (or pip install pillow-heif)")
    try:
        im = Image.open(src)
    except Exception as e:  # unreadable / wrong extension -> friendly 422 instead of a crash
        raise ValueError(f"cannot read this picture ({type(e).__name__})")
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA"):
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im.convert("RGBA"))
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    s = max(rgb.shape[:2]) / max_px
    if s > 1:
        rgb = cv2.resize(rgb, (int(rgb.shape[1] / s), int(rgb.shape[0] / s)), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    sat = (rgb.max(2).astype(np.int16) - rgb.min(2)).astype(np.uint8)
    return g, sat, rgb


def binarize(gray, method="auto", invert=False, sat=None, strong=0.42, weak=0.62, max_sat=60):
    """auto/ink: keep only black ink. Pixels darker than `strong` x local background seed a
    stroke; anti-aliased edges down to `weak` are kept only when connected to a seed. Grey
    shading/shadows (lighter than `weak`) and coloured highlights (saturation > max_sat,
    unless nearly black) are dropped."""
    g = gray.astype(np.float32)
    if invert:
        g = 255 - g
    k = int(max(gray.shape) / 12) | 1
    # background estimate: closing removes dark strokes, blur smooths
    bg = cv2.morphologyEx(gray if not invert else (255 - gray), cv2.MORPH_CLOSE,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k // 3 | 1, k // 3 | 1)))
    bg = cv2.GaussianBlur(bg.astype(np.float32), (k, k), 0)
    flat = np.clip(g / np.maximum(bg, 1) * 255, 0, 255).astype(np.uint8)
    flat = cv2.GaussianBlur(flat, (3, 3), 0)
    if method in ("auto", "ink"):
        r = flat.astype(np.float32) / 255.0
        colour = (sat > max_sat) & (r > 0.25) if sat is not None else np.zeros_like(r, bool)
        seed = (r < strong) & ~colour
        cand = (r < weak) & ~colour
        n, lab = cv2.connectedComponents(cand.astype(np.uint8), connectivity=8)
        keep = np.zeros(n, bool)
        keep[np.unique(lab[seed])] = True
        keep[0] = False
        return keep[lab]
    if method == "adaptive":
        b = cv2.adaptiveThreshold(flat, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                  cv2.THRESH_BINARY_INV, k // 4 * 2 + 1, 15)
    else:  # otsu (on flat-fielded image) – legacy
        _, b = cv2.threshold(flat, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return b > 0


def ink_thresholds(ink_level=50):
    """UI slider 0..100 -> (strong, weak). 50 = (0.42, 0.62), the tuned default. Higher picks up
    fainter / greyer lines, lower keeps only very dark ink (photos with shadows). weak - strong
    stays 0.20 across the whole range."""
    t = min(100.0, max(0.0, float(ink_level)))
    if t >= 50:
        u = (t - 50) / 50
        return 0.42 + 0.18 * u, 0.62 + 0.18 * u      # -> 0.60, 0.80 at 100
    u = (50 - t) / 50
    return 0.42 - 0.17 * u, 0.62 - 0.17 * u          # -> 0.25, 0.45 at 0


def detail_factor(detail=50):
    """UI slider 0..100 -> min crumb length as a multiple of the stroke width. 50 = 1.5 (default);
    higher detail keeps shorter pieces (0.6 at 100), lower cleans more (3.0 at 0)."""
    t = min(100.0, max(0.0, float(detail)))
    if t >= 50:
        return 1.5 - 0.9 * (t - 50) / 50
    return 1.5 + 1.5 * (50 - t) / 50


IMAGE_TYPES = ("lineart", "cartoon", "photo")


def binarize_cartoon(rgb, colours=50, line_w=50):
    """Full-colour cartoon: the lines are the borders between flat colour regions, not dark ink.
    colours 0..100 -> 3..12 k-means colour clusters; line_w 0..100 -> border thickness
    (0.5x .. 2x of ~0.25% of the image size). Small specks of colour are merged away first so
    texture/JPEG noise does not become lines."""
    t = min(100.0, max(0.0, float(colours)))
    k = int(round(3 + 9 * t / 100))
    H, W = rgb.shape[:2]
    sm = cv2.bilateralFilter(rgb, 9, 40, 7)
    lab = cv2.cvtColor(sm, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    step = max(1, lab.shape[0] // 60000)           # fit k-means on a sample, label everything
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5)
    cv2.setRNGSeed(1)
    _, _, centres = cv2.kmeans(np.ascontiguousarray(lab[::step]), k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    best = np.full(lab.shape[0], np.inf, np.float32)
    labels = np.zeros(lab.shape[0], np.uint8)
    for i, c in enumerate(centres):          # per-centre loop keeps memory at O(pixels)
        di = ((lab - c) ** 2).sum(1)
        closer = di < best
        best[closer] = di[closer]
        labels[closer] = i
    labels = labels.reshape(H, W)
    # mode filter: median on the label map removes 1-3 px islands
    labels = cv2.medianBlur(labels, 5)
    edge = np.zeros((H, W), bool)
    edge[:, 1:] |= labels[:, 1:] != labels[:, :-1]
    edge[1:, :] |= labels[1:, :] != labels[:-1, :]
    base = max(2.0, max(H, W) * 0.0025)
    w = base * (0.5 + 1.5 * min(100.0, max(0.0, float(line_w))) / 100)
    r = max(1, int(round(w / 2)))
    edge = cv2.dilate(edge.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return edge > 0


def binarize_photo(gray, sensitivity=50, denoise=50):
    """Photo: denoise (non-local means, strength from `denoise`) then adaptive (local mean)
    threshold; `sensitivity` 0..100 lowers the contrast needed to call a pixel a line."""
    dn = min(100.0, max(0.0, float(denoise)))
    se = min(100.0, max(0.0, float(sensitivity)))
    h = 3 + 22 * dn / 100
    g = cv2.fastNlMeansDenoising(gray, None, h=h, templateWindowSize=7, searchWindowSize=21)
    block = max(15, int(max(gray.shape) / 25) | 1)
    C = 2 + 12 * (100 - se) / 100            # sensitivity 100 -> C 2 (picks up faint), 0 -> 14
    b = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, block, C) > 0
    # remove speckle proportional to denoise
    ko = 3 if dn >= 30 else 1
    if ko > 1:
        b = cv2.morphologyEx(b.astype(np.uint8), cv2.MORPH_OPEN,
                             cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ko, ko))) > 0
    return drop_frame(b)


def drop_frame(mask, band_frac=0.06, span_frac=0.9):
    """Photos: drop ink that is (almost) all inside a band along the picture border, or that
    spans nearly the whole picture: table edge, paper edge, page shadow. Otherwise it would
    become the cut outline. Drawing strokes that only dip into the band are kept."""
    H, W = mask.shape
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    e = max(2, int(round(max(H, W) * band_frac)))
    band = np.ones((H, W), bool); band[e:H - e, e:W - e] = False
    in_band = np.bincount(lab[band], minlength=n)
    frac = in_band / np.maximum(st[:, cv2.CC_STAT_AREA], 1)
    span = (st[:, 2] >= span_frac * W) & (st[:, 3] >= span_frac * H)
    keep = ~((frac >= 0.95) | span)
    keep[0] = False
    return keep[lab]


def decode_mask(data, shape):
    """Edited mask PNG from the browser (dark = ink, light = paper; alpha 0 = paper) -> bool
    array resized (nearest) to `shape` (H, W) of the working image."""
    from PIL import Image
    import io
    im = Image.open(io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(bg, im)
    g = np.asarray(im.convert("L"))
    if g.shape != tuple(shape):
        g = cv2.resize(g, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
    return g < 128


def mask_png(mask, path):
    """Mask -> PNG for the in-browser editor: black ink on white."""
    cv2.imwrite(path, np.where(mask, 0, 255).astype(np.uint8))


def make_mask(src, method="auto", invert=False, ink_level=50, detail=50, image_type="lineart",
              type_a=50, type_b=50, debug=None):
    """Auto-trace only: picture -> cleaned ink mask (same as the first step of load_image)."""
    gray, sat, rgb = _load_gray(src)
    f_len = detail_factor(detail)
    if image_type == "cartoon":
        raw_mask = binarize_cartoon(rgb, type_a, type_b)
    elif image_type == "photo":
        raw_mask = binarize_photo(gray if not invert else 255 - gray, type_a, type_b)
    else:
        strong, weak = ink_thresholds(ink_level)
        raw_mask = binarize(gray, method, invert, sat=sat, strong=strong, weak=weak)
    # speck size scales with the detail slider: 3 px at default, 1 px at max detail, 6 px at min
    mask = cleanup(raw_mask, min_area=max(1, int(round(3 * f_len / 1.5))))
    if debug is not None:
        debug.update(rgb=rgb, gray=gray, raw_mask=raw_mask)
    return mask


def cleanup(mask, min_blob_frac=0.00002, min_area=3):
    m = mask.astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_area
    m = keep[lab]
    # fill tiny holes (pinholes inside strokes)
    inv = (~m).astype(np.uint8)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(inv, 4)
    small = np.zeros(n2, bool)
    small[1:] = st2[1:, cv2.CC_STAT_AREA] < 3  # pinhole fill stays fixed
    m = m | small[lab2]
    return m


_NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def trace_skeleton(skel):
    """Skeleton bitmap -> list of polylines (Nx2 arrays, x,y)."""
    sk = skel.astype(bool)
    H, W = sk.shape
    pad = np.pad(sk, 1)
    ys, xs = np.nonzero(sk)
    pix = set(zip(ys.tolist(), xs.tolist()))

    def nbrs(p):
        y, x = p
        return [(y + dy, x + dx) for dy, dx in _NB if pad[y + dy + 1, x + dx + 1]]

    deg = {p: len(nbrs(p)) for p in pix}
    nodes = {p for p, d in deg.items() if d != 2}
    used = set()  # undirected pixel edges
    lines = []

    def walk(a, b):
        path = [a, b]
        used.add(frozenset((a, b)))
        prev, cur = a, b
        while cur not in nodes:
            nxt = None
            for q in nbrs(cur):
                if q != prev and frozenset((cur, q)) not in used:
                    nxt = q
                    break
            if nxt is None:
                break
            used.add(frozenset((cur, nxt)))
            path.append(nxt)
            prev, cur = cur, nxt
            if cur == a:
                break
        return path

    for n in nodes:
        for q in nbrs(n):
            if frozenset((n, q)) not in used:
                lines.append(walk(n, q))
    # pure loops (no nodes)
    for p in pix:
        if p in nodes:
            continue
        for q in nbrs(p):
            if frozenset((p, q)) not in used:
                nodes.add(p)
                lines.append(walk(p, q))
                nodes.discard(p)
    return [np.array([(x, y) for y, x in l], float) for l in lines if len(l) >= 2]


def chaikin(pts, closed, it=2):
    p = np.asarray(pts, float)
    for _ in range(it):
        if len(p) < 3:
            return p
        if closed:
            q = np.roll(p, -1, axis=0)
            p = np.column_stack([0.75 * p + 0.25 * q, 0.25 * p + 0.75 * q]).reshape(-1, 2)
        else:
            a, b = p[:-1], p[1:]
            mid = np.column_stack([0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]).reshape(-1, 2)
            p = np.vstack([p[:1], mid, p[-1:]])
    return p


def _merge_short(lines, min_len, spur_len=None):
    """Drop short pieces. A branch attached to other lines at a junction (e.g. the top bar of a
    :3 nose) is real detail and is kept down to spur_len; only skeleton whiskers shorter than
    that, and isolated crumbs shorter than min_len, are removed."""
    if len(lines) < 3:
        return lines
    spur_len = min_len * 0.55 if spur_len is None else spur_len
    ends = [tuple(np.round(p).astype(int)) for l in lines for p in (l[0], l[-1])]
    from collections import Counter
    cnt = Counter(ends)

    def attached(p):
        q = tuple(np.round(p).astype(int))
        return any(cnt.get((q[0] + dx, q[1] + dy), 0) > (1 if (dx, dy) == (0, 0) else 0)
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    out = []
    for l in lines:
        L = LineString(l).length
        a, b = attached(l[0]), attached(l[-1])
        if L >= min_len or ((a or b) and L >= spur_len):
            out.append(l)
    return out


def _silhouette(mask, stroke_w, smooth_frac):
    """One outer outline around everything: bridge small gaps, fill the inside, then round off
    fur tufts / jaggies smaller than smooth_frac x drawing width (open + close in polygon space)."""
    k = max(3, int(round(stroke_w * 1.5)) | 1)
    m = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE,
                         cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cnts = [c for c in cnts if len(c) >= 3]
    outer = max(cnts, key=cv2.contourArea)
    sil = Polygon(outer[:, 0, :].astype(float)).buffer(0)
    if sil.geom_type != "Polygon":
        sil = max(sil.geoms, key=lambda g: g.area)
    sil = Polygon(sil.exterior)  # no holes: inside is all one piece
    raw = sil
    minx, miny, maxx, maxy = sil.bounds
    r = smooth_frac * max(maxx - minx, maxy - miny)
    if r > 0:
        sil = sil.buffer(-r, join_style=1).buffer(2 * r, join_style=1).buffer(-r, join_style=1)
        if sil.geom_type != "Polygon":
            sil = max(sil.geoms, key=lambda g: g.area)
    return raw, sil


def _split_holes(pg):
    """Polygon(s) -> list of hole-free Polygons covering the same area (cut through each hole)."""
    from shapely.geometry import LineString as _LS
    from shapely.ops import split as _split
    todo = [g for g in getattr(pg, "geoms", [pg]) if g.geom_type == "Polygon" and g.area > 0]
    out = []
    while todo:
        g = todo.pop()
        if not g.interiors:
            out.append(g)
            continue
        x = Polygon(g.interiors[0]).representative_point().x
        y0, y1 = g.bounds[1] - 1, g.bounds[3] + 1
        parts = [q for q in _split(g, _LS([(x, y0), (x, y1)])).geoms if q.area > 0]
        if len(parts) < 2:          # could not cut: keep the outline only (old behaviour)
            out.append(Polygon(g.exterior))
            continue
        todo.extend(parts)
    return out


def load_image(src, method="auto", invert=False, simplify_px=None, debug_dir=None,
               fur_smooth=0.012, debug=None, ink_level=50, detail=50, image_type="lineart",
               type_a=50, type_b=50, mask=None) -> list[Shape]:
    """debug: optional dict filled with intermediate rasters/geometry for overlays.
    ink_level / detail: 0..100 UI sliders (50 = tuned defaults), see ink_thresholds / detail_factor.
    image_type: lineart (black ink, v1.3 behaviour) | cartoon | photo; type_a/type_b its sliders.
    mask: optional edited ink mask (bool array or PNG bytes) that replaces the auto-trace."""
    f_len = detail_factor(detail)
    d0 = {}
    if mask is None:
        mask = make_mask(src, method, invert, ink_level, detail, image_type, type_a, type_b, debug=d0)
        gray, rgb, raw_mask = d0["gray"], d0["rgb"], d0["raw_mask"]
    else:
        gray, _sat, rgb = _load_gray(src)
        mask = decode_mask(mask, gray.shape) if not isinstance(mask, np.ndarray) else mask.astype(bool)
        if mask.shape != gray.shape:
            mask = cv2.resize(mask.astype(np.uint8), (gray.shape[1], gray.shape[0]),
                              interpolation=cv2.INTER_NEAREST) > 0
        raw_mask = mask
    if mask.sum() == 0:
        raise ValueError("no dark strokes found in image (try --invert or --threshold adaptive)")
    dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    skel = skeletonize(mask)
    stroke_w = float(np.median(dist[skel]) * 2) if skel.any() else 3.0
    stroke_w = max(stroke_w, 2.0)
    tol = simplify_px or max(0.6, stroke_w * 0.06)

    # ---- outer outline: filled silhouette of all ink, fur smoothed, eroded by half a stroke
    sil_raw, sil = _silhouette(mask, stroke_w, fur_smooth)
    cut_poly = sil.buffer(-stroke_w / 2, join_style=1).buffer(0)
    if cut_poly.geom_type != "Polygon":
        cut_poly = max(cut_poly.geoms, key=lambda g: g.area)
    cut_poly = Polygon(chaikin(np.asarray(cut_poly.simplify(tol).exterior.coords)[:-1], True)).buffer(0)
    shapes = [Shape(pts=np.asarray(cut_poly.exterior.coords)[:-1], closed=True, kind="cut",
                    source="image-outline", area=cut_poly.area)]

    # ---- remove the outer stroke band (incl. fur tufts) from the mask, keep inner ink
    band = np.zeros(mask.shape, np.uint8)
    ring = sil_raw.union(sil).difference(sil.buffer(-stroke_w * 1.3))
    for g in getattr(ring, "geoms", [ring]):
        cv2.fillPoly(band, [np.round(np.asarray(g.exterior.coords)).astype(np.int32)], 1)
        for h in g.interiors:
            cv2.fillPoly(band, [np.round(np.asarray(h.coords)).astype(np.int32)], 0)
    inner = mask & (band == 0)

    from shapely.geometry import Point
    # dots / filled blobs -> filled areas (pegs); everything else -> centre lines
    n, lab, stats, _ = cv2.connectedComponentsWithStats(inner.astype(np.uint8), 8)
    line_mask = np.zeros_like(inner)
    for i in range(1, n):
        c = lab == i
        w, h = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
        thick = dist[c].max() > stroke_w * 1.1 and stats[i, cv2.CC_STAT_AREA] > (stroke_w ** 2) * 3
        dot = max(w, h) <= stroke_w * 2.5 and max(w, h) <= 1.7 * max(1, min(w, h))
        if not thick and stats[i, cv2.CC_STAT_AREA] < stroke_w ** 2:
            cx, cy = stats[i, 0] + w / 2, stats[i, 1] + h / 2
            if sil.exterior.distance(Point(cx, cy)) < stroke_w * 2.2:
                continue  # leftover of a fur tuft on the outline: belongs to the wall
        if thick or dot:
            cs, hier = cv2.findContours(c.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
            top = [j for j in range(len(cs)) if hier[0][j][3] < 0]
            jo = max(top, key=lambda j: cv2.contourArea(cs[j]))
            cc = cs[jo][:, 0, :].astype(float)
            # v1.6.1: keep real holes (e.g. a thick ring border). Shapes carry only an exterior,
            # so a ring is split into hole-free pieces; the generator unions them back.
            holes = [cs[j][:, 0, :].astype(float) for j in range(len(cs))
                     if hier[0][j][3] == jo and len(cs[j]) >= 3 and cv2.contourArea(cs[j]) > stroke_w ** 2]
            pg = Polygon(cc, holes).buffer(0) if len(cc) >= 3 else Polygon()
            if pg.is_empty or pg.area < 1:
                (x, y), rr = cv2.minEnclosingCircle(cc.astype(np.float32))
                from shapely.geometry import Point
                pg = Point(x, y).buffer(max(rr, 0.5), 8)
            pg = pg.simplify(tol)
            for q in _split_holes(pg):
                shapes.append(Shape(pts=np.asarray(q.exterior.coords)[:-1], closed=True,
                                    kind="emboss", filled=True, source=f"image-{'dot' if dot and not thick else 'blob'}{i}",
                                    area=q.area))
        else:
            line_mask |= c
    lines = trace_skeleton(skeletonize(line_mask))
    lines = _merge_short(lines, stroke_w * f_len)
    edge = cut_poly.exterior
    from shapely.geometry import Point
    for l in lines:
        closed0 = len(l) > 3 and np.linalg.norm(l[0] - l[-1]) < 1.5
        ls = LineString(l).simplify(tol)
        pts = chaikin(np.asarray(ls.coords)[:-1] if closed0 else np.asarray(ls.coords), closed0)
        if closed0:
            pts = np.vstack([pts, pts[:1]])
        for end, nb in ((0, 1), (-1, -2)):
            if edge.distance(Point(pts[end])) < stroke_w * 2.5 and len(pts) >= 2:
                d = pts[end] - pts[nb]
                nrm = np.linalg.norm(d)
                if nrm > 0:
                    pts[end] = pts[end] + d / nrm * stroke_w * 2.5
        closed = len(pts) > 3 and np.linalg.norm(pts[0] - pts[-1]) < stroke_w
        sh = Shape(pts=pts[:-1] if closed else pts, closed=closed, kind="emboss", source="image-line")
        # drawn stroke width of this line (median of 2 x distance-to-paper along its skeleton)
        li = np.clip(np.round(l).astype(int), 0, [dist.shape[1] - 1, dist.shape[0] - 1])
        sh.meta["width_px"] = float(np.median(dist[li[:, 1], li[:, 0]]) * 2)
        sh.meta["len_px"] = float(LineString(l).length)
        shapes.append(sh)
    for s in shapes:
        s.meta["stroke_px"] = stroke_w
        s.meta["px_pts"] = np.asarray(s.pts).copy()
    if debug is not None:
        debug.update(rgb=rgb, gray=gray, raw_mask=raw_mask, mask=mask, stroke_w=stroke_w,
                     sil_raw=sil_raw, sil=sil)
    if debug_dir:
        import os
        os.makedirs(debug_dir, exist_ok=True)
        cv2.imwrite(os.path.join(debug_dir, "mask.png"), (~mask * 255).astype(np.uint8))
    return shapes
