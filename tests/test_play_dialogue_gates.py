"""Speaker disposition gates and costly choices come from the master file's dialogue data (AI-258)."""

import struct
from types import SimpleNamespace

from tests.test_play_world import _full, _group, _rec, _sub
from vibqa.play import dialogue_gates, opportunities, quest_log


def _cond(function: int, value: float, param: int = 0, op: int = 3, flags: int = 0) -> bytes:
    return _sub(b"CTDA", struct.pack("<B3xfIII", (op << 5) | flags, value, function, param, 0))


def _script(text: str) -> bytes:
    return _sub(b"SCTX", text.encode("cp1252"))


def _master(tmp_path, clues=(), accuse=(), npcs=((51, "Orgnolf Hairy-Legs"),)):
    path = tmp_path / "Gates.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", *(_rec(b"NPC_", ref, _full(name)) for ref, name in npcs))
        + _group(
            0, b"DIAL",
            _rec(b"DIAL", 70, _full("Gather Clues")), _group(7, 70, *clues),
            _rec(b"DIAL", 71, _full("Yes, I accuse you of the crime.")), _group(7, 71, *accuse),
        )
    )
    dialogue_gates._catalog.cache_clear()  # the same file twice within one tick of the clock
    return dialogue_gates.catalog(path)


def _orgnolf(tmp_path):
    return _master(
        tmp_path,
        clues=[
            _rec(b"INFO", 80, _cond(72, 1, 51, op=0) + _cond(76, 60)),
            _rec(b"INFO", 81, _cond(72, 1, 51, op=0) + _cond(76, 74, op=2)),  # > 74 means 75
        ],
        accuse=[
            _rec(b"INFO", 82, _cond(72, 1, 51, op=0) + _script("moddisposition player -10")),
            _rec(b"INFO", 83, _script("moddisposition player -30\r\nSetStage MS51 70")),
        ],
    )


def test_persuasion_is_marked_once_its_free_rounds_are_over(tmp_path):
    """Brienne opened Cindanwe's screen and left it again four times, at 51 each time (AI-1288)."""
    gates, seen, over = _orgnolf(tmp_path), {}, {}

    def screen(free, score):
        menu = dict(kind="persuasion", text=["Orgnolf Hairy-Legs"],
                    persuasion=dict(disposition=score, free_round=free))
        dialogue_gates.annotate(menu, gates, seen, over=over)

    def marked():
        menu = dict(kind="dialogue", text=["Orgnolf Hairy-Legs"], options=[
            dict(i=i, label=label) for i, label in enumerate(("Gather Clues", "Persuasion", "Goodbye"))])
        dialogue_gates.annotate(menu, gates, seen, over=over)
        assert not any("used_up" in row for row in menu["options"] if row["label"] != "Persuasion")
        return "used_up" in menu["options"][1]

    assert not marked()  # nobody has looked yet
    screen(True, 45)
    assert not marked()
    screen(False, 51)
    assert marked()
    seen.clear()  # a Charm: what they think now is not known
    assert not marked()
    screen(True, 63)
    assert not marked()


def test_persuasion_names_the_topic_a_higher_disposition_opens(tmp_path):
    gates = _orgnolf(tmp_path)
    assert gates.opens == {"orgnolf hairy-legs": {"Gather Clues": 60}}
    seen: dict[str, int] = {}
    menu = dict(kind="persuasion", text=["Orgnolf Hairy-Legs", "59"], persuasion=dict(
        disposition=59, bribe=dict(gold=21, disposition_if_paid=65),
    ))
    dialogue_gates.annotate(menu, gates, seen)
    opens = menu["persuasion"]["opens_at_higher_disposition"]["topics"]
    assert opens == [{"topic": "Gather Clues", "needs_disposition": 60, "bribe_reaches_it": True}]
    assert seen == {"orgnolf hairy-legs": 59}
    assert "choose Gather Clues itself" in menu["persuasion"]["bribe"]["likely_worth_it"]
    short = dict(menu, persuasion=dict(disposition=50, bribe=dict(gold=21, disposition_if_paid=56)))
    dialogue_gates.annotate(short, gates, seen)
    assert "reaches only 56" in short["persuasion"]["bribe"]["likely_worth_it"]
    for changed in (dict(disposition=60), dict(disposition="59")):
        late = dict(menu, persuasion=dict(menu["persuasion"], **changed))
        late["persuasion"].pop("opens_at_higher_disposition")
        dialogue_gates.annotate(late, gates)
        assert "opens_at_higher_disposition" not in late["persuasion"]


