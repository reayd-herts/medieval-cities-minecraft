"""City packs: one folder per city, cities/<city>/city.json (architecture.md section 10).

    import citypack
    C = citypack.load("barcelona", for_tuning=True)
    C["layout"], C["build"], C["outer_wall"]
    C["photos"]("09")              # [{"path": ..., "caption": ..., "author": ..., "licence": ..., "source": ...}, ...]
    P = city.plan("gotic256", 0, citypack.profile("barcelona"))

The photographs stay outside the repository for now. city.json holds the folder relative to the
photo root, which is $CITY_PHOTOS or, by default, the coursework style_reference folder.
Split is the held-out test city: load(..., for_tuning=True) refuses it (city-dev skill).

Scale (MSCAI-28): scale="compact" (the default here, so every earlier caller is unchanged) is the pack as it
was: a Roman town at about a quarter of its real size, blocks inflated to fit 256 maps. scale="real" lays the
pack's "real_scale" section over it, section by section (layout, streets, build, aqueduct): 1 block = 1 m for
everything. make_city builds at real scale by default (--scale compact for the earlier results).
"""

import csv
import json
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent / "cities"
PHOTOS = ("/home/reayd/Projects/davidcreay/msc_ai/journal/Artificial Intelligence Programming/"
          "Project_GothicQuarter/style_reference")


def cities():
    return sorted(p.parent.name for p in ROOT.glob("*/city.json"))


def photo_root():
    return Path(os.environ.get("CITY_PHOTOS", PHOTOS))


def photos(folder, asset_id):
    """Photos of one asset ("09", "9", "09_facades" or "20a") with their credits from assets.csv."""
    key = str(asset_id).split("_")[0]
    key = key.zfill(2) if key.isdigit() else key
    with open(folder / "assets.csv", newline="", encoding="utf-8") as f:
        return [{"path": folder / r["file"], **{k: r[k] for k in ("caption", "author", "licence", "date", "source")}}
                for r in csv.DictReader(f) if r["asset_id"] == key]


SCALES = ("real", "compact")
# MSCAI-31: blocks per metre. At real scale with bpm > 1 these sizes (metres in the pack) are multiplied by bpm,
# areas by bpm squared; the build's metric settings are filled from style.DEFAULT_BUILD first so that every house
# (both styles) is scaled once. Details (sills, frames, railings) stay one block: gotic_build.building at bpm 2.
# lamp_every stays in blocks: Minecraft light falls by one level per block whatever the scale.
LENGTHS = {"layout": ("core", "forum", "depth", "frontage"),
           "streets": ("lane_w", "main_w", "grid_w", "gate_w", "ring_w", "link_w", "wall_t", "tower_w", "tower_out",
                       "tower_every", "insula"),
           "build": ("wall_h", "tower_h", "ground_floor", "storey", "bay", "street_clear", "roof_steps"),
           "aqueduct": ("source_distance", "arch_spacing", "max_height")}
AREAS = {"layout": ("block_t", "square_area", "square_quantiles")}


def times(v, k):
    """v (a number or a list of numbers) times k; integers stay integers."""
    if isinstance(v, (list, tuple)):
        return [times(a, k) for a in v]
    return v * k if isinstance(v, int) else round(v * k, 3)


def per_metre(C, bpm):
    """Scale the loaded real-scale pack C to bpm blocks per metre, in place (bpm 1: nothing changes)."""
    if bpm == 1:
        return C
    from aqueduct import DEFAULTS as AQ
    from style import DEFAULT_BUILD
    C["build"] = {**{k: DEFAULT_BUILD[k] for k in LENGTHS["build"]}, **(C.get("build") or {})}
    if C.get("aqueduct") is not None:
        C["aqueduct"] = {**{k: AQ[k] for k in LENGTHS["aqueduct"]}, **C["aqueduct"]}
    secs = [(C.get(s), s) for s in LENGTHS] + [((sty or {}).get("build"), "build")
                                               for n, sty in (C.get("styles") or {}).items() if not n.startswith("_")]
    for d, sec in secs:
        if not isinstance(d, dict):
            continue
        for k in LENGTHS[sec]:
            if d.get(k) is not None:
                d[k] = times(d[k], bpm)
        for k in AREAS.get(sec, ()):
            if d.get(k) is not None:
                d[k] = times(d[k], bpm * bpm)
    C["build"]["bpm"] = bpm
    C["streets"] = {**(C.get("streets") or {}), "bpm": bpm}       # MSCAI-32: city.plan's cell constants
    if C.get("aqueduct") is not None:
        C["aqueduct"]["bpm"] = bpm                                  # MSCAI-32: aqueduct.py's cell constants
    return C


def load(city, for_tuning=False, scale="compact", bpm=None):
    """The city's pack as a dict; raises for a held-out city when the caller tunes or evolves settings.
    bpm (MSCAI-31): blocks per metre, real scale only (the pack's real_scale "bpm", 1 by default)."""
    C = json.loads((ROOT / city / "city.json").read_text(encoding="utf-8"))
    if for_tuning and C.get("held_out"):
        raise PermissionError(f"{city} is the held-out test city: its pack is not used for tuning")
    if scale not in SCALES:
        raise ValueError(f"scale {scale!r}: one of {SCALES}")
    over = C.pop("real_scale", None)
    if scale == "real":
        for k, v in over.items():
            if not k.startswith("_") and k != "bpm":     # "_source": notes; "bpm": below
                C[k] = {**(C.get(k) or {}), **v}
    C["scale"] = scale
    if scale == "real":
        bpm = bpm or (over or {}).get("bpm", 1)
        per_metre(C, bpm)
    elif bpm not in (1, None):
        raise ValueError("bpm > 1 needs scale='real'")
    folder = photo_root() / C["photos"]
    C["photo_dir"] = folder
    C["photos"] = lambda asset_id: photos(folder, asset_id)
    return C


def profile(city, for_tuning=False, scale="compact", bpm=None):
    """A profile for city.plan (a SimpleNamespace, as city.profile returns), from the pack's layout."""
    C = load(city, for_tuning, scale, bpm)
    if not isinstance(C.get("layout"), dict):
        raise ValueError(f"{city}: layout is {C.get('layout')!r}; measure it with city_stats.py first")
    p = dict(C["layout"], name=C["name"], title=C["title"], roman=C["roman"])
    p["floors"] = {int(k): v for k, v in p["floors"].items()}
    return SimpleNamespace(**p)
