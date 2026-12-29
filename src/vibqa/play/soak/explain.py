"""Inspect a journal turn without invoking a controller or loading game assets."""

from __future__ import annotations

import json
import lzma
import sys
from dataclasses import asdict
from pathlib import Path

from vibqa.play import journal, retention
from vibqa.play.results import ActionResult
from vibqa.play.state import WorldSnapshot


def _owner(action: dict) -> str:
    verb = (
        action.get("kind")
        if action.get("type") == "skill_step"
        else action.get("type") or action.get("intent")
    )
    if verb in {
        "walk",
        "go_to",
        "travel",
        "rejoin_path",
        "roam_heading",
        "move",
        "jump",
        "confirm",
        "follow",
    }:
        return "nav"
    if verb in {"attack", "retreat", "evade", "block", "cast"} or str(verb).startswith("duel_"):
        return "combat"
    if verb in {"ask", "dialogue", "quest", "persuade"}:
        return "quests"
    if verb in {
        "wear",
        "loot",
        "buy",
        "sell",
        "repair",
        "menu_select",
        "close_menu",
        "click",
        "equip",
        "use",
    }:
        return "ui"
    if verb in {"activate_now", "idle_wait", "press", "wait", "activate", "look"}:
        return "ipc"
    return "unknown"


def _complete(path: Path):
    with journal.open_lines(path) as stream:
        for line in stream:
            if line.endswith(b"\n"):
                yield json.loads(line)


def _flight(folder: Path, at: int):
    """Standalone decisions have one-based turns. Adjacent samples do not prove causality."""
    for row in _complete(folder / "decisions.jsonl"):
        if row["turn"] != at or row["role"] != "decision":
            continue
        before, after = {}, {}
        for sample in _complete(folder / "telemetry_10hz.jsonl"):
            if sample["world_frame"] > row["world_frame"]:
                after = sample
                break
            before = sample
        return dict(
            turn=at,
            before=before,
            after=after,
            action=row["intent"],
            result={"outcome": "unverified_flight_sample"},
            sampled=True,
        )
    return None


def explain(folder: Path, at: int) -> str:
    if at < 0:
        raise ValueError("expected a non-negative turn")
    flight = folder / "flight_log"
    if (
        not journal.kept(folder / "turns.jsonl")
        and not (folder / "chapters").is_dir()
        and journal.kept(flight / "decisions.jsonl")
    ):
        row = _flight(flight, at)
    else:
        row = next(retention.iter_records(folder, at=at), None)
    if row is None:
        raise ValueError(f"No recorded turn {at} in {folder}")
    before, after = row.get("before") or {}, row.get("after") or {}
    world = WorldSnapshot.from_obs(before)
    summary = dict(
        seq=world.seq,
        frame=world.world_frame,
        cell=world.cell,
        pos=world.pos,
        hp=world.hp,
        mp=world.mp,
        quest=world.active_quest,
        menu=before.get("top_menu"),
    )
    action = row["action"]
    owner = row.get("owner") or f"{_owner(action)} (inferred)"
    raw = row.get("action_result") or row.get("result") or {}
    if "status" in raw and "effect" in raw:
        outcome = {k: v for k, v in raw.items() if k != "detail"}
    else:
        detail = raw.get("go_to") or raw.get("movement") or raw
        if detail.get("stop_reason") and "outcome" not in detail:
            detail = dict(detail, outcome=detail["stop_reason"])
        if not detail:
            detail = {"outcome": "missing_result"}
        result = ActionResult.from_legacy(action.get("type", ""), detail, before, after)
        outcome = dict(
            status=result.status,
            cause=result.cause,
            retry=result.retry,
            until=result.until,
            goal_met=result.goal_met,
            outcome=detail.get("outcome"),
            effect=asdict(result.effect),
        )
        if row.get("sampled"):
            outcome = dict(
                status="unverified", evidence="adjacent telemetry samples", effect=outcome["effect"]
            )
    delta = outcome.pop("effect")
    lines = [f"Turn {at}", f"WorldSnapshot {json.dumps(summary)}", f"Owner {owner}"]
    if query := row.get("owner_query"):
        lines.append(f"Query {json.dumps(query)}")
    lines.extend(
        [
            f"Action {json.dumps(action)}",
            f"ActionResult {json.dumps(outcome)}",
            f"StateDelta {json.dumps(delta)}",
        ]
    )
    return "\n".join(lines)


def main(root: Path, args) -> int:
    try:
        path = Path(args.session_or_chapter)
        if not path.is_absolute():
            path = root / path
        print(explain(path, args.at))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, lzma.LZMAError, EOFError) as exc:
        print(f"Cannot explain turn {args.at} — {exc}", file=sys.stderr)
        return 2
    return 0
