"""Human check and feedback, Barcelona only (architecture.md section 12, "Human check and feedback"; MSCAI-26).

    python3 generator/judging/human.py sample      # round-1 rating set: 40 houses on unseen plots, blind
    python3 tools/rate_server.py                    # rate them at http://localhost:8000/tools/viewer/rate.html
    python3 generator/judging/human.py feedback    # fit, then evolve: about 10 minutes
    python3 generator/judging/human.py compare     # after rating round 2: the person's scores, round 1 against 2

sample   About 40 houses, each built alone on its own plot from the unseen test plots of page 5 (results/
         page5_plots.csv): the starting settings, the three evolved genomes of page 5 and, spread over the panel's
         score range, generation-best genomes of the page-5 searches and random genomes (fixed seeds). The page
         gets only an opaque id and the blocks (tools/viewer/rate/round1/); genome, plot, source and every judge's
         score go to results/human_sample_barcelona_round1.csv.
fit      The person's ratings (results/human_ratings_barcelona_round1.csv: id,score,note) against the panel and
         each judge (Spearman, 95% bootstrap interval) -> results/human_check_barcelona.json/.md; weights on the
         four quality judges fitted to the ratings (non-negative least squares, normalised to sum 1; the gates
         still multiply) -> cities/barcelona/city.json "judge_weights". Targets are never changed: judges the
         person does not follow are flagged in the .md.
evolve   Round 2: the page-5 search (same training plots, seeds, generations, population) with the
         human-weighted panel; round-1 and round-2 genomes on the same unseen plots under both panels ->
         results/human_*_round2.*; and a blind round-2 rating set (round-1 and round-2 best on the same plots).
compare  The person's round-2 ratings: round-1 against round-2 houses, Wilcoxon paired by plot.

Without "judge_weights" in the pack every other command (loop.py, page5.py) is unchanged: equal weights.
Split and Florence are never read here.
"""

import argparse
import csv
import json
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.optimize import nnls
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "generator"))
sys.path.insert(0, str(ROOT / "tools"))

import citypack  # noqa: E402

from judging.elements import build_house, default_genome, random_genome  # noqa: E402
from judging.judges import GATES, mean_score  # noqa: E402
from judging.loop import evaluate, run  # noqa: E402
from judging.page5 import GENS, JUDGES, POP, SEEDS, TRAIN, contexts, paired, test_maps, write  # noqa: E402

CITY = "barcelona"
RES = ROOT / "results"
PAGES = ROOT / "tools" / "viewer" / "rate"
PACK = ROOT / "cities" / CITY / "city.json"
QUALITY = ("proportion", "rhythm", "features", "light")
TARGETS = {"proportion": ("ground_floor", "storey"), "rhythm": ("bay", "distinct_floors"),
           "features": ("balcony_share", "shop_share", "shutter_share", "long_balcony_share"),
           "light": ("lit_level", "lamp_spacing_min")}
WORDS = {"proportion": ("floor", "storey", "tall", "high", "low", "height", "proportion"),
         "rhythm": ("window", "spacing", "rhythm", "regular", "repeat", "monoton", "bay"),
         "features": ("balcon", "shop", "shutter"), "light": ("torch", "light", "lamp", "dark")}
FIELDS = ["id", "map", "plan_seed", "plot", "floors", "source", "panel", *JUDGES, "genome"]
SEED = 26                      # every random choice here (plots, pool, shuffle, bootstrap): MSCAI-26


def ratings_name(rnd):
    return f"human_ratings_{CITY}_{rnd}.csv"


def sample_name(rnd):
    return f"human_sample_{CITY}_{rnd}.csv"


# ---------------------------------------------------------------- plots and houses

def plots(maps=None, train=True):
    """(training contexts, unseen test contexts) exactly as page5.main picks them (Barcelona profile)."""
    C = citypack.load(CITY, for_tuning=True)
    prof, targets = citypack.profile(CITY, for_tuning=True), C["house_targets"]
    tr = [c for m, s in TRAIN for c in contexts(m, s, 1, prof, targets, "train", [])] if train else []
    te = [c for m in (maps or test_maps()) for c in contexts(m, 0, 3, prof, targets, "test", [])]
    return tr, te


def house(c, g, source, weights=None):
    """One house record: the genome on c's plot with the plot's planned floors, and every judge's score."""
    g = dict(g, floors=int(c.info["floors"]))
    s, res = evaluate(c, g)
    r = {"map": c.map, "plan_seed": c.plan_seed, "plot": c.pid, "floors": g["floors"], "source": source,
         "panel": s, **{j: res[j]["score"] for j in JUDGES}, "genome": json.dumps(g, sort_keys=True)}
    if weights is not None:
        r["panel_human"] = mean_score(res, weights)
    return r


