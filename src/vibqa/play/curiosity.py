"""Voluntary exploration. Only this query excludes past contacts and entries."""

from __future__ import annotations

import math
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import town_exploration, vision, world, world_map
from vibqa.play.judge import _physical_activate, _sample_valid
from vibqa.play.v3 import quest_notice


@dataclass
class _Answer:
    text: str
    closed: bool
    count: int
    improved: tuple[int, int] | None = None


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


class Memory:
    """One record per person and interior on this save's ancestry, reconstructed from play turns."""

    def __init__(self) -> None:
        self.visited: dict[str, str] = {}
        self.contacts: dict[str, dict] = {}
        self._speaker: str | None = None
        self._continuing = False
        self._answers: OrderedDict[tuple[str, str], _Answer] = OrderedDict()

    def annotate(self, menu: dict) -> None:
        """Reopening dialogue can hide repeated refusals. Never remove an option."""
        if not self._speaker or (menu.get("text") or [None])[0] != self.contacts[self._speaker]["person"]:
            return
        labels = Counter(o.get("label") for o in menu.get("options", []))
        for row in menu.get("options", []):
            label = row.get("label")
            prior = self._answers.get((self._speaker, label))
            if labels[label] != 1 or not prior:
                continue
            if prior.improved:
                row["disposition_since_reply"] = list(prior.improved)
            elif prior.count >= 2:
                row["same_reply_then_closed" if prior.closed else "same_reply_count"] = prior.count
                row["last_reply"] = prior.text[:150]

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

        action = rec.get("action") or {}
        result = rec.get("result") or {}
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
            if topics:
                self._speaker = ref
        elif self._speaker:
            ref = self._speaker
            contact = self.contacts[ref]
            name = contact["person"]
            if following.get("kind") == "dialogue" and (following.get("text") or [None])[0] != name:
                self._speaker = None
                return
            if end.get("mode") == "game":
                self._speaker = None
            clicked = action.get("type") == "menu_select" and result.get("stop_reason") == "clicked"
            if clicked and (change := _disposition(rec, name, menu, following)):
                # Keep the last topic available across a checkpoint or a reopened conversation.
                answers = [a for (who, _), a in self._answers.items() if who == ref]
                for answer in answers:
                    answer.count = 0
                    answer.improved = None
                if answers and change[1] > change[0]:
                    answers[-1].improved = change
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
            self._continuing = bool(self._speaker and dialogue.get("outcome") == "max_lines")
            old = self._answers.pop((ref, topic), None)
            if not notices and not self._continuing and not continued and len(text) <= 500:
                closed = dialogue.get("outcome") == "closed" and end.get("mode") == "game"
                count = 1 + (old.count if old and (old.text, old.closed) == (text, closed) else 0)
                self._answers[ref, topic] = _Answer(text, closed, count)
                if len(self._answers) > 64:
                    self._answers.popitem(last=False)
        else:
            return
        if len(notices) == 1:
            contact["quest_notice"] = notices.pop()
        return contact.get("topic") if continued else None

    def meeting(self, query: str) -> dict:
        """A prior meeting can fill a schedule gap. Never make it a live sighting."""
        term = query.strip().casefold().removeprefix("path to ").strip()
        if not term.startswith("living "):
            return {}
        name = term.removeprefix("living ").strip()
        hits = [row for row in self.contacts.values() if row["person"].casefold() == name]
        if len(hits) != 1 or not hits[0].get("place"):
            return {}
        return {k: hits[0][k] for k in ("person", "place", "game_clock") if k in hits[0]}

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
        return memory.recall(term, page)
    obs = session.cur
    if obs.get("mode") != 1 or not obs.get("pos") or not _sample_valid(obs):
        return {"outcome": "unavailable", "hint": "Return to the world for nearby leads."}
    people = []
    seen = set()
    for hit in vision._live(session, "npc"):
        name = hit["name"]
        if (
            hit.get("dead") is not False or hit.get("hostile") is not False
            or name == "NPC_" or hit["ref"] in seen or hit["ref"] in memory.contacts
        ):
            continue
        seen.add(hit["ref"])
        people.append(dict(ref=hit["ref"], name=name, dead=False, hostile=False,
                           dist=round(math.dist(obs["pos"][:3], hit["pos"][:3]))))
    # Prefer individually named people over clusters of identically named guards.
    names = Counter(p["name"] for p in people)
    people.sort(key=lambda p: (names[p["name"]] > 1, p["dist"]))
    start = (page - 1) * 3
    return {
        "outcome": "read", "page": page, "people": people[start:start + 3],
        "interiors": town_exploration.interiors(session, set(memory.visited), offset=start),
        "check": "Unasked living locals and unvisited venue leads. Ask about rumors or unusual topics. "
                 "Verify access and safety. No assignment or pay is implied.",
    }
