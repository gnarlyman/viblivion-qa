"""Connect a saved development plan with available resources and possible local lessons."""

from __future__ import annotations

import hashlib
import json
import re
from functools import cache
from pathlib import Path
from typing import Any

from vibqa.play import (
    advancement,
    apparel,
    belongings,
    focus_options,
    housing,
    level_history,
    outings,
    protocol,
    quest_log,
    vision,
    work_history,
)

# Hints describe a use for a skill. They never assert eligibility, ownership or a gain.
_USES = {
    "Armorer": "Repair damaged gear with a repair hammer.",
    "Block": "Use guarded melee against a real threat.",
    "Blunt": "Consider a suitable blunt weapon on a combat job.",
    "Blade": "Consider a suitable blade on a combat job.",
    "Hand To Hand": "An option if disarmed and escape is unsafe.",
    "Heavy Armor": "Wear protective heavy pieces on dangerous work.",
    "Light Armor": "Compare light pieces for protection on dangerous work.",
    "Athletics": "Travel on foot to an undiscovered destination.",
    "Acrobatics": "Clear a necessary obstacle on a journey.",
    "Sneak": "Press sneak to scout occupied areas unseen. Stand up before speaking to people.",
    "Security": "Open a lawful lock that blocks a job or useful loot.",
    "Marksman": "Consider a ranged approach to a hostile encounter.",
    "Alchemy": "Consult alchemy for ingredients to replenish needed potions.",
    "Alteration": "Look for a useful defensive spell before a fight.",
    "Conjuration": "A summoned ally may help when outnumbered.",
    "Destruction": "Consider an appropriate offensive spell in combat.",
    "Illusion": "Light a dark passage or charm a reluctant contact.",
    "Mysticism": "Detect Life can reveal threats before you enter.",
    "Restoration": "Restore lost health after a fight.",
    "Mercantile": "Sell surplus loot or buy needed supplies.",
    "Speechcraft": "Improve disposition when a contact is reluctant to help.",
}


# What raises each skill in play, with no gold spent. A lesson buys one rank; these
# uses keep counting for as long as the player does them (AI-260).
FREE_USES = {
    "Armorer": "Repair your own worn gear with a repair hammer. Each repair counts.",
    "Block": "Hold block while an enemy swings at you. Every hit you block counts.",
    "Blunt": "Land hits on hostile creatures with a blunt weapon.",
    "Blade": "Land hits on hostile creatures with a blade.",
    "Hand To Hand": "Land unarmed hits on hostile creatures.",
    "Heavy Armor": "Take hits while wearing heavy armor. Every hit taken counts.",
    "Light Armor": "Take hits while wearing light armor. Every hit taken counts.",
    "Athletics": "Run and swim on foot between places instead of waiting or fast travel.",
    "Acrobatics": "Jump while you travel on foot.",
    "Sneak": "Move in sneak mode near people or creatures who have not noticed you.",
    "Security": "Pick locks you may legally open, such as dungeon chests.",
    "Marksman": "Hit hostile creatures with arrows.",
    "Alchemy": "Gather ingredients from wild plants and brew potions with your mortar and pestle.",
    "Alteration": "Cast an Alteration spell you know, such as a shield before a fight.",
    "Conjuration": "Summon a creature with a spell you know.",
    "Destruction": "Cast a Destruction spell you know at hostile creatures.",
    "Illusion": "Cast an Illusion spell you know, such as a light.",
    "Mysticism": "Cast a Mysticism spell you know, such as Detect Life.",
    "Restoration": "Cast healing spells you know on yourself after fights.",
    "Mercantile": "Sell loot you do not need to merchants.",
    "Speechcraft": "Use the persuasion wheel with people you talk to.",
}
# Besides combat skills, these are exercised by travel outside town.
_OUTDOORS = {"Athletics", "Acrobatics", "Sneak", "Hand To Hand", "Alchemy"}


def free_practice(session: Any, skill: str) -> dict:
    """A gold-free way to raise one skill, joined to a journal or listed job that exercises it.

    AI-260: with a lesson in sight, both drivers spent their gold on single ranks and then
    searched for more pay, while a held job outside town would have practiced the same skill.
    """
    how = FREE_USES.get(skill)
    if not how:
        return {}
    lead: dict[str, Any] = {"skill": skill, "how": how, "costs_gold": 0}
    catalog = getattr(session, "quest_catalog", None) or {}
    saved = getattr(session, "saved_journal", None)
    done = {name.casefold() for name in getattr(session, "completed_quests", ())}
    held, open_jobs = [], []
    for card in _job_reference()[0]:
        title = card["title"]
        if title.casefold() in done or skill not in _practice_skills(card):
            continue
        if sum(q.title.casefold() == title.casefold() for q in catalog.values()) != 1:
            continue
        status = quest_log.query(catalog, saved, title, updates=getattr(session, "quest_updates", None)) \
            if saved else {"outcome": "not_in_saved_log"}
        row = {k: card[k] for k in ("title", "area", "risk", "payment")}
        if status.get("outcome") == "read":
            held.append(row)
        elif status.get("outcome") == "not_in_saved_log":
            open_jobs.append({**row, "start": card["start"]})
    if held:
        lead["your_jobs"] = held[:2]
    elif open_jobs:
        lead["jobs_to_take"] = open_jobs[:1]
    if skill in _OUTDOORS or skill in _WORK["combat"]:
        lead["outdoors"] = (
            "Travel outside town on foot, on a job or to a mapped site (opportunities query explore). "
            "Roads and ruins bring fights and climbs that practice this for free."
        )
    lead["check"] = (
        "A lesson buys one rank. Practice keeps counting while you work, and the work pays. "
        "Keep gold for healing and gear"
        + (", and carry healing before seeking fights." if skill in _WORK["combat"] else ".")
    )
    return lead


# Paid lessons are for a rich character. A lesson is offered, and may be bought, only when this
# much gold is still left after paying. Below it, skills are raised by use in the field (AI-261).
LESSON_GOLD_RESERVE = 3000


def lesson_reserve(session: Any) -> int:
    return getattr(session, "lesson_gold_reserve", LESSON_GOLD_RESERVE)


def lesson_ok(session: Any, gold: int | None, price: int) -> bool:
    """A lesson keeps the reserve. Unknown gold never qualifies when a reserve applies."""
    reserve = lesson_reserve(session)
    if gold is None:
        return not reserve
    return gold - price >= reserve


def reserve_note(session: Any, skill: str) -> dict:
    """Why a lesson is held back, with the free use of the same skill in its place."""
    reserve = lesson_reserve(session)
    return {
        "lessons_held_back": f"Lessons wait until you keep {reserve} gold after paying. Do not save up for "
                             "one, and do not hunt for gold to afford one.",
        **({"practice_free": how} if (how := FREE_USES.get(skill)) else {}),
    }


def lesson_quote(menu: dict) -> tuple[str, int, int | None] | None:
    """The sole skill, posted cost and gold shown in an open trainer menu."""
    if menu.get("kind") != "training":
        return None
    lines = menu.get("text") or []
    skills = [s for s in lines if s in advancement.SKILL_NAMES]
    costs = [int(m[1]) for s in lines if isinstance(s, str) and (m := re.fullmatch(r"Cost: ([1-9]\d*)", s))]
    gold = [int(m[1]) for s in lines if isinstance(s, str) and (m := re.fullmatch(r"Your Gold: (\d+)", s))]
    if len(skills) != 1 or len(costs) != 1:
        return None
    return skills[0], costs[0], gold[0] if len(gold) == 1 else None


_FIELD_SITE = re.compile(
    r"\b(cave|caves|mine|fort|ruin|ruins|camp|tomb|barrow|grotto|den|lair|ayleid|estate|wilderness)\b", re.I,
)


def _beat_you(session: Any) -> list[tuple[str, str]]:
    """Words naming each kind of foe that proved too strong (too_strong), with its full name."""
    out = []
    for seen in (getattr(session, "too_strong", None) or {}).values():
        name = str(seen.get("name") or "")
        for word in re.findall(r"[a-z]{4,}", name.casefold()):
            out.append((word, name))
    return out


