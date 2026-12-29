"""Offline contract checks against reviewed play journals. Never regenerate expectations here."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from collections import Counter
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from . import belongings, loot, navguide, protocol, skills, v3
from .session import PlaySession, _change

SCHEMA = "play-replay/1"
DEFAULT = Path(__file__).resolve().parents[3] / "tests/fixtures/play_replay/v1/manifest.json"
# Reviewed selection, independent of the manifest. Session, model turn, journal turn,
# action, stop reason and inclusive skill range (None for direct input).
SEEDS = {
    "walk": [
        ("batch1_neutral_118", 5, 153, "travel", "no_route", []),
        ("batch1_neutral_118", 6, 191, "go_to", "arrived", [156, 190]),
        ("batch1_neutral_118", 22, 575, "travel", "stuck", [436, 574]),
        ("batch1_neutral_105", 320, 9403, "rejoin_path", "stuck", []),
        ("batch1_neutral_105", 321, 9404, "rejoin_path", "stuck", []),
        ("rt_shara_49", 22, 848, "go_to", "same_blocked_route", []),
        ("rt_shara_49", 23, 1014, "travel", "stuck", [851, 1013]),
    ],
    "combat": [
        ("batch1_neutral_118", 471, 14860, "attack", "killed", [14360, 14859]),
        ("batch1_neutral_105", 319, 9402, "attack", "in_lava", [9248, 9401]),
        ("batch1_knight_095", 141, 6842, "retreat", "danger", [6833, 6841]),
        ("batch1_knight_095", 142, 6868, "evade", "arrived", [6844, 6867]),
        ("batch1_knight_095", 155, 7845, "attack", "hp_low", [7342, 7844]),
        ("batch1_knight_096", 1, 20, "retreat", "retreated", [7, 19]),
        ("batch1_knight_096", 2, 35, "retreat", "danger", [23, 34]),
        ("batch1_knight_096", 9, 2131, "evade", "hp_drop", [2127, 2130]),
        ("batch1_good_003", 238, 6025, "retreat", "retreated", [6010, 6024]),
    ],
    "menu": [
        ("batch1_neutral_118", 163, 6787, "buy", "bought", [6777, 6786]),
        ("batch1_good_003", 181, 3889, "buy", "looked", [3887, 3888]),
        ("batch1_good_003", 474, 12351, "ask", "choice", []),
        ("batch1_good_003", 475, 12352, "press", "completed", None),
        ("batch1_good_003", 476, 12353, "ask", "choice", []),
        ("batch1_good_111", 87, 2643, "attack", "menu_opened", [2637, 2642]),
        ("batch1_good_111", 88, 2645, "menu_select", "clicked", [2644, 2644]),
        ("batch1_good_114", 119, 3818, "travel", "menu_opened", [3817, 3817]),
    ],
    "post": [
        ("batch1_neutral_118", 0, 44, "loot", "done", [2, 43]),
        ("batch1_neutral_118", 1, 48, "loot", "locked", [47, 47]),
        ("batch1_neutral_118", 2, 50, "loot", "nothing_here", []),
        ("batch1_neutral_118", 250, 10265, "wear", "done", [10260, 10264]),
        ("batch1_neutral_118", 479, 15205, "activate", "cell_changed", None),
        ("batch1_neutral_105", 295, 8320, "wear", "done", [8315, 8319]),
        ("batch1_neutral_105", 315, 9153, "repair", "complete", [9140, 9152]),
        ("batch1_knight_095", 130, 6596, "repair", "no_eligible_gear", [6590, 6595]),
    ],
}

COUNTS = {family: len(rows) for family, rows in SEEDS.items()}


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def case_id(family, session, turn):
    return f"{family}/{session}/{turn}"


def check_time(deadline):
    if time.monotonic() >= deadline:
        raise TimeoutError("replay deadline exceeded")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified(row):
    expected = row.pop("sha256")
    require(expected == digest(canonical(row)), "SHA-256 mismatch")
    return row


def load(path: Path, deadline=math.inf):
    manifest = verified(json.loads(path.read_bytes()))
    require(
        manifest["schema"] == SCHEMA
        and manifest["counts"] == COUNTS
        and set(manifest["shards"]) == set(SEEDS),
        "invalid schema or counts",
    )
    cases = {}
    for family, seeds in SEEDS.items():
        check_time(deadline)
        raw = (path.parent / f"{family}.jsonl").read_bytes().replace(b"\r\n", b"\n")
        require(digest(raw) == manifest["shards"][family], f"{family} shard SHA-256 mismatch")
        for line, seed in zip(raw.splitlines(), seeds, strict=True):
            check_time(deadline)
            c = verified(json.loads(line))
            src, inputs, obs = c["source"], c["inputs"], c["observed"]
            session, model, turn, kind, stop, span = seed
            key = case_id(family, session, model)
            require(
                c["schema"] == SCHEMA
                and c["id"] == key
                and c["family"] == family
                and key not in cases
                and (src["session"], src["model_turn"], src["journal_turn"]) == (session, model, turn)
                and src["skill_range"] == (span or [])
                and kind == inputs["action"]["type"]
                and obs["stop"] == stop
                and c["expect"]["allowed"] == [stop]
                and bool(inputs["compiled"]) == (span is None)
                and len(inputs["steps"]) == (span[1] - span[0] + 1 if span else 0),
                f"invalid seed {key}",
            )
            cases[key] = c
    identity = digest(canonical(manifest))
    # Changing the reviewed seed set requires a separate, visible code change.
    require(
        identity == "8aeca169f8f4dfa8a12b6a7035397f76b505a9c9c0d8cdf5b8625b59692d51f0",
        "unreviewed play-replay/1 corpus",
    )
    return cases, identity


class Divergence(Exception):
    def __init__(self, seq, invariant, expected, actual):
        self.detail = dict(seq=seq, invariant=invariant, expected=expected, actual=actual)
        super().__init__(str(self.detail))


def check(seq, invariant, expected, actual):
    if expected != actual:
        raise Divergence(seq, invariant, expected, actual)


def compare_command(seq, tf, recorded):
    tf.hold = False
    for line in recorded.splitlines():
        if line.startswith("pace "):
            tf.pace = int(line.split()[1])
    tf.shot = "shot 0\n" not in recorded
    check(seq, "transport.command", recorded, tf.text())


class Playback:
    """A single recorded branch. The game clock advances only on matched commands."""

    def __init__(self, case, start=0):
        self.inputs = case["inputs"]
        self.steps = self.inputs["steps"]
        self.index = start
        self.cur = self.steps[start - 1]["after"] if start else self.inputs["before"]
        self.seq = self.cur["seq"]
        self.opt = SimpleNamespace(**case["context"]["options"])
        self.turns = []
        self.nav = None
        self.new_game = True
        self._cover_shown = (self.cur["cell_id"], case["context"]["cover"])

    def step(self, tf, kind):
        check(self.seq, "transport.available", True, self.index < len(self.steps))
        row = self.steps[self.index]
        check(self.seq, "transport.kind", row["kind"], kind)
        compare_command(self.seq, tf, row["compiled"])
        self.index += 1
        self.seq += 1
        self.cur = row["after"]
        return self.cur

    def finish(self, outcome):
        check(self.seq, "transport.consumed", len(self.steps), self.index)
        return outcome["outcome"]


def validate_trace(c, deadline):
    src, i, obs, expected = c["source"], c["inputs"], c["observed"], c["expect"]
    b, a, seq = i["before"], i["after"], src["seq"]
    check(seq, "plan.action", c["context"]["stub"], i["action"])
    check(seq, "transport.initial", seq, b["seq"])
    check(seq, "transport.budget", expected["step_budget"], len(i["steps"]))
    previous = b
    for index, row in enumerate(i["steps"]):
        check_time(deadline)
        after = row["after"]
        check(seq, "transport.turn", src["skill_range"][0] + index, row["turn"])
        check(seq, "transport.sequence", (seq, seq + 1), (row["seq"], after["seq"]))
        check(seq, "transport.command_seq", f"turn {seq}", row["compiled"].splitlines()[0])
        check(seq, "transport.clock", True, after["world_frame"] >= previous["world_frame"])
        check(seq, "transport.delivery", True, isinstance(after["delivered"], dict))
        previous = after
        seq += 1
    if i["compiled"]:
        compare_command(seq, protocol.compile_action(i["action"], seq), i["compiled"])
        check(seq, "transport.key", 1, a["delivered"]["key_down"])
        seq += 1
    check(seq, "transport.final", seq, a["seq"])
    check(seq, expected["invariant"], expected["allowed"][0], obs["result"].get("outcome", obs["stop"]))


def walk(c):
    i, ctx, result = c["inputs"], c["context"], c["observed"]["result"]
    b, a, action = i["before"], i["after"], i["action"]
    seq = a["seq"]
    check(seq, "walk.cell", b["cell_id"], a["cell_id"])
    kind = action["type"]
    if kind == "go_to":
        ref = action["ref"]
        if "failed_walk" in ctx:
            session = Playback(c)
            session.failed_walk = ctx["failed_walk"]
        else:
            session = Playback(c, len(i["steps"]) - 1)
            session.cur = ctx["confirm"]
            check(seq, "walk.confirm", session.seq, session.cur["seq"])
            target = skills._find(a, ref)
            check(seq, "walk.target", ref, skills._target_ref(a))
            check(seq, "walk.door", "DOOR", target and target["type"])
            check(seq, "walk.height", None, skills._height(a, target))
            distance = round(math.dist(a["pos"][:2], target["mid"][:2]))
            check(seq, "walk.distance", result["dist"], distance)
        return session.finish(skills.go_to(session, ref))
    if kind == "rejoin_path":
        session = Playback(c)
        check(seq, "walk.hazard", True, result["in_lava"] and bool(b["body"]["swimming"]))

        # The journal records a floating swimmer, but no world database.
        def surface(cell):
            check(seq, "walk.lava_cell", b["cell_id"], cell)
            return b["pos"][2] + ctx["surface_offset"]

        session.world = SimpleNamespace(lava=surface)
        return session.finish(navguide.rejoin_path(session))
    destination = ctx["survey"][action["option"]]
    check(seq, "walk.option", action["option"], destination["i"])
    if destination.get("no_route"):
        check(seq, "walk.rejected", 0, len(i["steps"]))
        return "no_route"
    retries = [s for s in i["steps"] if s["kind"].startswith("unstuck")]
    for index, row in enumerate(retries):
        rung = index % len(skills.UNSTUCK)
        check(row["seq"], "walk.retry", f"unstuck{rung + 1}", row["kind"])
        compare_command(row["seq"], skills.unstuck_step(row["seq"], rung), row["compiled"])
    check(seq, "walk.ladder", len(skills.UNSTUCK), result["unstuck"])
    check(seq, "walk.exhausted", True, bool(retries) and len(retries) % len(skills.UNSTUCK) == 0)
    return "stuck"


def situation(ctx):
    from .situation_v1 import belief

    state = belief.SituationState(
        revision=ctx["revision"], sim_frame=ctx["sim_frame"], player=belief.PlayerState(**ctx["player"])
    )
    for foe in ctx["hostiles"]:
        t = foe["threat"]
        p = belief.ThreatPosterior(**foe["prior"])
        # Restore rounded observed means with frozen prior strength.
        for name in ("hit", "block"):
            strength = getattr(p, name + "_alpha") + getattr(p, name + "_beta")
            prob = t[name + "_prob"]
            setattr(p, name + "_alpha", strength * prob)
            setattr(p, name + "_beta", strength * (1 - prob))
        p.dmg_rate = p.dmg_shape / t["mean_hit_dmg"]
        p.reach, p.ranged, p.observations = t["reach"], t["ranged"], t["observations"]
        state.tracks[foe["ref"]] = belief.EntityTrack(
            foe["ref"],
            foe["type"],
            "",
            threat=p,
            dist=foe["dist"],
            hp=foe["hp"],
            hostile=foe["hostile"],
            dead=foe["dead"],
            visible_now=foe["visible"],
            bearing_deg=foe["bearing_deg"],
            dz=foe["dz"],
            radial_closing_speed=foe.get("closing_ups", 0.0),
            time_to_contact_s=foe.get("ttc_s"),
        )
    for cover in ctx["cover"]:
        state.tactical_spots.append(
            belief.TacticalSpot(
                str(cover["i"]),
                "cover",
                "",
                tuple(cover["node"]),
                cover_index=cover["i"],
                dist=cover["dist"],
                dz=cover["dz"],
            )
        )
    return state


def combat(c):
    from unittest.mock import patch

    from . import danger
    from .situation_v1 import dynamics, options

    i, ctx, obs = c["inputs"], c["context"], c["observed"]
    b, a, action = i["before"], i["after"], i["action"]
    seq = b["seq"]
    check(
        a["seq"],
        "combat.adverse",
        c["expect"]["adverse"],
        a["hp"] < b["hp"] and (action["type"] != "attack" or a["hp"] <= 0 or skills.swims(a)),
    )
    state = situation(ctx)
    f = dynamics.predict_exchange(state, seed=ctx["seed"], n_samples=ctx["samples"])
    offers, exchange = options.generate_options(state, {"cover_candidates": ctx["cover"]})
    check(seq, "combat.focus", obs["forecast"]["focus_order"][0], f.focus_order[0] if f.focus_order else None)
    check(seq, "combat.live", True, {h.ref_id for h in state.live_hostiles()} == set(f.focus_order))
    check(seq, "combat.ordered", True, 0 <= f.ttd_p10_s <= f.ttd_p50_s)
    check(
        seq,
        "combat.finite",
        True,
        all(math.isfinite(v) for v in f.to_dict().values() if isinstance(v, float)),
    )
    for key in ("p_death_10s", "p_win_before_reserve"):
        value = getattr(f, key)
        expected = obs["forecast"][key]
        if not (0 <= value <= 1 and abs(value - expected) <= c["expect"]["risk_tolerance"]):
            raise Divergence(seq, "combat." + key, expected, value)
    if c["expect"]["forbid_commit"]:
        check(seq, "combat.risk", False, "commit" in (f.recommendation, exchange.recommendation))
    check(seq, "combat.options", True, bool(offers))
    for offer in offers:
        candidate = offer.action
        if candidate["type"] in ("attack", "retreat"):
            check(seq, "combat.candidate_ref", True, candidate.get("ref") in f.focus_order)
        if candidate["type"] == "evade":
            check(seq, "combat.cover_index", True, 0 <= candidate["option"] < len(ctx["cover"]))
    kind = action["type"]
    if kind == "retreat":
        ref = action["ref"]
        ent = skills._find(b, ref)
        check(seq, "combat.retreat_target", True, bool(ent and ent["hostile"] and not ent["dead"]))
        # The spell picker preceded retreat. Start from its recorded selection.
        session = Playback(c, 2 if action.get("heal") else 0)
        spell = None
        if action.get("heal"):
            spell = (session.cur["possessions"]["selected_spell"], ctx["estimated_cost"])
            check(seq, "combat.heal", True, bool(spell[0]) and 0 < spell[1] <= session.cur["mp"])
        return session.finish(skills.retreat(session, ref, healing_spell=spell))
    if kind == "evade":
        check(seq, "combat.escape", True, any(o.action == action for o in offers))
        session = Playback(c)
        check(seq, "combat.shown", True, bool(ctx["cover"]))

        # No pathgrid was logged. Replay only the exact shown destination through
        # the live cover guards and evaluate hazards on the recorded walk.
        def travel(_, goal):
            check(seq, "combat.goal", obs["result"]["cover_goal"], goal)
            previous = b
            for step in i["steps"]:
                current = step["after"]
                if hazard := danger.travel_hazard(previous, current):
                    check(current["seq"], "combat.abort", a["seq"], current["seq"])
                    return {"outcome": hazard}
                previous = current
            dist = round(math.dist(a["pos"][:2], goal[:2]))
            check(a["seq"], "combat.distance", obs["result"]["dist"], dist)
            check(a["seq"], "combat.alive", True, a["hp"] > 0 and dist < skills.ARRIVE_DIST)
            return {"outcome": "arrived"}

        with patch.object(skills, "travel", travel):
            return navguide.evade(session, action["option"])["outcome"]
    check(seq, "combat.target", True, action["ref"] in f.focus_order)
    if a["hp"] <= 0:
        return "hp_low"
    if skills.swims(a) and a["body"]["in_water"]:
        check(a["seq"], "combat.hazard", True, a["hp"] < b["hp"])
        return "in_lava"
    target = skills._find(a, action["ref"])
    check(a["seq"], "combat.kill", True, bool(target and target["dead"]))
    return "killed"


def view(row):
    return v3.menu_of(row, width=640, height=480, clean=True) or {}


def click(c, index, label):
    session = Playback(c, index)
    seq = session.seq
    rows = [o for o in view(session.cur)["options"] if o["label"] == label and not o.get("_scroll_off")]
    check(seq, "menu.visible", 1, len(rows))
    result = skills.select_row(session, rows[0]["i"])
    check(seq, "menu.click", "clicked", result["outcome"])
    check(seq, "menu.once", index + 1, session.index)
    check(seq, "menu.delivered", 1, session.cur["delivered"]["btn_down"])


def inventory(row):
    book = row["possessions"]
    check(row["seq"], "inventory.complete", True, book["items_complete"])
    totals = Counter()
    for item in book["items"]:
        totals[item["id"]] += item["count"]
    check(row["seq"], "inventory.counts", dict(totals), loot.belongings_counts(SimpleNamespace(cur=row)))
    return totals


def buy(c):
    i, expected = c["inputs"], c["expect"]
    b, a, action = i["before"], i["after"], i["action"]
    check(b["seq"], "menu.store", "container", view(b)["kind"])
    previous = inventory(b)
    price = expected.get("price", 0)
    check(
        a["seq"],
        "menu.gold",
        belongings.gold_count(b["possessions"]) - price,
        belongings.gold_count(a["possessions"]),
    )
    changed = []
    for index, step in enumerate(i["steps"]):
        current = inventory(step["after"])
        if current != previous:
            changed.append(index)
        previous = current
    if not price:
        check(a["seq"], "menu.inspect", [], changed)
        return "looked"
    check(a["seq"], "menu.purchase_count", 1, len(changed))
    index = changed[0]
    check(a["seq"], "menu.confirmation", True, index >= 1)
    confirm = i["steps"][index - 1]["after"]
    check(
        confirm["seq"],
        "menu.quote",
        True,
        any(t.get("s") == f"Buy {action['item']} for {price} gold?" for t in confirm["menu_tiles"]),
    )
    click(c, index - 1, action["item"])
    click(c, index, "Yes")
    check(a["seq"], "menu.receipt", {expected["item_id"]: action["count"]}, dict(inventory(a) - inventory(b)))
    return "bought"


def menu(c):
    i = c["inputs"]
    b, a, action = i["before"], i["after"], i["action"]
    kind = action["type"]
    if kind == "buy":
        return buy(c)
    if kind in ("ask", "press"):
        before, after = view(b), view(a)
        check(b["seq"], "menu.dialogue", "dialogue", before["kind"])
        check(a["seq"], "menu.no_progress", before["options"], after["options"])
        check(a["seq"], "menu.identity", b["top_menu"], a["top_menu"])
        if [p["type"] for p in i["prelude"]] == ["ask", "press"]:
            check(a["seq"], "menu.loop", True, all(p["menu"] == b["top_menu"] for p in i["prelude"]))
            check(a["seq"], "menu.no_retry", [], i["steps"])
        return "choice" if kind == "ask" else "completed"
    if c["expect"].get("forbid_progress"):
        check(a["seq"], "menu.terminal", "load_menu", c["observed"]["terminal"])
    if kind == "menu_select":
        session = Playback(c)
        check(b["seq"], "menu.message", "message", view(b)["kind"])
        result = PlaySession._menu_select_then_settle(session, action["option"])
        check(a["seq"], "menu.settle", True, protocol.at_load_menu(i["settlement"]))
        return session.finish(result)
    check(a["seq"], "menu.interrupt", 2, a["mode"])
    if kind == "travel":
        check(a["seq"], "menu.abort", True, protocol.at_load_menu(a))
    else:
        check(a["seq"], "menu.open", 1001, a["top_menu"])
    return "menu_opened"


def repair(c):
    from . import field_repair

    windows = [(j, view(s["after"])) for j, s in enumerate(c["inputs"]["steps"])]
    windows = [(j, m) for j, m in windows if m.get("kind") == "item_selection"]
    seq = c["source"]["seq"]
    check(
        seq, "post.repair_window", True, bool(windows) and all(field_repair._personal(m) for _, m in windows)
    )
    repaired = []
    for (index, m), (nxt, after) in zip(windows, windows[1:], strict=False):
        for row in m["options"]:
            label = row["label"]
            if not field_repair._rows(after, label):
                check(seq, "post.repair_sequence", index + 1, nxt)
                click(c, nxt, label)
                repaired.append((label, field_repair._condition(row)))
    claims = c["observed"]["result"]["repairs"]
    check(seq, "post.repaired", [(r["label"], r["before"]) for r in claims if r["left_list"]], repaired)
    return "complete" if repaired else "no_eligible_gear"


def post(c):
    from .situation_v1 import belief, reflex

    i = c["inputs"]
    b, a, action = i["before"], i["after"], i["action"]
    seq, kind = a["seq"], action["type"]
    prev, curr = (
        belief.SituationState(
            sim_frame=row["world_frame"],
            cell_id=row["cell_id"],
            player=belief.PlayerState(hp=row["hp"], pos=tuple(row["pos"])),
        )
        for row in (b, a)
    )
    curr.active_commitment = reflex.arm_commitment(prev, action)
    verdict = reflex.evaluate_reflex(prev, curr, last_outcome=c["observed"]["stop"])
    check(seq, "post.atomic", False, verdict.continue_reflex)
    if kind == "activate":
        check(seq, "post.door", "DOOR", c["context"]["target"]["type"])
        check(seq, "post.source", c["context"]["target"]["ref"], skills._target_ref(b))
        check(seq, "post.transition", True, bool(a["cell_id"]) and a["cell_id"] != b["cell_id"])
        return "cell_changed"
    if kind == "repair":
        return repair(c)
    item = c["expect"].get("item_id")
    if kind == "wear":

        def equipped(row):
            return sum(1 for t in row["possessions"]["items"] if t["id"] == item and t["equipped"])

        check(seq, "post.equipped", (0, 1), (equipped(b), equipped(a)))
        gear = SimpleNamespace(cur=a, name_of=lambda _, fid: action["item"] if fid == item else None)
        check(seq, "post.live_equipment", True, loot._equipped(gear, action["item"]))
        check(seq, "post.instance", inventory(b)[item], inventory(a)[item])
        check(seq, "post.worn_name", [action["item"]], c["observed"]["result"]["put_on"])
        return "done"
    check(seq, "post.took", c["expect"].get("loot", {}), c["observed"]["result"]["took"])
    check(seq, "post.loot", {item: 1} if item else {}, dict(inventory(a) - inventory(b)))
    if item:
        return "done"
    if action.get("ref"):
        target = c["context"]["target"]
        check(seq, "post.lock_target", action["ref"], target["ref"])
        check(seq, "post.locked", True, bool(target.get("lock_level")))
        check(seq, "post.unopened", ["confirm"], [s["kind"] for s in i["steps"]])
        return "locked"
    check(seq, "post.empty", 0, len(i["steps"]))
    return "nothing_here"


def replay(c, deadline=math.inf):
    validate_trace(c, deadline)
    i = c["inputs"]
    seq = i["after"]["seq"]
    actual = {"walk": walk, "combat": combat, "menu": menu, "post": post}[c["family"]](c)
    check(seq, c["expect"]["invariant"], c["expect"]["allowed"][0], actual)
    check(seq, "post.change", c["observed"]["change"], _change(i["before"], i["after"]))
    if i["steps"]:
        for key, value in i["steps"][-1]["after"].items():
            if value != i["after"][key]:
                raise Divergence(
                    seq,
                    "transport.final." + key,
                    digest(canonical(value)),
                    digest(canonical(i["after"][key])),
                )
    check_time(deadline)


CONTROLS = {
    "walk": ("walk/batch1_neutral_118/6", "walk.cell"),
    "combat": ("combat/batch1_knight_095/141", "combat.retreat_target"),
    "menu": ("menu/batch1_neutral_118/163", "menu.gold"),
    "post": ("post/batch1_neutral_118/250", "post.equipped"),
}


def mutation(c):
    bad = deepcopy(c)
    i = bad["inputs"]
    match c["family"]:
        case "walk":
            i["after"]["cell_id"] = None
        case "combat":
            i["before"]["nearby"].clear()
        case "menu":
            gold = belongings.gold_count(i["before"]["possessions"])
            for t in i["after"]["possessions"]["items"]:
                if t["id"] == "0000000F":
                    t["count"] = gold
        case "post":
            for t in i["after"]["possessions"]["items"]:
                if t["id"] == c["expect"]["item_id"]:
                    t["equipped"] = False
    return bad


def run(args, report, deadline):
    cases, identity = load(args.manifest or DEFAULT, deadline)
    report["corpus_sha256"] = identity
    selected = [
        c
        for c in cases.values()
        if args.suite in ("all", c["family"]) and (args.case is None or args.case == c["id"])
    ]
    require(selected, "unknown case or incompatible suite")
    families = Counter(c["family"] for c in selected)
    report["counts"] = dict(families)
    for c in selected:
        check_time(deadline)
        row = dict(id=c["id"], passed=True, invariant=c["expect"]["invariant"])
        try:
            replay(c, deadline)
        except Divergence as error:
            row.update(passed=False, **error.detail)
        report["cases"].append(row)
        if args.explain:
            print(c["id"], c["expect"]["invariant"], c["expect"]["rationale"])
    for family in families:
        check_time(deadline)
        key, invariant = CONTROLS[family]
        control = dict(id=key, expected=invariant, actual="accepted", passed=False)
        try:
            replay(mutation(cases[key]), deadline)
        except Divergence as error:
            actual = error.detail["invariant"]
            control.update(actual=actual, seq=error.detail["seq"], passed=actual == invariant)
        report["controls"].append(control)
    if len(report["cases"]) != len(selected) or len(report["controls"]) != len(families):
        return 3
    return int(any(not row["passed"] for row in report["cases"] + report["controls"]))


def code_sha():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).parent,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def main(args: argparse.Namespace) -> int:
    start = time.monotonic()
    report = dict(schema=SCHEMA, cases=[], controls=[], counts={}, code_sha=None, corpus_sha256=None)
    output = args.json_out
    try:
        if output:
            protected = {DEFAULT.resolve(), (args.manifest or DEFAULT).resolve()}
            shards = {(p.parent / f"{family}.jsonl").resolve() for p in protected for family in SEEDS}
            if output.resolve() in protected | shards:
                output = None
                raise ValueError("report would overwrite the corpus")
        require(0 < args.deadline_s <= 55, "deadline must be positive and at most 55 s")
        deadline = start + args.deadline_s
        check_time(deadline)
        report["code_sha"] = code_sha()
        status = run(args, report, deadline)
        check_time(deadline)
    except TimeoutError as error:
        report["error"], status = str(error), 3
    except (ValueError, KeyError, TypeError, IndexError, OSError, AttributeError) as error:
        report["error"], status = f"Invalid input: {error}", 2
    except Exception as error:
        report["error"], status = f"Incomplete replay: {error!r}", 3
    for key in ("cases", "controls"):
        rows = report[key]
        report[key + "_passed"] = sum(row["passed"] for row in rows)
        for row in rows:
            if not row["passed"]:
                print(json.dumps(row, sort_keys=True), file=sys.stderr)
    report.update(exit_code=status, elapsed_s=round(time.monotonic() - start, 6))
    if output:
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(canonical(report) + b"\n")
        except OSError as error:
            print(f"Cannot write replay report: {error}", file=sys.stderr)
            return 2
    if "error" in report:
        print(report["error"], file=sys.stderr)
    print(
        f"Replay {report['cases_passed']}/{len(report['cases'])} cases, "
        f"{report['controls_passed']}/{len(report['controls'])} controls, {report['elapsed_s']:.3f}s"
    )
    return status
