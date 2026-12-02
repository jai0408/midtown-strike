#!/bin/zsh
# Captures the reference views in a visible Metal editor via the env-gated startup hook. Usage: capture.sh <run_tag>
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
E="/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac"
TAG="${1:-latest}"
caffeinate -u -t 5 >/dev/null 2>&1
CEDAR_CAPTURE=1 CAPTURE_RUN="$TAG" caffeinate -dims timeout 2400 "$E/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$P/CedarLodge.uproject" \
  -nop4 -nosplash -nocrashreports -stdout -LogCmds="LogPython Verbose" > "$P/Saved/capture.log" 2>&1
grep -E "CEDAR|CAPTURE_OK|Traceback|Error: " "$P/Saved/capture.log" | grep -v "LogInit\|LogHttp" | head -20
ls -la "$P/Saved/Captures/$TAG"
if grep -q "Failed to compile Material" "$P/Saved/capture.log"; then
  echo "CAPTURE_FAIL a material failed to compile (it would render as default material or nothing):"
  grep -A1 "Failed to compile Material" "$P/Saved/capture.log" | head -6
  exit 1
fi
grep -q CAPTURE_OK "$P/Saved/capture.log"
