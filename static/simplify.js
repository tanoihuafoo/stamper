// v1.5 "ลดรายละเอียดตามขนาดแสตมป์": slider definitions + form fields (pure, unit-tested).
// Defaults come from the Pump 80 v3 chinchilla press test (see README).
export const SIMPLIFY = {
  thin_width: { def: 1.6, unit: 'มม.' },      // toe/ear dots 1.37-1.60 mm, ridges 1.14-1.43 mm drawn; eyes 5.5-6.6 mm
  extra_depth: { def: 0.6, unit: 'มม.' },     // 1.4 mm relief -> 2.0 mm on thin details
  min_line_width: { def: 1.0, unit: 'มม.' },  // ridge tip 0.8 -> 1.0 mm on thin details
  min_speck_area: { def: 0.8, unit: 'มม.²' },
  min_gap: { def: 1.5, unit: 'มม.' },         // = the clay gap rule used by the gap fixer
};

/** Form fields to send. Off -> nothing at all (server output identical to v1.4). */
export function simplifyFields(on, values = {}) {
  if (!on) return [];
  const out = [['simplify', '1']];
  for (const [k, d] of Object.entries(SIMPLIFY)) {
    const v = parseFloat(values[k]);
    out.push([k, String(Number.isFinite(v) ? v : d.def)]);
  }
  return out;
}

export function fmtMM(key, v) {
  const d = SIMPLIFY[key]; const n = parseFloat(v);
  return `${(Number.isFinite(n) ? n : d.def).toFixed(1)} ${d.unit}`;
}

/** Same cap as the server: total press depth stays >= 1 mm short of the clay thickness. */
export function boostedDepth(clay, emboss, extra) {
  const base = Number.isFinite(parseFloat(emboss)) && emboss !== '' ? parseFloat(emboss) : Math.round(0.4 * clay * 1000) / 1000;
  return [base, Math.min(base + Math.max(0, extra), Math.max(base, clay - 1))];
}
export function depthSummary(clay, emboss, extra) {
  const [b, t] = boostedDepth(clay, emboss, extra);
  return `เส้นบางกดลึก ${t.toFixed(1)} มม. (ปกติ ${b.toFixed(1)} มม.) ดิน ${clay} มม.`;
}
