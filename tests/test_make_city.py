"""MSCAI-11: the one entry point (make_city.py): Roman town first, city over the whole map, pack settings."""

import hashlib

import citypack
import numpy as np
import pytest


def test_make_city_flat_end_to_end():
    import make_city
    P, m, s = make_city.make("barcelona", "flat", 0, furnish=False, scale="compact")
    st = P["state"]
    assert s["outer_wall"] == "off" and "outer_wall" not in m.log            # medieval wall off by default
    assert s["city_area"] > s["roman_area"] > 0                               # the city grows past the Roman wall
    # MSCAI-25: the 128 x 128 flat map is over half Roman zone, and the wider streets leave fewer outside plots
    # than inside; the city still fills the land outside the wall
    assert (st.plots[~st.walled] > 0).sum() > 0.5 * (~st.walled).sum()
    assert s["aqueduct"]                                                      # a status, never an exception
    C = citypack.load("barcelona")
    assert s["roman_wall"]["wall_h"] == C["build"]["wall_h"] and s["roman_wall"]["tower_h"] == C["build"]["tower_h"]


def test_pack_roman_wall_heights_applied():
    """The highest wall and tower blocks over the ground follow the pack's wall_h and tower_h."""
    from gotic import plan
    from gotic_build import build
    P = plan("flat", 14)
    st = P["state"]
    S = citypack.load("barcelona")["build"]
    m = build(P, 14, settings=S)
    g = st.L["h"]

    def tops(mask):
        t = {}
        for (x, y, z), (n, _) in m.blocks.items():
            if mask[x, z] and n == "stonebrick":
                t[x, z] = max(t.get((x, z), 0), int(y - g[x, z]))
        return np.array(list(t.values()))
    walls = st.wall & ~np.roll(st.street, 1, 0) & ~np.roll(st.street, -1, 0)
    assert set(np.unique(tops(walls))) >= {S["wall_h"], S["wall_h"] + 1}     # + 1 where a merlon stands
    assert np.median(tops(walls)) <= S["wall_h"] + 1                         # (gate towers stand on a few wall cells)
    assert tops(st.tower).max() == S["tower_h"] + 1


def test_roman_wall_options_change_only_when_set():
    from gotic import plan
    from gotic_build import build
    P = plan("flat", 14)

    def h(m):
        return hashlib.sha256(repr(sorted(m.blocks.items())).encode()).hexdigest()
    off = build(P, 14, settings={"gate_towers": False, "tower_round": False, "wall_walk": False})
    assert h(off) == h(build(P, 14))
    on = build(P, 14, settings={"gate_towers": True, "tower_round": True, "wall_walk": True})
    assert h(on) != h(off)


def narrow_share(st, w=4):
    """Share of land street cells not inside any w x w window that is all street or square."""
    from numpy.lib.stride_tricks import sliding_window_view
    net = st.street | st.square
    full = sliding_window_view(net, (w, w)).all((2, 3))
    cover = np.zeros_like(net)
    for i in range(w):
        for j in range(w):
            cover[i:i + full.shape[0], j:j + full.shape[1]] |= full
    s = st.street & ~st.L["water"]
    return (s & ~cover).sum() / s.sum()


def test_make_city_lanes_at_least_4_wide():
    """MSCAI-25: with the pack's "streets" a car fits down every lane (4 blocks); without them most lanes are 2-3."""
    import make_city
    from city import plan, street_settings
    for city in ("barcelona", "florence"):
        w = street_settings(citypack.load(city)["streets"])
        assert min(w.lane_w[0], w.grid_w, w.gate_w, w.ring_w, w.link_w, w.main_w) >= 4
        assert narrow_share(make_city.plan_for(city, "flat", 0, "compact")["state"]) < 0.03  # edge, slivers
    assert narrow_share(plan("flat", 0, citypack.profile("barcelona"))["state"]) > 0.5


def test_streets_none_is_the_plan_as_before():
    """The page-5 plots come from city.plan without street settings: it must not change."""
    from city import plan, same
    p = citypack.profile("barcelona")
    same(plan("flat", 0, p), plan("flat", 0, p, streets={}))


def test_wall_height_override(monkeypatch):
    """--wall-height and --tower-height override the pack's build wall_h and tower_h."""
    import make_city
    P, m, s = make_city.make("barcelona", "flat", 0, furnish=False, wall_h=12, tower_h=21, scale="compact")
    assert s["roman_wall"]["wall_h"] == 12 and s["roman_wall"]["tower_h"] == 21
    st, g = P["state"], P["state"].L["h"]
    top = max(y - g[x, z] for (x, y, z), (n, _) in m.blocks.items() if st.tower[x, z] and n == "stonebrick")
    assert top == 21 + 1                                                       # + 1 for the merlon

    class Stop(Exception):
        pass

    def fake(*a, **k):
        raise Stop(a)
    monkeypatch.setattr(make_city, "make", fake)
    with pytest.raises(Stop) as e:
        make_city.main(["--map", "flat", "--wall-height", "9", "--tower-height", "13"])
    assert e.value.args[0][-3:] == (9, 13, "real")
