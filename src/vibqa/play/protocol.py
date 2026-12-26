"""Observation and action protocol for AI play (spec sections 5.3, 5.5, 7).

Two layers:

* the shim's mailbox protocol: `obs_<seq>.json` written by the shim at each hold, `act_<seq>.txt` (turn
  files with the existing script verbs) written by the session;
* the model-facing protocol: `vibqa.play.obs.v1` (a smaller observation in degrees, no pointers, no goal
  identities) and `vibqa.play.act.v1` (one bounded physical action per reply).

Everything here is pure (no I/O), so it is covered by unit tests without a game.
"""

from __future__ import annotations

import contextlib
import math
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from typing import Any

from vibqa.play.esm_names import PRISON_MARKER

SHIM_FPS = 60
RESUME_PLAY = "Dismiss the notification and resume play before reporting completion"
TRANSPORT_RETRIES = 3  # driver launch retries at the same frozen observation
# Look is `counts * fMouseSensitivity` radians with no frame-time scaling (PlayerCharacter.cpp); the
# sandbox INI pins fMouseSensitivity=0.0020, so 500 counts per radian.
MOUSE_SENSITIVITY = 0.0020
COUNTS_PER_RAD = 1.0 / MOUSE_SENSITIVITY
MAX_COUNTS_PER_FRAME = 100
MAX_TURN_FRAMES = 600

# Default bindings of the sandbox INI ([Controls] in sandbox_config/Oblivion_default.ini), DIK codes.
KEY_DIK: dict[str, int] = {
    "forward": 0x11,
    "back": 0x1F,
    "left": 0x1E,
    "right": 0x20,
    "activate": 0x39,
    "pov": 0x13,
    "ready": 0x21,
    "jump": 0x12,
    "sneak": 0x1D,
    "wait_menu": 0x14,  # T opens the Wait menu. Confirming a duration is separate.
    "tab": 0x0F,  # senses v3: closes the inventory, journal and container menus
    "inventory": 0x3C,  # F2
    "magic": 0x3D,  # F3
    "cast": 0x2E,
    "quick1": 0x02,
    "quick2": 0x03,
    "quick3": 0x04,
    "quick4": 0x05,
    "quick5": 0x06,
    "quick6": 0x07,
    "quick7": 0x08,
    "quick8": 0x09,
    "map": 0x3E,  # senses v3: F4, the map menu (its tabs hold the journal)
    "run": 0x2A,  # left shift (harness walks only; HOLD_RUN experiment)
    "quicksave": 0x3F,  # F5, harness only (vibqa.play.checkpoints): never in a model's PRESS_KEYS
}
MOVE_DIRS = ("forward", "back", "left", "right")
PRESS_KEYS = ("pov", "ready", "jump", "sneak")

ACTIVATE_FRAMES = 180
TAP_DOWN_FRAMES = 3  # key held for 3 frames on a tap (activate / press)
PRESS_FRAMES = 30
# A press of jump or cast with a count repeats it this many frames apart: enough to land between
# jumps, or to finish a cast animation (a cast pressed 30 frames after the last one is ignored;
# AI-251 v15n landed about one Shield in three; at 100 frames apart v15o's magicka fell by one cost
# per two presses). The counts fill one turn (MAX_TURN_FRAMES).
REPEAT_FRAMES = {"jump": 60, "cast": 150}
MAX_REPEAT = {"jump": 10, "cast": 4}
JUMP_REPEAT_FRAMES = REPEAT_FRAMES["jump"]
MAX_JUMP_COUNT = MAX_REPEAT["jump"]

# TESFormDef.h ENUM_FORM_ID (the base form's cFormType) -> the record type shown to the model.
ITEM_TYPES = {"ALCH", "AMMO", "APPA", "ARMO", "BOOK", "CLOT", "INGR", "KEYM", "MISC", "SGST", "SLGM", "WEAP"}
FORM_TYPES: dict[int, str] = {
    18: "ACTI",
    19: "APPA",
    20: "ARMO",
    21: "BOOK",
    22: "CLOT",
    23: "CONT",
    24: "DOOR",
    25: "INGR",
    26: "LIGH",
    27: "MISC",
    28: "STAT",
    29: "GRAS",
    30: "TREE",
    31: "FLOR",
    32: "FURN",
    33: "WEAP",
    34: "AMMO",
    35: "NPC_",
    36: "CREA",
    38: "SLGM",
    39: "KEYM",
    40: "ALCH",
    41: "SBSP",
    42: "SGST",
}

ACCESS_WARNING_TYPES = frozenset({"DOOR", "BOOK", "CONT", "ALCH", "MISC"})

ACTION_TYPES = ("look", "move", "activate", "wait", "press", "done", "give_up")
# Senses v2 (spec section 14): the `nearby` list and the authored `go_to` skill.
ACTION_TYPES_V2 = (*ACTION_TYPES[:-2], "go_to", *ACTION_TYPES[-2:])
_ACTION_KEYS: dict[str, dict[str, bool]] = {
    "go_to": {"type": True, "ref": True},
    # key -> required
    "look": {"type": True, "yaw_deg": False, "pitch_deg": False, "stop_on_target": False},
    "move": {"type": True, "dir": True, "ms": True, "stop_on_target": False},
    "activate": {"type": True},
    "wait": {"type": True, "ms": True},
    "press": {"type": True, "key": True},
    "done": {"type": True, "claim": False},
    "give_up": {"type": True, "reason": False},
}
_REPLY_KEYS = {"action": True, "why": True, "note": False}
WHY_MAX_WORDS = 25
NOTE_MAX_WORDS = 40
TEXT_MAX_CHARS = 400


