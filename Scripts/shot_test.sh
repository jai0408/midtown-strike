#!/bin/zsh
# In-game screenshot with UI for visual checks. Usage: Scripts/shot_test.sh <out.png> <seconds> [extra game switches...]
# Example: Scripts/shot_test.sh Saved/Review/grip.png 30 -CedarQuickStart -CedarTouch
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
E="/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac"
OUT="$1"; SECS="$2"; shift 2
rm -f "$P/Saved/Screenshots/cedar_shot.png"
caffeinate -dims timeout 400 "$E/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$P/CedarLodge.uproject" /Game/Maps/L_CedarLodge \
  -game -windowed -ResX=1600 -ResY=740 -nosplash -nop4 -unattended -nocrashreports -stdout -CedarShot="$SECS" "$@" > "$P/Saved/shot_test.log" 2>&1
if [ -s "$P/Saved/Screenshots/cedar_shot.png" ]; then cp "$P/Saved/Screenshots/cedar_shot.png" "$OUT" && echo "SHOT_OK $OUT"; else echo "SHOT_FAIL (see Saved/shot_test.log)"; exit 1; fi
