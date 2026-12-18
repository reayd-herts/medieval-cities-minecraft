# Ratings of the other parts of the city, Barcelona (MSCAI-26)

46 items rated blind on two 7-point Likert scales (likeness to the photographs; quality as part of a city), built by make_city.py on unseen maps. Medians and the count of each answer 1-7. Suggestions only: no generator setting is changed from these ratings.

| Part | n | likeness median | likeness 1-7 | quality median | quality 1-7 | program measure | Spearman with the measure: likeness, quality |
|---|---|---|---|---|---|---|---|
| bridge | 8 | 1 | 8 0 0 0 0 0 0 | 1 | 8 0 0 0 0 0 0 | span (cells) | constant (no ranking); constant (no ranking) |
| square | 8 | 1 | 5 2 1 0 0 0 0 | 1 | 5 2 1 0 0 0 0 | area (cells) | +0.18 [-0.63, +0.87]; +0.18 [-0.60, +0.82] |
| wall | 8 | 1 | 8 0 0 0 0 0 0 | 1 | 8 0 0 0 0 0 0 | height (blocks) | constant (no ranking); constant (no ranking) |
| street | 8 | 1 | 7 1 0 0 0 0 0 | 1 | 7 1 0 0 0 0 0 | width (cells) | +0.26 [-0.14, +0.78]; +0.26 [-0.15, +0.78] |
| aqueduct | 8 | 1 | 5 2 1 0 0 0 0 | 1 | 5 2 1 0 0 0 0 | height above ground (blocks) | +0.20 [-0.54, +1.00]; +0.20 [-0.59, +1.00] |
| city | 6 | 3 | 0 2 4 0 0 0 0 | 3 | 0 2 4 0 0 0 0 | built share of the map | +0.83 [+0.66, +0.95]; +0.83 [+0.66, +0.98] |

## What to change (lowest-rated parts first)

- **bridge** (medians: likeness 1, quality 1). Lowest: e01 on gdmc24_09 (1/1, span (cells) 25): Too simple; e05 on gdmc24_c (1/1, span (cells) 17): too simple; e25 on gdmc21v_a (1/1, span (cells) 3): I don't understand what IU am looking at
- **square** (medians: likeness 1, quality 1). Lowest: e11 on gdmc21v_a (1/1, area (cells) 554): too small and not flat.; e17 on gdmc22v_01 (1/1, area (cells) 531): should be flat.; e30 on gdmc24_c (1/1, area (cells) 296): too small
- **wall** (medians: likeness 1, quality 1). Lowest: e06 on gdmc22v_01 (1/1, height (blocks) 25): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small; e08 on gdmc22v_03 (1/1, height (blocks) 25): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small; e10 on gdmc21v_a (1/1, height (blocks) 25): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- **street** (medians: likeness 1, quality 1). Lowest: e20 on gdmc21v_a (1/1, width (cells) 3); e22 on gdmc22v_01 (1/1, width (cells) 4.7): resolution looks to be too small.; e27 on gdmc22v_03 (1/1, width (cells) 5): resolution looks to be too small.
- **aqueduct** (medians: likeness 1, quality 1). Lowest: e07 on gdmc21v_a (1/1, height above ground (blocks) 3): no aquaduct here; e18 on gdmc22v_03 (1/1, height above ground (blocks) 3): no aquaduct; e19 on gdmc24_c (1/1, height above ground (blocks) 3): no aquaduct
- **city** (medians: likeness 3, quality 3). likeness rises with built share of the map (rho +0.83): try larger values; quality rises with built share of the map (rho +0.83): try larger values. Lowest: e09 on gdmc24_09 (2/2, built share of the map 0.679): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.; e12 on gdmc24_05 (2/2, built share of the map 0.729): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.; e14 on gdmc24_c (3/3, built share of the map 0.862): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.

## Notes

- bridge: e01 (1/1): Too simple
- bridge: e05 (1/1): too simple
- bridge: e25 (1/1): I don't understand what IU am looking at
- bridge: e28 (1/1): too simp.le
- bridge: e32 (1/1): not complete
- bridge: e33 (1/1): not complete
- bridge: e40 (1/1): too simple
- bridge: e43 (1/1): bridges don't look like that, they don't have cornes they are always a straight line across 2 points.
- square: e02 (2/2): square should be on flat ground
- square: e03 (2/2): could be bigger.
- square: e11 (1/1): too small and not flat.
- square: e15 (3/3): too small
- square: e17 (1/1): should be flat.
- square: e30 (1/1): too small
- square: e39 (1/1): too small
- square: e45 (1/1): not flat and not square or rectangle
- wall: e06 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- wall: e08 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- wall: e10 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- wall: e23 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- wall: e34 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small. Also not complete
- wall: e35 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- wall: e36 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- wall: e46 (1/1): Walls whould have paths on them to walk down towers are not correctly constructed. Looks too small
- street: e22 (1/1): resolution looks to be too small.
- street: e27 (1/1): resolution looks to be too small.
- street: e29 (1/1): resolution looks to be too small.
- street: e37 (1/1): resolution looks to be too small.
- street: e41 (1/1): resolution looks to be too small.
- street: e42 (1/1): resolution looks to be too small.
- aqueduct: e07 (1/1): no aquaduct here
- aqueduct: e13 (2/2): seems to come from nowhere.
- aqueduct: e18 (1/1): no aquaduct
- aqueduct: e19 (1/1): no aquaduct
- aqueduct: e38 (1/1): no aquaduct
- aqueduct: e44 (1/1): no aquaduct
- city: e09 (2/2): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.
- city: e12 (2/2): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.
- city: e14 (3/3): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.
- city: e16 (3/3): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.
- city: e21 (3/3): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.
- city: e31 (3/3): Wrong resolution too small, squares should be bigger and romain buildings and a church is needed.
