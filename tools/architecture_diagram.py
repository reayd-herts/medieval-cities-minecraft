"""Draw the high-level architecture: docs/architecture.drawio (editable in draw.io) and docs/img/architecture.png.

    python3 tools/architecture_diagram.py

One layout, two outputs: edit BOXES / EDGES here, or edit the .drawio file in draw.io and export the PNG there.
Coordinates are draw.io's (pixels, y down).
"""

from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
W, H = 1860, 860
COL = {  # fill, stroke
    "input": ("#eeeeee", "#666666"),
    "build": ("#dae8fc", "#6c8ebf"),
    "learn": ("#ffe6cc", "#d79b00"),
    "test": ("#d5e8d4", "#82b366"),
    "todo": ("#ffffff", "#999999"),
    "person": ("#ffe6cc", "#d79b00"),
}
DASHED = {"todo", "person"}       # person: dashed until real ratings exist
# lanes: (y, h, title, kind)
LANES = [(20, 120, "Inputs", "input"), (160, 170, "Build a city\n(one pass)", "build"),
         (350, 300, "Learn the house\nstyle (genetic\nalgorithm)", "learn"), (670, 170, "Test", "test")]
# boxes: id -> (x, y, w, h, kind, title, detail)
BOXES = {
    "map": (220, 45, 220, 70, "input", "Minecraft map", "height, water, trees"),
    "osm": (680, 45, 430, 70, "input", "OpenStreetMap of the real city",
            "city profile: block size, floors, street share"),
    "photos": (1150, 45, 300, 70, "input", "Photographs of the real city", "house targets, read by eye"),
    "s1": (220, 200, 200, 95, "build", "1. Read the map", "terrain layers;\nflood fill (BFS)"),
    "s2": (450, 200, 200, 95, "build", "2. Choose a site", "sample candidate sites,\nscore each one"),
    "s3": (680, 200, 200, 95, "build", "3. Roman town", "grid, wall, gates, forum"),
    "s4": (910, 200, 200, 95, "build", "4. Medieval city", "streets: Dijkstra / A*;\nblocks cut into plots"),
    "s5": (1140, 200, 200, 95, "build", "5. Aqueduct", "weighted A* over\nposition and height"),
    "s6": (1370, 200, 200, 95, "build", "6. Build", "houses, squares, church,\nbridges, street furniture"),
    "out": (1610, 200, 220, 95, "build", "Output", "Minecraft world (Amulet);\n3D viewer; renders (Chunky)"),
    "pop": (220, 400, 220, 110, "learn", "Population",
            "12 house genomes\n(13 genes: floors, storey,\nbays, balconies, shops ...)"),
    "var": (490, 400, 250, 110, "learn", "Variation",
            "crossover + mutation (used)\nlanguage-model operator\n(written, not yet run)"),
    "bld": (790, 400, 200, 110, "learn", "Build", "each genome as a house\non 6 training plots"),
    "panel": (1040, 385, 280, 140, "learn", "Judging panel (fitness)",
              "proportion, window rhythm,\nbalconies and shops, light\n(each 0-10 against the targets)\n"
              "x gates: door, walk, earth"),
    "sel": (1370, 400, 200, 110, "learn", "Selection", "keep the best (elites);\nbest genome after\n20 generations"),
    "person": (1610, 400, 220, 110, "person", "Person rates houses",
               "blind rating page (0-10);\nfits the quality judges'\nweights; round 2 of the search"),
    "t1": (220, 700, 330, 110, "test", "Unseen maps", "69 plots on 23 maps not used\nin training; evolved vs starting\n"
           "settings (Wilcoxon test)"),
    "t2": (590, 700, 300, 110, "test", "Held-out city: Split", "method frozen first, then the\nsame pipeline run once"),
    "t3": (930, 700, 300, 110, "test", "Cross-city check", "each city's houses against\neach city's targets:\n"
           "own style should win"),
    "todo": (1270, 700, 560, 110, "todo", "Planned, not built yet",
             "vision judge: likeness of renders to the photographs\ncity-level loop (whole cities judged)"),
}
# edges: (source, target, [points from source to target], label)
EDGES = [
    ("map", "s1", [(330, 115), (330, 200)], ""),
    ("osm", "s3", [(780, 115), (780, 200)], ""),
    ("osm", "s4", [(1010, 115), (1010, 200)], ""),
    ("photos", "panel", [(1355, 115), (1355, 160), (1355, 340), (1250, 340), (1250, 385)], "targets@-1"),
    ("s1", "s2", [(420, 247), (450, 247)], ""),
    ("s2", "s3", [(650, 247), (680, 247)], ""),
    ("s3", "s4", [(880, 247), (910, 247)], ""),
    ("s4", "s5", [(1110, 247), (1140, 247)], ""),
    ("s5", "s6", [(1340, 247), (1370, 247)], ""),
    ("s6", "out", [(1570, 247), (1610, 247)], ""),
    ("pop", "var", [(440, 455), (490, 455)], ""),
    ("var", "bld", [(740, 455), (790, 455)], ""),
    ("bld", "panel", [(990, 455), (1040, 455)], ""),
    ("panel", "sel", [(1320, 455), (1370, 455)], "scores"),
    ("sel", "pop", [(1470, 510), (1470, 600), (330, 600), (330, 510)], "next generation"),
    ("sel", "s6", [(1520, 400), (1520, 295)], "best house style"),
    ("sel", "person", [(1570, 455), (1610, 455)], ""),
    ("person", "panel", [(1720, 510), (1720, 625), (1180, 625), (1180, 525)], "weights@1"),
]


