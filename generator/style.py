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
    return s
