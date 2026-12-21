// MSCAI-39: the bpm-2 house searches, generation by generation (data: tools/export_evolution.py -> data/evolution/).
const DATA = 'data/evolution/';
const $ = (id) => document.getElementById(id);
const NAMES = { barcelona: 'Barcelona', florence: 'Florence', split: 'Split (held out)', london: 'London (held out)' };
const STYLE = { old_town: 'old town', later_town: 'later town' };
const fmt = (v) => (v === null || v === undefined ? '–' : Number(v).toFixed(2));

const index = await fetch(DATA + 'index.json').then((r) => (r.ok ? r.json() : null)).catch(() => null);
if (!index) {
  document.querySelector('h1').insertAdjacentHTML('afterend',
    '<p role="alert">No evolution data found: run <code>python3 tools/export_evolution.py</code>.</p>');
  throw new Error('no data/evolution/index.json');
}
const gates = new Set(index.gates);
const params = new URLSearchParams(location.search);
for (const s of index.sets) $('set').add(new Option(`${NAMES[s.city] || s.city}, ${STYLE[s.style]}`, s.key));
if (params.get('set')) $('set').value = params.get('set');

// ---- 3D view (rate3d.js); a picture of the front when WebGL is missing
let view3d = null;
try {
  view3d = (await import('./rate3d.js')).viewer($('view'));
} catch (e) {
  console.warn('no WebGL, front pictures instead', e);
}
const hasAtlas = await fetch('textures/atlas.json').then((r) => r.ok).catch(() => false);
$('texrow').hidden = !(hasAtlas && view3d);
$('tex').onchange = () => view3d?.textures($('tex').checked);

let set, gens, gen = 0, timer = null;

function seedChanged() {
  gens = set.seeds[$('seed').value];
  $('slider').max = gens.length - 1;
  gen = Math.min(gen, gens.length - 1);
  drawChart();
  show(false);
}

function setChanged() {
  set = index.sets.find((s) => s.key === $('set').value);
  const keep = $('seed').value;
  $('seed').replaceChildren(...Object.keys(set.seeds).map((k) => new Option(k, k)));
  if (set.seeds[keep]) $('seed').value = keep;
  const p = set.shown;
  $('plotnote').textContent = `Built on the first training plot: map ${p.map}, plan seed ${p.plan_seed}, plot ${p.plot}, ` +
    `${p.floors} floors (2 blocks per metre).`;
  seedChanged();
}

// ---- chart: best, mean and the starting house per generation (SVG)
const W = 560, H = 320, M = { l: 44, r: 92, t: 12, b: 40 };
const svgNS = 'http://www.w3.org/2000/svg';
const el = (tag, attrs, text) => {
  const e = document.createElementNS(svgNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
};
let xs, ys, cursor;

function drawChart() {
  const svg = $('chart');
  svg.replaceChildren(svg.querySelector('title'));
  const all = gens.flatMap((g) => [g.best, g.mean, g.default]);
  const lo = Math.floor(Math.min(...all)), hi = Math.ceil(Math.max(...all));
  const n = gens.length - 1;
  xs = (i) => M.l + (i / n) * (W - M.l - M.r);
  ys = (v) => H - M.b - ((v - lo) / (hi - lo)) * (H - M.t - M.b);
  for (let v = lo; v <= hi; v += hi - lo > 4 ? 1 : 0.5) {
    svg.append(el('line', { x1: M.l, x2: W - M.r, y1: ys(v), y2: ys(v), stroke: 'var(--grid)' }));
    svg.append(el('text', { x: M.l - 6, y: ys(v) + 4, 'text-anchor': 'end' }, v.toFixed(1)));
  }
  for (let i = 0; i <= n; i += n > 10 ? 2 : 1) svg.append(el('text', { x: xs(i), y: H - M.b + 16, 'text-anchor': 'middle' }, i));
  svg.append(el('text', { x: (M.l + W - M.r) / 2, y: H - 6, 'text-anchor': 'middle', class: 'lbl' }, 'generation'));
  svg.append(el('text', { x: 12, y: (M.t + H - M.b) / 2, 'text-anchor': 'middle', class: 'lbl',
    transform: `rotate(-90 12 ${(M.t + H - M.b) / 2})` }, 'panel score (0–10)'));
  cursor = el('line', { y1: M.t, y2: H - M.b, stroke: '#191919', 'stroke-width': 1, 'stroke-dasharray': '2 3' });
  svg.append(cursor);
  const ends = [];
  for (const [k, colour, dash, name] of [['default', 'var(--start)', '5 4', 'start'], ['mean', 'var(--mean)', '', 'mean'],
    ['best', 'var(--best)', '', 'best']]) {
    const d = gens.map((g, i) => `${i ? 'L' : 'M'}${xs(i).toFixed(1)},${ys(g[k]).toFixed(1)}`).join('');
    svg.append(el('path', { d, fill: 'none', stroke: colour, 'stroke-width': 2, 'stroke-dasharray': dash,
      'stroke-linejoin': 'round' }));
    ends.push({ y: ys(gens[n][k]), text: `${name} ${fmt(gens[n][k])}` });
  }
  ends.sort((a, b) => a.y - b.y);                         // direct labels at the line ends, kept 14 px apart
  for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 14);
  for (const e of ends) svg.append(el('text', { x: W - M.r + 6, y: e.y + 4, class: 'lbl' }, e.text));
  svg.append(el('circle', { id: 'dot', r: 5, fill: 'var(--best)', stroke: '#fff', 'stroke-width': 2 }));
  moveCursor();
}

