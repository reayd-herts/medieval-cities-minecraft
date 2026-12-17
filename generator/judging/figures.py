"""Figures for the house loop (MSCAI-23), drawn from results/elements_houses.csv.

    python3 generator/judging/figures.py            # -> docs/img/house_loop.png, house_judges.png, house_facades.png
    python3 generator/judging/figures.py two_city   # -> docs/img/house_loop_florence.png (page-5 results, both cities)

house_loop    best and mean panel score per generation, one line pair per seed, the default genome dashed
house_judges  each judge's score of the default genome and of the best evolved house (grouped bars)
house_facades the street façade of both houses, seen from the street (first non-air block per column)
Uses the rows of the last run of each seed (city barcelona, map gotic256).
"""

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import citypack  # noqa: E402

from judging.elements import build_house, default_genome, plot_context  # noqa: E402
from judging.judges import GATES, panel  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CSV, IMG = ROOT / "results" / "elements_houses.csv", ROOT / "docs" / "img"
ACCENT, GREY, INK = "#2a6fdb", "#9a9a9a", "#222222"
COLOURS = {"air": None, "glass_pane": "#9cc3e6", "dark_oak_door": "#4a3020", "iron_bars": "#333333",
           "stone_slab": "#8a8a8a", "trapdoor": "#6b4a2a", "torch": "#f2b134", "stone": "#7d7d7d",
           "stonebrick": "#6f6f6f", "sandstone": "#d9c79a", "planks": "#a07a4a"}


def runs(city="barcelona", map_="gotic256"):
    """{seed: rows of that seed's last run}: a run starts at generation 0."""
    out = {}
    for r in csv.DictReader(CSV.open()):
        if r["city"] == city and r["map"] == map_:
            if int(r["generation"]) == 0:
                out[int(r["seed"])] = []
            out[int(r["seed"])].append(r)
    return out


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e5e5e5", lw=0.8)
    ax.set_axisbelow(True)


def loop_figure(R):
    fig, ax = plt.subplots(figsize=(6.4, 3.8), dpi=110)
    markers = "osD"
    for (seed, rows), mk in zip(sorted(R.items()), markers):
        g = [int(r["generation"]) for r in rows]
        ax.plot(g, [float(r["best"]) for r in rows], color=ACCENT, lw=2, marker=mk, ms=4, label=f"best, seed {seed}")
        ax.plot(g, [float(r["mean"]) for r in rows], color=GREY, lw=1.2, marker=mk, ms=3, mfc="white",
                label=f"mean, seed {seed}")
    d = float(next(iter(R.values()))[0]["default"])
    ax.axhline(d, color=INK, ls="--", lw=1.2, label=f"default genome ({d:.2f})")
    ax.set_xlabel("generation")
    ax.set_ylabel("panel score (0-10)")
    ax.set_ylim(0, 10)
    ax.set_title("House evolution on Barcelona plot 24 (population 12)", fontsize=10, loc="left")
    style(ax)
    ax.legend(fontsize=7, ncol=2, frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(IMG / "house_loop.png")
    plt.close(fig)


def context():
    from city import plan
    prof = citypack.profile("barcelona", for_tuning=True)
    st = plan("gotic256", 0, prof)["state"]
    return plot_context(st, None, prof, (), citypack.load("barcelona", for_tuning=True)["house_targets"])


def judges_figure(R, ctx):
    final = max((rows[-1] for rows in R.values()), key=lambda r: float(r["best"]))
    best = json.loads(final["scores"])
    e = build_house(ctx, default_genome(ctx))
    base = {j.name: j.score(e)["score"] for j in panel()}
    names = [k for k in best if best[k] is not None]
    x = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(6.4, 3.4), dpi=110)
    ax.bar(x - 0.2, [base[k] for k in names], 0.38, color=GREY, label="default genome")
    ax.bar(x + 0.2, [best[k] for k in names], 0.38, color=ACCENT, label=f"best evolved (seed {final['seed']})")
    for i, k in enumerate(names):
        for dx, v in ((-0.2, base[k]), (0.2, best[k])):
            if v == 0:
                ax.text(x[i] + dx, 0.15, "0", ha="center", fontsize=8, color=INK)
    ax.set_xticks(x)
    ax.set_xticklabels([k + ("\n(gate)" if k in GATES else "") for k in names], fontsize=8)
    ax.set_ylabel("judge score (0-10)")
    ax.set_ylim(0, 10.5)
    ax.set_title("Each judge's score, default house against the best evolved house", fontsize=10, loc="left")
    style(ax)
    ax.legend(fontsize=8, frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.2))
    fig.tight_layout()
    fig.savefig(IMG / "house_judges.png")
    plt.close(fig)
    return json.loads(final["genome"])


