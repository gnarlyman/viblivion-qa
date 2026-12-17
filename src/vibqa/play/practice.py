"""Branch-local experience between earned saves. Movement, speech and intentions never prove ranks."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path
from typing import NamedTuple

from vibqa.play import advancement, protocol
from vibqa.probe_saves import inventory_count


class _Interval(NamedTuple):
    decisions: int | None = None
    net_gold: int | None = None
    picks: int | None = None


@dataclass
class _Record:
    # One sample per interval between saves, however many actions it contained.
    recent: deque[tuple[int, bool, _Interval]] = field(default_factory=lambda: deque(maxlen=6))
    confidence: int = 0

    def update(self, gained: int, used: bool, interval: _Interval) -> None:
        self.recent.append((gained, used, interval))
        self.confidence = min(3, max(0, self.confidence + (1 if gained or used else -1)))

    def summary(self) -> dict:
        summary = {
            "intervals": len(self.recent),
            "with_progress": sum(1 for gain, used, _ in self.recent if gain or used),
            "ranks_gained": sum(gain for gain, _, _ in self.recent),
        }
        for key, value in (
            ("model_decisions_between_saves", "decisions"), ("net_gold_between_saves", "net_gold"),
            ("lockpicks_spent", "picks"),
        ):
            known = [n for _, _, interval in self.recent if (n := getattr(interval, value)) is not None]
            if known:
                summary[key] = {
                    "measured_intervals": len(known), "unknown_intervals": len(self.recent) - len(known),
                    "total": sum(known),
                }
        return summary


def picks_spent(step: dict) -> int:
    rows = (step.get("inventory_change") or {}).get("items", [])
    return sum(
        -r["delta"] for r in rows if r.get("id") == "0000000A" and type(r.get("delta")) is int
        and r["delta"] < 0
    )


def _activity(rec: dict) -> tuple[str, str] | None:
    """Recognize a performed activity, independent of whether it increased the skill."""
    action, result = rec.get("action") or {}, rec.get("result") or {}
    step = result.get("go_to") or {}
    before = rec.get("model_obs") or {}
    if action.get("type") == "attack" and step.get("block_attempts", 0) > 0:
        return "Block", "guarding in combat"
    if (
        action.get("type") in ("move", "go_to", "travel", "follow")
        and (before.get("body") or {}).get("sneaking") is True
        and (((rec.get("model_obs_after") or {}).get("last") or {}).get("moved") or 0) >= 60
    ):
        return "Sneak", "scouting in sneak mode"
    if action.get("type") != "menu_select" or step.get("outcome") != "clicked":
        return None
    menu = before.get("menu") or {}
    choice = next((o for o in menu.get("options", []) if o.get("i") == action.get("option")), {})
    label = choice.get("label")
    kind, text = menu.get("kind"), menu.get("text", [])
    if kind == "persuasion" and "reaction" in choice and step.get("persuasion_round"):
        return "Speechcraft", "persuading a contact"
    if kind == "lockpick" and label == "Auto Attempt" and (
        picks_spent(step)
        or ((rec.get("model_obs_after") or {}).get("menu") or {}).get("kind") == "container"
    ):
        return "Security", "opening locks"
    if (
        kind == "item_selection" and "Repair" in text and "Repair all" not in text
        and "repair_service" not in menu and "repair_gold" not in (choice.get("stats") or {})
        and type((choice.get("stats") or {}).get("condition")) is int
        and choice["stats"]["condition"] < 100
    ):
        return "Armorer", "repairing damaged gear"
    changes = (step.get("inventory_change") or {}).get("items", [])
    if kind == "alchemy" and label == "Create" and any(row.get("delta", 0) < 0 for row in changes):
        return "Alchemy", "brewing"
    if kind == "training" and label == "Training" and any(
        row.get("id") == "0000000F" and row.get("delta", 0) < 0 for row in changes
    ):
        subjects = set(text).intersection(advancement.SKILL_NAMES)
        if len(subjects) == 1:
            return subjects.pop(), "paid lessons"
    return None


class DevelopmentReview:
    """Periodically compare the driver's decision cost with the last verified skill ranks."""

    def __init__(self):
        self._key = None
        self._last_turn = -1
        self._decisions = 0
        self._recent = deque(maxlen=48)
        self._leads = deque(maxlen=48)

    @staticmethod
    def _ranks(saved: dict):
        ranks = saved.get("skills") or {}
        if (
            saved.get("ready_to_level_up") is False and type(saved.get("level")) is int
            and ranks.keys() == set(advancement.SKILL_NAMES)
            and all(type(r) is int and 0 <= r <= 100 for r in ranks.values())
        ):
            return saved["level"], tuple(ranks[s] for s in advancement.SKILL_NAMES)
        return None

    def observe(self, rec: dict, saved: dict) -> None:
        turn = rec["model_turn"]
        key = self._ranks(saved)
        if key is None or key != self._key or turn != self._last_turn + 1:
            self._recent.clear()
            self._leads.clear()
            self._decisions = 0
        self._key, self._last_turn = key, turn
        if key is None:
            return
        action = rec["action"]
        lookup = ""
        if action["type"] in ("consult", "survey", "plan"):
            topic = action.get("topic", action["type"])
            lookup = " ".join(f"{topic} {action.get('query', '')}".casefold().split())
        timeout = (
            action["type"] in ("go_to", "travel")
            and (rec["result"].get("go_to") or {}).get("outcome") == "timeout"
        )
        gold = [((rec.get(k) or {}).get("watch") or {}).get("i0000000F") for k in ("before", "after")]
        self._recent.append((lookup, timeout, action["type"] == "wait", *gold))
        lead = (rec.get("model_obs") or {}).get("local_training") or {}
        detail = (
            rec["model_obs"].get("cell") if lead.get("scout_near") else lead.get("rank_progress_pct_estimate")
        )
        self._leads.append(self._lead_key(lead.get("skill"), detail, lead.get("maintenance")))
        self._decisions += 1

    @staticmethod
    def _lead_key(skill, detail, maintenance):
        if not maintenance:
            return skill, detail
        # A prior price is a different opportunity from a tool already in the pack.
        # Do not repeat the same suggestion for every point of additional wear.
        gear = tuple(sorted(r["name"] for r in maintenance["worn_at_save"] if not r["enchanted"]))
        return skill, detail, gear, bool(maintenance["repair_hammers"])

    def repeated(self, skill: str, detail: int | str, maintenance: dict | None = None) -> bool:
        return self._leads.count(self._lead_key(skill, detail, maintenance)) >= 2

    def view(self, saved: dict) -> dict:
        # Allow a few decisions to see the review outside menus. Never infer that a
        # job failed from the absence of a rank, or equate a short wait with lost time.
        width = self._recent.maxlen
        if len(self._recent) < width or self._decisions % width >= 5 or self._key != self._ranks(saved):
            return {}
        counts = Counter(row[0] for row in self._recent if row[0])
        timeouts = sum(row[1] for row in self._recent)
        waits = sum(row[2] for row in self._recent)
        frequent = counts.most_common(1)
        # A sequence of different interviews can consume a whole evening too.
        # Allow two windows for useful work that has no signs of repetition.
        if self._decisions < 2 * width and (not frequent or frequent[0][1] < 4) and (
            timeouts < 5 and waits < 10
        ):
            return {}
        out = {
            "decisions": width, "walk_timeouts": timeouts, "short_waits": waits,
            "decisions_without_new_saved_rank": self._decisions,
            "review": "No new saved skill rank. Check partial gains, pay and supplies. "
                      "If progress is slow, note where to resume and switch to work that uses a needed "
                      "skill. Consult opportunities with query compare to reassess your plan.",
        }
        if frequent and frequent[0][1] >= 4:
            out["most_repeated_lookup"] = {"query": frequent[0][0], "count": frequent[0][1]}
        start, end = self._recent[0][3], self._recent[-1][4]
        if type(start) is type(end) is int:
            out["gold_change"] = end - start
        return out


