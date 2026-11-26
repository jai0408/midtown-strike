#!/bin/zsh
# Benchmarks the packaged Mac build using Unreal's CSV profiler and prints FPS/frame-time summary.
set -u
P="$(cd "$(dirname "$0")/.." && pwd)"
APP="$P/Build/CedarLodge.app"
if [ ! -d "$APP" ]; then
  echo "Error: packaged app not found at $APP"
  exit 1
fi

STAMP_FILE="/tmp/cedar_bench_ts_$$"
touch "$STAMP_FILE"

open -n -a "$APP" --args -csvprofile -csvCaptureFrames=450 -ExecCmds="startfpschart"

CSV_FOUND=""
PREV_SZ=-1
STABLE=0
for i in {1..75}; do
  sleep 1
  CAND=$(find \
    "$APP/Contents/UE/CedarLodge/Saved/Profiling/CSV" \
    "$HOME/Library/Application Support/Epic/CedarLodge/Saved/Profiling/CSV" \
    "$HOME/Library/Containers/com.YourCompany.CedarLodge/Data/Library/Application Support/Epic/CedarLodge/Saved/Profiling/CSV" \
    "$P/Saved/Profiling/CSV" \
    -type f -name "*.csv" -newer "$STAMP_FILE" 2>/dev/null | head -n 1)
  if [ -n "$CAND" ]; then
    SZ=$(stat -f%z "$CAND" 2>/dev/null || echo 0)
    if [ "$SZ" -gt 1024 ] && [ "$SZ" = "$PREV_SZ" ]; then
      STABLE=$((STABLE + 1))
      if [ $STABLE -ge 2 ]; then
        CSV_FOUND="$CAND"
        break
      fi
    else
      PREV_SZ="$SZ"
      STABLE=0
    fi
  fi
done

osascript -e 'tell application "CedarLodge" to quit' >/dev/null 2>&1 || true
sleep 2
pkill -f "$APP/Contents/MacOS/CedarLodge" >/dev/null 2>&1 || true
rm -f "$STAMP_FILE"

if [ -z "$CSV_FOUND" ]; then
  echo "BENCH_FAIL reason=no_csv_found_within_75s"
  exit 1
fi

python3 - "$CSV_FOUND" "$P/Saved/bench_packaged.json" << 'PY'
import csv, json, os, sys
csv.field_size_limit(10**8)

csv_path, out_json = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(csv_path, newline="")))
if len(rows) > 35:
    rows = rows[30:]

def col(names):
    if not rows:
        return []
    keys = {k.lower(): k for k in rows[0].keys() if k}
    for cand in names:
        if cand.lower() in keys:
            k = keys[cand.lower()]
            vals = []
            for r in rows:
                try:
                    v = float(r[k])
                    if v > 0.0:
                        vals.append(v)
                except (TypeError, ValueError):
                    pass
            return vals
    return []

ft = col(["FrameTime", "Frame Time"])
gt = col(["GameThreadTime", "GameThread"])
rt = col(["RenderThreadTime", "RenderThread"])
gpu = col(["GPUTime", "GPUFrameTime", "RHI/GPUTime"])
if not ft:
    print(f"BENCH_FAIL reason=no_FrameTime_column csv={csv_path}")
    sys.exit(1)

sft = sorted(ft)
avg_ms = sum(ft) / len(ft)
p50_ms = sft[len(sft) // 2]
p99_ms = sft[min(len(sft) - 1, int(len(sft) * 0.99))]
avg_fps = 1000.0 / avg_ms
p50_fps = 1000.0 / p50_ms
low1_fps = 1000.0 / p99_ms
avg_gpu = round(sum(gpu) / len(gpu), 2) if gpu else 0.0
avg_rt = round(sum(rt) / len(rt), 2) if rt else 0.0
avg_gt = round(sum(gt) / len(gt), 2) if gt else 0.0

rep = {
    "csv": csv_path,
    "frames": len(ft),
    "avg_fps": round(avg_fps, 1),
    "p50_fps": round(p50_fps, 1),
    "low1_fps": round(low1_fps, 1),
    "avg_ms": round(avg_ms, 2),
    "gpu_ms": avg_gpu,
    "rt_ms": avg_rt,
    "gt_ms": avg_gt,
}
os.makedirs(os.path.dirname(out_json), exist_ok=True)
with open(out_json, "w") as f:
    json.dump(rep, f, indent=2)
print(
    f"BENCH_OK frames={rep['frames']} avg_fps={rep['avg_fps']} p50_fps={rep['p50_fps']} "
    f"low1_fps={rep['low1_fps']} avg_ms={rep['avg_ms']} gpu_ms={avg_gpu} rt_ms={avg_rt} gt_ms={avg_gt} csv={csv_path}"
)
PY