SITUATIONAL = ("situation-v1", "rt-play")  # decision modes that read the situation and fight with the duel


def situational(session: Any) -> bool:
    return getattr(getattr(session, "opt", None), "decision_mode", "classic") in SITUATIONAL


class Overtaken(Exception):
    """rt-play: the world changed while a model was choosing. Look again and ask anew."""


class ActionError(ValueError):
    """A model reply that does not satisfy vibqa.play.act.v1."""


def _num(obj: dict[str, Any], key: str, lo: float, hi: float) -> float:
    v = obj[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise ActionError(f"action.{key} must be a number")
    if not (lo <= float(v) <= hi):
        raise ActionError(f"action.{key}={v} outside {lo:g}..{hi:g}")
    return float(v)


def _pitch(obj: dict[str, Any]) -> float:
    """Pitch up to straight up or down is clamped to the 60-degree limit: the view stops there anyway,
    and three -70 requests in a row ended AI-251 v15b. Past 90 degrees the request is still invalid."""
    v = _num(obj, "pitch_deg", -90, 90)
    return max(-60.0, min(60.0, v))


# Names that say the direction. Of the looks whose reason named one, half went the wrong way: "aim lower" was
# sent as a negative pitch_deg, which looks up (life_01_011 before a sack, shara_after_009 before a stool).
TURNS = {"right_deg": ("yaw_deg", 1), "left_deg": ("yaw_deg", -1),
         "down_deg": ("pitch_deg", 1), "up_deg": ("pitch_deg", -1)}


def plain_turn(action: dict[str, Any]) -> dict[str, Any]:
    """A look given as right_deg, left_deg, down_deg and up_deg, as the angles the input is made from."""
    if not TURNS.keys() & action.keys():
        return action
    out = {k: v for k, v in action.items() if k not in TURNS}
    for name, (angle, sign) in TURNS.items():
        if name in action:
            if angle in out:
                raise ActionError(f"action has two turns the same way round: send one of {sorted(TURNS)}")
            out[angle] = sign * _num(action, name, -180, 180)
    return out


# As the model reads it back.
_TOLD = {"pitch_deg": "looking_down_deg",
         "asked_pitch_deg": "asked_down_deg", "got_pitch_deg": "got_down_deg",
         "asked_yaw_deg": "asked_right_deg", "got_yaw_deg": "got_right_deg"}


def told(row: Any) -> Any:
    """An observation, its `last` or a past action in the words of `plain_turn`. And a step that ran to its
    end is `step_done`: shara_after_008 read "completed" as the goal and claimed it five times in a row."""
    if not isinstance(row, dict):
        return row
    out = {_TOLD.get(k, k): v for k, v in row.items()}
    if out.get("stop_reason") == "completed":
        out["stop_reason"] = "step_done"
    if row.get("type") in ("look", "inspect"):
        out = {{"yaw_deg": "right_deg", "pitch_deg": "down_deg"}.get(k, k): v for k, v in row.items()}
    for k in ("last", "action"):
        if isinstance(out.get(k), dict):
            out[k] = told(out[k])
    return out


def _words(text: str) -> int:
    return len(str(text).split())


def action_key_error(typ: str, extra: set[str], spec: dict[str, bool]) -> str:
    """A repair hint that names the allowed action shape, not just the unexpected key."""
    message = f"unknown keys for {typ}: {sorted(extra)}; allowed keys: {sorted(spec)}"
    if typ == "activate":
        message += '; send {"type":"activate"} only and use the current crosshair target'
    return message


def validate_reply(
    reply: Any,
    *,
    senses: int = 1,
    nearby_refs: set[str] | None = None,
    allow_raw: bool = False,
    clean: bool = False,
    menu_kind: str | None = None,
    resume_play: bool = False,
    n_results: int = 0,
    n_markers: int | None = None,
    n_options: int | None = None,
) -> dict[str, Any]:
    """Validate a model reply; returns {"action": {...}, "why": str, "note": str}. Raises ActionError.

    `senses` 1 is the session 1 protocol; 2 adds `go_to`, whose `ref` must be in `nearby_refs` (the refs
    of the observation's `nearby` list); 3 adds markers, menus, combat and swimming (spec section 16).
    `allow_raw` admits the development-only `raw` action (external driver only, never a model)."""
    if (
        allow_raw
        and not clean
        and isinstance(reply, dict)
        and (reply.get("action") or {}).get("type") == "raw"
    ):
        return _validate_raw(reply)
    if senses >= 3:
        from vibqa.play.v3 import validate_reply_v3

        validated = validate_reply_v3(
            reply,
            nearby_refs=nearby_refs,
            n_markers=n_markers,
            n_options=n_options,
            clean=clean,
            menu_kind=menu_kind,
            n_results=n_results,
        )
        if resume_play and validated["action"]["type"] == "done":
            raise ActionError(RESUME_PLAY)
        return validated
    if not isinstance(reply, dict):
        raise ActionError("reply must be a JSON object")
    extra = set(reply) - set(_REPLY_KEYS)
    if extra:
        raise ActionError(f"unknown reply keys {sorted(extra)}")
    for k, req in _REPLY_KEYS.items():
        if req and k not in reply:
            raise ActionError(f"reply.{k} is required")
    why = reply.get("why", "")
    note = reply.get("note", "")
    if not isinstance(why, str) or not isinstance(note, str):
        raise ActionError("why and note must be strings")
    if _words(why) > WHY_MAX_WORDS or len(why) > TEXT_MAX_CHARS:
        raise ActionError(f"why longer than {WHY_MAX_WORDS} words")
    if _words(note) > NOTE_MAX_WORDS or len(note) > TEXT_MAX_CHARS:
        raise ActionError(f"note longer than {NOTE_MAX_WORDS} words")
    action = reply["action"]
    if not isinstance(action, dict):
        raise ActionError("action must be an object")
    typ = action.get("type")
    allowed = ACTION_TYPES_V2 if senses >= 2 else ACTION_TYPES
    if typ not in allowed:
        raise ActionError(f"unknown action type {typ!r}")
    spec = _ACTION_KEYS[typ]
    extra = set(action) - set(spec)
    if extra:
        raise ActionError(action_key_error(typ, extra, spec))
    for k, req in spec.items():
        if req and k not in action:
            raise ActionError(f"action.{k} is required for {typ}")
    out: dict[str, Any] = {"type": typ}
    if typ == "look":
        out["yaw_deg"] = _num(action, "yaw_deg", -180, 180) if "yaw_deg" in action else 0.0
        out["pitch_deg"] = _pitch(action) if "pitch_deg" in action else 0.0
        out["stop_on_target"] = _bool(action, "stop_on_target", True)
    elif typ == "move":
        if action["dir"] not in MOVE_DIRS:
            raise ActionError(f"action.dir must be one of {list(MOVE_DIRS)}")
        out["dir"] = action["dir"]
        out["ms"] = _num(action, "ms", 50, 3000)
        out["stop_on_target"] = _bool(action, "stop_on_target", False)
    elif typ == "wait":
        out["ms"] = _num(action, "ms", 50, 5000)
    elif typ == "press":
        if action["key"] not in PRESS_KEYS:
            raise ActionError(f"action.key must be one of {list(PRESS_KEYS)}")
        out["key"] = action["key"]
    elif typ == "go_to":
        ref = action["ref"]
        if not isinstance(ref, str) or parse_hex_id(ref) is None:
            raise ActionError("action.ref must be a ref from nearby")
        ref = fmt_id(parse_hex_id(ref))
        if nearby_refs is not None and ref not in nearby_refs:
            raise ActionError(f"action.ref {ref} is not in nearby")
        out["ref"] = ref
    elif typ in ("done", "give_up"):
        k = "claim" if typ == "done" else "reason"
        txt = action.get(k, "")
        if not isinstance(txt, str) or len(txt) > TEXT_MAX_CHARS:
            raise ActionError(f"action.{k} must be a string of at most {TEXT_MAX_CHARS} chars")
        out[k] = txt
    return {"action": out, "why": why, "note": note}


def _validate_raw(reply: dict[str, Any]) -> dict[str, Any]:
    """Development only: a hand-written turn file (`vibqa play act` with the external driver)."""
    a = reply["action"]
    frames = a.get("frames")
    lines = a.get("lines") or []
    if not isinstance(frames, int) or not 1 <= frames <= MAX_TURN_FRAMES:
        raise ActionError("raw.frames must be an integer 1..600")
    if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
        raise ActionError("raw.lines must be a list of strings")
    out = {
        "type": "raw",
        "frames": frames,
        "lines": list(lines),
        "stop_on_target": bool(a.get("stop_on_target")),
    }
    return {"action": out, "why": str(reply.get("why", "")), "note": str(reply.get("note", ""))}


def _bool(obj: dict[str, Any], key: str, default: bool) -> bool:
    if key not in obj:
        return default
    v = obj[key]
    if not isinstance(v, bool):
        raise ActionError(f"action.{key} must be true or false")
    return v


# JSON schema handed to `claude -p --json-schema` (the reply shape validate_reply accepts).
REPLY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": list(ACTION_TYPES)},
                "yaw_deg": {"type": "number", "minimum": -180, "maximum": 180},
                "pitch_deg": {"type": "number", "minimum": -60, "maximum": 60},
                "stop_on_target": {"type": "boolean"},
                "dir": {"type": "string", "enum": list(MOVE_DIRS)},
                "ms": {"type": "number", "minimum": 50, "maximum": 5000},
                "key": {"type": "string", "enum": list(PRESS_KEYS)},
                "claim": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["type"],
            "additionalProperties": False,
        },
        "why": {"type": "string"},
        "note": {"type": "string"},
    },
    "required": ["action", "why"],
    "additionalProperties": False,
}


