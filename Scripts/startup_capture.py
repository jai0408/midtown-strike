"""Project startup hook: when CEDAR_CAPTURE or CEDAR_PLAYTEST is set, wait for settle then run.

Unreal 5.8 quits the editor right after a -ExecutePythonScript script returns, which kills a
tick-driven capture, so the capture/playtest is started from a startup script instead. Normal editor
launches (env vars unset) are not affected.
"""
import os
import sys

import unreal

WARMUP_TICKS = 120
_state = {"ticks": 0, "handle": None, "mode": None}


def _wait(_dt):
    _state["ticks"] += 1
    if _state["ticks"] < WARMUP_TICKS:
        return
    unreal.unregister_slate_post_tick_callback(_state["handle"])
    scripts_dir = os.path.join(os.path.abspath(unreal.Paths.project_dir()), "Scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    if _state["mode"] == "playtest":
        import ue_playtest
        ue_playtest.run()
    else:
        import ue_capture
        ue_capture.run()


if os.environ.get("CEDAR_CAPTURE") or os.environ.get("CEDAR_PLAYTEST"):
    scripts_dir = os.path.join(os.path.abspath(unreal.Paths.project_dir()), "Scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import ue_offscreen
    ue_offscreen.disable_background_throttling()
    _state["mode"] = "capture" if os.environ.get("CEDAR_CAPTURE") else "playtest"
    unreal.log_warning(f"CEDAR: startup {_state['mode']} hook active")
    _state["handle"] = unreal.register_slate_post_tick_callback(_wait)
