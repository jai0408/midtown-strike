"""The mountains around Cedar Lodge: eroded height field, ring mesh, relief map and the trees on the lower slopes.

Used by build_lodge.py (build_backdrop). `relief()` returns the top-down map that src/world/mountain.js shades with:
R, G = normal x, z; B = 0.5 + relief against the surroundings (gullies dark, ribs bright).
"""
import numpy as np

HALF = 900.0          # the maps cover +-HALF metres
N = 2048
RINGS = [0, 8, 18, 30, 44, 60, 78, 98, 120, 143, 167, 192, 218, 245, 273, 302, 332, 363, 395, 428, 462, 497, 533, 570, 610, 655]
SPOKES = 480
GULLIES = ((1 / 120.0, 13.0), (1 / 61.0, 7.5), (1 / 31.0, 4.0), (1 / 15.5, 2.0), (1 / 8.0, 0.9))   # per metre, height
TREELINE = 92.0


def _hash2(ix, iy):
    a = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263) & 0xFFFFFFFF
    a = ((a ^ (a >> 13)) * 1274126177) & 0xFFFFFFFF
    a ^= a >> 16
    return (a & 0xFFFF).astype(np.float32) / 65535 - 0.5, (a >> 16 & 0xFFFF).astype(np.float32) / 65535 - 0.5


def _stripes(px, pz, dx, dz):
    """Cellular cosine stripes across (dx, dz): value and derivative (the 'gully noise' behind erosion filters)."""
    ix, iz = np.floor(px), np.floor(pz)
    fx, fz = (px - ix).astype(np.float32), (pz - iz).astype(np.float32)
    val, gx, gz, wt = (np.zeros_like(fx) for _ in range(4))
    for j in range(-1, 3):
        for i in range(-1, 3):
            hx, hz = _hash2(ix - i, iz - j)
            qx, qz = fx + i - 0.5 - hx * 0.8, fz + j - 0.5 - hz * 0.8
            w = np.exp(-2.0 * (qx * qx + qz * qz))
            m = 2 * np.pi * (qx * dx + qz * dz)
            s = np.sin(m) * w
            val += np.cos(m) * w
            gx -= s * dx * 2 * np.pi
            gz -= s * dz * 2 * np.pi
            wt += w
    return val / wt, gx / wt, gz / wt


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _blur(a, r):
    for ax in (0, 1):
        for _ in range(2):
            pad = [(r + 1, r) if k == ax else (0, 0) for k in (0, 1)]
            c = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax, dtype=np.float64)
            hi, lo = np.take(c, range(2 * r + 1, c.shape[ax]), ax), np.take(c, range(0, c.shape[ax] - 2 * r - 1), ax)
            a = ((hi - lo) / (2 * r + 1)).astype(np.float32)
    return a


def _perlin(x, y, seed):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    u, v = fx ** 3 * (fx * (fx * 6 - 15) + 10), fy ** 3 * (fy * (fy * 6 - 15) + 10)

    def corner(i, j):
        a = _hash2(ix + i + seed * 131, iy + j - seed * 57)[0] * 2 * np.pi
        return np.cos(a) * (fx - i) + np.sin(a) * (fy - j)
    return (corner(0, 0) * (1 - u) + corner(1, 0) * u) * (1 - v) + (corner(0, 1) * (1 - u) + corner(1, 1) * u) * v


def _fractal(x, y, octs, seed, ridged=False):
    """Gradient noise octaves, each turned by 37 degrees so no lattice direction shows. fbm is about -0.5..0.5, ridged 0..1."""
    tot, amp, norm, w = 0.0, 1.0, 0.0, 1.0
    for o in range(octs):
        n = _perlin(x, y, seed + o)
        if ridged:
            n = (1 - np.minimum(np.abs(n) * 2.0, 1)) ** 2 * w
            w = np.clip(n * 1.6, 0.2, 1.0)
        tot, norm, amp = tot + amp * n, norm + amp, amp * 0.5
        x, y = (0.8 * x - 0.6 * y) * 2.03 + 11.3, (0.6 * x + 0.8 * y) * 2.03 - 7.1
    return tot / norm