def reply_schema(senses: int = 1) -> dict[str, Any]:
    """The reply schema for a protocol version (v2 adds `go_to` and its `ref`)."""
    if senses < 2:
        return REPLY_SCHEMA
    import copy

    sch = copy.deepcopy(REPLY_SCHEMA)
    act = sch["properties"]["action"]
    act["properties"]["type"]["enum"] = list(ACTION_TYPES_V2)
    act["properties"]["ref"] = {"type": "string"}
    return sch


@dataclass(slots=True)
class TurnFile:
    """A compiled action: the shim turn file for one turn."""

    seq: int
    frames: int
    stop_on_target: bool
    lines: list[str] = field(default_factory=list)
    keep_buttons: int = 0  # AI-352: script-button mask (1 left, 2 right) still held at the end stays held
    hold: bool = True  # stop the game at the end. False (real time): it runs on until the next turn
    shot: bool = True  # take a picture at the end. A hold always has one
    pace: int = 1  # real time: how fast the game's clock runs until the next turn (`hurried`)

    def text(self) -> str:
        body = [
            f"turn {self.seq}",
            f"frames {self.frames}",
            f"stop_on_target {1 if self.stop_on_target else 0}",
        ]
        if self.keep_buttons:
            body.append(f"keep_buttons {self.keep_buttons}")
        if self.pace > 1:
            body.append(f"pace {self.pace}")
        lines = self.lines
        if not self.hold:
            body.append("hold 0")
            if not self.shot:
                body.append("shot 0")
            # A walk goes on over the few frames until the next turn: the key let go on the last frame stays
            # down, and goes up when the next turn does not press it again.
            ends = {f"{self.frames - 1} key_up 0x{KEY_DIK[k]:02X}": KEY_DIK[k] for k in (*MOVE_DIRS, "run")}
            if carry := [ends[line] for line in lines if line in ends]:
                body.append("carry " + " ".join(f"0x{dik:02X}" for dik in carry))
                lines = [line for line in lines if line not in ends]
        return "\n".join([*body, *lines, "end"]) + "\n"