def crop(m, st, x0, x1, z0, z1):
    """A block model and plan cut to the box [x0, x1) x [z0, z1), for export_viewer.export."""
    W, D = st.plots.shape
    x0, z0, x1, z1 = max(int(x0), 0), max(int(z0), 0), min(int(x1), W), min(int(z1), D)
    sl = (slice(x0, x1), slice(z0, z1))
    st2 = SimpleNamespace(L={k: st.L[k][sl] for k in ("h", "water", "tree", "steep", "h_w")}, plots=st.plots[sl],
                          square=st.square[sl], walled=np.zeros((x1 - x0, z1 - z0), dtype=bool),
                          core=(0, 0, x1 - x0, z1 - z0))
    inside = [k for k in m.blocks if x0 <= k[0] < x1 and z0 <= k[2] < z1]
    m2 = SimpleNamespace(blocks={(x - x0, y, z - z0): m.blocks[(x, y, z)] for x, y, z in inside},
                         order={(x - x0, y, z - z0): m.order[(x, y, z)] for x, y, z in inside})
    return m2, st2, (x0, z0)


def house_crop(e):
    """The house's model cut to its paved area (plot + 6 cells of street)."""
    xs, zs = np.nonzero(e.area)
    return crop(e.m, e.st, xs.min(), xs.max() + 1, zs.min(), zs.max() + 1)


def front(e):
    """The commonest outward direction of the street front (where the person stands)."""
    ds = [d for _, d in e.fronts]
    return max(set(ds), key=ds.count) if ds else (0, -1)


def front_png(e, path, px=10):
    """Front elevation seen from the street: the nearest block per (across, height) cell, in the viewer's colours."""
    from export_viewer import colour
    from PIL import Image
    dx, dz = front(e)
    best = {}
    for (x, y, z), (nm, data) in e.m.blocks.items():
        if nm == "air" or not e.area[min(max(x, 0), e.area.shape[0] - 1), min(max(z, 0), e.area.shape[1] - 1)]:
            continue
        u, depth = x * dz - z * dx, x * dx + z * dz
        if (u, y) not in best or depth > best[(u, y)][0]:
            best[(u, y)] = (depth, colour(nm, data)[0])
    us, ys = [u for u, _ in best], [y for _, y in best]
    img = np.full((max(ys) - min(ys) + 1, max(us) - min(us) + 1, 3), (185, 211, 232), dtype=np.uint8)
    for (u, y), (_, c) in best.items():
        img[max(ys) - y, u - min(us)] = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    im = Image.fromarray(img)
    im.resize((im.width * px, im.height * px), Image.NEAREST).save(path, optimize=True)


def write_set(rows, rnd, ctxs, pages):
    """The page's files for one rating set: index.json (ids only) and per house <id>.json/.bin.gz/.png."""
    from export_viewer import export
    out = Path(pages) / rnd
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    by_key = {(c.map, c.plan_seed, c.pid): c for c in ctxs}
    for r in rows:
        c = by_key[(r["map"], int(r["plan_seed"]), int(r["plot"]))]
        e = build_house(c, json.loads(r["genome"]))
        m2, st2, (x0, z0) = house_crop(e)
        meta = export(m2, st2, out / f"{r['id']}.json")
        cx, cz = e.cells.mean(0)
        top = max(y for _, y, _ in m2.blocks)
        meta.update(front=list(front(e)), centre=[float(cx - x0), float(e.base), float(cz - z0)], top=top)
        meta.pop("stages")
        (out / f"{r['id']}.json").write_text(json.dumps(meta))
        front_png(e, out / f"{r['id']}.png")
    (out / "index.json").write_text(json.dumps({"set": rnd, "city": CITY, "version": version(rows),
                                                "items": [{"id": r["id"], "type": "house"} for r in rows]}))
    size = sum(f.stat().st_size for f in out.iterdir())
    print(f"{len(rows)} houses -> {out} ({size / 1e6:.2f} MB)")


def version(rows):
    """Short hash of what each id shows: the page keeps ratings per version, so a remade set starts empty."""
    import hashlib
    return hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()[:8]


def shuffle_ids(rows, rng, prefix="h"):
    rows = [rows[i] for i in rng.permutation(len(rows))]
    for i, r in enumerate(rows):
        r["id"] = f"{prefix}{i + 1:02d}"
    return rows


def round1_genomes():
    return {int(s): g for s, g in json.loads((ROOT / "results" / "unseen_stats.json").read_text())["genomes"].items()}


