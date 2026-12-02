#!/bin/zsh
# Runs an automated PIE playtest in a visible Metal editor via the env-gated startup hook. Usage: Scripts/playtest.sh
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
E="/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac"
caffeinate -u -t 5 >/dev/null 2>&1
CEDAR_PLAYTEST=1 caffeinate -dims timeout 900 "$E/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$P/CedarLodge.uproject" \
  -nop4 -nosplash -nocrashreports -stdout -LogCmds="LogPython Verbose" > "$P/Saved/playtest.log" 2>&1
grep -E "CEDAR|PLAYTEST_OK|PLAYTEST_FAIL|Traceback|Error: " "$P/Saved/playtest.log" | grep -v "LogInit\|LogHttp" | head -30
ls -la "$P/Saved/Captures/playtest"
grep -q PLAYTEST_OK "$P/Saved/playtest.log"