HURRY = 4  # times the real clock


@contextlib.contextmanager
def hurried(session: Any) -> Iterator[None]:
    """The game runs four times as fast for the steps in here: for casting the same spell over and over and
    for the hours of the Wait menu. Practice was 42 percent of three characters' time (AI-389). Not for
    walking, fighting or talking: the code between two steps takes its time too, and there it would count."""
    before = getattr(session, "pace", 1)
    session.pace = HURRY
    try:
        yield
    finally:
        session.pace = before


def ms_to_frames(ms: float) -> int:
    return max(1, int(round(float(ms) * SHIM_FPS / 1000.0)))


def _spread(total: int, n: int) -> list[int]:
    """Split `total` counts over n frames by cumulative rounding (exact sum)."""
    out = []
    prev = 0
    for k in range(1, n + 1):
        cur = int(round(total * k / n))
        out.append(cur - prev)
        prev = cur
    return out


def look_counts(yaw_deg: float, pitch_deg: float) -> tuple[int, int]:
    """Mouse counts for a look. Positive yaw (mouse right) turns right; positive pitch (mouse down) looks
    down, because the game adds dy * fMouseSensitivity to Angle.x (MobileObject::ModLooking)."""
    dx = int(round(math.radians(yaw_deg) * COUNTS_PER_RAD))
    dy = int(round(math.radians(pitch_deg) * COUNTS_PER_RAD))
    return dx, dy


def compile_move(action: dict[str, Any], seq: int, *, frames: int) -> TurnFile:
    """Compile a movement pulse with both key edges inside its turn."""
    dik = KEY_DIK[action["dir"]]
    return TurnFile(
        seq=seq,
        frames=frames,
        stop_on_target=bool(action["stop_on_target"]),
        lines=[f"0 key_down 0x{dik:02X}", f"{frames - 1} key_up 0x{dik:02X}"],
    )


BOOK_FORM = 21
BOOK_FLICK, BOOK_BACK, BOOK_PRESS = 400, 3, 8  # mouse counts aside, and the frames of the way back and press


def open_book(turn: TurnFile, obs: dict[str, Any]) -> TurnFile:
    """The press that opens a book, made so that the book stays open (AI-400).

    The key that activates also closes a book. With the crosshair at rest on one, the game opened and closed
    it on one press: in 73 of 84 presses since build 135, and Shara could not take the Mysterium Xarxes. While
    the name under the crosshair is still fading in the book stays open, 12 times of 12 on two books. So the
    crosshair is flicked aside and back first.
    """
    target, press = obs.get("target") or {}, f"0 key_down 0x{KEY_DIK['activate']:02X}"
    if (target.get("form_type") != BOOK_FORM or obs.get("mode") != 1
            or not turn.lines or turn.lines[0] != press):
        return turn
    late = []
    for line in turn.lines:
        frame, rest = line.split(" ", 1)
        late.append(f"{int(frame) + BOOK_PRESS} {rest}")
    return replace(turn, frames=turn.frames + BOOK_PRESS, lines=[
        f"0 mouse_move {BOOK_FLICK} 0", f"{BOOK_BACK} mouse_move {-BOOK_FLICK} 0", *late])