def field_leads(session: Any, skills: set[str]) -> dict:
    """Concrete places to practice fighting skills for free: held jobs and one mapped outdoor site.

    AI-261 v15ai t79-90: with lessons held back, DeepSeek read "Hold block while an enemy swings"
    and still circled the guild hall, because nothing named where to go. Its journal already sent
    it to Fallen Rock Cave (Unfinished Business), a quest outside the job reference.
    """
    fighting = sorted(skills & _WORK["combat"])
    if not fighting:
        return {}
    lead: dict[str, Any] = {"skills": fighting}
    jobs = {}
    for skill in fighting:
        for row in free_practice(session, skill).get("your_jobs", ()):
            jobs.setdefault(row["title"], {k: row[k] for k in ("title", "area", "risk")})
    catalog = getattr(session, "quest_catalog", None)
    saved = getattr(session, "saved_journal", None)
    if catalog and saved:
        done = {name.casefold() for name in getattr(session, "completed_quests", ())}
        recent = quest_log.query(catalog, saved, limit=8, updates=getattr(session, "quest_updates", None))
        for row in recent.get("quests", ()):
            entry = row.get("entry") or ""
            if row["title"].casefold() not in done and row["title"] not in jobs and _FIELD_SITE.search(entry):
                jobs[row["title"]] = {"title": row["title"], "saved_entry": entry[:240]}
    if jobs and (feared := _beat_you(session)):
        # Haiku v17ac (`20261218_181043_5547`) and DeepSeek v15aq/v15aw followed Legacy Lost to
        # Weatherleah, a quest to clear out ogres, and died to them at level 5 with no potion.
        for job in jobs.values():
            text = f"{job['title']} {job.get('saved_entry', '')} {job.get('risk', '')}".casefold()
            if hit := next((name for word, name in feared if re.search(rf"\b{re.escape(word)}", text)), None):
                job["deferred"] = (
                    f"This job pits you against foes like the {hit} that already beat you. "
                    "Leave it until you are stronger, carry healing potions, or bring a better way to fight."
                )
        jobs = dict(sorted(jobs.items(), key=lambda kv: "deferred" in kv[1]))
    if jobs:
        lead["held_jobs"] = list(jobs.values())[:3]
        # v15aj t41: the held jobs named first were ogres and an armed gang, and the agent
        # stayed in town. The road to a held job is the gentle option: wildlife fights on the
        # way practice Block and armor, and the trip also trains Athletics.
        cell = (session.cur or {}).get("cell_id")
        world = getattr(session, "world", None)
        here = " ".join(
            str(fn(cell) or "") for name in ("region", "place") if cell and (fn := getattr(world, name, None))
        ).casefold()
        away = [
            job["area"] for job in jobs.values()
            if here.strip() and job.get("area") and job["area"].casefold() not in here
            and "deferred" not in job
        ]
        if away:
            lead["walk_the_road"] = (
                f"Walk on foot to {away[0]} for your job there, not fast travel. Creatures on the road "
                "attack lone travellers: block their hits, then finish them. Each blocked hit counts."
            )
    sites = outings.query(session).get("outings") or []
    # A site with mapped creatures near the entry gives fights; an empty one gives none.
    if site := next((s for s in sites if s.get("mapped_spawns_near_entry")), None):
        lead["nearby_site"] = site
    if len(lead) == 1:
        return {}
    # v17o: Haiku went out with no potion and died to a boar once its magicka ran dry.
    if not belongings.emergency_potion(
        (session.cur or {}).get("possessions") or {}, getattr(session, "magic", None)
    ):
        lead["before_you_go"] = (
            "You carry no healing potion. Brew one from ingredients (consult alchemy) or loot one "
            "before seeking fights; a heal spell alone fails once magicka runs out."
        )
    catalog = getattr(session, "apparel", None)
    ranks = (getattr(session, "saved_stats", None) or {}).get("skills") or {}
    if catalog and (gear := apparel.gaps(catalog, (session.cur or {}).get("possessions") or {}, ranks)):
        lead["gear"] = gear  # AI-264: dress for the fight before looking for one
    lead["check"] = (
        "These skills only rise in real fights, and lessons are held back. Staying in town will not "
        "raise them. Start small: walk the road, fight what attacks you, and retreat when hurt. "
        "Take on a held job when ready. Carry healing and wear your armor."
    )
    return lead


def lesson_alternative(session: Any, menu: dict) -> dict:
    """In an open trainer menu, set the posted price beside the free way to practice the same skill."""
    if not (quote := lesson_quote(menu)) or not (lead := free_practice(session, quote[0])):
        return {}
    skill, cost, gold = quote
    lead = {"lesson_cost": cost, **lead}
    if gold is not None:
        lead["gold_after_lesson"] = gold - cost
    if not lesson_ok(session, gold, cost):
        lead["lesson_allowed"] = False
        lead["keep_in_reserve"] = lesson_reserve(session)
        lead["check"] = (
            f"Buying this lesson would leave less than {lesson_reserve(session)} gold, the reserve kept for "
            "emergencies, so Training is refused. Exit and practice the skill by use: " + lead["how"]
        )
    return lead


def _trainers(session: Any, obs: dict, skills: set[str]) -> dict:
    """Closest observed living, non-hostile provider for each relevant skill."""
    providers = getattr(session.world, "providers", {})
    found = {}
    for obj in protocol.nearby_raw(obs):
        if obj["type"] != "NPC_" or obj["dead"] != 0 or obj["hostile"] != 0:
            continue
        data = providers.get(obj["ref"])
        if not data or not obj["base"] or obj["base"] != data["base"]:
            continue
        if vision.last_service(session, obj["ref"], "Training") is False:
            continue
        for service in data["offers"]:
            skill = service.removeprefix("Trainer ")
            if skill in skills and service != skill and skill not in found:
                found[skill] = {
                    "ref": obj["ref"], "name": session.name_of(obj["ref"], obj["base"]) or "NPC",
                    "dead": False, "hostile": False, "distance_xy": round(obj["dist"]),
                }
    return found


def _books(session: Any, obs: dict, skills: set[str]) -> dict:
    """Loaded copies to read in place, including owned books."""
    if not session.training.books:
        return {}
    opened = getattr(getattr(session, "progress", None), "opened_books", ())
    found = {}
    for obj in protocol.nearby_raw(obs):
        skill = session.training.books.get(obj["base"])
        if (
            obj["type"] != "BOOK" or skill not in skills or skill in found or obj["base"] in opened
        ):
            continue
        found[skill] = {
            "ref": obj["ref"], "name": session.name_of(obj["ref"], obj["base"]) or "Book",
            "distance_xy": round(obj["dist"]),
            "check": "Read in place even if owned. Exit without taking. "
                     "Check the next save for a rank gain.",
        }
    return found


def _planning(visible: dict) -> bool:
    plan = visible.get("last_checkpoint") or {}
    result = (visible.get("last") or {}).get("result") or {}
    return bool(
        visible.get("mode") == "game"
        and (plan.get("minor_ranks_needed_at_least") or any(plan.get("ranks_to_plus_4", {}).values()))
        and not any(visible.get(key) for key in ("injury", "pursuit", "stalled"))
        and result.get("outcome") != "hazard_near"
        and not any(o.get("hostile") and not o.get("dead") for o in visible.get("nearby", []))
    )


@cache
def _job_reference() -> tuple[list[dict[str, str]], dict[str, str]]:
    path = Path(__file__).with_name("walkthroughs") / "jobs.json"
    raw = path.read_bytes()
    return json.loads(raw), {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest()}


def reference_sources() -> dict[str, str]:
    """Fingerprint the same cached bytes that subsequent consults will use."""
    sources = (_job_reference()[1], work_history.reference()[1], level_history.reference()[1])
    return {source["file"]: source["sha256"] for source in sources if source}


def job_passage(query: str, passage: dict | None) -> dict | None:
    """Use an explicit job title ahead of a partial guide hit, or a unique phrase on a miss."""
    term = " ".join(query.casefold().split())
    if not term:
        return passage
    cards, source = _job_reference()
    hits = [i for i, card in enumerate(cards) if re.search(
        r"(?<!\w)" + re.escape(card["title"].casefold()) + r"(?!\w)", term,
    )]
    if not hits and not passage and len(term) >= 4:
        phrase = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
        hits = [i for i, card in enumerate(cards)
                if phrase.search(card["start"]) or phrase.search(card.get("details", ""))]
    if len(hits) != 1:
        return passage
    index = hits[0]
    card = cards[index]
    heading = card["title"] + "."
    if passage and passage["instruction"].casefold().startswith(heading.casefold()):
        return passage
    parts = [heading, card["area"] + ".", card["start"], card["payment"], card["risk"]]
    if details := card.get("details"):
        parts.append(details)
    return {
        "instruction": " ".join(parts),
        "query": query, "reason": "requested", "source": source, "page": index + 1, "total": len(cards),
    }


_TIME_WORD = re.compile(r"\b(?:\d{1,2}(?::\d\d)?\s*[ap]m|midnight|noon|dawn|dusk)\b", re.I)


def wait_preview(menu: dict, note: str, completed: list[str]) -> dict:
    """Show where the actual slider would land. A named job can supply relevant hours."""
    if menu.get("kind") != "sleep_wait" or not any(
        o.get("label") in ("Wait", "Rest") for o in menu.get("options", [])
    ):
        return {}
    lines = menu.get("text", [])
    spans = [int(m[1]) for text in lines if (m := re.fullmatch(r"(\d{1,2}) hours?", text))]
    clocks = [m for text in lines if (m := re.search(r"\b(1[0-2]|[1-9]):([0-5]\d) (am|pm)$", text, re.I))]
    if len(spans) != 1 or not 1 <= spans[0] <= 24 or len(clocks) != 1:
        return {}
    hour, minute, period = clocks[0].groups()
    end = int(hour) % 12 + (12 if period.lower() == "pm" else 0) + spans[0]
    preview = {"if_confirmed": f"{end % 24:02d}:{minute}", "next_day": end >= 24}
    done = {name.casefold() for name in completed}
    matches = [
        card for card in _job_reference()[0]
        if card["title"].casefold() not in done
        and re.search(r"(?<!\w)" + re.escape(card["title"]) + r"(?!\w)", note, re.I)
    ]
    if len(matches) == 1:
        card = matches[0]
        reference = card["start"] + " " + card.get("details", "")
        times = [s for s in re.split(r"(?<=[.!?])\s+", reference) if _TIME_WORD.search(s)]
        if times:
            preview["guide_schedule"] = " ".join([card["title"] + ".", *times[:3]])[:360]
    return preview


_WORK = {
    "scouting": {"Sneak"},
    "combat": {"Blade", "Blunt", "Block", "Light Armor", "Heavy Armor", "Marksman",
               "Destruction", "Restoration", "Alteration", "Conjuration"},
    "equipment upkeep": {"Armorer"},
    "persuasion": {"Speechcraft", "Illusion"},
    "exploration": {"Athletics"},
}


def _work_needs(session: Any) -> set[str]:
    focus = getattr(session, "training_focus", ())
    saved = getattr(session, "saved_stats", {})
    training = getattr(session, "training", None)
    if not (focus and saved and training):
        return set()
    plan = advancement.training_progress(saved, focus=focus, training=training)
    return {s for group in plan.get("minor_skills_for_focus", {}).values() for s in group}


def _practice_skills(card: dict) -> set[str]:
    return {
        skill for tag in card.get("activities", "").split(", ")
        for skill in _WORK.get(tag, ())
    }


