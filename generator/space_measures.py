"""MSCAI-36: open space round the churches, along the Roman wall and under the aqueduct, at plan level (no build).

    python3 generator/space_measures.py barcelona m1024_06 [m1024_10 ...] [--out results/space_measures_after.json]

For each map: the plan as make_city lays it out at bpm 2 (plan, landmarks, aqueduct route; make_city.layout when
it exists, else the MSCAI-34 order: plan, old_town.place, aqueduct.prepare) and
- per church: the least gap (m) between the church and the nearest house plot;
- along the Roman wall: the gap (m) from each wall or tower cell to the nearest plot inside and outside the wall
  (median and least);
- plots, plots inside the wall and the Roman share of those (roman.roman_blocks, share 0.5);
- the aqueduct: arches (openings between piers over raised channel) and the pier spacing (median, m), from
  aqueduct.arcade_layout when it exists (MSCAI-36), else the MSCAI-34 pier rule.
Gaps are (Euclidean centre distance in cells - 1) / bpm.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import aqueduct  # noqa: E402
import citypack  # noqa: E402
import make_city  # noqa: E402


def layout(city, name, seed=0, bpm=2):
    if hasattr(make_city, "layout"):
        return make_city.layout(city, name, seed, "real", bpm)[0]
    import old_town
    from gotic_build import street_heights
    from style import build_settings
    C = citypack.load(city, scale="real", bpm=bpm)
    P = make_city.plan_for(city, name, seed, "real", bpm)
    P = old_town.place(P, seed, bpm)
    hs = street_heights(P["state"], (), build_settings({"build": C.get("build")}))
    return aqueduct.prepare(P, {"town": "roman", **C["aqueduct"]}, hs)


def gap(d, q):
    return (d - 1) / q


def old_piers(path, g, near, s):
    """The MSCAI-34 pier rule of aqueduct.build (piers every arch_spacing cells along the raised channel)."""
    q = s["bpm"]
    piers, since = [], s["arch_spacing"]
    for i, (x, z, y) in enumerate(path):
        a = y - int(g[x, z])
        if a >= 3 * q and not near[x, z] and (since >= s["arch_spacing"] or i in (0, len(path) - 1) or 0 < since < q):
            if since >= s["arch_spacing"] or i in (0, len(path) - 1):
                piers.append(i)
            since = 0 if since >= s["arch_spacing"] or i in (0, len(path) - 1) else since
        since += 1
    arches = sum(1 for a, b in zip(piers, piers[1:]) if b - a > q
                 and all(path[k][2] - g[path[k][0], path[k][1]] >= 3 * q for k in range(a + 1, b)))
    sp = np.diff(piers)
    return {"arches": int(arches), "pier_spacing_m": float(np.median(sp[sp <= 4 * s["arch_spacing"]]) / q) if len(sp) else 0.0}


def measures(city, name, seed=0, bpm=2):
    return of_plan(layout(city, name, seed, bpm), city, name, bpm)


def of_plan(P, city, name, bpm=2):
    """The measures of a laid-out plan P (make_city.layout's, or the build's own: export_viewer)."""
    st = P["state"]
    q = bpm
    plots = st.plots > 0
    out = {"city": city, "map": name, "plots": int(len(np.unique(st.plots[plots])))}
    churches = []
    dp = distance_transform_edt(~plots)
    for L in getattr(st, "landmarks", []):
        if L["kind"] in ("cathedral", "church"):
            churches.append({"kind": L["kind"], "gap_m": round(gap(float(dp[L["mask"]].min()), q), 1)})
    out["churches"] = churches
    wall = st.wall | st.tower
    for side, m in (("inside", plots & st.walled), ("outside", plots & ~st.walled)):
        d = gap(distance_transform_edt(~m)[wall], q)
        out[f"wall_{side}_median_m"] = round(float(np.median(d)), 1)
        out[f"wall_{side}_min_m"] = round(float(d.min()), 1)
    import roman
    inside = np.unique(st.plots[plots & st.walled])
    rb = roman.roman_blocks(st, 0.5)
    rom = [i for i in inside if int(st.block[tuple(np.argwhere(st.plots == i)[0])]) in rb]
    out.update(plots_inside=int(len(inside)), roman_share=round(len(rom) / max(len(inside), 1), 3))
    pl = P.get("aqueduct_plan") or {}
    if pl.get("route"):
        s = {**aqueduct.DEFAULTS, **pl["summary"]["settings"]}
        near = aqueduct.grow4(st.street)
        if hasattr(aqueduct, "arcade_layout"):
            out["aqueduct"] = aqueduct.arcade_layout(pl["route"], pl["ground"], near, s)["summary"]
        else:
            out["aqueduct"] = old_piers(pl["route"], pl["ground"], near, s)
        out["aqueduct"]["plots_removed"] = int(pl["summary"].get("plots_removed", 0))
    return out


def main(argv):
    out = None
    if "--out" in argv:
        i = argv.index("--out")
        out = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    city, maps = argv[0], argv[1:]
    rows = []
    for name in maps:
        r = measures(city, name)
        print(json.dumps(r), flush=True)
        rows.append(r)
    if out:
        p = Path(out)
        old = json.loads(p.read_text()) if p.exists() else []
        keep = [r for r in old if (r["city"], r["map"]) not in {(a["city"], a["map"]) for a in rows}]
        p.write_text(json.dumps(keep + rows, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
