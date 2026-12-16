"""Replay bounded interaction traces and check target-specific postconditions."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

from vibqa.probe_dialogue import dialogue_visible
from vibqa.probe_saves import actor_dead, inventory_count

KINDS = ("inventory", "dialogue", "combat")
_ACTIVATE = ["0 key_down 0x39", "3 key_up 0x39"]
_KEY = re.compile(r"key_(down|up) 0x(11|1E|1F|20|2A)")
_MOVE = re.compile(r"mouse_move -?\d{1,4} -?\d{1,4}")
_CLICK = re.compile(r"mouse_button 0 (down|up)")


def validate(spec: dict) -> None:
    """Do not accept arbitrary commands from a journal or an edited scenario."""
    kind, inputs = spec["kind"], spec.get("inputs")
    if (
        not isinstance(inputs, list)
        or not 1 <= len(inputs) <= 240
        or not all(isinstance(x, str) for x in inputs)
    ):
        raise ValueError("Invalid physical inputs")
    if kind == "dialogue":
        if inputs != _ACTIVATE or not re.fullmatch(r"[a-zA-Z0-9+/]{387}=", spec.get("speaker", "")):
            raise ValueError("Invalid dialogue evidence")
        return
    if kind == "inventory":
        changes = spec.get("changes")
        if (
            not isinstance(changes, dict)
            or not 1 <= len(changes) <= 64
            or any(
                not re.fullmatch("[0-9A-F]{8}", k) or k == "00000000" or type(n) is not int or n == 0
                for k, n in changes.items()
            )
        ):
            raise ValueError("Invalid inventory changes")
        if inputs[:2] != _ACTIVATE or not 4 <= len(inputs) <= 18:
            raise ValueError("Invalid menu input")
        inputs = inputs[2:]
    held = set()
    clicks = 0
    previous = -1
    for line in inputs:
        at, _, action = line.partition(" ")
        if not re.fullmatch(r"\d{1,3}", at) or not previous <= int(at) <= 550:
            raise ValueError("Invalid action timing")
        previous = int(at)
        if _MOVE.fullmatch(action):
            continue
        if match := _CLICK.fullmatch(action):
            control = "button"
            clicks += int(match[1] == "down")
        elif kind == "combat" and (match := _KEY.fullmatch(action)):
            control = match[2]
        else:
            raise ValueError("Unexpected probe input")
        if (control in held) == (match[1] == "down"):
            raise ValueError("Unbalanced probe input")
        if match[1] == "down":
            held.add(control)
        else:
            held.remove(control)
    if held or not clicks or (kind == "inventory" and clicks != 1):
        raise ValueError("Incomplete probe input")


def _snapshot_frame(spec: dict) -> int:
    return spec["action_frame"] + int(spec["inputs"][-1].split()[0]) + 100


def schedule(spec: dict) -> tuple[list[int], int]:
    at = spec["action_frame"]
    if spec["kind"] == "dialogue":
        return [at - 18, at + 75, at + 130, at + 190], at + 300
    snap = _snapshot_frame(spec)
    shots = [at - 18, at + 45, snap - 35]
    if spec["kind"] == "combat":
        first = next(int(line.split()[0]) for line in spec["inputs"] if "mouse_button" in line)
        shots = [at - 18, at + first + 10, snap - 35]
    return shots, snap + 110


def timeline(spec: dict) -> list[str]:
    """Omit the whole menu interaction, or just the attack buttons while retaining the approach."""
    kind, at = spec["kind"], spec["action_frame"]
    events = []
    for line in spec["inputs"]:
        offset, action = line.split(" ", 1)
        if spec["control"] and (kind != "combat" or action.startswith("mouse_button")):
            continue
        events.append(f"{at + int(offset)} {action}")
    if kind != "dialogue":
        snap = _snapshot_frame(spec)
        events.extend([f"{snap} key_down 0x3F", f"{snap + 3} key_up 0x3F"])
    return events


def _input_events(log: str, shim: bool) -> list[tuple[int, str]] | None:
    lines = [line for line in log.splitlines() if line.startswith("IN ")]
    if shim:
        n = len(lines)
        if f"events_delivered={n}/{n} " not in log:
            return None
    else:
        edge = "IN frame=622 btn 0 up"
        if edge not in lines:
            return None
        lines = lines[lines.index(edge) + 1 :]
    events = []
    for line in lines:
        header = r"IN f=\d+ rel=(\d+) (.+)" if shim else r"IN frame=(\d+) (.+)"
        hit = re.fullmatch(header, line)
        if not hit:
            return None
        data = hit[2]
        if m := re.fullmatch(r"kbd dik=(0x[0-9A-Fa-f]+|\d+)(?: sc=\d+)? (down|up)", data):
            action = f"key_{m[2]} 0x{int(m[1], 0):02X}"
        elif m := re.fullmatch(r"mouse dx=(-?\d+) dy=(-?\d+)", data):
            action = f"mouse_move {m[1]} {m[2]}"
        elif m := re.fullmatch(r"btn[= ](\d+)(?: sdl=\d+)? (down|up)", data):
            action = f"mouse_button {m[1]} {m[2]}"
        else:
            return None
        events.append((int(hit[1]), action))
    return events


def delivery_frame(spec: dict, path: Path, shim: bool, frame: int) -> int | None:
    """Validate every event, then anchor an interaction to its first actual device poll."""
    try:
        actual = _input_events(path.read_text(encoding="latin1"), shim)
    except OSError:
        return None
    expected = timeline(spec)
    if actual is None or len(actual) != len(expected):
        return None
    # Align to the actual world anchor. Loading and menu polling can move individual edges.
    want = sorted((int(s.split()[0]) - spec["action_frame"] + frame, s.split(" ", 1)[1]) for s in expected)
    actual.sort()
    if any(a != b or abs(i - j) > 2 for (i, a), (j, b) in zip(want, actual, strict=True)):
        return None
    # Controls or traces with an initial wait can have no input on the reference tick.
    if spec["control"] or not want or want[0][0] != frame:
        return frame
    return actual[0][0]


def archive_snapshot(spec: dict | None, saves: Path, output: Path) -> Path | None:
    """Keep F5 evidence separate from the ordinary comparison's injected end saves."""
    if not spec or spec["kind"] not in ("inventory", "combat"):
        return None
    source = saves / "quicksave.ess"
    if not source.is_file():
        return None
    path = output / "probe_after.ess"
    shutil.copyfile(source, path)
    return path