function moveCursor() {
  cursor.setAttribute('x1', xs(gen));
  cursor.setAttribute('x2', xs(gen));
  const dot = $('dot');
  dot.setAttribute('cx', xs(gen));
  dot.setAttribute('cy', ys(gens[gen].best));
}

function genAt(ev) {
  const r = $('chart').getBoundingClientRect();
  const x = ((ev.clientX - r.left) / r.width) * W;
  return Math.max(0, Math.min(gens.length - 1, Math.round(((x - M.l) / (W - M.l - M.r)) * (gens.length - 1))));
}
$('chart').addEventListener('pointermove', (ev) => {
  const i = genAt(ev), g = gens[i], tip = $('tip'), box = $('chart').getBoundingClientRect();
  tip.innerHTML = `Generation ${i}<br>best <b>${fmt(g.best)}</b><br>mean <b>${fmt(g.mean)}</b><br>start <b>${fmt(g.default)}</b>`;
  tip.style.display = 'block';
  const px = (xs(i) / W) * box.width;
  tip.style.left = `${px > box.width / 2 ? px - tip.offsetWidth - 10 : px + 10}px`;
  tip.style.top = '8px';
});
$('chart').addEventListener('pointerleave', () => { $('tip').style.display = 'none'; });
$('chart').addEventListener('click', (ev) => { stop(); gen = genAt(ev); show(false); });

// ---- the generation: house, judges, genome
function row(cells, cls) {
  const tr = document.createElement('tr');
  if (cls) tr.className = cls;
  for (const [text, num] of cells) {
    const td = document.createElement('td');
    td.textContent = text;
    if (num) td.className = 'num';
    tr.append(td);
  }
  return tr;
}

function show(keepView) {
  const g = gens[gen], prev = gens[gen - 1];
  $('slider').value = gen;
  $('genlabel').textContent = `Generation ${gen} (0–${gens.length - 1}): best ${fmt(g.best)}`;
  moveCursor();
  if (view3d) view3d.show(DATA + g.file, keepView);
  else {
    let img = $('view').querySelector('img');
    if (!img) { img = document.createElement('img'); $('view').append(img); }
    img.src = `${DATA}${g.file}.png`;
    img.alt = `Front of the best house of generation ${gen}`;
  }
  const jb = $('judges').tBodies[0];
  jb.replaceChildren(...index.judges.map((j) => row([[j], [gates.has(j) ? 'gate' : 'quality'],
    [g.scores[j] === null ? 'cannot score' : fmt(g.scores[j]), true],
    [g.plot_scores[j] === null ? 'cannot score' : fmt(g.plot_scores[j]), true]])));
  jb.append(row([['Gate factor'], ['door × walk × earth / 1000'], [fmt(g.parts[0]), true], [fmt(g.plot_parts[0]), true]], 'total'),
    row([['Quality mean'], ['mean of the quality judges'], [fmt(g.parts[1]), true], [fmt(g.plot_parts[1]), true]]),
    row([['Panel score'], ['gate factor × quality mean'], [fmt(g.best), true], [fmt(g.plot_panel), true]]));
  const gb = $('genome').tBodies[0];
  gb.replaceChildren(...Object.keys(g.genome).sort().map((k) => {
    const v = g.genome[k], p = prev?.genome[k];
    const changed = prev && k !== 'floors' && JSON.stringify(v) !== JSON.stringify(p);
    const note = k === 'floors' ? 'not used: each plot keeps its planned floors' : changed ? 'changed' : '';
    return row([[k], [String(v)], [prev ? String(p) : '–'], [note]], changed ? 'changed' : '');
  }));
}

// ---- controls: slider and Play step through the generations (keyboard: the slider's arrow keys, space on Play)
function stop() {
  clearInterval(timer);
  timer = null;
  $('play').textContent = 'Play';
  $('play').setAttribute('aria-pressed', 'false');
}
$('play').onclick = () => {
  if (timer) return stop();
  if (gen >= gens.length - 1) gen = 0;
  $('play').textContent = 'Pause';
  $('play').setAttribute('aria-pressed', 'true');
  show(true);
  timer = setInterval(() => {
    if (gen >= gens.length - 1) return stop();
    gen += 1;
    show(true);
  }, 1200);
};
$('slider').oninput = () => { stop(); gen = Number($('slider').value); show(true); };
$('set').onchange = () => { stop(); setChanged(); };
$('seed').onchange = () => { stop(); seedChanged(); };
setChanged();
if (set.seeds[params.get('seed')]) { $('seed').value = params.get('seed'); seedChanged(); }
if (params.get('gen')) { gen = Math.min(Number(params.get('gen')), gens.length - 1); show(false); }
if (params.get('play')) $('play').click();
