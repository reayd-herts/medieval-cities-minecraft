# Ratings of the other parts of the city, Barcelona (MSCAI-26)

46 items rated blind on two 7-point Likert scales (likeness to the photographs; quality as part of a city), built by make_city.py on unseen maps. Medians and the count of each answer 1-7. Suggestions only: no generator setting is changed from these ratings. Ranking = likeness + 1.5 x best/worst (best +1, worst -1), ties broken by quality.

| Part | n | best / worst | likeness median | likeness 1-7 | quality median | quality 1-7 | program measure | Spearman with the measure: ranking; likeness; quality |
|---|---|---|---|---|---|---|---|---|
| bridge | 8 | 0 / 0 | 1 | 8 0 0 0 0 0 0 | 1 | 8 0 0 0 0 0 0 | span (cells) | no ranking information; constant (no ranking); constant (no ranking) |
| square | 8 | 0 / 0 | 1 | 8 0 0 0 0 0 0 | 1 | 8 0 0 0 0 0 0 | area (cells) | no ranking information; constant (no ranking); constant (no ranking) |
| wall | 8 | 0 / 0 | 2 | 0 8 0 0 0 0 0 | 2 | 0 8 0 0 0 0 0 | height (blocks) | no ranking information; constant (no ranking); constant (no ranking) |
| street | 8 | 0 / 0 | 3 | 0 0 8 0 0 0 0 | 3 | 0 0 8 0 0 0 0 | width (cells) | no ranking information; constant (no ranking); constant (no ranking) |
| aqueduct | 8 | 0 / 0 | 1 | 8 0 0 0 0 0 0 | 1 | 8 0 0 0 0 0 0 | height above ground (blocks) | no ranking information; constant (no ranking); constant (no ranking) |
| city | 6 | 0 / 0 | 1 | 6 0 0 0 0 0 0 | 1 | 6 0 0 0 0 0 0 | built share of the map | no ranking information; constant (no ranking); constant (no ranking) |

## What to change (lowest-rated parts first)

- **bridge** (medians: likeness 1, quality 1). Lowest: e01 on gdmc24_09 (1/1, span (cells) 25); e05 on gdmc24_c (1/1, span (cells) 17); e25 on gdmc21v_a (1/1, span (cells) 3)
- **square** (medians: likeness 1, quality 1). Lowest: e02 on gdmc24_c (1/1, area (cells) 647); e03 on gdmc24_09 (1/1, area (cells) 507); e11 on gdmc21v_a (1/1, area (cells) 554)
- **aqueduct** (medians: likeness 1, quality 1). Lowest: e07 on gdmc21v_a (1/1, height above ground (blocks) 3); e13 on gdmc21v_a (1/1, height above ground (blocks) 4); e18 on gdmc22v_03 (1/1, height above ground (blocks) 3)
- **city** (medians: likeness 1, quality 1). Lowest: e09 on gdmc24_09 (1/1, built share of the map 0.679); e12 on gdmc24_05 (1/1, built share of the map 0.729); e14 on gdmc24_c (1/1, built share of the map 0.862)
- **wall** (medians: likeness 2, quality 2). Lowest: e06 on gdmc22v_01 (2/2, height (blocks) 25); e08 on gdmc22v_03 (2/2, height (blocks) 25); e10 on gdmc21v_a (2/2, height (blocks) 25)
- **street** (medians: likeness 3, quality 3). Lowest: e04 on gdmc22v_03 (3/3, width (cells) 5); e20 on gdmc21v_a (3/3, width (cells) 3); e22 on gdmc22v_01 (3/3, width (cells) 4.7)

## Notes


## Overall notes (from the page)

### all

meh, its ok.

### square

Can only be built on flat land.

### wall

Uneven. not consistent

### street

Could be a bit wider

### aqueduct

They should run on ar hes abocve the ground

### city

No churches. contains modern buildings.