def combat_measured(check: dict) -> bool:
    """Confirm both the saved life states and the claimed replay result, including omissions."""
    spec = check.get("spec") or {}
    control = spec.get("control")
    snapshot = check.get("snapshot_sha256")
    dead = check.get("dead_after")
    return (
        spec.get("kind") == "combat"
        and type(control) is bool
        and check.get("attack_delivered") is (not control)
        and isinstance(snapshot, str)
        and re.fullmatch("[a-f0-9]{64}", snapshot) is not None
        and snapshot != spec.get("save_sha256")
        and check.get("dead_before") is False
        and type(dead) is bool
        and check.get("passed") is (dead != control)
    )


def verify(spec: dict, stream: list, frame: int, *, seed: Path, output: Path, shim: bool) -> dict:
    control = spec["control"]
    result = {}

    def reject(reason: str) -> dict:
        return {**result, "passed": False, "reason": reason}

    after = [(n, s) for n, s in stream if n >= frame]
    if not after or any(s.cell_id != spec["source"] for _, s in after):
        return reject("left source cell or missing post-action track")
    if spec["kind"] == "dialogue":
        menu_frames = {n for n, s in after if s.mode == 2}
        result["menu_samples"] = len(menu_frames)
        # The same entry window applies to both sides. A later tutorial message
        # can interrupt ordinary play. Still check every shot for the speaker.
        observed = {n for n, s in after if s.mode in {1, 2, 3, 4, 5}}
        if not all(n in observed for n in range(frame, frame + 191)):
            return reject("incomplete dialogue telemetry")
        if control:
            if any(n <= frame + 60 for n in menu_frames):
                return reject("dialogue control entered menu mode in the entry window")
        elif not any(all(n + i in menu_frames for i in range(10)) for n in menu_frames if n <= frame + 60):
            return reject("no sustained menu entry after Activate")
        prefix = "vib" if shim else "retail"
        matches = []
        for index in schedule(spec)[0]:
            shot = output / f"{prefix}_f{index:05d}.png"
            if not shot.is_file():
                return reject("missing dialogue screenshot")
            if dialogue_visible(shot, spec["speaker"]):
                if index < spec["action_frame"]:
                    return reject("dialogue was already visible")
                matches.append(index)
        result["speaker_shots"] = matches
        if (control and matches) or (not control and len(matches) < 2):
            return reject("recorded speaker and dialogue layout not confirmed")
    else:
        path = output / "probe_after.ess"
        if not path.is_file():
            return reject("missing post-action quicksave")
        result["snapshot_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        if result["snapshot_sha256"] == spec["save_sha256"]:
            return reject("unchanged checkpoint bytes")
        if not seed.is_file() or hashlib.sha256(seed.read_bytes()).hexdigest() != spec["save_sha256"]:
            return reject("checkpoint digest mismatch")
        try:
            if spec["kind"] == "inventory":
                if (any(s.mode == 2 for n, s in after if n < frame + 65)) == control:
                    return reject("unexpected transfer menu state")
                changes = {k: inventory_count(path, k) - inventory_count(seed, k) for k in spec["changes"]}
                result["changes"] = changes
                if any(n != (0 if control else spec["changes"][k]) for k, n in changes.items()):
                    return reject("unexpected inventory delta")
            else:
                if any(s.mode != 1 for n, s in after):
                    return reject("combat interrupted by a menu")
                through_snapshot = _snapshot_frame(spec) - spec["action_frame"]
                observed = {n for n, _ in after}
                if any(n not in observed for n in range(frame, frame + through_snapshot + 1)):
                    return reject("incomplete combat telemetry")
                result["dead_before"] = actor_dead(seed, spec["target"])
                result["dead_after"] = actor_dead(path, spec["target"])
                if result["dead_before"] or result["dead_after"] == control:
                    return reject("target life state did not match the experimental condition")
        except ValueError as exc:
            return reject(f"unreadable save evidence: {exc}")
    return {**result, "passed": True, "reason": "verified"}