def test_the_real_persuasion_screen_starts_with_wheel_labels_not_the_name(tmp_path):
    # v17e: ['Bribe', 'Orok gro-Ghoth', ...] made "Bribe" the speaker and hid the gate advice.
    gates = _orgnolf(tmp_path)
    seen: dict[str, int] = {}
    text = ["Bribe", "Orgnolf Hairy-Legs", "bonus.", "4", "gp for", "17", ":", "Disposition Maxed", "59"]
    menu = dict(kind="persuasion", text=text, persuasion=dict(
        disposition=59, free_round=False, bribe=dict(gold=17, disposition_if_paid=63),
    ))
    dialogue_gates.annotate(menu, gates, seen)
    assert menu["persuasion"]["opens_at_higher_disposition"]["topics"][0]["topic"] == "Gather Clues"
    assert seen == {"orgnolf hairy-legs": 59}
    # A speaker the data has no gates for is still read past the wheel labels.
    assert dialogue_gates._speaker(dict(text=["Bribe", "Chanel", "59"]), gates) == "Chanel"


def test_dialogue_marks_the_gated_topic_and_the_costly_accusation(tmp_path):
    gates = _orgnolf(tmp_path)
    seen = {"orgnolf hairy-legs": 65}
    options = [dict(i=0, label="Gather Clues"), dict(i=1, label="Investigation"),
               dict(i=2, label="Yes, I accuse you of the crime.")]
    menu = dict(kind="dialogue", text=["Orgnolf Hairy-Legs"], options=options)
    dialogue_gates.annotate(menu, gates, seen)
    gate = options[0]["disposition_gate"]
    assert gate["needs_disposition"] == 60 and gate["last_seen_disposition"] == 65 and gate["met"] is True
    assert "Ask Gather Clues now" in gate["hint"]
    # v15v: no persuasion screen remembered after a restart; another topic's history gives the score.
    fresh = [dict(label="Gather Clues", already_heard=True),
             dict(label="Investigation", disposition_since_reply=[56, 62])]
    dialogue_gates.annotate(dict(kind="dialogue", text=["Orgnolf Hairy-Legs"], options=fresh), gates, {})
    assert fresh[0]["disposition_gate"]["last_seen_disposition"] == 62 and fresh[0]["disposition_gate"]["met"]
    assert "disposition_gate" not in options[1] and "lowers_disposition" not in options[1]
    cost = options[2]["lowers_disposition"]
    assert cost["up_to"] == 10 and "quest to another stage" not in cost["note"]  # his own answer comes first
    # Another speaker: no speaker gate, but the generic response cost still applies.
    other = dict(kind="dialogue", text=["Chanel"], options=[dict(label="Gather Clues"),
                                                            dict(label="Yes, I accuse you of the crime.")])
    dialogue_gates.annotate(other, gates, seen)
    assert "disposition_gate" not in other["options"][0]
    cost = other["options"][1]["lowers_disposition"]
    assert cost["up_to"] == 30 and "quest to another stage" in cost["note"]


def test_or_conditions_other_functions_and_shared_names_are_not_gates(tmp_path):
    info = _cond(72, 1, 51, op=0) + _cond(76, 60)
    assert not _master(tmp_path, [_rec(b"INFO", 80, _cond(72, 1, 51, op=0, flags=1) + _cond(76, 60))]).opens
    assert not _master(tmp_path, [_rec(b"INFO", 80, _cond(72, 1, 51, op=0) + _cond(76, 60, op=4))]).opens
    assert not _master(tmp_path, [_rec(b"INFO", 80, _cond(76, 60))]).opens
    assert not _master(tmp_path, [_rec(b"INFO", 80, info)], npcs=((51, "Guard"), (52, "Guard"))).opens
    assert not _master(tmp_path, accuse=[_rec(b"INFO", 82, _script("moddisposition player 10"))]).replies


CONFESSION, RUMORS, LIONS, QUILL = 218899, 73, 72, 52


