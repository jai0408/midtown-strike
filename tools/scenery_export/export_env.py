"""Export Cedar Lodge terrain splat/detail layers and water maps for UE 5.8."""
import base64
import math
import os
import struct
import numpy as np


def _decode_raw_or_uri(val, decode_bytes_fn, tmp_dir, tag):
    if val.startswith("data:"):
        val = val.split(",", 1)[1]
    return decode_bytes_fn(base64.b64decode(val), tmp_dir, tag)


def _sample_height_grid(hdict, x, z):
    n = hdict["n"]
    vals = np.frombuffer(base64.b64decode(hdict["data"]), dtype="<f4").reshape(n, n)
    inv = (n - 1) / hdict["size"]
    fx = max(0.0, min(n - 1.001, (x - hdict["x0"]) * inv))
    fz = max(0.0, min(n - 1.001, (z - hdict["z0"]) * inv))
    i, j = int(fx), int(fz)
    u, v = fx - i, fz - j
    return float((vals[j, i] * (1 - u) + vals[j, i + 1] * u) * (1 - v) + (vals[j + 1, i] * (1 - u) + vals[j + 1, i + 1] * u) * v)


def _ripple_normals(size=256):
    # Matches midtown-strike/src/world/water.js rippleNormals()
    s = 1701

    def rng():
        nonlocal s
        s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
        return s / 4294967296.0

    waves = []
    while len(waves) < 9:
        fx = round(-9 + 18 * rng())
        fy = round(-9 + 18 * rng())
        if fx == 0 and fy == 0:
            continue
        ph = 6.2831853 * rng()
        waves.append((fx, fy, ph, 1.0 / (1.0 + math.hypot(fx, fy) * 0.55)))

    t2 = math.pi * 2.0
    k = 0.55 / 9.0
    ys, xs = np.mgrid[0:size, 0:size]
    u = xs.astype(np.float32) / size
    v = ys.astype(np.float32) / size
    gx = np.zeros_like(u)
    gy = np.zeros_like(u)
    for fx, fy, ph, a in waves:
        d = np.cos(t2 * (fx * u + fy * v) + ph) * (a * t2)
        gx += d * fx
        gy += d * fy
    gx *= k
    gy *= k
    ln = np.sqrt(gx * gx + gy * gy + 1.0)
    rgb = np.stack([(-gx / ln) * 0.5 + 0.5, (-gy / ln) * 0.5 + 0.5, (1.0 / ln) * 0.5 + 0.5], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def _water_depth_map(water_cfg, hdict, size=256):
    wy = float(water_cfg["y"])
    x0, z0 = float(water_cfg["x0"]), float(water_cfg["z0"])
    x1, z1 = float(water_cfg["x1"]), float(water_cfg["z1"])
    out = np.zeros((size, size, 3), dtype=np.uint8)
    for j in range(size):
        z = z0 + ((j + 0.5) / size) * (z1 - z0)
        for i in range(size):
            x = x0 + ((i + 0.5) / size) * (x1 - x0)
            d = max(0.0, min(1.0, (wy - _sample_height_grid(hdict, x, z)) / 5.0))
            v = int(round(d * 255.0))
            out[j, i] = (v, v, v)
    return out


def export_environment_maps(lodge_data, decode_bytes_fn, save_png_fn, tex_dir, tmp_dir):
    cnt = 0
    tl = lodge_data.get("terrainLayers")
    if tl:
        splat = _decode_raw_or_uri(tl["splat"], decode_bytes_fn, tmp_dir, "tl_splat")
        save_png_fn(os.path.join(tex_dir, "terrain_splat.png"), splat)
        cnt += 1
        for layer in tl["layers"]:
            nm = layer["name"]
            alb = _decode_raw_or_uri(layer["albedo"], decode_bytes_fn, tmp_dir, f"tl_{nm}_a")
            nrm = _decode_raw_or_uri(layer["normal"], decode_bytes_fn, tmp_dir, f"tl_{nm}_n")
            save_png_fn(os.path.join(tex_dir, f"tl_{nm}_albedo.png"), alb[..., :3])
            save_png_fn(os.path.join(tex_dir, f"tl_{nm}_normal.png"), nrm[..., :3])
            cnt += 2
    save_png_fn(os.path.join(tex_dir, "water_ripple_normal.png"), _ripple_normals(256))
    save_png_fn(os.path.join(tex_dir, "water_depth.png"), _water_depth_map(lodge_data["water"], lodge_data["height"], 256))
    return cnt + 2
