"""Success criterion 2 ("works on any map"): build the whole Barcelona city (Roman core, growth limit,
outer wall, aqueduct) on each of the 27 GDMC map windows, seed 0, and measure it.

  python3 generator/survey_any_map.py        # about 10 minutes on 6 cores; writes results/any_map.csv

Per map: did it plan; did the build checks pass (palette, balconies, a street-level door on every plot);
share of doors on the largest connected walkable street area (gotic_build.door_reach); wall closed and
gates; aqueduct built. Bridges are not measured separately (they are part of the street network).
"""
import csv
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results" / "any_map.csv"
RADIUS = 95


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
    w, a = m.log.get("outer_wall", {}), m.log.get("aqueduct", {})
    return dict(row, status="ok", checks=ok, plots=len(m.log["base"]), doors=doors, doors_reached=reach,
                reach_share=round(reach / max(doors, 1), 3), walk_areas=areas, wall_closed=w.get("closed"),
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
          f"all doors reached {sum(r['reach_share'] == 1 for r in ok)}; "
          f">= 95% reached {sum(r['reach_share'] >= 0.95 for r in ok)}; "
          f"wall closed {sum(bool(r['wall_closed']) for r in ok)}; aqueduct {sum(r['aqueduct'] == 'ok' for r in ok)}")


if __name__ == "__main__":
    main()
