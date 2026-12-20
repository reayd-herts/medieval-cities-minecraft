# The house experiments at 2 blocks per metre (MSCAI-35)

The page-5 and v2 house experiments repeated with the final generator at 2 blocks per metre (bpm 2), so that the report can describe them for the city as it is now built. Nothing in the generator, the judges, the frozen files or the earlier result files was changed; every new file has a `_2x` suffix. Code: `generator/judging/evolve_2x.py` (commands in its docstring); data: `results/*_2x.*`, `results/experiments_2x.json`.

## Method

The method is the v2 search (`evolve_v2.py`, MSCAI-29) moved to bpm 2:

- **Search.** As page 5 and v2: search seeds 0, 1, 2; 20 generations; population 12; 2 elites; `RandomMutation`; build seed 0; fitness the mean panel-v2 score over the training plots. The v2 genome (`elements.genes_for(style)`), with the genes that are lengths (ground floor, storey, bay, roof steps) multiplied by 2, as `citypack.per_metre` scales the same build settings; a mutation step is therefore half a metre. `lamp_every` stays in blocks, as in the generator.
- **Panel.** Panel v2 (proportion, rhythm, features, light, door, walk, earth, colour, detail, old town) with the bpm fixes of MSCAI-31 and -32 (measures in metres; the detail target divided by bpm). Targets: each city's design-set targets with its photo palette.
- **Plans.** `make_city.plan_for(city, map, seed, "real", bpm=2)`, cached in `generator/cache/plans_2x/` (git-ignored). A 1024 plan takes about 3 minutes and 4 GB at its peak; no city was built in full.
- **Training plots.** One plot per plan on the two maps the bpm-2 city was developed on (MSCAI-31 to -33): `m1024_06` and `m1024_08`, plan seeds 0, 1 and 2 (6 plots, as page 5's six training plans).
- **Test plots.** Up to 3 plots per unseen map, plan seed 0: the other five m1024 maps (01, 07, 10, 11, 12) and the 24 page-5 test maps upsampled to 2 blocks per metre (`tools/upsample_map.upsample`, folders `generator/layers/x2_<map>`, git-ignored; rebuilt by `evolve_2x.py maps`). The upsampled 256 maps are 256 m across, so the Roman town is shrunk to fit, as at 1 block = 1 m on the same maps. They were added because five maps alone cannot give p < 0.05 in a per-map Wilcoxon test (smallest possible p 0.0625).
- **Plot rule.** `page5.select_plots`, score-blind, with its thresholds in metres (straight street front of at least 6 m = 12 cells, ground rise 2–8 m = 4–16 blocks), in the design set's zone: inside the Roman wall for the old town, outside for the later town. Old-town plots on blocks that the city builds as Roman houses (`roman.roman_blocks`, half the Roman town's blocks at bpm 2) are left out, because the house genome does not reach them. At bpm 2 `building()` draws an old-town house's floors (2 or 3) from the plot's own stream; the plot context is given the same number so that the judges see the floors that are built (checked on every house of the pre-flight: built floors = judged floors).
- **Statistics.** Per unseen plot: the starting genome (the design set's build settings) against the mean of the three evolved genomes; Wilcoxon signed-rank per plot and per map (the mean of the map's plots), matched-pairs rank-biserial r, better/worse counts (`page5.paired`); the same for each judge that scores every plot.
- **Failed plans.** Florence's town finds no site on four upsampled maps (`x2_gdmc23_04`, `x2_gdmc24_03`, `x2_gdmc24_11`, `x2_gdmc24_a`: "no site for the Roman core even at 20%"), so Florence is tested on 25 maps (75 plots). Every other plan succeeded; every successful plan gave 3 plots of each design set.

**Split (E3).** Split is read with `for_tuning=False` only for its own search and the cross-city check. Its targets are those set before the 1 block = 1 m held-out test; no Split setting was added or changed, and the plot rule, maps, genome and search were committed (`evolve_2x.py`, commit a817408) before the first Split search ran. Split was already used as the held-out city at 1 block = 1 m (git tag `method-freeze`, MSCAI-16, `results/README_split.md`), and the 2x method (bpm settings, the Roman houses, the old-town overlay `style.OLD_TOWN_BPM2`, the bpm fixes of the judges) was developed after that test, though never on Split's results. This is therefore a repeat of the held-out test at the new scale, not a fresh blind one. Split's design sets have no photo palette and no `detail_share`, `arch_share`, `floors` or `window` targets: the colour judge does not score, and the detail and old-town judges use their defaults (35% detail at 1 block = 1 m, 3–4 storeys, arched doorway share 0.8, and windows judged against tall ones, since only a `"window": "small"` target asks for small windows).

