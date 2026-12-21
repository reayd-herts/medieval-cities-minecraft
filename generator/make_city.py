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

Scale (MSCAI-28): --scale real (the default) builds everything at 1 block = 1 m from the pack's "real_scale"
section (the Roman town at its measured size, squares and blocks from the measured distributions); on a 256 map
the Roman town is shrunk to what fits (summary "core"). --scale compact is the pack as it was before MSCAI-28
(the rated builds and every earlier result), plan and blocks unchanged.

Pack "streets" (MSCAI-25): lane, grid, main, gate, ring and link widths and block_scale, passed to city.plan
here only (page 5 and the experiment plan without them). --wall-height/--tower-height override the
pack's build wall_h/tower_h for one run.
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
from style import build_settings, palette_blocks, style_builds

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"


def best_genome(city, style):
    """The best final genome of the 2x search (judging/evolve_2x.py) for a city's style: of the three seeds, the one
    whose last generation scored highest on the training plots."""
    import csv
    sfx = f"_v2_{style}" + ("" if city == "barcelona" else f"_{city}") + "_2x"
    rows = list(csv.DictReader((RESULTS / f"evolution_seeds{sfx}.csv").open()))
    last = max(int(r["generation"]) for r in rows)
    r = max((r for r in rows if int(r["generation"]) == last), key=lambda r: float(r["best"]))
    return {k: v for k, v in json.loads(r["genome"]).items() if k != "floors"}   # floors: the city plan's


def evolved_builds(C, styles, city):
    """Stage 1 into stage 2: each style's build settings with its best evolved genome over them (elements.settings,
    the same conversion the search used). The genome's lengths are in bpm-2 blocks, so only at bpm 2.
    ponytail: one genome per style, so every house of a style has the same balconies, bays and wall block (as the
    search judged it); a population or per-house mutation would give variety if wanted."""
    from judging.elements import settings
    assert C["build"].get("bpm", 1) == 2, "the evolved genomes are in bpm-2 blocks"
    return {name: settings(best_genome(city, name), base=b, palette=palette_blocks(C["styles"][name]))
            for name, b in styles.items()}


def plan_for(city, name, seed, scale="real", bpm=None, reserved=None):
    """city.plan with the pack's layout and street settings, as make_city builds it."""
    return plan(name, seed, citypack.profile(city, scale=scale, bpm=bpm),
                streets=citypack.load(city, scale=scale, bpm=bpm).get("streets"), reserved=reserved)


def layout(city, name, seed, scale="real", bpm=None):
    """The plan as built: city.plan, the landmarks (old_town.place) and the aqueduct's route (aqueduct.prepare).
    MSCAI-36 (bpm > 1, with landmarks): the churches' precincts, the landmark sites and a clear strip along the raised
    aqueduct are reserved and the plots cut again round them (the same seed: streets and squares are unchanged), so
    plots move rather than being removed. Returns (P, profile, pack)."""
    C = citypack.load(city, scale=scale, bpm=bpm)
    bpm = C["build"].get("bpm", 1)
    p = citypack.profile(city, scale=scale, bpm=bpm)
    P = plan_for(city, name, seed, scale, bpm)
    check_plan(P, p)
    landmarks = scale == "real" and p.roman and C.get("styles")
    if landmarks:                                       # MSCAI-29: cathedral, temple, palace, parish churches
        import old_town
        P0, P = P, old_town.place(P, seed, bpm)
    aqs = None if C.get("aqueduct") is None else {"town": "roman", **C["aqueduct"]}   # MSCAI-20: Roman by default
    hs = None
    if aqs is not None and aqs["town"] == "roman":
        from gotic_build import street_heights
        hs = street_heights(P["state"], (), build_settings({"build": C.get("build")}))
    if landmarks and bpm > 1:
        import aqueduct
        pl = aqueduct.plan(P, aqs, hs) if hs is not None else None
        st1 = P["state"]
        pre = old_town.precincts(P, bpm)
        res = pre | (st1.street & ~P0["state"].street)         # and the lanes the churches added round them
        for L in st1.landmarks:
            res |= L["mask"]
        if pl is not None and pl["route"] is not None:
            res |= aqueduct.strip(pl, bpm) | pl.get("foot", False)
            pl["summary"]["plots_removed"] = int(len(np.unique(st1.plots[res & (st1.plots > 0)])))
        P = old_town.replay(plan_for(city, name, seed, scale, bpm, reserved=res), P0, P, pre)
        check_plan(P, p)
        if pl is not None:
            P["aqueduct_plan"] = pl
    elif hs is not None:                                # the aqueduct first, then the medieval plots it crosses go
        import aqueduct
        P = aqueduct.prepare(P, aqs, hs)
    return P, p, C


