"""Pictures of a block model drawn with the blocks' shapes (MSCAI-29): slabs, stairs, panes, bars, trapdoors and
walls as the viewer draws them (export_viewer.shape), coloured by the texture averages (export_viewer.colour).

    from block_picture import elevation, oblique
    elevation(blocks, front=(0, -1)).save("front.png")   # front view, one pixel per sixteenth of a block
    oblique(blocks).save("view.png")                     # view from above at an angle, for screenshots

blocks: {(x, y, z): (name, data)}. The elevation shades each surface by how far it lies behind the nearest
surface of the picture, so recesses, sills and cornices show; the oblique view shades the three visible faces.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

from export_viewer import OPAQUE, SIDES, colour, group, shape  # noqa: E402

SKY = (196, 216, 232)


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


def elevation(blocks, front=(0, -1), px=1, keep=None):
    """Front view from the side `front` points to (the viewer stands there looking back). One pixel per sixteenth
    times px. keep(x, y, z): optional filter."""
    dx, dz = front
    items = [b for b in boxes_of(blocks) if keep is None or keep(*b[:3])]
    if not items:
        return Image.new("RGB", (16, 16), SKY)
    # across axis u (left to right as seen, as human.front_png), in sixteenths; rows from the top
    lo = [min((x * 16 + bx) * dz - (z * 16 + bz) * dx for bx in (b[0], b[3]) for bz in (b[2], b[5]))
          for x, _, z, _, _, bs in items for b in bs]
    hi = [max((x * 16 + bx) * dz - (z * 16 + bz) * dx for bx in (b[0], b[3]) for bz in (b[2], b[5]))
          for x, _, z, _, _, bs in items for b in bs]
    ys = [y for _, y, *_ in items]
    u0, y1 = min(lo), max(ys)
    Wd, H = max(hi) - u0, (y1 - min(ys) + 1) * 16
    zb = np.full((H, Wd), -1e9)
    img = np.zeros((H, Wd, 3))
    for x, y, z, name, data, boxes in items:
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


def oblique(blocks, scale=6, yaw=(1, 1), keep=None):
    """View from above at an angle (dimetric): x to the right and down, z to the left and down, y up; painter's order
    (far to near). scale: pixels per block along an axis. yaw (sx, sz) = (+-1, +-1) picks the corner looked from."""
    sx, sz = yaw
    items = [b for b in boxes_of(blocks) if keep is None or keep(*b[:3])]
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
    for x, y, z, name, data, boxes in order:
        c, op = colour(name, data)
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
