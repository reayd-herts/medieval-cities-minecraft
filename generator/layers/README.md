# Terrain layers: maps and their sources

Each folder holds `layers.npz` (the raw scan: `ground_y`, `is_water`, `water_top_y`, `has_canopy`, `surface_name`) and `meta.json` (the world, the box and the shape). The folders are written by `export_layers.py` (Unit 3 venv, Amulet 1.9.19) or cut from `full` by `new_maps.py`.

## Course world (Unit 3)

| Layers | World | Box (x0, z0 to x1, z1) | Notes |
|---|---|---|---|
| flat, river, steep (128²) | `Unit3/minecraft/maps/M1Original` | see meta.json | P0, LOG.md |
| full (576 × 464) | M1Original | −576, −208 to 0, 256 | |
| gotic256, lakes256, hills256, west256 | M1Original, cut from `full` | see meta.json | `new_maps.py`, D58b |

- **Source and licence.** M1Original is the course's Unit 3 / GDMC exercise world: Minecraft Java 1.12.2, seed 1001. It is course material.
- **Not counted as further maps.** M1Base, M1City, M1City2 and M1Test have the same seed (1001) and the same level name (M1Original). They are edited copies of the same terrain.

## GDMC 2024 competition map (Minecraft Java 1.20.2, data version 3578)

| Layers | Box (x0, z0 to x1, z1) | Water | Height std (land) | Buildable | Terrain |
|---|---|---|---|---|---|
| gdmc24_a | 144, −480 to 400, −224 | 57% | 14.9 | 38% | coast and sea, steep shore |
| gdmc24_b | 1888, −112 to 2144, 144 | 12% | 4.2 | 84% | gentle grassland with lakes |
| gdmc24_c | 3824, −112 to 4080, 144 | 11% | 12.6 | 80% | badlands (natural terracotta) |
| gdmc24_d | 8848, 416 to 9104, 672 | 0% | 22.0 | 87% | snowy mountains with cherry groves (`pink_petals` is read as ground, one block high) |

How the windows were chosen:
- The map has four generated clusters (around x 0, 2000, 4000 and 9000).
- In each cluster, the window is the fully generated 256 × 256 square (on chunk boundaries) closest to the cluster's centroid.
- The windows were chosen before any plan was run.
- No man-made surface blocks were found in any window: no planks, bricks, cobblestone, glass, wool or concrete. The terracotta in gdmc24_c is the natural badlands surface.

Where the map came from:
- **Page.** https://gendesignmc.wikidot.com/wiki:2024-settlement-generation-competition, under "Maps".
- **Download.** The "full set of maps" link: https://www.dropbox.com/scl/fo/vyjmptplst406o9ha3k3l/AMlMsL64GXgGSTn_Kpwy0MQ?rlkey=ivb61r9zsr9v3vvpyyzrbb4t0 (`GDMC2024Maps.zip`, 1.76 GB, downloaded 27 Nov 2026).
- **Folder used.** Only `GDMD2024original/GDMC2024`, the blank competition map, was extracted. The five "Entry" worlds have settlements built on them and were not used.
- **World copy.** The world is kept at `generator/worlds/gdmc2024_original`, which is gitignored and not redistributed.

Licence and terms:
- The GDMC page states no licence or terms for the map files.
- The page's own text is "licensed under Creative Commons Attribution-ShareAlike 3.0 License" (wikidot footer).
- The map is used here only for local research, as the organisers offer it for download ("You can download the full set of maps here").
- The world files are not redistributed. Credit: GDMC organisers, Settlement Generation Competition 2024.

Amulet compatibility:
- PyMCTranslate 251 knows Java versions up to 1.20.0. The 1.20.2 world loaded and scanned without errors.
- Surface names come out as modern names (`grass_block`, `seagrass`), and canopy is detected (4–36% of cells).
- **Caveat.** In gdmc24_d the snow layer on tree tops is read as ground, because `snow` is not in TerrainFeatures' foliage list. Snow cells sit a median of 4 blocks above their 5 × 5 minimum, against 1 for grass, so this window's relief is overstated.
- `write_world.py` writes Minecraft 1.12.2 legacy names. Until D78, builds were written only to M1Original copies. Since D78 it writes through Amulet's 1.12.2 translator into any world: `city_gdmc24_b_marseille_s0` passed read-back, with 44 of 44 block types stored as written.

### More windows from the 2024 map (D78)

