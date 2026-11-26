"""Writes Saved/unreal_api.txt: every class in the `unreal` module with its public members, for checking scripts against UE 5.8."""
import os
import unreal

out = os.path.join(unreal.Paths.project_saved_dir(), "unreal_api.txt")
lines = []
for name in sorted(dir(unreal)):
    if name.startswith("_"):
        continue
    obj = getattr(unreal, name)
    if isinstance(obj, type):
        members = [m for m in dir(obj) if not m.startswith("_")]
        lines.append(f"class {name}: " + " ".join(members))
    else:
        lines.append(f"attr {name}")
with open(out, "w") as f:
    f.write("\n".join(lines))
unreal.log_warning(f"API_DUMP_OK {out} entries={len(lines)}")
