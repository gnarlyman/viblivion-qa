"""Measure the Khajiit overtake independently of camera motion in Motion Lab."""

import argparse
import json
import os
import re
from pathlib import Path

import numpy as np

if __package__:
    from .directions import validate_clock
else:
    from directions import validate_clock


def series(a, *fields):
    return np.column_stack([a[k] for k in fields])


def project(camera, right, forward, point):
    """Project a world point into the unzoomed 640x480, 75-degree capture."""
    delta = point - camera
    depth = np.sum(forward * delta, axis=1)
    up = np.cross(right, forward)
    scale = 320 / np.tan(np.radians(37.5)) / np.maximum(depth, 1)
    x = 320 + scale * np.sum(right * delta, axis=1)
    y = 240 - scale * np.sum(up * delta, axis=1)
    return np.column_stack((x, y)), depth, scale


def relative_motion(depth, valid):
    """How often the faster runner moves back toward a forward-facing viewer."""
    steps = np.diff(depth)[valid[1:] & valid[:-1]]
    return dict(
        intervals=int(steps.size), backward=int(np.sum(steps < -0.001)), holds=int(np.sum(abs(steps) < 0.001))
    )


def stats(points, valid, intervals=None):
    # Normalize only the change metric. Holds remain actual repeated poses.
    step = np.diff(points, axis=0)
    speed = np.linalg.norm(step, axis=1)
    active = valid[1:] & valid[:-1]
    triples = active[:-1] & active[1:]
    if intervals is not None:
        if len(intervals) != len(points) or not np.all(np.isfinite(intervals) & (intervals > 0)):
            raise ValueError("Invalid interval weights")
        step = step / intervals[1:, None]
    changes = np.linalg.norm(np.diff(step, axis=0), axis=1)
    return dict(
        intervals=int(sum(active)),
        holds=int(sum(active & (speed < 0.001))),
        median_change=float(np.median(changes[triples])) if triples.any() else None,
        p95_change=float(np.percentile(changes[triples], 95)) if triples.any() else None,
    )


def check_clock(dt, fps):
    """Reject time drift even when the timer rounds frames to milliseconds."""
    nominal = 1.0 / fps
    phase = np.cumsum(dt - nominal)
    if not np.all(np.isfinite(dt) & (dt > 0)) or np.ptp(np.r_[0, phase]) > 0.00101:
        raise ValueError("Unexpected frame time")


def poses(home, run):
    base = home / f"artifacts/vib_run_{run}"
    data = json.loads((home / f"motion/{run}.json").read_text())
    s = data["summary"]
    manifest = json.loads((base / "manifest.json").read_text())
    case = manifest["harness_shots_encoding"]["motion"]
    if not case["fixture"].startswith("market_") or case["view"] != "fp":
        raise ValueError("Requires a first-person market probe")

    def read(suffix):
        return np.genfromtxt(home / f"traces/vib_run_{run}{suffix}.csv", names=True, delimiter=",")

    a, b = read(""), read("_market")
    # The first render after closing the setup console supplies the first
    # loaded actor pose. Validate this anchor against input whenever present.
    first = s["start_label"] + 1
    events = (base / "shim.log").read_text(errors="replace")
    closes = re.findall(r"rel=(\d+) kbd dik=0x29 sc=\d+ down", events)
    close = max(int(x) for x in closes if int(x) < first)
    anchor = int(b["frame"][0]) + first - close
    if "start" in s and anchor != s["start"]:
        raise ValueError(f"Actor and input disagree on start frame {anchor} vs {s['start']}")
    labels = np.arange(first, s["end_label"] + 1)
    frames = labels - first + anchor
    aligned = []
    for stream in (a, b):
        rows = stream[(stream["frame"] >= frames[0]) & (stream["frame"] <= frames[-1])]
        if not np.array_equal(rows["frame"], frames):
            raise ValueError("Missing pose sample")
        aligned.append(rows)
    a, b = aligned
    if np.any(a["third"]) or not np.all(b["npcRace"] == 0x223C7) or not np.all(a["mode"] == case["mode"]):
        raise ValueError("Unexpected POV, actor or mode")
    if s["rates"]:
        stamps = [r["time"] for r in data["frames"] if s["start_label"] <= r["label"] <= s["end_label"]]
        validate_clock(a["dt"], stamps, s["rates"])
    else:
        check_clock(a["dt"], s["fps"])
    return s, labels, a, b


