"""Pictures of a block model drawn with the blocks' shapes (MSCAI-29): slabs, stairs, panes, bars, trapdoors and
walls as the viewer draws them (export_viewer.shape), coloured by the texture averages (export_viewer.colour).

    from block_picture import elevation, oblique
    elevation(blocks, front=(0, -1)).save("front.png")   # front view, one pixel per sixteenth of a block
    oblique(blocks).save("view.png")                     # view from above at an angle, for screenshots

blocks: {(x, y, z): (name, data)}. The elevation shades each surface by how far it lies behind the nearest
surface of the picture, so recesses, sills and cornices show; the oblique view shades the three visible faces.

textures=True (MSCAI-30) draws each face with its 16 x 16 Minecraft texture from the local atlas
(tools/texture_atlas.py; flat colours when there is none): the elevation at one pixel per texture pixel, the
oblique view at `scale` pixels per block (16 = the texture's own size). The textured pictures copy Mojang's
textures, so they are written only under the git-ignored tools/viewer/textures/:

    python3 tools/block_picture.py cards round3_houses   # -> tools/viewer/textures/cards/<set>/<id>.png
"""

import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

from export_viewer import OPAQUE, SIDES, colour, group, shape  # noqa: E402

SKY = (196, 216, 232)
ATLAS = Path(__file__).resolve().parent / "viewer" / "textures"


@lru_cache(maxsize=None)
def atlas(folder=ATLAS):
    """(tiles (n, 16, 16, 4) float, {"name:data": [top, side, bottom, upper]}, {colour: [...]}) or None."""
    if not (folder / "atlas.json").exists():
        return None
    A = json.loads((folder / "atlas.json").read_text())
    im = np.asarray(Image.open(folder / "atlas.png").convert("RGBA"), dtype=float)
    T, cols = A["tile"], A["cols"]
    tiles = np.stack([im[k // cols * T:(k // cols + 1) * T, k % cols * T:(k % cols + 1) * T]
                      for k in range(len(A["tiles"]))])
    return tiles, A["blocks"], A["by_colour"]


def tiles_of(name, data, upper=False):
    """(top, side, bottom) tile numbers of a block in atlas()[0], or None (no atlas, or no texture: flat colour)."""
    A = atlas()
    t = A and (A[1].get(f"{name}:{data}") or A[1].get(f"{name}:0") or A[2].get(colour(name, data)[0]))
    if not t:
        return None
    return t[0], t[3] if upper else t[1], t[2]


def is_upper(blocks, x, y, z, name):
    """A door's upper half: the block below is the same door."""
    return name.endswith("_door") and blocks.get((x, y - 1, z), ("",))[0] == name


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)


def boxes_of(blocks):
    """(x, y, z, name, data, boxes) for every block not air and not hidden on all six sides by opaque blocks."""
    out = []
    for (x, y, z), (name, data) in blocks.items():
        if name == "air":
            continue
        if all(blocks.get((x + a, y + b, z + c), ("air",))[0] in OPAQUE
               for a, b, c in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))):
            continue
        mask = 0
        if group(name):
            for i, (dx, dz) in enumerate(SIDES):
                nb = blocks.get((x + dx, y, z + dz))
                if nb and (group(nb[0]) == group(name) or nb[0] in OPAQUE):
                    mask |= 1 << i
        out.append((x, y, z, name, data, shape(name, data, blocks.get((x, y - 1, z)), mask)))
    return out


def items_of(blocks, keep):
    """boxes_of(blocks) filtered by keep(x, y, z), each with its textures when there are any (else None).
    blocks may be such a list already (export_items)."""
    if isinstance(blocks, list):
        return [b for b in blocks if keep is None or keep(*b[:3])]
    out = []
    for x, y, z, name, data, bs in boxes_of(blocks):
        if keep is None or keep(x, y, z):
            out.append((x, y, z, name, data, bs, tiles_of(name, data, is_upper(blocks, x, y, z, name))))
    return out


