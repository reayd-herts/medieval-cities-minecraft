"""Held-out confirmation (proposal.md): seeds 10-19 against the real quarter, judged
against seed 0's own fit. No layout parameter may change before or after this run.

  ../../.venv/bin/python holdout.py          # -> results/holdout.json, images/holdout_*.png
"""
import json
from pathlib import Path

import numpy as np

from gotic import plan
from gotic_stats import label, measure
from layers import load

HERE = Path(__file__).resolve().parent
SEEDS = list(range(10, 20))
STATS = {  # name -> (how to read it from measure(), how to read it from gotic_real.json)
    "block_area": (lambda M: M["block_area"][2], lambda R: R["block_area"][2]),
    "plot_frontage": (lambda M: M["footprint_short"][2], lambda R: R["footprint_short"][2]),
    "plot_depth": (lambda M: M["footprint_long"][2], lambda R: R["footprint_long"][2]),
    "floors": (lambda M: M["floors"]["pct"][2], lambda R: R["floors"]["pct"][2]),
    "square_area": (lambda M: M["square_area"][2], lambda R: R["square_area"][2]),
    "street_share": (lambda M: M["street_share"], lambda R: R["street_share"]),
    "direction_entropy": (lambda M: M["direction_entropy"], lambda R: R["direction_entropy"]),
}


def connectivity(P):
    """Criterion 3: one connected street/square network on land (bridges included),
    and every plot 4-adjacent to it."""
    st = P["state"]
    net = st.street | st.square
    _, sizes, _ = label(net)
    pad = np.pad(net, 1)
    near = pad[2:, 1:-1] | pad[:-2, 1:-1] | pad[1:-1, 2:] | pad[1:-1, :-2]
    ids = np.unique(st.plots[st.plots > 0])
    touching = np.unique(st.plots[(st.plots > 0) & near])
    return {"street_components": int(len(sizes)), "largest_share": round(float(max(sizes) / sum(sizes)), 4),
            "plots": int(len(ids)), "plots_not_on_street": int(len(np.setdiff1d(ids, touching)))}


def run():
    R = json.loads((HERE / "results" / "gotic_real.json").read_text())
    real = {k: float(f[1](R)) for k, f in STATS.items()}
    L = load("gotic256")
    rows = {}
    for s in [0] + SEEDS:
        P = plan("gotic256", s, L)
        M = measure(P)
        v = {k: float(f[0](M)) for k, f in STATS.items()}
        rows[s] = {"value": v, "dev": {k: (v[k] - real[k]) / real[k] for k in STATS}, "conn": connectivity(P)}
        print(s, {k: round(x, 3) for k, x in v.items()}, rows[s]["conn"])
    d0 = rows[0]["dev"]
    c1 = {s: {k: abs(rows[s]["dev"][k]) <= 1.5 * abs(d0[k]) + 1e-12 for k in STATS} for s in SEEDS}
    c2 = {s: {k: abs(rows[s]["dev"][k]) <= 0.10 for k in ("direction_entropy", "street_share")} for s in SEEDS}
    seeds_c1 = sum(all(c1[s].values()) for s in SEEDS)
    out = {
        "real": real, "rows": {str(s): r for s, r in rows.items()},
        "criterion1": {"per_seed": {str(s): c1[s] for s in SEEDS}, "seeds_all_pass": seeds_c1, "needed": 8,
                       "met": seeds_c1 >= 8,
                       "per_stat_pass_count": {k: sum(c1[s][k] for s in SEEDS) for k in STATS}},
        "criterion2": {k: {"seeds_within_10pct": sum(c2[s][k] for s in SEEDS), "needed": 7,
                           "met": sum(c2[s][k] for s in SEEDS) >= 7} for k in ("direction_entropy", "street_share")},
        "criterion3": {"seeds_fully_connected": [s for s in SEEDS if rows[s]["conn"]["street_components"] == 1
                                                 and rows[s]["conn"]["plots_not_on_street"] == 0]},
    }
    out["criterion3"]["met"] = len(out["criterion3"]["seeds_fully_connected"]) >= 1
    (HERE / "results" / "holdout.json").write_text(json.dumps(out, indent=1))
    return out


def figure(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(STATS)
    d0 = np.array([out["rows"]["0"]["dev"][k] for k in names]) * 100
    held = np.array([[out["rows"][str(s)]["dev"][k] for k in names] for s in SEEDS]) * 100
    fig, ax = plt.subplots(figsize=(10, 5), dpi=120)
    x = np.arange(len(names))
    for i in range(len(names)):
        lim = 1.5 * abs(d0[i])
        ax.add_patch(plt.Rectangle((i - 0.38, -lim), 0.76, 2 * lim, color="#2a78d6", alpha=0.12, lw=0))
    ax.scatter(np.repeat(x, len(SEEDS)) + np.tile(np.linspace(-0.25, 0.25, len(SEEDS)), len(names)),
               held.T.ravel(), s=22, color="#d0571b", label="held-out seeds 10-19", zorder=3)
    ax.scatter(x, d0, marker="D", s=60, color="#2a78d6", label="seed 0 (tuned)", zorder=4)
    ax.axhline(0, color="#333333", lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([n.replace("_", "\n") for n in names], fontsize=9)
    ax.set_ylabel("deviation from the real Barri Gòtic (%)")
    ax.set_title("Held-out seeds against the real quarter (shaded: criterion 1 band, ±1.5 × seed 0's deviation)",
                 loc="left", fontsize=10)
    ax.legend(fontsize=8, loc="lower left")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(HERE / "images" / "holdout_deviations.png")
    plt.close(fig)


if __name__ == "__main__":
    o = run()
    figure(o)
    print(json.dumps({k: o[k] for k in ("criterion1", "criterion2", "criterion3")}, indent=1))
