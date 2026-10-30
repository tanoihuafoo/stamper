import * as THREE from 'three';
import { STLLoader } from '/static/vendor/STLLoader.js';
import { OrbitControls } from '/static/vendor/OrbitControls.js';
import { StrokeHistory, toMaskXY, brushToMask, paintStroke, replay } from '/static/maskedit.js';
import { SIMPLIFY, simplifyFields, fmtMM, depthSummary } from '/static/simplify.js';
import { fileKind, heicToPng, openPdf, pdfPageToPng, svgToPng } from '/static/convert.js';

const $ = s => document.querySelector(s);
const state = { mode: 'pump', clay: 'air', size: '80', file: null, imgtype: 'lineart', pen: 'draw', source: null, pdf: null };
let presets = {};
fetch('/api/presets').then(r => r.json()).then(p => { presets = p; });

document.querySelectorAll('.seg').forEach(seg => {
  seg.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    seg.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
    state[seg.dataset.name] = b.dataset.v;
    if (seg.dataset.name === 'size') { $('#sizeCustom').value = ''; syncSimplify(); scheduleLines(); }
    if (seg.dataset.name === 'clay' && presets[b.dataset.v]) $('#clay_thickness').value = presets[b.dataset.v].clay_thickness;
    if (seg.dataset.name === 'mode') { syncMode(); scheduleLines(); }
    if (seg.dataset.name === 'imgtype') { syncImgType(); scheduleLines(0); }
  });
});
$('#sizeCustom').addEventListener('input', e => {
  if (e.target.value) { state.size = e.target.value; document.querySelectorAll('[data-name=size] button').forEach(x => x.classList.remove('on')); scheduleLines(800); }
});
function syncMode() {
  document.querySelectorAll('.pumpOnly').forEach(el => el.hidden = state.mode !== 'pump');
  document.querySelectorAll('.cutOnly').forEach(el => el.hidden = state.mode !== 'cut');
}

const drop = $('#drop');
['dragenter', 'dragover'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave', 'drop'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove('over'); }));
drop.addEventListener('drop', e => { if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]); });
$('#file').addEventListener('change', e => { if (e.target.files[0]) setFile(e.target.files[0]); });
function syncImgType() {
  for (const t of ['lineart', 'cartoon', 'photo'])
    document.querySelectorAll('.t-' + t).forEach(el => { if (t === state.imgtype) el.hidden = false; });
  document.querySelectorAll('.t-lineart,.t-cartoon,.t-photo').forEach(el => {
    el.hidden = !el.classList.contains('t-' + state.imgtype);
  });
}