## Results

### E1 and E3: starting against evolved house settings on unseen plots

| City | design set | plots | start mean | evolved mean | better / worse | p (plots) | r | maps | p (maps) | r (maps) |
|---|---|---|---|---|---|---|---|---|---|---|
| barcelona | old_town | 87 | 3.572 | 5.123 | 76 / 11 | 5.26e-14 | 0.929 | 29 | 7.45e-09 | 0.995 |
| barcelona | later_town | 87 | 2.711 | 4.851 | 87 / 0 | 5.46e-16 | 1.0 | 29 | 3.73e-09 | 1.0 |
| florence | old_town | 75 | 3.645 | 5.31 | 66 / 9 | 1.48e-12 | 0.94 | 25 | 1.19e-07 | 0.994 |
| florence | later_town | 75 | 2.606 | 5.7 | 75 / 0 | 5.28e-14 | 1.0 | 25 | 5.96e-08 | 1.0 |
| london | old_town | 87 | 2.211 | 5.033 | 87 / 0 | 5.46e-16 | 1.0 | 29 | 3.73e-09 | 1.0 |
| london | later_town | 78 | 2.95 | 4.721 | 77 / 1 | 2.12e-14 | 0.996 | 28 | 7.45e-09 | 1.0 |
| split | old_town | 87 | 2.899 | 5.073 | 84 / 3 | 7.21e-16 | 0.996 | 29 | 3.73e-09 | 1.0 |
| split | later_town | 87 | 2.067 | 4.693 | 86 / 1 | 5.65e-16 | 0.999 | 29 | 3.73e-09 | 1.0 |

#### The panel's two parts and the m1024 maps alone

Panel = gate (door x walk x earth / 1000) x mean of the quality judges that score. Per plot, start -> evolved means, Wilcoxon p, better / worse. m1024 only: the five full-size bpm-2 test maps.

| Set | gate | quality mean | m1024 only: plots, start -> evolved | better / worse | p (plots) | p (maps, n 5) |
|---|---|---|---|---|---|---|
| barcelona_old_town | 0.561 -> 0.789 (p 5.11e-14; 79/7) | 6.338 -> 6.478 (p 0.018; 45/42) | 15, 3.93 -> 5.247 | 12 / 3 | 0.000854 | 0.0625 |
| barcelona_later_town | 0.555 -> 0.746 (p 2.63e-13; 70/2) | 4.876 -> 6.517 (p 5.46e-16; 87/0) | 15, 2.995 -> 4.87 | 15 / 0 | 6.1e-05 | 0.0625 |
| florence_old_town | 0.574 -> 0.808 (p 3.53e-12; 68/6) | 6.335 -> 6.571 (p 9.31e-07; 55/20) | 15, 3.949 -> 5.276 | 13 / 2 | 0.000854 | 0.0625 |
| florence_later_town | 0.57 -> 0.793 (p 2.34e-11; 61/13) | 4.566 -> 7.187 (p 5.28e-14; 75/0) | 15, 2.662 -> 5.347 | 15 / 0 | 6.1e-05 | 0.0625 |
| london_old_town | 0.53 -> 0.801 (p 2.66e-15; 81/6) | 4.184 -> 6.268 (p 5.46e-16; 87/0) | 15, 2.19 -> 5.118 | 15 / 0 | 6.1e-05 | 0.0625 |
| london_later_town | 0.537 -> 0.77 (p 1.11e-12; 70/7) | 5.462 -> 6.102 (p 2.48e-14; 75/3) | 15, 2.764 -> 3.946 | 15 / 0 | 6.1e-05 | 0.0625 |
| split_old_town | 0.56 -> 0.787 (p 4.48e-14; 79/7) | 5.144 -> 6.426 (p 5.46e-16; 87/0) | 15, 3.1 -> 5.12 | 15 / 0 | 6.1e-05 | 0.0625 |
| split_later_town | 0.557 -> 0.786 (p 1.51e-12; 73/10) | 3.753 -> 6.0 (p 6.06e-16; 85/2) | 15, 2.211 -> 4.894 | 15 / 0 | 6.1e-05 | 0.0625 |

