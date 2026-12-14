"""Measure rendered motion without conflating it with a Retail still-image score."""

import argparse
import json
import os
import re
import sys
from pathlib import Path

import numpy as np

if __package__:
    from . import directions
else:
    import directions

ROOT = Path(os.environ["VIBQA_HOME"])
sys.path.insert(0, str(ROOT / "vision"))
import cv2 as cv  # noqa: E402

cv.setNumThreads(1)


def optical(previous, current):
    """Match architecture and scenery above the player. Return a missing value if support is poor."""
    h, w = previous.shape
    mask = np.zeros((h, w), np.uint8)
    mask[int(0.1 * h) : int(0.45 * h), int(0.07 * w) : int(0.73 * w)] = 255
    points = cv.goodFeaturesToTrack(previous, 140, 0.005, 7, mask=mask)
    if points is None or len(points) < 12:
        return None
    opts = dict(winSize=(21, 21), maxLevel=3)
    nxt, status, _ = cv.calcOpticalFlowPyrLK(previous, current, points, None, **opts)
    back, ok, _ = cv.calcOpticalFlowPyrLK(current, previous, nxt, None, **opts)
    keep = ((status & ok).ravel() != 0) & (np.linalg.norm((back - points)[:, 0, :], axis=1) < 0.65)
    if keep.sum() < 12:
        return None
    v = (nxt - points)[keep, 0, :]
    return [float(z) for z in np.median(v, axis=0)] + [int(keep.sum())]


def images(d, info, fps):
    paths = sorted(d.glob("vib_f*.png"), key=lambda f: int(f.stem[5:]))
    expected = list(range(info["first_frame"], info["last_frame"] + 1))
    if [int(f.stem[5:]) for f in paths] != expected:
        raise ValueError("Missing or unexpected frame labels")
    stamps = [
        float(line.split()[0])
        for line in (d / "Harness.log").read_text(errors="replace").splitlines()
        if " screenshot HarnessShot_" in line
    ]
    rates = info.get("motion_rates")
    if len(stamps) != len(paths):
        raise ValueError("Wrong timestamp count")
    if rates:
        cycle = 1 / np.asarray(rates, dtype=float)
        delta = np.diff(stamps)
        # Screenshot timestamps have millisecond precision. Test all possible
        # starting phases, requiring every interval to match one single phase.
        error = min(max(abs(delta - np.resize(np.roll(cycle, i), len(delta)))) for i in range(len(cycle)))
        if error > 0.0011:
            raise ValueError(f"Capture does not match variable clock. Worst gap error {error * 1000:.3f} ms")
    elif max(abs(np.diff(stamps) * fps - 1)) > 0.3:
        raise ValueError("Capture gaps in virtual clock")
    result = []
    prev = None
    for i, f in enumerate(paths):
        cur = cv.imread(str(f), cv.IMREAD_GRAYSCALE)
        if cur is None:
            raise ValueError(f)
        identical = prev is not None and np.array_equal(prev, cur)
        flow = None if prev is None else optical(prev, cur)
        result.append(dict(label=expected[i], time=stamps[i], flow=flow, same_luma=identical))
        prev = cur
    return result


def start_delay(changes, limit):
    ids = np.flatnonzero(np.abs(changes) > limit)
    return int(ids[0]) if len(ids) else None


