"""Choose 256 x 256 windows from a gdmc_survey.py survey by terrain statistics, before any plan is run.

  ../../.venv/bin/python gdmc_windows.py SURVEY.npz PREFIX N [--taken name,...] [--size 512]   # JSON, one per line
  ../../.venv/bin/python gdmc_windows.py SURVEY.npz --core 360,300 [--need 0.85]   # MSCAI-28 512 windows

--size sets the window side (default 256).

MSCAI-28, the 512 x 512 maps (layers/m512_*): a window must hold a site for the real-scale Roman town, so
candidates come from core_windows instead (--core 360,300 [--need 0.85]): every 360 x 300 rectangle (either way
round, with an 11-block margin, on an 8-block step) whose cells are at least `need` buildable by the layers rule
(not water, largest step to a 4-neighbour below 3), the 512 window centred on it (on chunk steps, fully generated),
at most 10% overlap between windows. Exported in the order printed, skipping windows whose export failed
(Amulet could not read some chunks, or the world was opened twice at once).

Candidates sit on 16-block (chunk) steps and must be fully generated. A window is rejected if
it is mostly water (> 40%) or mostly mountain (buildable proxy < 40%: land cells whose 5 x 5
height range is at most 2). Each candidate gets a terrain class from its dominant biome group and
statistics; the selection takes the best-scoring candidate of each class in turn (round robin over
classes), skipping any that overlaps an already taken window (including the --taken layers) by
more than 10%.
"""
import json
import sys
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as win

HERE = Path(__file__).resolve().parent
N = 256
GROUPS = {
    "desert": {"desert"}, "badlands": {"badlands", "eroded_badlands", "wooded_badlands"},
    "savanna": {"savanna", "savanna_plateau", "windswept_savanna"},
    "forest": {"forest", "birch_forest", "dark_forest", "flower_forest", "old_growth_birch_forest", "taiga",
               "old_growth_pine_taiga", "old_growth_spruce_taiga", "jungle", "sparse_jungle"},
    "river": {"river"}, "coast": {"beach", "ocean", "warm_ocean", "lukewarm_ocean", "cold_ocean", "deep_ocean",
                                  "deep_lukewarm_ocean", "deep_cold_ocean", "stony_shore"},
    "plains": {"plains", "sunflower_plains", "meadow"}, "swamp": {"swamp", "mangrove_swamp"},
}