def box_text(title, detail):
    return f"<b>{escape(title)}</b><br>" + escape(detail).replace("\n", "<br>")


def drawio():
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for i, (y, h, title, kind) in enumerate(LANES):
        f, s = COL[kind]
        cells.append(f'<mxCell id="lane{i}" value="{escape(title).replace(chr(10), "&lt;br&gt;")}" '
                     f'style="rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor={f};opacity=35;strokeColor={s};'
                     f'align=left;verticalAlign=middle;spacingLeft=12;fontStyle=1;fontSize=14;" vertex="1" parent="1">'
                     f'<mxGeometry x="20" y="{y}" width="{W - 40}" height="{h}" as="geometry"/></mxCell>')
    for k, (x, y, w, h, kind, title, detail) in BOXES.items():
        f, s = COL[kind]
        dash = "dashed=1;" if kind in DASHED else ""
        cells.append(f'<mxCell id="{k}" value="{escape(box_text(title, detail), {chr(34): "&quot;"})}" '
                     f'style="rounded=1;whiteSpace=wrap;html=1;fillColor={f};strokeColor={s};fontSize=12;{dash}" '
                     f'vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
                     f'</mxCell>')
    for i, (a, b, pts, label) in enumerate(EDGES):
        (ax, ay, aw, ah), (bx, by, bw, bh) = BOXES[a][:4], BOXES[b][:4]
        (px, py), (qx, qy) = pts[0], pts[-1]
        style = (f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor=#444444;"
                 f"exitX={(px - ax) / aw:.3f};exitY={(py - ay) / ah:.3f};exitDx=0;exitDy=0;"
                 f"entryX={(qx - bx) / bw:.3f};entryY={(qy - by) / bh:.3f};entryDx=0;entryDy=0;fontSize=11;")
        mid = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts[1:-1])
        cells.append(f'<mxCell id="e{i}" value="{escape(label.partition("@")[0])}" style="{style}" edge="1" '
                     f'parent="1" source="{a}" '
                     f'target="{b}"><mxGeometry relative="1" as="geometry"><Array as="points">{mid}</Array>'
                     f'</mxGeometry></mxCell>')
    return ('<mxfile host="tools/architecture_diagram.py"><diagram name="Architecture" id="arch">'
            f'<mxGraphModel dx="{W}" dy="{H}" grid="1" gridSize="10" page="1" pageWidth="{W}" pageHeight="{H}">'
            f'<root>{"".join(cells)}</root></mxGraphModel></diagram></mxfile>\n')


def png(path):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=150)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    for y, h, title, kind in LANES:
        f, s = COL[kind]
        ax.add_patch(FancyBboxPatch((20, y), W - 40, h, boxstyle="round,pad=0,rounding_size=8", fc=f, ec=s,
                                    alpha=0.35, lw=1))
        ax.text(34, y + h / 2, title, va="center", ha="left", fontsize=10.5, weight="bold", color="#333333")
    for x, y, w, h, kind, title, detail in BOXES.values():
        f, s = COL[kind]
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=10", fc=f, ec=s, lw=1.4,
                                    ls="--" if kind in DASHED else "-"))
        n = detail.count("\n") + 1
        ax.text(x + w / 2, y + h / 2 - 8 * n, title, ha="center", va="center", fontsize=9.5, weight="bold")
        ax.text(x + w / 2, y + h / 2 + 9, detail, ha="center", va="center", fontsize=8.2, color="#222222",
                linespacing=1.25)
    for _a, _b, pts, label in EDGES:
        xs, ys = zip(*pts)
        ax.plot(xs[:-1] + (xs[-1],), ys, color="#444444", lw=1.3, solid_joinstyle="round")
        ax.annotate("", xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle="-|>", color="#444444", lw=1.3,
                                                                    mutation_scale=14, shrinkA=0, shrinkB=0))
        label, _, seg = label.partition("@")       # "text@-1": put the label on the last segment
        if label:
            k = int(seg) % (len(pts) - 1) + 1 if seg else len(pts) // 2
            (x0, y0), (x1, y1) = pts[k - 1], pts[k]
            ax.text((x0 + x1) / 2 + 6, (y0 + y1) / 2 - 6, label, fontsize=8, style="italic", color="#444444",
                    ha="left", va="bottom", bbox=dict(fc="white", ec="none", pad=1, alpha=0.8))
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    (ROOT / "docs" / "architecture.drawio").write_text(drawio())
    png(ROOT / "docs" / "img" / "architecture.png")
    print("docs/architecture.drawio, docs/img/architecture.png")
