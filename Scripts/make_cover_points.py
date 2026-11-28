"""Generate deterministic tactical cover points for Cedar Lodge from lodge_data.json.

Reads SourceAssets/lodge_data.json and SourceAssets/foliage_manifest.json, generates cover
points along vertical faces of ground-level colliders and around conifer tree trunks
(pine/spruce), filters invalid or overcrowded points, and writes:
  - SourceAssets/cover_points.json  ({"zones": [...], "points": [...]})
  - Saved/Review/cover_points.png   (top-down verification plot)

Run: ~/anaconda3/bin/python3 Scripts/make_cover_points.py
"""
import base64
import json
import math
import os
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle
import numpy as np


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LODGE_JSON = os.path.join(ROOT, "SourceAssets", "lodge_data.json")
FOLIAGE_JSON = os.path.join(ROOT, "SourceAssets", "foliage_manifest.json")
OUT_JSON = os.path.join(ROOT, "SourceAssets", "cover_points.json")
OUT_PNG = os.path.join(ROOT, "Saved", "Review", "cover_points.png")

# Generation & filtering parameters (all in game metres, Y up)
MIN_COLLIDER_THICKNESS = 0.30     # skip colliders thinner than 0.3 m
MAX_BOUNDARY_WALL_HEIGHT = 6.0    # skip huge boundary walls taller than 6 m enclosing the map
BOUNDARY_WALL_MIN_SPAN = 10.0     # span threshold distinguishing perimeter walls from utility poles
MIN_FACE_WIDTH = 0.85             # minimum horizontal face width that provides shoulder cover
FACE_SAMPLE_STEP = 2.5            # sample spacing along vertical collider faces
STANDOFF_DIST = 0.60              # soldier standoff distance off cover face / beyond trunk
COLLIDER_MARGIN = 0.40            # clearance margin from any other collider
WATER_MARGIN = 0.20               # reject ground below water.y + 0.2 m
MIN_ACCEPT_DIST = 1.20            # hard minimum separation between any two accepted points
SAME_NORMAL_DIST = 3.60           # extra thinning distance along co-facing walls (dot > 0.7)
MIN_COVER_HEIGHT = 0.80           # minimum height above ground for crouch cover
STAND_COVER_HEIGHT = 1.50         # threshold between crouch (<1.5 m) and stand (>=1.5 m)
MAX_COLLIDER_BOTTOM_OFFSET = 0.55 # ignore floating colliders (lintels, roofs, 2nd floor)
SMALL_PROP_SPAN = 1.60            # compact props get 2 tactical N/S faces instead of 4


def decode_height_field(hd):
    n = int(hd["n"])
    vals = np.frombuffer(base64.b64decode(hd["data"]), dtype="<f4").reshape(n, n)
    return vals, n, float(hd["x0"]), float(hd["z0"]), float(hd["size"])


def sample_height(vals, n, x0, z0, size, x, z):
    inv = (n - 1) / size
    fx = np.clip((x - x0) * inv, 0.0, n - 1.001)
    fz = np.clip((z - z0) * inv, 0.0, n - 1.001)
    i = np.floor(fx).astype(int)
    j = np.floor(fz).astype(int)
    u = fx - i
    v = fz - j
    a = vals[j, i] * (1.0 - u) + vals[j, i + 1] * u
    b = vals[j + 1, i] * (1.0 - u) + vals[j + 1, i + 1] * u
    return a * (1.0 - v) + b * v


def assign_zone(x, z, zones):
    """Return the most specific (smallest-area) zone containing (x, z), else nearest zone."""
    containing = []
    for idx, zn in enumerate(zones):
        if zn["x0"] <= x <= zn["x1"] and zn["z0"] <= z <= zn["z1"]:
            area = (zn["x1"] - zn["x0"]) * (zn["z1"] - zn["z0"])
            containing.append((area, idx, zn["name"]))
    if containing:
        containing.sort()
        return containing[0][2]
    best = min(
        zones,
        key=lambda zn: (0.5 * (zn["x0"] + zn["x1"]) - x) ** 2 + (0.5 * (zn["z0"] + zn["z1"]) - z) ** 2,
    )
    return best["name"]


