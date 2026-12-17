"""Terrain feature detection for the procedural city generator.

Scans a selection box's surface and derives the features a real settlement
would actually be built around: water bodies (classified as lake vs river),
steep/mountainous terrain, basic resource proxies (forest density, fertile
land), and a "buildable land" mask combining all of the above.

This is deliberately separate from AmuletUtilities.py (the graded exercise's
helper module) - nothing in that file is touched.
"""

from collections import deque

import numpy as np

import AmuletUtilities

# Foliage/vegetation block base_names to scan *through* when looking for
# true ground - discovered empirically for this world (a legacy pre-1.13
# format, which uses generic "leaves"/"log" rather than per-species names
# like "oak_leaves"). Without this, a tree's canopy gets counted as solid
# terrain, which is exactly the known pitfall the course material flags
# for the original Floodfill example ("tree leaves are included in the
# heightmap") - here it also corrupts slope/mountain detection, since a
# tree's leaf edge looks like a small cliff.
FOLIAGE_NAMES = {
    "leaves", "log", "log2", "plant", "double_plant", "vine", "sapling",
    "brown_mushroom", "red_mushroom", "tallgrass", "deadbush", "web",
}


# --- Surface scanning --------------------------------------------------

def scanSurface(level, dimension, box):
    """Scan the box's X/Z extent once, returning a dict of same-shape 2D
    numpy arrays describing the surface:

      ground_y     - Y of the topmost TRUE ground block: scans through
                     both water and foliage (leaves/logs/plants) to find
                     the actual terrain surface underneath.
      is_water     - bool mask, True where a water block was found above
                     the true ground in that column.
      water_top_y  - Y of the topmost water block where is_water is True
                     (undefined/0 elsewhere) - the height a bridge deck
                     should sit at when crossing this column, as opposed
                     to ground_y (the sea floor underneath).
      has_canopy   - bool mask, True where foliage (leaves/log/etc.) was
                     found above the true ground - the forest signal.
      surface_name - object array of the true ground block's base_name,
                     e.g. "grass_block", "sand", "stone".

    This generalises AmuletUtilities.getHeightMap (which only cares about
    the topmost non-air block, and would be fooled by both water and tree
    canopy) into the ground/water/foliage split real terrain analysis
    needs.
    """
    xmin, xmax = box.min_x, box.max_x
    zmin, zmax = box.min_z, box.max_z
    world_box = level.bounds(dimension).selection_boxes[0]
    scan_top = world_box.max_y - 1
    scan_bottom = world_box.min_y

    width, depth = xmax - xmin, zmax - zmin
    ground_y = np.zeros((width, depth), dtype=int)
    is_water = np.zeros((width, depth), dtype=bool)
    water_top_y = np.zeros((width, depth), dtype=int)
    has_canopy = np.zeros((width, depth), dtype=bool)
    surface_name = np.empty((width, depth), dtype=object)

    for x in range(xmin, xmax):
        for z in range(zmin, zmax):
            ground_found_y = None
            ground_found_name = None
            first_water_y = None
            saw_foliage = False
            for y in range(scan_top, scan_bottom - 1, -1):
                block = AmuletUtilities.getBlockAt(x, y, z, level, dimension)
                if AmuletUtilities.isBlockAir(block):
                    continue
                if AmuletUtilities.isWater(block):
                    if first_water_y is None:
                        first_water_y = y
                    continue
                if block.base_name in FOLIAGE_NAMES:
                    saw_foliage = True
                    continue
                # First non-air, non-water, non-foliage block: true ground.
                ground_found_y = y
                ground_found_name = block.base_name
                break
            ix, iz = x - xmin, z - zmin
            if ground_found_y is None:
                ground_found_y = box.min_y
                ground_found_name = "air"
            ground_y[ix, iz] = ground_found_y
            surface_name[ix, iz] = ground_found_name
            is_water[ix, iz] = first_water_y is not None
            water_top_y[ix, iz] = first_water_y if first_water_y is not None else ground_found_y
            has_canopy[ix, iz] = saw_foliage

    return {
        "ground_y": ground_y,
        "is_water": is_water,
        "water_top_y": water_top_y,
        "has_canopy": has_canopy,
        "surface_name": surface_name,
    }


