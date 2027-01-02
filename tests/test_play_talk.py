"""One action asks a person everything new, and quests pile up in the log (AI-364)."""

from types import SimpleNamespace

import pytest

from vibqa.play import (
    belongings,
    curiosity,
    dialogue_gates,
    loot,
    market,
    onward,
    opportunities,
    preparation,
    protocol,
    quest_log,
    seats,
    skills,
    talk,
    tracker,
    v3,
    whereabouts,
)
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry

REF = "0002350D"


def _session(monkeypatch, replies, mode=2):
    """`replies` is topic -> (reply, quest title or None, what comes next: list, choice or closed)."""
    memory = curiosity.Memory()
    s = SimpleNamespace(
        cur={"mode": mode, "top_menu": 1009 if mode == 2 else 0, "nearby": []}, saved_journal=None,
        progress=SimpleNamespace(curiosity=memory), quest_updates=SimpleNamespace(pending=set()),
        quest_catalog={}, completed_quests=[], name_of=lambda ref, base: "Sabine Laul", clicked=[])
    at = {"screen": "list", "line": None}

    def menu(session):
        if s.cur["mode"] == 1:
            return {}
        if at["screen"] == "choice":
            return {"kind": "dialogue", "text": ["Sabine Laul"],
                    "options": [dict(i=0, label="Yes, I'll help."), dict(i=1, label="No.")]}
        if at["screen"] == "notice":
            return {"kind": "message", "text": ["Quest added"], "options": [dict(i=0, label="Ok")]}
        rows = [dict(i=i, label=t) for i, t in enumerate(replies)]
        return {"kind": "dialogue", "text": ["Sabine Laul"], "options": [*rows, dict(i=99, label="Goodbye")]}

    def pick(session, i):
        if at["screen"] == "notice":
            at["screen"] = "list"
        elif i == 99:
            s.clicked.append("Goodbye")
            s.cur = {"mode": 1, "nearby": []}
        else:
            topic = list(replies)[i]
            s.clicked.append(topic)
            at["line"], quest, after = replies[topic]
            if quest:
                s.quest_updates.pending.add(quest)
            at["next"] = after
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    def advance(session):
        line, at["line"] = at["line"], None
        at["screen"] = at["next"]
        if at["screen"] == "closed":
            s.cur = {"mode": 1, "nearby": []}
        return {"lines": [line], "waits": 1, "outcome": "topics"}

    def step(self, action, kind, frames=6):
        assert action == {"type": "activate"}
        s.cur = {"mode": 2, "top_menu": 1009}

    monkeypatch.setattr(loot, "_menu", menu)
    monkeypatch.setattr(skills, "menu_select", pick)
    monkeypatch.setattr(skills, "waiting_for_dialogue", lambda session: at["line"] is not None)
    monkeypatch.setattr(skills, "advance_dialogue", advance)
    monkeypatch.setattr(skills, "_hostiles", lambda *a: [])
    monkeypatch.setattr(skills, "go_to", lambda session, ref: dict(outcome="arrived", steps=1, frames=1))
    monkeypatch.setattr(loot._Search, "step", step)
    return s


TOPICS = {
    "Chorrol": ("A fine town.", None, "list"), "Barter": ("", None, "list"),
    "Missing Daughter": ("She is gone.", "Sins of the Father", "notice"),
    "Rumors": ("A door in the bay.", None, "list"), "Reynald Jemane": ("Always drunk.", None, "list")}


def test_ask_walks_up_asks_everything_new_and_leaves(monkeypatch):
    s = _session(monkeypatch, TOPICS, mode=1)
    out = talk.ask(s, REF)
    # No service, no town talk. Paid work first (Reynald's), then rumors.
    assert s.clicked == ["Reynald Jemane", "Rumors", "Missing Daughter", "Goodbye"]
    assert out["outcome"] == "done" and s.cur["mode"] == 1
    assert out["quest_news"] == ["Sins of the Father"] and out["services"] == ["Barter"]
    assert [r["topic"] for r in out["asked"]] == s.clicked[:-1]

    memory = s.progress.curiosity
    memory.observe(dict(action=dict(type="ask", ref=REF), result=dict(go_to=out),
                        model_obs=dict(place="Guild"), model_obs_after=dict(mode="game", place="Guild")))
    assert memory.contacts[REF]["asked"] and memory.contacts[REF]["person"] == "Sabine Laul"
    assert not talk.topics(s, {"options": [dict(i=0, label="Rumors")]}, REF, set())
    # Another person can say something else on the same topic: the quest giver among the gossips.
    memory._answers["00000003", "Reynald Jemane"] = curiosity._Answer("Drunk.", False, 1)
    for topic in ("Rumors", "Reynald Jemane"):
        assert talk.topics(s, {"options": [dict(i=0, label=topic)]}, "00000002", set())


def test_one_line_of_theirs_is_asked_by_name_also_a_bed(monkeypatch):
    """Veyrala had to rent a room for a quest and asked the innkeeper four times, but never for the bed."""
    lines = {"Rumors": ("Mice.", None, "list"), "Bed": ("10 gold.", None, "choice")}
    s = _session(monkeypatch, lines, mode=1)
    out = talk.ask(s, REF)
    assert s.clicked == ["Rumors", "Goodbye"] and '"topic": "Bed"' in out["hint"]
    s = _session(monkeypatch, lines, mode=1)
    out = talk.ask(s, REF, "bed")
    assert s.clicked == ["Bed"] and out["outcome"] == "choice" and out["choose"] == ["Yes, I'll help.", "No."]
    s = _session(monkeypatch, {"Rumors": ("Mice.", None, "list")}, mode=1)
    out = talk.ask(s, REF, "Bed")
    assert s.clicked == ["Goodbye"] and out["outcome"] == "no_topics" and out["not_offered"] == "Bed"


@pytest.mark.parametrize("label, top, kind", [
    ("Buy spells", 1037, "spell_shop"), ("Barter", 1008, "container"), ("Repair", 1035, "item_selection")])
