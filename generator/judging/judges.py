"""Element judges (architecture.md section 12). Each returns {"score": 0-10 or None, "reason": str}.

Program judges for houses, measured on the block model of one house built alone (elements.build_house) and
compared with the city's real data: the profile's floor shares and the pack's "house_targets" (e.targets).
Every score is a smooth function of the distance from a target, not a threshold, so a better house scores
higher (MSCAI-23):
  DoorJudge         door at street level and on a 2-wide walkable area (gotic_build.check, door_reach)
  ProportionJudge   floors against the real floor shares; ground-floor and storey heights; height/frontage
  RhythmJudge       window spacing against the target bay; distinct storey patterns against a target variety
  FeaturesJudge     measured balcony share, shop front, shutters and long balcony against the target shares
  LightJudge        light level on the street in front of the façade from the house's own torches
  WalkJudge         street cells within 2 of the façade still walkable
  EarthJudge        earth cut and filled on the plot, per plot cell
  LikenessJudge     stub: renders + the asset's photos -> a vision judge, if one is injected
A judge that cannot score returns None; the panel leaves it out. The panel score (mean_score) is the mean of
the quality judges times score/10 of each gate judge (door, walk, earth).
"""

import math
from typing import Protocol

import numpy as np

from gotic_build import bays, door_reach, runs
from gotic_furniture import walkable

LIGHTS = {"torch", "lantern", "glowstone", "sea_lantern"}
WINDOW = {"glass_pane", "dark_oak_door", "iron_bars"}


class Judge(Protocol):
    name: str

    def score(self, element) -> dict: ...


def result(score, reason):
    return {"score": None if score is None else round(min(max(float(score), 0.0), 10.0), 2), "reason": reason}


def near(x, t, width):
    """1 at the target, falling smoothly (Gaussian) with the distance in units of `width`."""
    return math.exp(-0.5 * ((x - t) / width) ** 2)


def binary(present, share):
    """How likely a yes/no feature is in the real city, scaled so the commoner answer scores 1."""
    return (share if present else 1 - share) / max(share, 1 - share)


def block(m, x, y, z):
    return m.blocks.get((x, y, z), ("air", 0))[0]


def per_m(e):
    """MSCAI-31: blocks per metre of the element (1 unless built with bpm > 1); the judges' targets are in metres,
    so lengths measured in blocks are divided by it, areas by its square."""
    return getattr(e, "bpm", None) or getattr(e, "settings", {}).get("bpm", 1)


def offset(e, x, z):
    """Terrace offset of a plot cell (0 unless plot_levels > 1): building() levels each cell to its band."""
    return int(e.m.surf[x, z]) - e.base


def facade(e):
    """Measure the street façade: for each upper floor, per street-front cell, (window, balcony, shutter);
    and the number of ground-floor shop windows. Cached on the element."""
    if hasattr(e, "_facade"):
        return e._facade
    m = e.m
    own = set(map(tuple, e.cells.tolist()))
    inner = {c for c in own if all((c[0] + a, c[1] + b) in own for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))}

    def opening(x, z, d):
        """The wall cell, and the cell behind it if that is inside the house (a window reveal); behind a
        corner cell is another façade, whose own windows must not count."""
        back = (x - d[0], z - d[1])
        return [(x, z), back] if back in inner else [(x, z)]
    k = per_m(e)
    floors = []
    for y0 in e.floors[1:]:
        row = []
        for (x, z), d in e.fronts:
            y = y0 + offset(e, x, z)
            ox, oz = x + d[0], z + d[1]
            win = any(block(m, a, yy, b) in WINDOW for a, b in opening(x, z, d) for yy in range(y + 1, y + 1 + 3 * k))
            # at bpm > 1 the railing may stand on the balcony's outer edge, up to bpm cells out
            bal = block(m, ox, y, oz) == "stone_slab" and any(
                block(m, x + d[0] * i, y + 1, z + d[1] * i) == "iron_bars" for i in range(1, k + 1))
            shut = any(block(m, ox, yy, oz) == "trapdoor" for yy in range(y + 2, y + 2 + k))
            row.append((win, bal, shut))
        floors.append(row)
    shops = 0
    door = {(x, z) for p, x, z, *_ in m.log["doors"] if p == e.pid}
    for (x, z), d in e.fronts:
        y = e.base + offset(e, x, z) + 1
        if (x, z) not in door and any(block(m, a, yy, b) == "glass_pane" for a, b in opening(x, z, d)
                                      for yy in range(y, y + k)):         # bpm > 1: above a stall riser
            shops += 1
    e._facade = floors, shops
    return e._facade


