"""
Vehicle bodies for build_vehicles.py: curved panels, inset glass, moulded lamps and modelled wheels at three levels of
detail (lod 0 close, 1 street, 2 far) from one parametric description per vehicle. Pure Python, no Blender calls.

Local space: metres, x right, y up, the vehicle faces -Z. Everything is built for x >= 0 and mirrored.

The lower body is one surface S(u, y). u walks round the plan outline from the middle of the nose to the middle of the
tail: 0..1 front face, 1..2 front corner, 2..3 side, 3..4 rear corner, 4..5 rear face. Lamps, grilles, plates and trim are
patches of that same surface pushed out a few millimetres, so they always follow the bodywork.
"""
import math
import numpy as np


def interp(curve, v):
    """Smooth (monotone cubic) curve through (v, value) pairs."""
    xs, ys = [c[0] for c in curve], [c[1] for c in curve]
    if v <= xs[0]:
        return ys[0]
    if v >= xs[-1]:
        return ys[-1]
    i = next(k for k in range(len(xs) - 1) if v <= xs[k + 1])
    d = [(ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k]) for k in range(len(xs) - 1)]

    def slope(k):
        if k == 0 or k == len(xs) - 1:
            return d[0] if k == 0 else d[-1]
        return 0.0 if d[k - 1] * d[k] <= 0 else 2 * d[k - 1] * d[k] / (d[k - 1] + d[k])
    h = xs[i + 1] - xs[i]
    t = (v - xs[i]) / h
    return ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h * slope(i)
            + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h * slope(i + 1))


def lerp(a, b, t):
    return a + (b - a) * t


def unit(v):
    return v / max(np.linalg.norm(v), 1e-12)