def test_a_service_asked_for_by_name_stays_open(monkeypatch, label, top, kind):
    """17 plans asked for Barter by name, and each shop was shut again as an interruption of the talk."""
    s = _session(monkeypatch, {"Rumors": ("Mice.", None, "list"), label: ("", None, "list")}, mode=1)
    talks, picks = loot._menu, skills.menu_select

    def pick(session, i):
        out = picks(session, i)
        if s.clicked[-1] == label:
            s.cur = {"mode": 2, "top_menu": top}
        return out

    monkeypatch.setattr(skills, "waiting_for_dialogue", lambda session: False)
    monkeypatch.setattr(skills, "menu_select", pick)
    monkeypatch.setattr(loot, "_menu", lambda session: talks(session) if s.cur.get("top_menu") != top else {
        "kind": kind, "options": [dict(i=3, label="Exit")]})
    out = talk.ask(s, REF, label)
    assert out["outcome"] == "opened" and out["services"] == [label] and s.cur["top_menu"] == top
    assert ActionResult.from_legacy("ask", out).status is ActionStatus.DONE


def test_a_ring_for_a_reward_goes_on_after_the_talk(monkeypatch):
    # AI-459: life_01_035 opened the inventory, its tab, the list and the ring, and closed it: five decisions.
    s, put_on = _session(monkeypatch, TOPICS, mode=1), []
    monkeypatch.setattr(loot.bonuses, "to_put_on", lambda session: ["Ring of Eidolon's Edge"])
    monkeypatch.setattr(loot._Search, "wear", lambda run, names, arm=None: (
        put_on.append(run.s.cur["mode"]) or names))
    assert talk.ask(s, REF)["put_on"] == ["Ring of Eidolon's Edge"] and put_on == [1]

    s = _session(monkeypatch, TOPICS, mode=1)
    monkeypatch.setattr(skills, "_hostiles", lambda obs, near: s.clicked)  # someone attacks during the talk
    assert "put_on" not in talk.ask(s, REF)


def test_a_talk_that_began_on_the_way_is_gone_on_with(monkeypatch):
    s = _session(monkeypatch, TOPICS, mode=1)

    def met(session, ref):
        s.cur = {"mode": 2, "top_menu": 1009}  # they spoke first
        return dict(outcome="menu_opened", steps=1, frames=1)

    monkeypatch.setattr(skills, "go_to", met)
    out = talk.ask(s, REF)
    assert out["outcome"] == "done" and s.clicked[-1] == "Goodbye" and len(out["asked"]) == 3

    s = _session(monkeypatch, TOPICS, mode=1)
    monkeypatch.setattr(skills, "go_to", met)
    s.name_of = lambda ref, base: "Reynald Jemane"  # but someone else did
    out = talk.ask(s, REF)
    assert out["outcome"] == "menu_opened" and "Sabine Laul" in out["hint"] and not s.clicked


def test_a_notice_on_the_way_to_someone_is_closed(monkeypatch):
    s = _session(monkeypatch, TOPICS, mode=1)
    walks = []

    def walk(session, ref):
        walks.append(ref)
        if len(walks) == 1:
            s.cur = {"mode": 2, "top_menu": 1001}
        return dict(outcome="menu_opened" if len(walks) == 1 else "arrived", steps=1, frames=1)

    menu, pick = loot._menu, skills.menu_select
    notice = {"kind": "generic", "text": ["The enemy agent is dead."], "options": [dict(i=0, label="Ok")]}

    def click(session, i):
        if s.cur.get("top_menu") == 1001:
            s.cur = {"mode": 1, "nearby": []}
            return {"outcome": "clicked", "steps": 1, "frames": 1}
        return pick(session, i)

    monkeypatch.setattr(skills, "go_to", walk)
    monkeypatch.setattr(loot, "_menu", lambda x: notice if s.cur.get("top_menu") == 1001 else menu(x))
    monkeypatch.setattr(skills, "menu_select", click)
    out = talk.ask(s, REF)
    assert len(walks) == 2 and out["outcome"] == "done" and len(out["asked"]) == 3


def test_work_is_asked_about_again_after_an_hour(monkeypatch):
    # onward_try_003: "Find me when Falcar's not around, and then we'll talk", and `ask` never did.
    s = _session(monkeypatch, {"Recommendation": ("Falcar is here.", None, "list"),
                               "Rumors": ("Nothing.", None, "list")}, mode=1)
    s._stash = {"hours": 5.0}

    def ask():
        s.clicked.clear()
        s.cur = {"mode": 1, "nearby": []}
        s.progress.curiosity.observe(dict(
            action=dict(type="ask", ref=REF), result=dict(go_to=talk.ask(s, REF)),
            model_obs=dict(place="Guild"), model_obs_after=dict(mode="game", place="Guild")))
        return s.clicked[:-1]

    assert ask() == ["Recommendation", "Rumors"] and ask() == []
    s._stash["hours"] = 6.5
    assert ask() == ["Recommendation"] and ask() == []


@pytest.mark.parametrize("quests, again", [({7}, True), ({8}, False)])
def test_what_can_move_an_open_quest_is_asked_again_when_things_moved_on(monkeypatch, quests, again):
    """rt_shara_41 closed the gate before Anvil, went back to the Countess three times and never asked about
    the soldiers for Bruma again: she had asked before, and been refused (AI-663)."""
    s = _session(monkeypatch, {"Aid for Bruma": ("I cannot.", None, "list")}, mode=1)
    s._stash = {"hours": 5.0}
    s.dialogue_gates = dialogue_gates.Gates(stirs={("sabine laul", "aid for bruma"): frozenset({7})})
    monkeypatch.setattr(quest_log, "stages_now", lambda session: dict.fromkeys(quests, 25))

    def ask():
        s.clicked.clear()
        s.cur = {"mode": 1, "nearby": []}
        s.progress.curiosity.observe(dict(
            action=dict(type="ask", ref=REF), result=dict(go_to=talk.ask(s, REF)),
            model_obs=dict(place="Castle"), model_obs_after=dict(mode="game", place="Castle")))
        talk.spoken(s, REF)
        return s.clicked[:-1]

    s.quest_updates = SimpleNamespace(moves=1, pending=set())
    assert ask() == ["Aid for Bruma"] and ask() == []
    s.quest_updates.moves = 2  # the gate is closed
    assert ask() == (["Aid for Bruma"] if again else []) and ask() == []
    s._asked_at.clear()  # another session: nobody knows any more when that was
    assert ask() == (["Aid for Bruma"] if again else [])


