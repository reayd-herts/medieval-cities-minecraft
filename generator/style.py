"""Building and terrain settings for gotic_build.build (MSCAI-21, MSCAI-22).

    from style import build_settings
    s = build_settings(profile)      # DEFAULT_BUILD with the profile's optional "build" section over it

The defaults reproduce the build as it was when these were constants (tests/test_build_settings.py
checks the block model's hash). Each setting names the judge it mainly affects; together with the
layout settings in the profile they are the genome (docs/architecture.md, section 11).
"""

DEFAULT_BUILD = {
    # houses
    "ground_floor": 5,            # ground-floor height in blocks (D37). Aesthetics
    "storey": 4,                  # upper-floor height. Aesthetics
    "bay": 3,                     # one window every this many blocks along a street front. Aesthetics, Likeness
    "balcony_chance": 0.8,        # share of houses with any balconies. Likeness, Aesthetics
    "balcony_share": (0.3, 0.9),  # range of a house's share of upper windows with a balcony. Likeness, Aesthetics
    "long_balcony": 0.4,          # share of houses with one long first-floor balcony. Likeness, Aesthetics
    "shop": 0.7,                  # share of houses with shop windows (else barred windows). Narrative, Likeness
    "shutters": 0.6,              # share of houses with shutters. Likeness, Aesthetics
    "roof_steps": 2,              # pitched roofs rise at most this many steps from the eaves. Aesthetics
    # Roman wall and streets
    "wall_h": 10,                 # Roman wall height. Narrative, Likeness
    "tower_h": 14,                # Roman tower height. Narrative, Likeness
    "tower_round": False,         # Roman towers D-shaped (outer corners cut) instead of square. Likeness
    "gate_towers": False,         # a tower each side of every Roman gate. Narrative, Likeness
    "wall_walk": False,           # merlons on the outer edge only, a walk behind them. Likeness, Aesthetics
    "lamp_every": 8,              # one wall torch every this many cells of street front. Functionality
    "street_smooth": 2,           # radius of the median filter on street heights (2 = 5 x 5; 0 = none). Adaptability
    "street_step": 1,             # largest height step between neighbouring street cells. Functionality, Adaptability
    "street_clear": 4,            # air kept above the paving. Functionality
    # real scale (MSCAI-28; the pack's real_scale "build"); the defaults give the build as before
    "wall_style": "block",        # "real": walk, parapets, tower rooms and gate stairs (real_scale.roman_wall). Likeness
    "flat_squares": False,        # each square paved at one height, steps where it meets higher street. Likeness
    "bridge_style": "flat",       # "arch": straight stone arch bridges with parapets (real_scale.bridges). Likeness
    # two design sets (MSCAI-29: the pack's "styles", old_town inside the Roman wall, later_town outside); the
    # defaults give the house as before, and draw nothing from the build's random stream
    "floors_range": None,         # (lo, hi): the planned floors clipped to this range (old town 3-4). Likeness
    "materials": None,            # [[name, data], ...]: wall blocks (the style's photo palette), one per house. Likeness
    "trim": None,                 # [name, data, cornice stairs, slab data]: trim over the drawn TRIMS entry. Likeness
    "pitched": None,              # share of pitched roofs over the plan's choice (None: the plan's). Likeness
    "door_arch": "none",          # "round" / "pointed": a 3-wide arched doorway of stairs and a keystone. Likeness
    "window": "tall",             # "small": upper windows 1.5 m (glass over a sill) instead of French windows. Likeness
    "frames": False,              # sill (bottom slab) and lintel (top slab) inside each window reveal. Likeness, Aesthetics
    "string_course": False,       # a stone slab band along the street front at every upper floor line. Likeness
    "roof_edge": "cornice",       # "eaves" (slab), "plain" (none) or "varied" (one of the three per house). Likeness
    "window_skip": 0.0,           # share of upper window positions left as wall (irregular façades). Likeness
    "bpm": 1,                     # MSCAI-31: blocks per metre (citypack scales the sizes); 2: half-metre house detail
    # MSCAI-32 (bpm > 1 only, so the 1 block = 1 m builds keep their blocks): [[name, data, weight], ...] or None
    "wall_mix": None,             # wall blocks drawn per stone (ashlar courses, house_detail.ashlar) in place of one. Likeness
    "paving_mix": None,           # paving of the streets and squares inside the Roman wall, per stone. Likeness
    # MSCAI-33 (bpm > 1 only): share of the Roman town's blocks (insulae) built as Roman houses (roman.py: domus with
    # an atrium, insulae with tabernae); the rest keep the old-town medieval houses. Likeness, Narrative
    "roman_share": 0.0,
    # houses on slopes (MSCAI-22)
    "plot_levels": 1,             # 1 = level the plot to one height; 2-3 = terraces along the slope. Adaptability
    "foundation": "cut_fill",     # "cut_fill" = dirt fill under the floor; "plinth" = stone walls, no fill. Adaptability
    "street_stairs": False,       # stone-brick stairs where neighbouring street cells differ by 1. Adaptability, Aesthetics
}