| Layers | Box (x0, z0 to x1, z1) | Water | Height std (land) | Buildable | Terrain class (survey biome shares) |
|---|---|---|---|---|---|
| gdmc24_01 | -160, -192 to 96, 64 | 32% | 2.3 | 67% | river valley; plains 56%, river 31%, forest 12% |
| gdmc24_02 | -368, -48 to -112, 208 | 4% | 6.8 | 91% | gentle hills; plains 98% |
| gdmc24_03 | -304, -640 to -48, -384 | 44% | 2.3 | 54% | swamp; swamp 95% |
| gdmc24_04 | 4032, -240 to 4288, 16 | 10% | 15.6 | 87% | badlands; badlands 99% |
| gdmc24_05 | 640, -1008 to 896, -752 | 24% | 3.4 | 74% | coast; plains 71%, coast 22% |
| gdmc24_06 | -96, 128 to 160, 384 | 9% | 10.0 | 89% | hills; plains 75%, forest 18% |
| gdmc24_07 | -240, -928 to 16, -672 | 12% | 5.3 | 86% | forest; forest 51%, swamp 47% |
| gdmc24_08 | 3648, 64 to 3904, 320 | 6% | 8.7 | 89% | savanna plateau; savanna 67%, badlands 13%, plains 13% |
| gdmc24_09 | 528, -656 to 784, -400 | 30% | 5.4 | 69% | river valley; plains 66%, river 17% |
| gdmc24_10 | 304, -720 to 560, -464 | 21% | 6.9 | 76% | gentle hills; plains 38%, swamp 36% |
| gdmc24_11 | 64, -720 to 320, -464 | 32% | 3.6 | 66% | swamp; swamp 81%, forest 16% |

Water, height std and buildable are from `layers.load` (the block scan); the class is from the survey.

How the windows were chosen (`gdmc_survey.py`, `gdmc_windows.py`, before any plan was run):
- **Survey.** `gdmc_survey.py` reads the region files directly: the OCEAN_FLOOR and MOTION_BLOCKING_NO_LEAVES heightmaps of every fully generated chunk, and the biome at y 64. It takes 33 s for the whole 2024 map, against about 6 min per 256 × 256 window for the block scan. On gdmc24_a–d, the survey's ground is within 2 blocks of the scanned ground on 94–100% of cells, and its water mask agrees on 98–100%.
- **Candidates.** Every fully generated 256 × 256 square on 16-block steps.
- **Rejected.** Mostly water (more than 40% water in the survey), or mostly mountain (less than 40% of cells with a 5 × 5 height range of at most 2 blocks). The first threshold tried was 50%; it left no forest or swamp window, so it was lowered to 40% before any window was scanned.
- **Class.** From the window's biome shares and statistics: coast, river valley, desert edge, badlands, savanna (plateau), plateau, swamp, forest, gentle hills, flat grassland, hills (the rules are in `classify`).
- **Selection.** Round robin over the classes: the best-scoring candidate of each class in turn, skipping any that overlaps a taken window (gdmc24_a–d included) by more than 10%.
- **Gaps.** The map has no desert window: the most desert any window holds is 21%, with 40% buildable, and it overlaps gdmc24_c. Savanna exists only as one plateau (gdmc24_08).
- **Dropped.** gdmc24_12 (x 9104, z 496) passed the filters, but it was dropped before its scan: height std 21, mean height 118, and 74% of its biomes are snowy or mountain groups outside every class.
- **Scan contention.** Several Amulet processes on one world lose each other's session lock (`ObjectReadWriteError`, then `ChunkDoesNotExist`). Windows are therefore scanned from private copies of the world. `meta.json` names the canonical world under `worlds/`.

## GDMC 2023 competition maps (Java 1.19.2, data version 3120; seed 100)

| Layers | Box | Water | Height std | Buildable | Terrain class |
|---|---|---|---|---|---|
| gdmc23_01 | -480, -336 to -224, -80 | 0% | 12.2 | 94% | hills; badlands 29%, plains 21% |
| gdmc23_03 | -544, -560 to -288, -304 | 0% | 10.3 | 93% | plateau; forest 43%, plains 18% |
| gdmc23_04 | 400, -384 to 656, -128 | 39% | 10.9 | 58% | river valley; plains 70%, river 23% |
| gdmc23_05 | -800, -368 to -544, -112 | 2% | 19.2 | 93% | badlands; badlands 91% |

