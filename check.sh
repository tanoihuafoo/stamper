#!/bin/bash
# v1.4 build check: byte-compile Python, syntax-check browser JS, run all tests.
set -e
cd "$(dirname "$0")"
python3 -m compileall -q app.py clay_preview.py stamper
for f in static/app.js static/maskedit.js static/convert.js static/simplify.js; do node --check "$f"; done
python3 -m pytest -q tests
# Node 22 treats a bare directory as a module path (MODULE_NOT_FOUND). Pass the files.
node --test tests/js/*.test.mjs
echo "check ok"
