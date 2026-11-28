"""10-minute moving heat test for Cedar Lodge on the S25 Ultra over adb.

Cools down first (skin <= COOL_SKIN_C or COOL_MAX_S), launches the game, then walks the character around with the
on-screen sticks while sampling fps (SurfaceFlinger timestats) and temperatures every SAMPLE_S seconds.
Safety: stops and closes the game if thermal status >= ABORT_STATUS or skin >= ABORT_SKIN_C, and only injects
touches while the game window has focus. Always closes the game at the end. Writes Saved/heat_test.csv (+ _end.png).
Run: python3 -u Scripts/phone_heat_test.py   (phone on USB with debugging allowed, unlocked, game installed)
"""
import csv
import os
import re
import subprocess
import sys
import time

ADB = os.path.expanduser("~/Library/Android/sdk/platform-tools/adb")
PKG = "com.cedarlodge.game"
TEST_S, SAMPLE_S, LOAD_S = 600, 30, 35
COOL_SKIN_C, COOL_MAX_S = 36.0, 480
ABORT_STATUS, ABORT_SKIN_C = 3, 46.0
LEFT_STICK, RIGHT_STICK = (187, 895), (2153, 895)    # landscape pixels of the template's touch sticks
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Saved", "heat_test.csv")


def adb(*args, timeout=30):
    return subprocess.run([ADB, "shell", *args], capture_output=True, text=True, timeout=timeout).stdout


def thermals():
    out = adb("dumpsys", "thermalservice")
    status = int(re.search(r"Thermal Status: (\d+)", out).group(1))
    # Read the live HAL values: the "Cached temperatures" section only refreshes when the thermal status changes.
    out = out.split("Current temperatures from HAL", 1)[-1]
    def first(name):
        m = re.search(r"mValue=([\d.]+), mType=\d+, mName=%s," % name, out)
        return float(m.group(1)) if m else float("nan")
    return status, first("SKIN"), first("AP"), first("BAT")


def game_focused():
    # Plain "dumpsys window": on this Android build "dumpsys window windows" has no mCurrentFocus line.
    out = adb("dumpsys", "window")
    return "mCurrentFocus" in out and PKG in out.split("mCurrentFocus", 1)[1][:200]


def timestats():
    out = adb("dumpsys", "SurfaceFlinger", "--timestats", "-dump")
    adb("dumpsys", "SurfaceFlinger", "--timestats", "-clear")
    block = out.split(PKG, 1)[-1] if PKG in out else ""
    fps = re.search(r"averageFPS = ([\d.]+)", block)
    hist = re.search(r"present2present histogram is as below:\s*\n(.*)", block)
    buckets = {int(k): int(v) for k, v in re.findall(r"(\d+)ms=(\d+)", hist.group(1))} if hist else {}
    total = sum(buckets.values()) or 1
    slow = sum(v for k, v in buckets.items() if k >= 20)
    return (float(fps.group(1)) if fps else 0.0), total, slow, 100.0 * slow / total


def walk(seconds):
    """Hold the move stick forward in bursts and swing the camera, for roughly `seconds`."""
    end = time.time() + seconds
    turn = 1
    while time.time() < end:
        if not game_focused():
            return False
        x, y = LEFT_STICK
        adb("input", "swipe", str(x), str(y), str(x + 20), str(y - 190), "4000", timeout=15)
        x, y = RIGHT_STICK
        adb("input", "swipe", str(x), str(y), str(x + 160 * turn), str(y), "900", timeout=10)
        turn = -turn if time.time() % 3 < 1 else turn
    return True


def stop_game(reason):
    adb("am", "force-stop", PKG)
    print(f"GAME_CLOSED ({reason})", flush=True)


def main():
    t0 = time.time()
    while True:
        status, skin, ap, bat = thermals()
        if skin <= COOL_SKIN_C or time.time() - t0 > COOL_MAX_S:
            break
        adb("input", "keyevent", "KEYCODE_WAKEUP")   # counts as activity so the screen does not time out and lock
        time.sleep(20)
    print(f"COOLDOWN done after {time.time() - t0:.0f}s: status={status} skin={skin} ap={ap} bat={bat}", flush=True)

    adb("monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1")
    time.sleep(LOAD_S)
    if not game_focused():
        stop_game("game not in front after launch; is the phone unlocked?")
        sys.exit(1)
    adb("dumpsys", "SurfaceFlinger", "--timestats", "-clear", "-enable")
    rows, start, aborted = [], time.time(), None
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "avg_fps", "frames", "slow_frames", "slow_pct", "thermal_status", "skin_c", "ap_c", "bat_c"])
        while time.time() - start < TEST_S:
            if not walk(SAMPLE_S):
                aborted = "game lost focus (screen locked or app closed)"
                break
            fps, frames, slow, slow_pct = timestats()
            status, skin, ap, bat = thermals()
            row = [round(time.time() - start), fps, frames, slow, round(slow_pct, 1), status, skin, ap, bat]
            w.writerow(row); f.flush(); rows.append(row)
            print("SAMPLE " + " ".join(f"{k}={v}" for k, v in zip(
                ["t", "fps", "frames", "slow", "slow%", "status", "skin", "ap", "bat"], row)), flush=True)
            if status >= ABORT_STATUS or skin >= ABORT_SKIN_C:
                aborted = f"safety stop: thermal status {status}, skin {skin} C"
                break
    adb("dumpsys", "SurfaceFlinger", "--timestats", "-disable")
    subprocess.run([ADB, "exec-out", "screencap", "-p"], stdout=open(OUT.replace(".csv", "_end.png"), "wb"), timeout=30)
    stop_game(aborted or "test complete")
    print(f"HEAT_TEST_DONE samples={len(rows)} aborted={aborted}", flush=True)


if __name__ == "__main__":
    main()