Where the maps came from:
- **Page.** https://gendesignmc.wikidot.com/wiki:2023-settlement-generation-competition
- **Download.** `GDMC-2023-Maps.zip` (2.57 GB, downloaded 27 Nov 2026) from https://www.dropbox.com/scl/fi/9l37zafmlgsaeh3ujgig3/GDMC-2023-Maps.zip?rlkey=o1eccs1vfxw92revbk9p20hb8&dl=0
- **Contents.** Eleven worlds, `2023_1` to `2023_11`, one per entry. All have seed 100 and carry the entrants' settlements; there is no blank map.
- **World used.** `2023_4` is kept as `worlds/gdmc2023_entry4` (249 MB, gitignored, not redistributed).
- **Not usable.** `2023_1` has no heightmaps in its chunks, so it cannot be surveyed.

How the windows were chosen:
- **Masking the settlements.** The surveys of `2023_4` and `2023_11` were compared, and every 64-block tile where more than 2% of the shared cells differ in height by more than 1 block was masked out, with a 64-block margin round it. The same selection was then run on the rest.
- **Man-made check after the scan.** gdmc23_02 (x -12944, z 80) and gdmc23_06 (x -12816, z -128) lie in a cluster that `2023_11` never generated. Their scans show concrete, cobblestone walls and glass (8,559 and 3,111 cells), so they were dropped.
- **Remaining windows.** They have no man-made surface blocks. `stained_terracotta` is the natural badlands surface, as in gdmc24_c.

## GDMC 2022 competition maps (Java 1.16.5, data version 2586)

| Layers | World | Box | Water | Height std | Buildable | Terrain class |
|---|---|---|---|---|---|---|
| gdmc22m_01 | MesaHybrid | -5104, 2432 to -4848, 2688 | 2% | 10.0 | 95% | hills |
| gdmc22m_02 | MesaHybrid | -5008, 2976 to -4752, 3232 | 0% | 7.0 | 98% | gentle hills |
| gdmc22m_03 | MesaHybrid | -256, 144 to 0, 400 | 17% | 1.9 | 83% | flat grassland |
| gdmc22v_01 | VolcanoLarge | -80, 128 to 176, 384 | 0% | 6.8 | 96% | gentle hills |
| gdmc22v_02 | VolcanoLarge | -336, -176 to -80, 80 | 7% | 11.0 | 90% | hills |
| gdmc22v_03 | VolcanoLarge | -1264, -400 to -1008, -144 | 13% | 2.8 | 86% | flat grassland |
| gdmc22v_04 | VolcanoLarge | -416, 560 to -160, 816 | 7% | 4.7 | 91% | forest |

Where the maps came from:
- **Page.** https://gendesignmc.wikidot.com/wiki:2022-settlement-generation-competition
- **Download.** The Google Drive zip https://drive.google.com/file/d/1ClLdUAbcvRk4wgbm0rwbuB3u0x20Eotc/view (2.10 GB, downloaded 27 Nov 2026).
- **Contents.** Three maps (JungleIsland, MesaHybrid and VolcanoLarge), each with one world per entry. Blank base worlds are included for MesaHybrid and VolcanoLarge only. JungleIsland has no base world.
- **Worlds used.** `worlds/gdmc2022_mesahybrid` (61 MB) and `worlds/gdmc2022_volcanolarge` (108 MB), both gitignored.

Notes on the windows:
- **Biomes.** The 1.16 chunk format stores biomes outside the sections, so the survey has no biome shares. The classes come from the statistics alone.
- **Man-made blocks.** None, except 22 slab cells in gdmc22v_01 (a small structure). Mushroom blocks in gdmc22v_03 and 04 are natural huge mushrooms.
- **Chosen windows.** The first three and four candidates of the selection. They are under 10% overlap with each other.

## GDMC 2021 competition maps (Java 1.16.5, data version 2586)

| Layers | World | Box | Water | Height std | Buildable | Terrain class |
|---|---|---|---|---|---|---|
| gdmc21v_a | Volcano Base | -288, -208 to -32, 48 | 9% | 2.7 | 90% | gentle grass and sand, no lava |

Where the maps came from:
- **Page.** https://gendesignmc.wikidot.com/wiki:2021-settlement-generation-competition
- **Download.** The Dropbox folder https://www.dropbox.com/sh/5n9acmbqv27m2bh/AAD9NZn50RqrHX2cqOkyKcg4a?dl=0 (0.90 GB zip, downloaded 27 Nov 2026).
- **Contents.** `Hybrid` and `Volcano` worlds per entry, plus `Hybrid Base` and `Volcano Base`.
- **World used.** `worlds/gdmc2021_volcano_base` (8 MB, gitignored).

