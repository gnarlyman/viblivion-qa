"""Private success predicates (spec section 9). The judge sees the shim observations; drivers never do."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from vibqa.play.protocol import at_load_menu

GOALS_DIR = Path(__file__).resolve().parent / "goals"
# Decided by the player: by a model, or the next step of what it asked for. rt-play says it in more words.
OWN = ("model", "onward", "decision", "obvious", "reflex")
# The harness standing still: to look again, to let the model think, or while a save is written.
PAUSES = ("confirm", "hold", "think", "checkpoint")


def load_goal(goal_id: str) -> dict[str, Any]:
    p = GOALS_DIR / f"{goal_id}.json"
    if not p.is_file():
        raise FileNotFoundError(f"unknown goal {goal_id!r} ({p})")
    return json.loads(p.read_text(encoding="utf-8"))


def is_new_game_lineage(goal_id: str) -> bool:
    """Clean play starts at the title or continues from an audited branch of that run."""
    if not isinstance(goal_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", goal_id):
        return False
    if goal_id == "new_game":
        return True
    try:
        return load_goal(goal_id).get("requires_new_game_node") is True
    except FileNotFoundError:
        return False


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


def _physical_sample(t: dict[str, Any]) -> bool:
    """A delivered turn has a shim sequence and matching adjacent observations."""
    seq = t.get("seq")
    before, after = t.get("before"), t.get("after")
    return (
        isinstance(seq, int)
        and isinstance(before, dict)
        and isinstance(after, dict)
        and before.get("seq") == seq
        and after.get("seq") == seq + 1
        and isinstance(before.get("frame"), int)
        and isinstance(after.get("frame"), int)
        and after["frame"] > before["frame"]
        and isinstance(t.get("compiled"), str)
        and t["compiled"].startswith(f"turn {seq}\n")
        and isinstance((t.get("result") or {}).get("delivered"), dict)
        and after.get("delivered") == t["result"]["delivered"]
        and isinstance(after.get("frames_run"), int)
        and after["frames_run"] > 0
        and t["result"].get("frames_run") == after["frames_run"]
    )


def _physical_activate(t: dict[str, Any]) -> bool:
    if not _physical_sample(t) or (t.get("action") or {}).get("type") != "activate":
        return False
    text = t["compiled"]
    delivered = t["result"]["delivered"]
    # In a real-time run the game goes on after the key ("hold 0"), and mostly without a picture ("shot 0").
    lines = [line for line in text.splitlines() if line not in ("hold 0", "shot 0")]
    return bool(
        len(lines) == 6
        and re.fullmatch(r"frames \d+", lines[1])
        and lines[2] == "stop_on_target 0"
        and re.fullmatch(r"\d+ key_down 0x39", lines[3])
        and re.fullmatch(r"\d+ key_up 0x39", lines[4])
        and lines[5] == "end"
        and (delivered.get("key_down") or 0) > 0
        and ((delivered.get("key_up") or 0) > 0 or delivered.get("forced_release"))
    )


def judge_exit_transition(
    turns: list[dict[str, Any]], goal: dict[str, Any], *, forced_stop: bool
) -> dict[str, Any]:
    """Verify a physical activation, any exit confirmation, and sustained exterior play.

    Fresh-start and checkpoint ancestry are established separately by the session.
    """
    spec = goal["private"]["exit_transition"]
    start, dest, door = (_hex(spec[k]) for k in ("start_cell", "exit_cell", "door_ref"))
    need = max(2, int(spec.get("outside_samples", 10)))
    menus = set(spec.get("confirmation_menus", []))
    notices = set(spec.get("exterior_notice_menus", []))
    ordered = sorted(turns, key=lambda t: int(t.get("turn", -1)))
    humans = [t.get("turn") for t in ordered if t.get("actor") == "human"]
    external = [
        t.get("turn")
        for t in ordered
        if (t.get("decision") or {}).get("source") == "external"
        or (t.get("action") or {}).get("type") == "raw"
        or (t.get("action") or {}).get("key") in ("console", "quickload", "load", "f9")
    ]
    interrupted = []
    for t in ordered:
        obs = t.get("after") or {}
        if at_load_menu(obs) or at_load_menu(t.get("before") or {}):
            interrupted.append(t.get("turn"))
        elif str(obs.get("stop_reason", "")).startswith(("dead", "death", "interrupted")) or (
            obs.get("mode") == 1
            and _sample_valid(obs)
            and isinstance(obs.get("hp"), (int, float))
            and obs["hp"] <= 0
        ):
            interrupted.append(t.get("turn"))
    checks: dict[str, Any] = {
        "exit_turn": None,
        "outside_valid_samples": 0,
        "required_outside_samples": need,
        "door_activations": [],
        "human_turns": humans,
        "external_turns": external,
        "interrupted_turns": interrupted,
        "forced_stop": forced_stop,
    }
    reasons: list[str] = []
    if humans:
        reasons.append(f"human input on turns {humans[:10]}")
    if external:
        reasons.append(f"external or forbidden input on turns {external[:10]}")
    if interrupted:
        reasons.append(f"death or interruption on turns {interrupted[:10]}")
    if forced_stop:
        reasons.append("forced stop")

    # menu_select is a model decision spanning physical skill click records. The
    # wrapper has no shim sequence, so only its linked substeps can supply evidence.
    menu_steps: set[int] = set()
    wrappers: set[int] = set()
    for t in ordered:
        action = t.get("action") or {}
        span = (t.get("result") or {}).get("skill_turns") or []
        if (
            t.get("actor") == "model"
            and (t.get("decision") or {}).get("source") in OWN
            and action.get("type") == "menu_select"
            and t.get("seq") is None
            and len(span) == 2
            and isinstance(span[0], int)
            and isinstance(span[1], int)
            and span[0] <= span[1] < t["turn"]
            and (t.get("before") or {}).get("top_menu") in menus | notices
        ):
            menu_steps.update(range(span[0], span[1] + 1))
            wrappers.add(t["turn"])

    candidate: int | None = None
    count = 0
    last_seq: int | None = None
    last_frame: int | None = None
    pending_steps = 0
    crossed = False
    for t in ordered:
        if t.get("turn") in wrappers:
            continue
        action = t.get("action") or {}
        before = t.get("before") or {}
        after = t.get("after") or {}
        decision = t.get("decision") or {}
        is_activate = (
            t.get("actor") == "model"
            and decision.get("source") in OWN
            and t.get("phase") == "play"
            and action.get("type") == "activate"
        )
        if is_activate:
            target = before.get("target") or {}
            ref = _hex(target.get("ref")) if isinstance(target, dict) else None
            if ref == door:
                checks["door_activations"].append(t.get("turn"))
                if (
                    _physical_activate(t)
                    and _sample_valid(before)
                    and before.get("mode") == 1
                    and isinstance(before.get("cflags"), int)
                    and before["cflags"] & 1
                    and _hex(before.get("cell_id")) == start
                    and isinstance(before.get("hp"), (int, float))
                    and before["hp"] > 0
                    and isinstance(target, dict)
                    and target.get("form_type") == 24
                ):
                    candidate = int(t["turn"])
                    crossed = False
                    count = pending_steps = 0
                    checks["exit_turn"] = None
                    checks["outside_valid_samples"] = 0
                    last_seq, last_frame = after.get("seq"), after.get("frame")
                else:
                    candidate = None
                    count = 0
                    continue
            elif candidate is not None:
                candidate = None
                count = 0
                continue
        elif candidate is not None:
            is_click = (
                count == 0
                and t.get("turn") in menu_steps
                and t.get("actor") == "skill"
                and t.get("phase") == "menu_select"
                and action.get("kind") == "click"
                and before.get("mode") == 2
                and before.get("top_menu") in (notices if crossed else menus)
                and "mouse_button 0 down" in str(t.get("compiled", ""))
                and (t.get("result") or {}).get("delivered", {}).get("btn_down", 0) > 0
            )
            is_wait = (
                action.get("type") == "wait"
                and (
                    (t.get("actor") == "harness" and t.get("phase") in PAUSES)
                    or (count == 0 and t.get("actor") == "model" and decision.get("source") in OWN)
                )
                and not re.search(
                    r"(?im)\b(?:key_down|mouse_button|mouse_move|mouse_wheel)\b", str(t.get("compiled", ""))
                )
            )
            # start_01_002 clicked "Finished", and the save that was due came before the next cell. It ended
            # the proof, and she went on outside with a tutorial that was over (AI-761).
            is_save = t.get("actor") == "harness" and t.get("phase") == "checkpoint" and (
                action == {"type": "press", "key": "quicksave"})
            if not (
                (is_click or is_wait or is_save)
                and _physical_sample(t)
                and t.get("seq") == last_seq
                and before.get("frame") == last_frame
            ):
                candidate = None
                count = 0
                continue
            last_seq, last_frame = after.get("seq"), after.get("frame")
            pending_steps += 1
        else:
            continue

        cell = _hex(after.get("cell_id"))
        mode = after.get("mode")
        menu = after.get("top_menu")
        flags = after.get("cflags")
        hp = after.get("hp")
        # Once outside, only a known notification can interrupt the confirmation streak.
        # The driver must dismiss it through a delivered menu click. Count again from zero.
        notice = crossed and cell == dest and mode == 2 and menu in notices
        allowed_menu = notice or (not crossed and mode == 2 and (menu == 0 or menu in menus))
        if (
            cell not in (start, dest)
            or not isinstance(flags, int)
            or (cell == start and not flags & 1)
            or (cell == dest and flags & 1)
            or (isinstance(hp, (int, float)) and hp <= 0)
            or str(after.get("stop_reason", "")).startswith(("invalid", "dead", "death", "interrupted"))
            or (mode != 1 and not allowed_menu)
            or (mode == 1 and not _sample_valid(after))
            or (crossed and (cell != dest or (mode != 1 and not notice)))
            or (crossed and before.get("mode") == 2 and mode == 1 and not is_click)
            or pending_steps > 30
        ):
            candidate = None
            count = 0
            continue
        if cell == dest and mode == 1:
            if not _sample_valid(after) or not isinstance(hp, (int, float)) or hp <= 0:
                candidate = None
                count = 0
                continue
            crossed = True
            count += 1
        elif notice:
            count = 0
        if crossed:
            checks["exit_turn"] = candidate
            checks["outside_valid_samples"] = count
        if count >= need:
            break

    if candidate is None:
        checks["exit_turn"] = None
        checks["outside_valid_samples"] = 0
    checks["exterior_notice"] = candidate is not None and crossed and count == 0
    if reasons:
        return {"verdict": "failed", "reasons": reasons, "checks": checks}
    if checks["exit_turn"] is None:
        reasons.append("no verified physical activation from the required interior to the exterior")
    elif count < need:
        reasons.append(f"only {count} valid exterior samples (need {need})")
    return {"verdict": "unverified" if reasons else "passed", "reasons": reasons, "checks": checks}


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
# on the count minus its baseline (the first watch sample of the session, a `before`). A gain_min bound
# checks the increase on the actual turn of the gate, independent of earlier loot or spending.
# any_stages accepts any listed outcome per quest. Gates are latched in
# order: a gate counts only on or after the turn of the gate before it. Every quest and item a gate names
# must be on the goal's private watch list (validate_success checks this). Optional in_game gates
# require a living player back in gameplay after menus and transitions.

_ITEM_BOUNDS = ("min", "max", "delta_min", "delta_max", "gain_min")


def _quest_requirements(gate: dict, gid: str, field: str, watched: set[str]) -> dict[str, list[int]]:
    entries = gate.get(field, {})
    if not isinstance(entries, dict):
        raise ValueError(f"gate {gid}: invalid {field}")
    quests = {}
    for q, stages in entries.items():
        qid = _hex(q)
        if qid is None or not isinstance(stages, list) or not stages:
            raise ValueError(f"gate {gid}: bad quest {q!r}")
        if f"Q{qid}" not in watched:
            raise ValueError(f"gate {gid}: quest {qid} is not on the watch list")
        quests[qid] = [int(s) for s in stages]
    return quests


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
        quests = _quest_requirements(g, gid, "quests", watched)
        alternatives = _quest_requirements(g, gid, "any_stages", watched)
        items: dict[str, dict[str, int]] = {}
        for it, bounds in (g.get("items") or {}).items():
            iid = _hex(it)
            if iid is None or not isinstance(bounds, dict) or not bounds or set(bounds) - set(_ITEM_BOUNDS):
                raise ValueError(f"gate {gid}: bad item {it!r} (bounds {list(_ITEM_BOUNDS)})")
            if f"I{iid}" not in watched:
                raise ValueError(f"gate {gid}: item {iid} is not on the watch list")
            items[iid] = {k: int(v) for k, v in bounds.items()}
        if "brew" in g and g["brew"] is not True:
            raise ValueError(f"gate {gid}: brew must be true")
        if not quests and not alternatives and not items and not g.get("brew"):
            raise ValueError(f"gate {gid} has no condition")
        normalized = {"id": gid, "quests": quests, "items": items}
        if g.get("brew"):
            normalized["brew"] = True
        if alternatives:
            normalized["any_stages"] = alternatives
        if "in_game" in g:
            if type(g["in_game"]) is not bool:
                raise ValueError(f"gate {gid}: in_game must be a boolean")
            normalized["in_game"] = g["in_game"]
        out.append(normalized)
    return out


def _alchemy_counts(obs: dict) -> dict[tuple[int, int], int] | None:
    sample = obs.get("possessions") or {}
    if sample.get("items_complete") is not True or not isinstance(sample.get("items"), list):
        return None
    counts = {}
    for item in sample["items"]:
        ft = item.get("ft")
        if ft not in (25, 40):  # INGR, ALCH
            continue
        fid = _hex(item.get("id"))
        n = item.get("count")
        if not fid or len(fid) != 8 or type(n) is not int or n < 0:
            return None
        key = ft, int(fid, 16)
        counts[key] = counts.get(key, 0) + n
    return counts


def _brew_product(before: dict, after: dict) -> tuple[int, int] | None:
    """Verify one multi-ingredient craft. Effect and potency need separate evidence."""
    if (before.get("menu_class") or before.get("top_menu")) != 1040:
        return None
    old, new = _alchemy_counts(before), _alchemy_counts(after)
    if old is None or new is None:
        return None
    used = [key for key, n in old.items() if key[0] == 25 and n > new.get(key, 0)]
    products = [
        key for key, n in new.items()
        if key[0] == 40 and key[1] >= 0xFF000000 and n > old.get(key, 0)
    ]
    if len(used) < 2 or len(products) != 1:
        return None
    key = products[0]
    return key[1], old.get(key, 0)


def _gate_holds(
    gate: dict[str, Any], after: dict[str, Any], base: dict[str, int], before: dict | None = None,
    brewed: dict[int, int] | None = None,
) -> bool:
    if gate.get("brew"):
        counts = _alchemy_counts(after)
        if not brewed or not counts or not any(counts.get((40, fid), 0) > n for fid, n in brewed.items()):
            return False
    if gate.get("in_game") and (
        after.get("mode") != 1 or after.get("fade_lock") or (after.get("hp") or 0) <= 0
    ):
        return False
    for qid, stages in gate["quests"].items():
        q = _watch(after, f"q{qid}")
        done = set(q.get("done") or []) if isinstance(q, dict) else set()
        if not all(s in done for s in stages):
            return False
    for qid, stages in gate.get("any_stages", {}).items():
        q = _watch(after, f"q{qid}")
        if not isinstance(q, dict) or not set(stages).intersection(q.get("done") or []):
            return False
    for iid, b in gate["items"].items():
        n = _watch(after, f"i{iid}")
        if not isinstance(n, int) or n < 0:
            return False
        if "min" in b and n < b["min"]:
            return False
        if "max" in b and n > b["max"]:
            return False
        if "gain_min" in b:
            old = _watch(before, f"i{iid}")
            if type(old) is not int or old < 0 or n - old < b["gain_min"]:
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
    keys = {f"q{q}" for g in gates for field in ("quests", "any_stages") for q in g.get(field, {})}
    keys.update(f"i{i}" for g in gates for i in g["items"])
    base: dict[str, int] = {}
    for t in turns:  # the baseline: each item's first valid count, from the earliest sample
        for obs in (t.get("before"), t.get("after")):
            for iid in {i for g in gates for i in g["items"]}:
                n = _watch(obs if isinstance(obs, dict) else None, f"i{iid}")
                if iid not in base and isinstance(n, int) and n >= 0:
                    base[iid] = n
    gate_turns: dict[str, int | None] = {g["id"]: None for g in gates}
    check_brew = any(g.get("brew") for g in gates)
    brewed: dict[int, int] = {}
    faults = 0
    k = 0  # the next gate to reach
    for t in turns:
        after = t.get("after")
        if not isinstance(after, dict):
            continue
        if any(_watch(after, key) == "fault" for key in keys):
            faults += 1
            continue
        if check_brew and (product := _brew_product(t.get("before") or {}, after)):
            brewed.setdefault(*product)
        while k < len(gates) and _gate_holds(gates[k], after, base, t.get("before"), brewed):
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
    if check_brew:
        checks["brewed_forms"] = [f"{fid:08X}" for fid in brewed]
    reasons: list[str] = []
    if goal.get("requires_new_game_node") and turns:
        # A previous leg may have earned intermediate stages. Only the last gate
        # must still be outstanding when the driver receives control.
        initial = turns[0].get("before") or {}
        if _gate_holds(gates[-1], initial, base):
            reasons.append("goal already complete at checkpoint")
    if humans:
        reasons.append(f"human act on turns {humans[:10]}")
    if forced_stop:
        reasons.append("forced stop")
    if checks["complete_turn"] is None:
        reasons.append(f"goal not completed (highest gate {checks['gate']})")
    if faults:
        reasons.append(f"{faults} watch faults")
    return {"verdict": "failed" if reasons else "passed", "reasons": reasons, "checks": checks}


def judge_level(
    turns: list[dict], goal: dict, *, forced_stop: bool, initial_level: int | None = None,
    nodes: list[dict] | None = None,
) -> dict:
    """A level is earned at a new, completed checkpoint. Menu selections alone prove nothing."""
    target = goal["success"]["reach_level"]
    if type(target) is not int or target < 2 or set(goal["success"]) != {"reach_level"}:
        raise ValueError("reach_level must be a standalone integer goal of at least 2")
    saves = {
        t["turn"] for t in turns
        if t.get("actor") == "harness" and t.get("phase") == "checkpoint"
        and t.get("action") == {"type": "press", "key": "quicksave"}
    }
    levels = [
        {"node": n["node_id"], "turn": n["turn"], "level": n["advancement"]["level"]}
        for n in nodes or []
        if n.get("node_id") and not n.get("error") and n.get("turn") in saves
        and type((n.get("advancement") or {}).get("level")) is int
    ]
    complete = next((s["turn"] for s in levels if s["level"] >= target), None)
    humans = [t["turn"] for t in turns if t.get("actor") == "human"]
    reasons = []
    if type(initial_level) is not int or not 1 <= initial_level < target:
        reasons.append("starting level unknown or goal already reached")
        complete = None
    if humans:
        reasons.append("human actions present")
    if forced_stop:
        reasons.append("forced stop")
    if complete is None:
        reasons.append("target level unconfirmed in a new save")
    return {
        "verdict": "failed" if reasons else "passed", "reasons": reasons,
        "checks": dict(
            initial_level=initial_level, target_level=target, complete_turn=complete,
            saved_levels=levels, human_turns=humans, forced_stop=forced_stop,
        ),
    }


def judge_ready(
    turns: list[dict], goal: dict, *, forced_stop: bool, initial_level: int | None = None,
    nodes: list[dict] | None = None,
) -> dict:
    """AI-364: ready for Kvatch, as measured at a completed checkpoint. The save is the character's proof."""
    if {**goal["success"], "endless": True} != {"ready": True, "endless": True}:
        raise ValueError("ready must be a standalone goal")
    saves = {
        t["turn"] for t in turns
        if t.get("actor") == "harness" and t.get("phase") == "checkpoint"
        and t.get("action") == {"type": "press", "key": "quicksave"}
    }
    scores = [
        {"node": n["node_id"], "turn": n["turn"], "score": n["readiness"]["score"],
         "ready": n["readiness"]["ready"] is True, "level": (n.get("advancement") or {}).get("level")}
        for n in nodes or []
        if n.get("node_id") and not n.get("error") and n.get("turn") in saves and n.get("readiness")
    ]
    # In a life of her own the measures only advise. shara_after_021 was ready, and over in five decisions.
    endless = goal["success"].get("endless") is True
    complete = None if endless else next((s["turn"] for s in scores if s["ready"]), None)
    humans = [t["turn"] for t in turns if t.get("actor") == "human"]
    reasons = []
    if humans:
        reasons.append("human actions present")
    if forced_stop:
        reasons.append("forced stop")
    if complete is None:
        reasons.append("this goal has no end" if endless else "not ready at any new save")
    return {
        "verdict": "unverified" if endless else "failed" if reasons else "passed", "reasons": reasons,
        "checks": dict(initial_level=initial_level, complete_turn=complete, saved_scores=scores,
                       human_turns=humans, forced_stop=forced_stop),
    }


def judge_for(goal_id: str, goal: dict[str, Any]) -> Any:
    """The goal's judge: a bespoke one (JUDGES) first, else the data-driven one when the goal has a
    `success` block, else None."""
    fn = JUDGES.get(goal_id)
    if fn is not None:
        return fn
    if isinstance((goal.get("private") or {}).get("exit_transition"), dict):
        return judge_exit_transition
    if isinstance(goal.get("success"), dict):
        if "reach_level" in goal["success"]:
            return judge_level
        if "ready" in goal["success"]:
            return judge_ready
        return judge_success
    return None