# --- Water body detection -----------------------------------------------

def _flood_fill_components(mask):
    """Label connected True-regions of a 2D bool array (4-connectivity).
    Returns a list of lists of (x, y) index tuples, one per component.
    Plain BFS - avoids depending on scipy, which may not be installed."""
    visited = np.zeros_like(mask, dtype=bool)
    width, depth = mask.shape
    components = []
    for ix in range(width):
        for iz in range(depth):
            if not mask[ix, iz] or visited[ix, iz]:
                continue
            comp = []
            q = deque([(ix, iz)])
            visited[ix, iz] = True
            while q:
                cx, cz = q.popleft()
                comp.append((cx, cz))
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, nz = cx + dx, cz + dz
                    if 0 <= nx < width and 0 <= nz < depth and mask[nx, nz] and not visited[nx, nz]:
                        visited[nx, nz] = True
                        q.append((nx, nz))
            components.append(comp)
    return components


def detectWaterBodies(is_water, min_size=4, river_aspect_ratio=2.5):
    """Find connected water components and classify each as a "river"
    (elongated, or spans two opposite edges of the scanned box - i.e.
    flows through it) or a "lake" (compact).

    Returns a list of dicts: {type, cells, bbox, edges_touched}.
    """
    width, depth = is_water.shape
    bodies = []
    for comp in _flood_fill_components(is_water):
        if len(comp) < min_size:
            continue
        xs = [c[0] for c in comp]
        zs = [c[1] for c in comp]
        x0, x1 = min(xs), max(xs)
        z0, z1 = min(zs), max(zs)
        bbox_w, bbox_d = x1 - x0 + 1, z1 - z0 + 1

        edges_touched = set()
        if x0 == 0:
            edges_touched.add("x_min")
        if x1 == width - 1:
            edges_touched.add("x_max")
        if z0 == 0:
            edges_touched.add("z_min")
        if z1 == depth - 1:
            edges_touched.add("z_max")
        spans_through = (
            ("x_min" in edges_touched and "x_max" in edges_touched)
            or ("z_min" in edges_touched and "z_max" in edges_touched)
        )

        aspect = max(bbox_w, bbox_d) / max(1, min(bbox_w, bbox_d))
        is_river = spans_through or aspect >= river_aspect_ratio

        bodies.append({
            "type": "river" if is_river else "lake",
            "cells": comp,
            "bbox": (x0, z0, x1, z1),
            "edges_touched": edges_touched,
        })
    return bodies


# --- Slope / mountain detection ------------------------------------------

def computeSlope(ground_y):
    """Local slope magnitude at every cell: the max absolute height
    difference to any of its 4 neighbours (edge cells compare to
    themselves, i.e. 0 slope contribution from the missing side)."""
    width, depth = ground_y.shape
    slope = np.zeros_like(ground_y, dtype=float)
    padded = np.pad(ground_y, 1, mode="edge")
    center = padded[1:-1, 1:-1]
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        shifted = padded[1 + dx: 1 + dx + width, 1 + dz: 1 + dz + depth]
        slope = np.maximum(slope, np.abs(shifted - center))
    return slope


def detectMountains(ground_y, slope, steep_threshold=3, peak_percentile=90):
    """Returns (steep_mask, peak_cells). steep_mask marks unbuildable
    cliff/mountain-flank terrain (slope >= steep_threshold blocks between
    neighbours). peak_cells lists high-elevation cells (top decile of
    ground height) that are also surrounded by steep terrain - i.e. actual
    mountain peaks, not just "the tallest bit of a gentle hill"."""
    steep_mask = slope >= steep_threshold
    height_cutoff = np.percentile(ground_y, peak_percentile)
    width, depth = ground_y.shape
    peaks = []
    for ix in range(width):
        for iz in range(depth):
            if ground_y[ix, iz] < height_cutoff:
                continue
            # Check a small neighbourhood for steep terrain nearby.
            x0, x1 = max(0, ix - 2), min(width, ix + 3)
            z0, z1 = max(0, iz - 2), min(depth, iz + 3)
            if steep_mask[x0:x1, z0:z1].any():
                peaks.append((ix, iz))
    return steep_mask, peaks


# --- Resource proxies -----------------------------------------------------