def ongoing_work(session: Any) -> dict:
    """Find a journal lead that could exercise minor skills for multiple open attributes."""
    saved = getattr(session, "saved_journal", None)
    catalog = getattr(session, "quest_catalog", None)
    if not saved or not catalog or not (needs := _work_needs(session)):
        return {}
    titles = {catalog[f].title.casefold() for f, _, _ in saved.entries
              if f in catalog and f not in saved.done}
    titles.difference_update(name.casefold() for name in session.completed_quests)
    leads = []
    for card in _job_reference()[0]:
        title = card["title"].casefold()
        if title not in titles or sum(q.title.casefold() == title for q in catalog.values()) != 1:
            continue
        overlap = needs & _practice_skills(card)
        groups = {
            attr: sorted(overlap.intersection(skills))
            for attr, skills in advancement._GOVERNED_SKILLS.items() if overlap.intersection(skills)
        }
        if len(groups) < 2:
            continue
        if "combat" in card.get("activities", "").split(", ") and not belongings.emergency_potion(
            session.cur.get("possessions") or {}, getattr(session, "magic", None),
        ):
            continue
        evidence = quest_log.query(catalog, saved, title, updates=getattr(session, "quest_updates", None))
        if evidence["outcome"] != "read" or not (entry := evidence["quests"][0].get("entry")):
            continue
        leads.append({
            **{k: card[k] for k in ("title", "area", "start", "risk", "payment")},
            "saved_entry": entry[:240], "possible_minor_practice": groups,
            "check": "Check the current stage, gear and supplies. These are possible uses across the "
                     "whole job. Verify gains at saves and reconsider before the next commitment.",
        })
    if not leads:
        return {}
    leads.sort(key=lambda row: -len(row["possible_minor_practice"]))
    if len(leads) > 1:
        leads[0]["alternative"] = {
            k: leads[1][k] for k in ("title", "area", "possible_minor_practice", "risk", "payment")
        }
    return leads[0]


def other_work(session: Any, visible: dict) -> dict:
    """Surface one recent journal lead that uses a missing minor skill during a stalled inquiry."""
    repeat = visible.get("repeated_greeting") or {}
    name = (repeat.get("name") or "").strip().casefold()
    if (
        not name or repeat.get("attempts", 0) < 3 or not _planning(visible)
        or visible.get("pending_checkpoint") or not getattr(session, "saved_journal", None)
    ):
        return {}
    needs = _work_needs(session)
    if not needs:
        return {}
    recent = quest_log.query(
        session.quest_catalog, session.saved_journal, limit=8,
        updates=getattr(session, "quest_updates", None),
    )
    if recent.get("outcome") != "read":
        return {}
    done = {q.casefold() for q in session.completed_quests}
    cards = {c["title"].casefold(): c for c in _job_reference()[0]}
    choices = []
    for row in recent["quests"]:
        title = row["title"].casefold()
        card = cards.get(title)
        entry = row.get("entry")
        if (
            not entry or not card or title in done or row.get("pending_checkpoint")
            or name in entry.casefold() or any(name in v.casefold() for v in card.values())
            or sum(q.title.casefold() == title for q in session.quest_catalog.values()) != 1
        ):
            continue
        if overlap := sorted(needs & _practice_skills(card)):
            choices.append({
                "title": card["title"], "last_saved_entry": entry[:260],
                "possible_minor_practice": overlap, "risk": card["risk"],
                "check": "The same greeting keeps closing. Note where to resume. Consider other work "
                         "until something changes. Check the guide, supplies and journal before committing.",
            })
    return max(choices, key=lambda row: len(row["possible_minor_practice"]), default={})


def assignment_start(title: str, completed: list[str]) -> dict[str, str]:
    """A missing journal entry permits asking for work. It does not establish availability."""
    name = title.strip().casefold()
    if name in {q.casefold() for q in completed}:
        return {}
    matches = [row["start"] for row in _job_reference()[0] if row["title"].casefold() == name]
    return {"how_to_inquire": matches[0]} if len(matches) == 1 else {}


def route_check(session: Any, view: dict, *, arrival: bool = False) -> dict:
    """A planned destination can also name an assignment the driver has yet to accept."""
    if (
        not getattr(session, "saved_journal", None) or not getattr(session, "note", "")
        or view.get("guide_check") or view.get("injury") or view.get("pursuit")
        or any(actor.get("hostile") and not actor.get("dead") for actor in view.get("nearby", ()))
    ):
        return {}
    last = view.get("last") or {}
    result = last.get("result") or {}
    if last.get("action") == "survey":
        destination = re.sub(r"^path to\s+", "", view.get("survey_query") or "", flags=re.I)
    elif result.get("topic") == "destinations":
        destination = (result.get("route") or {}).get("target")
    elif arrival:
        destination = view.get("place")
    else:
        return {}
    if not destination:
        return {}
    name = destination.strip().casefold().removeprefix("the ")
    if not name or not re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", session.note.casefold()):
        return {}
    titles = [
        q.title for q in session.quest_catalog.values() if q.title.casefold().removeprefix("the ") == name
    ]
    if len(titles) != 1 or not (lead := assignment_start(titles[0], session.completed_quests)):
        return {}
    evidence = quest_log.query(
        session.quest_catalog, session.saved_journal, titles[0],
        updates=getattr(session, "quest_updates", None),
    )
    if evidence["outcome"] != "not_in_saved_log":
        return {}
    return {
        "quest": titles[0], "source": evidence["source"], **lead,
        "warning": "No saved assignment for this destination. Check the job offer before travelling "
                   "for a contract. You can still explore independently.",
    }


def _income_option(session: Any, needs: set[str], shown: set[str]) -> dict:
    """Prefer early pay, then work payable on completion, without requiring a fight."""
    if not needs or not getattr(session, "saved_journal", None):
        return {}
    gap = belongings.healing_shortage(
        (session.cur or {}).get("possessions") or {}, getattr(session, "magic", None)
    )
    if not gap or gap.get("free_sources") or not (quotes := session.progress.past_prices()):
        return {}
    short = quotes[0]["gold_each"] - gap["gold"]
    if short <= 0:
        return {}
    done = {name.casefold() for name in session.completed_quests}
    candidates = []
    for card in _job_reference()[0]:
        title = card["title"]
        early = int(card.get("early_noncombat_gold", "0")) >= short
        pay = int(card.get("early_noncombat_gold" if early else "completion_noncombat_gold", "0"))
        if pay < short or title.casefold() in done:
            continue
        if sum(q.title.casefold() == title.casefold() for q in session.quest_catalog.values()) != 1:
            continue
        status = quest_log.query(
            session.quest_catalog, session.saved_journal, title,
            updates=getattr(session, "quest_updates", None),
        )
        if status["outcome"] != "not_in_saved_log":
            continue
        practice = sorted(_practice_skills(card) & needs)
        candidates.append((early, len(practice), title in shown, pay, title, card, practice))
    if not candidates:
        return {}
    early, _, listed, _, _, card, practice = max(candidates, key=lambda choice: choice[:5])
    if listed:
        return {}
    key = "early_income_option" if early else "completion_income_option"
    return {key: {
        **{k: card[k] for k in ("title", "area", "start", "risk", "payment")},
        "possible_minor_practice": practice, "short_of_previous_healing_quote": short,
        "check": (
            "Early pay without required combat could cover the gap. Verify access, pay and stock."
            if early else "No required fight. Payment depends on finishing and the outcome. "
            "Compare travel and time to payment. Verify pay and stock."
        ),
    }}


_LEVEL_REQ = re.compile(r"\bLevel\s+(\d+)\s+or higher", re.I)
_OFFER_REQ = re.compile(r"\bOffer\s+([^.]+?)\s+at the\s+(?:Shrine|Shine)", re.I)
_CARRY_REQ = re.compile(r"\bcarrying\s+([^.,]+)", re.I)
_TIME_WIN = re.compile(r"\b((?:at dawn|between midnight)[^.]*)", re.I)
_GOLD_PRICE = re.compile(r"\b(\d{3,6})\s+gold\b", re.I)
_HOUSE_BUY_TITLE = re.compile(r"^buy(?:ing)?\s+a\s+house\s+in\s+", re.I)
_MAGES_STAFF_FORM = 0x34E14  # MG08MagesStaff ("A Mage's Staff")
_ARCANE_UNI_FORMS = frozenset({
    0x3564F, 0x35F28, 0x36300, 0x395F, 0x3960, 0x3961, 0xC039, 0xC03A, 0xC03B, 0xC03C, 0xA78CE,
})
_DARK_BROTHERHOOD_FACTION = "0002F872"
_THIEVES_GUILD_FACTION = "00024164"
_PENALTY_TITLES = frozenset({
    "blood price",
    "mages guild suspension",
    "mages guild second suspension",
    "cast out of the thieves guild",
    "expelled from the fighters guild",
})
_PENALTY_PREFIXES = ("expelled from", "cast out of")


_DAEDRIC_WAIT_COUNT = 14


def _arena_ready(session: Any) -> bool:
    stats = getattr(session, "saved_stats", None) or {}
    level = stats.get("level") or 1
    if level < 5:
        return False
    poss = (getattr(session, "cur", None) or {}).get("possessions") or {}
    magic = getattr(session, "magic", None)
    if belongings.emergency_potion(poss, magic):
        return True
    if magic and any(
        "restore health" in str((magic.describe(protocol.fmt_id(protocol.parse_hex_id(s.get("id")))) or {})
                                .get("name", "")).casefold()
        or "heal " in str((magic.describe(protocol.fmt_id(protocol.parse_hex_id(s.get("id")))) or {})
                          .get("name", "")).casefold()
        for s in poss.get("spells") or ()
    ):
        return True
    return False


def _adjusted_arena(session: Any, card: dict[str, Any]) -> dict[str, Any]:
    if card["title"].casefold() != "the arena" or not _arena_ready(session):
        return card
    return {
        **card,
        "risk": "Locked one-on-one duel: healing potions and heal spells keep you up at level 5+. "
                "Wear the Arena raiment and enter at full health.",
    }


