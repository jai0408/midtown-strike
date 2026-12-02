"""Generates SourceAssets/textures/ground_masks.png: forest-floor and shoreline masks for the playable terrain.

Same mapping as terrain_splat.png in M_LodgeTerrain: 176 m square, PNG row 0 / column 0 = game z / x = -88 m, no flip.
  R = canopy: ground under each tree's drip line (0.8 x crown radius) turns to darker forest litter.
  G = wet shore: 1 at the lake edge, fading over 2.5 m inland, only on ground less than 0.75 m above the water.
      Seeded only inside the lake box: a dry west-forest gully also dips below water level.
  B = trunk base: tight contact darkening around each trunk.
Deterministic. Run: python3 Scripts/make_ground_masks.py   (rebuild.sh runs it before the map build)
"""
import base64
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_clouds import smoothstep, write_png_rgb  # noqa: E402

SIZE = 512
HALF_M = 88.0                       # terrain covers -88..88 m (splat UV: (wpos + 8800) / 17600)
CANOPY_RADIUS_FACTOR = 0.8          # drip line as a fraction of the crown radius
CANOPY_CORE = 0.55                 # full litter inside 55% of the drip line, fading to its edge
CANOPY_WEIGHT = {"birch": 0.55}     # airy birch crowns shade less than conifers (default 1.0)
TRUNK_RADIUS_FACTOR, TRUNK_MIN_M = 0.28, 0.9
WET_WIDTH_M = 2.5
WET_MAX_ABOVE_WATER_M = 0.75
WET_Z_MARGIN_M = 4.0                # wet band may reach this far inland of the lake box edge

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "SourceAssets")
OUT = os.path.join(SRC, "textures", "ground_masks.png")


def pixel_grid():
    c = (np.arange(SIZE) + 0.5) / SIZE * (2 * HALF_M) - HALF_M
    gx, gz = np.meshgrid(c, c)      # rows = z, columns = x
    return gx, gz


def sample_heights(hd, gx, gz):
    n = hd["n"]
    vals = np.frombuffer(base64.b64decode(hd["data"]), dtype="<f4").reshape(n, n)   # [z, x]
    inv = (n - 1) / hd["size"]
    fx = np.clip((gx - hd["x0"]) * inv, 0, n - 1.001)
    fz = np.clip((gz - hd["z0"]) * inv, 0, n - 1.001)
    i, j = fx.astype(int), fz.astype(int)
    u, v = fx - i, fz - j
    a = vals[j, i] * (1 - u) + vals[j, i + 1] * u
    b = vals[j + 1, i] * (1 - u) + vals[j + 1, i + 1] * u
    return a * (1 - v) + b * v


def tree_masks(trees, manifest, gx, gz):
    canopy = np.zeros_like(gx)
    trunk = np.zeros_like(gx)
    px = (2 * HALF_M) / SIZE
    for t in trees:
        crown = manifest[t["model"]]["r"] * t["sx"]
        rc = CANOPY_RADIUS_FACTOR * crown
        rt = max(TRUNK_MIN_M, TRUNK_RADIUS_FACTOR * crown)
        if abs(t["x"]) > HALF_M + rc or abs(t["z"]) > HALF_M + rc:
            continue
        c0 = int(max(0, (t["x"] - rc + HALF_M) / px)); c1 = int(min(SIZE, (t["x"] + rc + HALF_M) / px + 2))
        r0 = int(max(0, (t["z"] - rc + HALF_M) / px)); r1 = int(min(SIZE, (t["z"] + rc + HALF_M) / px + 2))
        if c0 >= c1 or r0 >= r1:
            continue
        d = np.hypot(gx[r0:r1, c0:c1] - t["x"], gz[r0:r1, c0:c1] - t["z"])
        weight = next((w for k, w in CANOPY_WEIGHT.items() if t["model"].startswith(k)), 1.0)
        canopy[r0:r1, c0:c1] = np.maximum(canopy[r0:r1, c0:c1], weight * smoothstep(rc, CANOPY_CORE * rc, d))
        trunk[r0:r1, c0:c1] = np.maximum(trunk[r0:r1, c0:c1], smoothstep(rt, 0.0, d))
    return canopy, trunk


def shore_mask(heights, water, gx, gz):
    seed = (heights < water["y"]) & (gz <= water["z1"]) & (gx >= water["x0"]) & (gx <= water["x1"])
    px = (2 * HALF_M) / SIZE
    k = int(np.ceil(WET_WIDTH_M / px))
    pad = np.pad(seed, k, constant_values=False)
    dist = np.full(seed.shape, np.inf)
    for dz in range(-k, k + 1):
        for dx in range(-k, k + 1):
            d = np.hypot(dx, dz) * px
            if d > WET_WIDTH_M:
                continue
            shifted = pad[k + dz:k + dz + SIZE, k + dx:k + dx + SIZE]
            dist = np.where(shifted, np.minimum(dist, d), dist)
    wet = smoothstep(WET_WIDTH_M, 0.0, dist)
    wet *= smoothstep(water["y"] + WET_MAX_ABOVE_WATER_M, water["y"] + 0.05, heights)
    wet *= (gz <= water["z1"] + WET_Z_MARGIN_M)
    return np.where(seed, 1.0, wet)


def main():
    if not os.path.isdir(os.path.dirname(OUT)):
        sys.exit(f"Missing {os.path.dirname(OUT)}: run Scripts/export_assets.py first.")
    with open(os.path.join(SRC, "lodge_data.json")) as f:
        lodge = json.load(f)
    with open(os.path.join(SRC, "foliage_manifest.json")) as f:
        manifest = json.load(f)
    gx, gz = pixel_grid()
    heights = sample_heights(lodge["height"], gx, gz)
    canopy, trunk = tree_masks(lodge["foliage"]["trees"], manifest, gx, gz)
    wet = shore_mask(heights, lodge["water"], gx, gz)
    rgb = np.stack([canopy, wet, trunk], axis=-1)
    write_png_rgb(OUT, (np.clip(rgb, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
    print(f"GROUND_MASKS_OK {OUT} canopy_mean={canopy.mean():.3f} wet_px={(wet > 0.5).sum()} trunk_mean={trunk.mean():.3f}")


if __name__ == "__main__":
    main()
