"""Stage terrain probes in bridge.txt's existing console slots."""

_PEDESTRIANS = {
    "npc_fixed_turn": "arc",
    "npc_fixed_strafe": "slide",
    "npc_fixed_diagonal": "diagonal_turn",
    "npc_fixed_pass": "walk",
    "npc_turn": "arc",
    "npc_strafe": "slide",
    "npc_diagonal": "diagonal_turn",
    "npc_pan": "yaw",
    "npc_pass": "walk",
    "npc_cross": "left",
    "npc_idle": "still",
}

_STREET = {"market_street": "run", "market_sprint": "run", "market_observe": "still", "market_stop": "still"}

_MARKET = {
    **_STREET,
    "market_parallel": "run",
    "market_overtake": "run",
    "market_follow": "run",
    "market_stationary": "still",
    "market_run": "run",
    "market_idle": "still",
    "market_walk": "walk",
    "market_lead": "run",
    "market_lane": "run",
    "market_ahead": "run",
    "market_watch": "still",
    "market_side": "diag",
    "market_pass": "run",
    "market_far": "run",
    "market_cross": "still",
    "market_slow": "run",
    "market_close": "run",
}

# Overlap the roughly 99 degree pans to cover all four sides of the gate.
_GATE_ANGLES = {"gate_pan": 164, "gate_west": 254, "gate_north": 344, "gate_east": 74}
# Continue beyond the original stop to reveal the next obstruction.
LONG_TURNS = {
    "gate_slide_long": "slide",
    "gate_slide_back": "slide_reverse",
    "gate_turn_long": "arc",
    "gate_pan_long": "yaw",
    "gate_turn_back": "arc_reverse",
}

ACTIONS = {
    **_MARKET,
    **_PEDESTRIANS,
    "swim": "walk",
    "dive": "walk",
    "surface": "walk",
    "surface_jump": "riding_jump",
    "hill_up": "walk",
    "hill_down": "walk",
    "collision": "walk",
    "stairs": "walk",
    "flat_run": "shallow_run",
    "flat_turn": "run_turn",
    **{name: "yaw" for name in _GATE_ANGLES},
    "gate_hold": "still",
    "gate_side": "right",
    "gate_reverse": "reverse",
    "gate_turn": "arc",
    "gate_slide": "slide",
    **LONG_TURNS,
    "stairs_turn": "arc",
    "swim_turn": "arc",
    "hill_up_turn": "arc",
    "horse": "walk",
    "horse_turn": "diag",
    "horse_jump": "riding_jump",
    "horse_run": "run",
    "horse_dismount": "dismount",
    "horse_settled": "walk",
    "horse_gallop": "run",
    "horse_gait": "gait",
    "horse_steer": "diag",
    "horse_takeoff": "riding_jump",
    "horse_exit": "dismount",
    "horse_live": "walk",
    "horse_ready": "walk",
    "horse_close": "walk",
    "horse_early": "walk",
    "horse_late": "walk",
    # G-124: still camera at the Bravil planter tree, night thunderstorm.
    # Only the wind moves the scenery, so the image metrics measure sway.
    "tree_storm": "still",
    # Same spot at noon, looking up so the canopy fills the tracked region.
    # G-130: the sway phase carries the wind of the weather picked at random
    # before the first console opens. That pick varies with FPS, build and
    # run, so compare sway paths only between runs with the same history.
    "tree_storm_canopy": "still",
}

# Exterior worldspace cells reached with `cow <world> <x> <y>` instead of `coc`.
_WORLD_CELLS = {"tree_storm", "tree_storm_canopy"}
# The bridge template's two `fw 00038EEE 1` lines stay in place, because
# --weather-sync accepts them as its pins. Override them later, after placement.
_STORM = {
    "tree_storm": {2165: "fw 00038EF1 1", 2243: "set gamehour to 22"},
    "tree_storm_canopy": {2165: "fw 00038EF1 1"},
}

