r"""Verify a one-life Kvatch run from its saved observations, including summoned attackers.

Run with .venv\Scripts\python.exe -m tools.kvatch_audit <session directory> ...
This scores play from the starting save. It preserves the harness verdict and origin flag.
With --trial trial.json, check the full roster and the character instructions as well.
Use --manifests-only with --trial to catch mismatches as soon as all sessions start.
Add --check-prompts once each session has made a model call to verify the actual goal sent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from tools.duel_audit import AttackerAudit
from vibqa.play import retention
from vibqa.play.protocol import bearing_deg, fmt_id, parse_hex_id
from vibqa.play.session import goal_with_archetype


def compact(obs: dict) -> dict:
    """Keep only fields needed by the audit while reordering delayed menu observations."""
    row = {k: obs.get(k) for k in ("seq", "world_frame", "hp", "pos", "cell_id", "watch")}
    fields = ("ref", "base", "ft", "pos", "hp", "hostile", "dead", "los", "act", "mp", "yaw")
    row["nearby"] = [
        {k: actor[k] for k in fields if k in actor}
        for actor in obs.get("nearby") or [] if actor.get("ft") in (35, 36)
    ]
    inv = obs.get("possessions") or {}
    if inv.get("items_complete") and "items" in inv:
        row["possessions"] = {
            "items_complete": True, "items": [a for a in inv["items"] if a.get("ft") == 42],
        }
    return row


def review_action(obs: dict, actor: dict, previous: dict) -> dict | None:
    """Expose borderline attacks by surviving hostiles for manual review, even without sight."""
    if not actor.get("hostile") or not actor.get("pos") or not obs.get("pos"):
        return None
    old, mp, yaw = previous.get("mp"), actor.get("mp"), actor.get("yaw")
    spent = round(old - mp, 1) if isinstance(old, (float, int)) and isinstance(mp, (float, int)) else 0
    arrow = previous.get("act") == 5 and actor.get("act") == 3
    if spent <= 3 and not arrow and actor.get("act") not in (2, 3, 5):
        return None
    angle = None
    if isinstance(yaw, (float, int)):
        angle = round(bearing_deg(actor["pos"], math.degrees(yaw), obs["pos"]), 1)
    return {
        "seq": obs["seq"], "act": actor.get("act"), "los": actor.get("los"),
        "distance": round(math.dist(obs["pos"], actor["pos"])), "angle_deg": angle,
        "mp_spent": spent, "arrow": arrow, "player_hp": obs.get("hp"),
    }


def door_pulls(observations: dict) -> list[dict]:
    """Check the reverse crossing, the pursuer's identity and its death independently of duel results."""
    reports = []
    previous = entry = active = None
    for _, (turn, obs, frame) in sorted(observations.items()):
        cell = obs.get("cell_id")
        actors = {fmt_id(parse_hex_id(a.get("ref"))): a for a in obs["nearby"]}
        live = {ref for ref, a in actors.items() if ref and ref != "00000014"
                and a.get("hostile") == 1 and a.get("dead") == 0}
        if previous and cell != previous["cell"]:
            active = None
            if "crossing" in obs and cell and previous["cell"]:
                returned = bool(entry and entry["cell"] == cell)
                active = {
                    "turn": turn, "frame": frame, "door": obs["crossing"], "from": previous["cell"],
                    "to": cell, "returned_to_quiet_side": returned and not entry["live"],
                    "pursuers": sorted(previous["live"]), "hp_before": previous["hp"],
                    "hostiles_after": {}, "deaths": {}, "solo_kill": False,
                    "crossed_at": obs.get("world_frame"),
                }
                reports.append(active)
            entry = previous
        if active:
            for ref in sorted(live):
                active["hostiles_after"].setdefault(ref, turn)
                if isinstance(active["crossed_at"], int) and isinstance(obs.get("world_frame"), int):
                    active.setdefault("first_arrival_frames", obs["world_frame"] - active["crossed_at"])
            for ref in active["pursuers"]:
                if ref in actors and actors[ref].get("dead") == 1:
                    active["deaths"].setdefault(ref, turn)
            if active["pursuers"] and len(active["deaths"]) == len(active["pursuers"]):
                active["hp_after"] = obs.get("hp")
                active["solo_kill"] = bool(
                    active["returned_to_quiet_side"] and len(active["pursuers"]) == 1
                    and list(active["hostiles_after"]) == active["pursuers"]
                    and (active["hp_after"] or 0) > 0
                )
                active = None
        previous = {"cell": cell, "hp": obs.get("hp"), "live": live}
    return reports


