"""MSCAI-11: the one entry point (make_city.py): Roman town first, city over the whole map, pack settings."""

import hashlib

import citypack
import numpy as np


def test_make_city_flat_end_to_end():
    import make_city
    P, m, s = make_city.make("barcelona", "flat", 0, furnish=False)
    st = P["state"]
    assert s["outer_wall"] == "off" and "outer_wall" not in m.log            # medieval wall off by default
    assert s["city_area"] > s["roman_area"] > 0                               # the city grows past the Roman wall
    assert (st.plots[~st.walled] > 0).sum() > (st.plots[st.walled] > 0).sum()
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
