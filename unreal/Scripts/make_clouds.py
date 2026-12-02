"""Generates SourceAssets/textures/sky_clouds.png: a tileable cloud-coverage texture for the cheap sky-dome clouds.

Spectral (1/f^beta) noise from an inverse FFT tiles seamlessly. R = coverage (soft-thresholded),
G = a second, finer octave used for cloud shading. Deterministic (fixed seed), so rebuilds are identical.
Run: python3 Scripts/make_clouds.py   (rebuild.sh runs it before the map build)
"""
import os
import struct
import sys
import zlib

import numpy as np

SIZE = 1024
SEED = 1729
COVERAGE_LOW, COVERAGE_HIGH = 0.50, 0.66     # noise values mapped to clear sky .. full cloud
SPECTRAL_BETA = 3.8                          # higher = softer, larger cloud shapes
EDGE_BETA, EDGE_MIX = 2.5, 0.3               # finer octave mixed in for billowy edges

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SourceAssets", "textures", "sky_clouds.png")


def spectral_noise(size, beta, rng):
    fx = np.fft.fftfreq(size)[:, None]
    fy = np.fft.fftfreq(size)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    amp = 1.0 / np.power(f, beta * 0.5)
    amp[0, 0] = 0.0
    phase = rng.uniform(0.0, 2.0 * np.pi, (size, size))
    field = np.real(np.fft.ifft2(amp * np.exp(1j * phase)))
    field -= field.min()
    return field / max(field.max(), 1e-9)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def write_png_rgb(path, rgb_u8):
    h, w, _ = rgb_u8.shape
    raw = np.zeros((h, w * 3 + 1), dtype=np.uint8)
    raw[:, 1:] = rgb_u8.reshape(h, w * 3)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw.tobytes(), 6)))
        f.write(chunk(b"IEND", b""))


def main():
    if not os.path.isdir(os.path.dirname(OUT)):
        sys.exit(f"Missing {os.path.dirname(OUT)}: run Scripts/export_assets.py first.")
    rng = np.random.default_rng(SEED)
    base = spectral_noise(SIZE, SPECTRAL_BETA, rng)
    edges = spectral_noise(SIZE, EDGE_BETA, rng)
    coverage = smoothstep(COVERAGE_LOW, COVERAGE_HIGH, base * (1.0 - EDGE_MIX) + edges * EDGE_MIX)
    detail = spectral_noise(SIZE, 3.0, rng)
    rgb = np.stack([coverage, detail, np.zeros_like(coverage)], axis=-1)
    write_png_rgb(OUT, (np.clip(rgb, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
    print(f"CLOUDS_OK {OUT} coverage_mean={coverage.mean():.3f}")


if __name__ == "__main__":
    main()
