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
fit      The person's ratings (results/human_ratings_barcelona_round1.csv: id,type,likeness,quality,best_worst,note;
         two 7-point Likert scales and best/worst marks; weights are fitted to the ranking likeness + 1.5 x
         best_worst, ties by quality; quality is reported; overall notes from human_notes_barcelona_<set>.md) against the panel and
         each judge (Spearman, 95% bootstrap interval) -> results/human_check_barcelona.json/.md; weights on the
         four quality judges fitted to the ratings (non-negative least squares, normalised to sum 1; the gates
         still multiply) -> cities/barcelona/city.json "judge_weights". Targets are never changed: judges the
         person does not follow are flagged in the .md.
evolve   Round 2: the page-5 search (same training plots, seeds, generations, population) with the
         human-weighted panel; round-1 and round-2 genomes on the same unseen plots under both panels ->
         results/human_*_round2.*; and a blind round-2 rating set (round-1 and round-2 best on the same plots).
compare  The person's round-2 ratings: round-1 against round-2 houses, Wilcoxon paired by plot.
sample-elements  The other parts of the city (bridges, squares, walls, streets, aqueduct, whole cities) -> set
         "elements2" (the rated set "elements" predates the aqueduct-window fix, MSCAI-27).
reexport Write the blocks of the rated sets (round1, elements) again in the current viewer format; ids, crops and
         index.json unchanged, so saved ratings stay valid.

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


def write_house(r, c, out):
    """One house's page files: <id>.json/.bin.gz (the viewer's format) and the front picture <id>.png."""
    from export_viewer import export
    e = build_house(c, json.loads(r["genome"]))
    m2, st2, (x0, z0) = house_crop(e)
    meta = export(m2, st2, out / f"{r['id']}.json")
    cx, cz = e.cells.mean(0)
    top = max(y for _, y, _ in m2.blocks)
    meta.update(front=list(front(e)), centre=[float(cx - x0), float(e.base), float(cz - z0)], top=top)
    meta.pop("stages")
    (out / f"{r['id']}.json").write_text(json.dumps(meta))
    front_png(e, out / f"{r['id']}.png")


def write_set(rows, rnd, ctxs, pages):
    """The page's files for one rating set: index.json (ids only) and per house <id>.json/.bin.gz/.png."""
    out = Path(pages) / rnd
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    by_key = {(c.map, c.plan_seed, c.pid): c for c in ctxs}
    for r in rows:
        write_house(r, by_key[(r["map"], int(r["plan_seed"]), int(r["plot"]))], out)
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


LIKERT = {"likeness": ("Not at all", "Very little", "A little", "Somewhat", "Quite a lot", "Very much", "Exactly"),
          "quality": ("Very poor", "Poor", "Below average", "Acceptable", "Good", "Very good", "Excellent")}


BW = 1.5                       # weight of a best (+1) / worst (-1) mark in the ranking score, in Likert points


def joined(ratings, sample_rows):
    """Sample rows rated on both 7-point Likert questions: "human" = likeness (what the judges measure: likeness
    to the photographs' targets), "quality" = how well made; with the note and the best/worst mark of the page
    (best_worst +1 / -1 / 0; missing in the older CSV = 0). "rank" = likeness + BW x best_worst, ties broken by
    quality (+ quality / 100): the ranking that Spearman and the weight fit use. Ids and values checked."""
    by = {r["id"]: r for r in sample_rows}
    out = []
    for r in ratings:
        if r.get("likeness", "") in ("", None) or r.get("quality", "") in ("", None):
            continue
        if r["id"] not in by:
            raise ValueError(f"rating for unknown item {r['id']!r}")
        v = {k: int(r[k]) for k in LIKERT}
        if not all(1 <= x <= 7 for x in v.values()):
            raise ValueError(f"ratings {v} for {r['id']} are outside 1-7")
        bw = int(r.get("best_worst") or 0)
        if bw not in (-1, 0, 1):
            raise ValueError(f"best_worst {bw} for {r['id']} is not -1, 0 or 1")
        out.append({**by[r["id"]], "human": v["likeness"], "quality": v["quality"], "best_worst": bw,
                    "rank": v["likeness"] + BW * bw + v["quality"] / 100, "note": r.get("note", "") or ""})
    return out


def primary(rows):
    return num(rows, "human") + BW * np.array([r["best_worst"] for r in rows], dtype=float)


def ranking(rows):
    """How much ranking information the ratings hold: counts of rated, best and worst; no_ranking when every rated
    item has the same likeness and none is marked best or worst (quality alone only breaks ties)."""
    y = primary(rows)
    return {"rated": len(rows), "best": sum(r["best_worst"] == 1 for r in rows),
            "worst": sum(r["best_worst"] == -1 for r in rows), "no_ranking": bool(len(y) and np.ptp(y) == 0)}


def score(rows):
    """The ranking score per item; constant when there is no ranking information, so that a quality answer that
    differs on one item does not become the whole ranking (round 1: 39 of 40 houses 4/4, one 4/2)."""
    return primary(rows) if ranking(rows)["no_ranking"] else num(rows, "rank")


NO_RANKING = ("No ranking information: every rated item has the same answers and none is marked best or worst, "
              "so the correlations and weights below say nothing about what the person prefers.")