class DoorJudge:
    name = "door"

    def score(self, e):
        doors = [d for d in e.m.log["doors"] if d[0] == e.pid]
        if not doors:
            return result(0, "no door")
        _, x, z, d, y, s = doors[0]
        level = abs((y - 1) - s) <= 1
        walk = walkable(e.m, (e.st.street | e.st.square) & e.area, e.hs)
        reached, total, _ = door_reach(e.m, e.st, e.hs, walk)
        reach = total > 0 and reached == total
        return result(5 * level + 5 * reach, f"door {'at' if level else 'off'} street level ({y - 1 - s:+d}); "
                      f"{'on' if reach else 'not on'} a 2-wide walkable street")


class ProportionJudge:
    name = "proportion"

    def score(self, e):
        t, fl = e.targets, e.profile.floors
        F = len(e.floors)
        p = fl.get(F, 0.0) / max(fl.values())
        k = per_m(e)                                         # MSCAI-31: heights and frontage in metres
        frontage = len({c for c, _ in e.fronts}) / k or 1
        gf, storey = e.gf / k, e.storey / k
        ref_f = max(fl, key=fl.get)                          # the city's commonest number of floors
        ratio = (gf + storey * (F - 1)) / frontage
        ref = (t["ground_floor"] + t["storey"] * (ref_f - 1)) / (sum(e.profile.frontage) / 2 / k)
        parts = [p, near(gf, t["ground_floor"], 1.0), near(storey, t["storey"], 0.75) if F > 1 else 0.0,
                 near(math.log(ratio / ref), 0, 0.3)]
        return result(10 * sum(parts) / 4,
                      f"{F} floors ({fl.get(F, 0.0):.0%} of real buildings); ground floor {gf:g} (target "
                      f"{t['ground_floor']:g}), storey {storey:g} (target {t['storey']:g}); height/frontage "
                      f"{ratio:.1f} against {ref:.1f} for a typical {ref_f}-floor house")


def front_runs(e):
    """[(d, run)]: the straight runs of street front, as gotic_build.runs splits them."""
    by = {}
    for c, d in e.fronts:
        by.setdefault(d, []).append(c)
    return [(d, run) for d, cs in by.items() for run in runs(cs, d)]


def window_spacing(e, floors):
    """Mean distance between neighbouring windows along each straight run of street front, over the upper
    floors; a run with one window counts its length."""
    col = {fd: i for i, fd in enumerate(e.fronts)}
    gaps = []
    for row in floors:
        for d, run in front_runs(e):
            at = [i for i, c in enumerate(run) if row[col[(c, d)]][0]]
            if per_m(e) > 1:          # MSCAI-31: a window is several cells wide; one position per opening
                at = [(a + b) / 2 for a, b in openings(at)]
            gaps += [b - a for a, b in zip(at, at[1:])] or ([len(run)] if at else [])
    return sum(gaps) / len(gaps)


def openings(at):
    """[(first, last)] of each group of consecutive indices in the sorted list `at`."""
    out = []
    for i in at:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return out


def long_balcony(e, floors):
    """True / False if a straight run of 4 or more cells has a balcony along 80% of it on the first upper
    floor; None if no run is long enough to tell a long balcony from short ones."""
    col = {fd: i for i, fd in enumerate(e.fronts)}
    long_runs = [(d, run) for d, run in front_runs(e) if len(run) >= 4]
    if not long_runs:
        return None
    return any(sum(floors[0][col[(c, d)]][1] for c in run) >= 0.8 * len(run) for d, run in long_runs)


