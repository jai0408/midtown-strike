#!/bin/zsh
# Copy generated art into the Godot project (godot/assets is gitignored; rerun after rebuilding art).
# Sources:
#   tools/blender/glb/*.glb             (Blender scripts in tools/blender)
#   src/chars/soldier2_asset.js         (procedural soldier GLB, base64; tools/build_soldier2_glb.mjs)
#   tools/scenery_export/out/           (scenery + foliage glTF, manifests, textures; Blender: tools/scenery_export/export_assets.py)
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
GLB="$REPO/tools/blender/glb"
SRC_ASSETS="$REPO/tools/scenery_export/out"
OUT="$REPO/godot/assets"
DATA="$REPO/godot/data"

mkdir -p "$OUT/weapons" "$OUT/foliage/textures" "$DATA"

# Godot 4.7 cannot import KHR_mesh_quantization, so the web-optimised GLBs are expanded first.
for f in lodge.glb lodge_props.glb; do
  [[ -f "$GLB/$f" ]] || { echo "missing $GLB/$f (run the Blender build scripts)"; exit 1; }
  npx -y @gltf-transform/cli@4 dequantize "$GLB/$f" "$OUT/$f" >/dev/null
done
# Godot's JPEG decoder rejects some weapon textures, so every embedded image is rewritten as PNG.
for f in m4 m1911 ksr29 sword; do
  [[ -f "$GLB/$f.glb" ]] && python3 "$REPO/tools/glb_images_to_png.py" "$GLB/$f.glb" "$OUT/weapons/$f.glb"
done
# grip / muzzle / sight points per weapon (metres, -Z forward), committed under godot/data
[[ -f "$GLB/points.json" ]] && cp "$GLB/points.json" "$DATA/weapon_points.json"

node -e '
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
const m = src.match(/export const SOLDIER2_GLB = \x27([A-Za-z0-9+\/=]+)\x27/);
if (!m) { console.error("SOLDIER2_GLB not found"); process.exit(1); }
fs.writeFileSync(process.argv[2], Buffer.from(m[1], "base64"));
' "$REPO/src/chars/soldier2_asset.js" "$OUT/soldier.glb"

if [[ -d "$SRC_ASSETS" ]]; then
  cp "$SRC_ASSETS/lodge_foliage.gltf" "$SRC_ASSETS/lodge_foliage.bin" "$OUT/foliage/"
  cp "$SRC_ASSETS"/textures/fol_*.png "$SRC_ASSETS"/textures/rock_*.png "$OUT/foliage/textures/" 2>/dev/null || true
  # PBR scenery (buildings, terrain, hillside, mountains with UVs) and every game texture it uses
  mkdir -p "$OUT/scenery/textures"
  cp "$SRC_ASSETS/lodge_scenery.gltf" "$SRC_ASSETS/lodge_scenery.bin" "$OUT/scenery/"
  cp "$SRC_ASSETS"/textures/*.png "$OUT/scenery/textures/"
  for f in lodge_data.json cover_points.json foliage_manifest.json scenery_manifest.json; do
    cp "$SRC_ASSETS/$f" "$DATA/$f"
  done
else
  echo "note: $SRC_ASSETS not found; run Blender -b --python tools/scenery_export/export_assets.py first. Using the committed godot/data JSON; scenery and foliage meshes skipped"
fi

echo "synced into $OUT"
ls -la "$OUT" "$OUT/weapons"
