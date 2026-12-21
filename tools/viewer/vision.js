// MSCAI-40: tools/viewer/vision.html. Reads data/vision/index.json (tools/vision_evolve.py, or the vision-run
// artifact of .github/workflows/vision.yml); photographs from rate/photos/<city>/.
const DATA = "data/vision/";
const $ = (id) => document.getElementById(id);
const fmt = (v, d = 2) => (v === null || v === undefined ? "–" : Number(v).toFixed(d));
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

fetch(DATA + "index.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(show)
  .catch(() => {
    $("status").innerHTML = `<p class="banner none">No vision run yet. Run the <b>Vision judge (one house)</b>
      workflow in the Actions tab (it needs the ANTHROPIC_API_KEY secret), then the viewer workflow, or run
      <code>python3 tools/vision_evolve.py --dry-run</code> locally and serve the repository root.</p>`;
    photos({ city: "barcelona", photos: [] });
  });

function show(d) {
  if (d.judge === "fake")
    $("status").innerHTML = `<p class="banner">Dry run: these scores come from a <b>fake judge</b> that never looks at
      the pictures. They test the page and the loop only; they are not results.</p>`;
  if (d.stopped) $("status").innerHTML += `<p class="banner">The run stopped early: ${esc(d.stopped)}.</p>`;
  photos(d);
  chart(d.generations);
  table(d.generations);
  slider(d.generations);
  noise(d.noise);
  const p = d.prompt || {};
  $("prompt").textContent = [p.system, "", p.intro, "[the four photographs, each after its caption]", "", p.house,
    "[front elevation] [oblique view]", p.ask].join("\n");
  const u = d.usage || {};
  $("meta").textContent = `${d.city}, ${(d.style || "").replace("_", " ")}, plot ${d.plot} on ${d.map} (plan seed ${d.plan_seed}), ` +
    `${d.bpm} blocks per metre. Judge: ${d.model}${d.judge === "claude" ? `, effort ${d.effort}` : ""}. ` +
    `Population ${d.population}, ${d.elites} elites, search seed ${d.seed}, ${d.date}. ` +
    `${u.calls ?? "?"} model calls, estimated cost US$${fmt(u.cost_usd)}. Full results: ${d.results}.`;
}

function photos(d) {
  $("photos").innerHTML = (d.photos || []).map((p) => `<figure>
    <a href="rate/photos/${d.city}/${encodeURIComponent(p.file)}"><img loading="lazy" alt="${esc(p.caption)}"
      src="rate/photos/${d.city}/thumb_${encodeURIComponent(p.file)}" onerror="this.onerror=null;this.src=this.parentNode.href"></a>
    <figcaption>${esc(p.caption)}. ${esc(p.author)}, <a href="${esc(p.source)}">${esc(p.licence)}</a>.</figcaption></figure>`).join("")
    || "<p>The photographs are listed once a run exists.</p>";
}

const SERIES = [
  { key: (g) => g.best_vision, name: "Best house: vision score", c: "var(--s1)" },
  { key: (g) => g.mean_vision, name: "Mean vision score", c: "var(--s2)" },
  { key: (g) => g.best.panel, name: "Best house: panel v2", c: "var(--s3)" },
];

function chart(gens) {
  const W = 780, H = 340, L = 48, R = 175, T = 14, B = 44;
  const n = Math.max(gens.length - 1, 1);
  const x = (i) => L + (i / n) * (W - L - R), y = (v) => T + (1 - v / 10) * (H - T - B);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Line chart: vision and panel scores per generation (table below)">`;
  s += `<g class="axis">`;
  for (let v = 0; v <= 10; v += 2)
    s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  gens.forEach((g, i) => { s += `<text x="${x(i)}" y="${H - B + 18}" text-anchor="middle">${i}</text>`; });
  s += `<text x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle">Generation</text>`;
  s += `<text transform="translate(14 ${(T + H - B) / 2}) rotate(-90)" text-anchor="middle">Score (0-10)</text></g>`;
  const ends = [];
  SERIES.forEach((S) => {
    const pts = gens.map((g, i) => [x(i), S.key(g)]).filter((p) => p[1] !== null && p[1] !== undefined);
    if (!pts.length) return;
    s += `<polyline fill="none" stroke="${S.c}" stroke-width="2" points="${pts.map((p) => `${p[0]},${y(p[1])}`).join(" ")}"/>`;
    pts.forEach((p) => { s += `<circle cx="${p[0]}" cy="${y(p[1])}" r="4" fill="${S.c}" stroke="var(--surface)" stroke-width="2"/>`; });
    ends.push({ y: y(pts[pts.length - 1][1]), x: pts[pts.length - 1][0], name: S.name, c: S.c });
  });
  ends.sort((a, b) => a.y - b.y).forEach((e, i, a) => { if (i && e.y - a[i - 1].y < 15) e.y = a[i - 1].y + 15; });
  ends.forEach((e) => { s += `<text class="label" x="${e.x + 8}" y="${e.y + 4}">${e.name}</text>`; });
  s += `<line id="cross" y1="${T}" y2="${H - B}" stroke="#999" stroke-dasharray="3 3" visibility="hidden"/>`;
  s += `<rect id="hit" x="${L - 10}" y="${T}" width="${W - L - R + 20}" height="${H - T - B}" fill="transparent"/></svg>`;
  $("chart").insertAdjacentHTML("beforeend", s);
  const svg = $("chart").querySelector("svg"), tip = $("tip"), cross = $("cross");
  const at = (ev) => {
    const r = svg.getBoundingClientRect(), px = (ev.clientX - r.left) * (W / r.width);
    return Math.max(0, Math.min(gens.length - 1, Math.round(((px - L) / (W - L - R)) * n)));
  };
  $("hit").addEventListener("mousemove", (ev) => {
    const i = at(ev), g = gens[i], r = svg.getBoundingClientRect();
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
    tip.innerHTML = `<b>Generation ${i}</b> (${g.new_houses} new houses judged)<br>` +
      SERIES.map((S) => `<i style="background:${S.c}"></i>${S.name}: ${fmt(S.key(g))}`).join("<br>") +
      `<br>Best house fitness ${fmt(g.best.fitness)} (gate ${fmt(g.best.gate)})<br><small>Click to show this generation</small>`;
    tip.style.display = "block";
    const left = (x(i) / W) * r.width;
    tip.style.left = `${Math.min(left + 12, r.width - tip.offsetWidth)}px`;
    tip.style.top = "10px";
  });
  $("hit").addEventListener("mouseleave", () => { tip.style.display = "none"; cross.setAttribute("visibility", "hidden"); });
  $("hit").addEventListener("click", (ev) => select(at(ev)));
}

function table(gens) {
  $("table").innerHTML = `<table><thead><tr><th>Generation</th><th>Best vision</th><th>Mean vision</th>
    <th>Best gate</th><th>Best fitness</th><th>Best panel v2</th><th>New houses</th></tr></thead><tbody>` +
    gens.map((g, i) => `<tr><td>${i}</td><td>${fmt(g.best_vision)}</td><td>${fmt(g.mean_vision)}</td><td>${fmt(g.best.gate)}</td>
      <td>${fmt(g.best.fitness)}</td><td>${fmt(g.best.panel)}</td><td>${g.new_houses}</td></tr>`).join("") + "</tbody></table>";
}

let GENS = [], timer = null;
function slider(gens) {
  GENS = gens;
  $("gen").max = Math.max(gens.length - 1, 0);
  $("gen").addEventListener("input", () => select(+$("gen").value));
  $("play").addEventListener("click", () => {
    if (timer) return stop();
    if (+$("gen").value >= gens.length - 1) select(0);
    $("play").textContent = "Pause";
    timer = setInterval(() => (+$("gen").value < gens.length - 1 ? select(+$("gen").value + 1) : stop()), 1500);
  });
  if (gens.length) select(Math.min(+(location.hash.match(/g=(\d+)/) || [0, 0])[1], gens.length - 1));  // #g=N opens generation N
}
function stop() { clearInterval(timer); timer = null; $("play").textContent = "Play"; }

function select(i) {
  const g = GENS[i], b = g.best;
  $("gen").value = i; $("genout").textContent = i;
  $("front").src = DATA + b.front; $("view").src = DATA + b.view;
  $("front").alt = `Front elevation of the best house of generation ${i}`;
  $("view").alt = `Oblique view of the best house of generation ${i}`;
  const ch = i ? changes(GENS[i - 1].best.genome, b.genome) : "";
  $("verdict").innerHTML = `<dt>Vision score</dt><dd>${fmt(b.vision)} / 10</dd>
    <dt>Fitness</dt><dd>${fmt(b.fitness)} (vision x gate ${fmt(b.gate)})</dd>
    <dt>Panel v2 (program judges, not used)</dt><dd>${fmt(b.panel)} / 10</dd>
    <dt>The model's reason</dt><dd>${esc(b.reason)}</dd>
    <dt>The model's suggestion</dt><dd>${esc(b.suggestion)}</dd>
    <dt>Settings changed from the previous best</dt><dd>${i ? ch || "none (the same house)" : "the first generation"}</dd>`;
}

function changes(a, b) {
  return Object.keys(b).filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k]))
    .map((k) => `${esc(k)} ${esc(JSON.stringify(a[k]))} → ${esc(JSON.stringify(b[k]))}`).join("; ");
}

function noise(n) {
  if (!n || !n.scores.length) { $("noise").textContent = "No noise check in this run."; return; }
  $("noise").innerHTML = `<p>Scores of the starting house: ${n.scores.map((v) => fmt(v)).join(", ")}; mean ${fmt(n.mean)},
    standard deviation ${fmt(n.sd)}.</p>` + (n.start ? `<figure style="display:inline-block"><img alt="Front elevation of the starting house"
    src="${DATA + n.start.front}" style="max-height:220px;image-rendering:pixelated;border:1px solid #ddd">
    <figcaption>The starting house (panel v2 ${fmt(n.start.panel)}, gate ${fmt(n.start.gate)}). Reason: ${esc(n.start.reason)}</figcaption></figure>` : "");
}