// ---- input formats (v1.4): HEIC / PDF / SVG-as-image are converted to PNG in the browser
async function setFile(f) {
  const kind = fileKind(f.name, f.type);
  if (kind === 'unknown') { $('#status').textContent = 'ไฟล์ชนิดนี้ยังไม่รองรับ ใช้ PNG, JPG, HEIC, SVG หรือ PDF'; return; }
  state.source = f; state.pdf = null;
  $('#srcOpts').hidden = !(kind === 'pdf' || kind === 'svg' || kind === 'heic');
  $('#pdfOpts').hidden = kind !== 'pdf'; $('#svgOpts').hidden = kind !== 'svg';
  $('#srcStatus').textContent = '';
  try {
    if (kind === 'heic') { srcBusy('กำลังแปลงรูป HEIC จาก iPhone'); useFile(await heicToPng(f)); srcDone(`แปลง HEIC เป็น PNG แล้ว`); }
    else if (kind === 'pdf') {
      srcBusy('กำลังเปิด PDF'); state.pdf = await openPdf(f);
      $('#pdfPage').max = state.pdf.numPages; $('#pdfPage').value = 1;
      $('#pdfCount').textContent = `จาก ${state.pdf.numPages}`;
      await renderPdfPage(1);
    } else if (kind === 'svg' && $('#svgRaster').checked) { srcBusy('กำลังแปลง SVG เป็นรูปความละเอียดสูง'); useFile(await svgToPng(f)); srcDone('ใช้ SVG เป็นรูปภาพ 2000 px'); }
    else useFile(f);
  } catch (e) { $('#srcStatus').textContent = 'เปิดไฟล์ไม่สำเร็จ: ' + e.message; }
}
const srcBusy = t => { $('#srcStatus').innerHTML = '<span class="spin"></span>' + t; };
const srcDone = t => { $('#srcStatus').textContent = t; };
async function renderPdfPage(n) {
  if (!state.pdf) return;
  n = Math.min(state.pdf.numPages, Math.max(1, n | 0)); $('#pdfPage').value = n;
  srcBusy(`กำลังแสดงหน้า ${n}`);
  useFile(await pdfPageToPng(state.pdf, n, state.source.name));
  srcDone(`ใช้หน้า ${n} ของ PDF`);
}
$('#pdfPage').addEventListener('change', e => renderPdfPage(+e.target.value));
$('#pdfPrev').addEventListener('click', () => renderPdfPage(+$('#pdfPage').value - 1));
$('#pdfNext').addEventListener('click', () => renderPdfPage(+$('#pdfPage').value + 1));
$('#svgRaster').addEventListener('change', () => { if (state.source) setFile(state.source); });
function useFile(f) {
  state.file = f;
  const t = $('#thumb'); t.src = URL.createObjectURL(f); t.hidden = false;
  $('#dropText').hidden = true; $('#go').disabled = false; $('#laserGo').disabled = false;
  editor.reset(t.src);
  // results of the previous picture no longer apply
  $('#facts').innerHTML = ''; $('#warns').innerHTML = ''; $('#gapWarn').hidden = true; $('#downloads').innerHTML = ''; pendingModel = null;
  const ld = document.getElementById('laserDl'); if (ld) ld.innerHTML = '';
  const lp = document.getElementById('laserPreview'); if (lp) { lp.removeAttribute('src'); lp.hidden = true; }
  $('#laserStatus').textContent = '';
  $('#status').textContent = '';
  scheduleLines(0);
}

