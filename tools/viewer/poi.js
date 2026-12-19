// MSCAI-33: places to go to in a build, from its index entry's "poi" (map cells), for the viewer's "Go to" menu and
// the gallery's links. places(entry) -> [{key, name, box: [x0, x1, z0, z1], front}]; view(place, W, D, h) -> the
// window (&win=x0,z0,w,d) and camera (&cam=x,y,z,tx,ty,tz) for it, h(x, z) the ground height at a map cell, others
// the boxes of the other places (the camera keeps out of them).
export function places(e) {
  const p = e?.poi;
  if (!p) return [];
  const q = e.bpm || 1, out = [];
  const names = { cathedral: 'Cathedral', temple: 'Temple', palace: 'Palace', basilica: 'Basilica' };
  let nc = 0;
  for (const L of p.landmarks || []) {
    const church = L.kind === 'church' && ++nc;
    out.push({ key: church ? `church${nc}` : L.kind, name: church ? `Church ${nc}` : names[L.kind] || L.kind,
      box: L.box, front: L.front });
  }
  const around = (key, name, [x, z], r) => out.push({ key, name, box: [x - r, x + r, z - r, z + r] });
  if (p.forum) around('forum', 'Forum', p.forum, 45 * q);
  (p.gates || []).forEach((g, i) => around(`gate${i + 1}`, `Gate ${i + 1}`, g, 30 * q));
  const aq = e.aqueduct_info || {};
  if (aq.source) around('source', 'Aqueduct source', aq.source, 25 * q);
  if (aq.castellum) around('castellum', 'Castellum', aq.castellum, 20 * q);
  if (p.squares?.length) {
    const [x, z, w, d] = p.squares.reduce((a, b) => (b[2] * b[3] > a[2] * a[3] ? b : a));
    out.push({ key: 'square', name: 'Largest square', box: [x, x + w, z, z + d] });
  }
  for (const o of out) o.core = p.core;          // the Roman wall runs round it: view() keeps the camera on our side
  return out;
}

export function view(pl, W, D, h, others) {
  const [x0, x1, z0, z1] = pl.box;
  const cx = (x0 + x1) / 2, cz = (z0 + z1) / 2, s = Math.max(x1 - x0, z1 - z0);
  const m = Math.max(70, s);
  const wx0 = Math.max(0, Math.floor(x0 - m)), wz0 = Math.max(0, Math.floor(z0 - m));
  const wx1 = Math.min(W, Math.ceil(x1 + m)), wz1 = Math.min(D, Math.ceil(z1 + m));
  let f = pl.front || [-0.6, -0.8];
  const n = Math.hypot(f[0], f[1]);
  f = [f[0] / n, f[1] / n];
  const side = [-f[1], f[0]], R = 0.9 * s + 40;
  const g = h(Math.round(cx), Math.round(cz));
  const r = (v) => Math.round(v);
  // from the front and a little to one side; another side if that spot is inside another place's box (a camera
  // inside the cathedral sees a wall)
  // and on the same side of the Roman wall as the place (a church just outside it, facing it, was seen over the wall)
  const blocked = ([x, z]) => (others || []).some(([a0, a1, b0, b1]) => x > a0 - 6 && x < a1 + 6 && z > b0 - 6 && z < b1 + 6);
  const inside = ([x, z], e = 0) => !!pl.core && x > pl.core[0] - e && x < pl.core[0] + pl.core[2] + e
    && z > pl.core[1] - e && z < pl.core[1] + pl.core[3] + e;
  const ours = (c) => (inside([cx, cz]) ? inside(c, -10) : !inside(c, 20));
  const spots = [[1, 0.45], [1, -0.45], [0.3, 1], [0.3, -1], [-0.3, 1], [-0.3, -1]].map(([a, b]) =>
    [cx + f[0] * R * a + side[0] * R * b, cz + f[1] * R * a + side[1] * R * b]);
  const [px, pz] = spots.find((c) => !blocked(c) && ours(c)) || spots.find((c) => !blocked(c)) || spots[0];
  return { win: [wx0, wz0, wx1 - wx0, wz1 - wz0],
    // high enough to look over the houses and the wall between (ground at the camera may be higher than the place's)
    cam: [r(px), r(Math.max(g, h(r(px), r(pz))) + 1.1 * R), r(pz), r(cx), r(g + 0.15 * s), r(cz)] };
}
