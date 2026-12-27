"""Qualify the level 1 through 5 campaign from recorded play and archived saves."""

from __future__ import annotations

import json
import re
from itertools import pairwise
from pathlib import Path
from struct import error as StructError
from typing import Any

from vibqa.compare.ess_diff import ATTRIBUTE_NAMES
from vibqa.play import advancement, checkpoints, journal

_NODE_ID = re.compile(r"[A-Za-z0-9_-]+")
_TARGET_LEVEL = 5
_MIN_BONUS = 4
_SELECTIONS = 3


def _campaign_nodes(root: Path, start: str, end: str) -> list[dict[str, Any]]:
    """Select the campaign segment after clean_progress has checked the terminal lineage."""
    nodes = []
    seen: set[str] = set()
    current = end
    while isinstance(current, str) and _NODE_ID.fullmatch(current) and current not in seen:
        seen.add(current)
        node = checkpoints.load(root, current)
        if node.get("node_id") != current:
            raise ValueError(f"Mismatched checkpoint identity at {current!r}")
        nodes.append(node)
        if current == start:
            return list(reversed(nodes))
        current = node.get("parent")
    raise ValueError(f"Locked start {start!r} is outside the selected end checkpoint's ancestry")


def _snapshot(node: dict[str, Any]) -> dict[str, Any]:
    path = Path(node["save"])
    try:
        stats = advancement.snapshot(path)
    except (OSError, ValueError, IndexError, OverflowError, StructError):
        stats = {}
    level = stats.get("level")
    attrs = stats.get("attributes")
    if not isinstance(attrs, dict) or attrs.keys() != set(ATTRIBUTE_NAMES) or any(
        type(value) is not int or not 0 <= value <= 255 for value in attrs.values()
    ):
        attrs = None
    return {
        "node_id": node["node_id"],
        "session_id": node["session_id"],
        "turn": node["turn"],
        "build": node.get("build"),
        "save": str(path),
        "save_sha256": node["save_sha256"],
        "level": level if type(level) is int and level >= 1 else None,
        "base_attributes": attrs,
        "skill_advance_count": stats.get("skill_advance_count"),
        "ready_to_level_up": stats.get("ready_to_level_up"),
    }


def _measure_pair(
    before: dict[str, Any], after: dict[str, Any], row: dict[str, Any],
) -> None:
    row.update(before=before, after=after)
    previous, current = before["base_attributes"], after["base_attributes"]
    if previous is None or current is None:
        row.update(status="unverified", reason="A bounding save lacks an unambiguous base attribute record")
        return
    deltas = {name: current[name] - previous[name] for name in ATTRIBUTE_NAMES}
    qualified = [name for name, delta in deltas.items() if delta >= _MIN_BONUS]
    row.update(deltas=deltas, qualifying_attributes=qualified)
    if (
        any(delta < 0 or delta > 5 for delta in deltas.values())
        or sum(delta > 0 for delta in deltas.values()) > _SELECTIONS
        or deltas["Luck"] > 1
    ):
        row.update(status="unverified", reason="Base attribute changes do not match a single normal level-up")
    elif len(qualified) < _SELECTIONS:
        row.update(
            status="failed",
            reason=f"Only {len(qualified)} of 3 base attributes increased by at least 4",
        )
    else:
        row.update(
            status="unverified", menu_closures=[], reason="No unique level-up menu closure between saves",
        )


def _confirm_menu_closures(root: Path, transitions: list[dict[str, Any]]) -> None:
    """Find physical level-up closures within the qualifying save intervals only."""
    sessions: dict[str, list[tuple[int, int, dict[str, Any]]]] = {}
    for row in transitions:
        if "menu_closures" not in row:
            continue
        before, after = row["before"], row["after"]
        sid = after["session_id"]
        after_turn = before["turn"] if before["session_id"] == sid else -1
        sessions.setdefault(sid, []).append((after_turn, after["turn"], row))
    for sid, windows in sessions.items():
        path = root / sid / "turns.jsonl"
        fence = max(upper for _, upper, _ in windows)
        pending = False
        with journal.open_lines(path) as stream:
            for line in stream:
                if not line.strip():
                    continue
                entry = json.loads(line)
                turn = entry["turn"]
                # Checkpoint actions are written after any deferred dialogue substeps.
                if turn == fence:
                    break
                if entry.get("seq") is None:
                    continue
                if entry.get("phase") == "checkpoint":
                    pending = False
                    continue
                pending, closed = advancement.level_menu_edge(entry["before"], entry["after"], pending)
                if closed:
                    for lower, upper, row in windows:
                        if lower < turn < upper:
                            row["menu_closures"].append(
                                {"journal": str(path), "turn": turn, "seq": entry["seq"]}
                            )
            else:
                raise ValueError(f"Turn history is incomplete at {sid!r} turn {fence}")
        for _, _, row in windows:
            if len(row["menu_closures"]) == 1:
                row["status"] = "passed"
                del row["reason"]