def _daedric_details(entry: dict[str, Any]) -> tuple[int, str, str]:
    """(min_level, offering_text, time_window) parsed from a Daedric walkthrough entry."""
    start = entry.get("start", "")
    level_match = _LEVEL_REQ.search(start)
    min_level = int(level_match.group(1)) if level_match else 1
    first_do = " ".join(s.get("do", "") for s in entry.get("steps", ())[:2])
    offer = ""
    if m := _OFFER_REQ.search(first_do):
        offer = m.group(1).strip()
    elif m := _CARRY_REQ.search(first_do):
        offer = m.group(1).strip()
    elif "personality 20" in start.casefold():
        offer = "Personality 20 or less"
    elif "no offering" in first_do.casefold():
        offer = "No offering"
    win = ""
    if m := _TIME_WIN.search(first_do):
        win = m.group(1).strip()
        if "carrying " in win:
            win = win.split("carrying ", 1)[0].strip()
    return min_level, offer, win


def quest_leads(session: Any, *, query: str = "", limit: int | None = None) -> list[dict[str, Any]]:
    """Synthesize alignment/level/skill/gold-aware unstarted leads from all `quest_guide` entries."""
    from vibqa.play import alignment, quest_guide

    stats = getattr(session, "saved_stats", None) or {}
    level = int(stats.get("level") or 1)
    raw_ranks = stats.get("skills") or {}
    ranks = {str(k).casefold(): int(v) for k, v in raw_ranks.items() if isinstance(v, (int, float))}
    factions = stats.get("faction_ranks") or {}
    in_db = factions.get(_DARK_BROTHERHOOD_FACTION, -1) >= 0
    in_tg = factions.get(_THIEVES_GUILD_FACTION, -1) >= 0
    poss = (getattr(session, "cur", None) or {}).get("possessions") or {}
    gold = belongings.gold_count(poss) or 0
    align = alignment.of(session)
    region = ""
    world = getattr(session, "world", None)
    cell = (getattr(session, "cur", None) or {}).get("cell_id")
    if world and cell and hasattr(world, "region"):
        region = str(world.region(cell) or "").casefold()

    closed = quest_log.over(session)
    open_forms = set(quest_log.stages_now(session))
    done_titles = {str(name).casefold() for name in getattr(session, "completed_quests", None) or ()}
    updates = getattr(session, "quest_updates", None)
    active_titles = (done_titles
                     | {str(t).casefold() for t in getattr(updates, "pending", None) or ()}
                     | {str(t).casefold() for t in getattr(updates, "live", None) or ()})
    catalog = getattr(session, "quest_catalog", None) or {}
    for form in closed | open_forms:
        if q := catalog.get(form):
            active_titles.add(q.title.casefold())

    mg08_done = _MAGES_STAFF_FORM in closed
    daedric_done = sum(
        1 for e in quest_guide.entries()
        if e["line"] == "Daedric" and e["title"] != "Hermaeus Mora"
        and (quest_guide.resolve_form(session, e) in closed or e["title"].casefold() in done_titles)
    )
    term = " ".join(query.casefold().split())
    out: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for entry in quest_guide.entries():
        title = entry["title"]
        key = title.casefold()
        if key in seen_titles or key in active_titles:
            continue
        form = quest_guide.resolve_form(session, entry)
        if form in closed or form in open_forms or quest_guide.beyond(session, entry):
            continue
        if alignment.refuses(session, title):
            continue
        if key in _PENALTY_TITLES or key.startswith(_PENALTY_PREFIXES):
            continue
        line = entry["line"]
        if line == "Dark Brotherhood":
            if align.moral != "evil":
                continue
            if title != "A Knife in the Dark" and not in_db:
                continue
        elif line == "Thieves Guild":
            if align.law == "lawful":
                continue
            if title not in {"Finding the Thieves Guild", "May the Best Thief Win"} and not in_tg:
                continue
        places = entry.get("places") or ()
        area = places[0] if places else line
        start = entry.get("start", "")
        risk = entry["watch"][0] if entry.get("watch") and isinstance(entry["watch"][0], str) else ""
        payment = entry.get("reward", "")
        priority = 3
        extra: dict[str, Any] = {}

        if title == "A Knife in the Dark":
            if align.moral != "evil":
                continue
            start = ("Evil initiation: commit an unseen murder, then sleep in a safe bed so Lucien "
                     "Lachance appears with a contract. " + start)
            priority = 0
        elif title == "Finding the Thieves Guild":
            if align.law == "lawful":
                continue
            stealth = ranks.get("sneak", 0) >= 35
            if align.law != "chaotic" and align.moral != "evil" and not stealth:
                continue
            start = ("Raise an Imperial City beggar's disposition to 70+, ask about \"Gray Fox\", "
                     "and meet Armand Christophe in the Garden of Dareloth at midnight. " + start)
            priority = 0
        elif line == "Mages Guild" and form in _ARCANE_UNI_FORMS:
            if not mg08_done:
                continue
            start = ("Arcane University: speak to Raminus Polus or Hannibal Traven at the "
                     "Arch-Mage's Tower Council Chambers about \"Advancement\" and \"Tasks\". " + start)
            priority = 0
        elif line == "Mages Guild" and form == _MAGES_STAFF_FORM:
            priority = 1
        elif line == "Arena":
            priority = 1
            if _arena_ready(session):
                risk = ("Locked one-on-one duel: healing potions and heal spells keep you up at "
                        "level 5+. Wear the Arena raiment and enter at full health.")
        elif line == "Daedric":
            min_level, offering, window = _daedric_details(entry)
            if level < min_level:
                continue
            if title == "Hermaeus Mora" and daedric_done < _DAEDRIC_WAIT_COUNT:
                continue
            extra["min_level"] = min_level
            if offering:
                extra["offering"] = offering
            if window:
                extra["time_window"] = window
            prep = ", ".join(p for p in (
                f"requires level {min_level}",
                f"offering: {offering}" if offering else "",
                f"window: {window}" if window else "",
            ) if p)
            if prep:
                start = f"({prep}) {start}"
            priority = 1
        elif line == "Training":
            skill_name = title.removesuffix(" Training")
            if ranks.get(skill_name.casefold(), 0) < 70:
                continue
            extra["skill"] = skill_name
            priority = 1
        elif line == "Houses" and _HOUSE_BUY_TITLE.search(title):
            if housing.status(session):
                continue  # one house is enough
            price_text = start + " " + " ".join(s.get("do", "") for s in entry.get("steps", ())[:1])
            if m := _GOLD_PRICE.search(price_text):
                price = int(m.group(1))
                if gold < 2 * price:
                    continue
                extra["price"] = price
            priority = 2
        elif line == "Houses":
            continue  # Rosethorn upgrades wait until the house itself is owned

        card: dict[str, Any] = {
            "title": title, "line": line, "area": area, "start": start,
            "risk": risk or "Verify risks and requirements before committing.",
            "payment": payment or "See quest guide.", "source": "quest_guide",
            "priority": priority, **extra,
        }
        if term:
            hay = " ".join((
                title, line, area, start, risk, payment,
                " ".join(entry.get("people") or ()),
                " ".join(places),
                " ".join(entry.get("things") or ()),
            )).casefold()
            if term not in hay:
                continue
        seen_titles.add(key)
        out.append(card)
    out.sort(key=lambda c: (
        c["area"].casefold() != region if region else True,
        c["priority"],
        c["line"],
        c["title"],
    ))
    return out[:limit] if limit is not None else out


