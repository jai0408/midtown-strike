# Midtown Strike — Godot 4.7

The Godot port of the game. It replaces the Unreal version, which needed about 60 GB of disk and was removed on 2026-12-10 (still in git history up to b689730). Godot needs about 340 MB.

Cedar Lodge team deathmatch plays end to end:
- **Teams:** you and 4 bots against 5 bots.
- **Weapons:** rifle, pistol, sniper and knife.
- **Stances:** stand, crouch and prone.
- **Bots:** they take cover, flank, suppress and hunt.
- **Screen:** HUD, kill feed and phone touch controls.

## Setup (once per machine)

```bash
brew install --cask godot                 # Godot 4.7 (adds the `godot` command)
cd midtown-strike
zsh tools/godot_sync_assets.sh            # copies the generated art into godot/assets (gitignored)
godot --headless --path godot --import    # first import + class cache
```

`tools/godot_sync_assets.sh` reads only files this repo builds. On a fresh clone, make the scenery export first (Blender, about a minute):

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b --python tools/scenery_export/export_assets.py
python3 tools/scenery_export/make_ground_masks.py && python3 tools/scenery_export/make_clouds.py
```

`tools/godot_sync_assets.sh` reads only files this repo builds:

| Art | Source |
|---|---|
| Cedar Lodge buildings and terrain | `tools/blender/glb/lodge.glb`, made by the Blender scripts. It's dequantized for Godot with `npx @gltf-transform/cli`. |
| Soldier: 25 bones, 23 clips | Decoded from `src/chars/soldier2_asset.js`, built by `tools/build_soldier2_glb.mjs`. |
| Weapons (M4, M1911, KSR-29, knife) | `tools/blender/glb/*.glb`. Their textures are re-encoded to PNG by `tools/glb_images_to_png.py`, because Godot's JPEG decoder rejects them. |
| Foliage meshes and textures | `tools/scenery_export/out/` (gitignored), made in Blender by `tools/scenery_export/export_assets.py`. |
| PBR scenery (buildings, terrain, hillside, mountains) and its 50 game textures | `tools/scenery_export/out/lodge_scenery.gltf` + `textures/`, styled by `scripts/map/lodge_look.gd` and `shaders/`. Each mesh is placed from `center_game` in `data/scenery_manifest.json`. |
| Map data (heightfield, colliders, spawns, cover points, weapon grips) | Committed in `godot/data/`, so the game loads even before the export has been run. |

None of the art is Epic content. The Unreal Mannequin, template animations and Megascans are licensed for Unreal Engine only, so the Godot version doesn't use them.

## Run

```bash
godot --path godot                        # play (click to capture the mouse, Esc releases it)
godot -e --path godot                     # open the editor
```

Desktop controls:

| Key or button | Action |
|---|---|
| WASD | Move |
| Mouse | Look |
| Left mouse button | Fire |
| Right mouse button | Aim |
| Space | Jump |
| C | Crouch |
| Z | Prone |
| R | Reload |
| Q | Swap weapon |

Phones get the touch layout ported from the Unreal version.

## Checks (headless)

```bash
godot --headless --path godot -- --autotest      # rifle kills an enemy at 10 m (prints AUTOTEST PASS/FAIL)
godot --headless --path godot -- --soak=60       # bots fight for 60 s; prints scores and how many bots moved
godot --path godot -- --capture=/tmp/shot.png --capture-delay=6            # screenshot
godot --path godot -- --cam=1.0,0.1,-1.5 --capture=/tmp/close.png         # close-up camera on the player
godot --path godot -- --touch --capture=/tmp/touch.png                     # force the phone controls on
godot --path godot -- --menu-cam --capture=/tmp/map.png                    # map only, menu camera
```

After adding a script with a new `class_name`, run `godot --headless --path godot --import` once. Godot only refreshes its class cache during an editor scan.

## Layout

| Path | What |
|---|---|
| `project.godot` | Project settings: mobile renderer, Jolt physics, input actions, landscape orientation, physics layers. |
| `scenes/main.tscn`, `scripts/game/main.gd` | Root scene. Builds the map, starts the match once the navmesh is baked, handles the debug flags. |
| `scripts/core/tuning.gd` | Autoload `Tuning`, holding every gameplay number ported from `CedarGameData.cpp`, `CedarCharacter.cpp` and `CedarTypes.h`. |
| `scripts/map/lodge_map.gd` | `LodgeMap` builds everything: terrain `HeightMapShape3D`, 534 box colliders with the web flags mapped to layers, water, sky and sun, foliage MultiMeshes with trunk colliders, spawns and hotspots, and the runtime navmesh bake. |
| `scripts/character/soldier.gd` | `Soldier`: movement, stances, jump, health and regen, hitscan with spread, falloff and headshots, and the knife. |
| `scripts/character/soldier_model.gd` | `SoldierModel`: the GLB, locomotion clip choice, weapon mount, hand IK and bone hitboxes. |
| `scripts/character/soldier_aim_rig.gd` | `SoldierAimRig` (a SkeletonModifier3D): spine and chest aim bend, and weapon placement in chest space. |
| `scripts/character/weapon_set.gd` | `WeaponSet`: loadout, ammo, fire rate, reload and swap. |
| `scripts/player/player_controller.gd` | `PlayerController`: the shoulder camera (SpringArm3D), mouse and keyboard, and the API the touch overlay calls. |
| `scripts/ai/bot_brain.gd`, `bot_cover.gd` | Bot perception, the 7-state tactics machine, aim error and settle, bursts, and cover reservation. |
| `scripts/game/tdm.gd` | The 5v5 match: spawns, scoring, respawns, timer, kill feed and shared contacts. |
| `scripts/ui/hud.gd`, `touch_overlay.gd` | HUD and phone controls. |
| `scripts/fx/fx.gd` | Tracers, muzzle flashes and impact puffs. |
| `scripts/debug/` | Screenshot capture and the autotest. |

Desktop uses the Forward+ renderer (SSAO, glow, soft shadows); Android uses the mobile renderer (`rendering_method.mobile`). The terrain and mountain shaders work on both.

Units are metres, Y is up, and -Z is forward, the same as the web build's data. The Unreal C++ used centimetres, and every number was converted.

## Not done yet

- Android export: the Godot export templates and an export preset.
- The koi pond basin, buses and phoenix props from the web map.
- Grass, the main menu, settings, the touch-layout editor and sound.
- Upper-body reload, grenade and melee layering: those clips currently play full-body.
- The Times Square map.
