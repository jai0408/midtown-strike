#!/bin/zsh
# Rebuilds /Game/Maps/L_CedarLodge from scratch in a NullRHI commandlet.
# The map is fully generated, so the old .umap (and any external actors) is removed first:
# LevelEditorSubsystem.new_level() refuses to overwrite and delete_asset is unreliable in commandlets.
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
E="/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac"
python3 "$P/Scripts/make_clouds.py" || exit 1   # sky cloud texture (deterministic, numpy)
python3 "$P/Scripts/make_ground_masks.py" || exit 1   # forest-floor + shoreline masks for the terrain
python3 "$P/Scripts/make_cover_points.py" || exit 1  # bot cover points (SourceAssets/cover_points.json)
rm -f "$P/Content/Maps/L_CedarLodge.umap"
# Interchange will not replace weapon assets whose names changed (e.g. a source cleaned of extra parts): start clean.
rm -rf "$P/Content/CedarLodge/Weapons"
rm -rf "$P/Content/__ExternalActors__/Maps/L_CedarLodge" "$P/Content/__ExternalObjects__/Maps/L_CedarLodge"
timeout 3000 "$E/UnrealEditor-Cmd" "$P/CedarLodge.uproject" -run=pythonscript -script="$P/Scripts/ue_build.py" \
  -NullRHI -unattended -nop4 -nosplash -nocrashreports -stdout -LogCmds="LogPython Verbose" > "$P/Saved/build.log" 2>&1
grep -E "CEDAR|BUILD_OK|Traceback|Error: " "$P/Saved/build.log" | grep -v "LogInit\|LoadAsset failed" | head -30
grep -q BUILD_OK "$P/Saved/build.log"
