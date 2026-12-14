"""Check third-person camera response and actual obstruction during a recorded turn."""

import argparse
import json
import os
from itertools import pairwise
from pathlib import Path

import numpy as np


def first_step(x, sign, tolerance):
    hits = np.flatnonzero(np.asarray(x) * sign > tolerance)
    return int(hits[0]) if len(hits) else None


def turn_response(dx, view, pixels):
    """View and pixel values are differences on the very same pairs of frames."""
    if not len(dx) or len(view) != len(dx) or len(pixels) != len(dx):
        raise ValueError("Incomplete turn")
    if not np.isfinite([dx, view]).all() or np.any(dx == 0):
        raise ValueError("Expected continuous mouse motion")
    signs = np.sign(dx)
    edges = np.r_[0, np.flatnonzero(np.diff(signs)) + 1, len(dx)]
    response = []
    for i, j in pairwise(edges):
        section = view[i:j]
        sign = signs[i]
        flow = np.array(pixels[i:j], dtype=float)
        # Positive mouse X rotates the view right and shifts distant scenery left.
        screen = None
        hit = first_step(flow, -sign, 0.04)
        if hit is not None and np.isfinite(flow[: hit + 1]).all():
            screen = hit
        response.append(
            dict(
                offset=int(i),
                direction=int(sign),
                frames=int(j - i),
                camera_delay=first_step(section, sign, 1e-5),
                image_delay=screen,
                opposed=int(np.sum(section * sign < -1e-5)),
                held=int(np.sum(abs(section) <= 1e-5)),
                image_missing=int(np.sum(~np.isfinite(flow))),
                sweep_degrees=float(np.degrees(section.sum())),
            )
        )
    return response


def open_path_dip(radius, clear):
    """Largest zoom in and back out within one uninterrupted clear interval."""
    edges = np.flatnonzero(np.diff(np.r_[False, clear, False]))
    worst, index = 0.0, None
    for start, stop in edges.reshape(-1, 2):
        r = radius[start:stop]
        before = np.maximum.accumulate(r)
        after = np.maximum.accumulate(r[::-1])[::-1]
        dip = np.minimum(before, after) - r
        k = int(np.argmax(dip))
        if dip[k] > worst:
            worst, index = float(dip[k]), int(start + k)
    return worst, index