def test_the_topic_she_is_here_for_comes_first_heard_or_not(monkeypatch):
    """rt_shara_53 was to choose "Aid for Bruma" from Count Caro and left it out twice (AI-714)."""
    s = _session(monkeypatch, {"Leyawiin": ("A city.", None, "list"), "Rumors": ("Nothing.", None, "list"),
                               "Aid for Bruma": ("You have my soldiers.", None, "list")}, mode=1)
    s._stash = {"hours": 5.0}
    s.progress.curiosity._answers = {(REF, "Aid for Bruma"): 1, (REF, "Rumors"): 1}
    assert talk.ask(s, REF)["asked"] == []
    s.cur, s.purpose = {"mode": 1, "nearby": []}, "asking Sabine Laul Choose Aid for Bruma now."
    s.clicked.clear()
    assert [a["topic"] for a in talk.ask(s, REF)["asked"]] == ["Aid for Bruma"]
    s.cur = {"mode": 1, "nearby": []}
    assert talk.ask(s, REF)["asked"] == []  # just now
    s.purpose = "Report to the Count of Aid for Brumally."
    assert not talk.meant(s, "Aid for Bruma") and not talk.meant(s, "Aid")


def test_answered_she_goes_on_with_what_she_came_to_ask(monkeypatch):
    s = _session(monkeypatch, {"Rumors": ("Will you help?", None, "choice"), "Bandits": ("x", None, "list")},
                 mode=1)
    s.progress.curiosity.choices = set()
    assert talk.ask(s, REF)["outcome"] == "choice"
    rows = [{"i": i, "label": t} for i, t in enumerate(("Bandits", "Rumors", "Goodbye"))]
    menu = {"kind": "dialogue", "text": ["Sabine Laul"], "options": rows}
    s.progress.curiosity.choices = {(REF, "Rumors")}
    assert talk.on_with_it(s, menu, REF) and not talk.on_with_it(s, menu, "0x00000009")
    assert not talk.on_with_it(s, {**menu, "options": rows[1:]}, REF)  # that would end the same way
    s._asking = None
    assert not talk.on_with_it(s, menu, REF)


@pytest.mark.parametrize("stage, plan, asked", [
    (70, "Obtain the letter unseen.", ["Rumors"]), (60, "", ["Rumors"]),
    (70, "Say Follow Me to Ulrich.", ["Follow Me", "Rumors"]), (76, "", ["Rumors"])])
def test_what_takes_a_quest_down_one_of_its_ways_is_not_asked_by_the_way(monkeypatch, stage, plan, asked):
    """batch1_good_053 asked Ulrich about everything. "Follow Me" took the letter away (AI-831)."""
    topics = {"Follow Me": ("Lead on.", None, "list"), "Rumors": ("No.", None, "list")}
    s = _session(monkeypatch, topics, mode=1)
    quest = 0x17838
    s.quest_catalog = {quest: SimpleNamespace(title="Corruption and Conscience", entries=())}
    s.saved_journal, s.purpose = SimpleNamespace(), plan
    s.dialogue_gates = dialogue_gates.Gates(moves={
        ("sabine laul", "follow me"): ((quest, ((4, 75.0),), 75),)})
    monkeypatch.setattr(quest_log, "stages", lambda saved: {quest: stage})
    out = talk.ask(s, REF)
    if stage == 76:  # it has been said, and moves nothing any more
        assert "your_choice" not in out
        return
    assert [r["topic"] for r in out["asked"]] == asked
    left = "Follow Me" not in asked
    assert ("your_choice" in out) is left and ("'Follow Me'" in out.get("hint", "")) is left
    menu = {"kind": "dialogue", "text": ["Sabine Laul"],
            "options": [dict(i=0, label="Follow Me"), dict(i=99, label="Goodbye")]}
    opportunities._moving_topics(s, menu)
    assert "Llevana's way" in menu["options"][0]["commits_you"] and "ask_first" not in menu["options"][1]


def test_a_question_is_left_to_the_player(monkeypatch):
    s = _session(monkeypatch, {"Rumors": ("Will you help?", None, "choice"), "Bandits": ("x", None, "list")})
    out = talk.ask(s)
    assert out["outcome"] == "choice" and out["choose"] == ["Yes, I'll help.", "No."]
    assert s.clicked == ["Rumors"] and s.cur["mode"] == 2


def test_an_open_conversation_stays_open_and_a_closed_one_ends_it(monkeypatch):
    s = _session(monkeypatch, {"Rumors": ("Nothing.", None, "list")})
    assert talk.ask(s)["outcome"] == "done" and s.clicked == ["Rumors"] and s.cur["mode"] == 2
    s = _session(monkeypatch, {"Rumors": ("Go away.", None, "closed"), "Bandits": ("x", None, "list")})
    assert talk.ask(s)["outcome"] == "closed" and s.clicked == ["Rumors"]


def test_nobody_is_asked_with_an_enemy_near(monkeypatch):
    s = _session(monkeypatch, TOPICS, mode=1)
    monkeypatch.setattr(skills, "_hostiles", lambda *a: [1])
    assert talk.ask(s, REF)["outcome"] == "hostile_near" and not s.clicked


@pytest.mark.parametrize("known", [True, False])
def test_the_dead_are_not_asked(monkeypatch, known):
    """batch1_good_124 t5099 asked Eldamil, who lay dead: that opened the body, and Escape the pause menu."""
    s, walks = _session(monkeypatch, TOPICS, mode=1), []
    body = {"pos": [0, 0, 0], "nearby": [{"ref": f"0x{REF}", "ft": 35, "pos": [0, 0, 0], "dead": 1}]}
    if known:
        s.cur.update(body)
    monkeypatch.setattr(skills, "go_to", lambda session, ref: walks.append(ref) or s.cur.update(body) or dict(
        outcome="arrived", steps=1, frames=1))
    monkeypatch.setattr(loot._Search, "step", lambda *a: pytest.fail("she spoke to a body"))
    out = talk.ask(s, REF)
    assert out["outcome"] == "already_dead" and "dead" in out["hint"] and len(walks) == (not known)
    result = ActionResult.from_legacy("ask", out)
    assert (result.status, result.cause, result.retry) == (
        ActionStatus.IMPOSSIBLE, ActionCause.TARGET_GONE, Retry.NEVER)