class RhythmJudge:
    """Regular window spacing near the target bay, and some but not total variety between the upper floors'
    window and balcony layouts (real façades repeat the middle floors and vary the first and the top)."""

    name = "rhythm"

    def score(self, e):
        t = e.targets
        floors, _ = facade(e)
        if not floors or not e.fronts:
            return result(0, "no upper floors on a street")
        if not any(w for row in floors for w, _, _ in row):
            return result(0, "no upper windows on the street front")
        spacing = window_spacing(e, floors) / per_m(e)          # metres
        n = len({tuple((w, b) for w, b, _ in row) for row in floors})      # window and balcony layouts
        v = n / len(floors)
        s1 = near(math.log(spacing / t["bay"]), 0, 0.25)
        s2 = near(v, t["distinct_floors"], 0.25)
        return result(5 * s1 + 5 * s2, f"one window every {spacing:.1f} cells of front (target {t['bay']:g}); "
                      f"{n} distinct window/balcony layouts over {len(floors)} upper floors "
                      f"(target share {t['distinct_floors']:.0%})")


class FeaturesJudge:
    name = "features"

    def score(self, e):
        t = e.targets
        floors, shops = facade(e)
        wins = [(b, s) for row in floors for w, b, s in row if w]
        if not wins:
            return result(0, "no upper windows on the street front")
        share = sum(b for b, _ in wins) / len(wins)
        shutters = any(s for row in floors for _, _, s in row)
        long1 = long_balcony(e, floors)
        parts = [(2, near(share, t["balcony_share"], 0.2)), (1, binary(shops > 0, t["shop_share"])),
                 (1, binary(shutters, t["shutter_share"]))]
        if long1 is not None:                     # weights renormalised when no run is long enough to tell
            parts.append((1, binary(long1, t["long_balcony_share"])))
        score = 10 * sum(w * p for w, p in parts) / sum(w for w, _ in parts)
        yn = {True: "yes", False: "no", None: "cannot tell (no run of 4)"}
        return result(score, f"balconies on {share:.0%} of upper windows (target {t['balcony_share']:.0%}); "
                      f"shop front {yn[shops > 0]}, shutters {yn[shutters]}, long balcony {yn[long1]} (real shares "
                      f"{t['shop_share']:.0%}, {t['shutter_share']:.0%}, {t['long_balcony_share']:.0%})")


