"""Audit duel lab wins and campaign attack claims using raw actor death flags.

Example: python tools/duel_audit.py duel_q45any_scamp_ duel_q45rec_scamp_ --out audit.json
Campaign: python tools/duel_audit.py --session sig_p26 sig_p27 --out audit.json
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, deque
from pathlib import Path
from statistics import mean

from vibqa.config import load_config
from vibqa.play import journal, retention
from vibqa.play.protocol import bearing_deg, fmt_id, parse_hex_id
from vibqa.play.session import sessions_root
from vibqa.play.store import SESSION_ID_RE


def actors(obs: dict | None) -> dict[str, dict]:
    return {e["ref"]: e for e in (obs or {}).get("nearby") or [] if e.get("ref")}


def audit(folder: Path, *, expected: int) -> dict:
    """Require the exact spawned references to transition to dead. Never infer death from absence."""
    row = {"id": folder.name, "status": "pending"}
    if not (folder / "result.json").is_file():
        return row
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    stop = result["stop_reason"]
    declared = False
    spawned: dict[str, dict] = {}
    attacks = []
    nspawn = 0
    with journal.open_lines(folder / "turns.jsonl") as turns:
        for line in turns:
            turn = json.loads(line)
            action = turn["action"]
            before, after = actors(turn.get("before")), actors(turn.get("after"))
            if action["type"] == "console" and (
                match := re.fullmatch(r"player\.placeatme ([\da-fA-F]{6,8}) 1", action["command"], re.I)
            ):
                nspawn += 1
                new = [
                    ref
                    for ref in after.keys() - before.keys()
                    if int(after[ref].get("base") or "0", 16) == int(match[1], 16)
                    and after[ref].get("dead") == 0
                ]
                if len(new) == 1:
                    spawned[new[0]] = {"spawn": turn["turn"]}
            if action["type"] == "done":
                declared = True
            if action["type"] == "attack":
                r = turn["result"].get("go_to") or {}
                hp = (r.get("exchange") or {}).get("player_hp")
                attacks.append(
                    {
                        "outcome": r.get("outcome", turn["result"].get("stop_reason")),
                        "net_loss": round(hp[0] - hp[1], 2) if hp else None,
                        "turn": turn["turn"],
                    }
                )
            for group in (before, after):
                for ref, record in spawned.items():
                    if ref in group and "death" not in record:
                        record["hp"] = group[ref].get("hp")
                        if group[ref].get("dead") == 1:
                            record.update(
                                death=turn["turn"], frame=retention.resolve_frame(folder, turn.get("frame"))
                            )
    killed = sum("death" in entry for entry in spawned.values())
    invalid = nspawn != expected or len(spawned) != expected or stop == "error"
    status = "invalid" if invalid else "cleared" if killed == expected and stop == "done" else "incomplete"
    row.update(status=status, stop=stop, declared=declared, actors=spawned, kills=killed, attacks=attacks)
    if stop == "error":
        row["detail"] = result.get("detail")
    return row


def summary(rows: list[dict]) -> dict:
    completed = [r for r in rows if r["status"] != "pending"]
    first = [r["attacks"][0] for r in completed if r["status"] != "invalid" and r["attacks"]]
    losses = [a["net_loss"] for a in first if a["net_loss"] is not None]
    return {
        "sessions": len(rows),
        "status": dict(Counter(r["status"] for r in rows)),
        "declared": sum(r["declared"] for r in completed),
        "unconfirmed": [r["id"] for r in completed if r["declared"] and r["status"] != "cleared"],
        "first_attack": dict(Counter(a["outcome"] for a in first)),
        "first_net_hp_loss": round(mean(losses), 2) if losses else None,
        "net_hp_samples": len(losses),
    }


def raw_actor_flags(obs: dict | None) -> dict[str, dict]:
    flags = {}
    for row in (obs or {}).get("nearby") or []:
        if row.get("ft") not in (35, 36) or row.get("dead") not in (0, 1):
            continue
        if ref := fmt_id(parse_hex_id(row.get("ref"))):
            if ref != "00000014":
                flags[ref] = {"dead": row["dead"], "hp": row.get("hp")}
    return flags


def attack_claim(
    ref: str | None, role: str, evidence: dict, *, exit_turn: int, unknown_target: bool = False
) -> dict:
    actor = evidence.get(ref, {})
    last = actor.get("last")
    if unknown_target or not ref:
        status = "unverified_target"
    elif not last:
        status = "unverified_missing"
    elif last["dead"] == 0:
        status = (
            "contradicted_alive"
            if last["turn"] == exit_turn and last["sample"] == "after"
            else "unverified_missing"
        )
    elif actor["first"]["dead"] == 1:
        first = actor["first"]
        status = (
            "unverified_already_dead"
            if first["turn"] == exit_turn and first["sample"] == "before"
            else "unverified_no_live_sample"
        )
    else:
        status = "confirmed"
    return {"role": role, "ref": ref, "status": status, **actor}


def audit_attack(turn: dict, steps: list[tuple[int, dict, dict]]) -> dict:
    action = turn["action"]
    result = turn.get("result") or {}
    duel = result.get("go_to") or {}
    outcome = duel.get("outcome") or result.get("stop_reason") or "unknown"
    requested = fmt_id(parse_hex_id(action.get("ref")))
    escape = duel.get("escape") or {}
    follower = escape.get("outcome") == "pulled"
    target = fmt_id(parse_hex_id(
        escape.get("first") if follower else duel.get("target_ref") or duel.get("first")
    ))
    unknown_target = (follower or bool(duel.get("pull"))) and target is None
    primary = target or requested
    number = turn["turn"]
    samples = [(number, "before", raw_actor_flags(turn.get("before")))]
    if bounds := result.get("skill_turns"):
        for step, before, after in sorted(steps):
            if bounds[0] <= step <= bounds[1]:
                samples.extend(((step, "before", before), (step, "after", after)))
    samples.append((number, "after", raw_actor_flags(turn.get("after"))))
    evidence: dict[str, dict] = {}
    for observed_turn, sample, flags in samples:
        for ref, flag in flags.items():
            observation = {"turn": observed_turn, "sample": sample, **flag}
            actor = evidence.setdefault(ref, {"first": observation})
            actor["last"] = observation
            if flag["dead"] == 1 and actor["first"]["dead"] == 0:
                actor.setdefault("first_death", observation)
    claims = []
    if outcome == "killed":
        claims.append(
            attack_claim(primary, "primary", evidence, exit_turn=number, unknown_target=unknown_target)
        )
    incidental = dict.fromkeys(fmt_id(parse_hex_id(ref)) for ref in duel.get("also_killed") or [])
    claims.extend(attack_claim(ref, "also_killed", evidence, exit_turn=number) for ref in incidental)
    observed_deaths = {
        ref: actor for ref, actor in evidence.items() if "first_death" in actor and actor["last"]["dead"] == 1
    }
    remaining = duel.get("hostiles_left") or []
    return {
        "turn": number,
        "model_turn": turn.get("model_turn"),
        "requested_ref": requested,
        "effective_ref": None if unknown_target else primary,
        "start_cell": (turn.get("before") or {}).get("cell_id"),
        "end_cell": (turn.get("after") or {}).get("cell_id"),
        "pull": duel.get("pull"),
        "style": duel.get("style") or action.get("style"),
        "outcome": outcome,
        "bad_exit": outcome != "killed",
        "partial_kill": bool(observed_deaths)
        and (outcome != "killed" or bool(remaining) or any(c["status"] != "confirmed" for c in claims)),
        "player_hp": (duel.get("exchange") or {}).get("player_hp"),
        "claims": claims,
        "raw_deaths": observed_deaths,
        "remaining_hostiles": remaining,
    }


def observe_followers(door: dict, step: dict, followers: dict) -> None:
    """Match hostiles on both sides of the crossing, including late arrivals during combat."""
    before, after = door.get("before") or {}, door.get("after") or {}
    destination = after.get("cell_id")
    obs = step.get("after") or {}
    if not destination or not before.get("cell_id") or before["cell_id"] == destination:
        return
    if obs.get("cell_id") != destination:
        return
    origins = actors(before)
    for ref, actor in actors(obs).items():
        origin = origins.get(ref)
        if not origin or any(a.get("dead") != 0 or a.get("hostile") != 1 for a in (origin, actor)):
            continue
        key = fmt_id(parse_hex_id(ref))
        if key and key not in followers:
            followers[key] = {
                "turn": step["turn"], "from": origin.get("pos"), "to": actor.get("pos"),
                "distance": round(math.dist(obs["pos"][:3], actor["pos"][:3]), 1)
                if obs.get("pos") and actor.get("pos") else None,
            }


def escape_event(turn: dict, door: dict | None, followers: dict) -> dict | None:
    """One escape attempt can join two duels. Either or both may end outnumbered."""
    result = turn.get("result") or {}
    duel = result.get("go_to") or {}
    escape = duel.get("escape") or {}
    exits = sum(d.get("outcome") == "outnumbered" for d in (duel.get("before") or {}, duel))
    if not exits and not escape:
        return None
    bounds = result.get("skill_turns")
    if door and not (bounds and bounds[0] <= door["turn"] <= bounds[1]):
        door = None
    before, after = (door or {}).get("before") or {}, (door or {}).get("after") or {}
    start, end = before.get("cell_id"), after.get("cell_id")
    pulled = escape.get("outcome") == "pulled"
    # The exchange ends before care._after_kill can rest or heal the player.
    hp = (duel.get("exchange") or {}).get("player_hp") if pulled else None
    return {
        "attack_turn": turn["turn"],
        "outnumbered_exits": exits,
        "outcome": escape.get("outcome"),
        "door": escape.get("escape"),
        "observed_door": fmt_id(parse_hex_id((before.get("target") or {}).get("ref"))),
        "next_door": duel.get("door") if pulled else None,
        "from_cell": start, "to_cell": end,
        "observed_followers": followers if door else {},
        "door_turn": (door or {}).get("turn"),
        "crossed": start != end if start is not None and end is not None else None,
        "hp_at_door": before.get("hp"),
        "hp_after_door": after.get("hp"),
        "follower": escape.get("first"),
        "follower_exit": duel.get("outcome") if pulled else None,
        "hp_after_follower": hp[-1] if hp else None,
        "hp_after_action": (turn.get("after") or {}).get("hp"),
    }


def combat_step(turn: dict) -> bool:
    """A decision by the duel controller, excluding menu handling and cleanup on exit."""
    action = turn.get("action") or {}
    kind = action.get("kind") or ""
    return (
        action.get("type") == "skill_step" and kind.startswith("duel_")
        and kind not in {"duel_lower_shield", "duel_promotion", "duel_settle", "duel_cursor"}
        and (turn.get("before") or {}).get("mode") in (1, None)
    )


def below_30(steps: list[tuple[int, str, float, float | None]], outcome: str) -> dict | None:
    """Count a duel once, even if the player heals and drops below 30 again."""
    low = [step for step in steps if 0 < step[2] < 30]
    if not low:
        return None
    first, kind, hp, _ = low[0]
    lethal = next((row[0] for row in steps if row[3] is not None and row[3] <= 0), None)
    return {
        "first_turn": first,
        "first_action": kind,
        "first_hp": hp,
        "started_low": steps[0][0] == first,
        "steps_below_30": len(low),
        "minimum_decision_hp": min(step[2] for step in low),
        "last_combat_hp": steps[-1][3],
        "zero_hp_turn": lethal,
        "controller_exit": outcome if outcome not in ("in_progress", "incomplete") else None,
        "outcome": "dead" if lethal is not None else outcome,
    }


class CliffAudit:
    """Find steep descents in up to ten consecutive duel controller steps."""

    def __init__(self) -> None:
        self.window: deque[tuple[int, list, float]] = deque(maxlen=10)
        self.drops: list[dict] = []
        self.holds: list[int] = []
        self.through = -1

    def observe(self, turn: dict) -> None:
        action = turn.get("action") or {}
        before, after = turn.get("before") or {}, turn.get("after") or {}
        p, q = before.get("pos"), after.get("pos")
        kind = action.get("kind") or ""
        number = turn["turn"]
        if action.get("type") == "skill_step" and kind == "duel_hold_ledge":
            self.holds.append(number)
        # Adjacent outdoor cells share coordinates. Load doors and interiors do not.
        changed = before.get("cell_id") != after.get("cell_id")
        interior = ((before.get("cflags") or 0) | (after.get("cflags") or 0)) & 1
        if (
            action.get("type") != "skill_step" or not kind.startswith("duel_")
            or not p or not q or (changed and interior)
        ):
            self.window.clear()
            self.through = -1
            return
        if self.window and self.window[-1][0] != number - 1:
            self.window.clear()
            self.through = -1
        self.window.append((number, p, math.dist(p[:2], q[:2])))
        walked = 0.0
        for start, origin, step in reversed(self.window):
            walked += step
            drop = origin[2] - q[2]
            xy = math.dist(origin[:2], q[:2])
            if drop <= 150 or xy >= 1.5 * drop:
                continue
            # Keep the largest matching window for each continuous episode.
            if number > self.through + 1 or not self.drops:
                self.drops.append({"first_flag": number})
            self.through = number
            event = self.drops[-1]
            if drop > event.get("drop", 0):
                event.update(
                    start=start, end=number, kind=kind, frame=turn.get("frame"),
                    cell=after.get("cell_id"), z=[origin[2], q[2]], drop=drop,
                    xy=round(xy, 2), xy_travelled=round(walked, 2),
                )


def attack_evidence(actor: dict, prev: dict, pos: list, gap: float, hurt: bool) -> str | None:
    """A hostile marker alone need not mean the actor has attempted to hit us."""
    act = actor.get("act")
    if actor.get("los") == 1 and gap <= 600 and act in (2, 3, 5):
        return "attack_in_sight"
    # A blocked shot is still an attack. In c14 seq 1222 the Scamp faced us
    # within four degrees and spent 9.9 MP on release, despite LOS being zero.
    yaw = actor.get("yaw")
    if isinstance(yaw, (int, float)) and abs(bearing_deg(actor["pos"], math.degrees(yaw), pos)) < 35:
        if prev.get("act") == 5 and act == 3:
            return "aimed_arrow"
        mp, old = actor.get("mp"), prev.get("mp")
        if (
            (act in (2, 3) or prev.get("act") == 2)
            and isinstance(mp, (int, float)) and isinstance(old, (int, float)) and old - mp > 3
        ):
            return "aimed_cast"
    # The shim cannot identify the source of damage. Use the controller's initial melee reach.
    if hurt and gap <= 175:
        return "inferred_hit_in_reach"
    return None


class AttackerAudit:
    """Follow raw threats across actions and cell transitions, independently of the tracker."""

    def __init__(self) -> None:
        self.actors: dict[str, dict] = {}
        self.watch: set[str] = set()
        self.required: set[str] = set()
        self.previous: dict[str, dict] = {}
        self.hp: float | None = None
        self.visible: set[str] = set()
        self.events: dict[str, dict] = {}
        self.stones: int | None = None

    def observe(self, obs: dict | None, turn: int) -> None:
        if not obs:
            return
        self.visible.clear()
        pos = obs.get("pos")
        hp = obs.get("hp")
        hurt = self.hp is not None and isinstance(hp, (int, float)) and self.hp - hp > 0.5
        self.hp = hp
        previous, self.previous = self.previous, {}
        for actor in obs.get("nearby") or []:
            if actor.get("ft") not in (35, 36) or actor.get("dead") not in (0, 1):
                continue
            ref = fmt_id(parse_hex_id(actor.get("ref")))
            if not ref or ref == "00000014":
                continue
            # The harness clears `hostile` for an enemy without a way to us, and keeps the game's word.
            hostile = actor.get("hostile") == 1 or actor.get("hostile_game") == 1
            if not actor["dead"] and hostile and pos and actor.get("pos"):
                distance = math.dist(pos[:3], actor["pos"][:3])
                self.previous[ref] = actor
                reason = attack_evidence(actor, previous.get(ref, {}), pos, distance, hurt)
                if distance <= 1200 or reason:
                    entry = self.actors.setdefault(ref, {"base": actor.get("base")})
                    if distance <= 1200 and ref not in self.watch:
                        self.watch.add(ref)
                        entry.update(
                            first_turn=turn, first_cell=obs.get("cell_id"), distance=round(distance, 2)
                        )
                    if reason and ref not in self.required:
                        self.required.add(ref)
                        entry["attack"] = {"turn": turn, "cell": obs.get("cell_id"), "reason": reason,
                                           "distance": round(distance, 2), "act": actor.get("act")}
            if ref not in self.actors:
                continue
            self.visible.add(ref)
            record = self.actors[ref]
            record.update(last_turn=turn, last_cell=obs.get("cell_id"), hp=actor.get("hp"),
                          hostile=int(hostile), dead=actor["dead"],
                          **({"unreachable": actor.get("away") == "no_way"} if "can_reach" in actor else {}))
            if actor["dead"]:
                record.setdefault("first_death_turn", turn)

        inventory = obs.get("possessions") or {}
        if inventory.get("items_complete") and "items" in inventory:
            count = sum(item["count"] for item in inventory["items"] if item.get("ft") == 42)
            if self.stones is not None and count > self.stones:
                self.mark("sigil_acquired", turn)
            self.stones = count
        quest = (obs.get("watch") or {}).get("q000224D8") or {}
        if quest.get("stage") == 50 or 50 in (quest.get("done") or []):
            self.mark("gate_closed", turn)

    def mark(self, event: str, turn: int) -> None:
        if event not in self.events:
            self.events[event] = {"turn": turn, **self.summary()}

    def summary(self) -> dict:
        return {"watch_list": self.outstanding(self.watch), "must_die": self.outstanding(self.required)}

    def outstanding(self, refs: set[str]) -> dict:
        missing = {ref for ref in refs if not self.actors[ref]["dead"]}
        return {
            "seen": len(refs), "confirmed_dead": len(refs) - len(missing),
            "visible_alive": sorted(missing & self.visible),
            "last_seen_alive": sorted(missing - self.visible),
            # Attacked, but had no way to us when last seen, nor we to it. The user: do not chase those.
            "unreachable": sorted(r for r in missing if self.actors[r].get("unreachable")),
        }


def audit_session(folder: Path) -> dict:
    """Audit completed attack records, including those already flushed by a live session."""
    result_path = folder / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {}
    stop = result.get("stop_reason")
    path = folder / "turns.jsonl"
    attacks: list[dict] = []
    log_errors: list[dict] = []
    steps: list[tuple[int, dict, dict]] = []
    decisions: list[tuple[int, str, float, float | None]] = []
    low_duels = []
    door = None
    followers = {}
    escapes = []
    prior_followers = set()
    follower_crossings = []
    manual_door = None
    probes = []
    refusals = []
    trailing_record = False
    last_turn = None
    first_zero_hp = None
    attackers = AttackerAudit()
    cliffs = CliffAudit()
    if path.is_file():
        with path.open("rb") as turns:
            for line_number, line in enumerate(turns, 1):
                if not line.endswith(b"\n"):
                    trailing_record = True
                    break
                try:
                    turn = json.loads(line)
                except (ValueError, UnicodeError) as exc:
                    log_errors.append({"line": line_number, "error": str(exc)})
                    continue
                action = (turn.get("action") or {}).get("type")
                cliffs.observe(turn)
                # Outer actions repeat their initial observation after their substeps
                # have already been logged. Do not bring a dead actor back to life.
                if not (turn.get("result") or {}).get("skill_turns"):
                    attackers.observe(turn.get("before"), turn["turn"])
                # Compare the finish guard with the independent ledger at activation,
                # before later deaths or a menu transition can change the verdict.
                skill = (turn.get("result") or {}).get("go_to") or {}
                if action == "activate" and "attackers_alive" in skill:
                    pending = attackers.outstanding(attackers.required)
                    expected = sorted(pending["visible_alive"] + pending["last_seen_alive"])
                    reported = sorted(skill["attackers_alive"])
                    refusals.append({
                        "turn": turn["turn"],
                        "target": ((turn.get("before") or {}).get("target") or {}).get("ref"),
                        "attackers_alive": reported, "expected": expected, "matches": reported == expected,
                    })
                attackers.observe(turn.get("after"), turn["turn"])
                last_turn = max(last_turn if last_turn is not None else -1, turn["turn"])
                # A lethal step can occur during retreat, after the last attack has ended.
                after = turn.get("after") or {}
                # The driver can cross manually after an escape timeout, before any
                # successful automated escape has registered its first follower.
                if manual_door and not (turn.get("result") or {}).get("skill_turns"):
                    if after.get("cell_id") != manual_door["after"].get("cell_id"):
                        manual_door = None
                    else:
                        observed = follower_crossings[-1]["observed_followers"]
                        observe_followers(manual_door, turn, observed)
                        prior_followers.update(observed)
                if action == "activate" and turn.get("actor") == "model":
                    before = turn.get("before") or {}
                    start, end = before.get("cell_id"), after.get("cell_id")
                    if start and end and start != end:
                        present = {
                            fmt_id(parse_hex_id(a.get("ref")))
                            for a in before.get("nearby") or []
                            if a.get("hostile") == 1 and a.get("dead") == 0
                        }
                        if present:
                            manual_door = turn
                            observed = {}
                            observe_followers(turn, turn, observed)
                            follower_crossings.append({
                                "turn": turn["turn"], "from_cell": start, "to_cell": end,
                                "door": fmt_id(parse_hex_id((before.get("target") or {}).get("ref"))),
                                "hp": before.get("hp"),
                                "hostile_followers": sorted(prior_followers & present),
                                "observed_followers": observed,
                            })
                            prior_followers.update(observed)
                hp = after.get("hp")
                if first_zero_hp is None and isinstance(hp, (int, float)) and hp <= 0:
                    first_zero_hp = {
                        "turn": turn["turn"],
                        "action": (turn.get("action") or {}).get("kind") or action,
                        "cell": after.get("cell_id"),
                        "hp": hp,
                        "frame": retention.resolve_frame(folder, turn.get("frame")),
                    }
                if action == "skill_step":
                    if turn["action"].get("kind") == "probe":
                        before = turn.get("before") or {}
                        probes.append({
                            "turn": turn["turn"], "cell": before.get("cell_id"),
                            "from": before.get("pos"), "to": after.get("pos"),
                            "hp": [before.get("hp"), hp], "stop": after.get("stop_reason"),
                            "target": (after.get("target") or {}).get("ref"),
                            "frame": retention.resolve_frame(folder, turn.get("frame")),
                        })
                    if turn["action"].get("kind") == "escape_door":
                        door = turn
                        followers = {}
                    if door:
                        observe_followers(door, turn, followers)
                    start_hp = (turn.get("before") or {}).get("hp")
                    if combat_step(turn) and isinstance(start_hp, (int, float)):
                        decisions.append((turn["turn"], turn["action"]["kind"], start_hp, hp))
                    steps.append(
                        (
                            turn["turn"],
                            raw_actor_flags(turn.get("before")),
                            raw_actor_flags(turn.get("after")),
                        )
                    )
                elif action == "attack":
                    attack = audit_attack(turn, steps)
                    attacks.append(attack)
                    event = escape_event(turn, door, followers)
                    if event:
                        escapes.append(event)
                        prior_followers.update(event["observed_followers"])
                    bounds = (turn.get("result") or {}).get("skill_turns")
                    if bounds:
                        window = [row for row in decisions if bounds[0] <= row[0] <= bounds[1]]
                        if event and event["door_turn"] is not None and event["outcome"] == "pulled":
                            split = event["door_turn"]
                            if low := below_30([r for r in window if r[0] < split], "outnumbered"):
                                low_duels.append(
                                    {"attack_turn": turn["turn"], "ref": attack["requested_ref"], **low}
                                )
                            window = [r for r in window if r[0] > split]
                        if low := below_30(window, attack["outcome"]):
                            low_duels.append(
                                {"attack_turn": turn["turn"], "ref": attack["effective_ref"], **low}
                            )
                    steps.clear()
                    decisions.clear()
                    door = None
                elif turn.get("model_turn") is not None:
                    steps.clear()
                    decisions.clear()
                    door = None
    # A lethal step can end the session before the outer attack record is written.
    if low := below_30(decisions, "in_progress" if not result else "incomplete"):
        low_duels.append({"attack_turn": None, "ref": None, **low})
    for drop in cliffs.drops:
        drop["frame"] = retention.resolve_frame(folder, drop["frame"])
    claims = [claim for attack in attacks for claim in attack["claims"]]
    return {
        "id": folder.name,
        "state": "finished"
        if result
        else "running"
        if journal.kept(path) or journal.kept(folder / "status.jsonl")
        else "no_log",
        "stop": stop,
        "bad_session_exit": stop if stop not in {None, "done", "complete", "exited", "stopped"} else None,
        "detail": result.get("detail"),
        "last_complete_turn": last_turn,
        "first_zero_hp": first_zero_hp,
        "attackers": {"actors": attackers.actors, "milestones": attackers.events},
        "trailing_record_ignored": trailing_record,
        "log_errors": log_errors,
        "summary": {
            "attacks": len(attacks),
            **attackers.summary(),
            "steep_drops": cliffs.drops,
            "hold_ledge_turns": cliffs.holds,
            "attack_outcomes": dict(Counter(attack["outcome"] for attack in attacks)),
            "outnumbered_exits": sum(row["outnumbered_exits"] for row in escapes),
            "escape_outcomes": dict(Counter(row["outcome"] for row in escapes if row["outcome"])),
            "escapes": escapes,
            "model_crossings_with_followers": [
                row for row in follower_crossings if row["hostile_followers"] or row["observed_followers"]
            ],
            "probe_steps": probes,
            "attacker_refusals": refusals,
            "duels_below_30": low_duels,
            "below_30_outcomes": dict(Counter(row["outcome"] for row in low_duels)),
            "claims": dict(Counter(claim["status"] for claim in claims)),
            "raw_deaths": len({ref for attack in attacks for ref in attack["raw_deaths"]}),
            "partial_kill_turns": [a["turn"] for a in attacks if a["partial_kill"]],
            "bad_attack_exits": [
                {"turn": a["turn"], "outcome": a["outcome"]} for a in attacks if a["bad_exit"]
            ],
        },
        "attacks": attacks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", nargs="*", help="Lab session ID prefix, including the final underscore")
    parser.add_argument("--session", nargs="+", help="Audit exact campaign session IDs")
    parser.add_argument("--foes", type=int, default=1, help="Expected number of individual spawns")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.prefix) == bool(args.session):
        parser.error("Provide either lab session prefixes or exact IDs with --session")
    root = sessions_root(load_config())
    if args.session:
        rows = {}
        for sid in args.session:
            if not SESSION_ID_RE.fullmatch(sid) or sid in {".", ".."} or sid.startswith("_"):
                parser.error(f"Invalid session ID: {sid}")
            if not (root / sid).is_dir():
                parser.error(f"No session with exact ID {sid}")
            rows[sid] = audit_session(root / sid)
            print(sid, json.dumps(rows[sid]["summary"]), flush=True)
        args.out.write_text(
            json.dumps({"mode": "session", "sessions": rows}, indent=2) + "\n", encoding="utf-8"
        )
        return
    if args.foes < 1:
        parser.error("Expected a positive foe count")
    report = {}
    for prefix in args.prefix:
        if not re.fullmatch(r"duel_[A-Za-z0-9_-]+_", prefix):
            parser.error("Use a duel_ session prefix ending with an underscore")
        folders = [d for d in sorted(root.glob(prefix + "*")) if d.is_dir()]
        if not folders:
            parser.error(f"No sessions match {prefix}")
        rows = [audit(d, expected=args.foes) for d in folders]
        report[prefix] = {"summary": summary(rows), "trials": rows}
        print(prefix, json.dumps(report[prefix]["summary"]), flush=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
