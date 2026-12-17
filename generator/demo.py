"""Unit 11 generator demo: a pygame "watch the algorithm work" window over the plans that
village.py and gotic.py already produce -- no new terrain or placement logic here, just a
thin visualisation layer (in the house style of Project_Ants/skirmish.py and Project_RobotVacuum/vacuum.py).

Four maps: the three village test maps (flat/steep/river, village.py, pick a placement
method) and the Gothic Quarter (gotic256, gotic.py, pick a seed). Both planners return a
finished plan in one call; this demo reveals that plan's buildings/plots one at a time in
the pygame loop rather than needing either planner to expose incremental state.

    ../../.venv/bin/python demo.py                                      # GUI
    ../../.venv/bin/python demo.py --map gotic256 --seed 1               # GUI, pick map/seed
    ../../.venv/bin/python demo.py --screenshot out.png --map gotic256 --seed 0 [--steps N]
    ../../.venv/bin/python demo.py --selftest

Keys (GUI): M cycle map   S cycle method (village) / seed (gotic256)   SPACE pause
            R restart the reveal   ESC quit
Changing map/method/seed restarts the reveal from scratch.
"""
import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if '--screenshot' in sys.argv:
    os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

import numpy as np

import gotic
import village
from layers import bfs, load

MAPS = ('flat', 'steep', 'river', 'gotic256')
METHODS = ('astar', 'euclid', 'greedy')
SEEDS = (0, 1, 2)
TARGET_PX = 720          # aim the longer map side at about this many screen pixels
HUD_LINES = 3
LINE_H = 20

WATER = (60, 110, 190)
LAND = (150, 168, 120)
ROAD = (235, 230, 210)
STREET = (238, 232, 212)
SQUARE = (222, 200, 135)
WALL = (80, 80, 80)
TOWER = (30, 30, 30)
COURTYARD = (118, 150, 100)
PENDING_PLOT = (205, 198, 178)   # plot cell not yet revealed

VILLAGE_COLOURS = {
    'church': (150, 60, 190), 'square': (210, 200, 110), 'well': (60, 200, 200),
    'field': (130, 180, 60), 'inn': (230, 140, 30), 'smithy': (40, 40, 40),
    'workshop': (140, 90, 50), 'house': (200, 50, 50), 'mill': (50, 80, 200),
    'barn': (120, 70, 20),
}


def footprint_slice(fp):
    x0, z0, sx, sz = fp
    return slice(x0, x0 + sx), slice(z0, z0 + sz)


STREET_BAND = 4   # cells of street network revealed per reveal step, by distance from the forum


def street_bands(st):
    """The street+square network (gotic.plan's roman_core/gate_lanes/subdivide/connect/
    squares stages, already finished by the time plots() runs) split into concentric
    rings by road-network distance from the forum, so the demo can grow it outward from
    the Roman core the way the real pipeline laid it out, instead of showing it complete
    from frame 0. Each ring is a reveal item: {'type': 'street_band', 'mask': ...}."""
    network = st.street | st.square
    forum_mask = np.zeros_like(network)
    forum_mask[st.forum] = True
    dist, _, _ = bfs(forum_mask, allowed=network)
    reach = network & np.isfinite(dist)
    if not reach.any():
        return []
    bands, seen = [], np.zeros_like(network)
    for edge in np.arange(STREET_BAND, dist[reach].max() + STREET_BAND, STREET_BAND):
        ring = reach & (dist < edge) & ~seen
        if ring.any():
            bands.append({'type': 'street_band', 'mask': ring})
        seen = reach & (dist < edge)
    rest = network & ~seen   # any network piece not reached from the forum (shouldn't
    if rest.any():           # happen per gotic.check(), but seeds other than 0 aren't
        bands.append({'type': 'street_band', 'mask': rest})   # checked -- reveal it anyway
    return bands


