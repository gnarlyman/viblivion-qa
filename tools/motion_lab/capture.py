"""Render-cadence input and consecutive captures in an isolated QA sweep.

Only use with the motion lab scenarios. The pinned Retail timeline supplies
load and weather timing. Its image scores are NOT comparisons of these inputs.
"""

import json
import os
import sys
from pathlib import Path

from vibqa import cli
from vibqa.db import Database
from vibqa.runners import viblivion_runner as vr

if __package__:
    from . import directions, pad
else:
    import directions
    import pad

cases = {}
RAW = vr.extract_shim_script_from_retail_script
OVERRIDES = vr.build_tier0_harness_overrides
LIST = Database.list_runs


def commands(action, n, fps):
    """Each event is an integer count or key state in a rendered frame."""
    if action in pad.ROUTES:
        return pad.commands(action, n, fps)
    if action in directions.ROUTES:
        return directions.commands(action, n, fps)
    if action.startswith("orbit_exit_"):
        # Use distinguishable pulses before, on and after key release.
        start, release = round(0.625 * fps), round(0.95 * fps)
        if release - start < 2 or release + 1 >= n:
            raise ValueError("Incomplete orbit exit window")
        pitch = action in ("orbit_exit_pitch", "orbit_exit_limit", "orbit_exit_up")
        side = action == "orbit_exit_side"
        gait = "right" if side else "walk" if action == "orbit_exit_walk" else None
        events = commands(gait, n, fps) if gait else []
        events.extend([(0, "key_down 0x13"), (release, "key_up 0x13")])
        length = release - start - 1
        upward = action == "orbit_exit_up"
        total = 543 if upward else 495 if action == "orbit_exit_limit" else 60 if pitch else 120
        steps = [round(i * total / length) for i in range(length + 1)]
        pulse = [4, 48 if action == "orbit_exit_limit" or upward else 9, 5]
        for i, value in enumerate([b - a for a, b in zip(steps[:-1], steps[1:], strict=True)] + pulse):
            x, y = (0, -value if upward else value) if pitch else (-value if side else value, 0)
            events.append((start + i, f"mouse_move {x} {y}"))
        return sorted(events)
    if action in ("orbit_hold", "orbit_walk", "orbit_pitch", "orbit_left", "orbit_back"):
        # Hold R through the half-second switch. Apply a known displacement only
        # while detached, release, then let the chase camera return to center.
        start, stop = round(0.625 * fps), round(0.875 * fps)
        release = round(0.95 * fps)
        events = [(0, "key_down 0x13"), (release, "key_up 0x13")]
        if action == "orbit_walk":
            events += commands("walk", n, fps)
        total = -120 if action == "orbit_left" else 360 if action == "orbit_back" else 120
        if action == "orbit_pitch":
            total = 60
        for i in range(stop - start):
            d = round(total * (i + 1) / (stop - start)) - round(total * i / (stop - start))
            x, y = (0, d) if action == "orbit_pitch" else (d, 0)
            events.append((start + i, f"mouse_move {x} {y}"))
        return sorted(events)
    if action == "shallow_run":
        # Turn through about 33 degrees over the bridge's centerline.
        steps = [round(t * 240 / fps) for t in range(n + 1)]
        return sorted(
            commands("run", n, fps)
            + [(i, f"mouse_move {steps[i + 1] - steps[i]} 0") for i in range(n) if steps[i] != steps[i + 1]]
        )
    combinations = {
        "run_turn": ("run", "yaw"),
        "diagonal_turn": ("diag", "yaw"),
        "back_turn": ("back", "yaw"),
        "strafe_right_turn": ("right", "yaw"),
        "arc_reverse": ("walk", "reverse"),
        "slide_reverse": ("left", "reverse"),
        "arc_slow": ("walk", "slow"),
        "arc_quantized": ("walk", "quantized"),
        "arc_sparse": ("walk", "sparse"),
        "arc_jump": ("riding_jump", "yaw"),
    }
    if action in combinations:
        gait, pan = combinations[action]
        return sorted(commands(gait, n, fps) + commands(pan, n, fps))
    keys = {
        "walk": (17,),
        "back": (31,),
        "left": (30,),
        "right": (32,),
        "diag": (17, 30),
        "arc": (17,),
        "slide": (30,),
        "jump": (18,),
        "run": (42, 17),
        "sneak": (29, 17),
        "leap": (17, 18),
        "orbit": (19,),
    }
    events = []
    for code in keys.get(action, ()):
        end = min(n, max(1, round(fps / 12))) if code in (18, 29) else n
        events.extend([(0, f"key_down 0x{code:02X}"), (end, f"key_up 0x{code:02X}")])
    if action == "blend":
        # Fit eight repeat presses and the final release inside the same
        # 2.7 second recording used for mounted exits.
        for i in range(8):
            start = round(i * 0.3 * fps)
            events.extend(
                [
                    (start, "key_down 0x11"),
                    (round((i * 0.3 + 0.1) * fps), "key_up 0x11"),
                ]
            )
        return events
    if action == "riding_jump":
        return sorted(
            commands("walk", n, fps)
            + [(n // 2, "key_down 0x12"), (n // 2 + max(1, round(fps / 12)), "key_up 0x12")]
        )
    if action in ("gait", "crouch", "always", "opposed", "auto", "dismount"):

        def hold(code, begin, end):
            return [(begin, f"key_down 0x{code:02X}"), (end, f"key_up 0x{code:02X}")]

        pulse = max(1, round(fps / 12))
        lo, hi = n // 4, 3 * n // 4
        if action == "auto":
            return hold(16, 0, pulse) + hold(31, hi, n)
        if action == "dismount":
            return hold(17, 0, n // 3) + hold(57, n // 2, n // 2 + pulse)
        if action in ("gait", "opposed"):
            modifiers = hold(42 if action == "gait" else 31, lo, hi)
        else:
            code = 29 if action == "crouch" else 58
            modifiers = hold(code, lo, lo + pulse) + hold(code, hi, hi + pulse)
        return sorted(hold(17, 0, n) + modifiers)
    if action == "change":
        return [(0, "key_down 0x1E"), (n // 2, "key_up 0x1E"), (n // 2, "key_down 0x20"), (n, "key_up 0x20")]
    if action == "tap":
        return [
            (i + j, cmd)
            for i in range(0, n, max(2, fps // 4))
            for j, cmd in enumerate(("key_down 0x11", "key_up 0x11"))
        ]
    if action in ("yaw", "pitch", "arc", "slide", "sparse", "reverse", "tilt", "slow", "quantized", "orbit"):
        for i in range(n):
            # The 720 count/s path is exact at 30, 60, 120, 144 and 240 Hz.
            def counts(t):
                return round(t * 720 / fps)

            x = counts(i + 1) - counts(i)
            y = 0
            if action == "slow":
                x = 1
            elif action == "quantized":
                x = round((i + 1) * 90 / fps) - round(i * 90 / fps)
            elif action == "sparse":
                x = 12 * (((i + 1) * 60 // fps) - (i * 60 // fps))
            elif action == "pitch":
                x, y = 0, x
            elif action == "tilt":
                y = x
            elif action == "reverse" and i >= n // 2:
                x = -x
            if x or y:
                events.append((i, f"mouse_move {x} {y}"))
    elif action not in keys and action != "still":
        raise ValueError(action)
    return sorted(events)


def sample_range(script):
    lines = script.splitlines()
    start, stop = [
        int(next(s.split()[0] for s in lines if s.endswith(t))) for t in (" key_down 0x1E", " key_up 0x1E")
    ]
    if stop <= start:
        raise ValueError("missing motion interval")
    return start, stop


def jitter_cycle(kw):
    rates = vr.parse_shim_jitter_rates(kw.get("shim_jitter", ""))
    if rates and (kw["shim_fps"] != 120 or rates not in ([90, 180], [80, 240])):
        raise ValueError("Motion lab jitter probes require a supported 120 FPS mean cycle")
    return rates


def jitter_turn(events, start, rates, speed=720, *, reverse=False):
    # Reject fractional mouse counts instead of quantizing the input.
    if any(speed % rate for rate in rates):
        raise ValueError("Turn speed requires fractional counts for this clock")
    adjusted = []
    for i, event in events:
        if event.startswith("mouse_move"):
            sign = -1 if reverse and event.startswith("mouse_move -") else 1
            if event != f"mouse_move {sign * (speed // 120)} 0":
                raise ValueError("Use a steady horizontal turn for a variable clock")
            event = f"mouse_move {sign * (speed // rates[(start + i - 1) % len(rates)])} 0"
        adjusted.append((i, event))
    return adjusted


def dispatch(script_text, **kw):
    script = RAW(script_text, **kw)
    name = kw["scenario_name"]
    if name not in cases:
        return script
    a, b = sample_range(script)
    events = commands(cases[name]["action"], b - a, kw["shim_fps"])
    rates = jitter_cycle(kw)
    # Discrete pulses straddling R release keep their original counts on
    # both short and long frames. Only continuous turns scale with time.
    if rates and not cases[name]["action"].startswith(("orbit_exit_", "pad_")):
        speed = 240 if cases[name]["action"] == "shallow_run" else 720
        events = jitter_turn(
            events,
            a,
            rates,
            speed,
            reverse=cases[name]["action"] in ("reverse", "arc_reverse", "slide_reverse"),
        )
    lines = [s for s in script.splitlines() if not s.endswith((" key_down 0x1E", " key_up 0x1E"))]
    at = next(
        (i for i, s in enumerate(lines) if s.strip() and s.split()[0].isdigit() and int(s.split()[0]) > a),
        len(lines),
    )
    lines[at:at] = [f"{a + i} {event}" for i, event in events]
    return "\n".join(lines) + "\n"


def captures(scenario, **kw):
    name = scenario["name"]
    if name in cases and os.environ.get("VIBQA_MOTION_WALL") == "1":
        return OVERRIDES(dict(scenario, shot_frames=[3470]), **kw)
    options, mapping = OVERRIDES(scenario, **kw)
    if name not in cases:
        return options, mapping
    rates = jitter_cycle(kw)
    if not kw["shim_full_shots"]:
        raise ValueError("A build with PDB harness_shots is required")
    fps = kw["shim_fps"]
    # The seed shots mark the start and end of the input on the paused world clock.
    t0, t1 = [float(s.removeprefix("HarnessShot_").removesuffix(".png")) for s in mapping]
    first = round(t0 * fps) - round(fps * 0.15)
    # Include the complete coast on the paired mouse and controller routes.
    # A quarter second can miss the last steps of a first-person turn.
    case = cases[name]
    tail = 0.5 if case["action"].startswith("pad_") or case.get("fixture") == "flat_turn" else 0.25
    last = round(t1 * fps) + round(fps * tail)
    if cases[name]["action"].startswith("orbit_exit_"):
        # Include several displayed frames after the half-second recenter.
        last = round(t0 * fps) + round(1.60 * fps)
    if cases[name]["action"] in ("dismount", "blend"):
        # Stop just before the post-run console opens at 2.8 seconds.
        last = round(t0 * fps) + round(2.7 * fps)
    if rates:
        # The engine consumes at most one shot per frame. Keep every later
        # request due even on the shorter interval. Verify actual timestamps
        # against the requested pattern independently during analysis.
        tokens = [
            f"{vr._fmt_sec_floor(first / fps + (i - first) / max(rates)):.6g}" for i in range(first, last + 1)
        ]
    else:
        tokens = [f"{vr._fmt_sec_floor(i / fps):.6g}" for i in range(first, last + 1)]
    if len(set(tokens)) != len(tokens):
        raise ValueError("Ambiguous shot names")
    full = ",".join(tokens)
    fallback = ",".join(tokens[:20])
    info = kw["shots_report"]
    info.update(
        shots=len(tokens),
        raw_len=len(full),
        encoded_len=len(fallback),
        shim_full_list=full,
        ini_dropped=len(tokens) - 20,
        ini_dropped_frames=list(range(first + 20, last + 1)),
        first_frame=first,
        last_frame=last,
        seed_start=t0,
        seed_end=t1,
        motion=cases[name],
        motion_rates=rates,
    )
    options = [(s, k, fallback if k == "sHarnessShots" else v) for s, k, v in options]
    return options, {f"HarnessShot_{t}.png": first + i for i, t in enumerate(tokens)}


def timeline(db, *args, **kw):
    case = cases.get(kw.get("scenario_name"))
    if kw.get("engine_kind") == "retail" and case:
        source, rid = case["timeline"]
        rows = LIST(db, *args, **{**kw, "scenario_name": source})
        # A shared setting such as VSync may require a new load timeline.
        # Allow the CLI to reuse a matching run for that exact case too.
        return [r for r in rows if int(r["id"]) == rid] + LIST(db, *args, **kw)
    return LIST(db, *args, **kw)


if __name__ == "__main__":
    HOME = Path(os.environ["VIBQA_HOME"])
    cases = json.loads((HOME / "motion_cases.json").read_text())
    vr.extract_shim_script_from_retail_script = dispatch
    vr.build_tier0_harness_overrides = captures
    Database.list_runs = timeline
    sys.exit(cli.main())
