# Cedar Lodge scan pipeline

Run from `midtown-strike/`. `B=/Applications/Blender.app/Contents/MacOS/Blender`; scans land in `../polyhaven_raw` (1 GB, not in git).

1. `python3 -I tools/fetch_polyhaven.py` - download and verify the CC0 scans.
2. Plants: `$B -b --factory-startup -P tools/blender/bake_scan_cards.py -- <fir|broad|laurel|under>` (four jobs), then
   `NO_PREVIEW=1 $B -b --factory-startup -P tools/blender/build_foliage.py`.
3. Props: `$B -b --factory-startup -P tools/blender/build_scan_props.py`, then `python3 -I tools/pack_props.py`.
   Undergrowth of the square mile: `bake_scan_cards.py -- wild`, then `python3 -I tools/pack_wild.py`.
4. Map: `python3 -I tools/scan_surfaces.py`, `LODGE_QUICK=1 $B -b --factory-startup -P tools/blender/build_lodge.py`,
   then always `python3 -I tools/pack_mountains.py` (relief map from `lodge_mountains.py`, scanned rock) and
   `python3 -I tools/pack_ground.py` (replaces the painted ground layers).
5. `python3 -I tools/recompress_assets.py --quiet`.
6. Bounced light, after any change to buildings, trees or terrain: `node tools/dump_lodge.mjs <dir>`,
   `$B -b --factory-startup -t 6 -P tools/blender/bake_light_volume.py -- <dir> 48`, `python3 -I tools/pack_light.py <dir>/light.npz`.
7. `npm run build`.
