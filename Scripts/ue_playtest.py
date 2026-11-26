"""Automated PIE playtest with HighResShot fast-try + SceneCapture2D off-screen fallback."""
import glob
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unreal
import ue_common as uc
import ue_offscreen as uo

WAIT_PIE_TICKS = 240
SIM_SECONDS = 8.0
MIN_SIM_TICKS = 60
HIGHRES_WAIT_TICKS = 35
SC_WARMUP_TICKS = 8
END_PIE_TICKS = 25
RES_X, RES_Y = 1280, 720
CAP_TAG = unreal.Name("CedarPlaytestCap")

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


def _start_pie_offscreen(st):
    pw = st["pie_world"]
    matches = unreal.GameplayStatics.get_all_actors_with_tag(pw, CAP_TAG)
    pie_sc = matches[0] if matches else None
    if pie_sc is None:
        all_sc = unreal.GameplayStatics.get_all_actors_of_class(pw, unreal.SceneCapture2D)
        pie_sc = all_sc[0] if all_sc else None
    if pie_sc is None:
        unreal.log_warning("CEDAR_PLAYTEST no SceneCapture2D in PIE world; skipping screenshot")
        return False
    pcm = unreal.GameplayStatics.get_player_camera_manager(pw, 0)
    if pcm is not None:
        cam_pos = pcm.get_camera_location()
        cam_rot = pcm.get_camera_rotation()
        cam_fov = float(pcm.get_fov_angle()) or 90.0
    else:
        pawn = unreal.GameplayStatics.get_player_pawn(pw, 0)
        ppos = pawn.get_actor_location() if pawn is not None else unreal.Vector(0.0, 0.0, 200.0)
        cam_pos = unreal.Vector(ppos.x, ppos.y + 300.0, ppos.z + 90.0)
        cam_rot = unreal.Rotator(-10.0, -90.0, 0.0)
        cam_fov = 90.0
    pie_rt = uo.create_render_target(pw, RES_X, RES_Y)
    pie_sc.set_actor_location_and_rotation(cam_pos, cam_rot, False, True)
    uo.configure_scene_capture(pie_sc, pie_rt, cam_fov, is_interior=uo.is_inside_lodge(cam_pos))
    pie_sc.capture_component2d.capture_scene()
    st["pie_sc"] = pie_sc
    st["pie_rt"] = pie_rt
    st["phase"] = "sc_warmup"
    st["phase_tick"] = 0
    return True


