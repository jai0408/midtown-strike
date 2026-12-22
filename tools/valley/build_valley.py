#!/usr/bin/env python3
"""
The square mile around Cedar Lodge: height field, relief, ground zones, trails and trees -> src/maps/valley_asset.js

  python3 tools/valley/build_valley.py            (about a minute; needs numpy and Pillow)

Works in the yard's own frame (origin at the lodge, metres): the yard, its lake and its match stay where they are.
The design (docs/big_map/PLAN.md) is drawn in layout coordinates, turned by 180 degrees: see to_yard().
"""
import base64
import heapq
import io
import json
import os
import re
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'blender'))
from lodge_mountains import GULLIES, _blur, _fractal, _smooth, _stripes  # noqa: E402

CELL, N = 2.0, 1281                      # height grid: 2560 m square
CX, CZ = -250.0, 232.0                   # centre of the playable square, yard frame
PLAY = 804.5                             # half of the playable square: 1609 m
X0, Z0 = CX - CELL * (N - 1) / 2, CZ - CELL * (N - 1) / 2
DROP = 6.0                               # layout heights count from 6 m below the yard
WATER = -1.2
LAKE = (10.0, -153.0, 150.0, 105.0)      # centre and half axes
TREES_PLAY, TREES_RIM = 20000, 7000

PLACES = {   # layout x, z, height
    'CEDAR LODGE': (-250, 232, 6), 'BOATHOUSE COVE': (-440, 375, 7), 'OLD SAWMILL': (-560, 130, 30),
    'HOLLOW CREEK': (480, 250, 42), 'PINECREST': (-500, -230, 80), 'CEDAR FALLS': (150, -170, 72),
    'RANGER STATION': (-170, -170, 88), 'FIRE LOOKOUT': (580, -200, 135), 'ALPINE TARN': (170, -480, 165),
    'EAGLE CRAG': (290, -630, 226),
}
RIVER = [(170, -480, 164), (120, -370, 128), (95, -250, 100), (80, -200, 92), (70, -180, 64), (45, -90, 46), (15, -15, 36),
         (5, 25, 24), (-110, 125, 14), (-190, 190, 7.2), (-205, 268, 5.2), (-230, 330, 4.6), (-420, 480, 5.4), (-560, 600, 5.3), (-800, 760, 5.2), (-1500, 1230, 5)]
SHAPE = [(-780, -780, 150), (-300, -780, 150), (780, -780, 170), (780, -400, 150), (790, 100, 95), (780, 780, 70), (300, 780, 55),
         (0, 560, 26), (200, 500, 34), (-780, 300, 55), (-780, -300, 115), (-300, -500, 130), (500, -620, 185), (420, -430, 170),
         (-780, 720, 12), (330, 20, 58), (-330, 0, 45), (90, 620, 38), (290, -560, 197), (240, -640, 205), (345, -650, 195), (-600, 520, 22)]
TRAILS = [('CEDAR LODGE', 'BOATHOUSE COVE'), ('CEDAR LODGE', 'OLD SAWMILL'), ('CEDAR LODGE', 'HOLLOW CREEK'), ('CEDAR LODGE', 'RANGER STATION'),
          ('OLD SAWMILL', 'PINECREST'), ('RANGER STATION', 'PINECREST'), ('RANGER STATION', 'CEDAR FALLS'), ('CEDAR FALLS', 'ALPINE TARN'),
          ('CEDAR FALLS', 'HOLLOW CREEK'), ('HOLLOW CREEK', 'FIRE LOOKOUT'), ('FIRE LOOKOUT', 'EAGLE CRAG'), ('ALPINE TARN', 'EAGLE CRAG')]
TRAIL_SLOPE = 0.40


def to_yard(x, z):
    return CX - np.asarray(x, float), CZ - np.asarray(z, float)