How the window was chosen:
- **Small map.** Volcano Base is small: fully generated over 368 × 352 blocks. Two 256-wide windows would overlap by at least 35%, so one was cut. It was cut from a block scan of the whole generated area (offset 112, 80), as the window with the most buildable land and no lava.
- **Rejected: Hybrid Base.** Every 256 × 256 window in it holds at least 1,906 man-made cells (stairs, slabs, walls, torches). The hybrid challenge map ships with an existing settlement.

## 512 × 512 maps for the real-scale city (MSCAI-28)

At 1 block = 1 m the Roman town of Barcino (360 × 300 inside the wall) does not fit a 256 map. These windows were cut from the same GDMC worlds as the 256 maps (`generator/worlds/`, see the sections above for the worlds and their licences) with `export_layers.py`. Each was chosen from a `gdmc_survey.py` survey with `gdmc_windows.py SURVEY --core 360,300` before any plan was run: the window must hold a 360 × 300 rectangle (with an 11-block margin) of which at least 85% is buildable by the layers rule, and overlap any other window by at most 10%. No 360 × 300 site in these worlds is 98% buildable (the best about 95%), so the real-scale packs set `site_buildable` 0.85 and allow at most 2% water inside the Roman town (`site_water`). Five further windows (from gdmc2022_volcanolarge, gdmc2022_mesahybrid, gdmc2023_entry4 and gdmc2024_original) failed to export: Amulet reported missing chunks or a lost world lock (most of them ran while another export had the same world open, the likely cause; a chunk-by-chunk check of three candidate windows found every chunk readable), and m512_12 failed once for that reason and was then exported alone. The numbers m512_02 to _05 and _09 are the failed ones.

| Layers | World | Box (x0, z0 to x1, z1) | Water | Height std (land) | Buildable |
|---|---|---|---|---|---|
| m512_01 | gdmc2024_original | −368, −144 to 144, 368 | 14% | 7.3 | 83% |
| m512_06 | gdmc2022_volcanolarge | −480, 384 to 32, 896 | 8% | 5.6 | 90% |
| m512_07 | gdmc2022_mesahybrid | −5328, 2880 to −4816, 3392 | 14% | 10.2 | 80% |
| m512_08 | gdmc2023_entry4 | 96, −320 to 608, 192 | 11% | 21.9 | 80% |
| m512_10 | gdmc2022_volcanolarge | −592, −304 to −80, 208 | 13% | 10.3 | 83% |
| m512_11 | gdmc2022_mesahybrid | −4816, 2032 to −4304, 2544 | 4% | 10.7 | 89% |
| m512_12 | gdmc2022_volcanolarge | −176, −592 to 336, −80 | 4% | 12.9 | 87% |

`full` (576 × 464, M1Original) is the one larger course map; it is not 512 deep. Each 512 layers folder is about 0.3 MB.

## Licences and terms (2021–2023)
- **No licence stated.** None of the competition pages states a licence or terms for the map files. The wikidot text is CC BY-SA 3.0, but that covers the page.
- **Use.** The organisers publish the maps for download after each competition. They are used here only for local research and are not redistributed. All world copies are under `generator/worlds/`, which is gitignored.
- **Credit.** GDMC organisers, Settlement Generation Competition 2021, 2022 and 2023.
- **Downloaded archives.** The archives themselves stay in a temporary folder outside the repository.

## Other GDMC maps
- **2020 and earlier.** The 2020 page links only entrants' code, and has no map download.
- **2025.** The 2025 map is Java 1.21.4, newer than PyMCTranslate 251 knows. It was not downloaded.

## Size and git
- **Not gitignored.** `layers/` is not gitignored. Each window's `layers.npz` is 50–110 kB.
- **Gitignored.** `worlds/` is gitignored. The kept GDMC worlds total about 570 MB, and each city world written from them is a full copy of its source world: 147 MB for 2024 and 249 MB for 2023.

## 1024 maps at 2 blocks per metre (MSCAI-32)
`m1024_01`, `06`, `07`, `08`, `10`, `11` and `12` are the seven `m512_*` maps doubled by `tools/upsample_map.py`
(heights bilinear and doubled above the lowest ground, the rest nearest; `meta.json` has `"bpm": 2`). They hold no
new terrain: each is the 512 map at 2 blocks per metre, for `make_city.py --bpm 2`. About 0.8–1.2 MB each.
