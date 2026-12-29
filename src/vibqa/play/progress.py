"""Bounded evidence for retries. A model's explanation is never a progress signal."""

from __future__ import annotations

import math
import re
from collections import Counter, OrderedDict, deque
from typing import Any

from vibqa.compare.ess_diff import SKILL_NAMES
from vibqa.play import agenda, belongings, care
from vibqa.play import protocol as P
from vibqa.play.combat.movement import WalkResult
from vibqa.play.curiosity import Memory
from vibqa.play.danger import EncounterMemory
from vibqa.play.judge import _physical_activate, _sample_valid
from vibqa.play.practice import DevelopmentReview, Practice, picks_spent
from vibqa.play.v3 import quest_notice

_GREETING_WINDOW = 24
_GREETING_NEARBY = 1024


def _picked_loose(rec: dict) -> tuple[str, str] | None:
    """Confirm one manual pickup from the physical activation and the exact inventory change."""
    if not _physical_activate(rec):
        return None
    a, b = rec["before"], rec["after"]
    target = a.get("target") or {}
    if (
        target.get("form_type") not in (20, 27) or a.get("crime_warning") is not False
        or not _sample_valid(a) or not _sample_valid(b) or a.get("mode") != 1 or b.get("mode") != 1
        or not a.get("cell_id") or a["cell_id"] != b.get("cell_id")
    ):
        return None
    ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
    base = P.fmt_id(P.parse_hex_id(target.get("base")))
    delta = belongings.inventory_change(a, b, lambda *_: None)
    items = delta.get("items") or []
    if ref and base and len(items) == 1 and items[0]["id"] == base and items[0]["delta"] == 1:
        return ref, base
    return None


def greeting_gold(rec: dict) -> dict:
    """Change on the physical greeting itself. This is neither a quest verdict nor a promised payment."""
    if not _physical_activate(rec):
        return {}
    a, b = rec["before"], rec["after"]
    target = a.get("target") or {}
    seen = (rec.get("model_obs") or {}).get("target") or {}
    if (
        a.get("mode") != 1 or b.get("mode") != 2 or b.get("top_menu") != 1009
        or not a.get("cell_id") or a["cell_id"] != b.get("cell_id") or target.get("form_type") != 35
        or not seen.get("ref") or seen["ref"] != P.fmt_id(P.parse_hex_id(target.get("ref")))
        or seen.get("dead") is not False or seen.get("type") != "NPC_"
    ):
        return {}
    delta = belongings.inventory_change(a, b, lambda *_: "Gold")
    return next((row for row in delta.get("items", []) if row["id"] == "0000000F"), {})


def failed_plant_approach(rec: dict) -> str | None:
    """A model go_to toward a visible plant that ended without arriving counts as an attempt."""
    action = rec.get("action") or {}
    result = rec.get("result") or {}
    approach = result.get("go_to") if isinstance(result, dict) else result
    if rec.get("actor") != "model" or action.get("type") != "go_to" or not (
            WalkResult.read(approach).failed_approach):
        return None
    ref = P.fmt_id(P.parse_hex_id(action.get("ref")))
    seen = rec.get("model_obs") or {}
    rows = [seen.get("target"), *(seen.get("nearby") or []), *(seen.get("survey") or [])]
    if ref and any(r and r.get("type") == "FLOR" and r.get("ref") == ref for r in rows):
        return ref
    return None


def plant_attempt(rec: dict) -> str | None:
    """Identify delivered input against the same placed plant. No claim of success."""
    before = rec.get("model_obs") or {}
    if (
        (rec.get("action") or {}).get("type") != "activate"
        or (before.get("target") or {}).get("type") != "FLOR"
    ):
        return None
    start, end = rec.get("before") or {}, rec.get("after") or {}
    target = start.get("target") or {}
    ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
    if (
        ref and target.get("form_type") == 31 and ref == before["target"].get("ref")
        and start.get("mode") == end.get("mode") == 1
        and start.get("cell_id") and start.get("cell_id") == end.get("cell_id")
        and end.get("seq", -1) == start.get("seq", -1) + 1
        and end.get("world_frame", 0) > start.get("world_frame", 0)
        and (end.get("delivered") or {}).get("key_down") == 1
        and f"0 key_down 0x{P.KEY_DIK['activate']:02X}" in (rec.get("compiled") or "").splitlines()
    ):
        return ref
    return None


def opened_book(rec: dict) -> str | None:
    """Book base for a matching activation. A menu may already be fading at the first capture."""
    if (rec.get("action") or {}).get("type") != "activate":
        return None
    after = rec.get("after") or {}
    menu = (rec.get("model_obs_after") or {}).get("menu") or {}
    opening = (
        after.get("mode") == 1 and after.get("fade_lock") and after.get("stop_reason") == "menu_opened"
        and (after.get("delivered") or {}).get("key_down") == 1
    )
    target = (rec.get("before") or {}).get("target") or {}
    shown = (rec.get("model_obs") or {}).get("target") or {}
    if (
        (menu.get("kind") == "book" or opening)
        and shown.get("type") == "BOOK" and shown.get("ref") and target.get("form_type") == 21
        and P.fmt_id(P.parse_hex_id(target.get("ref"))) == shown.get("ref")
    ):
        return P.fmt_id(P.parse_hex_id(target.get("base")))
    return None


HELD = 100  # waits of three seconds in one scene, and then it counts as a fault
CLEAR_FRAMES = 120  # two seconds on the move without a wound: this escape works


def _unhurt(rec: dict[str, Any]) -> int | None:
    """Frames of this action when it cost no health, else None."""
    before, after = rec.get("before") or {}, rec.get("after") or {}
    hp, frames = [o.get("hp") for o in (before, after)], [o.get("world_frame") for o in (before, after)]
    if any(not isinstance(v, (int, float)) for v in hp + frames):
        return 0
    return None if hp[1] < hp[0] else max(0, frames[1] - frames[0])