def jobs(session: Any, query: str = "", page: int = 1) -> dict:
    """Search reviewed reference material. Only the player's own evidence indicates progress."""
    from vibqa.play import alignment

    region = session.world.region(session.cur.get("cell_id")).casefold() if session.world else ""
    completed = {name.casefold() for name in session.completed_quests}
    term = " ".join(query.casefold().split())
    needs = _work_needs(session)
    cards = [_adjusted_arena(session, c) for c in _job_reference()[0]]
    # AI-291: a job finished on an earlier branch is not in completed_quests; the save says so.
    finished = [
        card["title"] for card in cards if card["title"].casefold() not in completed
        and quest_log.finished(
            getattr(session, "quest_catalog", None) or {}, getattr(session, "saved_journal", None),
            card["title"],
        )
    ]
    completed.update(title.casefold() for title in finished)
    exact_title = any(card["title"].casefold() == term for card in cards)
    available = [
        card for card in cards if card["title"].casefold() not in completed
        and not alignment.refuses(session, card["title"])
        and (not exact_title or card["title"].casefold() == term)
    ]
    practice = {card["title"]: _practice_skills(card) for card in available}
    fits = {title: sorted(skills & needs) for title, skills in practice.items()}
    subject = set(advancement._GOVERNED_SKILLS.get(term.title(), ()))
    subject.update(skill for skill in advancement.SKILL_NAMES if skill.casefold() == term)
    matches = [
        card for card in available if any(term in value.casefold() for value in card.values())
        or practice[card["title"]] & subject
    ]
    matches.sort(key=lambda card: (card["area"].casefold() != region, -len(fits[card["title"]])))
    curated_titles = {c["title"].casefold() for c in cards}
    extra_leads = [
        lead for lead in quest_leads(session, query=query)
        if lead["title"].casefold() not in curated_titles and lead["title"].casefold() not in completed
        and (not exact_title or lead["title"].casefold() == term)
    ]
    combined = [*matches, *extra_leads]
    agenda = getattr(getattr(session, "progress", None), "agenda", None)
    rows = []
    for card in combined[(page - 1) * 3:page * 3]:
        title = card["title"]
        status = "unknown"
        if sum(q.title.casefold() == title.casefold() for q in session.quest_catalog.values()) == 1:
            check = quest_log.query(
                session.quest_catalog, session.saved_journal, title,
                updates=getattr(session, "quest_updates", None),
            )
            if check["outcome"] == "read":
                status = check["quests"][0].get("entry", "in_saved_log")
            elif check["outcome"] in ("not_in_saved_log", "pending_checkpoint"):
                status = check["outcome"]
        row = {k: card[k] for k in ("title", "area", "start", "risk", "payment") if k in card}
        for opt_key in ("line", "offering", "time_window", "min_level", "skill", "price"):
            if opt_key in card:
                row[opt_key] = card[opt_key]
        if agenda and (priority := agenda.lower_priority(title)):
            row["your_plan"] = priority
        if needs and title in fits:
            row["possible_minor_practice"] = fits[title]
        if subject and title in practice:
            row["matching_skills"] = sorted(subject & practice[title])
        if card.get("details") or card.get("source") == "quest_guide":
            row["guide_query"] = title
        if prior := work_history.examples(session, title):
            row["previous_save_intervals"] = prior
        rows.append({**row, "journal": status})
    local_review = (
        term == region and not exact_title and any("your_plan" in row for row in rows)
    )
    compare_work = (not term or local_review) and page == 1 and getattr(session, "training_focus", ())
    result = {
        "source": "Paid work reference with last saved journal. Verify availability and pay in person.",
        "outcome": "read" if rows else "no_match", "jobs": rows,
        "page": page, "more": page * 3 < len(combined),
        **(field_option(session) if compare_work else {}),
    }
    done_here = [
        card["title"] for card in cards if card["title"] in finished and (
            not term or term in card["title"].casefold() or term == card["area"].casefold()
            or card["area"].casefold() == region
        )
    ]
    if done_here:
        result["already_finished"] = done_here[:6]
        result["finished_note"] = (
            "Your saved journal shows these jobs finished and paid. Their givers have no more of this "
            "work for you: do not ask again. Take a listed job, another town's, or field work."
        )
    unlisted = region and term in ("", region) and not any(
        card["area"].casefold() == region for card in available
    )
    if unlisted and (term or page == 1) and (getattr(session, "goal", {}) or {}).get("self_directed"):
        excluded = completed | {card["title"].casefold() for card in cards}
        if updates := getattr(session, "quest_updates", None):
            excluded.update(updates.pending)
        leads = quest_log.local_leads(session.quest_catalog, session.saved_journal, region, excluded, page)
        if leads:
            result["possible_leads"] = leads
    if unlisted and page == 1:
        result["local_search"] = (
            "No local listing left in this reference. To discover other work here, consult curiosity "
            "for locals you haven't asked and venues you haven't entered."
        )
    if any("previous_save_intervals" in row for row in rows):
        result["history_check"] = (
            "Earlier runs at your level and class. Totals between saves with journal changes include "
            "other work. An unfinished interval gives no final payout or completion time. "
            "Weigh the time and resources against your current needs."
        )
    area_search = unlisted or any(term == card["area"].casefold() for card in available)
    if needs and page == 1 and (not term or area_search):
        if getattr(session, "goal", {}).get("self_directed") and belongings.healing_shortage(
            (session.cur or {}).get("possessions") or {}, getattr(session, "magic", None)
        ):
            result.update(guild_goods(session))
        # Preserve the requested local list and offer at most one unlisted alternative.
        titles = {row["title"] for row in rows}
        best = max((len(fits.get(t, ())) for t in titles), default=0)
        alternatives = [
            card for card in available if card["area"].casefold() != (term or region)
            and card["title"] not in titles and len(fits[card["title"]]) >= max(1, best)
        ]
        income = _income_option(session, needs, titles)
        result.update(income)
        if alternatives and not income and not (unlisted and term):
            other = max(alternatives, key=lambda card: len(fits[card["title"]]))
            result["compare_elsewhere"] = {
                **{k: other[k] for k in ("title", "area", "start", "risk")},
                "possible_minor_practice": fits[other["title"]],
            }
    if not rows and page == 1 and term and "local_search" not in result:
        result["search_check"] = (
            "No listing matches in this reference. Other opportunities may exist. Try jobs without a "
            "filter, curiosity for local leads or trade for spare goods and buyers."
        )
    if not rows and page == 1:
        _repeat_empty_search(session, term, available, result)
    if needs and rows:
        result["practice_check"] = (
            "Conditional on tactics and gear. An empty list means no clear practice for your "
            "missing minor skills. Verify access, supplies and actual gains."
        )
    return result


_WORK_TOPICS = {"contracts", "duties", "advancement", "recommendation", "bounty", "work", "job", "jobs"}
_PLAIN_TOPICS = {"goodbye", "persuasion", "rumors", "training", "barter", "repair", "spells", "recharge",
                 "directions", "services", "latest rumors", "buy a house in town"}
# Every town is a dialogue topic of its own; a town name matches job text without meaning work there.
_TOWN_TOPICS = {"anvil", "bravil", "bruma", "cheydinhal", "chorrol", "kvatch", "leyawiin", "skingrad",
                "imperial city", "weye", "pell's gate", "aleswell", "hackdirt", "water's edge",
                "fighters guild", "mages guild", "thieves guild", "dark brotherhood"}


def _moving_topics(session: Any, menu: dict) -> None:
    """Mark the topics whose answer, by the game's own conditions, moves or starts a quest on now. The game
    shows them lit up. Goodbye names them: a confession heard under another topic had looked like the end."""
    from vibqa.play import alignment, quest_guide, quest_log

    gates, saved = getattr(session, "dialogue_gates", None), getattr(session, "saved_journal", None)
    catalog, speaker = getattr(session, "quest_catalog", None) or {}, (menu.get("text") or [None])[0]
    bye = next((r for r in menu.get("options", ()) if r.get("label") == "Goodbye"), None)
    has_moves = bool(getattr(gates, "moves", None))
    has_starts = bool(getattr(gates, "starts", None))
    if (not has_moves and not has_starts) or bye is None or not isinstance(speaker, str):
        return
    done = {name.casefold() for name in getattr(session, "completed_quests", ())}
    done |= set(getattr(getattr(session, "quest_updates", None), "pending", ()))  # the save is behind
    done_forms = quest_log.over(session) | {f for f, q in catalog.items() if q.title.casefold() in done}
    stages = ({f: s for f, s in quest_log.stages(saved).items()
               if f in catalog and catalog[f].title.casefold() not in done} if saved is not None else {})
    first = []
    for row in menu["options"]:
        label = str(row.get("label") or "")
        if row.get("heard_from_this_npc") or label.casefold() in _PLAIN_TOPICS:
            continue
        found = gates.moves_to(speaker, label, stages) if (has_moves and saved is not None) else None
        if found is not None:
            quest, then = found
            for key in ("already_heard", "heard_before", "heard_from"):
                row.pop(key, None)  # others said something else
            row["moves_quest"] = catalog[quest].title
            if ways := quest_guide.parting(quest, stages[quest], then):
                row["commits_you"] = "One of the ways, and no way back: " + " Or: ".join(ways)
            else:
                first.append(label)
            continue
        if has_starts and hasattr(gates, "starts_all"):
            for quest in gates.starts_all(speaker, label, stages, done_forms):
                if quest in catalog and not alignment.refuses(session, catalog[quest].title):
                    for key in ("already_heard", "heard_before", "heard_from"):
                        row.pop(key, None)
                    row["moves_quest"] = catalog[quest].title
                    first.append(label)
                    break
    if first:
        bye["ask_first"] = first


def annotate_work_topics(session: Any, menu: dict | None) -> None:
    """Mark unheard dialogue topics that likely lead to paid work or an open quest (AI-251 v13)."""
    if not menu or menu.get("kind") != "dialogue":
        return
    _moving_topics(session, menu)
    completed = {name.casefold() for name in getattr(session, "completed_quests", ())}
    cards = [c for c in _job_reference()[0] if c["title"].casefold() not in completed]
    catalog = getattr(session, "quest_catalog", None) or {}
    open_titles = {q.title.casefold(): q.title for q in catalog.values()} if catalog else {}
    for row in menu.get("options", ()):
        label = " ".join(str(row.get("label") or "").split())
        key = label.casefold()
        if not key or key in _PLAIN_TOPICS or key in _TOWN_TOPICS or row.get("heard_from_this_npc") or (
                row.get("moves_quest")):
            continue
        if key in _WORK_TOPICS:
            row["work_topic"] = "guild or paid work"
            continue
        if row.get("already_heard"):
            continue  # a shared topic heard from anyone repeats the same lead
        match = next((
            c["title"] for c in cards if key == c["title"].casefold() or (
                len(key) >= 5 and re.search(rf"\b{re.escape(key)}\b",
                                            f"{c['start']} {c.get('details', '')}", re.IGNORECASE)
            )
        ), None)
        if match:
            row["work_topic"] = match
        elif key in open_titles and key not in completed:
            row["work_topic"] = open_titles[key]


def _repeat_empty_search(session: Any, term: str, available: list[dict], result: dict) -> None:
    """Point a repeated empty search at the towns that do list work, instead of the same answer."""
    seen = getattr(session, "_empty_job_searches", None)
    if not isinstance(seen, dict):
        seen = {}
        try:
            session._empty_job_searches = seen
        except AttributeError:
            return
    seen[term] = seen.get(term, 0) + 1
    if seen[term] < 2:
        return
    areas = sorted({card["area"] for card in available if card["area"].casefold() != term})
    result["repeat_check"] = (
        f"Searched {seen[term]} times with the same empty result; asking again will not change it. "
        + (f"Listed work is elsewhere: {', '.join(areas)}. Search jobs with one of these areas or no "
           "filter, then fast_travel if a job fits, " if areas else "")
        + "or spend the time on free practice, gathering or brewing instead."
    )


