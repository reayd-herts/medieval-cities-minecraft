"""MSCAI-28: the real-scale measures, before (--scale compact) and after (real), every pack on every map given.

  python3 generator/scale_measures.py                      # 3 packs x (the 512 maps, gotic256, hills256), seed 0
                                                           # -> results/real_scale_measures.json
  python3 generator/scale_measures.py --summary            # print the table from the json

Per build (real_scale.measures): Roman town size (core used, walled area, perimeter, towers and spacing), wall
walk continuity, squares (count, median and largest area, rectangularity, flatness), bridges (count, straight
share, arches), aqueduct (status, length, arcade cells and median height), and the plan's blocks (median area of
blocks of at least 30 cells) and street share.
"""

import json
import sys
import traceback
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results" / "real_scale_measures.json"
CITIES = tuple(sorted(p.parent.name for p in (HERE.parent / "cities").glob("*/city.json")))   # MSCAI-37: every pack


def maps():
    return sorted(p.name for p in (HERE / "layers").glob("m512_*")) + ["gotic256", "hills256"]


def one(job):
    city, name, scale = job
    import citypack
    import make_city
    import real_scale
    from gotic_stats import label
    from style import build_settings
    r = {"city": city, "map": name, "scale": scale}
    try:
        P, m, s = make_city.make(city, name, 0, furnish=False, scale=scale)
        S = build_settings({"build": citypack.load(city, scale=scale)["build"]})
        st = P["state"]
        _, sizes, edge = label(st.block > 0)
        big = sizes[~edge & (sizes >= 30)]
        land = ~st.L["water"]
        r.update(core=s["core"], core_scale=P["core_scale"], plots=s["plots"], blocks_total=s["blocks"],
                 block_median=float(np.median(big)) if big.size else None,
                 street_share=round(float((st.street | st.square)[land].mean()), 3), **real_scale.measures(P, m, S))
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {e}"
        traceback.print_exc()
    print(city, name, scale, r.get("error", "ok"), flush=True)
    return r


def summary(rows):
    """Medians over the maps, per city and scale, of the headline measures."""
    def med(rs, f):
        v = [f(r) for r in rs if "error" not in r]
        v = [x for x in v if x is not None]
        return round(float(np.median(v)), 3) if v else None
    out = {}
    for c in CITIES:
        for sc in ("compact", "real"):
            for group, ms in (("512", [m for m in maps() if m.startswith("m512")]), ("256", ["gotic256", "hills256"])):
                rs = [r for r in rows if r["city"] == c and r["scale"] == sc and r["map"] in ms]
                if not rs:
                    continue
                out[f"{c}/{sc}/{group}"] = {
                    "runs": len(rs), "failed": sum("error" in r for r in rs),
                    "full_core": sum(r.get("core_scale") == 1 for r in rs),
                    "walled_ha": med(rs, lambda r: r["wall"]["walled_ha"]),
                    "towers": med(rs, lambda r: r["wall"]["towers"]),
                    "tower_spacing": med(rs, lambda r: r["wall"]["tower_spacing"]),
                    "walk_largest_share": med(rs, lambda r: r["wall"]["walk_largest_share"]),
                    "walk_all_round": sum(r.get("wall", {}).get("walk_sides") == 4 for r in rs),
                    "square_area_median": med(rs, lambda r: r["squares"].get("area_median")),
                    "square_rect_median": med(rs, lambda r: r["squares"].get("rect_median")),
                    "square_rect_min": med(rs, lambda r: r["squares"].get("rect_min")),
                    "square_flat_max": med(rs, lambda r: r["squares"].get("flat_max")),
                    "bridges": med(rs, lambda r: r["bridges"]["n"]),
                    "bridge_straight_share": med(rs, lambda r: r["bridges"]["straight_share"]),
                    "arches": med(rs, lambda r: r["bridges"]["arches"]),
                    "aqueduct_ok": sum(r.get("aqueduct", {}).get("status") == "ok" for r in rs),
                    "aqueduct_length": med(rs, lambda r: r["aqueduct"].get("length")),
                    "arcade_cells": med(rs, lambda r: r["aqueduct"].get("arcade_cells")),
                    "arcade_height_median": med(rs, lambda r: r["aqueduct"].get("arcade_height_median")),
                    "block_median": med(rs, lambda r: r.get("block_median")),
                    "street_share": med(rs, lambda r: r.get("street_share")),
                }
    return out


def main():
    jobs = [(c, n, sc) for c in CITIES for n in maps() for sc in ("compact", "real")]
    with Pool(6) as pool:
        rows = pool.map(one, jobs, chunksize=1)
    OUT.write_text(json.dumps({"rows": rows, "summary": summary(rows)}, indent=1, default=int))
    print(json.dumps(summary(rows), indent=1))


if __name__ == "__main__":
    if sys.argv[1:] == ["--summary"]:
        print(json.dumps(json.loads(OUT.read_text())["summary"], indent=1))
    else:
        main()