def overall_notes(res, rnd):
    """The page's overall notes (results/human_notes_barcelona_<set>.md), or "" when there are none."""
    p = Path(res) / f"human_notes_{CITY}_{rnd}.md"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def notes_md(text):
    """Overall notes for a summary: headings moved one level down under "## Overall notes"."""
    if not text:
        return []
    lines = "\n".join(ln for ln in text.splitlines() if not ln.startswith("# ")).strip().splitlines()
    return ["", "## Overall notes (from the page)", ""] + [("#" + ln if ln.startswith("##") else ln) for ln in lines]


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
    y, yq = score(rows), num(rows, "quality")      # y: likeness + best/worst, ties by quality
    rng = np.random.default_rng(SEED)
    agree = {k: spearman_ci(num(rows, k), y, rng) for k in ("panel", *JUDGES)}
    agree_q = {k: spearman_ci(num(rows, k), yq, rng) for k in ("panel", *JUDGES)}
    X = design(rows)
    f = fit_weights(X, y)                      # likeness: used in round 2
    fq = fit_weights(X, yq)                    # quality: for information only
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
    odd = [{"id": r["id"], "human": round(float(r["rank"]), 2), "fitted": round(float(p), 2), "panel": float(r["panel"]),
            "note": r["note"]} for r, p, e in zip(rows, yh, resid) if abs(e) > 2 * sd]
    out = {"city": CITY, "n": len(rows), "ranking": ranking(rows),
           "fitted_to": f"likeness (1-7) + {BW:g} x best_worst, ties by quality", "agreement_spearman": agree,
           "agreement_spearman_quality": agree_q, **f,
           "quality_fit_information_only": {k: fq[k] for k in ("weights", "loo_rmse", "collapsed")}, "flags": flags,
           "notes_by_judge": {q: v for q, v in notes.items() if v}, "large_residuals": odd,
           "human_weighted_panel_rho": spearman_ci(design(rows) @ np.array(list(w.values())), y, rng),
           "ratings": str(ratings or res / ratings_name("round1")),
           "overall_notes": overall_notes(res, "round1")}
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
         f"One person rated {o['n']} houses blind on two 7-point Likert scales: likeness (how much it looks like "
         "the Barcelona in the photographs) and quality (how well made as part of a city). Spearman rank "
         f"correlation with the panel and each judge, 95% bootstrap interval (2000 resamples). Rated "
         f"{o['ranking']['rated']}, marked best {o['ranking']['best']}, worst {o['ranking']['worst']}; the likeness "
         f"column ranks by likeness + {BW:g} x best/worst (best +1, worst -1), ties broken by quality.", ""]
    if o["ranking"]["no_ranking"]:
        L += [f"**{NO_RANKING}**", ""]
    L += [
         "| Judge | likeness: rho [95% CI] | quality: rho [95% CI] |", "|---|---|---|"]
    L += [f"| {k} | {fmt(a)} | {fmt(o['agreement_spearman_quality'][k])} |" for k, a in o["agreement_spearman"].items()]
    L += ["", "## Weights fitted to the ratings", "",
          "Fitted to the likeness ranking score (the judges measure likeness to the photographs' targets); these weights "
          "drive round 2. Non-negative least squares on gate x judge score with a free intercept, normalised to sum "
          "1. Leave-one-out RMSE (Likert points):", "",
          "| | " + " | ".join(QUALITY) + " | LOO RMSE |", "|---|" + "---|" * (len(QUALITY) + 1),
          "| equal (panel) | " + " | ".join("0.25" for _ in QUALITY) + f" | {o['loo_rmse']['equal_weights']:.2f} |",
          "| fitted | " + " | ".join(f"{o['weights'][q]:.2f}" for q in QUALITY)
          + f" | {o['loo_rmse']['human_weights']:.2f} |", "",
          "| fitted to quality (information only) | " + " | ".join(
              f"{o['quality_fit_information_only']['weights'][q]:.2f}" for q in QUALITY)
          + f" | {o['quality_fit_information_only']['loo_rmse']['human_weights']:.2f} |", "",
          f"Human-weighted panel against the likeness ratings: rho {fmt(o['human_weighted_panel_rho'])}."]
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
    L += notes_md(o.get("overall_notes", ""))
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
    """The person's round-2 ratings: round-1 against round-2 houses on likeness and quality, Wilcoxon paired by
    plot."""
    res = Path(res)
    rows = joined(read_csv(ratings or res / ratings_name("round2")),
                  read_csv(sample_path or res / sample_name("round2")))
    by = {}
    for r in rows:
        by.setdefault(r["pair"], {})[r["source"].split(" ")[0]] = r
    pairs = [p for p in by.values() if len(p) == 2]
    if not pairs:
        raise ValueError("no plot has both of its houses rated")
    out = {"city": CITY, "pairs": len(pairs), "marks": ranking(rows), "overall_notes": overall_notes(res, "round2")}
    for k, name in (("rank", "ranking"), ("human", "likeness"), ("quality", "quality")):
        a, b = [p["round1"][k] for p in pairs], [p["round2"][k] for p in pairs]
        out[name] = {"round1_median": float(np.median(a)), "round2_median": float(np.median(b)),
                     "round1_mean": round(float(np.mean(a)), 3), "round2_mean": round(float(np.mean(b)), 3),
                     **paired(a, b)}
    (res / f"human_compare_{CITY}_round2.json").write_text(json.dumps(out, indent=1))
    md = [f"# Round 2 check by the person, {CITY.capitalize()} (MSCAI-26)", "",
          f"{len(pairs)} unseen plots, each with the round-1 and the round-2 house, rated blind on two 7-point "
          f"Likert scales. Wilcoxon signed-rank test paired by plot. Rated {out['marks']['rated']}, marked best "
          f"{out['marks']['best']}, worst {out['marks']['worst']}; ranking = likeness + {BW:g} x best/worst, "
          "ties by quality.", "",
          "| Question | round 1 median (mean) | round 2 median (mean) | better / worse | p | rank-biserial r |",
          "|---|---|---|---|---|---|"]
    for name in ("ranking", "likeness", "quality"):
        o = out[name]
        md.append(f"| {name} | {o['round1_median']:g} ({o['round1_mean']:.2f}) | {o['round2_median']:g} "
                  f"({o['round2_mean']:.2f}) | {o['better']} / {o['worse']} | {o['p']:.3g} | "
                  f"{o['rank_biserial']:+.2f} |")
    md += notes_md(out["overall_notes"])
    (res / f"human_compare_{CITY}_round2.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return out


# ---------------------------------------------------------------- other parts of the city (no evolution loop)

# no church: make_city builds have none (gotic_build builds one only for landmarks.plan_v2 plans)
KINDS = {"bridge": "span (cells)", "square": "area (cells)",
         "wall": "height (blocks)", "street": "width (cells)", "aqueduct": "height above ground (blocks)",
         "city": "built share of the map"}
PER_MAP, PER_KIND, N_CITY, MARGIN, WINDOW, HOUSE_CUT, AQ_MIN = 3, 8, 6, 6, 32, 6, 12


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
    # The aqueduct stage also holds the fountain: a 5 x 5 pool in a square, fed by a buried conduit that sets no
    # blocks, often far from the channel. Windows centred anywhere on the stage gave each map one window on the
    # fountain alone (5 of the 8 aqueduct items of the rated "elements" set showed no aqueduct; MSCAI-27):
    # the aqueduct's windows are taken on the channel only (fountain patch removed, status "ok") and must hold
    # at least AQ_MIN channel cells.
    channel = stage == 10
    aq = (getattr(m, "log", None) or {}).get("aqueduct") or {}
    if aq.get("status") != "ok":
        channel[:] = False
    elif aq.get("fountain"):
        fx, fz = aq["fountain"]
        channel[max(fx - 2, 0):fx + 3, max(fz - 2, 0):fz + 3] = False
    for kind, mask in (("wall", (stage == 2) | (stage == 9)), ("aqueduct", channel)):
        for x0, x1, z0, z1, _ in windows(mask, rng, PER_MAP):
            sub = mask[max(x0, 0):x1, max(z0, 0):z1]
            if kind == "aqueduct" and sub.sum() < AQ_MIN:
                continue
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


def write_element(r, m, st, out):
    """One item's page files: <id>.json/.bin.gz (crop of the build; houses cut to HOUSE_CUT blocks above the
    ground unless the item is a whole city) and the top-down picture <id>.png."""
    from export_viewer import export, thumbnail
    m2, st2, (x0, z0) = crop(m, st, int(r["x0"]), int(r["x1"]), int(r["z0"]), int(r["z1"]))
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


def sample_elements(res=RES, pages=PAGES, maps=None, seed=0, set_name="elements2"):
    """Rating set `set_name`: bridges, squares, walls and gates, streets, the aqueduct and whole cities,
    from make_city builds of Barcelona on unseen test maps (seed 0). Up to PER_KIND items per kind, N_CITY cities.
    The set "elements" (rated) was made before the aqueduct fix in city_parts: new samples go to "elements2"."""
    import make_city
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
    out = Path(pages) / set_name
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    for r in rows:
        write_element(r, *built[r["map"]], out)
    (out / "index.json").write_text(json.dumps({"set": set_name, "city": CITY, "version": version(rows), "items": [
        {"id": r["id"], "type": r["type"]} for r in sorted(rows, key=lambda r: list(KINDS).index(r["type"]))]}))
    write(Path(res) / sample_name(set_name), rows, ["id", "type", "map", "seed", "x0", "x1", "z0", "z1",
                                                      "measure", "value"])
    size = sum(f.stat().st_size for f in out.iterdir())
    print(f"{len(rows)} items -> {out} ({size / 1e6:.2f} MB): "
          + ", ".join(f"{k} {sum(r['type'] == k for r in rows)}" for k in KINDS))
    return rows


def elements(res=RES, ratings=None, sample_path=None):
    """Ratings of the other parts: per kind the median and the count of each answer for both questions, the
    notes, Spearman with the program measure, and what to change (the lowest-rated items with their notes).
    Suggestions only: no setting is changed."""
    res = Path(res)
    rated = joined(read_csv(ratings or res / ratings_name("elements")),
                   read_csv(sample_path or res / sample_name("elements")))
    rng = np.random.default_rng(SEED)
    out = {"city": CITY, "n": len(rated), "kinds": {}}
    for kind in KINDS:
        rs = [r for r in rated if r["type"] == kind]
        if not rs:
            continue
        v = num(rs, "value")
        k = {"n": len(rs), "measure": KINDS[kind], **ranking(rs)}
        for col, q in (("rank", "ranking"), ("human", "likeness"), ("quality", "quality")):
            y = score(rs) if col == "rank" else num(rs, col)
            k[q] = {"median": float(np.median(y)), "counts": {str(i): int((y == i).sum()) for i in range(1, 8)},
                    "spearman_with_measure": spearman_ci(v, y, rng) if len(rs) >= 4 else
                    {"rho": None, "note": "under 4 rated"}}
        k["notes"] = [f"{r['id']} ({r['human']}/{r['quality']}): {r['note']}" for r in rs if r["note"]]
        k["lowest"] = [{"id": r["id"], "likeness": r["human"], "quality": r["quality"], "map": r["map"],
                        "value": float(r["value"]), "note": r["note"]}
                       for r in sorted(rs, key=lambda r: (r["rank"], r["human"] + r["quality"]))[:3]]
        k["best_ids"] = [r["id"] for r in rs if r["best_worst"] == 1]
        out["kinds"][kind] = k
    out["overall_notes"] = overall_notes(res, "elements")
    (res / f"human_ratings_{CITY}_elements.json").write_text(json.dumps(out, indent=1))
    L = [f"# Ratings of the other parts of the city, {CITY.capitalize()} (MSCAI-26)", "",
         f"{out['n']} items rated blind on two 7-point Likert scales (likeness to the photographs; quality as part "
         "of a city), built by make_city.py on unseen maps. Medians and the count of each answer 1-7. Suggestions "
         f"only: no generator setting is changed from these ratings. Ranking = likeness + {BW:g} x best/worst "
         "(best +1, worst -1), ties broken by quality.", "",
         "| Part | n | best / worst | likeness median | likeness 1-7 | quality median | quality 1-7 | program measure | "
         "Spearman with the measure: ranking; likeness; quality |", "|---|---|---|---|---|---|---|---|---|"]
    sp = lambda a: fmt(a) if "ci95" in a else a.get("note", "")  # noqa: E731
    for kind, k in out["kinds"].items():
        rk = "no ranking information" if k["no_ranking"] else sp(k["ranking"]["spearman_with_measure"])
        L.append(f"| {kind} | {k['n']} | {k['best']} / {k['worst']} | {k['likeness']['median']:g} | "
                 f"{' '.join(map(str, k['likeness']['counts'].values()))} | {k['quality']['median']:g} | "
                 f"{' '.join(map(str, k['quality']['counts'].values()))} | {k['measure']} | "
                 f"{rk}; {sp(k['likeness']['spearman_with_measure'])}; {sp(k['quality']['spearman_with_measure'])} |")
    L += ["", "## What to change (lowest-rated parts first)", ""]
    for kind, k in sorted(out["kinds"].items(), key=lambda t: t[1]["likeness"]["median"] + t[1]["quality"]["median"]):
        hints = []
        for q in ("ranking", "likeness", "quality"):
            rho = k[q]["spearman_with_measure"].get("rho")
            if rho is not None and abs(rho) >= 0.3:
                hints.append(f"{q} rises with {k['measure']} (rho {rho:+.2f}): try larger values" if rho > 0 else
                             f"{q} falls as {k['measure']} rises (rho {rho:+.2f}): try smaller values")
        L.append(f"- **{kind}** (medians: likeness {k['likeness']['median']:g}, quality {k['quality']['median']:g})."
                 + (" " + "; ".join(hints) + "." if hints else "") + " Lowest: " + "; ".join(
            f"{r['id']} on {r['map']} ({r['likeness']}/{r['quality']}, {k['measure']} {r['value']:g})"
            + (f": {r['note']}" if r["note"] else "") for r in k["lowest"])
                 + (f" Marked best: {', '.join(k['best_ids'])}." if k["best_ids"] else ""))
    L += ["", "## Notes", ""] + [f"- {kind}: {n}" for kind, k in out["kinds"].items() for n in k["notes"]]
    L += notes_md(out["overall_notes"])
    (res / f"human_ratings_{CITY}_elements.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return out


# ---------------------------------------------------------------- reference photographs for the page

PHOTO_ASSETS = {"house": ("09", "10", "11"), "bridge": ("19",), "square": ("16", "17"), "wall": ("05", "06", "07"),
                "street": ("08",), "aqueduct": ("20a",), "city": ("04", "02"),
                # MSCAI-29, round 3: each design set with its own photographs, and the landmarks
                "old_house": ("15", "08", "13"), "later_house": ("09", "10"), "church": ("13", "14"),
                "roman": ("07",), "palace": ("15",),
                # MSCAI-34, round 4: streets inside and outside the Roman wall (no Ajuntament or Generalitat photos)
                "old_street": ("08",), "later_street": ("09", "10")}
FREE = ("CC BY ", "CC BY-SA ", "Public domain")   # licences that allow copying with credit; not NC, ND or unknown


def photos(pages=PAGES, per_type=4, px=1200, thumb=240):
    """Copy Barcelona reference photographs into <pages>/photos/barcelona/ (at most px on the long side, JPEG q85;
    thumb_<name> at most `thumb`) with photos.json: per element type up to per_type photos with caption, author,
    licence and source."""
    from PIL import Image
    C = citypack.load(CITY, for_tuning=True)
    out = Path(pages) / "photos" / CITY
    out.mkdir(parents=True, exist_ok=True)
    index, skipped = {}, []
    for kind, assets in PHOTO_ASSETS.items():
        index[kind] = []
        for a in assets:
            for ph in C["photos"](a):
                if not (ph["licence"] + " ").startswith(FREE):
                    skipped.append(f"{ph['path'].name} ({ph['licence']})")
                    continue
                if len(index[kind]) >= per_type:
                    break
                name = Path(ph["path"]).stem[:60] + ".jpg"
                im = Image.open(ph["path"]).convert("RGB")
                im.thumbnail((px, px))
                im.save(out / name, quality=85, optimize=True)
                im.thumbnail((thumb, thumb))
                im.save(out / ("thumb_" + name), quality=80, optimize=True)
                index[kind].append({"file": name, **{k: ph[k] for k in ("caption", "author", "licence", "source")}})
    (out / "photos.json").write_text(json.dumps(index, indent=1, ensure_ascii=False))
    size = sum(f.stat().st_size for f in out.iterdir())
    print(f"{sum(map(len, index.values()))} photos -> {out} ({size / 1e6:.1f} MB); skipped: {skipped or 'none'}")
    return index


def reexport(res=RES, pages=PAGES, sets=("round1", "elements")):
    """Write the blocks of rated sets again (after a change of the viewer format, MSCAI-27): the same ids, plots,
    genomes, crops and order from results/human_sample_barcelona_<set>.csv. index.json is not touched, so the
    set's version, and the ratings the page keeps under it, stay valid."""
    import make_city
    for rnd in sets:
        rows, out = read_csv(Path(res) / sample_name(rnd)), Path(pages) / rnd
        if rnd == "elements":
            for name in dict.fromkeys(r["map"] for r in rows):
                P, m, _ = make_city.make(CITY, name, int(rows[0]["seed"]))
                for r in rows:
                    if r["map"] == name:
                        write_element(r, m, P["state"], out)
        else:
            by_key = {(c.map, c.plan_seed, c.pid): c for c in plots(sorted({r["map"] for r in rows}), train=False)[1]}
            for r in rows:
                write_house(r, by_key[(r["map"], int(r["plan_seed"]), int(r["plot"]))], out)
        print(f"{rnd}: {len(rows)} items written again in {out}")


# ---------------------------------------------------------------- rating round 3 (MSCAI-29)

R3_TYPES = {"old_town": "old_house", "later_town": "later_house"}
R3_KINDS = {**KINDS, "church": "footprint (cells)", "roman": "footprint (cells)", "palace": "footprint (cells)"}
R3_MAPS = ("m512_06", "m512_10", "m512_12")      # real-scale builds (512 maps; none is a training map)


def write_house_v2(r, c, out):
    """A round-3 house: the v2 build on its style's plot; the front picture drawn with block shapes."""
    from block_picture import elevation
    from export_viewer import export
    e = build_house(c, dict(json.loads(r["genome"]), floors=int(c.info["floors"])))
    m2, st2, (x0, z0) = house_crop(e)
    meta = export(m2, st2, out / f"{r['id']}.json")
    cx, cz = e.cells.mean(0)
    meta.update(front=list(front(e)), centre=[float(cx - x0), float(e.base), float(cz - z0)],
                top=max(y for _, y, _ in m2.blocks))
    meta.pop("stages")
    (out / f"{r['id']}.json").write_text(json.dumps(meta))
    own = set(map(tuple, e.cells.tolist()))
    dx, dz = front(e)
    keep = lambda x, y, z: (x, z) in own or ((x - dx, z - dz) in own and y > e.base)  # noqa: E731
    elevation(e.m.blocks, front(e), keep=keep).save(out / f"{r['id']}.png", optimize=True)


def round3_houses(res=RES, pages=PAGES, n_maps=5, per_map=2):
    """Blind set "round3_houses": for each design set, per_map unseen test plots on each of n_maps maps (seeded),
    each built with the style's starting genome and with one v2-evolved genome (seeds in turn) -> about 40."""
    from judging.evolve_v2 import contexts as v2_contexts
    rng = np.random.default_rng(SEED + 29)
    rows, ctxs = [], {}
    for style, typ in R3_TYPES.items():
        raw = read_csv(Path(res) / f"unseen_plots_v2_{style}.csv")
        G = sorted(json.loads((Path(res) / f"unseen_stats_v2_{style}.json").read_text())["genomes"])
        maps = sorted({r["map"] for r in raw})
        maps = [maps[i] for i in sorted(rng.permutation(len(maps))[:n_maps])]
        k = 0
        for mp in maps:
            for c in v2_contexts(CITY, style, mp, 0, 3, "test", [])[:per_map]:
                ctxs[(style, mp, c.pid)] = c
                pr = [r for r in raw if r["map"] == mp and int(r["plot"]) == c.pid]
                seed = G[k % len(G)]
                k += 1
                for src, r in (("start", next(r for r in pr if r["setting"] == "start")),
                               (f"evolved_v2_seed{seed}", next(r for r in pr if r["setting"] == "evolved"
                                                               and r["search_seed"] == seed))):
                    rows.append({"type": typ, "style": style, "map": mp, "plan_seed": 0, "plot": c.pid,
                                 "floors": c.info["floors"], "source": src, "panel_v2": r["panel"],
                                 "genome": r["genome"]})
    rows = shuffle_ids(rows, rng, "h")
    out = Path(pages) / "round3_houses"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    for r in rows:
        write_house_v2(r, ctxs[(r["style"], r["map"], r["plot"])], out)
    (out / "index.json").write_text(json.dumps({"set": "round3_houses", "city": CITY, "version": version(rows),
                                                "items": [{"id": r["id"], "type": r["type"]}
                                                          for r in sorted(rows, key=lambda r: r["type"])]}))
    write(Path(res) / sample_name("round3_houses"), rows, ["id", "type", "style", "map", "plan_seed", "plot",
                                                            "floors", "source", "panel_v2", "genome"])
    print(f"{len(rows)} houses -> {out}: " + ", ".join(f"{t} {sum(r['type'] == t for r in rows)}"
                                                       for t in R3_TYPES.values()))
    return rows


def round3_elements(res=RES, pages=PAGES, maps=R3_MAPS, per_kind=6, seed=0):
    """Blind set "round3_elements": bridges, squares, walls and gates, streets, the aqueduct (city_parts, the fixed
    aqueduct sampler), the churches and cathedral, the Roman temple, the palace (old_town.build's boxes) and city
    views, from real-scale builds of Barcelona; up to per_kind of each. Pictures drawn with block shapes."""
    import make_city
    from block_picture import oblique
    rng = np.random.default_rng(SEED + 30)
    cand, built = [], {}
    for name in maps:
        P, m, summary = make_city.make(CITY, name, seed)
        st = P["state"]
        built[name] = (m, st)
        parts = city_parts(m, st, summary, rng)
        for L in m.log.get("landmarks", []):
            x0, x1, z0, z1 = L["box"]
            half = max(x1 - x0, z1 - z0) // 2 + MARGIN
            cx, cz = (x0 + x1) // 2, (z0 + z1) // 2
            kind = {"cathedral": "church", "church": "church", "temple": "roman", "palace": "palace"}[L["kind"]]
            parts.append((kind, cx - half, cx + half, cz - half, cz + half, (x1 - x0) * (z1 - z0)))
        cand += [(kind, name, *rest) for kind, *rest in parts]
        print(f"{name}: {len(cand)} candidates so far; landmarks {summary.get('landmarks')}", flush=True)
    rows = []
    for kind in R3_KINDS:
        mine = [c for c in cand if c[0] == kind]
        rows += [mine[i] for i in sorted(rng.permutation(len(mine))[:per_kind])]
    rows = [{"type": kind, "map": name, "seed": seed, "x0": x0, "x1": x1, "z0": z0, "z1": z1,
             "measure": R3_KINDS[kind], "value": v} for kind, name, x0, x1, z0, z1, v in rows]
    rows = shuffle_ids(rows, rng, "e")
    out = Path(pages) / "round3_elements"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    for r in rows:
        m, st = built[r["map"]]
        write_element(r, m, st, out)
        m2, _, _ = crop(m, st, int(r["x0"]), int(r["x1"]), int(r["z0"]), int(r["z1"]))
        ground = int(np.median(st.L["h"][max(int(r["x0"]), 0):int(r["x1"]), max(int(r["z0"]), 0):int(r["z1"])]))
        cut = HOUSE_CUT if r["type"] not in ("city", "church", "roman", "palace") else 10 ** 3
        keep = {k: v for k, v in m2.blocks.items() if k[1] >= ground - 4 and (
            m2.order[k][1] not in ("roman houses", "medieval houses") or k[1] <= ground + cut)}
        oblique(keep, scale=max(2, 600 // max(1, int(r["x1"]) - int(r["x0"]))), yaw=(-1, -1)).save(
            out / f"{r['id']}.png", optimize=True)
    (out / "index.json").write_text(json.dumps({"set": "round3_elements", "city": CITY, "version": version(rows),
                                                "items": [{"id": r["id"], "type": r["type"]} for r in sorted(
                                                    rows, key=lambda r: list(R3_KINDS).index(r["type"]))]}))
    write(Path(res) / sample_name("round3_elements"), rows, ["id", "type", "map", "seed", "x0", "x1", "z0", "z1",
                                                              "measure", "value"])
    print(f"{len(rows)} items -> {out}: " + ", ".join(f"{k} {sum(r['type'] == k for r in rows)}" for k in R3_KINDS))
    return rows


# ---------------------------------------------------------------- rating round 4, other parts at 2x (MSCAI-34)

R4_KINDS = ("bridge", "square", "wall", "old_street", "later_street", "aqueduct", "church", "roman", "city")
R4_MAPS = ("m1024_06", "m1024_10", "m1024_12")    # the 2x builds (tools/export_viewer.py --bpm2 barcelona MAP)


def crop_export(meta, a, x0, x1, z0, z1, keep=None):
    """A viewer export (export_viewer.load) cut to [x0, x1) x [z0, z1), as blocks.js crop; keep(i): blocks to keep
    (indices into the export). Returns (meta, arrays) for write_export."""
    W, D = meta["W"], meta["D"]
    x0, z0, x1, z1 = max(int(x0), 0), max(int(z0), 0), min(int(x1), W), min(int(z1), D)
    sel = (a["x"] >= x0) & (a["x"] < x1) & (a["z"] >= z0) & (a["z"] < z1)
    if keep is not None:
        sel &= keep
    b = {"x": (a["x"][sel] - x0).astype("<u2"), "z": (a["z"][sel] - z0).astype("<u2"), "y": a["y"][sel],
         "c": a["c"][sel]}
    for k in ("h", "tc", "cut", "hw", "cut_at"):
        b[k] = a[k].reshape(W, D)[x0:x1, z0:z1].ravel()
    b["cut_at"] = np.full_like(b["cut_at"], 2 ** 32 - 1)      # no build animation on the rating page
    m = {k: v for k, v in meta.items() if k not in ("stages", "ground_clipped")}
    m.update(W=x1 - x0, D=z1 - z0, n=int(sel.sum()), core=[0, 0, x1 - x0, z1 - z0])
    return m, b


def write_export(meta, b, path):
    """The .json/.bin.gz of export_viewer.export (format version 3) for a crop_export result."""
    import gzip
    raw = b"".join(np.ascontiguousarray(b[k]).tobytes() for k in ("x", "z", "y", "c", "h", "tc", "cut", "hw", "cut_at"))
    Path(path).with_suffix(".bin.gz").write_bytes(gzip.compress(raw, 9, mtime=0))
    meta = dict(meta, bytes=len(raw))
    Path(path).with_suffix(".json").write_text(json.dumps(meta))
    return meta


def r4_candidates(name, rng, data=None):
    """Items on one 2x build of Barcelona, read from its viewer export and index entry (no rebuild): (kind, x0, x1,
    z0, z1, what). Streets, bridges, the wall and the aqueduct are found from the export's stages."""
    from export_viewer import OUT, load
    from scipy.ndimage import label
    data = Path(data or OUT)
    e = next(x for x in json.loads((data / "index.json").read_text())
             if x["city"] == CITY and x["map"] == name and x.get("label") == "2x")
    meta, a = load(data / f"{CITY}_{name}_s0.json")
    q, W, D = e.get("bpm", 2), meta["W"], meta["D"]
    p = e["poi"]
    starts = [s["start"] for s in meta["stages"]]
    stage = np.searchsorted(starts, np.arange(meta["n"]), "right") - 1
    h = a["h"].reshape(W, D).astype(int)

    def mask(s):
        m = np.zeros((W, D), dtype=bool)
        m[a["x"][stage == s], a["z"][stage == s]] = True
        return m

    def around(x0, x1, z0, z1, margin):           # square box round a part
        half = max(x1 - x0, z1 - z0) // 2 + margin
        cx, cz = (x0 + x1) // 2, (z0 + z1) // 2
        return cx - half, cx + half, cz - half, cz + half

    out = []
    lab, n = label(mask(8))                        # bridges: the two largest
    sizes = np.bincount(lab.ravel())[1:]
    for i in np.argsort(-sizes)[:2]:
        if sizes[i] >= 3:
            xs, zs = np.nonzero(lab == i + 1)
            out.append(("bridge", *around(xs.min(), xs.max() + 1, zs.min(), zs.max() + 1, 12 * q), "bridge"))
    fx, fz = p["forum"]
    sq = [r for r in sorted(p["squares"], key=lambda r: -r[2] * r[3])
          if not (r[0] <= fx < r[0] + r[2] and r[1] <= fz < r[1] + r[3])]
    for x, z, w, d in sq[:2]:
        out.append(("square", *around(x, x + w, z, z + d, 8 * q), "square"))
    for i in sorted(rng.permutation(len(p["gates"]))[:2]):
        gx, gz = p["gates"][i]
        out.append(("wall", gx - 35 * q, gx + 35 * q, gz - 35 * q, gz + 35 * q, f"gate {i + 1}"))
    cx0, cz0, cw, cd = p["core"]
    core = np.zeros((W, D), dtype=bool)
    core[max(0, cx0 - 15 * q):cx0 + cw + 15 * q, max(0, cz0 - 15 * q):cz0 + cd + 15 * q] = True
    near = np.zeros((W, D), dtype=bool)
    near[max(0, fx - 160 * q):fx + 160 * q, max(0, fz - 160 * q):fz + 160 * q] = True
    top = np.zeros((W, D), dtype=int)
    aq = stage == 10
    np.maximum.at(top, (a["x"][aq], a["z"][aq]), a["y"][aq].astype(int))
    channel = mask(10) & (top - h > 3 * q)        # raised channel: arcade, not the buried conduit or a pool
    info = e.get("aqueduct_info") or {}
    for k in ("castellum", "fountain", "source"):
        if info.get(k):
            x, z = info[k][:2]
            channel[max(0, x - 12 * q):x + 12 * q, max(0, z - 12 * q):z + 12 * q] = False
    size = 40 * q
    for kind, m in (("old_street", mask(1)), ("later_street", mask(4) & near & ~core), ("aqueduct", channel)):
        for x0, x1, z0, z1, _ in windows(m, rng, 2, size):
            if kind == "aqueduct" and m[max(0, x0):x1, max(0, z0):z1].sum() < AQ_MIN * q:
                continue
            out.append((kind, x0, x1, z0, z1, kind))
    lms = p["landmarks"]
    churches = [L for L in lms if L["kind"] == "church"]
    pick = [L for L in lms if L["kind"] == "cathedral"] + [churches[int(rng.integers(len(churches)))]] * bool(churches)
    for L in pick:
        out.append(("church", *around(*L["box"], 10 * q), L["kind"]))
    roman = {"temple": next((L["box"] for L in lms if L["kind"] == "temple"), None),
             "forum": [fx - 30 * q, fx + 30 * q, fz - 30 * q, fz + 30 * q], "domus": p.get("domus")}
    two = {"m1024_06": ("temple", "forum"), "m1024_10": ("temple", "domus"), "m1024_12": ("forum", "domus")}.get(
        name, ("temple", "forum"))
    for k in two:
        if roman[k]:
            out.append(("roman", *around(*roman[k], 12 * q), k))
    for i in sorted(rng.permutation(len(p["gates"]))[:2]):      # the old town inside the wall against the later town
        x, z = p["gates"][i]
        out.append(("city", x - 50 * q, x + 50 * q, z - 50 * q, z + 50 * q, f"city round gate {i + 1}"))
    return out, (meta, a, stage, h, q)


def round4_elements(res=RES, pages=PAGES, maps=R4_MAPS, data=None, set_name="round4_elements"):
    """Blind set "round4_elements" from the 2x builds of Barcelona (their viewer exports): about 6 each of bridges,
    squares, walls and gates, old-town and later-town streets, the aqueduct (raised channel), the cathedral and
    churches, Roman buildings (temple, forum, domus) and city views. The card pictures are drawn in flat colours
    (block_picture.oblique; textured ones locally with block_picture.py cards round4_elements).
    set_name "round5_elements" (MSCAI-36): the same kinds and sampler, from the rebuilt exports."""
    from block_picture import export_items, oblique
    rng = np.random.default_rng(SEED + 34)
    cand, built = [], {}
    for name in maps:
        c, built[name] = r4_candidates(name, rng, data)
        cand += [(kind, name, *rest) for kind, *rest in c]
        print(f"{name}: {len(c)} candidates", flush=True)
    rows = [{"type": k, "map": n, "seed": 0, "x0": int(x0), "x1": int(x1), "z0": int(z0), "z1": int(z1), "what": w}
            for k, n, x0, x1, z0, z1, w in cand]
    rows = shuffle_ids(rows, rng, "e")
    out = Path(pages) / set_name
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    for r in rows:
        meta, a, stage, h, q = built[r["map"]]
        keep = None
        if r["type"] in ("bridge", "square", "wall", "aqueduct"):      # houses cut low: they hide the part rated
            hh = h[np.minimum(a["x"], meta["W"] - 1), np.minimum(a["z"], meta["D"] - 1)]
            keep = ~np.isin(stage, (3, 6)) | (a["y"].astype(int) <= hh + HOUSE_CUT * q)
        m2, b = crop_export(meta, a, r["x0"], r["x1"], r["z0"], r["z1"], keep)
        ground = int(np.median(b["h"]))
        m2.update(centre=[m2["W"] / 2, ground, m2["D"] / 2], top=int(b["y"].max()) if m2["n"] else ground + 10,
                  front=[-0.6, 0.8])
        write_export(m2, b, out / f"{r['id']}.json")
        items, _ = export_items(out / f"{r['id']}.json")
        items = [t for t in items if t[1] >= ground - 4 * q]
        oblique(items, scale=max(2, 600 // max(1, m2["W"])), yaw=(-1, -1)).save(out / f"{r['id']}.png", optimize=True)
    (out / "index.json").write_text(json.dumps({"set": set_name, "city": CITY, "version": version(rows),
                                                "items": [{"id": r["id"], "type": r["type"]} for r in sorted(
                                                    rows, key=lambda r: R4_KINDS.index(r["type"]))]}))
    write(Path(res) / sample_name(set_name), rows, ["id", "type", "map", "seed", "x0", "x1", "z0", "z1",
                                                              "what"])
    print(f"{len(rows)} items -> {out}: " + ", ".join(f"{k} {sum(r['type'] == k for r in rows)}" for k in R4_KINDS))
    return rows


def round3_report(res=RES, set_name="round3_houses", ratings=None):
    """The person's round-3 ratings: per type (and for houses per source, start against evolved) the median and
    mean of both questions; houses: Wilcoxon of evolved against start, paired by plot. -> human_round3_*.md/json."""
    res = Path(res)
    rows = joined(read_csv(ratings or res / ratings_name(set_name)), read_csv(res / sample_name(set_name)))
    out = {"set": set_name, "n": len(rows), "types": {}}
    for t in sorted({r["type"] for r in rows}):
        rs = [r for r in rows if r["type"] == t]
        groups_ = {"all": rs}
        if set_name == "round3_houses":
            groups_ = {"start": [r for r in rs if r["source"] == "start"],
                       "evolved": [r for r in rs if r["source"] != "start"]}
        out["types"][t] = {g: {q: {"median": float(np.median(num(v, c))), "mean": round(float(np.mean(num(v, c))), 2)}
                               for q, c in (("likeness", "human"), ("quality", "quality"))} | {"n": len(v)}
                           for g, v in groups_.items() if v}
        if set_name == "round3_houses":
            pairs = {}
            for r in rs:
                pairs.setdefault((r["map"], r["plot"]), {})["start" if r["source"] == "start" else "evolved"] = r
            P = [p for p in pairs.values() if len(p) == 2]
            if P:
                out["types"][t]["paired_likeness"] = paired([p["start"]["human"] for p in P],
                                                            [p["evolved"]["human"] for p in P])
        out["types"][t]["notes"] = [f"{r['id']}: {r['note']}" for r in rs if r["note"]]
    out["overall_notes"] = overall_notes(res, set_name)
    (res / f"human_{set_name}_{CITY}.json").write_text(json.dumps(out, indent=1))
    md = [f"# Rating set {set_name} (Barcelona)", "", f"{len(rows)} items rated.", "",
          "| Type | group | n | likeness median (mean) | quality median (mean) |", "|---|---|---|---|---|"]
    for t, d in out["types"].items():
        for g, v in d.items():
            if isinstance(v, dict) and "likeness" in v:
                md.append(f"| {t} | {g} | {v['n']} | {v['likeness']['median']:g} ({v['likeness']['mean']}) | "
                          f"{v['quality']['median']:g} ({v['quality']['mean']}) |")
    (res / f"human_{set_name}_{CITY}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return out


# ---------------------------------------------------------------- rating round 4 (MSCAI-35): houses at bpm 2

R4 = "round4_houses"
R4_TYPES = {"old_town": "old_house_2x", "later_town": "later_house_2x"}
# per type (asset, how many) in this order; the Ajuntament and Generalitat fronts are civic palaces, not houses
R4_PHOTOS = {"old_house_2x": (("08", 2), ("07", 1), ("13", 1), ("14", 1), ("15", 1)),
             "later_house_2x": (("09", 3), ("10", 1))}
R4_SKIP = ("Ajuntament", "Generalitat")


def round4_photos(pages=PAGES, px=1200, thumb=240):
    """Add the round-4 photo strips (R4_PHOTOS) to <pages>/photos/barcelona/photos.json; other kinds unchanged."""
    from PIL import Image
    C = citypack.load(CITY, for_tuning=True)
    out = Path(pages) / "photos" / CITY
    out.mkdir(parents=True, exist_ok=True)
    path = out / "photos.json"
    index = json.loads(path.read_text()) if path.exists() else {}
    for kind, assets in R4_PHOTOS.items():
        index[kind] = []
        for a, k in assets:
            for ph in [ph for ph in C["photos"](a) if (ph["licence"] + " ").startswith(FREE)
                       and not any(w in ph["caption"] for w in R4_SKIP)][:k]:
                name = Path(ph["path"]).stem[:60] + ".jpg"
                if not (out / name).exists():
                    im = Image.open(ph["path"]).convert("RGB")
                    im.thumbnail((px, px))
                    im.save(out / name, quality=85, optimize=True)
                    im.thumbnail((thumb, thumb))
                    im.save(out / ("thumb_" + name), quality=80, optimize=True)
                index[kind].append({"file": name, **{k_: ph[k_] for k_ in ("caption", "author", "licence", "source")}})
    path.write_text(json.dumps(index, indent=1, ensure_ascii=False))
    return {k: [p["file"] for p in index[k]] for k in R4_PHOTOS}


def round4_houses(res=RES, pages=PAGES, per_style=10):
    """Blind set "round4_houses" (bpm 2): for each design set, per_style unseen test plots of the 2x search
    (results/unseen_plots_v2_<style>_2x.csv; one plot per map first, maps in a seeded order), each built with the
    style's starting genome and with one evolved genome (seeds in turn) -> 40 houses, shuffled, ids only on the
    page; the key (source, plot, panel v2 score) in results/human_sample_barcelona_round4_houses.csv."""
    from judging.evolve_2x import contexts as c2x
    from judging.evolve_2x import suffix as sfx2x
    rng = np.random.default_rng(SEED + 35)
    rows, ctxs = [], {}
    for style, typ in R4_TYPES.items():
        raw = read_csv(Path(res) / f"unseen_plots{sfx2x(style, CITY)}.csv")
        G = sorted(json.loads((Path(res) / f"unseen_stats{sfx2x(style, CITY)}.json").read_text())["genomes"])
        keys = sorted({(r["map"], int(r["plot"])) for r in raw})
        keys = [keys[i] for i in rng.permutation(len(keys))]
        chosen, used = [], set()
        for again in (False, True):              # one plot per map, then a second where needed
            for mp, pid in keys:
                if len(chosen) < per_style and (mp, pid) not in chosen and (again or mp not in used):
                    chosen.append((mp, pid))
                    used.add(mp)
        for k, (mp, pid) in enumerate(chosen):
            if (style, mp) not in ctxs:
                ctxs[(style, mp)] = {c.pid: c for c in c2x(CITY, style, mp, 0, 3, "test", [])}
            pr = [r for r in raw if r["map"] == mp and int(r["plot"]) == pid]
            seed = G[k % len(G)]
            for src, r in (("start", next(r for r in pr if r["setting"] == "start")),
                           (f"evolved_2x_seed{seed}", next(r for r in pr if r["setting"] == "evolved"
                                                           and r["search_seed"] == seed))):
                rows.append({"type": typ, "style": style, "map": mp, "plan_seed": 0, "plot": pid,
                             "floors": ctxs[(style, mp)][pid].info["floors"], "source": src, "panel_v2": r["panel"],
                             "genome": r["genome"]})
    rows = shuffle_ids(rows, rng, "h")
    out = Path(pages) / R4
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    for r in rows:
        write_house_v2(r, ctxs[(r["style"], r["map"])][r["plot"]], out)
    (out / "index.json").write_text(json.dumps({"set": R4, "city": CITY, "bpm": 2, "version": version(rows),
                                                "items": [{"id": r["id"], "type": r["type"]}
                                                          for r in sorted(rows, key=lambda r: r["type"])]}))
    write(Path(res) / sample_name(R4), rows, ["id", "type", "style", "map", "plan_seed", "plot", "floors", "source",
                                              "panel_v2", "genome"])
    print(f"{len(rows)} houses -> {out}; photos {round4_photos(pages)}")
    return rows


def unpaired(a, b):
    """Mann-Whitney U of b against a (two-sided), with the rank-biserial r = 2U / (n_a n_b) - 1 (b higher: > 0)."""
    from scipy.stats import mannwhitneyu
    if len(set(a) | set(b)) < 2:
        return {"n": [len(a), len(b)], "p": 1.0, "rank_biserial": 0.0}
    u = mannwhitneyu(b, a, alternative="two-sided")
    rb = round(2 * float(u.statistic) / (len(a) * len(b)) - 1, 3)
    return {"n": [len(a), len(b)], "p": float(u.pvalue), "rank_biserial": rb}


def round4_report(res=RES, ratings=None, sample_path=None):
    """The person's round-4 ratings (houses at bpm 2): per type and over both, start against evolved: likeness,
    quality and the ranking score (likeness + 1.5 x best/worst) by Wilcoxon signed-rank paired by plot, the same
    and the best/worst marks by Mann-Whitney U unpaired; best and worst counts; Spearman (95% bootstrap) of the
    ranking score with the panel v2 score. -> results/human_round4_houses_barcelona.json/.md"""
    res = Path(res)
    rows = joined(read_csv(ratings or res / ratings_name(R4)), read_csv(sample_path or res / sample_name(R4)))
    rng = np.random.default_rng(SEED + 36)
    for r in rows:
        r["setting"] = "start" if r["source"] == "start" else "evolved"
        r["score"] = r["human"] + BW * r["best_worst"]
    out = {"set": R4, "n": len(rows), "ranking": ranking(rows), "groups": {}}
    for g in ["all", *R4_TYPES.values()]:
        rs = [r for r in rows if g == "all" or r["type"] == g]
        if not rs:
            continue
        d = {"n": len(rs)}
        for st in ("start", "evolved"):
            v = [r for r in rs if r["setting"] == st]
            d[st] = {"n": len(v), "likeness_median": float(np.median(num(v, "human"))) if v else None,
                     "likeness_mean": round(float(np.mean(num(v, "human"))), 2) if v else None,
                     "quality_median": float(np.median(num(v, "quality"))) if v else None,
                     "quality_mean": round(float(np.mean(num(v, "quality"))), 2) if v else None,
                     "best": sum(r["best_worst"] == 1 for r in v), "worst": sum(r["best_worst"] == -1 for r in v)}
        pairs = {}
        for r in rs:
            pairs.setdefault((r["style"], r["map"], r["plot"]), {})[r["setting"]] = r
        P = [p for p in pairs.values() if len(p) == 2]
        if P:
            d["paired"] = {q: paired([float(p["start"][c]) for p in P], [float(p["evolved"][c]) for p in P])
                           for q, c in (("likeness", "human"), ("quality", "quality"), ("score", "score"))}
        a, b = ([r for r in rs if r["setting"] == s] for s in ("start", "evolved"))
        if a and b:
            d["unpaired"] = {q: unpaired([float(r[c]) for r in a], [float(r[c]) for r in b])
                             for q, c in (("likeness", "human"), ("quality", "quality"), ("best_worst", "best_worst"))}
        if len(rs) > 2:
            d["spearman_score_panel_v2"] = spearman_ci(score(rs), num(rs, "panel_v2"), rng)
        out["groups"][g] = d
    out["notes"] = [f"{r['id']} ({r['type']}, {r['setting']}): {r['note']}" for r in rows if r["note"]]
    out["overall_notes"] = overall_notes(res, R4)
    (res / f"human_{R4}_{CITY}.json").write_text(json.dumps(out, indent=1))
    md = ["# Rating round 4, houses at 2 blocks per metre (Barcelona, MSCAI-35)", "", f"{len(rows)} houses rated."
          + (f" {NO_RANKING}" if out["ranking"]["no_ranking"] else ""), "",
          "| Group | setting | n | likeness median (mean) | quality median (mean) | best | worst |",
          "|---|---|---|---|---|---|---|"]
    for g, d in out["groups"].items():
        for st in ("start", "evolved"):
            v = d[st]
            if v["n"]:
                md.append(f"| {g} | {st} | {v['n']} | {v['likeness_median']:g} ({v['likeness_mean']}) | "
                          f"{v['quality_median']:g} ({v['quality_mean']}) | {v['best']} | {v['worst']} |")
    md += ["", "Evolved against start (Wilcoxon signed-rank paired by plot; Mann-Whitney U unpaired; r rank-biserial, "
           "> 0: evolved higher).", "", "| Group | measure | paired p | paired r | unpaired p | unpaired r |",
           "|---|---|---|---|---|---|"]
    for g, d in out["groups"].items():
        for q in ("likeness", "quality", "score", "best_worst"):
            pp, uu = d.get("paired", {}).get(q), d.get("unpaired", {}).get(q)
            if pp or uu:
                md.append(f"| {g} | {q} | {fmt_p(pp)} | {pp['rank_biserial'] if pp else '-'} | {fmt_p(uu)} | "
                          f"{uu['rank_biserial'] if uu else '-'} |")
    md += ["", "Spearman of the ranking score (likeness + 1.5 x best/worst) with the panel v2 score:", ""]
    md += [f"- {g}: rho {d['spearman_score_panel_v2'].get('rho')}, 95% CI {d['spearman_score_panel_v2'].get('ci95')}"
           for g, d in out["groups"].items() if "spearman_score_panel_v2" in d]
    if out["notes"] or out["overall_notes"]:
        md += ["", "## Notes", "", *[f"- {n}" for n in out["notes"]], *notes_md(out["overall_notes"])]
    (res / f"human_{R4}_{CITY}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return out


def fmt_p(d):
    return "-" if not d else f"{d['p']:.3g}"


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("cmd", choices=["sample", "fit", "evolve", "feedback", "compare", "sample-elements", "elements",
                                       "photos", "reexport", "round3-houses", "round3-elements",
                                       "round3-report-houses", "round3-report-elements", "round4-elements",
                                       "round4-report-elements", "round5-elements", "round5-report-elements",
                                       "round4-houses", "round4-report-houses"])
    a.add_argument("--ratings", help="ratings CSV (id,type,likeness,quality[,best_worst],note); default results/human_ratings_barcelona_<round>.csv")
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
    if o.cmd == "round4-houses":
        return round4_houses(res, pages)
    if o.cmd == "round4-report-houses":
        return round4_report(res, o.ratings)
    if o.cmd == "round3-houses":
        return round3_houses(res, pages)
    if o.cmd == "round3-elements":
        return round3_elements(res, pages)
    if o.cmd == "round4-elements":
        return round4_elements(res, pages)
    if o.cmd == "round5-elements":                  # MSCAI-36: round 4's sampler on the rebuilt exports
        return round4_elements(res, pages, set_name="round5_elements")
    if "-report-" in o.cmd:                         # roundN-report-KIND -> set roundN_KIND
        return round3_report(res, o.cmd.replace("-report-", "_"), o.ratings)
    if o.cmd == "sample":
        return sample(res, pages, plots(o.maps, train=False)[1])
    if o.cmd == "compare":
        return compare(res, o.ratings)
    if o.cmd == "sample-elements":
        return sample_elements(res, pages, o.maps)
    if o.cmd == "reexport":
        return reexport(res, pages)
    if o.cmd == "elements":
        return elements(res, o.ratings)
    if o.cmd == "photos":
        return photos(pages)
    if o.cmd in ("fit", "feedback"):
        fit(res, o.pack, o.ratings)
    if o.cmd in ("evolve", "feedback"):
        train, test = plots(o.maps)
        evolve(res, pages, o.pack, train, test, tuple(o.seeds), o.generations, o.pop)


if __name__ == "__main__":
    main()
