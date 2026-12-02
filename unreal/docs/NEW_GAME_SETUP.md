# Starting a new game from this repo

Everything in git is code, config and scripts. Heavy assets (`Content/`, `SourceAssets/`, builds, captures) are
gitignored and rebuilt by the scripts. A fresh clone needs **Unreal Engine 5.8, Blender, Python 3 and the
animations below** — nothing else.

## 1. What you get from git

| Path | What it is |
|---|---|
| `Source/CedarLodge/` | C++ gameplay: character (stances, prone crawl, first person), weapons, bots, TDM game mode, touch UI, `UCedarSoldierAnimInstance` (two-hand IK hold, no Blueprint AnimBP needed) |
| `Config/` | Engine/game/input/Android settings (Vulkan, ASTC, mobile scalability) |
| `Scripts/` | Headless build, import, retarget, package and test scripts (see `README.md` → *How it's built*) |
| `CedarLodge.uproject` | Project file (plugins enabled) |

## 2. Animations to supply (not in git)

The C++ loads clips by fixed paths under `/Game/Characters/Mannequins/Anims/`. Provide them like this:

| Set | Source | How it gets in |
|---|---|---|
| Unarmed / Rifle / Pistol locomotion, ADS, equip, reload (`MF_Rifle_*`, `MF_Pistol_*`, `MM_*`) and the Manny skeleton/meshes | UE 5.8 template resources: `/Users/Shared/Epic Games/UE_5.8/Templates/TemplateResources/High/Characters/Content/Mannequins` | Copy that folder to `Content/Characters/Mannequins` (also copy `Content/Input`, `Content/ThirdPerson` from `TP_ThirdPerson`) |
| Crouch (idle + 8 directions) | Epic's free **Game Animation Sample Project** (Fab), exported as FBX to `../anim_downloads/Animations/` (`Idle/M_Neutral_Crouch_Idle_Loop.FBX`, `Crouch/M_Neutral_Crouch_Loop_*.FBX`) | `Scripts/import_crouch_anims.py` bakes Rifle/Pistol crouch clips |
| Prone (idle, crawl F/B, turn L/R, fire, reload, crouch↔prone) | **Mixamo** (free), FBX "With Skin", 30 fps, into `../anim_downloads/`: `Prone Idle`, `Prone Forward`, `Crawl Backwards In Prone`, `Prone Left Turn`, `Prone Right Turn`, `Prone Firing Rifle`, `Prone Reloading`, `Crouch To Prone`, `Prone To Crouch Transition` | `zsh Scripts/import_prone.sh` (auto IK rigs + retarget to Manny) |
| Deaths / shooting extras (optional) | Mixamo: `Dying`, `Death From Right`, `Shoot Rifle`, `Shooting Pistol` | same folder |

## 3. Other inputs

- Weapon models: `assault rifle.glb`, `hand gun.glb`, `sniper.glb`, `knife.glb` in the workspace folder (`../..` from `unreal/`) → `Blender -b --python Scripts/decimate_weapons.py`.
- Map: generated from `../src/maps/lodge_asset.js` (this repo's web map data) by `Scripts/export_assets.py`. For a new map, replace that export with your own glTF + `lodge_data.json`.
- Megascans foliage/surfaces are optional (Fab licence forbids redistribution; add per machine via Window → Fab).

## 4. Build order on a fresh machine

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b --python Scripts/export_assets.py
/Applications/Blender.app/Contents/MacOS/Blender -b --python Scripts/decimate_weapons.py
zsh Scripts/build_cpp.sh
zsh Scripts/import_prone.sh
"/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor-Cmd" CedarLodge.uproject -run=pythonscript -script=Scripts/import_crouch_anims.py
zsh Scripts/rebuild.sh
zsh Scripts/autoplay_test.sh Normal 90
zsh Scripts/package_android.sh install
```

Scripts find inputs relative to `unreal/`: the repo root is `..`, and the workspace folder (raw `.glb` models, `anim_downloads/`) is `../..`. The one absolute path is `+StartupScripts` in `Config/DefaultEngine.ini`; update it if the repo moves.

## 5. Workspace notes

`docs/workspace/` holds snapshots of the shared-workspace files that live outside this repo
(`README.md` handoff log, `CLAUDE.md` agent instructions, `render_gallery.md`, `.claude/launch.json`).
The live copies are in `~/Desktop/game/`.
