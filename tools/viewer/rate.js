// Rating page (MSCAI-26): every item of a set on one page as cards (blind: an opaque id and its front picture),
// two 7-point Likert questions per item (likeness to the photographs, quality as part of a city), a best/worst
// mark, an optional note; bulk answers for ticked items; overall notes per section and for the set. "3D" opens
// one item in a rotatable view with the reference photographs (three.js loaded only then; the page works without).
// Sets come from generator/judging/human.py: rate/<set>/index.json {"items": [{"id", "type"}]}, rate/<set>/<id>.*
// URL: rate.html?set=round1 (default) | round2 | elements
const $ = (id) => document.getElementById(id);
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'dataset') Object.assign(e.dataset, v);
    else if (k === 'role' || k.startsWith('aria')) e.setAttribute(k === 'role' ? k : `aria-${k.slice(4).toLowerCase()}`, v);
    else e[k] = v;
  }
  e.append(...kids);
  return e;
}
const q = new URLSearchParams(location.search);
const set = q.get('set') || 'round1';
$('set').value = set;
$('set').onchange = () => { location.search = `?set=${$('set').value}`; };
const say = (t) => { $('msg').textContent = t; };

// textures (MSCAI-30): with a local atlas (tools/texture_atlas.py, git-ignored), the cards show the textured
// pictures in textures/cards/<set>/ (block_picture.py cards) and the 3D view draws textures; "Flat colours", a
// missing atlas or a missing textured picture give the committed flat-colour pictures
const hasAtlas = await fetch('textures/atlas.json').then((r) => r.ok).catch(() => false);
let useTex = hasAtlas && localStorage.getItem('rate:tex') !== '0';
$('texrow').hidden = !hasAtlas;
$('tex').checked = useTex;
const flatPic = (id) => `rate/${set}/${id}.png`;
function picture(img, id) {
  img.onerror = () => { if (!img.src.endsWith(flatPic(id))) img.src = flatPic(id); };
  img.src = useTex ? `textures/cards/${set}/${id}.png` : flatPic(id);
  return img;
}
$('tex').onchange = () => {
  useTex = $('tex').checked;
  localStorage.setItem('rate:tex', useTex ? '1' : '0');
  document.querySelectorAll('img[data-pic]').forEach((img) => picture(img, img.dataset.pic));
  view3d?.textures(useTex);
};

