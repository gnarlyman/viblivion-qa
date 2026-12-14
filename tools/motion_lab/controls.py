"""Build matched Retail and mode 6 controls under the Motion Lab scratch profile."""

import hashlib
import json
import os
from pathlib import Path

if __package__:
    from .capture import commands, directions
else:
    from capture import commands, directions

BASE = "s_unified_third_person_npc_strafe_retail"
BRIDGE = dict(
    burst=2410, auto=2454, change=2436, tap=2460, opposed=2418, blend=2444, gait=2418, pov_gait=2418
)
BRIDGE.update(reverse=2436, pov_reverse=2436, arc_reverse=2436)
# Include the approach, R release, and a final check after recentering.
BRIDGE.update(orbit_exit_walk=2457, orbit_exit_limit=2457, orbit_exit_up=2457)
BRIDGE.update(pov_orbit_exit_walk=2457, pov_orbit_exit_pitch=2457)
# A short POV key press switches both engines to first person.
STOPS = ("stop_walk", "stop_run", "stop_turn", "stop_lowered")
for route in ("eight", "eight_run", *STOPS):
    BRIDGE[route] = BRIDGE["pov_" + route] = 2400
WATER = dict(
    level=(-25, 0),
    dive=(-25, 55),
    rise=(-140, -70),
    float=(-25, 0),
    jump=(-140, -70),
    idle_jump=(-100, 0),
    level_jump=(-95, 0),
    deep_jump=(-160, 0),
    high_jump=(-25, 0),
)
# Retail's millisecond timer cycles through 16, 17 and 17 ms. Sample the
# same jump in all three phases without changing stance or start position.
PHASES = {
    f"{kind}_early{offset}_jump": (f"{kind}_jump", offset) for kind in ("idle", "level") for offset in (1, 2)
}
WATER.update({name: WATER[base] for name, (base, _) in PHASES.items()})


def script(template, fixture):
    action_name, advance = PHASES.get(fixture, (fixture, 0))
    water = fixture in WATER
    if water:
        z, pitch = WATER[fixture]
        for source, dest in [
            ("SetPos X 6200", "SetPos X 5400"),
            ("SetPos Y 63424", "SetPos Y 65500"),
            ("SetPos Z 1030", f"SetPos Z {z}"),
            ("SetAngle X 4", f"SetAngle X {pitch}"),
            ("SetAngle Z 270", "SetAngle Z 0"),
        ]:
            if source not in template:
                raise ValueError(f"Missing staging command {source}")
            template = template.replace(source, dest)
        shots = [2370, 2398, *range(2399, 2408), *range(2432, 2440), *range(2468, 2475), 2490, 2510]
        title = f"# Lake Rumare, third-person {fixture} at heading zero, 60 Hz"
    else:
        center = BRIDGE[fixture]
        shots = [2399, *range(center - 5, center + 21), 2588 if fixture == "blend" else 2510]
        title = f"# Talos Bridge, third-person {fixture}, with default movement settings."
    if fixture in ("gait", "pov_gait"):
        action_name = "gait"
        title = f"# Talos Bridge, walk-run-walk, {fixture}, 60 Hz"
        shots = [2399, 2400, 2406, *range(2417, 2427), *range(2453, 2463), 2471, 2472, 2477, 2484, 2510]
    duration = 72
    route = fixture.removeprefix("pov_")
    if fixture.startswith("pov_orbit_exit_"):
        action_name = route
        title = f"# Talos Bridge, return to first person after {route}, 60 Hz"
    if route in ("reverse", "arc_reverse"):
        action_name = route
        title = f"# Talos Bridge, {fixture}, 60 Hz"
        shots = list(range(2428, 2456))
    if route in STOPS:
        # Last held pose at 2472. Cover the entire stop in both views.
        shots = [2399, *range(2468, 2495)]
        action_name = "walk" if route == "stop_walk" else "run"
        title = f"# Talos Bridge, {fixture}, 60 Hz"
        if route == "stop_turn":
            # Aim along the bridge at mid-turn to avoid the brazier.
            template = template.replace("SetPos X 6200", "SetPos X 6700").replace(
                "SetAngle Z 270", "SetAngle Z 248"
            )
    if route in directions.ROUTES:
        action_name = route
        duration = directions.ROUTES[route][1]
        title = f"# Talos Bridge, {fixture}, 60 Hz"
        stop = 2400 + duration
        shots = [2399, 2400]
        for offset, _ in directions.edges(route, duration)[1:-1]:
            shots.extend(2400 + offset + i for i in (-1, 0, 1))
        shots.extend([stop - 1, stop, stop + 1, stop + 6, stop + 24])
    if fixture == "burst":
        # Preserve eight_run's inputs and spend the entire shot budget on W to S.
        action_name = "eight_run"
        duration = directions.ROUTES[action_name][1]
        shots = list(range(2399, 2427))
    lines = [title, *(f"# shot: {fixture}_{i} @{i}" for i in shots)]
    lines.extend(line for line in template.splitlines() if line[:1].isdigit() and int(line.split()[0]) < 2132)
    lines.extend(
        [
            "2132 text " + ("ToggleFirstPerson 0" if fixture == "gait" else "player.GetWalkSpeed"),
            "2188 key_down 0x1C",
            "2192 key_up 0x1C",
            "2240 key_down 0x29",
            "2244 key_up 0x29",
        ]
    )
    if fixture.startswith("pov_"):
        # A short press toggles the actual view on both engines. Retail
        # ignores the OBSE ToggleFirstPerson command.
        lines.extend(["2270 key_down 0x13", "2274 key_up 0x13"])
    if route == "stop_lowered":
        lines.extend(["2290 key_down 0x21", "2294 key_up 0x21"])
    if fixture == "blend":
        for i, duration in enumerate([4, 5, 6, 6, 6, 6, 7, 8]):
            start = 2400 + i * 22
            lines.extend([f"{start} key_down 0x11", f"{start + duration} key_up 0x11"])
    elif action_name in ("idle_jump", "deep_jump", "high_jump"):
        lines.extend([f"{2436 - advance} key_down 0x12", f"{2441 - advance} key_up 0x12"])
    elif fixture != "float":
        action = (
            ("riding_jump" if action_name in ("jump", "level_jump") else "walk") if water else action_name
        )
        events = commands(action, duration, 60)
        if route == "stop_turn":
            events = sorted(events + commands("reverse", duration, 60))
        for t, event in events:
            shift = advance if event.endswith(" 0x12") else 0
            lines.append(f"{2400 + t - shift} {event}")
    lines.extend(
        [
            "2600 key_down 0x29",
            "2604 key_up 0x29",
            "2620 text player.GetPos " + ("Z" if water else "X"),
            "2660 key_down 0x1C",
            "2664 key_up 0x1C",
            "2680 text player.GetPos Y",
            "2720 key_down 0x1C",
            "2724 key_up 0x1C",
            "2740 key_down 0x29",
            "2744 key_up 0x29",
        ]
    )
    return ("\n".join(lines) + "\n").encode(), shots