def _quest_talk(tmp_path, *infos):
    path = tmp_path / "Moves.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", _rec(b"NPC_", QUILL, _full("Quill-Weave")))
        + _group(0, b"DIAL", _rec(b"DIAL", LIONS, _full("Mountain Lions")), _group(7, LIONS, *infos),
                 _rec(b"DIAL", RUMORS, _full("Anvil")), _group(7, RUMORS, _rec(b"INFO", 99)))
        + _group(0, b"QUST", _rec(b"QUST", CONFESSION, _sub(b"EDID", b"FGC01Rats\0"))))
    dialogue_gates._catalog.cache_clear()  # the same file twice within one tick of the clock
    return dialogue_gates.catalog(path)


def test_a_topic_that_moves_a_quest_on_is_known_by_its_stage(tmp_path):
    who, stage = _cond(72, 1, QUILL, op=0), _cond(58, 80, CONFESSION, op=0)
    gates = _quest_talk(
        tmp_path, _rec(b"INFO", 90, who + stage + _script("SetStage FGC01Rats 90")),
        _rec(b"INFO", 91, who + _cond(58, 70, CONFESSION, op=0)))  # says nothing of use
    assert gates.moves == {("quill-weave", "mountain lions"): ((CONFESSION, ((0, 80.0),), 90),)}
    assert gates.moves_on("Quill-Weave", "Mountain Lions", {CONFESSION: 80}) == CONFESSION
    for stages in ({CONFESSION: 70}, {CONFESSION: 90}, {}):
        assert gates.moves_on("Quill-Weave", "Mountain Lions", stages) is None
    assert gates.moves_on("Arvena Thelas", "Mountain Lions", {CONFESSION: 80}) is None


def test_what_moves_no_quest_is_left_out(tmp_path):
    who, stage = _cond(72, 1, QUILL, op=0), _cond(58, 80, CONFESSION, op=0)
    move = _script("SetStage FGC01Rats 90")
    either = _cond(58, 80, CONFESSION, op=0, flags=1)
    angry = _script("SetStage FGC01Rats 90\r\nModDisposition player -20")
    for info in (stage + move, who + move, who + stage, who + either + move, who + stage + angry,
                 who + stage + _script("SetStage Other 90")):
        assert not _quest_talk(tmp_path, _rec(b"INFO", 90, info)).moves


def test_an_answer_that_hangs_on_something_unknown_can_move_a_quest_too(tmp_path):
    """AI-663: Countess Umbranox sends soldiers once a script has seen the gate before Anvil closed."""
    who, seen = _cond(72, 1, QUILL, op=0), _cond(53, 1, 0x26EBF, op=0)
    gates = _quest_talk(tmp_path, _rec(b"INFO", 90, who + seen + _script("SetStage FGC01Rats 21")),
                        _rec(b"INFO", 91, seen + _script("SetStage FGC01Rats 21")))
    assert not gates.moves and gates.stirs == {("quill-weave", "mountain lions"): frozenset({CONFESSION})}
    assert dialogue_gates._speaker({"text": ["Quill-Weave"]}, gates) == "Quill-Weave"


def test_the_menu_shows_what_moves_the_quest_and_goodbye_names_it(tmp_path):
    # onward_try took the confession for the end of it and left five times without asking.
    gates = _quest_talk(tmp_path, _rec(b"INFO", 90, _cond(72, 1, QUILL, op=0) + _cond(
        58, 80, CONFESSION, op=0) + _script("SetStage FGC01Rats 90")))
    log = ((10, "A contract."), (80, "Confront her."), (90, "She admitted it."))
    s = SimpleNamespace(
        dialogue_gates=gates, quest_catalog={CONFESSION: quest_log.Quest("A Rat Problem", log)},
        saved_journal=quest_log.SavedJournal(((CONFESSION, 80, 1), (CONFESSION, 10, 0)), 0),
        quest_updates=quest_log.Updates(), completed_quests=[])

    def menu(**heard):
        return {"kind": "dialogue", "text": ["Quill-Weave"], "options": [
            {"i": 0, "label": "Anvil"}, {"i": 1, "label": "Mountain Lions", **heard},
            {"i": 2, "label": "Goodbye"}]}

    view = menu(already_heard=True, heard_before=1, heard_from=["Pinarus Inventius"])
    opportunities.annotate_work_topics(s, view)
    assert view["options"][1:] == [
        {"i": 1, "label": "Mountain Lions", "moves_quest": "A Rat Problem"},
        {"i": 2, "label": "Goodbye", "ask_first": ["Mountain Lions"]}]
    assert "moves_quest" not in view["options"][0]
    # She has asked, and it was not enough.
    opportunities.annotate_work_topics(s, asked := menu(heard_from_this_npc=True))
    assert "ask_first" not in asked["options"][2]
    s.quest_updates.pending = {"a rat problem"}  # the log has moved on since the save
    opportunities.annotate_work_topics(s, moved := menu())
    assert "ask_first" not in moved["options"][2]


