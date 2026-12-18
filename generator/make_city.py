"""MSCAI-11: one entry point to build "the city" for a city pack and a map.

  python3 generator/make_city.py --city barcelona --map gotic256 --seed 0    # -> generator/builds/make_<city>_<map>_s<seed>/
  python3 generator/make_city.py --city barcelona --map gotic256 --figure    # plan figure -> docs/img/roman_first_<map>.png

Order, as the real towns grew (docs/roman_town.md):
1. The Roman town: city.plan places the walled grid first (cardo, decumanus, forum, gates, towers).
2. The medieval city: the same plan grows lanes, blocks, squares and plots over the whole map
   (no growth limit), as Barcelona and Florence grew far beyond their Roman walls.
3. The build, with the pack's settings: houses (pack "build"), the Roman wall and its towers
   (pack "build": wall_h, tower_h, tower_round, gate_towers), the medieval outer wall only if
   the pack's "outer_wall" has "enabled": true (off in every pack), the aqueduct (pack "aqueduct"; with
   "town": "roman" it is planned first, from the Roman wall, and the medieval plots on its route are removed),
   street furniture. Saved with build.save.
"""

import argparse
import json
from pathlib import Path

import numpy as np

import citypack
from build import save
from city import check as check_plan, image, plan
from city_build import for_build
from gotic_build import build, check
from style import build_settings

HERE = Path(__file__).resolve().parent


def make(city, name, seed, furnish=True):
    """Plan and build; returns (plan, model, summary)."""
    C = citypack.load(city)
    p = citypack.profile(city)
    P = plan(name, seed, p)
    check_plan(P, p)
    ow = dict(C.get("outer_wall") or {})
    wall = ow if ow.pop("enabled", False) else None
    aqs = None if C.get("aqueduct") is None else {"town": "roman", **C["aqueduct"]}   # MSCAI-20: Roman by default
    if aqs is not None and aqs["town"] == "roman":      # the aqueduct first, then the medieval plots it crosses go
        import aqueduct
        from gotic_build import street_heights
        P = aqueduct.prepare(P, aqs, street_heights(P["state"], (), build_settings({"build": C.get("build")})))
    m = build(for_build(P, p), seed, furnish=furnish, settings=C.get("build"), wall=wall, aqueduct=aqs)
    st = P["state"]
    check(m, st)
    from gotic_stats import label
    S = build_settings({"build": C.get("build")})
    aq = m.log.get("aqueduct") or {}
    summary = {
        "city": city, "map": name, "seed": seed, "core": P["core_used"],
        "roman_area": int(st.walled.sum()) if p.roman else 0,
        "city_area": int(((st.plots > 0) | st.square | st.street | st.courtyard).sum()),
        "map_area": int(st.street.size), "plots": len(m.log["base"]),
        "roman_wall": {"wall_h": S["wall_h"], "tower_h": S["tower_h"],
                       "towers": len(label(st.tower)[1]) if p.roman else 0,
                       "gate_towers": 2 * len(st.gates) if p.roman and S["gate_towers"] else 0, "gates": len(st.gates) if p.roman else 0},
        "outer_wall": m.log.get("outer_wall", {}).get("closed", "off") if wall is not None else "off",
        "aqueduct": aq.get("status", "off"), "plots_removed": aq.get("plots_removed", 0), "blocks": len(m.blocks),
    }
    return P, m, summary


def figure(P, out):
    """Two panels: the Roman town alone (phase 1), then the whole city (phase 2)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    st = P["state"]
    full = image(st)
    roman = full.copy()
    outside = ~st.walled
    roman[outside] = (0.78, 0.86, 0.70)
    roman[outside & st.L["water"]] = (0.35, 0.55, 0.85)
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.8))
    titles = ("1. Roman town: grid, forum, wall and towers", "2. Medieval city over the whole map")
    for ax, img, t in zip(axes, (roman, full), titles):
        ax.imshow(img.transpose(1, 0, 2), origin="lower", interpolation="nearest")
        x0, z0, cw, cd = st.core
        ax.add_patch(Rectangle((x0 - 4.5, z0 - 4.5), cw + 8, cd + 8, fill=False, ec="red", lw=1))
        ax.set_title(t, fontsize=10)
        ax.set_xlabel("x (blocks)")
        ax.set_ylabel("z (blocks)")
    fig.suptitle(f"{P['map']}, profile {P['profile']}, seed {P['seed']}; Roman core {P['core_used']} "
                 "(red: Roman wall zone)", fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=90)
    plt.close(fig)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--city", default="barcelona", choices=citypack.cities())
    a.add_argument("--map", default="gotic256")
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--no-furniture", action="store_true")
    a.add_argument("--figure", action="store_true", help="plan figure only, to docs/img/roman_first_[<city>_]<map>.png")
    o = a.parse_args(argv)
    if o.figure:
        P = plan(o.map, o.seed, citypack.profile(o.city))
        tag = "" if o.city == "barcelona" else f"{o.city}_"     # Barcelona's figure names stay as they were
        out = HERE.parent / "docs" / "img" / f"roman_first_{tag}{o.map}.png"
        figure(P, out)
        print(out)
        return
    P, m, summary = make(o.city, o.map, o.seed, not o.no_furniture)
    out = save(m, P, f"make_{o.city}_{o.map}_s{o.seed}")
    np.save(out / "plots.npy", P["state"].plots)
    info = json.loads((out / "build.json").read_text())
    info.update(summary=summary, aqueduct=m.log.get("aqueduct"), outer_wall=m.log.get("outer_wall"))
    (out / "build.json").write_text(json.dumps(info, indent=1, default=int))
    print(json.dumps(summary, default=int))
    print(out)


if __name__ == "__main__":
    main()
