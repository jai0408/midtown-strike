#!/bin/zsh
# Packages CedarLodge for Mac (Development) into Build/CedarLodge.app from StagedBuilds. Usage: Scripts/package_mac.sh
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
UAT="/Users/Shared/Epic Games/UE_5.8/Engine/Build/BatchFiles/RunUAT.sh"
mkdir -p "$P/Build" "$P/Saved"
"$UAT" BuildCookRun -project="$P/CedarLodge.uproject" -platform=Mac -clientconfig=Development \
  -build -cook -stage -pak -archive -archivedirectory="$P/Build" \
  -map=/Game/Maps/L_CedarLodge -nop4 -utf8output -unattended > "$P/Saved/package.log" 2>&1
RC=$?
grep -E "BUILD SUCCESSFUL|Error:|Warning:|AutomationTool exiting" "$P/Saved/package.log" | tail -25
if [ $RC -ne 0 ]; then
  exit $RC
fi

STAGED_APP="$P/Saved/StagedBuilds/Mac/CedarLodge.app"
DEST_APP="$P/Build/CedarLodge.app"
if [ ! -d "$STAGED_APP" ]; then
  echo "Error: staged app not found at $STAGED_APP"
  exit 1
fi

rm -rf "$DEST_APP"
ditto "$STAGED_APP" "$DEST_APP" || exit 1

PAKS_DIR="$DEST_APP/Contents/UE/CedarLodge/Content/Paks"
MAIN_PAK="$PAKS_DIR/CedarLodge-Mac.pak"
if [ ! -s "$MAIN_PAK" ]; then
  FOUND_PAK=$(find "$PAKS_DIR" -maxdepth 1 -name "*.pak" -size +0c 2>/dev/null | head -n 1)
  if [ -z "$FOUND_PAK" ]; then
    echo "Error: no non-empty .pak found in $PAKS_DIR"
    exit 1
  fi
fi

du -sh "$DEST_APP"
ls -lh "$PAKS_DIR"/*.pak
echo "Launch with: open \"$DEST_APP\""
exit 0
