#!/bin/zsh
# Packages CedarLodge for Android (arm64, Vulkan, ASTC textures) into Build/Android/*.apk.
# Usage: Scripts/package_android.sh            build + cook + package
#        Scripts/package_android.sh install    ...then install on the USB-connected phone with adb
# Toolchain (versions from UE_5.8/Engine/Config/Android/Android_SDK.json): NDK 27.2.12479018, platform android-36,
# build-tools 36.0.0, cmake 3.22.1, JDK 21 (Homebrew openjdk@21). Override the paths below with env vars if needed.
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
UAT="/Users/Shared/Epic Games/UE_5.8/Engine/Build/BatchFiles/RunUAT.sh"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
export NDKROOT="${NDKROOT:-$ANDROID_HOME/ndk/27.2.12479018}"
export NDK_ROOT="$NDKROOT"
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home}"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
ADB="$ANDROID_HOME/platform-tools/adb"

for need in "$NDKROOT/source.properties" "$JAVA_HOME/bin/java" "$ANDROID_HOME/platforms/android-36" "$ADB"; do
  if [ ! -e "$need" ]; then
    echo "Error: missing $need (install the Android toolchain first; see the header of this script)"
    exit 1
  fi
done

mkdir -p "$P/Build/Android" "$P/Saved"
# -MaxParallelActions keeps the 8 GB Mac out of swap while compiling; ASTC is the S25 Ultra's native format.
"$UAT" BuildCookRun -project="$P/CedarLodge.uproject" -platform=Android -cookflavor=ASTC -clientconfig=Development \
  -build -cook -stage -pak -package -archive -archivedirectory="$P/Build/Android" \
  -map=/Game/Maps/L_CedarLodge -nop4 -utf8output -unattended -MaxParallelActions=2 > "$P/Saved/package_android.log" 2>&1
RC=$?
grep -E "BUILD SUCCESSFUL|Error:|AutomationTool exiting" "$P/Saved/package_android.log" | tail -25
if [ $RC -ne 0 ]; then
  echo "ANDROID_PACKAGE_FAIL rc=$RC (full log: Saved/package_android.log)"
  exit $RC
fi

APK=$(find "$P/Build/Android" -name "*.apk" -size +0c | head -n 1)
if [ -z "$APK" ]; then
  echo "Error: no APK found under Build/Android"
  exit 1
fi
ls -lh "$APK"
echo "ANDROID_PACKAGE_OK $APK"

if [ "${1:-}" = "install" ]; then
  if ! "$ADB" get-state >/dev/null 2>&1; then
    echo "Error: no phone found by adb. Plug the S25 Ultra in by USB, enable USB debugging, and accept the prompt on the phone."
    exit 1
  fi
  "$ADB" install -r "$APK" || exit 1
  echo "ANDROID_INSTALL_OK"
fi
