// Shared by viewer.js and rate.js: read one export of tools/export_viewer.py (<base>.json and <base>.bin.gz)
// and turn its blocks into instanced meshes.
import * as THREE from 'three';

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
// cubes: draw every block as a full cube (as before format version 2).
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
  const mats = [new THREE.MeshLambertMaterial(),
    new THREE.MeshLambertMaterial({ transparent: true, opacity: 0.5, depthWrite: false })];
  const m4 = new THREE.Matrix4(), col = new THREE.Color();
  return [...groups].map(([key, idx]) => {
    const translucent = key & 1;
    const mesh = new THREE.InstancedMesh(boxesGeometry(shapes[key >> 1]), mats[translucent], idx.length);
    idx.forEach((g, j) => {
      mesh.setMatrixAt(j, m4.makeTranslation(a.x[g] - W / 2, a.y[g], a.z[g] - D / 2));
      mesh.setColorAt(j, col.set('#' + meta.palette[a.c[g]][0]));
    });
    mesh.castShadow = !translucent;
    mesh.receiveShadow = true;
    mesh.frustumCulled = false;
    mesh.userData.idx = Int32Array.from(idx);
    return mesh;
  });
}
