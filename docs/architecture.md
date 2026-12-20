# Architecture of the city generator

This document describes the code in `generator/` as it is now: what each module does, what it reads and writes, and how the modules fit together. The last section lists the parts of the project aim that are planned but not yet in the code.

References are `file.py:line` to the `def` in `generator/`. Imports were read from the code with Python's `ast` module, including imports inside functions.

## At a glance

![Architecture: inputs, the six build stages with their algorithms, the genetic-algorithm loop with the judging panel, and the tests](img/architecture.png)

- **Build a city (one pass).** Read the map, choose a site (sample and score), lay out the Roman town, grow the medieval city (streets by least-cost search, Dijkstra and A*; blocks cut into plots), route the aqueduct (weighted A*), then build houses, squares, churches, bridges and street furniture.
- **One scale (MSCAI-28).** Everything is built at 1 block = 1 m: the Roman town at its measured size, squares and blocks from the measured distributions, on 512 × 512 maps. The earlier compressed city stays available with `make_city.py --scale compact` (section 16).
- **Learn the house style.** A genetic algorithm evolves house settings. Each house is built on training plots and scored by a judging panel against targets read from the city's photographs; the best settings go into stage 6.
- **Test.** The evolved settings are compared with the starting settings on unseen maps, on the held-out city (Split), and across cities.
- **Person rates houses** (dashed until real ratings exist): a blind rating page; the ratings check the panel, refit the weights of the quality judges and drive a second round of the search (section 12, "Human check and feedback").
- **Not built yet** (dashed box): the vision judge and the city-level loop.

Editable source: [`architecture.drawio`](architecture.drawio) (open in draw.io). Both files come from `python3 tools/architecture_diagram.py`. The sections below give the detail.

## 1. Overview

The generator is a set of Python scripts, each with a command line and, for the core ones, a `--selftest`. There is no package or central entry point. The scripts pass data to each other in four forms:

| Form | Where | Written by | Read by |
|---|---|---|---|
| Raw terrain scan | `layers/<map>/layers.npz` + `meta.json` | `export_layers.py` (Amulet), `new_maps.py` (cut from `full`) | `layers.load` |
| Plan | in memory: `{"map", "seed", "method", "state"}`, where `state` is a `SimpleNamespace` of boolean and label rasters (`street`, `square`, `wall`, `plots`, `block`, `courtyard`, ...) and a `placed` list | `village.plan`, `gotic.plan`, `city.plan`, `landmarks.plan_v2` | build, statistics and figure modules |
| Block model | `builds/<tag>/model.npz` + `build.json` | `build.save` | `write_world*.py`, `render.py`, photo scripts |
| Minecraft world | `worlds/<name>/` | `write_world.py`, `write_world_v2.py` | Chunky (photo scripts), Minecraft |

Statistics and results are JSON or CSV files in `results/`. Pictures go to `images/`. `builds/`, `images/` and `worlds/` are not in Git; they are rebuilt from the code.

Two Python environments are used:

- **Main (Python 3.11, `requirements.txt`):** numpy, matplotlib, pillow, pygame. Everything except reading and writing Minecraft worlds.
- **Amulet (Python 3.8, `requirements-amulet.txt`):** amulet-core 1.9.19, amulet-nbt 2.1.1. Used only by `export_layers.py`, `gdmc_survey.py`, `write_world.py` and `write_world_v2.py`.

Renders use **Chunky 2.4.6**, a Java path tracer, called as a subprocess by `photos.render` (`photos.py:37`). It needs Java 11+, the Chunky jars in `~/tools/chunky/lib` and Minecraft textures in `~/.chunky/resources/minecraft.jar`.

Every planner takes a seed and uses one `numpy.random.default_rng(seed)`. The same map and seed give the same plan; the self-tests check this.

### Three generations of planner

The code grew in three steps, and all three are still used:

1. **Village mode** (`village.py`, `build.py`): an English medieval village; the first experiment (P0 to P5).
2. **Gothic mode** (`gotic.py`, `gotic_build.py`, `gotic_furniture.py`, `landmarks.py`): a district like Barcelona's Barri Gòtic on one map. `gotic.py` is frozen (section 7).
3. **City mode** (`city.py`, `city_stats.py`, `city_build.py`, `city_runs.py`): a copy of `gotic.plan` driven by a town profile (`profiles/*.json`), so that other towns and other maps can be used. With `profiles/barcelona.json` and a full-size core it gives the same plan as `gotic.plan`.

## 2. Pipeline

```mermaid
flowchart TD
    subgraph IN["Inputs"]
        W[("Minecraft world<br/>(M1Original 1.12.2, GDMC 1.16-1.20)")]
        OSM[("OpenStreetMap extract<br/>style_reference/.../osm.json")]
    end

    subgraph TER["Terrain (Amulet env, then numpy)"]
        EX["export_layers.py<br/>scan one box"]
        SURV["gdmc_survey.py + gdmc_windows.py<br/>choose 256 x 256 windows<br/>(512 x 512: --core, section 16)"]
        NPZ[["layers/&lt;map&gt;/layers.npz + meta.json"]]
        LAY["layers.compute / load<br/>height, water, river, ford, slope,<br/>steep, flood, buildable, flat_k"]
    end

    subgraph STAT["Real-town statistics"]
        GS["gotic_stats.real<br/>seven statistics of the Barri Gotic"]
        CS["city_stats.real / derive<br/>other towns; profile = Barcelona x ratio of medians"]
        PROF[["profiles/&lt;town&gt;.json"]]
        REAL[["results/gotic_real.json<br/>results/city_real.json"]]
    end

    subgraph PLAN["Plan (numpy only)"]
        CORE["place_core<br/>score sites on relief + distance to centre"]
        RC["roman_core<br/>cardo, decumanus, forum, grid, wall, gates, towers"]
        MC["market_core (city.py, roman: false)<br/>market square + street stubs"]
        GL["gate_lanes<br/>multi-source Dijkstra from the map edge"]
        SUB["subdivide<br/>recursive cuts until block area &lt;= T"]
        CON["connect<br/>Dijkstra from the largest network"]
        SQ["squares<br/>at junctions, one per 4 blocks"]
        PL["plots<br/>building band by BFS depth, plots by nearest frontage seed"]
        HT["heights<br/>floors from the real distribution, smoothed"]
        LM["landmarks.landmarks (v2)<br/>plaza with arcade, church, pocket parks"]
    end

    subgraph BUILD["Build (numpy only)"]
        GB["gotic_build.build<br/>paving, bridges, facades, roofs, courtyards, Roman wall"]
        LB["landmarks.build_arcade / build_church"]
        FUR["gotic_furniture.furnish<br/>lanterns, fanals, benches, trees, fountains"]
        MOD[["builds/&lt;tag&gt;/model.npz + build.json"]]
    end

    subgraph OUT["World and pictures"]
        WW["write_world.py (1.12.2)<br/>write_world_v2.py (1.20)"]
        WORLD[("worlds/&lt;name&gt;/")]
        CH["photos.render (Chunky)<br/>photos_v2, street_photos, angle_photos*, furniture_photos"]
        RD["render.py<br/>isometric and top-down, no Minecraft"]
        IMG[["images/*.png"]]
    end

    subgraph EVAL["Evaluation"]
        MEAS["gotic_stats.measure<br/>same seven statistics on a plan"]
        HO["holdout.py<br/>seeds 10-19 against pre-registered criteria"]
        RUNS["city_runs.py<br/>6 profiles x every map x seeds"]
        CHK["check() functions<br/>connectivity, frontage, palette"]
        RES[["results/holdout.json<br/>results/maps_runs.json"]]
    end

    W --> EX --> NPZ
    W --> SURV --> EX
    NPZ --> LAY
    OSM --> GS --> REAL
    OSM --> CS --> PROF
    CS --> REAL
    LAY --> CORE
    PROF --> CORE
    CORE --> RC --> GL
    CORE --> MC --> GL
    GL --> SUB --> CON --> SQ --> PL --> HT
    HT --> LM
    HT --> GB
    LM --> GB
    GB --> LB --> FUR --> MOD
    GB --> MOD
    MOD --> WW --> WORLD --> CH --> IMG
    MOD --> RD --> IMG
    HT --> MEAS
    REAL --> MEAS
    MEAS --> HO --> RES
    MEAS --> RUNS --> RES
    HT --> CHK
```

In words:

1. **Terrain.** `export_layers.py` reads one box of a Minecraft world with Amulet and saves five raw rasters. From then on no Minecraft code is needed. `layers.load` (`layers.py:144`) turns the raw scan into about twenty derived layers, all `(W, D)` arrays indexed `[x, z]`.
2. **Statistics.** `gotic_stats.real` (`gotic_stats.py:87`) measures the real Barri Gòtic from OpenStreetMap: block area, plot frontage and depth, floors, square area, street share and street direction entropy. `city_stats.py` does the same for other towns and derives a profile for each.
3. **Plan.** `gotic.plan` (`gotic.py:365`) or `city.plan` (`city.py:259`) lays out the town on the layers: core, gate lanes, blocks, squares, plots and floor counts. `landmarks.landmarks` (`landmarks.py:72`) optionally adds a plaza, a church and parks to a copy of the plan.
4. **Build.** `gotic_build.build` (`gotic_build.py:476`) turns the plan into a block model: a dictionary from `(x, y, z)` to `(block name, data value)`. `build.save` (`build.py:399`) writes it to `builds/<tag>/`.
5. **World.** `write_world.py` or `write_world_v2.py` copies the source world and writes the model into the copy (Amulet env).
6. **Pictures.** Chunky renders the written world from cameras computed from the build (no hand placing). `render.py` draws a quick picture without Minecraft.
7. **Evaluation.** `gotic_stats.measure` (`gotic_stats.py:144`) computes the same seven statistics on a generated plan, so plans can be compared with the real town. `holdout.py` and `city_runs.py` run this over many seeds and maps.

## 3. Algorithms

### Terrain layers (`layers.py`)

- **Distances:** `layers.bfs` (`layers.py:58`) is a 4-connected multi-source breadth-first search. It returns the distance and the nearest source for every cell, optionally limited to allowed cells. It is used for distance to water, river width, the building band in plots and nearest-seed plot assignment.
- **Water:** `TerrainFeatures.detectWaterBodies` labels water bodies; those classed as river become `river`, the rest `lake`. River width at a cell is `2 x (distance to land) - 1`; a **ford** is a river centreline cell within 2 blocks of that river's narrowest width.
- **Slope:** `TerrainFeatures.computeSlope` (largest height step to a 4-neighbour). `steep` (slope >= 3) comes from `TerrainFeatures.detectMountains`; `no_walk` is slope >= 2.
- **Flat sites:** `cut_fill` (`layers.py:79`) gives, for a k x k footprint centred on each cell, the mean absolute difference from the median height; infinite where the footprint does not fit or covers unbuildable ground.
- `buildable` is not water, not steep and not lava.

### Route finding (`village.py`)

`village.dijkstra` (`village.py:50`) is the one route finder used by every planner. It is a **multi-source Dijkstra** over the 4-connected grid with a heap:

- step cost `1 + 3|dy| + 25` if the step enters water (the Unit 3 road model);
- a land step higher than 1 block is impassable; to or from water the limit is 2 (bank to surface);
- `blocked` cells cannot be entered.

It returns the distance field and a parent array, and `path_to_source` (`village.py:88`) walks back from any cell to the nearest source. Because it is multi-source, one call answers "cheapest route from this cell to anywhere on the existing network".

**The route finder for streets is not A\*.** The one A\* search in the generator is `outer_wall.astar` (section 13), used only for the outer wall. In `village.py` the method called `"astar"` scores candidate sites by the true road cost from this Dijkstra field; `"euclid"` uses straight-line distance and `"greedy"` takes the site nearest the centre. These are the three methods compared in `experiment.py`. A* proper exists only in the Unit 3 code (`PathfindingUtilities.findPath`), used by `p0_check.py`.

**Bridges today:** routes may cross water at a high cost. In Gothic and City mode a crossing is a one-cell-wide street on the water (`gotic.road`, `gotic.py:86`); `gotic_build.pave` (`gotic_build.py:91`) builds it one block above the water with a low wall. Village mode builds plank bridges with fence railings (`build.roads`, `build.py:313`). Stone arch bridges are planned (section 8).

### Gothic plan (`gotic.py`)

`gotic.plan` (`gotic.py:365`) calls, in order:

1. `place_core` (`gotic.py:99`): every core-sized rectangle on a 4-block step whose margin is at least 98% buildable is scored by height standard deviation plus distance to the map centre (both normalised) plus a small random term; the lowest score wins.
2. `roman_core` (`gotic.py:120`): cardo and decumanus crossing at the forum, a jittered street grid with half the secondary segments built over (`DROP`), the wall with towers every 15 blocks, four gates and a ring lane.
3. `gate_lanes` (`gotic.py:178`): from each gate, a Dijkstra route to a jittered stretch of the map edge on that side (the edge cells are the sources, the walled area is blocked).
4. `subdivide` (`gotic.py:235`): each free region outside the walls is cut while its area exceeds a threshold drawn from `BLOCK_T`. A cut (`cut`, `gotic.py:206`) is a lane roughly at right angles (within 35°) to the block's long axis from an SVD of its cells, with a small wobble. The pieces go back on the queue.
5. `connect` (`gotic.py:262`): every street piece not joined to the largest is joined by the cheapest Dijkstra route.
6. `squares` (`gotic.py:281`): small irregular squares at street junctions with three or more arms, one per four blocks, at least 30 blocks apart.
7. `plots` (`gotic.py:308`): slivers become street and small leftovers become squares. A BFS from the street frontage gives each block a building band 16 to 24 deep; frontage seeds are spaced 5 to 8 apart; a second BFS assigns each band cell to its nearest seed. The rest of the block is courtyard.
8. `heights` (`gotic.py:344`): floors drawn from the real distribution (4 to 8), then smoothed once towards adjacent plots.

`gotic.check` (`gotic.py:400`) asserts the plan's invariants (one connected network, every plot on a street, and others).

### City plan (`city.py`)

`city.plan` (`city.py:259`) is the same sequence with the town's constants taken from a profile (`profile`, `city.py:38`). Differences:

- `place_core` (`city.py:64`) tries the core at full size, then shrinks it in 10% steps down to `core_min` (default 50%) before failing.
- A profile with `"roman": false` gets `market_core` (`city.py:131`): a market square with a street stub on each side and no wall.
- `subdivide`, `squares`, `plots` and `heights` (`city.py:150`, `:177`, `:204`, `:239`) read their sizes from the profile; `gate_lanes`, `connect` and `cut` are imported from `gotic.py` unchanged.
- An optional growth limit (MSCAI-24): `growth_radius` (blocks from the core centre) and `growth_soft` (0 to 1, seeded wobble of the radius, so the outline is irregular). Blocks, plots and squares are made only inside it and at least `GROWTH_EDGE` (12) blocks from the map edge; the core is first sought that far from the edge too. Outside, the land stays natural and only the gate lanes run on to the map edge. With no radius (the default, and every profile today) the plan is unchanged.
- `city.check` (`city.py:290`) defines a successful run: one connected network, every plot on a street, every block outside the core within `block_t[1]`, and the forum on the network.

