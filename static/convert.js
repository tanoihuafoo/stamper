// v1.4 input formats: HEIC (iPhone), PDF (pick a page) and SVG-as-image are converted in the
// browser to a PNG before upload. PNG / JPG / WebP and vector SVG go up unchanged.
export const MAX_PX = 2000;   // same working size the server uses

export function fileKind(name = '', type = '') {
  const n = name.toLowerCase(); const t = (type || '').toLowerCase();
  if (/\.(heic|heif)$/.test(n) || /image\/hei[cf]/.test(t)) return 'heic';
  if (/\.pdf$/.test(n) || t === 'application/pdf') return 'pdf';
  if (/\.svg$/.test(n) || t === 'image/svg+xml') return 'svg';
  if (/\.(png|jpe?g|webp|bmp)$/.test(n) || /^image\/(png|jpeg|webp|bmp)$/.test(t)) return 'raster';
  return 'unknown';
}

/** Scale so the longer side is `max` px (up or down): sharp rasters of vectors / PDF pages. */
export function rasterScale(w, h, max = MAX_PX) {
  if (!(w > 0 && h > 0)) return 1;
  return max / Math.max(w, h);
}

export function baseName(name) { return (name || 'drawing').replace(/\.[^.]+$/, ''); }

/** Width/height of an SVG from its attributes or viewBox (for files without a pixel size). */
export function svgSize(text) {
  const tag = (text.match(/<svg\b[^>]*>/i) || [''])[0];
  const num = a => { const m = tag.match(new RegExp('\\s' + a + '\\s*=\\s*["\']\\s*([\\d.]+)\\s*(px)?\\s*["\']', 'i')); return m ? parseFloat(m[1]) : null; };
  let w = num('width'), h = num('height');
  const vb = tag.match(/viewBox\s*=\s*["']\s*([-\d.eE]+)[\s,]+([-\d.eE]+)[\s,]+([\d.eE]+)[\s,]+([\d.eE]+)/i);
  if ((!w || !h) && vb) { const vw = +vb[3], vh = +vb[4]; if (!w && !h) { w = vw; h = vh; } else if (!w) w = h * vw / vh; else h = w * vh / vw; }
  return [w || 300, h || 150];
}

// ---------- browser-only below
function canvasToFile(canvas, name) {
  return new Promise(res => canvas.toBlob(b => res(new File([b], name, { type: 'image/png' })), 'image/png'));
}
function whiteCanvas(w, h) {
  const c = document.createElement('canvas'); c.width = Math.round(w); c.height = Math.round(h);
  const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); return [c, x];
}

let heicLib = null;
function loadHeic() {
  if (heicLib) return heicLib;
  heicLib = new Promise((res, rej) => {
    const s = document.createElement('script'); s.src = '/static/vendor/heic2any.min.js';
    s.onload = () => res(window.heic2any); s.onerror = () => rej(new Error('โหลดตัวอ่าน HEIC ไม่ได้'));
    document.head.appendChild(s);
  });
  return heicLib;
}
export async function heicToPng(file) {
  const heic2any = await loadHeic();
  let out = await heic2any({ blob: file, toType: 'image/png' });
  if (Array.isArray(out)) out = out[0];          // burst / live photo: first frame
  return new File([out], baseName(file.name) + '.png', { type: 'image/png' });
}

let pdfLib = null;
async function loadPdf() {
  if (!pdfLib) pdfLib = import('/static/vendor/pdf.min.mjs').then(m => {
    m.GlobalWorkerOptions.workerSrc = '/static/vendor/pdf.worker.min.mjs'; return m;
  });
  return pdfLib;
}
export async function openPdf(file) {
  const pdfjs = await loadPdf();
  return pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) }).promise;
}
export async function pdfPageToPng(doc, n, name) {
  const page = await doc.getPage(n);
  const v1 = page.getViewport({ scale: 1 });
  const vp = page.getViewport({ scale: rasterScale(v1.width, v1.height) });
  const [c, ctx] = whiteCanvas(vp.width, vp.height);
  await page.render({ canvasContext: ctx, viewport: vp, background: 'rgb(255,255,255)' }).promise;
  return canvasToFile(c, `${baseName(name)}_p${n}.png`);
}

export async function svgToPng(file) {
  const text = await file.text();
  const [w, h] = svgSize(text);
  const k = rasterScale(w, h);
  const url = URL.createObjectURL(new Blob([text], { type: 'image/svg+xml' }));
  try {
    const img = new Image();
    await new Promise((res, rej) => { img.onload = res; img.onerror = () => rej(new Error('เปิด SVG ไม่ได้')); img.src = url; });
    const [c, ctx] = whiteCanvas(w * k, h * k);
    ctx.drawImage(img, 0, 0, c.width, c.height);
    return canvasToFile(c, baseName(file.name) + '_svg.png');
  } finally { URL.revokeObjectURL(url); }
}