def test_ask_needs_a_person_in_the_world_and_none_in_a_conversation():
    def reply(menu=None, **action):
        return v3.validate_reply_v3(dict(action=dict(type="ask", **action), why="w"), clean=True,
                                    menu_kind=menu, nearby_refs={REF})["action"]

    assert reply(ref=REF) == {"type": "ask", "ref": REF} and reply("dialogue") == {"type": "ask"}
    for menu, action in ((None, {}), (None, {"ref": "00000009"}), ("inventory", {})):
        with pytest.raises(protocol.ActionError):
            reply(menu, **action)


def _journal():
    quest = quest_log.Quest
    return {1: quest("A Rat Problem", ((10, "See Arvena."),)),
            2: quest("Sins", ((10, "Find her."), (100, "Done.")), frozenset({1})),
            3: quest("Tutorial", ((10, "Tip."),)), 4: quest("Deliver the Amulet", ((10, "Go."),))}


def test_open_quests_leave_out_the_finished_and_what_leads_to_kvatch():
    s = SimpleNamespace(quest_catalog=_journal(), completed_quests=[], cur={}, saved_journal=(
        quest_log.SavedJournal(((1, 10, 0), (2, 100, 1), (2, 10, 0), (3, 10, 0), (4, 10, 0)), 4)))
    mine = talk.open_quests(s)
    assert not talk.open_quests(SimpleNamespace(**{**vars(s), "saved_journal": quest_log.SavedJournal(
        s.saved_journal.entries, 4, done=frozenset({1}))}))
    assert [q["title"] for q in mine] == ["A Rat Problem"]
    assert mine[0]["entry"] == "See Arvena." and "Mountain lions" in mine[0]["risk"]
    assert "A Rat Problem" not in {c["title"] for c in talk.leads(s)}
    text = tracker._quests(s)
    assert "In your log: A Rat Problem (See Arvena. Risk: Mountain lions" in text
    assert "when you feel ready" in text and "Also in it" not in text


def test_the_goal_has_what_the_journal_says_and_what_is_missing(monkeypatch):
    # AI-478: Shara read "Blood of the Daedra" nine times, and asked for her pack for each thing she needed.
    entry = "I'll need a lesser soul gem, a head of lettuce, and some yarn as an offering at the statue."
    guild, long = "I must acquire recommendations from all of the local Guild Hall leaders.", "And on. " * 40
    quest = quest_log.Quest
    log = {1: quest("Sheogorath", ((10, entry),)), 2: quest(tracker.GUILD, ((50, guild),)),
           3: quest("Anvil Recommendation", ((100, "Done."),), frozenset({0})),
           4: quest("Azura", ((10, long),)), 5: quest("Hircine", ((10, "A bow."),)),
           6: quest("Manor", ((10, "Ask him."),))}
    items = [{"id": "0x00023D69", "count": 1, "name": "Lesser Soul Gem"}]
    saved = quest_log.SavedJournal(tuple((form, log[form].entries[0][0], 0) for form in log), 4)
    s = SimpleNamespace(
        quest_catalog=log, completed_quests=[], world=None, saved_journal=saved, cur={"possessions": {
            "items_complete": True, "items": items}}, goods_names={"Lesser Soul Gem", "Lettuce", "Yarn"},
        name_of=lambda ref, base: "Lesser Soul Gem", _stash={"prices": {
            "Manor": {"who": "Velwyn Benirus", "gold": 5000, "quest": 6, "to": 30}}})
    monkeypatch.setattr(tracker.quest_log, "stages_now", lambda session: {})
    text = tracker._quests(s)
    assert (f"Sheogorath ({entry} You carry Lesser Soul Gem. Not in your pack: Lettuce, Yarn. A survey for "
            "it by name says where to get it.)") in text
    assert f"{guild} You have those of Anvil. Still to get: Bravil, Bruma," in text
    assert long.strip() in text  # whole
    assert ("Also in it, consult journal by title for those: Manor (Velwyn Benirus wants 5,000 gold for it, "
            "and you carry 0. Leave it until you have that much).") in text


def test_a_quest_nobody_gave_her_is_asked_for_first():
    # AI-461: life_01_035 searched for The Desolate Mine, went there, and came back for the contract.
    s = SimpleNamespace(quest_catalog=_journal(), completed_quests=[], cur={}, saved_journal=None,
                        quest_updates=SimpleNamespace(pending=set(), live={}), _onward=None, survey=[])
    assert "Burz gro-Khash" in talk.not_given(s, "The Desolate  Mine")
    go = {"type": "travel", "query": "The Desolate Mine"}
    assert onward.asked(s, go, {})["type"] == "survey" and s._onward is None
    assert talk.not_given(s, "Desolate Mine") is None and talk.not_given(s, None) is None  # the place itself
    s.quest_updates.pending.add("the desolate mine")
    assert talk.not_given(s, "The Desolate Mine") is None
    onward.asked(s, go, {})
    assert s._onward["to"] == {"query": "The Desolate Mine"}


def test_a_chest_in_the_wild_is_worth_opening_for_gold_until_there_is_enough(monkeypatch):
    chest = dict(type="CONT", base="000000C0", ref="1")
    s = SimpleNamespace(holders={"000000C0": frozenset({loot.GOLD})}, commerce={}, magic=None,
                        world=SimpleNamespace(region=lambda cell: s.town), town="", name_of=lambda *a: "Gold",
                        cur={"cell_id": "0x1", "possessions": {"items": [dict(id=loot.GOLD, count=300)]}})
    assert loot.can_hold(s, chest, None)
    s.town = "Chorrol"
    assert not loot.can_hold(s, chest, None)
    s.town, s.cur["possessions"]["items"][0]["count"] = "", loot.GOLD_ENOUGH
    assert not loot.can_hold(s, chest, None)


def test_the_offer_to_talk_names_someone_near_who_was_not_asked(monkeypatch):
    s = SimpleNamespace(cur={"mode": 1}, progress=SimpleNamespace(curiosity=curiosity.Memory()))
    s.progress.curiosity.contacts = {
        "1": {"asked": talk.RULES}, "2": {"person": "Met"}, "3": {"asked": 1}}
    seen = {}
    monkeypatch.setattr(curiosity, "unasked", lambda session, known: seen.setdefault("known", known) and [])
    talk.people(s)
    assert seen["known"] == {"1"}  # someone only traded with is still worth asking
    assert preparation.TALK_NEAR == 1500.0


