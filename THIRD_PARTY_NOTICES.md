# Third-party notices

Stamper itself is MIT-licensed (see `LICENSE`). This file lists runtime
libraries and bundled assets, their licences, and notices that MIT
redistribution should keep.

Licence texts already in the tree:

- `static/vendor/LICENSE-heic2any.md` — heic2any MIT
- `static/vendor/LICENSE-pdfjs` — pdf.js Apache-2.0

## Python runtime dependencies

| Package | Tested version | Licence | MIT compatibility |
|---|---|---|---|
| Flask | 3.1.3 | BSD-3-Clause | Compatible; keep copyright/disclaimer |
| numpy | 2.6.0 | BSD-3-Clause AND 0BSD AND MIT AND CC0-1.0 | Compatible; keep notices |
| shapely | 2.2.0 | BSD-3-Clause | Compatible; keep notices |
| trimesh | 5.2.6 | MIT | Compatible |
| manifold3d | 3.5.5 (`<4`) | Apache-2.0 | Compatible; keep Apache notice |
| svgpathtools | 1.8.0 | MIT | Compatible |
| scikit-image | 0.26.0 | BSD-3-Clause | Compatible; keep notices |
| opencv-python-headless | 5.1.0.95 | Apache-2.0 | Compatible; keep Apache notice |
| Pillow | 13.0.0 | MIT-CMU (HPND) | Compatible; keep notice |
| matplotlib | 3.11.2 | PSF-based matplotlib licence | Compatible; keep notice |
| scipy (via svgpathtools / scikit-image) | 1.18.1 | BSD-3-Clause | Compatible; keep notices |

Transitive packages pulled in by the pins above (Werkzeug, Jinja2, click,
itsdangerous, MarkupSafe, blinker, networkx, ImageIO, tifffile, lazy-loader,
packaging, contourpy, cycler, fonttools, kiwisolver, pyparsing,
python-dateutil, tzdata, svgwrite) are BSD, MIT, PSF, or Apache-2.0. None of
the installed Python wheels reported a GPL licence.

`pillow-heif` is **not** a declared dependency. The browser converts HEIC with
vendored heic2any. `stamper/imgload.py` will import `pillow-heif` only if
someone installs it separately. pillow-heif is BSD-3-Clause, but it links
libheif, which is LGPL-3.0-or-later. If you add pillow-heif, keep libheif’s
LGPL notice and source offer.

## Bundled browser libraries (`static/vendor/`)

| File | Project | Licence | MIT compatibility |
|---|---|---|---|
| `three.module.min.js` | three.js r160 | MIT | Compatible |
| `OrbitControls.js` | three.js examples | MIT | Compatible |
| `STLLoader.js` | three.js examples | MIT | Compatible |
| `pdf.min.mjs`, `pdf.worker.min.mjs` | pdf.js 4.10.38 | Apache-2.0 | Compatible; Apache notice is in the files and `LICENSE-pdfjs` |
| `heic2any.min.js` | heic2any 0.0.4 wrapper | MIT | Wrapper is MIT |
| inside `heic2any.min.js` | libheif (Emscripten build) | **LGPL-3.0-or-later** | **Flag:** LGPL, not MIT |
| inside `heic2any.min.js` | libde265 (Emscripten build) | **LGPL-3.0-or-later** | **Flag:** LGPL, not MIT |

### Flag: heic2any embeds LGPL libraries

`static/vendor/heic2any.min.js` is the published heic2any 0.0.4 bundle. The
JavaScript wrapper is MIT (Alex Corvi, 2020). The same file also contains
Emscripten builds of **libheif** and **libde265**, both
LGPL-3.0-or-later (struktur AG / Dirk Farin and contributors).

This is compatible with shipping Stamper under MIT only if the LGPL terms for
those libraries are honoured:

- Keep a prominent notice that HEIC conversion uses libheif and libde265.
- Keep the libraries replaceable. The bundle is a separate file loaded from
  `/static/vendor/heic2any.min.js`.
- Provide the corresponding source for the LGPL builds:
  - libheif: https://github.com/strukturag/libheif
  - libde265: https://github.com/strukturag/libde265
  - heic2any: https://github.com/alexcorvi/heic2any
- LGPL-3.0 text: https://www.gnu.org/licenses/lgpl-3.0.html
- GPL-3.0 text (incorporated by LGPL-3.0): https://www.gnu.org/licenses/gpl-3.0.html

The libheif author has noted that heic2any’s own MIT packaging of these
libraries is incomplete ([heic2any issue 59](https://github.com/alexcorvi/heic2any/issues/59)).
Stamper redistributes the unmodified vendor file and records the LGPL notice
here. No separate GPL-only library was found in `static/vendor/`.

## Bundled font

| File | Project | Licence | MIT compatibility |
|---|---|---|---|
| `fonts/Sarabun-Regular.ttf` | Sarabun, Cadson Demak | SIL Open Font License 1.1 | Compatible as a bundled font; **notice required**. OFL text: https://scripts.sil.org/OFL |

Copyright 2018 The Sarabun Project Authors
(https://github.com/cadsondemak/Sarabun). The font metadata states that the
font software is licensed under the SIL Open Font License, Version 1.1.

## Sample drawings

Files in `samples/` and `tests/fixtures/` are project example line art, cartoon
animals, a flower SVG, and photos of those drawings. They are included so the
app and tests can run. They are not third-party software libraries.
