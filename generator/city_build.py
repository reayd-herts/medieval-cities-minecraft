"""City mode: build a city.plan with gotic_build.build (thin wrapper; gotic_build.py is not changed).

  ../../.venv/bin/python city_build.py hills256 marseille 0     # -> builds/city_hills256_marseille_s0/
  ../../.venv/bin/python city_build.py MAP PROFILE SEED --aerial WORLD   # Chunky aerial only, 8 threads
  ../../.venv/bin/python city_build.py MAP PROFILE SEED --v2   # landmarks + v2 furniture (LOG D81-D83)
      # -> builds/city_<map>_<profile>_s<seed>_v2/, then
      # ../../Unit3/minecraft/venv/bin/python write_world_v2.py worlds/city_<...>_v2 builds/city_<...>_v2 --window 8

Then, as for gotic builds:
  ../../Unit3/minecraft/venv/bin/python write_world.py worlds/city_<...> builds/city_<...>
  ../../.venv/bin/python render.py builds/city_<...>

Only M1Original maps can be written: write_world.py writes Minecraft 1.12.2 legacy block names.
For a profile with no Roman core, gotic_build.roman_wall would still put a gate lintel over the
streets round st.core (the market square); the build gets a copy of the state with the core moved
off the map, so the wall pass draws nothing. The plan itself is unchanged.
The profile's optional "build" section sets the building and terrain settings (style.py).
"""

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from build import save
from city import check as check_plan, plan, profile
from gotic_build import build, check
from style import build_settings

HERE = Path(__file__).resolve().parent


def main(name, prof, seed):
    p = profile(prof)
    P = plan(name, seed, p)
    check_plan(P, p)
    st = P["state"]
    Pb = dict(P)
    if not p.roman:
        Pb["state"] = SimpleNamespace(**vars(st))
        Pb["state"].core = (-100, -100, 0, 0)
    m = build(Pb, seed, settings=build_settings(p))
    check(m, st)
    out = save(m, P, f"city_{name}_{prof}_s{seed}")
    np.save(out / "plots.npy", st.plots)
    info = json.loads((out / "build.json").read_text())
    info.update(profile=prof, core_used=P["core_used"], styles=m.log["style"], forum=list(map(int, st.forum)),
                doors=[[int(a), int(x), int(z), list(map(int, d)), int(y), int(s)] for a, x, z, d, y, s in m.log["doors"]])
    (out / "build.json").write_text(json.dumps(info, indent=1, default=int))
    print(f"{out.relative_to(HERE)}: {len(m.blocks)} blocks, {len(m.log['base'])} plots, "
          f"{len(m.log['balconies'])} balconies, {len(m.log['doors'])} doors, core {P['core_used']}")


def for_build(P, p):
    """The plan as gotic_build.build should see it: for an organic core, a copy of the state with
    the core moved off the map (no gate lintels round the market square)."""
    if p.roman:
        return P
    Pb = dict(P)
    Pb["state"] = SimpleNamespace(**vars(P["state"]))
    Pb["state"].core = (-100, -100, 0, 0)
    return Pb