def _end_play(st, ready, method):
    if st.get("pie_rt") is not None:
        unreal.RenderingLibrary.release_render_target2d(st["pie_rt"])
        st["pie_rt"] = None
    st["report"]["screenshot_ok"] = bool(ready)
    st["report"]["screenshot_method"] = method if ready else "none"
    st["report"]["screenshot"] = st["out_path"] if ready else ""
    st["lvl_sub"].editor_request_end_play()
    st["phase"] = "ending"
    st["phase_tick"] = 0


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
            unreal.log_warning(f"CEDAR_PLAYTEST pie_started=True spot={st['spot']}")
            return
        if st["phase_tick"] >= WAIT_PIE_TICKS:
            unreal.log_warning("PLAYTEST_FAIL reason=pie_start_timeout")
            _finish(passed=False, report={"passed": False, "reason": "pie_start_timeout"})
        return

    if st["phase"] == "simulate":
        pw = st["pie_world"]
        if st["spot"] == "lodge_interior" and not st.get("teleported"):
            pawn = unreal.GameplayStatics.get_player_pawn(pw, 0)
            pc = unreal.GameplayStatics.get_player_controller(pw, 0)
            if pawn is not None and pc is not None:
                tgt_pos = uc.game_to_ue_pos(4.5, 1.05, 1.8)
                look = uc.game_to_ue_look_rotator([4.5, 1.05, 1.8], [-8.1, 1.3, -0.4])
                pawn.set_actor_location_and_rotation(tgt_pos, unreal.Rotator(roll=0.0, pitch=0.0, yaw=look.yaw), False, True)
                pc.set_control_rotation(unreal.Rotator(-6.0, look.yaw, 0.0))
                st["teleported"] = True
                st["t_sim_start"] = time.time()
                st["phase_tick"] = 0
                unreal.log_warning(f"CEDAR_PLAYTEST teleported spot=lodge_interior pos=({tgt_pos.x:.1f},{tgt_pos.y:.1f},{tgt_pos.z:.1f})")
            return
        if time.time() - st["t_sim_start"] < SIM_SECONDS or st["phase_tick"] < MIN_SIM_TICKS:
            return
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
            "spot": st["spot"],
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
            f"CEDAR_PLAYTEST spot={st['spot']} pawn={pawn_cls} z={lz:.1f} falling={falling} pos=({lx:.1f},{ly:.1f},{lz:.1f}) mode={mode} ctrl_pitch={cpitch:.1f} ctrl_yaw={cyaw:.1f}"
        )
        out_path = os.path.join(st["out_dir"], st["img_name"])
        if os.path.exists(out_path):
            os.remove(out_path)
        st["out_path"] = out_path
        if os.environ.get("CAPTURE_MODE", "auto").lower() == "offscreen":
            if not _start_pie_offscreen(st):
                _end_play(st, False, "none")
            return
        st["before_map"] = _snapshot_pngs(st["ss_dir"])
        st["cand_path"], st["cand_size"], st["stable_ticks"] = None, -1, 0
        unreal.SystemLibrary.execute_console_command(pw, f"HighResShot {RES_X}x{RES_Y}")
        st["phase"] = "wait_shot"
        st["phase_tick"] = 0
        return

    if st["phase"] == "wait_shot":
        found = _find_new_png(st["ss_dir"], st["before_map"])
        ready = False
        if found is not None:
            cp, csz = found
            st["stable_ticks"] = st["stable_ticks"] + 1 if (cp == st["cand_path"] and csz == st["cand_size"]) else 0
            st["cand_path"], st["cand_size"] = cp, csz
            if st["stable_ticks"] >= 1:
                shutil.move(cp, st["out_path"])
                ready = True
        if ready:
            _end_play(st, True, "highres")
            return
        if st["phase_tick"] < HIGHRES_WAIT_TICKS:
            return
        unreal.log_warning("CEDAR_PLAYTEST HighResShot timed out; switching to SceneCapture2D")
        if not _start_pie_offscreen(st):
            _end_play(st, False, "none")
        return

    if st["phase"] == "sc_warmup":
        st["pie_sc"].capture_component2d.capture_scene()
        if st["phase_tick"] < SC_WARMUP_TICKS:
            return
        ok = uo.export_rt_to_png(st["pie_world"], st["pie_rt"], st["out_path"])
        _end_play(st, ok, "scene_capture")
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
    if st.get("pie_rt") is not None:
        unreal.RenderingLibrary.release_render_target2d(st["pie_rt"])
        st["pie_rt"] = None
    if st.get("ed_sc") is not None:
        st["actor_sub"].destroy_actor(st["ed_sc"])
        st["ed_sc"] = None
    rep_name = st.get("rep_name", "report.json")
    with open(os.path.join(st["out_dir"], rep_name), "w") as f:
        json.dump(report, f, indent=2)
    tag = "PLAYTEST_OK" if passed else "PLAYTEST_FAIL"
    unreal.log_warning(f"{tag} spot={report.get('spot')} pawn={report.get('pawn')} z={report.get('z_cm')} falling={report.get('falling')} shot={report.get('screenshot_method')}")
    unreal.SystemLibrary.quit_editor()


def run():
    spot = os.environ.get("CEDAR_PLAYTEST_SPOT", "spawn").strip().lower() or "spawn"
    suffix = f"_{spot}" if spot != "spawn" else ""
    out_dir = os.path.join(uc.PROJECT_DIR, "Saved", "Captures", "playtest")
    os.makedirs(out_dir, exist_ok=True)
    ss_dir = os.path.join(uc.PROJECT_DIR, "Saved", "Screenshots")

    lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    world = ue_sub.get_editor_world() if ue_sub is not None else unreal.EditorLevelLibrary.get_editor_world()
    if world is None or uc.MAP_PATH.rsplit("/", 1)[-1] not in world.get_name():
        lvl_sub.load_level(uc.MAP_PATH)
        world = ue_sub.get_editor_world() if ue_sub is not None else unreal.EditorLevelLibrary.get_editor_world()
    uo.disable_background_throttling(world)

    ed_sc = actor_sub.spawn_actor_from_class(unreal.SceneCapture2D, unreal.Vector(0, 0, 500), unreal.Rotator(0, 0, 0))
    ed_sc.set_actor_label("TempPlaytestCapture")
    ed_sc.set_editor_property("tags", [CAP_TAG])

    lvl_sub.editor_request_begin_play()
    _STATE.clear()
    _STATE.update({
        "phase": "wait_pie",
        "phase_tick": 0,
        "spot": spot,
        "img_name": f"playtest{suffix}.png",
        "rep_name": f"report{suffix}.json",
        "lvl_sub": lvl_sub,
        "actor_sub": actor_sub,
        "ed_sc": ed_sc,
        "out_dir": out_dir,
        "ss_dir": ss_dir,
        "report": {},
        "done": False,
        "handle": None,
    })
    _STATE["handle"] = unreal.register_slate_post_tick_callback(_tick)
    unreal.log_warning(f"CEDAR_PLAYTEST armed spot={spot}")


if __name__ == "__main__":
    run()
