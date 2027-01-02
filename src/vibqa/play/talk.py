"""Ask someone about everything they have not told the player yet, in one action (AI-364).

The user: investigate dialogue options when talking to people, and seek out quests. They stay in the log, so
there is no harm in piling them up. Shara (`nat_01_zl`) talked to nine people in 38 sessions, traded, and left
"Missing Daughter", "Reynald Jemane" and "Rumors" unasked. By hand every topic is a model call.

An answer that commits the player to something is a choice. The asking stops there and the player decides.
"""

from __future__ import annotations

import re
import zlib
from typing import Any

from vibqa.play import (
    alignment,
    belongings,
    companions,
    dialogue_gates,
    hearsay,
    levers,
    liking,
    loot,
    opportunities,
    quest_guide,
    quest_log,
    revived,
    skills,
    sought,
    v3,
    whereabouts,
)
from vibqa.play import protocol as P
from vibqa.play.quests import DialogueOwner
from vibqa.play.quests.branches import Branches
from vibqa.play.quests.memory import quest_memory
from vibqa.play.ui import memory as ui_memory

MOST = 10  # topics per action
SERVICES = ("Barter", "Repair", "Training", "Spells", "Buy spells")
AGAIN = 1.0  # game hours after which someone may have more to say about work
JUST_NOW = 0.25  # game hours: in this same talk. No clock runs while they talk
MEANT = 4  # letters a topic has at least, to be found in what she is here for
SPEAKS = 3  # times she speaks to somebody who does not say a word
RULES = 2  # raised when `ask` learns to ask more: whoever was asked by older rules is worth another visit
# What is done with a service, not asked about. Whole names: for the word "house" the "Guard House Key" was
# taken for one, and shara_after_023 left Berich Inian twice without the key to the castle of Kvatch.
_SERVICE = re.compile(
    r"^(goodbye|persuasion|bribe|training|barter|repair|spells|buy spells|recharge|directions|services"
    r"|serve sentence|pay fine|go to jail|resist arrest|bed|drink|buy a horse|buy a house in town)$", re.I)
# What people say who tell nothing until she sits: "Please, have a seat", "Sit down. Don't say anything."
_SEAT = re.compile(r"\b(?:(?:have|take) a seat|(?:please,?|do|just) sit|sit down)\b", re.IGNORECASE)
_RUMORS = {"rumors", "latest rumors"}
# Kvatch comes last, and these lead there. Tutorial tips are not a job.
NOT_YET = {"tutorial", "deliver the amulet", "find the heir", "breaking the siege of kvatch",
           "weynon priory", "defense of bruma"}


def refused_offer(session: Any, menu: dict[str, Any], topic: str | None = None,
                  *, previous_topic: str | None = None) -> tuple[str, str] | None:
    """Return `(quest_title, reason)` when a dialogue topic/choice only starts/advances a refused quest."""
    gates = getattr(session, "dialogue_gates", None)
    catalog = getattr(session, "quest_catalog", None) or {}
    if not gates or not catalog:
        return None
    speaker = (dialogue_gates._speaker(menu, gates) if hasattr(gates, "opens") else None) or str(
        (menu.get("text") or [""])[-1]
    )
    if not speaker:
        return None
    stages = quest_log.stages_now(session)
    done_forms = quest_log.over(session)
    labels = ([topic] if topic else [str(o.get("label") or "") for o in menu.get("options") or ()])
    if not topic and previous_topic:
        labels.append(previous_topic)
    for label in labels:
        if not label:
            continue
        targets: list[int] = []
        if hasattr(gates, "starts_all"):
            targets.extend(gates.starts_all(speaker, label, stages, done_forms))
        if hasattr(gates, "moves_to") and (moved := gates.moves_to(speaker, label, stages)):
            if moved[0] not in targets:
                targets.append(moved[0])
        titled = [catalog[q].title for q in targets if q in catalog]
        if not titled:
            continue
        refused = [(t, why) for t in titled if (why := alignment.refuses(session, t))]
        if len(refused) == len(titled):
            return refused[0]
    return None
def is_service(label: str) -> bool:
    return bool(_SERVICE.search(label))


def _memory(session: Any) -> Any:
    return getattr(getattr(session, "progress", None), "curiosity", None)


def _heard(session: Any, ref: str | None) -> set[str]:
    """Topics this person answered."""
    answers = getattr(_memory(session), "_answers", None) or ()
    return {topic.casefold() for speaker, topic in answers if speaker == ref}


def _standing(session: Any, who: str) -> dict[str, Any]:
    """What an answer depends on: where her quests are, what this person thinks of her, what she carries."""
    return {"stages": quest_log.stages_now(session),
            "score": (getattr(session, "dispositions_seen", None) or {}).get(who.casefold()),
            "pack": dialogue_gates.carried((session.cur or {}).get("possessions")),
            "past": sought.past(session)}


def _to_show(session: Any, menu: dict[str, Any], ref: str | None) -> dict[str, tuple[bool, str]]:
    """{topic: (whether she carries it, what)} for the answers this person has for whoever carries a thing."""
    gates = getattr(session, "dialogue_gates", None)
    if not gates or not (who := dialogue_gates._speaker(menu, gates)):
        return {}
    now, out = _standing(session, who), {}
    for row in menu.get("options") or ():
        label = " ".join(str(row.get("label") or "").split())
        if (found := gates.shows(who, label, **now)) and (
                what := dialogue_gates.things(found[1], session.name_of)):
            out[label.casefold()] = found[0], what
    return out


