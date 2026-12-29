"""Voluntary exploration. Only this query excludes past contacts and entries."""

from __future__ import annotations

import math
import re
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import town_exploration, vision, world, world_map
from vibqa.play.judge import _physical_activate, _sample_valid
from vibqa.play.v3 import quest_notice, quest_popup

_HOUR = re.compile(
    r"\b(?:\d{1,2}(?::\d\d)?\s*(?:[ap]m|in the (?:morning|afternoon|evening)|at night)"
    r"|midnight|noon|dawn|dusk)\b", re.I,
)

ANSWERS = 256  # (person, topic) pairs remembered


@dataclass
class _Answer:
    text: str
    closed: bool
    count: int
    improved: tuple[int, int] | None = None
    repeated_after_gain: tuple[int, int] | None = None


def _disposition(rec: dict, name: str, menu: dict, following: dict) -> tuple[int, int] | None:
    """Compare a completed wheel or a bribe, never a transient wedge or an advertised bonus."""
    before, after = rec.get("before") or {}, rec.get("after") or {}
    result = (rec.get("result") or {}).get("go_to") or {}
    if (
        not before.get("cell_id") or before["cell_id"] != after.get("cell_id")
        or result.get("outcome") != "clicked"
        or any(not _sample_valid(o) or o.get("top_menu") != 1034 for o in (before, after))
        or any(m.get("kind") != "persuasion" or name not in (m.get("text") or []) for m in (menu, following))
    ):
        return None
    end = (following.get("persuasion") or {}).get("disposition")
    if type(end) is not int or not 0 <= end <= 100:
        return None
    if "wheel" in menu:
        change = result.get("persuasion_round") or {}
        start = change.get("start")
        if type(start) is not int or change.get("end") != end or change.get("net") != end - start:
            return None
    else:
        choice = rec["action"].get("option")
        if [o.get("label") for o in menu.get("options", []) if o.get("i") == choice] != ["Bribe"]:
            return None
        start = (menu.get("persuasion") or {}).get("disposition")
    if type(start) is int and 0 <= start <= 100 and start != end:
        return start, end
    return None


def _persuasion_offer(obs: dict, menu: dict, name: str) -> dict | None:
    """Remember the last displayed terms, without the old purse or an inferred result."""
    if (
        obs.get("mode") != 2 or obs.get("top_menu") != 1034 or not _sample_valid(obs)
        or menu.get("kind") != "persuasion" or (menu.get("text") or [None])[0] != name
        or "wheel" in menu or not any(o.get("label") == "Bribe" for o in menu.get("options", []))
    ):
        return None
    offer = menu.get("persuasion") or {}
    bribe = offer.get("bribe") or {}
    price, bonus = bribe.get("gold"), bribe.get("disposition_bonus")
    score, free = offer.get("disposition"), offer.get("free_round")
    if (
        type(score) is int and 0 <= score <= 100 and type(free) is bool
        and type(price) is int and price > 0 and type(bonus) is int and 0 < bonus <= 100
    ):
        return dict(disposition=score, free_round=free, bribe_gold=price, offered_bonus=bonus)
    return None


