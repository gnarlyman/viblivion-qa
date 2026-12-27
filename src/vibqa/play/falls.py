"""Remember the approach to a damaging fall when resuming that failed checkpoint."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from vibqa.play import danger, journal, protocol, skills, store


def impact(rows: Iterable[dict]) -> dict | None:
    """A hit on dry ground followed by a steep fall into liquid, then death in liquid.

    The final position can be far from the useful warning. Prefer the approach on
    the last walk before the hit. Ignore overlapping model summaries and ordinary
    water entries, and discard the evidence if the player gets back to safety.
    """
    pending = landed = None
    last = {}
    for row in rows:
        if type(row.get("seq")) is not int:
            continue
        start, end = row.get("before") or {}, row.get("after") or {}
        last = end
        pos = start.get("pos")
        frame = end.get("world_frame")
        if (
            row.get("actor") == "skill"
            and (row.get("action") or {}).get("kind") == "walk"
            and danger.travel_hazard(start, end) == "hp_drop"
            and (start.get("body") or {}).get("in_water") == 0
            and pos
            and len(pos) == 3
            and all(math.isfinite(x) for x in pos)
            and type(frame) is int
        ):
            pending = dict(
                turn=row["turn"], cell_id=start["cell_id"], cflags=start.get("cflags"), pos=pos, frame=frame
            )
        if pending and (
            type(frame) is not int
            or not 0 <= frame - pending["frame"] <= 4 * protocol.SHIM_FPS
            or end.get("cell_id") != pending["cell_id"]
        ):
            pending = None
        if pending and skills.swimming(end) and end.get("pos") and pending["pos"][2] - end["pos"][2] > 100:
            landed, pending = pending, None
        if landed and end.get("pos") and end["pos"][2] >= landed["pos"][2] - 60 and not skills.swimming(end):
            landed = None
    return landed if skills.swimming(last) and last.get("hp", 1) <= 0 else None


def apply_retry(session: Any, root: Path) -> dict | None:
    """Trust only the verified node's own failed source or a direct automatic retry.

    The penalty belongs to this one in-memory graph. A new save or different goal
    gets a clean graph. A missing or partial trace never prevents a normal reload.
    """
    node = session.node
    if not node or node.get("goal") != session.opt.goal:
        return None
    recovery = session.opt.recovery or {}
    for sid in dict.fromkeys([recovery.get("session_id"), node.get("session_id")]):
        if not sid or sid in (".", "..") or not store.SESSION_ID_RE.fullmatch(sid):
            continue
        folder = root / sid
        try:
            result = json.loads((folder / "result.json").read_bytes())
            checks = result.get("judge_checks") or {}
            if (
                result.get("session_id") != sid
                or result.get("stop_reason") != "dead"
                or checks.get("assisted") is not False
                or checks.get("origin_verified") is not True
            ):
                continue
            if sid == node.get("session_id"):
                saved = next((n for n in result["nodes"] if n.get("node_id") == node["node_id"]), None)
                if not saved or saved.get("save_sha256") != node["save_sha256"]:
                    continue
                first = node["turn"]
            elif result.get("from_node") == node["node_id"]:
                first = 0
            else:
                continue
            with journal.open_lines(folder / "turns.jsonl") as stream:
                site = impact(json.loads(line) for i, line in enumerate(stream) if i >= first)
            if site and (grid := skills.nav_for(session, site)):
                grid.mark_risk(site["pos"])
                return {"source": sid, **site}
        except (OSError, KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue
    return None