def yard_data():
    s = open(os.path.join(ROOT, 'src', 'maps', 'lodge_asset.js')).read()
    h = json.loads(re.search(r'"?height"?\s*:\s*(\{[^}]*\})', s).group(1))
    sun = json.loads(re.search(r'"?sun"?\s*:\s*(\{[^}]*\})', s).group(1))['dir']
    return np.frombuffer(base64.b64decode(h['data']), np.float32).reshape(h['n'], h['n']), h, sun


def massing(X, Z):
    """Thin-plate surface through the places, the river and the shaping points."""
    pts = np.array(list(PLACES.values()) + RIVER[:-1] + SHAPE, float)
    pts[:, 0], pts[:, 1] = to_yard(pts[:, 0], pts[:, 1])
    pts[:, 2] -= DROP
    tps = lambda r: np.where(r > 0, r * r * np.log(np.maximum(r, 1e-9)), 0)
    S, n = 800.0, len(pts)
    A = np.zeros((n + 3, n + 3))
    A[:n, :n] = tps(np.hypot(pts[:, None, 0] - pts[None, :, 0], pts[:, None, 1] - pts[None, :, 1]) / S) + np.eye(n) * 1e-3
    A[:n, n], A[:n, n + 1:] = 1, pts[:, :2] / S
    A[n:, :n] = A[:n, n:].T
    w = np.linalg.solve(A, np.r_[pts[:, 2], 0, 0, 0])
    x, z = np.clip(X, CX - PLAY, CX + PLAY), np.clip(Z, CZ - PLAY, CZ + PLAY)
    h = w[n] + w[n + 1] * x / S + w[n + 2] * z / S
    for i in range(n):
        h += w[i] * tps(np.hypot(x - pts[i, 0], z - pts[i, 1]) / S)
    return h


def along(X, Z, line):
    """Distance to a polyline [(x, z, value)] and the value at the nearest point."""
    best, val = np.full(X.shape, 1e9), np.zeros(X.shape)
    for (x0, z0, a), (x1, z1, b) in zip(line, line[1:]):
        lo = lambda c, o: max(int((c - 130 - o) / CELL), 0)
        j0, j1, i0, i1 = lo(min(z0, z1), Z0), int((max(z0, z1) + 130 - Z0) / CELL) + 1, lo(min(x0, x1), X0), int((max(x0, x1) + 130 - X0) / CELL) + 1
        s = np.s_[j0:max(j1, 0), i0:max(i1, 0)]
        dx, dz = x1 - x0, z1 - z0
        t = np.clip(((X[s] - x0) * dx + (Z[s] - z0) * dz) / max(dx * dx + dz * dz, 1e-9), 0, 1)
        d = np.hypot(X[s] - x0 - t * dx, Z[s] - z0 - t * dz)
        m = d < best[s]
        best[s] = np.where(m, d, best[s])
        val[s] = np.where(m, a + t * (b - a), val[s])
    return best, val


def route(h, a, b, limit, water, step=2, uphill=2.0):
    """Quickest walk on every `step`-th grid point; returns [(x, z)] or None."""
    H, W = h[::step, ::step], water[::step, ::step]
    c = CELL * step
    n = H.shape[0]
    ix = lambda p: (int(round((p[1] - Z0) / c)), int(round((p[0] - X0) / c)))
    lo = int(round((CX - PLAY + 6 - X0) / c))
    hi = n - 1 - lo
    A, B = ix(a), ix(b)
    T, came, q = np.full(H.shape, 1e9), {}, [(0, 0, A)]
    T[A] = 0
    while q:
        _, t, p = heapq.heappop(q)
        if p == B:
            out = [p]
            while out[-1] != A:
                out.append(came[out[-1]])
            return [(X0 + i * c, Z0 + j * c) for j, i in out[::-1]], t
        if t > T[p]:
            continue
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                k = (p[0] + dj, p[1] + di)
                if not (dj or di) or not (lo <= k[0] <= hi and lo <= k[1] <= hi) or W[k]:
                    continue
                r = c * (1.41421 if dj and di else 1)
                g = (H[k] - H[p]) / r
                if abs(g) > limit:
                    continue
                m = t + r * (1 + uphill * abs(g)) / 4.7
                if m < T[k]:
                    T[k], came[k] = m, p
                    heapq.heappush(q, (m + c * np.hypot(k[0] - B[0], k[1] - B[1]) / 4.7, m, k))
    return None, None


