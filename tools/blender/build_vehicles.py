"""Builds the Midtown Strike street vehicles (sedan, taxi, police, suv, humvee, van, truck, bus).

NOTE: the generated asset module is post-processed by tools/recompress_assets.py (textures re-encoded as WebP,
GLB images via EXT_texture_webp). Run it after this script; do not hand-edit the output.

    /Applications/Blender.app/Contents/MacOS/Blender --background --python tools/blender/build_vehicles.py

Shapes come from vehicle_shapes.py (parametric body, cabin, wheels) and vehicle_specs.py (the eight vehicles), each at
three levels of detail. Panel gaps, lamps, plates and grime live in ONE shared 1024 atlas (albedo, normal, ORM) painted
here with a small numpy SDF painter.
  atlas albedo  : sRGB colour
  atlas normal  : tangent-space normal derived from painted height
  atlas orm     : R = body-paint mask (tinted per car at runtime), G = roughness, B = metalness
Vertex data: position, normal, uv, baked AO x grime (one byte), paint-mask id (0 fixed, 1 paint,
2 second paint). The game material is src/world/vehicle_material.js.

Environment switches (for iterating):
  KINDS=sedan,bus     build only these (the asset file is not written)
  NO_PREVIEW=1        skip the Cycles previews
  SAMPLES=32          preview samples
"""
import base64
import json
import math
import os
import struct
import sys
import time
import traceback
import zlib
from collections import defaultdict

import bmesh
import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from vehicle_specs import BUILDERS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
OUT_JS = os.path.join(ROOT, "src", "world", "vehicles_asset.js")
PREVIEW_DIR = os.path.join(HERE, "preview")
SHEET_PATH = os.path.join(ROOT, "docs", "sheet_vehicles.png")

SCALE = 2000
AO_DIST = 1.0
AO_FLOOR = 0.42
SMOOTH = math.radians(58)
ONLY = [s for s in os.environ.get("KINDS", "").split(",") if s]
NO_PREVIEW = bool(os.environ.get("NO_PREVIEW")) or ("--noprev" in sys.argv)
SAMPLES = int(os.environ.get("SAMPLES", "40"))
ATLAS = 1024
PAD = 5