class Memory:
    """One record per person and interior on this save's ancestry, reconstructed from play turns."""

    def __init__(self) -> None:
        self.visited: dict[str, str] = {}
        self.contacts: dict[str, dict] = {}
        self._speaker: str | None = None
        self._continuing = False
        self._answers: OrderedDict[tuple[str, str], _Answer] = OrderedDict()
        self.choices: set[tuple[str, str]] = set()  # (person, topic) that ended in a choice of hers
        self._hours: OrderedDict[tuple[str, str], dict[str, str]] = OrderedDict()

    def repeated_topic(self, target: dict) -> dict | None:
        """Recall at most one exchange with this exact speaker while outside dialogue."""
        ref = target.get("ref")
        if (
            target.get("type") != "NPC_" or target.get("dead") is not False
            or target.get("hostile") is not False or ref not in self.contacts
            or self.contacts[ref]["person"] != target.get("name")
        ):
            return None
        for (who, topic), answer in reversed(self._answers.items()):
            if who != ref or (who, topic) in self._hours:
                continue
            if answer.repeated_after_gain or answer.count >= 2:
                row = {"topic": topic, "reply": answer.text[:150], "count": answer.count}
                if answer.repeated_after_gain:
                    row["same_reply_after_gain"] = list(answer.repeated_after_gain)
                if prior := self.contacts[ref].get("previous_persuasion"):
                    row["previous_persuasion"] = prior
                return row
        return None

    def annotate(self, menu: dict) -> None:
        """Reopening dialogue can hide repeated refusals. Never remove an option."""
        if not self._speaker or (menu.get("text") or [None])[0] != self.contacts[self._speaker]["person"]:
            return
        if menu.get("kind") == "persuasion":
            offer = menu.get("persuasion") or {}
            for (who, topic), prior in reversed(self._answers.items()):
                pair = prior.repeated_after_gain
                if who == self._speaker and pair and pair[1] == offer.get("disposition"):
                    offer["same_reply_after_gain"] = {
                        "topic": topic, "from": pair[0], "to": pair[1], "reply": prior.text[:150],
                    }
                    bribe = offer.get("bribe")
                    if offer.get("free_round") is False and isinstance(bribe, dict):
                        # AI-258: Orgnolf refused "Investigation" at 54 and again at 59, maxed. The model
                        # declined a 21-gold bribe to 65, the one way left past his threshold.
                        bribe["likely_worth_it"] = (
                            f"{topic} was still refused after disposition rose {pair[0]} to {pair[1]}, and "
                            f"free persuasion is maxed. A bribe is the remaining way to raise it, to "
                            f"{bribe.get('disposition_if_paid')}. If you need this answer and can spare the "
                            f"gold, pay, then ask {topic} again at once."
                        )
                    break
            return
        labels = Counter(o.get("label") for o in menu.get("options", []))
        revisit = False
        for row in menu.get("options", []):
            label = row.get("label")
            if labels[label] == 1:
                # The game greys topics the player has already heard, including
                # some shared topics with another speaker. Mirror that memory
                # from verified replies on this branch so the driver need not
                # rediscover it by clicking every option again.
                prior_rows = [
                    (who, answer) for (who, topic), answer in self._answers.items()
                    if topic.casefold() == label.casefold() and who in self.contacts
                ]
                if prior_rows:
                    speakers = list(dict.fromkeys(
                        self.contacts[who]["person"] for who, _ in prior_rows
                    ))
                    row["already_heard"] = True
                    row["heard_before"] = sum(answer.count for _, answer in prior_rows)
                    row["heard_from"] = speakers
                    if self._speaker in {who for who, _ in prior_rows}:
                        row["heard_from_this_npc"] = True
            prior = self._answers.get((self._speaker, label))
            if labels[label] != 1 or not prior:
                continue
            if prior.improved:
                row["disposition_since_reply"] = list(prior.improved)
                row["last_reply"] = prior.text[:150]
            elif prior.repeated_after_gain or prior.count >= 2 or (prior.closed and prior.count):
                if prior.repeated_after_gain:
                    row["same_reply_after_gain"] = list(prior.repeated_after_gain)
                if prior.count >= 2:
                    row["same_reply_then_closed" if prior.closed else "same_reply_count"] = prior.count
                row["last_reply"] = prior.text[:150]
                if label != "Persuasion" and (self._speaker, label) not in self._hours:
                    revisit = True
        if revisit and labels["Persuasion"] == 1:
            menu["persuasion_option"] = {
                "option": next(o["i"] for o in menu["options"] if o.get("label") == "Persuasion"),
                "check": "If refused, inspect disposition with Persuasion. Start offers a free round "
                         "when available. Disposition can fall. Bribe spends gold. Verify the next reply.",
            }

    def observe(self, rec: dict) -> str | None:
        """Return the verified topic if a long reply continued during this decision."""
        before, after = rec.get("before") or {}, rec.get("after") or {}
        view, end = rec.get("model_obs") or {}, rec.get("model_obs_after") or {}
        for obs, shown in ((before, view), (after, end)):
            cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
            if (
                cell and cell == shown.get("cell") and shown.get("interior") is True
                and shown.get("mode") == "game" and obs.get("mode") == 1 and _sample_valid(obs)
            ):
                self.visited[cell] = shown.get("place") or cell

        news = [s for s in after.get("hud_since") or () if isinstance(s, str) and quest_notice(s)]
        if news or quest_popup(after):
            # A step of the quest in a box of its own. Quill-Weave's "Mountain Lions" had been heard before
            # she was seen with the meat. Marked as heard, onward_try_010 left it out three times.
            self._answers.clear()
        action = rec.get("action") or {}
        result = rec.get("result") or {}
        if action.get("type") in ("ask", "sit"):  # she speaks from her seat too, see `seats._talk`
            self._asked(result.get("go_to") or {}, view, end)
            return None
        dialogue = result.get("dialogue") or {}
        menu, following = view.get("menu") or {}, end.get("menu") or {}
        heard = end.get("heard") or []
        notices = {
            s for s in heard if isinstance(s, str) and quest_notice(s) and s not in (view.get("heard") or [])
        }
        if notices:
            self._answers.clear()
        continued, self._continuing = self._continuing and action.get("type") == "listen", False
        replies = [
            s for s in dialogue.get("lines") or ()
            if isinstance(s, str) and s in heard and s.strip() and not quest_notice(s)
        ]
        if action.get("type") == "activate":
            self._speaker = None
            person = view.get("target") or {}
            target = before.get("target") or {}
            ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
            name = person.get("name")
            if not (
                ref and ref == person.get("ref") and name and target.get("form_type") == 35
                and person.get("type") == "NPC_" and person.get("dead") is False
                and person.get("hostile") is False and _physical_activate(rec)
                and _sample_valid(before) and _sample_valid(after)
                and before.get("mode") == 1 and after.get("mode") == 2 and after.get("top_menu") == 1009
                and before.get("cell_id") and before["cell_id"] == after.get("cell_id")
            ):
                return
            topics = (
                following.get("kind") == "dialogue" and following.get("options")
                and (following.get("text") or [None])[0] == name
            )
            if not topics and not (
                dialogue.get("outcome") == "closed" and end.get("mode") == "game" and replies
            ):
                return
            old = self.contacts.pop(ref, {})
            contact = self.contacts[ref] = {
                "person": name, "place": view.get("place") or view.get("cell"),
                "last_seen_alive": True, "outcome": "topics offered" if topics else "greeting only",
            }
            if view.get("game_clock"):
                contact["game_clock"] = view["game_clock"]
            if old.get("quest_notice"):
                contact["quest_notice"] = old["quest_notice"]
            if old.get("person") == name and old.get("previous_persuasion"):
                contact["previous_persuasion"] = old["previous_persuasion"]
            if topics:
                self._speaker = ref
        elif self._speaker:
            ref = self._speaker
            contact = self.contacts[ref]
            name = contact["person"]
            if following.get("kind") == "dialogue" and (following.get("text") or [None])[0] != name:
                self._speaker = None
                return
            if offer := _persuasion_offer(before, menu, name):
                contact["previous_persuasion"] = offer
            if end.get("mode") == "game":
                self._speaker = None
            clicked = action.get("type") == "menu_select" and result.get("stop_reason") == "clicked"
            if clicked and (change := _disposition(rec, name, menu, following)):
                # Asking about something else need not resolve a topic that ended the conversation.
                answers = [a for (who, _), a in self._answers.items() if who == ref]
                closed = next((a for a in reversed(answers) if a.closed and (a.count or a.improved)), None)
                for answer in answers:
                    answer.count = 0
                    answer.improved = None
                    answer.repeated_after_gain = None
                if answers and change[1] > change[0]:
                    (closed or answers[-1]).improved = change
            if not (
                menu.get("kind") == "dialogue" and (menu.get("text") or [None])[0] == name
                and (continued or clicked)
                and replies
            ):
                return
            text = " ".join(replies)
            if continued:
                topic = contact["topic"]
                # A bounded listen can start on the previous segment's final subtitle.
                if contact["reply"].endswith(replies[0]):
                    replies = replies[1:]
                text = " ".join([contact["reply"], *replies])
            else:
                topics = [o["label"] for o in menu.get("options", []) if o.get("i") == action.get("option")]
                if len(topics) != 1 or topics[0] == "Goodbye":
                    return
                topic = topics[0]
            contact.update(outcome="heard reply", topic=topic, reply=text[-250:])
            # Topic replies can give visiting hours without starting or updating a quest.
            if not continued:
                self._hours.pop((ref, topic), None)
            timed = [line for line in replies if _HOUR.search(line)]
            if timed:
                self._hours[ref, topic] = dict(speaker=name, topic=topic, reply=" ".join(timed)[:320])
                if len(self._hours) > 64:
                    self._hours.popitem(last=False)
            self._continuing = bool(self._speaker and dialogue.get("outcome") == "max_lines")
            old = self._answers.pop((ref, topic), None)
            self.choices.discard((ref, topic))
            rows = following.get("options") or ()
            if self._speaker and following.get("kind") == "dialogue" and len(rows) > 1 and not any(
                    r.get("label") == "Goodbye" for r in rows):
                self.choices.add((ref, topic))  # as in `_asked`
            elif not notices and not self._continuing and not continued and len(text) <= 500:
                closed = dialogue.get("outcome") == "closed" and end.get("mode") == "game"
                same = old and (old.text, old.closed) == (text, closed)
                count = 1 + (old.count if same else 0)
                pair = (old.improved or old.repeated_after_gain) if same else None
                self._answers[ref, topic] = _Answer(text, closed, count, repeated_after_gain=pair)
                if len(self._answers) > ANSWERS:
                    self._answers.popitem(last=False)
        else:
            return
        if len(notices) == 1:
            contact["quest_notice"] = notices.pop()
        return contact.get("topic") if continued else None

    def _asked(self, out: dict, view: dict, end: dict) -> None:
        """Keep what `talk.ask` heard: one turn holds a whole conversation."""
        speaker = out.get("speaker") or {}
        ref, name = speaker.get("ref"), speaker.get("name")
        if not ref or not name:
            return
        if out.get("quest_news"):
            self._answers.clear()  # what people say can change with the journal
        old = self.contacts.pop(ref, {})
        contact = self.contacts[ref] = {
            **old, "person": name, "place": end.get("place") or view.get("place") or view.get("cell"),
            "last_seen_alive": True, "asked": out.get("rules", 1),
            "outcome": "heard reply" if out.get("asked") else old.get("outcome") or "greeting only",
        }
        if view.get("game_clock"):
            contact["game_clock"] = view["game_clock"]
        for row in out.get("asked") or ():
            topic, reply = row["topic"], row.get("reply") or ""
            contact.update(topic=topic, reply=reply[-250:])
            if _HOUR.search(reply):
                self._hours[ref, topic] = dict(speaker=name, topic=topic, reply=reply[:320])
            if row.get("quest_news"):
                contact["quest_notice"] = "Quest news: " + ", ".join(row["quest_news"])
                # The journal moved with this very answer, so there may be another by now. Jiv Hiriel said
                # "not here, come tonight" on Dar-Ma, and that night life_01_033 did not ask him again.
                self._answers.pop((ref, topic), None)
                continue
            self._answers.pop((ref, topic), None)
            self.choices.discard((ref, topic))
            if out.get("outcome") == "choice" and row is out["asked"][-1]:
                # She can decide otherwise the next time. onward_try_037 did not accuse Chanel yet. After that
                # "Accuse" counted as heard: `ask` left it out, and a talk ended before she came to it.
                self.choices.add((ref, topic))
                continue
            self._answers[ref, topic] = _Answer(reply, False, 1)
        while len(self._answers) > ANSWERS:
            self._answers.popitem(last=False)
        while len(self._hours) > 64:
            self._hours.popitem(last=False)
        self._continuing = False
        self._speaker = ref if (end.get("menu") or {}).get("kind") == "dialogue" else None

    def hours(self, query: str) -> list[dict]:
        terms = query.casefold().split()
        return [
            row for row in reversed(self._hours.values())
            if terms and all(word in " ".join(row.values()).casefold() for word in terms)
        ]

    def hours_about(self, name: str) -> dict | None:
        """Only match a named topic. Never infer a subject from the speaker alone."""
        words = set(name.casefold().split())
        for row in reversed(self._hours.values()):
            subject = set(row["topic"].casefold().split())
            if subject and (subject == words or len(subject) >= 2 and subject <= words):
                return row
        return None

    def meeting(self, query: str) -> dict:
        """A prior meeting can fill a schedule gap. Never make it a live sighting."""
        term = query.strip().casefold().removeprefix("path to ").strip()
        if not term.startswith("living "):
            return {}
        name = term.removeprefix("living ").strip()
        hits = [row for row in self.contacts.values() if row["person"].casefold() == name]
        if len(hits) != 1 or not hits[0].get("place"):
            return {}
        keys = ("person", "place", "game_clock", "previous_persuasion")
        return {k: hits[0][k] for k in keys if k in hits[0]}

    def recall(self, term: str, page: int) -> dict:
        rows = [*reversed(self.contacts.values()), *({"entered": n} for n in reversed(self.visited.values()))]
        terms = term.split()
        matches = [
            row for row in rows if all(word in " ".join(map(str, row.values())).casefold() for word in terms)
        ]
        return {
            "outcome": "read", "count": len(matches), "page": page,
            "history": matches[(page - 1) * 4:page * 4],
            "source": "Past visits on this branch. No notice means no observed journal change. "
                      "Return for quests, services or new information.",
        }


