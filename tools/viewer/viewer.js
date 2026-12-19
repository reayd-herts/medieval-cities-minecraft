// Build viewer: plays back a city's blocks in build order (data from tools/export_viewer.py).
// URL: #florence/gdmc23_04 (city/map; #florence alone is gotic256) or ?data=barcelona_gotic256_s0  &t=0.5 (start at this fraction of the build)  &play=0
//      &go=cathedral (MSCAI-33: a place of the entry's "poi", poi.js: sets &win and &cam; the "Go to" menu)
//      &win=x0,z0,w,d (MSCAI-32: only this window of the map, in map cells; &cam stays in map cells)
//      &cubes=1 (every block a full cube, as before MSCAI-27)  &tex=0 (flat colours, not the textures)  &cam=x,y,z,tx,ty,tz (camera and target, map cells: x, height, z)
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { blockMeshes, crop, loadAtlas, loadExport, setTextures, setTiles, tex, texturise } from './blocks.js';
import { places, view } from './poi.js';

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
  .map((m) => {
    const e = index.find((x) => x.city === city && x.map === m);
    return [m, e?.error ? `${m} (failed)` : e?.label ? `${m} (${e.label})` : m];   // MSCAI-32: "2x" builds
  }), map);
$('city').onchange = $('map').onchange = go;
const entry = index.find((e) => e.city === city && e.map === map);
if (entry?.error) {
  $('stage').textContent = entry.skipped ? `${map} is not exported` : `The build of ${label(city)} failed on ${map}`;
  $('count').textContent = `(${entry.error})`;
  throw new Error(entry.error);
}

// MSCAI-33: "Go to": a landmark, the forum, a gate, the aqueduct's source or castellum, the largest square
const spots = places(entry);
$('goto').replaceChildren(new Option('Go to...', ''), new Option('Whole city', 'city'),
  ...spots.map((pl) => new Option(pl.name, pl.key, false, pl.key === q.get('go'))));
$('goto').onchange = () => {
  const k = $('goto').value;
  if (!k) return;
  const u = new URLSearchParams({ ...(q.get('data') ? { data: q.get('data') } : {}), t: 1, play: 0 });
  if (k !== 'city') u.set('go', k);
  location.search = u.toString();
};
const [whole, atlas] = await Promise.all([loadExport(`data/${name}`), loadAtlas()]).catch((err) => {
  $('stage').textContent = `${map}: the export is not here (2x builds are local only: python3 tools/export_viewer.py --bpm2 ${city} ${map})`;
  throw err;
});
const spot = spots.find((pl) => pl.key === q.get('go'));
if (spot && !q.get('win')) {
  const { W: W0, D: D0 } = whole.meta;
  const v = view(spot, W0, D0, (x, z) => whole.a.h[Math.min(W0 - 1, Math.max(0, x)) * D0 + Math.min(D0 - 1, Math.max(0, z))],
    spots.filter((pl) => pl !== spot && pl.front).map((pl) => pl.box));
  q.set('win', v.win.join(','));
  if (!q.get('cam')) q.set('cam', v.cam.join(','));
}
const win = q.get('win') ? q.get('win').split(',').map(Number) : null;
const { meta, a } = win ? crop(whole.meta, whole.a, ...win) : whole;
const { W, D, n } = meta;
const C = W * D;
const { x: bx, y: by, z: bz, c: bc, h: th, tc, cut: tcut, hw, cutAt: tcutAt } = a;

// scene
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.prepend(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xb9d3e8);
scene.fog = new THREE.Fog(0xb9d3e8, 300 * Math.max(W, D) / 256, 700 * Math.max(W, D) / 256);
let hmin = 255;
for (let i = 0; i < C; i++) hmin = Math.min(hmin, th[i]);
const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 0.5, 2000 * Math.max(1, Math.max(W, D) / 256));
// look at the Roman core ('core': x, z, width, depth) from a distance scaled to the map (views set for 256 x 256)
const S = Math.max(W, D) / 256;
const [cx, cz, cw, cd] = meta.core;
let hcore = 0;
for (let x = cx; x < cx + cw; x++) for (let z = cz; z < cz + cd; z++) hcore += th[x * D + z] / (cw * cd);
camera.position.set(-140 * S, hcore + 140 * S, 170 * S);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(cx + cw / 2 - W / 2, hcore + 10, cz + cd / 2 - D / 2);
if (q.get('cam')) {
  const [px, py, pz, tx, ty, tz] = q.get('cam').split(',').map(Number);
  const [ox, oz] = win || [0, 0];
  camera.position.set(px - ox - W / 2, py, pz - oz - D / 2);
  controls.target.set(tx - ox - W / 2, ty, tz - oz - D / 2);
}
controls.enableDamping = true;
controls.autoRotateSpeed = 0.6;
controls.update();
scene.add(new THREE.HemisphereLight(0xdde8ff, 0x6b5a40, 1.1));
const sun = new THREE.DirectionalLight(0xfff2dd, 2.0);
sun.position.set(-120 * S, hmin + 220 * S, -60 * S);
sun.target.position.set(0, hmin, 0);
Object.assign(sun.shadow.camera, { left: -180 * S, right: 180 * S, top: 180 * S, bottom: -180 * S, near: 10, far: 600 * S });
sun.shadow.mapSize.set(4096, 4096);
scene.add(sun, sun.target);

const box = new THREE.BoxGeometry(1, 1, 1);
box.translate(0.5, 0.5, 0.5);
const m4 = new THREE.Matrix4(), col = new THREE.Color();

// blocks: one InstancedMesh per shape (opaque and translucent apart), each in build order (blocks.js)
const meshes = blockMeshes(meta, a, q.get('cubes') === '1');
scene.add(...meshes);

// terrain: one column per map cell, from below the lowest ground up to its height (dropped when the build cuts it)
const base = hmin - 4;
const terrain = new THREE.InstancedMesh(box, texturise(new THREE.MeshLambertMaterial()), C);
terrain.receiveShadow = true;
terrain.frustumCulled = false;
for (let i = 0; i < C; i++) terrain.setColorAt(i, col.set('#' + meta.terrain_palette[tc[i]]));
if (atlas) setTiles(terrain, Array.from(tc, (k) => atlas.terrain[k]));
scene.add(terrain);
const waterIdx = [];
for (let i = 0; i < C; i++) if (tc[i] === 2) waterIdx.push(i);
const water = new THREE.InstancedMesh(box, texturise(new THREE.MeshLambertMaterial({ color: 0x2f5fd0, transparent: true, opacity: 0.6, depthWrite: false }), true), Math.max(waterIdx.length, 1));
if (atlas) setTiles(water, Array.from({ length: water.count }, () => Array(4).fill(atlas.water)));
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
// textures or flat colours (no atlas: the checkbox is hidden)
$('texrow').hidden = !tex.atlas;
$('tex').checked = q.get('tex') !== '0';
($('tex').onchange = () => { setTextures($('tex').checked); dirty = true; })();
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
  window.renderInfo = { ...renderer.info.render, meshes: meshes.length };
  frames++;
});
window.viewerReady = true;