def test_a_search_leaves_out_what_belongs_to_someone_else(monkeypatch):
    owners = {"000000C1": False, "000000C2": True, "000000C3": None}  # another's, her guild's, nobody's
    s = SimpleNamespace(cur={"cell_id": "0x1", "pos": [0, 0, 0]}, saved_stats={}, holders=None, apparel=None,
                        world=SimpleNamespace(owner_match=lambda ref, cell, ranks: owners.get(ref)))
    rows = [dict(ref=r, type="CONT", base="1", dist=10, dead=None, pos=None) for r in owners]
    rows.append(dict(ref="000000C4", type="NPC_", base="1", dist=10, dead=1, pos=None))
    owners["000000C4"] = False  # a body is searched whatever room it lies in
    monkeypatch.setattr(protocol, "nearby_raw", lambda obs: rows)
    monkeypatch.setattr(loot, "can_hold", lambda *a: True)
    assert [r["ref"] for r in loot.places(s)] == ["000000C2", "000000C3", "000000C4"]


def test_asking_a_merchant_does_the_business_too(monkeypatch):
    s = _session(monkeypatch, {"Rumors": ("Nothing.", None, "list"), "Barter": ("", None, "list")}, mode=1)
    s.goal = {}
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    monkeypatch.setattr(preparation, "mending", lambda session: ([], []))
    visits = []
    monkeypatch.setattr(market, "business", lambda session, name: (False, True, 3))
    monkeypatch.setattr(market, "visit", lambda session, i: visits.append(i) or dict(
        outcome="done", steps=9, frames=9, bought={"Steel Gauntlets": 1}, your_gold=520))
    out = talk.ask(s, REF)
    assert visits == [1] and out["bought"] == {"Steel Gauntlets": 1} and out["your_gold"] == 520
    assert s.clicked == ["Rumors", "Goodbye"]
    monkeypatch.setattr(market, "business", lambda session, name: (False, False, 0))
    s.cur = {"mode": 1, "nearby": []}
    assert "bought" not in talk.ask(s, REF) and visits == [1]


def test_someone_with_goods_who_offers_none_says_when_to_come_back(monkeypatch):
    # shara_after_018 crossed the guild with 38 weight to sell, and went back to the storage.
    s = _session(monkeypatch, {"Rumors": ("Nothing.", None, "list")}, mode=1)
    s.goal, s.cur["game_hour"] = {}, 19.7
    again = {"at": 8}
    s.world = SimpleNamespace(providers={REF: {"offers": ["Armor merchant"]}},
                              serves_again=lambda ref, hour: again["at"])
    out = talk.ask(s, REF)
    assert "offered none now" in out["no_business_now"] and "from 08:00" in out["no_business_now"]
    assert "until 9" in out["no_business_now"]
    again["at"] = None
    assert talk._off_duty(s, REF, ["Rumors", "Goodbye"]).endswith("offered none now.")
    assert talk._off_duty(s, REF, ["Rumors", "Barter"]) is None  # open for business
    assert talk._off_duty(s, "000000D9", ["Rumors", "Goodbye"]) is None  # sells nothing at all


@pytest.mark.parametrize("query,tried", [
    ("path to Cloud Top", ["path to Cloud Top", "Cloud Top"]),
    ("path to the Great Hall", ["path to the Great Hall", "the Great Hall", "Great Hall", "Hall"]),
    ("Aloe Vera and Lady's Mantle", ["Aloe Vera and Lady's Mantle", "Aloe Vera"]),
    ("Painting in Castle Chorrol West Tower", ["Painting in Castle Chorrol West Tower", "Painting"]),
    ("unvisited doors deeper into Telepe", ["unvisited doors deeper into Telepe",
                                            "doors deeper into Telepe", "doors"]),
    ("Rasheda", ["Rasheda"])])
def test_a_search_that_finds_nothing_is_tried_in_plainer_words(monkeypatch, query, tried):
    from vibqa.play import vision

    asked, nobody = [], SimpleNamespace(cur={})
    monkeypatch.setattr(vision, "_by_word", lambda session, q: [])
    monkeypatch.setattr(vision, "_survey", lambda session, q, near="": asked.append(q) or [])
    assert vision.survey(nobody, query) == [] and asked == tried
    monkeypatch.setattr(vision, "_survey", lambda s, q, near="": [{"name": q}] if q == tried[-1] else [])
    assert vision.survey(nobody, query) == [{"name": tried[-1], "i": 0}]


def test_the_last_resort_is_what_is_here_and_has_one_of_the_words(monkeypatch):
    from vibqa.play import vision

    carpet, quarters = {"ref": "1", "name": "Paint Stained Carpet"}, {"ref": "2", "name": "Chanel's Quarters"}
    pot = {"ref": "3", "name": "Paint Pot"}
    far = {"ref": "4", "name": "Paint Shop", "static": True}
    here = [pot, carpet, quarters, far]
    monkeypatch.setattr(vision, "_survey", lambda session, q, near="": [
        h for h in here if q.casefold() in h["name"].casefold()])
    s = SimpleNamespace(world=None, cur={})
    assert vision.survey(s, "paint stains") == [{**carpet, "i": 0}, {**pot, "i": 1}]
    assert vision.survey(s, "Chanel's room") == [{**quarters, "i": 0}]
    for query in ("living paint", "footprint", "path to the door", "supplies paint"):
        assert vision.survey(s, query) == []


def test_no_more_is_picked_of_what_fills_the_pack(monkeypatch):
    magic = SimpleNamespace(ingredients={"000000A1": ("Amanita", [], []), "000000A2": ("Aloe", [], [])})
    s = SimpleNamespace(goal={}, magic=magic, cur={"possessions": {"items": [
        dict(id="000000A1", ft=25, count=43), dict(id="000000A2", ft=25, count=6)]}})
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    assert preparation.glut(s) == {"000000A1"}
    monkeypatch.setattr(preparation, "active", lambda goal: False)
    assert preparation.glut(s) == set()


