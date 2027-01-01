"""What somebody wants to see before a quest goes on, remembered until she has shown it (AI-458).

shara_after_056 was told that Carius has another answer for whoever carries Gelebourne's Journal. She went to
the inn for it. There her quest log said "speak to Carius", and she left without it, twice. The game data know
what he waits for, so it is kept with her record: the goal names it, the list of things near her marks it, and
when it lies free in reach she takes it without a question.

AI-475: the same for gold. Velwyn Benirus sells his manor for 5,000. The journal goes on saying "I should
question him further to see how much he wants for it", and two characters went to him 17 times.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import dialogue_gates, loot, quest_log, quest_spots, skills
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

MOST = 3  # named in the goal


def _rows(session: Any) -> dict[str, dict[str, Any]]:
    """{item: {who, topic}}. Saved with the storage state, so it outlives a session."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("sought", {})
    return world_memory(session).sought


def past(session: Any) -> set[int]:
    """Quests that are over, and quest things she had and has no more: those can only be handed over. Erline
    had taken the amulet, and shara_after_057 was sent to look for it (AI-462)."""
    state = getattr(session, "_stash", None)
    had = state.setdefault("quest_things_had", []) if isinstance(state, dict) else []
    pack = dialogue_gates.carried((getattr(session, "cur", None) or {}).get("possessions"))
    if pack is not None:
        had += [i for i in getattr(session, "quest_items", None) or ()
                if i not in had and P.parse_hex_id(i) in pack]
    return quest_log.over(session) | {P.parse_hex_id(i) for i in had if P.parse_hex_id(i) not in (pack or {})}


def _shows(session: Any, who: str, topic: str) -> tuple | None:
    return session.dialogue_gates.shows(
        who, topic, quest_log.stages_now(session),
        (getattr(session, "dispositions_seen", None) or {}).get(who.casefold()),
        dialogue_gates.carried((session.cur or {}).get("possessions")), past(session))


def note(session: Any, menu: dict[str, Any] | None) -> None:
    """Remember a quest's thing that the person of this talk has an answer for."""
    past(session)  # what she carries now
    gates = getattr(session, "dialogue_gates", None)
    if not menu or menu.get("kind") != "dialogue" or not gates or not (
            who := dialogue_gates._speaker(menu, gates)):
        return
    for option in menu.get("options") or ():
        found = _shows(session, who, topic := str(option.get("label") or ""))
        for form, _ in found[1] if found and not found[0] else ():
            if (item := P.fmt_id(form)) in (getattr(session, "quest_items", None) or ()):
                _rows(session)[item] = {"who": who, "topic": topic}
        reply = gates.price(who, topic, quest_log.stages_now(session))
        quest = (getattr(session, "quest_catalog", None) or {}).get(reply.quest) if reply else None
        if quest and quest.title:
            _prices(session)[quest.title] = {
                "who": who, "gold": reply.gold, "quest": reply.quest, "to": reply.to}