class Plan:
    """Loads one plan and holds everything the GUI needs to draw it and reveal it
    step by step: a static background array (terrain + roads/streets, which this demo
    does not animate -- see the ponytail note on build_background) and an ordered list
    of items (buildings or plots) to reveal one at a time, in the planner's own order."""

    def __init__(self, map_name, method, seed):
        self.map_name, self.method, self.seed = map_name, method, seed
        L = load(map_name)
        if map_name == 'gotic256':
            self.P = gotic.plan('gotic256', seed, L=L)
            self.summary = gotic.summary(self.P)
            st = self.P['state']
            plots = [p for p in st.placed if p['type'] == 'plot']
            self.items = street_bands(st) + plots
            assert len(plots) == self.summary['plots']
        else:
            self.P = village.plan(map_name, seed=0, method=method, L=L)
            self.summary = village.summary(self.P)
            self.items = list(self.P['state'].placed)
            assert sum(p['type'] not in ('square', 'well') for p in self.items) == self.summary['placed']
        self.L = L
        shape = L['h'].shape
        self.cell = max(1, TARGET_PX // max(shape))
        self.background = self.build_background()
        self._plot_colour = {p['id']: plot_colour(p['id']) for p in self.items if p['type'] == 'plot'}
        self._img, self._n_cached = None, 0   # frame() cache: gotic256 has ~400 reveal
        # items, and rebuilding the whole (256, 256, 3) array from scratch every tick
        # (every ~150 ms, measured) made the GUI noticeably sluggish during the reveal.

    def build_background(self):
        """RGB array (W, D, 3) for the parts this demo does not reveal step by step: water
        and land, plus whatever is finished before the animated stage of each pipeline.
        Gotic's street/square network grows ring by ring (see street_bands) alongside its
        plot-by-plot fill, so it is left out here and painted in by the 'street_band'
        reveal items instead; its wall/towers/courtyards (fixed before the network is even
        cut) stay static background.

        ponytail: village roads are shown complete from frame 0 rather than grown
        building-by-building, since village.py doesn't hand back per-building road
        snapshots and re-deriving them would mean instrumenting (or duplicating) its
        Dijkstra routing. Upgrade: capture State.add_road's road mask at each call if
        the true road-growth order is wanted.
        """
        st, L = self.P['state'], self.L
        img = np.empty(L['water'].shape + (3,), dtype=np.uint8)
        img[:] = LAND
        if self.map_name == 'gotic256':
            img[L['water']] = WATER
            img[st.courtyard] = COURTYARD
            img[st.plots > 0] = PENDING_PLOT
            img[st.wall] = WALL
            img[st.tower] = TOWER
        else:
            img[L['water']] = WATER
            img[st.road] = ROAD
        return img

    def frame(self, n_revealed):
        """Background plus the first n_revealed items stamped on top, in planner order.
        Caches the painted array and only stamps newly-revealed items since the last
        call; a restart/rewind (n_revealed < cached) rebuilds from the background."""
        if self._img is None or n_revealed < self._n_cached:
            self._img = self.background.copy()
            self._n_cached = 0
        img, st = self._img, self.P['state']
        for item in self.items[self._n_cached:n_revealed]:
            if item['type'] == 'street_band':
                mask = item['mask']
                img[mask & st.square] = SQUARE
                img[mask & ~st.square] = STREET
            elif item['type'] == 'plot':
                img[st.plots == item['id']] = self._plot_colour[item['id']]
            else:
                img[footprint_slice(item['fp'])] = VILLAGE_COLOURS.get(item['type'], (255, 0, 255))
        self._n_cached = n_revealed
        return img


def plot_colour(plot_id):
    """A pastel colour per plot id, seeded so it is stable across frames; same style
    (not the same RNG draw) as gotic.figure()'s plot palette."""
    rng = np.random.default_rng(1 + plot_id)
    return tuple((rng.uniform(0.45, 0.85, 3) * (1.0, 0.8, 0.6) * 255).astype(np.uint8))


def to_surface(img, cell):
    import pygame
    surf = pygame.surfarray.make_surface(np.ascontiguousarray(img.transpose(1, 0, 2)))
    w, d = img.shape[0], img.shape[1]
    return pygame.transform.scale(surf, (d * cell, w * cell))


def reveal_period(n_items, fps=30, seconds=5.0):
    """Frames between reveal steps, so a full reveal takes about `seconds` at `fps`."""
    return max(1, round(fps * seconds / max(1, n_items)))


def run_gui(map_name, method, seed, screenshot=None, shot_steps=None):
    import pygame
    pygame.init()
    font = pygame.font.Font(None, 20)
    clock = pygame.time.Clock()

    pygame.display.set_caption('Unit 11 generator demo')
    plans = {}   # (map, method, seed) -> Plan; gotic256 takes about 30s to plan, so M/S
                 # only pay that cost once per combination, not on every press

    def get_plan(m, me, s):
        key = (m, me, s)
        if key not in plans:
            loading = pygame.display.set_mode((440, 80))   # shown while plan()/selftest-scale work runs
            loading.fill((20, 20, 20))
            loading.blit(font.render(f'loading {m} ({me if m != "gotic256" else "seed " + str(s)})...',
                                      True, (230, 230, 230)), (10, 30))
            pygame.display.flip()
            plans[key] = Plan(m, me, s)
        return plans[key]

    state = {'map': map_name, 'method': method, 'seed': seed, 'revealed': 0, 'frame': 0, 'paused': False}
    plan = get_plan(state['map'], state['method'], state['seed'])
    shot_steps = min(shot_steps, len(plan.items)) if shot_steps is not None else len(plan.items)
    w, d = plan.L['h'].shape
    screen = pygame.display.set_mode((d * plan.cell, w * plan.cell + HUD_LINES * LINE_H + 10))

    def restart():
        state['revealed'], state['frame'] = 0, 0

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                pygame.quit()
                return
            if e.type == pygame.KEYDOWN:
                if e.unicode.lower() == 'm':
                    state['map'] = MAPS[(MAPS.index(state['map']) + 1) % len(MAPS)]
                    plan = get_plan(state['map'], state['method'], state['seed'])
                    screen = pygame.display.set_mode(
                        (plan.L['h'].shape[1] * plan.cell, plan.L['h'].shape[0] * plan.cell + HUD_LINES * LINE_H + 10))
                    restart()
                elif e.unicode.lower() == 's':
                    if state['map'] == 'gotic256':
                        state['seed'] = SEEDS[(SEEDS.index(state['seed']) + 1) % len(SEEDS)]
                    else:
                        state['method'] = METHODS[(METHODS.index(state['method']) + 1) % len(METHODS)]
                    plan = get_plan(state['map'], state['method'], state['seed'])
                    restart()
                elif e.unicode.lower() == 'r':
                    restart()
                elif e.key == pygame.K_SPACE:
                    state['paused'] = not state['paused']

        period = reveal_period(len(plan.items))
        if not state['paused'] and state['revealed'] < len(plan.items) and (screenshot or state['frame'] % period == 0):
            state['revealed'] += 1
        state['frame'] += 1

        screen.fill((20, 20, 20))
        screen.blit(to_surface(plan.frame(state['revealed']), plan.cell), (0, 0))
        param = f"seed {state['seed']}" if state['map'] == 'gotic256' else f"method {state['method']}"
        lines = [
            f"map {state['map']} ({param})   revealed {state['revealed']}/{len(plan.items)}"
            + ("   [PAUSED]" if state['paused'] else ""),
            f"M cycle map   S cycle {'seed' if state['map'] == 'gotic256' else 'method'}",
            "SPACE pause   R restart   ESC quit",
        ]
        y = plan.L['h'].shape[0] * plan.cell + 6
        for line in lines:
            screen.blit(font.render(line, True, (230, 230, 230)), (6, y))
            y += LINE_H
        pygame.display.flip()

        if screenshot and state['revealed'] >= shot_steps:
            pygame.image.save(screen, screenshot)
            pygame.quit()
            return
        clock.tick(0 if screenshot else 30)


def selftest():
    for map_name in MAPS:
        method = 'astar' if map_name != 'gotic256' else None
        seed = 0
        plan = Plan(map_name, method, seed)
        assert plan.items, f"{map_name}: no items to reveal"
        full = plan.frame(len(plan.items)).copy()   # frame() caches and mutates in place
        assert full.shape == plan.background.shape
        if map_name == 'gotic256':
            assert sum(1 for p in plan.items if p['type'] == 'plot') == plan.summary['plots'] > 0
        else:
            assert sum(p['type'] not in ('square', 'well') for p in plan.items) == plan.summary['placed'] > 0
        # a partial reveal shows strictly fewer painted cells than the full one, until done
        if len(plan.items) > 1:
            partial = plan.frame(1)
            assert not np.array_equal(partial, full)
    print('demo selftest OK')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--map', choices=MAPS, default='river')
    p.add_argument('--method', choices=METHODS, default='astar')
    p.add_argument('--seed', type=int, default=0, choices=SEEDS)
    p.add_argument('--screenshot', metavar='PNG')
    p.add_argument('--steps', type=int, help='reveal steps to show before the screenshot (default: full reveal)')
    p.add_argument('--selftest', action='store_true')
    a = p.parse_args()
    if a.selftest:
        selftest()
    else:
        run_gui(a.map, a.method, a.seed, a.screenshot, a.steps)