// ---- line-reading sliders: live preview via /api/lines
const LINE_DEFAULTS = { ink_level: 50, detail: 50, invert: false };  // = values used for the chinchilla
let linesTimer = null, linesSeq = 0;
const TYPE_SLIDERS = { cartoon: ['cartoon_colours', 'cartoon_width'], photo: ['photo_sens', 'photo_denoise'] };
const ALL_SLIDERS = ['ink_level', 'detail', 'cartoon_colours', 'cartoon_width', 'photo_sens', 'photo_denoise'];
function lineFields(fd) {
  fd.append('ink_level', $('#ink_level').value);
  fd.append('detail', $('#detail').value);
  fd.append('invert', $('#invert').checked ? '1' : '0');
  fd.append('image_type', state.imgtype);
  const ts = TYPE_SLIDERS[state.imgtype];
  if (ts) { fd.append('type_a', $('#' + ts[0]).value); fd.append('type_b', $('#' + ts[1]).value); }
  const sv = {}; for (const k of Object.keys(SIMPLIFY)) sv[k] = $('#' + k).value;
  for (const [k, v] of simplifyFields($('#simplify').checked, sv)) fd.append(k, v);
}
function syncSimplify() {
  $('#simplifyOpts').hidden = !$('#simplify').checked;
  for (const k of Object.keys(SIMPLIFY)) $('#' + k + '_v').textContent = fmtMM(k, $('#' + k).value);
  $('#simpSize').textContent = state.size;
  $('#depthHint').textContent = depthSummary(+$('#clay_thickness').value || 3.5, $('#emboss_depth').value, +$('#extra_depth').value);
}
$('#simplify').addEventListener('change', () => { syncSimplify(); scheduleLines(0); });
for (const k of Object.keys(SIMPLIFY)) $('#' + k).addEventListener('input', () => { syncSimplify(); scheduleLines(); });
for (const id of ['clay_thickness', 'emboss_depth']) $('#' + id).addEventListener('input', syncSimplify);
function syncSliderLabels() {
  for (const id of ALL_SLIDERS) $('#' + id + '_v').textContent = $('#' + id).value;
}
function scheduleLines(delay = 400) {
  clearTimeout(linesTimer);
  if (!state.file || /\.svg$/i.test(state.file.name)) { editor.hideTab(); return; }
  linesTimer = setTimeout(previewLines, delay);
}
async function postLines(withMask) {
  const fd = new FormData();
  fd.append('image', state.file);
  fd.append('size', state.size);
  fd.append('mode', state.mode);
  lineFields(fd);
  if (withMask) fd.append('mask', await editor.maskFile());
  const r = await fetch('/api/lines', { method: 'POST', body: fd });
  const j = await r.json().catch(() => ({ error: 'เซิร์ฟเวอร์ตอบกลับผิดพลาด' }));
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
async function previewLines(stayOnTab) {
  const seq = ++linesSeq;
  $('#lineStatus').innerHTML = '<span class="spin"></span>กำลังอ่านเส้นจากรูป';
  try {
    let j = await postLines(false);          // auto-trace -> base for the pen
    if (seq !== linesSeq) return;  // a newer request is on its way
    await editor.setBase(j.mask, j.mask_w, j.mask_h);
    if (editor.edited) { j = await postLines(true); if (seq !== linesSeq) return; }
    editor.setGaps(j.gap_px || [], j.min_gap_mm, j.mm_per_px);
    $('#results').hidden = false;
    const lt = document.querySelector('[data-tab=lines]'); lt.hidden = false;
    $('#linesImg').src = j.lines + '?t=' + Date.now();
    editor.showTab();
    if (!stayOnTab) selectTab('lines');
    $('#lineStatus').textContent = `เส้น ${j.n_lines} เส้น · หมุด ${j.n_dots} จุด` +
      (j.dropped_dots ? ` · จุดเล็กเกินปริ้น ${j.dropped_dots} จุด` : '') +
      (j.bridged_gaps ? ` · เชื่อมช่องแคบ ${j.bridged_gaps} จุด` : '') +
      (j.n_thin ? ` · กดลึกขึ้น ${j.n_thin} จุด` : '') + (j.specks_removed ? ` · ลบจุดเล็ก ${j.specks_removed} จุด` : '') +
      (j.n_narrow ? ` · ช่องแคบกว่า ${j.min_gap_mm} มม. ${j.n_narrow} จุด (สีแดง แก้ได้ในแท็บแก้เส้น)` : '') +
      (editor.edited ? ' · ใช้เส้นที่แก้ด้วยปากกา' : '') + ' (กดสร้างไฟล์เพื่อทำโมเดลใหม่)';
  } catch (e) {
    if (seq === linesSeq) $('#lineStatus').textContent = 'อ่านเส้นไม่สำเร็จ: ' + e.message;
  }
}
for (const id of ALL_SLIDERS) {
  $('#' + id).addEventListener('input', () => { syncSliderLabels(); scheduleLines(); });
}
$('#invert').addEventListener('change', () => scheduleLines());
$('#resetLines').addEventListener('click', e => {
  e.preventDefault();
  $('#ink_level').value = LINE_DEFAULTS.ink_level;
  $('#detail').value = LINE_DEFAULTS.detail;
  $('#invert').checked = LINE_DEFAULTS.invert;
  for (const id of ALL_SLIDERS) $('#' + id).value = 50;
  syncSliderLabels(); scheduleLines(0);
});
syncSliderLabels();

const WARN_TH = [
  [/dropped (\d+) dot.*?(?:incl\. (\d+) tick)?$/, m => `ตัดจุดเล็กกว่า 0.8 มม. ทิ้ง ${m[1]} จุด เพราะเล็กเกินจะปริ้นได้` + (m[2] ? ` (ในนี้ ${m[2]} จุดเป็นขีดที่ชิดเส้นอื่นเกินไป)` : '')],
  [/emboss ridges: ~([\d.]+) mm/, m => `มีเส้นลายบางกว่า 0.75 มม. รวมราว ${m[1]} มม.² อาจปริ้นไม่ติด ลองขยายขนาดขึ้น`],
  [/cut wall tip: ~([\d.]+) mm/, m => `ปลายผนังตัดบางเกินไปราว ${m[1]} มม.²`],
  [/removed (\d+) tiny fragment/, m => `ตัดเศษชิ้นเล็กกว่า 2 มม³ ทิ้ง ${m[1]} ชิ้น`],
  [/larger than the Bambu A1 bed/, () => 'ใหญ่เกินฐานพิมพ์ของ Bambu A1 (256 มม.)'],
  [/narrow gaps: (\d+) place.*?narrowest ([\d.]+) mm\)[^(]*(?:\((\d+) next to)?/, m => `ยังมีช่องระหว่างเส้นลายแคบกว่า 1.5 มม. ${m[1]} จุด (แคบสุด ${m[2]} มม.) ดินอาจติดค้างในช่อง` + (m[3] ? ` ในนี้ ${m[3]} จุดอยู่ติดตาหรือส่วนของหน้า ซึ่งคงไว้ตามรูปวาด` : '') + ' ลองขยายขนาดขึ้น'],
  [/bridged (\d+) narrow gap/, m => `เชื่อมปลายเส้นที่เกือบชนกัน ${m[1]} จุด (ช่องแคบกว่า 1.5 มม.) ให้ติดกัน ดินจะได้ไม่ติดค้าง` + (/fused on/.test(m.input) ? ' (รวมขีดเล็กๆ ที่เชื่อมเข้ากับเส้นข้างๆ)' : '')],
  [/simplify: (\d+) thin detail.*?< ([\d.]+) mm pressed ([\d.]+) mm deep instead of ([\d.]+) mm, at least ([\d.]+) mm/, m => `เส้นบางกว่า ${m[2]} มม. ${m[1]} จุด กดลึก ${m[3]} มม. (ปกติ ${m[4]} มม.) และกว้างอย่างน้อย ${m[5]} มม.`],
  [/simplify: removed (\d+) speck.*?([\d.]+) mm/, m => `ลบจุดเล็กกว่า ${m[2]} มม.² ออก ${m[1]} จุด`],
  [/cut back (\d+) tick/, m => `เล็มขีดเล็กๆ ${m[1]} จุดด้านที่ชิดเส้นอื่นออก ให้มีช่องห่างอย่างน้อย 1.5 มม.`],
  [/moved (\d+) tick/, m => `ขยับขีดเล็กๆ ${m[1]} จุดออกห่างจากเส้นข้างๆ เล็กน้อย ให้มีช่องห่างอย่างน้อย 1.5 มม.`],
  [/trimmed (\d+) line end/, m => `ร่นปลายเส้น ${m[1]} เส้นให้ห่างจากเส้นอื่น ตา จมูก และปาก อย่างน้อย 1.5 มม. (ปลายเส้นยังโค้งมนเหมือนเดิม)`],
  [/separate cut outlines/, () => 'รูปมีเส้นรอบนอกหลายวง แต่ละวงจะได้ผนังตัดของตัวเอง'],
  [/no room for a socket/, () => 'แผ่นหลังบางหรือเล็กเกินจะเจาะรูเสียบด้ามจับ (ใช้แผ่นหนา 4 มม. ขึ้นไป)'],
  [/may not cut through/, () => 'ผนังตัดสูงไม่พอ อาจตัดดินไม่ขาด'],
  [/laser: thickened (\d+)/, m => `เลเซอร์: ขยายลาย ${m[1]} จุดให้หนาอย่างน้อย 0.4 มม. (เส้นที่บางกว่านี้อาจหายตอนยิง)`],
  [/laser: (\d+) gap/, m => `เลเซอร์: มีช่องแคบกว่า 0.4 มม. ${m[1]} จุด — ตอนยิงอาจติดกันหรือตัน`],
  [/laser: invert on/, () => 'เลเซอร์: เปิดสลับขาวดำ — พื้นหลังสีดำจะถูกยิงออก ลายที่ยกไว้คือส่วนขาว'],
  [/laser: black = raised/, () => 'เลเซอร์: สีดำ = ส่วนที่ยกติดหมึก ใน XCS ให้ยิงส่วนที่ไม่ดำ (หรือเปิดสลับขาวดำแล้ว fill-engrave พื้นหลัง)'],
];
const th = w => { for (const [re, f] of WARN_TH) { const m = w.match(re); if (m) return f(m); } return w; };


$('#laserGo').addEventListener('click', async () => {
  if (!state.file) return;
  const fd = new FormData();
  fd.append('image', state.file);
  fd.append('mode', state.mode);
  fd.append('size', state.size);
  lineFields(fd);
  if (editor.edited && !/\.svg$/i.test(state.file.name)) fd.append('mask', await editor.maskFile());
  fd.append('laser_invert', $('#laser_invert').checked ? '1' : '0');
  fd.append('laser_border', $('#laser_border').checked ? '1' : '0');
  $('#laserGo').disabled = true;
  $('#laserStatus').innerHTML = '<span class="spin"></span>กำลังสร้าง SVG เลเซอร์…';
  try {
    const r = await fetch('/api/laser_svg', { method: 'POST', body: fd });
    const j = await r.json().catch(() => ({ error: 'เซิร์ฟเวอร์ตอบกลับผิดพลาด' }));
    if (!r.ok || j.error) throw new Error(j.error || r.statusText);
    showLaser(j);
    $('#laserStatus').textContent = `SVG พร้อม · ${j.width_mm} × ${j.height_mm} มม.` +
      (j.inverted ? ' · สลับขาวดำ' : '') + (j.border ? ' · มีกรอบ' : '');
  } catch (e) {
    $('#laserStatus').textContent = 'ส่งออก SVG ไม่สำเร็จ: ' + e.message;
  } finally { $('#laserGo').disabled = false; }
});

function showLaser(j) {
  $('#results').hidden = false;
  const warns = (j.warnings || []).map(w => `<li>${th(w)}</li>`).join('');
  // keep existing STL downloads; append / replace laser block
  let box = document.getElementById('laserDl');
  if (!box) {
    box = document.createElement('div');
    box.id = 'laserDl';
    box.className = 'downloads';
    $('#downloads').after(box);
  }
  box.innerHTML = `<a class="main laser" href="${j.svg}?dl=1">ดาวน์โหลด ${j.name}.svg</a>` +
    (j.preview ? `<a href="${j.preview}" target="_blank">ดูตัวอย่าง SVG</a>` : '');
  let prev = document.getElementById('laserPreview');
  if (j.preview) {
    if (!prev) {
      prev = document.createElement('img');
      prev.id = 'laserPreview';
      prev.alt = 'ตัวอย่าง SVG เลเซอร์ (กลับซ้าย–ขวาแล้ว)';
      box.after(prev);
    }
    prev.src = j.preview + '?t=' + Date.now();
    prev.hidden = false;
  } else if (prev) prev.hidden = true;
  // surface laser warnings under the shared warns list (append)
  const ul = $('#warns');
  if (warns) ul.innerHTML = (ul.innerHTML || '') + warns;
}

$('#go').addEventListener('click', async () => {
  if (!state.file) return;
  const fd = new FormData();
  fd.append('image', state.file);
  fd.append('mode', state.mode);
  fd.append('size', state.size);
  lineFields(fd);
  if (editor.edited && !/\.svg$/i.test(state.file.name)) fd.append('mask', await editor.maskFile());
  for (const id of ['clay_thickness', 'emboss_depth']) fd.append(id, $('#' + id).value);
  if (state.mode === 'pump') { fd.append('plate_thickness', $('#plate_thickness').value); fd.append('handle', $('#handle').value); }
  else fd.append('backplate', $('#backplate').value);
  $('#go').disabled = true;
  $('#status').innerHTML = '<span class="spin"></span>กำลังสร้างโมเดล ใช้เวลาประมาณ 10–40 วินาที';
  try {
    const r = await fetch('/api/generate', { method: 'POST', body: fd });
    const j = await r.json().catch(() => ({ error: 'เซิร์ฟเวอร์ตอบกลับผิดพลาด' }));
    if (!r.ok || j.error) throw new Error(j.error || r.statusText);
    show(j); $('#status').textContent = 'เสร็จแล้ว';
  } catch (e) {
    $('#status').textContent = 'สร้างไม่สำเร็จ: ' + e.message;
  } finally { $('#go').disabled = false; }
});

function show(j) {
  $('#results').hidden = false;
  const bust = '?t=' + Date.now();
  $('#clayImg').src = j.clay + bust;
  const lt = document.querySelector('[data-tab=lines]');
  lt.hidden = !j.lines; if (j.lines) $('#linesImg').src = j.lines + bust;
  const r = j.report, z = r.z_levels_mm || {};
  const pump = r.mode === 'pump';
  const facts = [
    `ขนาดนอกสุด ${r.bbox_mm[0].toFixed(0)} × ${r.bbox_mm[1].toFixed(0)} × ${r.bbox_mm[2].toFixed(1)} มม.`,
    `PLA ราว ${r.pla_grams_solid} ก.` + (r.handle_grams ? ` + ด้ามจับ ${r.handle_grams} ก.` : ''),
    pump ? `ลายนูนจากแผ่น ${(z.emboss_top - z.flange_or_plate_top).toFixed(1)} มม.` : `ลายในเว้าจากขอบ ${z.emboss_recess_from_edge} มม.`,
    ...(r.detail_boost ? [`เส้นบาง ${r.detail_boost.n_thin_lines + r.detail_boost.n_thin_pegs} จุด กดลึก ${r.detail_boost.thin_relief_mm.toFixed(1)} มม.`] : []),
    `หมุด ${r.n_pegs ?? 0} จุด`,
    r.watertight ? 'โมเดลปิดสนิท พร้อมปริ้น' : 'โมเดลยังมีรูรั่ว',
  ];
  $('#facts').innerHTML = facts.map(f => `<span>${f}</span>`).join('');
  $('#warns').innerHTML = (j.warnings || []).map(w => `<li>${th(w)}</li>`).join('');
  const gw = $('#gapWarn'), gt = gapWarnText(r);
  gw.hidden = !gt; gw.innerHTML = gt ? `⚠️ ${gt}<small>วงกลมสีแดงในภาพจำลองดินคือตำแหน่งที่แคบ · ยังดาวน์โหลดไฟล์ได้ตามปกติ</small>` : '';
  $('#downloads').innerHTML = `<a class="main" href="${j.stl}?dl=1">ดาวน์โหลด ${j.name}.stl</a>` +
    (j.handle ? `<a href="${j.handle}?dl=1">ดาวน์โหลดด้ามจับ</a>` : '');
  pendingModel = j;
  selectTab(document.querySelector('.tabs .on').dataset.tab);
}

function gapWarnText(r) {
  if (!r || !r.narrow_gaps) return '';
  return `สันนูนใกล้กันเกินไป ${r.narrow_gaps} จุด` + (r.narrow_gap_min_mm != null ? ` (แคบสุด ${Number(r.narrow_gap_min_mm).toFixed(2)} มม.)` : '') + ' ดินอาจติด';
}

document.querySelector('.tabs').addEventListener('click', e => { const b = e.target.closest('button'); if (b) selectTab(b.dataset.tab); });
function selectTab(t) {
  document.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === t));
  document.querySelectorAll('.tab').forEach(el => el.hidden = el.id !== 'tab-' + t);
  if (t === 'model' && pendingModel) { loadModel(pendingModel); pendingModel = null; }
}

