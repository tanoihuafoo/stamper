import test from 'node:test';
import assert from 'node:assert/strict';
import { StrokeHistory, toMaskXY, brushToMask, paintStroke, replay } from '../../static/maskedit.js';

test('push / undo / redo', () => {
  const h = new StrokeHistory();
  assert.equal(h.edited, false);
  h.push({ id: 1 }); h.push({ id: 2 });
  assert.deepEqual(h.visible.map(s => s.id), [1, 2]);
  h.undo(); assert.deepEqual(h.visible.map(s => s.id), [1]); assert.ok(h.canRedo);
  h.redo(); assert.deepEqual(h.visible.map(s => s.id), [1, 2]); assert.ok(!h.canRedo);
});
test('new stroke after undo drops redo branch', () => {
  const h = new StrokeHistory();
  h.push({ id: 1 }); h.push({ id: 2 }); h.undo(); h.push({ id: 3 });
  assert.deepEqual(h.visible.map(s => s.id), [1, 3]); assert.ok(!h.canRedo);
});
test('undo past start is safe; undo everything = not edited', () => {
  const h = new StrokeHistory(); h.push({}); h.undo(); h.undo();
  assert.equal(h.pos, 0); assert.equal(h.edited, false); assert.ok(h.canRedo);
});
test('limit keeps newest strokes', () => {
  const h = new StrokeHistory(3); for (let i = 0; i < 5; i++) h.push({ id: i });
  assert.deepEqual(h.visible.map(s => s.id), [2, 3, 4]);
});
test('clear', () => { const h = new StrokeHistory(); h.push({}); h.clear(); assert.ok(!h.edited && !h.canRedo); });
test('screen -> mask coords scale and clamp', () => {
  const r = { left: 10, top: 20, width: 500, height: 250 };
  assert.deepEqual(toMaskXY(260, 145, r, 2000, 1000), [1000, 500]);
  assert.deepEqual(toMaskXY(0, 0, r, 2000, 1000), [0, 0]);
  assert.deepEqual(toMaskXY(9999, 9999, r, 2000, 1000), [2000, 1000]);
});
test('brush size scales to mask resolution', () => {
  assert.equal(brushToMask(10, 500, 2000), 40);
  assert.equal(brushToMask(0, 500, 2000), 1);
});
function fakeCtx() {
  const calls = [];
  const ctx = new Proxy({ canvas: { width: 4, height: 4 } }, {
    get: (t, k) => k in t ? t[k] : (...a) => calls.push([k, ...a]),
    set: (t, k, v) => { t[k] = v; calls.push(['set', k, v]); return true; },
  });
  return { ctx, calls };
}
test('erase paints white, draw paints black, dot = arc', () => {
  const { ctx, calls } = fakeCtx();
  paintStroke(ctx, { mode: 'erase', size: 6, points: [[1, 1], [2, 2]] });
  assert.ok(calls.some(c => c[0] === 'set' && c[1] === 'strokeStyle' && c[2] === '#ffffff'));
  assert.ok(calls.some(c => c[0] === 'lineTo'));
  const b = fakeCtx(); paintStroke(b.ctx, { mode: 'draw', size: 6, points: [[1, 1]] });
  assert.ok(b.calls.some(c => c[0] === 'set' && c[1] === 'fillStyle' && c[2] === '#000000'));
  assert.ok(b.calls.some(c => c[0] === 'arc'));
});
test('replay draws base then strokes in order', () => {
  const { ctx, calls } = fakeCtx();
  replay(ctx, 'BASE', [{ mode: 'draw', size: 2, points: [[0, 0], [1, 1]] }, { mode: 'erase', size: 2, points: [[0, 0]] }]);
  const names = calls.map(c => c[0]);
  assert.ok(names.indexOf('drawImage') < names.indexOf('lineTo'));
  assert.ok(names.indexOf('lineTo') < names.lastIndexOf('arc'));
});