# Ground surface names counted as "fertile" for farming. "coarse_dirt" is
# deliberately excluded - it doesn't support crops in real Minecraft.
FERTILE_SURFACE_NAMES = {"grass_block", "dirt", "farmland", "podzol"}


def detectForestDensity(has_canopy, window=5):
    """Forest-density proxy: fraction of columns with tree canopy
    (leaves/log spotted above true ground by scanSurface) in a window
    around each cell. Using has_canopy rather than "is the topmost block
    a leaf" means this stays correct even where undergrowth or a partial
    canopy means a leaf/log block isn't literally the highest thing in
    the column."""
    width, depth = has_canopy.shape
    density = np.zeros((width, depth), dtype=float)
    half = window // 2
    for ix in range(width):
        for iz in range(depth):
            x0, x1 = max(0, ix - half), min(width, ix + half + 1)
            z0, z1 = max(0, iz - half), min(depth, iz + half + 1)
            patch = has_canopy[x0:x1, z0:z1]
            density[ix, iz] = patch.mean()
    return density


def detectFertileLand(surface_name, is_water, max_dist_to_water=8):
    """Fertile land = grass/dirt/farmland-type surface within a short
    distance of a water body (irrigation proxy)."""
    width, depth = surface_name.shape
    is_fertile_surface = np.vectorize(lambda n: n in FERTILE_SURFACE_NAMES)(surface_name)
    if not is_water.any():
        return np.zeros((width, depth), dtype=bool)

    # Distance-to-water via multi-source BFS instead of an O(n^2) scan.
    dist = np.full((width, depth), np.inf)
    q = deque()
    water_ix, water_iz = np.where(is_water)
    for ix, iz in zip(water_ix, water_iz):
        dist[ix, iz] = 0
        q.append((ix, iz))
    while q:
        cx, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if 0 <= nx < width and 0 <= nz < depth and dist[nx, nz] > dist[cx, cz] + 1:
                dist[nx, nz] = dist[cx, cz] + 1
                q.append((nx, nz))

    return is_fertile_surface & (dist <= max_dist_to_water)


# --- Buildable mask & suitability scoring ---------------------------------

def buildableMask(is_water, steep_mask):
    return (~is_water) & (~steep_mask)


def scoreSuitability(ground_y, is_water, steep_mask, forest_density, fertile_land, water_bodies):
    """Per-cell settlement suitability score. Higher is better. Only
    meaningful on buildable cells; callers should mask by buildableMask
    themselves before picking a seed."""
    width, depth = ground_y.shape
    score = np.zeros((width, depth), dtype=float)

    # Distance to nearest water body cell (multi-source BFS, reused pattern).
    dist_to_water = np.full((width, depth), np.inf)
    if is_water.any():
        q = deque()
        wx, wz = np.where(is_water)
        for ix, iz in zip(wx, wz):
            dist_to_water[ix, iz] = 0
            q.append((ix, iz))
        while q:
            cx, cz = q.popleft()
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = cx + dx, cz + dz
                if 0 <= nx < width and 0 <= nz < depth and dist_to_water[nx, nz] > dist_to_water[cx, cz] + 1:
                    dist_to_water[nx, nz] = dist_to_water[cx, cz] + 1
                    q.append((nx, nz))

    # Sweet spot: close to water but not swamped by it (peaks around 3-6
    # blocks away), decaying smoothly further out.
    with np.errstate(invalid="ignore"):
        water_bonus = np.where(
            np.isfinite(dist_to_water),
            np.clip(1.0 - abs(dist_to_water - 4) / 20.0, 0, 1),
            0,
        )
    score += 2.0 * water_bonus
    score += 1.5 * forest_density
    score += 1.0 * fertile_land.astype(float)
    score -= 3.0 * steep_mask.astype(float)
    score -= 3.0 * is_water.astype(float)
    return score


def pickSeed(score, buildable):
    """Pick the (x, z) index of the highest-scoring buildable cell."""
    masked = np.where(buildable, score, -np.inf)
    flat_index = int(np.argmax(masked))
    return np.unravel_index(flat_index, masked.shape)


# --- City footprint growth -------------------------------------------------

