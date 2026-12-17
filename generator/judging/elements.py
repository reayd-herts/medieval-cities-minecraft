"""Build one element alone, from a plan and a small genome (architecture.md section 12).

Only houses so far. A house is gotic_build.building() on a single plot, with the street around it paved.

    ctx = plot_context(P["state"], prof=citypack.profile("barcelona"))   # once per plan (street heights)
    e = build_house(ctx, {"balcony": 0.6, "long_balcony": False, "shop": True, "shutters": True,
                          "trim": 0, "floors": 6})

The house genome is passed WITHOUT editing gotic_build.py (another ticket owns it, MSCAI-21): building()
draws its façade style from the RNG at the start (trim, balcony gate, balcony share, long balcony, shop,
shutters, in that order), so GenomeRNG answers those draws from the genome and hands every later draw to
a seeded numpy generator. The number of floors goes in through a copy of the plot's info dict.
When MSCAI-21 moves these settings into the profile, GenomeRNG can go.
"""

from types import SimpleNamespace

import numpy as np
from build import Model
from gotic import NEIGHBOURS, groups
from gotic_build import TRIMS, building, pave, street_heights

# ground-floor and upper-floor heights as gotic_build uses them (constants there today; style.DEFAULT_BUILD
# after MSCAI-21, whose defaults are the same), kept here so this file imports from either version
GF, STOREY = 5, 4

ASSET = "09_facades"          # the photographs a likeness judge compares a house with


class GenomeRNG:
    """numpy Generator stand-in: the first draws of building() come from the genome, the rest from `seed`."""

    def __init__(self, genome, seed=0):
        self._rng = np.random.default_rng(seed)
        on = genome["balcony"] > 0
        self._q = {"integers": [int(genome["trim"])],
                   "uniform": [float(genome["balcony"])] if on else [],
                   "random": [0.0 if x else 1.0 for x in (on, genome["long_balcony"], genome["shop"],
                                                          genome["shutters"])]}

    def __getattr__(self, name):
        q = self._q.get(name)
        if q:
            return lambda *a, **k: q.pop(0)
        return getattr(self._rng, name)


def floor_range(prof):
    return min(prof.floors), max(prof.floors)


def random_genome(rng, prof):
    """A house as gotic_build would draw it, with floors from the city's real floor distribution."""
    fl = list(prof.floors)
    p = np.array([prof.floors[k] for k in fl], dtype=float)
    return {"balcony": round(float(rng.uniform(0.3, 0.9)), 2) if rng.random() < 0.8 else 0.0,
            "long_balcony": bool(rng.random() < 0.4), "shop": bool(rng.random() < 0.7),
            "shutters": bool(rng.random() < 0.6), "trim": int(rng.integers(len(TRIMS))),
            "floors": int(rng.choice(fl, p=p / p.sum()))}


def clean(genome, prof):
    """Validate and clip a proposed genome (e.g. from a language model); raises on missing keys."""
    lo, hi = floor_range(prof)
    return {"balcony": round(min(max(float(genome["balcony"]), 0.0), 1.0), 2),
            "long_balcony": bool(genome["long_balcony"]), "shop": bool(genome["shop"]),
            "shutters": bool(genome["shutters"]), "trim": min(max(int(genome["trim"]), 0), len(TRIMS) - 1),
            "floors": min(max(int(genome["floors"]), lo), hi)}


def street_fronts(st, cells):
    """(cell, outward direction) for every plot cell side that faces a street or square."""
    W, D = st.plots.shape
    net = st.street | st.square
    own = set(map(tuple, cells))
    return sorted(((int(x), int(z)), d) for x, z in cells for d in NEIGHBOURS
                  if (x + d[0], z + d[1]) not in own and 0 <= x + d[0] < W and 0 <= z + d[1] < D
                  and net[x + d[0], z + d[1]])


def plot_context(st, pid=None, prof=None, photos=(), margin=6):
    """What every house build on one plot shares. pid None: a typical plot, the one whose street frontage is
    closest to the top of the city's frontage range (lowest id on a tie)."""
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
    return SimpleNamespace(st=st, hs=street_heights(st), pid=int(pid), cells=cells, info=info, area=area,
                           profile=prof, photos=list(photos), fronts=street_fronts(st, cells))


def build_house(ctx, genome, seed=0):
    """The house on ctx's plot, alone, with the street around it paved. Returns the element judges score."""
    st = ctx.st
    m = Model(st.L)
    pave(m, st, ctx.hs, ctx.area)
    log = {"doors": [], "balconies": [], "balcony_cells": set(), "balcony_fronts": set(), "base": {}, "style": {}}
    info = dict(ctx.info, floors=int(genome["floors"]))
    base = building(m, st, ctx.pid, ctx.cells, info, ctx.hs, GenomeRNG(genome, seed), log)
    log["base"][ctx.pid] = base
    m.log, m.hs = log, ctx.hs
    F = info["floors"]
    return SimpleNamespace(kind="house", asset=ASSET, m=m, st=st, hs=ctx.hs, pid=ctx.pid, cells=ctx.cells,
                           area=ctx.area, fronts=ctx.fronts, profile=ctx.profile, genome=dict(genome),
                           base=base, floors=[base] + [base + GF + STOREY * k for k in range(F - 1)],
                           photos=ctx.photos, renders=[])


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