def test_someone_who_leaves_before_she_can_speak_is_said_to_have_left(monkeypatch):
    s = _session(monkeypatch, TOPICS, mode=1)
    monkeypatch.setattr(loot._Search, "step", lambda self, action, kind, frames=6: None)
    assert talk.ask(s, REF)["outcome"] == "greeting_only"
    s._left = {REF: whereabouts.Place(5, (0.0, 0.0, 0.0), 0, False, "00000A01")}
    out = talk.ask(s, REF)
    assert out["outcome"] == "left" and "before you could speak" in out["hint"]


def test_a_list_that_moved_is_read_again_before_the_next_pick(monkeypatch):
    # shara_after_028: "Weatherleah" stayed out of view, and the number of "Rumors" was now "Barter".
    topics = {"Reynald Jemane": ("", None, "list"), "Rumors": ("A door.", None, "list")}
    s = _session(monkeypatch, topics, mode=1)
    pick, listed, moved = skills.menu_select, loot._menu, []

    def menu(session):
        m = listed(session)
        if moved and m.get("kind") == "dialogue":
            shift = [dict(i=0, label="Barter"), *(dict(o, i=o["i"] + 1) for o in m["options"] if o["i"] < 99)]
            m = {**m, "options": [*shift, dict(i=99, label="Goodbye")]}
        return m

    def select(session, i):
        if not moved:
            moved.append(i)
            return {"outcome": "outside_list", "steps": 3, "frames": 9}
        assert i, "the barter button"
        return pick(session, i if i == 99 else i - 1)

    monkeypatch.setattr(loot, "_menu", menu)
    monkeypatch.setattr(skills, "menu_select", select)
    out = talk.ask(s, REF)
    assert out["outcome"] == "done" and [r["topic"] for r in out["asked"]] == ["Rumors"]
    assert (REF, "reynald jemane") not in s._asked_at and (REF, "rumors") in s._asked_at


def test_ask_begins_with_what_moves_a_quest_on(monkeypatch):
    topics = {"Rumors": ("A door.", None, "list"), "Kvatch": ("It burns.", None, "list")}
    s = _session(monkeypatch, topics, mode=1)

    def mark(session, menu):
        for row in menu["options"]:
            if row["label"] == "Kvatch":
                row["moves_quest"] = "Breaking the Siege"

    monkeypatch.setattr(opportunities, "annotate_work_topics", mark)
    assert [r["topic"] for r in talk.ask(s, REF)["asked"]] == ["Kvatch", "Rumors"]


@pytest.mark.parametrize("label,service", [
    ("Guard House Key", False), ("House in Disarray", False), ("Bed", True), ("Buy a horse", True),
    ("Buy a house in town", True), ("Barter", True)])
def test_a_service_goes_by_its_whole_name(label, service):
    # shara_after_023 m36 and m40: "Guard House Key" was the one thing she had come to Berich Inian for
    assert talk.is_service(label) is service


def test_an_answer_that_moved_the_journal_may_have_another_after_it():
    # Jiv Hiriel said "not here, come tonight" on Dar-Ma. That night `ask` left her out.
    memory = curiosity.Memory()

    def told(*rows):
        news = [n for row in rows for n in row.get("quest_news", ())]
        memory._asked({"speaker": {"ref": REF, "name": "Jiv Hiriel"}, "asked": list(rows),
                       **({"quest_news": news} if news else {})}, {}, {})
        return {topic for _, topic in memory._answers}

    first = {"topic": "Hackdirt", "reply": "Leave."}
    assert told(first, {"topic": "Dar-Ma", "reply": "Tonight.", "quest_news": ["a shadow over hackdirt"]},
                {"topic": "Rumors", "reply": "None."}) == {"Hackdirt", "Rumors"}
    assert memory.contacts[REF]["quest_notice"] == "Quest news: a shadow over hackdirt"
    assert told({"topic": "Dar-Ma", "reply": "Take this key."}) == {"Hackdirt", "Rumors", "Dar-Ma"}


def test_a_choice_can_be_made_again_and_comes_last(monkeypatch):
    # onward_try_037 did not accuse Chanel at first. After that `ask` left "Accuse" out.
    s = _session(monkeypatch, TOPICS)
    memory = s.progress.curiosity
    asked = [{"topic": "Weather", "reply": "Fine."}, {"topic": "Accuse", "reply": "Me?"}]
    memory._asked({"speaker": {"ref": REF, "name": "Chanel"}, "outcome": "choice", "asked": asked}, {}, {})
    assert {t for _, t in memory._answers} == {"Weather"} and memory.choices == {(REF, "Accuse")}
    rows = [dict(i=i, label=t) for i, t in enumerate(("Accuse", "Mice", "Weather"))]
    assert [r["label"] for r in talk.topics(s, {"options": rows}, REF, set())] == ["Mice", "Accuse"]
    s.purpose = "Accuse Chanel of the theft."  # what she came for ends the asking too (AI-770)
    assert talk.meant(s, "Accuse") and not talk.meant(s, "Mice")
    assert [r["label"] for r in talk.topics(s, {"options": rows}, REF, set())] == ["Mice", "Accuse"]
    memory._asked({"speaker": {"ref": REF, "name": "Chanel"}, "outcome": "done",
                   "asked": [{"topic": "Accuse", "reply": "It was me."}]}, {}, {})
    assert not memory.choices and (REF, "Accuse") in memory._answers


def test_a_question_she_has_answered_is_not_raised_again(monkeypatch):
    """Veyra was asked by Chanel whether she accused her, said no, and `ask` brought her the same question
    again, until batch1_neutral_019 stalled. 15 of the 16 stalls of that batch were like that (AI-778)."""
    s = _session(monkeypatch, {"Accuse": ("Me?", None, "choice"), "Mice": ("Many.", None, "list")}, mode=1)
    memory, s._stash = s.progress.curiosity, {"hours": 5.0}
    s.purpose = "Do not accuse Chanel yet."  # the plan names it, so it counts as what she is here for
    out = talk.ask(s, REF)
    assert out["outcome"] == "choice" and s.clicked == ["Accuse"]
    memory._asked(out, {}, {})
    menu = {"kind": "dialogue", "text": ["Sabine Laul"], "options": [
        dict(i=i, label=t) for i, t in enumerate(("Accuse", "Mice", "Goodbye"))]}

    def left():
        return [r["label"] for r in talk.topics(s, menu, REF, set())]

    assert left() == ["Mice"] and talk.on_with_it(s, menu, REF)  # she goes on, and not with the question
    memory._answers[REF, "Mice"] = curiosity._Answer("Many.", False, 1)
    assert left() == [] and not talk.on_with_it(s, menu, REF)
    s._stash["hours"] = 5.3
    assert left() == ["Accuse"]  # a later talk, and the plan still names it
    s.purpose = "Look around."
    assert left() == []
    s._stash["hours"] = 6.1
    assert left() == ["Accuse"]
    s._stash["hours"], s.quest_memory.asked_moves[REF] = 5.0, 0
    assert left() == []
    s.quest_updates.moves = 1  # the journal has moved on since: she may decide otherwise
    assert left() == ["Accuse"]