def compile_action(action: dict[str, Any], seq: int) -> TurnFile:
    """Compile a validated physical action to a turn file. `done` / `give_up` are not compiled."""
    typ = action["type"]
    if typ == "raw":
        return TurnFile(
            seq=seq,
            frames=int(action["frames"]),
            stop_on_target=bool(action["stop_on_target"]),
            lines=list(action["lines"]),
        )
    if typ == "look":
        dx, dy = look_counts(action["yaw_deg"], action["pitch_deg"])
        n = max(1, math.ceil(max(abs(dx), abs(dy)) / MAX_COUNTS_PER_FRAME))
        lines: list[str] = []
        if dx or dy:
            for i, (sx, sy) in enumerate(zip(_spread(dx, n), _spread(dy, n), strict=True)):
                if sx or sy:
                    lines.append(f"{i} mouse_move {sx} {sy}")
        # One more frame after the last motion, so the turn's pick result is seen before it ends.
        return TurnFile(seq=seq, frames=n + 1, stop_on_target=bool(action["stop_on_target"]), lines=lines)
    if typ == "move":
        return compile_move(action, seq, frames=max(2, ms_to_frames(action["ms"])))
    if typ == "activate":
        dik = KEY_DIK["activate"]
        return TurnFile(
            seq=seq,
            frames=ACTIVATE_FRAMES,
            stop_on_target=False,
            lines=[f"0 key_down 0x{dik:02X}", f"{TAP_DOWN_FRAMES} key_up 0x{dik:02X}"],
        )
    if typ == "wait":
        return TurnFile(
            seq=seq, frames=min(MAX_TURN_FRAMES, ms_to_frames(action["ms"])), stop_on_target=False
        )
    if typ == "press":
        dik = KEY_DIK[action["key"]]
        count = int(action.get("count", 1))
        if count > 1:  # repeated jumps or casts (skill practice), one landing or cast apart
            gap = REPEAT_FRAMES[action["key"]]
            lines = []
            for i in range(count):
                t = i * gap
                lines += [f"{t} key_down 0x{dik:02X}", f"{t + TAP_DOWN_FRAMES} key_up 0x{dik:02X}"]
            return TurnFile(seq=seq, frames=count * gap, stop_on_target=False, lines=lines)
        return TurnFile(
            seq=seq,
            frames=PRESS_FRAMES,
            stop_on_target=False,
            lines=[f"0 key_down 0x{dik:02X}", f"{TAP_DOWN_FRAMES} key_up 0x{dik:02X}"],
        )
    if typ == "name_character":
        # The validator restricts this to the creation menu. Emit ordinary keyboard taps only.
        name = action["name"]
        if not name.isascii() or not name.isalpha() or len(name) > 16:
            raise ValueError("character name must be 1-16 ASCII letters")
        keys = {
            c: code + i
            for code, row in ((16, "qwertyuiop"), (30, "asdfghjkl"), (44, "zxcvbnm"))
            for i, c in enumerate(row)
        }
        lines = []
        for i, c in enumerate(name):
            f = i * 6
            if c.isupper():
                lines.append(f"{f} key_down 0x2A")
            dik = keys[c.lower()]
            lines.extend((f"{f + 1} key_down 0x{dik:02X}", f"{f + 3} key_up 0x{dik:02X}"))
            if c.isupper():
                lines.append(f"{f + 4} key_up 0x2A")
        return TurnFile(seq=seq, frames=len(name) * 6 + 6, stop_on_target=False, lines=lines)
    if typ == "console":
        # Console recovery is deliberately limited by validate_reply_v3 to `tcl`.
        # Open the console with the grave key, type the ASCII command with physical
        # DIK taps, execute it with Enter, then close the console again.
        if action.get("command") != "tcl":
            raise ValueError("console input here is restricted to tcl")
        console_keys = {"t": 0x14, "c": 0x2E, "l": 0x26}
        lines: list[str] = []
        f = 0

        def tap(dik: int, extra: int = 0) -> None:
            nonlocal f
            lines.append(f"{f} key_down 0x{dik:02X}")
            lines.append(f"{f + 1} key_up 0x{dik:02X}")
            f += 3 + extra

        tap(0x29)
        f += 8
        for char in "tcl":
            tap(console_keys[char])
            f += 1
        f += 8
        tap(0x1C)
        f += 12
        tap(0x29)
        return TurnFile(seq=seq, frames=f + 8, stop_on_target=False, lines=lines)
    raise ValueError(f"{typ} actions are not compiled to input")


def at_load_menu(obs: dict[str, Any]) -> bool:
    """The game's save picker can appear directly from play with positive fractional HP."""
    return obs.get("mode") == 2 and obs.get("top_menu") == 1038


def parse_hex_id(raw: Any) -> int | None:
    if raw is None:
        return None
    try:
        return int(str(raw), 16)
    except ValueError:
        return None


def fmt_id(v: int | None) -> str | None:
    return None if v is None else f"{v:08X}"


def yaw_deg_of(obs: dict[str, Any]) -> float | None:
    rot = obs.get("rot")
    if not rot:
        return None
    return math.degrees(float(rot[1])) % 360.0


