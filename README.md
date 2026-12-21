# Procedurally Generated Medieval Cities in Minecraft

[![CI](https://github.com/reayd-herts/medieval-cities-minecraft/actions/workflows/ci.yml/badge.svg)](https://github.com/reayd-herts/medieval-cities-minecraft/actions/workflows/ci.yml)
[![Viewer](https://github.com/reayd-herts/medieval-cities-minecraft/actions/workflows/viewer.yml/badge.svg)](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/)
![Python 3.11](https://img.shields.io/badge/python-3.11-blue)
[![Lint: ruff](https://img.shields.io/badge/lint-ruff-261230)](https://github.com/astral-sh/ruff)
![Map data: ODbL](https://img.shields.io/badge/map%20data-OpenStreetMap%20ODbL-7ebc6f)

**[Open the 3D viewer: watch a city being built](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/)** · [Results gallery](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/gallery.html) · [Rate the city](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/rate.html)

[![Barcelona style, finished city, in the build viewer](docs/img/viewer_end.png)](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/)

| Barcelona | Florence | Split (held-out test city) |
|---|---|---|
| [![Barcelona on gotic256](tools/viewer/data/thumbs/barcelona_gotic256.png)](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/#barcelona/gotic256) | [![Florence on gotic256](tools/viewer/data/thumbs/florence_gotic256.png)](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/#florence/gotic256) | [![Split on gotic256](tools/viewer/data/thumbs/split_gotic256.png)](https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/#split/gotic256) |

*Three city styles generated on the same map (top-down; click to open each in the 3D viewer).*

Give the program photographs of a real medieval city and any Minecraft map; it finds a suitable site and builds a new city in that style, without any hand placement: a walled Roman core, streets, houses, squares, churches, stone bridges and an aqueduct.

MSc Artificial Intelligence, University of Hertfordshire, module 7WCM2001 (Artificial Intelligence Programming), selective project. Framework: GDMC Minecraft (the Generative Design in Minecraft settlement challenge). Supervisor: Dr Christoph Salge.

- **Development cities:** Barcelona (Gothic Quarter) and Florence.
- **Unseen test city:** Split. Its photographs are used only in the final test.

## How it works (short)

![Architecture](docs/img/architecture.png)

The design in one page: [`docs/architecture.md`](docs/architecture.md#at-a-glance) (editable draw.io source: [`docs/architecture.drawio`](docs/architecture.drawio)).

1. Read the map and choose a site for the Roman town by sampling candidate places and scoring each one.
2. Lay out the Roman town: walled grid, forum, gates and towers.
3. Grow the medieval city over the rest of the map: streets and bridges by least-cost search (Dijkstra, A*), blocks cut into plots.
4. Route the aqueduct to the Roman town by weighted A* over position and channel height.
5. Build houses, squares, churches and street furniture from the city's style settings.
6. Learn the house settings with a genetic algorithm (crossover and mutation), scored by a panel of judges against targets read from the city's photographs; test them on unseen maps and on a held-out city (Split).

7. A person rates houses blind on a web page; the ratings check the judges, refit their weights and drive a second round of the search (Barcelona; see [Rate the houses](#rate-the-houses)).

Planned but not built: a language model as the variation operator (written, not yet run), a vision judge of likeness to the photographs, and judging whole cities.

## Repository

| Folder | Contents |
|---|---|
| `generator/` | the city generator (Python scripts; moved from the coursework journal, file names unchanged) |
| `generator/layers/`, `generator/profiles/`, `generator/results/` | terrain layers of the test maps, town profiles, recorded results |
| `tests/` | tests; run `python -m pytest -q` (add `-m slow` for the slower self-tests) |
| `report/` | the six-page final report (LaTeX) and `check_report.py` |
| `docs/` | the assignment brief and rubric, design notes |
| `docs/architecture.md` | how the generator works: pipeline, algorithms, every module, dependency diagram, frozen files, planned parts |
| `requirements.txt`, `requirements-amulet.txt` | main environment (Python 3.11) and world-writing environment (Python 3.8, Amulet) |

## How to run

```
pip install -r requirements.txt                      # Python 3.11
mkdir -p generator/images                            # the --figure options expect it
python generator/make_city.py --city barcelona --map m512_06 --seed 0    # build the city at real scale, 1 block = 1 m (default)
python generator/make_city.py --city barcelona --map gotic256 --scale compact   # the earlier, compressed city (rated builds)
python generator/make_city.py --city barcelona --map m512_06 --figure-scale     # plan before/after real scale -> docs/img/
python generator/make_city.py --city barcelona --map gotic256 --seed 0   # build the city (Roman town first, then the whole map)
python generator/make_city.py --city barcelona --wall-height 16 --tower-height 24   # Roman wall and tower height (default: the pack's)
python generator/make_city.py --city barcelona --figure-streets   # plan before/after the pack's street widths -> docs/img/
python generator/gotic.py --selftest                 # plan the Gothic Quarter on the test map
python generator/city.py --figure hills256 naples 0  # a plan for another town and map -> generator/images/
python generator/city_build.py hills256 marseille 0  # block model -> generator/builds/
python generator/demo.py                             # pygame window that shows a plan being laid out
```

Writing a Minecraft world needs a second environment (Python 3.8, `pip install -r requirements-amulet.txt`) and `generator/write_world.py`. Renders need Java and Chunky 2.4.6. Details, and the paths that still point at the coursework folder, are in `docs/architecture.md`.

## Working rules

Everything is in Git and pushed to GitHub. `ruff check .` and `pytest -q` must pass before every commit. Work is tracked in Jira (project MSCAI).

## Results

| Plan: Roman town first, then the medieval city | House evolution on unseen maps, three cities |
|---|---|
| ![Roman town and medieval city on gotic256](docs/img/roman_first_gotic256.png) | ![Training curves and unseen-plot scores](docs/img/three_cities.png) |
| **Aqueduct for the Roman town** | **Cross-city check: each city's houses against each city's targets** |
| ![Aqueduct plan and elevation](docs/img/aqueduct_roman_hills256.png) | ![Cross-city heatmap](docs/img/cross_city_3.png) |

## Licences

Code: to be decided by the author. Photographs: Wikimedia Commons, under the licence recorded for each file in the city's `assets.csv`. The reference photographs on the rating page (`tools/viewer/rate/photos/barcelona/`, reduced copies) are only those under CC BY, CC BY-SA or in the public domain; author, licence and source of each are in `photos.json` and shown under each photograph and in the page's "Photograph credits". Map data © OpenStreetMap contributors (ODbL).

## Watch a city being built

Online: https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/ (pick a city and a map at the top; `#florence/gdmc23_04` in the address opens Florence on gdmc23_04, `#florence` alone opens it on gotic256) and the results gallery: https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/gallery.html

The online viewer is built by GitHub Actions (`.github/workflows/viewer.yml`): one job per city and map builds the city at 2 blocks per metre on the seven 1024 maps and exports it, and a last job publishes the viewer with those exports to GitHub Pages (flat colours; Minecraft textures are local only). Run it from the Actions tab or by pushing a `v*` tag. The 2x exports are not committed.

A browser viewer plays a generated city back block by block (the Roman town first: earthworks, streets, wall, houses; then the medieval city filling the map, squares, bridges, the aqueduct and street furniture), with a free camera and a gallery of all result figures. No Minecraft needed.

```
python3 tools/export_viewer.py --all    # every city on every map (seed 0), 6 processes -> tools/viewer/data/
                                        # (<city>_<map>_s0.json and .bin.gz, index.json, thumbs/); about 25 min
python3 tools/export_viewer.py          # one build only: barcelona, gotic256, seed 0 (30 s)
python3 -m http.server 8000             # from the repository root; open http://localhost:8000/tools/viewer/
```

Maps the build fails on are listed in `index.json` with the error, marked "(failed)" in the map picker and in the gallery. `full` (576 × 464) is not exported: block coordinates are stored as one byte.

**Builds at 2 blocks per metre (MSCAI-32).** `python3 tools/export_viewer.py --bpm2 barcelona m1024_06` builds one city on a 1024 map (the 512 maps doubled, `tools/upsample_map.py`) at 2 blocks per metre (about 10 minutes and 10 GB of memory) and exports it; `python3 tools/export_viewer.py --merge` adds it to the picker, where its map reads `m1024_06 (2x)`. A whole 2x city is 6 to 9 million visible blocks: a slow computer draws it at a frame or two a second. `&win=x0,z0,w,d` in the address draws only that window of the map (map cells), e.g. `index.html#barcelona/m1024_06` then `?data=barcelona_m1024_06_s0&win=300,300,320,320`.

Drag to rotate, right-drag to pan, wheel to zoom; Play, speed, the timeline and the stage buttons control the build. `gallery.html` (linked from the viewer) shows every figure in `docs/img/`, a top-down picture of every city on every map (each opens that build in the viewer) and the page 5 results. Other builds: `python3 tools/export_viewer.py CITY MAP SEED`, then open `index.html?data=CITY_MAP_sSEED`.

### Minecraft textures (local only)

By default the viewer, the rating page's 3D view and the card pictures draw each block face in one colour (the mean of its texture). With Minecraft installed you can draw the real 16 × 16 textures instead (stone joints, bricks, planks, glass panes), made from your own game files:

```
python3 tools/texture_atlas.py                          # reads ~/.chunky/resources/minecraft.jar (1.20.4; see generator/photos.py)
                                                        # -> tools/viewer/textures/atlas.png and atlas.json
python3 tools/block_picture.py cards round3_houses      # textured card pictures -> tools/viewer/textures/cards/<set>/
```

The viewer and the rating page then show a "Textures (off: flat colours)" switch (`&tex=0` in the viewer's address starts with flat colours); the rating page shows the textured cards where they exist and the committed flat-colour pictures otherwise. The textures are Mojang's copyright: `tools/viewer/textures/` is in `.gitignore` and nothing made from them is committed, so the public site (GitHub Pages) keeps the flat colours. Known limits: horizontal logs show the end grain on their sides (exports keep a block's colour, not its axis), and lanterns, chains and lightning rods are drawn in one colour.

## Rate the houses

The judging panel is checked by a person. 40 Barcelona houses, built on maps not used in training, are shown one at a time without their scores or where they came from. Beside each one is a strip of reference photographs of the real Barcelona (the same for every item of a kind; click to enlarge). Answer two 7-point Likert questions, by clicking or with keys 1–7: Q1 likeness ("How much does this look like the Barcelona in the photographs?", 1 Not at all to 7 Exactly like it) and Q2 quality ("How well made is it as part of a city?", 1 Very poor to 7 Excellent), and, if you like, a note. Ratings stay in the browser until saved.

Locally (saves straight into the repository and runs the feedback step):

```
python3 tools/rate_server.py            # then open http://localhost:8000/tools/viewer/rate.html
```

"Save to results/" writes `results/human_ratings_barcelona_round1.csv` (`id,type,likeness,quality,note`) and runs `python3 generator/judging/human.py feedback` in the background (about 10 minutes; the page shows progress and then the summary): agreement with the judges (`results/human_check_barcelona.md`), judge weights fitted to the likeness answers (`cities/barcelona/city.json`, `judge_weights`; a fit to quality is reported for information), a second round of the house search with those weights (`results/human_round2_barcelona.md`) and a second, smaller rating set. Rate that one with `?set=round2`; saving it runs `human.py compare`.

On GitHub Pages (https://reayd-herts.github.io/medieval-cities-minecraft/tools/viewer/rate.html): "Download ratings", put the file in `results/` under the name it has, and run `python3 generator/judging/human.py feedback` (round 1), `compare` (round 2) or `elements` (other parts).

The other parts of the city (bridges, squares, walls and gates, streets, the aqueduct and whole cities) are rated the same way with `?set=elements` (one tab per kind). They have no evolution loop: `human.py elements` writes `results/human_ratings_barcelona_elements.md` with the median and the count of each answer per kind and question, the notes, how the scores follow a measure of each part (bridge span, square area, wall height, street width, aqueduct height) and what to change; settings are not changed automatically.

Round 3 (MSCAI-29, after the real-scale and design-set changes): `?set=round3_houses` (houses inside the Roman wall against old-town photographs, houses outside against the nineteenth-century façades; starting and evolved designs mixed, blind) and `?set=round3_elements` (bridges, squares, walls, streets, the aqueduct, churches and the cathedral, Roman remains, the palace, city views). Saving runs `human.py round3-report-houses` or `round3-report-elements`.

## References

- Bradley, H., Dai, A., Teufel, H., Zhang, J., Oostermeijer, K., Bellagente, M., Clune, J., Stanley, K., Schott, G. and Lehman, J. (2024) 'Quality-Diversity through AI Feedback', *ICLR 2024*. https://arxiv.org/abs/2310.13032
- Conzen, M. R. G. (1960) *Alnwick, Northumberland: a study in town-plan analysis*. London: George Philip (Institute of British Geographers Publication 27).
- Dijkstra, E. W. (1959) 'A note on two problems in connexion with graphs', *Numerische Mathematik*, 1, pp. 269–271. https://doi.org/10.1007/BF01386390
- Hart, P. E., Nilsson, N. J. and Raphael, B. (1968) 'A formal basis for the heuristic determination of minimum cost paths', *IEEE Transactions on Systems Science and Cybernetics*, 4(2), pp. 100–107. https://doi.org/10.1109/TSSC.1968.300136
- Holland, J. H. (1975) *Adaptation in Natural and Artificial Systems*. Ann Arbor: University of Michigan Press.
- OpenStreetMap contributors (2026) Map data for Barcelona, Florence and Split via the Overpass API, ODbL. https://www.openstreetmap.org
- Salge, C., Green, M. C., Canaan, R. and Togelius, J. (2018) 'Generative Design in Minecraft (GDMC): Settlement Generation Competition', *Proceedings of the 13th International Conference on the Foundations of Digital Games*. https://doi.org/10.1145/3235765.3235814
- Wilcoxon, F. (1945) 'Individual comparisons by ranking methods', *Biometrics Bulletin*, 1(6), pp. 80–83. https://doi.org/10.2307/3001968

Sources for the Roman town (walls, grid, aqueducts) are listed in [`docs/roman_town.md`](docs/roman_town.md). Software: [Amulet](https://github.com/Amulet-Team/Amulet-Core), [Chunky](https://chunky-dev.github.io/docs/), [three.js](https://threejs.org), NumPy, Matplotlib, Pillow.
