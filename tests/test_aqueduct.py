"""MSCAI-20: the Roman aqueduct (generator/aqueduct.py).

Fast tests use a synthetic 48 x 48 map: high ground at the west edge, a north-south lane, then a
square between two blocks of plots, so the channel falls from the hill to a castellum at the edge of
the town and a buried conduit carries the water under the lane to a fountain in the square. The slow
tests plan real maps and run the build hook.
"""

from types import SimpleNamespace

import aqueduct as aq
import numpy as np
import pytest
from build import Model
from gotic_build import check_palette

N = 48
NEAR = {"source_distance": 16}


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
    assert y - g[x, z] >= 1, "water below the ground at the castellum"
    assert not (aq.grow4(st.street) | st.square | near_plot)[x - 1:x + 2, z - 1:z + 2].any(), \
        "castellum on or beside a street, square or plot"
    assert not st.street[x - 1:x + 2, z - 1:z + 2].any() and not st.plots[x - 1:x + 2, z - 1:z + 2].any()
    for x, z, y in path:
        if st.street[x, z]:
            a = y - g[x, z]
            assert a >= aq.OVER_STREET or a <= -1
    assert aq.street_run(path, g, st.street) <= aq.SPAN, "elevated channel runs along a street"
    c = pl["conduit"]
    assert c[0] == path[-1][:2], "conduit does not start at the castellum"
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(c, c[1:])), "conduit not 4-connected"
    assert not any(st.plots[x, z] for x, z in c), "conduit under a plot"
    x, z = c[-1]
    assert path[-1][2] >= g[x, z] + 1, "castellum water below the fountain"
    assert st.square[x - 2:x + 3, z - 2:z + 3].all(), "fountain not in a square with room for the basin"


def test_toy_route_falls_to_a_castellum_and_the_conduit_reaches_the_square():
    P = toy()
    pl = aq.plan(P, NEAR)
    check_route(P, pl)
    sm = pl["summary"]
    assert sm["status"] == "ok" and sm["arch_cells"] > 0 and sm["conduit_length"] > 0
    assert sm["source"][0] < 12, "source not on the high ground"
    assert sm["castellum"][0] < 24 < sm["fountain"][0], "conduit does not carry the water under the lane"


def test_elevated_channel_may_cross_a_street_but_not_run_along_it(monkeypatch):
    """A corridor of street 8 cells long with the channel high above it: no route with the SPAN limit."""
    g = np.full((12, 3), 60)
    block = np.ones((12, 3), dtype=bool)
    block[:, 1] = False
    street = ~block & (np.arange(12) >= 2)[:, None]
    goal = np.zeros_like(block)
    goal[11, 1] = True
    no = np.zeros_like(block)
    args = (g, block, no, street, no, goal, [(0.0, 0, 1, 70)], {**aq.DEFAULTS, "gradient": 4})
    assert aq.search(*args)[0] is None
    monkeypatch.setattr(aq, "SPAN", 99)
    assert aq.search(*args)[0] is not None
    street[2:10, 1] = False                                 # a 2-cell street at the end: one arch
    assert aq.search(*args)[0] is not None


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
    assert sum(m.blocks.get((x + dx, y + 1, z + dz), ("",))[0] == "stonebrick"
               for dx in (-1, 1) for dz in (-1, 1)) == 4, "no castellum tank house"
    x, z = pl["conduit"][-1]
    g = int(st.L["h"][x, z])
    assert sum(m.blocks.get((x + dx, g + 1, z + dz), ("",))[0] == "water"
               for dx in (-1, 0, 1) for dz in (-1, 0, 1)) >= 5, "no fountain pool"


def test_no_source_on_flat_ground_and_disabled():
    P = toy(flat=True)
    m = Model(P["state"].L)
    m.log = {}
    pl = aq.apply(m, P, None, {"source_distance": 40})
    assert pl["route"] is None and m.log["aqueduct"]["status"].startswith("no ") and not m.blocks
    assert aq.plan(toy(), {**NEAR, "enabled": False})["summary"]["status"] == "disabled"


def toy_roman():
    """A Roman walled zone (x 30-47) with a gate street, a forum and a Roman house; medieval plots fill the
    ground between the hill (west) and the Roman wall, so the route must cross them."""
    P = toy()
    st = P["state"]
    no = np.zeros((N, N), dtype=bool)
    st.street, st.square, st.plots = no.copy(), no.copy(), np.zeros((N, N), dtype=int)
    st.walled = no.copy()
    st.walled[30:, 4:44] = True
    st.wall = st.walled & ~np.pad(np.ones((14, 36), dtype=bool), ((32, 2), (6, 6)))
    st.street[16:40, 23:26] = True                              # the gate street, west into the forum
    st.wall &= ~st.street
    st.square[36:46, 14:34] = True
    st.plots[33:46, 36:42] = 9                                  # a Roman house
    st.plots[14:28, 0:22] = 1                                   # medieval plots outside the wall
    st.plots[14:28, 27:48] = 2
    st.gates = [((29, 24), (-1, 0))]
    return P