#### Per judge (mean start -> evolved; Wilcoxon p; better / worse plots)

| Set | proportion | rhythm | features | light | door | walk | earth | colour | detail | old_town |
|---|---|---|---|---|---|---|---|---|---|---|
| barcelona_old_town | 5.803 -> 5.513 (p 1.41e-16; 0/87) | 5.608 -> 6.711 (p 0.0122; 40/45) | 9.42 -> 8.67 (p 3.87e-15; 1/86) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.789 -> 9.829 (p 0.00279; 41/15) | 5.731 -> 8.014 (p 6.65e-14; 78/6) | 6.172 -> 6.173 (p 0.0114; 25/62) | 8.386 -> 9.498 (p 4.64e-09; 66/21) | 8.978 -> 8.781 (p 8.37e-05; 14/33) |
| barcelona_later_town | 6.836 -> 6.664 (p 2.97e-15; 6/81) | 5.897 -> 6.468 (p 0.00142; 63/24) | 6.723 -> 7.437 (p 7.77e-12; 72/14) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.974 -> 9.995 (p 0.0277; 6/0) | 5.558 -> 7.46 (p 2.64e-12; 64/1) | 8.235 -> 8.797 (p 5.38e-16; 87/0) | 1.567 -> 9.739 (p 5.46e-16; 87/0) | - |
| florence_old_town | 5.831 -> 4.81 (p 4e-14; 0/75) | 4.516 -> 6.85 (p 1.68e-08; 51/24) | 9.88 -> 9.71 (p 7.85e-07; 0/32) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.801 -> 9.998 (p 2.1e-08; 42/1) | 5.851 -> 8.084 (p 3.77e-11; 62/8) | 5.948 -> 5.88 (p 0.00212; 16/59) | 8.844 -> 9.575 (p 3.05e-05; 49/25) | 9.325 -> 9.168 (p 1.81e-07; 1/35) |
| florence_later_town | 6.7 -> 7.438 (p 5.21e-14; 75/0) | 3.949 -> 8.993 (p 5.13e-14; 75/0) | 6.886 -> 9.31 (p 5.26e-14; 75/0) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.942 -> 9.915 (p 0.047; 10/33) | 5.732 -> 7.994 (p 1.47e-11; 62/10) | 7.847 -> 8.418 (p 5.25e-14; 75/0) | 2.011 -> 8.964 (p 5.5e-14; 74/1) | - |
| london_old_town | 4.686 -> 4.853 (p 5.07e-09; 65/22) | 3.52 -> 6.996 (p 3.91e-12; 65/22) | 8.0 -> 10.0 (p 1.09e-20; 87/0) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.692 -> 9.961 (p 3.84e-11; 62/7) | 5.469 -> 8.042 (p 1.1e-14; 79/6) | 3.096 -> 2.849 (p 5.45e-16; 0/87) | 3.717 -> 9.872 (p 5.46e-16; 87/0) | 6.269 -> 9.305 (p 2.64e-16; 87/0) |
| london_later_town | 6.926 -> 6.794 (p 1.46e-14; 0/78) | 5.929 -> 6.78 (p 3.75e-06; 41/4) | 4.569 -> 6.55 (p 2.21e-14; 76/1) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.986 -> 9.929 (p 8.92e-05; 3/29) | 5.375 -> 7.752 (p 6.37e-13; 70/7) | 6.32 -> 7.687 (p 1.68e-14; 78/0) | 9.03 -> 8.803 (p 2.65e-05; 19/59) | - |
| split_old_town | 5.343 -> 4.839 (p 3.67e-16; 0/87) | 4.737 -> 6.398 (p 2.98e-12; 71/16) | 8.63 -> 8.952 (p 5.07e-05; 61/26) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.754 -> 9.967 (p 2.93e-08; 46/8) | 5.738 -> 7.904 (p 2.05e-13; 77/7) | - | 5.353 -> 9.43 (p 2.48e-15; 81/6) | 6.799 -> 8.94 (p 2.94e-16; 86/1) |
| split_later_town | 6.255 -> 5.341 (p 5.36e-16; 0/87) | 3.443 -> 6.433 (p 1.26e-15; 83/3) | 7.192 -> 9.269 (p 3.23e-14; 73/12) | 0.0 -> 0.0 (p 1; 0/0) | 10.0 -> 10.0 (p 1; 0/0) | 9.903 -> 9.993 (p 0.000155; 18/1) | 5.62 -> 7.863 (p 2.45e-12; 72/10) | - | 1.877 -> 8.958 (p 5.85e-16; 86/1) | - |