def test_a_cheap_answer_may_take_more_than_one_bribe(tmp_path):
    # Paid by Chanel: 11, 9 and 7 at 55, 61 and 67. Olav: 4 at 63 for 45 gold, and 70 is needed. Kithlan took
    # payments from 47 on in lab_carry43 and lab_carry44: 56, 63, 68, 71, 73, 75, 76, and 77 was the end.
    kithlan = [(47, 9), (56, 7), (63, 5), (68, 3), (71, 2), (73, 2), (75, 1), (76, 1), (77, 0)]
    for i, (score, bonus) in enumerate(kithlan[:5]):
        quote = dict(gold=275, disposition_bonus=bonus)
        assert dialogue_gates.bribes(quote, score, 72) == (5 - i, 275 * (5 - i))
        assert dialogue_gates.bribes(quote, score, 80) is None
    assert dialogue_gates.bribes(dict(gold=45, disposition_bonus=4), 63, 70) == (2, 90)
    assert dialogue_gates.bribes(dict(gold=30, disposition_bonus=11), 55, 80) == (4, 120)
    assert dialogue_gates.bribes(dict(gold=30, disposition_bonus=1), 10, 90) is None
    assert dialogue_gates.bribes(dict(gold=30), 55, 80) is None
    gates = _orgnolf(tmp_path)

    def advice(purse):
        bribe = dict(gold=45, disposition_bonus=4, disposition_if_paid=54, gold_if_paid=purse - 45)
        offer = dict(disposition=50, bribe=bribe)
        dialogue_gates.annotate(dict(kind="persuasion", text=["Orgnolf Hairy-Legs"], persuasion=offer), gates)
        return bribe["likely_worth_it"]

    assert "about 4 payments, 180 gold of your 3783" in advice(3783) and "That is little" in advice(3783)
    assert "about 4 payments" in advice(400) and "That is little" not in advice(400)
    assert "another way" in advice(100)


def test_what_an_accusation_costs_depends_on_the_person_and_the_quest(tmp_path):
    # The replies of the game to "Yes, I accuse you of the crime.", in its order.
    chanel, orgnolf, quest = _cond(72, 1, 52, op=0), _cond(72, 1, 51, op=0), 0x3151E
    enough = _cond(58, 60, quest)
    gates = _master(tmp_path, npcs=((51, "Orgnolf Hairy-Legs"), (52, "Chanel")), accuse=[
        _rec(b"INFO", 80, chanel + enough + _cond(76, 70) + _script("SetStage MS51 80")),
        _rec(b"INFO", 81, chanel + enough + _script("setstage ms51 75")),
        _rec(b"INFO", 82, chanel + _script("moddisposition player -20")),
        _rec(b"INFO", 83, orgnolf + enough + _script("moddisposition player -30\r\nSetStage MS51 70")),
        _rec(b"INFO", 84, orgnolf + _script("moddisposition player -10"))])
    said = "Yes, I accuse you of the crime."
    assert gates.cost("Chanel", said, {quest: 60}) is None  # life_01_035 backed out four times
    assert gates.cost("Chanel", said, {quest: 40}) == (20, False)
    assert gates.cost("Chanel", said) == (20, False)  # not known how far she is
    assert gates.cost("Orgnolf Hairy-Legs", said, {quest: 60}) == (30, True)
    assert gates.cost("Orgnolf Hairy-Legs", said, {quest: 40}) == (10, False)

    def gate(score, *more, quest_at=60):
        rows = [dict(label=said), dict(label="No, I'm not accusing you."), *more]
        menu = dict(kind="dialogue", text=["Chanel"], options=rows)
        dialogue_gates.annotate(menu, gates, {"chanel": score}, {quest: quest_at})
        assert ("lowers_disposition" in rows[0]) is (quest_at < 60)
        return rows[0].get("disposition_gate")

    assert "choose Persuasion" in gate(55)["hint"] and "now" in gate(72)["hint"]
    assert "hint" not in gate(55, dict(label="Goodbye"))
    # Nobody had shown onward_try_038 what she thinks of it. Below 70 she says that she does not trust it yet.
    assert "costs nothing" in gate(None)["hint"] and "met" not in gate(None)
    assert gate(None, quest_at=40) is None  # before that no liking helps, and it costs 20