class Progress:
    """Observe short cycles at the same objective, allowing real dialogue and combat to progress."""

    def __init__(self) -> None:
        self.opened: deque[tuple[str, str]] = deque(maxlen=24)
        self._picking: tuple[str, str] | None = None
        self.lock_losses: OrderedDict[tuple[str, str], int] = OrderedDict()
        self.consumable_debits: OrderedDict[str, dict] = OrderedDict()
        self.plants: deque[str] = deque(maxlen=24)
        self.opened_books: set[str] = set()
        self.failed_targets: dict[str, int] = {}
        # Fight memory replayed from the parents: kinds of foe that proved too strong, and the
        # toughest beaten. Shared with PlaySession (too_strong, beaten). DeepSeek v15aw
        # (`20261218_174911_ece1`) restarted beside the ogres that had killed v15aq and died again.
        self.too_strong: dict[str, dict] = {}
        self.beaten: dict[str, dict] = {}
        self.tried_loose: set[str] = set()
        self.picked_loose: set[tuple[str, str]] = set()
        self.practice = Practice()
        self.development = DevelopmentReview()
        self.curiosity = Memory()
        self.agenda = agenda.Agenda()
        self.encounter = EncounterMemory()
        self.access_warnings: dict[str, str] = {}
        self.service_menus: dict[str, frozenset[str]] = {}
        # Trainer ref -> last posted lesson {skill, cost}. AI-251: both models walked back to the
        # same unaffordable trainer up to six times to read the price again.
        self.lesson_prices: dict[str, dict[str, Any]] = {}
        self.gear_full_hp: float | None = None  # HP when a repair list was last seen empty
        self._flight: deque = deque(maxlen=10)  # (outcome, hp) of recent non-attack actions
        self.pinned: list[Any] = []  # where her last tries to get away ended, as long as that is one spot
        self._prices: OrderedDict[tuple[str, str], dict] = OrderedDict()
        self.contacts: deque[dict[str, Any]] = deque(maxlen=24)
        self._answers: deque[tuple[str, tuple[str, ...]]] = deque(maxlen=8)
        self._briefings: dict[str, dict[str, Any]] = {}
        self._recent_notice: str | None = None
        self._notice_age = 0
        self._notice_actions = 0
        self._greeting_age = 0
        self._recent_income: tuple[int, dict] | None = None
        self._greeting_cell: str | None = None
        self._greeting_quest: tuple[Any, Any] | None = None
        self._greetings: deque[tuple[str, str, int]] = deque(maxlen=_GREETING_WINDOW)
        self.recent: deque[dict[str, Any]] = deque(maxlen=12)
        self._physical: deque[dict[str, Any]] = deque(maxlen=10)
        self._lookups = 0
        self._jumps = 0
        self._scene: deque[dict[str, Any]] = deque(maxlen=24)
        self._held = 0
        self.alert: str | None = None
        self.stalled = False

    def remember_answer(
        self, before: dict, after: dict, action: dict, result: dict, heard: list[str],
    ) -> None:
        """Retain actual replies across zero-time queries in the same conversation."""
        if (
            before.get("kind") != "dialogue" or after.get("kind") != "dialogue"
            or not before.get("text") or before["text"] != after.get("text")
        ):
            self._answers.clear()
            return
        if action.get("type") != "menu_select" or result.get("outcome") != "clicked" or not heard:
            return
        options = before.get("options", [])
        label = next((o["label"] for o in options if o.get("i") == action.get("option")), "")
        lines = tuple(line.strip() for line in heard if line.strip())
        if label and sum(o.get("label") == label for o in options) == 1 and lines:
            self._answers.append((label, lines))

    def _record_prices(self, view: dict, menu: dict) -> None:
        if (
            not self.contacts or not menu.get("barter") or menu.get("kind") != "container"
            or menu.get("showing") != "container"
        ):
            return
        contact = self.contacts[-1]
        key, name = contact.get("key"), contact.get("name")
        if not key or key[0] != view.get("cell") or not name or name not in (menu.get("text") or []):
            return
        options = menu.get("options", [])
        if any(row.get("category") == "Potions" for row in options) or (
            "Alchemy" in (menu.get("text") or [])
            and any(row.get("label") == "All items tab" for row in options)
        ):
            # An empty tab or a visible shelf of drinks is weak negative evidence.
            # Keep a remedy spotted on any page of the same visit.
            contact.setdefault("healing_seen", False)
        labels = Counter(str(row.get("label", "")).strip().casefold() for row in options)
        for row in options:
            label, price = row.get("label"), (row.get("stats") or {}).get("value")
            if not isinstance(label, str) or not label.strip() or type(price) is not int or price <= 0:
                continue
            normalized = label.strip().casefold()
            index = key[1], normalized
            ingredient = row.get("category") == "Ingredients" and labels[normalized] == 1
            # Historical quotes only. A menu row never proves remaining stock.
            self._prices[index] = dict(
                item=label, gold_each=price, vendor=name, place=view.get("place") or key[0],
                cell=key[0], category=row.get("category") if labels[normalized] == 1 else None,
                healing=care.restores_health(row.get("effects")),
                ingredient_listing=ingredient, vendor_ref=key[1],
            )
            self._prices.move_to_end(index)
            if self._prices[index]["healing"]:
                contact["healing_seen"] = True
            if len(self._prices) > 256:
                self._prices.popitem(last=False)

    def healing_seen(self, ref: str) -> bool | None:
        return next((
            c["healing_seen"] for c in reversed(self.contacts)
            if c.get("key") and c["key"][1] == ref and "healing_seen" in c
        ), None)

    def checked_shelf(self, cell: str | None, menu: dict) -> dict:
        """Carry a fruitless stock check back to the same speaker's topic menu."""
        if not self.contacts or menu.get("kind") != "dialogue":
            return {}
        contact = self.contacts[-1]
        if (
            contact.get("healing_seen") is False and contact.get("key") and contact["key"][0] == cell
            and (menu.get("text") or [None])[0] == contact.get("name")
            and {"Barter", "Goodbye"} <= {row.get("label") for row in menu.get("options", ())}
        ):
            return {"healing_seen": False, "check": "Already checked this merchant. No remedy seen "
                    "this visit. Goodbye returns to the world."}
        return {}

    def alternative_remedy(self, gold: int) -> dict | None:
        """After an unproductive shop visit, recall a different affordable offer if known."""
        last = next((c for c in reversed(self.contacts) if "healing_seen" in c), None)
        if not last or last["healing_seen"]:
            return None
        offers = [
            row for row in self._prices.values()
            if row["healing"] and row["gold_each"] <= gold
            and self.healing_seen(row["vendor_ref"]) is not False
        ]
        if offers:
            row = min(offers, key=lambda r: r["gold_each"])
            if not re.fullmatch(r"[0-9A-Fa-f]{8}", row["place"]):
                return {
                    **{k: row[k] for k in ("item", "gold_each", "vendor", "place")},
                    "survey": "path to " + row["place"],
                    "check": "Earlier quote. Verify current stock and price before a dangerous job.",
                }
        return None

    def past_prices(self, query: str = "", *, ref: str | None = None) -> list[dict]:
        term = query.strip().casefold()
        matches = [
            quote for (provider, name), quote in self._prices.items()
            if (not ref or provider == ref) and (term in name.casefold() if term else quote["healing"])
        ]
        return [
            {key: row[key] for key in ("item", "gold_each", "vendor", "place")}
            for row in sorted(matches, key=lambda r: r["gold_each"])[:3]
        ]

    def affordable_quote(self, item: str, category: str, gold: int, world, cell: str | None) -> dict:
        """Prefer a previously seen offer in the current region over a cheaper trip elsewhere."""
        region = getattr(world, "region", None)
        local = region(cell) if region and cell else None
        candidates = []
        for row in reversed(self._prices.values()):
            if (
                row.get("category") != category or row["item"].strip().casefold() != item.casefold()
                or row["gold_each"] > gold
            ):
                continue
            area = region(row["cell"]) if region and row.get("cell") else None
            offer = {k: row[k] for k in ("item", "gold_each", "vendor", "place")}
            if area:
                offer["region"] = area
            candidates.append((not (local and area == local), row["gold_each"], offer))
        return min(candidates, key=lambda q: q[:2])[2] if candidates else {}

    def past_ingredient_listings(self, names: set[str]) -> dict[str, dict]:
        """Most recently seen merchant listing per exact name, never a stock assertion."""
        listings = {}
        for quote in reversed(self._prices.values()):
            name = quote["item"].strip().casefold()
            if name in names and name not in listings and quote["ingredient_listing"]:
                listings[name] = {key: quote[key] for key in ("vendor", "vendor_ref", "place", "gold_each")}
        return listings

    def annotate_answers(self, menu: dict | None, possessions: dict | None = None) -> None:
        if not menu or menu.get("kind") not in ("dialogue", "persuasion"):
            return
        self.curiosity.annotate(menu)
        if menu.get("kind") == "persuasion":
            quote = (menu.get("persuasion") or menu.get("wheel") or {}).get("bribe") or {}
            price = quote.get("gold")
            if type(price) is int and price > 0 and (possessions or {}).get("items_complete") is True:
                gold = belongings.gold_count(possessions)
                if gold is not None and gold >= price:
                    quote["gold_if_paid"] = gold - price
            return
        options = menu.get("options", [])
        if self.contacts and (key := self.contacts[-1]["key"]):
            quotes = self.past_prices(ref=key[1])
            if quotes and quotes[0]["vendor"] in (menu.get("text") or []):
                for option in options:
                    if option.get("label") == "Barter":
                        option["past_healing_price"] = quotes[0]
        if not self._answers:
            return
        counts = Counter(o.get("label") for o in options)
        for option in options:
            label = option.get("label")
            replies = [text for key, text in self._answers if key == label]
            if replies and counts[label] == 1:
                option["answered"] = len(replies)
                if label == self._answers[-1][0]:
                    option["last_reply"] = replies[-1][-1][:180]
                    if len(replies) > 1 and replies[-2] == replies[-1]:
                        option["repeated_reply"] = True

    def annotate_searches(self, view: dict[str, Any]) -> None:
        """Count actual openings, without claiming all items were seen or taken."""
        if self._lookups >= 4:
            view["consecutive_lookups"] = self._lookups
        self._annotate_greetings(view)
        if self._recent_income and view.get("mode") == "game":
            when, event = self._recent_income
            if self._greeting_age - when < 12:
                view["recent_greeting_gold"] = event
        target = view.get("target") or {}
        if target.get("type") == "NPC_" and target.get("dead") is False:
            if previous := self.curiosity.contacts.get(target.get("ref")):
                target["past_conversation"] = previous.get("quest_notice") or previous["outcome"]
                if view.get("mode") == "game" and (topic := self.curiosity.repeated_topic(target)):
                    target["repeated_topic"] = topic
        if not (self.opened or self.contacts or self.plants or self.lock_losses) or not view.get("cell"):
            return
        for row in [view.get("target"), *view.get("nearby", []), *view.get("survey", [])]:
            if not row or row.get("static"):
                continue
            if row.get("type") == "FLOR":
                if tries := self.plants.count(row.get("ref")):
                    row["recent_attempts"] = tries
                continue
            if row.get("dead") is False:
                contacts = [c for c in self.contacts if c["key"] == (view["cell"], row.get("ref"))]
                if contacts:
                    row["recent_visits"] = {
                        "dialogues": len(contacts), "barter_opened": sum(c["barter"] for c in contacts)
                    }
                    if len(contacts) >= 3 and row is view.get("target"):
                        # DeepSeek re-asked a Fighters Guild Porter five times for work he never had (AI-251).
                        row["repeat_check"] = (
                            f"{len(contacts)} recent conversations here. Unless something changed since "
                            "(a quest update, a new level, a new day), another one will say the same. "
                            "Try another person, place or activity."
                        )
                continue
            if spent := self.lock_losses.get((view["cell"], row.get("ref"))):
                row["lockpicks_spent"] = spent
            if visits := self.opened.count((view["cell"], row.get("ref"))):
                row["opened_before"] = visits

    def _remember_greeting(self, rec: dict) -> None:
        if rec.get("actor") != "model" or type(rec.get("model_turn")) is not int:
            return
        self._greeting_age += 1
        if gold := greeting_gold(rec):
            self._recent_income = self._greeting_age, {
                "speaker": rec["model_obs"]["target"].get("name"),
                "change": gold["delta"], "balance_then": gold["count"],
            }
        raw_before, raw_after = rec.get("before") or {}, rec.get("after") or {}
        before, after = rec.get("model_obs") or {}, rec.get("model_obs_after") or {}
        cell = after.get("cell")
        quest = raw_after.get("active_quest"), raw_after.get("active_quest_stage")
        quest_before = raw_before.get("active_quest"), raw_before.get("active_quest_stage")
        notices = [*(after.get("heard") or []), *(raw_after.get("hud_since") or [])]
        changed_quest = any(isinstance(s, str) and quest_notice(s) for s in notices) or (
            quest != (None, None) and (quest_before != quest or self._greeting_quest not in (None, quest))
        )
        if changed_quest or (cell and cell != self._greeting_cell):
            self._greetings.clear()
        if cell:
            self._greeting_cell = cell
        if quest != (None, None):
            self._greeting_quest = quest

        if self._greetings:
            for actor in (after.get("target"), *after.get("nearby", [])):
                if actor and (actor.get("dead") is True or actor.get("hostile") is True):
                    self._forget_greeting(actor.get("ref"))

        person = before.get("target") or {}
        target = raw_before.get("target") or {}
        ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
        if (
            changed_quest or not cell or cell != before.get("cell")
            or P.fmt_id(P.parse_hex_id(raw_before.get("cell_id"))) != cell
            or raw_before.get("cell_id") != raw_after.get("cell_id")
            or not _sample_valid(raw_before) or not _sample_valid(raw_after)
            or raw_before.get("mode") != 1 or raw_after.get("mode") != 2 or raw_after.get("top_menu") != 1009
            or not ref or ref != person.get("ref") or target.get("form_type") != 35
            or person.get("type") != "NPC_" or person.get("dead") is not False or person.get("hostile")
            or rec.get("phase") != "play" or not _physical_activate(rec)
        ):
            return
        result = rec["result"]
        delivered = {k: v for k, v in result["delivered"].items() if v}
        if delivered not in ({"key_down": 1, "key_up": 1}, {"key_down": 1, "forced_release": 1}):
            return
        dialogue = result.get("dialogue") or {}
        menu = after.get("menu") or {}
        if (
            menu.get("kind") == "dialogue" and menu.get("options")
            and person.get("name") in (menu.get("text") or [])
        ):
            self._forget_greeting(ref)
            return
        lines = dialogue.get("lines")
        if not isinstance(lines, list):
            return
        line = lines[0].strip() if len(lines) == 1 and isinstance(lines[0], str) else ""
        if lines and any(
            other_ref == ref and other_line != line for other_ref, other_line, _ in self._greetings
        ):
            self._forget_greeting(ref)
        if (
            after.get("mode") == "game" and not menu and dialogue.get("outcome") == "closed"
            and result.get("stop_reason") == "menu_opened" and 0 < len(line) <= 140
            and lines[0] in (after.get("heard") or [])
        ):
            self._greetings.append((ref, line, self._greeting_age))

    def _forget_greeting(self, ref: str | None) -> None:
        self._greetings = deque(
            (row for row in self._greetings if row[0] != ref), maxlen=_GREETING_WINDOW,
        )

    def _annotate_greetings(self, view: dict) -> None:
        if not self._greetings or view.get("mode") != "game" or view.get("cell") != self._greeting_cell:
            return
        target = view.get("target")
        for actor in (target, *view.get("nearby", [])):
            if not actor or actor.get("type") != "NPC_" or actor.get("static"):
                continue
            ref = actor.get("ref")
            if not ref or actor.get("dead") is not False or actor.get("hostile") is True:
                continue
            distance = actor.get("dist")
            if actor is not target and (
                type(distance) not in (int, float) or not 0 <= distance <= _GREETING_NEARBY
            ):
                continue
            recent = [
                line for seen, line, age in self._greetings
                if seen == ref and self._greeting_age - age < _GREETING_WINDOW
            ]
            if len(recent) >= 3:
                view["repeated_greeting"] = {
                    "ref": ref, "name": actor.get("name") or ref, "attempts": len(recent),
                    "reply": recent[-1],
                    "suggestion": "Step aside and let nearby actors continue without activating them. "
                                  "Check the journal or choose other work.",
                }
                return

    def _repeated_instruction(self, view: dict, attempt: dict) -> bool:
        """Tiny bumps against scenery and the same line of speech are not progress."""
        actors = {a[0]: a[1:] for a in attempt["actors"]}
        pos = attempt["pos"]
        if (
            not actors
            or not pos
            or attempt["menu"]
            or view.get("mode") != "game"
            or any(o.get("hostile") and not o.get("dead") for o in view.get("nearby", []))
            or any(a[1] is None for a in actors.values())
        ):
            self._scene.clear()
            return False
        lines = view.get("heard") or []
        self._scene.append(
            dict(
                pos=pos,
                hp=attempt["hp"],
                actors=actors,
                lines=lines,
                move=attempt["action"]["type"] in ("move", "retreat", "go_to", "travel"),
            )
        )
        for n in (24, 12):
            if len(self._scene) < n:
                continue
            rows = list(self._scene)[-n:]
            if (
                sum(bool(r["lines"]) for r in rows) < n // 4
                or len({line for r in rows for line in r["lines"]}) != 1
                or not any(r["move"] for r in rows)
            ):
                continue
            if all(
                r["hp"] == attempt["hp"]
                and math.dist(r["pos"], pos) < 48
                and r["actors"].keys() == actors.keys()
                and all(
                    dead == actors[k][0] and health == actors[k][2] and abs(dist - actors[k][1]) < 48
                    for k, (dead, dist, health) in r["actors"].items()
                )
                for r in rows
            ):
                self.alert = (
                    "The same line keeps repeating and no one has moved far. "
                    "Try to sidestep any obstruction before moving again."
                )
                self.stalled = n == 24
                return True
        return False

    def _remember_briefing(self, rec: dict, continued: str | None = None) -> None:
        """Pair quest notices with actual topic replies, never the model's note or private watch."""
        self._notice_age += 1
        before, after = rec.get("before") or {}, rec.get("after") or {}
        if (
            (rec.get("action") or {}).get("type") not in ("consult", "survey", "plan")
            or before.get("frame") is None or before.get("frame") != after.get("frame")
        ):
            self._notice_actions += 1
        heard = (rec.get("model_obs_after") or {}).get("heard") or []
        notices = {s.strip() for s in heard if isinstance(s, str) and quest_notice(s)}
        if not notices:
            return
        menu = (rec.get("model_obs") or {}).get("menu") or {}
        action, result = rec.get("action") or {}, rec.get("result") or {}
        lines = (result.get("dialogue") or {}).get("lines") or []
        reply = [s for s in lines if s in heard and s.strip() and not quest_notice(s)]
        topics = [r["label"] for r in menu.get("options", []) if r.get("i") == action.get("option")]
        if continued:
            topics = [continued]
        clicked = action.get("type") == "menu_select" and result.get("stop_reason") == "clicked"
        usable = (
            len(notices) == 1 and menu.get("kind") == "dialogue" and menu.get("text")
            and (continued or clicked)
            and len(topics) == 1 and reply
        )
        for notice in sorted(notices):
            prefix, _, title = notice.partition(":")
            key = title.strip().casefold()
            if not key:
                continue
            # The same HUD notification can still be visible when saying goodbye.
            repeated = notice == self._recent_notice and self._notice_actions <= 2
            if not repeated or usable:
                self._briefings.pop(key, None)
                self._recent_notice = notice
                self._notice_age = 0
                self._notice_actions = 0
            if usable:
                self._briefings[key] = {
                    "quest": title.strip(), "speaker": menu["text"][0], "topic": topics[0],
                    "reply": " ".join(reply)[-380:],
                    **({"completed": True} if prefix.casefold() == "quest completed" else {}),
                }

    def recent_briefing(self, *, resume: bool = False) -> dict | None:
        if self._recent_notice and (self._notice_age <= 12 or resume):
            return self._briefings.get(self._recent_notice.partition(":")[2].strip().casefold())
        return None

    def briefings(self, query: str, page: int) -> dict:
        """Quest replies first. A specific search can also recover hours heard without an update."""
        terms = query.casefold().split()
        matches = [
            row for row in reversed(self._briefings.values())
            if all(term in " ".join(v for v in row.values() if isinstance(v, str)).casefold()
                   for term in terms)
        ]
        source = "dialogue heard with a quest notice"
        if terms and not matches and (hours := self.curiosity.hours(query)):
            matches = hours
            source = "Hours mentioned in earlier dialogue on this branch. Verify availability."
        return {
            "outcome": "read", "source": source,
            "count": len(matches), "page": page, "briefings": matches[2 * (page - 1):2 * page],
        }

    def _remember_fight(self, rec: dict[str, Any], ref: str) -> None:
        go = (rec.get("result") or {}).get("go_to") or {}
        key = ref.upper().replace("0X", "")

        def find(obs: dict) -> dict:
            return next((e for e in obs.get("nearby") or ()
                         if str(e.get("ref", "")).upper().replace("0X", "") == key), {})
        raw = find(rec.get("before") or {})
        shown = find(rec.get("model_obs_after") or {}) or find(rec.get("model_obs") or {})
        # AI-321: the shim writes "0x0001E5F6", nearby_raw "0001E5F6"; key memory by one form.
        base, name = P.fmt_id(P.parse_hex_id(raw.get("base"))), shown.get("name") or "creature"
        if not base:
            return
        if (odds := go.get("fight_odds")) and odds.get("verdict") == "drowned":
            return  # not the foe's doing (AI-817)
        if odds and odds.get("no_blow"):
            return  # she never struck it (AI-825)
        if odds:
            self.too_strong[base] = {"name": name, "you_lost": odds.get("you_lost_hp", 0),
                                     "it_lost_pct": odds.get("it_lost_pct", 0)}
        elif go.get("outcome") == "killed" and isinstance(raw.get("hp_base"), (int, float)):
            before, after = (rec.get("before") or {}).get("hp"), (rec.get("after") or {}).get("hp")
            lost = round(max(0.0, before - after)) if isinstance(before, (int, float)) and isinstance(
                after, (int, float)) else 0
            if raw["hp_base"] >= (self.beaten.get(base) or {}).get("hp_base", 0):
                self.beaten[base] = {"name": name, "hp_base": raw["hp_base"], "you_lost": lost}

    def remember_visit(self, rec: dict[str, Any], *, source_session: str | None = None,
                       walks: bool = True) -> None:
        """Replay visible interactions up to a save without carrying over a stalled attempt. `walks`: whether
        its failed walks say anything about the walks of now."""
        action = rec.get("action") or {}
        if source_session is not None and walks and action.get("type") == "go_to" and action.get("ref"):
            # Parents' failed walks; live ones are counted by the walker into the same dict.
            outcome = ((rec.get("result") or {}).get("go_to") or {}).get("outcome")
            if outcome in ("stuck", "arrived_no_target", "locked_door", "out_of_reach"):
                self.failed_targets[action["ref"]] = self.failed_targets.get(action["ref"], 0) + 1
        if source_session is not None and action.get("type") == "attack" and action.get("ref"):
            self._remember_fight(rec, str(action["ref"]))
        a, b = rec.get("before") or {}, rec.get("after") or {}
        if (
            action.get("type") == "press" and action.get("key") == "cast"
            and type(rec.get("seq")) is int and a.get("seq") == rec["seq"]
            and b.get("seq") == rec["seq"] + 1
            and a.get("mode") == b.get("mode") == 1
            and a.get("cell_id") and a["cell_id"] == b.get("cell_id")
            and type(a.get("world_frame")) is int and type(b.get("world_frame")) is int
            and b["world_frame"] > a["world_frame"]
            and all((obs.get("valid") or {}).get(k) is True for obs in (a, b) for k in ("player", "cell"))
            and (b.get("delivered") or {}).get("key_down") == 1
            and f"0 key_down 0x{P.KEY_DIK['cast']:02X}" in (rec.get("compiled") or "").splitlines()
            and (delta := belongings._cast_debit(a, b, lambda *_: None))
        ):
            debit = delta["items"][0]
            fid = debit["id"]
            self.consumable_debits.pop(fid, None)
            self.consumable_debits[fid] = {
                "id": fid, "delta": -1, "count_after_cast": debit["count"],
                "source_session": source_session, "turn": rec.get("turn"), "seq": rec["seq"],
            }
            if len(self.consumable_debits) > 24:
                self.consumable_debits.popitem(last=False)
        menu = (rec.get("model_obs_after") or {}).get("menu") or {}
        before = rec.get("model_obs") or {}
        # An empty repair list proves every item is at full condition until the player is hurt
        # again (gear wears in combat). AI-251 v16r kept returning to hammer practice.
        hp = (rec.get("model_obs_after") or {}).get("hp")
        if menu.get("nothing_to_repair"):
            self.gear_full_hp = hp if isinstance(hp, (int, float)) else float("inf")
        elif self.gear_full_hp is not None and isinstance(hp, (int, float)) and hp < self.gear_full_hp:
            self.gear_full_hp = None
        continued = self.curiosity.observe(rec)
        self.agenda.observe(rec, source_session)
        self._remember_briefing(rec, continued)
        self._remember_greeting(rec)
        self.encounter.remember(rec)
        for key in ("model_obs", "model_obs_after"):
            seen = ((rec.get(key) or {}).get("target") or {})
            ref = seen.get("ref")
            if ref and seen.get("type") in P.ACCESS_WARNING_TYPES:
                if seen.get("crime_warning") is True:
                    self.access_warnings[ref] = seen["type"]
                elif seen.get("crime_warning") is False:
                    self.access_warnings.pop(ref, None)
        if action.get("type") == "activate" and (picked := _picked_loose(rec)):
            self.picked_loose.add(picked)
        if ref := plant_attempt(rec) or failed_plant_approach(rec):
            self.plants.append(ref)
        base = opened_book(rec)
        self.practice.observe(rec, base if base not in self.opened_books else None)
        if base:
            self.opened_books.add(base)
        if action.get("type") == "activate":
            target = before.get("target") or {}
            if target.get("type") in ("ALCH", "MISC") and target.get("ref"):
                self.tried_loose.add(target["ref"])
        if action.get("type") == "activate" and menu.get("kind") == "dialogue":
            person = before.get("target") or {}
            key = None
            if before.get("cell") and person.get("dead") is False and person.get("ref"):
                key = (before["cell"], person["ref"])
                # Ignore greetings, truncated exchanges and interruptions by another
                # speaker. A later visit can reveal different services or hours.
                if (
                    person.get("type") == "NPC_" and person.get("name")
                    and person["name"] in (menu.get("text") or [])
                ):
                    labels = {o.get("label") for o in menu.get("options", [])}
                    if "Goodbye" in labels:
                        self.service_menus[person["ref"]] = frozenset(
                            labels.intersection({"Training", "Barter", "Repair", "Buy spells"})
                        )
            self.contacts.append(dict(key=key, name=person.get("name"), barter=False))
        elif self.contacts and menu.get("barter") and (before.get("menu") or {}).get("kind") == "dialogue":
            self.contacts[-1]["barter"] = True
        if menu.get("kind") == "training" and self.contacts and self.contacts[-1].get("key"):
            lines = menu.get("text") or []
            skills = [s for s in lines if s in SKILL_NAMES]
            costs = [
                int(m[1]) for s in lines if isinstance(s, str) and (m := re.fullmatch(r"Cost: ([1-9]\d*)", s))
            ]
            if len(skills) == 1 and len(costs) == 1:
                self.lesson_prices[self.contacts[-1]["key"][1]] = {"skill": skills[0], "cost": costs[0]}
        self._record_prices(rec.get("model_obs_after") or {}, menu)
        # Retain the aimed container through attempts. Only seeing the contents
        # confirms it opened. Leaving the lock screen for any other reason clears it.
        pending, self._picking = self._picking, None
        cell, target = before.get("cell"), before.get("target") or {}
        kind = menu.get("kind")
        if action.get("type") == "activate" and cell and target.get("ref"):
            if kind == "container":
                self.opened.append((cell, target["ref"]))
                self.lock_losses.pop((cell, target["ref"]), None)
            elif kind == "lockpick" and target.get("type") == "CONT":
                self._picking = (cell, target["ref"])
        elif (
            pending and pending[0] == cell and (before.get("menu") or {}).get("kind") == "lockpick"
            and (rec.get("model_obs_after") or {}).get("cell") == cell
        ):
            spent = picks_spent((rec.get("result") or {}).get("go_to") or {})
            if action.get("type") == "menu_select" and spent:
                self.lock_losses[pending] = self.lock_losses.pop(pending, 0) + spent
                if len(self.lock_losses) > 24:
                    self.lock_losses.popitem(last=False)
            if kind == "lockpick":
                self._picking = pending
            elif kind == "container" and action.get("type") == "menu_select" and not menu.get("barter"):
                self.opened.append(pending)
                self.lock_losses.pop(pending, None)

    # Escape and heal outcomes that mean the attempt did not get the player clear.
    FLIGHT_FAILED = ("danger", "unsafe", "no_option", "hp_drop", "hostile_near", "arrived_no_target")
    FLIGHT_TYPES = (
        "evade", "retreat", "go_to", "move", "travel", "rejoin_path", "heal", "look", "flee", "activate",
    )

    WAYS_OFF = ("evade", "retreat", "go_to", "move", "travel", "rejoin_path", "flee")
    NOT_TRIED = ("refused", "hostile_near", "hp_drop")  # a walk that somebody ended tells nothing
    PINNED, TRIED, HEMMED = 40.0, 45, 3  # units, frames that count as a try, and so many of them

    def _pin(self, action: dict[str, Any], result: dict[str, Any], pos: Any) -> None:
        """batch1_neutral_030 stood between a wall and the open leaf of a gate, with five enemies before it.
        In 169 seconds it tried 60 times to get away and did not move a step (AI-790)."""
        kind, outcome = action["type"], result.get("outcome")
        if kind == "attack" and result.get("swings") or kind in Progress.WAYS_OFF and outcome in (
                "arrived", "cell_changed"):
            self.pinned = []
        elif kind in Progress.WAYS_OFF and pos and outcome not in Progress.NOT_TRIED and (
                result.get("frames") or 0) >= Progress.TRIED:
            self.pinned = [p for p in self.pinned if math.dist(p, pos) <= Progress.PINNED] + [pos]

    def hemmed(self, pos: Any) -> int:
        """How many tries to get away from this very spot have failed, once these are enough to tell."""
        tries = len(self.pinned)
        return tries if tries >= Progress.HEMMED and pos and (
            math.dist(self.pinned[-1], pos) <= Progress.PINNED) else 0

    def _trapped_alert(self, action: dict[str, Any], attempt: dict[str, Any]) -> None:
        """AI-251 v15p and v15q fled Signy at Gweden Farm for 40 turns: locked exits, a basement
        door that looped back, heals refused with her in reach and HP falling all the way. Kept
        across cells, because the loop itself crosses doors."""
        if action["type"] == "attack":
            self._flight.clear()
            return
        if action["type"] not in Progress.FLIGHT_TYPES:
            return  # lookups and menus (a potion drunk) neither help nor hurt the escape
        if attempt["outcome"] == "refused":
            return  # not tried, so it tells nothing
        if (unhurt := attempt.get("unhurt")) is None or unhurt >= CLEAR_FRAMES:
            self._clear = unhurt is not None
        self._flight.append((attempt["outcome"], attempt["hp"]))
        if trapped := self.trapped():
            failed, n, first, last = trapped
            self.alert = (
                f"Trapped: {failed} of your last {n} escape or heal attempts failed "
                f"with a hostile in reach, and HP fell from {first:.0f} to {last:.0f}. Running is "
                "costing HP for nothing. Fight now: attack the pursuer with style guarded."
            )

    def trapped(self) -> tuple[int, int, float, float] | None:
        """(failed, attempts, hp at the first, hp now) while recent escapes keep failing and HP falls.

        AI-317: Haiku v17cs (`20261219_150623_f3eb` t149-t196) read this alert eleven times and kept
        sending evade, retreat and heal while imps and a troll hit it from 135 HP to death; it never
        attacked. The session now refuses further flight while this holds and a hostile is near.

        It is over once a run costs nothing. life_01_036 had four goblins 354 to 1,006 behind it after two
        walks without a scratch, and was told that running does not work (AI-468)."""
        if len(self._flight) < 6 or getattr(self, "_clear", False):
            return None
        failed = sum(1 for outcome, _ in self._flight if outcome in Progress.FLIGHT_FAILED)
        first, last = self._flight[0][1], self._flight[-1][1]
        if (
            failed >= 3 and isinstance(first, (int, float)) and isinstance(last, (int, float))
            and last < 0.85 * first
        ):
            return failed, len(self._flight), first, last
        return None

    def observe(self, rec: dict[str, Any]) -> None:
        self.remember_visit(rec)
        if (rec.get("decision") or {}).get("from") == "idle":
            return  # `rt-play` waits a second for its plan. Five of them ended rt_shara_04 as stalled
        held = bool((rec.get("after") or {}).get("controls_off"))
        self._held = self._held + 1 if held else 0
        if held and rec["action"]["type"] in ("wait", "listen") and self._held <= HELD:
            # The game holds the controls for a scene. In the last one of the main quest a god and a prince
            # fight for minutes. rt_life_45 got there, and counted as stalled after eleven waits (AI-712).
            self.alert, self.stalled = None, False
            return
        view = rec["model_obs_after"]
        action = rec["action"]
        menu = view.get("menu") or {}
        step = (view.get("walkthrough") or {}).get("step")
        position = view.get("pos")
        result = (view.get("last") or {}).get("result") or {}
        route_ref = action.get("ref") if action["type"] == "go_to" else None
        if action["type"] == "travel":
            # The selected option can have a different index after moving.
            for hit in (rec.get("model_obs") or {}).get("survey", []):
                if hit["i"] == action["option"] and not hit.get("static"):
                    route_ref = hit.get("ref")
                    break
        attempt = {
            **({"route_ref": route_ref} if route_ref else {}),
            "turn": rec.get("model_turn"),
            "frame": rec["frame"],
            "action": action,
            "step": step,
            "cell": view.get("cell"),
            "pos": position,
            "hp": view.get("hp"),
            "outcome": result.get("outcome") or view["stop_reason"],
            "target": view.get("target"),
            "blocked_by": result.get("blocked_by"),
            "unhurt": _unhurt(rec),
            "text": (view.get("heard") or menu.get("text") or view.get("hud") or [])[-1:],
            "menu": menu.get("kind"),
        }
        if attempt["outcome"] == "scrolled":
            # Headers and the scroll button index often remain unchanged across different pages.
            attempt["scroll_page"] = tuple(str(o.get("label", "")) for o in menu.get("options", []))
        self.alert = None
        self.stalled = False
        if self.recent:
            previous = self.recent[-1]
            if any(previous[k] != attempt[k] for k in ("step", "cell")):
                self.recent.clear()
                self._scene.clear()
                self._physical.clear()
                self._lookups = 0
        self.recent.append(attempt)
        self._pin(action, result, position)
        self._trapped_alert(action, attempt)
        # The gate stays frozen for research. Repeated identical queries still go
        # through the action loop detector below. Separate physical attempts so
        # alternating a failed walk and a lookup cannot hide the failed walk.
        lookup = action["type"] in ("consult", "survey", "plan") and result.get("frames") == 0
        self._lookups = self._lookups + 1 if lookup else 0
        if self._lookups >= 16:
            self.alert = "Sixteen lookups without acting. Choose an action from the information found."
            self.stalled = True
            return
        # Jumping in place trains Acrobatics with every jump, so a run of jumps is practice,
        # not a failed retry (AI-251 v15f was stopped while earning its last Speed gain).
        # A long run with no other action still ends the session.
        # Casting in place trains the spell's school the same way (AI-251 v15n stalled on Shield casts).
        # Checking skills or effects between practice presses does not end the run.
        jump = action["type"] == "press" and action.get("key") in ("jump", "cast")
        if jump:
            self._jumps += 1
            if self._jumps >= 60:
                self.alert = (
                    "Sixty practice presses in a row. Check the skill's progress and choose another action."
                )
                self.stalled = True
            return
        if not lookup:
            self._jumps = 0
        if not lookup:
            self._physical.append(attempt)

        # A long walk can oscillate between two distant points. Count only consecutive
        # timeouts to the same live destination, with repeated endpoints and unchanged HP.
        if route_ref and position and attempt["outcome"] == "timeout":
            route = []
            for row in reversed(self.recent):
                if (
                    row.get("route_ref") != route_ref
                    or row["outcome"] != "timeout"
                    or row["hp"] != attempt["hp"]
                    or not row["pos"]
                ):
                    break
                if len(route) >= 2 and math.dist(row["pos"], route[len(route) % 2]) >= 240:
                    break
                route.append(row["pos"])
            if len(route) >= 4 and math.dist(route[0], route[1]) > 240:
                self.alert = (
                    f"Repeated route to {route_ref} returns to the same two places. "
                    "Check the destination. Survey exit for onward doors or try a different approach."
                )
                self.stalled = len(route) >= 8
                return

        # Look for an action repeated against the same state. Don't mistake new speech, damage
        # dealt, successive loot rows, or actual movement through an area for a failed retry.
        def key(row: dict[str, Any]) -> tuple:
            a = row["action"]
            return (
                a["type"],
                a.get("ref"),
                a.get("dir"),
                a.get("query"),
                a.get("topic"),
                a.get("page"),
                a.get("key"),
                a.get("option"),
                row["outcome"],
                row["menu"],
                row.get("scroll_page"),
                tuple(row["text"]),
                row["hp"],
                (row["target"] or {}).get("ref"),
            )

        # A scene may also stall while the driver alternates among several actions or targets.
        # Require unchanged position, actor locations, health, no new speech and no active menu.
        attempt["actors"] = [
            (o["ref"], o["dead"], o.get("dist"), o.get("health_pct"))
            for o in view.get("nearby", [])
            if "dead" in o
        ]
        if not lookup and self._repeated_instruction(view, attempt):
            return
        window = self._physical
        if (
            not lookup and len(window) >= 6
            and position
            and all(
                r["pos"]
                and math.dist(position, r["pos"]) < 10
                and not r["menu"]
                and not r["text"]
                and r["hp"] == attempt["hp"]
                and r.get("actors") == attempt["actors"]
                for r in window
            )
        ):
            self.alert = "No movement, new speech or actor changes. Try a different approach."
            self.stalled = len(window) == 10
            return
        if len(self.recent) < 4:
            return
        attempts = Counter(key(row) for row in self.recent)
        repeated = attempts[key(attempt)]
        if (
            repeated < 3
            or not position
            or any(not r["pos"] or math.dist(position, r["pos"]) > 240 for r in self.recent)
        ):
            return
        if action["type"] == "attack" and attempt["outcome"] != "stuck":
            return
        if action["type"] in ("drop", "menu_select") and attempt["outcome"] == "clicked":
            return
        self.alert = f"Same action and result {repeated} times in this area. Change approach."
        self.stalled = repeated >= 5 and len(self.recent) >= 8

    def failure(self, reason: str, objective: dict[str, Any] | None) -> dict[str, Any]:
        return {
            "reason": reason,
            "objective": objective,
            "evidence": [
                {k: v for k, v in row.items() if k not in ("actors", "scroll_page")}
                for row in list(self.recent)[-4:]
            ],
            "next_attempt": (
                "Prepare and heal before this encounter. Change the approach or equipment."
                if reason in ("dead", "load_menu")
                else self.alert or "Try a different target, path or interaction and verify the result."
            ),
        }