def evaluate(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_bytes())
    result = json.loads((folder / "result.json").read_bytes())
    opts = manifest["options"]
    checks = result.get("judge_checks") or {}
    actors = Counter()
    attempts = set()
    blocked = []
    duplicate = []
    observations = {}
    digest = hashlib.sha256()
    low = (float("inf"), None)
    with (folder / "turns.jsonl").open("rb") as stream:
        for line in stream:
            digest.update(line)
            t = json.loads(line)
            i, action = t["turn"], t["action"]
            actors[t["actor"]] += 1
            attempts.add(t["attempt"])
            disallowed = {"raw", "console", "load", "save", "restore", "checkpoint", "recover"}
            if (
                t.get("injected") or (t.get("decision") or {}).get("source") in ("mock", "external")
                or action.get("kind") in disallowed or action.get("type") in disallowed
            ):
                blocked.append(i)
            for obs in (t.get("before"), t.get("after")):
                if obs and isinstance(obs.get("hp"), (float, int)):
                    low = min(low, (obs["hp"], i))
            if not observations and t.get("before"):
                observations[t["before"]["seq"]] = (i, compact(t["before"]), None)
            if t.get("compiled"):
                seq = t["after"]["seq"]
                if seq in observations:
                    duplicate.append(seq)
                sample = compact(t["after"])
                if action.get("kind") in ("pull_door", "escape_door"):
                    sample["crossing"] = ((t.get("before") or {}).get("target") or {}).get("ref")
                observations[seq] = (i, sample, t.get("frame"))

    audit = AttackerAudit()
    attackers = {}
    review = {}
    milestones = {}
    last = {}
    missing_hp = []
    for seq, (turn, obs, frame) in sorted(observations.items()):
        last = obs
        if not isinstance(obs["hp"], (float, int)):
            missing_hp.append(seq)
        previous = audit.previous
        audit.observe(obs, turn)
        for ref in audit.required - attackers.keys():
            entry = audit.actors[ref]
            attackers[ref] = {
                "base": entry.get("base"), "attack_seq": seq, "evidence": entry["attack"], "death_seq": None,
            }
        for actor in obs["nearby"]:
            ref = fmt_id(parse_hex_id(actor.get("ref")))
            if actor.get("dead") == 1:
                review.pop(ref, None)
                if ref in attackers and attackers[ref]["death_seq"] is None:
                    attackers[ref].update(death_seq=seq, death_turn=turn)
            elif ref and ref not in attackers:
                action = review_action(obs, actor, previous.get(ref, {}))
                if action:
                    item = review.setdefault(ref, {"nearest": action, "releases": []})
                    if action["distance"] < item["nearest"]["distance"]:
                        item["nearest"] = action
                    if action["arrow"] or action["mp_spent"] > 3:
                        item["releases"].append(action)
        for event in audit.events.keys() - milestones.keys():
            milestones[event] = dict(
                audit.events[event], seq=seq, frame=retention.resolve_frame(folder, frame),
                cell=obs["cell_id"],
            )
            if event == "sigil_acquired":
                milestones[event]["stones"] = [
                    [item["id"], item["count"]] for item in obs["possessions"]["items"]
                ]
    stone = milestones.get("sigil_acquired", {}).get("seq", -1)
    closed = milestones.get("gate_closed", {}).get("seq", -1)
    failed_refs = sorted(
        ref for ref, a in attackers.items()
        if a["death_seq"] is None or not a["attack_seq"] < a["death_seq"] < stone
    )
    outcome = (result.get("outcome") or {}).get("label")
    criteria = {
        "origin": manifest["goal"] == "kvatch_sigil" and checks.get("origin_verified") is True
        and (result.get("first_obs_check") or {}).get("ok") is True,
        "single_attempt": attempts == {0} and not opts["checkpoints"] and not opts["recovery"],
        "autonomous": not opts["allow_console"] and not opts["lab"] and not blocked
        and "model" in actors and actors.keys() <= {"model", "skill", "harness"}
        and checks.get("human_turns") == [],
        "complete_log": sum(actors.values()) == result.get("records") and not duplicate
        and bool(observations) and sorted(observations) == list(range(max(observations) + 1)),
        "alive": low[1] is not None and low[0] > 0 and not missing_hp,
        "gate": 0 < stone <= closed and checks.get("gate_turns", {}).get("gate_closed")
        == milestones.get("gate_closed", {}).get("turn") and checks.get("watch_faults") == 0,
        "all_attackers_dead": bool(attackers) and not failed_refs and all(
            x["must_die"]["confirmed_dead"] == len(attackers) for x in [*milestones.values(), audit.summary()]
        ),
        "completed": result["stop_reason"] == "complete" and outcome == "goal_met"
        and checks.get("forced_stop") is False,
    }
    crossings = door_pulls(observations)
    for crossing in crossings:
        crossing["frame"] = retention.resolve_frame(folder, crossing["frame"])
    return {
        "passed_from_save": all(criteria.values()), "criteria": criteria,
        "door_pulls": crossings,
        **{k: manifest[k] for k in (
            "session_id", "goal", "from_node", "origin_assisted", "seed_save_sha256", "driver",
            "model", "decision_mode", "reasoning_effort", "senses", "prompt_sha256",
        )},
        "build": manifest["build"]["id"], "git_sha": manifest["build"]["git_sha"],
        "shim_sha256": manifest["shim"]["shim_dll_sha256"],
        "settings": {k: opts[k] for k in ("archetype", "allow_console", "lab", "checkpoints", "recovery")},
        "turns_sha256": digest.hexdigest(), "actors": actors, "attempts": sorted(attempts),
        "special_actions": blocked, "observations": len(observations), "duplicate_sequences": duplicate,
        "missing_hp": missing_hp, "hp_min": low[0] if low[1] is not None else None, "hp_min_turn": low[1],
        "hp_final": last.get("hp"), "final_cell": last.get("cell_id"), "milestones": milestones,
        "summary": audit.summary(), "unconfirmed_before_stone": failed_refs, "attackers": attackers,
        "other_hostile_actions": {ref: v for ref, v in review.items() if ref not in attackers},
        "outcome": outcome, "result": {k: result.get(k) for k in (
            "stop_reason", "verdict", "verdict_reasons", "model_turns", "wall_s", "records", "judge_checks",
        )},
    }


