"""`paste` lines in scenario scripts: console commands without hand-timed keystrokes.

`<frame> paste <cmd>[\\n<cmd>...]` types each command into the (already open) console and
presses Enter, one after another. It expands to plain `text` + Enter key lines before the script
reaches either engine, so Retail (whose stand-in has no clipboard) and Viblivion get the same
events on the same frames.

Both input layers type one character every 2 frames (`text` in tools/vib_shim/vib_sdl2_shim.cpp
and tools/retail_standins/dinput8.cpp), so a command of n characters takes 2n frames. Enter goes
down 2 frames after the last character. A paste that would still be typing when the script's next
event fires is an error, with the frame it needs.
"""

from __future__ import annotations

import re

FRAMES_PER_CHAR = 2
ENTER_GAP = 2  # frames between the last character and Enter
ENTER_HOLD = 4
NEXT_GAP = 4  # frames between Enter's release and the next command

_LINE = re.compile(r"^\s*(\d+)\s+(\S+)(?:\s+(.*))?$")


def paste_commands(arg: str) -> list[str]:
    """The commands of one `paste` line: split on a literal `\\n`, blanks dropped."""
    return [c.strip() for c in arg.split("\\n") if c.strip()]


def paste_events(frame: int, arg: str) -> tuple[list[str], int]:
    """The `text` / Enter lines for one paste starting at `frame`, and the frame it ends on."""
    out: list[str] = []
    f = frame
    for cmd in paste_commands(arg):
        enter = f + FRAMES_PER_CHAR * len(cmd) + ENTER_GAP
        out += [f"{f} text {cmd}", f"{enter} key_down 0x1C", f"{enter + ENTER_HOLD} key_up 0x1C"]
        f = enter + ENTER_HOLD + NEXT_GAP
    return out, f - NEXT_GAP


def expand_paste(script: str, *, name: str = "script") -> str:
    """Return `script` with every `paste` line expanded; other lines are kept as they are."""
    if not re.search(r"^\s*\d+\s+paste\b", script, re.MULTILINE):
        return script
    lines = script.splitlines()
    frames = []
    for line in lines:
        m = _LINE.match(line)
        frames.append(int(m[1]) if m and not line.lstrip().startswith("#") else None)
    out: list[str] = []
    for i, line in enumerate(lines):
        m = _LINE.match(line)
        if not m or line.lstrip().startswith("#") or m[2] != "paste":
            out.append(line)
            continue
        start = int(m[1])
        if not paste_commands(m[3] or ""):
            raise ValueError(f"{name} line {i + 1}: paste has no command")
        events, end = paste_events(start, m[3] or "")
        later = [f for j, f in enumerate(frames) if j != i and f is not None and start <= f <= end]
        if later:
            raise ValueError(
                f"{name} line {i + 1}: paste at frame {start} types until frame {end}, but the "
                f"script has an event at frame {min(later)}; move that event after {end}"
            )
        out += events
    return "\n".join(out) + ("\n" if script.endswith("\n") else "")
