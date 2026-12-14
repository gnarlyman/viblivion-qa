"""Compare the same 60 Hz walk, run and walk commands, including the stop."""

import argparse
import json
import os
import re
from pathlib import Path

import numpy as np

if __package__:
    from .mount import travel_window
else:
    from mount import travel_window


VIEWS = {
    "s_edge_control_pov_gait_retail": (2400, False, False),
    "s_edge_control_gait_retail": (2400, True, False),
    "s_mount_control_gait_retail": (3240, True, True),
}


def check_retail(log, start):
    events = [
        (int(frame) - start, int(code), action)
        for frame, code, action in re.findall(r"^IN frame=(\d+) kbd dik=(\d+) (up|down)", log, re.M)
        if start <= int(frame) <= start + 120
    ]
    if events != [(0, 17, "down"), (18, 42, "down"), (54, 42, "up"), (72, 17, "up")]:
        raise ValueError("Unexpected Retail input")


def candidate_window(a, third, mounted):
    held = np.flatnonzero(a["keys"].astype(int) & 1)
    if len(held) != 72 or held[0] == 0:
        raise ValueError("Missing forward input")
    start = held[0]
    v = a[start - 1 : start + 120]
    if len(v) != 121 or np.any(np.diff(v["frame"]) != 1) or not np.allclose(v["dt"], 1 / 60, atol=1e-6):
        raise ValueError("Invalid simulation clock")
    masks = np.repeat([0, 1, 33, 1, 0], [1, 18, 36, 18, 48])
    if not np.array_equal(v["keys"], masks):
        raise ValueError("Unexpected movement keys")
    if np.any(v["third"] != third) or np.any(v["mount"] != mounted) or np.any(v["mode"] != 6):
        raise ValueError("Unexpected camera, mount or mode")
    return np.column_stack([v[k] for k in ("x", "y", "z")])


def phases(pos):
    result = travel_window(pos, 72, 60)
    steps = np.linalg.norm(np.diff(pos[:, :2], axis=0), axis=1)
    result["phase_distances"] = [float(steps[i:j].sum()) for i, j in ((0, 18), (18, 54), (54, 72))]
    result["stationary_offsets"] = np.flatnonzero(steps[:72] <= 0.001).tolist()
    return result


def measure(home, run, retail):
    from vibqa.compare.state_diff import parse_retail_state_log

    m = json.loads((home / f"artifacts/vib_run_{run}/manifest.json").read_text())
    name = m["scenario_name"]
    if name not in VIEWS or not m["clean_quit"] or m["shim_fps"] != 60:
        raise ValueError("Expected a completed matched 60 Hz gait control")
    start, third, mounted = VIEWS[name]
    folder = home / f"golden/{name}/run_{retail}"
    check_retail((folder / "input.log").read_text(errors="replace"), start)
    samples = [s for s in parse_retail_state_log(folder / "state.log") if start <= s.frame <= start + 120]
    if [s.frame for s in samples] != list(range(start, start + 121)):
        raise ValueError("Invalid Retail timeline")
    a = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    result = dict(
        run=run,
        retail_run=retail,
        name=name,
        candidate=phases(candidate_window(a, third, mounted)),
        retail=phases(np.array([s.pos for s in samples])),
    )
    (home / f"motion/gait-{run}.json").write_text(json.dumps(result, allow_nan=False, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    parser.add_argument("--retail", type=int, required=True)
    args = parser.parse_args()
    for i in args.runs:
        print(json.dumps(measure(Path(os.environ["VIBQA_HOME"]), i, args.retail)))