def cloth_motion(home, run, labels, chest, scale, visible, intervals):
    """Track the burgundy tunic across each triple of consecutive images."""
    import sys
    from collections import deque

    sys.path.insert(0, str(home / "vision"))
    import cv2 as cv

    cv.setNumThreads(1)
    images = deque(maxlen=3)
    vectors = []
    for k, label in enumerate(labels):
        if not visible[k]:
            images.clear()
            continue
        path = home / f"artifacts/vib_run_{run}/vib_f{label:05}.png"
        image = cv.imread(str(path))
        if image is None or image.shape[:2] != (480, 640):
            raise ValueError(f"Missing or unexpected frame {path}")
        images.append((cv.cvtColor(image, cv.COLOR_BGR2GRAY), image))
        if len(images) != 3:
            continue
        center, rgb = images[1]
        mask = np.zeros_like(center)
        x, y = np.rint(chest[k - 1]).astype(int)
        size = max(6, round(14 * scale[k - 1]))
        cv.ellipse(mask, (x, y), (size, size * 2), 0, 0, 360, 255, -1)
        b, g, r = cv.split(rgb.astype(np.int16))
        mask[(r < g + 13) | (r < b + 6) | (b < g + 4) | (g > 80)] = 0
        pts = cv.goodFeaturesToTrack(center, 70, 0.003, 3, mask=mask)
        if pts is None or len(pts) < 3:
            continue
        valid = np.ones(len(pts), dtype=bool)
        steps = []
        for target in (images[0][0], images[2][0]):
            options = dict(winSize=(13, 13), maxLevel=3)
            flow, ok, _ = cv.calcOpticalFlowPyrLK(center, target, pts, None, **options)
            back, rev, _ = cv.calcOpticalFlowPyrLK(target, center, flow, None, **options)
            valid &= ((ok & rev).ravel() != 0) & (np.linalg.norm((back - pts)[:, 0, :], axis=1) < 0.6)
            steps.append((flow - pts)[:, 0, :])
        if valid.sum() >= 3:
            # At frame k-1 the incoming interval ends at k-1, outgoing at k.
            change = np.median((steps[0] / intervals[k - 1] + steps[1] / intervals[k])[valid], axis=0)
            vectors.append((int(label) - 1, *map(float, change)))
    values = np.array([v[1:] for v in vectors])
    return dict(
        triples=len(vectors),
        median_change=float(np.median(np.linalg.norm(values, axis=1))) if vectors else None,
        samples=vectors,
    )


def measure(home, run):
    s, labels, a, b = poses(home, run)
    actor = series(a, "nx", "ny", "nz")
    world = series(b, "x", "y", "z")
    head = series(b, "headX", "headY", "headZ")
    foot = series(b, "footX", "footY", "footZ")
    if (np.linalg.norm(head - actor, axis=1) > 220).any() or (
        np.linalg.norm(foot - actor, axis=1) > 160
    ).any():
        raise ValueError("Missing skeleton")
    view = (series(a, "cx", "cy", "cz"), series(a, "r00", "r10", "r20"), series(a, "r01", "r11", "r21"))
    # Use a point on the torso and require an on-screen margin. Occlusion
    # and limb motion can still affect image metrics. Inspect the captures.
    chest, depth, scale = project(*view, 0.72 * head + 0.28 * actor)
    seen = (depth > 45) & (abs(chest[:, 0] - 320) < 295) & (abs(chest[:, 1] - 240) < 205)
    radius = max(1, round(s["fps"] / 60))
    # Preserve the established fixed-step metric for comparison to old reports.
    intervals = a["dt"] * s["fps"] if s["rates"] else np.ones(len(a))
    times = np.cumsum(a["dt"])
    dt = (times[2 * radius :] - times[: -2 * radius])[:, None]

    def velocity(x):
        v = (x[2 * radius :, :2] - x[: -2 * radius, :2]) / dt
        return np.pad(v, ((radius, radius), (0, 0)), mode="edge")

    npc = velocity(world)
    player = velocity(series(a, "x", "y", "z"))
    ns = np.linalg.norm(npc, axis=1)
    ps = np.linalg.norm(player, axis=1)
    running = (b["running"] > 0) & (ns > 100)
    visible = running & seen
    passing = visible & (ps > 80) & (ns > ps) & (np.sum(npc * player, axis=1) > 0.85 * ns * ps)
    eye, right, forward = view
    ahead = np.sum((actor - eye) * forward, axis=1)
    side = np.sum((actor - eye) * right, axis=1)
    nearby = passing & (abs(side) < 150)
    eligible = np.flatnonzero(visible)
    result = dict(
        run=run,
        name=s["name"],
        fps=s["fps"],
        rates=s["rates"],
        visible_seconds=float(np.sum(a["dt"][visible])),
        player_race=int(b["playerRace"][0]),
        elapsed=float(a["dt"].sum()),
        world_steps=int(a["executed"].sum()),
        max_xy_gap=float(np.linalg.norm((world - actor)[:, :2], axis=1).max()),
        dt_ms=[float(x * 1000) for x in [a["dt"].min(), a["dt"].max()]],
        final_speed=float(np.linalg.norm(world[-1, :2] - world[-2, :2]) / a["dt"][-1]),
        running=int(sum(running)),
        visible=int(sum(visible)),
        faster_alongside=int(sum(nearby)),
        relative=relative_motion(ahead, nearby),
        crosses_player=bool(
            nearby.any() and (ahead[: np.argmax(nearby)] < 0).any() and (ahead[nearby] > 0).any()
        ),
        visible_head=stats(head - actor, visible, intervals),
        visible_foot=stats(foot - actor, visible, intervals),
        visible_draw=stats(actor, visible, intervals),
        first=int(labels[eligible[0]]) if len(eligible) else None,
        last=int(labels[eligible[-1]]) if len(eligible) else None,
        simulation=stats(world, running, intervals),
        draw=stats(actor, running, intervals),
        head=stats(head - actor, running, intervals),
        foot=stats(foot - actor, running, intervals),
        projected=stats(chest, visible, intervals),
        camera=stats(view[0], visible, intervals),
        cloth=cloth_motion(home, run, labels, chest, scale, visible, intervals),
    )
    (home / f"motion/market-{run}.json").write_text(json.dumps(result, allow_nan=False, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    for i in parser.parse_args().runs:
        row = measure(Path(os.environ["VIBQA_HOME"]), i)
        print(
            i,
            row["name"][12:-2],
            row["running"],
            row["visible"],
            row["faster_alongside"],
            row["first"],
            row["last"],
            *[row[k]["holds"] for k in ("simulation", "draw", "head", "foot")],
            row["projected"]["median_change"],
            row["cloth"]["triples"],
            row["cloth"]["median_change"],
        )