def _measure_transitions(
    evidence: list[dict[str, Any]], transitions: list[dict[str, Any]], issues: list[str],
) -> None:
    for item in evidence:
        if item["level"] is None or item["base_attributes"] is None:
            issues.append(f"Checkpoint {item['node_id']} lacks complete level and base attribute evidence")
    for before, after in pairwise(evidence):
        old, new = before["level"], after["level"]
        if old is None or new is None or old == new:
            continue
        if new < old:
            issues.append(f"Saved level regressed from {old} to {new} at {after['node_id']}")
            continue
        for row in transitions[old - 1:new - 1]:
            if row["status"] != "pending":
                row.pop("menu_closures", None)
                row.update(status="unverified", reason="Multiple candidate intervals for this transition")
            elif new != old + 1:
                row.update(
                    status="unverified", before=before, after=after,
                    reason=f"Saves jump from level {old} to {new} without an intermediate checkpoint",
                )
            else:
                _measure_pair(before, after, row)
    highest = max((item["level"] or 0 for item in evidence), default=0)
    for row in transitions:
        if row["status"] == "pending" and row["to_level"] <= highest:
            row.update(status="unverified", reason="No adjacent saves establish this observed transition")


def assess(sessions_root: Path, start_node: str, end_node: str) -> dict[str, Any]:
    """Return a JSON-ready qualification report including all four required transitions.

    A clean branch below the target is in progress only when all observed transitions passed.
    The caller supplies the locked start ID. Only its descendants on the selected branch
    can count. Clean input provenance is checked all the way back to New Game.
    """
    transitions = [
        {"from_level": level, "to_level": level + 1, "status": "pending"}
        for level in range(1, _TARGET_LEVEL)
    ]
    report: dict[str, Any] = {
        "status": "unverified",
        "passed": False,
        "start_node": start_node,
        "end_node": end_node,
        "origin_verified": False,
        "assisted": None,
        "start": None,
        "end": None,
        "transitions": transitions,
        "issues": [],
        "limitations": [
            "Qualification relies on the archived saves, hashes and recorded inputs. "
            "Unrecorded interventions and coordinated artifact tampering are outside this verification.",
            "Saved base attributes and a level-up menu closure establish a bounded transition. "
            "They cannot attribute every contributing skill gain to a specific action.",
        ],
    }
    issues = report["issues"]
    try:
        if not all(isinstance(nid, str) and _NODE_ID.fullmatch(nid) for nid in (start_node, end_node)):
            raise ValueError("Invalid start or end checkpoint ID")
        clean = checkpoints.clean_progress(sessions_root, {"node_id": end_node})
        if type(clean.get("assisted")) is not bool:
            raise ValueError("Missing assistance attribution for the selected lineage")
        report.update(origin_verified=True, assisted=clean["assisted"])
        if clean["assisted"]:
            report["status"] = "failed"
            issues.append("Selected lineage contains human, external or mock input or quest marker advice")
            return report
        nodes = _campaign_nodes(sessions_root, start_node, end_node)
        evidence = [_snapshot(node) for node in nodes]
        report.update(start=evidence[0], end=evidence[-1])
        if evidence[0]["level"] is not None and evidence[0]["level"] != 1:
            report["status"] = "failed"
            issues.append(f"Locked start must save level 1. It saves level {evidence[0]['level']}.")
            return report
        _measure_transitions(evidence, transitions, issues)
        _confirm_menu_closures(sessions_root, transitions)
    except (OSError, ValueError, IndexError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        issues.append(str(exc))
        return report

    statuses = {row["status"] for row in transitions}
    if "failed" in statuses:
        report["status"] = "failed"
    elif not issues and "unverified" not in statuses:
        if statuses == {"passed"}:
            report.update(status="passed", passed=True)
        else:
            report["status"] = "in_progress"
    return report