def tables(s):
    """Summed-area tables (per chunk) of every per-cell layer, so each window's statistics cost O(1)."""
    of, mb = s["ocean_floor"], s["mbnl"]
    full = of > -999
    g = np.where(full, np.minimum(of, mb), 0).astype(np.int64)
    water = (mb > of) & full
    land = full & ~water
    w5 = win(np.pad(g, 2, mode="edge"), (5, 5))
    rng = w5.max((2, 3)) - w5.min((2, 3))
    names = [str(b) for b in s["biomes"]]
    layers = {"full": full, "water": water, "land": land, "g": g * land, "g2": g * g * land,
              "canopy": (of > mb + 2) & land, "buildable": (rng <= 2) & land}
    W, D = full.shape   # sums per chunk: windows sit on chunk steps
    sat = {k: np.pad(v.astype(np.int64).reshape(W // 16, 16, D // 16, 16).sum((1, 3)), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
           for k, v in layers.items()}
    for k, v in GROUPS.items():   # per chunk
        m = np.isin(s["biome"], [names.index(b) for b in v if b in names])
        sat["bio_" + k] = np.pad(m.astype(float), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return sat


def box(S, i, j, n):
    return S[i + n, j + n] - S[i, j + n] - S[i + n, j] + S[i, j]


def stats(sat, i, j):
    """Statistics of the window whose corner is cell (i, j) (both multiples of 16)."""
    a, k, ci, cj = N * N, N // 16, i // 16, j // 16
    nl = box(sat["land"], ci, cj, k)
    mean = box(sat["g"], ci, cj, k) / max(nl, 1)
    var = box(sat["g2"], ci, cj, k) / max(nl, 1) - mean ** 2
    return {"full": box(sat["full"], ci, cj, k) / a, "water": box(sat["water"], ci, cj, k) / a,
            "std": float(np.sqrt(max(var, 0))) if nl else 99.0, "mean_y": float(mean),
            "canopy": box(sat["canopy"], ci, cj, k) / max(nl, 1), "buildable": box(sat["buildable"], ci, cj, k) / a,
            "biome": {g: box(sat["bio_" + g], ci, cj, k) / k ** 2 for g in GROUPS}}


def classify(t):
    b = t["biome"]
    if t["water"] >= 0.15 and b["coast"] >= 0.15:
        return "coast"
    if b["river"] >= 0.08 and t["water"] >= 0.04:
        return "river valley"
    if b["desert"] >= 0.15:
        return "desert edge"
    if b["badlands"] >= 0.5:
        return "badlands"
    if b["savanna"] >= 0.5:
        return "savanna plateau" if t["mean_y"] >= 90 else "savanna"
    if t["mean_y"] >= 95 and t["std"] < 12:
        return "plateau"
    if b["swamp"] >= 0.5:
        return "swamp"
    if b["forest"] >= 0.5 or t["canopy"] >= 0.35:
        return "forest"
    if t["std"] < 10:
        return "gentle hills" if t["std"] >= 4 else "flat grassland"
    return "hills"


def score(c, t):
    """Higher is a more typical member of its class (and more buildable)."""
    b = t["biome"]
    key = {"coast": -abs(t["water"] - 0.25), "river valley": b["river"], "desert edge": b["desert"], "swamp": b["swamp"], "badlands": b["badlands"],
           "savanna": b["savanna"], "savanna plateau": b["savanna"] + t["mean_y"] / 200, "plateau": t["mean_y"] / 100,
           "forest": t["canopy"], "gentle hills": -abs(t["std"] - 7) / 10, "flat grassland": -t["std"] / 10, "hills": 0}[c]
    return key + 0.5 * t["buildable"]


def overlap(a, b):
    return max(0, min(a[0], b[0]) + N - max(a[0], b[0])) * max(0, min(a[1], b[1]) + N - max(a[1], b[1])) / N ** 2


def choose(survey, prefix, n, taken=()):
    s = np.load(survey)
    ox, oz = map(int, s["origin"])
    sat = tables(s)
    W, D = s["ocean_floor"].shape
    cand = []
    for i in range(0, W - N + 1, 16):
        for j in range(0, D - N + 1, 16):
            t = stats(sat, i, j)
            if t.pop("full") < 1:
                continue
            if t["water"] > 0.4 or t["buildable"] < 0.4:
                continue
            c = classify(t)
            cand.append((score(c, t), c, (ox + i, oz + j), t))
    boxes = []
    for name in taken:
        b = json.loads((HERE / "layers" / name / "meta.json").read_text())["box"]
        boxes.append((b["x0"], b["z0"]))
    by = {}
    for sc, c, xz, t in sorted(cand, key=lambda r: -r[0]):
        by.setdefault(c, []).append((xz, t))
    out = []
    while len(out) < n and any(by.values()):
        for c in sorted(by, key=lambda k: -len(by[k])):
            while by[c] and any(overlap(by[c][0][0], b) > 0.10 for b in boxes):
                by[c].pop(0)
            if not by[c] or len(out) >= n:
                continue
            xz, t = by[c].pop(0)
            boxes.append(xz)
            out.append({"name": f"{prefix}_{len(out) + 1:02d}", "class": c, "x0": xz[0], "z0": xz[1],
                        "x1": xz[0] + N, "z1": xz[1] + N, **{k: round(v, 3) for k, v in t.items() if k != "biome"},
                        "biome": {k: round(v, 2) for k, v in t["biome"].items() if v > 0}})
    return out, len(cand)


def core_windows(survey, cw, cd, need=0.85, n=8, margin=11):
    """512 windows that hold a cw x cd Roman-town site (MSCAI-28); see the module docstring."""
    s = np.load(survey)
    of, mb = s["ocean_floor"], s["mbnl"]
    ox, oz = map(int, s["origin"])
    full = of > -999
    g = np.where(full, np.minimum(of, mb), 0).astype(int)
    water = (mb > of) | ~full
    p = np.pad(g, 1, mode="edge")
    slope = np.max([abs(p[2:, 1:-1] - g), abs(p[:-2, 1:-1] - g), abs(p[1:-1, 2:] - g), abs(p[1:-1, :-2] - g)], 0)
    b = ~water & (slope < 3) & full
    sat = np.pad(b.astype(np.int64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    W, D = b.shape
    out = []
    for a, c in ((cw, cd), (cd, cw)):
        w, d = a + 2 * margin, c + 2 * margin
        I, J = np.meshgrid(np.arange(0, W - w, 8), np.arange(0, D - d, 8), indexing="ij")
        share = (sat[I + w, J + d] - sat[I, J + d] - sat[I + w, J] + sat[I, J]) / (w * d)
        for i, j in zip(I[share >= need], J[share >= need]):
            wi = max(0, min(W - N, (i + w // 2 - N // 2) // 16 * 16))
            wj = max(0, min(D - N, (j + d // 2 - N // 2) // 16 * 16))
            if not (i >= wi and j >= wj and i + w <= wi + N and j + d <= wj + N and full[wi:wi + N, wj:wj + N].all()):
                continue
            if all(overlap((wi, wj), o[:2]) <= 0.10 for o in out):
                box = (slice(wi, wi + N), slice(wj, wj + N))
                ww = water[box]
                out.append((wi, wj, {"x0": int(ox + wi), "z0": int(oz + wj), "buildable": round(float(b[box].mean()), 2),
                                     "water": round(float(ww.mean()), 3), "std": round(float(g[box][~ww].std()), 1)}))
            if len(out) >= n:
                return [o[2] for o in out]
    return [o[2] for o in out]


if __name__ == "__main__":
    assert overlap((0, 0), (128, 0)) == 0.5 and overlap((0, 0), (256, 0)) == 0
    a = sys.argv
    if "--core" in a:
        N = 512
        cw, cd = map(int, a[a.index("--core") + 1].split(","))
        for w in core_windows(a[1], cw, cd, float(a[a.index("--need") + 1]) if "--need" in a else 0.85):
            print(json.dumps(w))
        sys.exit()
    taken = a[a.index("--taken") + 1].split(",") if "--taken" in a else ()
    if "--size" in a:
        N = int(a[a.index("--size") + 1])
    out, nc = choose(a[1], a[2], int(a[3]), taken)
    print(f"# {nc} candidates passed the water and mountain filters", file=sys.stderr)
    for w in out:
        print(json.dumps(w))
