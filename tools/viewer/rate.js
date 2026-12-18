// Rating page: one item at a time (blind: an opaque id and its blocks only), score 0-10 and a note.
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
const store = `rate:barcelona:${set}:${index.version || ''}`;
const ratings = JSON.parse(localStorage.getItem(store) || '{}');   // id -> {score, note}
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
// score buttons 0-10
const scoreBtns = [...Array(11).keys()].map((s) => {
  const b = document.createElement('button');
  b.textContent = s;
  b.setAttribute('aria-pressed', 'false');
  b.onclick = () => setScore(s);
  $('scores').append(b);
  return b;
});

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

const rated = (t) => items.filter((it) => (!t || it.type === t) && ratings[it.id]?.score != null).length;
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
  $('state').textContent = r.score == null ? '(not rated yet)' : `(your score: ${r.score})`;
  scoreBtns.forEach((b, s) => { b.classList.toggle('on', s === r.score); b.setAttribute('aria-pressed', s === r.score); });
  $('note').value = r.note || '';
  $('back').disabled = pos === 0;
  $('next').disabled = pos === L.length - 1;
  load(it);
}
function setScore(s) {
  const it = list()[pos];
  ratings[it.id] = { ...ratings[it.id], score: Math.max(0, Math.min(10, s)) };
  keep();
  show();
}
const move = (d) => { pos = Math.max(0, Math.min(list().length - 1, pos + d)); show(); };
$('back').onclick = () => move(-1);
$('next').onclick = () => move(1);
$('nextun').onclick = () => {
  const k = items.findIndex((it) => ratings[it.id]?.score == null);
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
  if (e.target === $('note')) { if (e.key === 'Escape') $('note').blur(); return; }
  if (e.altKey || e.ctrlKey || e.metaKey || e.target.tagName === 'SELECT') return;
  const cur = ratings[list()[pos].id]?.score;
  if (e.key === 'ArrowLeft') move(-1);
  else if (e.key === 'ArrowRight') move(1);
  else if (/^[0-9]$/.test(e.key)) setScore(+e.key);
  else if (e.key === 't' || e.key === 'T') setScore(10);
  else if (e.key === 'ArrowUp') setScore((cur ?? 5) + 1);
  else if (e.key === 'ArrowDown') setScore((cur ?? 5) - 1);
  else if (e.key === 'n' || e.key === 'N') $('note').focus();
  else return;
  e.preventDefault();
});

const cell = (s) => (/[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
const csv = () => 'id,type,score,note\n' + items.filter((it) => ratings[it.id]?.score != null)
  .map((it) => [it.id, it.type, ratings[it.id].score, cell(ratings[it.id].note || '')].join(',')).join('\n') + '\n';
const fileName = `human_ratings_barcelona_${set}.csv`;
$('download').onclick = () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv()], { type: 'text/csv' }));
  a.download = fileName;
  a.click();
  say(`Downloaded ${fileName} (${rated()} ratings). Put it in results/ and run the command under "Keyboard and how to save".`);
};
$('save').onclick = async () => {
  if (!rated()) { say('Nothing rated yet.'); return; }
  if (rated() < items.length && !confirm(`Only ${rated()} of ${items.length} are rated. Save and run the feedback step now?`)) return;
  $('save').disabled = true;
  say(`Saving ${rated()} ratings and running the feedback step` + (set === 'round1' ? ' (about 10 minutes) ...' : ' ...'));
  try {
    const r = await fetch(`/ratings?set=${set}`, { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: csv() });
    const t = await r.text();
    if (!r.ok) throw new Error(r.status === 404 || r.status === 405 || r.status === 501 ? 'no local server' : t);
    const j = JSON.parse(t);
    say(`Saved to ${j.written}.\n\n${j.summary || ''}`);
  } catch (e) {
    say(`Could not save or no answer (${e.message}). If the local server is running the ratings may already be in results/ and the step may still be running: see the server's window. On GitHub Pages use "Download ratings"; locally run python3 tools/rate_server.py.`);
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
