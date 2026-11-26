#!/bin/zsh
# Packages CedarLodge for Mac (Development) into Build/. Usage: Scripts/package_mac.sh
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
UAT="/Users/Shared/Epic Games/UE_5.8/Engine/Build/BatchFiles/RunUAT.sh"
mkdir -p "$P/Build" "$P/Saved"
"$UAT" BuildCookRun -project="$P/CedarLodge.uproject" -platform=Mac -clientconfig=Development \
  -build -cook -stage -pak -archive -archivedirectory="$P/Build" \
  -map=/Game/Maps/L_CedarLodge -nop4 -utf8output -unattended > "$P/Saved/package.log" 2>&1
RC=$?
grep -E "BUILD SUCCESSFUL|Error:|Warning:|AutomationTool exiting" "$P/Saved/package.log" | tail -25
if [ $RC -eq 0 ]; then
  find "$P/Build" -maxdepth 3 -name "*.app" -exec du -sh {} +
fi
exit $RC