let pendingModel = null, renderer, scene, camera, controls, group;
function initViewer() {
  const el = $('#viewer');
  renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  renderer.setClearColor(0xf2eee7);
  el.appendChild(renderer.domElement);
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(35, 1, 1, 5000);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  scene.add(new THREE.HemisphereLight(0xffffff, 0xd8cfc2, 1.1));
  const d = new THREE.DirectionalLight(0xffffff, 1.4); d.position.set(80, -120, 200); scene.add(d);
  const resize = () => { const w = el.clientWidth, h = el.clientHeight; renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); };
  new ResizeObserver(resize).observe(el); resize();
  (function loop() { requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera); })();
}
function loadModel(j) {
  if (!renderer) initViewer();
  if (group) scene.remove(group);
  group = new THREE.Group(); scene.add(group);
  const loader = new STLLoader();
  const mat = new THREE.MeshStandardMaterial({ color: 0xd9cdb8, roughness: .75, metalness: 0 });
  const matH = new THREE.MeshStandardMaterial({ color: 0xa8957a, roughness: .7 });
  loader.load(j.stl + '?t=' + Date.now(), g => {
    g.computeVertexNormals();
    const m = new THREE.Mesh(g, mat); group.add(m);
    g.computeBoundingBox(); const bb = g.boundingBox, c = new THREE.Vector3(); bb.getCenter(c);
    const size = bb.getSize(new THREE.Vector3()).length();
    camera.up.set(0, 0, 1);
    camera.position.set(c.x + size * .55, c.y - size * .95, c.z + size * .9);
    controls.target.copy(c); controls.update();
    if (j.handle) loader.load(j.handle + '?t=' + Date.now(), h => {
      h.computeVertexNormals(); const hm = new THREE.Mesh(h, matH);
      hm.position.set(bb.max.x + 20, c.y, 0); group.add(hm);
    });
  });
}
syncMode();
syncImgType();
syncSimplify();