MOUNT = dict(walk="walk", steer="diag", gallop="run", jump="riding_jump", gait="gait")


def mount_script(template, fixture):
    """Use the same horse, activation and start interval on both engines."""
    shots = [3099, 3160, *range(3238, 3258), 3275, 3284, 3294, 3311, 3320, 3350]
    if fixture == "gait":
        shots = [3099, 3160, 3240, 3246, *range(3257, 3267), *range(3293, 3303), 3311, 3312, 3320, 3350]
    lines = [f"# Talos Bridge mounted {fixture}, 60 Hz", *(f"# shot: {fixture}_{i} @{i}" for i in shots)]
    lines.extend(
        line.replace("player.SetAngle X 4", "player.SetAngle X 0")
        for line in template.splitlines()
        if line[:1].isdigit() and int(line.split()[0]) < 2132
    )
    # Retail types one character per two frames. Leave enough time for
    # every command and Enter before the next line begins.
    for i, command in enumerate(
        (
            "prid 0004e28f",
            "enable",
            "moveto player",
            "SetPos X 6125",
            "SetPos Y 63424",
            "SetPos Z 1030",
            "SetAngle Z 180",
            "SetRestrained 0",
            "GetPos X",
            "GetPos Y",
            "GetPos Z",
            "player.SetAngle Z 270",
            "player.SetAngle X 0",
            "player.GetPos Z",
            "ToggleFirstPerson 0",
        )
    ):
        frame = 2150 + i * 61
        lines.extend([f"{frame} text {command}", f"{frame + 46} key_down 0x1C", f"{frame + 50} key_up 0x1C"])
    lines.extend(
        [
            "3072 key_down 0x29",
            "3076 key_up 0x29",
            "3080 key_down 0x21",
            "3084 key_up 0x21",
            "3096 face 0004E28F",
            "3100 key_down 0x39",
            "3106 key_up 0x39",
        ]
    )
    lines.extend(f"{3240 + t} {event}" for t, event in commands(MOUNT[fixture], 72, 60))
    lines.extend(
        line for line in template.splitlines() if line[:1].isdigit() and int(line.split()[0]) >= 3408
    )
    return ("\n".join(lines) + "\n").encode(), shots


def prepare(root):
    index = root / "index.json"
    data = json.loads(index.read_text())
    entries = {s["name"]: s for s in data["scenarios"]}
    template = (root / f"scripts/{BASE}.txt").read_text()
    for kind, fixture in [
        (k, f) for k, group in [("edge", BRIDGE), ("swim", WATER), ("mount", MOUNT)] for f in group
    ]:
        name = f"s_{kind}_control_{fixture}_retail"
        path = root / f"scripts/{name}.txt"
        raw, shots = (mount_script if kind == "mount" else script)(template, fixture)
        if path.exists() and path.read_bytes() != raw:
            raise ValueError(f"Another version of {name} already exists")
        path.write_bytes(raw)
        entries[name] = dict(
            entries[BASE],
            name=name,
            intent=f"Compare {fixture} movement with 60 Hz Retail",
            exit_frame=3685 if kind == "mount" else 2840,
            shot_frames=shots,
            source_sha256=hashlib.sha256(raw).hexdigest(),
            viblivion_ini_overrides={"HAVOK:iPhysicsClockMode": "6"},
        )
    data["scenarios"] = list(entries.values())
    index.write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    prepare(Path(os.environ["VIBQA_HOME"]) / "probe/scenarios")