def pitch_deg_of(obs: dict[str, Any]) -> float | None:
    rot = obs.get("rot")
    if not rot:
        return None
    return math.degrees(float(rot[0]))


def wrap180(deg: float) -> float:
    d = (deg + 180.0) % 360.0 - 180.0
    return 180.0 if d == -180.0 else d


def target_of(obs: dict[str, Any], names: dict[str, str]) -> dict[str, Any] | None:
    """Model-facing target: ref, record type, reviewed display name (null when not in the names table)."""
    tgt = obs.get("target")
    if not isinstance(tgt, dict) or int(obs.get("mode", 0)) != 1:
        return None
    ref = parse_hex_id(tgt.get("ref"))
    base = parse_hex_id(tgt.get("base"))
    ftype = tgt.get("form_type")
    name = None
    for key in (fmt_id(ref), fmt_id(base)):
        if key and key in names:
            name = names[key]
            break
    out: dict[str, Any] = {
        "ref": fmt_id(ref),
        "type": FORM_TYPES.get(int(ftype)) if isinstance(ftype, int) else None,
        "name": name,
    }
    if out["type"] in ("NPC_", "CREA"):  # every actor shown to the model says whether it is alive
        for r in nearby_raw(obs):
            if r["ref"] == out["ref"] and r.get("dead") is not None:
                out["dead"] = bool(r["dead"])
                if r.get("hostile") in (0, 1):
                    out["hostile"] = bool(r["hostile"])
                break
    return out


# Senses v2 `nearby` (spec 14.2, tier P).
NEARBY_RADIUS = 2000.0
# Live creatures and hostile people are listed farther out (AI-7): in Go Fish a fish killed one quest stage
# early leaves every later marker on a corpse, and the live fish waits at the next spawn point, 3,939 units
# on. 4000 is the shim's own `nearby` radius (kNearbyRadius), so nothing farther can be listed anyway.
NEARBY_HOSTILE_RADIUS = 4000.0
NEARBY_MAX = 12
QUEST_MOST = 3  # quest items listed beyond those
# Horizontal field of view of the first-person camera (fDefaultFOV, 75 degrees in the sandbox INI).
VIEW_FOV_DEG = 75.0
LOCK_PROMPTS = frozenset({
    "very easy", "easy", "average", "hard", "very hard", "needs a key", "requires a key",
})
# Always listed while within the radius: what a player navigates by.
NEARBY_ALWAYS = ("DOOR", "NPC_", "CREA")
# Listed (nearest first, up to NEARBY_MAX in all) when they have a display name.
NEARBY_OTHER = (
    "ACTI",
    "CONT",
    "FLOR",
    "ALCH",
    "AMMO",
    "APPA",
    "ARMO",
    "BOOK",
    "CLOT",
    "INGR",
    "KEYM",
    "MISC",
    "SGST",
    "SLGM",
    "WEAP",
)
PLAYER_REF = 0x14


def bearing_deg(player_pos: list[float], yaw_deg: float, pos: list[float]) -> float:
    """Bearing of `pos` relative to the player's heading: negative left, positive right (yaw is clockwise
    from +y, heading vector (sin yaw, cos yaw))."""
    dx, dy = float(pos[0]) - float(player_pos[0]), float(pos[1]) - float(player_pos[1])
    return wrap180(math.degrees(math.atan2(dx, dy)) - yaw_deg)


AWAY = {  # see reach.py
    "no_way": "an enemy with no way to you, nor you to it",
    "after_someone_else": "fighting someone else, not you",
    "after_a_friend": "attacks this person, who is no enemy of yours. Help them if they matter to you or to "
                      "a quest: `attack` it. Otherwise leave it",
    "stands_off": "an enemy on another level that does not come any nearer",
    "behind_a_gate": "an enemy behind a shut gate: no blow gets through, yours or its own",
}


def nearby_raw(obs: dict[str, Any]) -> list[dict[str, Any]]:
    """The shim's `nearby` entries with parsed IDs, record type and xy distance; the player is dropped."""
    out = []
    ppos = obs.get("pos")
    if not ppos:
        return out
    for e in obs.get("nearby") or []:
        ref = parse_hex_id(e.get("ref"))
        if ref is None or ref == PLAYER_REF or not e.get("pos"):
            continue
        ft = e.get("ft")
        if ft == 24 and parse_hex_id(e.get("base")) == PRISON_MARKER:
            continue
        pos = point = [float(v) for v in e["pos"]]
        mid = e.get("mid")
        if mid and e.get("dead"):
            pos = [float(v) for v in mid]  # a body lies where it is drawn (AI-370)
        # So does a door whose reference point is outside of what is drawn: a ladder in Kvatch hangs on the
        # wall of its tower and has its point in the middle, 256 units off (AI-387).
        apart = bool(ft == 24 and mid and e.get("rad") and math.dist(pos[:2], mid[:2]) > float(e["rad"]))
        if apart:
            pos = [float(mid[0]), float(mid[1]), pos[2]]
        out.append(
            {
                "ref": fmt_id(ref),
                "base": fmt_id(parse_hex_id(e.get("base"))),
                "type": FORM_TYPES.get(int(ft)) if isinstance(ft, int) else None,
                "pos": pos,
                "point": point,
                "mid": [float(v) for v in mid] if mid else None,
                "rad": e.get("rad"),
                "apart": apart,
                "dist": math.dist(ppos[:2], pos[:2]),
                "dead": e.get("dead"),
                "hostile": e.get("hostile"),
                "away": e.get("away"),
                "attacks": (fmt_id(parse_hex_id(e.get("after")))
                            if e.get("away") == "after_a_friend" or e.get("at_companion") else None),
                "at_companion": e.get("at_companion"),
                "unaware": e.get("unaware"),
                "hp": e.get("hp"),
                "hp_base": e.get("hp_base"),
                "sit_sleep": e.get("sit_sleep"),
                "armed": e.get("weapon_drawn") == 1,
                "destroyed": e.get("destroyed") == 1,
            }
        )
    out.sort(key=lambda r: r["dist"])
    return out