def test_the_disposition_that_moves_the_quest_counts_not_the_next_refusal():
    # AI-485: Soris Arenim refuses at 30 and at 50, and sells the staff at 70.
    who, staff = "soris arenim", "Mage's Staff"

    def reply(needs, below, **more):
        at = ((7, 3, 20.0), (7, 4, below))
        return dialogue_gates.Reply(who=who, at=at, needs=needs, quest=7, **more)

    gates = dialogue_gates.Gates(opens={who: {staff: 30}}, replies={staff.casefold(): (
        reply(70, 60.0, known=False, moves=True, to=50), reply(50, 50.0), reply(30, 50.0),
        reply(None, 60.0))})
    for score in (20, 41, 59, 72):
        assert gates.gated("Soris Arenim", {7: 20}, score) == {staff: 70}
    menu = {"kind": "dialogue", "text": ["Soris Arenim"], "options": [{"label": staff}, {"label": "Goodbye"}]}
    dialogue_gates.annotate(menu, gates, {who: 59}, {7: 20})
    assert menu["options"][0]["disposition_gate"] == {
        "needs_disposition": 70, "last_seen_disposition": 59, "met": False}
    assert gates.gated("Soris Arenim", {}, 41) == {staff: 30}  # she has not begun that quest
    assert gates.gated("Soris Arenim", {7: 60}, 41) == {}


JOURNAL, MS11 = 0x38447, 0x17839


def _carius(tmp_path):
    """What Carius says of Raynil and of Gelebourne, as in the game and in its order."""
    his, said = _cond(72, 1, 51, op=0), _script("")
    return _master(tmp_path, npcs=((51, "Carius Runellius"), (52, "Erline Lirrian")), clues=[
        _rec(b"INFO", 80, his + _cond(58, 85, MS11)), _rec(b"INFO", 81, his + _cond(58, 30, MS11)),
        _rec(b"INFO", 82, his + _cond(58, 5, MS11) + _cond(76, 70)),
        _rec(b"INFO", 83, his + _cond(58, 5, MS11))],
        accuse=[_rec(b"INFO", 84, _cond(72, 1, 52, op=0) + said),
                _rec(b"INFO", 85, his + _cond(58, 85, MS11)),
                _rec(b"INFO", 86, his + _cond(79, 1, MS11, op=0) + _cond(47, 1, JOURNAL, op=0, flags=2)),
                _rec(b"INFO", 87, his)])


def test_an_answer_the_quest_has_passed_is_no_reason_to_win_somebody_over(tmp_path):
    # shara_after_055 was told to ask Carius of Raynil "now", 73 being more than 70, and did three times.
    gates = _carius(tmp_path)
    assert gates.gated("Carius Runellius", {MS11: 5}, 60) == {"Gather Clues": 70}
    assert gates.gated("Carius Runellius", {MS11: 80}, 60) == {} == gates.gated("Erline Lirrian", {}, 60)
    assert gates.gated("Carius Runellius", {}, 60) == {"Gather Clues": 70}  # not known how far she is
    menu = {"kind": "dialogue", "text": ["Carius Runellius"], "options": [{"label": "Gather Clues"}]}
    dialogue_gates.annotate(menu, gates, {"carius runellius": 73}, {MS11: 80})
    assert menu["options"] == [{"label": "Gather Clues"}]
    screen = {"kind": "persuasion", "text": ["Carius Runellius"], "options": [],
              "persuasion": {"disposition": 60}}
    dialogue_gates.annotate(screen, gates, {}, {MS11: 80})
    assert screen["persuasion"] == {"disposition": 60}