def main_v2(name, prof, seed):
    """v2 for any profile (LOG D81-D83): landmarks.landmarks(city.plan(...), fix=True) adds the plaza, the church
    and the parks (relaxed in a stated order where a town has no site, see landmarks.py), then the v2 build
    and furniture. Checks: city.check on both plans, gotic_build.check, gotic_furniture.check (no furniture on
    water or door fronts, every door group kept on the 2-wide path network, no cell loses its 2-wide path),
    light at feet level on every walkable cell, doors on the largest 2-wide walker area, palms clear of
    the arcade, nothing in front of the church portal."""
    from gotic_build import door_reach
    from gotic_furniture import TARGET, check as check_furniture, counts, feet_light, walkable
    from landmarks import ARCADE, landmarks
    p = profile(prof)
    P0 = plan(name, seed, p)
    check_plan(P0, p)
    P = landmarks(P0, seed, fix=True)
    st = P["state"]
    try:
        check_plan(P, p)
        plan_ok = "pass"
    except AssertionError as e:
        plan_ok = f"fail: {e}"
    tag = f"city_{name}_{prof}_s{seed}_v2"
    assert not (HERE / "builds" / tag).exists(), f"builds/{tag} exists; not overwritten"
    m = build(for_build(P, p), seed, furnish=True, settings=build_settings(p))
    check(m, st)
    F = m.furniture
    reached = check_furniture(m, st, F)
    net = st.street | st.square
    f = feet_light(m, st, m.hs, net)
    walk = walkable(m, net, m.hs)
    m0 = build(for_build(P0, p), seed, settings=build_settings(p))
    r0 = door_reach(m0, P0["state"], m0.hs)
    r1 = door_reach(m, st, m.hs, F.walk0)
    r2 = door_reach(m, st, m.hs, F.walk)
    # fix checks: palm blocks vs the arcade ring, furniture in front of the portal, lamps in the plaza
    palms = [(a, c) for (a, b, c), nd in m.blocks.items() if nd in (("log", 3), ("leaves", 7))]
    W, D = net.shape
    near_arcade = np.zeros_like(st.arcade)             # within 2 cells (also diagonally) of the arcade ring
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            near_arcade |= np.roll(st.arcade, (dx, dz), (0, 1))
    x0, z0, sx, sz = st.plaza_rect
    palm_near = sum(1 for a, c in palms if x0 - 2 <= a < x0 + sx + 2 and z0 - 2 <= c < z0 + sz + 2 and near_arcade[a, c])
    in_front = [(k, a, c) for k, a, c in F.placed if st.portal is not None and st.portal[a, c]]
    pl = st.plaza & walk
    info_fix = {"palm_blocks_within_2_of_arcade": palm_near, "plaza_palms": sum(1 for k, a, c in F.placed if k in ("palm_bed", "palm2") and st.plaza[a, c]),
                "furniture_in_front_of_portal": in_front,
                "plaza": {"gaudi": sum(1 for k, *_ in F.placed if k == "gaudi"), "arcade_lanterns": m.log["arcade_lanterns"],
                          "paving_lights": sum(1 for k, a, c in F.placed if k == "paving" and st.plaza[a, c]),
                          "walkable": int(pl.sum()), "min": float(np.nanmin(f[pl])), "median": float(np.nanmedian(f[pl]))}}
    out = save(m, P, tag)
    np.save(out / "plots.npy", st.plots)
    for k, v in (("park", st.park), ("hs", m.hs), ("plaza", st.plaza), ("church", st.church), ("arcade", st.arcade),
                 ("portal", st.portal if st.portal is not None else np.zeros_like(st.plaza)), ("street", st.street),
                 ("square", st.square)):
        np.save(out / f"{k}.npy", v)
    info = json.loads((out / "build.json").read_text())
    info.update(profile=prof, core_used=P["core_used"], styles=m.log["style"], forum=list(map(int, st.forum)),
                doors=[[int(a), int(x), int(z), list(map(int, d)), int(y), int(s)] for a, x, z, d, y, s in m.log["doors"]],
                v2=True, sites=st.sites, plaza_rect=st.plaza_rect, church_spec=st.church_spec, church=m.log.get("church"),
                arcade={k: m.log[k] for k in ("arcade_piers", "arcade_lanterns")}, city_check_v2_plan=plan_ok,
                furniture=counts(F), furniture_fill=F.filled, doors_reached_furniture_check=reached,
                door_reach={"v1_bare": r0, "v2_bare": r1, "v2_furnished": r2},
                light={"target": TARGET, "walkable": int(walk.sum()), "lit": int((f[walk] >= TARGET).sum()),
                       "min": float(np.nanmin(f[walk])), "median": float(np.nanmedian(f[walk]))},
                fix=info_fix, park_cells=int((st.park > 0).sum()))
    (out / "build.json").write_text(json.dumps(info, indent=1, default=int))
    print(f"{out.relative_to(HERE)}: {len(m.blocks)} blocks, {len(m.log['base'])} plots, {len(m.log['doors'])} doors, "
          f"core {P['core_used']}; city.check(v2 plan) {plan_ok}")
    print(f"sites: {json.dumps(st.sites, default=int)}")
    print(f"light: {info['light']}; door reach (largest 2-wide area, all, areas): v1 bare {r0}, v2 bare {r1}, "
          f"v2 furnished {r2}; furniture check: {reached} doors reached")
    print(f"fix: {json.dumps(info_fix, default=int)}")


def aerial(world, build_dir, spp=64):
    """photos.py's aerial shot only, at most 8 Chunky threads."""
    import shutil
    os.environ["CHUNKY_THREADS"] = "8"
    from photos import render, shots
    build_dir = Path(build_dir)
    (label, pos, target), *_ = shots(build_dir)[0]
    lo, hi, x0, z0 = shots(build_dir)[1]
    chunks = [[cx, cz] for cx in range((x0 + int(lo[0])) // 16 - 3, (x0 + int(hi[0])) // 16 + 4)
              for cz in range((z0 + int(lo[2])) // 16 - 3, (z0 + int(hi[2])) // 16 + 4)]
    png = render(f"{build_dir.name}_aerial", str(world), pos, target, chunks, spp=spp, fov=60)
    out = HERE / "images" / f"photo_{build_dir.name}_aerial.png"
    shutil.copy(png, out)
    print(out.relative_to(HERE))


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 4 and a[3] == "--v2":
        main_v2(a[0], a[1], int(a[2]))
    elif len(a) == 5 and a[3] == "--aerial":
        aerial(a[4], HERE / "builds" / f"city_{a[0]}_{a[1]}_s{a[2]}")
    elif len(a) == 3:
        main(a[0], a[1], int(a[2]))
    else:
        sys.exit(__doc__)