const index = await fetch(`rate/${set}/index.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
if (!index) {
  say(set === 'round2' ? 'Round 2 is not made yet: it is made by the feedback step after round 1 is rated.'
    : `The set "${set}" is not made yet (generator/judging/human.py).`);
  throw new Error('no set');
}
// one store per set and version (a remade set starts empty). v2 = {ratings: {id: {likeness, quality, note, bw}},
// notes: {all, <type>}}; answers kept by the one-at-a-time page (":likert7", ratings only) are taken over once.
const base = `rate:barcelona:${set}:${index.version || ''}`;
const store = `${base}:v2`;
const data = JSON.parse(localStorage.getItem(store) || 'null')
  || { ratings: JSON.parse(localStorage.getItem(`${base}:likert7`) || '{}'), notes: {} };
const keep = () => localStorage.setItem(store, JSON.stringify(data));
keep();
const R = data.ratings;
const items = index.items;
const types = [...new Set(items.map((it) => it.type))];
const plural = (t) => ({ house: 'Houses', city: 'City centres', wall: 'Walls and gates', street: 'Streets',
  church: 'Churches', square: 'Squares', bridge: 'Bridges', aqueduct: 'Aqueduct',
  old_house: 'Houses inside the Roman wall', later_house: 'Houses outside the Roman wall', roman: 'Roman remains',
  palace: 'Palaces', old_street: 'Streets inside the Roman wall', later_street: 'Streets outside the Roman wall',
  old_house_2x: 'Houses inside the Roman wall (2 blocks per metre)',
  later_house_2x: 'Houses outside the Roman wall (2 blocks per metre)' }[t] || t);
const QS = {
  likeness: ['L', 'Likeness: how much does this look like the Barcelona in the photographs?',
    ['Not at all', 'Very little', 'A little', 'Somewhat', 'Quite a lot', 'Very much', 'Exactly like it']],
  quality: ['Q', 'Quality: how well made is it as part of a city (believable, usable, attractive)?',
    ['Very poor', 'Poor', 'Below average', 'Acceptable', 'Good', 'Very good', 'Excellent']],
};
const done = (r) => r && r.likeness != null && r.quality != null;
$('legend').innerHTML = Object.values(QS).map(([s, text, labels]) =>
  `<b>${s}</b> ${text} ${labels.map((l, i) => `${i + 1} ${l}`).join(' · ')}`).join('<br>');

// reference photographs (the same for every item of a kind): click to enlarge, credit under each
const photos = await fetch('rate/photos/barcelona/photos.json').then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
const credit = (p) => `${p.caption}. Photo: ${p.author}, ${p.licence}, <a href="${p.source}" target="_blank" rel="noopener">source</a>`;
function photoStrip(type) {
  const ps = photos[type] || [];
  if (!ps.length) return [el('p', { textContent: 'No reference photographs for this kind.' })];
  return ps.map((p) => {
    const f = el('figure', { innerHTML: `<button aria-label="Enlarge: ${p.caption}"><img src="rate/photos/barcelona/thumb_${p.file}" alt="${p.caption}"></button><figcaption>${credit(p)}</figcaption>` });
    f.querySelector('button').onclick = () => {
      $('light-img').src = `rate/photos/barcelona/${p.file}`;
      $('light-img').alt = p.caption;
      $('light-cap').innerHTML = credit(p);
      $('light').showModal();
    };
    return f;
  });
}
$('light-close').onclick = () => $('light').close();
$('light').onclick = (e) => { if (e.target.tagName === 'IMG' || e.target === $('light')) $('light').close(); };

// controls for one item: two rows of 7 buttons, best / worst, note. Several copies (card, 3D dialog) share
// data-id and are all repainted by paint(id).
function sevens(id, bulk) {
  return Object.entries(QS).map(([k, [s, , labels]]) => el('div', { className: 'seven', role: 'group', ariaLabel: `${k} 1 to 7` },
    el('span', { textContent: s, title: QS[k][1] }),
    ...labels.map((lab, i) => el('button', { type: 'button', textContent: i + 1, title: `${i + 1}: ${lab}`,
      ariaLabel: `${k} ${i + 1}: ${lab}`, dataset: bulk ? { bulk, k, v: i + 1 } : { id, k, v: i + 1 } }))));
}
const marks = (id, ...more) => el('div', { className: 'marks' },
  el('button', { type: 'button', className: 'small best', textContent: 'best', title: 'one of the best in this section', dataset: { id, k: 'bw', v: 1 } }),
  el('button', { type: 'button', className: 'small worst', textContent: 'worst', title: 'one of the worst in this section', dataset: { id, k: 'bw', v: -1 } }),
  ...more);
const noteBox = (id, hidden) => el('textarea', { rows: 2, hidden, ariaLabel: `Note for ${id}`, dataset: { note: id } });
const controls = (it) => [...sevens(it.id), marks(it.id,
  el('button', { type: 'button', className: 'small', textContent: 'note', ariaExpanded: 'false', dataset: { notefor: it.id } })), noteBox(it.id, true)];
function paint(id) {
  const r = R[id] || {};
  document.querySelectorAll(`[data-id="${id}"]`).forEach((b) => {
    b.setAttribute('aria-pressed', String(String(r[b.dataset.k] ?? '') === b.dataset.v));
  });
  document.querySelectorAll(`[data-notefor="${id}"]`).forEach((b) => { b.textContent = r.note ? 'note *' : 'note'; });
  document.querySelectorAll(`[data-note="${id}"]`).forEach((t) => { if (t !== document.activeElement) t.value = r.note || ''; });
  document.querySelectorAll(`.card[data-card="${id}"]`).forEach((c) => c.classList.toggle('done', done(r)));
}
function counts() {
  const rated = (t) => items.filter((it) => (!t || it.type === t) && done(R[it.id])).length;
  const loose = items.filter((it) => R[it.id]?.bw && !done(R[it.id])).length;
  $('progress').textContent = `${rated()} of ${items.length} rated` + (loose ? ` (${loose} marked best/worst but not rated: they are not saved)` : '');
  for (const t of types) {
    const L = items.filter((it) => it.type === t);
    const b = L.filter((it) => R[it.id]?.bw === 1).length, w = L.filter((it) => R[it.id]?.bw === -1).length;
    $(`nav-${t}`).textContent = `${plural(t)} ${rated(t)}/${L.length}`;
    $(`marks-${t}`).textContent = `Marked: ${b} best, ${w} worst (aim for 3–5 of each).`;
  }
}
function setAnswer(id, k, v) {
  const r = { ...R[id] };
  if (k === 'bw') r.bw = r.bw === v ? 0 : v;           // pressing the pressed mark clears it
  else r[k] = v;
  R[id] = r;
}

// one section per kind: photos, overall note, selection and bulk bar, then the cards
const selected = new Set();
const lastTick = {};
for (const t of types) {
  const L = items.filter((it) => it.type === t);
  $('nav').append(el('a', { href: `#sec-${t}`, id: `nav-${t}` }));
  const target = el('select', { ariaLabel: `Apply bulk answers in ${plural(t)} to` },
    el('option', { value: 'sel', textContent: 'ticked items' }), el('option', { value: 'unset', textContent: 'every item of this section without that answer' }));
  const sel = (f) => () => { L.forEach((it, i) => { if (f(it, i)) selected.add(it.id); else selected.delete(it.id); }); paintSel(); };
  const sec = el('section', { id: `sec-${t}`, ariaLabel: plural(t) },
    el('h2', { textContent: `${plural(t)} (${L.length})` }),
    el('div', { className: 'photos', ariaLabel: `Reference photographs: ${plural(t)}` }, ...photoStrip(t)),
    el('label', { htmlFor: `note-${t}`, textContent: `Overall notes on ${plural(t).toLowerCase()}` }),
    el('textarea', { id: `note-${t}`, rows: 2, dataset: { section: t } }),
    el('div', { className: 'bulk' },
      el('div', { className: 'row' },
        el('button', { type: 'button', className: 'small', textContent: 'select all', onclick: sel(() => true) }),
        el('button', { type: 'button', className: 'small', textContent: 'none', onclick: sel(() => false) }),
        el('button', { type: 'button', className: 'small', textContent: 'invert', onclick: sel((it) => !selected.has(it.id)) }),
        el('span', { id: `nsel-${t}` }), el('span', { id: `marks-${t}` })),
      el('div', { className: 'row' }, el('span', { textContent: 'Set answers for' }), target,
        el('span', { textContent: '(click a number):' })),
      ...sevens(null, t)),
    el('div', { className: 'grid' }, ...L.map((it, i) => {
      const tick = el('input', { type: 'checkbox', ariaLabel: `select ${it.id}`, dataset: { sel: it.id } });
      tick.onclick = (e) => {
        const a = lastTick[t];
        if (e.shiftKey && a != null) {
          for (let j = Math.min(a, i); j <= Math.max(a, i); j++) { if (tick.checked) selected.add(L[j].id); else selected.delete(L[j].id); }
        } else if (tick.checked) selected.add(it.id); else selected.delete(it.id);
        lastTick[t] = i;
        paintSel();
      };
      return el('div', { className: 'card', dataset: { card: it.id } },
        el('div', { className: 'top' }, el('label', {}, tick, ` ${it.id}`),
          el('button', { type: 'button', className: 'small', textContent: '3D', ariaLabel: `Open ${it.id} in 3D`, onclick: () => open3d(it) })),
        picture(el('img', { className: 'pic', alt: `Front picture of ${it.id}`, loading: 'lazy', dataset: { pic: it.id } }), it.id),
        ...controls(it));
    })));
  target.dataset.targetfor = t;
  $('sections').append(sec);
}
function paintSel() {
  document.querySelectorAll('[data-sel]').forEach((c) => { c.checked = selected.has(c.dataset.sel); });
  document.querySelectorAll('.card').forEach((c) => c.classList.toggle('sel', selected.has(c.dataset.card)));
  for (const t of types) $(`nsel-${t}`).textContent = `${items.filter((it) => it.type === t && selected.has(it.id)).length} ticked.`;
}