def test_what_somebody_wants_to_see_is_said_before_she_asks_a_third_time(tmp_path):
    # She had read Gelebourne's Journal and left it in the room. "What proof have you brought me?"
    gates, topic = _carius(tmp_path), "Yes, I accuse you of the crime."
    pack = dialogue_gates.carried({"items_complete": True, "items": [{"id": f"0x{JOURNAL:08X}", "count": 1}]})

    def row(pack, stage=80, **more):
        menu = {"kind": "dialogue", "text": ["Carius Runellius"], "options": [{"label": topic, **more}]}
        dialogue_gates.annotate(menu, gates, {}, {MS11: stage}, pack, lambda *a: "Gelebourne's Journal")
        return menu["options"][0]

    assert "whoever carries Gelebourne's Journal. It is not in your pack" in row({})["needs_item"]
    held = row(pack, already_heard=True, heard_from_this_npc=True)
    assert "Ask this now" in held["new_answer"] and "already_heard" not in held
    assert "new_answer" not in row(pack, same_reply_count=2)  # it changed nothing
    assert row({}, stage=85) == row(None) == {"label": topic}  # he has it, and a list that is not whole
    assert gates.shows("Erline Lirrian", topic, {MS11: 80}, None, {}) is None


def test_what_a_quest_not_begun_will_want_is_for_her_to_find_out(tmp_path):
    gates = _master(tmp_path, npcs=((51, "Agata"),), clues=[
        _rec(b"INFO", 80, _cond(72, 1, 51, op=0) + _cond(58, 20, MS11) + _cond(47, 9, 77, 2, flags=2))])
    assert gates.shows("Agata", "Gather Clues", {}, None, {}) is None
    assert gates.shows("Agata", "Gather Clues", {MS11: 20}, None, {77: 9}) == (False, ((77, 10),))
    assert gates.shows("Agata", "Gather Clues", {MS11: 20}, None, {77: 10}) == (True, ((77, 10),))
    assert dialogue_gates.things(((77, 10),), lambda ref, base: "Nirnroot") == "10 Nirnroot"


def test_a_choice_that_takes_gold_says_how_much(tmp_path):
    # AI-475: the two answers of Velwyn Benirus to "Yes, here's 5,000 gold." in the game's order.
    gold, topic, him = 0xF, "Mountain Lions", _cond(72, 1, QUILL, op=0)
    quest = _sub(b"QSTI", CONFESSION.to_bytes(4, "little"))
    gates = _quest_talk(
        tmp_path, _rec(b"INFO", 90, quest + him + _cond(47, 5000, gold, op=4, flags=2)),
        _rec(b"INFO", 91, quest + him + _script("player.removeitem gold001 5000\r\nsetstage FGC01Rats 30")))
    reply = gates.price("Quill-Weave", topic, {})
    assert (reply.gold, reply.quest, reply.to) == (5000, CONFESSION, 30)
    assert gates.price("Quill-Weave", "Anvil", {}) is None

    def shown(purse):
        menu = dict(kind="dialogue", text=["Quill-Weave"], options=[dict(label=topic)])
        dialogue_gates.annotate(menu, gates, {}, {}, purse)
        return menu["options"][0]

    assert shown({gold: 1133}) == {
        "label": topic, "price": "5,000 gold. You carry 1,133, too little: come back when you have it."}
    assert shown({gold: 6000})["price"] == "5,000 gold. You carry 6,000."
    assert "price" not in shown(None)


def test_a_refusal_that_ends_the_talk_is_known(tmp_path):
    # Orgnolf threw batch1_knight out nine times over "Gather Clues" (AI-791).
    def gates(flags):
        return _master(tmp_path, clues=[
            _rec(b"INFO", 80, _cond(72, 1, 51, op=0) + _cond(76, 60) + _sub(b"DATA", b"\0\0\0")),
            _rec(b"INFO", 81, _cond(72, 1, 51, op=0) + _sub(b"DATA", bytes((0, 0, flags))))])

    rude = gates(0x11)
    for score, out in ((None, {"Gather Clues": 60}), (59, {"Gather Clues": 60}), (60, {})):
        assert rude.turned_away("Orgnolf Hairy-Legs", {}, score) == out
    assert gates(0x10).turned_away("Orgnolf Hairy-Legs", {}, 20) == {}  # he only says no


