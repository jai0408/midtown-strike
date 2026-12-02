#!/bin/zsh
# Re-imports and retargets the Mixamo prone clips (Scripts/import_prone_anims.py) from a clean slate.
# Generated folders are removed on disk first: delete_asset is unreliable inside commandlets.
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
E="/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac"
rm -rf "$P/Content/CedarLodge/Mixamo" "$P/Content/Characters/Mannequins/Anims/Rifle/Prone" "$P/Content/Characters/Mannequins/Anims/Pistol/Prone"
timeout 1500 "$E/UnrealEditor-Cmd" "$P/CedarLodge.uproject" -run=pythonscript -script="$P/Scripts/import_prone_anims.py" \
  -unattended -nop4 -nosplash -nocrashreports -stdout > "$P/Saved/prone_import.log" 2>&1
grep -E "LogPython: (Warning: CEDAR_PRONE|Error)" "$P/Saved/prone_import.log" | grep -v LogInit | sed 's/.*CEDAR_PRONE //' | head -20
grep -q PRONE_IMPORT_OK "$P/Saved/prone_import.log"