def pool_genomes(rng, prof, n_random=60):
    """Generation-best genomes of the page-5 searches (before the last generation, no repeats) and random ones."""
    seen = {json.dumps(dict(g, floors=0), sort_keys=True) for g in round1_genomes().values()}
    out = []
    with (ROOT / "results" / "evolution_seeds.csv").open() as f:
        for r in csv.DictReader(f):
            k = json.dumps(dict(json.loads(r["genome"]), floors=0), sort_keys=True)
            if k not in seen:
                seen.add(k)
                out.append((json.loads(r["genome"]), f"generation {r['generation']} (seed {r['seed']})"))
    return out + [(random_genome(rng, prof), "random") for _ in range(n_random)]


def sample(res=RES, pages=PAGES, test=None, n_start=8, n_plots_evolved=3, n_pool=23):
    """Round-1 rating set (n_start + 3 * n_plots_evolved + n_pool houses, each on a different unseen plot)."""
    test = test if test is not None else plots(train=False)[1]
    rng = np.random.default_rng(SEED)
    order = [test[i] for i in rng.permutation(len(test))]
    rows = [house(c, default_genome(c), "start") for c in order[:n_start]]
    k = n_start
    for s, g in round1_genomes().items():
        rows += [house(c, g, f"evolved (seed {s})") for c in order[k:k + n_plots_evolved]]
        k += n_plots_evolved
    rest = order[k:]
    cand = [house(rest[i % len(rest)], g, src) for i, (g, src) in
            enumerate(pool_genomes(rng, citypack.profile(CITY, for_tuning=True)))]
    used = set()
    for t in np.linspace(min(r["panel"] for r in cand), max(r["panel"] for r in cand), n_pool):
        free = [r for r in cand if (r["map"], r["plot"]) not in used and r not in rows]
        if not free:
            break
        r = min(free, key=lambda r: abs(r["panel"] - t))
        used.add((r["map"], r["plot"]))
        rows.append(r)
    rows = shuffle_ids(rows, rng)
    write(Path(res) / sample_name("round1"), rows, FIELDS)
    write_set(rows, "round1", test, pages)
    src = {}
    for r in rows:
        s = r["source"].split(" (")[0].split(" ")[0]
        src[s] = src.get(s, 0) + 1
    print(f"sample: {len(rows)} houses {src}; panel {min(r['panel'] for r in rows):.2f} to "
          f"{max(r['panel'] for r in rows):.2f}")
    return rows


# ---------------------------------------------------------------- ratings, agreement and fit

def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def joined(ratings, sample_rows):
    """Sample rows that were rated, with the person's score as "human" and the note; ids checked."""
    by = {r["id"]: r for r in sample_rows}
    out = []
    for r in ratings:
        if r.get("score", "") == "":
            continue
        if r["id"] not in by:
            raise ValueError(f"rating for unknown house {r['id']!r}")
        s = float(r["score"])
        if not 0 <= s <= 10:
            raise ValueError(f"score {s} for {r['id']} is outside 0-10")
        out.append({**by[r["id"]], "human": s, "note": r.get("note", "")})
    return out


def num(rows, k):
    return np.array([float(r[k]) if r[k] not in ("", None) else np.nan for r in rows])