def opened(session: Any, menu: dict[str, Any], ref: str | None) -> set[str]:
    """Topics this person held back and would talk about now. Shara won Arnora's trust for "Jorundr", said
    goodbye with that unasked, and had to speak to her again (AI-432). Asked once more, it counts as heard.
    So does what they tell only to whoever carries a thing, once she does (AI-456)."""
    gates = getattr(session, "dialogue_gates", None)
    answers = getattr(_memory(session), "_answers", None) or {}
    if not gates or not answers and not quest_memory(session).put_off:
        return set()
    who = (dialogue_gates._speaker(menu, gates) or "").casefold()
    now = _standing(session, who)
    carries = {topic for topic, (held, _) in _to_show(session, menu, ref).items() if held}
    # A persuasion that changed anything sets the count of every answer back.
    waits = quest_memory(session).put_off
    needed = {**gates.gated(who, now["stages"], now["score"]),
              **{t: needs for t, (needs, _) in gates.leads(who, now["stages"]).items()}}
    asked = {t.casefold(): answers[who, t].count for who, t in answers if who == ref}
    # After a Charm nobody knows the score. batch1_neutral_041 charmed Phintias for "Seridur" and then left it
    # out as already heard (AI-808). What would end the talk waits for a look at the score.
    anew = set()
    if now["score"] is None and ref in quest_memory(session).ask_anew:
        anew = {t.casefold() for t in gates.gated(who, now["stages"], None)} - {
            row["topic"].casefold() for row in put_off(session, menu)}
    return {key for key, needs in ((t.casefold(), n) for t, n in needed.items())
            if (now["score"] or 0) >= needs and ((ref, key) in waits or asked.get(key) == 0)} | anew | {
        t.casefold() for speaker, t in answers
        if speaker == ref and t.casefold() in carries and answers[ref, t].count < dialogue_gates.SAME}


def put_off(session: Any, menu: dict[str, Any]) -> list[dict[str, Any]]:
    """Topics on the list that end the talk as long as this person does not like her better. Orgnolf's account
    of the night was the last thing that a quest needed. batch1_knight asked him nine times, he broke off each
    time, and nothing told her why (AI-791)."""
    gates = getattr(session, "dialogue_gates", None)
    if not gates or not (who := dialogue_gates._speaker(menu, gates)):
        return []
    at = _standing(session, who)
    needs = {t.casefold(): n for t, n in gates.turned_away(who, at["stages"], at["score"]).items()}
    labels = (" ".join(str(o.get("label") or "").split()) for o in menu.get("options") or ())
    return [{"topic": label, "needs_disposition": needs[label.casefold()]}
            for label in labels if label.casefold() in needs]


def coldly(session: Any, menu: dict[str, Any]) -> list[dict[str, Any]]:
    """They greet whoever they like with more: with all they know when they have nothing to say, or because
    they give in to her, which moves a quest. Mograsha asked Ajum-Kajin for "Who is your leader?" and three
    more that were not on his list, and nobody told her why (AI-1214)."""
    gates, what = getattr(session, "dialogue_gates", None), dialogue_gates.GREETING
    if not getattr(gates, "replies", None) or not _is_list(menu):
        return []
    at = _standing(session, who := dialogue_gates._speaker(menu, gates) or "")
    needs = gates.gated(who, at["stages"], at["score"]).get(what)
    if needs is None or (at["score"] or 0) >= needs or any(
            not is_service(str(o.get("label") or "")) for o in menu["options"]) and not any(
            r.needs == needs and r.moves for r in gates._said(who, what)):
        return []
    return [{"topic": what, "needs_disposition": needs, "answer": what}]


def warmer(session: Any, menu: dict[str, Any], ref: str | None) -> bool:
    """Whether they like her well enough by now to greet her like that. She has to speak to them anew."""
    return _is_list(menu) and dialogue_gates.GREETING.casefold() in opened(session, menu, ref)


def win_first(session: Any, menu: dict[str, Any], ref: str | None) -> list[dict[str, Any]]:
    """Topics that end in a question of theirs, and the answer to it that moves the quest is wasted on
    somebody who does not like her well enough. She wins them over first, as far as she can, and asks anyway
    when she cannot (AI-794)."""
    gates = getattr(session, "dialogue_gates", None)
    if not getattr(gates, "replies", None) or not (who := dialogue_gates._speaker(menu, gates)):
        return []
    at = _standing(session, who)
    leads = gates.leads(who, at["stages"])
    now = -1 if at["score"] is None else at["score"]
    labels = (" ".join(str(o.get("label") or "").split()) for o in menu.get("options") or ()) if leads else ()
    rows = [{"topic": label, "needs_disposition": lead[0], "answer": lead[1]} for label in labels
            if (lead := leads.get(label.casefold())) and now < lead[0]]
    return _winnable(session, menu, ref, rows)


def committing(session: Any, menu: dict[str, Any]) -> list[dict[str, Any]]:
    """Topics that are a choice by themselves: asked, they take a quest down one of its ways for good. They
    are no part of asking about everything (AI-831)."""
    gates = getattr(session, "dialogue_gates", None)
    if not getattr(gates, "moves", None) or not (who := dialogue_gates._speaker(menu, gates)):
        return []
    stages, out = quest_log.stages_now(session), []
    for row in menu.get("options") or ():
        label = " ".join(str(row.get("label") or "").split())
        found = gates.moves_to(who, label, stages)
        if found and (ways := quest_guide.parting(found[0], stages[found[0]], found[1])):
            out.append({"topic": label, "ways": ways})
    return out


def more(session: Any, menu: dict[str, Any], ref: str | None) -> bool:
    """Whether asking on gets her anywhere: something is left to ask, or somebody to win over for it."""
    return bool(topics(session, menu, ref, set()) or _winnable(session, menu, ref, put_off(session, menu))
                or win_first(session, menu, ref))


def _moves(session: Any) -> int:
    return getattr(getattr(session, "quest_updates", None), "moves", 0)


def spoken(session: Any, ref: str | None) -> None:
    """She has just spoken to them, and what that brought to the journal is in it."""
    if ref:
        quest_memory(session).asked_moves[ref] = _moves(session)


def _branches(session: Any) -> Branches:
    return Branches(ui_memory.ledger(session))


def _quests_at(session: Any) -> int:
    """Stands for where her quests are, in this session and in the next one."""
    return zlib.crc32(repr(sorted(quest_log.stages_now(session).items())).encode())


def _answer(session: Any, ref: str | None, label: str) -> int | None:
    """Which of their answers to this an open quest brings now. None when no quest has a say in it."""
    gates = getattr(session, "dialogue_gates", None)
    who = session.name_of(ref, None) if ref and getattr(gates, "staged", None) else None
    if not who or (who.casefold(), label.casefold()) not in gates.staged:
        return None
    stages = quest_log.stages_now(session)
    return gates.answer(who, label, stages, set(stages) - quest_log.over(session))


