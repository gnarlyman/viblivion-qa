"""Replay Kvatch attack decisions against recorded observations, without launching the game.

Pass session folders, e.g. python -m tools.kvatch_replay path/to/sig_c33 --out entries.json
An entry is a requested attack, including retries. This measures when a policy could
intervene, not whether a different decision would have saved the character.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from vibqa.play import care, duel, engagement, journal, navguide
from vibqa.play import protocol as P


def entry(turn: dict, floor: float) -> dict:
    """Use the raw pre-skill observation. events.jsonl reports HP *after* the attack."""
    obs = turn["before"]
    hp = obs.get("hp")
    maximum = (obs.get("possessions") or {}).get("max_hp")
    pending = bool((turn.get("model_obs") or {}).get("pursuit"))
    # No game assets required. A missing pathgrid makes the around-corner test conservative.
    threats = engagement.committed(SimpleNamespace(), obs)
    visible = {P.fmt_id(P.parse_hex_id(a.get("ref"))): a for a in obs.get("nearby") or ()}
    if not maximum or hp is None or hp <= 0 or maximum <= 0:
        decision = "unknown"
    elif hp >= maximum * floor:
        decision = "above_floor"
    elif threats:
        decision = "engaged"
    elif pending or care.risk(obs) or not obs.get("nearby_ok") or obs.get("fade_lock") or not obs.get("pos"):
        decision = "unsafe"
    else:
        decision = "recover"
    return {
        "turn": turn["turn"], "model_turn": turn.get("model_turn"),
        "ref": P.fmt_id(P.parse_hex_id(turn["action"]["ref"])),
        "hp": hp, "max_hp": maximum, "hp_after": turn["after"].get("hp"),
        "outcome": turn["result"]["stop_reason"], "decision": decision, "pursuit": pending,
        "committed": [
            {"ref": ref, "distance": round(math.dist(obs["pos"], visible[ref]["pos"])),
             "los": visible[ref].get("los"), "strategy": visible[ref].get("strat")}
            for ref in threats
        ],
    }


def fallback(session: SimpleNamespace, obs: dict, row: dict) -> dict:
    """Ask the existing kite planner for distance from *all* live foes, including the target.

    A route ending at the entry is not proof that the door is safe to cross. Any actual
    crossing still needs the game's navigation and pursuit checks.
    """
    pos = obs["pos"]
    foes = [a for a in obs["nearby"] if a.get("ft") in (35, 36) and a.get("hostile") == 1
            and a.get("dead") == 0 and a.get("pos") and P.parse_hex_id(a.get("ref")) != P.PLAYER_REF]
    points, end = duel._kite_route(session, obs, pos, [a["pos"] for a in foes])
    vetoes = []
    if row["pursuit"]:
        vetoes.append("pursuit")
    if any(math.dist(pos, a["pos"]) < duel.CORNERED_D for a in foes):
        vetoes.append("melee")
    if any(a.get("los") == 1 and (gap := math.dist(pos, a["pos"])) < duel.CORNERED_RANGED_D
           and (a.get("strat") in (2, 4) or (gap > 250 and (a.get("mp") or 0) >= 20)) for a in foes):
        vetoes.append("ranged")
    if any(P.fmt_id(P.parse_hex_id(a.get("ref"))) == row["ref"]
           and 0 < (a.get("hp") or 0) <= duel.FINISH_HP for a in foes):
        vetoes.append("finish")
    if not points:
        vetoes.append("no_route")
    elif any(navguide.crosses_shaft(obs, a, b) for a, b in zip([pos, *points[:-1]], points, strict=True)):
        vetoes.append("shaft")
    return {"end": end, "distance": round(math.dist(pos, points[-1])) if points else 0, "vetoes": vetoes}


def replay(folder: Path, floor: float = 0.60) -> dict:
    rows = []
    pending = {}
    path = folder / "turns.jsonl"
    with journal.open_lines(path) as turns:
        for line in turns:
            # A skill step's phase can be "attack" even though its action is "skill_step".
            if b'"skill_step"' in line[:160] or b'"attack"' not in line:
                continue
            turn = json.loads(line)
            if (turn.get("action") or {}).get("type") == "attack":
                row = entry(turn, floor)
                rows.append(row)
                if row["decision"] == "engaged":
                    first = (turn["result"].get("skill_turns") or [turn["turn"]])[0]
                    pending[first] = row, turn["before"]
    # The parent action is logged *after* its substeps. Stop the trail at its first
    # substep so a future position can never become a retreat route for that attack.
    if pending:
        session = SimpleNamespace()
        with journal.open_lines(path) as turns:
            for line in turns:
                turn = json.loads(line)
                if turn["turn"] in pending:
                    row, obs = pending.pop(turn["turn"])
                    row["fallback"] = fallback(session, obs, row)
                    if not pending:
                        break
                if turn.get("seq") is not None:
                    navguide.note_trail(session, turn.get("after") or {})
        if pending:
            raise ValueError(f"{folder.name}: missing first skill turns {sorted(pending)}")
    return {"session": folder.name, "counts": Counter(r["decision"] for r in rows), "entries": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--floor", type=float, default=0.60)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not 0 < args.floor <= 1:
        parser.error("--floor must be a fraction in (0, 1]")
    if len({p.name for p in args.folders}) != len(args.folders):
        parser.error("duplicate session names")
    sessions = [replay(folder, args.floor) for folder in args.folders]
    counts = Counter()
    for session in sessions:
        counts.update(session["counts"])
    eligible = sum(not r["fallback"]["vetoes"] for s in sessions for r in s["entries"] if "fallback" in r)
    report = {"floor": args.floor, "attacks": counts.total(), "counts": counts,
              "fallback_candidates": eligible, "sessions": sessions}
    print(len(sessions), "sessions,", counts.total(), "attacks,", dict(counts), "fallbacks", eligible)
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