def is_blocked_by_collider(x, y, z, col_arr, margin=COLLIDER_MARGIN, skip_idx=-1):
    """True if (x, z) lies inside any body-height collider expanded by `margin`."""
    # Soldier occupies vertical interval [y + 0.35, y + 1.75]; ignore floor/porch slabs (<=0.35 m) and roofs/lintels above.
    overlaps = (
        (col_arr[:, 4] > y + 0.35)
        & (col_arr[:, 1] < y + 1.75)
        & (col_arr[:, 0] - margin <= x)
        & (x <= col_arr[:, 3] + margin)
        & (col_arr[:, 2] - margin <= z)
        & (z <= col_arr[:, 5] + margin)
    )
    if skip_idx >= 0:
        overlaps[skip_idx] = False
    return bool(np.any(overlaps))


def is_eye_blocked(x, y, z, col_arr, margin=0.15):
    """True if standing eye level [y + 1.15, y + 1.65] at (x, z) intersects a collider."""
    overlaps = (
        (col_arr[:, 4] > y + 1.15)
        & (col_arr[:, 1] < y + 1.65)
        & (col_arr[:, 0] - margin <= x)
        & (x <= col_arr[:, 3] + margin)
        & (col_arr[:, 2] - margin <= z)
        & (z <= col_arr[:, 5] + margin)
    )
    return bool(np.any(overlaps))


def is_blocked_by_tree(x, z, tree_xyr, skip_tree_idx=-1, margin=0.35):
    if len(tree_xyr) == 0:
        return False
    dx = tree_xyr[:, 0] - x
    dz = tree_xyr[:, 1] - z
    r = tree_xyr[:, 2] + margin
    hit = (dx * dx + dz * dz) < (r * r)
    if skip_tree_idx >= 0:
        hit[skip_tree_idx] = False
    return bool(np.any(hit))


def compute_peek(kind, px, py, pz, nx, nz, height_class, col_arr):
    """Determine peek side ('left'|'right'|'both'|'over') from cover geometry.

    Soldier stands at (px, py, pz) facing the cover along forward F = (-nx, -nz).
    In right-handed Y-up game space: Right = F x Up = (nz, -nx), Left = (-nz, nx).
    """
    if height_class == "crouch":
        return "over"
    if kind == "tree":
        return "both"

    rx, rz = nz, -nx
    lx, lz = -nz, nx

    def side_clear(sx, sz):
        lat_x = px + sx * 0.95
        lat_z = pz + sz * 0.95
        if is_blocked_by_collider(lat_x, py, lat_z, col_arr, margin=0.25):
            return False
        fwd_x = lat_x - nx * 0.95
        fwd_z = lat_z - nz * 0.95
        return not is_eye_blocked(fwd_x, py, fwd_z, col_arr, margin=0.15)

    can_l = side_clear(lx, lz)
    can_r = side_clear(rx, rz)
    if can_l and can_r:
        return "both"
    if can_l:
        return "left"
    if can_r:
        return "right"

    # Along mid-wall stretches, check which direction reaches an opening first.
    for dist in (1.5, 2.2):
        cl = not is_eye_blocked(px + lx * dist - nx * 0.95, py, pz + lz * dist - nz * 0.95, col_arr, margin=0.15)
        cr = not is_eye_blocked(px + rx * dist - nx * 0.95, py, pz + rz * dist - nz * 0.95, col_arr, margin=0.15)
        if cl and not cr:
            return "left"
        if cr and not cl:
            return "right"
        if cl and cr:
            return "both"
    return "both"