def _trial_goal(path: Path, archetype: str) -> str:
    goal = json.loads((path.parent / "src/vibqa/play/goals/kvatch_sigil.json").read_bytes())
    return goal_with_archetype(goal["goal_text"], archetype)


def prompt_check(folder: Path, text: str) -> dict:
    """Check the leading goal line on every recorded call, including retries."""
    calls = 0
    failures = []
    with (folder / "driver_io.jsonl").open("rb") as handle:
        for calls, line in enumerate(handle, 1):
            prompt = json.loads(line).get("prompt") or ""
            if not (prompt + "\n").startswith(f"Goal: {text}\n"):
                failures.append(calls)
    return {"driver_prompts": calls > 0 and not failures, "calls": calls, "mismatch_lines": failures}


def trial_checks(path: Path, manifests: list[dict], *, folders: list[Path] | None = None) -> list[dict]:
    """The base goal hash does not cover the character preference appended at launch."""
    trial = json.loads(path.read_bytes())
    expected = " ".join(trial["archetype"].split())
    text = _trial_goal(path, expected)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    roster = Counter(trial["sessions"])
    complete = (bool(roster) and all(n == 1 for n in roster.values())
                and roster == Counter(m["session_id"] for m in manifests))
    checks = [{
        "session_id": m["session_id"],
        "roster": complete,
        "archetype": bool(expected) and m["options"].get("archetype") == expected,
        "goal_text": m.get("goal") == "kvatch_sigil" and m.get("goal_text") == text,
        "expected_goal_text_sha256": digest,
        "actual_goal_text_sha256": hashlib.sha256(m.get("goal_text", "").encode("utf-8")).hexdigest(),
    } for m in manifests]
    if folders is not None:
        for check, folder in zip(checks, folders, strict=True):
            check.update(prompt_check(folder, text))
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--trial", type=Path, help="Check roster and effective archetype against trial.json")
    parser.add_argument("--manifests-only", action="store_true", help="Check the trial before play ends")
    parser.add_argument("--check-prompts", action="store_true", help="Verify goal lines in driver_io.jsonl")
    args = parser.parse_args()
    if args.manifests_only and not args.trial:
        parser.error("--manifests-only requires --trial")
    if args.check_prompts and not args.trial:
        parser.error("--check-prompts requires --trial")
    trials = []
    if args.trial:
        trials = trial_checks(args.trial, [
            json.loads((p / "manifest.json").read_bytes()) for p in args.folders
        ], folders=args.folders if args.check_prompts else None)
        for check in trials:
            failed = [k for k, v in check.items() if v is False]
            print(check["session_id"], "trial mismatch" if failed else "trial matched", failed)
    reports = []
    for i, folder in enumerate(args.folders):
        if args.manifests_only:
            reports.append(trials[i])
            continue
        report = evaluate(folder)
        if trials:
            report["trial_checks"] = trials[i]
        print(folder.name, "PASS" if report["passed_from_save"] else "FAIL",
              [k for k, ok in report["criteria"].items() if not ok], report["summary"]["must_die"],
              "min HP", report["hp_min"], flush=True)
        reports.append(report)
    if args.out:
        args.out.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf8")
    mismatch = any(v is False for check in trials for v in check.values())
    return int(mismatch or (not args.manifests_only and not all(r["passed_from_save"] for r in reports)))


if __name__ == "__main__":
    raise SystemExit(main())