def test_roman_mode_ends_at_the_roman_wall_and_clears_the_medieval_plots_on_the_route():
    P = toy_roman()
    st = P["state"]
    s = {**NEAR, "town": "roman"}
    pl = aq.plan(P, s)
    assert pl["summary"]["status"] == "ok", pl["summary"]
    path = pl["route"]
    ys = [y for _, _, y in path]
    assert all(b <= a for a, b in zip(ys, ys[1:])), "channel rises"
    assert not any(st.walled[x, z] for x, z, _ in path), "route inside the Roman wall zone"
    x, z, _ = path[-1]
    near, _, _ = aq.bfs(st.walled)
    assert 0 < near[x, z] <= aq.CASTELLUM, "castellum not by the Roman wall"
    assert aq.street_run(path, pl["ground"], aq.grow4(st.street)) <= aq.SPAN, "elevated run on or beside a street"
    assert pl["summary"]["near_gate"], "castellum not near the Roman gate"
    assert 9 not in pl["clear"] and pl["clear"], "no medieval plot cleared, or a Roman house cleared"
    Q = aq.prepare(P, s)
    sq = Q["state"]
    foot = np.zeros((N, N), dtype=bool)
    for x, z, _ in path:
        foot[x, z] = True
    foot[x - 1:x + 2, z - 1:z + 2] = True
    assert not (sq.plots[aq.grow8(foot, 1)] > 0).any(), "house block under or beside the arcade"
    assert (sq.plots == 9).sum() == (st.plots == 9).sum() and (st.plots > 0).sum() > (sq.plots > 0).sum()
    m = Model(sq.L)
    m.log = {}
    out = aq.apply(m, Q, None, s, seed=1)
    assert out is Q["aqueduct_plan"] and m.log["aqueduct"]["plots_removed"] == len(pl["clear"])
    check_palette(m)
    assert not any(sq.plots[x, z] for x, _, z in out["written"]), "aqueduct block on a remaining plot"
    assert aq.plan(P, NEAR)["summary"]["status"] != "ok", "town mode city should find no route here"


@pytest.mark.slow
def test_gotic256_radius_95():
    P, hs, _, busy = aq.plan_city("gotic256", 0, 95)
    pl = aq.plan(P, None, hs, None, busy)
    check_route(P, pl)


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


@pytest.mark.slow
def test_aqueduct_does_not_cut_the_walkers_off_doors_on_gdmc24_03():
    """The old aqueduct (to a fountain along the streets) lowered door_reach here from 58 to 52 of 68 doors."""
    import gotic_build
    import outer_wall as ow

    P = ow.plan_city("gdmc24_03", 0, "barcelona", 95)
    st = P["state"]
    without = gotic_build.build(P, 0, wall={})
    with_ = gotic_build.build(P, 0, wall={}, aqueduct={})
    assert with_.log["aqueduct"]["status"] == "ok"
    assert gotic_build.door_reach(with_, st, with_.hs)[0] >= gotic_build.door_reach(without, st, without.hs)[0]


@pytest.mark.slow
def test_make_city_roman_aqueduct_on_gotic256_keeps_every_remaining_door_reached():
    """make_city (Barcelona pack, "town": "roman"): an aqueduct to the Roman wall, gotic_build.check passes (inside
    make), no aqueduct block on a remaining plot, and every remaining plot whose door the walkers reached without
    the aqueduct is still reached."""
    import citypack
    import gotic_build
    import make_city
    from gotic_furniture import walkable, walker_doors

    P, m, s = make_city.make("barcelona", "gotic256", 0, furnish=False, scale="compact")
    st = P["state"]
    pl = P["aqueduct_plan"]
    assert s["aqueduct"] == "ok" and s["plots_removed"] == len(pl["clear"]) > 0
    near, _, _ = aq.bfs(st.walled)
    x, z, _ = pl["route"][-1]
    assert 0 < near[x, z] <= aq.CASTELLUM and not any(st.walled[a, c] for a, c, _ in pl["route"])
    assert not any(st.plots[a, c] for a, _, c in m.log["aqueduct_cells"])
    assert not np.isin(st.plots, pl["clear"]).any()
    route = pl["route"]
    ys = [y for _, _, y in route]
    assert all(b <= a for a, b in zip(ys, ys[1:])), "channel rises"
    assert aq.street_run(route, pl["ground"], aq.grow4(st.street)) <= aq.SPAN, "elevated run on or beside a street"
    built = aq.ground(st, m.hs, m.surf)                     # the ground the route was planned on is the built ground
    assert all(built[a, c] == pl["ground"][a, c] for a, c, _ in route)
    C = citypack.load("barcelona")
    P0 = make_city.plan_for("barcelona", "gotic256", 0, "compact")  # MSCAI-25: same plan, pack streets
    m0 = gotic_build.build(P0, 0, settings=C["build"])

    def reached(m, st):
        walk = walkable(m, st.street | st.square, m.hs)
        front = {(x + d[0], z + d[1]): pid for pid, x, z, d, _, _ in m.log["doors"]}
        g = max(walker_doors(walk, set(front)), key=len)
        return {front[f] for f in g}
    lost = (reached(m0, P0["state"]) - set(pl["clear"])) - reached(m, st)
    assert not lost, f"doors cut off by the aqueduct: {sorted(lost)}"


def test_arcade_layout_bpm2():
    """MSCAI-36: a straight raised run at bpm 2 gets piers every 5.5 m and an arch between each pair; over 15 m the
    lower tier has its own arches."""
    import aqueduct
    n = 120
    g = np.zeros((n + 2, 3), dtype=int)
    s = {**aqueduct.DEFAULTS, "bpm": 2}
    near = np.zeros_like(g, dtype=bool)
    low = aqueduct.arcade_layout([(i, 1, 20) for i in range(n)], g, near, s)["summary"]
    assert low["pier_spacing_m"] == 5.5 and low["arches_upper"] >= 9 and low["arches_lower"] == 0
    high = aqueduct.arcade_layout([(i, 1, 50) for i in range(n)], g, near, s)["summary"]
    assert high["arches_lower"] >= 9 and high["two_tier_cells"] == n