@dataclass
class _Fight:
    """Summarize observations, never infer a kill from an attack command or a driver's note."""

    target: str | None = None
    name: str | None = None
    dead: bool = False
    low: float | None = None
    ambiguous: bool = False

    def observe(self, rec: dict) -> None:
        action = rec.get("action") or {}
        before, after = rec.get("before") or {}, rec.get("after") or {}
        step = (rec.get("result") or {}).get("go_to") or {}
        if action.get("type") == "attack" and (step.get("swings") or step.get("block_attempts")):
            ref = protocol.fmt_id(protocol.parse_hex_id(action.get("ref")))
            if not ref or (self.target and self.target != ref):
                self.ambiguous = True
                return
            if not any(
                o["ref"] == ref and o["type"] in ("NPC_", "CREA") and o["hostile"] == 1 and o["dead"] == 0
                for o in protocol.nearby_raw(before)
            ):
                self.ambiguous = True
                return
            self.target = ref
            for o in (rec.get("model_obs") or {}).get("nearby") or []:
                if o.get("ref") == ref and o.get("name"):
                    self.name = o["name"]
            self.dead = any(
                o["ref"] == ref and o["type"] in ("NPC_", "CREA") and o["dead"] == 1
                for o in protocol.nearby_raw(after)
            )
        if self.target:
            for raw in (before, after):
                cap = (raw.get("possessions") or {}).get("max_hp")
                if type(cap) not in (int, float) or not isfinite(cap) or cap <= 0:
                    continue
                for hp in (raw.get("hp"), (step.get("care") or {}).get("hp_before")):
                    if type(hp) in (int, float) and isfinite(hp) and 0 <= hp <= cap:
                        pct = hp * 100 / cap
                        self.low = min(self.low, pct) if self.low is not None else pct


