"""MSCAI-24: the medieval outer wall (generator/outer_wall.py).

Fast tests use a synthetic 64 x 64 town (a walled-in block of plots with four lanes
running out to the map edge, a hill and a river), so closure, gates and towers are tested
on a case where a closed ring must exist. The slow tests run the real planners on two
maps, where the town fills most of the map and the wall comes out in arcs open at the edge,
and with the growth limit (city.py growth_radius), where it closes.
"""

import hashlib
from types import SimpleNamespace

import numpy as np
import outer_wall as ow
import pytest
from build import Model
from gotic_build import check_palette

N = 64


def toy():
    x, z = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    h = (60 + np.clip(20 - abs(x - 10), 0, 20) // 4).astype(int)       # a ridge along x = 10
    water = (z >= 57) & (z <= 59)                                       # a river near one edge
    h = np.where(water, 57, h)
    slope = np.zeros((N, N))
    slope[:, 1:] = np.maximum(slope[:, 1:], abs(np.diff(h, axis=1)))
    slope[1:, :] = np.maximum(slope[1:, :], abs(np.diff(h, axis=0)))
    d_water = np.min(np.abs(z[..., None] - np.array([57, 59])), axis=-1)
    d_water[water] = 0
    L = {"h": h, "h_w": np.where(water, 59, h), "water": water, "slope": slope, "d_water": d_water}
    street = np.zeros((N, N), dtype=bool)
    street[31:34, :57] = True                                           # north-south lane, stops at the river
    street[:, 31:34] = True                                             # east-west lane
    plots = np.zeros((N, N), dtype=int)
    town = np.zeros((N, N), dtype=bool)
    town[20:45, 20:45] = True
    plots[town & ~street] = 1 + (x[town & ~street] // 6) * 10 + z[town & ~street] // 6
    no = np.zeros((N, N), dtype=bool)
    st = SimpleNamespace(L=L, street=street, square=no.copy(), plots=plots, wall=no.copy(), tower=no.copy(),
                         walled=no.copy(), courtyard=no.copy(), core=(0, 0, 0, 0))
    return {"map": "toy", "seed": 0, "state": st}


def adjacent(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def check_wall(P, masks):
    st = P["state"]
    W, D = st.plots.shape
    sm = masks["summary"]
    assert sm["failed_segments"] == 0, "A* found no path for a segment"
    line = np.zeros((W, D), dtype=bool)
    for path in masks["lines"]:
        assert len(path) == len(set(path)), "wall crosses itself"
        assert all(adjacent(a, b) for a, b in zip(path, path[1:])), "wall not 4-connected"
        if sm["closed"]:
            assert adjacent(path[-1], path[0]), "ring not closed"
        else:
            for end in (path[0], path[-1]):
                assert min(end[0], end[1], W - 1 - end[0], D - 1 - end[1]) == 0, f"open end {end} not at the map edge"
        line[tuple(np.array(path).T)] = True
    assert not (line & (st.plots > 0)).any() and not (masks["tower"] & (st.plots > 0)).any(), "wall on a plot"
    assert not (line & st.square).any()
    assert (masks["gate"] == (line & st.street)).all(), "a street crosses the wall without a gate"
    assert st.street[masks["gate"]].all(), "gate off the street network"
    assert not (masks["wall"] & st.street).any()


def test_astar_finds_least_cost_path():
    cost = np.ones((10, 10))
    cost[5, :9] = np.inf                                   # a wall with one opening at z = 9
    path = ow.astar(cost, np.ones((10, 10), dtype=bool), (0, 0), (9, 0))
    assert path[0] == (0, 0) and path[-1] == (9, 0)
    assert (5, 9) in path and all(adjacent(a, b) for a, b in zip(path, path[1:]))
    assert len(path) - 1 == 9 + 2 * 9                      # the shortest detour through the opening
    cost[5, 9] = np.inf
    assert ow.astar(cost, np.ones((10, 10), dtype=bool), (0, 0), (9, 0)) is None


def test_trace_orders_a_square_boundary():
    R = np.zeros((10, 10), dtype=bool)
    R[2:7, 3:8] = True
    out = ow.trace(R)
    assert len(out) == 16 and len(set(out)) == 16
    assert all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1 for a, b in zip(out, out[1:] + out[:1]))


def test_toy_town_gets_a_closed_ring_with_gates_and_towers():
    P = toy()
    masks = ow.plan_wall(P)
    check_wall(P, masks)
    sm = masks["summary"]
    assert sm["closed"] and sm["arcs"] == 1
    assert sm["gates"] == 4, sm                            # each of the four lane ends leaving the town
    assert sm["towers"] >= 4                               # at least the four corners
    st = P["state"]
    dist = np.abs(np.argwhere(masks["wall"] | masks["gate"])[:, None, :] - np.argwhere(st.plots > 0)[None]).max(-1)
    assert dist.min() >= ow.DEFAULTS["distance"] + 1      # `distance` clear blocks from the houses


def test_settings_change_the_wall():
    P = toy()
    near = ow.plan_wall(P, {"distance": 2})["summary"]["length"]
    far = ow.plan_wall(P, {"distance": 8})["summary"]["length"]
    assert far > near
    few = ow.plan_wall(P, {"tower_spacing": 40})["summary"]["towers"]
    many = ow.plan_wall(P, {"tower_spacing": 10})["summary"]["towers"]
    assert many > few


def test_build_wall_heights_gates_and_palette():
    P = toy()
    st = P["state"]
    m = Model(st.L)
    m.log = {}
    hs = np.where(st.street, st.L["h"], np.nan).astype(float)
    masks = ow.apply(m, P, hs, seed=1)
    check_palette(m)
    assert m.log["outer_wall"]["closed"]
    s = ow.DEFAULTS
    x, z = np.argwhere(masks["wall"])[0]
    g = int(st.L["h"][x, z])
    assert all(m.blocks[(x, y, z)][0] == "stonebrick" for y in range(g + 1, g + s["height"] + 1))
    x, z = np.argwhere(masks["tower"])[0]
    g = int(st.L["h"][x, z])
    assert m.blocks[(x, g + s["tower_height"], z)][0] == "stonebrick"
    for x, z in np.argwhere(masks["gate"]):
        y = int(hs[x, z])
        assert all(m.blocks[(x, y + k, z)][0] == "air" for k in (1, 2, 3)), "gate not open 3 high"
        assert m.blocks[(x, y + 4, z)][0] == "stonebrick", "no lintel over the gate"


def test_keep_roman_false_removes_the_roman_wall():
    P = toy()
    st = P["state"]
    st.wall[30:36, 10] = True
    st.core = (12, 12, 4, 4)
    m = Model(st.L)
    for x, z in np.argwhere(st.wall):
        m.set(x, int(st.L["h"][x, z]) + 3, z, "stonebrick")
    hs = np.where(st.street, st.L["h"], np.nan).astype(float)
    ow.apply(m, P, hs, {"keep_roman": False})
    assert all(m.blocks[(x, int(st.L["h"][x, z]) + 3, z)][0] == "air" for x, z in np.argwhere(st.wall))


@pytest.mark.slow
@pytest.mark.parametrize("name,seed", [("gotic256", 14), ("hills256", 0), ("river", 0), ("gdmc24_09", 0)])
def test_real_maps(name, seed):
    P = ow.plan_city(name, seed)
    masks = ow.plan_wall(P)
    check_wall(P, masks)
    assert masks["summary"]["length"] > 50


@pytest.mark.slow
def test_build_with_wall_hook():
    """gotic_build.build(wall={}) adds the medieval wall and still passes the build checks."""
    import gotic
    import gotic_build

    P = gotic.plan("gotic256", 14)
    m = gotic_build.build(P, 14, wall={})
    assert "outer_wall" in m.log
    gotic_build.check(m, P["state"])


def plan_hash(P):
    st = P["state"]
    h = hashlib.sha256()
    for k in ("street", "square", "wall", "tower", "walled", "plots", "block", "courtyard"):
        h.update(np.ascontiguousarray(getattr(st, k)).tobytes())
    h.update(repr(st.placed).encode())
    return h.hexdigest()


def test_no_growth_radius_leaves_the_plan_unchanged():
    """Hash of city.plan("flat", 0, barcelona) taken from main before growth_radius was added."""
    P = ow.plan_city("flat", 0, "barcelona")
    assert plan_hash(P) == "e5ae6023a7093ad88bbcd661d5d0bf7468e098b94852a0d1ba4766fc48290dd8"


def test_growth_radius_keeps_plots_inside():
    import city
    P = ow.plan_city("flat", 0, "barcelona", growth=60)
    st = P["state"]
    check_wall(P, ow.plan_wall(P))
    city.check(P, city.profile("barcelona"))
    assert st.outside.any() and ((st.plots > 0) & ~st.walled).any(), "no houses outside the Roman wall"
    assert not ((st.plots > 0) | st.square)[st.outside].any(), "plot or square beyond the growth limit"
    assert st.street[st.outside].any(), "no lane runs on through the open country"


@pytest.mark.slow
def test_no_growth_radius_leaves_gotic256_unchanged():
    P = ow.plan_city("gotic256", 14, "barcelona")
    assert plan_hash(P) == "87deb001555e5f275c771869f7383f51fa0621cb9a985d4efb9892c11a8ce4b2"


@pytest.mark.slow
@pytest.mark.parametrize("name", ["gotic256", "hills256", "lakes256"])
def test_growth_limit_closes_the_wall(name):
    import city
    P = ow.plan_city(name, 0, "barcelona", growth=ow.GROWTH)
    city.check(P, city.profile("barcelona"))
    masks = ow.plan_wall(P)
    check_wall(P, masks)
    assert masks["summary"]["closed"] and masks["summary"]["gates"] >= 3, masks["summary"]