def generate_cover_points(lodge, foliage_manifest):
    bounds = lodge["bounds"]
    bx0, bx1, bz0, bz1 = float(bounds["x0"]), float(bounds["x1"]), float(bounds["z0"]), float(bounds["z1"])
    water = lodge["water"]
    min_ground_y = float(water["y"]) + WATER_MARGIN
    zones = lodge.get("zones", [])

    h_vals, h_n, h_x0, h_z0, h_size = decode_height_field(lodge["height"])
    gh = lambda x, z: float(sample_height(h_vals, h_n, h_x0, h_z0, h_size, x, z))

    colliders = lodge["colliders"]
    col_arr = np.array([c[:6] for c in colliders], dtype=np.float64)

    # All trees inside (or bordering) playable bounds for trunk clearance checks
    all_trees = lodge["foliage"]["trees"]
    in_trees = [
        t for t in all_trees
        if (bx0 - 2.0) <= t["x"] <= (bx1 + 2.0) and (bz0 - 2.0) <= t["z"] <= (bz1 + 2.0)
    ]
    tree_xyr = np.array(
        [
            [t["x"], t["z"], float(foliage_manifest.get(t["model"], {}).get("trunk", 0.3)) * float(t.get("sx", 1.0))]
            for t in in_trees
        ],
        dtype=np.float64,
    ) if in_trees else np.zeros((0, 3), dtype=np.float64)

    candidates = []
    drawn_colliders = []

    # 1. Vertical faces of eligible colliders
    for idx, c in enumerate(colliders):
        x0, y0, z0, x1, y1, z1 = map(float, c[:6])
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        if x1 < bx0 or x0 > bx1 or z1 < bz0 or z0 > bz1:
            continue
        if min(dx, dz) < MIN_COLLIDER_THICKNESS:
            continue
        # Skip huge boundary walls taller than 6 m enclosing the map / lake perimeter
        if dy > MAX_BOUNDARY_WALL_HEIGHT and max(dx, dz) > BOUNDARY_WALL_MIN_SPAN:
            continue

        cx, cz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
        cg = gh(cx, cz)
        if y0 <= cg + MAX_COLLIDER_BOTTOM_OFFSET and (y1 - cg) >= MIN_COVER_HEIGHT:
            drawn_colliders.append((x0, z0, dx, dz, "stand" if (y1 - cg) >= STAND_COVER_HEIGHT else "crouch"))

        # Compact props (crates, boulders, stacks) use primary N/S faces along the main combat axis;
        # larger walls, vehicles, and structures sample all four vertical faces.
        if max(dx, dz) <= SMALL_PROP_SPAN:
            faces = [
                (0.0, -1.0, z0, x0, x1, "x"),
                (0.0, 1.0, z1, x0, x1, "x"),
            ]
        else:
            faces = [
                (-1.0, 0.0, x0, z0, z1, "z"),
                (1.0, 0.0, x1, z0, z1, "z"),
                (0.0, -1.0, z0, x0, x1, "x"),
                (0.0, 1.0, z1, x0, x1, "x"),
            ]

        for nx, nz, fixed, s0, s1, axis in faces:
            span = s1 - s0
            if span < MIN_FACE_WIDTH:
                continue
            if span <= FACE_SAMPLE_STEP:
                samples = [0.5 * (s0 + s1)]
            else:
                k = max(2, int(round(span / FACE_SAMPLE_STEP)))
                inset = min(0.55, span * 0.25)
                samples = [s0 + inset + (span - 2.0 * inset) * (i / (k - 1)) for i in range(k)]

            for t in samples:
                px = fixed + nx * STANDOFF_DIST if axis == "z" else t
                pz = t if axis == "z" else fixed + nz * STANDOFF_DIST
                if not (bx0 <= px <= bx1 and bz0 <= pz <= bz1):
                    continue
                py = gh(px, pz)
                if py < min_ground_y:
                    continue
                if y0 > py + MAX_COLLIDER_BOTTOM_OFFSET:
                    continue
                cover_h = y1 - py
                if cover_h < MIN_COVER_HEIGHT:
                    continue
                height_class = "stand" if cover_h >= STAND_COVER_HEIGHT else "crouch"
                if is_blocked_by_collider(px, py, pz, col_arr, margin=COLLIDER_MARGIN, skip_idx=idx):
                    continue
                if is_blocked_by_tree(px, pz, tree_xyr, skip_tree_idx=-1, margin=0.35):
                    continue
                candidates.append(("collider", px, py, pz, nx, nz, height_class))

    # 2. Pine / spruce tree trunks inside playable bounds (2 points N/S around each trunk, 3 on largest trunks)
    conifer_trunks = []
    for t_idx, t in enumerate(in_trees):
        model = t["model"]
        if not model.startswith(("pine", "spruce")):
            continue
        tx, tz = float(t["x"]), float(t["z"])
        if not (bx0 <= tx <= bx1 and bz0 <= tz <= bz1):
            continue
        sx = float(t.get("sx", 1.0))
        trunk_r = float(foliage_manifest.get(model, {}).get("trunk", 0.30)) * sx
        conifer_trunks.append((tx, tz, trunk_r))
        dist = trunk_r + STANDOFF_DIST
        # 2 opposite points along N/S combat lanes (or 3 on very wide trunks)
        angles = (0.0, math.pi)
        for ang in angles:
            nx = math.sin(ang)
            nz = math.cos(ang)
            px = tx + nx * dist
            pz = tz + nz * dist
            if not (bx0 <= px <= bx1 and bz0 <= pz <= bz1):
                continue
            py = gh(px, pz)
            if py < min_ground_y:
                continue
            if is_blocked_by_collider(px, py, pz, col_arr, margin=COLLIDER_MARGIN, skip_idx=-1):
                continue
            if is_blocked_by_tree(px, pz, tree_xyr, skip_tree_idx=t_idx, margin=0.35):
                continue
            candidates.append(("tree", px, py, pz, nx, nz, "stand"))

    # 3. Deterministic acceptance with >= 1.2 m general spacing and co-facing wall deduplication
    accepted = []
    min_d2 = MIN_ACCEPT_DIST * MIN_ACCEPT_DIST
    same_n_d2 = SAME_NORMAL_DIST * SAME_NORMAL_DIST
    for kind, px, py, pz, nx, nz, height_class in candidates:
        ok = True
        for prev in accepted:
            dx = px - prev["x"]
            dz = pz - prev["z"]
            d2 = dx * dx + dz * dz
            if d2 < min_d2:
                ok = False
                break
            dot = nx * prev["nx"] + nz * prev["nz"]
            if dot > 0.7 and d2 < same_n_d2:
                ok = False
                break
        if not ok:
            continue

        nlen = math.hypot(nx, nz) or 1.0
        unx, unz = nx / nlen, nz / nlen
        peek = compute_peek(kind, px, py, pz, unx, unz, height_class, col_arr)
        zone = assign_zone(px, pz, zones)
        accepted.append(
            {
                "x": round(px, 3),
                "y": round(py, 3),
                "z": round(pz, 3),
                "nx": round(unx, 4),
                "nz": round(unz, 4),
                "height_class": height_class,
                "peek": peek,
                "zone": zone,
            }
        )

    return accepted, zones, drawn_colliders, conifer_trunks