def trace(a, fps, case):
    # Retain the quiet frames within a deliberately sparse stream.
    idx = np.flatnonzero((a["dx"] != 0) | (a["dy"] != 0) | (a["keys"] != 0))
    if case["action"].startswith("pad_"):
        idx = np.flatnonzero(np.any([a[k] != 0 for k in ("lx", "ly", "rx", "ry")], axis=0))
    if case.get("fixture", "").startswith("horse"):
        idx = np.flatnonzero((a["keys"].astype(int) & 1) != 0)
        if not len(idx) or not np.all(a["mount"][idx]) or np.ptp(a["x"][idx]) + np.ptp(a["y"][idx]) < 1:
            raise ValueError("No mounted traversal")
        if case["action"] == "diag" and np.ptp(np.unwrap(a["yaw"][idx])) < 0.1:
            raise ValueError("No mounted turn")
        if case["action"] == "riding_jump" and np.ptp(a["z"][idx]) < 10:
            raise ValueError("No mounted jump")
        if case["action"] == "dismount":
            last = min(len(a) - 1, idx[0] + round(2.7 * fps) - 1)
            if a["mount"][last] or not np.any(a["keys"][idx[-1] : last].astype(int) & 256):
                raise ValueError("Dismount did not complete in capture")
            idx = np.arange(idx[0], last + 1)
    if not len(idx) or idx[0] == 0:
        raise ValueError("No gameplay input found")
    s, t = idx[0], idx[-1]
    v = a[s - 1 : t + 1]
    if case["action"] == "shallow_run" and (np.ptp(v["z"]) > 1 or not np.any(v["run"]) or np.any(v["jump"])):
        raise ValueError("Run was not flat and grounded")
    if np.any(np.diff(v["frame"]) != 1):
        raise ValueError("Missing rendered pose")
    if np.any(v["mode"] != case["mode"]) or np.any(v["third"] != int(case["view"] == "tp")):
        raise ValueError("Wrong clock mode or POV")
    angle = np.diff(np.unwrap(v["yaw"]))
    view = np.diff(np.unwrap(np.arctan2(v["r01"], v["r11"])))
    tilt = np.diff(np.arcsin(np.clip(-v["r21"], -1, 1)))
    camera = np.diff(np.column_stack([v[c] for c in ("cx", "cy", "cz")]), axis=0)
    body = np.diff(np.column_stack([v[c] for c in ("x", "y", "z")]), axis=0)
    speed = np.linalg.norm(camera[:, :2], axis=1)
    horizontal = np.linalg.norm(body[:, :2], axis=1)
    # Exclude acceleration and braking only from speed variation, never from latency.
    steady = slice(len(speed) // 4, 3 * len(speed) // 4)
    out = dict(
        start=int(v["frame"][1]),
        samples=len(angle),
        dt_range_ms=(round(v["dt"][1:].min() * 1000, 3), round(v["dt"][1:].max() * 1000, 3)),
        dx_total=int(sum(v["dx"])),
        dy_total=int(sum(v["dy"])),
        dx_zero=int((v["dx"][1:] == 0).sum()),
        yaw_rad=float(sum(angle)),
        actor_xy_delay=start_delay(horizontal, 0.001),
        actor_xy_distance=float(sum(horizontal)),
        actor_xy_median_speed=float(np.median(horizontal[steady]) * fps),
        actor_z_span=float(np.ptp(v["z"])),
        camera_xy_delay=start_delay(speed, 0.001),
        yaw_delay=start_delay(view, 1e-6),
        pitch_delay=start_delay(tilt, 1e-6),
        yaw_stalls=int((abs(view) < 1e-6).sum()),
        camera_xy_distance=float(sum(speed)),
        camera_speed_range=[round(float(x), 4) for x in (speed[steady].min(), speed[steady].max())],
        active_flags=[k for k in ("jump", "sneak", "run", "swim", "mount", "vanity") if np.any(v[k])],
        yaw_gain_error_max=float(np.max(abs(angle - 0.002 * v["dx"][1:]))),
        yaw_step_range=[round(float(x), 7) for x in (min(view[steady]), max(view[steady]))],
        yaw_step_delta_max=round(float(max(abs(np.diff(view[steady])))), 7),
    )
    out["unexpected_angular_holds"] = int(((abs(view) < 1e-6) & (v["dx"][1:] != 0)).sum())
    return out


def measure(run):
    d = ROOT / f"artifacts/vib_run_{run}"
    m = json.loads((d / "manifest.json").read_text())
    fps = m["shim_fps"]
    info = m["harness_shots_encoding"]
    case = info["motion"]
    clock_mode = m["harness_overrides"].get("HAVOK:iPhysicsClockMode")
    mode_ok = int(clock_mode) == case["mode"] if clock_mode is not None else case["mode"] == 6
    if not (
        m["headless_active"]
        and m["clean_quit"]
        and info["shim_full_list_applied"]
        and m["shots_captured"] == m["shots_expected"] == info["shots"]
        and mode_ok
    ):
        raise ValueError("Unverified capture settings")
    settings = m["harness_overrides"]
    rhi = (d / "RHI.log").read_text(errors="replace")
    modes = set(re.findall(r"present mode (\d+)", rhi))
    worker = int(settings.get("Display:iRHIWorkerThreads", 0))
    queue = int(settings.get("Display:iRHIQueueDepth", 2)) if worker else 0
    expected_stream = f"worker on, queue depth {queue} frames" if worker else "inline"
    if len(modes) != 1 or f"command stream {expected_stream}" not in rhi:
        raise ValueError("Renderer mode missing or changed")
    present = int(modes.pop())
    if int(settings.get("Display:iPresentInterval", 0)) and present != 2:
        raise ValueError("VSync requested but Vulkan FIFO was not active")
    rows = images(d, info, fps)
    stop = round(info["seed_end"] * fps)
    start = round(info["seed_start"] * fps)
    # Source labels mark the time immediately before the corresponding input.
    window = [r for r in rows if start + 2 <= r["label"] <= stop - 1]
    usable = [r["flow"] for r in window if r["flow"]]
    u = np.array(usable)
    out = dict(
        run=run,
        name=m["scenario_name"],
        present_mode=present,
        queue_depth=queue,
        fps=fps,
        rates=info.get("motion_rates", []),
        frames=len(rows),
        pairs=len(window),
        missing_flow=len(window) - len(usable),
        repeated_luma_pairs=sum(r["same_luma"] for r in window),
        start_label=start,
        end_label=stop,
    )
    if len(u):
        out.update(
            holds_below_0_2px=int((np.linalg.norm(u[:, :2], axis=1) < 0.2).sum()),
            dx_px_p05_50_95=np.round(np.percentile(u[:, 0], [5, 50, 95]), 3).tolist(),
            dy_px_p05_50_95=np.round(np.percentile(u[:, 1], [5, 50, 95]), 3).tolist(),
        )
    f = ROOT / f"traces/vib_run_{run}.csv"
    if f.exists() and case["action"] != "still":
        a = np.genfromtxt(f, names=True, delimiter=",")
        if case["action"] == "dismount" and info["last_frame"] - start < round(2.65 * fps):
            raise ValueError("Dismount recording ended before completion")
        out.update(trace(a, fps, case))
        if out["rates"] and (case["action"] in directions.ROUTES or case["fixture"].startswith("market_")):
            held = a[a["keys"] != 0]
            if len(held) != stop - start or out["samples"] != len(held) or out["dx_total"] or out["dy_total"]:
                raise ValueError("Variable direction input incomplete")
            stamps = [r["time"] for r in rows if start <= r["label"] <= stop]
            directions.validate_clock(held["dt"], stamps, out["rates"])
        elif out["rates"] and case["action"].startswith(("orbit_exit_", "pad_")):
            stamps = [r["time"] for r in rows if r["label"] >= start]
            first = out["start"]
            poses = a[(a["frame"] >= first) & (a["frame"] < first + len(stamps) - 1)]
            directions.validate_clock(poses["dt"], stamps, out["rates"])
        elif out["rates"]:
            pan = a[a["dx"] != 0]
            if len(pan) != out["samples"] or len(pan) < fps:
                raise ValueError("Variable clock requires a sustained turn")
            interval = pan["dt"]
            counts = pan["dx"]
            # Use the actual game delta. Matching total rotation alone misses
            # a script shifted by a frame relative to the clock.
            speed = 240 if case["action"] == "shallow_run" else 720
            target = speed * interval
            if case["action"] in ("reverse", "arc_reverse", "slide_reverse"):
                target[len(target) // 2 :] *= -1
            error = float(max(abs(counts - target)))
            if error > 0.01:
                raise ValueError(
                    f"Variable input phase mismatch. First counts {counts[:4]}, dt {interval[:4]}"
                )
            out["max_mouse_error_counts"] = error
            yaw = np.unwrap(np.arctan2(pan["r01"], pan["r11"]))
            rate = np.diff(yaw) / interval[1:]
            if case["action"] in ("reverse", "arc_reverse", "slide_reverse"):
                # Keep the intentional reversal out of steady speed variation.
                rate = rate * np.sign(target[1:])
            steady = rate[len(rate) // 4 : 3 * len(rate) // 4]
            out["mean_yaw_speed_rad_s"] = float(np.mean(steady))
            out["mean_yaw_rate_change_rad_s"] = float(np.mean(abs(np.diff(steady))))
    dest = ROOT / "motion"
    dest.mkdir(exist_ok=True)
    (dest / f"{run}.json").write_text(json.dumps({"summary": out, "frames": rows}, allow_nan=False))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    args = parser.parse_args()
    for run in args.runs:
        try:
            print(json.dumps(measure(run)), flush=True)
        except Exception as exc:
            print(f"V#{run}: {exc}", file=sys.stderr)
            raise