def test_with_nothing_new_to_ask_she_hears_what_there_is(monkeypatch):
    topics = {"Visit a prisoner": ("Go on.", None, "list"), "Barter": ("", None, "list")}
    s = _session(monkeypatch, topics, mode=1)
    s.progress.curiosity._answers[REF, "Visit a prisoner"] = curiosity._Answer("Go on.", False, 1)
    out = talk.ask(s, REF)
    assert out["asked"] == [] and out["told_before"] == ["Visit a prisoner"]


@pytest.mark.parametrize("deaf, outcome, spoken", [(1, "done", 2), (2, "done", 3), (9, "greeting_only", 3)])
def test_whoever_did_not_hear_her_is_spoken_to_again(monkeypatch, deaf, outcome, spoken):
    # Bittneld was asleep. Burd walked on, and shara_after_043 noted that he had no lead.
    s, calls = _session(monkeypatch, TOPICS, mode=1), []
    speak = loot._Search.step

    def step(self, action, kind, frames=6):
        calls.append(kind)
        if len(calls) > deaf:
            speak(self, action, kind, frames)

    monkeypatch.setattr(loot._Search, "step", step)
    out = talk.ask(s, REF)
    assert out["outcome"] == outcome and calls == ["talk_open"] * spoken
    assert ("no answer" in out.get("hint", "")) is (outcome == "greeting_only")


@pytest.mark.parametrize("said, seats_free, outcome", [
    ("Let's be civil, shall we? Please, have a seat.", True, "choice"),
    ("Let's be civil, shall we? Please, have a seat.", False, "greeting_only"),
    ("I'm being watched. Just sit down. Don't say anything.", True, "choice"),
    ("The Arcane University is the seat of the Mages Guild.", True, "greeting_only")])
def test_the_seat_that_is_offered_is_taken(monkeypatch, said, seats_free, outcome):
    # batch1_neutral_118 asked Haskill twice, was offered a seat twice, and left him (AI-910).
    s, sat = _session(monkeypatch, TOPICS, mode=1), []

    def settle(run):
        s.cur = {"mode": 1, "nearby": []}
        return [said], []

    def sit(session, ref):
        sat.append(ref)
        return {"outcome": "choice", "steps": 5, "frames": 90, "speaker": {"ref": ref}} if seats_free else {
            "outcome": "no_free_seat", "steps": 0, "frames": 0}

    monkeypatch.setattr(talk, "_settle", settle)
    monkeypatch.setattr(seats, "sit", sit)
    out = talk.ask(s, REF)
    assert out["outcome"] == outcome and sat == ([] if "University" in said else [REF])
    assert out["speaker"]["ref"] == REF


@pytest.mark.parametrize("now, last, gold, held", [
    (59, None, 0, 70), (75, None, 0, None),  # liked well enough: it was something else
    (63, dict(disposition=63, free_round=False, bribe_gold=45, offered_bonus=4), 2783, 70),
    (63, dict(disposition=63, free_round=False, bribe_gold=45, offered_bonus=4), 400, None),
    (63, dict(disposition=63, free_round=True, bribe_gold=45, offered_bonus=4), 0, 70)])
def test_someone_who_holds_back_is_not_left_yet(monkeypatch, now, last, gold, held):
    # Olav tells of Raynil Dralas from 70 on. shara_after_048 went to him seven times.
    topics = {"Raynil Dralas": ("Not to you.", None, "list"), "Persuasion": ("", None, "list")}
    s = _session(monkeypatch, topics, mode=1)
    s.dialogue_gates = dialogue_gates.Gates({"sabine laul": {"Raynil Dralas": 70}})
    s.dispositions_seen = {"sabine laul": now}
    s.progress.curiosity.contacts[REF] = {"person": "Sabine Laul", **(
        {"previous_persuasion": last} if last else {})}
    monkeypatch.setattr(belongings, "gold_count", lambda source: gold)
    out = talk.ask(s, REF)
    assert out["outcome"] == "done"
    if held:
        assert out["held_back"] == [{"topic": "Raynil Dralas", "needs_disposition": held}]
        assert "Goodbye" not in s.clicked and s.cur["mode"] == 2
    else:
        assert "held_back" not in out and s.clicked[-1] == "Goodbye"


def test_what_they_want_to_see_is_asked_again_once_it_is_in_her_pack(monkeypatch):
    # Carius had told shara_after_055 of Gelebourne, and answers otherwise to whoever carries the journal.
    s = _session(monkeypatch, {"Gelebourne": ("What proof have you?", None, "list")}, mode=1)
    s.dialogue_gates = dialogue_gates.Gates(replies={"gelebourne": (
        dialogue_gates.Reply("sabine laul", items=((7, 3, 1.0),)), dialogue_gates.Reply("sabine laul"))})
    s.name_of = lambda ref, base: "Sabine Laul" if ref else "Gelebourne's Journal"
    s.progress.curiosity._answers[REF, "Gelebourne"] = curiosity._Answer("A vampire as well.", False, 1)
    things = []
    monkeypatch.setattr(talk.dialogue_gates, "carried", lambda source: {i: 1 for i in things})
    out = talk.ask(s, REF)
    assert out["asked"] == [] and out["needs_item"] == {"Gelebourne": "Gelebourne's Journal"}
    assert "not in your pack" in out["hint"]
    assert s._they_want == {REF: [((7, 1),)]} and not talk.has_news(s, REF)
    s.cur, things[:] = {"mode": 1, "nearby": []}, [7]
    out = talk.ask(s, REF)
    assert [a["topic"] for a in out["asked"]] == ["Gelebourne"] and "needs_item" not in out