SIT_SLEEP_SITTING = 4  # SIT_SLEEP_STATE (TESShared/Defines.h)
SIT_SLEEP_SLEEPING = 9


def rest_state(row: dict[str, Any]) -> dict[str, bool]:
    """`asleep` or `sitting` for a live actor whose process says so (AI-294); nothing when unknown."""
    state = row.get("sit_sleep")
    if row.get("dead") or not isinstance(state, int):
        return {}
    if state == SIT_SLEEP_SLEEPING:
        return {"asleep": True}
    if state == SIT_SLEEP_SITTING:
        return {"sitting": True}
    return {}


def _other_floor(row: dict[str, Any], z: float) -> bool:
    """Whether a thing lies on a floor above or below, to judge by how steep the line to it is."""
    dz = row["pos"][2] - z
    return (dz < -60.0 or dz > 160.0) and abs(dz) > row["dist"] / 2


def nearby_of(obs: dict[str, Any], name_of: Any, *, preferred_refs: set[str] | None = None,
              quest_things: set[str] | None = None) -> list[dict]:
    """Model-facing `nearby`: doors and actors within NEARBY_RADIUS always, then the nearest named objects,
    NEARBY_MAX in all, nearest first. `name_of(ref, base)` gives the display name or None.

    With `quest_things` (what the game marks as quest items) those come on top of the twelve, and what lies
    on her own floor goes before the rest. Six people, four doors, and a mug and a dagger in the bar below
    filled shara_after_051's list in the room of the journal she had come for (AI-449). They are marked while
    she does not carry them: she had read it, and went to show it to Carius without it (AI-456)."""
    ppos = obs.get("pos")
    yaw = yaw_deg_of(obs)
    if not ppos or yaw is None:
        return []
    picked: list[dict[str, Any]] = []
    rest: list[dict[str, Any]] = []
    for r in nearby_raw(obs):
        if r["type"] is None or r["type"] == "FLOR" and r["destroyed"]:  # that one has been picked
            continue
        # The shim's `hostile` is set only once an actor is aware of the player (every far fish in S7_full_r3
        # had 0), so far out the rule is: any live creature, or a person already hostile.
        far_ok = not r.get("dead") and (r["type"] == "CREA" or (
            r["type"] == "NPC_" and (r.get("hostile") or r.get("unaware"))))
        if r["dist"] > (NEARBY_HOSTILE_RADIUS if far_ok else NEARBY_RADIUS):
            continue
        name = name_of(r["ref"], r["base"])
        if r["type"] in NEARBY_ALWAYS:
            picked.append({**r, "name": name})
        elif r["type"] in NEARBY_OTHER and name:
            rest.append({**r, "name": name})
    if preferred_refs and len(picked) > NEARBY_MAX:
        # Only reserve slots among otherwise eligible observations. The
        # displayed order, range checks and total count stay unchanged.
        picked.sort(key=lambda r: r["ref"] not in preferred_refs)
    picked = picked[:NEARBY_MAX]
    room = max(0, NEARBY_MAX - len(picked))
    if quest_things is not None:
        z = float(ppos[2])
        sought = [r for r in rest if r["base"] in quest_things and not _other_floor(r, z)][:QUEST_MOST]
        rest = sorted((r for r in rest if r not in sought), key=lambda r: _other_floor(r, z))
        picked += sought
    picked += rest[:room]
    picked.sort(key=lambda r: r["dist"])
    out = []
    has = {parse_hex_id(i.get("id")) for i in (obs.get("possessions") or {}).get("items") or ()}
    for r in picked:
        b = bearing_deg(ppos, yaw, r["pos"])
        item: dict[str, Any] = {
            "ref": r["ref"],
            "type": r["type"],
            "name": r["name"],
            "bearing_deg": round(b, 1),
            "dist": round(r["dist"]),
            "dz": round(r["pos"][2] - float(ppos[2])),
            "in_view": abs(b) <= VIEW_FOV_DEG / 2.0,
        }
        if r["type"] in ("NPC_", "CREA"):
            if r.get("dead") is not None:
                item["dead"] = bool(r["dead"])
            if r.get("hostile") is not None:
                item["hostile"] = bool(r["hostile"])
            if r.get("away"):
                item["leave_it" if not r["attacks"] else "enemy"] = AWAY[r["away"]]
                if r["attacks"]:
                    item["attacks"] = r["attacks"]
            elif r.get("at_companion") and r["attacks"]:
                item.update(enemy="attacks somebody who goes with you", attacks=r["attacks"])
            elif r.get("unaware"):
                item["enemy"] = "has not noticed you"
            hp, hb = r.get("hp"), r.get("hp_base")
            if isinstance(hp, (int, float)) and isinstance(hb, (int, float)) and hb > 0:
                item["health_pct"] = int(round(100.0 * max(0.0, min(1.0, hp / hb))))  # the enemy health bar
            item.update(rest_state(r))
        elif r.get("destroyed"):
            # SetDestroyed (AI-308): the game will not activate it, e.g. Knights of the Nine's
            # desecrated altars.
            item["destroyed"] = True
        if r["base"] in (quest_things or ()) and has and parse_hex_id(r["base"]) not in has:
            item["quest_item"] = "not in your pack"
        out.append(item)
    return out