// every button through one handler
document.addEventListener('click', (e) => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.notefor) {
    const box = b.parentElement.nextElementSibling;
    box.hidden = !box.hidden;
    b.setAttribute('aria-expanded', String(!box.hidden));
    if (!box.hidden) box.focus();
    return;
  }
  const v = +b.dataset.v;
  if (b.dataset.id) {
    setAnswer(b.dataset.id, b.dataset.k, v);
    paint(b.dataset.id);
  } else if (b.dataset.bulk) {
    const t = b.dataset.bulk, k = b.dataset.k;
    const mode = document.querySelector(`[data-targetfor="${t}"]`).value;
    const L = items.filter((it) => it.type === t && (mode === 'sel' ? selected.has(it.id) : R[it.id]?.[k] == null));
    if (!L.length) { say(mode === 'sel' ? 'Nothing ticked in this section.' : `Every item here already has a ${k} answer.`); return; }
    L.forEach((it) => { setAnswer(it.id, k, v); paint(it.id); });
    say(`${k} ${v} set for ${L.length} item(s): ${L.map((it) => it.id).join(' ')}`);
  } else return;
  keep();
  counts();
});
document.addEventListener('input', (e) => {
  const t = e.target;
  if (t.dataset.note) { R[t.dataset.note] = { ...R[t.dataset.note], note: t.value }; paint(t.dataset.note); }
  else if (t.dataset.section) data.notes[t.dataset.section] = t.value;
  else if (t.id === 'note-all') data.notes.all = t.value;
  else return;
  keep();
});
$('note-all').value = data.notes.all || '';
for (const t of types) $(`note-${t}`).value = data.notes[t] || '';
items.forEach((it) => paint(it.id));
paintSel();
counts();
$('clear').onclick = () => {
  if (!confirm('Clear every rating and note of this set in this browser?')) return;
  localStorage.setItem(store, JSON.stringify({ ratings: {}, notes: {} }));
  location.reload();
};