def _base(x, z, rim):
    """Foothills rising into a ring of peaks, before erosion."""
    d = np.maximum(edge(x, z), 0)
    k = 160 / np.maximum(np.maximum(np.abs(x), np.abs(z)), 160)
    # the map's own ground runs out over the first 60 m
    ground = rim(x * k, z * k) * (1 - _smooth(0, 60, d))
    wx, wz = x + 60 * _fractal(x / 260, z / 260, 2, 41), z + 60 * _fractal(x / 260, z / 260, 2, 47)
    foothill = 40 * _smooth(0, 220, d) * (0.75 + 1.1 * _fractal(x / 170, z / 170, 3, 3))
    massif = 0.95 + 1.0 * _fractal(x / 520 + 2.7, z / 520, 2, 13)
    peaks = 0.22 + 0.95 * _fractal(wx / 330, wz / 330, 4, 23, ridged=True)
    rise = _smooth(30, 450, d) * (1 - 0.12 * _smooth(540, 655, d))
    return ground + foothill + 235 * rise * massif * peaks


def edge(x, z):
    """Distance outside the +-160 m square, measured along the ray from the centre (as the rings are laid out)."""
    r = np.hypot(x, z)
    return r * (1 - 160.0 / np.maximum(np.maximum(np.abs(x), np.abs(z)), 1e-6))


