"""Deterministic weather and time-of-day script synchronization helpers."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from vibqa.probes import PREFIX as PROBE_PREFIX

CLEAR_WEATHER_ID = "00038EEE"
OBLIVION_WEATHER_ID = "00032E15"
DEFAULT_GAME_HOUR = 12.0
DEFAULT_SETTLE_FRAMES = 45

WEATHER_PIN_OPTOUT_SCENARIOS = frozenset(
    {
        "s_world_weather_cmds",
        "s_console_world_cmds",
        "s_wave3_particles_magic_effects",
        "s_weather_dawn_cloudy_overcast_audio",
        "s_menus_tour",
        # Interior-only (Weye inn): no sky to pin, and `set gamehour to 12` re-runs every
        # NPC schedule; suspected trigger of the ~28 off-screen G-38 actor diffs in the end
        # save (unpinned scenarios that never change GameHour show <= 7). Probe for G-38.
        "s_spawn_guard_fp",
        # H-153: main-menu-only (no world, no sky). The world-entry pin typed `fw`/`set gamehour`
        # into Retail's main-menu console and pushed every shot from frame 128 on by 191 frames.
        "s_startup_main_menu",
        "s_main_menu_movie_reset_flash",
    }
)

OBLIVION_PLANE_SCENARIOS = frozenset(
    {
        "s_oblivion_plane",
        "s_wave4_traps_hinges_oblivion_shaders",
    }
)

_POST_WORLD_BUFFER_FRAMES = 25
_CONSOLE_OPEN_SETTLE_FRAMES = 24
_INTER_CMD_GAP_FRAMES = 12
_POST_TELEPORT_SHORT_GAP_FRAMES = 15
_RETAIL_LOAD_GAP_THRESHOLD = 180
# H-126: earliest start of a pin moved ahead of a shot, after a `moveto`. H-124's fix types `fw`
# 40 frames after each `player.moveto`, and its pins took on both engines.
_POST_MOVETO_PIN_GAP_FRAMES = 40
# H-142: a pin typed inside a Retail load is dropped there, but viblivion's load pause replays it after
# the load, into gameplay (`fw 00038EEE 1` walks and jumps the player). The longest Retail cell load
# measured, from a `coc`/`coe`/`cow`'s Enter to its first gameplay frame, is 121 frames (95 teleports
# in every cached golden); cross-cell `player.moveto` loads measured 105-115. No pin after a cell
# change opens its console earlier than this many frames after the Enter.
_POST_CELL_LOAD_PIN_FLOOR_FRAMES = 140
_CELL_CHANGE_CMD_RE = re.compile(
    r"^(?:coc|centeroncell|coe|centeronexterior|cow|centeronworld)\b", re.IGNORECASE
)


_REPRO_CONSOLE_CMD_RE = re.compile(r"^(?:\d+(?:\.\d*)?:)?\s*repro\b", re.IGNORECASE)


def repro_weather_pin_skip_reason(ini_overrides: Sequence[tuple[str, str, str]]) -> str | None:
    """Return ``"repro"`` if an INI override starts an in-engine `@repro` script, else None (H-500).

    `General:sHarnessConsole=0.5:repro <file>` hands the run to the game's `repro` command. Runtime
    weather pins type into the console while the script is in `@wait`, leave a menu open and stall
    it; the repro guide makes scripts set their own weather and time, so such runs skip the pins.
    """
    for sec, key, val in ini_overrides:
        if (str(sec).lower(), str(key).lower()) != ("general", "sharnessconsole"):
            continue
        for cmd in str(val).split(";"):
            if _REPRO_CONSOLE_CMD_RE.match(cmd.strip()):
                return "repro"
    return None


def _post_teleport_load_safe_gap(teleport_cmd: str) -> int:
    """Frames after a teleport's Enter before a pin can open the console (H-126, H-57).

    A `coc`/`coe`/`cow` always loads a cell; a pin typed during the load loses its opening backquote.
    """
    if _CELL_CHANGE_CMD_RE.match(teleport_cmd.strip()):
        return _RETAIL_LOAD_GAP_THRESHOLD
    return _POST_MOVETO_PIN_GAP_FRAMES


def _teleport_enter_frame(
    events: list[tuple[int, int, str, str]], teleport_idx: int, block_end_idx: int
) -> int:
    """Frame of the Enter that runs the teleport at `teleport_idx` (its load starts there)."""
    for k in range(teleport_idx + 1, block_end_idx):
        if events[k][2] == "key_down" and events[k][3].lower() == "0x1c":
            return events[k][0]
    return events[block_end_idx - 1][0]

_SET_GAMEHOUR_RE = re.compile(r"\bset\s+gamehour\b", re.IGNORECASE)
_TELEPORT_CMD_RE = re.compile(
    r"^(?:coc|centeroncell|coe|centeronexterior|cow|centeronworld|player\.moveto|00000014\.moveto|moveto)\b",
    re.IGNORECASE,
)
_BARE_MOVETO_RE = re.compile(r"^moveto\b", re.IGNORECASE)
_PRID_RE = re.compile(r"^prid\s+(\S+)", re.IGNORECASE)
_PLAYER_REFS = {"player", "14", "00000014"}


def _is_player_teleport(events: list[tuple[int, int, str, str]], idx: int) -> bool:
    """True if the text event at `idx` teleports the player (H-118).

    `coc`/`coe`/`cow`/`player.moveto` always do. A bare `moveto` moves the console's selected ref, so
    it is a player teleport only when no ref was picked with `prid`, or the last `prid` picked the
    player; `prid 00066A0E` then `moveto player 60 28 0` moves the creature, not the player.
    """
    arg = events[idx][3].strip()
    if not _TELEPORT_CMD_RE.match(arg):
        return False
    if not _BARE_MOVETO_RE.match(arg):
        return True
    for j in range(idx - 1, -1, -1):
        _fr, _seq, op, prev = events[j]
        if op != "text":
            continue
        m = _PRID_RE.match(prev.strip())
        if m:
            return m.group(1).lower() in _PLAYER_REFS
    return True
_WEATHER_CMD_RE = re.compile(r"^(?:fw|forceweather)\s+([0-9a-fA-F]{8})\b", re.IGNORECASE)
_COMMENT_FRAME_RE = re.compile(r"^(#\s*(?:shot:|r\s)\S*.*?@)(\d+)(\b.*)$")


def _script_sets_gamehour(script_text: str) -> bool:
    """Return True if any non-comment event in script_text sets GameHour."""
    for raw_line in script_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if _SET_GAMEHOUR_RE.search(line):
            return True
    return False


def _format_game_hour(game_hour: float) -> str:
    val = float(game_hour)
    if val.is_integer():
        return str(int(val))
    return f"{val:g}"


def resolve_weather_policy(scenario_name: str | None, script_text: str) -> dict[str, Any]:
    """Resolve deterministic weather and GameHour pinning policy for a scenario."""
    name = (scenario_name or "").strip()
    if name.startswith(PROBE_PREFIX) or name in WEATHER_PIN_OPTOUT_SCENARIOS:
        return {
            "pin_weather": False,
            "weather_id": None,
            "pin_game_hour": False,
            "game_hour": None,
            "reason": f"opt_out:{name}",
        }

    has_gamehour = _script_sets_gamehour(script_text)
    is_oblivion = name in OBLIVION_PLANE_SCENARIOS
    weather_id = OBLIVION_WEATHER_ID if is_oblivion else CLEAR_WEATHER_ID
    pin_game_hour = not has_gamehour
    game_hour: float | None = DEFAULT_GAME_HOUR if pin_game_hour else None

    if is_oblivion:
        reason = "oblivion_plane_preserve_gamehour" if has_gamehour else "oblivion_plane"
    else:
        reason = "default_clear_preserve_gamehour" if has_gamehour else "default_clear"

    return {
        "pin_weather": True,
        "weather_id": weather_id,
        "pin_game_hour": pin_game_hour,
        "game_hour": game_hour,
        "reason": reason,
    }


def build_weather_pin_commands(
    scenario_name: str | None,
    script_text: str,
    *,
    include_game_hour: bool = True,
) -> list[str]:
    """Return deterministic console commands for weather/time pinning."""
    policy = resolve_weather_policy(scenario_name, script_text)
    if not policy["pin_weather"]:
        return []
    cmds: list[str] = []
    if policy["weather_id"]:
        cmds.append(f"fw {policy['weather_id']} 1")
    if include_game_hour and policy["pin_game_hour"] and policy["game_hour"] is not None:
        cmds.append(f"set gamehour to {_format_game_hour(float(policy['game_hour']))}")
    return cmds


def _typing_delay(cmd: str) -> int:
    return max(24, len(cmd) * 2 + 12)


def _emit_console_block(start_frame: int, cmds: list[str]) -> tuple[list[tuple[int, str, str]], int]:
    """Emit a shift-safe `0x29` -> commands -> `0x1C` -> `0x29` console block."""
    block: list[tuple[int, str, str]] = [
        (start_frame, "key_down", "0x29"),
        (start_frame + 4, "key_up", "0x29"),
    ]
    cur = start_frame + 4 + _CONSOLE_OPEN_SETTLE_FRAMES
    for cmd in cmds:
        block.append((cur, "text", cmd))
        enter_fr = cur + _typing_delay(cmd)
        block.append((enter_fr, "key_down", "0x1C"))
        block.append((enter_fr + 3, "key_up", "0x1C"))
        cur = enter_fr + 3 + _INTER_CMD_GAP_FRAMES
    close_fr = cur
    block.append((close_fr, "key_down", "0x29"))
    block.append((close_fr + 4, "key_up", "0x29"))
    return block, close_fr + 4


def _parse_script(script_text: str) -> tuple[list[str], list[tuple[int, int, str, str]]]:
    """Split script into header comment lines and chronologically sorted events."""
    header_comments: list[str] = []
    events: list[tuple[int, int, str, str]] = []
    saw_event = False
    seq = 0
    for raw_line in script_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            if not saw_event:
                header_comments.append(line)
            continue
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        try:
            fr = int(parts[0])
        except ValueError:
            continue
        saw_event = True
        op = parts[1].lower()
        arg = parts[2].strip() if len(parts) >= 3 else ""
        events.append((fr, seq, op, arg))
        seq += 1
    events.sort(key=lambda item: (item[0], item[1]))
    return header_comments, events


def _has_weather_pin_in_window(
    events: list[tuple[int, int, str, str]],
    start_idx: int,
    expected_weather_id: str,
    *,
    max_frame: int | None = None,
) -> bool:
    """Return True if an `fw`/`ForceWeather <expected_weather_id>` command already pins this span."""
    expected_upper = expected_weather_id.upper()
    for idx in range(start_idx, len(events)):
        fr, _seq, op, arg = events[idx]
        if max_frame is not None and fr > max_frame:
            break
        if op != "text":
            continue
        if _TELEPORT_CMD_RE.match(arg):
            break
        m = _WEATHER_CMD_RE.match(arg.strip())
        if m and m.group(1).upper() == expected_upper:
            return True
    return False


def _weather_pin_effective_frame(
    events: list[tuple[int, int, str, str]],
    start_idx: int,
    expected_weather_id: str,
    *,
    max_frame: int | None = None,
) -> int | None:
    """Frame a script `fw <expected_weather_id>` in the window takes effect (its Enter), or None.

    Same search as `_has_weather_pin_in_window`; the command applies when Enter is pressed, so a
    shot before that frame still sees the weather the teleport rolled (H-126).
    """
    expected_upper = expected_weather_id.upper()
    for idx in range(start_idx, len(events)):
        fr, _seq, op, arg = events[idx]
        if max_frame is not None and fr > max_frame:
            break
        if op != "text":
            continue
        if _TELEPORT_CMD_RE.match(arg):
            break
        m = _WEATHER_CMD_RE.match(arg.strip())
        if m and m.group(1).upper() == expected_upper:
            for k in range(idx + 1, len(events)):
                if events[k][2] == "key_down" and events[k][3].lower() == "0x1c":
                    return events[k][0]
                if events[k][2] == "text":
                    break
            return fr
    return None


def _console_open_at(events: list[tuple[int, int, str, str]], frame: int) -> int | None:
    """Index of the `0x29` press that left the console open at ``frame``, or None if it is closed.

    Tracks the backquote toggle over the events before ``frame``; a teleport command closes it.
    """
    open_idx: int | None = None
    for idx, (fr, _seq, op, arg) in enumerate(events):
        if fr >= frame:
            break
        if op == "key_down" and arg.lower() == "0x29":
            open_idx = idx if open_idx is None else None
        elif op == "text" and open_idx is not None and _is_player_teleport(events, idx):
            open_idx = None
    return open_idx


def _console_block_end_index(events: list[tuple[int, int, str, str]], teleport_idx: int) -> int:
    """Return index immediately after the console block containing `teleport_idx`.

    Handles both auto-closing teleports (`coc`/`coe`/`cow`/`player.moveto` ending at `0x1C`,
    with an optional legacy trailing `0x29` during Retail loads) and chained console commands
    such as `prid ...` / `moveto ...` / `SetAngle ...` / `0x29`.
    """
    n = len(events)
    k = teleport_idx + 1
    while k < n:
        _fr, _seq, op, arg = events[k]
        if op == "text" or (op in ("key_down", "key_up") and arg.lower() == "0x1c"):
            k += 1
        else:
            break
    if k < n and events[k][2] == "key_down" and events[k][3].lower() == "0x29":
        after_close = k + 1
        if (
            after_close < n
            and events[after_close][2] == "key_up"
            and events[after_close][3].lower() == "0x29"
        ):
            after_close += 1
        if after_close >= n or events[after_close][2] != "text":
            k = after_close
    return k


def _shift_events_from(
    events: list[tuple[int, int, str, str]],
    start_idx: int,
    delta: int,
) -> list[tuple[int, int, str, str]]:
    if delta <= 0:
        return events
    return [
        (fr + delta if idx >= start_idx else fr, seq, op, arg)
        for idx, (fr, seq, op, arg) in enumerate(events)
    ]


def _apply_shift_log_to_frame(frame: int, shifts: list[tuple[int, int]]) -> int:
    out = frame
    for threshold, delta in shifts:
        if out >= threshold:
            out += delta
    return out


def _update_comment_frames(header_comments: list[str], shifts: list[tuple[int, int]]) -> list[str]:
    if not shifts:
        return header_comments
    updated: list[str] = []
    for line in header_comments:
        m = _COMMENT_FRAME_RE.match(line)
        if m:
            old_fr = int(m.group(2))
            new_fr = _apply_shift_log_to_frame(old_fr, shifts)
            updated.append(f"{m.group(1)}{new_fr}{m.group(3)}")
        else:
            updated.append(line)
    return updated


def _inject_weather_pins_core(
    script_text: str,
    *,
    scenario_name: str | None = None,
    world_anchor_frame: int = 750,
    settle_frames: int = DEFAULT_SETTLE_FRAMES,
    shot_frames: Sequence[int] = (),
    legacy_short_gap: bool = False,
    shot_aware_pins: bool = True,
    load_safe_pins: bool = True,
) -> tuple[str, list[dict[str, Any]], list[tuple[int, int]], list[int], int]:
    """Inject shift-safe deterministic weather/GameHour console blocks and return shift metadata.

    ``legacy_short_gap`` reproduces the pre-H-57 placement, ``shot_aware_pins=False`` the
    pre-H-126 one, and ``load_safe_pins=False`` the pre-H-142 one; only to tell which scenarios a
    rule changes.
    """
    policy = resolve_weather_policy(scenario_name, script_text)
    cur_shots = [int(f) for f in shot_frames]
    header_comments, events = _parse_script(script_text)
    max_event_frame = events[-1][0] if events else 0
    if not policy["pin_weather"]:
        return script_text, [], [], cur_shots, max_event_frame

    weather_id = str(policy["weather_id"])
    settle = max(0, int(settle_frames))

    pin_events: list[dict[str, Any]] = []
    shifts: list[tuple[int, int]] = []
    seq_counter = len(events) + 1

    # 1. Post-world boot injection
    boot_cmds = build_weather_pin_commands(scenario_name, script_text, include_game_hour=True)
    boot_start = max(0, int(world_anchor_frame)) + _POST_WORLD_BUFFER_FRAMES
    boot_idx = next((idx for idx, ev in enumerate(events) if ev[0] >= boot_start), len(events))
    # H-23 layer 2: a script that opened its console just before the pin would have the pin's
    # backquote close it and its commands typed into gameplay (s_death_load: `t` opened Wait).
    # Run the pin first, at the frame the script opens its console; the script follows after.
    open_idx = None if legacy_short_gap else _console_open_at(events, boot_start)
    if open_idx is not None:
        boot_idx = open_idx
        boot_start = events[open_idx][0]
    if boot_cmds and not _has_weather_pin_in_window(
        events, boot_idx, weather_id, max_frame=boot_start + 350
    ):
        block_evs, close_end = _emit_console_block(boot_start, boot_cmds)
        ready_frame = close_end + settle
        ev_next = events[boot_idx][0] if boot_idx < len(events) else None
        sh_next = min((s for s in cur_shots if s >= boot_start), default=None)
        next_fr = min((x for x in (ev_next, sh_next) if x is not None), default=None)
        delta = 0
        if next_fr is not None and next_fr < ready_frame:
            delta = ready_frame - next_fr
            threshold = next_fr
            events = _shift_events_from(events, boot_idx, delta)
            cur_shots = [s + delta if s >= threshold else s for s in cur_shots]
            shifts.append((threshold, delta))
        inserted = [(fr, seq_counter + offset, op, arg) for offset, (fr, op, arg) in enumerate(block_evs)]
        seq_counter += len(block_evs)
        events = events[:boot_idx] + inserted + events[boot_idx:]
        pin_events.append(
            {
                "kind": "world_entry",
                "trigger": "world_anchor",
                "start_frame": boot_start,
                "end_frame": close_end,
                "ready_frame": ready_frame,
                "settle_frames": settle,
                "shift_applied": delta,
                "commands": list(boot_cmds),
                "weather_id": weather_id,
                "game_hour": policy["game_hour"],
            }
        )

    # 2. Post-teleport injections (`coc`, `coe`, `cow`, `player.moveto`, `moveto`)
    post_tp_cmds = build_weather_pin_commands(scenario_name, script_text, include_game_hour=False)
    scan_idx = 0
    while scan_idx < len(events):
        fr, _seq, op, arg = events[scan_idx]
        if op == "text" and _is_player_teleport(events, scan_idx):
            block_end_idx = _console_block_end_index(events, scan_idx)
            block_end_fr = events[block_end_idx - 1][0]
            window_max = (
                max(block_end_fr + 250, events[block_end_idx][0] + 150)
                if block_end_idx < len(events)
                else block_end_fr + 250
            )
            # H-126: a script `fw` pins the teleport only if no shot comes before it takes effect;
            # a shot in between compares the weather each engine rolled on the teleport (H-124).
            first_shot = (
                min((s for s in cur_shots if s > block_end_fr), default=None)
                if shot_aware_pins
                else None
            )
            if shot_aware_pins:
                script_pin_fr = _weather_pin_effective_frame(
                    events, block_end_idx, weather_id, max_frame=window_max
                )
                script_pinned = script_pin_fr is not None and (
                    first_shot is None or first_shot > script_pin_fr
                )
            else:
                script_pinned = _has_weather_pin_in_window(
                    events, block_end_idx, weather_id, max_frame=window_max
                )
            if not script_pinned:
                if block_end_idx < len(events):
                    next_fr = events[block_end_idx][0]
                    gap = next_fr - block_end_fr
                    # H-57: start at the script's next event, which its author timed for after the
                    # teleport's load. The legacy rule started a short gap 15 frames after the
                    # teleport, inside a `coc` load, where the block's opening backquote was lost
                    # and its closing one opened the console (inverting every later toggle).
                    pin_start = (
                        block_end_fr + _POST_TELEPORT_SHORT_GAP_FRAMES
                        if legacy_short_gap and gap < _RETAIL_LOAD_GAP_THRESHOLD
                        else next_fr
                    )
                elif load_safe_pins:
                    # H-142: nothing after the teleport says when its load ends; 15 frames put the
                    # pin inside a `coc` load. Any teleport can load (a cross-cell `moveto` too).
                    pin_start = block_end_fr + _RETAIL_LOAD_GAP_THRESHOLD
                else:
                    pin_start = block_end_fr + _POST_TELEPORT_SHORT_GAP_FRAMES
                if first_shot is not None and first_shot < pin_start:
                    # H-126: pin before the first shot, but not inside the teleport's load; the
                    # shot then moves past the pin's ready frame (the shift starts at the shot).
                    pin_start = max(first_shot, block_end_fr + _post_teleport_load_safe_gap(arg))
                if load_safe_pins and _CELL_CHANGE_CMD_RE.match(arg.strip()):
                    # H-142: whatever chose it (the script's next event too), a pin after a cell
                    # change waits out the longest Retail load.
                    pin_start = max(
                        pin_start,
                        _teleport_enter_frame(events, scan_idx, block_end_idx)
                        + _POST_CELL_LOAD_PIN_FLOOR_FRAMES,
                    )

                block_evs, close_end = _emit_console_block(pin_start, post_tp_cmds)
                ready_frame = close_end + settle
                ev_next = events[block_end_idx][0] if block_end_idx < len(events) else None
                sh_next = (
                    first_shot
                    if shot_aware_pins
                    else min((s for s in cur_shots if s >= pin_start), default=None)
                )
                next_thing = min((x for x in (ev_next, sh_next) if x is not None), default=None)
                delta = 0
                if next_thing is not None and next_thing < ready_frame:
                    delta = ready_frame - next_thing
                    threshold = next_thing
                    events = _shift_events_from(events, block_end_idx, delta)
                    cur_shots = [s + delta if s >= threshold else s for s in cur_shots]
                    shifts.append((threshold, delta))
                inserted = [
                    (ev_fr, seq_counter + offset, ev_op, ev_arg)
                    for offset, (ev_fr, ev_op, ev_arg) in enumerate(block_evs)
                ]
                seq_counter += len(block_evs)
                events = events[:block_end_idx] + inserted + events[block_end_idx:]
                pin_events.append(
                    {
                        "kind": "teleport",
                        "trigger": arg,
                        "start_frame": pin_start,
                        "end_frame": close_end,
                        "ready_frame": ready_frame,
                        "settle_frames": settle,
                        "shift_applied": delta,
                        "commands": list(post_tp_cmds),
                        "weather_id": weather_id,
                        "game_hour": None,
                    }
                )
                scan_idx = block_end_idx + len(inserted)
                continue
            scan_idx = block_end_idx
            continue
        scan_idx += 1

    updated_comments = _update_comment_frames(header_comments, shifts)
    lines = list(updated_comments)
    max_event_frame = 0
    for fr, _seq, op, arg in events:
        max_event_frame = max(max_event_frame, fr)
        lines.append(f"{fr} {op} {arg}".rstrip())
    updated_script = ("\n".join(lines) + "\n") if lines else ""
    return updated_script, pin_events, shifts, cur_shots, max_event_frame


# 2 = H-57: post-teleport pins start at the script's next event.
# 3 = H-126: a script `fw` after a post-teleport shot is not the teleport's pin; pins go before shots.
# 4 = H-142: a post-teleport pin never starts inside the teleport's Retail load.
WEATHER_PIN_RULE = 4


def weather_pin_rule_for_script(
    script_text: str,
    scenario_name: str | None = None,
    shot_frames: Sequence[int] = (),
) -> int | None:
    """The newest pin rule that changes this script's injected inputs, or None if none does.

    Retail goldens of such scenarios were captured with the old injected inputs, so their capture
    fingerprint records this rule and older goldens stop counting as current. Scripts that only
    H-57 changed keep rule 2 (and only H-126, rule 3), so their goldens stay valid.
    """
    shots = [int(f) for f in shot_frames]

    def _out(**kw: Any) -> tuple[str, list[int]]:
        r = _inject_weather_pins_core(script_text, scenario_name=scenario_name, shot_frames=shots, **kw)
        return r[0], r[3]

    rule4 = _out()
    rule3 = _out(load_safe_pins=False)
    if rule4 != rule3:
        return 4
    rule2 = _out(shot_aware_pins=False, load_safe_pins=False)
    if rule3 != rule2:
        return 3
    if rule2 != _out(shot_aware_pins=False, load_safe_pins=False, legacy_short_gap=True):
        return 2
    return None


def weather_pin_rule_changes_script(
    script_text: str,
    scenario_name: str | None = None,
    shot_frames: Sequence[int] = (),
) -> bool:
    """True if a newer pin placement (H-57, H-126, H-142) injects this script unlike the legacy one."""
    return weather_pin_rule_for_script(script_text, scenario_name, shot_frames) is not None


def inject_weather_pins_into_script(
    script_text: str,
    *,
    scenario_name: str | None = None,
    world_anchor_frame: int = 750,
    settle_frames: int = DEFAULT_SETTLE_FRAMES,
) -> tuple[str, list[dict[str, Any]]]:
    """Inject shift-safe deterministic weather/GameHour console blocks after boot and teleports."""
    updated_script, pin_events, _shifts, _shots, _max_ev = _inject_weather_pins_core(
        script_text,
        scenario_name=scenario_name,
        world_anchor_frame=world_anchor_frame,
        settle_frames=settle_frames,
    )
    return updated_script, pin_events


def apply_weather_pin_shifts(
    script_text: str,
    *,
    scenario_name: str | None = None,
    world_anchor_frame: int = 750,
    settle_frames: int = DEFAULT_SETTLE_FRAMES,
    shot_frames: Sequence[int] = (),
    exit_frame: int = 0,
    save_checkpoints: Sequence[dict[str, Any]] = (),
) -> dict[str, Any]:
    """Apply deterministic weather pins and keep shots, exit_frame, and checkpoints aligned."""
    updated_script, pin_events, shifts, shifted_shots, max_ev_fr = _inject_weather_pins_core(
        script_text,
        scenario_name=scenario_name,
        world_anchor_frame=world_anchor_frame,
        settle_frames=settle_frames,
        shot_frames=shot_frames,
    )
    shifted_exit = _apply_shift_log_to_frame(int(exit_frame), shifts)
    if pin_events:
        max_shot = max(shifted_shots) if shifted_shots else 0
        max_ready = max(int(p.get("ready_frame") or 0) for p in pin_events)
        shifted_exit = max(shifted_exit, max_ev_fr + 60, max_shot + 60, max_ready + 60)

    shifted_cps: list[dict[str, Any]] = []
    for cp in save_checkpoints:
        cp_copy = dict(cp)
        raw_fr = cp_copy.get("frame")
        if raw_fr is not None:
            cp_copy["frame"] = _apply_shift_log_to_frame(int(raw_fr), shifts)
        shifted_cps.append(cp_copy)

    return {
        "script_text": updated_script,
        "pin_events": pin_events,
        "shifts": shifts,
        "shot_frames": shifted_shots,
        "exit_frame": shifted_exit,
        "save_checkpoints": shifted_cps,
    }