def torch_spots(e):
    """Where building() means to put the house's street torches: in front of cell i of each street run with
    i % lamp_every == lamp_every // 2 and i not a bay, one below the first floor line."""
    le, out = e.settings["lamp_every"], []
    for d, run in front_runs(e):
        pos = set(bays(len(run), e.settings["bay"]))
        out += [(x + d[0], e.base + offset(e, x, z) + e.gf - 1, z + d[1])
                for i, (x, z) in enumerate(run) if i % le == le // 2 and i not in pos]
    return out


class LightJudge:
    """Light level on each street cell in front of the façade (Minecraft: a torch gives 14, one less per
    block of Manhattan distance), averaged after capping at the target level; torches closer together than
    `lamp_spacing_min` cells of front lower the score. Counts only the torches actually in the block model:
    in gotic_build a long-balcony bracket can replace a street torch (architecture.md section 12), and the
    reason reports how many were lost that way."""

    name = "light"

    def score(self, e):
        t = e.targets
        lamps = [(a, y, b) for (a, y, b), (nm, _) in e.m.blocks.items() if nm in LIGHTS]
        lost = sum(block(e.m, *s) != "torch" for s in torch_spots(e))
        street = sorted({(x + d[0], z + d[1]) for (x, z), d in e.fronts})
        note = f"; {lost} torch{'es' if lost != 1 else ''} replaced by balcony brackets" if lost else ""
        if not lamps or not street:
            return result(0, "no lamp" + note)
        lvl = [max(14 - min(abs(a - x) + abs(b - z) + abs(y - int(e.hs[x, z]) - 1) for a, y, b in lamps), 0)
               for x, z in street]
        cover = sum(min(v, t["lit_level"]) for v in lvl) / (t["lit_level"] * len(street))
        dense = min(1.0, len(street) / len(lamps) / t["lamp_spacing_min"])     # blocks: light falls per block
        return result(10 * cover * dense, f"{len(lamps)} torch{'es' if len(lamps) != 1 else ''} on "
                      f"{len(street)} street cells; mean light {sum(lvl) / len(lvl):.1f} "
                      f"(target {t['lit_level']}){note}")


class WalkJudge:
    name = "walk"

    def score(self, e):
        net = e.st.street | e.st.square
        W, D = net.shape
        cells = {(x + d[0] * k, z + d[1] * k) for (x, z), d in e.fronts for k in range(1, 2 * per_m(e) + 1)}
        cells = [(a, b) for a, b in cells if 0 <= a < W and 0 <= b < D and net[a, b]]
        if not cells:
            return result(None, "no street in front")
        walk = walkable(e.m, net & e.area, e.hs)
        ok = sum(bool(walk[c]) for c in cells)
        return result(10 * ok / len(cells), f"{ok} of {len(cells)} street cells within 2 of the façade walkable")


class EarthJudge:
    name = "earth"

    def score(self, e):
        h = e.m.L["h"]
        cells = set(map(tuple, e.cells.tolist()))
        cut = sum(max(int(h[x, z]) - int(e.m.surf[x, z]), 0) for x, z in cells)
        fill = sum(1 for (x, _, z), nd in e.m.blocks.items() if nd[0] == "dirt" and (x, z) in cells)
        per = (cut + fill) / len(cells) / per_m(e)        # metres of earth moved per column
        return result(10 / (1 + per), f"{cut} blocks cut, {fill} filled on {len(cells)} plot cells "
                      f"({per:.2f} per cell)")


class LikenessJudge:
    """Stub until a vision-language model is chosen. `vision(renders, photos) -> {"score", "reason"}`;
    no network call is made here."""

    name = "likeness"

    def __init__(self, vision=None):
        self.vision = vision

    def score(self, e):
        if self.vision is None:
            return result(None, "vision judge not configured")
        r = self.vision(e.renders, [p["path"] if isinstance(p, dict) else p for p in e.photos])
        return result(r["score"], r["reason"])


def panel(vision=None):
    return [DoorJudge(), ProportionJudge(), RhythmJudge(), FeaturesJudge(), LightJudge(), WalkJudge(),
            EarthJudge(), LikenessJudge(vision)]


GATES = ("door", "walk", "earth")     # constraints: they scale the panel score, they are not averaged into it


def mean_score(results, weights=None):
    """Mean of the quality judges that scored, times score/10 of each gate judge (door, walk, earth).
    Gates are near 10 for any sensible house, so averaging them in would let a degenerate house (no
    windows, one floor) keep a fair score; as factors they only punish a house that breaks them.
    weights: {quality judge: weight} (the pack's "judge_weights", fitted to a person's ratings by
    judging/human.py); a weighted mean of the quality judges that scored. None: the plain mean."""
    s = [r["score"] for k, r in results.items() if r["score"] is not None and k not in GATES]
    if not s:
        return math.nan
    gate = math.prod(results[k]["score"] / 10 for k in GATES if k in results and results[k]["score"] is not None)
    if weights is None:
        return round(gate * sum(s) / len(s), 3)
    w = {k: weights.get(k, 0.0) for k, r in results.items() if r["score"] is not None and k not in GATES}
    tot = sum(w.values())
    if tot <= 0:
        return math.nan
    return round(gate * sum(w[k] * results[k]["score"] for k in w) / tot, 3)


# ---------------------------------------------------------------- panel v2 (MSCAI-29)
# New judges after the person's first ratings ("windows and balconies too simple, colours too saturated, scale off"):
#   ColourJudge    Lab distance of the façade's block colours (texture averages, area-weighted) from the style's
#                  photo palette (targets "palette_lab", block_colours.py)
#   DetailJudge    share of façade cells with a partial block (frames, sills, cornices, string courses, railings)
#                  against the style's target share
#   OldTownJudge   old_town houses only: storeys, balcony share, an arched doorway and small windows against the
#                  old-town targets (None for other styles)
# panel("v2") = the default panel plus these three; the default panel is unchanged.

PARTIAL = ("_slab", "_stairs", "_wall", "_fence", "trapdoor", "iron_bars")
SEE_THROUGH = {"air", "glass_pane", "iron_bars", "dark_oak_door", "torch", "trapdoor", "stained_glass_pane"}
AREA = {"slab": 0.5, "stairs": 0.75}


def partial(name):
    return name.endswith(PARTIAL[:4]) and not name.startswith("double_") or name in PARTIAL[4:]


def facade_cells(e):
    """(x, y, z, d) for every cell of the street façade plane, from the ground floor to the roof line."""
    top = e.floors[-1] + e.storey if len(e.floors) > 1 else e.base + e.gf
    return [(x, y + offset(e, x, z), z, d) for (x, z), d in e.fronts for y in range(e.base + 1, top + 1)]


class ColourJudge:
    name = "colour"

    def score(self, e):
        from block_colours import lab_of
        pal = e.targets.get("palette_lab")
        if not pal:
            return result(None, "no photo palette for this style")
        P = np.array(pal, dtype=float)
        tot = dist = 0.0
        for x, y, z, d in facade_cells(e):
            nm, data = e.m.blocks.get((x, y, z), ("air", 0))
            if nm == "air":                                    # a reveal: the block set back behind it
                nm, data = e.m.blocks.get((x - d[0], y, z - d[1]), ("air", 0))
            if nm in SEE_THROUGH:
                continue
            lab = lab_of(nm, data)
            if lab is None:
                continue
            w = AREA["slab"] if nm.endswith("_slab") and not nm.startswith("double_") else \
                AREA["stairs"] if nm.endswith("_stairs") else 1.0
            tot += w
            dist += w * float(np.sqrt(((P - lab) ** 2).sum(1)).min())
        if not tot:
            return result(None, "no façade blocks")
        mean = dist / tot
        return result(10 * near(mean, 0, 15), f"façade colours {mean:.1f} Lab units from the nearest photo colour "
                      f"(area-weighted over {tot:.0f} cells)")


class DetailJudge:
    name = "detail"

    def score(self, e):
        cells = facade_cells(e)
        if not cells:
            return result(None, "no street façade")
        n = 0
        for x, y, z, d in cells:
            here = e.m.blocks.get((x, y, z), ("air", 0))[0]
            out = e.m.blocks.get((x + d[0], y, z + d[1]), ("air", 0))[0]
            n += (partial(here) and here != "iron_bars") or partial(out)   # bars in a window are not detail
        share = n / len(cells)
        # MSCAI-32: the target is set at 1 block = 1 m. Detail is lines one block thick (sills, lintels, string
        # courses), so at bpm blocks per metre a line has bpm times the cells of one along a façade bpm squared times
        # the cells: the share, and its tolerance, divide by bpm (35% at 1 block = 1 m is 17.5% at 2)
        k = per_m(e)
        t = e.targets.get("detail_share", 0.35) / k
        return result(10 * near(share, t, 0.12 / k), f"{share:.0%} of façade cells with a partial block (frames, sills, "
                      f"cornices, string courses, railings; target {t:.0%})")


class OldTownJudge:
    name = "old_town"

    def score(self, e):
        if e.style != "old_town":
            return result(None, "not an old-town house")
        t = e.targets
        lo, hi = t.get("floors", (3, 4))
        F = len(e.floors)
        parts = [near(max(lo - F, F - hi, 0), 0, 1.0)]
        floors, _ = facade(e)
        wins = [b for row in floors for w, b, _ in row if w]
        share = sum(wins) / len(wins) if wins else 0.0
        parts.append(near(share, t.get("balcony_share", 0.1), 0.15))
        arch = any(a[0] == e.pid for a in e.m.log.get("arches", []))
        parts.append(binary(arch, t.get("arch_share", 0.8)))
        # small windows: the bottom row of the opening (y + 1) is wall, not glass or a railing
        small = [all(block(e.m, a, y0 + offset(e, x, z) + 1, b) not in WINDOW for a, b in ((x, z), (x - d[0], z - d[1])))
                 for y0, row in zip(e.floors[1:], floors) for ((x, z), d), (w, bal, _) in zip(e.fronts, row)
                 if w and not bal]
        want = t.get("window") == "small"
        if small:
            parts.append(near(sum(small) / len(small), 1.0 if want else 0.0, 0.3))
        return result(10 * sum(parts) / len(parts),
                      f"{F} floors (target {lo}-{hi}); balconies on {share:.0%} of upper windows (target "
                      f"{t.get('balcony_share', 0.1):.0%}); arched doorway {'yes' if arch else 'no'}; "
                      f"small windows {sum(small)}/{len(small)}")


def panel_v2(vision=None):
    return panel(vision) + [ColourJudge(), DetailJudge(), OldTownJudge()]


PANELS = {"default": panel, "v2": panel_v2}


def get_panel(name="default", vision=None):
    """A judging panel by name: "default" (unchanged since MSCAI-23) or "v2" (MSCAI-29)."""
    return PANELS[name](vision)


# ---------------------------------------------------------------- element judges (MSCAI-29)
# Each scores one element from its measures (real_scale.py, the aqueduct's build log), 0-10, smooth in the
# distance from a target, for the element reports and future element loops.

class SquareJudge:
    """Flat (one paving height), rectangular, area within the city's measured square quantiles.
    e: area (cells = m2), rect (area / bounding rectangle), flat (height range of the paving), quantiles."""

    name = "square"

    def score(self, e):
        q = e.quantiles
        lo, hi = q[0], q[-1]
        area = e.area / per_m(e) ** 2                       # m2
        out = 0.0 if lo <= area <= hi else math.log(lo / area if area < lo else area / hi)
        parts = [near(e.flat, 0, 1.0), near(e.rect, 1.0, 0.1), near(out, 0, 0.5)]
        return result(10 * sum(parts) / 3, f"{area:g} m2 (measured {lo:g}-{hi:g}); rectangularity {e.rect:.2f}; "
                      f"paving height range {e.flat:g}")


class BridgeJudge:
    """Straight (fills its bounding rectangle, no wider than a street), arched (one arch per arch_span metres of
    span), with parapets. e: fill, width, span, arches, parapet (bool), arch_span (default 12)."""

    name = "bridge"

    def score(self, e):
        k = per_m(e)
        need = max(1, e.span / k / getattr(e, "arch_span", 12))
        width = e.width / k
        parts = [near(min(e.fill, 1.0), 1.0, 0.25) * (1.0 if width <= 8 else near(width, 8, 2)),
                 min(1.0, e.arches / need), 1.0 if e.parapet else 0.0]
        return result(10 * sum(parts) / 3, f"fill {e.fill:.2f}, width {e.width}; {e.arches} arches for a span of "
                      f"{e.span} (want {need:.0f}); parapets {'yes' if e.parapet else 'no'}")


class WallJudge:
    """A continuous wall walk on all four sides, towers at the target spacing and height.
    e: walk_largest_share, walk_sides, tower_spacing, tower_h; targets tower_every, tower_h."""

    name = "wall"

    def score(self, e):
        k = per_m(e)
        parts = [e.walk_largest_share, e.walk_sides / 4,
                 near(math.log(max(e.tower_spacing / k, 1) / e.target_every), 0, 0.3), near(e.tower_h / k, e.target_h, 3)]
        return result(10 * sum(parts) / 4, f"walk {e.walk_largest_share:.0%} in one piece on {e.walk_sides} sides; "
                      f"towers every {e.tower_spacing:g} m (target {e.target_every:g}), {e.tower_h} high "
                      f"(target {e.target_h})")


class AqueductJudge:
    """Built, with an arcade high and long enough, and a visible source (reservoir or spring head).
    e: status, arcade_height_median, arcade_cells, length, source (bool); targets height, length."""

    name = "aqueduct"

    def score(self, e):
        if e.status != "ok":
            return result(0, f"aqueduct not built ({e.status})")
        k = per_m(e)
        parts = [min(1.0, e.arcade_height_median / k / e.target_height),
                 min(1.0, e.arcade_cells / k / max(1, e.target_arcade)),
                 min(1.0, e.length / k / e.target_length), 1.0 if e.source else 0.0]
        return result(10 * sum(parts) / 4, f"arcade {e.arcade_cells} cells, median height {e.arcade_height_median} "
                      f"(target {e.target_height}); length {e.length} (target {e.target_length}); source "
                      f"{'visible' if e.source else 'not visible'}")
