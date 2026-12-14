"""Measure vertical travel and repeated reversals in a continuous swim."""

import argparse
import json
import os
from pathlib import Path

import numpy as np

PITCH = dict(swim=0, swim_turn=0, dive=55, surface=-70, surface_jump=-70)


def jump_window(frames, heights, press, fps):
    """Compare one second of motion, with a sample immediately before input."""
    indices = (frames >= press - 1) & (frames < press + fps)
    if not np.array_equal(frames[indices], np.arange(press - 1, press + fps)):
        raise ValueError("Incomplete jump timeline")
    z = heights[indices]
    if not np.isfinite(z).all():
        raise ValueError("Invalid position")
    rise = np.flatnonzero(z[1:] - z[0] > 0.001)
    return dict(start_z=float(z[0]), height=float(z.max() - z[0]), delay=int(rise[0]) if len(rise) else None)


def compare_jump(home, retail, run):
    """The Retail log samples before input, while the mode 6 trace samples after it."""
    from vibqa.compare.state_diff import parse_retail_state_log

    path = home / f"artifacts/vib_run_{run}/manifest.json"
    manifest = json.loads(path.read_text())
    name = manifest["scenario_name"]
    if not name.startswith("s_swim_control_") or not name.endswith("_jump_retail"):
        raise ValueError("Expected a paired swimming jump")
    script = (home / f"probe/scenarios/scripts/{name}.txt").read_text().splitlines()
    (press,) = [int(line.split()[0]) for line in script if line.endswith(" key_down 0x12")]
    samples = parse_retail_state_log(home / f"golden/{name}/run_{retail}/state.log")
    reference = jump_window(
        np.array([s.frame - 1 for s in samples]), np.array([s.pos[2] for s in samples]), press, 60
    )
    v = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    keys = np.flatnonzero(v["keys"].astype(int) & 16)
    if not len(keys) or keys[0] == 0 or np.any(np.diff(keys) != 1) or not v["swim"][keys[0] - 1]:
        raise ValueError("Expected one press while swimming")
    fps = int(manifest["shim_fps"])
    window = v[keys[0] : keys[0] + fps]
    if not np.all(window["mode"] == 6) or not np.allclose(window["dt"], 1 / fps, atol=1e-6):
        raise ValueError("Expected fixed frame duration in mode 6")
    return dict(
        scenario=name,
        fps=fps,
        retail=reference,
        candidate=jump_window(v["frame"], v["z"], v["frame"][keys[0]], fps),
    )


def stroke(v, fixture):
    """Include the frame before movement. Angles in Oblivion are positive down."""
    if fixture not in PITCH:
        raise ValueError("Expected a swimming fixture")
    if len(v) < 3 or (np.diff(v["frame"]) != 1).any() or (v["dt"][1:] <= 0).any():
        raise ValueError("Missing or invalid sample")
    if not v["swim"].all() or v["keys"][0] or not (v["keys"][1:].astype(int) & 1).all():
        raise ValueError("Expected uninterrupted forward swimming")
    if not np.allclose(np.degrees(v["pitch"]), PITCH[fixture], atol=0.001):
        raise ValueError("Unexpected swimming angle")
    z = v["z"]
    dz = np.diff(z)
    seconds = float(sum(v["dt"][1:]))
    # At this location the trace resolution is much finer than a thousandth of a unit.
    moving = np.flatnonzero(abs(dz) > 0.001)
    changes = np.flatnonzero(np.diff(np.sign(dz[moving]))) + 1
    result = dict(
        seconds=seconds,
        start_z=float(z[0]),
        end_z=float(z[-1]),
        height_change=float(z[-1] - z[0]),
        mean_vertical_speed=float(z[-1] - z[0]) / seconds,
        downward_travel=float(-sum(dz[dz < 0])),
        upward_travel=float(sum(dz[dz > 0])),
        reversal_frames=v["frame"][moving[changes] + 1].astype(int).tolist(),
        camera_z_span=float(np.ptp(v["cz"])),
    )

    if fixture == "surface_jump":
        press = np.flatnonzero(v["keys"].astype(int) & 16)
        if not len(press) or np.any(np.diff(press) != 1):
            raise ValueError("Expected one jump key press")
        start = press[0]
        state = np.flatnonzero(v["jump"])
        if not len(state) or state[0] < start or np.any(np.diff(state) != 1):
            raise ValueError("Expected a single jump after the press")
        before = z[start - 1]
        rise = np.flatnonzero(z[start:] - before > 0.001)
        if not len(rise) or state[-1] == len(v) - 1:
            raise ValueError("No completed water jump")
        result.update(
            jump_delay_frames=int(rise[0]),
            jump_state_ms=float(sum(v["dt"][state]) * 1000),
            jump_rise=float(max(z[start:]) - before),
            approach_z_span=float(np.ptp(z[max(0, start - 3) : start])),
        )
    return result


def measure(home, run):
    s = json.loads((home / f"motion/{run}.json").read_text())["summary"]
    path = home / f"artifacts/vib_run_{run}/manifest.json"
    manifest = json.loads(path.read_text())
    fixture = manifest["harness_shots_encoding"]["motion"]["fixture"]
    if s["run"] != run or s["name"] != manifest["scenario_name"]:
        raise ValueError("Wrong run")
    poses = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    window = poses[(poses["frame"] >= s["start"] - 1) & (poses["frame"] < s["start"] + s["samples"])]
    if len(window) != s["samples"] + 1:
        raise ValueError("Missing stroke endpoints")
    result = stroke(window, fixture)
    result.update(run=run, name=s["name"], fps=s["fps"], fixture=fixture)
    (home / f"motion/swimming-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    parser.add_argument("--retail", type=int, help="Retail run ID for a paired jump control")
    args = parser.parse_args()
    for run in args.runs:
        if args.retail is not None:
            print(run, json.dumps(compare_jump(Path(os.environ["VIBQA_HOME"]), args.retail, run)))
            continue
        m = measure(Path(os.environ["VIBQA_HOME"]), run)
        print(run, m["name"], m["fps"], round(m["mean_vertical_speed"], 4), len(m["reversal_frames"]))