def check_cast(pose, cast):
    # A slow render interval can include several camera passes. Validate
    # each pass, then measure what was actually drawn at the end of each group.
    ends = np.flatnonzero(np.r_[np.diff(cast["frame"]) != 0, True]) if len(cast) else np.array([], dtype=int)
    if (
        len(pose) < 2
        or not np.array_equal(pose["frame"], cast["frame"][ends])
        or np.any(np.diff(pose["frame"]) != 1)
    ):
        raise ValueError("Missing or reordered camera pass")
    starts = np.r_[0, ends[:-1] + 1]
    if not all(np.isfinite(cast[field]).all() for field in cast.dtype.names):
        raise ValueError("Nonfinite camera trace")
    if not cast["sampled"].all() or cast["snap"].any() or not pose["third"].all() or pose["vanity"].any():
        raise ValueError("Expected regular third-person gameplay")
    if np.any(cast["dt"] <= 0) or np.max(abs(np.add.reduceat(cast["dt"], starts) - pose["dt"])) > 1e-6:
        raise ValueError("Wrong camera clock")
    for k in "xyz":
        if np.max(abs(pose["c" + k] - cast["p" + k][ends])) > 0.001:
            raise ValueError("Camera position differs at draw")
    if not np.array_equal(cast["before"][1:], cast["after"][:-1]):
        raise ValueError("Unobserved distance update")
    limit = np.minimum(cast["before"] + cast["zoom"], cast["clearance"])
    radius = np.clip(limit, cast["minDist"], cast["maxDist"])
    if np.max(abs(radius - cast["after"])) > 0.001:
        raise ValueError("Unexpected camera radius")
    distance = np.sqrt(sum((cast["p" + k] - cast["a" + k]) ** 2 for k in "xyz"))
    if np.max(abs(distance - radius)) > 0.01:
        raise ValueError("Degenerate camera direction or missing transform")
    # Pick can report raw hits even if all contacts are filtered. Only
    # count an obstruction when the cast actually reduced the radius.
    clipped = cast["clearance"] < cast["desired"] - 0.01
    center = cast["center"] if "center" in cast.dtype.names else cast["clearance"]
    if np.any((center < cast["desired"] - 0.01) & (cast["hit"] == 0)):
        raise ValueError("Shortened without a cast")
    if np.any(cast["clearance"] > center + 0.001):
        raise ValueError("Camera exceeded original clearance")
    probes = cast["probes"] if "probes" in cast.dtype.names else np.zeros(len(cast))
    if np.any((probes == 0) & (center > cast["clearance"] + 0.001)):
        raise ValueError("Unexpected secondary constraint")
    clipped = clipped[ends]
    distance = distance[ends]
    delta = np.diff(distance)
    k = int(np.argmin(delta)) + 1
    # Weight by the time each update spans. Compare with the original
    # center cast separately from the game's expansion after an obstruction.
    drawn = ends[1:]
    dt = pose["dt"][1:]
    desired = cast["desired"][drawn]
    if np.any(desired <= 0) or np.any(dt <= 0):
        raise ValueError("Invalid camera interval or desired radius")
    # A substep collision can force the camera inward even when clear at draw.
    center_open = np.logical_and.reduceat(center >= cast["desired"] - 0.01, starts)[1:]
    dip, valley = open_path_dip(radius[drawn], center_open)
    extra = (center[drawn] - cast["clearance"][drawn]) > 0.01
    recovering = (distance[1:] < desired - 0.01) & ~clipped[1:]
    velocity = delta / dt
    return dict(
        shortened=int(sum(clipped[1:])),
        raw_hits=int(sum(cast["hit"][ends[1:]])),
        passes=len(cast) - int(starts[1]),
        mean_probes=float(np.mean(probes[starts[1] :])),
        peak_probes=int(np.max(probes[starts[1] :])),
        max_margin=float(np.max(center - cast["clearance"])),
        mean_radius_fraction=float(np.average(distance[1:] / desired, weights=dt)),
        center_clear_seconds=float(dt[center_open].sum()),
        margin_while_clear_seconds=float(dt[center_open & extra].sum()),
        expanding_while_clear_seconds=float(dt[center_open & recovering].sum()),
        open_path_dip=dip,
        dip_pair_end=None if valley is None else valley + 1,
        peak_pull_speed=float(max(0, -min(velocity))),
        peak_speed_change=float(np.max(abs(np.diff(velocity)), initial=0)),
        at_minimum=int(sum(limit[ends[1:]] <= cast["minDist"][ends[1:]])),
        fade_frames=int(sum(cast["fade"][ends[1:]])),
        radius_range=[float(distance.min()), float(distance.max())],
        peak_pull_over_zoom=float(max(0, -delta[k - 1] - np.sum(cast["zoom"][starts[k] : ends[k] + 1]))),
        largest_pull_in=float(max(0, -delta[k - 1])),
        pair_end=k,
        clipped_at_peak=bool(clipped[k]),
        max_expansion=float(max(0, max(delta))),
        peak_vertical_step=float(max(abs(np.diff(pose["cz"])))),
    )