def _volanaro(tmp_path, body_health):
    """The deal about J'skar: an excuse at 50, the offer at 70, and the stage set two answers later."""
    quest, him, jskar, okay, prank = 0x2CBC8, 0x2D01F, 72, 74, 75
    mine, own = _cond(72, 1, him, op=0), _sub(b"QSTI", struct.pack("<I", quest))
    at_ten = own + mine + _cond(58, 10, quest, op=0)

    def person(ref, health):
        data = bytes(21) + struct.pack("<H", health) + bytes(10)
        return _rec(b"NPC_", ref, _full("Volanaro") + _sub(b"DATA", data))

    def then(tag, topic):
        return _sub(tag, struct.pack("<I", topic))

    path = tmp_path / "Prank.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", person(0xA09A, body_health), person(him, 106))
        + _group(
            0, b"DIAL",
            _rec(b"DIAL", jskar, _full("J'skar")), _group(
                7, jskar,
                _rec(b"INFO", 80, at_ten + _cond(76, 70) + then(b"TCLT", okay)),
                _rec(b"INFO", 81, at_ten + _cond(76, 50) + then(b"NAME", jskar)),
                _rec(b"INFO", 82, own + mine)),
            _rec(b"DIAL", okay, _full("Okay. What is it?")), _group(
                7, okay, _rec(b"INFO", 83, own + mine + then(b"NAME", prank))),
            _rec(b"DIAL", prank, _full("Prank")), _group(
                7, prank, _rec(b"INFO", 84, own + mine + _script("SetStage MG06Bruma 20"))))
        + _group(0, b"QUST", _rec(b"QUST", quest, _sub(b"EDID", b"MG06Bruma\0"))))
    dialogue_gates._catalog.cache_clear()
    return dialogue_gates.catalog(path), quest


def test_the_answer_that_opens_the_way_counts_not_the_excuse_before_it(tmp_path):
    """vanilla_new_evil_024 was liked at more than 50, asked Volanaro six times, and heard the excuse."""
    gates, quest = _volanaro(tmp_path, body_health=0)
    assert gates.gated("Volanaro", {quest: 10}, 55) == {"J'skar": 70}
    # Once that stage is set, no answer opens anything new.
    assert gates.gated("Volanaro", {quest: 20}, 55) == {}


def test_a_body_of_the_same_name_takes_nothing_from_the_living(tmp_path):
    assert _volanaro(tmp_path, body_health=0)[0].opens == {"volanaro": {"J'skar": 50}}
    assert not _volanaro(tmp_path, body_health=106)[0].opens


def test_a_greeting_for_friends_counts_when_it_opens_something(tmp_path):
    """AI-1214: Ajum-Kajin curses whoever he does not like, and his list is empty then."""
    def says(ref, *more):
        return _rec(b"INFO", ref, _cond(72, 1, 51, op=0) + b"".join(more))

    def stage(n):
        return _cond(58, n, 90, op=0)

    path = tmp_path / "Greet.esm"
    opens = _sub(b"NAME", struct.pack("<I", 71))
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", _rec(b"NPC_", 51, _full("Ajum-Kajin")), _rec(b"NPC_", 52, _full("Dar-Ma")))
        + _group(0, b"DIAL", _rec(b"DIAL", 70, _full("GREETING")), _group(
            7, 70, says(80, stage(55), _cond(76, 90), opens), says(81, stage(45), _cond(76, 70), opens),
            says(82, _cond(79, 3, 90, op=0)),
            _rec(b"INFO", 83, _cond(72, 1, 52, op=0) + _cond(76, 60))),  # a warmer word and no more
            _rec(b"DIAL", 71, _full("Who leads them?")), _group(7, 71, says(84))))
    dialogue_gates._catalog.cache_clear()
    gates = dialogue_gates.catalog(path)
    assert [gates.gated("Ajum-Kajin", {90: n}, 56) for n in (40, 45, 55)] == [
        {}, {"GREETING": 70}, {"GREETING": 90}]
    assert gates.gated("Dar-Ma", {90: 45}, 56) == {} and not gates.takes(0, {})
    menu = {"kind": "persuasion", "text": ["Ajum-Kajin"], "persuasion": {
        "disposition": 56, "bribe": {"gold": 114, "disposition_if_paid": 75, "gold_if_paid": 2400}}}
    dialogue_gates.annotate(menu, gates, {}, {90: 45})
    assert "speak to them again" in menu["persuasion"]["bribe"]["likely_worth_it"]