def _prices(session: Any) -> dict[str, dict[str, Any]]:
    """{title of the quest: {who, gold, quest, to}}, kept like the things."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("prices", {})
    return world_memory(session).prices


def price(session: Any, title: str) -> tuple[str, int, int] | None:
    """(who, what they want, what she has) when this quest waits for gold. Until it was paid."""
    rows = _prices(session)
    if not (row := rows.get(title)):
        return None
    if row["quest"] in quest_log.over(session) or row["to"] is not None and (
            quest_log.stages_now(session).get(row["quest"], -1) >= row["to"]):
        del rows[title]
        return None
    pack = dialogue_gates.carried((getattr(session, "cur", None) or {}).get("possessions"))
    return None if pack is None else (row["who"], row["gold"], pack.get(0xF, 0))


def too_dear(session: Any, title: str) -> bool:
    return bool((found := price(session, title)) and found[2] < found[1])


def terms(session: Any, title: str) -> str:
    """What a quest costs to go on, or nothing."""
    if not (found := price(session, title)):
        return ""
    who, gold, purse = found
    return f"{who} wants {gold:,} gold for it, and you carry {purse:,}" + (
        ". Leave it until you have that much." if purse < gold else ".")


def takers(session: Any, title: str) -> str:
    """Who takes any one of several things for this quest, and which of them she has, or nothing.

    The Museum of Oddities takes the Blind Watcher's Eye. batch1_neutral_181 brought the ingredient called
    Watcher's Eye to its curator on five visits, and batch1_good_179 on two. The only answer in the list was
    "Not right now.", and no plan could tell why."""
    gates, stages = getattr(session, "dialogue_gates", None), quest_log.stages_now(session)
    pack = dialogue_gates.carried((getattr(session, "cur", None) or {}).get("possessions"))
    form = next((form for form, name, _ in quest_spots.open_stages(session) if name == title), None)
    if not gates or pack is None or form is None:
        return ""
    gone, found = past(session), {}
    answers = getattr(getattr(getattr(session, "progress", None), "curiosity", None), "_answers", None) or ()
    heard = {topic.casefold() for _, topic in answers}  # handed over, when she has it no more
    for topic, wanted, who in gates.takes(form, stages):
        held = all(pack.get(item, 0) >= n for item, n in wanted)
        left = topic.casefold() not in heard and not any(item in gone for item, _ in wanted)
        if what := dialogue_gates.things(wanted, session.name_of):
            found.setdefault(who, {}).setdefault(topic, {}).update({what: held} if left else {})
    out = []
    for who, topics in found.items():
        ways = {what: held for rows in topics.values() for what, held in rows.items()}
        if len(topics) < 2 or not ways:  # `due` has it when it is one thing
            continue
        name = next(iter(session.world.named_in(who.title())), who.title())
        have = [what for what, held in ways.items() if held]
        out.append(f"{name} takes any of these for it: {'; '.join(ways)}. " + (
            f"You carry {' and '.join(have)}: go and offer it." if have else
            f"You carry none of them, and what is only called much the same does not count. Do not go to "
            f"{name} for this before you have one."))
    return " ".join(out)


def asked_for(session: Any) -> set[str]:
    """Everything that somebody would take for an open quest as it stands now, ordinary goods too.

    Veyra found both rare wines for the master of alchemy and brought them to him. He is a merchant as well:
    what she had no use for was sold to him first, and the wines were among it."""
    gates, stages = getattr(session, "dialogue_gates", None), quest_log.stages_now(session)
    return {P.fmt_id(item) for form, *_ in quest_spots.open_stages(session) if gates
            for _, wanted, _ in gates.takes(form, stages) for item, _ in wanted}


def due(session: Any) -> list[dict[str, Any]]:
    """What is still to be fetched or shown. A row goes when that answer can no longer come."""
    rows, out = _rows(session), []
    if not rows or not getattr(session, "dialogue_gates", None) or dialogue_gates.carried(
            (session.cur or {}).get("possessions")) is None:
        return []
    for item, row in list(rows.items()):
        if (found := _shows(session, row["who"], row["topic"])) is None:
            rows.pop(item)
        elif name := session.name_of(None, item):
            out.append({**row, "item": item, "name": name, "held": found[0]})
    return out


def says(session: Any) -> str:
    """For the goal, or nothing."""
    return "".join(
        f"You carry {r['name']}: ask {r['who']} about {r['topic']}. " if r["held"] else
        f"{r['who']} wants to see {r['name']}, and you do not carry it: survey \"{r['name']}\", take it, "
        f"then ask {r['who']} about {r['topic']}. " for r in due(session)[:MOST])


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """The mark on a quest's thing near her says who waits for it."""
    marked = {r["ref"]: r for r in visible.get("nearby") or () if r.get("quest_item")}
    if not marked or not (rows := {r["item"]: r for r in due(session) if not r["held"]}):
        return
    for r in P.nearby_raw(session.cur):
        if r["ref"] in marked and r["base"] in rows:
            marked[r["ref"]]["quest_item"] = f"not in your pack, and {rows[r['base']]['who']} wants to see it"


def step(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """It lies here and is nobody's: taken, once in a session for each."""
    if seen.get("mode") != "game" or seen.get("stalled") or skills._hostiles(
            session.cur, skills.HOSTILE_NEAR):
        return None
    rows = {r["item"]: r for r in due(session) if not r["held"]}
    tried = world_memory(session).sought_tried
    for r in P.nearby_raw(session.cur) if rows else ():
        if r["base"] in rows and r["dist"] <= loot.REACH and r["ref"] not in tried and (
                r["type"] in loot.NAMED and not loot.someone_elses(session, r["ref"])):
            tried.add(r["ref"])
            row = rows[r["base"]]
            return {"action": {"type": "loot", "ref": r["ref"]},
                    "why": f"{row['who']} wants to see {row['name']}"}
    return None
