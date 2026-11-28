#!/bin/zsh
# Runs a bots-only Team Deathmatch in the Mac editor's game mode and summarises it.
# Usage: Scripts/autoplay_test.sh [Difficulty=Normal] [Seconds=150]
# The game mode's -CedarAutoTest puts a bot in the player's seat, logs CEDAR_TEST every 15 s, then quits.
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
E="/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac"
DIFF="${1:-Normal}"
SECS="${2:-150}"
LOG="$P/Saved/autoplay_${DIFF}.log"
caffeinate -u -t 5 >/dev/null 2>&1
caffeinate -dims timeout $((SECS + 300)) "$E/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$P/CedarLodge.uproject" \
  /Game/Maps/L_CedarLodge -game -windowed -ResX=1280 -ResY=720 -nosplash -nop4 -unattended -nocrashreports \
  -CedarAutoTest="$SECS" -CedarDifficulty="$DIFF" -stdout > "$LOG" 2>&1
grep -E "CEDAR_MATCH|CEDAR_TEST|Error: |Ensure|Assertion|Fatal" "$LOG" | grep -v "LogInit\|LogHttp\|LogConfig" | tail -25
echo "kills logged: $(grep -c 'CEDAR_FEED .* \(>\|\[HEADSHOT\]\) ' "$LOG")  headshots: $(grep -c 'HEADSHOT' "$LOG")  callouts: $(grep -c 'CEDAR_FEED .*: ' "$LOG")"
grep -q "CEDAR_TEST_DONE" "$LOG"