def growFootprint(seed, buildable, score, target_size, min_score=-1.0):
    """Grow the city's footprint outward from `seed` via a best-first
    (priority-queue) flood fill over the buildable mask, so the shape the
    city ends up with is a direct product of the terrain - it stops at
    water/steep edges and the selection box, and prefers to grow toward
    higher-scoring land rather than expanding as a uniform blob.

    Returns a bool mask, same shape as `buildable`, True where the city
    footprint claims that cell. Stops once `target_size` cells are claimed
    or there's nothing left above `min_score` to expand into.
    """
    import heapq

    width, depth = buildable.shape
    footprint = np.zeros((width, depth), dtype=bool)
    if not buildable[seed]:
        return footprint

    counter = 0
    # Max-heap via negated score: always expand the best-scoring frontier
    # cell next, so the footprint grows preferentially across good land
    # and stalls out at bad land rather than spilling across it uniformly.
    heap = [(-score[seed], counter, seed)]
    seen = {seed}

    while heap and footprint.sum() < target_size:
        neg_score, _, (ix, iz) = heapq.heappop(heap)
        if -neg_score < min_score:
            break
        footprint[ix, iz] = True
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = ix + dx, iz + dz
            if not (0 <= nx < width and 0 <= nz < depth):
                continue
            if (nx, nz) in seen or not buildable[nx, nz]:
                continue
            seen.add((nx, nz))
            counter += 1
            heapq.heappush(heap, (-score[nx, nz], counter, (nx, nz)))

    return footprint


# --- District assignment ---------------------------------------------------

def _multi_source_distance(width, depth, source_mask):
    """BFS distance transform from every True cell in source_mask.
    Shared helper - the same pattern used inline in scoreSuitability."""
    dist = np.full((width, depth), np.inf)
    q = deque()
    sx, sz = np.where(source_mask)
    for ix, iz in zip(sx, sz):
        dist[ix, iz] = 0
        q.append((ix, iz))
    while q:
        cx, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if 0 <= nx < width and 0 <= nz < depth and dist[nx, nz] > dist[cx, cz] + 1:
                dist[nx, nz] = dist[cx, cz] + 1
                q.append((nx, nz))
    return dist


def assignDistricts(
    footprint, is_water, steep_mask, fertile_land,
    harbor_radius=3, farming_radius=10, mining_radius=8,
):
    """Tag every footprint cell with which nearby feature it "exploits".

    Note this uses tiered *distance-to-water* bands (harbor right at the
    shore, farmland just behind it) rather than racing each feature's own
    fertile-land mask against the others - fertile land here is basically
    "grass/dirt near water", which in a grassy/watery map covers so much
    ground that an independent "nearest fertile cell" comparison swamps
    every other district. Distance bands from the water's edge give a
    much more realistic result: a thin harbor fringe, a farmland ring
    just behind it, and mining wherever that's actually near the exposed
    high ground - with residential as the (correctly dominant) fallback
    for the rest of the footprint.

      "harbor"      - within harbor_radius of a water body.
      "farming"     - beyond harbor_radius but within farming_radius of
                      water, AND on fertile (grass/dirt-type) ground.
      "mining"      - within mining_radius of steep/mountainous terrain
                      (a stand-in for real ore-vein detection: ore is
                      concentrated near exposed rock/mountains in this
                      world, as confirmed by coal_ore/iron_ore turning up
                      in a spot-check of surface-level blocks there),
                      and not already claimed by harbor/farming.
      "residential" - everything else in the footprint.

    Returns an object array of district-name strings, same shape as
    footprint (cells outside the footprint are left as None).
    """
    width, depth = footprint.shape
    dist_water = _multi_source_distance(width, depth, is_water)
    dist_steep = _multi_source_distance(width, depth, steep_mask)

    district = np.empty((width, depth), dtype=object)
    fx, fz = np.where(footprint)
    for ix, iz in zip(fx, fz):
        dw = dist_water[ix, iz]
        if dw <= harbor_radius:
            district[ix, iz] = "harbor"
        elif dw <= farming_radius and fertile_land[ix, iz]:
            district[ix, iz] = "farming"
        elif dist_steep[ix, iz] <= mining_radius:
            district[ix, iz] = "mining"
        else:
            district[ix, iz] = "residential"

    return district