def smooth_line(p, rounds):
    p = np.asarray(p, float)
    for _ in range(rounds):
        p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
    return p


def erode(H, G, reach):
    """Gullies running down the broad slope of G (as in lodge_mountains.py), scaled by `reach`."""
    gz, gx = np.gradient(G, CELL)
    steep = _smooth(0.10, 0.6, np.hypot(gx, gz))
    ax = np.arange(N) * CELL
    X, Z = np.meshgrid(ax + X0, ax + Z0)
    ex, ez, h = np.zeros_like(H), np.zeros_like(H), H.copy()
    for f, amp in GULLIES[:4]:
        sx, sz = gx + 0.75 * ex, gz + 0.75 * ez
        l = np.maximum(np.hypot(sx, sz), 1e-4)
        v, vx, vz = _stripes(X * f, Z * f, sz / l, -sx / l)
        k = amp * reach * steep
        h += k * (1 - 2 * np.sqrt(np.clip(0.5 - 0.5 * v, 0, 1) + 0.004))
        ex += k * f * vx
        ez += k * f * vz
    return h


def terraces(h, X, Z):
    """The same ground with steep rock bands: treads flattened, risers steepened."""
    s = 24.0
    y = h + 9 * _fractal(X / 130, Z / 130, 3, 71)
    t = y / s
    f = t - np.floor(t)
    return h + (np.floor(t) + _smooth(0.40, 0.62, f) - t) * s


def sky(h, sun, step=2):
    """Share of the sun disc and of the open sky each point sees."""
    H = h[::step, ::step].astype(np.float32)
    c, n = CELL * step, H.shape[0]
    I = np.arange(n)

    def horizon(dx, dz, dist):
        top = np.full(H.shape, -1.0, np.float32)
        d = c
        while d < dist:
            i, j = np.clip(np.round(I + dx * d / c).astype(int), 0, n - 1), np.clip(np.round(I + dz * d / c).astype(int), 0, n - 1)
            np.maximum(top, (H[j][:, i] - H) / d, out=top)
            d = max(d * 1.13, d + c)
        return top
    l = np.hypot(sun[0], sun[2])
    lit = 1 - _smooth(-0.05, 0.05, horizon(sun[0] / l, sun[2] / l, 700) - sun[1] / l)
    ao = np.zeros(H.shape)
    for k in range(8):
        a = k * np.pi / 4 + 0.2
        ao += 1 / (1 + np.maximum(horizon(np.cos(a), np.sin(a), 160), 0) ** 2) / 8
    return lit, ao


def picture(a, size, q):
    im = Image.fromarray(np.uint8(np.clip(np.round(a * 255), 0, 255))).resize((size, size), Image.BILINEAR)
    b = io.BytesIO()
    im.save(b, 'WEBP', quality=q, method=6)
    return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()


