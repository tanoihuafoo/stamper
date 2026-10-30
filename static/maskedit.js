// v1.4 erase / draw pen: pure helpers (no DOM) so they can be unit-tested with `node --test`.
// Edits are stored as strokes in mask-pixel coordinates and replayed on top of the auto-trace,
// so moving a line-reading slider re-traces the picture and keeps the user's edits.

export class StrokeHistory {
  constructor(limit = 200) { this.strokes = []; this.pos = 0; this.limit = limit; }
  get visible() { return this.strokes.slice(0, this.pos); }
  get edited() { return this.pos > 0; }
  get canUndo() { return this.pos > 0; }
  get canRedo() { return this.pos < this.strokes.length; }
  push(stroke) {
    this.strokes = this.strokes.slice(0, this.pos);   // a new stroke drops the redo branch
    this.strokes.push(stroke);
    if (this.strokes.length > this.limit) this.strokes.shift();
    this.pos = this.strokes.length;
  }
  undo() { if (this.canUndo) this.pos--; return this.pos; }
  redo() { if (this.canRedo) this.pos++; return this.pos; }
  clear() { this.strokes = []; this.pos = 0; }
}

/** Pointer position on the displayed element -> mask pixel coordinates. */
export function toMaskXY(clientX, clientY, rect, maskW, maskH) {
  const x = (clientX - rect.left) / rect.width * maskW;
  const y = (clientY - rect.top) / rect.height * maskH;
  return [Math.min(maskW, Math.max(0, x)), Math.min(maskH, Math.max(0, y))];
}

/** Brush slider (screen px of the displayed image) -> brush diameter in mask px. */
export function brushToMask(sliderPx, rectWidth, maskW) {
  return Math.max(1, sliderPx * maskW / Math.max(1, rectWidth));
}

/** Paint one stroke onto a 2-D canvas context (ink = black, erase = white paper). */
export function paintStroke(ctx, s) {
  ctx.save();
  ctx.globalCompositeOperation = 'source-over';
  ctx.strokeStyle = ctx.fillStyle = s.mode === 'erase' ? '#ffffff' : '#000000';
  ctx.lineWidth = s.size; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  const p = s.points;
  if (p.length === 1) {
    ctx.beginPath(); ctx.arc(p[0][0], p[0][1], s.size / 2, 0, Math.PI * 2); ctx.fill();
  } else {
    ctx.beginPath(); ctx.moveTo(p[0][0], p[0][1]);
    for (let i = 1; i < p.length; i++) ctx.lineTo(p[i][0], p[i][1]);
    ctx.stroke();
  }
  ctx.restore();
}

/** Redraw: auto-traced base mask image, then every visible stroke in order. */
export function replay(ctx, base, strokes) {
  ctx.save(); ctx.globalCompositeOperation = 'copy'; ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height); ctx.restore();
  if (base) ctx.drawImage(base, 0, 0, ctx.canvas.width, ctx.canvas.height);
  for (const s of strokes) paintStroke(ctx, s);
}