class _Protection(NamedTuple):
    """A menu can interrupt the cast before the game applies the timed effect."""

    turn: int
    cell: str
    exterior: bool
    spell: str
    school: str
    menu_cost: int | None

    @classmethod
    def attempted(cls, rec: dict) -> _Protection | None:
        offer = (rec.get("model_obs") or {}).get("protection") or {}
        result = (rec.get("result") or {}).get("go_to") or {}
        raw = rec.get("before") or {}
        book = raw.get("possessions") or {}
        fid = offer.get("id")
        if (
            offer.get("action") == "protect" and offer.get("skill") in advancement.SKILL_NAMES
            and fid and offer.get("spell") and offer["spell"] == result.get("spell")
            and result.get("outcome") in ("protected", "cast_unconfirmed")
            and raw.get("cell_id") and book.get("effects_complete") is True
            and book.get("effects_valid") is True and isinstance(book.get("effects"), list)
            and not any(e.get("spell_id") == fid for e in book["effects"])
        ):
            cost = result.get("cost")
            return cls(rec["model_turn"], raw["cell_id"], protocol.is_interior(raw) is False,
                       fid, offer["skill"], cost if type(cost) is int and cost > 0 else None)
        return None


class Practice:
    """Learn associations, skipping ambiguous intervals and all unfinished attempts."""

    def __init__(self) -> None:
        self._pending: set[tuple[str, str]] = set()
        self._protection: _Protection | None = None
        self._shield_costs: dict[str, int] = {}
        self._picks = 0
        self._before: Path | None = None
        self._decisions = 0
        self._last_decision: int | None = None
        self._unknown_decisions = False
        self._results: dict[tuple[str, str], _Record] = defaultdict(_Record)
        self._books: dict[str, tuple[str | None, _Interval]] = {}
        self._fight = _Fight()
        self._recent_fight = {}

    def _observe_protection(self, rec: dict) -> None:
        turn = rec.get("model_turn")
        if rec.get("actor") != "model" or type(turn) is not int:
            self._protection = None
            return
        if (rec.get("action") or {}).get("type") == "protect":
            self._protection = _Protection.attempted(rec)
        if not (pending := self._protection):
            return
        after = rec.get("after") or {}
        book = after.get("possessions") or {}
        if (
            not pending.turn <= turn <= pending.turn + 2
            or not after.get("cell_id") or book.get("selected_spell") != pending.spell
            or (after["cell_id"] != pending.cell and not (
                pending.exterior and protocol.is_interior(after) is False
            ))
        ):
            self._protection = None
            return
        from vibqa.play import combat_magic

        if any(combat_magic.active_shield(book, pending.spell, code) for code in combat_magic.SHIELD_CODES):
            self._pending.add((pending.school, "casting a protective spell"))
            if pending.menu_cost is not None:
                self._shield_costs[pending.spell] = pending.menu_cost
            self._protection = None

    def observe(self, rec: dict, book: str | None = None) -> None:
        turn = rec.get("model_turn")
        if rec.get("actor") == "model" and type(turn) is int and turn >= 0:
            if self._last_decision is not None and turn != self._last_decision + 1:
                self._unknown_decisions = True
            self._last_decision = turn
            self._decisions += 1
        else:
            self._unknown_decisions = True
        self._fight.observe(rec)
        self._observe_protection(rec)
        if book:
            self._pending.add((book, "reading skill books"))
        elif activity := _activity(rec):
            self._pending.add(activity)
            if activity[0] == "Security":
                self._picks += picks_spent(rec["result"]["go_to"])

    def checkpoint(self, save: Path) -> None:
        self._protection = None
        before, self._before = self._before, save
        actions, self._pending = self._pending, set()
        picks, self._picks = self._picks, 0
        decisions, self._decisions = self._decisions, 0
        self._last_decision = None
        unknown_decisions, self._unknown_decisions = self._unknown_decisions, False
        fight, self._fight = self._fight, _Fight()
        measured = fight.dead and not (fight.ambiguous or unknown_decisions) and fight.low is not None
        if not before or not (actions or measured) or before == save:
            return
        # Read only the two saves bracketing observed practice. Never use a note, a
        # skill notice or an editable JSON projection to reinforce a strategy.
        old, new = advancement.snapshot(before), advancement.snapshot(save)
        if (
            not old.get("class_id") or old["class_id"] != new.get("class_id")
            or not old.get("level") or old["level"] != new.get("level")
            or set(old.get("skills", {})) != set(advancement.SKILL_NAMES)
            or old["skills"].keys() != new.get("skills", {}).keys()
        ):
            return
        if measured and all(
            type(a) is type(b) is int and 0 <= a <= b <= 100
            for k, a in old["skills"].items() for b in (new["skills"][k],)
        ):
            self._recent_fight = {
                "level": old["level"], "observed_hostile_defeated": fight.name or fight.target,
                "decisions_between_saves": decisions, "lowest_observed_hp_pct": round(fight.low),
                "ranks_between_saves": {
                    k: new["skills"][k] - a for k, a in old["skills"].items() if new["skills"][k] > a
                },
            }
            a, b = (s.get("skill_advance_count") for s in (old, new))
            if type(a) is type(b) is int and 0 <= a <= b:
                self._recent_fight["major_gains_between_saves"] = b - a
        interval = _Interval()
        if len(actions) == 1:
            # These are whole-interval measurements. Travel, menus and other
            # work may be part of the total. Never assign them to several methods.
            observed = decisions if decisions and not unknown_decisions else None
            try:
                net_gold = inventory_count(save, "0000000F") - inventory_count(before, "0000000F")
            except ValueError:
                net_gold = None
            interval = _Interval(observed, net_gold)
        if any(method == "reading skill books" for _, method in actions):
            if len(actions) != 1:
                return
            base, _ = next(iter(actions))
            changed = [s for s, value in old["skills"].items() if new["skills"][s] != value]
            if not changed:
                self._books[base] = (None, interval)
            elif len(changed) == 1 and new["skills"][changed[0]] == old["skills"][changed[0]] + 1:
                self._books[base] = (changed[0], interval)
            return
        for skill, method in actions:
            if sum(name == skill for name, _ in actions) > 1:
                continue
            a, b = (state.get("skills", {}).get(skill) for state in (old, new))
            if not (type(a) is type(b) is int and 1 <= a <= b <= 100):
                continue
            start, end = (state.get("skill_usage", {}).get(skill) for state in (old, new))
            if a == b and not all(type(n) in (int, float) and isfinite(n) and n >= 0 for n in (start, end)):
                continue
            cost = interval._replace(picks=picks) if skill == "Security" and picks else interval
            self._results[skill, method].update(b - a, a == b and end > start, cost)

    def recent_fight(self) -> dict:
        return self._recent_fight.copy()

    def shield_cost(self, spell: str) -> int | None:
        """Previous menu cost for this confirmed timed effect. Recheck at cast time."""
        return self._shield_costs.get(spell)

    def history(self, training: advancement.Training, skill: str) -> dict:
        history = {}
        for (subject, method), record in self._results.items():
            if subject == skill and record.confidence:
                history[method] = record.summary()
        books = _Record()
        for base, (gain, interval) in self._books.items():
            if training.books.get(base) == skill and gain in (None, skill):
                books.update(int(gain == skill), False, interval)
        if books.confidence:
            history["reading skill books"] = books.summary()
        return history
