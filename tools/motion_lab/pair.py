"""Compare camera pacing, actual controller paths and tracked screen velocity in matched probes."""

import argparse
import json
import os
import re
from pathlib import Path

import numpy as np

HOME = Path(os.environ["VIBQA_HOME"])


def alternation(samples):
    """Magnitude of the signed even/odd difference in successive steps."""
    delta = np.diff(samples)
    return float(abs((delta * (-1) ** np.arange(len(delta))).mean()))


def image_steps(raw):
    flow = [x["flow"] for x in raw["frames"]]
    mid = flow[len(flow) // 3 : 2 * len(flow) // 3]
    if raw["summary"].get("rates") or len(mid) <= 2 or not all(mid):
        return None, None, None
    step = np.array(mid)[:, 0]
    change = abs(np.diff(step))
    return (
        float(np.mean(change)),
        float(np.median(change)),
        alternation(step) if raw["summary"]["fps"] == 120 else None,
    )


def release_sample(i):
    """Check the actual shim events in the capture, without requiring an engine hook."""
    d = HOME / f"artifacts/vib_run_{i}"
    manifest = json.loads((d / "manifest.json").read_text())
    raw = json.loads((HOME / "motion" / f"{i}.json").read_text())
    s = raw["summary"]
    key = {k: s[k] for k in ("name", "fps", "present_mode", "queue_depth", "start_label", "end_label")}
    key["rates"] = s.get("rates", [])
    key["case"] = manifest["harness_shots_encoding"]["motion"]
    key["settings"] = manifest["harness_overrides"]
    frames = raw["frames"]
    key["labels"] = [f["label"] for f in frames]
    events = re.findall(r"^IN f=\d+ rel=(\d+) (.+)$", (d / "shim.log").read_text(errors="replace"), re.M)
    key["events"] = [(int(n), e) for n, e in events if frames[0]["label"] <= int(n) <= frames[-1]["label"]]
    if not key["events"] and key["case"]["action"] != "still":
        raise ValueError(f"No recorded input for V#{i}")
    mean, median, alt = image_steps(raw)
    window = [f for f in frames if s["start_label"] + 2 <= f["label"] < s["end_label"]]
    peak = end = None
    if len(window) > 1 and all(f["flow"] for f in window):
        change = abs(np.diff([f["flow"][0] for f in window]))
        peak = float(max(change))
        end = window[int(np.argmax(change)) + 1]["label"]
    return key, dict(
        run=i,
        mean_screen_step_change_px=mean,
        median_screen_step_change_px=median,
        alternating_screen_change_px=alt,
        peak_screen_step_change_px=peak,
        peak_end_frame=end,
        missing_flow=s["missing_flow"],
        repeated_luma_pairs=s["repeated_luma_pairs"],
    )


def image_pair(i, j):
    a, old = release_sample(i)
    b, new = release_sample(j)
    for k in a:
        if a[k] != b[k]:
            raise ValueError(f"Mismatched {k} between V#{i} and V#{j}")
    return dict(name=a["name"], fps=a["fps"], different=None, images_only=True, before=old, after=new)


def load(i):
    raw = json.loads((HOME / "motion" / f"{i}.json").read_text())
    a = np.genfromtxt(HOME / "traces" / f"vib_run_{i}.csv", names=True, delimiter=",")
    s = raw["summary"]
    onset = np.flatnonzero(a["frame"] == s["start"]).item()
    n = s["samples"]
    # Include pre-roll, post-roll, and every physics step during movement.
    # Dismount traces include 1.5 s of follow-through. Additional post-roll
    # would include the post-run console. Keep the full measured window.
    post = 0 if "_horse_exit_" in s["name"] or "_horse_dismount_" in s["name"] else round(s["fps"] * 0.2)
    lo, hi = onset - round(s["fps"] * 0.1), onset + n + post
    if lo < 0 or hi > len(a) or np.any(np.diff(a["frame"][lo:hi]) != 1):
        raise ValueError(f"Discontinuous trace {i}")
    middle = a[onset + n // 4 : onset + 3 * n // 4]
    yaw = np.unwrap(np.arctan2(middle["r01"], middle["r11"]))
    # Project a step onto the camera right axis. A smooth turn on a level
    # surface should not keep alternating between left and right.
    side = np.diff(middle["cx"]) * np.cos(yaw[:-1]) - np.diff(middle["cy"]) * np.sin(yaw[:-1])
    body_cols = ["vx", "vy"] if middle["third"][0] else ["cx", "cy"]
    xy = np.column_stack([middle[c] for c in body_cols])
    change, median, alternating = image_steps(raw)
    outcome = dict(
        run=i,
        look_delay_frames=s["yaw_delay"],
        camera_xy_delay_frames=s["camera_xy_delay"],
        actor_xy_delay_frames=s["actor_xy_delay"],
        mean_yaw_second_difference_rad=float(np.mean(abs(np.diff(yaw, n=2)))),
        mean_xy_third_difference=float(np.mean(np.linalg.norm(np.diff(xy, n=3, axis=0), axis=1))),
        mean_screen_step_change_px=change,
        median_screen_step_change_px=median,
        alternating_screen_change_px=alternating,
        alternating_camera_side_units=alternation(side) if s["fps"] == 120 and not s.get("rates") else None,
        alternating_camera_yaw_rad=alternation(np.diff(yaw))
        if s["fps"] == 120 and not s.get("rates")
        else None,
    )
    return s, a[lo:hi], outcome


def pair(i, j):
    s, a, old = load(i)
    r, b, new = load(j)
    if (s["name"], s["fps"], len(a)) != (r["name"], r["fps"], len(b)):
        raise ValueError("Mismatched probe or rate")
    if s.get("rates", []) != r.get("rates", []):
        raise ValueError("Mismatched clock pattern")
    for key in ("present_mode", "queue_depth"):
        if s.get(key) != r.get(key):
            raise ValueError(f"Mismatched renderer setting {key}")
    for key in ("dx", "dy", "keys", "mode", "third"):
        if not np.array_equal(a[key], b[key]):
            raise ValueError(f"Mismatched input or mode {key}")
    different = [
        k
        for k in ("x", "y", "z", "yaw", "pitch", "executed", "sneak", "run", "jump", "mount", "swim")
        if not np.array_equal(a[k], b[k])
    ]
    return dict(name=s["name"], fps=s["fps"], compared=len(a), different=different, before=old, after=new)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--images-only", action="store_true", help="Match captured inputs without a pose trace")
    ap.add_argument("runs", nargs="+", help="Comma-separated pairs of run IDs, old,new")
    args = ap.parse_args()
    for spec in args.runs:
        compare = image_pair if args.images_only else pair
        result = compare(*map(int, spec.split(",")))
        prefix = "pair-images" if args.images_only else "pair"
        (HOME / "motion" / f"{prefix}-{spec}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
        print(
            result["name"],
            result["fps"],
            result["different"],
            [
                (k, round(v, 6), round(result["after"][k], 6))
                for k, v in result["before"].items()
                if isinstance(v, float) and result["after"][k] is not None
            ],
        )
