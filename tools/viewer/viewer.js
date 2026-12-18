// Build viewer: plays back a city's blocks in build order (data from tools/export_viewer.py).
// URL: #florence/gdmc23_04 (city/map; #florence alone is gotic256) or ?data=barcelona_gotic256_s0  &t=0.5 (start at this fraction of the build)  &play=0
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';

const q = new URLSearchParams(location.search);
const $ = (id) => document.getElementById(id);
// which build: #city/map (#florence alone means gotic256), or ?data=florence_gotic256_s0; the pickers set the hash
const index = await fetch('data/index.json').then((r) => (r.ok ? r.json() : [])).catch(() => []);
const [hc, hm] = decodeURIComponent(location.hash.slice(1)).split('/');
let city = hc || 'barcelona', map = hm || 'gotic256';
const name = q.get('data') || `${city}_${map}_s0`;
if (q.get('data')) [, city, map] = name.match(/^([^_]+)_(.+)_s\d+$/) || [, city, map];
const label = (c) => c[0].toUpperCase() + c.slice(1) + (c === 'split' ? ' (held out)' : '');
const fill = (sel, items, value) => {
  sel.replaceChildren(...items.map(([v, text]) => new Option(text, v, false, v === value)));
};
const go = () => { location.hash = `${$('city').value}/${$('map').value}`; location.reload(); };
fill($('city'), [...new Set([city, ...index.map((e) => e.city)])].map((c) => [c, label(c)]), city);
fill($('map'), [...new Set([map, ...index.filter((e) => e.city === city).map((e) => e.map)])]
  .map((m) => [m, index.find((e) => e.city === city && e.map === m)?.error ? `${m} (failed)` : m]), map);
$('city').onchange = $('map').onchange = go;
const entry = index.find((e) => e.city === city && e.map === map);
if (entry?.error) {
  $('stage').textContent = entry.skipped ? `${map} is not exported` : `The build of ${label(city)} failed on ${map}`;
  $('count').textContent = `(${entry.error})`;
  throw new Error(entry.error);
}

const meta = await (await fetch(`data/${name}.json`)).json();
// data/<name>.bin.gz; GitHub Pages and http.server send it as application/gzip without Content-Encoding, but a
// server that adds Content-Encoding: gzip hands over the bytes already unpacked: check the gzip magic number
let res = await fetch(`data/${name}.bin.gz`), buf;
if (!res.ok) res = await fetch(`data/${name}.bin`);
buf = await res.arrayBuffer();
const head = new Uint8Array(buf, 0, 2);
if (head[0] === 0x1f && head[1] === 0x8b && buf.byteLength !== meta.bytes)
  buf = await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
const { W, D, n } = meta;
const C = W * D;
let o = 0;
const u8 = (len) => { const a = new Uint8Array(buf, o, len); o += len; return a; };
const bx = u8(n), by = u8(n), bz = u8(n), bc = u8(n);
const th = u8(C), tc = u8(C), tcut = u8(C), hw = u8(C);
const tcutAt = new Uint32Array(buf.slice(o, o + 4 * C));

// scene
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.prepend(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xb9d3e8);
scene.fog = new THREE.Fog(0xb9d3e8, 300, 700);
let hmin = 255;
for (let i = 0; i < C; i++) hmin = Math.min(hmin, th[i]);
const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 0.5, 2000);
// look at the Roman core ('core': x, z, width, depth) from a distance scaled to the map (views set for 256 x 256)
const S = Math.max(W, D) / 256;
const [cx, cz, cw, cd] = meta.core;
let hcore = 0;
for (let x = cx; x < cx + cw; x++) for (let z = cz; z < cz + cd; z++) hcore += th[x * D + z] / (cw * cd);
camera.position.set(-140 * S, hcore + 140 * S, 170 * S);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(cx + cw / 2 - W / 2, hcore + 10, cz + cd / 2 - D / 2);
controls.enableDamping = true;
controls.autoRotateSpeed = 0.6;
controls.update();
scene.add(new THREE.HemisphereLight(0xdde8ff, 0x6b5a40, 1.1));
const sun = new THREE.DirectionalLight(0xfff2dd, 2.0);
sun.position.set(-120, hmin + 220, -60);
sun.target.position.set(0, hmin, 0);
Object.assign(sun.shadow.camera, { left: -180 * S, right: 180 * S, top: 180 * S, bottom: -180 * S, near: 10, far: 600 });
sun.shadow.mapSize.set(4096, 4096);
scene.add(sun, sun.target);

const box = new THREE.BoxGeometry(1, 1, 1);
box.translate(0.5, 0.5, 0.5);
const m4 = new THREE.Matrix4(), col = new THREE.Color();

// blocks: one InstancedMesh for opaque and one for translucent colours, both in build order,
// so "show the first t blocks" is just mesh.count
function blockMesh(translucent) {
  const idx = [];
  for (let i = 0; i < n; i++) if ((meta.palette[bc[i]][1] < 1) === translucent) idx.push(i);
  const mat = translucent
    ? new THREE.MeshLambertMaterial({ transparent: true, opacity: 0.5, depthWrite: false })
    : new THREE.MeshLambertMaterial();
  const mesh = new THREE.InstancedMesh(box, mat, Math.max(idx.length, 1));
  idx.forEach((g, j) => {
    m4.makeTranslation(bx[g] - W / 2, by[g], bz[g] - D / 2);
    mesh.setMatrixAt(j, m4);
    mesh.setColorAt(j, col.set('#' + meta.palette[bc[g]][0]));
  });
  mesh.castShadow = !translucent;
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  mesh.userData.idx = Int32Array.from(idx);
  scene.add(mesh);
  return mesh;
}
const meshes = [blockMesh(false), blockMesh(true)];