def _towns(session, memory: Memory, page: int) -> dict:
    """Compare named service hubs only against stops the open map currently permits."""
    state = world_map._destinations(session.cur)
    if state is None:
        return dict(world_map._OPEN)
    atlas = session.world
    if not isinstance(atlas, world.World):
        return {"outcome": "unavailable"}
    venues = defaultdict(set)
    for provider in atlas._providers:
        if atlas._cells[provider.cell].world is None and (town := atlas._region(provider.cell)):
            venues[town].add(P.fmt_id(provider.cell))
    counts = Counter(name.casefold() for name, _ in state[1])
    stops = [
        name for name, tile in state[1]
        if counts[name.casefold()] == 1 and world_map._access(tile) == "fast_travel"
    ]
    towns = []
    for town, rooms in venues.items():
        if len(rooms) < 2:
            continue
        key = world._words(town)
        options = [s for s in stops if world._words(s) == key or (
            world._words(s).startswith(key + " ") and world._words(s).endswith(" gate")
        )]
        if options:
            towns.append(dict(
                town=town, destination=min(options, key=lambda s: (len(s), s)),
                interiors_seen=len(rooms.intersection(memory.visited)), mapped_service_sites=len(rooms),
            ))
    towns.sort(key=lambda t: (
        t["interiors_seen"] > 0, t["interiors_seen"] - t["mapped_service_sites"], t["town"],
    ))
    return {
        "outcome": "read", "towns": towns[(page - 1) * 4:page * 4], "count": len(towns), "page": page,
        "source": "Current fast travel stops. Coverage counts entries to mapped service interiors only.",
    }


