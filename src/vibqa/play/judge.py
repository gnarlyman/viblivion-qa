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


# ---- data-driven judge (any goal with a `success` block and no bespoke judge) ----
#
# goal["success"] = {
#   "gates": [                                   # in order; the last one is completion
#     {"id": "accepted", "quests": {"00185FED": [20]}},
#     {"id": "complete", "quests": {"00185FED": [100]},
#      "items": {"00185DCD": {"max": 0}, "0000000F": {"delta_min": 1000}}}
#   ]
# }
#
# A gate holds on a turn when, in that turn's `after` watch sample, every listed quest stage is done
# (`q<quest>.done`) and every item bound holds: `min`/`max` on the count (`i<item>`), `delta_min`/`delta_max`
# on the count minus its baseline (the first watch sample of the session, a `before`). Gates are latched in
# order: a gate counts only on or after the turn of the gate before it. Every quest and item a gate names
# must be on the goal's private watch list (validate_success checks this).

_ITEM_BOUNDS = ("min", "max", "delta_min", "delta_max")


def validate_success(goal: dict[str, Any]) -> list[dict[str, Any]]:
    """The goal's success gates, normalised (IDs as 8 upper-case hex digits). Raises ValueError on a
    malformed block or one that names a quest or item the shim does not watch."""
    succ = goal.get("success")
    if not isinstance(succ, dict) or not isinstance(succ.get("gates"), list) or not succ["gates"]:
        raise ValueError("goal success needs a non-empty gates list")
    watch = str((goal.get("private") or {}).get("watch") or "")
    watched = {w.split(":")[0].strip().upper() for w in watch.split(",") if w.strip()}
    out: list[dict[str, Any]] = []
    for i, g in enumerate(succ["gates"]):
        if not isinstance(g, dict):
            raise ValueError(f"gate {i} is not an object")
        gid = str(g.get("id") or f"G{i + 1}")
        quests: dict[str, list[int]] = {}
        for q, stages in (g.get("quests") or {}).items():
            qid = _hex(q)
            if qid is None or not isinstance(stages, list) or not stages:
                raise ValueError(f"gate {gid}: bad quest {q!r}")
            if f"Q{qid}" not in watched:
                raise ValueError(f"gate {gid}: quest {qid} is not on the watch list")
            quests[qid] = [int(s) for s in stages]
        items: dict[str, dict[str, int]] = {}
        for it, bounds in (g.get("items") or {}).items():
            iid = _hex(it)
            if iid is None or not isinstance(bounds, dict) or not bounds or set(bounds) - set(_ITEM_BOUNDS):
                raise ValueError(f"gate {gid}: bad item {it!r} (bounds {list(_ITEM_BOUNDS)})")
            if f"I{iid}" not in watched:
                raise ValueError(f"gate {gid}: item {iid} is not on the watch list")
            items[iid] = {k: int(v) for k, v in bounds.items()}
        if not quests and not items:
            raise ValueError(f"gate {gid} has no condition")
        out.append({"id": gid, "quests": quests, "items": items})
    return out


def _gate_holds(gate: dict[str, Any], after: dict[str, Any], base: dict[str, int]) -> bool:
    for qid, stages in gate["quests"].items():
        q = _watch(after, f"q{qid}")
        done = set(q.get("done") or []) if isinstance(q, dict) else set()
        if not all(s in done for s in stages):
            return False
    for iid, b in gate["items"].items():
        n = _watch(after, f"i{iid}")
        if not isinstance(n, int) or n < 0:
            return False
        if "min" in b and n < b["min"]:
            return False
        if "max" in b and n > b["max"]:
            return False
        if "delta_min" in b or "delta_max" in b:
            if iid not in base:
                return False
            d = n - base[iid]
            if "delta_min" in b and d < b["delta_min"]:
                return False
            if "delta_max" in b and d > b["delta_max"]:
                return False
    return True


def judge_success(turns: list[dict[str, Any]], goal: dict[str, Any], *, forced_stop: bool) -> dict[str, Any]:
    """Data-driven verdict from goal["success"] (see above). `passed` needs the last gate with no human
    turns, no forced stop and no watch faults on a watched key a gate uses. The checks name the first turn of
    each gate (`gate_turns`), the highest gate (`gate`) and `complete_turn` (the last gate's turn), which the
    session reads to end the play loop."""
    gates = validate_success(goal)
    keys = {f"q{q}" for g in gates for q in g["quests"]} | {f"i{i}" for g in gates for i in g["items"]}
    base: dict[str, int] = {}
    for t in turns:  # the baseline: each item's first valid count, from the earliest sample
        for obs in (t.get("before"), t.get("after")):
            for iid in {i for g in gates for i in g["items"]}:
                n = _watch(obs if isinstance(obs, dict) else None, f"i{iid}")
                if iid not in base and isinstance(n, int) and n >= 0:
                    base[iid] = n
    gate_turns: dict[str, int | None] = {g["id"]: None for g in gates}
    faults = 0
    k = 0  # the next gate to reach
    for t in turns:
        after = t.get("after")
        if not isinstance(after, dict):
            continue
        if any(_watch(after, key) == "fault" for key in keys):
            faults += 1
            continue
        while k < len(gates) and _gate_holds(gates[k], after, base):
            gate_turns[gates[k]["id"]] = int(t.get("turn", -1))
            k += 1
    last = next((t["after"] for t in reversed(turns) if isinstance(t.get("after"), dict)), {})
    checks: dict[str, Any] = {
        "gate_turns": gate_turns,
        "gate": gates[k - 1]["id"] if k else None,
        "complete_turn": gate_turns[gates[-1]["id"]],
        "baseline": {f"i{i}": n for i, n in sorted(base.items())},
        "final": {key: _watch(last, key) for key in sorted(keys)},
        "watch_faults": faults,
    }
    humans = [t["turn"] for t in turns if t.get("actor") == "human"]
    checks["human_turns"] = humans
    checks["forced_stop"] = forced_stop
    reasons: list[str] = []
    if humans:
        reasons.append(f"human act on turns {humans[:10]}")
    if forced_stop:
        reasons.append("forced stop")
    if checks["complete_turn"] is None:
        reasons.append(f"goal not completed (highest gate {checks['gate']})")
    if faults:
        reasons.append(f"{faults} watch faults")
    return {"verdict": "failed" if reasons else "passed", "reasons": reasons, "checks": checks}


def judge_for(goal_id: str, goal: dict[str, Any]) -> Any:
    """The goal's judge: a bespoke one (JUDGES) first, else the data-driven one when the goal has a
    `success` block, else None."""
    fn = JUDGES.get(goal_id)
    if fn is not None:
        return fn
    if isinstance(goal.get("success"), dict):
        return judge_success
    return None