class Shape:
    """Lower body + cabin of one vehicle, written into a Mesh (build_vehicles.Mesh)."""

    def __init__(self, m, spec, lod):
        self.m, self.s, self.lod = m, spec, lod
        s = spec
        self.hl, self.hw = s['hl'], s['hw']
        self.rx, self.rz = s['corner']
        self.rx2, self.rz2 = s.get('corner2', s['corner'])
        self.us = self._columns()

    # ------------------------------------------------------------------ the lower body surface
    def _columns(self):
        s, lod = self.s, self.lod
        nf, nc = ((4, 6), (2, 4), (1, 2))[lod]
        z0, z1 = -self.hl + self.rz, self.hl - self.rz2
        zs = {z0, z1}
        for zc, R, ar in s['wheels']:
            k = (9, 6, 4)[lod]
            zs |= {zc - ar * math.cos(math.pi * i / k) for i in range(k + 1)}
        zs |= {z for z in s.get('side_z', ())} if lod < 2 else set()
        gap = (0.45, 0.8, 9)[lod]
        zs = sorted(z for z in zs if z0 - 1e-6 <= z <= z1 + 1e-6)
        out = [zs[0]]
        for z in zs[1:]:
            n = max(1, math.ceil((z - out[-1]) / gap))
            a = out[-1]
            if z - a < 0.012:
                continue
            out += [lerp(a, z, (i + 1) / n) for i in range(n)]
        side = [2 + (z - z0) / (z1 - z0) for z in out]
        side[0], side[-1] = 2.0, 3.0
        return ([i / nf for i in range(nf)] + [1 + i / nc for i in range(nc)] + side
                + [3 + (i + 1) / nc for i in range(nc)] + [4 + (i + 1) / nf for i in range(nf)])

    def plan(self, u):
        """(x share of the half width, z on the plan outline, front-ness, rear-ness)"""
        hw, hl = self.hw, self.hl
        if u <= 1:
            x = u * (hw - self.rx)
            return x / hw, -hl + self.s.get('bow', .05) * (x / hw) ** 2, 1.0, 0.0
        if u <= 2:
            a = (u - 1) * math.pi / 2
            e = self.s.get('square', 1.0)
            bow = self.s.get('bow', .05) * ((hw - self.rx) / hw) ** 2
            return ((hw - self.rx + self.rx * math.sin(a) ** e) / hw, -hl + bow + (self.rz - bow) * (1 - math.cos(a) ** e),
                    math.cos(a) ** 1.5, 0.0)
        if u <= 3:
            return 1.0, lerp(-hl + self.rz, hl - self.rz2, u - 2), 0.0, 0.0
        if u <= 4:
            a = (4 - u) * math.pi / 2
            e = self.s.get('square', 1.0)
            return ((hw - self.rx2 + self.rx2 * math.sin(a) ** e) / hw, hl - .03 - (self.rz2 - .03) * (1 - math.cos(a) ** e),
                    0.0, math.cos(a) ** 1.5)
        x = (5 - u) * (hw - self.rx2)
        return x / hw, hl - .03 * (x / (hw - self.rx2)) ** 2, 0.0, 1.0

    def u_side(self, z):
        return 2 + (z + self.hl - self.rz) / (2 * self.hl - self.rz - self.rz2)

    def belt(self, z):
        return interp(self.s['belt'], z)

    def bottom(self, u):
        x, z, f, r = self.plan(u)
        y = interp(self.s['sill'], z)
        if 2 <= u <= 3:
            for zc, R, ar in self.s['wheels']:
                d = abs(z - zc)
                if d < ar:
                    y = max(y, R + math.sqrt(ar * ar - d * d))
        return y

    def point(self, u, y):
        s = self.s
        xs, z, f, r = self.plan(u)
        top = self.belt(z)
        rs = s.get('shoulder', .07)
        d = max(0.0, 1 - (top - y) / rs)
        inset = rs * (1 - math.sqrt(max(0.0, 1 - min(d, 1.0) ** 2))) * s.get('shoulder_w', 1.0)
        w = self.hw * interp(s['section'], y) * interp(s.get('waist', [(-9, 1), (9, 1)]), z) - inset
        z += f * (interp(s['nose'], y) + inset * s.get('nose_round', 1.6)) - r * (interp(s['tail'], y) + inset)
        return np.array([xs * w, y, z])

    def normal(self, u, y):
        e = .004
        a = self.point(min(u + e, 5), y) - self.point(max(u - e, 0), y)
        b = self.point(u, y + e) - self.point(u, y - e)
        return unit(np.cross(b, a))

    def rows(self, u):
        top = self.belt(self.plan(u)[1])
        bot, rs = self.bottom(u), self.s.get('shoulder', .07)
        n, k = ((5, 3), (3, 2), (1, 1))[self.lod]
        ys = [lerp(bot, top - rs, i / n) for i in range(n + 1)]
        return ys + [top - rs * (1 - math.sin(math.pi / 2 * (i + 1) / k)) for i in range(k)]

    def body(self, tile, surf='paint'):
        m, s, us = self.m, self.s, self.us
        P = [[self.point(u, y) for y in self.rows(u)] for u in us]
        for sg in (1, -1):
            ids = [[m.v(p[0] * sg, p[1], p[2]) for p in col] for col in P]
            for c in range(len(us) - 1):
                uv = ('proj', tile, None, None) if 1.5 <= (us[c] + us[c + 1]) / 2 <= 3.5 else None
                for r in range(len(ids[0]) - 1):
                    q = (ids[c][r], ids[c + 1][r], ids[c + 1][r + 1], ids[c][r + 1])
                    m.face(q if sg < 0 else q[::-1], surf, None, uv)
        self._top(P, surf)
        self._arches()
        y = interp(s['sill'], 0) + .01
        a, b, w = -self.hl + self.rz * .8, self.hl - self.rz2 * .8, self.hw * .93
        m.poly([(-w, y, a), (w, y, a), (w, y, b), (-w, y, b)], 'under', (0, -1, 0))

    def top_y(self, x, z):
        edge = self.hw * .93
        return self.belt(z) + interp(self.s['crown'], z) * max(0.0, 1 - (x / edge) ** 2)

    def _top(self, P, surf):
        """bonnet and boot lid: straight across from belt to belt, left open under the cabin"""
        m = self.m
        n = (5, 3, 1)[self.lod]
        cab = self.s['cabin']
        lo, hi = cab['open']
        rows = []
        for col in P:
            e = col[-1]
            fs = [1 - (i / n) for i in range(n + 1)]
            rows.append([np.array([e[0] * f, e[1] + interp(self.s['crown'], e[2]) * (1 - f * f) * min(1, e[0] / (self.hw * .6)), e[2]])
                         for f in fs])
        for sg in (1, -1):
            ids = [[m.v(p[0] * sg, p[1], p[2]) for p in r] for r in rows]
            for c in range(len(ids) - 1):
                inside = rows[c][0][2] > lo and rows[c + 1][0][2] < hi
                for k in range(1 if inside else n):
                    q = (ids[c][k], ids[c + 1][k], ids[c + 1][k + 1], ids[c][k + 1])
                    m.face(q, surf, (0, 1, 0))

    def _arches(self):
        m, lod = self.m, self.lod
        n = (14, 8, 5)[lod]
        lip = self.s.get('lip', .016)
        for zc, R, ar in self.s['wheels']:
            sill = interp(self.s['sill'], zc)
            a0 = math.asin(max(-.95, min(.95, (sill - R) / ar)))
            for sg in (1, -1):
                rings = []
                for i in range(n + 1):
                    a = lerp(a0, math.pi - a0, i / n)
                    z, y = zc - ar * math.cos(a), R + ar * math.sin(a)
                    x = self.point(self.u_side(z), y)[0]
                    zi, yi = zc - (ar - .02) * math.cos(a), R + (ar - .02) * math.sin(a)
                    zo, yo = zc - (ar + .035) * math.cos(a), R + (ar + .035) * math.sin(a)
                    xo = self.point(self.u_side(zo), yo)[0]
                    pts = [(xo - .002, yo, zo), (x + lip, y + .008 * math.sin(a), z), (x + lip * .6, yi, zi), (x - self.s.get('well', .30), yi, zi)]
                    rings.append([m.v(p[0] * sg, p[1], p[2]) for p in (pts if lod < 2 else pts[2:])])
                for i in range(n):
                    a = lerp(a0, math.pi - a0, (i + .5) / n)
                    out = np.array([sg * 1.0, .5 * math.sin(a), -.5 * math.cos(a)])
                    inn = np.array([0, -math.sin(a), math.cos(a)])
                    k = len(rings[0]) - 1
                    for j in range(k):
                        last = j == k - 1
                        m.face((rings[i][j], rings[i + 1][j], rings[i + 1][j + 1], rings[i][j + 1]),
                               'under' if last else self.s.get('lip_surf', 'paint'), inn if j >= k - 1 or j == 1 and lod < 2 else out)
                if lod < 2:       # inner wall of the well
                    c = m.v((self.hw - self.s.get('well', .30)) * sg, R, zc)
                    for i in range(n):
                        m.face((rings[i][-1], rings[i + 1][-1], c), 'under', (sg, 0, 0))

    # ------------------------------------------------------------------ patches on the body
    def patch(self, u0, u1, lo, hi, surf, off=.006, uv=None, n=None, both=True, skirt=True, side=1):
        """Panel between u0..u1 with lower / upper edges lo, hi: numbers or [at u0, at u1]."""
        m = self.m
        lod = min(self.lod, 1) if surf == 'lamp' else self.lod      # lamps keep their curve, the glow quads sit on it
        off += .03 if lod == 2 else 0           # one flat quad must clear the curved corner behind it
        n = max(1, min(n or 99, (max(1, math.ceil((u1 - u0) * 7)), max(1, math.ceil((u1 - u0) * 4)), 1)[lod]))
        L = lo if isinstance(lo, (list, tuple)) else (lo, lo)
        H = hi if isinstance(hi, (list, tuple)) else (hi, hi)
        cols = []
        for i in range(n + 1):
            t = i / n
            u = lerp(u0, u1, t)
            ya, yb = lerp(L[0], L[-1], t), lerp(H[0], H[-1], t)
            cols.append((t, [self.point(u, y) + self.normal(u, y) * off for y in (ya, yb)],
                         [self.point(u, y) - self.normal(u, y) * .004 for y in (ya, yb)]))
        for sg in ((1, -1) if both else (side,)):
            M = lambda p: m.v(p[0] * sg, p[1], p[2])
            A = [[M(p) for p in c[1]] for c in cols]
            for i in range(n):
                t0, t1 = cols[i][0], cols[i + 1][0]
                nn = self.normal(lerp(u0, u1, (t0 + t1) / 2), (L[0] + H[0]) / 2) * [sg, 1, 1]
                spec = ('corner', uv, [(t0, 1), (t1, 1), (t1, 0), (t0, 0)]) if uv else None
                m.face((A[i][0], A[i + 1][0], A[i + 1][1], A[i][1]), surf, nn, spec)
            if not skirt or self.lod:
                continue
            B = [[M(p) for p in c[2]] for c in cols]
            for i in range(n):
                for r, up in ((0, -1), (1, 1)):
                    m.face((A[i][r], A[i + 1][r], B[i + 1][r], B[i][r]), 'pillar', (0, up, 0))
            for i in (0, n):
                d = cols[i][1][0] - cols[n - i][1][0]
                m.face((A[i][0], A[i][1], B[i][1], B[i][0]), 'pillar', d * [sg, 1, 1])

    def mid_patch(self, half, lo, hi, surf, uv=None, rear=False, off=.008):
        """Panel centred on the nose or tail, `half` metres each way (one face pair, uv across the whole panel)."""
        m = self.m
        n = (4, 2, 1)[self.lod]
        flat = self.hw - (self.rx2 if rear else self.rx)
        U = lambda x: self._u_of_x(abs(x), rear, flat)
        xs = [lerp(-half, half, i / (2 * n)) for i in range(2 * n + 1)]
        P = []
        for x in xs:
            u = U(x)
            sg = 1 if x >= 0 else -1
            P.append([[(self.point(u, y) + self.normal(u, y) * o) * [sg, 1, 1] for y in (lo, hi)] for o in (off, -.004)])
        F = (0, 0, 1 if rear else -1)
        ids = [[[m.v(*p) for p in lay] for lay in c] for c in P]
        for i in range(2 * n):
            t0, t1 = i / (2 * n), (i + 1) / (2 * n)
            if not rear:
                t0, t1 = 1 - t0, 1 - t1
            a, b = ids[i][0], ids[i + 1][0]
            m.face((a[0], b[0], b[1], a[1]), surf, F, ('corner', uv, [(t0, 1), (t1, 1), (t1, 0), (t0, 0)]) if uv else None)
            if self.lod == 0:
                for r, up in ((0, -1), (1, 1)):
                    m.face((a[r], b[r], ids[i + 1][1][r], ids[i][1][r]), 'pillar', (0, up, 0))
        if self.lod == 0:
            for i, d in ((0, -1), (2 * n, 1)):
                m.face((ids[i][0][0], ids[i][0][1], ids[i][1][1], ids[i][1][0]), 'pillar', (d, 0, 0))

    def _u_of_x(self, x, rear, flat):
        if x <= flat:
            u = x / flat
        else:
            u = 1 + math.asin(min(1, (x - flat) / (self.rx2 if rear else self.rx))) / (math.pi / 2)
        return 5 - u if rear else u

    def quad_on(self, u0, u1, lo, hi, off=.022, n=3):
        """Glow quads (left and right, n along the curve) just in front of a lamp patch."""
        out = []
        for sg in (1, -1):
            for i in range(n):
                a, b = lerp(u0, u1, i / n), lerp(u0, u1, (i + 1) / n)
                out.append([[float(c) for c in (self.point(u, y) + self.normal(u, y) * off) * [sg, 1, 1]]
                            for u, y in ((a, lo), (b, lo), (b, hi), (a, hi))])
        return out

    # ------------------------------------------------------------------ cabin
    def cabin(self, surf='paint'):
        """Columns: (x base, z base, x roof, z roof, kind of the span up to the next column)."""
        m, lod = self.m, self.lod
        C = self.s['cabin']
        raw = C['cols']
        cols = []
        for i, c in enumerate(raw):
            cols.append(c)
            if i == len(raw) - 1:
                break
            d = raw[i + 1]
            L = max(math.hypot(d[0] - c[0], d[1] - c[1]), math.hypot(d[2] - c[2], d[3] - c[3]))
            n = 1 if lod == 2 else max(1, math.ceil(L / (.36, .8)[lod]))
            for k in range(1, n):       # the two screens are bowed, not flat
                t = k / n
                p = [lerp(c[j], d[j], t) for j in range(4)]
                if c[4] == 'screen':
                    b = C.get('screen_bow', .05) * (1 - (2 * t - 1) ** 2) * .5
                    s = -1 if (c[1] + d[1]) / 2 < sum(q[1] for q in raw) / len(raw) else 1
                    p[1] += s * b
                    p[3] += s * b * .6
                cols.append((*p, c[4]))
        rows = [0, .07, .36, .66, .93, 1] if lod == 0 else [0, .07, .5, .93, 1] if lod == 1 else [0, .07, .93, 1]
        bulge = C.get('bulge', .035)
        roof = C['roof']
        side = np.array([1, .0, 0])

        def pos(c, t):
            x, z = lerp(c[0], c[2], t), lerp(c[1], c[3], t)
            y0 = self.top_y(c[0], c[1]) - .015
            y1 = roof - C.get('edge', .06) - C.get('camber', .02) * (c[2] / raw_max) ** 2 - C.get('drop', .0) * max(0, c[3] - C.get('peak', 0)) ** 2
            b = math.sin(math.pi * t) * bulge * (c[0] / raw_max)
            return np.array([x + b, lerp(y0, y1, t), z])
        raw_max = max(c[2] for c in raw)
        G = [[pos(c, t) for t in rows] for c in cols]
        nc, nr = len(cols), len(rows)

        def nrm(c, r):
            a = G[min(c + 1, nc - 1)][r] - G[max(c - 1, 0)][r]
            b = G[c][min(r + 1, nr - 1)] - G[c][max(r - 1, 0)]
            return unit(np.cross(b, a))
        kinds = [c[4] for c in cols]
        glassy = lambda k: k in ('screen', 'glass')
        deep = C.get('inset', .014)
        for sg in (1, -1):
            V = [[m.v(p[0] * sg, p[1], p[2]) for p in col] for col in G]
            In = {}

            def inner(c, r):
                if (c, r) not in In:
                    p = G[c][r] - nrm(c, r) * deep
                    In[(c, r)] = m.v(max(p[0], 0) * sg if G[c][r][0] > 1e-6 else 0, p[1], p[2])
                return In[(c, r)]
            for c in range(nc - 1):
                k = kinds[c]
                for r in range(nr - 1):
                    out = nrm(c, r) * [sg, 1, 1]
                    window = glassy(k) and 0 < r < nr - 2
                    if window:
                        c0 = c
                        while c0 > 0 and kinds[c0 - 1] == k:
                            c0 -= 1
                        c1 = c
                        while c1 < nc - 1 and kinds[c1] == k:
                            c1 += 1
                        t0, t1 = (c - c0) / (c1 - c0), (c + 1 - c0) / (c1 - c0)
                        v0, v1 = 1 - (r - 1) / (nr - 3), 1 - r / (nr - 3)
                        tile = 'glass_ws' if k == 'screen' else 'glass_side'
                        m.face((inner(c, r), inner(c + 1, r), inner(c + 1, r + 1), inner(c, r + 1)), 'glass', out,
                               ('corner', tile, [(t0, v0), (t1, v0), (t1, v1), (t0, v1)]))
                        if lod < 2:
                            if r == 1:
                                m.face((V[c][r], V[c + 1][r], inner(c + 1, r), inner(c, r)), 'pillar', (0, 1, 0))
                            if r == nr - 3:
                                m.face((V[c][r + 1], V[c + 1][r + 1], inner(c + 1, r + 1), inner(c, r + 1)), 'pillar', (0, -1, 0))
                            for edge, cc in ((c == c0, c), (c + 1 == c1, c + 1)):
                                if edge and G[cc][r][0] > 1e-6:
                                    d = (G[c + 1][r] - G[c][r]) * (1 if cc == c else -1) * [sg, 1, 1]
                                    m.face((V[cc][r], V[cc][r + 1], inner(cc, r + 1), inner(cc, r)), 'pillar', d)
                    else:
                        kind = ('pillar' if k == 'dark' and 0 < r < nr - 2 or glassy(k) and r == 0 else
                                C.get('mask', surf) if k == 'screen' else surf)
                        m.face((V[c][r], V[c + 1][r], V[c + 1][r + 1], V[c][r + 1]), kind, out)
            self._roof(G, V, sg, surf, C, roof, side)

    def _roof(self, G, V, sg, surf, C, roof, side):
        m, lod = self.m, self.lod
        n = (4, 2, 1)[lod]
        edge, inset = C.get('edge', .06), C.get('edge_in', .10)
        rim = []
        zmid = (G[0][-1][2] + G[-1][-1][2]) / 2
        zhalf = abs(G[-1][-1][2] - G[0][-1][2]) / 2
        steps = (.35, .72, 1.0) if lod == 0 else (.6, 1.0) if lod == 1 else (1.0,)
        for col in G:
            e = col[-1]
            pts = []
            for t in steps:
                a = t * math.pi / 2
                k = 1 - inset * (1 - math.cos(a)) / max(abs(e[0]), .3)
                kz = 1 - inset * (1 - math.cos(a)) / zhalf
                pts.append(np.array([e[0] * max(k, 0), e[1] + edge * .8 * math.sin(a), zmid + (e[2] - zmid) * kz]))
            rim.append(pts)
        ids = [[V[c][-1]] + [m.v(p[0] * sg, p[1], p[2]) for p in rim[c]] for c in range(len(G))]
        for c in range(len(G) - 1):
            for r in range(len(steps)):
                out = np.array([sg * (rim[c][0][0] + .05), .8, (rim[c][0][2] - zmid) * .3])
                m.face((ids[c][r], ids[c + 1][r], ids[c + 1][r + 1], ids[c][r + 1]), surf, out)
        crown = roof - max(p[-1][1] for p in rim)
        cross = []
        for c in range(len(G)):
            p = rim[c][-1]
            w = max(1e-6, max(q[-1][0] for q in rim))
            fz = 1 - ((p[2] - zmid) / zhalf) ** 2
            cross.append([ids[c][-1]] + [m.v(p[0] * (1 - i / n) * sg, p[1] + (crown + .012) * (1 - (1 - i / n) ** 2) * min(1, p[0] / (w * .8)) * (.3 + .7 * fz), p[2])
                                        for i in range(1, n + 1)])
        for c in range(len(G) - 1):
            for i in range(n):
                m.face((cross[c][i], cross[c + 1][i], cross[c + 1][i + 1], cross[c][i + 1]), surf, (0, 1, 0))


