#!/bin/zsh
# Compiles the CedarLodge C++ module for the editor (needed before rebuild.sh reparents the player controller).
# Usage: Scripts/build_cpp.sh   (packaging builds the game target itself via BuildCookRun -build)
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
UBT="/Users/Shared/Epic Games/UE_5.8/Engine/Build/BatchFiles/Mac/Build.sh"
mkdir -p "$P/Saved"
"$UBT" CedarLodgeEditor Mac Development -Project="$P/CedarLodge.uproject" -WaitMutex -MaxParallelActions=2 \
  > "$P/Saved/build_cpp.log" 2>&1
RC=$?
grep -E "error|Error|warning: |Result: |Total execution time" "$P/Saved/build_cpp.log" | tail -25
exit $RC
