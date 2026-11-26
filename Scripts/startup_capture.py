"""Project startup hook: only when CEDAR_CAPTURE is set, wait for the editor to settle, then run ue_capture.

Unreal 5.8 quits the editor right after a -ExecutePythonScript script returns, which kills a
tick-driven capture, so the capture is started from a startup script instead. Normal editor
launches (CEDAR_CAPTURE unset) are not affected.
"""
import os
import sys

import unreal

WARMUP_TICKS = 120
_state = {"ticks": 0, "handle": None}


def _wait(_dt):
    _state["ticks"] += 1
    if _state["ticks"] < WARMUP_TICKS:
        return
    unreal.unregister_slate_post_tick_callback(_state["handle"])
    scripts_dir = os.path.join(os.path.abspath(unreal.Paths.project_dir()), "Scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import ue_capture
    ue_capture.run()


if os.environ.get("CEDAR_CAPTURE"):
    unreal.log_warning("CEDAR: startup capture hook active")
    _state["handle"] = unreal.register_slate_post_tick_callback(_wait)
