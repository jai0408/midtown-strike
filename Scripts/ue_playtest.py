"""Automated PIE playtest: spawn pawn, simulate 8s, verify ground contact & capture screenshot."""
import glob
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unreal
import ue_common as uc

WAIT_PIE_TICKS = 240
SIM_SECONDS = 8.0
MIN_SIM_TICKS = 60
MAX_SHOT_TICKS = 180
END_PIE_TICKS = 25

_STATE = {}


def _snapshot_pngs(ss_dir):
    if not os.path.isdir(ss_dir):
        return {}
    return {p: os.path.getmtime(p) for p in glob.glob(os.path.join(ss_dir, "**", "*.png"), recursive=True)}


def _find_new_png(ss_dir, before_map):
    if not os.path.isdir(ss_dir):
        return None
    cands = []
    for p in glob.glob(os.path.join(ss_dir, "**", "*.png"), recursive=True):
        mt = os.path.getmtime(p)
        if p not in before_map or mt > before_map[p]:
            sz = os.path.getsize(p)
            if sz > 4096:
                cands.append((mt, p, sz))
    if not cands:
        return None
    cands.sort(reverse=True)
    return cands[0][1], cands[0][2]


def _tick(_dt):
    st = _STATE
    if st.get("done"):
        return
    st["phase_tick"] += 1
    lvl_sub = st["lvl_sub"]

    if st["phase"] == "wait_pie":
        pie_worlds = unreal.EditorLevelLibrary.get_pie_worlds(False) if lvl_sub.is_in_play_in_editor() else []
        if pie_worlds:
            st["pie_world"] = pie_worlds[0]
            st["phase"] = "simulate"
            st["phase_tick"] = 0
            st["t_sim_start"] = time.time()
            unreal.log_warning("CEDAR_PLAYTEST pie_started=True")
            return
        if st["phase_tick"] >= WAIT_PIE_TICKS:
            unreal.log_warning("PLAYTEST_FAIL reason=pie_start_timeout")
            _finish(passed=False, report={"passed": False, "reason": "pie_start_timeout"})
        return

    if st["phase"] == "simulate":
        if time.time() - st["t_sim_start"] < SIM_SECONDS or st["phase_tick"] < MIN_SIM_TICKS:
            return
        pw = st["pie_world"]
        char = unreal.GameplayStatics.get_player_character(pw, 0)
        pawn = char if char is not None else unreal.GameplayStatics.get_player_pawn(pw, 0)
        pc = unreal.GameplayStatics.get_player_controller(pw, 0)
        crot = pc.get_control_rotation() if pc is not None else unreal.Rotator(0.0, 0.0, 0.0)
        cpitch, cyaw = round(float(crot.pitch), 1), round(float(crot.yaw), 1)
        if pawn is not None:
            loc = pawn.get_actor_location()
            pawn_cls = pawn.get_class().get_name()
            cm = char.character_movement if char is not None else None
            falling = bool(cm.is_falling()) if cm is not None else False
            mode = str(cm.movement_mode) if cm is not None else "NONE"
            lx, ly, lz = round(float(loc.x), 1), round(float(loc.y), 1), round(float(loc.z), 1)
        else:
            pawn_cls, falling, mode = "NONE", True, "NONE"
            lx, ly, lz = 0.0, 0.0, -99999.0

        passed = (pawn is not None) and (not falling) and (-500.0 <= lz <= 2000.0)
        st["report"] = {
            "passed": passed,
            "pawn": pawn_cls,
            "x_cm": lx,
            "y_cm": ly,
            "z_cm": lz,
            "falling": falling,
            "movement_mode": mode,
            "ctrl_pitch": cpitch,
            "ctrl_yaw": cyaw,
            "sim_sec": round(time.time() - st["t_sim_start"], 2),
        }
        unreal.log_warning(
            f"CEDAR_PLAYTEST pawn={pawn_cls} z={lz:.1f} falling={falling} pos=({lx:.1f},{ly:.1f},{lz:.1f}) mode={mode} ctrl_pitch={cpitch:.1f} ctrl_yaw={cyaw:.1f}"
        )
        out_path = os.path.join(st["out_dir"], "playtest.png")
        if os.path.exists(out_path):
            os.remove(out_path)
        st["out_path"] = out_path
        st["before_map"] = _snapshot_pngs(st["ss_dir"])
        st["cand_path"] = None
        st["cand_size"] = -1
        st["stable_ticks"] = 0
        unreal.SystemLibrary.execute_console_command(pw, "HighResShot 1280x720")
        st["phase"] = "wait_shot"
        st["phase_tick"] = 0
        return

    if st["phase"] == "wait_shot":
        found = _find_new_png(st["ss_dir"], st["before_map"])
        ready = False
        if found is not None:
            cp, csz = found
            if cp == st["cand_path"] and csz == st["cand_size"]:
                st["stable_ticks"] += 1
            else:
                st["cand_path"] = cp
                st["cand_size"] = csz
                st["stable_ticks"] = 0
            if st["stable_ticks"] >= 1:
                shutil.move(cp, st["out_path"])
                ready = True
        if not ready and st["phase_tick"] < MAX_SHOT_TICKS:
            return
        st["report"]["screenshot_ok"] = bool(ready)
        st["report"]["screenshot"] = st["out_path"] if ready else ""
        lvl_sub.editor_request_end_play()
        st["phase"] = "ending"
        st["phase_tick"] = 0
        return

    if st["phase"] == "ending":
        if lvl_sub.is_in_play_in_editor() and st["phase_tick"] < END_PIE_TICKS:
            return
        _finish(passed=bool(st["report"].get("passed")), report=st["report"])


def _finish(passed, report):
    st = _STATE
    if st.get("done"):
        return
    st["done"] = True
    if st.get("handle") is not None:
        unreal.unregister_slate_post_tick_callback(st["handle"])
        st["handle"] = None
    rep_path = os.path.join(st["out_dir"], "report.json")
    with open(rep_path, "w") as f:
        json.dump(report, f, indent=2)
    if passed:
        unreal.log_warning(f"PLAYTEST_OK pawn={report.get('pawn')} z={report.get('z_cm')} falling={report.get('falling')}")
    else:
        unreal.log_warning(f"PLAYTEST_FAIL pawn={report.get('pawn')} z={report.get('z_cm')} falling={report.get('falling')}")
    unreal.SystemLibrary.quit_editor()


def run():
    out_dir = os.path.join(uc.PROJECT_DIR, "Saved", "Captures", "playtest")
    os.makedirs(out_dir, exist_ok=True)
    ss_dir = os.path.join(uc.PROJECT_DIR, "Saved", "Screenshots")

    lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    world = ue_sub.get_editor_world() if ue_sub is not None else unreal.EditorLevelLibrary.get_editor_world()
    if world is None or uc.MAP_PATH.rsplit("/", 1)[-1] not in world.get_name():
        lvl_sub.load_level(uc.MAP_PATH)

    lvl_sub.editor_request_begin_play()
    _STATE.clear()
    _STATE.update({
        "phase": "wait_pie",
        "phase_tick": 0,
        "lvl_sub": lvl_sub,
        "out_dir": out_dir,
        "ss_dir": ss_dir,
        "report": {},
        "done": False,
        "handle": None,
    })
    _STATE["handle"] = unreal.register_slate_post_tick_callback(_tick)
    unreal.log_warning("CEDAR_PLAYTEST armed")


if __name__ == "__main__":
    run()
