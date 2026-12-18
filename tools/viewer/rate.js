// Rating page: one item at a time (blind: an opaque id and its blocks only), two 7-point Likert questions
// (likeness to the photographs, quality as part of a city) and a note; reference photographs per kind of item.
// Sets come from generator/judging/human.py: rate/<set>/index.json {"items": [{"id", "type"}]}, rate/<set>/<id>.*
// URL: rate.html?set=round1 (default) | round2 | elements
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { loadExport } from './blocks.js';

const $ = (id) => document.getElementById(id);
const q = new URLSearchParams(location.search);
const set = q.get('set') || 'round1';
$('set').value = set;
$('set').onchange = () => { location.search = `?set=${$('set').value}`; };
const say = (t) => { $('msg').textContent = t; };

const index = await fetch(`rate/${set}/index.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
if (!index) {
  say(set === 'round2' ? 'Round 2 is not made yet: it is made by the feedback step after round 1 is rated.'
    : `The set "${set}" is not made yet (generator/judging/human.py).`);
  throw new Error('no set');
}
// one store per set and version: a remade set (new houses under the same ids) starts empty
// likert7: the 0-10 scale of the first version is not mixed in
const store = `rate:barcelona:${set}:${index.version || ''}:likert7`;
const ratings = JSON.parse(localStorage.getItem(store) || '{}');   // id -> {likeness, quality, note}
const keep = () => localStorage.setItem(store, JSON.stringify(ratings));
const items = index.items;
const types = [...new Set(items.map((it) => it.type))];
const plural = (t) => ({ house: 'Houses', city: 'City centres', wall: 'Walls and gates', street: 'Streets',
  church: 'Churches', square: 'Squares', bridge: 'Bridges', aqueduct: 'Aqueduct' }[t] || t);
let type = types.includes(q.get('type')) ? q.get('type') : types[0], pos = 0;
if (q.get('pic') === '1') $('pic').checked = true;
const list = () => items.filter((it) => it.type === type);

// tabs, one per kind of item, with progress
const tabs = types.map((t) => {
  const b = document.createElement('button');
  b.setAttribute('role', 'tab');
  b.onclick = () => { type = t; pos = 0; show(); };
  $('tabs').append(b);
  return [t, b];
});
// two Likert questions, 7 points each, every point labelled; radio buttons (arrow keys move within a row)
const QS = {
  likeness: ['How much does this look like the Barcelona in the photographs?',
    ['Not at all', 'Very little', 'A little', 'Somewhat', 'Quite a lot', 'Very much', 'Exactly like it']],
  quality: ['How well made is it as part of a city (believable, usable, attractive)?',
    ['Very poor', 'Poor', 'Below average', 'Acceptable', 'Good', 'Very good', 'Excellent']],
};
let active = 'likeness';
const radios = {};
for (const [k, [text, labels]] of Object.entries(QS)) {
  const fs = document.createElement('fieldset');
  fs.className = 'likert';
  fs.dataset.q = k;
  fs.innerHTML = `<legend>${k === 'likeness' ? 'Q1 Likeness' : 'Q2 Quality'}: ${text}</legend>`;
  fs.onfocusin = fs.onclick = () => { active = k; mark(); };
  const row = document.createElement('div');
  row.className = 'row7';
  radios[k] = labels.map((lab, i) => {
    const l = document.createElement('label');
    l.innerHTML = `<input type="radio" name="${k}" value="${i + 1}"><b>${i + 1}</b><span>${lab}</span>`;
    l.firstChild.onchange = () => answer(k, i + 1);
    row.append(l);
    return l.firstChild;
  });
  fs.append(row);
  $('likert').append(fs);
}
const mark = () => document.querySelectorAll('.likert').forEach((f) => f.classList.toggle('active', f.dataset.q === active));
const done = (r) => r && r.likeness != null && r.quality != null;

// reference photographs (the same for every item of a kind): strip of thumbnails, click to enlarge
const photos = await fetch('rate/photos/barcelona/photos.json').then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
const credit = (p) => `${p.caption}. Photo: ${p.author}, ${p.licence}, <a href="${p.source}" target="_blank" rel="noopener">source</a>`;
function showPhotos() {
  const ps = photos[type] || [];
  $('photos').replaceChildren(...ps.map((p) => {
    const f = document.createElement('figure');
    f.innerHTML = `<button aria-label="Enlarge: ${p.caption}"><img src="rate/photos/barcelona/thumb_${p.file}" alt="${p.caption}"></button>`
      + `<figcaption>${credit(p)}</figcaption>`;
    f.querySelector('button').onclick = () => {
      $('lightimg').src = `rate/photos/barcelona/${p.file}`;
      $('lightimg').alt = p.caption;
      $('lightcap').innerHTML = credit(p);
      $('light').hidden = false;
      $('lightclose').focus();
    };
    return f;
  }));
  if (!ps.length) $('photos').textContent = 'No reference photographs for this kind.';
}
$('lightclose').onclick = $('light').onclick = (e) => { if (e.target.tagName !== 'A') $('light').hidden = true; };
$('credits').innerHTML = Object.entries(photos).flatMap(([t, ps]) => ps.map((p) => `<li>${plural(t)}: ${credit(p)}</li>`)).join('');

// 3D view (falls back to the front picture when WebGL is missing)
const view = $('view');
let renderer = null;
try {
  renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  view.prepend(renderer.domElement);
} catch (e) {
  $('pic').checked = $('pic').disabled = true;
}
const img = document.createElement('img');
img.alt = 'Front view of the item';
view.prepend(img);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xb9d3e8);
scene.add(new THREE.HemisphereLight(0xdde8ff, 0x6b5a40, 1.1));
const sun = new THREE.DirectionalLight(0xfff2dd, 2.0);
sun.position.set(-60, 200, -30);
scene.add(sun);
const camera = new THREE.PerspectiveCamera(45, 1, 0.5, 3000);
const controls = renderer ? new OrbitControls(camera, renderer.domElement) : null;
const box = new THREE.BoxGeometry(1, 1, 1);
box.translate(0.5, 0.5, 0.5);
const m4 = new THREE.Matrix4(), col = new THREE.Color();
let group = null, dirty = true, token = 0;

function mesh(count, mat, fill) {
  const m = new THREE.InstancedMesh(box, mat, Math.max(count, 1));
  m.count = count;
  fill(m);
  m.frustumCulled = false;
  return m;
}

function build(meta, a) {
  const { W, D, n } = meta, C = W * D;
  const g = new THREE.Group();
  for (const translucent of [false, true]) {
    const idx = [];
    for (let i = 0; i < n; i++) if ((meta.palette[a.c[i]][1] < 1) === translucent) idx.push(i);
    const mat = translucent ? new THREE.MeshLambertMaterial({ transparent: true, opacity: 0.5, depthWrite: false })
      : new THREE.MeshLambertMaterial();
    g.add(mesh(idx.length, mat, (m) => idx.forEach((k, j) => {
      m.setMatrixAt(j, m4.makeTranslation(a.x[k] - W / 2, a.y[k], a.z[k] - D / 2));
      m.setColorAt(j, col.set('#' + meta.palette[a.c[k]][0]));
    })));
  }
  let hmin = 255;
  for (let i = 0; i < C; i++) hmin = Math.min(hmin, a.cut[i]);
  g.add(mesh(C, new THREE.MeshLambertMaterial(), (m) => {
    for (let i = 0; i < C; i++) {
      const x = Math.floor(i / D), z = i % D;
      m.setMatrixAt(i, m4.makeScale(1, a.cut[i] - hmin + 4, 1).setPosition(x - W / 2, hmin - 3, z - D / 2));
      m.setColorAt(i, col.set('#' + meta.terrain_palette[a.tc[i]]));
    }
  }));
  return g;
}

function frame(meta, a) {
  const { W, D } = meta;
  const [cx, cy, cz] = meta.centre || [W / 2, 0, D / 2];
  let y0 = cy;
  if (!meta.centre) { y0 = 0; for (let i = 0; i < W * D; i++) y0 += a.h[i] / (W * D); }
  const top = meta.top ?? y0 + 20;
  const [fx, fz] = meta.front || [-0.6, 0.8];
  const r = Math.max(W, D, (top - y0) * 1.4) * (meta.centre ? 1.4 : 0.8);
  controls.target.set(cx - W / 2, (y0 + top) / 2, cz - D / 2);
  camera.position.set(cx - W / 2 + fx * r, (y0 + top) / 2 + r * 0.45, cz - D / 2 + fz * r);
  camera.far = r * 8;
  camera.updateProjectionMatrix();
  controls.update();
}

async function load(it) {
  const mine = ++token;
  img.src = `rate/${set}/${it.id}.png`;
  img.style.display = $('pic').checked ? 'block' : 'none';
  if (!renderer) return;
  renderer.domElement.style.display = $('pic').checked ? 'none' : 'block';
  const { meta, a } = await loadExport(`rate/${set}/${it.id}`);
  if (mine !== token) return;                 // the person moved on while this one loaded
  if (group) { scene.remove(group); group.traverse((o) => o.material?.dispose()); }
  group = build(meta, a);
  scene.add(group);
  frame(meta, a);
  dirty = true;
}

function resize() {
  if (!renderer) return;
  const { clientWidth: w, clientHeight: h } = view;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  dirty = true;
}
addEventListener('resize', resize);

const rated = (t) => items.filter((it) => (!t || it.type === t) && done(ratings[it.id])).length;
function show() {
  const L = list(), it = L[pos];
  tabs.forEach(([t, b]) => {
    const n = items.filter((x) => x.type === t).length;
    b.textContent = `${plural(t)} ${rated(t)}/${n}`;
    b.classList.toggle('on', t === type);
    b.setAttribute('aria-selected', t === type);
  });
  const r = ratings[it.id] || {};
  $('which').textContent = `${plural(type)}: ${pos + 1} / ${L.length}`;
  $('progress').textContent = `${rated()} of ${items.length} rated`;
  $('state').textContent = done(r) ? '(rated)' : r.likeness != null || r.quality != null ? '(one question left)' : '(not rated yet)';
  for (const k of Object.keys(QS)) radios[k].forEach((x, i) => { x.checked = r[k] === i + 1; });
  mark();
  $('note').value = r.note || '';
  $('back').disabled = pos === 0;
  $('next').disabled = pos === L.length - 1;
  load(it);
  if (it.type !== shownType) { shownType = it.type; showPhotos(); }
}
let shownType = null;
function answer(k, v) {
  const it = list()[pos];
  ratings[it.id] = { ...ratings[it.id], [k]: Math.max(1, Math.min(7, v)) };
  keep();
  if (k === 'likeness') active = 'quality';
  show();
}
const move = (d) => { pos = Math.max(0, Math.min(list().length - 1, pos + d)); show(); };
$('back').onclick = () => move(-1);
$('next').onclick = () => move(1);
$('nextun').onclick = () => {
  const k = items.findIndex((it) => !done(ratings[it.id]));
  if (k < 0) { say('Everything in this set is rated.'); return; }
  type = items[k].type;
  pos = list().indexOf(items[k]);
  show();
};
$('note').oninput = () => {
  const it = list()[pos];
  ratings[it.id] = { ...ratings[it.id], note: $('note').value };
  keep();
};
$('pic').onchange = () => show();
$('clear').onclick = () => {
  if (!confirm('Clear every rating of this set in this browser?')) return;
  for (const k of Object.keys(ratings)) delete ratings[k];
  keep();
  show();
};
addEventListener('keydown', (e) => {
  if (!$('light').hidden) { if (e.key === 'Escape') $('light').hidden = true; return; }
  if (e.target === $('note')) { if (e.key === 'Escape') $('note').blur(); return; }
  if (e.altKey || e.ctrlKey || e.metaKey || e.target.tagName === 'SELECT') return;
  if (e.target.type === 'radio' && e.key.startsWith('Arrow')) return;     // the browser moves within the row
  if (e.key === 'ArrowLeft') move(-1);
  else if (e.key === 'ArrowRight') move(1);
  else if (/^[1-7]$/.test(e.key)) answer(active, +e.key);
  else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { active = active === 'likeness' ? 'quality' : 'likeness'; mark(); }
  else if (e.key === 'n' || e.key === 'N') $('note').focus();
  else return;
  e.preventDefault();
});

const cell = (s) => (/[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
const csv = () => 'id,type,likeness,quality,note\n' + items.filter((it) => done(ratings[it.id]))
  .map((it) => { const r = ratings[it.id]; return [it.id, it.type, r.likeness, r.quality, cell(r.note || '')].join(','); })
  .join('\n') + '\n';
const fileName = `human_ratings_barcelona_${set}.csv`;
$('download').onclick = () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv()], { type: 'text/csv' }));
  a.download = fileName;
  a.click();
  say(`Downloaded ${fileName} (${rated()} ratings). Put it in results/ and run the command under "Keyboard and how to save".`);
};
// local server: POST the CSV, then poll GET /status while the feedback step runs in the background
async function poll() {
  for (;;) {
    await new Promise((ok) => setTimeout(ok, 5000));
    const j = await fetch('/status').then((r) => r.json()).catch(() => null);
    if (!j) { say('Lost the local server while the step was running.'); return; }
    if (j.state !== 'running') { say(`${j.state === 'done' ? 'Finished' : 'FAILED'}.\n\n${j.summary}`); return; }
    say(`${$('msg').textContent.split(' (')[0]} (still running, checked ${new Date().toLocaleTimeString()}) ...`);
  }
}
$('save').onclick = async () => {
  if (!rated()) { say('Nothing rated yet (an item needs both answers).'); return; }
  if (rated() < items.length && !confirm(`Only ${rated()} of ${items.length} are rated. Save and run the feedback step now?`)) return;
  $('save').disabled = true;
  try {
    const r = await fetch(`/ratings?set=${set}`, { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: csv() });
    const t = await r.text();
    if (!r.ok) throw new Error(r.status === 404 || r.status === 405 || r.status === 501 ? 'no local server' : t);
    const j = JSON.parse(t);
    say(`Saved to ${j.written}.` + (j.running ? ` Running the feedback step` + (set === 'round1' ? ' (about 10 minutes)' : '') : ''));
    if (j.running) await poll();
  } catch (e) {
    say(`Could not save (${e.message}). On GitHub Pages use "Download ratings"; locally run python3 tools/rate_server.py.`);
  } finally {
    $('save').disabled = false;
  }
};

if (renderer) {
  controls.addEventListener('change', () => { dirty = true; });
  controls.enableDamping = true;
  renderer.setAnimationLoop(() => {
    const moved = controls.update();
    if (!(moved || dirty)) return;
    dirty = false;
    renderer.render(scene, camera);
  });
}
resize();
show();
window.rateReady = true;