# ---------------------------------------------------------------------------------------------- loose parts
def blob(m, c, size, surf, seg=10, rings=5, p=2.8, hint=None):
    """Super-ellipsoid: mirrors, handles, lamps pods."""
    f = lambda v: math.copysign(abs(v) ** (2 / p), v)
    ids = []
    for j in range(rings + 1):
        b = -math.pi / 2 + math.pi * j / rings
        ids.append([m.v(c[0] + size[0] * f(math.cos(b)) * f(math.cos(a)), c[1] + size[1] * f(math.sin(b)), c[2] + size[2] * f(math.cos(b)) * f(math.sin(a)))
                    for a in (2 * math.pi * i / seg for i in range(seg))])
    for j in range(rings):
        for i in range(seg):
            k = (i + 1) % seg
            b, a = -math.pi / 2 + math.pi * (j + .5) / rings, 2 * math.pi * (i + .5) / seg
            m.face((ids[j][i], ids[j][k], ids[j + 1][k], ids[j + 1][i]), surf, (math.cos(b) * math.cos(a), math.sin(b), math.cos(b) * math.sin(a)))


def bar(m, a, b, r, surf, seg=6):
    """Round bar from a to b."""
    a, b = np.array(a, float), np.array(b, float)
    t = unit(b - a)
    e = unit(np.cross(t, [0, 1, 0] if abs(t[1]) < .9 else [1, 0, 0]))
    f = np.cross(t, e)
    ring = lambda p: [m.v(*(p + r * (e * math.cos(2 * math.pi * i / seg) + f * math.sin(2 * math.pi * i / seg)))) for i in range(seg)]
    A, B = ring(a), ring(b)
    for i in range(seg):
        k = (i + 1) % seg
        h = 2 * math.pi * (i + .5) / seg
        m.face((A[i], A[k], B[k], B[i]), surf, e * math.cos(h) + f * math.sin(h))
    m.face(A, surf, -t)
    m.face(B, surf, t)


