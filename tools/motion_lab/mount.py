"""Check the order of input, animation and travel on a player-driven mount."""

import argparse
import csv
import json
import os
from collections import defaultdict
from pathlib import Path

import numpy as np


def launch_speed(travel, dt):
    """Compare the first 150 ms to the pace after the first 200 ms."""
    if not np.isfinite(dt).all() or np.any(dt <= 0):
        raise ValueError("Invalid frame duration")
    speed = travel / dt
    elapsed = np.cumsum(dt)
    # A single frame can straddle the boundary. Use its midpoint.
    mid = elapsed - 0.5 * dt
    early = speed[mid < 0.15]
    later = speed[mid >= 0.2]
    if not len(early) or len(later) < 3:
        return None
    peak = float(early.max())
    pace = float(np.median(later))
    return dict(peak=peak, pace=pace, ratio=peak / pace if pace > 0 else None)


def measure_gaits(travel, dt, galloping):
    """Retain the entry, peak and steady speed of each independently requested gait."""
    edges = np.flatnonzero(np.diff(np.asarray(galloping, dtype=bool))) + 1
    result = []
    for indices in np.split(np.arange(len(travel)), edges):
        segment = travel[indices]
        periods = dt[indices]
        stats = launch_speed(segment, periods)
        result.append(
            dict(
                gallop=bool(galloping[indices[0]]),
                frames=len(indices),
                first=float(segment[0] / periods[0]),
                launch=stats,
            )
        )
    return result


def measure_start(player, samples):
    """Find stalls after takeoff separately from the initial blend out of idle."""
    forward = np.flatnonzero(player["keys"].astype(int) & 1)
    if not len(forward) or forward[0] == 0 or np.any(np.diff(forward) != 1):
        raise ValueError("Expected a single uninterrupted forward press")
    v = player[forward[0] - 1 : forward[-1] + 1]
    if not v["mount"].all() or not np.all(np.diff(v["frame"]) == 1):
        raise ValueError("Missing mounted frame")
    grouped = defaultdict(list)
    for row in samples:
        grouped[int(row["frame"])].append(row)
    positions = []
    model = []
    displacements = []
    stale = []
    galloping = []
    for i, pose in enumerate(v):
        frame = int(pose["frame"])
        group = grouped[frame]
        if len(group) < 2 or group[-1]["stage"] != "draw" or any(r["stage"] != "sample" for r in group[:-1]):
            raise ValueError(f"Missing or out-of-order mount sample at {frame}")
        draw = group[-1]
        steps = group[:-1]
        if abs(sum(float(r["dt"]) for r in steps) - pose["dt"]) > 1e-6:
            raise ValueError(f"Mount elapsed time mismatch at {frame}")
        if i and not int(draw["flags"]) & 1:
            raise ValueError(f"Missing forward intent at {frame}")
        if i and not int(steps[0]["flags"]) & 1:
            stale.append(frame)
        if i:
            galloping.append(bool(int(draw["flags"]) & 0x200))
        positions.append([float(draw[k]) for k in ("x", "y", "z")])
        model.append([float(draw[k]) for k in ("rigX", "rigY", "rigZ")])
        displacements.append(sum(float(r["dy"]) for r in steps))
    rider = np.column_stack([v[k] for k in ("x", "y", "z")])
    horse = np.asarray(positions)
    drawn = np.asarray(model)
    if not np.isfinite([rider, horse, drawn]).all() or not np.isfinite(displacements).all():
        raise ValueError("Invalid mounted position")
    travel = np.linalg.norm(np.diff(horse[:, :2], axis=0), axis=1)
    gaits = measure_gaits(travel, v["dt"][1:], galloping)
    moving = np.flatnonzero(travel > 0.001)
    if len(moving) < 2:
        raise ValueError("No mounted travel")
    stopped = np.flatnonzero(travel[moving[0] :] <= 0.001) + moving[0]
    frames = v["frame"][1:].astype(int)
    return dict(
        start=int(frames[0]),
        samples=len(travel),
        delay=int(moving[0]),
        delay_ms=float(1000 * v["dt"][1 : 1 + moving[0]].sum()),
        stale_input_frames=stale,
        stall_frames=frames[stopped].tolist(),
        zero_animation_at_stall=frames[
            stopped[np.abs(np.asarray(displacements)[1:][stopped]) < 1e-5]
        ].tolist(),
        travel=float(travel.sum()),
        launch_speed=gaits[0]["launch"],
        gaits=gaits,
        z_range=float(np.ptp(horse[:, 2])),
        max_rider_xy_error=float(np.linalg.norm((horse - rider)[:, :2], axis=1).max()),
        max_model_xy_error=float(np.linalg.norm((horse - drawn)[:, :2], axis=1).max()),
    )