def make(city, name, seed, furnish=True, wall_h=None, tower_h=None, scale="real", bpm=None, evolved=False):
    """Plan and build; returns (plan, model, summary). wall_h/tower_h override the pack's build settings.
    bpm (MSCAI-31): blocks per metre at real scale (None: the pack's real_scale "bpm", 1)."""
    P, p, C = layout(city, name, seed, scale, bpm)
    bpm = C["build"].get("bpm", 1)
    C["build"] = {**(C.get("build") or {}), **{k: v for k, v in (("wall_h", wall_h), ("tower_h", tower_h))
                                                if v is not None}}
    ow = dict(C.get("outer_wall") or {})
    wall = ow if ow.pop("enabled", False) else None
    aqs = None if C.get("aqueduct") is None else {"town": "roman", **C["aqueduct"]}   # MSCAI-20: Roman by default
    styles = style_builds(C) if scale == "real" else None      # MSCAI-29: two design sets, real scale only
    if evolved:                                                # the evolved house settings (stage 1)
        assert styles, "--evolved needs --scale real"
        styles = evolved_builds(C, styles, city)
    m = build(for_build(P, p), seed, furnish=furnish, settings=C.get("build"), wall=wall, aqueduct=aqs, styles=styles)
    st = P["state"]
    check(m, st)
    from gotic_stats import label
    S = build_settings({"build": C.get("build")})
    aq = m.log.get("aqueduct") or {}
    summary = {
        "city": city, "map": name, "seed": seed, "scale": scale, **({"bpm": bpm} if bpm != 1 else {}),
        "core": P["core_used"],
        "roman_area": int(st.walled.sum()) if p.roman else 0,
        "city_area": int(((st.plots > 0) | st.square | st.street | st.courtyard).sum()),
        "map_area": int(st.street.size), "plots": len(m.log["base"]),
        "roman_wall": {"wall_h": S["wall_h"], "tower_h": S["tower_h"],
                       "towers": len(label(st.tower)[1]) if p.roman else 0,
                       "gate_towers": 2 * len(st.gates) if p.roman and S["gate_towers"] else 0, "gates": len(st.gates) if p.roman else 0},
        "outer_wall": m.log.get("outer_wall", {}).get("closed", "off") if wall is not None else "off",
        "aqueduct": aq.get("status", "off"), "plots_removed": aq.get("plots_removed", 0), "blocks": len(m.blocks),
        "landmarks": [L["kind"] for L in m.log.get("landmarks", [])],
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


def streets_figure(city, name, seed, out):
    """MSCAI-25: the plan without and with the pack's street settings, same map and seed."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from gotic_stats import measure
    p = citypack.profile(city)
    fig, axes = plt.subplots(1, 2, figsize=(13, 7))
    for ax, (t, P) in zip(axes, (("before: lanes 2-3, grid 3, gates 3, main 5", plan(name, seed, p)),
                                 ("after: pack streets, lanes {lane_w}, grid {grid_w}, gates {gate_w}, main {main_w}, "
                                  "block_scale {block_scale}".format(**citypack.load(city)["streets"]),
                                  plan_for(city, name, seed, "compact")))):
        M = measure(P)
        ax.imshow(image(P["state"]).transpose(1, 0, 2), origin="lower", interpolation="nearest")
        ax.set_title(f"{t}\nstreet share {M['street_share']} (real {p.targets['street_share']}), "
                     f"street width median {M['street_width'][2]:.0f}", fontsize=8)
        ax.set_xlabel("x (blocks)")
        ax.set_ylabel("z (blocks)")
    fig.suptitle(f"{city}, {name}, seed {seed}: street settings before and after (1 block = 1 m)", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=90)
    plt.close(fig)


def scale_figure(city, name, seed, out):
    """MSCAI-28: the plan at the compact scale (before) and at real scale (after), same map and seed."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    import real_scale
    fig, axes = plt.subplots(1, 2, figsize=(14, 7.4))
    for ax, sc in zip(axes, ("compact", "real")):
        P = plan_for(city, name, seed, sc)
        st = P["state"]
        ax.imshow(image(st).transpose(1, 0, 2), origin="lower", interpolation="nearest")
        for x, z, a, b in getattr(st, "square_rects", []):
            ax.add_patch(Rectangle((x - 0.5, z - 0.5), a, b, fill=False, ec="darkorange", lw=0.8))
        for b in getattr(st, "bridges", []):
            (x0, z0), (x1, z1) = b["cells"][0], b["cells"][-1]
            ax.plot([x0, x1], [z0, z1], color="red", lw=2)
        x0, z0, cw, cd = st.core
        sq = real_scale.square_measures(P, np.zeros(st.street.shape))
        ax.set_title(f"{'before: compact' if sc == 'compact' else 'after: real scale'}; Roman town {cw} x {cd} "
                     f"({P['core_used']}), walled {st.walled.sum() / 1e4:.1f} ha\n"
                     f"squares {sq['n']}, median {sq.get('area_median', 0):.0f} m2, rectangularity median "
                     f"{sq.get('rect_median', 0):.2f}; straight bridges (red) {len(getattr(st, 'bridges', []))}", fontsize=9)
        ax.set_xlabel("x (blocks = m)")
        ax.set_ylabel("z (blocks = m)")
    fig.suptitle(f"{city}, {name}, seed {seed}: one scale, 1 block = 1 m (MSCAI-28)", fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=90)
    plt.close(fig)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--city", default="barcelona", choices=citypack.cities())
    a.add_argument("--map", default="gotic256")
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--no-furniture", action="store_true")
    a.add_argument("--scale", default="real", choices=citypack.SCALES,
                   help="real: 1 block = 1 m for everything (default); compact: the pack as before MSCAI-28")
    a.add_argument("--bpm", type=int, metavar="N",
                   help="blocks per metre at real scale (default: the pack's real_scale bpm, 1); 2 doubles every size "
                        "and builds the houses with half-metre detail (MSCAI-31)")
    a.add_argument("--wall-height", type=int, metavar="N",
                   help="Roman wall height in blocks over the ground (default: the pack's build wall_h)")
    a.add_argument("--tower-height", type=int, metavar="N",
                   help="Roman wall tower height in blocks (default: the pack's build tower_h)")
    a.add_argument("--evolved", action="store_true",
                   help="houses from the best evolved genome of each style (results/evolution_seeds_v2_*_2x.csv)")
    a.add_argument("--figure", action="store_true", help="plan figure only, to docs/img/roman_first_[<city>_]<map>.png")
    a.add_argument("--figure-scale", action="store_true",
                   help="plan at compact and real scale -> docs/img/scale_before_after_<city>_<map>.png")
    a.add_argument("--figure-streets", action="store_true",
                   help="plan before/after the pack's street settings -> docs/img/streets_before_after_<city>.png")
    o = a.parse_args(argv)
    if o.figure_scale:
        out = HERE.parent / "docs" / "img" / f"scale_before_after_{o.city}_{o.map}.png"
        scale_figure(o.city, o.map, o.seed, out)
        print(out)
        return
    if o.figure_streets:
        out = HERE.parent / "docs" / "img" / f"streets_before_after_{o.city}.png"
        streets_figure(o.city, o.map, o.seed, out)
        print(out)
        return
    if o.figure:
        P = plan_for(o.city, o.map, o.seed, o.scale)
        tag = "" if o.city == "barcelona" else f"{o.city}_"     # Barcelona's figure names stay as they were
        tag += "real_" if o.scale == "real" else ""             # compact figures keep their earlier names
        out = HERE.parent / "docs" / "img" / f"roman_first_{tag}{o.map}.png"
        figure(P, out)
        print(out)
        return
    P, m, summary = make(o.city, o.map, o.seed, not o.no_furniture, o.wall_height, o.tower_height, o.scale,
                         **({"bpm": o.bpm} if o.bpm else {}), evolved=o.evolved)
    out = save(m, P, f"make_{o.city}_{o.map}_s{o.seed}" + ("_compact" if o.scale == "compact" else "")
               + (f"_bpm{o.bpm}" if o.bpm and o.bpm != 1 else "") + ("_evolved" if o.evolved else ""))
    np.save(out / "plots.npy", P["state"].plots)
    info = json.loads((out / "build.json").read_text())
    info.update(summary=summary, aqueduct=m.log.get("aqueduct"), outer_wall=m.log.get("outer_wall"))
    (out / "build.json").write_text(json.dumps(info, indent=1, default=int))
    print(json.dumps(summary, default=int))
    print(out)


if __name__ == "__main__":
    main()
