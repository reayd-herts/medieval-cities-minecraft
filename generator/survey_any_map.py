"""Success criterion 2 ("works on any map"): build the whole Barcelona city (Roman core, growth limit,
outer wall, aqueduct) on each of the 27 GDMC map windows, seed 0, and measure it.

  python3 generator/survey_any_map.py        # about 10 minutes on 6 cores; writes results/any_map.csv

Per map: did it plan; did the build checks pass (palette, balconies, a street-level door on every plot);
share of doors on the largest connected walkable street area, for a player (1 wide, steps of at most
one block: `player_reach`) and for the stricter 2-wide walker used by the furniture checks
(gotic_build.door_reach); wall closed and
gates; aqueduct built. Bridges are not measured separately (they are part of the street network).
"""
import csv
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results" / "any_map.csv"
RADIUS = 95


def player_reach(m, st, hs):
    """(doors on the largest area a player can walk: open street or square cells, nothing at feet or head
    height, steps of at most one block between neighbours; all doors)."""
    from collections import Counter, deque

    import numpy as np
    from gotic_furniture import walkable
    w = walkable(m, st.street | st.square, hs)
    lab, n = np.zeros(w.shape, int), 0
    W, D = w.shape
    for s in zip(*np.nonzero(w)):
        if lab[s]:
            continue
        n += 1
        lab[s] = n
        q = deque([s])
        while q:
            x, z = q.popleft()
            for a, b in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if 0 <= a < W and 0 <= b < D and w[a, b] and not lab[a, b] and abs(hs[a, b] - hs[x, z]) <= 1:
                    lab[a, b] = n
                    q.append((a, b))
    fronts = {(x + d[0], z + d[1]) for _, x, z, d, _, _ in m.log["doors"]}
    c = Counter(lab[f] for f in fronts if 0 <= f[0] < W and 0 <= f[1] < D and lab[f])
    return (c.most_common(1)[0][1] if c else 0), len(fronts)


def one(name):
    import gotic_build
    import outer_wall as ow

    row = {"map": name}
    try:
        P = ow.plan_city(name, 0, "barcelona", RADIUS)
    except RuntimeError as e:                                  # no site for the Roman core
        return dict(row, status=f"no plan: {e}")
    m = gotic_build.build(P, 0, wall={}, aqueduct={})
    try:
        gotic_build.check(m, P["state"])
        ok = True
    except AssertionError as e:
        ok, row["check_error"] = False, str(e)[:120]
    reach, doors, areas = gotic_build.door_reach(m, P["state"], m.hs)
    preach, _ = player_reach(m, P["state"], m.hs)
    w, a = m.log.get("outer_wall", {}), m.log.get("aqueduct", {})
    return dict(row, status="ok", checks=ok, plots=len(m.log["base"]), doors=doors, doors_reached=reach,
                reach_share=round(reach / max(doors, 1), 3), walk_areas=areas,
                player_reached=preach, player_share=round(preach / max(doors, 1), 3), wall_closed=w.get("closed"),
                gates=w.get("gates"), aqueduct=a.get("status"))


def main():
    from city_runs import MAPS
    maps = [n for n in MAPS if n.startswith("gdmc")]
    assert len(maps) == 27, maps
    with Pool(6) as pool:
        rows = pool.map(one, maps, chunksize=1)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    ok = [r for r in rows if r["status"] == "ok"]
    print(f"planned {len(ok)}/27; checks pass {sum(r['checks'] for r in ok)}; "
          f"player reaches every door {sum(r['player_share'] == 1 for r in ok)}; "
          f"player >= 95% {sum(r['player_share'] >= 0.95 for r in ok)}; "
          f"2-wide >= 95% {sum(r['reach_share'] >= 0.95 for r in ok)}; "
          f"wall closed {sum(bool(r['wall_closed']) for r in ok)}; aqueduct {sum(r['aqueduct'] == 'ok' for r in ok)}")


if __name__ == "__main__":
    main()