// ---- erase / draw pen (v1.4) -------------------------------------------------------------
const editor = (() => {
  const cv = $('#maskCanvas'), ctx = cv.getContext('2d', { willReadFrequently: false });
  const hist = new StrokeHistory();
  let base = null, cur = null, w = 0, h = 0;
  const tabBtn = document.querySelector('[data-tab=edit]');
  const cursor = $('#brushCursor');
  const gc = $('#gapCanvas'), gctx = gc.getContext('2d');
  let gaps = [], mmPerPx = 0;
  const drawGaps = () => {
    gctx.clearRect(0, 0, gc.width, gc.height);
    gctx.fillStyle = 'rgba(232,32,42,.75)'; gctx.strokeStyle = 'rgba(232,32,42,.9)'; gctx.lineWidth = Math.max(2, w / 400);
    for (const poly of gaps) {
      gctx.beginPath(); poly.forEach(([x, y], i) => i ? gctx.lineTo(x, y) : gctx.moveTo(x, y)); gctx.closePath(); gctx.fill(); gctx.stroke();
    }
  };
  const brushLabel = () => {
    const r = cv.getBoundingClientRect();
    const mm = mmPerPx && r.width ? brushToMask(brushPx(), r.width, w) * mmPerPx : 0;
    $('#brush_v').textContent = mm ? `${mm.toFixed(1)} มม.` : $('#brush').value;
  };
  const syncButtons = () => {
    $('#undo').disabled = !hist.canUndo; $('#redo').disabled = !hist.canRedo; $('#clearEdits').disabled = !hist.edited;
  };
  const redraw = () => { replay(ctx, base, hist.visible); if (cur) paintStroke(ctx, cur); };
  const brushPx = () => +$('#brush').value;
  $('#brush').addEventListener('input', brushLabel);
  function pos(e) { return toMaskXY(e.clientX, e.clientY, cv.getBoundingClientRect(), w, h); }
  function moveCursor(e) {
    const r = cv.getBoundingClientRect(), wr = $('#canvasWrap').getBoundingClientRect();
    cursor.style.display = 'block';
    cursor.style.left = (e.clientX - wr.left) + 'px'; cursor.style.top = (e.clientY - wr.top) + 'px';
    cursor.style.width = cursor.style.height = brushPx() + 'px';
    cursor.style.borderColor = state.pen === 'erase' ? '#a65b3a' : '';
  }
  cv.addEventListener('pointerdown', e => {
    if (!base || (e.button !== undefined && e.button !== 0)) return;
    e.preventDefault(); cv.setPointerCapture(e.pointerId);
    cur = { mode: state.pen, size: brushToMask(brushPx(), cv.getBoundingClientRect().width, w), points: [pos(e)] };
    redraw();
  });
  cv.addEventListener('pointermove', e => {
    moveCursor(e);
    if (!cur) return;
    const evs = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
    for (const ev of (evs.length ? evs : [e])) cur.points.push(pos(ev));
    redraw();
  });
  const end = () => { if (!cur) return; hist.push(cur); cur = null; redraw(); syncButtons(); };
  cv.addEventListener('pointerup', end); cv.addEventListener('pointercancel', end);
  cv.addEventListener('pointerleave', () => { cursor.style.display = 'none'; });
  $('#undo').addEventListener('click', () => { hist.undo(); redraw(); syncButtons(); });
  $('#redo').addEventListener('click', () => { hist.redo(); redraw(); syncButtons(); });
  $('#clearEdits').addEventListener('click', () => { hist.clear(); redraw(); syncButtons(); });
  $('#applyEdits').addEventListener('click', () => previewLines());
  document.addEventListener('keydown', e => {
    if ($('#tab-edit').hidden || e.target.matches('input[type=number],input[type=text]')) return;
    const k = e.key.toLowerCase();
    if ((e.metaKey || e.ctrlKey) && k === 'z') { e.preventDefault(); (e.shiftKey ? hist.redo() : hist.undo()); redraw(); syncButtons(); }
    else if ((e.metaKey || e.ctrlKey) && k === 'y') { e.preventDefault(); hist.redo(); redraw(); syncButtons(); }
    else if (k === 'e' || k === 'd') { const v = k === 'e' ? 'erase' : 'draw'; document.querySelector(`[data-name=pen] [data-v=${v}]`).click(); }
  });
  return {
    get edited() { return hist.edited; },
    reset(bgUrl) { hist.clear(); base = null; gaps = []; drawGaps(); $('#editBg').src = bgUrl; syncButtons(); },
    async setBase(url, mw, mh) {
      const img = new Image(); img.src = url + '?t=' + Date.now(); await img.decode();
      if (cv.width !== mw || cv.height !== mh) { cv.width = mw; cv.height = mh; }
      if (gc.width !== mw || gc.height !== mh) { gc.width = mw; gc.height = mh; }
      w = mw; h = mh; base = img; redraw();
    },
    setGaps(list, minGap, k) {
      gaps = list; mmPerPx = k || 0; drawGaps(); brushLabel();
      const n = $('#gapNote'); n.hidden = !list.length;
      n.textContent = list.length ? `สีแดง = ช่องแคบกว่า ${minGap} มม. ${list.length} จุด ลบเส้นให้ห่างหรือวาดถมให้ติดกัน แล้วกด "ดูเส้นที่ใช้"` : '';
    },
    showTab() { tabBtn.hidden = false; },
    hideTab() { tabBtn.hidden = true; if (!$('#tab-edit').hidden) selectTab('clay'); },
    maskFile() { return new Promise(res => cv.toBlob(b => res(new File([b], 'mask.png', { type: 'image/png' })), 'image/png')); },
    _hist: hist,
  };
})();
window.__stamper = { editor, state };