Six profiles exist: Barcelona, Genoa, Marseille, Naples, Palma and Valencia. Barcelona's values are the tuned `gotic.py` constants. The others are derived by `city_stats.derive` (`city_stats.py:166`): each size is Barcelona's constant times the ratio of the town's real median to Barcelona's, with the town's own floor shares where at least 50 buildings carry a level tag. They are not fitted. There is no Florence or Split profile yet.

### Landmarks (`landmarks.py`)

`landmarks.landmarks` (`landmarks.py:72`) works on a deep copy of a plan, with its own RNG (seed + 20,000):

- `plaza` (`landmarks.py:237`): one rectangular square with an arcade ring, inside one block, nearest the forum, reachable by at least two straight passages.
- `church` (`landmarks.py:307`): one Catalan Gothic church (`church_cells`, `landmarks.py:280`) facing a square, nearest the forum, keeping the street network in one piece.
- `parks` (`landmarks.py:399`): small blocks and squares become pocket parks.
- `fix_plots` (`landmarks.py:142`): cut plots keep their largest piece that still fronts a street.

Where no site meets a rule, the rules are relaxed in a stated order and the tier is recorded in `st.sites`.

### Build (`build.py`, `gotic_build.py`, `gotic_furniture.py`)

- `build.Model` (`build.py:44`) holds the block dictionary, the ground height after earthworks (`surf`) and the cleared columns.
- `gotic_build.build` (`gotic_build.py:476`): `street_heights` (`:63`) smooths the street surface; `pave` (`:91`) paves streets, squares and bridges; `building` (`:218`) levels each plot to its street and builds a shell: a floor every 4 blocks, a bay every 3 blocks (both settings, section 11) (window or French window with a balcony), shutters, bands, cornice and parapet, then `roof` (`:391`); courtyards are grassed; `roman_wall` (`:441`) builds the wall and towers. For a v2 plan it then calls `landmarks.build_arcade` (`landmarks.py:431`) and `landmarks.build_church` (`landmarks.py:466`).
- `gotic_furniture.furnish` (`gotic_furniture.py:834`) runs last, with its own RNG, and writes only to air cells: wall lanterns along streets (spacing checked against a light model, `light_grid`, `:852`), fanals and benches in squares, trees, fountains, terraces, and a fill pass. `gotic_furniture.check` (`:906`) checks nothing blocks doors or paths.
- `gotic_build.check_palette` (`:520`) and `check` (`:525`) reject unknown blocks and unreachable doors.
- Block names are Minecraft 1.12.2 with legacy data values, except the few 1.14+ blocks that `write_world_v2.py` writes as 1.20 block states.

### World writing and renders

- `write_world.main` (`write_world.py:31`) copies the source world named in `layers/<map>/meta.json`, writes the model with Amulet, removes trees over cleared ground, saves, then reopens the world and reads every distinct block back.
- `write_world_v2.main` (`write_world_v2.py:115`) first converts the 1.12.2 world to Java 1.20 (`convert`, `:80`), so modern blocks (lantern, chain) can be placed; panes, fences and walls get their connections computed (`connected`, `:63`).
- `photos.render` (`photos.py:37`) writes a Chunky scene JSON (camera from `look`, sun, chunk list) and runs Chunky headless; `photos.shots` (`:64`) chooses an aerial view and façade views from `build.json`. `street_photos.py`, `angle_photos.py`, `angle_photos_v2.py`, `furniture_photos.py` and `photos_v2.py` compute other camera sets from the plan and model.
- `render.iso` and `render.topdown` (`render.py:123`, `:161`) draw the model with matplotlib, without Minecraft.

### Statistics and evaluation

- `gotic_stats.real` (`gotic_stats.py:87`) and `gotic_stats.measure` (`gotic_stats.py:144`) compute the same statistics on the real quarter and on a plan: building and plot dimensions from an SVD of each outline, block areas from connected components (`label`, `:29`), street direction histogram and entropy over 10° bins (`directions`, `:55`), street share, square areas, floors.
- `holdout.run` (`holdout.py:42`) is the pre-registered held-out test: seeds 10 to 19 on `gotic256`, judged against seed 0's own deviation from the real values (criterion 1), a 10% band on entropy and street share (criterion 2), and connectivity (`connectivity`, `holdout.py:28`, criterion 3). Output: `results/holdout.json`. The result (LOG D58): criteria 1 and 2 not met, criterion 3 met.
- `city_runs.main` (`city_runs.py:46`) runs every profile on every map with seeds 0 and 1 in a process pool and records success, core used and the seven statistics in `results/maps_runs.json`.
- `metrics.measure` (`metrics.py:60`) and `experiment.py` belong to village mode: Clark-Evans dispersion (`metrics.py:48`), convex-hull area, road cost, the Unit 3 suitability score, and a Mann-Whitney test between methods (`experiment.py:47`).

## 4. Modules

Frozen files are marked **(frozen)**. "Calls" lists the generator modules each one imports (an import inside a function is marked *lazy*).

### Terrain

| Module | Purpose | Main functions | In / out | Calls |
|---|---|---|---|---|
| `export_layers.py` | Scan a world box to raw layers (Amulet env) | `export` :45, `overview` :39, `main` :70 | world → `layers/<name>/layers.npz`, `meta.json` | `TerrainFeatures` (needs Unit 3 `AmuletUtilities`, see section 6) |
| `gdmc_survey.py` | Fast survey of a 1.16+ world from chunk heightmaps (amulet-nbt) | `chunks` :29, `main` :41 | world → survey `.npz` | none |
| `gdmc_windows.py` | Choose 256 x 256 windows by terrain class | `stats` :57, `classify` :69, `score` :92, `choose` :105 | survey → JSON windows | none |
| `new_maps.py` | Cut more 256 x 256 maps from `layers/full` and run the frozen planner on each | `cut` :44, `main` :87 | `layers/full` → `layers/<name>/`, figures | `figs_report`, `gotic`, `gotic_stats`, `layers` |
| `layers.py` **(frozen)** | Derived terrain layers | `bfs` :58, `cut_fill` :79, `compute` :92, `load` :144, `selftest` :165 | `layers.npz` → dict of arrays | `TerrainFeatures` |
| `TerrainFeatures.py` | Unit 3 coursework module (copied in; see section 6) | `detectWaterBodies` :138, `computeSlope` :184, `detectMountains` :198, `detectFertileLand` :246, `scoreSuitability` :278 | arrays → arrays | `AmuletUtilities` (stubbed by `layers.py`) |

### Statistics and profiles

| Module | Purpose | Main functions | In / out | Calls |
|---|---|---|---|---|
| `gotic_stats.py` **(frozen)** | Statistics of the real Barri Gòtic and of a plan | `label` :29, `directions` :55, `real` :87, `measure` :144 | OSM JSON → `results/gotic_real.json`; plan → dict | `gotic`, `layers` (lazy) |
| `city_stats.py` | Same statistics for other towns; profile derivation; Overpass download | `fetch` :59, `real` :79, `real_city` :131, `derive` :166 | Overpass → `style_reference/med_towns/<town>/osm.json`; → `results/city_real.json`, `profiles/*.json` | `gotic_stats` |

### Planning

| Module | Purpose | Main functions | In / out | Calls |
|---|---|---|---|---|
| `village.py` | Village plan; the shared route finder | `dijkstra` :50, `path_to_source` :88, `access_field` :192, `place_core` :215, `place_one` :324, `plan` :385, `check` :419 | layers → plan | `layers` |
| `gotic.py` **(frozen)** | Barri Gòtic district plan | `place_core` :99, `roman_core` :120, `gate_lanes` :178, `cut` :206, `subdivide` :235, `connect` :262, `squares` :281, `plots` :308, `heights` :344, `plan` :365, `check` :400 | layers → plan | `gotic_stats`, `layers`, `village` |
| `city.py` | Profile-driven copy of `gotic.plan` for any town and map | `profile` :38, `place_core` :64, `market_core` :131, `plan` :259, `check` :290, `figure` :345 | layers + profile → plan | `gotic`, `gotic_stats`, `layers`, `village` |
| `landmarks.py` | Plaza, church and parks added to a plan; their build code | `plan_v2` :68, `landmarks` :72, `plaza` :237, `church` :307, `parks` :399, `build_arcade` :431, `build_church` :466 | plan → v2 plan; model edits | `gotic`, `gotic_stats`, `layers` |

### Building

| Module | Purpose | Main functions | In / out | Calls |
|---|---|---|---|---|
| `build.py` | Village build; `Model` and `save` used by all builds | `Model` :44, `roads` :313, `build` :378, `save` :399 | plan → `builds/<tag>/model.npz`, `build.json` | `layers`, `village` |
| `gotic_build.py` | Gothic and City build: paving, façades, roofs, wall | `street_heights` :66, `pave` :92, `building` :161, `roof` :308, `roman_wall` :352, `build` :385, `check` :430 | plan → `Model` | `build`, `gotic`, `layers`; `gotic_furniture`, `landmarks` (lazy) |
| `gotic_furniture.py` | Street furniture, lights, trees | `furnish` :834, `light_grid` :852, `check` :906 | `Model` + plan → furniture blocks | `build`, `gotic`, `gotic_build`, `gotic_stats`, `landmarks`, `layers` (all lazy) |
| `outer_wall.py` | Medieval outer wall round the grown town (MSCAI-24) | `plan_wall`, `astar`, `build_wall`, `apply` | plan → wall, tower, gate masks; model edits | `gotic`, `gotic_stats`, `layers`; `city` (lazy) |
| `city_build.py` | Build a `city.plan` with `gotic_build.build`; v2 variant; Chunky aerial | `main` :34, `for_build` :55, `main_v2` :66, `aerial` :140 | map, profile, seed → `builds/city_<...>/` | `build`, `city`, `gotic_build`; `gotic_furniture`, `landmarks`, `photos` (lazy) |
| `build_block_masked.py` | One test block with neighbouring courtyards masked out | `masked_plan` :21 | → model | `gotic`, `gotic_build` |

### World writing (Amulet env)

| Module | Purpose | Main functions | In / out | Calls |
|---|---|---|---|---|
| `write_world.py` | Write models into a copy of a 1.12.2 world | `main` :31, `block` :84 | `builds/<tag>/` + source world → `worlds/<name>/` | none |
| `write_world_v2.py` | Convert to Java 1.20, then write | `connected` :63, `convert` :80, `main` :115 | as above, 1.20 | none |

### Pictures

| Module | Purpose | Main functions | Calls |
|---|---|---|---|
| `photos.py` | Chunky scene and headless render | `render` :37, `shots` :64 | none |
| `street_photos.py` | Street-level and low drone shots | `candidates` :53, `main` :112 | `photos`; `gotic`, `gotic_stats` (lazy) |
| `angle_photos.py`, `angle_photos_v2.py` | Four fixed views of a city; v2 adds plaza, night and church views | `cameras` :65, `shoot` :101 / `shoot` :254 | `photos`, `street_photos`, `city` (lazy); v2 also `angle_photos`, `furniture_photos`, `landmarks`, `photos_v2` |
| `furniture_photos.py`, `photos_v2.py` | Before/after and close-up shots of furniture and v2 landmarks | `day` :128, `closeups` :148 / `shots` :83, `closeups` :111 | `photos`; others lazy |
| `render.py` | Isometric and top-down drawing without Minecraft | `scene` :54, `iso` :123, `topdown` :161 | `layers` |
| `gallery.py` | Contact sheets of plan images | `sheet` :28, `main` :81 | none |
| `figs_report.py`, `holdout_figure.py`, `mock_figures.py` | Report figures | `stages` :127, `real_vs` :174 / `main` :21, `tables` :70 | `gotic`, `gotic_stats`, `layers` / none / none |
| `demo.py` | pygame window that reveals a finished plan step by step | `street_bands` :69, `run_gui` :192, `selftest` :273 | `gotic`, `layers`, `village` |

### Evaluation and runs

| Module | Purpose | Main functions | In / out | Calls |
|---|---|---|---|---|
| `holdout.py` **(frozen)** | Pre-registered held-out test | `connectivity` :28, `run` :42, `figure` :72 | → `results/holdout.json`, figure | `gotic`, `gotic_stats`, `layers` |
| `city_runs.py` | All profiles x maps x seeds | `run` :26, `main` :46 | → `results/maps_runs.json`, plan images | `city`, `city_stats`, `gotic_stats` |
| `metrics.py` | Village-mode measures | `suitability` :20, `clark_evans` :48, `measure` :60 | plan → dict | `layers`, `village` |
| `experiment.py` | Village methods compared over maps and seeds | `run` :37, `mann_whitney` :47, `analyse` :68 | → CSV in `results/` | `metrics`, `runlog`, `village` |
| `runlog.py` | Append one CSV row per run | `log_run` :15 | → CSV | none |
| `p0_check.py` | P0 check that exported maps load and A* routes across them | `route` :28, `main` :39 | → `results/p0.csv` | `runlog`; Unit 3 `PathfindingUtilities` |

## 5. Module dependencies

Solid arrows are module-level imports, dashed arrows imports inside a function. Derived from the code with `ast`.

```mermaid
flowchart LR
    TF[TerrainFeatures]
    layers --> TF
    export_layers --> TF
    village --> layers
    gotic --> layers & village & gotic_stats
    gotic_stats -.-> gotic & layers
    city --> gotic & gotic_stats & layers & village
    landmarks --> gotic & gotic_stats & layers
    city_stats --> gotic_stats
    build --> layers & village
    gotic_build --> build & gotic & layers
    gotic_build -.-> gotic_furniture & landmarks
    gotic_furniture -.-> build & gotic & gotic_build & gotic_stats & landmarks & layers
    city_build --> build & city & gotic_build
    city_build -.-> gotic_furniture & landmarks & photos
    build_block_masked --> gotic & gotic_build
    city_runs --> city & city_stats & gotic_stats
    holdout --> gotic & gotic_stats & layers
    metrics --> layers & village
    experiment --> metrics & runlog & village
    p0_check --> runlog
    render --> layers
    demo --> gotic & layers & village
    figs_report --> gotic & gotic_stats & layers
    new_maps --> figs_report & gotic & gotic_stats & layers
    street_photos --> photos
    street_photos -.-> gotic & gotic_stats
    angle_photos --> photos & street_photos
    angle_photos -.-> city
    angle_photos_v2 --> angle_photos & furniture_photos & photos & street_photos
    angle_photos_v2 -.-> city & landmarks & photos_v2
    furniture_photos --> photos
    furniture_photos -.-> gotic & gotic_build & street_photos
    photos_v2 --> furniture_photos & photos
    photos_v2 -.-> gotic_build & gotic_furniture & landmarks
```