def elevation(e):
    """RGB image of the façade seen from the street on its commonest side: first non-air block per column."""
    d = max({d for _, d in e.fronts}, key=lambda d: sum(dd == d for _, dd in e.fronts))
    axis, sign = (0, d[0]) if d[0] else (1, d[1])
    cells = e.cells
    along = sorted(set(cells[:, 1 - axis]))
    depth = range(cells[:, axis].max() + 1, cells[:, axis].min() - 1, -1) if sign > 0 else \
        range(cells[:, axis].min() - 1, cells[:, axis].max() + 1)
    ys = range(e.base - 1, max(y for _, y, _ in e.m.blocks) + 1)
    img = np.ones((len(ys), len(along), 3))
    for i, a in enumerate(along):
        for j, y in enumerate(ys):
            for k in depth:
                key = (k, y, a) if axis == 0 else (a, y, k)
                nm = e.m.blocks.get(key, ("air",))[0]
                if nm != "air":
                    c = COLOURS.get(nm, "#c9b38a")
                    img[len(ys) - 1 - j, i] = matplotlib.colors.to_rgb(c)
                    break
    return img


def facade_figure(ctx, genome):
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 4.2), dpi=110)
    for ax, (title, g) in zip(axes, [("default genome", default_genome(ctx)), ("best evolved", genome)]):
        ax.imshow(elevation(build_house(ctx, g)), interpolation="nearest")
        ax.set_title(title, fontsize=9)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle("Plot 24 seen from the street (blocks; blue glass, dark balcony rails, yellow torches)", fontsize=9)
    fig.tight_layout()
    fig.savefig(IMG / "house_facades.png")
    plt.close(fig)


def two_city(cities=("barcelona", "florence")):
    """Page-5 results of both cities: training curve (left) and start against evolved per judge on unseen plots
    (right), from results/evolution{,_florence}.csv and unseen{,_florence}.csv."""
    res = ROOT / "results"
    sfx = {c: "" if c == "barcelona" else f"_{c}" for c in cities}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), dpi=110, gridspec_kw={"width_ratios": [1, 1.5]})
    ls = dict(zip(cities, ("-", ":")))
    for c in cities:
        rows = list(csv.DictReader((res / f"evolution{sfx[c]}.csv").open()))
        g = [int(r["generation"]) for r in rows]
        a1.plot(g, [float(r["best"]) for r in rows], color=ACCENT, ls=ls[c], lw=2, label=f"{c}: best")
        a1.plot(g, [float(r["mean"]) for r in rows], color=GREY, ls=ls[c], lw=1.2, label=f"{c}: mean")
        a1.axhline(float(rows[0]["default"]), color=INK, ls=ls[c], lw=0.8, label=f"{c}: start")
    a1.set(xlabel="generation", ylabel="panel score on training plots (0-10)", ylim=(0, 10))
    a1.set_title("Training (mean over search seeds)", fontsize=10, loc="left")
    a1.legend(fontsize=6.5, ncol=2, frameon=False, loc="lower right")
    judges = ["Proportion", "Rhythm", "Features", "Light", "Earth", "Panel"]
    x = np.arange(len(judges))
    bars = [(c, st) for c in cities for st in ("start", "evolved")]
    w = 0.8 / len(bars)
    for i, (c, st) in enumerate(bars):
        u = {(r["judge"], r["setting"]): r for r in csv.DictReader((res / f"unseen{sfx[c]}.csv").open())}
        m = [float(u[(j, st)]["mean"]) for j in judges]
        e = [float(u[(j, st)]["sd"]) for j in judges]
        n = u[(judges[0], st)]["n"]
        a2.bar(x + (i - (len(bars) - 1) / 2) * w, m, w, yerr=e, capsize=2, error_kw={"lw": 0.7},
               color=ACCENT if st == "evolved" else GREY, hatch="//" if c != cities[0] else None,
               edgecolor="white", label=f"{c} {st} (n={n})")
    a2.set_xticks(x, [j if j != "Earth" else "Earth (gate)" for j in judges], fontsize=8)
    a2.set(ylabel="mean score on unseen plots (0-10)", ylim=(0, 10))
    a2.set_title("Unseen plots, each city judged against its own targets (bars: SD)", fontsize=10, loc="left")
    a2.legend(fontsize=7, ncol=4, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    for ax in (a1, a2):
        style(ax)
    fig.tight_layout()
    out = IMG / "house_loop_florence.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def main():
    if sys.argv[1:] == ["two_city"]:
        return print(f"-> {two_city()}")
    IMG.mkdir(parents=True, exist_ok=True)
    R = runs()
    loop_figure(R)
    ctx = context()
    facade_figure(ctx, judges_figure(R, ctx))
    for f in ("house_loop", "house_judges", "house_facades"):
        print(f"-> {IMG / f}.png ({(IMG / f'{f}.png').stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
