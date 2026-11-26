"""Off-screen SceneCapture2D capture, PNG alpha repair, and background throttling helpers."""
import os
import shutil
import struct
import zlib

import unreal

SHOW_FLAGS = (
    "LumenGlobalIllumination",
    "LumenReflections",
    "GlobalIllumination",
    "ReflectionEnvironment",
    "ScreenSpaceReflections",
    "Atmosphere",
    "Fog",
    "Lighting",
    "DynamicShadows",
    "PostProcessing",
    "ToneCurve",
    "EyeAdaptation",
    "AntiAliasing",
    "TemporalAA",
    "Translucency",
)


def disable_background_throttling(world=None):
    ok_cdo = False
    try:
        cls = unreal.load_class(None, "/Script/UnrealEd.EditorPerformanceSettings")
        if cls is not None:
            cdo = unreal.get_default_object(cls)
            if cdo is not None:
                cdo.set_editor_property("throttle_cpu_when_not_foreground", False)
                ok_cdo = True
    except Exception as exc:
        unreal.log_warning(f"CEDAR: EditorPerformanceSettings update skipped ({exc})")
    if world is not None:
        unreal.SystemLibrary.execute_console_command(world, "Slate.bAllowThrottling 0")
    unreal.log_warning(f"CEDAR: background_throttle_off cdo={ok_cdo} slate={world is not None}")


def is_inside_lodge(ue_pos):
    return abs(float(ue_pos.x)) <= 980.0 and abs(float(ue_pos.y)) <= 580.0 and -20.0 <= float(ue_pos.z) <= 860.0


def create_render_target(world, width, height):
    return unreal.RenderingLibrary.create_render_target2d(
        world,
        int(width),
        int(height),
        unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB,
        unreal.LinearColor(0.0, 0.0, 0.0, 1.0),
        False,
        False,
    )


def configure_scene_capture(sc_actor, rt, fov_deg, is_interior=False):
    scc = sc_actor.capture_component2d
    scc.set_editor_property("capture_source", unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
    scc.set_editor_property("texture_target", rt)
    scc.set_editor_property("fov_angle", float(fov_deg))
    scc.set_editor_property("capture_every_frame", False)
    scc.set_editor_property("capture_on_movement", False)
    scc.set_editor_property("always_persist_rendering_state", True)
    scc.set_editor_property("post_process_blend_weight", 1.0)
    scc.set_editor_property("show_flag_settings", [unreal.EngineShowFlagsSetting(n, True) for n in SHOW_FLAGS])

    pps = scc.get_editor_property("post_process_settings")
    pps.set_editor_property("override_dynamic_global_illumination_method", True)
    pps.set_editor_property("dynamic_global_illumination_method", unreal.DynamicGlobalIlluminationMethod.LUMEN)
    pps.set_editor_property("override_reflection_method", True)
    pps.set_editor_property("reflection_method", unreal.ReflectionMethod.LUMEN)
    pps.set_editor_property("override_auto_exposure_method", True)
    pps.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    pps.set_editor_property("override_auto_exposure_speed_up", True)
    pps.set_editor_property("auto_exposure_speed_up", 20.0)
    pps.set_editor_property("override_auto_exposure_speed_down", True)
    pps.set_editor_property("auto_exposure_speed_down", 20.0)
    pps.set_editor_property("override_auto_exposure_min_brightness", True)
    pps.set_editor_property("override_auto_exposure_max_brightness", True)
    pps.set_editor_property("override_auto_exposure_bias", True)
    if is_interior:
        pps.set_editor_property("auto_exposure_min_brightness", 2.6)
        pps.set_editor_property("auto_exposure_max_brightness", 9.0)
        pps.set_editor_property("auto_exposure_bias", 1.8)
    else:
        pps.set_editor_property("auto_exposure_min_brightness", 8.2)
        pps.set_editor_property("auto_exposure_max_brightness", 11.5)
        pps.set_editor_property("auto_exposure_bias", 0.35)
    scc.set_editor_property("post_process_settings", pps)


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)


def _png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def _ensure_opaque_png(path):
    raw = open(path, "rb").read()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return False
    pos, idat, w, h, bit_d, ctype, inter = 8, [], 0, 0, 0, 0, 0
    while pos + 8 <= len(raw):
        ln = struct.unpack(">I", raw[pos:pos + 4])[0]
        tag = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bit_d, ctype, _, _, inter = struct.unpack(">IIBBBBB", data)
        elif tag == b"IDAT":
            idat.append(data)
        elif tag == b"IEND":
            break
    if bit_d != 8 or ctype != 6 or inter != 0 or not idat or w <= 0 or h <= 0:
        return True
    dec = zlib.decompress(b"".join(idat))
    row_b = w * 4
    stride = 1 + row_b
    if len(dec) < h * stride:
        return True
    rows = []
    prev = bytearray(row_b)
    alpha_sum = 0
    for y in range(h):
        base = y * stride
        ftype = dec[base]
        src = dec[base + 1:base + 1 + row_b]
        cur = bytearray(row_b)
        if ftype == 0:
            cur[:] = src
        elif ftype == 1:
            for i in range(row_b):
                cur[i] = (src[i] + (cur[i - 4] if i >= 4 else 0)) & 0xFF
        elif ftype == 2:
            for i in range(row_b):
                cur[i] = (src[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(row_b):
                cur[i] = (src[i] + (((cur[i - 4] if i >= 4 else 0) + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(row_b):
                cur[i] = (src[i] + _paeth(cur[i - 4] if i >= 4 else 0, prev[i], prev[i - 4] if i >= 4 else 0)) & 0xFF
        else:
            return True
        rows.append(cur)
        prev = cur
        alpha_sum += sum(cur[3::4])
    if (alpha_sum / float(w * h)) >= 128.0:
        return True
    opaque = b"\xff" * w
    out_buf = bytearray()
    for cur in rows:
        cur[3::4] = opaque
        out_buf.append(0)
        out_buf.extend(cur)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(out_buf), 6)) + _png_chunk(b"IEND", b""))
    return True


def export_rt_to_png(world, rt, out_path):
    out_dir = os.path.dirname(out_path)
    base_name = os.path.basename(out_path)
    stem = os.path.splitext(base_name)[0]
    cands = [out_path, out_path + ".png", os.path.join(out_dir, stem)]
    for c in cands:
        if os.path.exists(c):
            os.remove(c)
    unreal.RenderingLibrary.export_render_target(world, rt, out_dir, base_name)
    produced = next((c for c in cands if os.path.exists(c) and os.path.getsize(c) > 4096), None)
    if produced is None:
        return False
    if produced != out_path:
        shutil.move(produced, out_path)
    _ensure_opaque_png(out_path)
    return os.path.exists(out_path) and os.path.getsize(out_path) > 4096 and open(out_path, "rb").read(8) == b"\x89PNG\r\n\x1a\n"