`write_world.py`, `write_world_v2.py`, `gdmc_survey.py`, `gdmc_windows.py`, `gallery.py`, `holdout_figure.py` and `mock_figures.py` import no other generator module and are imported by none. They are separate programs; the world writers run in the Amulet environment and hand over to the rest only through files. The photo scripts run Chunky as a subprocess.

## 6. Running it

From the repository root, main environment:

```
pip install -r requirements.txt
mkdir -p generator/images                                 # the --figure options expect it
python generator/make_city.py --city barcelona --map gotic256 --seed 0   # THE city: Roman town, whole map, pack settings (section 15)
python generator/gotic.py --selftest
python generator/gotic.py --figure 0                       # images/gotic_plan_s0.png
python generator/city.py --figure hills256 naples 0        # a plan for another town and map
python generator/city_build.py hills256 marseille 0        # builds/city_hills256_marseille_s0/
python generator/render.py generator/builds/city_hills256_marseille_s0
python generator/demo.py                                   # pygame window
python -m pytest -q                                        # fast tests; add -m slow for the rest
```

Amulet environment (Python 3.8, `pip install -r requirements-amulet.txt`):

```
python generator/write_world.py generator/worlds/<name> generator/builds/<tag>
```

The docstrings in the modules still show the coursework paths (`../../.venv/bin/python`, `../../Unit3/minecraft/venv/bin/python`); read them as "the main environment" and "the Amulet environment".

**Paths that still point outside this repository:**

- `TerrainFeatures.py` is the student's Unit 3 coursework module, copied unchanged beside `layers.py`. `layers.py` (frozen) adds the old Unit 3 folder to `sys.path`; that folder does not exist here, so Python finds the copy in `generator/` instead (the script folder, or `pythonpath = ["generator"]` in `pyproject.toml` under pytest). `layers.py` stubs `AmuletUtilities`, so the copy loads without Amulet.
- `export_layers.py` also needs Unit 3's `AmuletUtilities.py`, and `p0_check.py` needs Unit 3's `PathfindingUtilities.py`. Neither is in this repository.
- `write_world*.py` find the source world from `layers/<map>/meta.json`. For the course-world maps this is a path relative to the coursework folder (`Unit3/minecraft/maps/M1Original`); for the GDMC maps it is an absolute path on the student's machine. The worlds themselves are not in this repository. Point these paths at local copies before writing worlds from here.
- `gotic_stats.real`, `city_stats.py`, `furniture_photos.py` and `photos_v2.py` read `style_reference/` (OpenStreetMap extracts and photographs) one level above `generator/`; it is not in this repository yet. The `city_stats` self-test is skipped while it is missing.
- `holdout_figure.py` writes a LaTeX table to `../Report/chap4/`, the coursework report.

## 7. Frozen files

These files are the pre-registered experiment code. Their SHA-256 was recorded in the coursework `LOG.md` (D58, 26 November) and they are never edited; new behaviour goes in new files that import or copy them (as `city.py` and `landmarks.py` do).

| File | SHA-256 (first 12) |
|---|---|
| `generator/gotic.py` | `6dfeaf4d37a9` |
| `generator/gotic_stats.py` | `17ddb01014db` |
| `generator/layers.py` | `6111cf680467` |
| `generator/holdout.py` | `edc052ed55fd` |
| `generator/results/gotic_real.json` | `f35589c54180` |
| `generator/results/holdout.json` | `c178a96006a2` |

Check with `sha256sum generator/gotic.py generator/gotic_stats.py generator/layers.py generator/holdout.py generator/results/gotic_real.json generator/results/holdout.json`. For this reason `generator/` is excluded from `ruff` in `pyproject.toml`.

## 8. Planned, not yet built

The project aim (README) includes parts that are **not in the code yet**. They are listed here so the design above can be read against them.

- **Genetic algorithm with a language-model operator (planned; Jira epic MSCAI-3).** The genome would be the numeric style settings of a profile (`block_t`, `depth`, `frontage`, `square_area`, `floors`, `materials`, `pitched`, `drop`, ...). A language model would propose changed settings from the best parents, and the fitness would come from the judging panel. `city.plan` already takes a profile, so a GA would sit above it: profile → `city.plan` → `city_build` → render → judge.
- **Judging panel (planned; epic MSCAI-4).** Element-level program judges for houses and an inner loop now exist (section 12); the city-level panel does not. Two kinds of judge: program measures, of which the seven statistics in `gotic_stats.measure` and the `check()` functions already exist; and vision-language model judges scoring renders against photographs of the real town, with a human sample every few generations to test whether the model's top scores agree with people. The human check of the house judges is built (section 12, "Human check and feedback").
- **Aqueduct (MSCAI-20, now built; section 14).** `generator/aqueduct.py` plans and builds it; it is not yet called from `gotic_build.build`.
- **Stone bridges (planned).** River crossings are now one-cell streets with a low wall (`gotic_build.pave`) or plank bridges (`build.roads`). Stone bridges are not built.
- **Photographs to style settings (planned).** Profiles are now derived from OpenStreetMap statistics (`city_stats.derive`) and hand-chosen materials (`city_stats.STYLE`). Reading style settings from photographs is not built. The development cities in the README are Barcelona and Florence; there is no Florence profile yet (its city pack, section 10, has its layout still to measure). Split, the unseen test city, must not be used for tuning.

## 9. How a building is made

One function builds every house: `gotic_build.building`. It works on one plot of the plan, from rules; only the church, the arcade and the street furniture use designed shapes.

```mermaid
flowchart LR
    P["Plot from the plan<br/>floors, material, roof"] --> E["Classify each edge<br/>street / party / back"]
    E --> G["Level the ground<br/>median street height in front"]
    G --> S["Shell: ground floor 5, upper floors 4,<br/>trim bands, stone foundation"]
    S --> B["Front in bays of 3<br/>door, shop or barred windows"]
    B --> U["Upper floors: balcony + French window<br/>or window, sill, shutters"]
    U --> R["Roof: flat terrace (80%)<br/>or low hipped brick roof"]
    R --> C["Checks: known blocks,<br/>every door reachable"]
```

1. **Plot settings come from the plan** (`gotic.py`): floors drawn from the real city's distribution and smoothed towards neighbours (`heights`, `gotic.py:344`); wall material drawn from the city's list; roof pitched with probability `PITCHED`.
2. **Edges.** Each edge cell faces a street (front), another plot or the wall (party wall, left blank) or a courtyard (back, plain windows).
3. **Ground and shell.** The plot is levelled to the median height of the streets in front (`level`, cut and fill). Floors are 5 blocks (ground) and 4 (upper). Trim runs up to the ground floor and along each floor line; the wall material fills the rest; the foundation is carried down in stone.
4. **Front.** Each run of street wall is divided into bays, one window every 3 blocks with piers at both ends (`bays`). The door goes in the bay whose street is closest to ground level. Ground floor: shop windows or barred windows. Upper floors: a balcony with a French window, or a window with a sill and shutters. A balcony needs 3 clear street cells in front.
5. **Variety.** Per house, drawn from the seed: balcony share 30–90% (or none), shop front, shutters, one long first-floor balcony, sandstone or stone-brick trim.
6. **Roof** (`roof`): flat terrace with parapet, stair hut and chimney, or brick stairs rising two steps from every edge.

## 10. City packs

Goal: drop in any medieval city as a folder and generate a city in its style.

```
cities/<city>/
  city.json        name, centre (lat, lon), roman, wall rules, water source, style settings
  map/osm.json     OpenStreetMap extract; measured by city_stats.py into the layout settings
  photos/<asset_id>_<slug>/   photographs by asset (01_modern_map ... 30_old_photos), assets.csv credits
```

- **Layout settings** (core, forum, block size, plot depth and frontage, squares, floors, materials, pitched share) are measured from the map, as `generator/profiles/*.json` are today.
- **Style settings** (section 11) start from defaults and are evolved.
- **Photos do not become geometry.** They are used by the likeness judges, shown to the language model when it proposes settings, and used in the final human test. Geometry always comes from the rules and the settings.
- Split's pack is the held-out test city: never used for tuning.

**Built (MSCAI-23).** `cities/barcelona`, `cities/florence` and `cities/split` each hold a `city.json`: name, title, centre (with its source), `roman`, `layout`, `build` and `outer_wall` (empty = defaults), `held_out` (true for Split) and `photos`, the photo folder relative to a root. The photographs are not in the repository yet: the root is `$CITY_PHOTOS`, by default the coursework `style_reference/` folder. Barcelona's `layout` is a copy of `generator/profiles/barcelona.json`; Florence and Split have `"layout": "to measure"` (no profile exists for either).

`generator/citypack.py`: `load(city, for_tuning=False)` returns the pack, with `photos(asset_id)` giving each photo's path and credits from `assets.csv`; `profile(city)` returns the profile `city.plan` takes. Both raise `PermissionError` for Split when `for_tuning=True`, and `profile` raises `ValueError` while a layout is still to measure.

**Split measured for the final test (MSCAI-16, 18 Dec).** After the method was frozen (tag `method-freeze`), Split's layout was measured by the same rule (Peristyle centre, 400 m window; 325 buildings, 55 with levels, 15 squares): median block 402 m² (Barcelona 1,732, Florence 806), median floors 4 (6, 5), street share 0.26 (0.14, 0.23), direction entropy 3.77 (3.49, 3.69). Its `layout`, `house_targets` (nine photographs) and Roman wall settings are in `cities/split/city.json`. The guard is kept: `load("split", for_tuning=True)` still raises, and `page5.py` reads Split only with `--final`. Protocol and results: `results/README_split.md`.

**Scale (MSCAI-28).** Each pack has a `real_scale` section (layout, streets, build, aqueduct, and a `_source` note) that `citypack.load(city, scale="real")` lays over the pack, section by section; `scale="compact"` (the default of `citypack`, so the judging, the page-5 experiment and the held-out test read the packs as before) ignores it. `make_city` builds at real scale by default (section 16).

*Still planned:* move the photos and `map/osm.json` into the packs, fill `build` once MSCAI-21 moves the building constants into settings, and `outer_wall` from MSCAI-24.

## 11. Settings and the judge each affects

The layout settings are in the profile. The building and terrain settings are in `generator/style.py` (`DEFAULT_BUILD`, with a comment naming the judge each mainly affects); a profile may override any of them in an optional `build` section, merged by `style.build_settings` and passed as `gotic_build.build(..., settings=...)` (`city_build.py` does this). With the defaults the build is unchanged: `tests/test_build_settings.py` checks the block model's hash. The genome is everything in this table.

| Setting | Current value | Where | Judge mainly affected |
|---|---|---|---|
| Core size, forum size | 96 × 80, 24 × 18 | profile | Likeness, Narrative |
| Block area threshold | 2,500–6,000 | profile | Likeness |
| Plot depth, frontage | 16–24, 5–8 | profile | Likeness |
| Square sizes | 150–700 | profile | Functionality, Likeness |
| Floor distribution | real shares, 4–8 | profile | Likeness, Aesthetics |
| Materials, pitched-roof share | 5 materials, 0.2 | profile | Likeness, Aesthetics |
| Ground floor, storey height | 5, 4 | build: `ground_floor`, `storey` | Aesthetics |
| Bay spacing | 3 | build: `bay` | Aesthetics, Likeness |
| Balcony / shop / shutter / long-balcony shares | 0.8 any, 0.3–0.9, 0.7, 0.6, 0.4 | build: `balcony_chance`, `balcony_share`, `shop`, `shutters`, `long_balcony` | Likeness, Aesthetics |
| Roof steps | 2 | build: `roof_steps` | Aesthetics |
| Roman wall, tower height | 10, 14 (packs: 16, 24 Barcelona; 14, 20 Florence; 20, 24 Split); `make_city.py --wall-height N --tower-height N` overrides the pack for one run | build: `wall_h`, `tower_h` (MSCAI-25) | Narrative, Likeness |
| Street widths: lanes, Roman grid, gate lanes, cardo/decumanus, ring lane, connecting lanes | 2–3, 3, 3, 5, 3, 2 (packs: 4–5, 5, 5, 7, 4, 4) | pack `streets`: `lane_w`, `grid_w`, `gate_w`, `main_w`, `ring_w`, `link_w`; `city.plan(..., streets=)`, make_city only (MSCAI-25) | Functionality, Likeness |
| Block scale (multiplies the block area threshold) | 1 (packs: 2.5 Barcelona, 2 Florence, 2 Split) | pack `streets.block_scale` (MSCAI-25) | Likeness |
| Roman D-shaped towers, gate towers, wall walk | off, off, off (packs: square/round, on, on) | build: `tower_round`, `gate_towers`, `wall_walk` (MSCAI-11, section 15) | Likeness, Narrative |
| Lamp spacing | 8 | build: `lamp_every` | Functionality (light at night) |
| Street smoothing radius, maximum step, clearance | 2 (5 × 5), 1, 4 | build: `street_smooth`, `street_step`, `street_clear` | Adaptability, Functionality |
| Plot levels (terraces), foundation (cut-fill or plinth), street stairs | 1, cut-fill, none | build: `plot_levels`, `foundation`, `street_stairs` | Adaptability |
| Growth radius, softness | none (survey: 95, 0.15) | profile: `growth_radius`, `growth_soft` (MSCAI-24) | Narrative, Adaptability |
| Outer wall: height, tower height, tower spacing, distance from houses, follow water, keep Roman wall | off in every pack (`outer_wall.enabled` false); when on 9, 13, 24, 4, yes, yes | `outer_wall.DEFAULTS` (MSCAI-24) | Narrative, Likeness, Adaptability |
| Aqueduct: enabled, gradient (cells per block of fall), highest arch, pier spacing, least distance of the source from the town | yes, 4, 20, 4, 30 (packs: source 60) | `aqueduct.DEFAULTS` (MSCAI-20); pack `aqueduct.source_distance` (MSCAI-25, survey `aqueduct.py --survey-distance`, `generator/results/aqueduct_roman_distance.csv`) | Narrative, Likeness, Adaptability |
| Aqueduct town: whole built area, or the Roman wall zone (medieval plots on the route cleared) | `city` (packs: `roman`) | `aqueduct.DEFAULTS["town"]`, pack `aqueduct.town` (MSCAI-20) | Narrative, Adaptability |