def check_gate_turn(fixture, poses, fps):
    """Check the delivered input independently of the turn generator."""
    extended = fixture.endswith(("_back", "_long"))
    mask = 1 if fixture.startswith("gate_turn") else 2 if fixture.startswith("gate_slide") else 0
    duration = 2.4 if extended else 1.2
    if abs(len(poses) - duration * fps) >= 1 or np.any(poses["keys"] != mask) or np.any(poses["dy"]):
        raise ValueError("Wrong gate duration, movement or pitch")
    counts = poses["dt"] * 720
    if fixture.endswith("_back") or fixture == "gate_reverse":
        counts[len(poses) // 2 :] *= -1
    if np.max(abs(counts - poses["dx"])) > 0.01:
        raise ValueError("Gate pan timing or direction mismatch")
    if mask and np.ptp(poses["x"]) + np.ptp(poses["y"]) < 1:
        raise ValueError("Gate movement never started")


def samples(home, run):
    raw = json.loads((home / f"motion/{run}.json").read_text())
    s = raw["summary"]
    a = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    b = np.genfromtxt(home / f"traces/vib_run_{run}_camera.csv", names=True, delimiter=",")
    count = s["end_label"] - s["start_label"]
    if s.get("samples") != count:
        raise ValueError("Expected input throughout capture")

    def window(t):
        return t[(t["frame"] >= s["start"] - 1) & (t["frame"] < s["start"] + count)]

    v, c = window(a), window(b)
    if len(v) != count + 1:
        raise ValueError("Pose missing")
    fixture = s["name"].removeprefix("s_motion_tp_").rsplit("_", 1)[0]
    if fixture.startswith("gate_") and fixture not in ("gate_hold", "gate_side"):
        check_gate_turn(fixture, v[1:], s["fps"])
    return raw, v, c


def radius_bound(center, elapsed, radius, recovery):
    """Offline bound for a camera confined to the current line of sight."""
    if (
        not len(center)
        or len(center) != len(elapsed)
        or len(center) != len(recovery)
        or np.any(np.diff(np.r_[0, elapsed]) <= 0)
        or np.any(recovery < 0)
        or not np.isfinite([center, elapsed, recovery]).all()
        or not np.isfinite(radius)
    ):
        raise ValueError("Invalid clearance timeline")
    # To reach every later center limit while moving at most as fast
    # inward as the game normally extends outward, the last common
    # view must already be this close. This is a comparison, not a cap.
    limit = center + recovery
    j = int(np.argmin(limit))
    return dict(
        bound=float(min(limit[j], radius)),
        limiting_pair=j + 1,
        minimum_peak_speed_from_full=float(max(0, np.max((radius - center) / elapsed))),
    )


def compare_reversal(home, run, reverse):
    raw, a, c = samples(home, run)
    other, b, d = samples(home, reverse)
    s, t = raw["summary"], other["summary"]
    if (
        s["name"] not in ("s_motion_tp_gate_turn_long_6", "s_motion_tp_gate_slide_long_6")
        or s["name"].replace("_long_", "_back_") != t["name"]
        or s["fps"] != t["fps"]
        or s.get("rates") != t.get("rates")
        or len(a) != len(b)
    ):
        raise ValueError("Use matching continuation and reversal captures")
    check_cast(a, c)
    check_cast(b, d)
    split = int(np.flatnonzero(a["dx"] != b["dx"])[0])
    for field in ("dt", "dx", "keys", "x", "y", "z", "yaw", "pitch", "cx", "cy", "cz"):
        if not np.array_equal(a[field][:split], b[field][:split]):
            raise ValueError(f"Unmatched approach in {field}")
    ends = np.flatnonzero(np.r_[np.diff(c["frame"]) != 0, True])
    pivot = ends[split - 1]
    original = c["center"] if "center" in c.dtype.names else c["clearance"]
    limits = np.clip(original, c["minDist"], c["maxDist"])
    tail = ends[split:]
    elapsed = np.cumsum(a["dt"][split:])
    recovery = np.cumsum(c["zoom"][pivot + 1 :])[tail - pivot - 1]
    full = min(c["desired"][pivot], limits[pivot])
    return dict(
        run=run,
        reverse=reverse,
        shared_frames=split - 1,
        label=s["start_label"] + split - 1,
        available=float(full),
        actual=float(c["after"][pivot]),
        **radius_bound(limits[tail], elapsed, full, recovery),
    )


def measure(home, run):
    raw, v, c = samples(home, run)
    s = raw["summary"]
    count = len(v) - 1
    result = check_cast(v, c)
    if "extraUs" in c.dtype.names:
        # Report the diagnostic block in isolation. Several actor passes
        # can run in one rendered frame, so sum them before taking percentiles.
        starts = np.r_[0, np.flatnonzero(np.diff(c["frame"])) + 1]
        elapsed = np.add.reduceat(c["extraUs"], starts)[1:]
        result["probe_time_us"] = (
            None
            if np.median(elapsed) <= 0
            else dict(
                median=float(np.median(elapsed)),
                p95=float(np.percentile(elapsed, 95)),
                maximum=float(elapsed.max()),
            )
        )
    result.update(
        run=run, case=s["name"], fps=s["fps"], frames=count, peak_label=s["start_label"] + result["pair_end"]
    )
    if result["dip_pair_end"] is not None:
        result["dip_label"] = s["start_label"] + result["dip_pair_end"]
    if np.any(v["dx"][1:]):
        rows = [r for r in raw["frames"] if s["start_label"] < r["label"] <= s["end_label"]]
        if [r["label"] for r in rows] != list(range(s["start_label"] + 1, s["end_label"] + 1)):
            raise ValueError("Missing image pairs")
        pixels = [None if r["flow"] is None else r["flow"][0] for r in rows]
        view = np.diff(np.unwrap(np.arctan2(v["r01"], v["r11"])))
        result["turns"] = turn_response(v["dx"][1:], view, pixels)
        result["peak_yaw_error_degrees"] = float(np.degrees(np.max(abs(view - np.diff(np.unwrap(v["yaw"]))))))
    (home / f"motion/camera-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


def paired(home, retail, run):
    """Compare the same 72 mouse events and 27 consecutive image pairs at 60 FPS."""
    import re
    import sys

    if str(home / "vision") not in sys.path:
        sys.path.insert(0, str(home / "vision"))
    import cv2 as cv

    if __package__:
        from .analyze import optical
    else:
        from analyze import optical
    cv.setNumThreads(1)
    d = home / f"artifacts/vib_run_{run}"
    m = json.loads((d / "manifest.json").read_text())
    name = m["scenario_name"]
    if name not in {"s_edge_control_" + k + "_retail" for k in ("reverse", "pov_reverse", "arc_reverse")}:
        raise ValueError("Wrong reversal fixture")
    clock_mode = m["harness_overrides"].get("HAVOK:iPhysicsClockMode")
    if not m["clean_quit"] or m["shim_fps"] != 60 or (clock_mode is not None and clock_mode != "6"):
        raise ValueError("Wrong build settings")
    folder = home / f"golden/{name}/run_{retail}"
    log = (folder / "input.log").read_text(errors="replace")
    events = [
        (int(t), int(dx), int(dy))
        for t, dx, dy in re.findall(r"^IN frame=(\d+) mouse dx=(-?\d+) dy=(-?\d+)", log, re.M)
        if 2400 <= int(t) < 2472
    ]
    expected = [(t, 12 if t < 2436 else -12, 0) for t in range(2400, 2472)]
    if events != expected:
        raise ValueError("Retail mouse mismatch")
    v = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    v = v[v["dx"] != 0]
    if (
        not np.array_equal(v["dx"], [e[1] for e in expected])
        or v["dy"].any()
        or np.any(np.diff(v["frame"]) != 1)
    ):
        raise ValueError("Candidate mouse mismatch")
    walking = "_arc_" in name
    if (
        np.any(v["mode"] != 6)
        or np.any(v["third"] != ("_pov_" not in name))
        or np.any(v["keys"] != int(walking))
    ):
        raise ValueError("Wrong player state")
    inputs = [
        (int(t), edge)
        for t, edge in re.findall(r"^IN frame=(\d+) kbd dik=17 (down|up)", log, re.M)
        if 2400 <= int(t) <= 2472
    ]
    if inputs != ([(2400, "down"), (2472, "up")] if walking else []):
        raise ValueError("Retail walking mismatch")
    result = dict(retail=retail, run=run, name=name)
    for kind, source in [("retail", folder), ("vib", d)]:
        images = [
            cv.imread(str(source / f"{kind}_f{t:05}.png"), cv.IMREAD_GRAYSCALE) for t in range(2428, 2456)
        ]
        if any(im is None or im.shape != (480, 640) for im in images):
            raise ValueError("Missing turn screenshot")
        pairs = [optical(a, b) for a, b in pairwise(images)]
        if any(f is None for f in pairs):
            raise ValueError("Missing turn landmarks")
        dx = np.array(pairs)[:, 0]
        if max(dx[:8]) >= -0.04:
            raise ValueError("Initial pan not verified")
        first = first_step(dx[8:], 1, 0.04)
        result[kind + "_motion"] = dict(delay=first, dx=dx.tolist(), min_points=int(min(p[2] for p in pairs)))
    (home / f"motion/turn-{run}.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=int)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--retail", type=int)
    group.add_argument("--reverse", type=int)
    args = parser.parse_args()
    home = Path(os.environ["VIBQA_HOME"])
    for i in args.runs:
        if args.reverse:
            print(json.dumps(compare_reversal(home, i, args.reverse)))
            continue
        print(json.dumps(paired(home, args.retail, i) if args.retail else measure(home, i)))
