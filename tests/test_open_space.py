"""MSCAI-36: the aqueduct arcade, church precincts and the open strips along the Roman wall (bpm 2).

Fast: the arcade layout on a synthetic straight run. Slow: Barcelona on m1024_06 laid out as make_city builds it
(plan, landmarks, aqueduct route, plots re-cut round the reserved land), checked at plan level: plots are where
houses are built, so no plot in a reserved strip means no house there.
"""

import aqueduct
import city
import numpy as np
import old_town
import pytest
from scipy.ndimage import distance_transform_edt

Q = 2


def run(height, n=120):
    g = np.zeros((n + 2, 3), dtype=int)
    s = {**aqueduct.DEFAULTS, "bpm": Q}
    lay = aqueduct.arcade_layout([(i, 1, height) for i in range(n)], g, np.zeros_like(g, dtype=bool), s)
    return lay


def test_arcade_piers_arches_and_tiers():
    low, high = run(20), run(50)                     # channel 10 m and 25 m over the ground
    for lay in (low, high):
        assert 0 < lay["summary"]["pier_spacing_m"] <= 6
        assert lay["summary"]["arches_upper"] > 0
    assert low["summary"]["arches_lower"] == 0 and not any(t for _, _, t in low["cells"])
    assert high["summary"]["arches_lower"] > 0 and all(t for _, _, t in high["cells"])


def test_arch_tops_are_round():
    """An 8-block opening drops 1, 1, 2, 4 blocks from the crown towards each pier."""
    op = (0, 8)
    r = op[1] / 2
    drops = [int(np.floor(100 - r + np.sqrt(max(r * r - (abs(k + 0.5 - r) + 0.5) ** 2, 0)))) - 100 for k in range(8)]
    assert drops == [-4, -2, -1, -1, -1, -1, -2, -4]


@pytest.fixture(scope="module")
def laid_out():
    import make_city
    return make_city.layout("barcelona", "m1024_06", 0, "real", Q)


@pytest.mark.slow
def test_aqueduct_arcade_and_strip(laid_out):
    P, _, C = laid_out
    st, pl = P["state"], P["aqueduct_plan"]
    assert pl["route"] is not None
    s = {**aqueduct.DEFAULTS, **pl["summary"]["settings"]}
    lay = aqueduct.arcade_layout(pl["route"], pl["ground"], aqueduct.grow4(st.street), s)
    assert lay["summary"]["arches"] > 0 and lay["summary"]["pier_spacing_m"] <= 6
    a = np.array([y - pl["ground"][x, z] for x, z, y in pl["route"]])
    assert all(t for (_, _, t), h in zip(lay["cells"], a) if h > aqueduct.TWO_TIER * Q)
    assert (a > aqueduct.TWO_TIER * Q).any()             # this map's arcade has a two-tier stretch
    assert not (st.plots > 0)[aqueduct.strip(pl, Q)].any()


@pytest.mark.slow
def test_church_precincts_clear_and_flat(laid_out):
    P, _, C = laid_out
    st = P["state"]
    from gotic_build import street_heights
    from style import build_settings
    dp = distance_transform_edt(~(st.plots > 0))
    churches = [L for L in st.landmarks if L["kind"] in ("cathedral", "church")]
    assert churches
    for L in churches:
        assert (dp[L["mask"]].min() - 1) / Q >= old_town.MARGIN - 0.5     # cell centres: within half a block
    hs = street_heights(st, (), build_settings({"build": C["build"]}))
    pre = st.precinct & np.isfinite(hs)
    assert pre.any()
    from gotic_stats import label
    lab = label(st.square)[0]
    for k in np.unique(lab[pre]):
        v = hs[pre & (lab == k)]
        assert v.max() - v.min() <= 1


@pytest.mark.slow
def test_no_plots_along_the_wall(laid_out):
    P, _, _ = laid_out
    st = P["state"]
    plots = st.plots > 0
    x0, z0, cw, cd = st.core
    inner = city.rect(st.street.shape, x0, z0, cw, cd)
    d_in = distance_transform_edt(inner)                    # from the wall's inner face, inside
    assert not (plots & inner & (d_in <= city.INTERVALLUM * Q)).any()
    d_out = distance_transform_edt(~st.walled)              # from the towers' outer face, outside
    assert not (plots & ~st.walled & (d_out <= city.POMERIUM * Q)).any()


def test_staircase_route_straightened():
    """A diagonal route on the grid (a staircase) becomes a few straight runs with the same ends and no repeats; a
    blocked cell is never used."""
    p, x, z = [(0, 0, 5)], 0, 0
    for _ in range(40):
        x += 1
        p.append((x, z, 5))
        z += 1
        p.append((x, z, 5))
    block = np.zeros((50, 50), dtype=bool)
    block[20, 0:15] = True
    r = aqueduct.straighten(p, block)
    cells = [(a, b) for a, b, _ in r]
    assert cells[0] == (0, 0) and cells[-1] == (40, 40) and len(set(cells)) == len(cells)
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(cells, cells[1:]))
    assert not any(block[c] for c in cells)
    assert len(set(aqueduct.legs(r)[1].tolist())) <= 8
