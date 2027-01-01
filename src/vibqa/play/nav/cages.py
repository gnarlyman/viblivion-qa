"""Cages over things, as the scripts of the game have them.

A Varla Stone in an Ayleid ruin often stands under one, in plain sight and within reach. Whoever uses the cage
itself is told that it is raised from elsewhere: only what is linked to it can do that, a block in some wall.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

Box = tuple[tuple[float, ...], tuple[float, ...]]

_OTHERS = re.compile(r"isactionref player\s*(?:==\s*0|!=\s*1)")


def raised(used: Iterable[tuple[str, tuple[str, ...]]], script: str) -> tuple[str, int] | None:
    """The variable of this cage that keeps how it stands, and its value when it is up for good. `used`: what
    the script does when somebody activates it, each command with the conditions around it. None when it is no
    such cage: the player can work it, or something lets it down again."""
    if re.search(r"playgroup\s+backward", script):
        return None
    branches: dict[tuple[str, ...], list[str]] = {}
    for cmd, guards in used:
        branches.setdefault(guards, []).append(cmd)
    moving = [(guards, cmds) for guards, cmds in branches.items()
              if any(cmd.startswith("playgroup forward") for cmd in cmds)]
    if len(moving) != 1:
        return None
    guards, cmds = moving[0]
    terms = [" ".join(term.strip("() ").split()) for guard in guards for term in guard.split("&&")]
    if not any(_OTHERS.fullmatch(term) for term in terms):
        return None
    kept = [m[1] for cmd in cmds if (m := re.fullmatch(r"set (\w+) to 1", cmd)) and f"{m[1]} == 0" in terms]
    if len(kept) != 1:
        return None
    return kept[0], max(map(int, re.findall(rf"\bset\s+{kept[0]}\s+to\s+(\d+)\b", script)))


def inside(box: Box | None, pos: Sequence[float] | None) -> bool:
    """Whether this spot is under the cage."""
    return bool(box and pos) and all(
        low <= at <= high for low, at, high in zip(box[0], pos, box[1], strict=False))