def says_else(session: Any, ref: str | None, label: str) -> bool:
    """Whether they have another answer to this than the one she has had. Roland's tale moved the quest on,
    and only then "Vampire" had Roland ask whether she would kill them. Brienne had heard "Vampire" a minute
    before, and left."""
    now = _answer(session, ref, label)
    return now is not None and _branches(session).had(ref, label) != now


def _had(session: Any, ref: str | None, label: str) -> None:
    if (now := _answer(session, ref, label)) is not None:
        _branches(session).note(ref, label, now)


def _worth_it(session: Any, ref: str) -> bool:
    """Whether somebody who only ever asked her the same has another answer now. One look at the list for each
    state of her quests: it may not be in there."""
    branches, state = _branches(session), _quests_at(session)
    if branches.had(ref, dialogue_gates.GREETING) == state or not any(
            says_else(session, ref, topic) for topic in _heard(session, ref) | branches.topics_had(ref)):
        return False
    branches.note(ref, dialogue_gates.GREETING, state)
    return True


def follow(session: Any, before: dict[str, Any], menu: dict[str, Any], last: dict[str, Any]) -> None:
    """With each look at a talk: what she has answered so far, and what of it is left to try."""
    if menu.get("kind") == "dialogue" and not menu.get("options"):
        return  # they are still speaking
    result, given = last.get("result") or {}, last.get("clicked_label")
    ref, topic, listed = getattr(_memory(session), "_speaker", None), None, _is_list(menu)
    question = [str(o.get("label")) for o in menu.get("options") or ()
                ] if menu.get("kind") == "dialogue" and not listed else []
    if last.get("action") in ("ask", "sit"):
        ref = (result.get("speaker") or {}).get("ref") or ref
        if result.get("outcome") == "choice":
            topic = (result.get("asked") or [{"topic": dialogue_gates.GREETING}])[-1]["topic"]
    elif before.get("kind") != "dialogue":
        topic = dialogue_gates.GREETING
    elif _is_list(before):
        topic, given = given, None
        _had(session, ref, topic or "")
    branches = _branches(session)
    branches.turn(ref, given, question, topic, hours=loot._hours(session), state=_quests_at(session))
    if listed and not has_news(session, ref):
        for row in menu["options"]:
            if not is_service(label := str(row.get("label"))) and branches.heard(ref, label):
                row.update(already_heard=True, all_answers_given="You have given every answer it leads to.")
    for row in menu["options"] if listed else ():
        if row.get("already_heard") and says_else(session, ref, str(row.get("label"))):
            for key in ("already_heard", "heard_before", "heard_from", "heard_from_this_npc",
                        "all_answers_given"):
                row.pop(key, None)
            row["new_answer"] = "Your quest has moved on, and they have another answer to this now. Ask it."
    tried = branches.tried(ref, question) if question else ()
    for row in menu["options"] if len(question) > 1 else ():
        if str(row.get("label")).casefold() in tried:
            row["tried_before"] = "You gave this answer here before."


def has_news(session: Any, ref: str | None) -> bool:
    """Whether a quest has moved on since she spoke to them. Agata sent rt_shara_16 back to Dagail with a
    question. She had seen Dagail half a minute before, so she stood there and said nothing (AI-607).

    Or whether she carries what they asked to see. batch1_good_043 brought Carius the journal and stood before
    him three times without a word: taking it had moved no quest (AI-820)."""
    now = _moves(session)
    return quest_memory(session).asked_moves.get(ref, now) != now or _brings(session, ref)


def _brings(session: Any, ref: str | None) -> bool:
    wanted = quest_memory(session).they_want.get(ref)
    if not wanted:
        return False
    held = dialogue_gates.carried((getattr(session, "cur", None) or {}).get("possessions"))
    return bool(held) and any(all(held.get(item, 0) >= n for item, n in items) for items in wanted)


def _wants(session: Any, menu: dict[str, Any], ref: str | None) -> None:
    """Remember which things this person has another answer for, as long as she does not carry them."""
    gates = getattr(session, "dialogue_gates", None)
    if not ref or not gates or not (who := dialogue_gates._speaker(menu, gates)):
        return
    now, out = _standing(session, who), []
    for row in menu.get("options") or ():
        found = gates.shows(who, " ".join(str(row.get("label") or "").split()), **now)
        if found and not found[0]:
            out.append(tuple(found[1]))  # (item, how many in all)
    quest_memory(session).they_want[ref] = out


def _stirs(session: Any, menu: dict[str, Any], label: str) -> bool:
    """Whether some answer of this person to that moves a quest she has open, whatever it depends on."""
    gates = getattr(session, "dialogue_gates", None)
    who = dialogue_gates._speaker(menu, gates) if getattr(gates, "stirs", None) else None
    quests = gates.stirs.get((who.casefold(), label.casefold()), ()) if who else ()
    return bool(quests) and bool(quests & (set(quest_log.stages_now(session)) - quest_log.over(session)))


def meant(session: Any, label: str) -> bool:
    """Whether this topic is named in what she is here for. rt_shara_53 was to "choose Aid for Bruma" from
    Count Caro. She had heard about it before, so she left it out, twice (AI-714)."""
    return len(label) >= MEANT and bool(re.search(
        rf"(?<!\w){re.escape(label)}(?!\w)", getattr(session, "purpose", None) or "", re.I))


