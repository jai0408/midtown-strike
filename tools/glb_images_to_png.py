#!/usr/bin/env python3
"""Rewrite every embedded image in a GLB as PNG (macOS `sips` does the decoding).

Godot 4.7's libjpeg-turbo rejects some of the weapon JPEGs, so tools/godot_sync_assets.sh runs this
on the weapon GLBs. Usage: python3 tools/glb_images_to_png.py in.glb out.glb
"""
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

GLB_MAGIC = 0x46546C67
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942


def read_glb(path: Path):
    data = path.read_bytes()
    magic, _version, _length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC:
        raise ValueError(f"{path} is not a GLB file")
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if json_type != CHUNK_JSON:
        raise ValueError(f"{path}: first chunk is not JSON")
    gltf = json.loads(data[20:20 + json_len])
    bin_off = 20 + json_len
    bin_len, bin_type = struct.unpack_from("<II", data, bin_off)
    if bin_type != CHUNK_BIN:
        raise ValueError(f"{path}: second chunk is not BIN")
    return gltf, data[bin_off + 8:bin_off + 8 + bin_len]


def to_png(raw: bytes, suffix: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"in{suffix}"
        dst = Path(tmp) / "out.png"
        src.write_bytes(raw)
        subprocess.run(["sips", "-s", "format", "png", str(src), "--out", str(dst)],
                       check=True, capture_output=True)
        return dst.read_bytes()


def pad4(b: bytes, fill: bytes = b"\x00") -> bytes:
    return b + fill * ((4 - len(b) % 4) % 4)


def convert(src: Path, dst: Path) -> int:
    gltf, bin_data = read_glb(src)
    views = gltf.get("bufferViews", [])
    replaced = {}
    for img in gltf.get("images", []):
        if "bufferView" not in img or img.get("mimeType") == "image/png":
            continue
        v = views[img["bufferView"]]
        start = v.get("byteOffset", 0)
        raw = bin_data[start:start + v["byteLength"]]
        suffix = ".jpg" if img.get("mimeType") == "image/jpeg" else ".img"
        replaced[img["bufferView"]] = to_png(raw, suffix)
        img["mimeType"] = "image/png"
    out = bytearray()
    for i, v in enumerate(views):
        start = v.get("byteOffset", 0)
        chunk = replaced.get(i, bin_data[start:start + v["byteLength"]])
        while len(out) % 4:
            out.append(0)
        v["byteOffset"] = len(out)
        v["byteLength"] = len(chunk)
        out.extend(chunk)
    gltf["buffers"][0]["byteLength"] = len(out)
    json_bytes = pad4(json.dumps(gltf, separators=(",", ":")).encode(), b" ")
    bin_bytes = pad4(bytes(out))
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    dst.write_bytes(struct.pack("<III", GLB_MAGIC, 2, total)
                    + struct.pack("<II", len(json_bytes), CHUNK_JSON) + json_bytes
                    + struct.pack("<II", len(bin_bytes), CHUNK_BIN) + bin_bytes)
    return len(replaced)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: glb_images_to_png.py in.glb out.glb")
    count = convert(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"{sys.argv[1]}: {count} image(s) -> PNG")