### E2: cross-city (each city's own test plots and targets; mean panel v2 score)

**old_town** (rows: targets and plots of; columns: evolved settings of)

| | barcelona | florence | london | split | own best |
|---|---|---|---|---|---|
| barcelona | 5.123 | 5.043 | 4.381 | 4.576 | yes |
| florence | 4.996 | 5.310 | 4.414 | 4.612 | yes |
| london | 3.816 | 3.904 | 5.033 | 4.126 | yes |
| split | 4.513 | 4.782 | 4.671 | 5.073 | yes |

| own against other (own plots, own targets) | n | own better / worse | p | r |
|---|---|---|---|---|
| barcelona vs florence | 87 | 57 / 30 | 0.00107 | 0.404 |
| barcelona vs london | 87 | 85 / 2 | 9.84e-16 | 0.991 |
| barcelona vs split | 87 | 79 / 8 | 7.76e-14 | 0.923 |
| florence vs barcelona | 75 | 66 / 9 | 1.3e-09 | 0.806 |
| florence vs london | 75 | 74 / 1 | 7e-14 | 0.995 |
| florence vs split | 75 | 73 / 2 | 1.33e-13 | 0.984 |
| london vs barcelona | 87 | 85 / 2 | 6.06e-16 | 0.998 |
| london vs florence | 87 | 85 / 2 | 6.73e-16 | 0.997 |
| london vs split | 87 | 86 / 1 | 3.86e-15 | 0.97 |
| split vs barcelona | 87 | 75 / 12 | 1.67e-12 | 0.871 |
| split vs florence | 87 | 70 / 17 | 1.22e-08 | 0.703 |
| split vs london | 87 | 75 / 12 | 8.54e-14 | 0.921 |

**later_town** (rows: targets and plots of; columns: evolved settings of)

| | barcelona | florence | london | split | own best |
|---|---|---|---|---|---|
| barcelona | 4.851 | 4.571 | 3.744 | 4.225 | yes |
| florence | 4.548 | 5.700 | 3.808 | 5.050 | yes |
| london | 2.859 | 3.414 | 4.721 | 3.040 | yes |
| split | 3.870 | 4.534 | 2.930 | 4.693 | yes |

| own against other (own plots, own targets) | n | own better / worse | p | r |
|---|---|---|---|---|
| barcelona vs florence | 87 | 62 / 25 | 0.00454 | 0.35 |
| barcelona vs london | 87 | 72 / 15 | 4.45e-12 | 0.854 |
| barcelona vs split | 87 | 67 / 20 | 6.45e-07 | 0.614 |
| florence vs barcelona | 75 | 63 / 12 | 8.59e-11 | 0.862 |
| florence vs london | 75 | 74 / 1 | 5.5e-14 | 0.999 |
| florence vs split | 75 | 73 / 2 | 7.59e-14 | 0.994 |
| london vs barcelona | 78 | 78 / 0 | 1.68e-14 | 1.0 |
| london vs florence | 78 | 78 / 0 | 1.68e-14 | 1.0 |
| london vs split | 78 | 78 / 0 | 1.68e-14 | 1.0 |
| split vs barcelona | 87 | 73 / 14 | 1.77e-12 | 0.87 |
| split vs florence | 87 | 64 / 23 | 9.53e-05 | 0.482 |
| split vs london | 87 | 87 / 0 | 5.46e-16 | 1.0 |


## Figures

- `docs/img/experiments_2x_unseen.png`: per design set and city (London added as a fourth row, MSCAI-37), the panel-v2 score of the starting and the evolved settings on every unseen plot (boxes; grey lines join the two scores of one plot).
- `docs/img/cross_city_2x.png`: the E2 tables as heat maps (row best in bold).

Both are flat matplotlib drawings from the result files (`evolve_2x.py report`); no textures.

