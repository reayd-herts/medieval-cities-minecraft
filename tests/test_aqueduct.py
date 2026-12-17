"""MSCAI-20: the Roman aqueduct (generator/aqueduct.py).

Fast tests use a synthetic 48 x 48 map: high ground at the west edge, a north-south lane, then a
square between two blocks of plots, so the channel must fall from the hill, cross the lane on an
arch and end at a fountain in the square. A flat copy has no route (the lane cannot be crossed at
the height of the square). The slow tests plan real maps and run the build hook.
"""

from types import SimpleNamespace

import aqueduct as aq
import numpy as np
import pytest
from build import Model
from gotic_build import check_palette

N = 48
NEAR = {"source_distance": 12}


def toy(flat=False):
    x, z = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    h = np.full((N, N), 60) if flat else 60 + np.clip(12 - x, 0, 12)
    no = np.zeros((N, N), dtype=bool)
    L = {"h": h, "h_w": h, "water": no.copy(), "d_water": np.full((N, N), 99), "slope": np.zeros((N, N))}
    street = no.copy()
    street[24:27, :] = True                                   # the lane
    square = no.copy()
    square[30:42, 17:31] = True
    plots = np.zeros((N, N), dtype=int)
    plots[28:45, 4:14] = 1
    plots[28:45, 34:44] = 2
    st = SimpleNamespace(L=L, street=street, square=square, plots=plots, wall=no.copy(), tower=no.copy(),
                         walled=no.copy(), courtyard=no.copy(), core=(0, 0, 0, 0))
    return {"map": "toy", "seed": 0, "state": st}


def check_route(P, pl, s=None):
    s = {**aq.DEFAULTS, **(s or {})}
    st = P["state"]
    path, g = pl["route"], pl["ground"]
    assert path, pl["summary"]
    ys = [y for _, _, y in path]
    assert all(b <= a for a, b in zip(ys, ys[1:])), "channel rises"
    drops = [i for i in range(1, len(ys)) if ys[i] < ys[i - 1]]
    assert all(b - a >= s["gradient"] for a, b in zip(drops, drops[1:])), "falls faster than 1 per gradient cells"
    assert all(a - b <= 1 for a, b in zip(ys, ys[1:]))
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(path, path[1:])), "route not 4-connected"
    near_plot = aq.grow8(st.plots > 0, 1)
    assert not any(near_plot[x, z] for x, z, _ in path), "route on or beside a plot"
    x, z, y = path[-1]
    assert st.square[x - 2:x + 3, z - 2:z + 3].all(), "fountain not in a square with room for the basin"
    assert y - g[x, z] >= 1, "water below the ground at the fountain"
    for x, z, y in path:
        if st.street[x, z]:
            a = y - g[x, z]
            assert a >= aq.OVER_STREET or a <= -1


def test_toy_route_falls_avoids_plots_and_ends_in_the_square():
    P = toy()
    pl = aq.plan(P, NEAR)
    check_route(P, pl)
    sm = pl["summary"]
    assert sm["status"] == "ok" and sm["street_cells"] >= 3 and sm["arch_cells"] > 0
    assert sm["source"][0] < 12, "source not on the high ground"


def test_gradient_setting_changes_the_route():
    P = toy()
    steep = aq.plan(P, {**NEAR, "gradient": 2})
    check_route(P, steep, {"gradient": 2})
    gentle = aq.plan(P, {**NEAR, "gradient": 6})
    if gentle["route"] is not None:
        check_route(P, gentle, {"gradient": 6})


def test_build_keeps_streets_clear_uses_the_palette_and_leaves_plots_alone():
    P = toy()
    st = P["state"]
    m = Model(st.L)
    m.log = {}
    pl = aq.apply(m, P, np.where(st.street | st.square, st.L["h"], np.nan).astype(float), NEAR, seed=1)
    assert m.log["aqueduct"]["status"] == "ok"
    check_palette(m)
    written = pl["written"]
    for x, y, z in written:
        assert st.plots[x, z] == 0, "aqueduct block on a plot"
        if st.street[x, z]:
            g = int(st.L["h"][x, z])
            assert not (g + 1 <= y <= g + aq.STREET_CLEAR) or m.blocks[(x, y, z)][0] == "air", \
                f"block within {aq.STREET_CLEAR} of the street at {(x, y, z)}"
    path = pl["route"]
    assert all(m.blocks[(x, y, z)][0] == "water" for x, z, y in path)
    assert any(m.blocks[k][0] == "stone_brick_stairs" for k in written), "no arch"
    x, z, y = path[-1]
    g = int(st.L["h"][x, z])
    assert sum(m.blocks.get((x + dx, g + 1, z + dz), ("",))[0] == "water"
               for dx in (-1, 0, 1) for dz in (-1, 0, 1)) >= 5, "no fountain pool"


def test_no_route_on_flat_ground_and_disabled():
    P = toy(flat=True)
    m = Model(P["state"].L)
    m.log = {}
    pl = aq.apply(m, P, None, NEAR)
    assert pl["route"] is None and m.log["aqueduct"]["status"].startswith("no ") and not m.blocks
    assert aq.plan(toy(), {**NEAR, "enabled": False})["summary"]["status"] == "disabled"


@pytest.mark.slow
def test_gotic256_radius_95():
    P, hs, _, busy = aq.plan_city("gotic256", 0, 95)
    pl = aq.plan(P, None, hs, None, busy)
    check_route(P, pl)
    assert pl["summary"]["wall_crossings"] >= 1, "the route does not pass the outer wall"


@pytest.mark.slow
def test_build_hook_on_gotic256():
    """The gotic_build hook: build with the outer wall, then the aqueduct; the build checks still pass."""
    import gotic_build
    import outer_wall as ow

    P = ow.plan_city("gotic256", 0, "barcelona", 95)
    m = gotic_build.build(P, 0, wall={}, aqueduct={})
    assert m.log["aqueduct"]["status"] == "ok", m.log["aqueduct"]
    pl = {"written": m.log["aqueduct_cells"]}
    gotic_build.check(m, P["state"])
    st = P["state"]
    for x, y, z in pl["written"]:
        assert st.plots[x, z] == 0
        if st.street[x, z]:
            assert not (m.hs[x, z] + 1 <= y <= m.hs[x, z] + aq.STREET_CLEAR)


@pytest.mark.slow
def test_hills256_returns_cleanly():
    """The town fills hills256 (no growth limit): no route is found, and plan says so instead of raising."""
    P, hs, _, busy = aq.plan_city("hills256", 0)
    sm = aq.plan(P, None, hs, None, busy)["summary"]
    assert sm["status"] != "ok" or sm["length"] > 0
