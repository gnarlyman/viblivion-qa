"""Read existing session traces to verify passage through the H-216 sewer gate."""

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any

from vibqa.play.judge import (
    _hex,
    _physical_activate,
    _physical_sample,
    _sample_valid,
    judge_exit_transition,
    load_goal,
)

LOCAL_GATE = "00066686"
SEWERS = "000272F2"
EXIT_DOOR = "0004BED7"
MOVE_DOWN = re.compile(r"^\d+ key_down 0x(?:11|1E|1F|20)$", re.M | re.I)
Row = dict[str, Any]


def _live_sewer_position(obs: Row) -> tuple[float, float] | None:
    pos, hp, flags = obs.get("pos"), obs.get("hp"), obs.get("cflags")
    if (
        _hex(obs.get("cell_id")) == SEWERS
        and isinstance(flags, int)
        and flags & 1
        and obs.get("mode") == 1
        and _sample_valid(obs)
        and isinstance(hp, (int, float))
        and hp > 0
        and isinstance(pos, list)
        and len(pos) == 3
        and all(isinstance(n, (int, float)) and math.isfinite(n) for n in pos)
    ):
        return pos[0], pos[1]
    return None


def _gate_activation(row: Row) -> bool:
    """Match a single Activate payload and its delivery with a live gate crosshair."""
    action = row.get("action") or {}
    before = row.get("before") or {}
    target = before.get("target") or {}
    if (
        _hex(target.get("ref")) != LOCAL_GATE
        or target.get("form_type") != 24
        or _live_sewer_position(before) is None
    ):
        return False
    if row["actor"] == "skill" and action == {"type": "skill_step", "kind": "open_gate"}:
        row = {**row, "action": {"type": "activate"}}
    return _physical_activate(row)


def _route_destination(row: Row) -> str | None:
    action = row.get("action") or {}
    if action.get("type") == "go_to":
        return _hex(action.get("ref"))
    if action.get("type") == "travel":
        survey = (row.get("model_obs") or {}).get("survey") or []
        selected = next((item for item in survey if item.get("i") == action.get("option")), {})
        return _hex(selected.get("ref"))
    return None


def _movement_routes(rows: list[Row]) -> dict[int, tuple[Row, str | None]]:
    routes = {}
    for row in rows:
        if (row.get("action") or {}).get("type") not in {"go_to", "travel"}:
            continue
        destination = _route_destination(row)
        span = (row.get("result") or {}).get("skill_turns")
        if isinstance(span, list) and len(span) == 2:
            for turn in range(span[0], span[1] + 1):
                routes[turn] = row, destination
    return routes


def _point(pos: tuple[float, float]) -> list[float]:
    return [round(n, 2) for n in pos]


def check_local_gate(rows: list[Row]) -> list[Row]:
    """Report movement after each delivered activation up to the next one."""
    routes = _movement_routes(rows)
    attempts: list[Row] = []
    attempt = None
    last = None
    for row in rows:
        before, after = row.get("before") or {}, row.get("after") or {}
        turn = row["turn"]
        route, destination = routes.get(turn, (row, None))
        if _gate_activation(row):
            origin = _live_sewer_position(after)
            attempt = {
                "activation_turn": turn,
                "model_turn": route.get("model_turn"),
                "actor": row["actor"],
                "crosshair": LOCAL_GATE,
                "activate_key_down": row["result"]["delivered"]["key_down"],
                "frame": row.get("frame"),
                "origin": _point(origin) if origin else None,
                "route_attempts": [],
                "crossing": None,
                "verdict": "unverified",
            }
            attempts.append(attempt)
            # Positive replays approached (384, 1696) from the prison side.
            last = after if origin and 200 <= origin[0] <= 550 and 1480 <= origin[1] <= 1730 else None
            continue
        if last is None or row.get("seq") is None:
            continue
        if (
            not _physical_sample(row)
            or before.get("seq") != last.get("seq")
            or before.get("frame") != last.get("frame")
            or _hex(after.get("cell_id")) != SEWERS
        ):
            last = None
            continue
        last = after
        origin = _live_sewer_position(before)
        pos = _live_sewer_position(after)
        if (
            pos is None
            or origin is None
            or not MOVE_DOWN.search(row["compiled"])
            or row["result"]["delivered"].get("key_down", 0)
            < sum(" key_down " in line for line in row["compiled"].splitlines())
        ):
            continue
        assert attempt is not None
        if destination == EXIT_DOOR:
            route_attempts = attempt["route_attempts"]
            if not route_attempts or route_attempts[-1]["turn"] != route["turn"]:
                route_attempts.append({
                    "turn": route["turn"],
                    "model_turn": route.get("model_turn"),
                    "from": _point(origin),
                    "outcome": route["result"]["go_to"]["outcome"],
                })
            route_attempts[-1]["to"] = _point(pos)
        if attempt["crossing"] is None:
            # A sample in the hall immediately beyond the gate distinguishes
            # onward motion from backing up or pacing along the gate face.
            if 200 <= pos[0] <= 700 and origin[1] < 1825 <= pos[1] <= 2100:
                attempt["crossing"] = {
                    "turn": turn,
                    "model_turn": route.get("model_turn"),
                    "route_destination": destination,
                    "position": _point(pos),
                    "frame": row.get("frame"),
                }
                attempt["verdict"] = "passed"
            elif destination == EXIT_DOOR:
                attempt["verdict"] = "failed"
    return attempts


def check(folder: Path) -> Row:
    manifest = json.loads((folder / "manifest.json").read_bytes())
    result = json.loads((folder / "result.json").read_bytes())
    with (folder / "turns.jsonl").open("rb") as stream:
        rows = sorted(map(json.loads, stream), key=lambda row: row["turn"])
    local = check_local_gate(rows)
    outside = judge_exit_transition(
        rows, load_goal("new_game"), forced_stop=result["stop_reason"] in {"stopped", "interrupted"}
    )
    samples = outside["checks"]
    build = manifest["build"]
    return {
        "session_id": manifest["session_id"],
        "build_id": build["id"],
        "git_sha": build["git_sha"],
        "from_node": result.get("from_node"),
        "stop_reason": result["stop_reason"],
        "local_gate": local,
        "outside": {
            "verdict": outside["verdict"],
            "exit_turn": samples["exit_turn"],
            "valid_samples": samples["outside_valid_samples"],
            "required_samples": samples["required_outside_samples"],
            "reasons": outside["reasons"],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session_root", type=Path)
    parser.add_argument("session_ids", nargs="+")
    args = parser.parse_args()
    for session_id in args.session_ids:
        print(json.dumps(check(args.session_root / session_id)))


if __name__ == "__main__":
    main()
