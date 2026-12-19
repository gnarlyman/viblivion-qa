"""Portable, self-checking player interactions shared by the two scenario runners."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vibqa import probe_effects
from vibqa.compare.state_diff import RETAIL_PRESENT_OFFSET, StateSample

PREFIX = "s_probe_"
HEADER = "# vibqa-probe "
SAMPLES = 10
# Enough for normal post-load grounding. Never accept a different spawn across the room.
POSITION_TOLERANCE = 12.0


def fixture_path(scenarios_dir: Path, spec: dict) -> Path:
    sha = spec.get("save_sha256")
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha):
        raise ValueError("Invalid probe checkpoint digest")
    return scenarios_dir / "fixtures" / f"{sha}.ess"


def make_spec(candidate: dict, *, control: bool) -> dict:
    kind = candidate.get("kind", "cell_change")
    if kind in probe_effects.KINDS:
        fields = ("source", "target", "position", "save_sha256", "inputs")
        extra = {
            "inventory": ("changes",), "barter": ("changes",), "dialogue": ("speaker",), "combat": (),
            "journal_update": ("quest", "stage", "entry"),
            "training": ("skill", "cost", "tracked_items"),
            "skill_book": ("skill", "book_base"),
            "level_up": ("from_level", "attributes", "gains"),
            "greeting_reward": ("speaker", "changes", "settled_frame"),
            "keyed_door": ("key_id", "destination"),
        }[kind]
        if kind == "journal_update" and "topic" in candidate:
            extra += ("topic", "speaker", "settle_frames", "goodbye_move")
        return {
            "version": 2,
            "kind": kind,
            "control": control,
            "action_frame": 805,
            **{k: candidate[k] for k in fields + extra},
        }
    return {
        "version": 1,
        "kind": "cell_change",
        "control": control,
        "action_frame": 900,
        **{
            k: candidate[k]
            for k in ("source", "destination", "target", "position", "save_sha256", "key_frames")
        },
    }


def schedule(spec: dict) -> tuple[list[int], int]:
    if spec["kind"] == "cell_change":
        return [855, 1110, 1200], 1260
    return probe_effects.schedule(spec)


def _validate(spec: dict) -> None:
    if not isinstance(spec, dict):
        raise ValueError("Invalid probe")
    door = spec.get("kind") == "cell_change"
    if (
        spec.get("version") != (1 if door else 2)
        or (not door and spec.get("kind") not in probe_effects.KINDS)
        or type(spec.get("control")) is not bool
        or type(spec.get("action_frame")) is not int
        or spec["action_frame"] < 750
        or (door and (type(spec.get("key_frames")) is not int or not 1 <= spec["key_frames"] <= 60))
        or any(
            not isinstance(spec.get(k), str)
            or not re.fullmatch("[0-9A-F]{8}", spec[k])
            or spec[k] == "00000000"
            for k in (("source", "destination", "target") if door else ("source", "target"))
        )
        or (door and spec["source"] == spec["destination"])
        or not isinstance(spec.get("position"), list)
        or len(spec["position"]) != 3
        or any(type(n) not in (int, float) or not math.isfinite(n) for n in spec["position"])
    ):
        raise ValueError("Invalid interaction probe")
    if not door:
        probe_effects.validate(spec)


def script(spec: dict) -> str:
    """Use the ordinary Retail Continue sequence. The shim translates only the in-world action."""
    from vibqa.runners.cross_save import _RETAIL_CONTINUE_PRELUDE

    _validate(spec)
    blob = json.dumps(spec, separators=(",", ":"), sort_keys=True)
    # The Retail input reader has a 1024-byte line buffer.
    lines = [HEADER + blob[i : i + 900] for i in range(0, len(blob), 900)]
    lines.append(_RETAIL_CONTINUE_PRELUDE)
    if spec["kind"] != "cell_change":
        lines.extend(probe_effects.timeline(spec))
    elif not spec["control"]:
        at = spec["action_frame"]
        lines.extend([f"{at} key_down 0x39", f"{at + spec['key_frames']} key_up 0x39"])
    return "\n".join(lines) + "\n"


def read_probe(scenarios_dir: Path, name: str) -> dict | None:
    return load_probe(scenarios_dir, name)[0]


def load_probe(scenarios_dir: Path, name: str) -> tuple[dict | None, bytes | None]:
    """Validate the canonical script and return precisely the bytes checked for staging."""
    if not name.startswith(PREFIX):
        return None, None
    if not re.fullmatch(r"s_probe_[a-zA-Z0-9_]+", name):
        raise ValueError("Invalid probe name")
    text = (scenarios_dir / "scripts" / f"{name}.txt").read_text(encoding="utf-8")
    if not text.startswith(HEADER):
        raise ValueError("Missing probe header")
    spec = json.loads("".join(s[len(HEADER) :] for s in text.splitlines() if s.startswith(HEADER)))
    if text != script(spec):
        raise ValueError("Probe timeline does not match its declared input")
    save = fixture_path(scenarios_dir, spec)
    data = save.read_bytes() if save.is_file() else None
    if not data or hashlib.sha256(data).hexdigest() != spec["save_sha256"]:
        raise ValueError("Missing or changed probe checkpoint")
    return spec, data


def mapped_trigger(spec: dict, script: str, translate: Callable[[str], str]) -> int | None:
    """The start of the interaction may precede Activate, e.g. putting gear away."""
    pattern = re.compile(r"^(\d+) key_down (?:0x39|57)$", re.IGNORECASE | re.MULTILINE)
    activate = pattern.search(script)
    if not probe_effects.interaction_started(spec) or spec["kind"] == "combat":
        if activate:
            raise ValueError("Control unexpectedly contains Activate")
        # Map an omitted key on exactly the same clock. Never send it to the game.
        start = pattern.search(translate(f"{spec['action_frame']} key_down 0x39\n"))
    elif spec["kind"] == "barter" and spec["inputs"][0] == "0 key_down 0x21":
        if not activate:
            return None
        start = re.search(r"^(\d+) key_down (?:0x21|33)$", script, re.IGNORECASE | re.MULTILINE)
    else:
        start = activate
    return int(start[1]) if start is not None else None


def _delivered(path: Path, *, shim: bool, control: bool, frame: int) -> bool:
    """Require the actual Activate edges, or positive evidence of zero in-world input."""
    try:
        log = path.read_text(encoding="latin-1")
    except OSError:
        return False
    inputs = [line for line in log.splitlines() if line.startswith("IN ")]
    if shim:
        count = 0 if control else 2
        if f"events_delivered={count}/{count} " not in log:
            return False
        pattern = r"IN f=\d+ rel=(\d+) kbd dik=0x39 sc=\d+ (down|up)"
    else:
        # The final Continue click is the last allowed pre-world input.
        if "IN frame=622 btn 0 up" not in inputs:
            return False
        inputs = inputs[inputs.index("IN frame=622 btn 0 up") + 1 :]
        pattern = r"IN frame=(\d+) kbd dik=57 (down|up)"
    if control:
        return not inputs
    if len(inputs) != 2:
        return False
    down, up = (re.fullmatch(pattern, line) for line in inputs)
    # Retail may poll key-up late during a load. Its frame is not the hold duration.
    return bool(down and up and down[2] == "down" and up[2] == "up" and int(down[1]) == frame < int(up[1]))


def evaluate(
    spec: dict,
    samples: list[StateSample],
    *,
    shim: bool,
    input_log: Path,
    trigger_frame: int | None = None,
    seed: Path | None = None,
    output: Path | None = None,
) -> dict[str, Any]:
    """Check each engine separately, even if two equally broken traces would match."""
    result: dict[str, Any] = {"spec": spec, "passed": False}

    def reject(reason: str) -> dict:
        return {**result, "reason": reason}

    # Retail is on the original script clock. The shim starts at world entry, and
    # receives its mapped input time from the actual translated script.
    stream = [
        (s.world_frame if shim else s.frame, s)
        for s in samples
        if s.world_frame is not None and s.world_frame >= 0
    ]
    if not stream:
        return reject("no world telemetry")
    if not shim:
        trigger_frame = spec["action_frame"]
    if trigger_frame is None:
        return reject("no mapped input")
    result["reference_frame" if spec["control"] else "trigger_frame"] = trigger_frame
    door = spec["kind"] == "cell_change"
    if door:
        if not _delivered(input_log, shim=shim, control=spec["control"], frame=trigger_frame):
            return reject("missing or unexpected delivered input")
        delivery = trigger_frame
    else:
        delivery = probe_effects.delivery_frame(spec, input_log, shim, trigger_frame)
        if delivery is None:
            return reject("missing or unexpected delivered input")
    # H-225: preserve the requested input timestamp in the report. Use the
    # physical state clock for all windows, including the omission control.
    if not shim:
        trigger_frame = delivery + RETAIL_PRESENT_OFFSET
    elif any("script_frame" in s.extra for _, s in stream):
        # A load can hold the script clock while the physical world clock advances.
        matches = [n for n, s in stream if s.extra.get("script_frame") == delivery]
        if len(matches) != 1:
            return reject("missing or ambiguous shim state at input time")
        trigger_frame = matches[0]
    else:
        trigger_frame = delivery
    result["first_post_frame"] = trigger_frame
    delivered = probe_effects.interaction_started(spec)
    result["attack_delivered" if spec["kind"] == "combat" else "activate_delivered"] = delivered
    before = [(n, s) for n, s in stream if n < trigger_frame][-SAMPLES:]
    source = spec["source"]
    dest = spec.get("destination")
    if len(before) != SAMPLES or any(
        n != trigger_frame - SAMPLES + i or s.mode != 1 or s.cell_id != source
        for i, (n, s) in enumerate(before)
    ):
        return reject("missing continuous gameplay in source cell before input")
    errors = [math.dist(s.pos, spec["position"]) for _, s in before]
    if any(not math.isfinite(d) or d > POSITION_TOLERANCE for d in errors):
        return reject("checkpoint position mismatch")
    result["position_error"] = round(max(errors), 3)
    live = [(n, s) for n, s in stream if s.mode == 1 and s.cell_id not in ("", "00000000")]
    known = [(n, s) for n, s in stream if s.cell_id not in ("", "00000000")]
    if any(s.cell_id != source for n, s in known if n < trigger_frame):
        return reject("unexpected cell before input")
    if not door:
        if not output or not seed:
            return reject("missing probe artifact paths")
        effect = probe_effects.verify(spec, stream, trigger_frame, seed=seed, output=output, shim=shim)
        return {**result, **effect}
    if spec["control"]:
        if any(s.cell_id != source for _, s in known):
            return reject("cell changed with Activate omitted")
        frames = {n for n, _ in live}
        if not all(n in frames for n in range(trigger_frame, trigger_frame + 60)):
            return reject("incomplete gameplay after omitted input")
        result.update(observed=source, source_samples=len(live))
    else:
        streak = 0
        previous = None
        for n, s in stream:
            if n < trigger_frame:
                continue
            if s.cell_id not in ("", "00000000", source, dest):
                return reject("unexpected destination cell")
            if s.mode == 1 and s.cell_id == dest:
                streak = streak + 1 if previous is not None and n == previous + 1 else 1
                previous = n
                if streak == SAMPLES:
                    result.update(observed=dest, first_arrival=n - streak + 1, consecutive=streak)
                    break
            else:
                streak = 0
        if streak < SAMPLES:
            return reject("no sustained gameplay in expected destination")
    return {**result, "passed": True, "reason": "verified"}