def test_she_stands_up_to_talk(monkeypatch):
    # AI-481: crouched, the same key opens their pockets. life_01_038 paid a bounty for it.
    s, keys = _session(monkeypatch, TOPICS, mode=1), []
    s.cur["body"] = {"sneaking": 1}
    step = loot._Search.step

    def seen(run, action, kind, frames=6):
        keys.append((kind, (action or {}).get("key")))
        if kind == "talk_stand":
            run.s.cur["body"] = {"sneaking": 0}
            return None
        return step(run, action, kind, frames)

    monkeypatch.setattr(loot._Search, "step", seen)
    assert talk.ask(s, REF)["outcome"] == "done"
    assert keys[:2] == [("talk_stand", "sneak"), ("talk_open", None)]


@pytest.mark.parametrize("sale", [{}, {"sold": {"Ruby": 1}, "bought": {"Yarn": 1}, "steps": 5, "frames": 50}])
def test_the_talk_with_a_mage_teaches_what_the_plan_buys(monkeypatch, sale):
    """After the sale, which may bring the gold for it (AI-777)."""
    s = _session(monkeypatch, {"Rumors": ("Nothing.", None, "list"), "Barter": ("", None, "list"),
                               "Buy spells": ("", None, "list")})
    s.goal = {"success": {"ready": bool(sale)}}
    done = []
    monkeypatch.setattr(preparation, "mending", lambda session: ([], None))
    monkeypatch.setattr(market, "business", lambda session, name: (True,))
    monkeypatch.setattr(market, "visit", lambda session, i: done.append("sale") or dict(sale))
    monkeypatch.setattr(market, "to_learn", lambda session: ["Protect"])
    monkeypatch.setattr(market, "learn", lambda session, names, most: done.append(names) or {
        "outcome": "done", "bought": {"Protect": 1}, "steps": 3, "frames": 9})
    out = talk._business(s, loot._menu(s))
    assert done == [*(["sale"] if sale else []), ["Protect"]]
    assert out["bought"] == {**sale.get("bought", {}), "Protect": 1}
    assert out["steps"] == sale.get("steps", 0) + 3
    monkeypatch.setattr(market, "to_learn", lambda session: [])
    monkeypatch.setattr(market, "business", lambda session, name: (False,))
    assert talk._business(s, loot._menu(s)) == {}


def test_part_of_what_they_want_is_no_news(monkeypatch):
    """Ten Nirnroots are wanted, and she has four (AI-820)."""
    s = _session(monkeypatch, {"Nirnroot": ("Bring me ten.", None, "list")}, mode=1)
    s.dialogue_gates = dialogue_gates.Gates(replies={"nirnroot": (
        dialogue_gates.Reply("sabine laul", items=((7, 3, 10.0),)), dialogue_gates.Reply("sabine laul"))})
    s.name_of = lambda ref, base: "Sabine Laul" if ref else "Nirnroot"
    pack = {7: 4}
    monkeypatch.setattr(talk.dialogue_gates, "carried", lambda source: pack)
    talk.ask(s, REF)
    for held, news in ((4, False), (9, False), (10, True)):
        pack[7] = held
        assert talk.has_news(s, REF) is news


@pytest.mark.parametrize("near, answers", [
    ({"0000BC83": "Sabine Laul"}, "0000BC83"),  # the window names whoever stood in front
    ({"0000BC83": "Jesan Sextius"}, "00003A98"), ({}, "00003A98")])  # nobody here goes by that name
def test_whoever_answers_in_place_of_another_is_the_one_who_was_asked(monkeypatch, near, answers):
    """Velwyn Benirus was spoken to, and Jesan Sextius stood in the same spot and answered (AI-856)."""
    who = {"00003A98": "Velwyn Benirus", **near}
    s = _session(monkeypatch, {"Anvil": ("I sing here.", None, "list")}, mode=1)
    s.name_of = lambda ref, base: who.get(ref)
    monkeypatch.setattr(talk.P, "nearby_raw", lambda obs: [
        dict(ref=r, base=None, type="NPC_", dead=0, hostile=0, dist=60.0, pos=[0, 0, 0]) for r in who])
    s.progress.curiosity.contacts["00003A98"] = {"person": "Velwyn Benirus"}
    out = talk.ask(s, "00003A98")
    assert out["speaker"] == {"ref": answers, "name": who[answers]}
    assert ("Velwyn Benirus was not asked" in out.get("not_reached", "")) is (answers != "00003A98")
    memory = s.progress.curiosity
    memory.observe(dict(action=dict(type="ask", ref="00003A98"), result=dict(go_to=out),
                        model_obs=dict(place="Inn"), model_obs_after=dict(mode="game", place="Inn")))
    assert bool(memory.contacts["00003A98"].get("asked")) is (answers == "00003A98")


@pytest.mark.parametrize("topic, paid, greetings, outcome, spoken", [
    ("Rumors", 0, 1, "done", 2), (None, 50, 1, "done", 2), (None, 0, 1, "greeting_only", 1),
    ("Rumors", 0, 9, "greeting_only", 2)])
def test_whoever_ends_the_talk_with_a_greeting_is_spoken_to_once_more(
        monkeypatch, topic, paid, greetings, outcome, spoken):
    """Owyn pays for a match as he greets her, and that is the end of the talk. batch1_neutral_229 had asked
    for the next match, heard the thanks for the last one and ran against the gate three times."""
    s, calls = _session(monkeypatch, TOPICS, mode=1), []
    speak, settle = loot._Search.step, talk._settle

    def purse(gold):
        return {"items": [{"id": "0x0000000F", "count": gold}]}

    s.cur["possessions"] = purse(10)

    def step(self, action, kind, frames=6):
        calls.append(kind)
        speak(self, action, kind, frames)

    def settled(run):
        if calls and len(calls) <= greetings and s.cur["mode"] == 2 and not s.clicked:
            s.cur = {"mode": 1, "nearby": [], "possessions": purse(10 + paid)}
            return ["Here is your payout."], False
        return settle(run)

    monkeypatch.setattr(loot._Search, "step", step)
    monkeypatch.setattr(talk, "_settle", settled)
    out = talk.ask(s, REF, topic)
    assert out["outcome"] == outcome and calls == ["talk_open"] * spoken
    assert out["greeting"] == ["Here is your payout."]
