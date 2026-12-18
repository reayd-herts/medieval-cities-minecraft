"""Build one element alone, from a plan and a genome (architecture.md section 12).

Only houses so far. A house is gotic_build.building() on a single plot, with the street around it paved.

    ctx = plot_context(P["state"], prof=citypack.profile("barcelona"))   # once per plan (street heights)
    e = build_house(ctx, default_genome(ctx))

The house genome (GENES) holds every build setting of style.DEFAULT_BUILD that changes a single house,
made deterministic: a share becomes 0 or 1 (on/off) and the balcony range a single value. It goes in through
building()'s `settings` argument; gotic_build.py is not edited. Only the trim has no setting: building() draws
it first with rng.integers, so GenomeRNG answers that one draw from the genome and hands every later draw
(which windows get a balcony) to a seeded numpy generator. The number of floors goes in through a copy of
the plot's info dict.
"""

from types import SimpleNamespace

import numpy as np
from build import Model
from gotic import NEIGHBOURS, groups
from gotic_build import TRIMS, building, pave, street_heights
from style import DEFAULT_BUILD

ASSET = "09_facades"          # the photographs a likeness judge compares a house with

# gene: ("int", lo, hi) | ("float", lo, hi) | ("bool",) | ("choice", options); floors come from the profile
GENES = {
    "floors": ("int", None, None),
    "ground_floor": ("int", 4, 7),
    "storey": ("int", 4, 6),           # 3 would put the upper windows into the next floor
    "bay": ("int", 2, 6),
    "balcony": ("float", 0.0, 1.0),    # share of upper windows with a balcony; 0 = no balconies
    "long_balcony": ("bool",),
    "shop": ("bool",),
    "shutters": ("bool",),
    "trim": ("int", 0, len(TRIMS) - 1),
    "lamp_every": ("int", 2, 12),
    "roof_steps": ("int", 1, 4),
    "plot_levels": ("int", 1, 3),
    "foundation": ("choice", ("cut_fill", "plinth")),
}


# MSCAI-29: the v2 genome adds the old-town and detail settings (style.DEFAULT_BUILD) and the wall block, an index
# into the style's photo palette. GENES is unchanged, so saved genomes still build; a v2 gene missing from a genome
# takes the style's setting (settings(genome, base)).
GENES_V2 = {**GENES,
            "door_arch": ("choice", ("none", "round", "pointed")),
            "window": ("choice", ("tall", "small")),
            "frames": ("bool",),
            "string_course": ("bool",),
            "roof_edge": ("choice", ("cornice", "eaves", "plain", "varied")),
            "window_skip": ("float", 0.0, 0.5),
            "material": ("int", 0, 3)}
V2_KEYS = ("door_arch", "window", "frames", "string_course", "roof_edge", "window_skip")


def genes_for(style=None):
    """The v2 gene table with a style's "genome_bounds" ({gene: [lo, hi]}) over the int and float ranges."""
    g = dict(GENES_V2)
    for k, (lo, hi) in ((style or {}).get("genome_bounds") or {}).items():
        if k in g and g[k][0] in ("int", "float"):
            g[k] = (g[k][0], lo, hi)
    return g


class GenomeRNG:
    """numpy Generator stand-in: the trim draw comes from the genome, every other draw from `seed`."""

    def __init__(self, genome, seed=0):
        self._rng = np.random.default_rng(seed)
        self._trim = [int(genome["trim"])]

    def integers(self, *a, **k):
        return self._trim.pop() if self._trim else self._rng.integers(*a, **k)

    def __getattr__(self, name):
        return getattr(self._rng, name)


def settings(genome, base=None, palette=None):
    """building()'s settings for one house: `base` (DEFAULT_BUILD, or a style's build settings) with the genome over
    it, every share 0 or 1. v2 genes missing from the genome keep base's value; "material" picks the wall block
    from `palette` (the style's photo palette blocks)."""
    base = base or DEFAULT_BUILD
    b = float(genome["balcony"])
    on = lambda k: 1.0 if genome[k] else 0.0  # noqa: E731
    out = {**base, **{k: genome[k] for k in ("ground_floor", "storey", "bay", "lamp_every", "roof_steps",
                                              "plot_levels", "foundation")},
           "balcony_chance": 1.0 if b > 0 else 0.0, "balcony_share": (b, b),
           "long_balcony": on("long_balcony"), "shop": on("shop"), "shutters": on("shutters")}
    out.update({k: genome[k] for k in V2_KEYS if k in genome})
    if palette and "material" in genome:
        out["materials"] = [palette[int(genome["material"]) % len(palette)]]
    return out


