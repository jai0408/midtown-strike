# Claude Code Instructions: Midtown Strike Shared Workspace

> **IMPORTANT**: This repository is a **shared workspace between Claude Code and Google Antigravity**. The user switches between both assistants when usage limits expire.

## Shared Workspace Protocol

1. **At the start of every session**:
   - Always read the latest entries in `README.md` under **Session Handoff & Change Log**.
   - Check git status in `midtown-strike/` (`cd midtown-strike && git status`).
   - Note what Antigravity (or previous Claude sessions) completed and what next steps were outlined.

2. **At the end of every session / after making changes (MANDATORY)**:
   - **Update `README.md`** under **Session Handoff & Change Log** with a new entry at the top:
     - Timestamp
     - Agent: `Claude Code`
     - Git branch & commit hash
     - Summary of changes
     - Modified/added files
     - Verification/build status (`npm run build`)
     - Next steps & notes for Antigravity

---

## Project Overview

- **Game**: Midtown Strike (Third-person mobile tactical shooter in Three.js)
- **Maps**: Midtown Manhattan (open city) and Cedar Lodge (forested lakeshore)
- **Target Platforms**: Android WebView (packaged APK) and macOS (launcher app bundle)
- **Engine / Tech Stack**: Vanilla JavaScript (ES modules), Three.js (`^0.170.0`), esbuild (`^0.25.0`), Blender Python API for asset generation.

---

## Build & Run Commands

All game commands run inside `midtown-strike/`:

```bash
cd midtown-strike

# Start development server on http://localhost:8080
npm run dev

# Bundle into single HTML file (android/app/src/main/assets/game/index.html)
npm run build

# Build Android APK
npm run apk

# Build macOS app zip
npm run mac
```

---

## Workspace Layout

- `README.md`: Shared workspace documentation and Session Handoff Log.
- `midtown-strike/`: Git repository containing game source and build tools.
  - `src/`: Core engine, game modes, player/bot logic, weapons, maps, UI.
  - `tools/blender/`: Blender scripts generating soldier meshes, lodge map, foliage.
  - `android/`: Android build wrapper and SDK-less APK compiler.
  - `mac/`: Mac bundle packaging scripts.
  - `unreal/`: Unreal Engine 5.8 version (Cedar Lodge playable, Times Square next). C++ in `unreal/Source/CedarLodge`, scripts in `unreal/Scripts` (run them from `unreal/`). Heavy content is gitignored. It was the separate `cedar-lodge-ue` repo until 2026-12-02 (to be archived once PR #12 merges).
  - `anim_downloads/` (in the parent folder): animation FBX files read by the `unreal/Scripts/import_*_anims.py` scripts.
- Parent root directory (`/Users/jaikeerthanchowdarybonam/Desktop/game`):
  - Standalone raw models: `assault rifle.glb`, `hand gun.glb`, `knife.glb`, `sniper.glb`, `nuketown_from_call_of_duty_cod_warzonecodm.glb`, `modern-tactical-soldier/`.
