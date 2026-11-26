"""Idempotently applies M2 30 fps performance CVars to Config/DefaultEngine.ini.

Run only when Unreal / RunUAT packaging is idle:
  python3 Scripts/apply_perf_config.py
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_INI = os.path.join(ROOT, "Config", "DefaultEngine.ini")
GUS_INI = os.path.join(ROOT, "Config", "DefaultGameUserSettings.ini")

CVARS = [
    "r.ScreenPercentage=75",
    "r.Lumen.ScreenProbeGather.DownsampleFactor=32",
    "r.Lumen.Reflections.DownsampleFactor=2",
    "r.Shadow.Virtual.ResolutionLodBiasLocal=1.0",
    "r.Shadow.Virtual.ResolutionLodBiasDirectional=1.0",
    "r.VolumetricCloud=0",
    "r.VolumetricFog=0",
]


def main():
    lines = open(ENGINE_INI, "r").read().splitlines()
    existing_keys = {l.split("=", 1)[0].strip() for l in lines if "=" in l}
    to_add = [c for c in CVARS if c.split("=", 1)[0] not in existing_keys]
    if to_add:
        out = []
        in_renderer = False
        inserted = False
        for l in lines:
            if l.strip().startswith("[") and in_renderer and not inserted:
                out.extend(to_add)
                inserted = True
            if l.strip() == "[/Script/Engine.RendererSettings]":
                in_renderer = True
            elif l.strip().startswith("["):
                in_renderer = False
            out.append(l)
        if not inserted:
            out.extend(to_add)
        with open(ENGINE_INI, "w") as f:
            f.write("\n".join(out) + "\n")
        print("PERF_CONFIG added:", to_add)
    else:
        print("PERF_CONFIG already present")

    gus = open(GUS_INI, "r").read()
    for req in ("ResolutionSizeX=1280", "ResolutionSizeY=720", "sg.GlobalIlluminationQuality=1", "sg.ShadowQuality=1"):
        assert req in gus, f"Missing {req} in DefaultGameUserSettings.ini"
    print("PERF_CONFIG_OK")


if __name__ == "__main__":
    main()