def guild_goods(session: Any) -> dict:
    """Offer one possible source of goods, independently of quests or seller stock."""
    hits = vision.trade_goods(session)
    if not hits:
        return {}
    first = hits[0]
    return {"possible_trade_goods": {
        "area": first.get("cell_name") or "loaded area", "name": first["name"],
        "base_value": first["base_value"], "survey": "trade goods",
        "check": "Saved faction rank matches. Check access, live permission and a buyer's actual offer.",
    }}


def field_option(session: Any) -> dict:
    """Show a concrete alternative to a long job when comparing plans or reviewing a dry spell."""
    leads = outings.query(session)
    if not leads:
        return {}
    return {
        "scouting_option": {
            **leads["outings"][0],
            "check": "Mapped site. Scout for supplies or saleable loot. Check threats, ownership, "
                     "healing and retreat first. See opportunities query explore for alternatives.",
        }
    }


def empty_shelf(progress, menu: dict) -> dict:
    """An empty category is easy to mistake for an unselected tab in a textual menu."""
    barter = menu.get("barter") or {}
    labels = {row.get("label") for row in menu.get("options", ())}
    side = menu.get("showing")
    selling = side == "inventory"
    switch = "Show container contents" if selling else "Show your inventory"
    if (
        menu.get("kind") != "container" or side not in ("container", "inventory")
        or type(barter.get("your_gold")) is not int
        or not {"All items tab", switch, "Exit"} <= labels
    ):
        return {}
    tabs = ("Weapons", "Armor and clothing", "Alchemy", "Miscellaneous")
    if labels - {"All items tab", switch, "Exit", "Haggle", *(t + " tab" for t in tabs)}:
        return {}
    aliases = {"Apparel": "Armor and clothing", "Misc": "Miscellaneous"}
    titles = {aliases.get(t, t) for t in (menu.get("text") or [])}
    selected = [t for t in tabs if t in titles and t + " tab" not in labels]
    if len(selected) != 1:
        return {}
    if selling:
        return {
            "sell_tab": selected[0],
            "check": "Already selected. This buyer shows no offers in this category. "
                     "Trade lists carried items regardless of buyer. Try other goods or another merchant.",
        }
    result = {"merchant_tab": selected[0], "check": "Already selected. No items listed. "
              "Switching back and forth does not refresh stock."}
    if selected[0] == "Alchemy" and (offer := progress.alternative_remedy(barter["your_gold"])):
        result["previous_offer"] = offer
    return result


def funding(session: Any, visible: dict) -> dict | None:
    """A historical quote gives scale to a shortage. It doesn't establish today's price or stock."""
    shortage = visible.get("healing_shortage") or {}
    gold = shortage.get("gold")
    if type(gold) is not int or not _planning(visible):
        return None
    if shortage.get("free_sources"):
        # A shop quote would turn a free remedy into a fundraising goal.
        return None
    recall = getattr(session.progress, "alternative_remedy", None)
    if recall and (offer := recall(gold)):
        return {"previous_offer": offer}
    prices = session.progress.past_prices()
    if prices and (missing := prices[0]["gold_each"] - gold) > 0:
        return {
            "short_of_previous_healing_quote": missing,
            "options": "First look for free supplies: loot defeated foes and unowned containers, or learn "
                       "a healing spell or alchemy. To earn gold, sell loot you don't need (never your "
                       "tools or useful supplies), consult jobs for pay or opportunities query explore "
                       "for local scouting and salvage. Consider risks before entering.",
        }
    return None


def milestone(visible: dict) -> str | None:
    """Give a long level target a short, measurable next step while useful minor skills remain."""
    if _planning(visible) and visible["last_checkpoint"].get("minor_skills_for_focus"):
        return (
            "Aim for one verified minor rank toward your focus. Name the skill and practical use "
            "in your note. Pause a long job if it offers neither practice nor near-term pay."
        )
    return None


def _major_books(plan: dict, attrs: dict, ranks: dict) -> dict[str, str]:
    """Offer an on-plan major when it respects reservations and leaves time for unfinished work."""
    left = plan.get("major_gains_left", 0)
    gaps = plan.get("ranks_to_plus_4", {})
    reserved = plan.get("major_ranks_reserved", {})
    if (
        not left or len(gaps) != 3 or "minor_ranks_needed_at_least" not in plan
        or (left == 1 and sum(gaps.values()) != 1)
    ):
        return {}
    return {
        skill: name for name, gap in gaps.items() if gap
        and (name in reserved or left > sum(reserved.values()))
        for skill in attrs.get(name, {}).get("major", []) if ranks.get(skill, 100) < 100
    }


def _watch_lead(note: str, visible: dict, review) -> dict:
    """Only surface a stance option for the driver's own named observation task."""
    body = visible.get("body") or {}
    if (
        body.get("sneaking") is not False or body.get("swimming") is not False
        or not visible.get("cell") or (review and review.repeated("Sneak", visible["cell"]))
    ):
        return {}
    subjects = set(re.findall(r"\b(?:watch|observe|shadow|tail|spy on)\s+([\w'-]+)", note.casefold()))
    subjects.difference_update({"the", "a", "an", "for", "at", "from"})
    matches = [
        obj for obj in visible.get("nearby", [])
        if obj.get("type") == "NPC_" and obj.get("name") and not obj.get("static")
        and obj["name"].casefold().partition(" ")[0] in subjects
    ]
    if len(matches) != 1:
        return {}
    obj = matches[0]
    if (
        not obj.get("ref") or obj.get("dead") is not False or obj.get("hostile") is not False
        or type(obj.get("dist")) not in (int, float) or not 250 <= obj["dist"] <= 2000
    ):
        return {}
    return {
        "scout_near": {k: obj[k] for k in ("ref", "name", "dead", "hostile", "dist")},
        "use": "If this is the person you intend to observe, consider press sneak before follow "
               "to move discreetly in public. Lookups alone take no time. Avoid private entrances "
               "and stand before speaking. Check saved progress.",
    }


def _scouting_lead(visible: dict, review) -> dict:
    """A live occupant can make stealth useful before contact. Never classify it as an enemy."""
    body = visible.get("body") or {}
    if (
        visible.get("interior") is not True or body.get("sneaking") is not False
        or body.get("swimming") is not False or visible.get("target")
        or not visible.get("cell") or (review and review.repeated("Sneak", visible["cell"]))
    ):
        return {}
    nearby = visible.get("nearby", [])
    if any(
        obj.get("type") == "NPC_" and obj.get("dead") is False and obj.get("dist", 0) <= 250
        for obj in nearby
    ):
        return {}
    for obj in nearby:
        if (
            obj.get("type") == "CREA" and not obj.get("static") and obj.get("ref")
            and obj.get("dead") is False and obj.get("hostile") is False
            and type(obj.get("dist")) in (int, float) and 400 <= obj["dist"] <= 2000
        ):
            return {
                "scout_near": {k: obj[k] for k in ("ref", "name", "dead", "hostile", "dist") if k in obj},
                "use": "Before approaching, consider press sneak to scout the route unseen. "
                       "Check stance and threats. Stand before talking. No gain guaranteed.",
            }
    return {}


def repair_choice(session: Any, obs: dict, menu: dict) -> dict:
    """Keep the personal practice alternative visible while the service can still be declined."""
    kind = menu.get("kind")
    labels = {row.get("label") for row in menu.get("options", [])}
    confirmation = None
    if kind == "message":
        text = menu.get("text") or []
        if len(text) == 1:
            confirmation = re.fullmatch(r"Repair all items for (\d{1,8}) gold\?", text[0])
    if not (
        (kind == "dialogue" and "Repair" in labels)
        or (kind == "item_selection" and menu.get("repair_service")) or confirmation
    ):
        return {}
    if "Armorer" not in _work_needs(session):
        return {}
    inventory = obs.get("possessions") or {}
    wear = belongings.repair_options(session, inventory)
    if not wear or not any(not row["enchanted"] for row in wear["worn_at_save"]):
        return {}
    result = {
        "service": "Paying restores condition without Armorer practice. Repair all leaves no damage "
                   "for personal repairs on these items.",
        "minor_for": "Endurance", "skill": "Armorer",
        "personal": {k: wear[k] for k in ("repair_hammers", "previous_offer") if k in wear},
        "check": "A Repair Hammer from Barter or your pack can give practice on eligible damage. "
                 "Check stock, quantity and cost. Verify any gain in a save.",
    }
    if (pct := session.training.rank_progress(session.saved_stats, "Armorer")) is not None:
        result["rank_progress_pct_estimate"] = pct
    if kind == "dialogue":
        result["barter_here"] = "Barter" in labels
    if confirmation and (gold := belongings.gold_count(inventory)) is not None:
        result["gold_after_service"] = gold - int(confirmation[1])
    return result


JOURNEYMAN_ARMORER = belongings.JOURNEYMAN


def mark_magic_repairs(session: Any, obs: dict, menu: dict) -> None:
    """In the personal Repair list, mark enchanted gear that the saved Armorer rank cannot repair.

    The game only refuses after the click ("Only a journeyman armorer or higher may repair magic
    items."). DeepSeek v15ag t53 and v15ah t131-138 picked the enchanted Arena Light Raiment again
    and again as Armorer practice.
    """
    if (
        menu.get("kind") != "item_selection" or menu.get("text") != ["Repair"] or menu.get("repair_service")
        or "repair_hammers" not in menu
    ):
        return
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Armorer")
    if type(rank) is not int or rank >= JOURNEYMAN_ARMORER:
        return
    gear = getattr(getattr(session, "training", None), "durability", {}) or {}
    carried = {item.get("id") for item in (obs.get("possessions") or {}).get("items") or ()}
    magic = {row[1] for key, row in gear.items() if key in carried and row[3]}
    plain = {row[1] for key, row in gear.items() if key in carried and not row[3]}
    for option in menu.get("options") or ():
        if option.get("label") in magic and option["label"] not in plain:
            option["repairable"] = False
            option["why"] = (
                f"Enchanted. Repairing magic items needs Armorer {JOURNEYMAN_ARMORER}; yours is {rank}. "
                "Practice Armorer on plain gear worn down in fights."
            )


