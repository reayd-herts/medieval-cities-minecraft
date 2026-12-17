# Page 5 experiment for Florence: evolved against starting house settings on unseen maps (MSCAI-23)

The Barcelona experiment (`README_page5.md`) repeated with Florence's layout profile and house targets. Same plot rule, training maps, search settings and test maps; only the city changes. The Barcelona files are unchanged.

**Hypothesis, stated before the run:** as for Barcelona, the evolved house style scores a higher panel score than the starting settings (`style.DEFAULT_BUILD`, via `elements.default_genome`) on plots from maps not used in evolution. Expected difference from Barcelona: the evolved Florence genomes have few or no balconies.

## What was run

```
python3 generator/judging/page5.py --city florence   # about 5 minutes; writes the _florence files below
python3 generator/judging/page5.py --cross           # cross-city likeness check (cross_city.csv, cross_city.json)
python3 generator/judging/figures.py two_city        # docs/img/house_loop_florence.png
```

- **Targets.** `cities/florence/city.json` `house_targets`, read by eye on 17 Dec from seven photographs (assets `09_facades` and `08_streets`); each value has a one-line note of its source in `house_targets.notes`. Ground floor 6, storey 4, bay 3.5, balconies on 10% of upper windows, long balcony 15%, shop fronts 60%, shutters 85%, distinct floors 35%, light level 8 and torch spacing 4 (both kept equal to Barcelona: no measurement). Floor shares come from the Florence profile (OpenStreetMap, 333 buildings with floors).
- **Plots.** All maps planned with `citypack.profile("florence")`, so the plots differ from Barcelona's. Training: one plot each from gotic256 plan seeds 0, 1, 2, gdmc22m_01, gdmc23_01, gdmc24_b (6 plots, fronts 17 to 25 cells, rise 2 to 8). Test: 69 plots on 23 maps; gdmc24_a skipped (no site for the Roman core), as for Barcelona.
- **Search:** population 12, 2 elites, 20 generations, random mutation 0.3, search seeds 0, 1, 2, build seed 0. All three seeds run in full.
- Split was not used or judged.

## Files

`page5_plots_florence.csv`, `evolution_seeds_florence.csv`, `evolution_florence.csv`, `unseen_plots_florence.csv`, `unseen_florence.csv`, `unseen_stats_florence.json` (same columns as the Barcelona files); `cross_city.csv` and `cross_city.json` (both cities).

## Results

**Training curve** (mean over three seeds): starting settings 3.35; best 5.35 in generation 0, 6.92 in generation 19; population mean 3.69 to 5.69. Final best per seed: 6.96, 6.91, 6.91.

**Unseen plots** (69 plots on 23 maps; mean (SD) over plots; plots better / worse out of 69):

| Judge | Start | Evolved | Change | Better / worse |
|---|---|---|---|---|
| Proportion | 6.41 (0.51) | 7.46 (0.53) | +1.05 | 69 / 0 |
| Rhythm | 4.24 (1.13) | 8.95 (0.77) | +4.71 | 69 / 0 |
| Features | 8.20 (0.88) | 9.53 (0.00) | +1.33 | 60 / 4 |
| Light | 6.34 (0.87) | 8.95 (0.76) | +2.61 | 69 / 0 |
| Door (gate) | 10.00 | 10.00 | 0.00 | 0 / 0 |
| Walk (gate) | 9.89 | 10.00 | +0.11 | 10 / 0 |
| Earth (gate) | 7.03 (2.20) | 7.90 (1.92) | +0.87 | 40 / 22 |
| **Panel** | **4.40 (1.52)** | **6.89 (1.70)** | **+2.49** | 68 / 1 |
| Panel without light | 4.39 (1.51) | 6.83 (1.67) | +2.43 | 68 / 1 |