def floor_range(prof):
    return min(prof.floors), max(prof.floors)


def bounds(k, prof, genes=None):
    kind, *r = (genes or GENES)[k]
    return floor_range(prof) if k == "floors" else r


def default_genome(ctx):
    """The house the default settings describe on ctx's plot: each share above one half is on, the balcony
    share is the middle of its range, floors as planned."""
    D = DEFAULT_BUILD
    return {"floors": int(ctx.info["floors"]), "ground_floor": D["ground_floor"], "storey": D["storey"],
            "bay": D["bay"], "balcony": round(sum(D["balcony_share"]) / 2, 2),
            "long_balcony": D["long_balcony"] > 0.5, "shop": D["shop"] > 0.5, "shutters": D["shutters"] > 0.5,
            "trim": 0, "lamp_every": D["lamp_every"], "roof_steps": D["roof_steps"], "plot_levels": D["plot_levels"],
            "foundation": D["foundation"]}


def default_genome_v2(ctx):
    """The house the style's build settings (ctx.build) describe: as default_genome, with the v2 genes and the
    first palette block."""
    D = ctx.build or DEFAULT_BUILD
    g = {"floors": int(ctx.info["floors"]), "ground_floor": D["ground_floor"], "storey": D["storey"],
         "bay": D["bay"], "balcony": round(sum(D["balcony_share"]) / 2, 2) if D["balcony_chance"] > 0.5 else 0.0,
         "long_balcony": D["long_balcony"] > 0.5, "shop": D["shop"] > 0.5, "shutters": D["shutters"] > 0.5,
         "trim": 0, "lamp_every": D["lamp_every"], "roof_steps": D["roof_steps"], "plot_levels": D["plot_levels"],
         "foundation": D["foundation"], **{k: D[k] for k in V2_KEYS}, "material": 0}
    return g


def random_genome(rng, prof, genes=None):
    """Every gene uniform in its range, except floors (the city's real floor distribution)."""
    g = {}
    for k, (kind, *r) in (genes or GENES).items():
        if k == "floors":
            fl = list(prof.floors)
            p = np.array([prof.floors[f] for f in fl], dtype=float)
            g[k] = int(rng.choice(fl, p=p / p.sum()))
        elif kind == "int":
            g[k] = int(rng.integers(r[0], r[1] + 1))
        elif kind == "float":
            g[k] = round(float(rng.uniform(*r)), 2) if rng.random() < 0.8 else 0.0
        elif kind == "bool":
            g[k] = bool(rng.random() < 0.5)
        else:
            g[k] = r[0][int(rng.integers(len(r[0])))]
    return g


def clean(genome, prof, genes=None):
    """Validate and clip a proposed genome (e.g. from a language model); raises on missing keys."""
    g = {}
    genes = genes or GENES
    for k, (kind, *_) in genes.items():
        v = genome[k]
        if kind in ("int", "float"):
            lo, hi = bounds(k, prof, genes)
            g[k] = min(max(int(v), lo), hi) if kind == "int" else round(min(max(float(v), lo), hi), 2)
        elif kind == "bool":
            g[k] = bool(v)
        else:
            opts = genes[k][1]
            g[k] = v if v in opts else opts[0]
    return g


def street_fronts(st, cells):
    """(cell, outward direction) for every plot cell side that faces a street or square."""
    W, D = st.plots.shape
    net = st.street | st.square
    own = set(map(tuple, cells))
    return sorted(((int(x), int(z)), d) for x, z in cells for d in NEIGHBOURS
                  if (x + d[0], z + d[1]) not in own and 0 <= x + d[0] < W and 0 <= z + d[1] < D
                  and net[x + d[0], z + d[1]])