def local_lead(session: Any, obs: dict, visible: dict) -> dict | None:
    """Expose one nearby opportunity without picking a task or changing focus."""
    if not _planning(visible):
        return None
    plan = visible["last_checkpoint"]
    saved = session.saved_stats
    attrs = advancement.attributes(saved, session.training).get("attributes", {})
    ranks = saved.get("skills") or {}
    skills = {
        skill: {"skill": skill, "rank": ranks[skill], "minor_for": name, "ranks_to_plus_4": remaining}
        for name, remaining in plan.get("ranks_to_plus_4", {}).items() if remaining > 0
        for skill in attrs.get(name, {}).get("minor", []) if ranks.get(skill, 100) < 100
    }
    majors = _major_books(plan, attrs, ranks)
    study = dict(skills)
    for skill, name in majors.items():
        study[skill] = dict(skill=skill, rank=ranks[skill], major_for=name,
                            ranks_to_plus_4=plan["ranks_to_plus_4"][name])
    for skill, book in _books(session, obs, set(study)).items():
        if book["distance_xy"] <= 1500:
            if skill in majors:
                book["major_gains_left_after_rank"] = plan["major_gains_left"] - 1
            return {**study[skill], "book": book}
    if obs.get("cell_id") and hasattr(session.world, "skill_book_locations"):
        books = vision.skill_books(session, obs, set(study), limit=1)
        if (
            books and books[0].get("static") and not books[0].get("prior_crime_warning")
            and books[0].get("estimated_walk", 99999) <= 2200
        ):
            book = books[0]
            skill = book["skill"]
            info = _book_hint(book)
            if skill in majors:
                info["major_gains_left_after_rank"] = plan["major_gains_left"] - 1
            return {**study[skill], "mapped_book": info}
    for skill, person in _trainers(session, obs, set(skills)).items():
        if person["distance_xy"] <= 1500:
            lead = skills[skill]
            if price := session.training.lesson_estimate(lead["rank"]):
                lead["lesson_gold_estimate"] = price
            inventory = obs.get("possessions") or {}
            gold = belongings.gold_count(inventory)
            known = gold if inventory.get("items_complete") is True else None
            if price and not lesson_ok(session, known, price):
                continue  # AI-261: no lesson below the reserve; nor when the purse is unknown
            if known is not None:
                if price and price > known:
                    continue
                lead["gold"] = known
            return {**lead, "possible_trainer": person}
    if "Alchemy" in skills and (recipe := belongings.field_recipe(session, obs)):
        return {**skills["Alchemy"], **recipe}
    # A nearly earned Alchemy rank does not supply a recipe or ingredients.
    # Keep progress available on demand and reserve repeated hints for real offers.
    review = getattr(getattr(session, "progress", None), "development", None)
    if "Sneak" in skills and (
        scout := _watch_lead(getattr(session, "note", "") or "", visible, review)
        or _scouting_lead(visible, review)
    ):
        return {**skills["Sneak"], **scout}
    maintenance = None
    if "Armorer" in skills and (wear := belongings.repair_options(session, obs.get("possessions") or {})):
        if (wear["repair_hammers"] or wear.get("previous_offer")) and any(
            not row["enchanted"] for row in wear["worn_at_save"]
        ):
            maintenance = wear
    gear_full = getattr(getattr(session, "progress", None), "gear_full_hp", None) is not None
    near = {
        skill: pct for skill in skills if skill != "Alchemy"
        if not (skill == "Armorer" and gear_full)  # nothing to repair until gear wears again
        if (pct := session.training.rank_progress(saved, skill)) is not None and pct >= 50
        and not (review and review.repeated(skill, pct, maintenance if skill == "Armorer" else None))
    }
    if near:
        skill = max(near, key=near.get)
        lead = {**skills[skill], "rank_progress_pct_estimate": near[skill], "use": _USES[skill]}
        if skill == "Armorer" and maintenance:
            lead["maintenance"] = maintenance
        elif skill == "Armorer" and belongings.item_count(obs.get("possessions") or {}, 0xC) == 0:
            lead["repair_hammers"] = 0
            if vision.supply_leads(session, "repair"):
                lead["possible_supplies"] = "survey supplies repair"
        return lead
    return None


def _book_hint(hit: dict) -> dict:
    return {
        "name": hit["name"], "place": hit.get("cell_name") or hit["cell"],
        **({"region": hit["region"]} if hit.get("region") else {}),
        **({"mapped_owner": hit["mapped_owner"]} if hit.get("mapped_owner") else {}),
        "estimated_walk": hit["estimated_walk"], "survey": f"skill book {hit['skill']}",
        "check": "Mapped only. Verify access to the room. Read even if owned and Exit without taking.",
    }


def prior_practice(session: Any, plan: dict) -> dict:
    """A few measured alternatives for minor ranks the current focus still needs."""
    practice = getattr(getattr(session, "progress", None), "practice", None)
    if not practice or not session.training:
        return {}
    methods = []
    for attribute, skills in plan.get("minor_skills_for_focus", {}).items():
        for skill in skills:
            for activity, counts in practice.history(session.training, skill).items():
                if activity in ("paid lessons", "reading skill books") or not counts["with_progress"]:
                    continue
                option = dict(attribute=attribute, skill=skill, activity=activity)
                if skill == "Armorer" and (wear := belongings.repair_options(
                    session, session.cur.get("possessions") or {}
                )):
                    option["maintenance"] = wear
                option.update({k: counts[k] for k in ("intervals", "with_progress", "ranks_gained")})
                if (pct := session.training.rank_progress(session.saved_stats, skill)) is not None:
                    option["rank_progress_pct_estimate"] = pct
                methods.append(option)
    if not methods:
        return {}
    methods.sort(key=lambda row: -row.get("rank_progress_pct_estimate", 0))
    result = {
        "methods": methods[:3],
        "check": "Past intervals between saves. Compare useful work, supplies and major skill risk. "
                 "Only use skills when needed.",
    }
    if any(m["activity"] in ("guarding in combat", "casting a protective spell") for m in methods[:3]):
        if (fight := practice.recent_fight()) and fight.get("level") == session.saved_stats.get("level"):
            result["last_fight_interval"] = fight
    return result


def lesson_budget(session: Any) -> dict:
    """Compare single minor lessons against actual funds, using static placements only as leads."""
    needs = _work_needs(session)
    if not needs:
        return {}
    obs = session.cur
    inventory = obs.get("possessions") or {}
    if inventory.get("items_complete") is not True or (gold := belongings.gold_count(inventory)) is None:
        return {}
    reserve = 0
    if belongings.healing_shortage(inventory, getattr(session, "magic", None)):
        prices = session.progress.past_prices()
        if prices:
            reserve = prices[0]["gold_each"]
    floor = lesson_reserve(session)
    local = _trainers(session, obs, needs)
    loaded = {obj["ref"] for obj in protocol.nearby_raw(obs)}
    lookup = getattr(session.world, "service_locations", None)
    choices = []
    shortfalls = []
    for skill in sorted(needs):
        rank = session.saved_stats["skills"].get(skill)
        price = session.training.lesson_estimate(rank)
        if not price:
            continue
        lead = {
            "skill": skill, "lesson_gold_estimate": price, "gold_after_estimate": gold - price,
            "survey": "trainer " + skill,
        }
        if person := local.get(skill):
            lead["possible_trainer"] = person
            distance = person["distance_xy"]
        elif lookup and obs.get("cell_id") and obs.get("pos"):
            rows = lookup("trainer " + skill.casefold(), obs["cell_id"], obs["pos"], loaded, 4)
            site = next((row for row in rows if (
                row.get("static") and row.get("cell_name") and row.get("estimated_walk") is not None
                and vision.last_service(session, row["_provider_ref"], "Training") is not False
            )), None)
            if not site:
                continue
            distance = site["estimated_walk"]
            lead.update(mapped_place=site["cell_name"], region=site.get("region"), estimated_walk=distance)
        else:
            continue
        if price + reserve + floor > gold:
            shortfalls.append(lead)
        else:
            choices.append(((skill not in local, distance, price, skill), lead))
    if floor and not choices and shortfalls:
        # AI-261: below the reserve a lesson is not a goal. A gold target here sent both drivers
        # hunting for pay in town while the same skills rise for free in the field.
        cheapest = min(row["lesson_gold_estimate"] for row in shortfalls)
        free = [
            lead for skill in sorted({row["skill"] for row in shortfalls})
            if (lead := free_practice(session, skill))
        ]
        return {
            "gold": gold, "lessons": [], "keep_in_reserve": floor,
            "lessons_from_gold": cheapest + floor + reserve,
            **({"free_practice": free[:3]} if free else {}),
            **({"field_practice": field} if (field := field_leads(
                session, {row["skill"] for row in shortfalls}
            )) else {}),
            "check": f"Paid lessons wait until you keep {floor} gold after paying. Do not save up for one "
                     "and do not hunt for gold to afford one. Raise these skills by use, on work that pays.",
        }
    if not choices and shortfalls:
        cheapest = min(shortfalls, key=lambda row: row["lesson_gold_estimate"])
        price = cheapest["lesson_gold_estimate"]
        return {
            "gold": gold, "reserved_for_prior_healing_quote": reserve, "lessons": [],
            **({"lesson_without_reserve": cheapest} if price <= gold else {}),
            "funding_gap": {
                "skill": cheapest["skill"], "lesson_gold_estimate": price,
                "additional_gold_needed": price + reserve - gold,
            },
            "check": (
                "Gap covers both a lesson and a previous healing quote. Weigh the risk of spending reserves. "
                if reserve else "Short of the cheapest known lesson. "
            ) + "Check access, price and allowance. Compare practical use, paid work or consult trade.",
            **({"free_practice": free} if (free := free_practice(session, cheapest["skill"])) else {}),
        }
    if not choices:
        return {}
    lessons = [lead for _, lead in sorted(choices)[:3]]
    return {
        "gold": gold, "reserved_for_prior_healing_quote": reserve,
        "lessons": lessons,
        **({"free_practice": free} if (free := free_practice(session, lessons[0]["skill"])) else {}),
        "check": "Alternatives for one minor rank. Verify legal access, trainer, price and remaining "
                 "lessons in person. Mapped places may be private or empty. Keep supplies for the next job.",
    }