## What the numbers say

**Training maps.** "Development maps" was read as the two maps the bpm-2 city was developed on (`m1024_06`, `m1024_08`); in the repository the phrase otherwise only names page 5's training plans (`page5.TRAIN`, 256 maps at 1 block = 1 m). A different choice would need the searches to be run again.

**E1 (Barcelona, Florence).** On unseen plots the evolved settings score higher than the starting settings in all four searches, per plot and per map (all p < 1e-6; rank-biserial r 0.93 to 1.0). The gain is larger at 2 blocks per metre than in the 1 block = 1 m v2 search (Barcelona old town 5.21 to 6.80 on 72 plots, later town 4.03 to 5.97), mostly because the starting settings score lower at bpm 2 (old town 3.57, later town 2.71), not because the evolved houses score higher.

Per judge, the gains come from the same few judges in every search:
- **Earth** rises in all six searches (about 5.7 to 8.0): every one of the 18 evolved genomes uses the stone plinth foundation in place of cut-and-fill, and most use 2 or 3 terrace levels. Earth, door and walk are gates in the panel (`judges.mean_score`): they multiply the mean of the quality judges by score/10. The table of the panel's two parts shows what this means. In the old towns of Barcelona and Florence the gate rises from about 0.56 to 0.79 (×1.4) while the mean of the quality judges hardly moves (Barcelona 6.34 to 6.48, 45 plots better and 42 worse; Florence 6.34 to 6.57): about nine-tenths of the old-town gain is the change of foundation, not the façade. In the later towns and in Split both parts rise: the quality mean goes from 4.88 to 6.52 (Barcelona), 4.57 to 7.19 (Florence), 3.75 to 6.00 and 5.14 to 6.43 (Split later and old town), mostly through the detail judge below, i.e. plainer façades.
- **Detail** rises sharply in the later town (Barcelona 1.6 to 9.7; Florence 2.0 to 9.0): the later-town start has about 31–33% of its façade cells in partial blocks against a bpm-2 target of 20%, and the evolved later-town genomes drop the shop fronts (5 of 6 genomes) and the cornice (plain or eaves roof edges) to come down to it. In the old town the rise is smaller (8.4 to 9.5).
- **Rhythm** rises everywhere (wider bays: 7 to 12 blocks, 3.5 to 6 m, against the start's 6 to 8 blocks).
- **Proportion falls** in five of six searches (for example Barcelona old town 5.80 to 5.51, worse on all 87 plots): the search trades it for the other judges. **Features** falls in Barcelona's and Florence's old town and rises in the later towns and in Split's old town. The **old-town judge** falls slightly in Barcelona and Florence. Colour changes little.
- **Light scores 0 for every house, start and evolved**, and the **door** gate is 10 for every house: at bpm 2 houses carry no torches (MSCAI-33) and there is no lamp on a single plot, so the light judge cannot separate settings; as one of the quality judges averaged it only lowers every panel score in the same proportion. This is a limit of the panel at bpm 2, not a result.

**E3 (Split, held out).** The same holds for Split: old town 2.90 to 5.07 (84 of 87 plots better), later town 2.07 to 4.69 (86 of 87), per map p 3.7e-9 for both. With the caveat above: Split was the held-out city at 1 block = 1 m, and the 2x method was developed afterwards, so this is a repeat test at the new scale, not a fresh blind one. Split's old-town judge rises (6.8 to 8.9) because its default targets ask for tall windows, which the Split genomes choose.

**E2 (cross-city).** (Written before London was added; for the four-city tables see the London section below.) In all six rows (three cities, two design sets) each city's own evolved settings score highest against its own targets on its own plots, and the paired tests of own against other are all p < 0.005 (smallest effect: Barcelona against Florence settings, r 0.35 to 0.40). The full grid (`results/cross_city_2x_<style>.csv`) also scores every city's settings on every other city's plots: for every plot city the ranking follows the targets, not the plots. As at 1 block = 1 m, the targets carry each city's style; the judges, not a person, measure that likeness.

## E4: human check set `round4_houses`

40 Barcelona houses at bpm 2 for the grid rating page, made by `python3 generator/judging/human.py round4-houses` (seed 26 + 35): for each design set 10 unseen test plots of the E1 search (one plot per map first, on 18 maps in all), each built with the design set's starting settings and with one evolved genome (seeds 0, 1, 2 in turn): 10 old-town start, 10 old-town evolved, 10 later-town start, 10 later-town evolved, shuffled, ids h01–h40. The page shows only the ids. The key (type, plot, start or evolved, seed, panel-v2 score, genome) is `results/human_sample_barcelona_round4_houses.csv`.

- Photo strips (Barcelona photographs, free licences only): old town (`old_house_2x`) Carrer de la Pietat and Carrer de l'Ave Maria (08), the Temple of Augustus columns (07), the cathedral on Carrer del Bisbe (13), Santa Maria del Pi (14) and the Palau Reial Major (15), with the Ajuntament and the Generalitat left out; later town (`later_house_2x`) three façade photographs (09) and the shop fronts on Carrer dels Banys Nous (10).
- Flat card pictures and the 3D blocks are committed in `tools/viewer/rate/round4_houses/`. Textured cards are local only (Mojang textures, git-ignored): `python3 tools/block_picture.py cards round4_houses`.
- Open it: `python3 tools/rate_server.py`, then http://localhost:8000/tools/viewer/rate.html?set=round4_houses (Set menu: "Round 4: houses at 2 blocks per metre"). Saving the ratings runs `human.py round4-report-houses`, which writes `results/human_round4_houses_barcelona.json` and `.md`: per design set and overall, likeness, quality and the ranking score (likeness + 1.5 × best/worst) of start against evolved by Wilcoxon signed-rank paired by plot, the same and the best/worst marks by Mann-Whitney U unpaired, best and worst counts, and Spearman (95% bootstrap interval) of the ranking score with the panel-v2 score.
- Not yet rated: the set is ready; no result exists until the person rates it.

## London (held out, MSCAI-37)

London is a fourth, held-out pack added after the method was frozen (git tag `method-freeze-2x`, commit 3278bc2): a city with the standard Roman centre and buildings in the style of Kensington, not a replica of London. Only data is new (`cities/london/city.json`: the Kensington layout from OpenStreetMap, house targets read from Kensington photographs, palettes by k-means; its Roman core is Barcelona's, by the student's decision of 20 December). The generator, the judges and the other packs were not changed. Code was changed only where it listed the cities by name: `evolve_2x.CITIES` and the held-out test now read the packs (`citypack.cities()`, the pack's `held_out`), and the same in `scale_measures.CITIES` and `tests/test_citypack.py`. London is read with `for_tuning=False`, as Split.

The method is E1 and E2 above without change: 3 seeds x 20 generations x population 12; training plots on `m1024_06` and `m1024_08` (plan seeds 0-2); the same 29 unseen test maps; Wilcoxon signed-rank per plot and per map; per-judge changes; London added as a row and a column of the cross-city check. All 35 London plans succeeded. The old town has 3 plots on every map (87 plots, 29 maps). The later town has 78 plots on 28 maps: `x2_gdmc23_05` has no eligible later-town plot, and `x2_gdmc22m_02`, `x2_gdmc24_05` and `x2_gdmc24_d` have one each.

**E1 (London).** On unseen plots the evolved settings score higher than the starting settings in both design sets. In the old town the score goes from 2.21 to 5.03, better on 87 of 87 plots (per plot p 5.5e-16, per map p 3.7e-9, r 1.0). In the later town it goes from 2.95 to 4.72, better on 77 of 78 plots (per plot p 2.1e-14, r 0.996; per map p 7.5e-9, r 1.0). On the five m1024 maps alone, 15 of 15 plots are better in both sets (per map p 0.0625, the smallest five maps can give).
- **The gate (foundation) accounts for less of the gain than in Barcelona's and Florence's old towns.** The gate rises from 0.53 to 0.80 (old town) and from 0.54 to 0.77 (later town): every evolved genome again uses the stone plinth foundation. The mean of the quality judges also rises in both sets: 4.18 to 6.27 in the old town (87 of 87 plots) and 5.46 to 6.10 in the later town (75 of 78).
- **Old town.** The rise comes from detail (3.72 to 9.87), rhythm (3.52 to 7.00), features (8.0 to 10.0) and the old-town judge (6.27 to 9.31). The London old-town start is far from its detail target (share of façade cells in partial blocks). Colour falls a little on every plot (3.10 to 2.85).
- **Later town.** The rise comes from features (4.57 to 6.55), colour (6.32 to 7.69), rhythm (5.93 to 6.78) and earth (5.38 to 7.75). Unlike Barcelona and Florence, detail falls slightly (9.03 to 8.80). The start already meets the detail target, and the evolved genomes keep balconies and string courses.
- **Unchanged caveats.** Light is 0 and door is 10 for every house, as in the other cities, so neither judge separates settings at bpm 2. Proportion falls slightly in the later town (6.93 to 6.79, worse on all 78 plots).

**E2 with London.** In all eight rows (four cities, two design sets), each city's own evolved settings score highest against its own targets on its own plots. Every paired test that involves London gives p < 1e-11:
- London's settings against each other city's on London's plots: better on 85-86 of 87 plots (old town) and on 78 of 78 (later town).
- Each other city's own settings against London's settings on its plots: better on 72-87 plots.

London's row is the most distinct. Under London's targets, the other cities' later-town settings score 2.86-3.41 against London's own 4.72. In the old town they score 3.82-4.13 against 5.03. The 27 earlier cells of each table and their tests are reproduced exactly.

**Caveats specific to London.**
- **Two versions of the planner.** London's plans were made with the frozen planner (MSCAI-36: the paved intervallum inside the wall and the open pomerium outside it at bpm 2). The cached Barcelona, Florence and Split plans used in the cross-city check (`../mcm-exp/generator/cache/plans_2x`) predate it. They were reused, not re-planned, so that the published E1/E2 numbers stand. The house builder and the judges are the same for both, so only which plots exist differs. The same applies when London's E1 numbers are set beside Barcelona's, Florence's and Split's.
- **London is not a blind test of the targets.** The pack (house targets read by eye from photographs, palettes) was made before this run and not changed afterwards. However, it was made by the same process as the other packs, after their results were known.
- **The Roman core is Barcelona's.** Its size, wall and towers are not London's, so the Roman blocks and the old-town zone are the same size as Barcelona's on every map. On `m1024_06` the two cities' Roman cores are identical.

## Limits

- The evolved genomes may use odd numbers of blocks for ground floor, storey and bay (half-metre steps); the start uses whole metres. Both build without failure (before the run, 10 random genomes per design set on two Barcelona plots each, on `m1024_06` and `x2_gdmc22m_02`: no failure, and built floors equal judged floors).
- The light and door judges are constant at bpm 2 (see above).
- Split's targets lack the v2 keys, so its colour judge does not score and its detail and old-town judges use defaults.
- The 24 upsampled maps are 256 m maps with a shrunk Roman town; the five m1024 test maps are the only full-size bpm-2 sites in the test set. On them alone (15 plots per set) the evolved settings are better on 12 to 15 of 15 plots in every set (p 0.0009 or less per plot); per map (n 5) p is 0.0625 in every set, the smallest value five maps can give.
- Old-town houses are built with 2 or 3 floors at bpm 2 (`style.OLD_TOWN_BPM2`) against old-town targets of 3–4 floors, so a 2-floor house scores 0 on the proportion judge's floor part and loses on the old-town judge's storey part. The floors are the same for start and evolved, so this lowers both, not the difference.
- Built floors equal judged floors was checked on old-town plots of all three cities (Barcelona before the run; Florence and Split afterwards on `m1024_01` and `x2_gdmc22m_02`, start and evolved genomes).
- Four of Florence's upsampled test maps have no site for its town.
- In 4 of the 40 round-4 cards (h04, h09, h12, h18) a large part of the picture is a blank side wall: the plot is on a corner and the elevation shows both fronts, as in round 3.
- Memory: a 1024 plan peaks at about 4 GB, a search at about 2 GB (`/usr/bin/time`), the cross-city check at about 1.5 GB per design set. At most one plan ran at a time; at the busiest point two plans (one 1024, one 512) overlapped one search (about 7 GB), and later three searches ran together (about 6 GB).
- The 24 upsampled layer folders (`generator/layers/x2_*`) and the plan cache (`generator/cache/plans_2x/`, about 0.45 GB) are left in the worktree, git-ignored; `city_runs.py` and `export_viewer.py` list every folder in `generator/layers`, so remove the `x2_*` folders before using those over all maps.