# PositionWorld is unnecessary here. Keeping the same coc slot provides the
# runner's existing load window, followed by the weather pin and position slots.
# Angles use the game's convention: +X pitch looks down, yaw 270 faces west.
_STARTS = {
    # Deep Lake Rumare column from s_phys_water_plunge_bob_arrow. The engine
    # settles the swimmer before input, so the trace's starting Z can differ.
    "flat_run": ("ICTalosBridge03", (6700, 63424, 1030), 254, 4),
    # Center the full 99-degree running arc across the roadway. A west
    # start at the center instead climbs the curb and reaches the wall.
    "flat_turn": ("ICTalosBridge03", (6700, 63535, 1030), 220.5, 4),
    # Start the two-stick run facing into the bend so both legs stay on the deck.
    "pad_flat": ("ICTalosBridge03", (6700, 63424, 1030), 248, 4),
    "swim": ("ICTalosBridge03", (5400, 65500, -25), 0, 0),
    "dive": ("ICTalosBridge03", (5400, 65500, -25), 0, 55),
    "surface": ("ICTalosBridge03", (5400, 65500, -140), 0, -70),
    # The downhill start is frame 3007 of the Retail uphill reference R154,
    # with 8 units of vertical clearance and heading reversed.
    "hill_up": ("WeyeExterior", (2280, 64900, 175), 270, 8),
    "hill_down": ("WeyeExterior", (2188.511, 64904.832, 291.039), 90, 8),
    # Wooden Gate 0002B5C7 plus the proven s_lockpick_sneak stand-off
    # (-13.4, +47, -44.6). Face the closed gate and keep it locked.
    "collision": ("WarehouseLock", (1523.766, 2479, 7059.4), 164, 0),
    # Approach in s_g113_ic_hires_fps (32153, 69471, 3515), advanced
    # 236 units at yaw 206 toward the first stairs in the captured view.
    "stairs": ("ICMarketDistrict01", (32050, 69259, 3515), 206, 20),
    **{k: ("ICMarketDistrict01", (31796, 69954, 3520), 115, 4) for k in _MARKET},
    **{k: ("ICTalosBridge03", (6200, 63424, 1030), 270, 4) for k in _PEDESTRIANS},
    **{k: ("ICTalosBridge03", (6200, 63424, 1030), 270, 0) for k in ACTIONS if k.startswith("horse")},
    # docs/repro/bravil_bark: the trunk and canopy fill the upper middle of the view.
    "tree_storm": ("BravilWorld 16 -9", (66219.25, -35017.63, 404.02), 250.11, -15),
    "tree_storm_canopy": ("BravilWorld 16 -9", (66219.25, -35017.63, 404.02), 250.11, -40),
}

_STARTS.update(
    **{name: (*_STARTS["collision"][:2], angle, 0) for name, angle in _GATE_ANGLES.items()},
    gate_hold=_STARTS["collision"],
    gate_side=_STARTS["collision"],
    gate_reverse=_STARTS["collision"],
    gate_turn=_STARTS["collision"],
    gate_slide=_STARTS["collision"],
    **dict.fromkeys(LONG_TURNS, _STARTS["collision"]),
    stairs_turn=_STARTS["stairs"],
    swim_turn=_STARTS["swim"],
    surface_jump=_STARTS["surface"],
    hill_up_turn=_STARTS["hill_up"],
)

_GAIT_SLOTS = (2165, 2243, 2321, 2397, 2483, 2569)
_WALK_GAIT = (
    "SetGS fMoveCharWalkMin 120.0",
    "SetGS fMoveCharWalkMax 120.0",
    "SetGS fMoveNoWeaponMult 1.0",
    "SetGS fMoveRunMult 1.0",
    "SetGS fMoveRunAthleticsMult 0.0",
    "SetGS fMoveEncumEffectNoWea 0.0",
)
_HILL_GAIT = (
    "player.SetAV Speed 40",
    "player.SetAV Athletics 0",
    "SetGS fMoveNoWeaponMult 1.0",
    "SetGS fMoveRunMult 1.5",
    "SetGS fMoveRunAthleticsMult 0.0",
    "SetGS fMoveEncumEffectNoWea 0.0",
)


def _setup_block(script: str, slots: list[str]) -> str:
    start, end = script.index("2165 clipboard"), script.index("3023 clipboard")
    template = script[start : script.index("2243 clipboard")].splitlines()
    block = []
    for i, command in enumerate(slots):
        for line in template:
            frame, event = line.split(" ", 1)
            block.append(f"{int(frame) + 35 * i} {event.replace('player.GetWalkSpeed', command)}")
    return script[:start] + "\n".join(block) + "\n" + script[end:]