def preview(session: Any) -> dict:
    """Offer one local alternative of each kind when reference work runs out."""
    if session.cur.get("mode") != 1 or any(
        row.get("hostile") and not row.get("dead") for row in session.cur.get("nearby") or ()
    ):
        return {}
    leads = query(session)
    return {
        key: leads[name][0] for key, name in (("person", "people"), ("venue", "interiors")) if leads.get(name)
    }


def query(session: Any, term: str = "", page: int = 1) -> dict:
    memory = session.progress.curiosity
    term = term.strip().casefold()
    if term == "towns":
        return _towns(session, memory, page)
    if term:
        past = memory.recall(term, page)
        atlas, cell = getattr(session, "world", None), (session.cur or {}).get("cell_id")
        here = atlas.region(cell).casefold() if isinstance(atlas, world.World) and cell else ""
        if term != here or page != 1:
            return past
        # 77 of 105 uses named a town, as consult jobs allows. They got their past visits, never a lead.
        fresh = query(session)
        if fresh["outcome"] != "read":
            return past
        return {**fresh, "history": past["history"], "count": past["count"]}
    obs = session.cur
    if obs.get("mode") != 1 or not obs.get("pos") or not _sample_valid(obs):
        return {"outcome": "unavailable", "hint": "Return to the world for nearby leads."}
    people = unasked(session, memory.contacts)
    start = (page - 1) * 3
    return {
        "outcome": "read", "page": page, "people": people[start:start + 3],
        "interiors": town_exploration.interiors(session, set(memory.visited), offset=start),
        "check": "Unasked living locals and unvisited venue leads. Ask about rumors or unusual topics. "
                 "Verify access and safety. No assignment or pay is implied.",
    }


def unasked(session: Any, known: Any) -> list[dict]:
    """Living, friendly people near who are not in `known`."""
    obs = session.cur
    people = []
    seen = set()
    for hit in vision._live(session, "npc"):
        name = hit["name"]
        if (
            hit.get("dead") is not False or hit.get("hostile") is not False
            or name == "NPC_" or hit["ref"] in seen or hit["ref"] in known
        ):
            continue
        seen.add(hit["ref"])
        people.append(dict(ref=hit["ref"], name=name, dead=False, hostile=False,
                           dist=round(math.dist(obs["pos"][:3], hit["pos"][:3]))))
    # Prefer individually named people over clusters of identically named guards.
    names = Counter(p["name"] for p in people)
    people.sort(key=lambda p: (names[p["name"]] > 1, p["dist"]))
    return people