def rbox(m, c, half, r, surf, uv=None):
    """Box with chamfered edges; `uv` names a tile for the -z and +z faces."""
    c, half = np.array(c, float), np.array(half, float)
    r = min(r, *(half * .9))
    corner = {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                s = np.array([sx, sy, sz])
                corner[(sx, sy, sz)] = [m.v(*(c + s * (half - r + r * np.eye(3)[k]))) for k in range(3)]
    for k in range(3):
        a, b = [i for i in range(3) if i != k]
        for s in (-1, 1):
            q = []
            for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                key = [0, 0, 0]
                key[k], key[a], key[b] = s, sa, sb
                q.append(corner[tuple(key)][k])
            spec = ('corner', uv, [(0, 1), (1, 1), (1, 0), (0, 0)] if s > 0 else [(1, 1), (0, 1), (0, 0), (1, 0)]) if uv and k == 2 else None
            m.face(q, surf, np.eye(3)[k] * s, spec)
        for sa in (-1, 1):
            for sb in (-1, 1):
                ends = []
                for s in (-1, 1):
                    key = [0, 0, 0]
                    key[k], key[a], key[b] = s, sa, sb
                    ends.append(corner[tuple(key)])
                m.face((ends[0][a], ends[0][b], ends[1][b], ends[1][a]), surf, np.eye(3)[a] * sa + np.eye(3)[b] * sb)
    for key, ids in corner.items():
        m.face(ids, surf, np.array(key))


def wheel(m, xo, zc, R, width, side, lod, rim=.66, style='alloy'):
    """Tyre with a rounded shoulder and a modelled rim; xo = x of the outer sidewall, side = +1 / -1."""
    seg = (24, 14, 8)[lod]
    ang = [2 * math.pi * i / seg for i in range(seg)]
    ring = lambda r, d: [m.v(side * (xo - d), R + r * math.cos(a), zc + r * math.sin(a)) for a in ang]

    def band(A, B, surf, dr, dd, uv=None):
        for i in range(seg):
            k = (i + 1) % seg
            a = ang[i] + math.pi / seg
            spec = ('corner', uv, [(0, 0), (1, 0), (1, 1), (0, 1)]) if uv else None
            m.face((A[i], A[k], B[k], B[i]), surf, (side * dr, dd * math.cos(a), dd * math.sin(a)), spec)
    r0 = R * rim
    if lod == 2:
        a, b, c = ring(r0 * .2, .03), ring(R * .97, 0), ring(R, width)
        t = ('proj', 'wheel_' + style, 'side', (zc - R, zc + R, 0.0, 2 * R))
        m.face(a, 'tyre', (side, 0, 0), t)
        for i in range(seg):
            k = (i + 1) % seg
            m.face((a[i], a[k], b[k], b[i]), 'tyre', (side, 0, 0), t)
        band(b, c, 'tyre', 0, 1)
        return
    prof = [(r0, .018), (r0 + (R - r0) * .45, .0), (R * .955, .012), (R * .99, .034), (R, .055), (R, width - .02)]
    if lod == 1:
        prof = [prof[0], prof[1], prof[3], prof[5]]
    rings = [ring(*p) for p in prof]
    for (ra, da), (rb, db), A, B in zip(prof[:-1], prof[1:], rings[:-1], rings[1:]):
        band(A, B, 'tyre', rb - ra, max(db - da, 0) if rb > ra else 1, 'tread' if rb == ra else None)
    # rim: rolled lip, barrel going in, dark dish with the brake disc
    dish = .085 if style == 'alloy' else .055
    lip, mid, back = ring(r0, .018), ring(r0 * .93, .012), ring(r0 * .88, dish + .03)
    metal = 'rim' if style == 'alloy' else 'steel'
    band(mid, lip, metal, 1, .2)
    for i in range(seg):
        k, a = (i + 1) % seg, ang[i] + math.pi / seg
        m.face((mid[i], mid[k], back[k], back[i]), metal, (0, -math.cos(a), -math.sin(a)))
    m.face(back, 'brake', (side, 0, 0))
    X = lambda d, r, a: (side * (xo - d), R + r * math.cos(a), zc + r * math.sin(a))
    if style == 'alloy':
        for s in range(5):
            for tw in (-.17, .17):          # five twin spokes
                a = 2 * math.pi * s / 5 + .3
                pr = [(r0 * .16, a + tw * .9, .075, .026), (r0 * .90, a + tw * 1.35, .022, .021)]
                f = [[X(d, r, h + e * w / r) for e in (-1, 1)] for r, h, d, w in pr]
                g = [[X(d + .035, r, h + e * w * 1.25 / r) for e in (-1, 1)] for r, h, d, w in pr]
                m.poly([f[0][0], f[0][1], f[1][1], f[1][0]], metal, (side, 0, 0))
                if lod == 0:
                    for e, sgn in ((0, -1), (1, 1)):
                        h = pr[1][1]
                        m.poly([f[0][e], f[1][e], g[1][e], g[0][e]], metal, (side * .3, -math.sin(h) * sgn, math.cos(h) * sgn))
        hub = ring(r0 * .20, .03)
        m.face(hub, metal, (side, 0, 0))
        band(hub, ring(r0 * .24, .06), metal, 0, 1)
    else:
        face = ring(r0 * .80, .05)
        band(ring(r0 * .30, .022), face, metal, 1, .3)
        for i in range(seg):                # ventilation slots
            k = (i + 1) % seg
            if i % 3 == 0:
                continue
            m.face((face[i], face[k], back[k], back[i]), metal, (side, 0, 0))
        hub = ring(r0 * .30, .022)
        m.face(hub, metal, (side, 0, 0))
        band(ring(r0 * .13, -.012), ring(r0 * .15, .022), 'brake', 0, 1)
        m.face(ring(r0 * .13, -.012), 'brake', (side, 0, 0))