def render_plot(lodge, points, zones, drawn_colliders, conifer_trunks):
    os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)
    bounds = lodge["bounds"]
    bx0, bx1, bz0, bz1 = float(bounds["x0"]), float(bounds["x1"]), float(bounds["z0"]), float(bounds["z1"])
    pad = 6.0
    x_min, x_max = bx0 - pad, bx1 + pad
    z_min, z_max = bz0 - pad, bz1 + pad

    h_vals, h_n, h_x0, h_z0, h_size = decode_height_field(lodge["height"])
    gx = np.linspace(x_min, x_max, 260)
    gz = np.linspace(z_min, z_max, 300)
    X, Z = np.meshgrid(gx, gz)
    H = sample_height(h_vals, h_n, h_x0, h_z0, h_size, X, Z)

    fig, ax = plt.subplots(figsize=(11, 13), dpi=150)
    im = ax.imshow(
        H,
        extent=[x_min, x_max, z_max, z_min],
        origin="upper",
        cmap="terrain",
        vmin=-3.0,
        vmax=6.0,
        alpha=0.72,
    )
    cbar = fig.colorbar(im, ax=ax, fraction=0.032, pad=0.02)
    cbar.set_label("Ground height (m)")

    # Water overlay (lake area where ground < water.y)
    water = lodge["water"]
    wet = (
        (H < float(water["y"]))
        & (X >= float(water["x0"]))
        & (X <= float(water["x1"]))
        & (Z >= float(water["z0"]))
        & (Z <= float(water["z1"]))
    )
    water_rgba = np.zeros((*H.shape, 4), dtype=np.float32)
    water_rgba[wet] = [0.15, 0.45, 0.78, 0.55]
    ax.imshow(water_rgba, extent=[x_min, x_max, z_max, z_min], origin="upper")

    # Playable bounds box
    ax.add_patch(
        Rectangle(
            (bx0, bz0),
            bx1 - bx0,
            bz1 - bz0,
            fill=False,
            edgecolor="#111111",
            linewidth=1.6,
            linestyle="--",
            label="Playable bounds",
        )
    )

    # Specific zone outlines & labels (skip the 4 coarse tiling lanes for readability)
    coarse = {"NORTH SHORE", "EAST LANE", "WEST LANE", "LODGE YARD"}
    for zn in zones:
        if zn["name"] in coarse:
            continue
        ax.add_patch(
            Rectangle(
                (zn["x0"], zn["z0"]),
                zn["x1"] - zn["x0"],
                zn["z1"] - zn["z0"],
                fill=False,
                edgecolor="#333333",
                linewidth=0.7,
                linestyle=":",
                alpha=0.7,
            )
        )
        ax.text(
            0.5 * (zn["x0"] + zn["x1"]),
            zn["z0"] + 1.2,
            zn["name"],
            fontsize=6.5,
            color="#1f2937",
            ha="center",
            va="top",
            weight="bold",
            alpha=0.85,
        )

    # Colliders as rectangles
    for x0, z0, dx, dz, hcls in drawn_colliders:
        fc = "#374151" if hcls == "stand" else "#6b7280"
        ax.add_patch(
            Rectangle((x0, z0), dx, dz, facecolor=fc, edgecolor="#111827", linewidth=0.5, alpha=0.82, zorder=3)
        )

    # Conifer trunks
    for tx, tz, tr in conifer_trunks:
        ax.add_patch(Circle((tx, tz), max(tr, 0.45), facecolor="#166534", edgecolor="#052e16", linewidth=0.5, alpha=0.85, zorder=3))

    # Cover points colored by height_class with normal ticks
    stand_pts = [p for p in points if p["height_class"] == "stand"]
    crouch_pts = [p for p in points if p["height_class"] == "crouch"]

    tick_len = 1.45
    for subset, color, label in (
        (stand_pts, "#0284c7", f"Stand cover ({len(stand_pts)})"),
        (crouch_pts, "#ea580c", f"Crouch cover ({len(crouch_pts)})"),
    ):
        if not subset:
            continue
        xs = np.array([p["x"] for p in subset])
        zs = np.array([p["z"] for p in subset])
        nxs = np.array([p["nx"] for p in subset])
        nzs = np.array([p["nz"] for p in subset])
        ax.scatter(xs, zs, s=18, c=color, edgecolors="#ffffff", linewidths=0.4, zorder=5, label=label)
        for px, pz, nx, nz in zip(xs, zs, nxs, nzs):
            ax.plot([px, px + nx * tick_len], [pz, pz + nz * tick_len], color=color, linewidth=1.1, zorder=4)

    ax.set_xlim(x_min, x_max)
    ax.set_ylim(z_max, z_min)  # -Z (North Shore) at top, +Z (Parking) at bottom
    ax.set_aspect("equal")
    ax.set_xlabel("Game X (m, West -> East)")
    ax.set_ylabel("Game Z (m, North -> South)")
    ax.set_title(f"Cedar Lodge Cover Points (N = {len(points)}: {len(stand_pts)} stand, {len(crouch_pts)} crouch)")
    ax.legend(loc="lower right", framealpha=0.92, fontsize=8.5)
    ax.grid(True, linestyle=":", linewidth=0.4, alpha=0.4)
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=150)
    plt.close(fig)


