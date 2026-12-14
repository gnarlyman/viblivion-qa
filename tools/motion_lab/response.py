"""Trace every key transition through release in isolated straight-line captures."""

import argparse
import json
import os
import re
from pathlib import Path

import numpy as np

# Same bit order as the build_trace.py keyboard sample.
CODES = (17, 30, 31, 32, 18, 42, 29, 19, 57, 16, 58, 56)
KEY = re.compile(r"^IN f=\d+ rel=(\d+) kbd dik=0x([0-9a-fA-F]+) sc=\d+ (down|up)$", re.M)
ACTIONS = {"tap", "change", "auto", "opposed", "gait", "crouch", "always"}


def key_track(log, first, last):
    masks = np.zeros(last - first + 1, dtype=np.int32)
    for label, code, edge in KEY.findall(log):
        offset = int(label) - first
        if 0 <= offset < len(masks):
            bit = 1 << CODES.index(int(code, 16))
            if edge == "down":
                masks[offset:] |= bit
            else:
                masks[offset:] &= ~bit
    if not masks[0] or masks[-1]:
        raise ValueError("Missing initial press or final release")
    return masks


def onset(values):
    hit = np.flatnonzero(values)
    return int(hit[0]) if len(hit) else None


def transitions(v, masks, action, first, fps, duration):
    """v[0] is the pre-input pose. The final sample is inside the captured video."""
    if action not in ACTIONS:
        raise ValueError("Requires an isolated straight-line input sequence")
    if len(v) != len(masks) + 1 or np.any(np.diff(v["frame"]) != 1):
        raise ValueError("Incomplete pose sequence")
    if v["keys"][0] or not np.array_equal(v["keys"][1:], masks):
        raise ValueError("Input events and gameplay keys disagree")
    # Negative X is forward on the bridge, positive Y is right.
    axis, sign = ("y", 1) if action == "change" else ("x", -1)
    if np.max(abs(np.sin(v["yaw"]) + 1)) > 0.001:
        raise ValueError("Expected westward heading")
    actor = sign * np.diff(v[axis])
    camera = sign * np.diff(v["c" + axis])
    changes = np.flatnonzero(np.diff(masks, prepend=0))
    last = int(changes[-1])
    if len(masks) - last < 2:
        raise ValueError("No release follow-through")
    # Reject mismatched fixtures instead of silently counting missing keys.
    spacing = max(2, fps // 4)
    taps = np.arange(0, duration, spacing)
    sequences = {
        "tap": [1, 0] * len(taps),
        "change": [2, 8, 0],
        "auto": [512, 0, 4, 0],
        "opposed": [1, 5, 1, 0],
        "gait": [1, 33, 1, 0],
        "crouch": [1, 65, 1, 65, 1, 0],
        "always": [1, 1025, 1, 1025, 1, 0],
    }
    if masks[changes].tolist() != sequences[action]:
        raise ValueError(f"Unexpected {action} key sequence")
    eps = 0.001
    if action == "tap" and (
        not np.array_equal(changes[::2], taps) or not np.array_equal(changes[1::2], taps + 1)
    ):
        raise ValueError("Expected one-frame taps at the requested cadence")
    rows = []
    for j, start in enumerate(changes):
        end = changes[j + 1] if j + 1 < len(changes) else len(masks)
        key = int(masks[start])
        step = actor[start:end]
        row = dict(
            label=int(first + start),
            mask=key,
            frames=len(step),
            first_step=float(step[0]),
            displacement=float(step.sum()),
            holds=int(sum(abs(step) <= eps)),
        )
        # One-frame taps can respond after release. Stop at the next press.
        if start == 0 or (action == "tap" and key) or key in (4, 8):
            direction = -1 if key in (2, 4) else 1
            stop = end
            if action == "tap":
                stop = changes[j + 2] if j + 2 < len(changes) else len(masks)
            row["actor_delay"] = onset(direction * actor[start:stop] > eps)
            row["camera_direction_delay"] = onset(direction * camera[start:stop] > eps)
            row["travel_to_next_command"] = float(actor[start:stop].sum())
        if action in ("gait", "crouch", "always") and j in ((1, 2) if action == "gait" else (1, 3)):
            flag = "sneak" if action == "crouch" else "run"
            row["state_delay"] = onset(v[flag][start + 1 : end + 1] == (j == 1))
        rows.append(row)

    tail = np.flatnonzero(abs(actor[last:]) > eps)
    settled = int(tail[-1]) + 1 if len(tail) else 0
    return dict(
        action=action,
        edges=rows,
        path=float(abs(actor).sum()),
        release_travel=float(abs(actor[last:]).sum()),
        release_frames_observed=len(actor) - last,
        # A nonzero last step leaves the settling time unknown.
        settled_after_frames=settled if last + settled < len(actor) else None,
    )


def measure(home, run):
    d = home / f"artifacts/vib_run_{run}"
    report = json.loads((home / f"motion/{run}.json").read_text())
    s = report["summary"]
    case = json.loads((d / "manifest.json").read_text())["harness_shots_encoding"]["motion"]
    a = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    first = s["start_label"] + 1
    last = report["frames"][-1]["label"]
    expected = key_track((d / "shim.log").read_text(errors="replace"), first, last)
    start = int(np.searchsorted(a["frame"], s["start"]))
    v = a[start - 1 : start + len(expected)]
    if np.any(v["mode"] != case["mode"]) or np.any(v["third"] != (case["view"] == "tp")):
        raise ValueError("Mode or view changed")
    result = transitions(v, expected, case["fixture"], first, s["fps"], s["end_label"] - s["start_label"])
    result.update(run=run, fps=s["fps"])
    (home / f"motion/response-{run}.json").write_text(json.dumps(result, allow_nan=False, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    args = parser.parse_args()
    for i in args.runs:
        r = measure(Path(os.environ["VIBQA_HOME"]), i)
        print(i, r["fps"], r["action"], len(r["edges"]), round(r["path"], 3), r["settled_after_frames"])
