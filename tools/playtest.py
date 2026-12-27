# SPDX-License-Identifier: MIT
"""Collect two private runs of the same input script. No graphics packages required."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "launcher"))
import launch

SCENARIO = ROOT / "tools/scene.txt"


def pixels(data):
    """Decode only the player's own top-down indexed BMP capture format."""
    if (len(data) != 1078 + 640*480 or data[:2] != b"BM" or
            struct.unpack_from("<I", data, 10)[0] != 1078 or
            struct.unpack_from("<IiiHHI", data, 14) != (40, 640, -480, 1, 8, 0)):
        raise ValueError("Unexpected player frame format.")
    palette = [data[i:i+3][::-1] for i in range(54, 1078, 4)]
    indices = data[1078:]
    if len({palette[i] for i in set(indices)}) < 32:
        raise ValueError("A frame is blank or still fading in.")
    return b"".join(map(palette.__getitem__, indices))


def check_log(log, mode):
    if ("[test] end" not in log.splitlines() or
            not re.search(r"(?m)^\[bind\] .+, 0 unresolved$", log) or
            re.search(r"ICALL:|\[fault\]|\[dialog\]|\[headless\]", log)):
        raise ValueError("Incomplete run or runtime error. Inspect the local log.")
    if mode == "play" and "[lift] entered WinMain" not in log:
        raise ValueError("The translated run missed WinMain.")


def run(work, out, mode, media):
    folder = out / mode
    folder.mkdir()
    script = folder / "scene.txt"
    script.write_bytes(SCENARIO.read_bytes())
    env = os.environ.copy()
    env.pop("NATIVE32_HEADLESS", None)
    env["PCRECOMP_MEDIA"] = str(media or work)
    with (folder / "run.log").open("xb") as log:
        p = subprocess.run([work / launch.PLAYER, "--" + mode, "--script", script],
                           cwd=work, stdin=subprocess.DEVNULL, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=145)
    if p.returncode:
        raise ValueError(f"{mode} stopped with exit code {p.returncode}. See {folder}.")
    check_log((folder / "run.log").read_text(encoding="ascii", errors="replace"), mode)
    frames = {name: pixels((folder / (name + ".bmp")).read_bytes()) for name in
              re.findall(r"(?m)^shot (\w+)$", script.read_text(encoding="ascii"))}
    if len(frames) < 3:
        raise ValueError("The scene needs at least three captures.")
    return frames


def compare(first, second):
    if list(first) != list(second):
        raise ValueError("Mismatched frame names.")
    result = {}
    for name in first:
        a, b = first[name], second[name]
        if len(a) != 640*480*3 or len(b) != len(a):
            raise ValueError("Missing RGB frame data.")
        # Keep the number honest. A timing difference does not imply a pixel defect.
        errors = sum(abs(x-y) for x, y in zip(a, b))
        result[name] = dict(retail=hashlib.sha256(a).hexdigest(),
                            play=hashlib.sha256(b).hexdigest(),
                            mean_absolute_error=round(errors / len(a), 5))
    return result


def check_scene(mode, frames):
    if frames["street"] == frames["visitor"]:
        raise ValueError(f"{mode} did not advance the street movie.")
    menu = frames["options"]
    green = sum(g > 76 and g > 1.4*r and g > 1.4*b
                for r, g, b in zip(menu[0::3], menu[1::3], menu[2::3]))
    if green < 5000:
        raise ValueError(f"{mode} did not reach the green Options panel.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--reuse-media", type=Path)
    args = p.parse_args()
    work = launch.external(args.work)
    state = launch.inspect_build(work, reuse=args.reuse_media)
    folder = Path(tempfile.mkdtemp(prefix="frames-", dir=work))
    print("Local captures", folder, flush=True)
    first = run(work, folder, "retail", state["media"])
    second = run(work, folder, "play", state["media"])
    report = dict(player=state["player_sha256"], scenario=launch.checksum(SCENARIO),
                  frames=compare(first, second))
    (folder/"comparison.json").write_text(json.dumps(report, indent=2), encoding="ascii")
    for name, row in report["frames"].items():
        print(name, "RGB mean absolute error", row["mean_absolute_error"])
    for mode, frames in (("retail", first), ("play", second)):
        check_scene(mode, frames)
    print("Both runs reached the scene. Inspect the saved frames for visual differences.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"FAIL {exc}")