def main():
    with open(LODGE_JSON, "r", encoding="utf-8") as f:
        lodge = json.load(f)
    with open(FOLIAGE_JSON, "r", encoding="utf-8") as f:
        foliage_manifest = json.load(f)

    points, zones, drawn_colliders, conifer_trunks = generate_cover_points(lodge, foliage_manifest)

    payload = {
        "zones": zones,
        "points": points,
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    render_plot(lodge, points, zones, drawn_colliders, conifer_trunks)

    cls_counts = Counter(p["height_class"] for p in points)
    peek_counts = Counter(p["peek"] for p in points)
    zone_counts = Counter(p["zone"] for p in points)

    print(f"COVER_POINTS_OK total={len(points)} zones_used={len(zones)}")
    print(f"  Output JSON: {OUT_JSON} ({os.path.getsize(OUT_JSON):,} bytes)")
    print(f"  Review PNG : {OUT_PNG} ({os.path.getsize(OUT_PNG):,} bytes)")
    print(f"  By height_class: {dict(sorted(cls_counts.items()))}")
    print(f"  By peek        : {dict(sorted(peek_counts.items()))}")
    print("  By zone:")
    for zn, cnt in zone_counts.most_common():
        print(f"    {zn:14s}: {cnt}")
    print(f"  Zone list used ({len(zones)}): {[z['name'] for z in zones]}")


if __name__ == "__main__":
    main()