def _prior_minor_work(session: Any, choices: dict, practice) -> list[dict]:
    """Link a few saved activities to open gaps. Past access does not imply current supplies."""
    if not practice:
        return []
    rows = advancement.attributes(session.saved_stats, session.training)["attributes"]
    cards = [choices.get("current", {}), *choices["options"]]
    active = {k for card in cards for k, gap in card.get("ranks_to_plus_4", {}).items() if gap}
    purse = session.cur.get("possessions") or {}
    gold = belongings.gold_count(purse) if purse.get("items_complete") is True else None
    lessons_open = lesson_ok(session, gold, 0)
    methods = []
    for name, row in rows.items():
        if name not in active:
            continue
        for skill in row.get("minor", []):
            if session.saved_stats["skills"][skill] >= 100:
                continue
            for method, entry in practice.history(session.training, skill).items():
                if method == "paid lessons" and not lessons_open:
                    continue  # AI-261: below the reserve a past lesson is not a method to repeat
                if entry["ranks_gained"]:
                    methods.append({
                        "skill": skill, "attribute": name, "activity": method,
                        "saved_ranks": entry["ranks_gained"], "intervals": entry["intervals"],
                        "current_source": skill in choices["work_sources"],
                    })
    methods.sort(key=lambda m: (
        m["attribute"] not in cards[0].get("focus", []), -m["saved_ranks"], m["skill"], m["activity"],
    ))
    return methods[:3]


def query(session: Any, term: str = "") -> dict:
    """One skill, an attribute or a three-attribute plan. No world time or automatic choices."""
    practice = getattr(getattr(session, "progress", None), "practice", None)
    if term.strip().casefold() in ("lessons", "training", "trainers"):
        offers = lesson_budget(session)
        if offers.get("funding_gap"):
            plan = advancement.training_progress(session.saved_stats, None, session.training_focus,
                                                  session.training)
            if alternatives := prior_practice(session, plan):
                offers["prior_practice"] = alternatives
        if not offers.get("lessons") and not offers.get("free_practice"):
            # AI-260 v15ae t304: no lesson in reach answered "no_match", and the driver went on
            # hopping between guild halls. The skills still rise with use.
            free = [lead for skill in sorted(_work_needs(session)) if (lead := free_practice(session, skill))]
            if free:
                offers["free_practice"] = free[:3]
                offers.setdefault(
                    "check",
                    "No lesson you can reach and afford. Every skill below rises with use, for no gold.",
                )
        return {"outcome": "read" if offers else "no_match", **offers}
    if term.strip().casefold() == "explore":
        leads = outings.query(session)
        return {"outcome": "read" if leads else "no_match", **leads}
    if term.strip().casefold() in ("compare", "compare focuses", "compare plans"):
        if not (choices := focus_options.compare(session)):
            return {"outcome": "unavailable", "source": "Need an open level and complete saved skill ranks."}
        result = {
            "outcome": "read", **choices,
            **level_history.example(session),
            **_income_option(session, _work_needs(session), set()),
            **field_option(session),
            "check": "These are possible uses of your resources. Choose work that helps you "
                     "survive and get paid. One rank or one fight cannot predict future gains.",
        }
        if practice and (prior := practice.recent_fight()):
            result["previous_fight_interval"] = prior
        if methods := _prior_minor_work(session, choices, practice):
            result["prior_minor_work"] = methods
            result["check"] += (
                " Prior work counts gains between saves. current_source means a possible use for "
                "the skill now, even if the earlier method needs new supplies or access."
            )
        if lead := ongoing_work(session):
            result["ongoing_work"] = lead
        if any("ranks_lacking_work" in card for card in (choices.get("current", {}), *choices["options"])):
            result["check"] += (
                " ranks_lacking_work is the minimum needing other sources, even if listed work pays off. "
                "Look for new gear, spells, lessons or books before committing."
            )
        return result
    saved = session.saved_stats
    skills = saved.get("skills") or {}
    attrs = advancement.attributes(saved, session.training).get("attributes", {})
    focus = session.training_focus
    requested = None
    if "," in term:
        focus = advancement.focus_names([s.strip().title() for s in term.split(",")])
    elif term:
        key = term.strip().casefold()
        requested = next((skill for skill in advancement.SKILL_NAMES if skill.casefold() == key), None)
        focus = tuple(
            name for name in attrs
            if name.casefold() == key or requested in advancement._GOVERNED_SKILLS.get(name, ())
        )
    if not focus:
        return {"outcome": "Name a skill or attribute, or set a three-attribute focus."}
    if not skills or any("minor" not in attrs.get(name, {}) for name in focus):
        return {"outcome": "unavailable", "source": "No confirmed class and skill ranks."}
    planned = {
        skill for name in focus for group in ("minor", "major") for skill in attrs[name][group]
        if skill in skills and skills[skill] < 100 and (not requested or requested == skill)
    }
    trainers = _trainers(session, session.cur, planned)
    books = _books(session, session.cur, planned)
    examples = belongings.training_examples(session, planned)
    opportunities = {}
    for name in focus:
        row = attrs[name]
        entry = {k: row[k] for k in ("gains_to_4", "plus_4") if k in row}
        for group in ("minor", "major"):
            choices = {}
            for skill in row[group]:
                if skill not in planned:
                    continue
                option = {"rank": skills[skill], "use": _USES[skill]}
                if skill == "Armorer" and getattr(
                    getattr(session, "progress", None), "gear_full_hp", None
                ) is not None:
                    option["nothing_to_repair"] = "All gear was at full condition; wait for combat wear."
                elif skill == "Armorer":
                    inventory = session.cur.get("possessions") or {}
                    if (count := belongings.item_count(inventory, 0xC)) is not None:
                        option["repair_hammers"] = count
                    if wear := belongings.repair_options(session, inventory):
                        option["worn_at_save"] = wear["worn_at_save"]
                        if skills[skill] < JOURNEYMAN_ARMORER and all(
                            row["enchanted"] for row in wear["worn_at_save"]
                        ):
                            option["nothing_to_repair"] = (
                                f"Only enchanted gear is worn, and magic items need Armorer "
                                f"{JOURNEYMAN_ARMORER}. Wear plain gear into fights, then repair it."
                            )
                        if "previous_offer" in wear:
                            option.update(previous_offer=wear["previous_offer"], check=wear["check"])
                if practice and (history := practice.history(session.training, skill)):
                    option["prior_save_intervals"] = history
                if price := session.training.lesson_estimate(skills[skill]):
                    option["lesson_gold_estimate"] = price
                    purse = session.cur.get("possessions") or {}
                    if purse.get("items_complete") is True and not lesson_ok(
                        session, belongings.gold_count(purse), price
                    ):
                        option.update(reserve_note(session, skill))
                        # v15ag t195: "paid lessons 3 ranks in 3 saves" next to "guarding 2 in 6"
                        # made the held-back lesson look like the better deal.
                        history = option.pop("prior_save_intervals", {})
                        if rest := {k: v for k, v in history.items() if k != "paid lessons"}:
                            option["prior_save_intervals"] = rest
                if (pct := session.training.rank_progress(saved, skill)) is not None:
                    option["rank_progress_pct_estimate"] = pct
                if skill in examples:
                    option["equipped_or_known"] = examples[skill]
                elif skill in session.training.schools.values():
                    tier = "novice " if skills[skill] < 25 else ""
                    option["survey"] = f"spell merchant {tier}{skill}"
                if skill in trainers:
                    option["possible_trainer"] = trainers[skill]
                if skill in books:
                    option["book"] = books[skill]
                choices[skill] = option
            if choices:
                entry[group] = choices
        opportunities[name] = entry
    result = {
        "outcome": "read", "source": "Last saved ranks, current gear, spells and loaded people.",
        "opportunities": opportunities,
    }
    held_back = {
        skill for entry in opportunities.values() for group in ("minor", "major")
        for skill, option in entry.get(group, {}).items() if "lessons_held_back" in option
    }
    if field := field_leads(session, held_back):
        result["field_practice"] = field
    if session.cur.get("cell_id") and hasattr(session.world, "skill_book_locations"):
        useful = {
            skill for name in focus if attrs[name].get("gains_to_4", 0) > 0
            for skill in attrs[name]["minor"] if skill in planned
        }
        plan = advancement.training_progress(saved, None, session.training_focus, session.training)
        majors = _major_books(plan, attrs, skills)
        useful.update(skill for skill in majors if skill in planned)
        leads = {}
        for hit in vision.skill_books(session, session.cur, useful):
            if (
                hit.get("static") and "estimated_walk" in hit and not hit.get("prior_crime_warning")
            ):
                hint = _book_hint(hit)
                if hit["skill"] in majors:
                    hint["major_gains_left_after_rank"] = plan["major_gains_left"] - 1
                leads.setdefault(hit["skill"], hint)
                if len(leads) == 3:
                    break
        if leads:
            result["mapped_books"] = leads
    inventory = session.cur.get("possessions") or {}
    if inventory.get("items_complete") is True and (gold := belongings.gold_count(inventory)) is not None:
        result["gold"] = gold
    result["check"] = "Check lesson availability, price and training limit in dialogue."
    return result
