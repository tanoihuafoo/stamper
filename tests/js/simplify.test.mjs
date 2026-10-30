import test from 'node:test';
import assert from 'node:assert/strict';
import { SIMPLIFY, simplifyFields, fmtMM, boostedDepth } from '../../static/simplify.js';

test('off sends nothing (v1.4-identical output)', () => assert.deepEqual(simplifyFields(false, { thin_width: 2 }), []));
test('on sends flag + every slider, falling back to defaults', () => {
  const f = Object.fromEntries(simplifyFields(true, { thin_width: '2.2', extra_depth: 'x' }));
  assert.equal(f.simplify, '1'); assert.equal(f.thin_width, '2.2'); assert.equal(f.extra_depth, '0.6');
  assert.equal(f.min_gap, '1.5'); assert.equal(f.min_line_width, '1'); assert.equal(f.min_speck_area, '0.8');
});
test('defaults from the Pump 80 v3 test', () => {
  assert.equal(SIMPLIFY.thin_width.def, 1.6); assert.equal(SIMPLIFY.extra_depth.def, 0.6);
});
test('mm labels', () => { assert.equal(fmtMM('min_gap', '1.5'), '1.5 มม.'); assert.equal(fmtMM('min_speck_area', ''), '0.8 มม.²'); });
test('depth cap mirrors the server', () => {
  assert.deepEqual(boostedDepth(3.5, '', 0.6), [1.4, 2.0]);
  assert.deepEqual(boostedDepth(2.0, '', 0.6), [0.8, 1.0]);
  assert.deepEqual(boostedDepth(3.5, '1.0', 3), [1.0, 2.5]);
});
