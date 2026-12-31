"""Who, lying dead, stands up again: those whom a script of the game brings back to life.

The ghosts of Vitharn fight their last battle over and over. Althel stands at her post for 13 seconds, is
slain, and stands there again half a minute later. batch1_good_191 had her arrows, found her dead time after
time, was told to find another way, and turned to other things.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import quest_spots, skills

_RAISES = re.compile(r"\b(\w+)\s*\.\s*resurrect\b")
HERE = P.NEARBY_RADIUS  # farther off they wait in the wings, until the script moves them to their post
NOTE = "the quest brings them back to life again and again: ask waits until they stand"
WAIT, LOOK = 2700, 30  # frames: one round of a battle that goes on takes 40 seconds; how often one looks


def load(master: Path, plugins: E.Plugins = None) -> frozenset[str]:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> frozenset[str]:
    named = {name for _, _, record in E.records(paths, {b"QUST", b"SCPT"})
             for tag, data in E._subrecords(record) if tag == b"SCTX" and b"resurrect" in data.lower()
             for line in quest_spots._lines(E._zstr(data)) for name in _RAISES.findall(line)}
    return frozenset(
        P.fmt_id(ref) for _, flags, ref, _, _, read in E.placed(paths, {b"ACHR"}) if not flags & E.DELETED
        and E._zstr(dict(E._subrecords(read())).get(b"EDID", b"")).lower() in named)


def rises(session: Any, ref: str) -> bool:
    return ref in (getattr(session, "revived", None) or ())


def stands(session: Any, ref: str) -> bool:
    row = skills._find(session.cur, ref)
    return bool(row) and not row["dead"] and row["dist"] <= HERE


def show(session: Any, view: dict[str, Any]) -> None:
    """Put them among the people near her, dead or still in the wings, and say that they can be asked."""
    raised = [row for row in P.nearby_raw(session.cur) if rises(session, row["ref"])]
    listed = {row["ref"]: row for row in view.get("nearby") or ()} if raised else {}
    for row in raised:
        if row["ref"] not in listed:
            view.setdefault("nearby", []).append({
                "ref": row["ref"], "type": row["type"], "name": session.name_of(row["ref"], row["base"]),
                "dist": round(row["dist"]), "dead": bool(row["dead"]), "rises": NOTE})
        elif row["dead"]:
            listed[row["ref"]]["rises"] = NOTE


def await_(session: Any, ref: str, run: Any) -> bool:
    """Go to where the body lies and stay there until they stand again. False when they do not."""
    row = skills._find(session.cur, ref)
    if row and row["dead"] and row["dist"] <= HERE:
        walk = skills.travel(session, list(row["pos"]))
        run.steps, run.frames = run.steps + walk.get("steps", 0), run.frames + walk.get("frames", 0)
    until = run.frames + WAIT
    while not stands(session, ref):
        if run.frames >= until or session.cur.get("mode") != 1 or skills._hostiles(
                session.cur, skills.HOSTILE_NEAR):
            return False
        run.step({"type": "wait", "ms": LOOK * 1000 // 60}, "talk_wait")
    return True