def stage(script: str, setting: str) -> str:
    """Apply terrain setup while leaving the A-down/A-up motion markers intact."""
    try:
        cell, (x, y, z), yaw, pitch = _STARTS[setting]
    except KeyError:
        raise ValueError(f"Unknown terrain setting: {setting}") from None

    commands = {
        1003: "stopquest Tutorials",
        1053: "tai",  # Toggle global AI before selecting any reference.
        1127: f"cow {cell}" if setting in _WORLD_CELLS else f"coc {cell}",
        1815: f"player.SetPos X {x}",
        1883: f"player.SetPos Y {y}",
        1951: f"player.SetPos Z {z}",
        2019: f"player.SetAngle Z {yaw}",
        2087: f"player.SetAngle X {pitch}",
        2611: "00185fe1.disable",
        2649: "stopquest MQ01",
        2699: "player.GetAngle Z",
        2769: "player.GetPos X",
        2819: "player.GetPos Y",
        2869: "player.GetPos Z",
        2919: "player.GetWalkSpeed",
        2969: "player.GetRunSpeed",
        3023: "ToggleFirstPerson 1",
        3521: "player.GetPos Z",
        3561: "player.GetDistance 0002B5C7"
        if setting == "collision" or setting.startswith("gate_")
        else "player.GetWalkSpeed",
    }
    if setting.startswith("horse"):
        commands.update(
            {
                2165: "prid 0004e28f",
                2243: "enable",
                2321: "moveto player",
                2397: "SetPos X 6100",
                2483: "SetPos Y 63424",
                2569: "SetPos Z 1030",
                2611: "SetAngle Z 180",
                2649: "SetRestrained 0",
                2699: "GetPos X",
                2769: "GetPos Y",
                2819: "GetPos Z",
                2869: "player.SetAngle Z 270",
                2919: "player.SetAngle X 0",
                2969: "player.GetPos Z",
            }
        )
    elif setting == "collision" or setting.startswith(("stairs", "gate_")):
        commands.update(zip(_GAIT_SLOTS, _WALK_GAIT, strict=True))
    elif setting.startswith("hill_"):
        commands.update(zip(_GAIT_SLOTS, _HILL_GAIT, strict=True))
        # The bridge run never modifies this setting. Match the uphill probe
        # in which both the weapon-out and empty-hand penalties are disabled.
        commands[2769] = "SetGS fMoveEncumEffect 0.0"

    elif setting in _STORM:
        commands.update(_STORM[setting])

    if setting.startswith("horse"):
        commands[1053] = "stopquest MQ01"
        commands[2165] = "prid 0004e28f"
        if setting == "horse_close":
            commands[2397] = "SetPos X 6125"
    if setting in _MARKET:
        # Hassiri, a persistent Khajiit. Use the eastbound guard package to
        # follow the district path grid. No further placements during play.
        nx, ny = {
            "market_lead": (31024, 70388),
            "market_far": (30292, 70972),
            "market_close": (31506, 70185),
        }.get(setting, (30613, 70770))
        controlled = setting in _STREET or setting in (
            "market_parallel",
            "market_overtake",
            "market_follow",
            "market_stationary",
        )
        if controlled or setting in (
            "market_lane",
            "market_ahead",
            "market_watch",
            "market_side",
            "market_pass",
        ):
            # Run down the straight west approach before the crowded junction.
            x, y = (31024, 70302) if setting != "market_follow" else (30922, 70350)
            commands[1815] = f"player.SetPos X {x}"
            commands[1883] = f"player.SetPos Y {y}"
            commands[2019] = "player.SetAngle Z 112"
            nx, ny = 30613, 70770
            if setting in _STREET:
                nx, ny = 30770, 70484
            if setting == "market_side":
                commands[2019] = "player.SetAngle Z 157"
            if setting == "market_watch":
                commands[2019] = "player.SetAngle Z 72"
            close = {"market_pass": 3176, "market_overtake": 3171, "market_ahead": 3140}.get(setting, 3158)
            if setting in _STREET:
                close = 3210 if setting == "market_sprint" else 3196
            script = script.replace("3072 key_down", f"{close} key_down").replace(
                "3076 key_up", f"{close + 4} key_up"
            )
        commands[1003] = "player.SetAV Speed 35"
        commands[1053] = "player.SetAV Athletics 10"
        if setting == "market_cross":
            commands[2019] = "player.SetAngle Z 28"
        commands.update(
            dict(
                zip(
                    (*_GAIT_SLOTS, 2611, 2649, 2699, 2769, 2819, 2869, 2919, 2969),
                    (
                        "prid 0001FDDA",
                        "enable",
                        f"moveto player {nx - x} {ny - y} 0",
                        f"SetPos X {nx}",
                        f"SetPos Y {ny}",
                        "SetPos Z 3512" if setting in _STREET else "SetPos Z 3538",
                        "SetAngle Z 115",
                        "SetRestrained 0",
                        "SetActorsAI 1",
                        "SetAV Speed 50" if setting == "market_slow" else "SetAV Speed 100",
                        "SetAV Athletics 80",
                        "SetForceRun 1",
                        "AddScriptPackage 00085E4D" if setting in _STREET else "AddScriptPackage 0001C312",
                        "SetGS fAIMinGreetingDistance 0" if controlled else "GetPos X",
                    ),
                    strict=True,
                )
            )
        )
        if setting in _STREET:
            # A single Travel destination, with no schedule or proximity condition.
            # Both the marker and Hassiri stay on the road below the curb.
            tx, ty = (31340, 70254) if setting == "market_stop" else (32000, 69970)
            slots = [
                "prid 00085E49",
                f"moveto player {tx - x} {ty - y} 0",
                f"SetPos X {tx}",
                f"SetPos Y {ty}",
                "SetPos Z 3512",
            ]
            slots.extend(
                commands.pop(k) for k in (*_GAIT_SLOTS, 2611, 2649, 2699, 2769, 2819, 2869, 2919, 2969)
            )
            script = _setup_block(script, slots)
    if setting in _PEDESTRIANS:
        # Keep the original times for the camera switch and movement.
        # Set all three coordinates explicitly, including the bridge deck.
        commands.update(
            {
                1003: "player.additem 00019171 1",
                1053: "player.equipitem 00019171",
                3521: "GetPos X",
                3561: "GetPos Y",
            }
        )
        # Keep the third NPC clear of the player and the chase camera for
        # repeatable comparisons. Other probes intentionally permit wandering.
        third = (
            ("00185FE1", 5940, 63324, 58, 1)
            if setting.startswith("npc_fixed_")
            else ("00185FE1", 6320, 63255, 270, 0)
        )
        slots = []
        for ref, x, y, yaw, restrained in (
            ("0001D20A", 6010, 63535, 120, 1),
            ("0002A1C3", 6170, 63632, 185, 1),
            third,
        ):
            slots.extend(
                [
                    f"prid {ref}",
                    "enable",
                    f"SetRestrained {restrained}",
                    f"moveto player {x - 6200} {y - 63424} 0",
                    f"SetPos X {x}",
                    f"SetPos Y {y}",
                    "SetPos Z 1030",
                    f"SetAngle Z {yaw}",
                ]
            )
        for slot in (*_GAIT_SLOTS, 2611, 2649, 2699, 2769, 2819, 2869, 2919, 2969):
            commands.pop(slot, None)
        script = _setup_block(script, slots)
    missing = set(commands)
    lines = []
    for line in script.splitlines():
        frame, _, _ = line.partition(" clipboard ")
        if frame.isdecimal() and int(frame) in missing:
            slot = int(frame)
            line = f"{slot} clipboard {commands[slot]}"
            missing.remove(slot)
        lines.append(line)
    if missing:
        raise ValueError(f"Missing bridge clipboard slots: {sorted(missing)}")
    if lines[0].startswith("# First person, bridge"):
        lines[0] = f"# First-person terrain probe ({setting}) in {cell}"
    script = "\n".join(lines) + "\n"
    if setting.startswith("horse"):
        script = script.replace(
            "3240 key_down 0x1E",
            "3092 face 0004E28F\n3100 key_down 0x39\n3105 key_up 0x39\n3240 key_down 0x1E",
        )
    if setting != "horse_live" and setting.startswith("horse"):
        script = script.replace("3092 face", "3080 key_down 0x21\n3084 key_up 0x21\n3092 face")
        script = script.replace("3100 key_down", "3150 key_down").replace("3105 key_up", "3155 key_up")
    if setting in ("horse_early", "horse_late"):
        start = 3130 if setting == "horse_early" else 3160
        script = script.replace("3150 key_down", f"{start} key_down").replace(
            "3155 key_up", f"{start + 6} key_up"
        )
        script = script.replace("3092 face", f"{start - 4} face")
    if setting in (
        "horse_settled",
        "horse_gallop",
        "horse_gait",
        "horse_steer",
        "horse_takeoff",
        "horse_exit",
    ):
        script = script.replace("SetPos X 6100", "SetPos X 6125")
        script = script.replace("3150 key_down", "3100 key_down").replace("3155 key_up", "3106 key_up")
        script = script.replace("3092 face", "3096 face")
    return script