// terrain: one column per map cell, from below the lowest ground up to its height (dropped when the build cuts it)
const base = hmin - 4;
const terrain = new THREE.InstancedMesh(box, new THREE.MeshLambertMaterial(), C);
terrain.receiveShadow = true;
terrain.frustumCulled = false;
for (let i = 0; i < C; i++) terrain.setColorAt(i, col.set('#' + meta.terrain_palette[tc[i]]));
scene.add(terrain);
const waterIdx = [];
for (let i = 0; i < C; i++) if (tc[i] === 2) waterIdx.push(i);
const water = new THREE.InstancedMesh(box, new THREE.MeshLambertMaterial({ color: 0x2f5fd0, transparent: true, opacity: 0.6, depthWrite: false }), Math.max(waterIdx.length, 1));
waterIdx.forEach((i, j) => {
  const x = Math.floor(i / D), z = i % D;
  m4.makeScale(1, 0.9, 1).setPosition(x - W / 2, hw[i], z - D / 2);
  water.setMatrixAt(j, m4);
});
water.frustumCulled = false;
scene.add(water);
const tState = new Int8Array(C).fill(-1);   // 0: original height, 1: cut
function setTerrain(t) {
  for (let i = 0; i < C; i++) {
    const cut = tcutAt[i] < t ? 1 : 0;
    if (cut === tState[i]) continue;
    tState[i] = cut;
    const top = cut ? tcut[i] : th[i];
    const x = Math.floor(i / D), z = i % D;
    m4.makeScale(1, top - base + 1, 1).setPosition(x - W / 2, base, z - D / 2);
    terrain.setMatrixAt(i, m4);
  }
  terrain.instanceMatrix.needsUpdate = true;
}

// timeline
const upper = (a, t) => { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] < t) lo = m + 1; else hi = m; } return lo; };
let t = Math.round((parseFloat(q.get('t')) || 0) * n), playing = q.get('play') !== '0', shown = -1;
const scrub = $('scrub');
scrub.max = n;
const stageBtns = meta.stages.map((s, k) => {
  const end = k + 1 < meta.stages.length ? meta.stages[k + 1].start : n;
  const b = document.createElement('button');
  b.textContent = `${s.name} (${(end - s.start).toLocaleString()})`;
  b.disabled = end === s.start;
  b.onclick = () => { t = s.start; playing = true; };
  $('stages').append(b);
  return b;
});
const allBtn = document.createElement('button');
allBtn.textContent = 'Finished city';
allBtn.onclick = () => { t = n; playing = false; };
$('stages').append(allBtn);
function show(tt) {
  const t = Math.max(0, Math.min(n, Math.round(tt)));
  if (t === shown) return;
  shown = t;
  for (const mesh of meshes) mesh.count = upper(mesh.userData.idx, t);
  setTerrain(t);
  scrub.value = t;
  let k = 0;
  while (k + 1 < meta.stages.length && meta.stages[k + 1].start <= Math.min(t, n - 1)) k++;
  stageBtns.forEach((b, j) => b.classList.toggle('on', j === k));
  $('stage').textContent = t >= n ? 'Finished city' : t === 0 ? 'Bare terrain' : meta.stages[k].name;
  $('count').textContent = `${t.toLocaleString()} / ${n.toLocaleString()} blocks`;
}
const speed = () => 10 ** parseFloat($('speed').value);   // blocks per second
const playBtn = $('play');
playBtn.onclick = () => { if (t >= n) t = 0; playing = !playing; };
scrub.oninput = () => { playing = false; t = +scrub.value; };
$('tour').onchange = (e) => { controls.autoRotate = e.target.checked; };
$('shadows').onchange = (e) => {
  renderer.shadowMap.enabled = sun.castShadow = e.target.checked;
  scene.traverse((x) => { if (x.material) x.material.needsUpdate = true; });
  dirty = true;
};
addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
  dirty = true;
});

let last = performance.now(), frames = 0, fpsT = last, dirty = true, drawn = -1;
controls.addEventListener('change', () => { dirty = true; });
renderer.setAnimationLoop((now) => {
  const dt = Math.min(0.1, (now - last) / 1000);
  last = now;
  if (playing) { t += speed() * dt; if (t >= n) { t = n; playing = false; } }
  show(t);
  playBtn.textContent = playing ? 'Pause' : 'Play';
  $('speedval').textContent = `${Math.round(speed()).toLocaleString()} blocks/s`;
  if (now - fpsT > 1000) {      // frames drawn in the last second (low when idle: it draws only on change)
    $('fps').textContent = `${frames} fps`;
    window.fps = frames;
    frames = 0;
    fpsT = now;
  }
  const moved = controls.update();
  if (!(moved || dirty || shown !== drawn)) return;
  dirty = false;
  drawn = shown;
  renderer.render(scene, camera);
  window.drawn = drawn;
  frames++;
});
window.viewerReady = true;