def build_settings(profile=None):
    """DEFAULT_BUILD with the "build" section of a profile (dict or namespace) over it; unknown keys are an
    error, so a misspelt setting does not silently do nothing."""
    over = (profile.get("build") if isinstance(profile, dict) else getattr(profile, "build", None)) or {}
    bad = sorted(set(over) - set(DEFAULT_BUILD))
    if bad:
        raise KeyError(f"unknown build settings: {bad}")
    s = {**DEFAULT_BUILD, **over}
    assert s["plot_levels"] in (1, 2, 3) and s["foundation"] in ("cut_fill", "plinth"), s
    assert s["wall_style"] in ("block", "real") and s["bridge_style"] in ("flat", "arch"), s
    assert s["door_arch"] in ("none", "round", "pointed") and s["window"] in ("tall", "small"), s
    assert s["roof_edge"] in ("cornice", "eaves", "plain", "varied"), s
    return s


STYLES = ("old_town", "later_town")

# MSCAI-33: the town inside the Roman wall at bpm > 1, for every pack (the generic Roman set, not tuned on any city):
# half its blocks Roman houses, the medieval houses 2-3 storeys (drawn per house) with few windows, balconies and
# shops, sandstone frames in place of grey stone-brick ones, no string courses, calm coursed sandstone
# (house_detail.course_stone: one tone per house, a second tone by 1 m course). A style's "build_bpm2" goes over it.
OLD_TOWN_BPM2 = {"roman_share": 0.5, "floors_range": [2, 3], "balcony_chance": 0.05, "long_balcony": 0.0,
                 "shop": 0.1, "pitched": 0.6, "door_arch": "round", "window": "small", "frames": True,
                 "string_course": False, "window_skip": 0.3, "trim": ["sandstone", 2, "sandstone_stairs", 9],
                 "wall_mix": [["sandstone", 2, 45], ["sandstone", 0, 35], ["stained_hardened_clay", 0, 20]]}


def palette_blocks(sty, min_share=0.1, max_dist=20.0):
    """The wall blocks of a style's photo palette (block_colours.py): clusters of at least min_share of the façade
    pixels whose nearest block is within max_dist in Lab (the sky that slips through the mask is left out)."""
    out = []
    for c in ((sty.get("palette") or {}).get("colours") or []):
        if c["share"] >= min_share and c["lab_distance"] <= max_dist and c["block"] not in out:
            out.append(c["block"])
    return out


def style_builds(C):
    """MSCAI-29: {style: build settings} for a loaded pack (citypack.load): the pack's build, then the style's
    "build", then its palette as the wall "materials" (unless the style names its own). {} without "styles"."""
    out = {}
    for name in STYLES:
        sty = (C.get("styles") or {}).get(name)
        if not isinstance(sty, dict):
            continue
        b = {**(C.get("build") or {}), **(sty.get("build") or {})}
        if name == "old_town" and b.get("bpm", 1) > 1:          # MSCAI-33: the old town at bpm > 1
            b.update({**OLD_TOWN_BPM2, **(sty.get("build_bpm2") or {})})
        if "materials" not in b and palette_blocks(sty):
            b["materials"] = palette_blocks(sty)
        out[name] = build_settings({"build": b})
    return out