def topics(session: Any, menu: dict[str, Any], ref: str | None, asked: set[str]) -> list[dict[str, Any]]:
    """Options worth asking about: work first, rumors next. Never a service or a town.

    What others already said is asked again. nat_01_zx left out "Earana" with Teekeeus because two townspeople
    had gossiped about her, and it was the guild's quest. So is work after a while: Deetsan would say more
    about the "Recommendation" once Falcar was gone, and onward_try_003 had to ask her by hand. So is what
    can move an open quest, when anything has moved on since (AI-663)."""
    own, at, now = _heard(session, ref), quest_memory(session).asked_at, loot._hours(session)
    labels = {" ".join(str(row.get("label") or "").split()).casefold() for row in menu.get("options") or ()}
    free = opened(session, menu, ref) | {topic for topic in labels if says_else(session, ref, topic)}
    own -= free
    moved = has_news(session, ref)
    choices = {t.casefold() for who, t in getattr(_memory(session), "choices", None) or () if who == ref}
    branches = _branches(session)
    through = {t for t in choices if branches.heard(ref, t)}  # no answer is left to try: heard like any other
    own, choices = own | through - free, choices - through
    asked = asked | {row["topic"].casefold() for row in (
        *put_off(session, menu), *win_first(session, menu, ref),
        *(r for r in committing(session, menu) if not meant(session, r["topic"])))}
    out = []
    for row in menu.get("options") or ():
        label = " ".join(str(row.get("label") or "").split())
        key = label.casefold()
        if not key or key in asked or is_service(label):
            continue
        out.append(row)
    marked = {**menu, "options": [dict(r) for r in menu.get("options") or ()]}
    opportunities.annotate_work_topics(session, marked)
    moves = {r["i"] for r in marked["options"] if r.get("moves_quest")}
    work = moves | {r["i"] for r in marked["options"] if r.get("work_topic")}
    out = [r for r in out if r["i"] in moves
           or " ".join(r["label"].split()).casefold() not in opportunities._TOWN_TOPICS]

    named = {r["i"] for r in out if meant(session, " ".join(r["label"].split()))}

    def news(row: dict[str, Any]) -> bool:
        key = " ".join(row["label"].split()).casefold()
        if row.get("topic_is_new") is True and now - at.get((ref, key), -AGAIN) >= JUST_NOW:
            return True  # the game itself shows it as one that she has not heard yet
        if key in choices and key not in free and not moved:
            # It ends in a question of theirs, and she has answered that. Raised again it only brings the same
            # question: with Chanel, Kud-Ei, Volanaro and others that was 15 of 16 stalls (AI-778).
            return now - at.get((ref, key), -AGAIN) >= (JUST_NOW if row["i"] in named else AGAIN)
        if row["i"] in named and now - at.get((ref, key), -AGAIN) >= JUST_NOW:
            return True
        if key not in own or row["i"] in work and (moved or now - at.get((ref, key), -AGAIN) >= AGAIN):
            return True
        return (moved or (ref, key) not in at) and _stirs(session, menu, key)

    # What ended in a choice of hers comes last, because that ends the asking. So does what she came for:
    # her plan named "Accuse", and she was asked four times whether she accuses Chanel (AI-770).
    return sorted(filter(news, out), key=lambda r: (
        " ".join(r["label"].split()).casefold() in choices, r["i"] not in named, r["i"] not in work,
        r.get("topic_is_new") is not True, r["label"].casefold() not in _RUMORS))


def _is_list(menu: dict[str, Any]) -> bool:
    """The topic list, as against a question to answer: only the list can be left with Goodbye."""
    return menu.get("kind") == "dialogue" and any(o.get("label") == "Goodbye" for o in menu["options"])


def _pending(session: Any) -> set[str]:
    return set(getattr(getattr(session, "quest_updates", None), "pending", None) or ())


class _DialogueInterrupted(Exception):
    """Unwind the entire ask, including any follow-up trade or goodbye."""


def _guard(run: Any, menu: dict | None = None) -> None:
    s = run.s
    if menu is None and s.cur.get("top_menu") in (1001, 1011):
        menu = loot._menu(s)
    owner = getattr(s, "dialogue_owner", DialogueOwner)
    if cancel := owner.guard(s.cur, menu):
        # Never activate, click a default, or reuse a stale topic index.
        key = f"0x{owner.way_out(s.cur):02X}"
        obs = s.step(P.TurnFile(s.seq, 6, False, [f"0 key_down {key}", f"3 key_up {key}"]), "talk_cancel")
        run.steps += 1
        run.frames += obs.get("frames_run", 0)
        raise _DialogueInterrupted(cancel.result)


def _settle(run: Any) -> tuple[list[str], bool]:
    """Hear the lines out and close quest notices. (lines, whether the topic list or the world is back)."""
    lines: list[str] = []
    s = run.s
    for _ in range(loot.OPEN_WAITS):
        _guard(run)
        if s.cur.get("mode") == 1:
            return lines, True
        if s.cur.get("top_menu") == 1009 and skills.waiting_for_dialogue(s):
            heard = skills.advance_dialogue(s)
            run.steps += heard.get("waits") or 0
            lines += [x for x in heard["lines"] if x not in lines]
            continue
        menu = loot._menu(s)
        _guard(run, menu)
        if menu.get("kind") == "dialogue" and menu.get("options"):
            return lines, True
        # Only a notice approved by DialogueOwner can reach this click.
        if menu and len(menu.get("options") or ()) == 1 and menu.get("kind") != "dialogue":
            run.pick(menu["options"][0]["i"])
            continue
        if menu.get("options"):
            return lines, False
        run.step(None, "talk_wait", 30)
    return lines, False


def _counter(run: Any) -> str | None:
    """The menu that a service has opened, or None when they answer with words or not at all. It is what she
    asked for and no interruption: 17 plans opened a shop by name, and each was shut again at once."""
    s = run.s
    for _ in range(loot.OPEN_WAITS):
        if s.cur.get("mode") == 1 or skills.waiting_for_dialogue(s):
            return None
        kind = loot._menu(s).get("kind")
        if kind not in (None, "dialogue") and s.cur.get("top_menu") not in (1001, 1011) and (
                kind == v3.SCREENS.get(s.cur.get("top_menu"))):
            return kind
        run.step(None, "talk_wait", 30)
    return None


def _business(session: Any, menu: dict[str, Any], ref: str | None = None) -> dict[str, Any]:
    """Repairs, sales and purchases worth making with this person, while the talk is open. nat_01_zzb asked
    Sabine about everything twice, with 600 gold and a piece missing, and never opened her shop."""
    from vibqa.play import chores, heal_spells, market, preparation

    at = {o.get("label"): o["i"] for o in menu.get("options") or ()}
    name, out = str((menu.get("text") or [""])[-1]), {}
    if preparation.active(getattr(session, "goal", None)):
        if "Repair" in at and preparation.mending(session)[0]:
            out = chores.visit_smith(session, at["Repair"])
        elif "Barter" in at and any(market.business(session, name)):
            out = market.visit(session, at["Barter"])
    charms = liking.to_learn(session, ref)  # some answers wait for one, all over the game (AI-791)
    heals = heal_spells.from_them(session, ref) if market.SPELLS in at else []
    if market.SPELLS in at and (spells := [*dict.fromkeys(
            (*market.to_learn(session), *charms, *heals))]):  # with what the sale brought
        run = loot._Search(session)
        if out:
            _settle(run)
        gold = belongings.gold_count(session.cur.get("possessions") or {}) or 0
        more = market.learn(session, spells, most={
            **{c: liking.SPELL_SHARE * gold for c in charms},
            **{h: heal_spells.MOST * gold for h in heals}})
        out = {**out, **more, "steps": out.get("steps", 0) + run.steps + more["steps"],
               "frames": out.get("frames", 0) + run.frames + more["frames"],
               **{k: {**out.get(k, {}), **more.get(k, {})} for k in ("bought", "errand")}}
    if not out:
        return {}
    keep = ("repairs", "sold", "gold_gained", "bought", "errand", "put_on", "enchanted",
            "better_than_yours", "your_gold", "not_mended")
    return {"steps": out["steps"], "frames": out["frames"], **{k: out[k] for k in keep if out.get(k)}}