def is_interior(obs: dict[str, Any]) -> bool | None:
    cf = obs.get("cflags")
    return None if cf is None else bool(int(cf) & 1)


def model_observation(
    obs: dict[str, Any],
    *,
    turn: int,
    world0: int,
    names: dict[str, str],
    last: dict[str, Any] | None,
    senses: int = 1,
    name_of: Any = None,
    preferred_refs: set[str] | None = None,
    quest_things: set[str] | None = None,
) -> dict[str, Any]:
    """vibqa.play.obs.v1 (senses 1) or v2 (adds `nearby`) from a shim observation. Never carries pointers,
    goal identities or extra state. `name_of(ref, base)` names nearby objects (v2)."""
    mode = int(obs.get("mode", 0))
    out: dict[str, Any] = {
        "v": 1,
        "turn": turn,
        "stop_reason": str(obs.get("stop_reason", "")),
        "t_ms": int(round((int(obs.get("world_frame", world0)) - world0) * 1000.0 / SHIM_FPS)),
        "mode": "game" if mode == 1 else "menu",
        "menu": None if mode == 1 else (int(obs.get("top_menu", 0)) or None),
        "cell": fmt_id(parse_hex_id(obs.get("cell_id"))),
        "interior": is_interior(obs),
    }
    if obs.get("pos") is not None:
        out["pos"] = [round(float(v), 1) for v in obs["pos"]]
    yaw = yaw_deg_of(obs)
    pitch = pitch_deg_of(obs)
    if yaw is not None:
        out["yaw_deg"] = round(yaw, 1)
        out["pitch_deg"] = round(pitch or 0.0, 1)
    out["target"] = target_of(obs, names)
    if senses >= 2:
        out["v"] = 2
        if out["target"] is not None and out["target"]["name"] is None and name_of is not None:
            tgt = obs.get("target") or {}
            out["target"]["name"] = name_of(out["target"]["ref"], fmt_id(parse_hex_id(tgt.get("base"))))
        resolve = name_of or (lambda r, b: names.get(r or "") or names.get(b or ""))
        out["nearby"] = nearby_of(obs, resolve, preferred_refs=preferred_refs, quest_things=quest_things)
    if obs.get("hp") is not None:
        out["hp"] = round(float(obs["hp"]), 1)
    out["last"] = last
    return out


def last_summary(
    action: dict[str, Any] | None,
    before: dict[str, Any],
    after: dict[str, Any],
    *,
    movement: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """`last` for the next observation: what the previous action asked for and what actually happened."""
    if action is None:
        return None
    out: dict[str, Any] = {"action": action["type"], "frames": int(after.get("frames_run", 0))}
    yb, ya = yaw_deg_of(before), yaw_deg_of(after)
    pb, pa = pitch_deg_of(before), pitch_deg_of(after)
    if action["type"] == "look":
        out["asked_yaw_deg"] = action.get("yaw_deg", 0.0)
        out["asked_pitch_deg"] = action.get("pitch_deg", 0.0)
        if yb is not None and ya is not None:
            out["got_yaw_deg"] = round(wrap180(ya - yb), 1)
        if pb is not None and pa is not None:
            out["got_pitch_deg"] = round(pa - pb, 1)
    elif action["type"] == "move":
        out["dir"] = action["dir"]
        out["asked_ms"] = action["ms"]
        if before.get("pos") and after.get("pos"):
            out["moved"] = round(math.dist(before["pos"][:2], after["pos"][:2]), 1)
        if movement is not None:
            out["frames"] = movement["frames_run"]
            out["result"] = movement
    elif action["type"] in ("go_to", "attack", "follow"):
        for k in ("ref", "marker"):
            if k in action:
                out[k] = action[k]
        if before.get("pos") and after.get("pos"):
            out["moved"] = round(math.dist(before["pos"][:2], after["pos"][:2]), 1)
        if after.get("go_to"):
            out["result"] = after["go_to"]
    elif action["type"] == "menu_select":
        out["option"] = action["option"]
    elif action["type"] == "press":
        out["key"] = action["key"]
    elif action["type"] == "wait":
        out["asked_ms"] = action["ms"]
    return out