// one item in 3D with the photographs; three.js and blocks.js are loaded on first use, the picture otherwise
let view3d = null, shown = null;
async function open3d(it) {
  shown = it;
  $('item-title').textContent = `${plural(it.type)}: ${it.id}`;
  $('item-ctl').replaceChildren(...sevens(it.id), marks(it.id), el('label', { textContent: 'Note' }, noteBox(it.id, false)));
  $('item-photos').replaceChildren(...photoStrip(it.type));
  paint(it.id);
  $('item').showModal();
  if (!view3d && !$('pic').checked) {
    view3d = await import('./rate3d.js').then((m) => m.viewer($('view'))).catch((e) => { console.warn(e); return null; });
    if (!view3d) $('pic').checked = $('pic').disabled = true;
    else view3d.textures(useTex);
  }
  show3d();
}
const img = el('img', { alt: 'Front picture of the item' });
$('view').append(img);
function show3d() {
  const it = shown, pic = $('pic').checked || !view3d;
  img.dataset.pic = it.id;
  picture(img, it.id);
  img.style.display = pic ? 'block' : 'none';
  if (view3d) view3d.show(pic ? null : `rate/${set}/${it.id}`);
}
$('pic').onchange = () => { if (shown) open3d(shown); };
$('item-close').onclick = () => $('item').close();

// saving: the ratings CSV (id,type,likeness,quality,best_worst,note; rated items only) and the overall notes as
// Markdown (# heading, then "## all" and "## <type>" sections)
const cell = (s) => (/[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
const csv = () => 'id,type,likeness,quality,best_worst,note\n' + items.filter((it) => done(R[it.id]))
  .map((it) => { const r = R[it.id]; return [it.id, it.type, r.likeness, r.quality, r.bw || 0, cell(r.note || '')].join(','); })
  .join('\n') + '\n';
const notesMd = () => {
  const parts = ['all', ...types].filter((k) => (data.notes[k] || '').trim());
  return parts.length ? `# Overall notes, Barcelona, set ${set}\n\n` + parts.map((k) => `## ${k}\n\n${data.notes[k].trim()}\n`).join('\n') : '';
};
const rated = () => items.filter((it) => done(R[it.id])).length;
function download(name, text, type) {
  const a = el('a', { href: URL.createObjectURL(new Blob([text], { type })), download: name });
  a.click();
}
$('download').onclick = () => {
  download(`human_ratings_barcelona_${set}.csv`, csv(), 'text/csv');
  const md = notesMd();
  if (md) setTimeout(() => download(`human_notes_barcelona_${set}.md`, md, 'text/markdown'), 300);
  say(`Downloaded human_ratings_barcelona_${set}.csv (${rated()} ratings)` + (md ? ` and human_notes_barcelona_${set}.md` : '')
    + '. Put them in results/ and run the command under "How to save".');
};
// local server: POST the notes, then the CSV (which starts the feedback step); poll GET /status meanwhile
async function poll() {
  for (;;) {
    await new Promise((ok) => setTimeout(ok, 5000));
    const j = await fetch('/status').then((r) => r.json()).catch(() => null);
    if (!j) { say('Lost the local server while the step was running.'); return; }
    if (j.state !== 'running') { say(`${j.state === 'done' ? 'Finished' : 'FAILED'}.\n\n${j.summary}`); return; }
    say(`${$('msg').textContent.split(' (')[0]} (still running, checked ${new Date().toLocaleTimeString()}) ...`);
  }
}
async function post(path, body, type) {
  const r = await fetch(`${path}?set=${set}`, { method: 'POST', headers: { 'Content-Type': type }, body });
  const t = await r.text();
  if (!r.ok) throw new Error(r.status === 404 || r.status === 405 || r.status === 501 ? 'no local server' : t);
  return JSON.parse(t);
}
$('save').onclick = async () => {
  if (!rated()) { say('Nothing rated yet (an item needs both L and Q).'); return; }
  if (rated() < items.length && !confirm(`Only ${rated()} of ${items.length} are rated. Save and run the feedback step now?`)) return;
  $('save').disabled = true;
  try {
    const n = await post('/notes', notesMd(), 'text/markdown');
    const j = await post('/ratings', csv(), 'text/csv');
    say(`Saved to ${j.written}` + (n.written ? ` and ${n.written}` : '') + '.'
      + (j.running ? ' Running the feedback step' + (set === 'round1' ? ' (about 10 minutes)' : '') : ''));
    if (j.running) await poll();
  } catch (e) {
    say(`Could not save (${e.message}). On GitHub Pages use "Download ratings"; locally run python3 tools/rate_server.py.`);
  } finally {
    $('save').disabled = false;
  }
};
window.rateReady = true;