**Streets wide enough for a car (MSCAI-25).** The real lanes are 2–3 m wide (OSM width tags, Barcelona median 2), which at 1 block = 1 m is too narrow to walk comfortably in Minecraft. The pack's `streets` section widens every lane to at least 4 blocks (a car of about 2 m with room each side) and scales the block area threshold so the street share stays near the real one: with lanes about twice the real width, blocks are about twice the real area. Measured on gotic256, hills256, gdmc23_01, gdmc22m_01 and gdmc24_03, seeds 0–1, blocks outside the Roman wall (at least 30 cells, edge blocks included): Barcelona median block 2,005 → 3,475 m² (real 1,732), street share outside the wall 0.150 → 0.134 (real 0.143); Florence 1,042 → 1,792 m² (real 806), share 0.178 → 0.196 (real 0.226). Street cells narrower than 4 fall from about 66–69% to 1–1.5% (map edges and paved slivers). Where a widened gate lane or connecting road crosses water, the bridge is 3 wide (`city.road_w`): gotic's one-cell bridge joins only corner to corner where the path turns, and with the wider lanes a market stall could stand at the bridge head and cut the crossing (Barcelona gdmc22v_02: doors reached 89 of 159 before the fix, 176 of 177 after). Split takes Florence's values, set without measuring Split. `city.plan(..., streets=None)`, which page 5 and the frozen experiment use, is unchanged byte for byte (`city.py --selftest`; the page-5 plot lists for the three cities hashed before and after). Figure: `docs/img/streets_before_after_barcelona.png` (`make_city.py --figure-streets`).

**Wall height (MSCAI-25).** The pack heights are a visual choice relative to the houses (5–8 storeys of about 4 m), not a measurement: the Roman walls were about 8.5–10 m high (docs/roman_town.md), but the Roman core is at about a quarter of real scale, so a 10-block wall looked low beside six-storey houses.

**Terrain.** Streets follow the ground: `street_heights` only removes one-block bumps (5 × 5 median) and raises cells so no step exceeds 1, so streets stay walkable. By default each plot is levelled to one height (`level`, cut and fill), which is where most earth is moved on a slope. Three settings (MSCAI-22) keep hill towns hilly:

- `plot_levels` 2 or 3: the plot is split along its slope into terraces (`terraces`), each levelled on its own; floors and roof step with the ground. The door's terrace stays at the street level, and a terrace with a street front goes no lower than one block below that street, so balconies stay out of the walking space. A wall closes each step.
- `foundation: "plinth"`: no dirt under the floor; the stone walls already carried down round the plot form the plinth, and the space inside is left as it was.
- `street_stairs`: stone-brick stairs, tall side uphill, replace the paving where a street cell is one above a single lower neighbour (`street_stairs`); the feet and head cells above stay clear.

`gotic_build.earthworks` measures a build: blocks cut, dirt filled, and stone placed under plot floors (counted apart). On hills256, seed 14: default 70,113 cut and 314,542 fill; plinth with three terraces 49,920 cut and 112,700 fill (the rest is courtyards), with every door at street level and the same number of doors on the largest walkable area (169 of 325). `metrics.terrain_moved` is not used: it is computed from a village plan, not from a build.

## 12. Element-level judging (two loops)

After QDAIF, applied at two scales (MSCAI-23).

```mermaid
flowchart TB
    subgraph Inner["Inner loops: one per element type"]
        direction LR
        EG["Element genome<br/>(house, street, square, church,<br/>wall, bridge, aqueduct)"] --> EB["Build the element alone"] --> ER["Render + measure"]
        ER --> EJ["Element judges<br/>program measures + likeness to that asset's photos"]
        EJ --> EL["Language model proposes<br/>new element settings"] --> EG
    end
    Inner --> O["Outer loop: whole city from passing elements"]
    O --> P["Five-judge panel<br/>Adaptability, Functionality, Narrative, Aesthetics, Likeness"]
    P --> L["Language model proposes new city settings"] --> O
    P -.-> H["Person checks a sample every few generations"]
    EJ -.-> HR["Person rates houses blind<br/>(built for houses: human.py)"]
    HR -.->|"judge weights"| EJ
```

- Elements are cheap to build and render, so many more variations can be judged than whole cities.
- Element judges give specific comments ("balconies too regular"), which tell the language model which setting to change.
- The city-level panel stays, because good parts can make a poor whole (for example a monotonous street); the final verdict is always at city level.
- Judges are pluggable: program-measure judges work now; vision-language judges are added when the model is chosen.

**Built (MSCAI-23): the inner loop for houses**, in `generator/judging/`:

| File | What it does |
|---|---|
| `elements.py` | `plot_context(state, pid, profile, photos, targets)` prepares one plot of a plan (street heights, paved area, the pack's `house_targets`); `build_house(ctx, genome)` builds that house alone with `gotic_build.building`. House genome (`GENES`, 13 genes): floors, `ground_floor`, `storey`, `bay`, balcony share, long balcony, shop, shutters, trim, `lamp_every`, `roof_steps`, `plot_levels`, `foundation`. It goes in through building()'s `settings` argument (`elements.settings`): each share in `style.DEFAULT_BUILD` becomes 0 or 1 and the balcony range a single value, so one genome is one house. Only the trim has no setting; `GenomeRNG` answers that one draw. `default_genome(ctx)` is the house the default settings describe (shares above one half on, balcony share 0.6, floors as planned). `toy_state()` is a flat 32 × 32 map with one plot, for fast tests. |
| `judges.py` | `Judge` protocol, `score(element) -> {"score": 0-10 or None, "reason"}`. Each program judge measures the block model and scores it by a smooth (Gaussian) distance from a target, so a better house always scores higher. Quality judges: `ProportionJudge` (floors against the real floor shares; ground-floor and storey height; height against frontage), `RhythmJudge` (mean distance between windows along each straight run against the target bay; distinct window/balcony layouts over the upper floors against a target share), `FeaturesJudge` (measured share of upper windows with a balcony; shop front, shutters and long balcony scored by how common they are in the real city), `LightJudge` (Minecraft light level on each street cell in front of the façade from the house's own torches, capped at the target level; torches closer than 4 cells of front lower it). Gate judges: `DoorJudge`, `WalkJudge` (street cells within 2 of the façade still walkable), `EarthJudge` (earth cut and filled per plot cell). `LikenessJudge` is a stub for a vision judge. The panel score (`mean_score`) is the mean of the quality judges times score/10 of each gate. |
| `loop.py` | Population of house genomes, panel score, elites kept, children from an `Operator`: `RandomMutation` (uniform crossover, then each gene stepped by one, flipped or redrawn with probability 0.3), or `LLMOperator` (LMX prompt; needs an injected client). One row per generation in `results/elements_houses.csv`, with the default genome's score and each judge's score of the best house. The plan comes from `--plan-seed` (default 0) and every house is built with build seed 0, so runs with different `--seed` search the same plot and a genome always has the same score. Refuses Split. |
| `figures.py` | Draws `docs/img/house_loop.png`, `house_judges.png` and `house_facades.png` from the CSV. |

**Targets.** `cities/barcelona/city.json` holds `house_targets`, read by eye from the five photographs of asset `09_facades`: ground floor 5.5 blocks, storey 4, one window every 3, balconies on 85% of upper windows, long first-floor balcony 30% of houses, shop fronts 80%, shutters 60%, half the upper floors with a distinct window/balcony layout, light level 8 on the street. Floor shares come from the profile (OpenStreetMap, 785 buildings). These targets are estimates from five photographs and should be checked against more.

**Reward hacking (QDAIF).** The first version averaged all judges, so door, walk and earth (about 10 for any house) kept a house with one floor or no windows near 6. The gates now multiply the score instead. `tests/test_judging.py` checks that a one-floor house, a house with its windows walled up and a house with one window per run all score well below the default, and that torches every 3 cells score lower than every 8.

**Results (MSCAI-23, v2 judges).** Barcelona, gotic256, plan seed 0, plot 24 (a short, stepped street front of 8 cells in runs of 1–3), population 12, 15 generations, seeds 0–2 (`results/elements_houses.csv`; the first version's rows are in `results/elements_houses_v1.csv`):

| | seed 0 | seed 1 | seed 2 |
|---|---|---|---|
| default genome | 3.66 | 3.66 | 3.66 |
| generation 0: best / mean | 5.06 / 3.28 | 5.06 / 3.45 | 4.96 / 3.58 |
| generation 14: best / mean | 7.38 / 6.88 | 7.38 / 6.54 | 7.38 / 6.37 |

![Best and mean panel score per generation](img/house_loop.png)

![Each judge's score, default against best](img/house_judges.png)

![The default and the best house seen from the street](img/house_facades.png)

- All three seeds reach the same best score, 7.38, with balconies on nearly every window, a long first-floor balcony, shop front, shutters and a torch every 4–5 cells. 300 random genomes reached at most 6.97 (median 3.42), so the loop beats random search with about half the evaluations on this plot. The gap to the default holds when the same houses are built with build seeds 1–4 (default 3.64–4.46, the three winners 6.50–7.38).
- Light gives the largest single gain: with `lamp_every` 8 no torch lands on runs of 1–3 cells, so the default house has none (the run length, not the bracket fault, is the cause on this plot). On longer fronts the bracket fault does remove torches: on the toy plot a long balcony's bracket replaces the only torch, and the light judge reports it ("1 torch replaced by balcony brackets") rather than `gotic_build` being changed here.
- Some genes do nothing on plot 24: `roof_steps` (flat roof, and no judge reads it), `bay` (every run is 1–3 cells, so each run gets one window whatever the bay) and `plot_levels` / `foundation` (the plot is nearly flat; earth 9.55 for every house). A plot with a long straight front and a slope would exercise them.
- Generation 0's best is already above the default: the default is a weak starting point on this plot, mainly because of light.

**First version (v1 judges).** On the same plot the best house scored 7.26 in generation 0 and nothing higher was found, by the loop or by a grid: door and variety were 10 for nearly every house and light was 0 for all. The v1 light judge also found the fault in `gotic_build.building` described above: a long balcony's bracket is placed on the street torch's block and replaces it (left for MSCAI-21, which owns that file).

### Human check and feedback (MSCAI-26, Barcelona only)

One person rates houses blind, and the ratings are used twice: to check the panel, and as feedback to the search. Code: `generator/judging/human.py`, `tools/viewer/rate.html` (with `rate.js` and `blocks.js`, the loader shared with the build viewer) and `tools/rate_server.py`.

| Step | Command | What it does | Writes |
|---|---|---|---|
| Sample | `human.py sample` | 40 houses, each built alone on a different plot from page 5's 69 unseen test plots: 8 with the starting settings, the 3 evolved genomes of page 5 (3 plots each), and 23 spread evenly over the panel's score range, chosen from the generation-best genomes of the page-5 searches and 60 random genomes (all choices seeded, seed 26). Shuffled; the page sees only an opaque id and the blocks. | `results/human_sample_barcelona_round1.csv` (genome, plot, source, every judge's score: never read by the page); `tools/viewer/rate/round1/` (`index.json`, per house `<id>.json` + `.bin.gz` in the viewer's format cropped to the plot and 6 cells of street, and a front-view `.png`) |
| Rate | `tools/rate_server.py`, or the page on GitHub Pages | One house at a time in 3D (drag to orbit) or as a picture, beside a strip of reference photographs of Barcelona for that kind of item (`human.py photos`: up to 4 per kind from the city's photo assets, only CC BY, CC BY-SA or public domain, at most 1200 px, with caption and credit; click to enlarge). Two 7-point Likert questions with every point labelled: Q1 likeness to the Barcelona in the photographs (1 Not at all … 7 Exactly like it) and Q2 quality as part of a city (1 Very poor … 7 Excellent); optional note; an item is rated when both are answered; kept in the browser's localStorage per set version. "Save" posts the CSV to the local server, which checks it, writes it and runs the next step in a background thread; the page polls `GET /status` and shows the summary. On GitHub Pages "Download ratings" gives the file to put in `results/`. | `results/human_ratings_barcelona_round1.csv` (`id,type,likeness,quality,note`) |
| Fit | `human.py fit` (part of `feedback`) | Spearman rank correlation of the likeness and the quality answers with the panel and with each judge, 95% bootstrap interval (2000 resamples). Weights on the four quality judges fitted to the likeness answers (the judges measure likeness to the photographs' targets; a fit to quality is reported for information and not used) by non-negative least squares on the Likert value on gate × judge score with a free intercept (the person's scale does not matter), normalised to sum 1; leave-one-out RMSE against equal weights given the same free intercept and scale. Judges with weight under 0.05 and no positive correlation are flagged with their targets; notes are grouped by the judge they mention. Targets are never changed. | `results/human_check_barcelona.json/.md`; `"judge_weights"` in `cities/barcelona/city.json` |
| Evolve | `human.py evolve` (part of `feedback`) | The page-5 search again (same 6 training plots, seeds 0–2, 20 generations, population 12) with the human-weighted panel (`judges.mean_score(results, weights)`: weighted mean of the quality judges, gates still multiply). Round-1 and round-2 genomes on the same 69 unseen plots, under the equal and the human-weighted panel (Wilcoxon signed-rank). Then a blind round-2 set: 10 unseen plots not shown in round 1, each with the round-1 and the round-2 genome of the same seed. | `results/human_evolution_seeds_barcelona_round2.csv`, `human_unseen_plots_barcelona_round2.csv`, `human_round2_barcelona.json/.md`, `human_sample_barcelona_round2.csv`; `tools/viewer/rate/round2/` |
| Compare | `human.py compare` | The person's round-2 ratings: likeness and quality of round-1 against round-2 houses (medians and means), Wilcoxon paired by plot. | `results/human_compare_barcelona_round2.json/.md` |
| Other parts | `human.py sample-elements`, then `human.py elements` | No evolution loop. 46 items from `make_city.py` builds of Barcelona on six unseen maps (seed 0): 8 each of bridges, squares, walls and gates, street stretches and aqueduct stretches, cropped square with their surroundings, and 6 whole-city views (128 × 128 around the Roman town). The page has one tab per kind. `elements` gives per kind and question the median and the count of each answer 1–7, the notes, the Spearman correlation with a program measure (bridge span, square area, wall height, street width, aqueduct height above ground, built share of the map) and a "what to change" list from the lowest-rated items; no setting is changed. Churches are not in the set: `make_city` builds have none. Fault in the rated set (MSCAI-27): the aqueduct's windows were centred on any cell of the aqueduct stage, which includes the fountain, a 5 × 5 pool in a square fed by a buried conduit that sets no blocks; each map's third window fell on the fountain alone, so 5 of the 8 aqueduct items (e07, e18, e19, e38, e44) show no aqueduct and a sixth (e13) shows the channel's source end. The rated set is kept, as its ratings refer to it. The sampler now takes aqueduct windows on the channel only (fountain patch removed, aqueduct status `ok`, at least 12 channel cells in the window) and writes to a new set, `elements2`, for a later round. `human.py reexport` writes the blocks of the rated sets again after a viewer-format change, keeping ids, crops and `index.json`. | `tools/viewer/rate/elements/`, `results/human_sample_barcelona_elements.csv`; `results/human_ratings_barcelona_elements.csv` (ratings) and `.json/.md` (summary) |

- `judge_weights` is read only by `human.py evolve`. `loop.py` and `page5.py` do not read it, and `mean_score` without weights is the same expression as before, so every earlier result is reproducible: `page5.py` re-run after this change gave byte-identical `page5_plots.csv`, `evolution_seeds.csv`, `evolution.csv`, `unseen_plots.csv` and `unseen.csv`.
- Round-1 files are never overwritten by round 2 (`_round2` names). Split and Florence are not read.
- `tests/test_human.py` runs the whole path with a simulated rater (the panel with the rhythm judge at weight 0.7, rescaled, plus noise; written under other file names in a temporary folder): answers rounded to the 7-point scale; the fit recovers rhythm as the largest weight (0.65–0.71 in the checks), and round 2, the round-2 set and the comparison run on a short setting.

*Still planned:* vision-language likeness judges and renders of single elements, a language-model client for `LLMOperator`, other element types (street, square, church, wall, bridge, aqueduct), and passing the elements that pass into the outer, whole-city loop.

## 13. The medieval outer wall

**Optional, off by default (MSCAI-11).** The student wants the wall only round the Roman town and the city over the whole map, so every city pack has `"outer_wall": {"enabled": false}` and no growth limit. `outer_wall.py` and `growth_radius` stay as options; set `enabled` to true in a pack to build the wall with `make_city.py` (section 15).

Today only the Roman wall round the core is built (`roman_wall`). The medieval wall (MSCAI-24), following how Barcelona (13th century, along the Rambla) and Florence (1333) grew:

1. Grow the medieval city outwards from the Roman town.
2. Take the outline of the built-up area, padded by a set distance and smoothed.
3. Route the wall along it by least-cost search over the terrain (A*), with a cost that prefers high ground and riverbanks.
4. Towers every N blocks; gates where the main lanes cross the wall.
5. Optionally remove the Roman wall or keep fragments inside the city.

**Now built (MSCAI-24): `generator/outer_wall.py`.** `plan_wall(P, settings)` returns wall, tower and gate masks, the ordered wall lines and a summary; `build_wall(m, P, hs, masks, settings, rng)` writes them into the block model; `apply(m, P, hs, settings=None, seed=0)` does both and is meant to be called at the end of `gotic_build.build`. Settings and defaults are in `outer_wall.DEFAULTS` (section 11).

- **Outline:** plots, squares and the Roman wall zone, padded by `distance + 1` (so `distance` blocks stay clear), closed (radius 6) so narrow rivers and gaps do not cut into the town, holes filled; the inner boundary is traced in order. Streets are left out of the outline so that lanes cross it and get gates.
- **Route:** waypoints every 20 outline cells joined by A* (`outer_wall.astar`, Manhattan heuristic scaled by the least step cost). Step cost: low on the outline, lower on ridges and on banks (`follow_water`), high on steep ground and in water, very high inside the town; plots, squares and the Roman wall cannot be entered. The wall is one cell wide and 4-connected. Open ends are carried onto the map edge.
- **Gates** wherever the line crosses a street (opening 3 high with a lintel); **towers** every `tower_spacing` cells and at turns of 60° or more, kept 4 cells from gates. The wall stands on the ground of each column; in water it rises from the bed and its height counts from the water surface (a sea or river wall). `keep_roman: false` removes the Roman wall.
- **Limit:** the planners fill most of a 256 x 256 map, so the padded town reaches the map edge on every map. On the 32 maps that plan (seed 0), the wall is never a closed ring: it comes out as 3 to 8 arcs between edge points ("open at edge"), 26 maps get no gate at all (the lanes leave through the open stretches), `flat` gets no wall, and on most maps where the town meets a lake or the sea part of the wall stands in the water. On `gotic256` seed 14 it is 365 cells in 6 arcs, 0 gates, 22 towers. A closed ring with gates needs a town that stops growing before the map edge (a growth limit in the planner) or a larger map. The fast tests use a small synthetic town, where the wall is a closed ring with four gates.

![Outer wall on gdmc23_04, seed 0](img/outer_wall_example.png)

`python3 generator/outer_wall.py --figure gdmc23_04 0` makes this figure (wall red, towers black, gates yellow). It is one of the more favourable maps (3 arcs, 4 gates); most maps look like `gotic256`, with short arcs round unbuilt pockets near the edge.

**Growth limit (MSCAI-24).** With `growth_radius` set in the profile (section 3, City plan) the town stops short of the map edge, and the wall closes. `python3 generator/outer_wall.py --survey` plans Barcelona, seed 0, with radius 95 and softness 0.15 on every map `city_runs.py` uses and writes `generator/results/outer_wall_growth.csv`. Of the 35 maps, 33 plan (`gdmc24_a` and `steep` have no site for the core even at 50%, as without the limit). The wall is a closed ring on 32 of the 33 and a closed ring with at least three gates on 31. The exceptions: `river` (128 × 128) has no core site far enough from the edge, falls back to the usual margin and its wall stays open at the edge (3 gates); `gdmc24_05` closes with 2 gates. `gdmc24_11` has 12 gates because its lanes wind across the wall line. No change to `outer_wall.py`'s routing was needed. Radius 80, 90, 100 and 110 were also tried (on the 32 maps without `full`): 29, 30, 30 and 31 closed rings with at least three gates; 95 was kept as the middle of the 90 to 100 range, which leaves more open country than 110.

| Without the limit (`gotic256`, seed 0) | With radius 95 (same map and seed) |
|---|---|
| ![no growth limit](img/growth_before_gotic256.png) | ![radius 95](img/walled_city_gotic256.png) |

![hills256, radius 95](img/walled_city_hills256.png) ![lakes256, radius 95](img/walled_city_lakes256.png)

`python3 generator/outer_wall.py --figure MAP 0 barcelona 95` makes these figures. The core is often not at the map centre (it is placed on the flattest site), so on one side the town is cut by the edge margin rather than the radius, as on `hills256`.

**Florence measured (17 Dec).** `city_stats.py` now includes Florence (centre Piazza della Repubblica, 600 m window). From 978 OpenStreetMap buildings (333 with levels, 34 squares): median block 806 m² (Barcelona 1,732), median floors 5 (6), street share 0.23 (0.14), direction entropy 3.69 (3.49). `profiles/florence.json` is derived from these by the same rule as the other towns and copied into `cities/florence/city.json`. Materials and pitched-roof share (0.9) are descriptive, from the mood-board photos. The OSM extracts for Barcelona and Florence are now in `style_reference/` (ODbL), so the `city_stats` self-test runs.

![Barcelona and Florence profiles on the same map](img/barcelona_vs_florence_gdmc23_04.png)

## 14. Aqueduct

*At real scale (MSCAI-28) the packs use the settings `profile` "grand" and `reservoir` (section 16): a cell-only route, a straight fall from a reservoir on high ground, and a long high arcade. What follows is the compact aqueduct, still the default of `aqueduct.py`.*

**Built (MSCAI-20): `generator/aqueduct.py`.** It follows the pattern of the outer wall. `plan(P, settings, hs, surf, busy)` returns the route, the conduit and a summary. `build(m, P, plan, settings, rng)` writes them into the block model. `apply(m, P, hs, settings=None, seed=0)` does both. It records a status in `m.log["aqueduct"]` and never raises when there is no site. `gotic_build.build(..., aqueduct={})` calls it after the outer wall and before the furniture.

The elevated aqueduct ends at a castellum (distribution tank) at the edge of the town, and a buried conduit carries the water from there to a fountain in a square. This is Roman practice. The first version ran the elevated channel all the way to the forum. Inside the Roman core every way to the forum is a street, and streets get no piers, so the channel ran along streets with nothing under it (51 cells on `gotic256`, up to 108 on other maps). That could not stand.

- **Source.** Any dry cell at least `source_distance` cells from the town (plots, squares and the Roman wall zone) and 4 cells from the map edge. The channel starts 3 blocks above the ground there. All such cells seed one search. Each has a start cost of 2 per block below the highest candidate, so the highest source that can still reach the town is taken.
- **Route.** The search uses A* over states (x, z, channel height, cells since the last fall, street run). The channel stays level or falls one block, and it may fall again only after `gradient` cells. It therefore never rises.
  - Step cost: 1, plus 0.1 per block of arch above 2, 0.6 per block of cutting or tunnel, 15 to cut through a wall, 2 over water and 0.5 on or beside a street.
  - Cells that cannot be entered: plots and the cells next to them (where the side walls of the trough would stand), towers, and a church.
  - Height limits: the channel stays within `max_height` above the ground and 8 below it, and at least 2 above water.
  - On and beside streets, the channel is either at least 7 above the street (with a clear opening of 4) or buried under the paving.
  - An elevated channel may stand over at most 2 street cells in a row (`SPAN`): one arch across a lane, with its piers off the street. It cannot run along a street.
  - Heuristic: the larger of the BFS distance to the nearest castellum cell and the steps needed to fall to `max_height` above the highest castellum cell. It is admissible. It is weighted by 1.5 (`WEIGHT`), and the search stops after 3 million expansions (`MAX_EXPAND`).
- **Castellum (goal).** The centre of a 3 × 3 patch of open ground: not a street or beside one, not a square, plot, cell beside a plot, water or wall. It lies within 8 cells (`CASTELLUM`) of the town. The water must arrive at least one block above both the castellum's ground and the fountain's ground, so the conduit always runs downhill overall. The outer wall is planned again from `m.log["outer_wall"]["settings"]` so that the route can pass through it.
- **Conduit and fountain.** The conduit is the shortest 4-connected path (BFS) from the castellum to a fountain cell, under streets and open ground but never under plots, towers or water. It writes no blocks. A fountain cell is a square cell (not street) with a 5 × 5 square round it, at least 2 cells from any plot. The margin keeps a 2-wide way for walkers past the basin to every door on the square.
- **Build.**
  - The water runs in a 1-wide trough with a stone-brick floor and side walls.
  - Under the trough: a solid wall where the channel is 1–2 above the ground; where it is 3 or more above, piers every `arch_spacing` cells with an arch crown between them and upside-down stone-brick stairs beside each pier; a covered channel where it is at or below the ground.
  - There are no piers or stairs on or beside streets.
  - The castellum is a 3 × 3 stone-brick tank house round the last cell, with a stone-slab roof.
  - The fountain is a 5 × 5 basin: a stone-brick rim, water, and a spout with water on top in the middle.
  - Only `PALETTE` blocks are used.

Settings are in `aqueduct.DEFAULTS` (section 11): `enabled`, `gradient` 4, `max_height` 20, `arch_spacing` 4, `source_distance` 30.

![Aqueduct on gotic256, seed 0, radius 95](img/aqueduct_gotic256.png)

`python3 generator/aqueduct.py --figure gotic256 0 95` makes this figure. It is the Barcelona profile with the growth limit and the outer wall. The elevated part is 23 cells, falls 3 blocks and stands at most 3 above the ground (1 cell on an arch, the rest on a solid wall). It ends at a castellum east of the town, outside the outer wall. A buried conduit of 109 cells (dotted) runs from there to a fountain on the forum, 6 blocks below the castellum's water. On the right is the side elevation.

![hills256, seed 0, no growth limit: no aqueduct](img/aqueduct_hills256.png)

`python3 generator/aqueduct.py --figure hills256 0` (no growth limit) finds no route. The town fills the map, and the 352 source cells cannot reach a castellum under the falling rules. The search proves this in 94,000 expansions.

**Survey.** `python3 generator/aqueduct.py --survey` plans Barcelona, seed 0, radius 95 on every map and writes `generator/results/aqueduct_survey.csv`.

- Of 35 maps, 33 plan and **28 get an aqueduct** (27 with the first version).
- No aqueduct on the others:
  - `flat`: no high ground.
  - `gdmc24_04`, `gdmc24_c`, `west256`: no square with room for a fountain 2 cells from the plots (these three had one before the margin was added).
  - `gdmc23_03`: search limit reached.
  - `gdmc24_a`, `steep`: no plan.
- Four of the five maps that reached the search limit before now get an aqueduct.
- Over the 28 routes (median, range), with the first version in brackets:
  - elevated length 23 cells (23–60) [117 (34–169)]
  - highest arch 4.5 (3–20) [9 (3–17)]
  - fall 5 blocks (0–7) [6 (1–25)]
  - cells over streets 0 (0–0) [41 (0–108)]
  - longest elevated run along a street or beside one: 0 cells on every map
  - conduit 139 cells (29–193)
  - head from castellum water to fountain ground 7.5 blocks (1–74)
  - search time 0.9 s (0.6–7.4 s) [13 s (1–59 s)]
- Walkers: with the aqueduct, `gotic_build.door_reach` is the same as without it on all 33 planned maps (for example `gdmc24_03` 58 of 68 doors in both cases). The first version lowered it to 52 of 68 there. `tests/test_aqueduct.py` checks `gdmc24_03`.

**Limits.**

- The elevated part is short. A source must be `source_distance` (30) cells from the town and the castellum is within 8 of it, so the shortest route is 23 cells, and the search usually takes it. On `gotic256` this is a low wall with one arch cell. A grander aqueduct would need a longer `source_distance` or a cost for a low source.
- On three maps (`gdmc23_05`, `lakes256`, `river`) the elevated channel is level (fall 0). The conduit still falls to the fountain.
- The conduit writes no blocks: it is not shown in Minecraft, and nothing checks it against cellars.
- The 2-cell margin round the fountain costs three maps their aqueduct.
- Weighted A* is not guaranteed optimal. `gdmc23_03` may or may not have a route.
- Only one aqueduct per town. Sources are not tied to springs or water.
- The build has not been rendered in Minecraft.

### Aqueduct for the Roman town (`"town": "roman"`, the pack default)

Historically the aqueduct served the Roman colony, and the medieval city later grew round it and over it. With no growth limit (`make_city.py`, section 15) the medieval city fills the map, so the old rule (source 30 cells from any plot, castellum within 8 cells of any plot) seldom finds a site. The setting `town` (`aqueduct.DEFAULTS`, default `"city"`, the old behaviour) chooses what "the town" is. The Barcelona and Florence packs set `"aqueduct": {"town": "roman"}`, and `make_city.make` uses it for any pack that does not set `town`:

- **Town.** The Roman wall zone (`st.walled`: the grid, the wall and its towers), not the whole built area. With no Roman zone (an organic core) the setting falls back to `"city"`.
- **Source.** High ground at least `source_distance` (30) cells from the Roman wall zone, as before otherwise. It may lie among medieval plots.
- **Route.** The street-side rule (high enough for a clear arch, or buried) also holds on cleared medieval cells beside a street. The route may not enter the Roman wall zone, touch a Roman house (or the cell beside it), a tower or a church. Medieval plots, and the cells beside them, may be crossed at an extra cost of 3 a cell (`PLOT`), as if the aqueduct had come first. All other rules are unchanged: the channel never rises, falls at most 1 block per `gradient` cells, and crosses at most 2 street cells in a row when raised (`SPAN`).
- **Castellum.** Outside the Roman wall, within 8 cells of it, on a 3 × 3 patch that is not a street or beside one, not a square and not water. It may stand on a medieval plot. The search first takes only castellum cells within 12 cells (`GATE_NEAR`) of a Roman gate; if none can be reached, any castellum cell by the wall.
- **Conduit.** The buried conduit (no blocks) runs to the fountain on the forum as before. It may pass under medieval plots, as the medieval city was built over the Roman conduits, but never under Roman houses.
- **Plots cleared.** `aqueduct.prepare(P, settings, hs)` plans the aqueduct before the build and returns a copy of the plan in which every medieval plot that has a cell on, or one cell beside, the route or the castellum's 3 × 3 is set to 0 (open ground). `make_city.make` calls it when the pack's `town` is `"roman"`, and `aqueduct.apply` then builds this plan instead of planning again. The houses are built only for the plots that remain, so `gotic_build.check` (a door at street level for every built plot) still passes, and no house stands under or beside the arcade. `make_city` reports the number in `plots_removed`.

`python3 generator/aqueduct.py --survey-roman` plans the Barcelona and Florence packs, seed 0, as `make_city.py` does (no growth limit, streets at the pack's build settings) on `gotic256`, `hills256` and the 27 GDMC maps, with `town` `"city"` (before) and `"roman"` (after), and writes `generator/results/aqueduct_roman_survey.csv`. Plan only: the ground is the terrain, not the built surface that `gotic_build.build` passes, so "before" may differ slightly from a full build.

| | Barcelona before | Barcelona after | Florence before | Florence after |
|---|---|---|---|---|
| Maps with an aqueduct (of 29) | 4 | 28 | 3 | 28 |
| No aqueduct: no route / no high ground / no castellum site / no plan | 16 / 6 / 2 / 1 | 0 / 0 / 0 / 1 | 10 / 12 / 3 / 1 | 0 / 0 / 0 / 1 |
| Elevated length, cells: median (range) | 175 (149–184) | 24 (23–65) | 185 (139–246) | 24 (23–61) |
| Cells on arches (3 or more above the ground) | 155.5 (16–168) | 8 (1–59) | 139 (1–246) | 4.5 (1–51) |
| Highest arch, blocks | 8 (6–8) | 4 (3–16) | 7 (3–8) | 3 (3–17) |
| Castellum within 12 cells of a Roman gate | — | 28 | — | 28 |
| Medieval plots removed: median (range), total | 0 | 4 (1–5), 102 | 0 | 4 (1–6), 94 |
| Conduit to the forum fountain, cells | 48 (19–85) | 44 (8–120) | 19 (16–165) | 58 (18–120) |

"No plan" is `gdmc24_a` (no site for the Roman core). Before, Barcelona had an aqueduct on `gotic256`, `gdmc24_01`, `gdmc24_09` and `gdmc24_11`; Florence on `gdmc24_01`, `gdmc24_11` and `gdmc24_b`. The long "before" routes are long because the source had to be 30 cells from the edge of a city that fills the map.

| gotic256 (Barcelona) | hills256 (Barcelona; no aqueduct before) |
|---|---|
| ![gotic256](img/aqueduct_roman_gotic256.png) | ![hills256](img/aqueduct_roman_hills256.png) |

`python3 generator/aqueduct.py --figure-roman barcelona gotic256` (and `hills256`) draws the plan after the plots are cleared, with the route coloured by height above the ground, and the side elevation. On `gotic256` the aqueduct is 23 cells from open ground west of the town to a castellum by the west gate (4 plots removed); on `hills256` it is 24 cells down the hill north of the town, falling 6 blocks on 21 arch cells (5 plots removed). `make_city.py --city barcelona --map gotic256` builds it with `gotic_build.check` passing.

**Limits of the Roman mode.** The elevated part is short: the search takes the nearest source 30 cells from the wall (as with the old mode, see above). Plots are removed whole, not cut. The outer wall (off in every pack) is not planned round the aqueduct when both are on. `make_city.make` takes `"town": "roman"` unless the pack's `aqueduct` section says otherwise, so a pack with `"aqueduct": {}` (Split) gets the same behaviour; a pack can set `"town": "city"` for the old one. The castellum always stands on a cleared medieval plot, as streets and squares are kept clear. Routes are planned on the terrain; courtyard cells under the route and its margin are no longer levelled by the build, so the built ground matches the planned ground (checked on gotic256).

## 15. Roman town first, city over the whole map (MSCAI-11)

*This section describes the compact scale (now `--scale compact`). Section 16 gives the real-scale town, wall, squares, bridges and aqueduct.*

What a Roman colony looked like, with measures, sources and the settings taken from them: [`docs/roman_town.md`](roman_town.md).

**One entry point.** `python3 generator/make_city.py --city barcelona --map gotic256 --seed 0` builds "the city" for a pack and a map and saves it to `generator/builds/make_<city>_<map>_s<seed>/` (`build.save`), printing a summary. In order: `city.plan` with the pack's layout places the Roman town (grid, cardo and decumanus, forum, wall, towers, four gates) and then grows the medieval city over the whole map (no growth limit); `gotic_build.build` builds houses with the pack's `build` settings, the Roman wall with the pack's `wall_h`, `tower_h`, `tower_round`, `gate_towers` and `wall_walk`, the outer wall only if the pack enables it, the aqueduct from the pack's `aqueduct` section (planned first, from the Roman wall, with `"town": "roman"`, section 14), and the street furniture. `--figure` draws the plan in two panels (the Roman town alone, then the whole city) to `docs/img/roman_first_<map>.png`; `--no-furniture` skips the furniture.

**Roman wall options** (`gotic_build.roman_wall`, all off by default, so the default block model is unchanged and `tests/test_build_settings.py` still passes): `gate_towers` puts a tower each side of every gate in the tower zone beside the gate street; `tower_round` cuts the outer corners of every tower (D-shaped, as Florentia's round towers); `wall_walk` keeps the merlons on the outer edge of the wall and towers, so their tops are a walk behind a parapet. Thickness, tower size and spacing are constants of the frozen `gotic.py`.

**Aqueduct when the city fills the map.** The aqueduct needs a source at least 30 cells from the town and a castellum on open ground within 8 cells of it. With no growth limit there is often neither, and the aqueduct reports this in its status without raising (Barcelona pack, seed 0):

| Map | Core | Aqueduct |
|---|---|---|
| gotic256 | full | built (`ok`) |
| gdmc23_04 | 80% | no site for a castellum |
| gdmc24_03 | 60% | no site for a castellum |
| gdmc22v_01 | full | no high ground far enough from the town |
| hills256 | full | no route |

| gotic256 | gdmc23_04 | hills256 |
|---|---|---|
| ![gotic256](img/roman_first_gotic256.png) | ![gdmc23_04](img/roman_first_gdmc23_04.png) | ![hills256](img/roman_first_hills256.png) |

This was the old behaviour (`"town": "city"`). The packs now use `"town": "roman"`: the aqueduct serves the Roman town and the medieval city gives way to it (section 14, "Aqueduct for the Roman town").

## 16. One scale: 1 block = 1 m (MSCAI-28)

**Why.** In the blind rating against photographs (MSCAI-26) almost every element of the generated Barcelona scored 1 of 7 for likeness. The notes: the city's scale too small, squares too small, not flat and not rectangular, bridges too simple and not straight, the Roman wall too small with no walk on it and towers not properly built, the aqueduct coming from nowhere and on most maps no more than 3 blocks high. The cause was a mixed scale: houses were built at 1 block = 1 m (a storey 4 blocks), but the Roman town was about a quarter of its real size (96 × 80 against about 360 × 300 m) and blocks were inflated 2.5 times to fit the wider streets onto 256 maps.

**The scale setting.** `make_city.py --scale real` (the default) and `--scale compact` (the pack as before). `citypack.load(city, scale=...)` lays the pack's `real_scale` section over the pack (section 10). Everything that reads the packs without asking for a scale (the judging, the page-5 experiment, the held-out Split test, the aqueduct surveys) still gets the compact values. The compact plans and block models are unchanged: `tests/test_real_scale.py` checks the `make_city` plan and block hashes recorded before this change for the three packs on `flat` (fast) and on `gotic256` and `hills256` (`-m slow`); the hashes of `tests/test_build_settings.py` also still hold. A real-scale hash on `gotic256` is recorded in the same file.

**Maps.** Seven 512 × 512 maps (`generator/layers/m512_*`, `generator/layers/README.md`), cut from the GDMC worlds and chosen before any plan was run so that each holds a site for the 360 × 300 town (`gdmc_windows.py --core 360,300`). The 256 maps still work: the town is shrunk to what fits (down to 20% of each side; on the smallest and wettest maps no site is found and the export records the error) and the summary says so (`core`). The viewer export is format 3 (x and z as uint16; old files still load) and the viewer scales its fog, camera and shadows with the map. Each 512 layers folder is about 0.3 MB.

**Plan (city.py).** New street settings, all off or at gotic's values by default: `wall_t`, `tower_w`, `tower_out` (tower depth = wall_t + tower_out), `tower_every`, `insula` (grid lines every so many blocks, instead of the core's quarters), `square_rect`, `straight_bridges`. New layout settings: `site_buildable` (no 360 × 300 site in the surveyed worlds is 98% buildable; real scale accepts 85%), `site_water` (at most 2% water inside the wall), `square_quantiles`.
- *Squares (M3).* With `square_rect`, each square is one rectangle (aspect 1 to 1.6) centred on a street junction. Its area is drawn first, from the city's measured square-area quantiles (log-linear between the 5, 25, 50, 75 and 95% points), and junctions are then tried until the whole rectangle fits on dry land outside the wall (`city.rect_squares`). Leftover pieces too small for plots are paved with the street, not made into irregular squares.
- *Bridges (M5).* With `straight_bridges`, each water crossing of a gate lane or connecting road is replaced by a straight run along x or z from the last land cell before the water to the first land cell beyond it (the shorter of the two axes that cross), and the route goes on from the far bridge head over land (`city.straighten`, `city.land_path`). The bridge is recorded in `st.bridges`.

**Build (gotic_build.py, real_scale.py).** New build settings, off by default: `wall_style` "real", `flat_squares`, `bridge_style` "arch".
- *Wall and towers (M4).* `real_scale.roman_wall`. The walk level is the ground plus `wall_h`, raised where needed so that no two neighbouring wall, tower or gate cells differ by more than one block. On it an outer parapet with merlons and an inner low parapet; the walk is carried over the gates. Towers project 3 blocks beyond the 4-block wall, are solid to the walk level and hold a room above it: walls one block thick, a door to the walkway on each side (the walk passes through), arrow slits, a crenellated flat top at `tower_h`. The towers beside each gate hold a stair from a door on the gate passage up to the walk.
- *Squares (M3).* Each square is paved at its median height and kept there; streets are raised to meet it with steps of at most one block (ramps), and where a street is more than one block higher, a flight of stairs climbs into the square's edge (`real_scale.square_steps`). Houses on a square take the level of the front nearest their median front (as v2 did for the plaza).
- *Bridges (M5).* `real_scale.bridges`: the deck is level with the higher bank and at least 5 above the water; streets ramp up to it. Piers 2 thick stand in the water about every 9 m with an arch between each pair (the spandrel filled from the curve to the deck); a parapet runs on both sides the whole length.
- *Aqueduct (M6).* Settings `profile` "grand" and `reservoir`, used by the real-scale packs with `source_distance` 150. The A* over (x, z, height) hit its 3 million expansion limit on 512 maps with distant sources even at heuristic weight 4, so "grand" routes over cells only (`aqueduct.route2d`, Dijkstra; streets cost 6 per cell so the route crosses them rather than following them), then sets the channel heights (`aqueduct.grand_profile`): a straight fall from the source (the highest candidate, 3 blocks above its ground) to the castellum, never more than `max_height` above the ground, never rising, never below ground + 1, and at least 7 above any street it crosses (the channel upstream is lifted to keep it from rising). A walled 7 × 7 reservoir stands at the source.

**Measures** (`real_scale.measures`; `python3 generator/scale_measures.py` builds the three packs on the seven 512 maps and on `gotic256` and `hills256`, compact and real, seed 0, and writes `results/real_scale_measures.json`):
- walk continuity: the share of the wall and gate cells on which a player can stand on top of the wall that are joined (steps of at most one block, through the towers) in the largest group, and how many sides of the wall that group reaches;
- tower count and spacing (perimeter / towers);
- square flatness (largest height difference of the paving) and rectangularity (area / bounding-rectangle area), squares of at least 100 cells;
- bridge straightness: a bridge (street cells over one stretch of water, at least 3) is straight when its cells lie on one line along x or z (narrower side of their rectangle at most 8) and fill at least half of that rectangle; arch count;
- aqueduct length, arcade cells (channel 3 or more above the ground) and their median height.

Medians over the maps (512: the seven 512 maps; 256: gotic256 and hills256); "before" is `--scale compact`, "after" real scale. Failed compact runs on 512 maps stop at the street-network or door checks (pre-existing compact behaviour on these maps, not changed here); their measures are left out.

**Barcelona** (medians over the maps)

| Measure | 512 before | 512 after | 256 before | 256 after |
|---|---|---|---|---|
| runs (failed) | 7 (3) | 7 (0) | 2 (0) | 2 (0) |
| full-size town | 4 | 2 | 2 | 0 |
| walled area, ha | 0.92 | 9.6 | 0.92 | 2.225 |
| towers | 27.5 | 74.0 | 27.5 | 34.0 |
| tower spacing, m | 12.8 | 16.1 | 12.8 | 15.3 |
| walk: largest joined share | 0.056 | 0.959 | 0.06 | 0.841 |
| walk reaches all 4 sides (maps) | 0 | 6 | 0 | 2 |
| square area median, m² | 422.0 | 408.0 | 307.0 | 387.5 |
| square rectangularity, median / min | 0.913 / 0.422 | 1.0 / 1.0 | 0.913 / 0.675 | 1.0 / 1.0 |
| square flatness, largest step | 27.5 | 0.0 | 19.0 | 0.0 |
| bridges | 7.5 | 8.0 | 3.5 | 4.0 |
| bridges straight, share | 0.738 | 0.9 | 0.45 | 1.0 |
| arches | 0.0 | 8.0 | 0.0 | 2.5 |
| aqueduct built (maps) | 4 | 7 | 2 | 1 |
| aqueduct length, m | 55.0 | 158.0 | 55.5 | 175.0 |
| arcade height median, m | 3.0 | 9.0 | 4.0 | 6.0 |
| block median, m² | 2591.0 | 1935.5 | 476.5 | 3064.25 |

**Florence** (medians over the maps)

| Measure | 512 before | 512 after | 256 before | 256 after |
|---|---|---|---|---|
| runs (failed) | 7 (3) | 7 (0) | 2 (0) | 2 (0) |
| full-size town | 4 | 0 | 2 | 0 |
| walled area, ha | 0.92 | 7.84 | 0.92 | 1.565 |
| towers | 27.0 | 66.0 | 27.5 | 30.5 |
| tower spacing, m | 13.0 | 16.6 | 12.8 | 14.65 |
| walk: largest joined share | 0.058 | 0.947 | 0.06 | 0.982 |
| walk reaches all 4 sides (maps) | 0 | 7 | 0 | 2 |
| square area median, m² | 160.25 | 208.0 | 151.75 | 200.5 |
| square rectangularity, median / min | 0.867 / 0.524 | 1.0 / 1.0 | 0.834 / 0.511 | 1.0 / 1.0 |
| square flatness, largest step | 28.0 | 0.0 | 12.5 | 0.0 |
| bridges | 8.5 | 8.0 | 3.0 | 1.5 |
| bridges straight, share | 0.535 | 0.9 | 0.5 | 1.0 |
| arches | 0.0 | 6.0 | 0.0 | 1.5 |
| aqueduct built (maps) | 4 | 7 | 2 | 1 |
| aqueduct length, m | 57.0 | 158.0 | 53.0 | 143.0 |
| arcade height median, m | 3.0 | 18.0 | 3.25 | 7.0 |
| block median, m² | 1924.25 | 1057.0 | 598.0 | 1240.0 |

**Split** (medians over the maps)

| Measure | 512 before | 512 after | 256 before | 256 after |
|---|---|---|---|---|
| runs (failed) | 7 (4) | 7 (0) | 2 (0) | 2 (0) |
| full-size town | 3 | 7 | 2 | 0 |
| walled area, ha | 0.92 | 4.29 | 0.92 | 2.58 |
| towers | 27.0 | 21.0 | 27.5 | 19.5 |
| tower spacing, m | 13.0 | 37.7 | 12.8 | 30.2 |
| walk: largest joined share | 0.056 | 0.958 | 0.06 | 0.847 |
| walk reaches all 4 sides (maps) | 0 | 7 | 0 | 2 |
| square area median, m² | 464.0 | 500.0 | 408.0 | 369.0 |
| square rectangularity, median / min | 0.919 / 0.426 | 1.0 / 1.0 | 0.968 / 0.628 | 1.0 / 1.0 |
| square flatness, largest step | 33.0 | 0.0 | 16.5 | 0.0 |
| bridges | 7.0 | 4.0 | 2.5 | 4.5 |
| bridges straight, share | 0.571 | 1.0 | 0.584 | 0.875 |
| arches | 0.0 | 8.0 | 0.0 | 3.0 |
| aqueduct built (maps) | 3 | 7 | 2 | 1 |
| aqueduct length, m | 57.0 | 232.0 | 62.5 | 157.0 |
| arcade height median, m | 3.0 | 16.0 | 4.0 | 6.0 |
| block median, m² | 879.0 | 478.0 | 697.5 | 638.5 |

Figures: `docs/img/scale_before_after_barcelona_m512_06.png` and `scale_before_after_barcelona_gotic256.png` (plans, `make_city.py --figure-scale`); 3D viewer screenshots of the real-scale build on `m512_06` (headless Chromium): `docs/img/real_scale_3d_barcelona_m512_06_city.png` (the whole map), `_gate.png` (gate, towers and wall walk), `_square.png` (a flat rectangular square), `_aqueduct.png` (the arcade) and `_source.png` (the reservoir). The viewer export (`tools/export_viewer.py --all`, real scale) now covers 116 of 126 city-map pairs, 512 maps included (54 MB); the 10 failures are listed in `index.json` (no site for the town on the wettest or smallest maps, one street network in pieces).

**Limits.** No house designs, styles or colours were changed (a later task). Water rules: the town may hold up to 2% water inside its wall, so on some maps a stream runs through it; on the 512 maps the town was shrunk on most maps by the 2% rule (see the table). Bridges are built only on the crossings of gate lanes and connecting roads; a Roman main street that crosses water inside the wall stays a causeway. The real-scale squares still come out smaller than measured at the top of the range (large squares find fewer junctions where they fit). Two walks are broken: Barcelona on `m512_08` (largest joined share 0.49: the full-size wall runs over steep ground where the walk level steps more than one block between towers) and on `hills256` (0.69). On `hills256` no real-scale aqueduct is built (no source 150 m out that is high enough), so the 256 aqueduct column is one map. The tower tops are reached only through the tower rooms' doors from the walk, with no stair from the room to the top. Florence's 450 × 450 town never fits whole (512 maps: 40–90%). The screenshots were taken in headless Chromium with software WebGL (SwiftShader), so their frame rates say nothing about a real GPU.

## 17. Two design sets, detail, colours and panel v2 (MSCAI-29)

After the first blind ratings (houses 4/7: "windows and balconies too simple, colours too saturated, scale off";
elements mostly 1/7) the real-scale city gets two designs and a second judging panel. Compact builds and every
earlier result are unchanged (compact hashes; the real-scale hash in `tests/test_real_scale.py` was re-recorded).

- **Design sets.** Each pack has `"styles": {"old_town": ..., "later_town": ...}`; at real scale houses on plots
  inside the Roman wall zone use `old_town`, the others `later_town` (`style.style_builds`, `gotic_build.build(...,
  styles=)`). A set holds its build settings, house targets (each with a note naming the photographs), floor shares
  and genome bounds where they differ, the photographs used, and a photo palette. Barcelona's old town: 07, 08
  (Pietat, Baixada de Santa Eulalia, Ave Maria), 11, 13, 14, 15 (Palau Reial Major); later town: 09 and 10. Florence's
  old town: 09 (tower houses), 12 (bugnato), 15 (Bargello), 08. Split (held out): both sets are its current targets
  and house, no palette.
- **House detail** (new build settings, defaults give the earlier house and draw nothing from the build's random
  stream): `door_arch` (3-wide recessed doorway, stair springers, keystone), `window` "small", `frames` (sill and
  lintel slabs in the reveal), `string_course` (slab band at each floor line), `roof_edge` (cornice, eaves, plain,
  varied), `window_skip` (irregular façades), `floors_range`, `materials` (palette wall blocks), `trim`, `pitched`.
- **Colours.** `generator/block_colours.py textures` writes `block_colours.json`, the alpha-weighted mean of each
  block's texture in the Minecraft 1.20.4 jar; the viewer uses it (grass, leaves, water, glass and torches keep their
  drawn colours). `block_colours.py palette CITY` clusters the façade pixels of each set's `palette_photos` (sky and
  shadow masked, L* >= 30) by k-means (k = 5) in CIELAB and maps each centre to the nearest muted wall block.
- **Landmarks** (`old_town.py`, real scale): a cathedral facing a square inside the wall (landmarks.py's Catalan
  Gothic church at real size; smaller fallbacks where it does not fit), the Temple of Augustus podium by the forum,
  a palace round a courtyard, up to two parish churches within 120 m outside the wall.
- **Panel v2** (`judges.get_panel("v2")`): the default panel plus `ColourJudge` (Lab distance of the façade's block
  colours from the set's palette), `DetailJudge` (share of façade cells with a partial block against a target share)
  and `OldTownJudge` (storeys, balcony share, arched door and small windows; old town only). Element judges
  `SquareJudge`, `BridgeJudge`, `WallJudge`, `AqueductJudge` score measures (tests: `tests/test_judges_v2.py`).
- **v2 search** (`judging/evolve_v2.py --style old_town|later_town`): page-5 settings, the v2 genome
  (`elements.genes_for`), plots of the set's zone on real-scale plans; results in `results/*_v2_<style>.*`.
- **Rating round 3** (`human.py round3-houses`, `round3-elements`; reports `round3-report-houses|elements`, run by
  `rate_server.py` on save): sets `round3_houses` and `round3_elements` on `rate.html`, pictures drawn with block
  shapes (`tools/block_picture.py`).

## 18. Blocks per metre (MSCAI-31)

After round 3 the student asked for everything at 2 blocks per metre: at 1 block = 1 m a window, a sill and a balcony
are each one block and the houses "don't look right". This adds the setting and a sample; the full rebuild waits for
his answer to the sample.

- **Setting.** The pack's `real_scale` section has `"bpm": 1`; `make_city.py --bpm 2` (or `citypack.load(..., bpm=2)`)
  overrides it. `citypack.per_metre` multiplies the metric sizes once, after the real-scale overlay: layout `core`,
  `forum`, `depth`, `frontage`; streets' widths, `wall_t`, `tower_w`, `tower_out`, `tower_every`, `insula`; build
  `wall_h`, `tower_h`, `ground_floor`, `storey`, `bay`, `street_clear`, `roof_steps` (filled from
  `style.DEFAULT_BUILD` first, and the styles' own builds); aqueduct `source_distance`, `arch_spacing`, `max_height`;
  areas (`block_t`, `square_area`, `square_quantiles`) by bpm squared. `old_town.place(P, seed, bpm)` scales the
  cathedral, smaller cathedral and parish church dimensions, the temple and palace sizes, the 120 m parish band, and
  the temple's and palace's heights, spacings, gate and tower. bpm 1 changes nothing (the compact and real-scale hash
  tests hold).
- **Houses at 2 blocks per metre** (`house_detail.py`, called by `gotic_build.building` when the build's `bpm` > 1):
  the shell is building()'s (storey 8 blocks, bay 6 or 8); the street fronts are drawn at half-metre detail: windows
  2 (old town) or 3 wide set back one block with stone frames, sills, hood mouldings or round arches of stairs;
  balconies 1 or 2 deep with iron railings and stair brackets; Juliet railings; shutters; string courses of stairs;
  three-course cornices; old-town rusticated ground floors (stone brick and polished andesite courses) with a 4-wide
  arched doorway and barred windows; later-town shop fronts with stall risers and striped awnings and a 3-wide
  doorway. Draws come from the house's own stream (bpm 1 builds keep their hashes).
- **Maps.** `tools/upsample_map.py m512_06` writes `generator/layers/m1024_06` (local, not committed): heights
  bilinear and doubled above the lowest ground, water, canopy and surface nearest.
- **Judges.** `judges.per_m(e)` (the element's `bpm`, else its build settings' `bpm`, else 1) turns block measures
  into metres: ProportionJudge (ground floor, storey, frontage), RhythmJudge (window spacing; at bpm > 1 one position
  per opening, not per cell), the façade reader (window rows up to 3 m, balcony railings up to bpm cells out,
  shutters), WalkJudge (2 m in front), EarthJudge (metres of earth per column), and the
  element judges (square area, bridge width and span, tower spacing and height, aqueduct heights and lengths). At bpm
  1 every judge is unchanged. Lamp spacing (`lamp_every`) and LightJudge stay in blocks: Minecraft light falls one
  level per block whatever the scale.
- **Limits.** gotic.py's cell constants used by city.plan (`MIN_PLOT`, `SLIVER`, `MIN_BLOCK`, `SQUARE_SPACING`,
  `JITTER`, the gate-lane offsets) and the real-scale wall, bridge and aqueduct details (tower room walls, arrow slits,
  gate clearance, bridge pier spacing 9 and arch clearance, aqueduct channel) are still in blocks: at bpm 2 they come
  out at half size. The viewer export stores y as uint8; at bpm 2 tall landmarks pass 255 (see the MSCAI-31 report).

## 19. The whole city at 2 blocks per metre (MSCAI-32)

The student approved a full rebuild at 2 blocks per metre after the MSCAI-31 sample. Everything that section 18 left
in blocks is now in metres; bpm 1 is unchanged (the compact and real-scale hash tests and the slow suite pass).

- **Plan (city.py).** A street setting `bpm` (set by `citypack.per_metre`, which also sets the aqueduct's) multiplies
  gotic's cell constants used by the plan, without touching the frozen gotic.py: `JITTER`, `SQUARE_SPACING`, the
  gate-lane offsets (±40 and ±12), `BRIDGE_MIN_W`, the squares' margins and least side, `land_path`'s pad; its
  areas `MIN_PLOT`, `SLIVER` and `MIN_BLOCK` by bpm squared. gotic.cut's `MIN_LANE` (6 cells) is still in cells.
- **Aqueduct.** Setting `bpm` multiplies `CASTELLUM`, `GATE_NEAR`, `RAISE`, `EDGE`, `STREET_CLEAR` (and the clear
  height over streets), the castellum (5 × 5), fountain (9 × 9), reservoir (13 × 13), the arcade threshold (3 m) and
  the piers (1 m: two cells along the route). Before, at bpm 2 the doubled ring lane filled the 8-cell band in which
  the castellum must stand ("no site for a castellum"). The channel itself is still one cell (0.5 m) wide.
- **Landmarks' sites (old_town.py).** `church_dims` also scales the site search: terrain range (`CHURCH_SLOPE` and
  the relaxed tiers' ranges; the map's heights are doubled), lane width, the square a church may face (an area),
  the candidate count; `rect_site`'s terrain range. On `m1024_06` both parish churches are found again.
- **Wall and bridges (real_scale.py, `real_scale.bpm(st)`).** Gate clearance 6 m; parapets, inner parapet and
  merlons 1 m; tower-room walls 1 m thick; doors 2 m high cut through the thick walls; arrow slits 2 m high through
  the wall; the gate towers' stair door through the wall. Bridges: span 9 m, piers 2 m, arch clearance 4 m, parapet
  1 m over the deck.
  At bpm 2 a bridge whose street the Roman wall cuts from the network is dropped with that street (city.py); on
  barcelona m1024_08 two such stubs failed the one-network check.
- **Street furniture.** Trees and fountains are drawn at 2 × 2 × 2 per block (`gotic_furniture.scaled`; slabs, water
  and flowers keep one block's height); distances and square areas are in metres (tree, bench, terrace, planter,
  bin, container spacing; junction and wide-street tests). Lamp spacing, the paving-light lattice and the light
  model stay in blocks (light falls one level per block), so every street is lit as before; the wall lanterns hang
  2 blocks higher at bpm 2 (about 2.5 m), lamp posts are not scaled.
- **Houses.** Back and courtyard walls get windows at bpm 2 (`house_detail.facade`), old-town windows are 2 wide and
  4 or 5 high (per house).
- **Old-town material (M2).** The Barri Gòtic photographs (07, 08, 13, 14, 15) show warm sandstone ashlar of mixed
  tone, not one grey block. At bpm 2 the old-town walls are a weighted mix drawn stone by stone
  (`house_detail.ashlar`: courses one block high, stones 2 or 3 blocks long, joints offset per course, a stable hash,
  no random stream): pack `styles.old_town.build.wall_mix` (white terracotta 55, light grey terracotta 20, cut
  sandstone 10, packed mud 10, andesite 5; the choice and the photographs are in the pack's notes). The ground floor
  keeps a 1 m stone plinth and then larger stones; the cathedral, parish churches and palace are relaid with the same
  mix. Streets and squares inside the Roman wall are relaid in a warmer flagstone mix (pack
  `real_scale.build.paving_mix`; stairs, paving lights and the squares' stone-brick grid kept). New blocks
  `mud_bricks`, `packed_mud` and `tuff` (Java 1.19+, not behind a feature flag in 1.20.4; tuff bricks are, and are not
  used) are in the palette, the colours, the world writer and the viewer. Mixes apply at bpm > 1 only, so the
  rated 1 block = 1 m builds keep their blocks. The later town is unchanged.
- **Detail judge (M3).** The target share is set at 1 block = 1 m. Detail is lines one block thick, which have bpm
  times the cells on a façade of bpm squared times the cells, so the target and its tolerance divide by bpm (35% is
  17.5% at bpm 2; `tests/test_bpm.py`: the default old-town house scores 19% against 18%, later-town 32% against 20%).
- **Viewer.** The export shifts y down (`y_offset` in the .json) when a build reaches y 254 (heights are uint8);
  `&win=x0,z0,w,d` draws a window of a large export (blocks.js `crop`); `export_viewer.py --bpm2 CITY MAP` builds and
  exports one city at bpm 2 with its index entry in `data/entries/` (time, memory, landmarks, wall walk, places to
  look at), `--merge` adds the entries to `index.json` (labelled "2x").

## 20. The old town inside the Roman wall at 2 blocks per metre (MSCAI-33)

After the first full 2x build the student wrote: inside the wall "we still have the new buildings", no Roman buildings,
no church that he could find. The cathedral was built, but its windows, portal and rose were drawn at one block per
metre inside a doubled shell, and the old-town houses were 4–5-storey blocks that differed from the later town only
in a patchy stone mix. Everything below applies at bpm > 1 only; bpm 1 builds and their hashes are unchanged.

- **Old-town settings (style.OLD_TOWN_BPM2).** At bpm > 1 the `old_town` design set of every pack gets a generic
  overlay (a style's `build_bpm2` goes over it; none is tuned on any city, Split included): `roman_share` 0.5;
  medieval houses 2–3 storeys drawn per house (`floors_range` at bpm > 1 is a draw, not a clip), few balconies and
  shops, 30% of windows left out, sandstone frames in place of grey stone brick, no string courses, pitched roofs
  0.6, and the wall mix cut sandstone 45, sandstone 35, white terracotta 20.
- **Calm coursed stone (house_detail.course_stone).** One tone of the mix per house (a stable hash of the plot),
  and a 1 m course in a second tone one time in four, in place of MSCAI-32's stone-by-stone mix that read as
  camouflage. The landmarks are relaid the same way (one tone per building). Barcelona's paving inside the wall is
  smooth stone 70 and polished andesite 30 in 1 m flagstones.
- **Roman houses (roman.py).** `roman_blocks` picks `roman_share` of the Roman town's blocks by a stable hash (whole
  blocks, so there are Roman streets); their plots are built by `roman.house` in place of `building()`. A plot with a
  courtyard 3 m in from every wall (and at most 225 m²) is a *domus*: one storey of 5 m, a red dado and stucco,
  blank street walls with a few small high barred windows, one doorway with a passage to the courtyard, a portico
  1 m deep with columns every 2 m (carved base and capital, upside-down stairs round the capital) under an
  architrave, a garden and an impluvium, low tile roofs (rise 1 in 2) over the rooms. Other plots are *insulae*:
  2 or 3 storeys of brick (ground floor 4 m, upper 3 m) with stone bands, tabernae every 2.5 m on the street (2 m
  openings, arched haunches, counters), small upper windows with sills, a low hip roof at most 2 m high. Doors,
  bases and styles go to the build log as for any house, so `check()` holds.
- **Forum (roman.forum).** A portico 3 m deep along the forum's sides, columns every 3 m, 5 m high, under an
  architrave, a lean-to tile roof; open where streets come in and in front of the temple and churches.
- **Temple (roman.temple).** The Temple of Augustus whole, not the ruin: a 3 m podium with a moulded base course,
  steps the full width of the front, a peripteral colonnade (six columns on the front, about 3 m apart, 1 m across,
  9 m high, bases and capitals of stairs), a cella, architrave, frieze and cornice, a low tile roof with a stone
  pediment at both ends.
- **Cathedral and churches (cathedral.py).** On the same footprint and site as before (landmarks.church_cells under
  the scaled dims): nave under a 45° roof, aisles (cathedral) and chapels lower with flat terraces, buttress fins
  over them at every bay line with pinnacles, three tiers of pointed windows (the clerestory two lights and a
  mullion), a polygonal apse with lancets, a flat west front with a portal of four archivolts and a tympanum, a rose
  window of sixteen spokes, two octagonal turrets with spires, pinnacles along the top; an octagonal bell tower with
  a belfry of pointed openings on eight faces (a second, smaller one on the cathedral's other side). The parish
  churches are the same design with a single nave.
- **Lanterns.** At bpm > 1 wall lanterns are lantern blocks on an iron bracket (no glowstone) every 14 m; the fill
  pass may add one no nearer than 6 m to another and flush paving lights in squares, but no paving lights, lamp
  posts or verge posts on lanes; houses
  carry no torches; no recycling containers inside the Roman wall. Lanes are therefore darker than light level 8
  between lanterns (a deliberate trade against the student's "far fewer lanterns").
- **Viewer.** `&go=<place>` and the "Go to" menu (poi.js) set the window and camera for a place of the entry's
  `poi`: cathedral, temple, palace, churches, forum, each gate, the aqueduct's source and castellum, the largest
  square. The gallery's first section shows the current 2x builds (flat-colour thumbnails, links to each place)
  and, where `tools/viewer/textures/shots/` exists, the textured screenshots (`tools/shots.py CITY MAP`; never
  committed: Mojang textures). The export's entry records `old_town` (plots, Roman houses, domus, insulae, share).

## 21. Every map at 2 blocks per metre, screenshots and rating set round4_elements (MSCAI-34)

The student approved the Barcelona `m1024_06` build and asked for the whole city on every map. Barcelona, Florence
and Split were built at bpm 2 on the seven 1024 maps (`m1024_01`, `06`, `07`, `08`, `10`, `11`, `12`) with the
MSCAI-33 code and no change to the generator; Split is held out and was built for viewing only. The 1 block = 1 m
exports are kept; the 2x exports, `index.json` and the thumbnails stay on the machine that built them.

- **Screenshots (tools/shots.py).** Two views are now found from the export's stages, with no rebuild: street paving
  (Roman and medieval streets) per column, open where no block but street furniture stands from the paving to 4 m
  up. A street of the later town at eye level: the straight open run of 40 m, 25 to 125 m outside the Roman wall,
  with the most house fronts on both sides (the build's own `eye_views` pick, kept as a fallback, often ran along
  the outside of the wall). A gate from the road outside: up to 18 m out on open road, 2 m up, looking in through
  the arch (the gate with the longest open road; before, the camera stood above the roofs or inside a house).
  `index.html` groups the pictures by city and map.
- **Place cameras (poi.js).** The camera stays on the same side of the Roman wall as the place (a parish church just
  outside the wall and facing it was seen across the wall) and stands 1.1 times its distance above the higher of
  the two grounds, so the houses between do not hide the building.
- **Rating set round4_elements (human.py round4-elements).** Read from the 2x exports of Barcelona `m1024_06`,
  `10` and `12` (no rebuild): two items per map of each kind, bridges (the two largest bridge parts), squares (the
  two largest besides the forum), the wall at two gates, streets inside the Roman wall (Roman street paving) and
  outside it (medieval street paving within 160 m of the forum), the raised aqueduct channel (more than 3 m above
  the ground, away from the source, castellum and fountain), the cathedral and a parish church, Roman buildings
  (two of temple, forum, largest domus per map) and 100 m city views round two gates. Houses are cut 6 m above the
  ground for bridges, squares, wall and aqueduct. Cards in flat colours are committed; textured cards are made
  locally (`python3 tools/block_picture.py cards round4_elements`). Reference photographs for the two street kinds
  come from the Barri Gòtic assets 08 (inside the wall) and 09, 10 (outside); none shows the Ajuntament or the
  Generalitat. Saving runs `human.py round4-report-elements` (the round-3 report).

## 22. Aqueduct arcade, open space round churches and along the Roman wall (MSCAI-36)

Round 4 (Barcelona, 2x, 7-point medians): square 6, Roman 6, streets 6, wall 4.5, church 4, city 4, bridge 2.5,
aqueduct 2. The student's notes: the aqueduct needs more arches; churches need flat open land round them ("planning
would never allow buildings right up against them"); buildings should not stand against the city walls. Everything
below applies at bpm > 1 only; bpm 1 and compact builds and their hashes are unchanged.

- **Aqueduct arcade (aqueduct.arcade_layout, build_arcade).** Before, the raised channel was 0.5 m wide on piers
  0.5–1 m thick under a flat lintel with one stair bracket, so nothing read as an arch. Now the route is split into
  straight runs; piers 1.5 m thick stand every 5.5 m along each run and at every bend and end; between them a round
  arch (each column's opening top taken at its outer edge, so an 8-block span drops 1, 1, 2, 4 blocks from the
  crown) with a ring of smooth-stone voussoirs 1 m deep and upside-down stairs where the curve steps. The structure
  is 3.5 m across; on top the specus, water 1.5 m wide between walls, covered with slabs. Where the channel stands
  more than 15 m over the ground there are two tiers (Segovia, Pont du Gard): the upper tier 6.5 m high, the lower
  tier 1 m wider each side with piers 1 m thicker and a string course along its top. A street under the arcade gets a
  flat-topped opening up to the deck (no pier on it). At or below the ground the channel stays a covered conduit.
- **Clear strip.** Plots are kept 6 m clear of the raised arcade's faces (aqueduct.strip), so the arches are seen
  from the streets.
- **Church precincts (old_town.precinct).** Every cell within 10 m of the cathedral or a parish church, and a parvis
  25 m deep in front of the west front as wide as the church and its margins, on the church's side of the Roman wall.
  The precinct is paved as a square (so `flat_squares` levels it) and is kept out of `square_rects`, so the squares
  sampled for rating are unchanged. The temple and palace are placed off the cathedral's precinct; the second parish
  church off the first's; the aqueduct's route avoids precincts (`st.church`).
- **Open strips along the wall (city.roman_core).** Inside, the intervallum: a paved ring street 9 m wide along the
  wall's inner face (the via sagularis), joined to the network by the cardo and decumanus; the cathedral's relaxed
  site search may not build over it. Outside, the pomerium: no block, plot or square within 16 m of the towers'
  outer face (the ring lane, then open ground); gate lanes and links may cross it.
- **Reserved before plots are cut (make_city.layout).** The plan is laid out once (plan, landmarks, aqueduct route),
  the precincts, landmark sites, the lanes the churches added and the aqueduct's strip are reserved, and the plan is
  made again with the same seed and `reserved` (read only by `city.plots`): streets and squares are the same, and
  plots are cut round the reserved land instead of being removed after.
- **Measures** (`generator/space_measures.py`, plan level; the 2x export entry's `space`): least gap from each church
  to a plot; gap from the wall and tower cells to the nearest plot inside and outside (median over wall and tower
  cells, and least); plots; Roman share inside the wall (`roman.roman_blocks`, share 0.5); aqueduct arches and pier
  spacing (before: MSCAI-34's pier rule on the MSCAI-34 route).
- **Screenshots.** `tools/shots.py` adds the arcade square on from the ground (`aqueduct_info.view`, the straight run
  with most arches, drawn as a window round the run so houses beyond the strip do not hide it) and two eye-level
  views along the west side of the wall, inside (via sagularis) and outside (ring lane and open ground).
- **Rating set round5_elements** (`human.py round5-elements`, report `round5-report-elements`): round 4's kinds and
  sampler on the rebuilt Barcelona `m1024_06`, `10` and `12`. Round 4's files and ratings are unchanged.
- **Before and after** (Barcelona, the maps of round 5; all maps in `results/space_measures_mscai36.md`):

  | map | church gaps, m | wall inside med / min, m | wall outside med / min, m | arches | pier spacing, m | plots | Roman share |
  |---|---|---|---|---|---|---|---|
  | m1024_06 before | 0 / 3 / 3 | 18.2 / 0 | 8.6 / 4 | 23 | 6.0 | 1184 | 0.544 |
  | m1024_06 after | 9.5 / 9.5 / 9.5 | 11.5 / 9 | 22.7 / 16 | 41 (23 + 18) | 5.5 | 1131 | 0.529 |
  | m1024_10 before | 3 / 3 / 3 | 7.3 / 0 | 8.5 / 4 | 31 | 6.0 | 1085 | 0.615 |
  | m1024_10 after | 9.5 / 9.5 | 11.5 / 9 | 22.5 / 16 | 36 (23 + 13) | 5.5 | 1058 | 0.514 |
  | m1024_12 before | 1.1 / 3 | 19.3 / 0 | 8.5 / 4 | 43 | 6.0 | 1170 | 0.566 |
  | m1024_12 after | 9.5 / 9.5 | 11.5 / 9 | 22.6 / 16 | 132 (73 + 59) | 5.5 | 1058 | 0.524 |

  The "before" arches are MSCAI-34's: piers every 6 m but 0.5 m wide under a flat lintel. Pier spacing is the median
  distance between consecutive piers, bends included. At bpm 2 the route is first straightened into long runs
  (`aqueduct.straighten`): a staircase route on the grid leaves no straight run for an arch. Plots inside the wall rose
  (the plots are re-cut round the reserved land instead of removed after), the Roman share is still about one half.
- **Tests** (`tests/test_open_space.py`): fast, the arcade layout (piers at most 6 m apart, arches, two tiers above
  15 m) and the round arch profile; slow, Barcelona `m1024_06` laid out at bpm 2: pier spacing, arches, two tiers
  wherever the channel is over 15 m, no plot in the aqueduct's strip; each church's gap to the nearest plot at least
  the margin; every precinct level (largest step 1 block); no plot within the intervallum or the pomerium.
- **Limits.** Plans are checked at plot level (plots are where houses are built); in the built 06 the nearest house
  block is 8.0–8.7 m from a church (cornices and balconies). The bridges (rated 2.5) are unchanged. The wall-outside
  view stands on the open strip 8 m out from the towers, 5 m up, looking along the wall. A precinct piece cut off
  from the street network (by water, the wall or a landmark) is left as open ground.