def travel_window(positions, release, fps):
    """Separate launch timing from total travel including the stop."""
    if len(positions) != release + round(0.8 * fps) + 1 or not np.isfinite(positions).all():
        raise ValueError("Incomplete stop window")
    speed = np.linalg.norm(np.diff(positions[:, :2], axis=0), axis=1)
    moving = np.flatnonzero(speed[:release] > 0.001)
    if not len(moving):
        raise ValueError("No movement in control")
    return dict(
        delay=int(moving[0]),
        holds=int(np.count_nonzero(speed[moving[0] : release] <= 0.001)),
        held=float(speed[:release].sum()),
        coast=float(speed[release:].sum()),
        travel=float(speed.sum()),
        settled=bool(np.max(speed[-round(0.1 * fps) :]) <= 0.001),
        z_range=float(np.ptp(positions[:, 2])),
    )


def release_speed(travel, dt, release):
    """Find a speed increase after releasing forward, including the first step."""
    if len(travel) != len(dt) or not 1 <= release < len(travel):
        raise ValueError("Missing release interval")
    if not np.isfinite(dt).all() or np.any(dt <= 0):
        raise ValueError("Invalid release timing")
    speed = travel / dt
    return dict(
        last_held=float(speed[release - 1]),
        first_released=float(speed[release]),
        peak_increase=float(max(0, np.max(np.diff(speed[release - 1 :])))),
    )


def paired_travel(home, scenario, retail, player, fps):
    from vibqa.compare.state_diff import parse_retail_state_log

    if not scenario.startswith("s_mount_control_") or not scenario.endswith("_retail"):
        raise ValueError("Expected a matched mounted control")
    samples = parse_retail_state_log(home / f"golden/{scenario}/run_{retail}/state.log")
    selected = [s for s in samples if 3240 <= s.frame <= 3360]
    if [s.frame for s in selected] != list(range(3240, 3361)):
        raise ValueError("Invalid Retail riding timeline")
    forward = np.flatnonzero(player["keys"].astype(int) & 1)
    if (
        not len(forward)
        or forward[0] == 0
        or np.any(np.diff(forward) != 1)
        or abs(len(forward) - 1.2 * fps) >= 1
    ):
        raise ValueError("Invalid forward input")
    window = player[forward[0] - 1 : forward[-1] + 1 + round(0.8 * fps)]
    if not window["mount"].all() or np.any(np.diff(window["frame"]) != 1):
        raise ValueError("Missing mounted interval")
    positions = np.column_stack([window[k] for k in ("x", "y", "z")])
    v = travel_window(positions, len(forward), fps)
    v["release_speed"] = release_speed(
        np.linalg.norm(np.diff(positions[:, :2], axis=0), axis=1), window["dt"][1:], len(forward)
    )
    r = travel_window(np.array([s.pos for s in selected]), 72, 60)
    return dict(retail_run=retail, retail=r, candidate=v)


def measure(home, run, retail=None):
    manifest = json.loads((home / f"artifacts/vib_run_{run}/manifest.json").read_text())
    if not manifest["clean_quit"] or not manifest["scenario_name"].startswith(
        ("s_mount_control_", "s_motion_tp_horse_", "s_motion_fp_horse_")
    ):
        raise ValueError("Expected a complete riding control")
    player = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    with (home / f"traces/vib_run_{run}_mount.csv").open() as trace:
        result = measure_start(player, csv.DictReader(trace))
    name = manifest["scenario_name"]
    if "_horse_gait_" in name or "_mount_control_gait_" in name:
        gait = result["gaits"]
        n = result["samples"]
        if [s["gallop"] for s in gait] != [False, True, False] or [s["frames"] for s in gait] != [
            n // 4,
            3 * n // 4 - n // 4,
            n - 3 * n // 4,
        ]:
            raise ValueError("Expected the scheduled walk, gallop and walk phases")
    if retail is not None:
        result["comparison"] = paired_travel(
            home, manifest["scenario_name"], retail, player, manifest["shim_fps"]
        )
    result.update(run=run, name=manifest["scenario_name"], fps=manifest["shim_fps"])
    (home / f"motion/mount-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    parser.add_argument("--retail", type=int, help="Retail run of the same mounted control")
    args = parser.parse_args()
    for run in args.runs:
        print(json.dumps(measure(Path(os.environ["VIBQA_HOME"]), run, args.retail)))
