"""Data Analysis figure: (a) judging-panel score over generations, (b) starting vs evolved settings on unseen maps.

Reads results/evolution.csv (generation,best,mean) and results/unseen.csv (judge,setting,mean,sd,n) when they
exist; otherwise draws SIMULATED placeholder data and stamps the figure so it cannot be mistaken for results.
Usage: python report/fig_data_analysis.py OUT.png
"""
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

RES = Path(__file__).resolve().parents[1] / "results"
JUDGES = ["Proportion", "Rhythm", "Features", "Light", "Panel"]     # the house judges of generator/judging
DARK, MID = "#111111", "#9a9a9a"


def load():
    ev, un = RES / "evolution.csv", RES / "unseen.csv"
    if ev.exists() and un.exists():
        rows = list(csv.DictReader(ev.open()))
        g = np.array([int(r["generation"]) for r in rows])
        best = np.array([float(r["best"]) for r in rows])
        mean = np.array([float(r["mean"]) for r in rows])
        base = float(rows[0]["default"]) if "default" in rows[0] else None
        u = {(r["judge"], r["setting"]): (float(r["mean"]), float(r["sd"])) for r in csv.DictReader(un.open())}
        return g, best, mean, base, u, False
    rng = np.random.default_rng(0)  # ponytail: simulated placeholder until the GA has run
    g = np.arange(0, 31)
    best = 4.6 + 2.4 * (1 - np.exp(-g / 9)) + rng.normal(0, 0.08, g.size)
    best = np.maximum.accumulate(best)
    mean = best - 1.1 + 0.4 * (1 - np.exp(-g / 12)) + rng.normal(0, 0.12, g.size)
    start = [5.2, 5.6, 4.1, 3.9, 4.7]
    gain = [0.6, 0.9, 1.4, 1.8, 1.2]
    u = {}
    for j, s, d in zip(JUDGES, start, gain):
        u[(j, "start")] = (s, 0.6)
        u[(j, "evolved")] = (s + d, 0.7)
    return g, best, mean, None, u, True


def main(out):
    g, best, mean, base, u, sim = load()
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.edgecolor": "#555555"})
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.9), gridspec_kw={"width_ratios": [1, 1.25]})
    start_panel = base if base is not None else u[("Panel", "start")][0]   # training plots' default
    a.plot(g, best, color=DARK, lw=2, label="best house style")
    a.plot(g, mean, color=MID, lw=2, label="population mean")
    a.axhline(start_panel, color=DARK, lw=1, ls="--")
    a.text(g[-1], start_panel + 0.06, "starting settings", ha="right", va="bottom", fontsize=7, color="#333333")
    a.set_xlabel("Generation")
    a.set_ylabel("Judging-panel score (0–10)")
    a.set_ylim(0, 10)
    a.set_title("(a) Evolution on development maps", fontsize=8.5, loc="left")
    a.legend(frameon=False, loc="lower right")
    a.grid(axis="y", color="#e6e6e6", lw=0.6)

    x = np.arange(len(JUDGES))
    w = 0.38
    for k, (setting, col, lab) in enumerate([("start", MID, "starting settings"), ("evolved", DARK, "evolved")]):
        m = [u[(j, setting)][0] for j in JUDGES]
        s = [u[(j, setting)][1] for j in JUDGES]
        b.bar(x + (k - 0.5) * w, m, w * 0.92, color=col, yerr=s, capsize=2,
              error_kw={"lw": 0.8, "ecolor": "#444444"}, label=lab)
    b.set_xticks(x, [j if j != "Panel" else "Panel\n(overall)" for j in JUDGES])
    b.set_ylabel("Mean score on unseen maps (0–10)")
    b.set_xlabel("Judge")
    b.set_ylim(0, 11.5)          # room for the legend above the bars
    b.set_yticks(range(0, 11, 2))
    b.set_title("(b) Starting vs evolved settings, unseen maps", fontsize=8.5, loc="left")
    b.legend(frameon=False, loc="upper left", ncol=2)
    b.grid(axis="y", color="#e6e6e6", lw=0.6)
    if sim:
        for ax in (a, b):
            ax.text(0.5, 0.5, "SIMULATED\nplaceholder", transform=ax.transAxes, ha="center", va="center",
                    fontsize=20, color="#d04040", alpha=0.25, rotation=20, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out, dpi=300)


if __name__ == "__main__":
    main(sys.argv[1])
