"""Element judges (architecture.md section 12). Each returns {"score": 0-10 or None, "reason": str}.

Program judges for houses, computed from the block model of one house built alone (elements.build_house):
  DoorJudge         door at street level and on a 2-wide walkable area (gotic_build.check, door_reach)
  VarietyJudge      share of distinct window/balcony patterns across the upper floors
  ProportionJudge   floors and height-to-frontage against the city's real floor distribution
  LightJudge        a lamp within n cells of the door
  LikenessJudge     stub: renders + the asset's photos -> a vision judge, if one is injected
A judge that cannot score returns None; the panel mean leaves it out.
"""

import math
from typing import Protocol

from gotic_build import door_reach
from gotic_furniture import walkable

from judging.elements import GF, STOREY

LIGHTS = {"torch", "lantern", "glowstone", "sea_lantern"}


class Judge(Protocol):
    name: str

    def score(self, element) -> dict: ...


def result(score, reason):
    return {"score": None if score is None else round(min(max(float(score), 0.0), 10.0), 2), "reason": reason}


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


def storey_pattern(m, fronts, y):
    """Blocks of one upper storey along the street façade: the wall cell, the cell behind (window reveal)
    and the cell in front (balcony, sill, shutters), from the floor line to the next."""
    out = []
    for (x, z), d in fronts:
        for a, b in ((x, z), (x - d[0], z - d[1]), (x + d[0], z + d[1])):
            out.append(tuple(m.blocks.get((a, yy, b), ("air", 0))[0] for yy in range(y, y + STOREY)))
    return tuple(out)


class VarietyJudge:
    name = "variety"

    def score(self, e):
        upper = e.floors[1:]
        if not upper or not e.fronts:
            return result(0, "no upper floors on a street")
        n = len({storey_pattern(e.m, e.fronts, y) for y in upper})
        return result(10 * n / len(upper), f"{n} distinct window/balcony patterns over {len(upper)} upper floors")


class ProportionJudge:
    name = "proportion"

    def score(self, e):
        fl = e.profile.floors
        F = len(e.floors)
        p = fl.get(F, 0.0) / max(fl.values())
        frontage = len({c for c, _ in e.fronts}) or 1
        ref_f = sorted(fl, key=fl.get)[-1]                  # the city's commonest number of floors
        ratio = (GF + STOREY * (F - 1)) / frontage
        ref = (GF + STOREY * (ref_f - 1)) / (sum(e.profile.frontage) / 2)
        fit = min(ratio / ref, ref / ratio)
        return result(5 * p + 5 * fit, f"{F} floors ({fl.get(F, 0.0):.0%} of real buildings); height/frontage "
                      f"{ratio:.1f} against {ref:.1f} for a typical {ref_f}-floor house")


class LightJudge:
    name = "light"

    def __init__(self, n=8):
        self.n = n

    def score(self, e):
        doors = [d for d in e.m.log["doors"] if d[0] == e.pid]
        if not doors:
            return result(0, "no door")
        _, x, z, d, _, _ = doors[0]
        fx, fz = x + d[0], z + d[1]
        lamps = [(a, b) for (a, _, b), (name, _) in e.m.blocks.items() if name in LIGHTS]
        if not lamps:
            return result(0, "no lamp")
        dist = min(max(abs(a - fx), abs(b - fz)) for a, b in lamps)
        return result(10 if dist <= self.n else 10 * self.n / dist, f"nearest lamp {dist} cells from the door")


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
    return [DoorJudge(), VarietyJudge(), ProportionJudge(), LightJudge(), LikenessJudge(vision)]


def mean_score(results):
    s = [r["score"] for r in results.values() if r["score"] is not None]
    return round(sum(s) / len(s), 3) if s else math.nan