class Mountains:
    def __init__(self, rim):
        """rim(x, z) -> terrain height on the edge of the map."""
        half = N // 2
        g = (np.arange(half) + 0.5) / half * 2 * HALF - HALF
        X, Z = np.meshgrid(g, g)
        H = np.concatenate([_base(X[k:k + 128], Z[k:k + 128], rim) for k in range(0, half, 128)]).astype(np.float32)
        H = np.repeat(np.repeat(H, 2, 0), 2, 1)
        H = _blur(H, 2)
        self.cell = 2 * HALF / N
        g = (np.arange(N) + 0.5) * self.cell - HALF
        self.guide = _blur(H, 8)      # gullies follow the broad slope, not every bump
        self.H = np.concatenate([self._erode(H, g, k, min(k + 256, N)) for k in range(0, N, 256)])

    def _erode(self, H, g, k0, k1):
        a, b = max(k0 - 1, 0), min(k1 + 1, N)
        gz, gx = np.gradient(self.guide[a:b], self.cell)
        gz, gx = gz[k0 - a:k0 - a + k1 - k0], gx[k0 - a:k0 - a + k1 - k0]
        X, Z = np.meshgrid(g, g[k0:k1])
        h = H[k0:k1].copy()
        reach = _smooth(12, 150, edge(X, Z)).astype(np.float32)
        steep = _smooth(0.08, 0.55, np.hypot(gx, gz)).astype(np.float32)
        ex, ez = np.zeros_like(h), np.zeros_like(h)
        for f, amp in GULLIES:
            sx, sz = gx + 0.75 * ex, gz + 0.75 * ez
            l = np.maximum(np.hypot(sx, sz), 1e-4)
            v, vx, vz = _stripes(X * f, Z * f, sz / l, -sx / l)     # stripes run down the slope
            k = amp * reach * steep
            v = 1 - 2 * np.sqrt(np.clip(0.5 - 0.5 * v, 0, 1) + 0.004)    # sharp ribs, rounded gullies
            h += k * v
            ex += k * f * vx
            ez += k * f * vz
        return h

    def at(self, x, z):
        u, v = (np.asarray(x) + HALF) / self.cell - 0.5, (np.asarray(z) + HALF) / self.cell - 0.5
        i, j = np.clip(np.floor(u).astype(int), 0, N - 2), np.clip(np.floor(v).astype(int), 0, N - 2)
        a, b = np.clip(u - i, 0, 1), np.clip(v - j, 0, 1)
        H = self.H
        return (H[j, i] * (1 - a) + H[j, i + 1] * a) * (1 - b) + (H[j + 1, i] * (1 - a) + H[j + 1, i + 1] * a) * b

    def mesh(self, rim):
        """(vertices, triangles); rim(x, z) gives the exact terrain height on the inner ring."""
        th = np.linspace(0, 2 * np.pi, SPOKES, endpoint=False)
        ct, st = np.cos(th), np.sin(th)
        R = 160.0 / np.maximum(np.abs(ct), np.abs(st))
        rows = []
        for d in RINGS:
            x, z = (R + d) * ct, (R + d) * st
            rows.append(np.stack([x, rim(x, z) if d == 0 else self.at(x, z), z], -1))
        n, tri = SPOKES, []
        for j in range(len(RINGS) - 1):
            i = np.arange(n)
            a, b, c, d = j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i
            odd = ((i + j) & 1).astype(bool)
            tri += [np.stack(t, 1)[m] for t, m in (((a, d, c), odd), ((a, c, b), odd), ((a, d, b), ~odd), ((b, d, c), ~odd))]
        self.rows = np.array(rows)
        return np.concatenate(rows), np.concatenate(tri)

    def relief(self):
        gz, gx = np.gradient(self.H, self.cell)
        l = np.sqrt(gx * gx + gz * gz + 1)
        fine, wide = self.H - _blur(self.H, 5), self.H - _blur(self.H, 26)
        cav = np.clip(0.5 + fine / 9.0 + wide / 60.0, 0, 1)
        return np.stack([-gx / l * 0.5 + 0.5, -gz / l * 0.5 + 0.5, cav], -1)

    def on_mesh(self, x, z):
        """Points of the drawn mesh next to (x, z); it is coarser than the height field, so trees must use it."""
        s = np.arctan2(z, x) / (2 * np.pi) * SPOKES % SPOKES
        d = edge(x, z)
        j = np.clip(np.searchsorted(RINGS, d) - 1, 0, len(RINGS) - 2)
        i, r = np.floor(s).astype(int), np.asarray(RINGS)
        u, v = (s - i)[:, None], ((d - r[j]) / (r[j + 1] - r[j]))[:, None]
        i0, i1, P = i % SPOKES, (i + 1) % SPOKES, self.rows
        return (P[j, i0] * (1 - u) + P[j, i1] * u) * (1 - v) + (P[j + 1, i0] * (1 - u) + P[j + 1, i1] * u) * v

    def trees(self, count, seed=5):
        """[[x, y, z, scale]] (after mesh()) on the slopes below the tree line, thinned on cliffs and in stands."""
        rs = np.random.RandomState(seed)
        gz, gx = np.gradient(self.H, self.cell)
        up = 1 / np.sqrt(gx * gx + gz * gz + 1)
        out = []
        while len(out) < count:
            x, z = rs.uniform(-470, 470, (2, 20000))
            d = edge(x, z)
            j, i = ((z + HALF) / self.cell).astype(int), ((x + HALF) / self.cell).astype(int)
            h = self.H[j, i]
            stand = 0.5 + 0.5 * np.sin(x * 0.031 + 1.3 * np.sin(z * 0.017)) * np.sin(z * 0.027 + 1.1 * np.sin(x * 0.021))
            p = _smooth(0.62, 0.84, up[j, i]) * (1 - _smooth(TREELINE - 30, TREELINE + 12, h)) * (0.35 + 0.65 * stand) * (1 - _smooth(230, 330, d))
            keep = (d > 3) & (h > 1.0) & (rs.rand(20000) < p)
            for p3, s in zip(self.on_mesh(x[keep], z[keep]), rs.uniform(0.75, 1.35, keep.sum())):
                out.append([round(float(p3[0]), 1), round(float(p3[1]) - 0.6, 1), round(float(p3[2]), 1), round(float(s), 2)])
        return out[:count]
