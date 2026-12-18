// Shared by viewer.js and rate.js: read one export of tools/export_viewer.py (<base>.json and <base>.bin.gz)
// and turn its blocks into instanced meshes, flat-coloured or (MSCAI-30) with the Minecraft textures of
// textures/atlas.png when tools/texture_atlas.py made one locally (it is never committed: Mojang's textures).
import * as THREE from 'three';

// ---- textures: one 16 x 16 layer per tile in a texture array (mipmaps without bleeding between tiles)
export const tex = { atlas: null, want: true, uniforms: { useTex: { value: 0 }, atlas: { value: null } } };
const NONE = [65535, 65535, 65535, 65535];
let atlasLoad = null;
// resolves to the atlas description, or null (no atlas: flat colours only)
export function loadAtlas() {
  atlasLoad ??= (async () => {
    const base = new URL('./textures/', import.meta.url);
    const res = await fetch(new URL('atlas.json', base));
    if (!res.ok) return null;
    const A = await res.json();
    const img = await createImageBitmap(await (await fetch(new URL('atlas.png', base))).blob(),
      { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    const cv = new OffscreenCanvas(img.width, img.height);
    const cx = cv.getContext('2d');
    cx.drawImage(img, 0, 0);
    const px = cx.getImageData(0, 0, img.width, img.height).data, n = A.tiles.length, T = A.tile;
    const data = new Uint8Array(T * T * 4 * n);
    for (let k = 0; k < n; k++) {
      const x0 = (k % A.cols) * T, y0 = Math.floor(k / A.cols) * T;
      for (let r = 0; r < T; r++)
        data.set(px.subarray(((y0 + r) * img.width + x0) * 4, ((y0 + r) * img.width + x0 + T) * 4), (k * T + r) * T * 4);
    }
    const t = new THREE.DataArrayTexture(data, T, T, n);
    Object.assign(t, { magFilter: THREE.NearestFilter, minFilter: THREE.LinearMipmapLinearFilter,
      generateMipmaps: true, colorSpace: THREE.SRGBColorSpace, needsUpdate: true });
    tex.uniforms.atlas.value = t;
    tex.uniforms.useTex.value = tex.want ? 1 : 0;
    tex.atlas = A;
    return A;
  })().catch((e) => { console.warn('no texture atlas, flat colours', e); return null; });
  return atlasLoad;
}
export function setTextures(on) { tex.want = on; tex.uniforms.useTex.value = on && tex.atlas ? 1 : 0; }

// Teach a Lambert material the atlas: per instance `tiles` (top, side, bottom, side below the top block; 65535 =
// flat colour). The texel is picked from the fragment's position inside its block (sixteenths = texture pixels),
// so slabs, stairs and panes show the part of the texture they cover, as in the game; scaled terrain columns
// repeat it per block. Opaque materials drop clear texels (leaves, bars), translucent ones take the texel's alpha.
export function texturise(mat, translucent = false) {
  if (!tex.atlas) return mat;
  if (translucent) mat.defines = { TEX_TRANSLUCENT: '' };
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, tex.uniforms);
    const decl = 'varying vec4 vTiles; varying vec3 vLocal; varying vec3 vNrm; varying float vHeight;';
    sh.vertexShader = sh.vertexShader.replace('#include <common>', `#include <common>
attribute vec4 tiles; ${decl}`).replace('#include <begin_vertex>', `#include <begin_vertex>
vTiles = tiles; vNrm = normal; vLocal = position; vHeight = 1.0;
#ifdef USE_INSTANCING
vLocal = mat3(instanceMatrix) * position; vHeight = length(instanceMatrix[1].xyz);
#endif`);
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
uniform float useTex; uniform highp sampler2DArray atlas; ${decl}`).replace('#include <color_fragment>', `#include <color_fragment>
if (useTex > 0.5 && vTiles.x < 65000.0) {
  vec3 p = vLocal, nn = normalize(vNrm);
  float layer; vec2 st;
  if (abs(nn.y) > 0.5) { layer = nn.y > 0.0 ? vTiles.x : vTiles.z; st = vec2(fract(p.x), fract(p.z)); }
  else {
    layer = p.y < vHeight - 1.0 ? vTiles.w : vTiles.y;
    float u = abs(nn.x) > 0.5 ? -sign(nn.x) * p.z : sign(nn.z) * p.x;
    st = vec2(fract(u), 1.0 - fract(p.y));
  }
  vec4 texel = texture(atlas, vec3(st, floor(layer + 0.5)));
#ifdef TEX_TRANSLUCENT
  diffuseColor = texel;
#else
  if (texel.a < 0.5) discard;
  diffuseColor.rgb = texel.rgb;
#endif
}`);
  };
  return mat;
}

// tiles per instance: list[i] = [top, side, bottom, side below]
export function setTiles(mesh, list) {
  const arr = new Uint16Array(list.length * 4);
  list.forEach((t, i) => arr.set(t || NONE, i * 4));
  mesh.geometry.setAttribute('tiles', new THREE.InstancedBufferAttribute(arr, 4));
}

// GitHub Pages and http.server send the .bin.gz as application/gzip without Content-Encoding, but a server that
// adds Content-Encoding: gzip hands over the bytes already unpacked: check the gzip magic number.
export async function loadExport(base) {
  const meta = await (await fetch(`${base}.json`)).json();
  let res = await fetch(`${base}.bin.gz`);
  if (!res.ok) res = await fetch(`${base}.bin`);
  let buf = await res.arrayBuffer();
  const head = new Uint8Array(buf, 0, 2);
  if (head[0] === 0x1f && head[1] === 0x8b && buf.byteLength !== meta.bytes)
    buf = await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const { n, W, D } = meta;
  const C = W * D;
  let o = 0;
  const u8 = (len) => { const a = new Uint8Array(buf, o, len); o += len; return a; };
  // format 3 (maps over 256): x and z uint16 little-endian, then y; before: uint8 x, y, z
  const u16 = (len) => { const a = new Uint16Array(buf.slice(o, o + 2 * len)); o += 2 * len; return a; };
  const a = (meta.version || 1) >= 3 ? { x: u16(n), z: u16(n), y: u8(n) } : { x: u8(n), y: u8(n), z: u8(n) };
  Object.assign(a, { c: u8(n), h: u8(C), tc: u8(C), cut: u8(C), hw: u8(C) });
  a.cutAt = new Uint32Array(buf.slice(o, o + 4 * C));
  return { meta, a };
}

// one geometry from boxes [x0, y0, z0, x1, y1, z1] in sixteenths of a block (export format version 2)
function boxesGeometry(boxes) {
  const pos = [], nor = [], idx = [];
  for (const [x0, y0, z0, x1, y1, z1] of boxes) {
    const g = new THREE.BoxGeometry((x1 - x0) / 16, (y1 - y0) / 16, (z1 - z0) / 16);
    g.translate((x0 + x1) / 32, (y0 + y1) / 32, (z0 + z1) / 32);
    const base = pos.length / 3;
    pos.push(...g.attributes.position.array);
    nor.push(...g.attributes.normal.array);
    for (const i of g.index.array) idx.push(base + i);
    g.dispose();
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  out.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  out.setIndex(idx);
  return out;
}

// One InstancedMesh per (shape, opaque or translucent), each holding its blocks in build order
// (mesh.userData.idx, ascending), so "show the first t blocks" is mesh.count per mesh.
// cubes: draw every block as a full cube (as before format version 2). Textured when loadAtlas() has resolved.
export function blockMeshes(meta, a, cubes = false) {
  const { W, D, n } = meta;
  const shapes = meta.shapes || [[[0, 0, 0, 16, 16, 16]]];
  const groups = new Map();
  for (let i = 0; i < n; i++) {
    const p = meta.palette[a.c[i]];
    const key = (cubes ? 0 : p[2] || 0) * 2 + (p[1] < 1 ? 1 : 0);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(i);
  }
  const mats = [texturise(new THREE.MeshLambertMaterial()),
    texturise(new THREE.MeshLambertMaterial({ transparent: true, opacity: 0.5, depthWrite: false }), true)];
  const m4 = new THREE.Matrix4(), col = new THREE.Color();
  // tiles per palette entry; a door's upper half (same colour as the block below it) takes the upper tile
  const A = tex.atlas, ptiles = meta.palette.map((p) => A && A.by_colour[p[0]]);
  const at = new Map();
  const pos = (x, y, z) => (x * 256 + y) * 65536 + z;
  if (A) for (let i = 0; i < n; i++) { const t = ptiles[a.c[i]]; if (t && t[3] !== t[1]) at.set(pos(a.x[i], a.y[i], a.z[i]), meta.palette[a.c[i]][0]); }
  const tilesOf = (g) => {
    const t = ptiles[a.c[g]];
    if (!t) return null;
    const up = t[3] !== t[1] && at.get(pos(a.x[g], a.y[g] - 1, a.z[g])) === meta.palette[a.c[g]][0];
    return [t[0], up ? t[3] : t[1], t[2], up ? t[3] : t[1]];
  };
  return [...groups].map(([key, idx]) => {
    const translucent = key & 1;
    const mesh = new THREE.InstancedMesh(boxesGeometry(shapes[key >> 1]), mats[translucent], idx.length);
    idx.forEach((g, j) => {
      mesh.setMatrixAt(j, m4.makeTranslation(a.x[g] - W / 2, a.y[g], a.z[g] - D / 2));
      mesh.setColorAt(j, col.set('#' + meta.palette[a.c[g]][0]));
    });
    if (A) setTiles(mesh, Array.from(idx, tilesOf));
    mesh.castShadow = !translucent;
    mesh.receiveShadow = true;
    mesh.frustumCulled = false;
    mesh.userData.idx = Int32Array.from(idx);
    return mesh;
  });
}

// MSCAI-32: a window of an export (x0, z0, w, d in map cells), for builds too large to draw whole in a slow browser:
// the blocks and columns inside it, shifted to start at 0; stage starts and the terrain cut indices re-counted.
export function crop(meta, a, x0, z0, w, d) {
  const { n, D } = meta;
  w = Math.min(w, meta.W - x0);
  d = Math.min(d, D - z0);
  const keep = [];
  const before = new Uint32Array(n + 1);          // kept blocks before index i
  for (let i = 0; i < n; i++) {
    const inside = a.x[i] >= x0 && a.x[i] < x0 + w && a.z[i] >= z0 && a.z[i] < z0 + d;
    before[i + 1] = before[i] + (inside ? 1 : 0);
    if (inside) keep.push(i);
  }
  const pick = (arr, T) => T.from(keep, (i) => arr[i]);
  const b = { x: Uint16Array.from(keep, (i) => a.x[i] - x0), z: Uint16Array.from(keep, (i) => a.z[i] - z0),
    y: pick(a.y, a.y.constructor), c: pick(a.c, Uint8Array) };
  for (const k of ['h', 'tc', 'cut', 'hw', 'cutAt']) {
    const out = new a[k].constructor(w * d);
    for (let x = 0; x < w; x++) for (let z = 0; z < d; z++) out[x * d + z] = a[k][(x + x0) * D + z + z0];
    b[k] = out;
  }
  b.cutAt = b.cutAt.map((v) => (v === 0xffffffff ? v : before[Math.min(v, n)]));
  const m = { ...meta, W: w, D: d, n: keep.length, window: [x0, z0, w, d],
    stages: meta.stages.map((s) => ({ ...s, start: before[Math.min(s.start, n)] })),
    core: [meta.core[0] - x0, meta.core[1] - z0, meta.core[2], meta.core[3]] };
  return { meta: m, a: b };
}