def test_a_person_whose_own_script_waits_to_be_liked(tmp_path):
    """Ajum-Kajin gives in at 70 while the quest stands at 40. None of his answers says so (AI-1214)."""
    script = """scn Ajum
    Begin OnDeath
        SetStage Kidnap 105
    End
    Begin GameMode
    if ( GetStage Kidnap == 40 ) && ( willtalk == 0 )
        if ( currenthealth <= 20 ) && ( GetStage Kidnap == 40 )
            SetStage Kidnap 45
        endif
        ; if ( GetDisposition Player >= 10 )
        if ( GetDisposition Player > 69 ) && ( GetStage Kidnap == 40 )
            SetStage Kidnap 45
        endif
    endif
    End
    """
    path = tmp_path / "Waits.esm"
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"SCPT", _rec(b"SCPT", 60, _script(script)))
        + _group(0, b"QUST", _rec(b"QUST", 90, _sub(b"EDID", b"Kidnap\0")))
        + _group(0, b"NPC_", _rec(b"NPC_", 51, _full("Ajum-Kajin") + _sub(b"SCRI", struct.pack("<I", 60)))))
    dialogue_gates._catalog.cache_clear()
    gates = dialogue_gates.catalog(path)
    assert [gates.gated("Ajum-Kajin", {90: n}, 56) for n in (30, 40, 45)] == [{}, {"GREETING": 70}, {}]


def _eridor(tmp_path):
    """He asks where the vampires are. Only "They're already dead." leads on, by a second question."""
    quest, him = 0x3960, 0x39A6

    def says(ref, *back, script=""):
        return _rec(b"INFO", ref, _cond(72, 1, him, op=0) + (_script(script) if script else b"") + b"".join(
            _sub(b"TCLT", struct.pack("<I", topic)) for topic in back))

    talk = {70: ("Information", says(90, 71, 72, 73)), 71: ("Yes, Bloodcrust Cavern", says(91)),
            72: ("No.", says(92)), 73: ("They're already dead.", says(93, 74, 75)),
            74: ("Yes, here's some Vampire Dust.", says(94, script="SetStage MG13Information 50")),
            75: ("No.", says(95)), 76: ("Another day", says(96, 72, 77)), 77: ("Good luck.", says(97))}
    path = tmp_path / "Hunters.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", _rec(b"NPC_", him, _full("Eridor")))
        + _group(0, b"DIAL", *(part for topic, (title, info) in talk.items() for part in (
            _rec(b"DIAL", topic, _full(title)), _group(7, topic, info))))
        + _group(0, b"QUST", _rec(
            b"QUST", quest, _sub(b"EDID", b"MG13Information\0") + _full("Information at a Price"))))
    dialogue_gates._catalog.cache_clear()
    return dialogue_gates.catalog(path), quest


def test_the_one_answer_that_goes_on_with_the_quest_is_marked(tmp_path):
    """batch1_knight_228 gave the cave away with the first answer, and Eridor never asked again (AI-1227)."""
    gates, quest = _eridor(tmp_path)

    def marked(*labels, at):
        menu = {"kind": "dialogue", "text": ["Eridor"],
                "options": [{"i": i, "label": label} for i, label in enumerate(labels)]}
        dialogue_gates.annotate(menu, gates, {}, at)
        return {o["label"]: o["goes_on"] for o in menu["options"] if "goes_on" in o}

    three = "Yes, Bloodcrust Cavern", "No.", "They're already dead."
    on = "Of these answers, only this one goes on with Information at a Price."
    assert marked(*three, at={quest: 30}) == {"They're already dead.": on}
    assert marked("Yes, here's some Vampire Dust.", "No.", at={quest: 30}) == {
        "Yes, here's some Vampire Dust.": on}
    assert not marked(*three, at={quest: 50})  # it is past that
    assert not marked(*three, at={})  # a quest she does not have is for her to find out
    assert not marked("No.", "Good luck.", at={quest: 30})
    assert not marked(*three[:2], at={quest: 30})  # the one that leads on is not offered


def test_an_answer_that_means_two_things_is_not_marked():
    quest = {7: (20, "A Deal")}
    gates = dialogue_gates.Gates(asks={"volanaro": (
        {"yes.": quest, "no.": {}}, {"yes.": {}, "no.": {}}, {"fine.": quest, "done.": quest})})
    assert gates.goes_on("Volanaro", {"yes.", "no."}, {7: 10}) is None
    assert gates.goes_on("Volanaro", {"fine.", "done."}, {7: 10}) is None  # two ways: that is hers to decide