def _kept_back(session: Any, menu: dict[str, Any], asked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What they were just asked and tell only somebody they like better."""
    gates = getattr(session, "dialogue_gates", None)
    if not gates:
        return []
    who = (dialogue_gates._speaker(menu, gates) or "").casefold()
    at = _standing(session, who)
    needs = {topic.casefold(): n for topic, n in gates.gated(who, at["stages"], at["score"]).items()}
    now = -1 if at["score"] is None else at["score"]
    return [{"topic": row["topic"], "needs_disposition": needs[row["topic"].casefold()]} for row in asked
            if now < needs.get(row["topic"].casefold(), -1) and not row.get("quest_news")]


def _held_back(session: Any, menu: dict[str, Any], ref: str | None,
               asked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same, as far as she can change it."""
    held = _kept_back(session, menu, asked)
    return _winnable(session, menu, ref, [*put_off(session, menu), *held, *coldly(session, menu)]) or (
        win_first(session, menu, ref))


def _wanted(row: dict[str, Any]) -> str:
    """What somebody has to like her for: the answer that a topic leads to, or the topic itself."""
    return row.get("answer") or row["topic"]


def _winnable(session: Any, menu: dict[str, Any], ref: str | None,
              held: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What they hold back, when she can still do something about it."""
    memory = _memory(session)
    if not any(o.get("label") == "Persuasion" for o in menu.get("options") or ()):
        return []
    # Once the free rounds have done what they can, gold and a Charm are left. batch1_good_178 had 25,000 and
    # both of them, paid nothing, and went to Kithlan eight times by plan.
    last = ((getattr(memory, "contacts", None) or {}).get(ref) or {}).get("previous_persuasion") or {}
    who = (dialogue_gates._speaker(menu, session.dialogue_gates) or "").casefold() if held else ""
    if held and last.get("free_round") is False and _standing(session, who)["score"] is not None:
        terms = {"gold": last["bribe_gold"], "disposition_bonus": last["offered_bonus"]}
        purse = belongings.gold_count(session.cur.get("possessions") or {}) or 0
        if not liking.way(session, menu, _wanted(held[0]), terms, last["disposition"],
                          held[0]["needs_disposition"], liking.charm(session, ref), purse):
            return []
    return held


def _off_duty(session: Any, ref: str | None, labels: list[str]) -> str | None:
    """Someone with things to sell who offered nothing. shara_after_018 came to Sabine Laul with 38 weight of
    gear at a quarter to eight in the evening, and went away without a word on why."""
    world = getattr(session, "world", None)
    offers = ((getattr(world, "providers", None) or {}).get(ref) or {}).get("offers")
    if not offers or not labels or any(label in SERVICES for label in labels):
        return None
    from vibqa.play import market

    market.note_off_duty(session, ref)
    again = world.serves_again(ref, session.cur.get("game_hour"))
    return ("They do business, but offered none now."
            + (f" By their schedule they do again from {again:02d}:00. Come back then, or use wait_hour with "
               f"until {(again + 1) % 24}." if again is not None else ""))


def _stood_before(session: Any, ref: str | None, shown: str | None) -> str | None:
    """Who answers in place of `ref`, by the window. batch1_neutral_069 spoke to Velwyn Benirus, but
    Jesan Sextius stood in the same spot and answered. She took it for all Velwyn had to say (AI-856)."""
    if not ref or not shown or shown == session.name_of(ref, None):
        return None
    return next((r["ref"] for r in sorted(P.nearby_raw(session.cur), key=lambda r: r["dist"])
                 if r["type"] in ("NPC_", "CREA") and r["ref"] != ref and not r["dead"]
                 and session.name_of(r["ref"], r["base"]) == shown), None)


def _gold(obs: dict[str, Any]) -> int:
    return belongings.gold_count(obs.get("possessions") or {}) or 0


def ask(session: Any, ref: str | None = None, topic: str | None = None) -> dict[str, Any]:
    """Ask the speaker in an open conversation, or walk up to `ref`, ask and leave. With `topic` nothing but
    that line of their list, which may be a service: a bed for the night has no counter of its own."""
    run = loot._Search(session)
    try:
        return _ask(session, ref, run, topic)
    except _DialogueInterrupted as stop:
        result = stop.args[0]
        return {"outcome": result.status.value, "cause": result.cause.value, "retry": result.retry.value,
                "steps": run.steps, "frames": run.frames, "rules": RULES}


def _line(menu: dict[str, Any], topic: str) -> list[dict[str, Any]]:
    return [row for row in menu.get("options") or ()
            if " ".join(str(row.get("label")).split()).casefold() == topic.casefold()]


def _ask(session: Any, ref: str | None, run: Any, topic: str | None = None,
         once_more: bool = False) -> dict[str, Any]:
    """`once_more`: they have just ended the talk with their greeting."""
    _guard(run)
    heard: list[str] = []
    cut, session._asking = getattr(session, "_asking", None), None
    to_charm, session._charm_next = getattr(session, "_charm_next", None), None
    charmed: dict[str, Any] = {}
    speaker, key = getattr(_memory(session), "_speaker", None), dialogue_gates.GREETING.casefold()
    anew = session.cur.get("mode") != 1 and not topic and warmer(session, loot._menu(session), speaker)
    if to_charm or anew:  # nobody casts in the middle of a talk, and they greet her only as it begins
        if to_charm:
            quest_memory(session).charmed[to_charm] = loot._hours(session)
        quest_memory(session).put_off.discard((speaker, key))
        bye = next((o for o in loot._menu(session).get("options") or () if o.get("label") == "Goodbye"), None)
        if bye is not None:
            run.pick(bye["i"])
            _settle(run)
            ref = to_charm or speaker
    start = session.cur

    missed: dict[str, Any] = {}

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": run.steps, "frames": run.frames, "rules": RULES, **missed,
                **more}

    if start.get("mode") == 1:
        if not ref:
            return end("no_conversation", hint="Name the person: ask {\"ref\"}.")
        if skills._hostiles(start, skills.HOSTILE_NEAR):
            return end("hostile_near", whom=session.name_of(ref, None),
                       hint="No talk with an enemy this near. Fight it or lose it first, then ask.")
        if not to_charm and not has_news(session, ref) and (often := _branches(session).tired(
                ref, dialogue_gates.GREETING, loot._hours(session), _quests_at(session))
        ) and not _worth_it(session, ref):
            return end("nothing_new", hint=(
                f"{session.name_of(ref, None) or 'They'} only ever asks you the same. You have given every "
                f"answer, {often} times over, and nothing came of it. Talking leads no further here: do "
                "something else, and come back when a quest has moved on."))

        def dead() -> bool:
            return bool((skills._find(session.cur, ref) or {}).get("dead"))

        opened, rises = True, revived.rises(session, ref)
        # Someone in motion slips from under the crosshair, and someone asleep only wakes up. Burd and
        # Pinarus never heard her, and she wrote them off. Bittneld answered the second time (AI-443).
        for _ in range(SPEAKS):
            if dead() if not rises else not (
                    revived.stands(session, ref) or revived.await_(session, ref, run)):
                break
            walk = skills.go_to(session, ref)
            run.steps, run.frames = run.steps + walk["steps"], run.frames + walk["frames"]
            if walk["outcome"] == "menu_opened":
                # A quest's notice, or they spoke first. Burd turned round for the talk she had just asked for
                # as she began to ask. That ended 11 of 398 asks, and she went on by hand (AI-447).
                heard, _ = _settle(run)
                if session.cur.get("mode") == 1:
                    continue
                who = (loot._menu(session).get("text") or [None])[-1]
                if who != session.name_of(ref, None):
                    return end("menu_opened", hint=f"{who or 'Something'} came first. See to it, then ask.")
                break
            if rises and dead():  # slain while she was on the way
                continue
            if walk["outcome"] != "arrived":
                return end(walk["outcome"], hint=walk.get("hint") or "You did not get to them.", **{
                    k: walk[k] for k in ("via_ref", "via_leads_to", "door_chain") if walk.get(k)})
            if dead():  # it only shows from near, or they died on the way
                break
            if to_charm == ref and not charmed:
                charmed = liking.cast(session, ref)
                run.steps, run.frames = run.steps + charmed["steps"], run.frames + charmed["frames"]
                if session.cur.get("mode") != 1 or skills._hostiles(session.cur, skills.HOSTILE_NEAR):
                    return end("interrupted", hint="The Charm did not go as it should. Look around first.")
            if companions.wait_for(session, lambda: run.step({"type": "wait", "ms": 1000}, "talk_wait")):
                continue  # the one she wants to speak to may have moved on meanwhile
            # Crouched, she reaches into their pockets instead. life_01_038 wanted to talk to Quill-Weave, had
            # the pickpocket window open and a bounty of 25 gold (AI-481).
            if (session.cur.get("body") or {}).get("sneaking"):
                run.step({"type": "press", "key": "sneak"}, "talk_stand", 30)
            run.step({"type": "activate"}, "talk_open")
            if session.cur.get("mode") != 1 or whereabouts.left(session, ref):
                break
        if session.cur.get("mode") == 1 and (dead() or rises and not revived.stands(session, ref)):
            whom = session.name_of(ref, None) or "The one you wanted"
            if rises:
                return end("already_dead", hint=(
                    f"{whom} dies here and the quest brings them back to life, but not just now. Leave this "
                    "place by a door, come back in, and ask them at once."))
            return end("already_dead",
                       hint=f"{whom} is dead and tells nobody anything. Find another way to go on.")
    else:
        memory = _memory(session)
        ref = getattr(memory, "_speaker", None)
        opened = bool(ref) and ref == cut  # on with the talk she had begun, before they asked her something
    lines, listed = _settle(run)
    lines = [*heard, *lines]
    menu = loot._menu(session)
    name = (menu.get("text") or [None])[-1] if menu.get("kind") == "dialogue" else None
    if opened and (other := _stood_before(session, ref, name)):
        missed["not_reached"] = (f"{session.name_of(ref, None) or 'The one you wanted'} was not asked: "
                                 f"{name} stood in front and answered. Ask again from another side.")
        ref = other
    elif memory_name := ((getattr(_memory(session), "contacts", None) or {}).get(ref) or {}).get("person"):
        name = memory_name
    elif opened:
        name = session.name_of(ref, None) or name
    if not _is_list(menu):
        # A greeting and nothing more, or a question at once.
        choice = [o["label"] for o in menu.get("options") or ()]
        # Orok gro-Ghoth went through the castle door as shara_after_015 spoke to him.
        if opened and not lines and session.cur.get("mode") == 1 and (gone := whereabouts.left(session, ref)):
            door = session.name_of(gone.door, None) if gone.door else None
            return end("left", speaker={"ref": ref, "name": name}, asked=[],
                       hint=f"They went through {door or 'a door'} before you could speak.")
        session._asking = ref if choice else None
        if opened and not choice and session.cur.get("mode") == 1 and _SEAT.search(" ".join(lines)) and (
                not skills.seated(session.cur)):
            # Haskill, Baurus and the sponsor say nothing else to whoever stands. batch1_neutral_118 asked
            # Haskill twice, and left him (AI-910).
            from vibqa.play import seats

            sat = seats.sit(session, ref)
            if sat["outcome"] != "no_free_seat":
                return {**sat, "steps": run.steps + sat["steps"], "frames": run.frames + sat["frames"],
                        "speaker": sat.get("speaker") or {"ref": ref, "name": name}, "offered_seat": lines}
        # Some things they say before all else, and only once. Owyn pays for a match with such a greeting, and
        # it ends the talk. Of 15 winners none asked him again at once, and the next match came 1 to 5 minutes
        # later.
        if opened and lines and not choice and not once_more and session.cur.get("mode") == 1 and (
                topic or _gold(session.cur) > _gold(start)) and not whereabouts.left(session, ref):
            then = _ask(session, ref, run, topic, True)
            if then.get("speaker"):
                return {**then, "greeting": list(dict.fromkeys([*lines, *then.get("greeting", ())]))}
        return end("choice" if choice else "greeting_only" if session.cur.get("mode") == 1 else "no_topics",
                   speaker={"ref": ref, "name": name}, asked=[], greeting=lines,
                   **({"choose": choice} if choice else {}),
                   **({"hint": "They did not hear you, which is no answer. Speak to them again when they "
                       "stand still or are awake."} if opened and not lines and not choice else {}))
    before, asked, seen, skipped_alignment = _pending(session), [], set(), []
    outcome, choice = "done", []
    if topic and not _line(menu, topic):
        missed["not_offered"] = topic
    while len(asked) < (1 if topic else MOST):
        _guard(run)
        rows = _line(menu, topic) if topic else topics(session, menu, ref, seen)
        if not rows:
            break
        label = " ".join(rows[0]["label"].split())
        seen.add(label.casefold())
        if refusal := refused_offer(session, menu, label):
            skipped_alignment.append({"topic": label, "quest": refusal[0], "reason": refusal[1]})
            if topic:
                break
            continue
        quest_memory(session).put_off.discard((ref, label.casefold()))
        had, which = _pending(session), _answer(session, ref, label)
        if run.pick(rows[0]["i"]) != "clicked":
            # The list may have moved, and its numbers with it: "Rumors" had become the barter button.
            _guard(run)
            menu = loot._menu(session)
            if not _is_list(menu):
                break
            continue
        quest_memory(session).asked_at[ref, label.casefold()] = loot._hours(session)
        if which is not None:
            _branches(session).note(ref, label, which)
        if label in SERVICES and _counter(run):
            return end("opened", speaker={"ref": ref, "name": name}, asked=[], services=[label],
                       hint=f"{label} is open before you: do there what you came for, or leave with Exit.")
        reply, listed = _settle(run)
        news = sorted(_pending(session) - had)
        asked.append({"topic": label, "reply": " ".join(reply)[:400],
                      **({"quest_news": news} if news else {})})
        menu = loot._menu(session)
        if session.cur.get("mode") == 1:
            outcome = "closed"  # they ended it: refused, or gone to do something
            break
        if not listed or not _is_list(menu):
            outcome, choice = "choice", [o["label"] for o in menu.get("options") or ()]
            session._asking = ref  # see `on_with_it`
            break
    quest_memory(session).ask_anew.discard(ref)
    trade: dict[str, Any] = {}
    held: list[dict[str, Any]] = []
    shy: list[dict[str, Any]] = []
    cold: list[dict[str, Any]] = []
    labels = [str(o.get("label")) for o in menu.get("options") or ()] if outcome == "done" else []
    if outcome == "done" and opened:
        _guard(run)
        trade = _business(session, menu, ref)
        run.steps += trade.pop("steps", 0)
        run.frames += trade.pop("frames", 0)
        if trade:
            _settle(run)
            menu = loot._menu(session)
        held = _held_back(session, menu, ref, asked)
        shy = put_off(session, menu)
        cold = [] if held else [*_kept_back(session, menu, asked), *coldly(session, menu)]
        liking.note(session, ref, str(name), asked, cold)
        quest_memory(session).put_off.update(
            (ref, what.casefold()) for row in (*shy, *held) if row in shy or "answer" in row
            for what in {row["topic"], _wanted(row)})
        bye = next((o for o in menu.get("options") or () if o.get("label") == "Goodbye"), None)
        if bye is not None and not held:
            _guard(run)
            run.pick(bye["i"])
            _settle(run)
    news = sorted(_pending(session) - before)
    offers = [o["label"] for o in menu.get("options") or () if o.get("label") in (*SERVICES, "Bed")]
    shut = _off_duty(session, ref, labels)
    # shara_after_048 had to be let in to the prisoner again, and "Visit a prisoner" was not even mentioned.
    heard = set() if asked else _heard(session, ref)
    told = [label for label in labels if label.casefold() in heard and not is_service(label)]
    shown = _to_show(session, menu, ref) if labels else {}
    if labels:
        _wants(session, menu, ref)
    sought.note(session, menu if labels else None)
    # A talk that has closed says nothing about what was left out.
    hers = [r for r in committing(session, menu) if r["topic"].casefold() not in seen] if labels else []
    lacks = {label: shown[key][1] for label in labels if not shown.get(key := label.casefold(), (True,))[0]}
    if outcome == "done" and opened and not held:
        hearsay.note(session, ref)
    # Rosentia's ring took life_01_035 five decisions to put on (AI-459).
    worn = [] if skills._hostiles(session.cur, skills.HOSTILE_NEAR) else run.dress()
    alignment_refused = (
        refused_offer(session, menu, previous_topic=asked[-1]["topic"] if asked else None)
        if outcome == "choice" else None
    )
    hint = ""  # one, and the first of these: canvas_6 ended because there were two (AI-794)
    if outcome == "choice":
        hint = (f"This offer for {alignment_refused[0]!r} conflicts with your alignment: "
                f"{alignment_refused[1]} Decline or exit instead of accepting."
                if alignment_refused else
                "They wait for an answer. Quests cost nothing to accept: they stay in the log until you are "
                "ready. Answer with menu_select, then ask again.")
    elif held:
        hint = ("They would tell more if they liked you better. You are still talking to them: choose "
                "Persuasion, its rounds are free.")
    elif shy:
        hint = ("Asked about this now, they end the talk. They have to like you better first. The free "
                "rounds, a Charm and the gold for it are used up. " + (
                    f"A Charm to buy: {sold}." if (sold := liking.teachers(session)) else
                    "More gold or Speechcraft would help."))
    elif cold:
        what = cold[0]["topic"]
        tell = "talk" if what == dialogue_gates.GREETING else f"tell of {what!r}"
        hint = (f"They {tell} only from a disposition of "
                f"{cold[0]['needs_disposition']} on. The free rounds, a Charm and your gold do not get "
                "there. Do not ask again before you have a stronger Charm, more Speechcraft or much more "
                "gold: find another way.")
    elif hers:
        hint = (f"You did not ask about {' or '.join(repr(r['topic']) for r in hers)}: that takes the quest "
                "one of these ways, for good. If it is your way, ask them again with the topic's name in "
                "your plan.")
    elif lacks:
        hint = ("They have another answer for whoever carries this. It is not in your pack: get it, then ask "
                "again.")
    elif told:
        hint = 'Nothing new. To ask for one of these again, name it: ask with "topic".'
    if "Bed" in offers and not hint:
        hint = 'To rent a bed here: ask with "topic": "Bed".'
    if missed.get("not_offered") and outcome == "done" and not held and not cold:
        outcome, hint = "no_topics", f"{topic!r} is not in their list now."
    return end(outcome, speaker={"ref": ref, "name": name}, asked=asked,
               **({"greeting": lines} if lines else {}), **({"quest_news": news} if news else {}),
               **({"put_on": worn} if worn else {}),
               **({"enchanted": run.enchanted} if run.enchanted else {}),
               **({"charm": charmed["spell"]} if charmed.get("spell") else {}),
               **({"services": offers} if offers else {}), **trade,
               **({"no_business_now": shut} if shut else {}),
               **({"held_back": held} if held else {}),
               **({"not_asked": shy, "now_liked": _standing(session, str(name).casefold())["score"]}
                  if shy and not held else {}),
               **({"your_choice": hers} if hers else {}),
               **({"told_before": told} if told else {}), **({"needs_item": lacks} if lacks else {}),
               **({"skipped_alignment": skipped_alignment} if skipped_alignment else {}),
               **({"alignment_refused": {"quest": alignment_refused[0], "reason": alignment_refused[1]}}
                  if alignment_refused else {}),
               **({"choose": choice} if outcome == "choice" else {}), **({"hint": hint} if hint else {}))


def on_with_it(session: Any, menu: dict[str, Any], ref: str | None) -> bool:
    """A question of theirs broke off her asking. It is answered, and there is more to ask that does not end
    in one again. Count Caro wants to hear of the Orc each time, and she never got past that (AI-714)."""
    if not ref or ref != getattr(session, "_asking", None) or not _is_list(menu):
        return False
    ends = {t.casefold() for who, t in getattr(_memory(session), "choices", None) or () if who == ref}
    if _winnable(session, menu, ref, put_off(session, menu)) or win_first(session, menu, ref):
        return True
    return any(" ".join(r["label"].split()).casefold() not in ends for r in topics(session, menu, ref, set()))


def people(session: Any) -> list[dict[str, Any]]:
    """Living, friendly, named people near who were not asked yet, nearest first."""
    from vibqa.play import curiosity

    memory = _memory(session)
    if memory is None or (session.cur or {}).get("mode") != 1:
        return []
    at = {r["ref"]: r["pos"] for r in P.nearby_raw(session.cur)}
    return [who for who in curiosity.unasked(session, {
        r for r, c in memory.contacts.items() if c.get("asked") == RULES})
        if not levers.locked_off(session, at.get(who["ref"]))]


def open_quests(session: Any) -> list[dict[str, Any]]:
    """Quests in the saved journal that are not finished, newest entry each, with the reviewed risk if any."""
    saved, master = getattr(session, "saved_journal", None), getattr(session, "quest_catalog", None) or {}
    cards = {c["title"].casefold(): c for c in opportunities._job_reference()[0]}
    done = {t.casefold() for t in getattr(session, "completed_quests", None) or ()}
    now = quest_log.current(session)
    live = getattr(getattr(session, "quest_updates", None), "live", None) or {}
    out, seen = [], set()
    for form, stage, item in getattr(saved, "entries", None) or ():
        quest = master.get(form)
        if quest is None or form in seen:
            continue
        seen.add(form)  # the first entry is the latest
        key = quest.title.casefold()
        if key in NOT_YET or key in done or item in quest.completes or form in saved.done:
            continue
        recorded = [(s, i) for f, s, i in saved.entries if f == form]
        text = quest_log.further_on(quest, recorded, live.get(key)) or now.get(
            quest.title) or quest_log._entry_text(quest, stage, item) or ""
        out.append({"title": quest.title, "entry": text[:160], "text": text, **(
            {"risk": cards[key]["risk"]} if key in cards else {})})
    return out


def leads(session: Any) -> list[dict[str, Any]]:
    """Reviewed quests not in the log yet, those of this town first."""
    world = getattr(session, "world", None)
    obs = getattr(session, "cur", None) or {}
    here = world.region(obs["cell_id"]).casefold() if world and obs.get("cell_id") else ""
    saved, master = getattr(session, "saved_journal", None), getattr(session, "quest_catalog", None) or {}
    known = {master[f].title.casefold() for f, _, _ in getattr(saved, "entries", None) or () if f in master}
    known |= {t.casefold() for t in getattr(session, "completed_quests", None) or ()}
    updates = getattr(session, "quest_updates", None)  # begun since the last save
    known |= {*(getattr(updates, "pending", None) or ()), *(getattr(updates, "live", None) or ())}
    curated = [opportunities._adjusted_arena(session, c)
               for c in opportunities._job_reference()[0]
               if c["title"].casefold() not in known and not alignment.refuses(session, c["title"])]
    curated_titles = {c["title"].casefold() for c in curated}
    synthesized = [
        c for c in opportunities.quest_leads(session)
        if c["title"].casefold() not in known and c["title"].casefold() not in curated_titles
    ]
    rows = [*curated, *synthesized]
    return sorted(rows, key=lambda c: (c["area"].casefold() != here, c.get("priority", 1)))


def not_given(session: Any, query: Any) -> str | None:
    """She looks for a quest by its title that nobody gave her yet. life_01_035 crossed the province to the
    Desolate Mine, went in, and turned back to ask Burz gro-Khash for the contract (AI-461)."""
    term = " ".join(str(query or "").casefold().split())
    card = next((c for c in opportunities._job_reference()[0] if c["title"].casefold() == term), None)
    if not card or card not in leads(session):
        return None
    return f"Nobody has given you the quest {card['title']} yet. It begins in {card['area']}: {card['start']}"
