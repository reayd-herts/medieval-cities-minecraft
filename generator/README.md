# Unit 11 generator: interactive demo

`demo.py` is a pygame window over the plans `village.py` (village test maps) and
`gotic.py` (the graded Gothic Quarter) already produce: a thin visualisation layer that
reveals a finished plan's buildings/streets/plots one at a time, rather than only showing
the static renders in `images/`. It does not change either planner.

```
../../.venv/bin/python demo.py                                      # GUI
../../.venv/bin/python demo.py --map gotic256 --seed 1              # GUI, pick map/seed
../../.venv/bin/python demo.py --screenshot out.png --map gotic256 --seed 0 [--steps N]
../../.venv/bin/python demo.py --selftest
```

Keys: `M` cycle map (flat/steep/river/gotic256) &middot; `S` cycle method (village maps:
astar/euclid/greedy) or seed (gotic256: 0/1/2) &middot; `SPACE` pause &middot; `R` restart
the reveal &middot; `ESC` quit. Changing map/method/seed restarts the reveal from scratch.

What's animated and what isn't, honestly:

- **Village maps**: buildings appear one at a time in `village.plan()`'s own placement
  order (church, square, well, then the programme). The road network is shown complete
  from the first frame, not grown building by building -- `village.py` doesn't hand back
  per-building road snapshots, and re-deriving them would mean instrumenting its Dijkstra
  routing (`ponytail:` note in `demo.py`'s `build_background`).
- **gotic256**: the street/square network is grown outward from the forum in rings of
  BFS network-distance (`street_bands()`), which is close to but not identical to
  `gotic.plan()`'s literal cut order; plots then fill in by plot id, which *is* their
  real assignment order.

`--selftest` loads all four maps and checks the number of revealed buildings/plots
against `village.summary()`/`gotic.summary()`. It takes a couple of minutes, almost all
of it spent inside `gotic.plan()` and `village.plan()` themselves, not in this file.
In the GUI, `gotic256` takes about 30 seconds to plan the first time (and again for each
new seed); a "loading..." screen shows while it runs, and each (map, method/seed)
combination is cached so flipping back to one already seen is instant.

Screenshots: `images/demo_river_astar.png`, `images/demo_gotic256_s0.png` (full reveals),
`images/demo_gotic256_s0_mid.png` (`--steps 40`, street network still growing).