def export_items(path):
    """items_of() for a viewer export (tools/export_viewer.py, e.g. a rating item): its shapes as exported, the
    block's name and textures found by its colour through the atlas (needs the atlas)."""
    from export_viewer import load
    _, by_colour = atlas()[1:]
    names = json.loads((ATLAS / "atlas.json").read_text())["names"]
    meta, a = load(path)
    pal = meta["palette"]
    shapes = meta.get("shapes") or [[[0, 0, 0, 16, 16, 16]]]
    xyz = list(zip(a["x"].tolist(), a["y"].tolist(), a["z"].tolist()))
    col = dict(zip(xyz, (pal[c][0] for c in a["c"].tolist())))
    out = []
    for (x, y, z), c in zip(xyz, a["c"].tolist()):
        hexc, _, sh = (pal[c] + [0])[:3]
        name, _, data = names.get(hexc, "stone:0").partition(":")
        t = by_colour.get(hexc)
        if t:
            up = t[3] != t[1] and col.get((x, y - 1, z)) == hexc
            t = (t[0], t[3] if up else t[1], t[2])
        out.append((x, y, z, name, int(data), shapes[sh], t))
    return out, meta


def cards(set_name, root=ATLAS.parent / "rate", out=ATLAS / "cards"):
    """Textured card pictures of a rating set, from its exports: houses (items with "front") as the front
    elevation, other parts as the oblique view; written under the git-ignored textures/cards/<set>/."""
    index = json.loads((root / set_name / "index.json").read_text())
    (out / set_name).mkdir(parents=True, exist_ok=True)
    for it in index["items"]:
        items, meta = export_items(root / set_name / f"{it['id']}.json")
        if "house" in it["type"]:              # house, old_house, later_house_2x (MSCAI-35)
            # as human.py's cards: the house's columns (here: those rising 3 above its base) and, above the base,
            # the row in front of them
            base = meta["centre"][1] if "centre" in meta else min(y for _, y, *_ in items)
            dx, dz = meta.get("front", (0, -1))
            own = {(x, z) for x, y, z, *_ in items if y > base + 3}
            keep = [b for b in items if (b[0], b[2]) in own or ((b[0] - dx, b[2] - dz) in own and b[1] > base)]
            im = elevation(keep, (dx, dz), textures=True)
        else:
            im = oblique(items, scale=max(2, 600 // max(1, meta["W"])), yaw=(-1, -1), textures=True)
        im.save(out / set_name / f"{it['id']}.png", optimize=True)
    return len(index["items"])


def elevation(blocks, front=(0, -1), px=1, keep=None, textures=False):
    """Front view from the side `front` points to (the viewer stands there looking back). One pixel per sixteenth
    times px. keep(x, y, z): optional filter. textures: the side textures, one pixel per texture pixel."""
    dx, dz = front
    items = [b if textures else (*b[:6], None) for b in items_of(blocks, keep)]
    if not items:
        return Image.new("RGB", (16, 16), SKY)
    # across axis u (left to right as seen, as human.front_png), in sixteenths; rows from the top
    lo = [min((x * 16 + bx) * dz - (z * 16 + bz) * dx for bx in (b[0], b[3]) for bz in (b[2], b[5]))
          for x, _, z, _, _, bs, _ in items for b in bs]
    hi = [max((x * 16 + bx) * dz - (z * 16 + bz) * dx for bx in (b[0], b[3]) for bz in (b[2], b[5]))
          for x, _, z, _, _, bs, _ in items for b in bs]
    ys = [y for _, y, *_ in items]
    u0, y1 = min(lo), max(ys)
    Wd, H = max(hi) - u0, (y1 - min(ys) + 1) * 16
    zb = np.full((H, Wd), -1e9)
    img = np.zeros((H, Wd, 3))
    for x, y, z, name, data, boxes, tx in items:
        c, op = colour(name, data)
        col = rgb(c)
        for x0, y0, z0, x1, y1b, z1 in boxes:
            # box corners in sixteenths, world coordinates
            ax = [x * 16 + x0, x * 16 + x1]
            az = [z * 16 + z0, z * 16 + z1]
            us_ = [a * dz - b * dx for a in ax for b in az]
            ts = [a * dx + b * dz for a in ax for b in az]
            ua, ub = min(us_) - u0, max(us_) - u0
            r0, r1 = (y1 + 1) * 16 - (y * 16 + y1b), (y1 + 1) * 16 - (y * 16 + y0)
            if ub <= ua or r1 <= r0:
                continue
            t = max(ts)
            sl = (slice(r0, r1), slice(ua, ub))
            win = t > zb[sl]
            if tx is not None:                      # texture pixels: rows and columns are world sixteenths
                tex = atlas()[0][tx[1]][np.ix_(np.arange(r0, r1) % 16, (np.arange(ua, ub) + u0) % 16)]
                a = tex[..., 3:] / 255
                if op < 1:
                    paint = tex[..., :3] * a + np.array(SKY) * (1 - a) * 0.4
                else:
                    win = win & (a[..., 0] >= 0.5)
                    paint = tex[..., :3]
                zb[sl] = np.where(win, t, zb[sl])
                img[sl] = np.where(win[..., None], paint, img[sl])
                continue
            zb[sl] = np.where(win, t, zb[sl])
            if op < 1:
                img[sl] = np.where(win[..., None], col * op + img[sl] * 0 + np.array(SKY) * (1 - op) * 0.4, img[sl])
            else:
                img[sl] = np.where(win[..., None], col, img[sl])
    seen = zb > -1e9
    near = zb[seen].max() if seen.any() else 0
    shade = np.clip(1 - (near - zb) / 16 * 0.12, 0.45, 1)          # 12% darker per block behind the front
    out = np.where(seen[..., None], img * shade[..., None], np.array(SKY))
    im = Image.fromarray(out.clip(0, 255).astype(np.uint8))
    return im if px == 1 else im.resize((im.width * px, im.height * px), Image.NEAREST)


def sprite(tx, boxes, op, scale, yaw):
    """One block drawn textured in the oblique projection: (RGBA image, offset of its corner from P(block))."""
    sx, sz = yaw
    tx = [atlas()[0][i] for i in tx]
    P = lambda x, y, z: np.array([(x * sx - z * sz) * scale, (x * sx + z * sz) * scale * 0.5 - y * scale])  # noqa: E731
    corners = [P(*(v / 16 for v in (b[i], b[j], b[k]))) for b in boxes for i in (0, 3) for j in (1, 4) for k in (2, 5)]
    lo = np.floor(np.min(corners, 0)) - 1
    hi = np.ceil(np.max(corners, 0)) + 1
    w, h = (hi - lo).astype(int)
    out = np.zeros((h, w, 4))
    py, px_ = np.mgrid[0:h, 0:w] + 0.5
    pix = np.stack([px_ + lo[0], py + lo[1]], -1)
    for b in boxes:
        X0, Y0, Z0, X1, Y1, Z1 = (v / 16 for v in b)
        fx = X1 if sx > 0 else X0
        fz = Z1 if sz > 0 else Z0
        # face: origin, two edges (as functions of the two local coordinates), texture, shade, (col, row) of a point
        faces = [((X0, Y1, Z0), (X1 - X0, 0, 0), (0, 0, Z1 - Z0), 0, 1.0, lambda p: (p[0], p[2])),
                 ((fx, Y0, Z0), (0, 0, Z1 - Z0), (0, Y1 - Y0, 0), 1, 0.78, lambda p: (p[2], 1 - p[1])),
                 ((X0, Y0, fz), (X1 - X0, 0, 0), (0, Y1 - Y0, 0), 1, 0.62, lambda p: (p[0], 1 - p[1]))]
        for o, e1, e2, which, k, cr in faces:
            O0, E1, E2 = P(*o), P(*e1), P(*e2)
            M = np.array([E1, E2]).T
            if abs(np.linalg.det(M)) < 1e-9:
                continue
            st = (pix - O0) @ np.linalg.inv(M).T
            inside = (st >= -1e-6).all(-1) & (st <= 1 + 1e-6).all(-1)
            if not inside.any():
                continue
            s_, t_ = st[inside, 0:1].clip(0, 1), st[inside, 1:2].clip(0, 1)
            p = np.array(o) + s_ * np.array(e1) + t_ * np.array(e2)       # local block coordinates, 0..1
            c, r = cr(p.T)
            texel = tx[which][np.minimum((r * 16).astype(int), 15), np.minimum((c * 16).astype(int), 15)]
            a = texel[:, 3:] / 255
            if op < 1:
                col = texel[:, :3] * a + np.array(SKY) * (1 - a)
                a = np.ones_like(a)
            else:
                col = texel[:, :3]
            keep = a[:, 0] >= 0.5
            sel = np.argwhere(inside)[keep]
            out[sel[:, 0], sel[:, 1], :3] = col[keep] * k
            out[sel[:, 0], sel[:, 1], 3] = 255
    return Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA"), lo


def oblique(blocks, scale=6, yaw=(1, 1), keep=None, textures=False):
    """View from above at an angle (dimetric): x to the right and down, z to the left and down, y up; painter's order
    (far to near). scale: pixels per block along an axis. yaw (sx, sz) = (+-1, +-1) picks the corner looked from.
    textures: faces drawn with their textures (one sprite per kind of block, pasted)."""
    sx, sz = yaw
    items = [b if textures else (*b[:6], None) for b in items_of(blocks, keep)]
    if not items:
        return Image.new("RGB", (64, 64), SKY)

    def P(x, y, z):                         # x, y, z in blocks (floats)
        a, b = x * sx, z * sz
        return ((a - b) * scale, (a + b) * scale * 0.5 - y * scale)
    pts = [P(x, y, z) for x, y, z, *_ in items] + [P(x + 1, y + 1, z + 1) for x, y, z, *_ in items]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    ox, oy = -min(xs) + scale * 2, -min(ys) + scale * 2
    im = Image.new("RGB", (int(max(xs) + ox + scale * 2), int(max(ys) + oy + scale * 2)), SKY)
    dr = ImageDraw.Draw(im)
    order = sorted(items, key=lambda b: (b[0] * sx + b[2] * sz, b[1]))
    sprites = {}
    for x, y, z, name, data, boxes, tx in order:
        c, op = colour(name, data)
        if tx is not None:
            key = (tx, repr(boxes), op)
            if key not in sprites:
                sprites[key] = sprite(tx, boxes, op, scale, yaw)
            spr, lo = sprites[key]
            at = P(x, y, z)
            im.paste(spr, (int(round(at[0] + ox + lo[0])), int(round(at[1] + oy + lo[1]))), spr)
            continue
        col = rgb(c)
        if op < 1:
            col = col * op + np.array(SKY) * (1 - op)
        for b in boxes:
            X0, Y0, Z0, X1, Y1, Z1 = (v / 16 for v in b)
            X0, X1 = x + X0, x + X1
            Y0, Y1 = y + Y0, y + Y1
            Z0, Z1 = z + Z0, z + Z1
            fx = X1 if sx > 0 else X0                 # the x face toward the viewer
            fz = Z1 if sz > 0 else Z0
            faces = [([(X0, Y1, Z0), (X1, Y1, Z0), (X1, Y1, Z1), (X0, Y1, Z1)], 1.0),
                     ([(fx, Y0, Z0), (fx, Y1, Z0), (fx, Y1, Z1), (fx, Y0, Z1)], 0.78),
                     ([(X0, Y0, fz), (X1, Y0, fz), (X1, Y1, fz), (X0, Y1, fz)], 0.62)]
            for poly, k in faces:
                q = [(P(*v)[0] + ox, P(*v)[1] + oy) for v in poly]
                dr.polygon(q, fill=tuple(int(v) for v in (col * k).clip(0, 255)))
    return im


if __name__ == "__main__":
    if sys.argv[1:2] != ["cards"] or atlas() is None:
        sys.exit(__doc__ + "\n(cards needs the atlas: python3 tools/texture_atlas.py)")
    for name in sys.argv[2:]:
        print(name, cards(name), "pictures ->", ATLAS / "cards" / name)