def spearman_ci(x, y, rng, B=2000):
    """Spearman rho with a 95% percentile bootstrap interval; None where a judge gives one value only."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        rho = spearmanr(x, y).statistic
        if not np.isfinite(rho):
            return {"rho": None, "ci95": None, "note": "constant"}
        idx = rng.integers(len(x), size=(B, len(x)))
        boot = np.array([spearmanr(x[i], y[i]).statistic for i in idx])
    lo, hi = np.nanpercentile(boot, [2.5, 97.5])
    return {"rho": round(float(rho), 3), "ci95": [round(float(lo), 3), round(float(hi), 3)]}


def design(rows):
    """Per house: gate (product of door, walk, earth / 10) times each quality judge's score. Their mean is the
    panel score, so equal weights reproduce mean_score."""
    gate = np.prod([num(rows, g) / 10 for g in GATES], axis=0)
    return gate[:, None] * np.stack([num(rows, q) for q in QUALITY], axis=1)


def nnls_fit(X, y):
    """y ~ a + X b with b >= 0 (intercept free: the person's scale does not matter, only the weights)."""
    mx, my = X.mean(0), y.mean()
    b, _ = nnls(X - mx, y - my)
    return my - mx @ b, b


def loo_rmse(X, y):
    err = []
    for i in range(len(y)):
        k = np.arange(len(y)) != i
        a, b = nnls_fit(X[k], y[k])
        err.append(y[i] - a - X[i] @ b)
    return float(np.sqrt(np.mean(np.square(err))))


def fit_weights(X, y):
    """Weights on the quality judges (sum 1), the fitted model, and leave-one-out error against equal weights
    (equal weights also get a free intercept and scale, so the comparison is fair)."""
    a, b = nnls_fit(X, y)
    w = b / b.sum() if b.sum() > 0 else np.full(len(QUALITY), 1 / len(QUALITY))
    eq = X.mean(1, keepdims=True)
    return {"weights": {q: round(float(v), 3) for q, v in zip(QUALITY, w)},
            "collapsed": bool(b.sum() == 0), "intercept": round(float(a), 3),
            "coef": {q: round(float(v), 3) for q, v in zip(QUALITY, b)},
            "loo_rmse": {"human_weights": round(loo_rmse(X, y), 3), "equal_weights": round(loo_rmse(eq, y), 3)}}


def fit(res=RES, pack=PACK, ratings=None, sample_path=None, save=True):
    """Agreement and fitted weights from round-1 ratings; writes human_check_barcelona.json/.md and the weights."""
    res = Path(res)
    rows = joined(read_csv(ratings or res / ratings_name("round1")),
                  read_csv(sample_path or res / sample_name("round1")))
    if len(rows) < 5:
        raise ValueError(f"{len(rows)} rated houses: at least 5 are needed")
    y = num(rows, "human")
    rng = np.random.default_rng(SEED)
    agree = {k: spearman_ci(num(rows, k), y, rng) for k in ("panel", *JUDGES)}
    X = design(rows)
    f = fit_weights(X, y)
    w = f["weights"]
    yh = f["intercept"] + X @ np.array([f["coef"][q] for q in QUALITY])
    resid = y - yh
    sd = float(np.sqrt(np.mean(resid ** 2))) or 1.0
    flags = []
    for q in QUALITY:
        rho = agree[q]["rho"]
        if w[q] < 0.05 and (rho is None or rho < 0.1):
            flags.append(f"{q}: weight {w[q]:.2f} and rank correlation {rho}: the ratings do not follow this judge; "
                         f"check its targets ({', '.join(TARGETS[q])}) against what you look for")
    notes = {q: [f"{r['id']}: {r['note']}" for r in rows if any(t in r["note"].lower() for t in WORDS[q])]
             for q in QUALITY}
    odd = [{"id": r["id"], "human": r["human"], "fitted": round(float(p), 2), "panel": float(r["panel"]),
            "note": r["note"]} for r, p, e in zip(rows, yh, resid) if abs(e) > 2 * sd]
    out = {"city": CITY, "n": len(rows), "agreement_spearman": agree, **f, "flags": flags,
           "notes_by_judge": {q: v for q, v in notes.items() if v}, "large_residuals": odd,
           "human_weighted_panel_rho": spearman_ci(design(rows) @ np.array(list(w.values())), y, rng),
           "ratings": str(ratings or res / ratings_name("round1"))}
    (res / f"human_check_{CITY}.json").write_text(json.dumps(out, indent=1))
    (res / f"human_check_{CITY}.md").write_text(check_md(out))
    if save:
        save_weights(pack, w)
    print(check_md(out))
    return out


def save_weights(pack, w):
    """Add or replace "judge_weights" in the pack; nothing else in the file changes (indent 1, as written)."""
    pack = Path(pack)
    C = json.loads(pack.read_text(encoding="utf-8"))
    C["judge_weights"] = w
    pack.write_text(json.dumps(C, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def fmt(a):
    if a["rho"] is None:
        return "constant (no ranking)"
    return f"{a['rho']:+.2f} [{a['ci95'][0]:+.2f}, {a['ci95'][1]:+.2f}]"


def check_md(o):
    L = [f"# Human check of the judging panel, {o['city'].capitalize()} (MSCAI-26)", "",
         f"One person rated {o['n']} houses blind (0-10). Spearman rank correlation with the panel and each judge, "
         "95% bootstrap interval (2000 resamples):", "", "| Judge | rho [95% CI] |", "|---|---|"]
    L += [f"| {k} | {fmt(a)} |" for k, a in o["agreement_spearman"].items()]
    L += ["", "## Weights fitted to the ratings", "",
          "Non-negative least squares on gate x judge score with a free intercept, normalised to sum 1. "
          "Leave-one-out RMSE (0-10 scale):", "",
          "| | " + " | ".join(QUALITY) + " | LOO RMSE |", "|---|" + "---|" * (len(QUALITY) + 1),
          "| equal (panel) | " + " | ".join("0.25" for _ in QUALITY) + f" | {o['loo_rmse']['equal_weights']:.2f} |",
          "| fitted | " + " | ".join(f"{o['weights'][q]:.2f}" for q in QUALITY)
          + f" | {o['loo_rmse']['human_weights']:.2f} |", "",
          f"Human-weighted panel against the ratings: rho {fmt(o['human_weighted_panel_rho'])}."]
    if o["collapsed"]:
        L += ["", "**The ratings follow none of the quality judges: weights left equal.**"]
    nz = [q for q in QUALITY if o["weights"][q] > 0]
    if len(nz) == 1:
        L += ["", f"**All weight is on one judge ({nz[0]}).**"]
    L += ["", "## Targets to check (not changed automatically)", ""]
    L += [f"- {f}" for f in o["flags"]] or ["- none flagged"]
    for q, v in o["notes_by_judge"].items():
        L += [f"- notes about {q}: " + "; ".join(v)]
    if o["large_residuals"]:
        L += ["", "Houses the fitted panel explains worst (residual over 2 RMSE):", ""]
        L += [f"- {r['id']}: rated {r['human']:g}, fitted {r['fitted']:.1f}, panel {r['panel']:.2f}. {r['note']}"
              for r in o["large_residuals"]]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- round 2

def evolve(res=RES, pages=PAGES, pack=PACK, train=None, test=None, seeds=SEEDS, gens=GENS, pop=POP, round1=None,
           exclude=None, n_round2=10):
    """Re-run the page-5 search with the pack's judge_weights; compare round-1 and round-2 genomes on the unseen
    plots under the equal and the human-weighted panel; write a blind round-2 rating set."""
    res = Path(res)
    w = json.loads(Path(pack).read_text(encoding="utf-8")).get("judge_weights")
    if not w:
        raise ValueError(f"{pack} has no judge_weights: run fit first")
    if train is None or test is None:
        train, test = plots()
    r1 = round1 or round1_genomes()
    seed_rows, r2 = [], {}
    for s in seeds:
        rows = run(train, gens, pop, s, out=None, weights=w)
        r2[s] = json.loads(rows[-1]["genome"])
        seed_rows += rows
        print(f"round 2, seed {s}: best (human-weighted) {rows[0]['best']:.2f} -> {rows[-1]['best']:.2f}")
    write(res / f"human_evolution_seeds_{CITY}_round2.csv", seed_rows,
          ["seed", "generation", "best", "mean", "default", "plot", "genome", "scores"])
    raw, per = [], []
    for c in test:
        p = {}
        for rnd, G in (("round1", r1), ("round2", r2)):
            for s in seeds:
                r = house(c, G[s], rnd, w)
                raw.append({**r, "round": rnd, "search_seed": s})
                for k in ("panel", "panel_human"):
                    p.setdefault((rnd, k), []).append(r[k])
        per.append({k: float(np.mean(v)) for k, v in p.items()})
    write(res / f"human_unseen_plots_{CITY}_round2.csv", raw,
          ["map", "plan_seed", "plot", "round", "search_seed", "panel", "panel_human", *JUDGES, "genome"])
    out = {"city": CITY, "weights": w, "search": {"seeds": list(seeds), "generations": gens, "pop": pop},
           "plots": len(per), "genomes_round2": {str(s): g for s, g in r2.items()}}
    for k, name in (("panel", "equal_panel"), ("panel_human", "human_panel")):
        a, b = [q[("round1", k)] for q in per], [q[("round2", k)] for q in per]
        out[name] = {"round1_mean": round(float(np.mean(a)), 3), "round2_mean": round(float(np.mean(b)), 3),
                     **paired(a, b)}
    (res / f"human_round2_{CITY}.json").write_text(json.dumps(out, indent=1))
    md = [f"# Round 2: house search with the human-weighted panel, {CITY.capitalize()} (MSCAI-26)", "",
          f"Weights: {w}. Search as page 5: seeds {list(seeds)}, {gens} generations, population {pop}, same "
          f"training plots. Unseen plots: {len(per)}; per plot the mean over the seeds' genomes. Wilcoxon "
          "signed-rank test of round 2 against round 1.", "",
          "| Panel | round 1 | round 2 | better / worse | p | rank-biserial r |", "|---|---|---|---|---|---|"]
    for name, label in (("equal_panel", "equal weights (page 5)"), ("human_panel", "human-weighted")):
        o = out[name]
        md.append(f"| {label} | {o['round1_mean']:.2f} | {o['round2_mean']:.2f} | {o['better']} / {o['worse']} | "
                  f"{o['p']:.3g} | {o['rank_biserial']:+.2f} |")
    (res / f"human_round2_{CITY}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))

    # round-2 rating set: n_round2 unseen plots the round-1 set did not show, each with the round-1 and the
    # round-2 genome of the same seed
    if exclude is None:
        p1 = res / sample_name("round1")
        exclude = {(r["map"], int(r["plot"])) for r in read_csv(p1)} if p1.exists() else set()
    rng = np.random.default_rng(SEED + 2)
    fresh = [c for c in test if (c.map, c.pid) not in exclude] or list(test)
    chosen = [fresh[i] for i in rng.permutation(len(fresh))[:n_round2]]
    rows = []
    for i, c in enumerate(chosen):
        s = seeds[i % len(seeds)]
        for rnd, G in (("round1", r1), ("round2", r2)):
            r = house(c, G[s], f"{rnd} (seed {s})", w)
            rows.append({**r, "pair": f"{c.map}:{c.pid}"})
    rows = shuffle_ids(rows, rng, "k")
    write(res / sample_name("round2"), rows, [*FIELDS, "panel_human", "pair"])
    write_set(rows, "round2", test, pages)
    return out


def compare(res=RES, ratings=None, sample_path=None):
    """The person's round-2 ratings: mean score of round-1 against round-2 houses, Wilcoxon paired by plot."""
    res = Path(res)
    rows = joined(read_csv(ratings or res / ratings_name("round2")),
                  read_csv(sample_path or res / sample_name("round2")))
    by = {}
    for r in rows:
        by.setdefault(r["pair"], {})[r["source"].split(" ")[0]] = r["human"]
    pairs = [p for p in by.values() if len(p) == 2]
    if not pairs:
        raise ValueError("no plot has both of its houses rated")
    a, b = [p["round1"] for p in pairs], [p["round2"] for p in pairs]
    out = {"city": CITY, "pairs": len(pairs), "round1_mean": round(float(np.mean(a)), 3),
           "round2_mean": round(float(np.mean(b)), 3), **paired(a, b)}
    (res / f"human_compare_{CITY}_round2.json").write_text(json.dumps(out, indent=1))
    md = (f"# Round 2 check by the person, {CITY.capitalize()} (MSCAI-26)\n\n{len(pairs)} unseen plots, each with "
          f"the round-1 and the round-2 house, rated blind. Mean score: round 1 {out['round1_mean']:.2f}, round 2 "
          f"{out['round2_mean']:.2f}; round 2 better on {out['better']}, worse on {out['worse']} plots; Wilcoxon "
          f"signed-rank p = {out['p']:.3g}, rank-biserial r = {out['rank_biserial']:+.2f}.\n")
    (res / f"human_compare_{CITY}_round2.md").write_text(md)
    print(md)
    return out


# ---------------------------------------------------------------- other parts of the city (no evolution loop)

# no church: make_city builds have none (gotic_build builds one only for landmarks.plan_v2 plans)
KINDS = {"bridge": "span (cells)", "square": "area (cells)",
         "wall": "height (blocks)", "street": "width (cells)", "aqueduct": "height above ground (blocks)",
         "city": "built share of the map"}
PER_MAP, PER_KIND, N_CITY, MARGIN, WINDOW, HOUSE_CUT = 3, 8, 6, 6, 32, 6


def components(mask, min_size):
    """Connected parts of a 2D mask, largest first: [(cells (n, 2) array)]."""
    from scipy.ndimage import label
    lab, n = label(mask)
    parts = [np.argwhere(lab == i) for i in range(1, n + 1)]
    return sorted((c for c in parts if len(c) >= min_size), key=len, reverse=True)


def windows(mask, rng, k, size=WINDOW):
    """Up to k square windows centred on cells of mask, at least `size` apart (seeded)."""
    cells = np.argwhere(mask)
    out = []
    for i in rng.permutation(len(cells)):
        c = cells[i]
        if all(np.abs(c - o).max() >= size for o in out):
            out.append(c)
        if len(out) == k:
            break
    return [(c[0] - size // 2, c[0] + size // 2, c[1] - size // 2, c[1] + size // 2, c) for c in out]


def city_parts(m, st, summary, rng):
    """Candidate items on one built city: (kind, box x0, x1, z0, z1, measure). Measures are read from the build."""
    from export_viewer import story
    from scipy.ndimage import distance_transform_edt
    W, D = st.plots.shape
    h = st.L["h"].astype(int)
    stage = np.full((W, D), -1)
    top = np.zeros((W, D), dtype=int)
    for k, (sidx, _) in story(m, st).items():
        x, y, z = k
        if 0 <= x < W and 0 <= z < D and m.blocks[k][0] != "air":
            stage[x, z] = max(stage[x, z], sidx)
            top[x, z] = max(top[x, z], y)
    out = []

    def box(cells):
        """A square box around the part with MARGIN cells around it (square, so the picture is not stretched)."""
        lo, hi = cells.min(0), cells.max(0)
        half = int((hi - lo).max()) // 2 + MARGIN + 1
        (cx, cz) = (lo + hi) // 2
        return cx - half, cx + half, cz - half, cz + half

    for c in components(stage == 8, 3)[:PER_MAP]:
        span = int((c.max(0) - c.min(0)).max()) + 1
        out.append(("bridge", *box(c), span))
    for c in components(st.square, 20)[:PER_MAP]:
        out.append(("square", *box(c), len(c)))
    for kind, mask in (("wall", (stage == 2) | (stage == 9)), ("aqueduct", stage == 10)):
        for x0, x1, z0, z1, _ in windows(mask, rng, PER_MAP):
            sub = mask[max(x0, 0):x1, max(z0, 0):z1]
            hs = (top - h)[max(x0, 0):x1, max(z0, 0):z1][sub]
            out.append((kind, x0, x1, z0, z1, int(hs.max())))
    street = st.street & ~st.square
    edt = distance_transform_edt(street)
    for x0, x1, z0, z1, c in windows(street, rng, PER_MAP):
        out.append(("street", x0, x1, z0, z1, round(float(2 * edt[max(c[0] - 2, 0):c[0] + 3,
                                                                    max(c[1] - 2, 0):c[1] + 3].max() - 1), 1)))
    cx, cz, cw, cd = st.core
    mx, mz = cx + cw // 2, cz + cd // 2
    out.append(("city", mx - 64, mx + 64, mz - 64, mz + 64, round(summary["city_area"] / summary["map_area"], 3)))
    return out


def sample_elements(res=RES, pages=PAGES, maps=None, seed=0):
    """Rating set "elements": bridges, squares, walls and gates, streets, the aqueduct and whole cities,
    from make_city builds of Barcelona on unseen test maps (seed 0). Up to PER_KIND items per kind, N_CITY cities."""
    import make_city
    from export_viewer import export, thumbnail
    rng = np.random.default_rng(SEED + 1)
    maps = maps or [test_maps()[i] for i in rng.permutation(len(test_maps()))[:N_CITY + 2]]
    cand, built = [], {}
    for name in maps:
        if sum(1 for c in cand if c[0] == "city") >= N_CITY:
            break
        try:
            P, m, summary = make_city.make(CITY, name, seed)
        except Exception as ex:                       # a map the build fails on: logged, not hidden
            print(f"{name}: build failed ({type(ex).__name__}: {ex})")
            continue
        built[name] = (m, P["state"])
        cand += [(kind, name, *rest) for kind, *rest in city_parts(m, P["state"], summary, rng)]
        print(f"{name}: {len(cand)} candidates so far")
    rows = []
    for kind in KINDS:
        mine = [c for c in cand if c[0] == kind]
        k = N_CITY if kind == "city" else PER_KIND
        rows += [mine[i] for i in sorted(rng.permutation(len(mine))[:k])]
    rows = [{"type": kind, "map": name, "seed": seed, "x0": x0, "x1": x1, "z0": z0, "z1": z1,
             "measure": KINDS[kind], "value": v} for kind, name, x0, x1, z0, z1, v in rows]
    rows = shuffle_ids(rows, rng, "e")
    out = Path(pages) / "elements"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    for r in rows:
        m, st = built[r["map"]]
        m2, st2, (x0, z0) = crop(m, st, r["x0"], r["x1"], r["z0"], r["z1"])
        if r["type"] != "city":           # houses cut to their ground floor, so they do not hide the part rated
            hh = st2.L["h"]
            keep = [k for k in m2.blocks if m2.order[k][1] not in ("roman houses", "medieval houses")
                    or k[1] <= hh[k[0], k[2]] + HOUSE_CUT]
            m2.blocks = {k: m2.blocks[k] for k in keep}
            m2.order = {k: m2.order[k] for k in keep}
        meta = export(m2, st2, out / f"{r['id']}.json")
        W, D = meta["W"], meta["D"]
        ground = int(np.median(st2.L["h"]))
        meta.update(centre=[W / 2, ground, D / 2], top=max(y for _, y, _ in m2.blocks) if m2.blocks else ground + 10,
                    front=[-0.6, 0.8])
        meta.pop("stages")
        (out / f"{r['id']}.json").write_text(json.dumps(meta))
        thumbnail(out / f"{r['id']}.json", out / f"{r['id']}.png", px=max(256, 4 * max(W, D)))
    (out / "index.json").write_text(json.dumps({"set": "elements", "city": CITY, "version": version(rows), "items": [
        {"id": r["id"], "type": r["type"]} for r in sorted(rows, key=lambda r: list(KINDS).index(r["type"]))]}))
    write(Path(res) / sample_name("elements"), rows, ["id", "type", "map", "seed", "x0", "x1", "z0", "z1",
                                                      "measure", "value"])
    size = sum(f.stat().st_size for f in out.iterdir())
    print(f"{len(rows)} items -> {out} ({size / 1e6:.2f} MB): "
          + ", ".join(f"{k} {sum(r['type'] == k for r in rows)}" for k in KINDS))
    return rows


def elements(res=RES, ratings=None, sample_path=None):
    """Ratings of the other parts: per kind the mean, the notes, Spearman with the program measure, and what to
    change (the lowest-rated items with their notes). Suggestions only: no setting is changed."""
    res = Path(res)
    by = {r["id"]: r for r in read_csv(sample_path or res / sample_name("elements"))}
    rated = []
    for r in read_csv(ratings or res / ratings_name("elements")):
        if r.get("score", "") == "":
            continue
        if r["id"] not in by:
            raise ValueError(f"rating for unknown item {r['id']!r}")
        rated.append({**by[r["id"]], "human": float(r["score"]), "note": r.get("note", "")})
    rng = np.random.default_rng(SEED)
    out = {"city": CITY, "n": len(rated), "kinds": {}}
    for kind in KINDS:
        rs = [r for r in rated if r["type"] == kind]
        if not rs:
            continue
        y, v = num(rs, "human"), num(rs, "value")
        low = sorted(rs, key=lambda r: r["human"])[:3]
        out["kinds"][kind] = {
            "n": len(rs), "mean": round(float(y.mean()), 2),
            "sd": round(float(y.std(ddof=1)), 2) if len(rs) > 1 else None,
            "measure": KINDS[kind],
            "spearman_with_measure": spearman_ci(v, y, rng) if len(rs) >= 4 else {"rho": None, "note": "under 4 rated"},
            "notes": [f"{r['id']} ({r['human']:g}): {r['note']}" for r in rs if r["note"]],
            "lowest": [{"id": r["id"], "score": r["human"], "map": r["map"], "value": float(r["value"]),
                        "note": r["note"]} for r in low]}
    (res / f"human_ratings_{CITY}_elements.json").write_text(json.dumps(out, indent=1))
    L = [f"# Ratings of the other parts of the city, {CITY.capitalize()} (MSCAI-26)", "",
         f"{out['n']} items rated blind (0-10), built by make_city.py on unseen maps. Suggestions only: no "
         "generator setting is changed from these ratings.", "",
         "| Part | n | mean (SD) | program measure | Spearman with the measure [95% CI] |", "|---|---|---|---|---|"]
    for kind, k in out["kinds"].items():
        sp = k["spearman_with_measure"]
        L.append(f"| {kind} | {k['n']} | {k['mean']:.1f} ({k['sd'] if k['sd'] is not None else '-'}) | "
                 f"{k['measure']} | {fmt(sp) if 'ci95' in sp else sp.get('note', '')} |")
    L += ["", "## What to change (lowest-rated parts first)", ""]
    for kind, k in sorted(out["kinds"].items(), key=lambda t: t[1]["mean"]):
        sp = k["spearman_with_measure"].get("rho")
        hint = "" if sp is None or abs(sp) < 0.3 else (
            f" Scores rise with {k['measure']} (rho {sp:+.2f}): try larger values." if sp > 0 else
            f" Scores fall as {k['measure']} rises (rho {sp:+.2f}): try smaller values.")
        L.append(f"- **{kind}** (mean {k['mean']:.1f}).{hint} Lowest: " + "; ".join(
            f"{r['id']} on {r['map']} ({r['score']:g}, {k['measure']} {r['value']:g})"
            + (f": {r['note']}" if r["note"] else "") for r in k["lowest"]))
    L += ["", "## Notes", ""] + [f"- {kind}: {n}" for kind, k in out["kinds"].items() for n in k["notes"]]
    (res / f"human_ratings_{CITY}_elements.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("cmd", choices=["sample", "fit", "evolve", "feedback", "compare", "sample-elements", "elements"])
    a.add_argument("--ratings", help="ratings CSV (id,score,note); default results/human_ratings_barcelona_<round>.csv")
    a.add_argument("--results", default=str(RES), help="folder for every output (default results/)")
    a.add_argument("--pages", default=str(PAGES), help="folder for the rating page's sets (default tools/viewer/rate/)")
    a.add_argument("--pack", default=str(PACK), help="city.json that receives judge_weights")
    a.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    a.add_argument("--generations", type=int, default=GENS)
    a.add_argument("--pop", type=int, default=POP)
    a.add_argument("--maps", nargs="+", help="unseen test maps (default every page-5 test map)")
    o = a.parse_args(argv)
    res, pages = Path(o.results), Path(o.pages)
    res.mkdir(parents=True, exist_ok=True)
    if o.cmd == "sample":
        return sample(res, pages, plots(o.maps, train=False)[1])
    if o.cmd == "compare":
        return compare(res, o.ratings)
    if o.cmd == "sample-elements":
        return sample_elements(res, pages, o.maps)
    if o.cmd == "elements":
        return elements(res, o.ratings)
    if o.cmd in ("fit", "feedback"):
        fit(res, o.pack, o.ratings)
    if o.cmd in ("evolve", "feedback"):
        train, test = plots(o.maps)
        evolve(res, pages, o.pack, train, test, tuple(o.seeds), o.generations, o.pop)


if __name__ == "__main__":
    main()