def packed(h):
    """Heights in 2 cm steps as column differences in the R (high) and G (low) byte of a PNG."""
    base = float(np.floor(h.min()))
    v = np.uint16(np.round((h - base) / 0.02))
    d = v.copy()
    d[:, 1:] = v[:, 1:] - v[:, :-1]
    d[1:, 0] = v[1:, 0] - v[:-1, 0]
    d = d + np.uint16(0x0080)            # keeps the high byte steady for small steps
    b = io.BytesIO()
    Image.fromarray(np.stack([d >> 8, d & 255, d * 0], -1).astype(np.uint8)).save(b, 'PNG', optimize=True)
    return dict(n=N, x0=X0, z0=Z0, cell=CELL, base=base, step=0.02, png='data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()), v * 0.02 + base


def main():
    ax = np.arange(N) * CELL
    X, Z = np.meshgrid(ax + X0, ax + Z0)
    yard, yh, sun = yard_data()
    places = {k: (*map(float, to_yard(x, z)), y - DROP) for k, (x, z, y) in PLACES.items()}
    river = [(*map(float, to_yard(x, z)), y - DROP) for x, z, y in RIVER]

    h = massing(X, Z)
    out = np.maximum(np.maximum(np.abs(X - CX), np.abs(Z - CZ)) - PLAY, 0)
    rd, rh = along(X, Z, river)
    lake = np.hypot((X - LAKE[0]) / LAKE[2], (Z - LAKE[1]) / LAKE[3])

    # the rim: real peaks past the edge of the map, open where the river leaves
    # where the mountains begin: a rounded, wandering line instead of the square
    ring = (((np.abs(X - CX) / PLAY) ** 7 + (np.abs(Z - CZ) / PLAY) ** 7) ** (1 / 7) - 1) * PLAY
    foot = np.maximum(ring + 25 + 190 * _fractal(X / 210 + 3, Z / 210, 3, 83), 0)
    wx, wz = X + 60 * _fractal(X / 260, Z / 260, 2, 41), Z + 60 * _fractal(X / 260, Z / 260, 2, 47)
    south = _smooth(CZ + 300, CZ - 500, Z)              # beyond the lake: the view from the yard
    rim = (110 + 170 * south + 80 * _fractal(X / 520, Z / 520, 2, 13)) * (0.25 * _smooth(0, 90, foot) + 0.75 * _smooth(20, 380, foot)) * (0.40 + 1.0 * _fractal(wx / 330, wz / 330, 4, 23, ridged=True))
    rim *= 1 - 0.75 * _smooth(330, 465, out)          # nothing stands tall where the ground ends
    h += rim * (0.12 + 0.88 * _smooth(30, 190, rd))

    # river bed, lake, building ground
    k = _smooth(4, 48, rd)
    h = np.where(rd < 48, rh - 0.6 * (1 - _smooth(2, 7, rd)) + (h - rh) * k, h)
    h = np.where(rd > 12, np.maximum(h, WATER + 0.9), h)
    pad = np.zeros_like(h)
    for x, z, y in places.values():
        d = np.hypot(X - x, Z - z)
        w = 1 - _smooth(24 if y < 200 else 11, 70 if y < 200 else 60, d)
        h += (y - h) * w
        pad = np.maximum(pad, w)
    # Eagle Crag: a cliff on the side that looks down on the lodge, easy ground behind it
    ex, ez, _ = places['EAGLE CRAG']
    away_l = np.hypot(ex, ez)
    f, s = (-ex * (X - ex) - ez * (Z - ez)) / away_l, (ez * (X - ex) - ex * (Z - ez)) / away_l      # metres towards the lodge, and sideways
    edge = f - 5 - 6 * _fractal(X / 40, Z / 40, 3, 19) + np.maximum(np.abs(s) - 60, 0) * 0.5
    h -= 55 * _smooth(0, 44, edge) * (1 - _smooth(60, 150, f)) * (1 - _smooth(70, 190, np.abs(s)))
    h += (-4.6 - h) * (1 - _smooth(0.72, 1.06, lake))
    h = np.where((lake > 1.06) & (h < WATER + 0.5), WATER + 0.5, h)

    # today's yard, untouched to +-90 m
    yi = lambda c: np.clip(np.round(c + 160).astype(int), 0, 320)
    inside = (np.abs(X) <= 160) & (np.abs(Z) <= 160)
    ye = np.maximum(np.abs(X), np.abs(Z))
    yw = np.where(inside, 1 - _smooth(90, 140, ye + np.maximum(26 * _fractal(X / 45, Z / 45, 2, 7), 0) * _smooth(90, 100, ye)), 0)
    h = np.where(yw > 0, yard[yi(Z), yi(X)] * yw + h * (1 - yw), h)
    base = h.copy()

    # trails on the plain ground; the rough detail then keeps away from them
    wet = h < WATER - 0.4
    trails, trail_d = [], np.full(h.shape, 1e9)
    for a, b in TRAILS:
        p, t = route(h, places[a], places[b], TRAIL_SLOPE, wet)
        assert p, f'no trail {a} -> {b}'
        p = smooth_line(p, 10)
        line = [(x, z, 0.0) for x, z in p[::2]] + [(*p[-1], 0.0)]
        d, _ = along(X, Z, line)
        trail_d = np.minimum(trail_d, d)
        trails.append(np.round(p[::4], 1).tolist())
        print(f'  trail {a.title()} - {b.title()}: {t / 60:.1f} min')
    away = _smooth(5, 34, trail_d) * (1 - pad) * _smooth(8, 60, rd) * (1 - yw) * _smooth(1.0, 1.25, lake)
    wild = np.maximum(away, _smooth(0, 60, out))
    alt = np.clip(h / 90, 0.35, 1.1)
    h += away * 34 * _fractal(X / 240 + 9, Z / 240, 3, 37) * _smooth(10, 70, trail_d) * _smooth(10, 90, rd) * _smooth(1.0, 1.7, lake)
    h += wild * alt * (15 * _fractal(X / 90, Z / 90, 4, 3) + 3.0 * _fractal(X / 17, Z / 17, 3, 5))
    crag = _smooth(0.02, 0.20, _fractal(X / 210 + 5, Z / 210, 3, 61) + 0.10 * alt) * _smooth(14, 50, h) * (1 - _smooth(0, 50, foot))
    h += (terraces(h, X, Z) - h) * crag * wild
    reach = np.clip(wild * (0.35 + 0.65 * _smooth(0, 200, out)) * np.clip(h / 120, 0.1, 1.0), 0, 1)
    h = erode(h, _blur(h.astype(np.float32), 5), reach)
    h = np.where((rd > 12) & (lake > 1.06) & (yw < 0.02), np.maximum(h, WATER + 0.5), h)
    keep = np.maximum(1 - _smooth(3, 12, trail_d), 0) * (1 - yw)
    h += (base - h) * keep

    height, h = packed(h)
    gz, gx = np.gradient(h, CELL)
    slope = np.hypot(gx, gz)
    l = np.sqrt(slope ** 2 + 1)
    hf = h.astype(np.float32)
    cav = np.clip(0.5 + (hf - _blur(hf, 3)) / 6.0 + (hf - _blur(hf, 14)) / 40.0, 0, 1)
    lit, ao = sky(h, sun)
    up = lambda a: np.asarray(Image.fromarray(a.astype(np.float32)).resize((N, N), Image.BILINEAR))
    lit, ao = up(lit), up(ao)

    moist = np.exp(-rd / 60) + np.exp(-np.maximum(lake - 1, 0) * 3)
    meadow = _smooth(0.02, 0.16, _fractal(X / 150, Z / 150, 3, 91) + 0.12 * pad + 0.10 * np.exp(-trail_d / 14)) * _smooth(0.55, 0.3, slope)
    path = 1 - _smooth(1.1, 2.6, trail_d + 1.2 * _fractal(X / 9, Z / 9, 2, 33))
    bed = 1 - _smooth(3, 6.5, rd)
    crown = 1 - _smooth(9, 26, np.hypot(X - ex, Z - ez) + 14 * _fractal(X / 11, Z / 11, 2, 35))      # bare top
    zones = np.stack([np.maximum(np.maximum(path, crown * 0.8), bed * 0.9), meadow, lit], -1)
    relief = np.stack([-gx / l * 0.5 + 0.5, -gz / l * 0.5 + 0.5, cav * 0.75 + 0.25 * ao], -1)

    # trees: thick on moderate slopes, open in meadows, thinning towards the tree line
    rs = np.random.RandomState(11)
    line = _smooth(205, 130, h + 40 * _fractal(X / 120, Z / 120, 2, 17))
    dens = line * _smooth(0.85, 0.5, slope) * (1 - 0.93 * meadow) * (h > WATER + 0.8) * _smooth(3.5, 6, trail_d) * _smooth(7, 11, rd) * _smooth(0.55, 0.2, pad) * (ye > 92)
    dens *= 0.55 + 0.45 * _smooth(-0.15, 0.15, _fractal(X / 55, Z / 55, 2, 29))
    trees = []
    for zone, count in ((out <= 0, TREES_PLAY), ((out > 0) & (out < 380), TREES_RIM)):
        p = (dens * zone).ravel()
        pick = rs.choice(p.size, count, replace=False, p=p / p.sum())
        j, i = pick // N, pick % N
        leafy = rs.rand(count) < np.clip(0.55 * moist[j, i] + 0.35 * _smooth(60, 15, h[j, i]), 0, 0.6)
        x, z = X0 + (i + rs.uniform(-0.5, 0.5, count)) * CELL, Z0 + (j + rs.uniform(-0.5, 0.5, count)) * CELL
        size = rs.uniform(0.8, 1.45, count) * (0.55 + 0.45 * _smooth(195, 110, h[j, i]))
        # in cm from the centre / 4, scale in hundredths, kind
        trees.append(np.stack([np.round((x - CX) * 20), np.round((z - CZ) * 20), np.round(size * 100), leafy], -1).astype(np.int16))

    limit = 0.78
    print(f'  height {h.min():.0f} .. {h.max():.0f} m; play area: {np.mean(slope[out <= 0] > limit) * 100:.1f}% too steep to walk, {np.mean(slope[out <= 0] < 0.27) * 100:.0f}% gentle')
    p, t = route(h, places['CEDAR LODGE'], places['EAGLE CRAG'], 0.7, h < WATER - 0.4)
    print(f'  lodge to the summit on the finished ground: {t / 60:.1f} min' if p else '  NO WAY UP')
    data = dict(height=height, cx=CX, cz=CZ, play=PLAY, lake=LAKE, places=[dict(name=k, x=round(x, 1), z=round(z, 1), y=y) for k, (x, z, y) in places.items()],
                trails=trails, river=[[round(c, 1) for c in r] for r in river], relief=picture(relief, 2048, 82), zones=picture(zones, 1024, 80),
                trees=[base64.b64encode(t.tobytes()).decode() for t in trees])
    dst = os.path.join(ROOT, 'src', 'maps', 'valley_asset.js')
    with open(dst, 'w') as f:
        f.write('// Generated by tools/valley/build_valley.py. Do not edit by hand.\nexport const VALLEY = ' + json.dumps(data, separators=(',', ':')) + ';\n')
    for k in ('height', 'relief', 'zones', 'trees'):
        print(f'  {k}: {len(json.dumps(data[k])) // 1024} KB')
    if len(sys.argv) > 1:            # a shaded picture for checking
        sh = np.clip(0.8 - 0.55 * (gx * sun[0] + gz * sun[2]) / l, 0.2, 1.4)[..., None] * (0.4 + 0.6 * lit[..., None])
        c = np.where(meadow[..., None] > 0.5, [150, 165, 95], [96, 116, 70.]) * 1.0
        c = np.where(slope[..., None] > limit, [125, 118, 110.], c)
        c = np.where(zones[..., :1] > 0.5, [205, 185, 140.], c) * sh
        c[h < WATER] = [60, 110, 140]
        Image.fromarray(np.uint8(np.clip(c, 0, 255))).save(sys.argv[1])


if __name__ == '__main__':
    main()
