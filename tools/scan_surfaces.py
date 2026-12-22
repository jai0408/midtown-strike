#!/usr/bin/env python3
"""
Cuts the building surfaces of Cedar Lodge out of the Poly Haven scans, laid out like the painted textures they replace
(same planks / shingle rows per tile, grain in the same direction), for tools/blender/build_lodge.py.

  python3 -I tools/scan_surfaces.py      -> ../polyhaven_raw/surfaces/<name>_{alb,nrm,orm}.png
"""
import glob
import os

import numpy as np
from PIL import Image

RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'polyhaven_raw')
OUT = os.path.join(RAW, 'surfaces')


def load(asset):
    def read(kind):
        path, = glob.glob(os.path.join(RAW, 'textures', asset, f'*_{kind}*_2k.jpg'))
        return np.asarray(Image.open(path).convert('RGB'), np.float32) / 255
    return np.concatenate([read('diff'), read('nor_gl'), read('arm')], 2)     # 9 channels, cut together


def resize(a, w, h):
    return np.stack([np.asarray(Image.fromarray(a[..., k]).resize((w, h), Image.LANCZOS)) for k in range(a.shape[2])], 2)


def wrap_x(a, blend):
    """Makes columns tile: the last `blend` columns cross-fade into what precedes the first ones."""
    n = a.shape[1] - blend
    t = np.linspace(0, 1, blend)[None, :, None]
    out = a[:, :n].copy()
    out[:, :blend] = a[:, n:] * (1 - t) + out[:, :blend] * t
    return out


def seam(a, near, reach=24):
    """Row of the dark joint closest to `near`."""
    rows = a[..., :3].mean((1, 2))
    lo = max(near - reach, 0)
    return lo + int(rows[lo:near + reach].argmin())


def planks():
    a = load('weathered_brown_planks')
    y0, y1 = seam(a, 235), seam(a, 1026)
    return resize(wrap_x(a[y0:y1, 100:1240], 160), 1024, 1024)          # five boards, grain along x


def log():
    a = load('wood_trunk_wall')
    strips = [a[:, int(c * 4.096) - 115:int(c * 4.096) + 115] for c in (245, 317, 389, 104)]
    fade = 60
    t = np.linspace(0, 1, fade)[None, :, None]
    row = strips[0]
    for s in strips[1:]:
        row = np.concatenate([row[:, :-fade], row[:, -fade:] * (1 - t) + s[:, :fade] * t, s[:, fade:]], 1)
    return resize(wrap_x(row, fade), 1024, 1024)                        # grain along y, boards melted into one trunk


def shingle():
    a = load('grey_roof_01')
    rows = a[..., :3].mean((1, 2))
    rows = rows - rows.mean()
    lag = 60 + int(np.argmax([np.dot(rows[:-k], rows[k:]) for k in range(60, 100)]))
    y0 = seam(a, 600, lag // 2)
    y1 = seam(a, y0 + 8 * lag, 12)
    print('shingle course', lag, 'px')
    return resize(wrap_x(a[y0:y1, 300:300 + (y1 - y0) + 60], 60), 1024, 1024)   # eight courses


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, a in (('planks', planks()), ('log', log()), ('shingle', shingle()), ('rock', resize(load('rock_face_03'), 1024, 1024))):
        for k, part in enumerate(('alb', 'nrm', 'orm')):
            Image.fromarray(np.round(np.clip(a[..., k * 3:k * 3 + 3], 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, f'{name}_{part}.png'))
        print(name, 'mean', a[..., :3].mean((0, 1)).round(2))


if __name__ == '__main__':
    main()
