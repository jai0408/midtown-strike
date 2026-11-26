"""Headless Metal editor screenshot capture for the 4 Cedar Lodge reference views."""
import glob
import json
import os
import resource
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import unreal
import ue_common as uc

SETTLE_TICKS = 45
COOLDOWN_TICKS = 15
MAX_WAIT_TICKS = 320
MAX_ATTEMPTS = 4
RES_X, RES_Y = 1600, 900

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


def _tick(delta_seconds):
    st = _STATE
    if st.get("done"):
        return
    cams = st["cameras"]
    idx = st["idx"]
    if idx >= len(cams):
        _finish()
        return

    cam_cfg = cams[idx]
    st["phase_tick"] += 1

    if st["phase"] == "move":
        pos = uc.game_to_ue_pos(*cam_cfg["eye_game"])
        rot = uc.game_to_ue_look_rotator(cam_cfg["eye_game"], cam_cfg["target_game"])
        st["cam_actor"].set_actor_location_and_rotation(pos, rot, False, True)
        st["cam_actor"].camera_component.set_field_of_view(cam_cfg["hfov"])
        vp_key = st["lvl_sub"].get_active_viewport_config_key()
        try:
            st["lvl_sub"].set_level_viewport_camera_info(pos, rot, vp_key)
        except TypeError:
            st["lvl_sub"].set_level_viewport_camera_info(pos, rot)
        st["lvl_sub"].set_level_viewport_fov(cam_cfg["hfov"], vp_key)
        st["lvl_sub"].editor_set_viewport_realtime(True, vp_key)
        st["lvl_sub"].editor_invalidate_viewports()
        st["dts"] = []
        st["phase"] = "settle"
        st["phase_tick"] = 0
        return

    if st["phase"] == "settle":
        st["dts"].append(delta_seconds * 1000.0)
        st["lvl_sub"].editor_invalidate_viewports()
        if st["phase_tick"] < SETTLE_TICKS:
            return
        out_path = os.path.join(st["out_dir"], f"{cam_cfg['name']}.png")
        if os.path.exists(out_path):
            os.remove(out_path)
        st["out_path"] = out_path
        st["before_map"] = _snapshot_pngs(st["ss_dir"])
        st["shot_t0"] = time.time()
        st["cand_path"] = None
        st["cand_size"] = -1
        st["stable_ticks"] = 0
        if st["attempt"] < MAX_ATTEMPTS:
            unreal.SystemLibrary.execute_console_command(st["world"], f"HighResShot {RES_X}x{RES_Y}")
        else:
            unreal.AutomationLibrary.take_high_res_screenshot(
                RES_X, RES_Y, f"{cam_cfg['name']}.png", camera=st["cam_actor"], force_game_view=True
            )
        st["phase"] = "wait_file"
        st["phase_tick"] = 0
        return

    if st["phase"] == "wait_file":
        st["lvl_sub"].editor_invalidate_viewports()
        out_path = st["out_path"]
        ready = False
        if os.path.exists(out_path) and os.path.getsize(out_path) > 4096:
            ready = True
        else:
            found = _find_new_png(st["ss_dir"], st["before_map"])
            if found is not None:
                cp, csz = found
                if cp == st["cand_path"] and csz == st["cand_size"]:
                    st["stable_ticks"] += 1
                else:
                    st["cand_path"] = cp
                    st["cand_size"] = csz
                    st["stable_ticks"] = 0
                if st["stable_ticks"] >= 1:
                    shutil.move(cp, out_path)
                    ready = True

        if not ready and st["phase_tick"] < MAX_WAIT_TICKS:
            return

        if not ready and st["attempt"] < MAX_ATTEMPTS:
            unreal.log_warning(f"CEDAR_RETRY {cam_cfg['name']} attempt={st['attempt']} timed_out")
            st["attempt"] += 1
            st["phase"] = "move"
            st["phase_tick"] = 0
            return

        tail = sorted(st["dts"][-12:])
        med_ms = round(tail[len(tail) // 2], 2) if tail else 0.0
        rss_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024.0 * 1024.0), 1)
        st["report"][cam_cfg["name"]] = {
            "ok": bool(ready),
            "attempts": st["attempt"],
            "file": out_path,
            "bytes": os.path.getsize(out_path) if ready else 0,
            "median_frame_ms": med_ms,
            "peak_rss_mb": rss_mb,
            "capture_sec": round(time.time() - st["shot_t0"], 2),
        }
        unreal.log_warning(f"CEDAR_SHOT {cam_cfg['name']} ok={ready} attempts={st['attempt']} ms={med_ms} rss_mb={rss_mb}")
        st["phase"] = "cooldown"
        st["phase_tick"] = 0
        return

    if st["phase"] == "cooldown":
        if st["phase_tick"] < COOLDOWN_TICKS:
            return
        st["idx"] += 1
        st["attempt"] = 1
        st["phase"] = "move"
        st["phase_tick"] = 0


