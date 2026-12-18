# What a Roman town looked like (MSCAI-11)

Barcelona and Florence both began as small Roman colonies with a walled grid. The medieval city later grew far beyond the Roman wall, and its own medieval walls came centuries later. The generator follows that order: the Roman town first, then the city over the whole map, with a wall only round the Roman part (`generator/make_city.py`). Split (Diocletian's Palace) is read here only for history; its figures are not used to choose any setting.

## Firmly established

- **Barcino (Barcelona).** Founded late in the 1st century BC [4]. Walled area about 10–12.5 ha [2]. The main streets were the decumanus maximus (Carrer del Bisbe, Ciutat, Regomir) and the cardo maximus (Llibreteria, Call) [2]. The forum stood on Mons Taber, about 10 m above the plain, by the crossing of the two; the Temple of Augustus stood on a 3 m podium, and its four surviving columns are about 9 m high [1, 2]. The first wall was more than 8 m high and under 2 m thick, with no known towers [2, 3]. In the late 3rd or early 4th century a second skin was built in front of it, with concrete fill between: about 3.5–4 m thick in all, 8.5–10 m high, 1,220–1,350 m round, in the plan of a rectangle with cut corners [2, 3]. It had 76 to 78 towers (the count varies by source) [1, 2, 9]: mostly square, about 6 m wide and 7 m deep, projecting outwards, 9–14 m apart, about twice the wall height, up to 18 m [2, 3]. The towers at the gates and main corners were round. There were four gates; the two known (Plaça Nova, Regomir) had three openings, flanked by two semicircular or round towers [1, 2].
- **Florentia (Florence).** Founded 30–15 BC [5]. About 20 ha, roughly a square of about 450 m a side [6, 12]. The cardo (Via Roma) and decumanus (Via Strozzi, Via del Corso) crossed at the forum (now Piazza della Repubblica), 44 × 92 m [6]. Insulae about 65 × 70 m in the centre, streets about 7 m wide [6]. Brick wall about 2 m thick [6]; round towers [6]; four gates, one in the middle of each side, the north gate with two round towers [6]. Capitolium about 30 × 27 m; baths, a theatre and an amphitheatre outside the centre [6].
- **Diocletian's Palace (Split), for history only.** A fortified palace of about 215 × 180 m built AD 295–305, not a colony; four gates, each land gate with two octagonal towers, square corner towers, 16 towers in all [7]. Its wall height is not settled (sources give 20 to nearly 30 m) [10, 11].

## Estimates

- No source gives the storeys of houses in these towns. General Roman practice: a domus of one or two storeys, apartment blocks (insulae) of three or four storeys of about 3 m.
- Barcino's grid lies about 45° from north (judged from the modern streets). Its street widths (decumanus about 12.4 m, others about 8.9 m) come from one thesis seen only as an extract [8].
- No height is given for Florentia's wall or towers; the settings below take Barcino's.

## Measures and the settings that follow from them

The generator builds at 1 block = 1 m for streets and buildings, but its Roman core is a scaled-down Barcino: 96 × 80 blocks against about 400 × 300 m (`gotic.CORE`, docs/architecture.md section 3). Heights are therefore true to scale; distances along the wall are not.

| Measure | Real | Generator | Setting |
|---|---|---|---|
| Wall height | Barcino 8.5–10 m (late wall) | 10 blocks | `wall_h` 10 (Barcelona, Florence) |
| Tower height | Barcino about twice the wall, up to 18 m | 18 (Barcelona), 15 (Florence, estimate) | `tower_h` |
| Tower shape | Barcino mostly square, round at gates; Florentia round | square / D-shaped | `tower_round` false (Barcelona), true (Florence) |
| Gate towers | two each side of every known gate | two towers, 4 × 5, each side of each gate | `gate_towers` true |
| Top of the wall | wall walk behind a parapet | merlons on the outer edge only | `wall_walk` true |
| Wall thickness | 2 m (first), 3.5–4 m (late) | 2 blocks | `gotic.WALL_T` (frozen) |
| Tower size and projection | about 6 × 7 m, projecting | 4 × 4, 2 blocks out from the wall | `gotic.TOWER` (frozen) |
| Tower spacing | 9–14 m | 15 blocks | `gotic.TOWER_EVERY` (frozen) |
| Number of gates | 4 | 4 | — |
| Forum | at the crossing of cardo and decumanus | the same, 24 × 18 | profile `forum` |
| Walled area | 10–12.5 ha (Barcino), 20 ha (Florentia) | 0.9 ha (96 × 80 with the wall zone) | profile `core` |

Wall height did not change (10 is within the measured range); the towers are now 18 high, nearly twice the wall, as at Barcino. The wall may look low beside the houses because the houses are 4 to 8 floors high (the medieval and later city), and because the Roman town is drawn at about a quarter of its real size while the wall keeps its real height.

## Real scale (MSCAI-28)

The table above is the compact scale (`make_city.py --scale compact`). Since MSCAI-28 `make_city` builds everything at 1 block = 1 m from each pack's `real_scale` section, so the wall's length and the town's area are as measured, not only its heights:

| Measure | Real | Real-scale setting (Barcelona; Florence, Split) |
|---|---|---|
| Walled area and perimeter | Barcino 10–12.5 ha, 1,220–1,350 m round | core 360 × 300 inside the wall: with wall and towers about 11.6 ha, 1.37 km round (Florence 450 × 450; Split 216 × 180, the palace) |
| Wall thickness | 3.5–4 m (late wall) | `wall_t` 4 (Florence, Split 2) |
| Wall height | 8.5–10 m | `wall_h` 10 (Split 20, as before) |
| Towers | about 6 m wide, 7 m deep, projecting, 9–14 m apart, up to 18 m | `tower_w` 6, depth 7 (`tower_out` 3 beyond the wall), every 17 m, `tower_h` 18 (Florence 15); Split every 49 m (16 towers) |
| Tower count | 76–78 | 76 on a 512 map with room for the full town (`m512_01` before the 2% water rule) |
| Top of the wall | wall walk behind a parapet | continuous walk, outer parapet with merlons, inner low parapet, the walk through each tower's room; stairs in the gate towers (`wall_style` "real") |
| Forum | Florentia 44 × 92 (about 2% of the walled area) | Florence 44 × 92; Barcelona 56 × 40 and Split 34 × 23 by the same 2% (estimates) |
| Insulae | Florentia about 65 × 70 | Florence 70; Barcelona 40 (estimate: no source for Barcino); Split none (the palace's four quarters) |
| Squares | Barcelona median 519 m² (quantiles 154, 237, 519, 2,374, 6,594) | each square one rectangle, area drawn from the city's measured quantiles |
| Blocks | Barcelona median 1,732 m² | block threshold without the 2.5 × used to fit 256 maps (`block_scale` 1) |

On a 256 map the real-scale town does not fit and is shrunk to what fits (down to 20% of each side; reported in the summary's `core`). No 360 × 300 site in the GDMC worlds is 98% buildable, so the real-scale packs accept 85% (`site_buildable`) with at most 2% water inside the wall (`site_water`).

## Sources

1. MUHBA, *Barcino* (English): https://barcelona.cat/museuhistoria/sites/default/files/070513_Barcino_ENG.pdf
2. Enciclopèdia Catalana, *Ciutat i muralla de Bàrcino*: https://www.enciclopedia.cat/del-roma-al-romanic/ciutat-i-muralla-de-barcino
3. Viquipèdia, *Muralla romana de Barcelona*: https://ca.wikipedia.org/wiki/Muralla_romana_de_Barcelona
4. MUHBA, *The foundation of the Roman colony*: https://barcelona.cat/museuhistoria/en/heritages/muhba-placa-de-rei/4-foundation-roman-colony
5. Wikipedia, *Florentia (Roman city)*: https://en.wikipedia.org/wiki/Florentia_(Roman_city)
6. Wikipedia (Italian), *Florentia*: https://it.wikipedia.org/wiki/Florentia
7. Wikipedia, *Diocletian's Palace*: https://en.wikipedia.org/wiki/Diocletian%27s_Palace and https://hr.wikipedia.org/wiki/Dioklecijanova_palača
8. UAB doctoral thesis (extract only): https://ddd.uab.cat/pub/tesis/2011/hdl_10803_96884/nrs3de3.pdf
9. MUHBA, *Defending the Roman city: Barcino's walls*: https://barcelona.cat/museuhistoria/en/heritages/door-sea-and-dockside-thermal-baths/11-defending-roman-city-barcinos-walls
10. Frommer's, *Diocletian's Palace*: https://frommers.com/destinations/split/attractions/diocletians-palace
11. World Monuments Fund, *Jupiter Rising*: https://wmf.org/node/16027
12. Studentsville, *Florence town walls*: https://www.studentsville.it/ancient-walls/
