"""Export reviewed seed journals to a NEW directory for manual comparison. Never run in CI."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict, deque
from dataclasses import asdict
from pathlib import Path

from vibqa.play import journal, lava, skills
from vibqa.play.replay_gate import COUNTS, SCHEMA, SEEDS, canonical, case_id, digest
from vibqa.play.situation_v1 import dynamics

VERSION = 1
RATIONALE = {
    "walk": "Arrival needs a reachable target. Failed routes must stop within the recorded budget.",
    "combat": "Check risks and escape guards. Zero health and lava are adverse evidence.",
    "menu": "Input delivery alone cannot establish a purchase or progress through dialogue.",
    "post": "Require inventory, repair or cell evidence before accepting completion.",
}


def pick(row, keys):
    return {key: row[key] for key in keys.split() if key in row}


def observation(row, action, *, boundary=False):
    out = pick(
        row,
        "seq frame world_frame frames_run settle_frames gap_frames mode top_menu cell_id "
        "pos rot hp mp delivered",
    )
    kind = action["type"]
    if boundary or kind in ("retreat", "menu_select"):
        out.update(pick(row, "target cflags valid body fade_lock nearby_ok nearby_total menu_class cursor"))
        out["nearby"] = [
            pick(r, "ref base ft pos mid rad life dead hostile hp hp_base weapon_drawn")
            for r in row.get("nearby", [])
            if r["ref"].removeprefix("0x") == action.get("ref") or (kind == "evade" and r.get("hostile"))
        ]
    if kind in ("menu_select", "repair", "buy", "ask", "press") and "menu_tiles" in row:
        out.update(pick(row, "menu_class cursor"))
        out["menu_tiles"] = [pick(tile, "i p n id li x y w h v vt tg a s") for tile in row["menu_tiles"]]
    book = row.get("possessions") or {}
    if boundary or kind in ("retreat", "buy", "repair", "wear", "loot"):
        out["possessions"] = pick(
            book, "max_hp max_mp selected_spell items_complete vitals_complete complete"
        )
        if kind in ("loot", "wear", "repair", "buy"):
            out["possessions"]["items"] = [pick(i, "id ft count equipped") for i in book["items"]]
    return out


def read_turns(folder, seeds):
    receipt = json.loads((folder / "packed.json").read_bytes())["turns.jsonl"]
    wanted = {seed[2] for _, seed in seeds}
    steps = {t for _, seed in seeds if seed[-1] for t in range(seed[-1][0], seed[-1][1] + 1)}
    sha = hashlib.sha256()
    size = 0
    rows, preludes, following = {}, {}, {}
    needed = steps | wanted
    last_failure = None
    previous = deque(maxlen=2)
    with journal.open_lines(folder / "turns.jsonl") as stream:
        for line in stream:
            sha.update(line)
            size += len(line)
            # Packed turn logs put turn first. Skip decoding unrelated large observation trees.
            turn = int(line.split(b",", 1)[0].split(b":")[-1])
            if turn not in needed and turn - 1 not in wanted and b'"actor":"model"' not in line[:160]:
                continue
            x = json.loads(line)
            if turn - 1 in wanted:
                following[turn - 1] = pick(x["after"], "mode top_menu seq hp cell_id")
            if turn in wanted or turn in steps:
                if turn in rows or x["turn"] != turn:
                    raise ValueError(f"duplicate or wrong turn {turn}")
                rows[turn] = x
                preludes[turn] = (list(previous), last_failure)
            if x["actor"] == "model":
                if x["action"]["type"] == "go_to" and x["result"]["stop_reason"] == "stuck":
                    ref = x["action"]["ref"]
                    after = x["after"]
                    target = skills._find(after, ref)
                    if target:
                        last_failure = dict(
                            ref=ref,
                            target=target["pos"],
                            cell=after["cell_id"],
                            seq=after["seq"],
                            pos=after["pos"],
                        )
                previous.append(
                    {
                        "turn": turn,
                        "model_turn": x["model_turn"],
                        "type": x["action"]["type"],
                        "stop": x["result"]["stop_reason"],
                        "menu": x["after"]["top_menu"],
                    }
                )
    if sha.hexdigest() != receipt["sha256"] or size != receipt["bytes"]:
        raise ValueError(f"{folder.name} journal disagrees with packing receipt")
    return rows, preludes, following, sha.hexdigest()


def index(folder, name, key, wanted, decisions=None):
    result = {}
    with journal.open_lines(folder / (name + ".jsonl")) as stream:
        for line in stream:
            row = json.loads(line)
            if row.get(key) in wanted:
                if decisions is not None:
                    if row["action"] == decisions[row[key]]["action"]:
                        result.setdefault(row[key], []).append(pick(row, "chosen source"))
                    continue
                if row[key] in result:
                    raise ValueError(f"ambiguous {name} {row[key]}")
                result[row[key]] = row
    return result


def extract(folder, seeds):
    meta = json.loads((folder / "manifest.json").read_bytes())
    terminal = json.loads((folder / "result.json").read_bytes())["stop_reason"]
    rows, preludes, following, sha = read_turns(folder, seeds)
    turns = {seed[1] for _, seed in seeds}
    events = index(folder, "events", "model_turn", turns)
    decisions = index(folder, "situation/decisions", "turn", turns)
    choices = index(folder, "situation/choices", "turn", turns, decisions)
    revisions = {d["revision"] for d in decisions.values()}
    beliefs = index(folder, "situation/beliefs", "revision", revisions)
    forecasts = index(folder, "situation/forecasts", "revision", revisions)
    for family, (session, model, turn, kind, stop, span) in seeds:
        x = rows[turn]
        event = events[model]
        action = pick(x["action"], "type ref option key style count item heal")
        result = x["result"]
        decision = decisions[model]
        rev = decision["revision"]
        state, forecast = beliefs[rev], forecasts[rev]
        if not (
            session == meta["session_id"]
            and x["actor"] == "model"
            and x["model_turn"] == model
            and action == x["action"] == event["action"] == decision["action"]
            and kind == action["type"]
            and stop == result["stop_reason"] == event["outcome"]
            and span == result.get("skill_turns")
            and state["sim_frame"] == forecast["sim_frame"] == decision["sim_frame"]
        ):
            raise ValueError(f"source join failed {session}/{model}")
        source = dict(
            pick(meta, "code goal senses driver from_node seed_save_sha256"),
            session=session,
            attempt=x["attempt"],
            build=meta["build"]["id"],
            model_turn=model,
            journal_turn=turn,
            seq=x["before"]["seq"],
            skill_range=span or [],
            journal_sha256=sha,
        )
        steps = []
        for n in range(span[0], span[1] + 1) if span else ():
            s = rows[n]
            if s["actor"] != "skill" or s["attempt"] != x["attempt"] or s["seq"] != s["before"]["seq"]:
                raise ValueError(f"skill join failed {session}/{n}")
            steps.append(
                dict(
                    turn=n,
                    seq=s["seq"],
                    kind=s["action"]["kind"],
                    compiled=s["compiled"],
                    after=observation(s["after"], action, boundary=s["action"]["kind"] == "confirm"),
                )
            )
        inputs = dict(
            before=observation(x["before"], action, boundary=True),
            action=action,
            steps=steps,
            compiled=x["compiled"],
            after=observation(x["after"], action, boundary=True),
            prelude=preludes[turn][0],
            settlement=following.get(turn),
        )
        view = x["model_obs"]
        context = dict(
            revision=rev,
            sim_frame=state["sim_frame"],
            stub=decision["action"],
            options=pick(meta["options"], "width height senses real_time"),
            pathgrid=pick(view.get("pathgrid") or {}, "on_pathgrid distance_to_path dz_to_path nearest_node"),
            cover=[pick(c, "i node dist dz route_length") for c in view.get("cover_candidates") or []],
        )
        if kind == "rejoin_path":
            # Afloat, swimming at the surface. The actual water level was not logged.
            context["surface_offset"] = lava.AFLOAT
        if kind in ("loot", "activate"):
            target = view.get("target") or {}
            context["target"] = dict(pick(target, "ref type"), lock_level=target.get("lock_prompt"))
        if kind == "travel":
            context["survey"] = [pick(o, "i cell pos no_route ref") for o in view.get("survey") or []]
        if stop == "same_blocked_route":
            context["failed_walk"] = preludes[turn][1]
        if kind == "go_to" and stop == "arrived":
            context["confirm"] = observation(rows[span[1]]["before"], action, boundary=True)
        if kind == "retreat" and action.get("heal"):
            mana = [step["after"]["mp"] for step in steps]
            context["estimated_cost"] = max(a - b for a, b in zip(mana, mana[1:], strict=False))
        if family == "combat":
            foes = []
            for foe in state["hostiles"]:
                entry = pick(foe, "ref type hp dist bearing_deg dz hostile dead visible closing_ups ttc_s")
                threat = foe["threat"]
                prior = dynamics.PriorRegistry().lookup(None, threat["archetype"])
                entry["prior"] = asdict(prior)
                entry["threat"] = pick(
                    threat, "archetype mean_hit_dmg hit_prob block_prob reach ranged observations"
                )
                foes.append(entry)
            context.update(
                seed=42,
                samples=128,
                hostiles=foes,
                player=pick(
                    state["player"],
                    "hp max_hp mp max_mp pos yaw_deg pitch_deg weapon_out "
                    "on_pathgrid instant_heal_potions has_heal_spell mode",
                ),
            )
        details = result.get("go_to") or {}
        observed = dict(
            stop=stop,
            change=result["change"],
            terminal=terminal,
            t_ms=event["t_ms"],
            result=pick(
                details,
                "outcome steps frames unstuck replans dist in_lava cover_goal "
                "candidate repairs count item your_gold put_on healing_attempt took skipped",
            ),
            forecast=forecast["exchange"],
            choices=choices.get(model, []),
        )
        expect = dict(
            invariant=f"{family}.{kind}.{stop}",
            allowed=[stop],
            step_budget=len(steps),
            rationale=RATIONALE[family],
        )
        if turn in (6787, 44, 10265, 8320):
            expect["item_id"] = {6787: "000CA11B", 44: "00049809", 10265: "000C89CB", 8320: "0003C803"}[turn]
        if turn == 44:
            expect["loot"] = {"Silver Nugget": 1}
        if turn == 6787:
            expect["price"] = 10288
        if family == "combat":
            expect["risk_tolerance"] = 0.10
            expect["forbid_commit"] = True
            expect["adverse"] = stop in ("in_lava", "hp_low", "hp_drop", "danger")
        if family == "menu" and terminal == "load_menu":
            expect["forbid_progress"] = True
        yield dict(
            schema=SCHEMA,
            id=case_id(family, session, model),
            family=family,
            source=source,
            inputs=inputs,
            observed=observed,
            context=context,
            expect=expect,
        )


def export(root: Path, out: Path):
    grouped = defaultdict(list)
    for family, seeds in SEEDS.items():
        for seed in seeds:
            grouped[seed[0]].append((family, seed))
    cases = {}
    for session, entries in grouped.items():
        for case in extract(root / session, entries):
            cases[case["id"]] = case
    out.mkdir(parents=True, exist_ok=False)
    shards = {}
    for family, seeds in SEEDS.items():
        data = bytearray()
        for session, turn, *_ in seeds:
            case = cases[case_id(family, session, turn)]
            row = canonical(dict(case, sha256=digest(canonical(case))))
            if re.search(
                rb"(?i)(?:[a-z]:\\\\|/users/|/home/|prompt|api[_-]?key|password|bearer |sk-[a-z0-9]{12})", row
            ):
                raise ValueError(f"unsafe fixture {case['id']}")
            data.extend(row + b"\n")
        shards[family] = digest(data)
        (out / f"{family}.jsonl").write_bytes(data)
    manifest = dict(
        schema=SCHEMA,
        counts=COUNTS,
        shards=shards,
        extractor=VERSION,
        reviewer="codex-lead",
        exclusions=["prompts", "paths", "screenshots", "live maps", "learning updates"],
    )
    (out / "manifest.json").write_bytes(canonical(dict(manifest, sha256=digest(canonical(manifest)))) + b"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.root, args.out)
