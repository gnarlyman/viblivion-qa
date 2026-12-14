"""Register independent motion probes inside a scratch copy of the QA scenario tree."""

import hashlib
import json
import os
import sqlite3
from pathlib import Path

import pad
from directions import ROUTES
from terrain import ACTIONS, LONG_TURNS, stage

root = Path(os.environ["VIBQA_HOME"])
d = root / "probe/scenarios"
idx = d / "index.json"
data = json.loads(idx.read_text())
entries = {e["name"]: e for e in data["scenarios"]}
with sqlite3.connect((root / "db/vibqa.sqlite").resolve().as_uri() + "?mode=ro", uri=True) as db:
    rid = int(os.environ.get("MOTION_TIMELINE", "321"))
    timeline = db.execute("select scenario_name from runs where id=? and status='ok'", (rid,)).fetchone()
    if not timeline or timeline[0] != "s_unified_third_person_npc_strafe_retail":
        raise ValueError("Set MOTION_TIMELINE to the matched Talos Bridge Retail run")
template = Path(__file__).with_name("bridge.txt").read_text()
cases = {}
for view in ("fp", "tp"):
    for action in (
        "still",
        "yaw",
        "slow",
        "quantized",
        "pitch",
        "tilt",
        "sparse",
        "reverse",
        "walk",
        "back",
        "left",
        "right",
        "diag",
        "run",
        "sneak",
        "jump",
        "leap",
        "arc",
        "run_turn",
        "diagonal_turn",
        "back_turn",
        "strafe_right_turn",
        "arc_reverse",
        "arc_slow",
        "arc_quantized",
        "arc_sparse",
        "arc_jump",
        "slide",
        "orbit",
        "orbit_hold",
        "orbit_walk",
        "orbit_pitch",
        "orbit_left",
        "orbit_back",
        "orbit_exit_walk",
        "orbit_exit_side",
        "orbit_exit_pitch",
        "orbit_exit_limit",
        "orbit_exit_up",
        "orbit_exit_yaw",
        "change",
        "tap",
        "blend",
        "gait",
        "crouch",
        "always",
        "opposed",
        "auto",
        *ROUTES,
        *pad.ROUTES,
        *ACTIONS,
    ):
        modes = [5, 4] if action in ("yaw", "arc", "walk", "left") else [5]
        if action.startswith(("horse", "market_")) or action in (
            "orbit",
            "auto",
            "change",
            "gait",
            "tap",
            "flat_turn",
        ):
            modes = [5, 0]
        for mode in (*modes, 6):
            name = f"s_motion_{view}_{action}_{mode}"
            script = template
            if action in ACTIONS or action == "pad_flat":
                script = stage(template, action)
            if view == "tp":
                script = script.replace("ToggleFirstPerson 1", "ToggleFirstPerson 0")
            duration = ROUTES[action][1] if action in ROUTES else 144 if action in LONG_TURNS else 72
            stop = 3240 + duration
            text = script.replace("3312 key_up 0x1E", f"{stop} key_up 0x1E")
            target = d / "scripts" / (name + ".txt")
            target.write_bytes(text.encode())
            entries[name] = dict(
                status="unconfirmed",
                exit_frame=3685,
                world_anchor_frame=750,
                subsystem="Physics & Traps",
                source="viblivion-qa",
                owner_note="Render-cadence motion fixture",
                name=name,
                shot_frames=[3240, stop],
                intent="Render-cadence motion probe. Requires motion_lab/capture.py.",
                source_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                viblivion_ini_overrides={
                    "HAVOK:iPhysicsClockMode": str(mode),
                    **(pad.SETTINGS if action in pad.ROUTES else {}),
                },
            )
            cases[name] = dict(
                action=ACTIONS.get(action, action),
                fixture=action,
                view=view,
                mode=mode,
                timeline=[timeline[0], rid],
            )
            # One second has an integral number of frames at all the tested
            # rates. Keep the original 72-frame cases as rounding controls.
            if mode == 6 and action in ("flat_turn", "pad_flat", "pad_arc"):
                short = f"s_motion_{view}_1s_{action}_{mode}"
                raw = text.replace("3312 key_up 0x1E", "3300 key_up 0x1E").encode()
                if raw.count(b"3300 key_up 0x1E") != 1:
                    raise ValueError("Missing one-second release marker")
                (d / "scripts" / (short + ".txt")).write_bytes(raw)
                entries[short] = dict(
                    entries[name],
                    name=short,
                    shot_frames=[3240, 3300],
                    source_sha256=hashlib.sha256(raw).hexdigest(),
                )
                cases[short] = dict(cases[name], hold_seconds=1)
                # Check the actual first tick count in the trace. A changed
                # script marker can round back to the same displayed frame.
                for offset in ((1, 2, 3) if action == "pad_flat" else ()):
                    marker = "offset" if offset == 2 else f"offset{offset}"
                    shifted = f"s_motion_{view}_{marker}_1s_{action}_{mode}"
                    later = raw.replace(b"3240 key_down", f"{3240 + offset} key_down".encode())
                    later = later.replace(b"3300 key_up", f"{3300 + offset} key_up".encode())
                    (d / "scripts" / (shifted + ".txt")).write_bytes(later)
                    entries[shifted] = dict(
                        entries[short],
                        name=shifted,
                        shot_frames=[3240 + offset, 3300 + offset],
                        source_sha256=hashlib.sha256(later).hexdigest(),
                    )
                    cases[shifted] = dict(cases[short], offset=offset)
# Local renderer experiments share the same input and weather timeline.
# Keep renderer overrides on the game scenario, outside the Retail profile.
for name, case in list(cases.items()):
    if case["mode"] not in (5, 6) or case["fixture"] not in (
        "arc",
        "slide",
        "run_turn",
        "flat_turn",
        "diagonal_turn",
        "gate_turn",
        "gate_slide",
        "stairs_turn",
        "swim_turn",
        "hill_up_turn",
        "arc_jump",
        "arc_reverse",
        "arc_slow",
        "arc_quantized",
        "strafe_right_turn",
        "back_turn",
    ):
        continue
    synced = name[:-2] + "_sync_" + str(case["mode"])
    src = d / "scripts" / (name + ".txt")
    (d / "scripts" / (synced + ".txt")).write_bytes(src.read_bytes())
    settings = dict(entries[name]["viblivion_ini_overrides"])
    settings.update(
        {"Display:iPresentInterval": "1", "Display:iRHIWorkerThreads": "1", "Display:iRHIQueueDepth": "2"}
    )
    entries[synced] = dict(entries[name], name=synced, viblivion_ini_overrides=settings)
    cases[synced] = dict(case, vsync=True)
data["scenarios"] = list(entries.values())
idx.write_text(json.dumps(data, indent=2))
(root / "motion_cases.json").write_text(json.dumps(cases, indent=2))
print("Prepared", len(cases), "motion cases")
