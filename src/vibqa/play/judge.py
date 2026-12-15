"""Private success predicates (spec section 9). The judge sees the shim observations; drivers never do."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOALS_DIR = Path(__file__).resolve().parent / "goals"


def load_goal(goal_id: str) -> dict[str, Any]:
    p = GOALS_DIR / f"{goal_id}.json"
    if not p.is_file():
        raise FileNotFoundError(f"unknown goal {goal_id!r} ({p})")
    return json.loads(p.read_text(encoding="utf-8"))


def _hex(raw: Any) -> str | None:
    if raw is None:
        return None
    try:
        return f"{int(str(raw), 16):08X}"
    except ValueError:
        return None


def judge_weye_exit(
    turns: list[dict[str, Any]], goal: dict[str, Any], *, forced_stop: bool
) -> dict[str, Any]:
    """Pass requires every condition of spec section 9; missing evidence gives `unverified`.

    `turns` are the session's turn records (turns.jsonl) in order, each with `actor`, `action` (validated,
    or null), `before` and `after` (shim observations). Harness pre-roll turns count for sample validity
    but never as the AI's activations.
    """
    priv = goal["private"]
    start_cell, exit_cell, door = priv["start_cell"], priv["exit_cell"], priv["door_ref"]
    need_outside = int(priv.get("outside_samples", 10))
    checks: dict[str, Any] = {}
    reasons: list[str] = []
    model_turns = [t for t in turns if t.get("actor") in ("model", "human")]
    if not model_turns:
        return {"verdict": "unverified", "reasons": ["no model turns"], "checks": checks}

    first = model_turns[0].get("before") or {}
    checks["first_cell"] = _hex(first.get("cell_id"))
    if checks["first_cell"] is None:
        reasons.append("first observation has no cell")
    elif checks["first_cell"] != start_cell:
        return {
            "verdict": "failed",
            "reasons": [f"first observation in {checks['first_cell']}"],
            "checks": checks,
        }

    door_acts: list[int] = []
    other_acts: list[dict[str, Any]] = []
    exit_turn: int | None = None
    for t in model_turns:
        act = t.get("action") or {}
        before = t.get("before") or {}
        after = t.get("after") or {}
        if act.get("type") == "activate":
            tgt = before.get("target") if int(before.get("mode", 0)) == 1 else None
            ref = _hex(tgt.get("ref")) if isinstance(tgt, dict) else None
            if ref == door:
                door_acts.append(int(t["turn"]))
                if _hex(before.get("cell_id")) == start_cell and _hex(after.get("cell_id")) == exit_cell:
                    exit_turn = int(t["turn"])
            elif ref is not None:
                other_acts.append({"turn": t["turn"], "ref": ref})
    checks["door_activations"] = door_acts
    checks["other_activations"] = other_acts
    checks["exit_turn"] = exit_turn

    # Samples after the exit: the `after` observation of the exit turn and every later turn. The run of
    # consecutive valid mode-1 samples in the exit cell starts at the first mode-1 sample; samples taken in a
    # menu in the exit cell before that (a loading screen still up) are skipped, not counted as a break.
    outside = 0
    if exit_turn is not None:
        started = False
        for t in turns:
            if int(t.get("turn", -1)) < exit_turn or t.get("after") is None:
                continue
            after = t["after"]
            in_exit = _hex(after.get("cell_id")) == exit_cell
            if not started and in_exit and int(after.get("mode", 0)) != 1 and _sample_valid(after):
                continue
            if in_exit and int(after.get("mode", 0)) == 1 and _sample_valid(after):
                started = True
                outside += 1
            else:
                break
    checks["outside_valid_samples"] = outside

    invalid = [t["turn"] for t in turns if t.get("after") is not None and not _sample_valid(t["after"])]
    checks["invalid_samples"] = invalid
    humans = [t["turn"] for t in turns if t.get("actor") == "human"]
    checks["human_turns"] = humans
    checks["forced_stop"] = forced_stop

    if other_acts:
        reasons.append(f"activated other targets {other_acts}")
    if len(door_acts) != 1:
        reasons.append(f"{len(door_acts)} door activations (need exactly 1)")
    if exit_turn is None:
        reasons.append("no turn changed the cell from start to exit on a door activation")
    if invalid:
        reasons.append(f"invalid samples on turns {invalid}")
    if humans:
        reasons.append(f"human act on turns {humans}")
    if forced_stop:
        reasons.append("forced stop")
    if reasons:
        return {"verdict": "failed", "reasons": reasons, "checks": checks}
    if outside < need_outside:
        return {
            "verdict": "unverified",
            "reasons": [f"only {outside} valid outside samples (need {need_outside})"],
            "checks": checks,
        }
    return {"verdict": "passed", "reasons": [], "checks": checks}


def _sample_valid(obs: dict[str, Any]) -> bool:
    v = obs.get("valid") or {}
    return bool(v.get("player") and v.get("cell") and v.get("im") and v.get("target"))


def _watch(obs: dict[str, Any] | None, key: str) -> Any:
    return ((obs or {}).get("watch") or {}).get(key)


def judge_go_fish(turns: list[dict[str, Any]], goal: dict[str, Any], *, forced_stop: bool) -> dict[str, Any]:
    """Go Fish (SQ09) gates of spec 14.6, from the shim watch list (quest stages done, item counts):

    * R2: stage 10 done (the quest accepted in conversation);
    * R3: at least one Rumare Slaughterfish Scale in the inventory and stage 15 done;
    * R4: stage 100 done and the reward ring in the inventory.

    `passed` needs R4 with no human turns and no forced stop. The checks name the first turn of each gate.
    """
    priv = goal["private"]
    qk = f"q{priv['quest']}"
    sk, rk = f"i{priv['scales']}", f"i{priv['reward']}"
    checks: dict[str, Any] = {"accept_turn": None, "first_scale_turn": None, "complete_turn": None}
    max_scales = 0
    faults = 0
    for t in turns:
        after = t.get("after")
        if not isinstance(after, dict):
            continue
        q = _watch(after, qk)
        if q == "fault":
            faults += 1
            continue
        done = set(q.get("done") or []) if isinstance(q, dict) else set()
        n = _watch(after, sk)
        ring = _watch(after, rk)
        if isinstance(n, int):
            max_scales = max(max_scales, n)
        turn = int(t.get("turn", -1))
        if checks["accept_turn"] is None and int(priv["accept_stage"]) in done:
            checks["accept_turn"] = turn
        if checks["first_scale_turn"] is None and isinstance(n, int) and n >= 1 and 15 in done:
            checks["first_scale_turn"] = turn
        if (
            checks["complete_turn"] is None
            and int(priv["complete_stage"]) in done
            and isinstance(ring, int)
            and ring >= 1
        ):
            checks["complete_turn"] = turn
    last = next((t["after"] for t in reversed(turns) if isinstance(t.get("after"), dict)), {})
    lq = _watch(last, qk)
    checks["final_stage"] = lq.get("stage") if isinstance(lq, dict) else None
    checks["final_done"] = lq.get("done") if isinstance(lq, dict) else None
    checks["final_scales"] = _watch(last, sk)
    checks["max_scales"] = max_scales
    checks["watch_faults"] = faults
    humans = [t["turn"] for t in turns if t.get("actor") == "human"]
    checks["human_turns"] = humans
    checks["forced_stop"] = forced_stop
    gate = (
        "R4"
        if checks["complete_turn"] is not None
        else (
            "R3"
            if checks["first_scale_turn"] is not None
            else ("R2" if checks["accept_turn"] is not None else None)
        )
    )
    checks["gate"] = gate
    reasons: list[str] = []
    if humans:
        reasons.append(f"human act on turns {humans[:10]}")
    if forced_stop:
        reasons.append("forced stop")
    if gate != "R4":
        reasons.append(f"quest not completed (highest gate {gate})")
    if faults:
        reasons.append(f"{faults} watch faults")
    return {"verdict": "failed" if reasons else "passed", "reasons": reasons, "checks": checks}


JUDGES = {"weye_exit": judge_weye_exit, "go_fish": judge_go_fish}
