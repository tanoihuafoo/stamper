import test from 'node:test';
import assert from 'node:assert/strict';
import { fileKind, rasterScale, svgSize, baseName, MAX_PX } from '../../static/convert.js';

test('file kinds by extension and mime', () => {
  assert.equal(fileKind('IMG_0001.HEIC'), 'heic');
  assert.equal(fileKind('a.heif'), 'heic');
  assert.equal(fileKind('blob', 'image/heic'), 'heic');
  assert.equal(fileKind('scan.PDF'), 'pdf');
  assert.equal(fileKind('x', 'application/pdf'), 'pdf');
  assert.equal(fileKind('cat.svg'), 'svg');
  for (const n of ['a.png', 'a.jpg', 'a.JPEG', 'a.webp']) assert.equal(fileKind(n), 'raster');
  assert.equal(fileKind('notes.docx'), 'unknown');
});
test('raster scale: long side becomes 2000 px', () => {
  assert.equal(MAX_PX, 2000);
  assert.equal(rasterScale(595, 842) * 842, 2000);     // A4 PDF page in points
  assert.equal(rasterScale(4000, 1000), 0.5);
  assert.equal(rasterScale(0, 10), 1);
});
test('svg size from width/height, viewBox, or default', () => {
  assert.deepEqual(svgSize('<svg width="120" height="80">'), [120, 80]);
  assert.deepEqual(svgSize('<svg viewBox="0 0 300 600">'), [300, 600]);
  assert.deepEqual(svgSize('<svg width="150" viewBox="0 0 300 600">'), [150, 300]);
  assert.deepEqual(svgSize('<svg>'), [300, 150]);
  assert.deepEqual(svgSize('<svg width="100%" height="100%" viewBox="0 0 50 40">'), [50, 40]);
});
test('base name', () => { assert.equal(baseName('IMG_1.HEIC'), 'IMG_1'); assert.equal(baseName(''), 'drawing'); });