def plot_context(st, pid=None, prof=None, photos=(), targets=None, margin=6, style=None, build=None, palette=None):
    """What every house build on one plot shares. pid None: a typical plot, the one whose street frontage is
    closest to the top of the city's frontage range (lowest id on a tie). `targets`: the city pack's
    "house_targets" (what the judges compare a house with). MSCAI-29: `style` ("old_town" / "later_town"), its build
    settings `build` (style.style_builds; the planned floors are clipped to its floors_range) and its palette blocks."""
    plots = groups(st.plots)
    if pid is None:
        top = max(prof.frontage) if prof is not None else 8
        pid = min(plots, key=lambda p: (abs(len({c for c, _ in street_fronts(st, plots[p])}) - top), p))
    cells = plots[pid]
    lo = np.maximum(cells.min(0) - margin, 0)
    hi = np.minimum(cells.max(0) + margin + 1, st.plots.shape)
    area = np.zeros(st.plots.shape, dtype=bool)
    area[lo[0]:hi[0], lo[1]:hi[1]] = True
    info = next(p for p in st.placed if p["type"] == "plot" and p["id"] == pid)
    if build and build.get("floors_range"):
        lo, hi = build["floors_range"]
        info = dict(info, floors=int(min(max(info["floors"], lo), hi)))
    return SimpleNamespace(st=st, hs=street_heights(st, (), build), pid=int(pid), cells=cells, info=info, area=area,
                           profile=prof, photos=list(photos), fronts=street_fronts(st, cells),
                           targets=dict(targets or {}), style=style, build=build, palette=list(palette or []))


def build_house(ctx, genome, seed=0):
    """The house on ctx's plot, alone, with the street around it paved. Returns the element judges score."""
    st = ctx.st
    m = Model(st.L)
    pave(m, st, ctx.hs, ctx.area)
    log = {"doors": [], "balconies": [], "balcony_cells": set(), "balcony_fronts": set(), "base": {}, "style": {}}
    info = dict(ctx.info, floors=int(genome["floors"]))
    S = settings(genome, getattr(ctx, "build", None), getattr(ctx, "palette", None))
    if S.get("floors_range"):
        info["floors"] = int(min(max(info["floors"], S["floors_range"][0]), S["floors_range"][1]))
    base = building(m, st, ctx.pid, ctx.cells, info, ctx.hs, GenomeRNG(genome, seed), log, S)
    log["base"][ctx.pid] = base
    m.log, m.hs = log, ctx.hs
    F = info["floors"]
    return SimpleNamespace(kind="house", asset=ASSET, m=m, st=st, hs=ctx.hs, pid=ctx.pid, cells=ctx.cells,
                           area=ctx.area, fronts=ctx.fronts, profile=ctx.profile, genome=dict(genome),
                           base=base, settings=S, gf=S["ground_floor"], storey=S["storey"],
                           floors=[base] + [base + S["ground_floor"] + S["storey"] * k for k in range(F - 1)],
                           photos=ctx.photos, renders=[], targets=ctx.targets, style=getattr(ctx, "style", None))


def toy_state(size=32, front=8, depth=12, street=5):
    """A flat 32 x 32 map with one plot behind a street 5 wide, for fast tests."""
    from layers import compute
    h = np.full((size, size), 64)
    no = np.zeros((size, size), dtype=bool)
    L = compute({"ground_y": h, "is_water": no, "water_top_y": h, "has_canopy": no,
                 "surface_name": np.full((size, size), "grass_block")})
    st = SimpleNamespace(L=L, street=no.copy(), square=no.copy(), wall=no.copy(), tower=no.copy(),
                         courtyard=no.copy(), plots=np.zeros((size, size), dtype=int))
    st.street[:, 4:4 + street] = True
    x0, z0 = (size - front) // 2, 4 + street
    st.plots[x0:x0 + front, z0:z0 + depth] = 1
    st.block = (st.plots > 0).astype(int)
    st.placed = [{"type": "plot", "id": 1, "fp": [x0, z0, front, depth], "floors": 6, "material": "sandstone",
                  "roof": "flat"}]
    return st
