"""Console close keys that a teleport made redundant, removed for both engines (H-168).

`coc`/`coe`/`cow`/`player.moveto` close `MenuConsole` by themselves when executed. A script that
still presses the console key (`0x29`) right after such a command would reopen the console, and
every later console key would then be inverted (text typed into gameplay). The viblivion `--shim`
runner has removed these keys since H-01/H-07; the Retail runner kept them until H-168, so after a
same-cell `player.moveto` Retail reopened its console (H-157, `s_self_shadow_bias` R#5559) while
viblivion did not. Both engines now get the same input with these keys removed.

After a cell-change teleport (`coc`/`coe`/`cow`) the key lands in Retail's loading screen, which
swallows it (the 11 such keys in every current golden were delivered during the load, mode 2, and
the console stayed closed), so removing it there changes nothing Retail does.
"""

from __future__ import annotations

import re

AUTOCLOSE_CONSOLE_PREFIXES = (
    "coc ",
    "centeroncell ",
    "coe ",
    "centeronexterior ",
    "cow ",
    "centeronworld ",
    "player.moveto ",
    "00000014.moveto ",
)

# Teleports that always change cell, so a key typed after them lands in Retail's loading screen.
_CELL_CHANGE_RE = re.compile(r"^(?:coc|centeroncell|coe|centeronexterior|cow|centeronworld)\b", re.I)

# Events before this frame are pre-world main-menu input that the viblivion shim never replays.
POST_WORLD_MIN_FRAME = 701

# 1 = H-168: the Retail input drops the close key after a teleport that already closed the console.
CONSOLE_AUTOCLOSE_RULE = 1


def is_autoclose_console_command(cmd_arg: str) -> bool:
    """Return True iff executing `cmd_arg` auto-closes MenuConsole in Oblivion."""
    low = cmd_arg.strip().lower()
    return any(low.startswith(prefix) for prefix in AUTOCLOSE_CONSOLE_PREFIXES)


def _is_tilde(op: str, arg: str, kind: str) -> bool:
    return op == kind and arg.lower() == "0x29"


def find_redundant_autoclose_tilde_indices(events: list[tuple[int, str, str]]) -> set[int]:
    """Return indices of the `0x29` close events that directly follow an auto-closing teleport.

    A console block `0x29`, `text ...`/`0x1C` ..., `0x29` whose last command is a teleport: the
    trailing `0x29` (and its key_up) is redundant, unless text follows it (then it opens the console
    for the next block and is kept).
    """
    n = len(events)
    redundant: set[int] = set()
    i = 0
    while i < n:
        _fr, op, arg = events[i]
        if _is_tilde(op, arg, "key_down"):
            after_open = i + 1
            if after_open < n and _is_tilde(*events[after_open][1:], "key_up"):
                after_open += 1
            k = after_open
            if k < n and events[k][1] == "text":
                last_cmd = ""
                while k < n:
                    _k_fr, k_op, k_arg = events[k]
                    if k_op == "text":
                        last_cmd = k_arg
                        k += 1
                    elif k_op in ("key_down", "key_up") and k_arg.lower() == "0x1c":
                        k += 1
                    else:
                        break
                if k < n and _is_tilde(*events[k][1:], "key_down"):
                    after_close = k + 1
                    if after_close < n and _is_tilde(*events[after_close][1:], "key_up"):
                        after_close += 1
                    opens_next_block = after_close < n and events[after_close][1] == "text"
                    if not opens_next_block and is_autoclose_console_command(last_cmd):
                        redundant.update(range(k, after_close))
                        k = after_close
                i = k
                continue
        i += 1
    return redundant


def _parse_with_lines(script_text: str, min_frame: int) -> tuple[list[tuple[int, str, str]], list[int]]:
    """`<frame> <op> [arg]` events at or above `min_frame`, with the line index of each."""
    events: list[tuple[int, str, str]] = []
    line_idx: list[int] = []
    for n, raw in enumerate(script_text.splitlines()):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        try:
            fr = int(parts[0])
        except ValueError:
            continue
        if fr < min_frame:
            continue
        events.append((fr, parts[1].lower(), parts[2].strip() if len(parts) >= 3 else ""))
        line_idx.append(n)
    return events, line_idx


def redundant_autoclose_keys(
    script_text: str, *, min_frame: int = POST_WORLD_MIN_FRAME
) -> list[tuple[int, str]]:
    """(key_down frame, teleport command) for each close key removed from `script_text`."""
    events, _lines = _parse_with_lines(script_text, min_frame)
    out: list[tuple[int, str]] = []
    for idx in sorted(find_redundant_autoclose_tilde_indices(events)):
        fr, op, _arg = events[idx]
        if op != "key_down":
            continue
        cmd = next((events[j][2] for j in range(idx - 1, -1, -1) if events[j][1] == "text"), "")
        out.append((fr, cmd))
    return out


def strip_redundant_autoclose_keys(script_text: str, *, min_frame: int = POST_WORLD_MIN_FRAME) -> str:
    """Remove the lines of redundant post-teleport close keys; every other line is kept as is.

    Same events as the viblivion shim input drops (`extract_shim_script_from_retail_script`), so
    both engines get the same effective input.
    """
    events, line_idx = _parse_with_lines(script_text, min_frame)
    drop = {line_idx[i] for i in find_redundant_autoclose_tilde_indices(events)}
    if not drop:
        return script_text
    lines = script_text.splitlines()
    kept = [line for n, line in enumerate(lines) if n not in drop]
    return "\n".join(kept) + ("\n" if script_text.endswith("\n") else "")


def console_autoclose_rule_for_script(script_text: str) -> int | None:
    """The H-168 rule if removing the close keys changes what Retail did with this script, else None.

    Recorded in the Retail capture fingerprint so older goldens of such scripts stop counting as
    current. A key after a cell-change teleport is not counted: Retail's loading screen swallowed it,
    so goldens captured with it are unchanged. A key after a `player.moveto` is (Retail reopened its
    console there, H-157), even though a cross-cell `moveto` also loads.
    """
    for _fr, cmd in redundant_autoclose_keys(script_text):
        if not _CELL_CHANGE_RE.match(cmd.strip()):
            return CONSOLE_AUTOCLOSE_RULE
    return None