def s2l(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h):
    h = h.lstrip("#")
    return tuple(s2l(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def lerp(a, b, t):
    return a + (b - a) * t


# ----------------------------------------------------------------------------------------------
# projections: vertex position -> (a, b) -> normalised (u, v), v = 0 at the TOP of the image
# ----------------------------------------------------------------------------------------------
def axes(mode, p):
    x, y, z = p
    if mode == "side":
        return z, y
    if mode in ("front", "rear"):
        return x, y
    return x, z  # top


def uvmaps(mode, bounds):
    a0, a1, b0, b1 = bounds
    if mode in ("side", "front"):
        fu = lambda a: (a1 - a) / (a1 - a0)
    else:
        fu = lambda a: (a - a0) / (a1 - a0)
    if mode == "top":
        fv = lambda b: (b - b0) / (b1 - b0)
    else:
        fv = lambda b: (b1 - b) / (b1 - b0)
    return fu, fv


# ----------------------------------------------------------------------------------------------
# tiny SDF painter
# ----------------------------------------------------------------------------------------------
TILES = {}
SWATCHES = {}


class Tile:
    def __init__(self, name, w, h, mode=None, bounds=None):
        self.name, self.w, self.h, self.mode, self.bounds = name, w, h, mode, bounds
        self.alb = np.zeros((h, w, 3))
        self.hgt = np.zeros((h, w))
        self.rgh = np.full((h, w), 0.5)
        self.met = np.zeros((h, w))
        self.msk = np.zeros((h, w))
        self.X, self.Y = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
        self.arect = None
        if bounds:
            self.fu, self.fv = uvmaps(mode, bounds)
            a0, a1, b0, b1 = bounds
            self.k = w / (a1 - a0)

    # world (axis) -> pixel
    def px(self, a):
        return self.fu(a) * self.w

    def py(self, b):
        return self.fv(b) * self.h

    def put(self, cov, col=None, h=None, add=False, r=None, m=None, k=None, a=1.0):
        a = np.clip(cov, 0, 1) * a
        if col is not None:
            c = np.asarray(col, dtype=float)
            if c.ndim == 1:
                c = c[None, None, :]
            self.alb = self.alb * (1 - a[..., None]) + c * a[..., None]
        if h is not None:
            self.hgt = self.hgt + h * a if add else self.hgt * (1 - a) + h * a
        if r is not None:
            self.rgh = self.rgh * (1 - a) + r * a
        if m is not None:
            self.met = self.met * (1 - a) + m * a
        if k is not None:
            self.msk = self.msk * (1 - a) + k * a

    # --- coverage shapes in PIXEL units
    def c_rrect(self, x0, y0, x1, y1, r=0.0):
        cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0) / 2, abs(y1 - y0) / 2
        r = min(r, hx, hy)
        qx, qy = np.abs(self.X - cx) - hx + r, np.abs(self.Y - cy) - hy + r
        d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
        return np.clip(0.5 - d, 0, 1)

    def c_disc(self, cx, cy, r):
        return np.clip(0.5 - (np.hypot(self.X - cx, self.Y - cy) - r), 0, 1)

    def c_ring(self, cx, cy, r0, r1):
        d = np.abs(np.hypot(self.X - cx, self.Y - cy) - (r0 + r1) / 2) - abs(r1 - r0) / 2
        return np.clip(0.5 - d, 0, 1)

    def c_ellipse(self, cx, cy, rx, ry):
        d = (np.hypot((self.X - cx) / rx, (self.Y - cy) / ry) - 1.0) * min(rx, ry)
        return np.clip(0.5 - d, 0, 1)

    def c_line(self, x0, y0, x1, y1, w):
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy + 1e-9
        t = np.clip(((self.X - x0) * dx + (self.Y - y0) * dy) / L2, 0, 1)
        d = np.hypot(self.X - (x0 + t * dx), self.Y - (y0 + t * dy)) - w / 2
        return np.clip(0.5 - d, 0, 1)

    def c_poly(self, pts):
        pts = [np.array(p, dtype=float) for p in pts]
        area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
        sg = 1.0 if area > 0 else -1.0
        d = np.full((self.h, self.w), -1e9)
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            e = b - a
            n = np.array([e[1], -e[0]]) * sg / (np.linalg.norm(e) + 1e-9)
            d = np.maximum(d, (self.X - a[0]) * n[0] + (self.Y - a[1]) * n[1])
        return np.clip(0.5 - d, 0, 1)

    # --- world-unit shortcuts
    def rect(self, a0, a1, b0, b1, r=0.0):
        xa, xb = sorted((self.px(a0), self.px(a1)))
        ya, yb = sorted((self.py(b0), self.py(b1)))
        return self.c_rrect(xa, ya, xb, yb, r * self.k)

    def disc(self, a, b, r):
        return self.c_disc(self.px(a), self.py(b), r * self.k)

    def ring(self, a, b, r0, r1):
        return self.c_ring(self.px(a), self.py(b), r0 * self.k, r1 * self.k)

    def ell(self, a, b, ra, rb):
        return self.c_ellipse(self.px(a), self.py(b), ra * self.k, rb * self.k)

    def line(self, a0, b0, a1, b1, w):
        return self.c_line(self.px(a0), self.py(b0), self.px(a1), self.py(b1), w * self.k)

    def poly(self, pts):
        return self.c_poly([(self.px(a), self.py(b)) for a, b in pts])

    def vgrad(self, b0, b1, v0, v1):
        """Vertical ramp between two world b values (clamped)."""
        y0, y1 = self.py(b0), self.py(b1)
        t = np.clip((self.Y - y0) / (y1 - y0 + 1e-9), 0, 1)
        return v0 + (v1 - v0) * t

    def hgrad(self, a0, a1, v0, v1):
        x0, x1 = self.px(a0), self.px(a1)
        t = np.clip((self.X - x0) / (x1 - x0 + 1e-9), 0, 1)
        return v0 + (v1 - v0) * t

    def mul(self, f):
        self.alb = np.clip(self.alb * (f[..., None] if np.ndim(f) == 2 else f), 0, 1)


def reg(name, mode, bounds, ppm):
    a0, a1, b0, b1 = bounds
    TILES[name] = Tile(name, int(math.ceil((a1 - a0) * ppm)), int(math.ceil((b1 - b0) * ppm)), mode, bounds)


def reg_px(name, w, h):
    TILES[name] = Tile(name, w, h)


# swatch surfaces: name -> (sRGB colour, roughness, metalness, paint mask)
SURF = {
    "paint": ("#ececec", 0.30, 0.35, 1),
    "paint2": ("#ececec", 0.30, 0.35, 2),
    "glass": ("#1a232b", 0.06, 0.90, 0),
    "pillar": ("#0c0d0f", 0.78, 0.0, 0),
    "tyre": ("#18181a", 0.92, 0.0, 0),
    "under": ("#0a0a0b", 0.95, 0.0, 0),
    "plastic": ("#17181a", 0.60, 0.0, 0),
    "plastic_l": ("#2a2c30", 0.55, 0.0, 0),
    "chrome": ("#c9cdd2", 0.14, 1.0, 0),
    "housing": ("#2a2c30", 0.55, 0.1, 0),
    "lamp_t": ("#6e0e0e", 0.10, 0.4, 0),
    "lamp_r": ("#c4202a", 0.10, 0.4, 0),
    "lamp_b": ("#1d46b8", 0.10, 0.4, 0),
    "sign": ("#e6e1c8", 0.20, 0.3, 0),
    "army": ("#6b6248", 0.85, 0.0, 0),
    "army_d": ("#4f4936", 0.85, 0.0, 0),
    "army_k": ("#2b2a22", 0.80, 0.0, 0),
    "galv": ("#7d8288", 0.65, 0.6, 0),
    "white": ("#d8dadc", 0.60, 0.0, 0),
    "rim": ("#aeb4bb", 0.26, 1.0, 0),
    "steel": ("#5d6167", 0.50, 0.75, 0),
    "brake": ("#242629", 0.55, 0.6, 0),
    "lamp": ("#3a3f46", 0.10, 0.3, 0),
    "plate": ("#2a2c30", 0.50, 0.0, 0),
    "seam": ("#07080a", 0.9, 0.0, 0),
}
for _n, (_c, _r, _m, _k) in SURF.items():
    SWATCHES[_n] = (_c, _r, _m, _k)
    reg_px("sw_" + _n, 6, 6)
SURF_NAMES = list(SURF)


def pack_atlas():
    """Shelf-pack all tiles; returns utilisation."""
    tiles = sorted(TILES.values(), key=lambda t: (-t.h, -t.w))
    x = y = rowh = 0
    for t in tiles:
        w, h = t.w + 2 * PAD, t.h + 2 * PAD
        if x + w > ATLAS:
            x, y, rowh = 0, y + rowh, 0
        if y + h > ATLAS:
            raise RuntimeError(f"atlas full at {t.name}")
        t.arect = (x + PAD, y + PAD, t.w, t.h)
        x += w
        rowh = max(rowh, h)
    used = sum((t.w + 2 * PAD) * (t.h + 2 * PAD) for t in tiles)
    return used / (ATLAS * ATLAS), y + rowh


def compose_atlas():
    A = np.zeros((ATLAS, ATLAS, 3))
    O = np.zeros((ATLAS, ATLAS, 3))
    N = np.zeros((ATLAS, ATLAS, 3))
    N[..., 2] = 1.0
    N = N * 0.5 + 0.5
    for t in TILES.values():
        x0, y0, w, h = t.arect
        sl = (slice(y0 - PAD, y0 + h + PAD), slice(x0 - PAD, x0 + w + PAD))
        pad = lambda a: np.pad(a, ((PAD, PAD), (PAD, PAD)) + ((0, 0),) * (a.ndim - 2), mode="edge")
        hg = pad(t.hgt)
        gy, gx = np.gradient(hg)
        k = 0.30
        nv = np.stack([-gx * k, -gy * k, np.ones_like(gx)], axis=-1)
        nv /= np.linalg.norm(nv, axis=-1, keepdims=True)
        N[sl] = nv * 0.5 + 0.5
        A[sl] = pad(t.alb)
        O[sl] = np.stack([pad(t.msk), pad(t.rgh), pad(t.met)], axis=-1)
    return np.clip(A, 0, 1), np.clip(N, 0, 1), np.clip(O, 0, 1)


def png_bytes(arr):
    """8-bit RGB PNG (Up filter) without external libraries."""
    a = np.clip(np.round(arr * 255), 0, 255).astype(np.uint8)
    h, w, _ = a.shape
    up = a.copy().astype(np.int16)
    up[1:] = (a[1:].astype(np.int16) - a[:-1].astype(np.int16))
    up = (up % 256).astype(np.uint8)
    raw = b"".join(b"\x02" + up[y].tobytes() for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def tile_uv(spec, p):
    """spec: (tile, mode|None, bounds|None). Returns atlas (u, v) for position p."""
    t = TILES[spec[0]]
    mode = spec[1] or t.mode
    bounds = spec[2] or t.bounds
    fu, fv = uvmaps(mode, bounds)
    a, b = axes(mode, p)
    u = min(max(fu(a), 0.004), 0.996)
    v = min(max(fv(b), 0.004), 0.996)
    x0, y0, w, h = t.arect
    return (x0 + u * w) / ATLAS, (y0 + v * h) / ATLAS


def swatch_uv(name):
    x0, y0, w, h = TILES["sw_" + name].arect
    return (x0 + w / 2) / ATLAS, (y0 + h / 2) / ATLAS


# ----------------------------------------------------------------------------------------------
# geometry container
# ----------------------------------------------------------------------------------------------
class Mesh:
    def __init__(self):
        self.P = []
        self.F = []  # (indices, surf, uvspec)

    def v(self, x, y, z):
        self.P.append((float(x), float(y), float(z)))
        return len(self.P) - 1

    def normal(self, idx):
        n = np.zeros(3)
        pts = [np.array(self.P[i]) for i in idx]
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            n[0] += (a[1] - b[1]) * (a[2] + b[2])
            n[1] += (a[2] - b[2]) * (a[0] + b[0])
            n[2] += (a[0] - b[0]) * (a[1] + b[1])
        return n

    def face(self, idx, surf, hint=None, uv=None):
        """uv: None (swatch) | ('proj', tile, mode, bounds) | ('corner', tile, [(u,v)..]) | dict of
        side/front/rear/top -> tile (picked from the face normal)."""
        idx = list(idx)
        flip = hint is not None and np.dot(self.normal(idx), hint) < 0
        if flip:
            idx.reverse()
            if isinstance(uv, tuple) and uv[0] == "corner":
                uv = ("corner", uv[1], list(reversed(uv[2])))
        n = self.normal(idx)
        ln = np.linalg.norm(n)
        if ln < 1e-9:
            return
        if isinstance(uv, dict):
            n = n / ln
            ax, ay, az = abs(n[0]), abs(n[1]), abs(n[2])
            if ay > ax and ay > az:
                uv = ("proj", uv["top"], None, None) if n[1] > 0 else None
            elif ax >= az:
                uv = ("proj", uv.get("sideR" if n[0] > 0 else "sideL", uv["side"]), None, None)
            else:
                uv = ("proj", uv["front" if n[2] < 0 else "rear"], None, None)
        self.F.append((idx, surf, uv))

    def poly(self, pts, surf, hint, uv=None):
        self.face([self.v(*p) for p in pts], surf, hint, uv)

    def box(self, x0, x1, y0, y1, z0, z1, surf, skip=(), uv=None):
        p = {}
        for sx, x in ((0, x0), (1, x1)):
            for sy, y in ((0, y0), (1, y1)):
                for sz, z in ((0, z0), (1, z1)):
                    p[(sx, sy, sz)] = (x, y, z)
        c = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
        quads = {
            "-x": [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)], "+x": [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)],
            "-y": [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], "+y": [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)],
            "-z": [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)], "+z": [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
        }
        for name, q in quads.items():
            if name in skip:
                continue
            pts = [p[k] for k in q]
            mid = np.mean(np.array(pts), axis=0)
            self.poly(pts, surf, mid - c, uv)

    def convex(self, pts, faces, surf):
        ids = [self.v(*p) for p in pts]
        c = np.mean(np.array(pts), axis=0)
        for f in faces:
            mid = np.mean(np.array([pts[i] for i in f]), axis=0)
            self.face([ids[i] for i in f], surf, mid - c)

    def cyl_y(self, x, z, y0, y1, r, surf, seg=8, cap=True):
        a = [self.v(x + r * math.cos(2 * math.pi * i / seg), y0, z + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        b = [self.v(x + r * math.cos(2 * math.pi * i / seg), y1, z + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        for i in range(seg):
            j = (i + 1) % seg
            ang = 2 * math.pi * (i + 0.5) / seg
            self.face((a[i], a[j], b[j], b[i]), surf, (math.cos(ang), 0, math.sin(ang)))
        if cap:
            self.face(b, surf, (0, 1, 0))


ORDER = ["sedan", "taxi", "police", "suv", "humvee", "van", "truck", "bus"]
LODS = 3        # 0 close, 1 street, 2 far (see VEHICLE_LOD in src/world/vehicle_fleet.js)


# ----------------------------------------------------------------------------------------------
# atlas tiles
# ----------------------------------------------------------------------------------------------
for _k in ("sedan", "taxi", "police"):
    reg("side_" + _k, "side", (-2.3, 2.3, 0.20, 1.02), 108)
reg("side_suv", "side", (-2.45, 2.45, 0.28, 1.12), 100)
reg("side_humvee", "side", (-2.4, 2.4, 0.45, 1.20), 100)
reg("side_van", "side", (-2.8, 2.8, 0.30, 1.25), 90)
reg("side_truckcab", "side", (-4.1, -1.9, 0.45, 1.45), 100)
reg("side_box", "side", (-1.9, 4.1, 0.95, 3.45), 56)
reg("rear_box", "rear", (-1.25, 1.25, 0.95, 3.45), 56)
reg("side_bus", "side", (-6.0, 6.0, 0.32, 1.28), 84)
for _n, _w, _h in (("wheel_alloy", 96, 96), ("wheel_steel", 96, 96), ("tread", 32, 32), ("glass_side", 128, 64), ("glass_ws", 128, 64),
                   ("headlamp", 160, 80), ("taillamp", 160, 80), ("grille", 160, 72), ("slats", 160, 64), ("plate", 112, 56),
                   ("taxi_sign", 112, 32), ("bus_sign", 256, 36)):
    reg_px(_n, _w, _h)

PAINT = {}
_rs = np.random.RandomState(7)
C_BLACK, C_PLASTIC = rgb("#17181a"), rgb("#1d1e21")


def base(t, col="#ececec", r=0.30, m=0.35, k=1.0):
    t.put(np.ones((t.h, t.w)), col=rgb(col), h=0.0, r=r, m=m, k=k)


def grime(t, b_bottom, b_rise, lo=0.74):
    f = t.vgrad(b_bottom, b_rise, lo, 1.0)
    t.alb = t.alb * f[..., None]
    t.rgh = np.clip(t.rgh + (1 - f) * 0.5, 0, 1)


def speckle(t, amt=0.012):
    n = _rs.normal(size=(t.h, t.w)) * amt
    t.alb = np.clip(t.alb * (1 + n[..., None]), 0, 1)


def groove(t, cov, depth=3.0, col="#0a0b0c", w=1.0):
    t.put(cov, col=rgb(col), h=-depth, r=0.7, a=w * 0.85)


def paint_side_car(t, kind):
    base(t)
    t.put(t.rect(-9, 9, -1, 0.405), col=rgb("#202225"), r=0.62, m=0.0, k=0)
    t.put(t.rect(-9, 9, 0.395, 0.42), col=rgb("#08090a"), r=0.9, m=0.0, k=0, a=0.7)
    # character lines
    groove(t, t.line(-1.95, 0.715, 1.95, 0.755, 0.010), 2.0, "#7f8286", 0.45)
    t.put(t.line(-1.95, 0.735, 1.95, 0.775, 0.012), col=rgb("#ffffff"), h=2.5, a=0.18)
    # door cuts: front door, rear door, rear quarter
    for z, y1 in ((-0.60, 0.99), (0.31, 0.99), (1.03, 0.99)):
        groove(t, t.line(z, 0.47, z + 0.015, y1, 0.012), 3.0)
    groove(t, t.line(-0.60, 0.47, 1.03, 0.47, 0.010), 2.5)
    groove(t, t.line(-0.60, 0.465, 1.03, 0.465, 0.012), 0.0, "#000000", 0.0)
    for z0 in (-0.12, 0.66):
        t.put(t.rect(z0, z0 + 0.15, 0.835, 0.862, 0.012), col=rgb("#f4f4f4"), h=3.0, r=0.3, m=0.4, k=1)
        t.put(t.rect(z0, z0 + 0.15, 0.827, 0.835), col=rgb("#000000"), a=0.35)
    # fuel flap, markers
    groove(t, t.rect(1.45, 1.60, 0.84, 0.97, 0.02) - t.rect(1.46, 1.59, 0.85, 0.96, 0.015) * 1.0, 2.0)
    t.put(t.rect(-2.08, -1.98, 0.60, 0.64, 0.01), col=rgb("#d48a1a"), r=0.2, m=0.2, k=0, h=1)
    t.put(t.rect(1.98, 2.08, 0.62, 0.66, 0.01), col=rgb("#b02424"), r=0.2, m=0.2, k=0, h=1)
    # glass trim along the belt
    t.put(t.rect(-0.62, 1.04, 0.972, 0.984), col=rgb("#09090a"), r=0.4, m=0, k=0)
    if kind == "taxi":
        t.put(t.rect(-0.46, -0.04, 0.62, 0.74, 0.015), col=rgb("#141414"), r=0.5, m=0, k=0, h=1)
        for i in range(3):
            t.put(t.rect(-0.42, -0.08 - i * 0.05, 0.69 - i * 0.03, 0.705 - i * 0.03), col=rgb("#e9e4cc"), r=0.5, m=0, k=0)
        t.put(t.rect(0.40, 0.84, 0.62, 0.74, 0.015), col=rgb("#141414"), r=0.5, m=0, k=0, h=1)
        t.put(t.rect(-0.60, 1.03, 0.795, 0.815), col=rgb("#141414"), r=0.5, m=0, k=0, a=0.9)
    elif kind == "police":
        t.put(t.poly([(-1.22, 0.50), (1.15, 0.50), (1.22, 0.66), (-1.12, 0.66)]), col=rgb("#1d3f94"), r=0.3, m=0.2, k=0)
        t.put(t.rect(-1.0, 1.0, 0.54, 0.555), col=rgb("#cfd6e6"), r=0.3, m=0.3, k=0, a=0.8)
        t.put(t.disc(-0.25, 0.80, 0.085), col=rgb("#1d3f94"), r=0.3, m=0.2, k=0)
        t.put(t.disc(-0.25, 0.80, 0.055), col=rgb("#c9ced8"), r=0.3, m=0.5, k=0)
        for i in range(6):
            za = 0.46 + i * 0.075
            t.put(t.rect(za, za + 0.05, 0.71, 0.78), col=rgb("#1d3f94"), r=0.4, m=0.1, k=0, a=0.9)
    grime(t, 0.20, 0.80, 0.72)
    speckle(t)


def paint_side_suv(t):
    base(t)
    t.put(t.rect(-9, 9, -1, 0.52), col=rgb("#232427"), r=0.7, m=0.0, k=0)
    t.put(t.rect(-9, 9, 0.50, 0.53), col=rgb("#7c7f84"), r=0.5, m=0.5, k=0, a=0.7)
    groove(t, t.line(-2.1, 0.80, 2.1, 0.86, 0.010), 2.0, "#7f8286", 0.45)
    for z in (-0.84, 0.48, 1.34):
        groove(t, t.line(z, 0.55, z + 0.02, 1.10, 0.012), 3.0)
    groove(t, t.line(-0.84, 0.55, 1.34, 0.55, 0.010), 2.5)
    groove(t, t.line(1.96, 0.55, 1.98, 1.35, 0.012), 3.0)
    for z0 in (-0.30, 0.64):
        t.put(t.rect(z0, z0 + 0.16, 0.98, 1.006, 0.012), col=rgb("#f4f4f4"), h=3.0, r=0.3, m=0.4, k=1)
    t.put(t.rect(-2.2, -2.08, 0.70, 0.75, 0.01), col=rgb("#d48a1a"), r=0.2, m=0.2, k=0, h=1)
    t.put(t.rect(2.08, 2.2, 0.80, 0.86, 0.01), col=rgb("#b02424"), r=0.2, m=0.2, k=0, h=1)
    groove(t, t.rect(1.55, 1.70, 0.98, 1.10, 0.02) - t.rect(1.56, 1.69, 0.99, 1.09, 0.015), 2.0)
    t.put(t.rect(-0.82, 1.38, 1.095, 1.115), col=rgb("#09090a"), r=0.4, m=0, k=0)
    grime(t, 0.20, 0.95, 0.72)
    speckle(t)


def paint_side_humvee(t):
    base(t, "#6f6a4b", 0.85, 0.0, 0.0)
    for z in (-0.55, 0.11, 0.62, 1.36, 1.9):
        groove(t, t.line(z, 0.58, z + 0.01, 1.62, 0.014), 3.5)
    groove(t, t.line(-0.55, 0.62, 1.9, 0.62, 0.012), 3.0)
    groove(t, t.line(-2.3, 1.18, 2.3, 1.18, 0.012), 2.5)
    for i in range(30):  # rivet rows
        z = -2.25 + i * 0.16
        t.put(t.disc(z, 0.70, 0.013), col=rgb("#2c2a20"), h=2.0, r=0.8, m=0, k=0)
        t.put(t.disc(z, 1.10, 0.013), col=rgb("#2c2a20"), h=2.0, r=0.8, m=0, k=0)
    for z0 in (-0.12, 0.70):
        t.put(t.rect(z0, z0 + 0.16, 1.02, 1.045, 0.01), col=rgb("#25241c"), h=3.0, r=0.7, m=0, k=0)
    t.put(t.rect(-0.45, 0.0, 0.68, 0.90, 0.01), col=rgb("#5b5640"), h=-1, a=0.6, r=0.9)
    t.put(t.rect(-9, 9, -1, 0.52), col=rgb("#2b2a22"), r=0.9, m=0.0, k=0)
    t.put(t.rect(-1.95, -1.10, 0.52, 0.62), col=rgb("#d9d3b0"), r=0.9, m=0.0, k=0, a=0.0)
    grime(t, 0.40, 1.1, 0.62)
    speckle(t, 0.03)


def paint_side_van(t):
    base(t)
    t.put(t.rect(-9, 9, -1, 0.56), col=rgb("#222326"), r=0.65, m=0.0, k=0)
    groove(t, t.line(-2.7, 1.00, 2.7, 1.02, 0.012), 2.5, "#7f8286", 0.5)
    groove(t, t.line(-1.12, 0.60, -1.10, 2.0, 0.012), 3.0)  # front door
    for z in (0.15, 1.65):  # sliding door
        groove(t, t.line(z, 0.60, z + 0.01, 2.10, 0.012), 3.0)
    groove(t, t.line(0.15, 2.10, 1.65, 2.10, 0.012), 3.0)
    groove(t, t.line(0.15, 0.62, 1.65, 0.62, 0.012), 3.0)
    t.put(t.rect(0.15, 1.65, 1.62, 1.66), col=rgb("#7c7f84"), r=0.4, m=0.6, k=0, a=0.7)  # rail
    t.put(t.rect(-1.0, -0.84, 1.22, 1.25, 0.01), col=rgb("#f4f4f4"), h=3.0, k=1)
    t.put(t.rect(0.30, 0.46, 1.22, 1.25, 0.01), col=rgb("#f4f4f4"), h=3.0, k=1)
    t.put(t.rect(2.30, 2.45, 0.60, 0.65), col=rgb("#b02424"), r=0.2, k=0, h=1)
    grime(t, 0.30, 1.1, 0.70)
    speckle(t)


def paint_side_truckcab(t):
    base(t)
    t.put(t.rect(-9, 9, -1, 0.80), col=rgb("#202225"), r=0.7, m=0, k=0)
    for z in (-3.95, -2.55):
        groove(t, t.line(z, 0.8, z + 0.01, 2.40, 0.014), 3.0)
    t.put(t.rect(-3.40, -3.18, 1.28, 1.32, 0.01), col=rgb("#f4f4f4"), h=3, k=1)
    t.put(t.rect(-3.9, -3.5, 0.50, 0.78), col=rgb("#2b2d31"), r=0.5, m=0.5, k=0)
    grime(t, 0.45, 1.5, 0.7)
    speckle(t)


def paint_side_box(t):
    base(t)
    for i in range(20):  # vertical ribs
        z = -1.8 + i * 0.30
        groove(t, t.line(z, 1.2, z, 3.3, 0.04), 3.0, "#555a5e", 0.5)
        t.put(t.line(z + 0.05, 1.2, z + 0.05, 3.3, 0.03), col=rgb("#ffffff"), h=2.5, a=0.15)
    for y in (1.20, 3.30):
        t.put(t.rect(-9, 9, y - 0.04, y + 0.04), col=rgb("#8e9298"), r=0.4, m=0.6, k=0, h=2)
    t.put(t.rect(-9, 9, 0.5, 1.15), col=rgb("#25272a"), r=0.8, m=0, k=0, a=0.0)
    for z in (-1.7, 3.9):
        t.put(t.rect(z, z + 0.12, 1.28, 1.38), col=rgb("#d9801a"), r=0.3, k=0)
    grime(t, 0.9, 1.9, 0.72)
    speckle(t)


def paint_rear_box(t):
    base(t)
    for i in range(24):
        y = 1.10 + i * 0.095
        groove(t, t.rect(-1.15, 1.15, y, y + 0.02), 3.0, "#55595e", 0.7)
    for i in range(12):  # reflective chevrons
        x = -1.1 + i * 0.19
        t.put(t.rect(x, x + 0.10, 1.02, 1.08), col=rgb("#c4202a" if i % 2 else "#e6e6e6"), r=0.3, m=0.1, k=0)
    groove(t, t.rect(-0.012, 0.012, 1.0, 3.40), 3.0)
    grime(t, 0.9, 1.8, 0.66)
    speckle(t)


def paint_side_bus(t):
    base(t, "#e9ebed", 0.30, 0.30, 1.0)
    t.put(t.rect(-9, 9, 0.86, 1.14), col=rgb("#1d4f91"), r=0.3, m=0.2, k=0)
    t.put(t.rect(-9, 9, 0.80, 0.83), col=rgb("#1d4f91"), r=0.3, m=0.2, k=0)
    t.put(t.rect(-9, 9, -1, 0.50), col=rgb("#1b1c1f"), r=0.7, m=0, k=0)
    for i in range(12):  # skirt panels
        z = -5.6 + i * 1.0
        groove(t, t.line(z, 0.40, z, 0.78, 0.012), 2.5, "#33363a", 0.8)
    groove(t, t.line(-6, 0.78, 6, 0.78, 0.010), 2.5, "#4a4d52", 0.7)
    grime(t, 0.32, 1.0, 0.64)
    speckle(t)


def px(t, x0, y0, x1, y1, r=0.0):
    """rounded rectangle in tile fractions, y down"""
    return t.c_rrect(x0 * t.w, y0 * t.h, x1 * t.w, y1 * t.h, r * t.h)


def paint_headlamp(t):
    """u = 0 is the inner end; clear lens over a dark housing, two projectors and a light-guide strip"""
    t.put(np.ones((t.h, t.w)), col=rgb("#0b0c0e"), r=0.10, m=0.1, k=0)
    v = np.linspace(0, 1, t.h)[:, None] * np.ones((1, t.w))
    t.put(px(t, 0.03, 0.06, 0.97, 0.94, 0.16), col=rgb("#2b2f35") * (1 - v[..., None]) + rgb("#5d656e") * v[..., None], r=0.10, m=0.55, k=0)
    for i in range(14):
        t.put(px(t, 0.05 + i * 0.066, 0.12, 0.062 + i * 0.066, 0.88), col=rgb("#8d97a2"), r=0.10, m=0.8, a=0.35)
    for cx in (0.27, 0.58):
        c, y, r = cx * t.w, 0.54 * t.h, 0.34 * t.h
        t.put(t.c_disc(c, y, r), col=rgb("#101214"), r=0.2, m=0.4, k=0)
        t.put(t.c_ring(c, y, r * 0.80, r), col=rgb("#d5dbe2"), r=0.10, m=1.0, k=0, h=2)
        t.put(t.c_disc(c, y, r * 0.70), col=rgb("#7e8b99"), r=0.04, m=0.6, k=0)
        t.put(t.c_disc(c - r * 0.2, y - r * 0.25, r * 0.30), col=rgb("#f4f8fc"), r=0.04, m=0.2, k=0)
    t.put(px(t, 0.80, 0.22, 0.94, 0.86, 0.10), col=rgb("#c26a12"), r=0.08, m=0.2, k=0)
    t.put(px(t, 0.05, 0.09, 0.95, 0.19, 0.05), col=rgb("#f3f6fb"), r=0.08, m=0.1, k=0, h=1)


def paint_taillamp(t):
    t.put(np.ones((t.h, t.w)), col=rgb("#1c0507"), r=0.08, m=0.1, k=0)
    v = np.linspace(0, 1, t.h)[:, None] * np.ones((1, t.w))
    t.put(px(t, 0.02, 0.05, 0.98, 0.95, 0.14), col=rgb("#8f1019") * (1 - v[..., None]) + rgb("#4c070c") * v[..., None], r=0.07, m=0.1, k=0)
    for i in range(18):
        t.put(px(t, 0.04 + i * 0.052, 0.12, 0.05 + i * 0.052, 0.56), col=rgb("#c92a34"), r=0.08, a=0.45)
    t.put(px(t, 0.05, 0.14, 0.95, 0.24, 0.05), col=rgb("#f0545c"), r=0.08, k=0, h=1)
    t.put(px(t, 0.52, 0.64, 0.92, 0.88, 0.06), col=rgb("#cfd4d9"), r=0.08, m=0.3, k=0)
    t.put(px(t, 0.08, 0.64, 0.46, 0.88, 0.06), col=rgb("#c05a12"), r=0.08, m=0.1, k=0)


def paint_grille(t, slats=False):
    t.put(np.ones((t.h, t.w)), col=rgb("#5b4f38" if slats else "#8f959c"), r=0.8 if slats else 0.22, m=0.0 if slats else 0.95, k=0)
    t.put(px(t, 0.025, 0.06, 0.975, 0.94, 0.12), col=rgb("#050506"), r=0.8, m=0.0, k=0, h=-6)
    if slats:
        for i in range(8):
            x = 0.07 + i * 0.112
            t.put(px(t, x, 0.06, x + 0.05, 0.94), col=rgb("#6f6a4b"), r=0.85, m=0, k=0, h=3)
        return
    for j in range(5):
        y = 0.18 + j * 0.155
        t.put(px(t, 0.03, y, 0.97, y + 0.055, 0.02), col=rgb("#26292d"), r=0.35, m=0.4, k=0, h=3)
        t.put(px(t, 0.03, y, 0.97, y + 0.018), col=rgb("#6d737a"), r=0.3, m=0.6, k=0, h=3)


def paint_plate(t):
    t.put(np.ones((t.h, t.w)), col=rgb("#2a2c30"), r=0.5, m=0.0, k=0)
    t.put(px(t, 0.03, 0.06, 0.97, 0.94, 0.10), col=rgb("#d9dbd6"), r=0.45, m=0.0, k=0, h=1)
    t.put(px(t, 0.06, 0.10, 0.94, 0.24, 0.03), col=rgb("#2d4f93"), r=0.5, k=0)
    for i in range(7):
        x = 0.10 + i * 0.117
        t.put(px(t, x, 0.36, x + 0.075, 0.82, 0.04), col=rgb("#23262c"), r=0.5, k=0, h=1)
        t.put(px(t, x + 0.026, 0.46 if i % 2 else 0.60, x + 0.052, 0.56 if i % 2 else 0.74), col=rgb("#d9dbd6"), r=0.5, k=0)


GLYPH = {"T": "1110010001000100", "E": "1110110010001110", "A": "0110100111111001", "X": "1001011001101001", "I": "0100010001000100", "M": "1001111111111001",
         "4": "1010101011110010", "2": "1110001001001110", "S": "0111110000111110", "Q": "0110100110110111", " ": "0" * 16}


def paint_text(t, text, bg, fg, x0=0.12, x1=0.88):
    t.put(np.ones((t.h, t.w)), col=rgb(bg), r=0.4, m=0.0, k=0)
    w = (x1 - x0) / len(text)
    for i, ch in enumerate(text):
        for b, on in enumerate(GLYPH[ch]):
            if on == "1":
                gx, gy = x0 + i * w + (b % 4) * w * 0.21, 0.18 + (b // 4) * 0.165
                t.put(px(t, gx, gy, gx + w * 0.21, gy + 0.165), col=rgb(fg), r=0.4, k=0)


def paint_glass(t, seats, top_strip):
    """Dark cabin seen through the pane: a hint of seats, nothing that reads as a sticker."""
    v = np.linspace(0, 1, t.h)[:, None] * np.ones((1, t.w))
    t.put(np.ones((t.h, t.w)), col=rgb("#1b242a") * (1 - v[..., None]) + rgb("#0c1013") * v[..., None], r=0.05, m=0.75, k=0)
    for cx in seats:
        t.put(px(t, cx - 0.045, 0.42, cx + 0.045, 0.66, 0.08), col=rgb("#070809"), a=0.55)
        t.put(px(t, cx - 0.095, 0.62, cx + 0.095, 1.2, 0.10), col=rgb("#070809"), a=0.55)
    t.put(px(t, 0, 0.86, 1, 1.1), col=rgb("#050606"), a=0.6)
    if top_strip:
        t.put(px(t, 0, 0, 1, 0.10), col=rgb("#06080a"), a=0.8)


def polar(t):
    cx, cy = t.w / 2, t.h / 2
    dx, dy = t.X - cx, t.Y - cy
    return np.hypot(dx, dy) / (t.w / 2 - 1), np.arctan2(dy, dx)


def paint_wheel(t, style):
    r, th = polar(t)
    t.put(np.ones((t.h, t.w)), col=rgb("#141415"), r=0.92, m=0.0, k=0, h=0.0)
    ring = lambda a, b: np.clip(0.5 - (np.abs(r - (a + b) / 2) - (b - a) / 2) * 63, 0, 1)
    disc = lambda a: np.clip(0.5 - (r - a) * 63, 0, 1)
    t.put(ring(0.70, 0.725), col=rgb("#242427"), h=3.0, r=0.85)
    t.put(ring(0.80, 0.805), col=rgb("#0c0c0d"), h=-1.0)
    for i in range(5):  # sidewall text blocks
        a0 = i * 1.25 + 0.2
        t.put(ring(0.84, 0.90) * np.clip(1 - np.abs(((th - a0 + np.pi) % (2 * np.pi)) - np.pi) / 0.22, 0, 1), col=rgb("#2a2a2d"), r=0.8, a=0.9)
    t.put(disc(0.64), col=rgb("#2a2c30"), h=-4.0, r=0.5, m=0.8)  # brake disc / dish
    if style == "alloy":
        t.put(disc(0.40), col=rgb("#3f4146"), h=-5.0, r=0.45, m=0.9)
        t.put(t.c_rrect(t.w * 0.5 + 6, t.h * 0.5 - 22, t.w * 0.5 + 22, t.h * 0.5 - 12, 2), col=rgb("#7a211c"), r=0.5, m=0.3, h=2)  # calliper
        for i in range(5):
            a = i * 2 * np.pi / 5 + 0.3
            x1, y1 = t.w / 2 + np.cos(a) * 38, t.h / 2 + np.sin(a) * 38
            t.put(t.c_line(t.w / 2, t.h / 2, x1, y1, 9.5), col=rgb("#aeb4bb"), r=0.28, m=1.0, h=5.0)
            t.put(t.c_line(t.w / 2, t.h / 2, x1, y1, 4.5), col=rgb("#d6dbe0"), r=0.2, m=1.0, h=6.0, a=0.6)
        t.put(ring(0.575, 0.64), col=rgb("#b6bbc2"), r=0.25, m=1.0, h=4.0)
        t.put(disc(0.13), col=rgb("#9ba1a8"), r=0.3, m=1.0, h=6.0)
        t.put(disc(0.07), col=rgb("#30343a"), r=0.4, m=0.8, h=7.0)
    else:
        t.put(disc(0.62), col=rgb("#3b3e43"), h=2.0, r=0.6, m=0.55)
        t.put(ring(0.56, 0.62), col=rgb("#575b61"), h=4.0, r=0.5, m=0.7)
        for i in range(8):
            a = i * 2 * np.pi / 8
            t.put(t.c_ellipse(t.w / 2 + np.cos(a) * 0.40 * 63, t.h / 2 + np.sin(a) * 0.40 * 63, 8, 5) * 0 + t.c_disc(t.w / 2 + np.cos(a) * 0.40 * 63, t.h / 2 + np.sin(a) * 0.40 * 63, 6.5), col=rgb("#09090a"), h=-6.0, r=0.8, m=0.0)
        t.put(disc(0.25), col=rgb("#6a6e74"), h=5.0, r=0.4, m=0.8)
        for i in range(10):
            a = i * 2 * np.pi / 10
            t.put(t.c_disc(t.w / 2 + np.cos(a) * 0.19 * 63, t.h / 2 + np.sin(a) * 0.19 * 63, 2.3), col=rgb("#b9bec5"), r=0.25, m=1.0, h=7.0)
        t.put(disc(0.08), col=rgb("#30343a"), r=0.4, m=0.8, h=6.0)


def paint_tread(t):
    t.put(np.ones((t.h, t.w)), col=rgb("#121213"), r=0.95, m=0.0, k=0, h=0.0)
    t.put(t.c_rrect(0, 0, 3, t.h, 0), col=rgb("#040405"), h=-5.0)
    t.put(t.c_rrect(0, t.h / 2 - 1.5, t.w, t.h / 2 + 1.5, 0), col=rgb("#050506"), h=-4.0)
    t.put(t.c_line(4, 2, t.w - 4, t.h / 2 - 3, 2), col=rgb("#070708"), h=-3.0)
    t.put(t.c_line(4, t.h - 2, t.w - 4, t.h / 2 + 3, 2), col=rgb("#070708"), h=-3.0)


def paint_swatch(t, name):
    c, rr, mm, kk = SWATCHES[name]
    t.put(np.ones((t.h, t.w)), col=rgb(c), r=rr, m=mm, k=kk, h=0.0)


def paint_all():
    for k in ("sedan", "taxi", "police"):
        paint_side_car(TILES["side_" + k], k)
    paint_side_suv(TILES["side_suv"])
    paint_side_humvee(TILES["side_humvee"])
    paint_side_van(TILES["side_van"])
    paint_rear_box(TILES["rear_box"])
    paint_side_truckcab(TILES["side_truckcab"])
    paint_side_box(TILES["side_box"])
    paint_side_bus(TILES["side_bus"])
    paint_headlamp(TILES["headlamp"])
    paint_taillamp(TILES["taillamp"])
    paint_grille(TILES["grille"])
    paint_grille(TILES["slats"], slats=True)
    paint_plate(TILES["plate"])
    paint_text(TILES["taxi_sign"], "TAXI", "#efe6c4", "#17181a")
    paint_text(TILES["bus_sign"], "M42 TIMES SQ", "#0a0a0b", "#ff9a1f", 0.05, 0.95)
    paint_wheel(TILES["wheel_alloy"], "alloy")
    paint_wheel(TILES["wheel_steel"], "steel")
    paint_tread(TILES["tread"])
    paint_glass(TILES["glass_side"], (0.30, 0.74), False)
    paint_glass(TILES["glass_ws"], (0.27, 0.73), True)
    for n in SWATCHES:
        paint_swatch(TILES["sw_" + n], n)


# ----------------------------------------------------------------------------------------------
# normals, export
# ----------------------------------------------------------------------------------------------
def noise3(p, seed, freq):
    rs = np.random.RandomState(seed)
    out = np.zeros(len(p))
    for k in range(4):
        d = rs.normal(size=3)
        d /= np.linalg.norm(d)
        out += np.sin(p @ d * freq * (1.0 + 0.4 * k) + rs.uniform(0, 6.28)) / 4.0
    return out


def finalize(m):
    P = np.array(m.P)
    nf = len(m.F)
    fn = np.zeros((nf, 3))
    fa = np.zeros(nf)
    for fi, (idx, _, _) in enumerate(m.F):
        n = m.normal(idx)
        a = np.linalg.norm(n)
        fa[fi] = a * 0.5
        fn[fi] = n / max(a, 1e-12)
    gk = [s for _, s, _ in m.F]
    vf = defaultdict(list)
    corners = []
    cidx = {}
    for fi, (idx, _, _) in enumerate(m.F):
        for vi in idx:
            cidx[(fi, vi)] = len(corners)
            corners.append((fi, vi))
            vf[vi].append(fi)
    parent = list(range(len(corners)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    cosT = math.cos(SMOOTH)
    for vi, fl in vf.items():
        for a in range(len(fl)):
            for b in range(a + 1, len(fl)):
                f, g = fl[a], fl[b]
                if gk[f] == gk[g] and np.dot(fn[f], fn[g]) > cosT:
                    ra, rb = find(cidx[(f, vi)]), find(cidx[(g, vi)])
                    if ra != rb:
                        parent[ra] = rb
    groups = defaultdict(list)
    for ci in range(len(corners)):
        groups[find(ci)].append(ci)
    cnormal = np.zeros((len(corners), 3))
    group_of = np.zeros(len(corners), dtype=np.int64)
    for gi, (root, cl) in enumerate(groups.items()):
        areas = np.array([fa[corners[c][0]] for c in cl])
        amax = areas.max()
        n = np.zeros(3)
        for c, a in zip(cl, areas):
            n += fn[corners[c][0]] * (a / amax) ** 3
        ln = np.linalg.norm(n)
        n = n / ln if ln > 1e-9 else fn[corners[cl[0]][0]]
        for c in cl:
            cnormal[c] = n
            group_of[c] = gi
    # uv per corner
    cuv = np.zeros((len(corners), 2))
    ci = 0
    for fi, (idx, surf, spec) in enumerate(m.F):
        for k, vi in enumerate(idx):
            if spec is None:
                cuv[ci] = swatch_uv(surf)
            elif spec[0] == "proj":
                cuv[ci] = tile_uv((spec[1], spec[2], spec[3]), P[vi])
            else:
                t = TILES[spec[1]]
                u, v = spec[2][k]
                x0, y0, w, h = t.arect
                cuv[ci] = ((x0 + min(max(u, 0.01), 0.99) * w) / ATLAS, (y0 + min(max(v, 0.01), 0.99) * h) / ATLAS)
            ci += 1
    return P, fn, cnormal, corners, group_of, cuv


def bake_ao(m, P, corners):
    me = bpy.data.meshes.new("veh")
    Bv = [(p[0], -p[2], p[1]) for p in P]
    me.from_pydata(Bv, [], [tuple(idx) for idx, _, _ in m.F])
    me.update()
    ob = bpy.data.objects.new("veh", me)
    bpy.context.scene.collection.objects.link(ob)
    ao = np.ones(len(corners))
    gm = bpy.data.meshes.new("ground")
    gm.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
    gob = bpy.data.objects.new("ground", gm)
    bpy.context.scene.collection.objects.link(gob)
    try:
        attr = me.color_attributes.new("ao", "FLOAT_COLOR", "CORNER")
        me.color_attributes.active_color = attr
        sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        sc.cycles.device = "CPU"
        sc.cycles.samples = 48
        sc.world = bpy.data.worlds.new("ao_world")
        sc.world.light_settings.distance = AO_DIST
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.bake(type="AO", target="VERTEX_COLORS")
        buf = np.zeros(len(corners) * 4, dtype=np.float32)
        me.color_attributes["ao"].data.foreach_get("color", buf)
        ao = np.clip(buf.reshape(-1, 4)[:, :3].mean(axis=1), 0, 1).astype(np.float64)
    except Exception as exc:
        print("WARNING: AO bake failed:", exc)
    bpy.data.objects.remove(gob, do_unlink=True)
    return ob, me, ao


_prev_mat = None


def preview_material():
    global _prev_mat
    if _prev_mat:
        return _prev_mat
    mat = bpy.data.materials.new("veh_preview")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UV"

    def tex(name):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images[name]
        n.interpolation = "Linear"
        nt.links.new(uvn.outputs["UV"], n.inputs["Vector"])
        return n
    ta, tn, to = tex("atlas_albedo"), tex("atlas_normal"), tex("atlas_orm")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    tint = nt.nodes.new("ShaderNodeAttribute")
    tint.attribute_name = "Tint"
    ao = nt.nodes.new("ShaderNodeAttribute")
    ao.attribute_name = "Col"
    mix1 = nt.nodes.new("ShaderNodeMix")
    mix1.data_type = "RGBA"
    mix1.blend_type = "MIX"
    mix1.inputs[6].default_value = (1, 1, 1, 1)
    nt.links.new(sep.outputs["Red"], mix1.inputs[0])
    nt.links.new(tint.outputs["Color"], mix1.inputs[7])
    mul1 = nt.nodes.new("ShaderNodeMix")
    mul1.data_type = "RGBA"
    mul1.blend_type = "MULTIPLY"
    mul1.inputs[0].default_value = 1.0
    nt.links.new(ta.outputs["Color"], mul1.inputs[6])
    nt.links.new(mix1.outputs[2], mul1.inputs[7])
    mul2 = nt.nodes.new("ShaderNodeMix")
    mul2.data_type = "RGBA"
    mul2.blend_type = "MULTIPLY"
    mul2.inputs[0].default_value = 1.0
    nt.links.new(mul1.outputs[2], mul2.inputs[6])
    nt.links.new(ao.outputs["Color"], mul2.inputs[7])
    nt.links.new((ta if "a" in os.environ.get("DBG", "") else mul2).outputs["Color" if "a" in os.environ.get("DBG", "") else 2], bsdf.inputs["Base Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.uv_map = "UV"
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    if "n" not in os.environ.get("DBG", ""):
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    _prev_mat = mat
    return mat


def make_blender_images(A, N, O):
    def mk(name, arr, cs, flip_g=False):
        a = arr.copy()
        if flip_g:
            a[..., 1] = 1 - a[..., 1]
        img = bpy.data.images.new(name, ATLAS, ATLAS, alpha=False)
        buf = np.ones((ATLAS, ATLAS, 4), dtype=np.float32)
        buf[..., :3] = np.flipud(a)
        img.colorspace_settings.name = cs
        img.pixels.foreach_set(buf.ravel())
        img.update()
        print("  img", name, np.mean(np.array(img.pixels[:4096])), flush=True)
    mk("atlas_albedo", A, "sRGB")
    mk("atlas_normal", N, "Non-Color", True)
    mk("atlas_orm", O, "Non-Color")


def build_asset(m, tint_preview):
    P, fn, cnormal, corners, group_of, cuv = finalize(m)
    ob, me, ao = bake_ao(m, P, corners)
    gsum = np.bincount(group_of, weights=ao)
    gcnt = np.bincount(group_of)
    ao = (gsum / gcnt)[group_of]
    cf = np.array([c[0] for c in corners])
    cv = np.array([c[1] for c in corners])
    pos = P[cv]
    msk = np.array([SURF[s][3] for _, s, _ in m.F])
    h = np.clip((pos[:, 1] - 0.25) / 0.55, 0, 1)
    grime = 0.80 + 0.20 * h * h * (3 - 2 * h)
    var = 1.0 + 0.04 * noise3(pos, 5, 2.3) + 0.025 * noise3(pos, 9, 9.0)
    occ = np.clip((AO_FLOOR + (1 - AO_FLOOR) * ao ** 1.1) * grime * var, 0, 1)
    print('  occ mean', occ.mean(), 'ao mean', ao.mean(), flush=True)
    aob = np.clip(np.round(occ * 255), 0, 255).astype(np.int64)
    qn = np.clip(np.round(cnormal * 127), -127, 127).astype(np.int64)
    uq = np.clip(np.round(cuv * 65535), 0, 65535).astype(np.int64)
    vmap = {}
    out_pos, out_nor, out_ao, out_uv, out_mask, indices = [], [], [], [], [], []
    ci = 0
    for fi, (idx, _, _) in enumerate(m.F):
        ids = []
        for vi in idx:
            key = (vi, tuple(qn[ci]), tuple(uq[ci]), int(aob[ci]), int(msk[fi]))
            j = vmap.get(key)
            if j is None:
                j = len(out_pos)
                vmap[key] = j
                gp = P[vi]
                out_pos.append((int(round(gp[0] * SCALE)), int(round(gp[1] * SCALE)), int(round(gp[2] * SCALE))))
                out_nor.append(tuple(int(x) for x in qn[ci]))
                out_ao.append(int(aob[ci]))
                out_uv.append((int(uq[ci][0]), int(uq[ci][1])))
                out_mask.append(int(msk[fi]))
            ids.append(j)
            ci += 1
        for t in range(1, len(ids) - 1):
            indices.extend((ids[0], ids[t], ids[t + 1]))
    nv, nt = len(out_pos), len(indices) // 3
    assert nv < 65536
    blob = b"".join([
        struct.pack("<%dh" % (nv * 3), *[c for p in out_pos for c in p]),
        struct.pack("<%db" % (nv * 3), *[c for p in out_nor for c in p]),
        struct.pack("<%dB" % nv, *out_ao),
        struct.pack("<%dB" % nv, *out_mask),
        struct.pack("<%dH" % (nv * 2), *[c for p in out_uv for c in p]),
        struct.pack("<%dH" % len(indices), *indices),
    ])
    # ---- preview attributes
    nc = len(corners)
    uvl = me.uv_layers.new(name="UV")
    uvb = np.stack([cuv[:, 0], 1 - cuv[:, 1]], axis=1).astype(np.float32)
    uvl.data.foreach_set("uv", uvb.ravel())
    cattr = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    cb = np.ones((nc, 4), dtype=np.float32)
    cb[:, :3] = occ[:, None]
    cattr.data.foreach_set("color", cb.ravel())
    tattr = me.color_attributes.new("Tint", "FLOAT_COLOR", "CORNER")
    tb = np.ones((nc, 4), dtype=np.float32)
    for k in (1, 2):
        sel = msk[cf] == k
        tb[sel, :3] = np.array(tint_preview[k - 1])
    tattr.data.foreach_set("color", tb.ravel())
    if os.environ.get("DBG"):
        img = bpy.data.images["atlas_albedo"]
        px = np.array(img.pixels[:]).reshape(ATLAS, ATLAS, 4)
        for fi in (10, 100, 200, 300):
            u, v = uvb[fi * 4 % len(uvb)]
            print("  sample", fi, u, v, px[int(v * (ATLAS - 1)), int(u * (ATLAS - 1))], flush=True)
        for nm in ("top_paint", "side_sedan", "sw_paint"):
            x0, y0, w, h = TILES[nm].arect
            cx, cy = x0 + w // 2, y0 + h // 2
            print("  tile", nm, TILES[nm].arect, px[ATLAS - 1 - cy, cx], flush=True)
        print("  uv range", uvb.min(axis=0), uvb.max(axis=0), "len", len(uvb), "loops", len(me.loops), flush=True)
    me.materials.append(preview_material())
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
    cn = [(n[0], -n[2], n[1]) for n in cnormal]
    me.normals_split_custom_set(cn)
    me.update()
    info = {"verts": nv, "tris": nt, "b64": base64.b64encode(blob).decode("ascii"), "bbox": (P.min(axis=0), P.max(axis=0))}
    return ob, info


# ----------------------------------------------------------------------------------------------
# previews
# ----------------------------------------------------------------------------------------------
def setup_studio():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
        sc.view_settings.exposure = -0.3
    except Exception:
        pass
    sc.render.resolution_x = 900
    sc.render.resolution_y = 506
    sc.render.resolution_percentage = int(os.environ.get("RES", "100"))
    sc.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("studio")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    cam_bg = nt.nodes.new("ShaderNodeBackground")
    cam_bg.inputs[0].default_value = (0.20, 0.215, 0.235, 1)
    env_bg = nt.nodes.new("ShaderNodeBackground")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    mapr = nt.nodes.new("ShaderNodeMapRange")
    mapr.inputs[1].default_value = -1.0
    mapr.inputs[2].default_value = 1.0
    nt.links.new(geo.outputs["Incoming"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mapr.inputs[0])
    nt.links.new(mapr.outputs[0], ramp.inputs[0])
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (0.10, 0.10, 0.10, 1)
    els[1].position = 1.0
    els[1].color = (0.75, 0.88, 1.15, 1)
    e = els.new(0.5)
    e.color = (0.45, 0.47, 0.5, 1)
    e = els.new(0.46)
    e.color = (0.20, 0.20, 0.2, 1)
    nt.links.new(ramp.outputs[0], env_bg.inputs[0])
    env_bg.inputs[1].default_value = 1.1
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(env_bg.outputs[0], mix.inputs[1])
    nt.links.new(cam_bg.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    sc.world = world
    gm = bpy.data.meshes.new("road")
    gm.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
    g = bpy.data.objects.new("road", gm)
    sc.collection.objects.link(g)
    mat = bpy.data.materials.new("asphalt")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.045, 0.045, 0.05, 1)
    b.inputs["Roughness"].default_value = 0.9
    gm.materials.append(mat)


def add_area(name, loc, target, size, power, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.size = size
    ld.energy = power
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def render_previews(kind, info):
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    sc = bpy.context.scene
    setup_studio()
    lo, hi = info["bbox"]
    ctr = Vector(((lo[0] + hi[0]) / 2, -(lo[2] + hi[2]) / 2, (lo[1] + hi[1]) / 2))
    size = max(hi[2] - lo[2], (hi[0] - lo[0]) * 1.6)
    R = size
    add_area("key", ctr + Vector((-0.8 * R, -1.1 * R, 1.2 * R)), ctr, R * 1.3, 90 * R * R)
    add_area("fill", ctr + Vector((1.3 * R, 0.6 * R, 0.7 * R)), ctr, R * 1.6, 35 * R * R, (0.85, 0.92, 1.0))
    add_area("top", ctr + Vector((0, 0, 1.8 * R)), ctr, R * 2.2, 40 * R * R)
    cd = bpy.data.cameras.new("cam")
    cd.lens = 42
    cd.clip_end = 300
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    h = (hi[1] - lo[1])
    dist = max(size * 1.15, 4.0) * 1.35
    views = {"": Vector((-0.72, 0.68, 0.34)), "_rear": Vector((0.70, -0.70, 0.32))}
    if os.environ.get("EXTRA_VIEWS"):
        views["_side"] = Vector((-1.0, 0.0, 0.12))
        views["_front"] = Vector((0.0, 1.0, 0.12))
    for suffix, dvec in views.items():
        cam.location = ctr + dvec.normalized() * dist
        cam.rotation_euler = (ctr + Vector((0, 0, -h * 0.05)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(PREVIEW_DIR, f"vehicle_{kind}{suffix}.png")
        bpy.ops.render.render(write_still=True)


def contact_sheet(kinds):
    tw, th = 450, 253
    tiles = []
    for suffix in ("", "_rear"):
        for k in kinds:
            path = os.path.join(PREVIEW_DIR, f"vehicle_{k}{suffix}.png")
            img = bpy.data.images.load(path)
            w, h = img.size
            buf = np.zeros(w * h * 4, dtype=np.float32)
            img.pixels.foreach_get(buf)
            a = buf.reshape(h, w, 4)
            a = a[: (h // th) * th, : (w // tw) * tw]
            a = a.reshape(th, a.shape[0] // th, tw, a.shape[1] // tw, 4).mean(axis=(1, 3))
            tiles.append(a)
            bpy.data.images.remove(img)
    cols, rows = 4, 4
    sheet = np.zeros((rows * th, cols * tw, 4), dtype=np.float32)
    sheet[..., 3] = 1
    sheet[..., :3] = 0.19
    n = len(kinds)
    for ti, t in enumerate(tiles):
        row_group = ti // n
        k = ti % n
        r = row_group * 2 + k // cols
        c = k % cols
        y0 = sheet.shape[0] - (r + 1) * th
        sheet[y0:y0 + th, c * tw:(c + 1) * tw] = t
    out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=False)
    out.pixels.foreach_set(sheet.ravel())
    out.filepath_raw = SHEET_PATH
    out.file_format = "PNG"
    out.save()
    print("Wrote", SHEET_PATH)


def cleanup_scene():
    sc = bpy.context.scene
    sc.world = None
    sc.camera = None
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.cameras, bpy.data.lights, bpy.data.worlds):
        for d in list(coll):
            if d.users == 0:
                coll.remove(d)


def tints():
    lin = lambda h: hex_lin(h)
    return {
        "sedan": [lin("#1f3a66")] * 2, "taxi": [lin("#f0b90b")] * 2, "police": [lin("#eef0f2")] * 2,
        "suv": [lin("#3b3f46")] * 2, "humvee": [(1, 1, 1)] * 2, "van": [lin("#e8e8e8")] * 2,
        "truck": [lin("#d9d9d4"), lin("#7a1d1d")], "bus": [lin("#e6e8ea")] * 2,
    }


def round_lights(lights):
    out = {}
    for k, v in lights.items():
        out[k] = [[[round(float(c), 4) for c in p] for p in q] if k in ("head", "tail") else [round(float(c), 4) for c in q] for q in v]
    return out


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t0 = time.time()
    util, ymax = pack_atlas()
    paint_all()
    A, N, O = compose_atlas()
    print(f"atlas: {util * 100:.0f}% of {ATLAS}^2 used, shelves reach y={ymax}", flush=True)
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    pngs = {}
    for nm, arr in (("albedo", A), ("normal", N), ("orm", O)):
        pngs[nm] = png_bytes(arr)
        with open(os.path.join(PREVIEW_DIR, f"vehicle_atlas_{nm}.png"), "wb") as f:
            f.write(pngs[nm])
        print(f"  atlas {nm}: {len(pngs[nm]) // 1024} KB png", flush=True)
    make_blender_images(A, N, O)
    results = {}
    TT = tints()
    kinds = [k for k in ORDER if k in BUILDERS and (not ONLY or k in ONLY)]
    for kind in kinds:
        t1 = time.time()
        try:
            lods = []
            for lod in reversed(range(LODS)):       # lod 0 last: its object is the one previewed
                if lods:
                    cleanup_scene()
                m = Mesh()
                lod_lights = BUILDERS[kind](m, lod)
                ob, info = build_asset(m, TT[kind])
                lods.insert(0, info)
            lights = lod_lights
            lo, hi = info["bbox"]
            print(f"{kind}: tris {[i['tris'] for i in lods]}, {sum(len(i['b64']) for i in lods) // 1024} KB b64, "
                  f"x[{lo[0]:.2f},{hi[0]:.2f}] y[{lo[1]:.2f},{hi[1]:.2f}] z[{lo[2]:.2f},{hi[2]:.2f}]", flush=True)
            if not NO_PREVIEW:
                try:
                    render_previews(kind, info)
                except Exception:
                    traceback.print_exc()
            results[kind] = (lods, lights)
        except Exception:
            traceback.print_exc()
        finally:
            cleanup_scene()
        print(f"  ({time.time() - t1:.1f}s)", flush=True)
    if ONLY:
        print("Subset build: asset file not written.")
        return
    lines = [
        f"// Generated by tools/blender/build_vehicles.py with Blender {bpy.app.version_string}. Do not edit by hand.",
        "// Atlas: albedo (sRGB), normal (tangent), orm (R paint mask, G roughness, B metalness); v = 0 at the top row.",
        "export const VEHICLE_ATLAS = {",
    ]
    for nm in ("albedo", "normal", "orm"):
        lines.append(f"  {nm}: 'data:image/png;base64,{base64.b64encode(pngs[nm]).decode('ascii')}',")
    lines += ["};", "export const VEHICLE_ASSETS = {"]
    for kind in ORDER:
        lods, lights = results[kind]
        ls = json.dumps(round_lights(lights), separators=(",", ":"))
        ms = ", ".join("{ meta: %s, mesh: '%s' }" % (json.dumps({"verts": i["verts"], "tris": i["tris"], "scale": SCALE}, separators=(",", ":")), i["b64"])
                       for i in lods)
        lines.append(f"  {kind}: {{ lights: {ls}, lods: [{ms}] }},")
    lines += ["};", ""]
    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Wrote {OUT_JS} ({os.path.getsize(OUT_JS) // 1024} KB) in {time.time() - t0:.0f}s")
    if not NO_PREVIEW:
        try:
            contact_sheet(ORDER)
        except Exception:
            traceback.print_exc()


if __name__ == "__main__":
    main()
