# Cedar Lodge: one square mile

Status: phase 1 (ground) is built, see the end; phases 2 to 6 are not. Made 2026-12-22 by Claude Code with two independent Antigravity plans (design, technical).

![Layout](layout.jpg)

White box: today's playable area (110 x 130 m). Dashed: the main trails. The picture is a rough massing test, not the final terrain.

## What the player gets
- 1609 x 1609 m playable (1.00 sq mi), about 180 times today's area, from a lake at 2 m to a summit at 222 m.
- Ten places, the river, four plant zones, wildlife. Backdrop mountains move outwards.

| Place | Height | Look | Purpose |
|---|---|---|---|
| Cedar Lodge | 6 m | today's yard, turned 180 degrees so its lake lies south | start, close combat |
| Boathouse | 4 m | dock, canoes, reeds | shots across the water |
| Old Sawmill | 30 m | tin shed, log stacks | tight lanes |
| Hollow Creek Lodge | 42 m | dark timber hunting lodge, broadleaf woods | defend from all sides |
| Pinecrest Cabins | 80 m | four cabins on decks in dense firs | porch to porch |
| Falls Lodge | 72 m | stone lodge beside the waterfall | choke point |
| Ranger Station | 88 m | radio mast, helipad clearing | middle of the map, fast travel |
| Fire Lookout | 135 m | stilt tower, burnt trees | long views |
| Alpine Tarn | 165 m | spring, talus, stone shelter | last stop before the top |
| Eagle Crag | 222 m | bare rock, small cabin | the summit |

**River:** tarn (165 m), rapids, Cedar Falls (28 m drop beside Falls Lodge), gorge, creek past Cedar Lodge, Mirror Lake (2 m), out at the south-west. Always downhill. Three bridges. Shallow parts can be waded; deep water blocks (no swimming).

**Plants by height:** reeds, ferns and moss by the water; mixed woods and flower meadows; dense fir forest; sparse small firs, grass and lichen rock near the top.

**Animals (scenery only):** deer that graze and run, birds that flush from bushes, eagles over the ridge, fish.

## How it plays
Twelve fighters spread over a square mile would mostly walk (5.7 min across). So:
- **Valley Sweep** (main mode): your squad clears the ten places up to the summit, with fast travel between captured ones. Reuses Midtown's City Sweep.
- **Team deathmatch** stays 6 v 6 in an area of about 200 m round one place; today's Cedar Lodge match remains.
- Optional later: Summit Assault (four stages uphill), one-way ziplines.

## Measured
- Every place is reachable on slopes up to 24 degrees. Neighbours are 0.9 to 3 min apart on foot; lodge to summit 5.7 min walking, 4.0 sprinting.
- Raising the summit from about 150 to 220 m adds only half a minute, so we take the higher one (Antigravity suggested 148 m).
- The rough terrain has no cliffs at all: crags and gorge walls must be placed on purpose.
- Today's bot navigation on this area: 138 MB, routes up to 28 ms (M2). Flat arrays plus a heap: about 10 MB, median 2.5 ms, worst 18 ms.
- Terrain sight lines by simple marching: 0.4 microseconds for 150 m. 59% of random ones are blocked by hills, and today's bots would see through all of them.

## Technical decisions
| Part | Decision |
|---|---|
| Ground | 2 m height grid, 16 bit (about 1.3 MB); quadtree of one shared mesh patch with morphing; finer patch at the yard |
| World data | small set of reusable lodge and prop parts plus placement tables, not one giant model |
| Plants | placed by rule per 64 m cell from a zone map; detailed near, pictures far; grass only near the player, colour matched beyond |
| Light | height and canopy sky-light map for the whole area, today's fine light grid only inside each place; sun shadow in cascades on High, baked beyond |
| Physics | walk up to 38 degrees, slide to 52, blocked above; hills stop bullets and sight |
| Bots | flat-array grid with a heap. Antigravity's two-level pathfinder and height pyramid are only added if phones need them |
| River | one ribbon mesh with flow, depth and foam; waterfall sheet plus mist cards |

## Phases (each leaves a playable game)
1. **Ground:** full terrain, slopes, sight lines, navigation, walk to the summit, today's yard in place. No downloads.
   Gate: summit view at most 20 ms on High (M2) and 9 ms on Medium; no shots through hills in 10 000 test rays; bots reach the summit; both apps start.
2. **Forest and light:** plant zones, distant forest, shadows, cliffs. About 190 MB of extra Poly Haven scans (ask first).
3. **Water:** river, falls, bridges, bigger lake.
4. **Places:** the other nine, each with its own interior or landmark.
5. **Game:** Valley Sweep, fast travel, match areas, minimap.
6. **Animals and sound.**

## Risks
1. **The view from the summit** shows everything at once, and High already takes 18 to 22 ms. Tested in phase 1, before art is made.
2. **Phones:** memory and file size (the page is 33 MB now; limit 45 MB). Needs a real phone test after phase 1.
3. **Animals:** no free, realistic, animated deer found so far. Birds and fish can be made here; deer would be built in Blender or bought.

## Phase 1 as built
- `tools/valley/build_valley.py` (20 s, numpy + Pillow) writes `src/maps/valley_asset.js`: heights, relief, zones, trails, places, trees.
- The yard did not turn. The valley was turned 180 degrees round it instead, so its baked light, match and data are untouched: yard x = -250 - layout x, yard z = 232 - layout z.
- `src/world/valley_ground.js` draws the ground, `src/maps/lodge_valley.js` assembles it, `src/world/open_nav.js` finds routes, `src/core/physics.js` has the slope, wading and hill rules.
- Free Roam mode: squad of two, light patrols, ten places to find. Invisible yard walls are lifted there and stand again in team deathmatch.
- Measured (M2, 1600 x 900): summit view 10.1 ms High, 4.1 ms Medium. 10 000 rays: 4 graze a crest by under 2 cm, none wrongly blocked. No steep slope could be climbed in 150 tries. All 45 routes between places work, median 8 ms, worst 191 ms on a first search across the map. Four of four bots walked from the yard to the summit in 4 min 20 s.
- Still plain: dry river bed (phase 3), empty places (phase 4), sparse undergrowth (phase 2). Hills shade the ground but not yet trees and soldiers.

## Phase 2 as built

- 20,000 trees in the play area (11,000 before), pines taking over above 120 m; 7,000 more on the rim.
- `src/world/undergrowth.js`: ferns, nettles, shrubs, flowers and heath round the camera (60 m on High), one draw call. Kinds follow height, meadow and distance to water, in 17 m patches. Pictures: `bake_scan_cards.py -- wild` + `tools/pack_wild.py`.
- `src/world/wild_props.js`: about 850 cliff faces and outcrops, 420 boulders, fallen trunks, stumps and dead branches, placed by rule from the ground. Boulders, trunks and stumps have collision boxes. Cliff scans have none: they stand where nobody can climb, and bullets hit the ground behind them.
- `src/world/hill_shade.js`: the height up to which the hills' shadow reaches, computed at load (4 m grid) and applied to the sun on every lit material through `light_volume.js`. It replaced the baked blue channel of the zone picture. With the sun at 46 degrees only about 2% of the valley is in hill shade.
- Leaf litter, lichen detail on near rock, and an undergrowth tone for distant forest floor in `valley_ground.js`.
- Measured on the M2, 1600x900: High 9-15 ms (summit 11), Medium 5-8, Low 2-9, Ultra 13-25. File 42.5 MB (limit 45).
- Still plain: dry river (phase 3), empty places and bare summit (phase 4), grass ends 36 m from the eye.