**Paired Wilcoxon signed-rank tests on panel score:** per plot (n = 69) median gain 2.36, p = 6.5e-13, rank-biserial r = 0.996, Cohen's dz = 1.86; per map (n = 23) higher on all 23, p = 2.4e-7; each seed's genome alone p from 5e-13 to 7e-13. The data support the hypothesis.

**Evolved genomes.** All three seeds converge on nearly the same house: no balconies (0.0, target 0.1), no long balcony, ground floor 6, storey 4, bay 4, shop front, shutters, plinth foundation, three terraces. Seeds 1 and 2 differ only in the floors gene, which is inert (each plot keeps its planned floors), so they score identically. They differ in `lamp_every` (3 against 6) and trim.

**Against the Barcelona genomes**, the differences go the expected way: Florence ground floor 6 in all three (Barcelona 5 in all three), bay 4 in all three (Barcelona 3, 3, 4), balcony share 0.0 in all three (Barcelona 0.02, 1.0, 0.06), no long balcony (Barcelona seed 1 has one), plinth in all three (Barcelona one of three). Both cities keep shutters, three terraces and storey 4. The balcony contrast is weaker than it looks: two of three Barcelona genomes also have almost no balconies (see `README_page5.md`).

**Where the gain comes from.** Rhythm gives the largest gain (+4.71): the default genome's balcony share 0.6 gives each upper floor a different window/balcony layout, against a Florence target of 35% distinct floors; the evolved genomes have no balconies, so their upper floors repeat, and they chose bay 4 against the default's 3 (target 3.5; the judge measures spacing along each run, which is not the same as the bay setting). Light gains less of the total than for Barcelona (panel gain without light 2.43 against 2.49). Earth is the only judge worse on many plots (22 of 69): the evolved plinth with three terraces moves more earth on some plots than the default.

## Cross-city likeness check

`page5.py --cross` builds each city's three evolved genomes on each city's 69 test plots (each set planned with its own city's profile) and scores every house against both cities' targets. Mean panel score per plot (mean over the three genomes), n = 69:

| Plots | Targets | Barcelona genomes | Florence genomes | Own minus other, Wilcoxon p |
|---|---|---|---|---|
| Barcelona | Barcelona | **6.13** | 5.60 | +0.53, p = 1.3e-8 (61 better / 8 worse) |
| Barcelona | Florence | 6.12 | **7.05** | +0.93, p = 1.6e-11 (67 / 2) |
| Florence | Barcelona | 5.62 | 5.62 | 0.00, p = 0.42 (39 / 30) |
| Florence | Florence | 5.58 | **6.89** | +1.31, p = 9.2e-13 (68 / 1) |

Two cells reproduce the main runs (6.13 for Barcelona, 6.89 for Florence), so the check uses the same plots and builds.

- Against **Florence's targets**, the Florence genomes score clearly higher than Barcelona's on both plot sets (+0.93 and +1.31).
- Against **Barcelona's targets**, the Barcelona genomes are higher on Barcelona's plots (+0.53) but level with the Florence genomes on Florence's plots (5.62 each). So three of the four comparisons favour the city's own style; the fourth is a tie.
- The asymmetry fits the genomes: two of the three Barcelona genomes have almost no balconies and so already sit near the Florence style, while the Florence genomes are all without balconies. The Barcelona targets separate the two styles less well than the Florence targets do.
- This is a likeness check between the two sets of program targets, not a check against photographs.

## Limitations

- **Program judges only, targets from seven photographs.** A higher panel score is evidence of matching the numbers, not of looking like Florence. The bay of 3.5 and the balcony share of 0.1 are the least certain estimates.
- **The starting genome is Barcelona-flavoured.** `DEFAULT_BUILD` has balconies on 60% of windows, so part of the Florence gain is moving away from Barcelona defaults, and the Florence start is a weaker baseline than Barcelona's.
- **The search converged on one house.** All seeds found nearly the same genome, so the three seeds are not three independent styles.
- **Light and torch spacing targets** were not measured for Florence; they are Barcelona's values.