def _finish():
    st = _STATE
    st["done"] = True
    if st.get("handle") is not None:
        unreal.unregister_slate_post_tick_callback(st["handle"])
        st["handle"] = None
    if st.get("cam_actor") is not None:
        st["lvl_sub"].eject_pilot_level_actor()
        st["actor_sub"].destroy_actor(st["cam_actor"])
        st["cam_actor"] = None
    rss_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024.0 * 1024.0), 1)
    ok_cnt = sum(1 for c in st["cameras"] if st["report"].get(c["name"], {}).get("ok"))
    st["report"]["_meta"] = {"peak_rss_mb": rss_mb, "map": uc.MAP_PATH, "ok_shots": ok_cnt, "total_shots": len(st["cameras"])}
    rep_path = os.path.join(st["out_dir"], "report.json")
    with open(rep_path, "w") as f:
        json.dump(st["report"], f, indent=2)
    tag = "CAPTURE_OK" if ok_cnt == len(st["cameras"]) else "CAPTURE_PARTIAL"
    unreal.log_warning(f"{tag} ok={ok_cnt}/{len(st['cameras'])} dir={st['out_dir']} peak_rss_mb={rss_mb}")
    unreal.SystemLibrary.quit_editor()


def run():
    with open(os.path.join(uc.SOURCE_DIR, "lodge_data.json")) as f:
        lodge_data = json.load(f)

    run_tag = os.environ.get("CAPTURE_RUN", "phase1b")
    out_dir = os.path.join(uc.PROJECT_DIR, "Saved", "Captures", run_tag)
    os.makedirs(out_dir, exist_ok=True)
    ss_dir = os.path.join(uc.PROJECT_DIR, "Saved", "Screenshots")

    lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    world = ue_sub.get_editor_world() if ue_sub is not None else unreal.EditorLevelLibrary.get_editor_world()
    if world is None or uc.MAP_PATH.rsplit("/", 1)[-1] not in world.get_name():
        lvl_sub.load_level(uc.MAP_PATH)
        world = ue_sub.get_editor_world() if ue_sub is not None else unreal.EditorLevelLibrary.get_editor_world()
    vp_key = lvl_sub.get_active_viewport_config_key()
    lvl_sub.editor_set_game_view(True, vp_key)
    lvl_sub.editor_set_viewport_realtime(True, vp_key)
    lvl_sub.editor_invalidate_viewports()

    cam_actor = actor_sub.spawn_actor_from_class(unreal.CameraActor, unreal.Vector(0, 0, 500), unreal.Rotator(0, 0, 0))
    cam_actor.set_actor_label("TempCaptureCam")
    cc = cam_actor.camera_component
    cc.set_editor_property("aspect_ratio", 16.0 / 9.0)
    cc.set_editor_property("constrain_aspect_ratio", True)
    lvl_sub.pilot_level_actor(cam_actor)

    _STATE.clear()
    _STATE.update({
        "cameras": uc.get_capture_cameras(lodge_data),
        "idx": 0,
        "attempt": 1,
        "phase": "move",
        "phase_tick": 0,
        "dts": [],
        "report": {},
        "out_dir": out_dir,
        "ss_dir": ss_dir,
        "world": world,
        "lvl_sub": lvl_sub,
        "actor_sub": actor_sub,
        "cam_actor": cam_actor,
        "done": False,
        "handle": None,
    })
    _STATE["handle"] = unreal.register_slate_post_tick_callback(_tick)
    unreal.log_warning(f"CEDAR: capture armed ({len(_STATE['cameras'])} views) -> {out_dir}")


if __name__ == "__main__":
    run()
