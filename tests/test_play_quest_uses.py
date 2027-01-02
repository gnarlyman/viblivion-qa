"""AI-793: clues, levers and altars that a quest wants her to use, read from their scripts."""

import math
import struct
from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import onward, quest_log, quest_spots, quest_things, quest_uses
from vibqa.play import protocol as P
from vibqa.play import world as W
from vibqa.play.quest_uses import Gift, Use, Uses
from vibqa.play.quests import struck

CLUE = """scriptname MS51PaintingScript
;checks items as clues on activation
short CluesFound
begin onActivate
	if ( GetStage MS51 >= 35 ) && ( IsActionRef Player == 1 )
		set CluesFound to 1
	endif
end
"""
QUEST = "scn MS51Script\nbegin gamemode\nif PaintingRef.CluesFound == 1 && ( Clue1 == 0 )\nset Clue1 to 1\n" \
        "endif\nend\n"
ROOM, HALL = 0x900, 0x901
PAINTING, STOOL, LECTERN = 0x348E0, 0x348E1, 0x348E2
CANVAS = Use("000348E0", "ACTI", "Unusual Painting", ROOM, (300.0, 0.0, 0.0), math.inf, ((">=", 35),))
HASKILL = Gift("00000030", "Summon Haskill", 3)
CHEST = CANVAS._replace(ref="000348E2", kind="CONT", name="Lectern", cell=HALL)


def _use(condition, line="setstage MQ 20"):
    return f"begin onactivate\nif {condition}\n{line}\nendif\nend\n"


def _sub(tag, data):
    return tag + struct.pack("<H", len(data)) + data


def _rec(tag, form, *subs):
    body = b"".join(subs)
    return tag + struct.pack("<IIII", len(body), 0, form, 0) + body


def _group(label, kind, *rows):
    body = b"".join(rows)
    return b"GRUP" + struct.pack("<I4sII", 20 + len(body), label, kind, 0) + body


def _master(path):
    def script(form, text):
        return _rec(b"SCPT", form, _sub(b"SCTX", text.encode() + b"\0"))

    def placed(form, base, *name):
        return _rec(b"REFR", form, *name, _sub(b"NAME", struct.pack("<I", base)),
                    _sub(b"DATA", struct.pack("<6f", 300, 0, 0, 0, 0, 0)))

    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, script(0x10, CLUE), script(0x11, QUEST), script(0x12, "begin onload\nend\n"))
        + _group(b"QUST", 0, _rec(b"QUST", 0x3151E, _sub(b"EDID", b"MS51\0"), _sub(b"SCRI", b"\x11\0\0\0"),
                                  _sub(b"FULL", b"Canvas the Castle\0")))
        + _group(b"ACTI", 0, _rec(b"ACTI", 0x20, _sub(b"FULL", b"Unusual Painting\0"),
                                  _sub(b"SCRI", b"\x10\0\0\0")),
                 _rec(b"ACTI", 0x21, _sub(b"FULL", b"Stool\0"), _sub(b"SCRI", b"\x12\0\0\0")))
        + _group(b"SPEL", 0, *(
            _rec(b"SPEL", form, _sub(b"EDID", edid + b"\0"), _sub(b"FULL", name + b"\0"), _sub(b"EFID", code),
                 _sub(b"EFIT", struct.pack("<4s5I", code, 0, 0, 0, reach, 0)))
            for form, edid, name, code, reach in (
                (0x30, b"SELpSummonHaskill", b"Summon Haskill", b"SEFF", 0),
                (0x31, b"MG01Fireball", b"Fireball", b"FIDG", 2), (0x32, b"Unlock", b"Unlock", b"SEFF", 1))))
        + _group(b"DIAL", 0, _rec(b"DIAL", 0x40), _group(struct.pack("<I", 0x40), 7, *(
            _rec(b"INFO", 0x41 + i, _sub(b"SCTX", text + b"\0")) for i, text in enumerate((
                b"player.addspell SElpSummonHaskill\r\nSetStage MS51 3",
                b";player.addspell SElpSummonHaskill\r\nSetStage MS51 4",
                b"player.addspell MG01Fireball\nSetStage MS51 5",
                b"player.addspell Unlock\nSetStage MS51 6", b"SetStage MS51 7")))))
        + _group(struct.pack("<I", ROOM), 6, placed(PAINTING, 0x20, _sub(b"EDID", b"PaintingRef\0")),
                 placed(STOOL, 0x21), placed(0x348E9, 0x20)))
    return path


def test_a_clue_counts_when_the_script_of_the_quest_looks_at_it(tmp_path):
    uses = quest_uses.load(_master(tmp_path / "m.esm"))
    assert uses.by_quest == {0x3151E: (CANVAS,)}  # and not the second one of its kind, which no script names
    assert uses.react == {"00000020"} and uses.reacting == {f"{PAINTING:08X}", "000348E9"}


def test_a_spell_given_with_the_next_stage_is_there_to_be_cast(tmp_path):
    on_others = Gift("00000032", "Unlock", 6, "", 0)
    assert quest_uses.load(_master(tmp_path / "m.esm")).gifts == {0x3151E: (HASKILL, on_others)}


def _gifted(done=(3, 5), spells=("0x00000030",), says="I was given the ability to summon Haskill."):
    s = _player()
    s.quest_catalog = {0x3151E: quest_log.Quest("Canvas the Castle", ((3, says), (5, "I need to report.")))}
    s.quest_uses = Uses({}, frozenset(), gifts={0x3151E: (HASKILL,)})
    s.saved_journal = quest_log.SavedJournal(
        ((0x3151E, 3, 0), (0x3151E, 5, 1)), 0x3151E, progress={0x3151E: (frozenset(done), {})})
    s.cur["possessions"]["spells"] = [{"id": form, "selected": False} for form in spells]
    s.seq, s.sent = 1, []

    def step(turn, kind):
        s.sent.append(turn.render() if hasattr(turn, "render") else turn)
        return s.cur

    s.step = step
    return s


def test_what_a_quest_gave_her_to_cast_is_cast(monkeypatch):
    # batch1_neutral_134: "Go ahead. Summon him. He loves it." Veyra talked to Sheogorath for two sessions.
    from vibqa.play import combat_magic

    s = _gifted()
    monkeypatch.setattr(combat_magic, "select",
                        lambda _, name, power: (name == "Summon Haskill" and power, 4, 9))
    assert 'cast with item "Summon Haskill"' in quest_uses.how(s, "Canvas the Castle")
    assert quest_uses.how(s, "Some Other Quest") is None
    assert quest_uses.cast(s, "Berserk")["outcome"] == "no_confirmed_spell" and not s.sent
    assert quest_uses.cast(s, "summon haskill")["outcome"] == "cast" and len(s.sent) == 2
    after = quest_uses.how(s, "Canvas the Castle")  # and then back to whoever wanted to see it
    assert after.startswith("She has cast Summon Haskill. Now ask") and "I was given the ability" in after
    assert quest_uses.to_cast(s, "Summon Haskill")  # and may be done again


@pytest.mark.parametrize("effects, reads", [
    ([], True),  # a script: "Reverse Invisibility" of the quest in Aleswell
    ([{"range": "self", "hostile": False}], True),  # Water Breathing
    ([{"range": "target", "hostile": True}], False)])
@pytest.mark.parametrize("works", [True, False])
def test_a_scroll_in_her_pack_that_works_on_herself_is_read(monkeypatch, effects, reads, works):
    """batch1_neutral_203 carried what makes the people of Aleswell visible again, and neither `cast` nor
    `wear` took it."""
    from vibqa.play import combat_magic

    s, hands = _gifted(), []
    item = {"id": "0x0003001B", "count": 1}
    s.cur["possessions"] = {**(s.cur.get("possessions") or {}), "items": [item], "selected_spell": "0x777"}
    s.magic = SimpleNamespace(describe=lambda form: {
        "0003001B": {"name": "Reverse Invisibility", "kind": "scroll", "effects": effects},
        "00000777": {"name": "Own", "kind": "spell"}}.get(form, {}))
    monkeypatch.setattr(combat_magic, "select", lambda s, name, *, power=False, scroll=False: (
        hands.append((name, scroll)) or (True, 1, 1)))
    step = s.step

    def spend(turn, kind):
        item["count"] -= works and not s.sent
        return step(turn, kind)

    s.step = spend
    assert quest_uses.castable(s, "reverse invisibility") is reads
    out = quest_uses.cast(s, "Reverse Invisibility")
    if not reads:
        assert out["outcome"] == "no_confirmed_spell" and not s.sent
        return
    assert out["outcome"] == ("cast" if works else "cast_unconfirmed")
    assert hands == [("Reverse Invisibility", True), ("Own", False)]
    if works:
        assert not quest_uses.castable(s, "Reverse Invisibility")  # it is used up


@pytest.mark.parametrize("sign, outcome", [
    ("mp", "cast"), ("effect", "cast"), ("pose", "cast"), (None, "cast_unconfirmed")])
def test_her_own_spell_is_cast_on_herself(monkeypatch, sign, outcome):
    """batch1_knight_203: Buoyancy was refused. Water Breathing worked ten times, and each time the one scroll
    of that name in the pack was counted and was still there."""
    from vibqa.play import combat_magic

    s, hands = _gifted(), []
    s.cur["mp"] = 200.0
    s.cur["possessions"] = {"spells": [{"id": "0x111"}, {"id": "0x222"}], "selected_spell": "0x777",
                            "items": [{"id": "0x333", "count": 1}]}
    kind = {"kind": "spell", "effects": [{"range": "self", "hostile": False}]}
    s.magic = SimpleNamespace(describe=lambda form: {
        "00000111": {"name": "Water Breathing", **kind},
        "00000333": {"name": "Water Breathing", "kind": "scroll"},
        "00000222": {"name": "Flare", "kind": "spell", "effects": [{"range": "target", "hostile": True}]},
        "00000777": {"name": "Own", "kind": "spell"}}.get(form, {}))
    monkeypatch.setattr(combat_magic, "select", lambda s, name, *, power=False, scroll=False: (
        hands.append((name, scroll)) or (True, 1, 1)))
    step = s.step

    def spend(turn, kind):
        if sign == "mp":
            s.cur["mp"] -= 20.0
        elif sign == "effect":
            s.cur["possessions"]["effects"] = [{"active": True, "spell_id": "0x111"}]
        elif sign == "pose":  # Heal Minor Wounds at full health, fourteen times (batch1_neutral_211)
            s.cur["body"] = {"act": 2 if turn.lines else -1}
        return step(turn, kind)

    s.step = spend
    assert quest_uses.castable(s, "water breathing") and not quest_uses.castable(s, "Flare")
    assert quest_uses.cast(s, "Water Breathing")["outcome"] == outcome
    assert hands == [("Water Breathing", False), ("Own", False)]


@pytest.mark.parametrize("kind, again", [("power", "recharging"), ("lesser_power", "cast")])
def test_a_power_of_hers_is_cast_like_a_spell(monkeypatch, kind, again):
    """batch1_neutral_209 looked up Pilgrim's Grace, and was told twice that she knows no such spell."""
    from vibqa.play import combat_magic

    s, asked = _gifted(), []
    s._stash = {"hours": 30.0}
    s.cur["possessions"] = {"spells": [{"id": "0x444"}], "effects": []}
    grace = {"name": "Pilgrim's Grace", "kind": kind, "effects": [{"range": "self", "hostile": False}]}
    s.magic = SimpleNamespace(describe=lambda form: grace if form == "00000444" else {})
    monkeypatch.setattr(combat_magic, "select", lambda s, name, *, power=False, scroll=False: (
        asked.append(power) or (True, 1, 1)))
    step = s.step

    def work(turn, kind):
        s.cur["possessions"]["effects"] = [{"active": True, "spell_id": "0x444"}]
        return step(turn, kind)

    s.step = work
    assert quest_uses.castable(s, "Pilgrim's Grace")
    assert quest_uses.cast(s, "Pilgrim's Grace")["outcome"] == "cast" and asked == [True]
    assert quest_uses.cast(s, "Pilgrim's Grace")["outcome"] == again  # the one works once a day


def test_a_reward_is_not_waited_for():
    # "Manipulate Weather" at the end of the Shivering Isles: no entry speaks of it.
    s = _gifted(says="")
    assert quest_uses.gifts(s) and quest_uses.how(s, "Canvas the Castle") is None


LAY_ON = """
ref self
Begin ScriptEffectStart
set self to GetSelf
if ( Self == KellenRef )
    Player.removespell LayHands
    SetStage ND06 60
else
    Message "The spell has no effect.", 10
endif
End"""


def _touch(path, script=LAY_ON):
    """Knights of the Nine: stage 50 gives a spell that only Kellen can be healed with."""
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", script.encode() + b"\0")))
        + _group(b"QUST", 0, _rec(b"QUST", 0x50, _sub(b"EDID", b"ND06\0"), _sub(b"FULL", b"Mercy\0"),
                                  _sub(b"INDX", b"\x28\0"), _sub(b"INDX", b"\x32\0"),
                                  _sub(b"SCTX", b"Player.Addspell LayHands\0")))
        + _group(b"SPEL", 0, _rec(
            b"SPEL", 0x30, _sub(b"EDID", b"LayHands\0"), _sub(b"FULL", b"Lay Hands\0"),
            *(part for code in (b"SEFF", b"REFA") for part in (
                _sub(b"EFID", code), _sub(b"EFIT", struct.pack("<4s5I", code, 0, 0, 0, 1, 0)),
                *((_sub(b"SCIT", struct.pack("<I", 0x10)),) if code == b"SEFF" else ())))))
        + _group(struct.pack("<I", ROOM), 6, _rec(
            b"ACHR", 0x60, _sub(b"EDID", b"KellenRef\0"), _sub(b"NAME", struct.pack("<I", 0x61)))))
    return path


LAY_HANDS = Gift("00000030", "Lay Hands", 50, "00000060")


def test_a_spell_for_somebody_else_says_who(tmp_path):
    assert quest_uses.load(_touch(tmp_path / "a.esm")).gifts == {0x50: (LAY_HANDS,)}
    # with one that anybody can be hit with it is for her to say on whom
    (anybody,), = quest_uses.load(
        _touch(tmp_path / "b.esm", LAY_ON.replace("Self == KellenRef", "GetDead == 0"))).gifts.values()
    assert anybody == LAY_HANDS._replace(to="", area=0)


def _blessing(path, script, reach=0):
    """Knights of the Nine: the Prophet gives it and sets no stage. It strengthens her too."""
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", script + b"\0")))
        + _group(b"QUST", 0, _rec(b"QUST", 0x50, _sub(b"EDID", b"ND10\0"), _sub(b"FULL", b"Umaril\0")))
        + _group(b"SPEL", 0, _rec(
            b"SPEL", 0x30, _sub(b"EDID", b"Talos\0"), _sub(b"FULL", b"Blessing of Talos\0"),
            *(part for code in (b"SEFF", b"FOAT") for part in (
                _sub(b"EFID", code), _sub(b"EFIT", struct.pack("<4s5I", code, 0, 0, 30, reach, 0)),
                *((_sub(b"SCIT", struct.pack("<I", 0x10)),) if code == b"SEFF" else ())))))
        + _group(b"DIAL", 0, _rec(b"DIAL", 0x70), _group(struct.pack("<I", 0x70), 7, _rec(
            b"INFO", 0x71, _sub(b"SCTX", b"player.AddSpell Talos\0")))))
    return path


@pytest.mark.parametrize("asks, reach, known", [
    (b"GetStage ND10 == 50", 0, True), (b"GetStage ND10 >= 50", 0, False),
    (b"GetStage ND10 == 50", 1, False), (b"GetStage Other == 50", 0, False)])
def test_a_spell_waits_for_the_stage_that_its_script_asks_for(tmp_path, asks, reach, known):
    # batch1_neutral_187 had killed Umaril's body: "No open quest gave her a spell called Blessing of Talos".
    script = b"begin ScriptEffectStart\nif ( " + asks + b" )\nset Fight.Blessed to 1\nendif\nend"
    gifts = quest_uses.load(_blessing(tmp_path / "a.esm", script, reach)).gifts
    assert gifts == ({0x50: (Gift("00000030", "Blessing of Talos", 50),)} if known else {})


def _for_kellen(monkeypatch, *, near=True, works_at=1, walk="arrived"):
    from vibqa.play import chores, combat_magic, skills

    s = _gifted(says="I can Lay Hands on Kellen.")
    s.quest_uses = Uses({}, frozenset(), gifts={0x3151E: (LAY_HANDS._replace(stage=3),)})
    s.names_index = SimpleNamespace(name_of=lambda ref, base: "Kellen" if ref == LAY_HANDS.to else None)
    monkeypatch.setattr(combat_magic, "select", lambda _, name, power: (True, 1, 1))
    monkeypatch.setattr(skills, "go_to", lambda _, ref: {"outcome": walk, "steps": 1, "frames": 1})
    monkeypatch.setattr(skills, "_find", lambda obs, ref: {"ref": ref} if near else None)
    monkeypatch.setattr(chores, "face", lambda *_: (0.0, ["0 mouse_move 5 0"], 3))
    s.casts = 0

    def step(turn, kind):
        s.casts += "key_down 0x2E" in turn.text()
        if s.casts >= works_at:
            s.cur["possessions"]["spells"] = []
        return s.cur

    s.step = step
    return s


def test_it_is_cast_on_the_one_it_is_for(monkeypatch):
    # batch1_good_147 and 153: "No open quest gave her a spell called Lay Hands".
    s = _for_kellen(monkeypatch, works_at=2)  # Kellen steps aside once
    assert "for Kellen" in quest_uses.how(s, "Canvas the Castle")
    assert quest_uses.cast(s, "Lay Hands")["outcome"] == "cast" and s.casts == 2


@pytest.mark.parametrize("more, outcome, casts", [
    ({"near": False}, "gone", 0), ({"walk": "no_path"}, "no_path", 0),
    ({"works_at": 99}, "cast_unconfirmed", quest_uses.TRIES)])
def test_it_says_why_it_was_not_cast(monkeypatch, more, outcome, casts):
    s = _for_kellen(monkeypatch, **more)
    assert quest_uses.cast(s, "Lay Hands")["outcome"] == outcome and s.casts == casts


@pytest.mark.parametrize("more", [{"done": (5,)}, {"spells": ()}])
def test_a_spell_that_she_has_not_been_given_is_not_asked_for(more):
    assert quest_uses.gifts(_gifted(**more)) == []


@pytest.mark.parametrize("base, ref, does", [
    ("01000E6A", "00010491", True), ("01000E6A", "00010492", False), ("00000021", "00010491", False),
    ("00000020", "00010492", True), (None, "00010491", False)])
def test_a_plugin_may_give_a_thing_another_base(base, ref, does):
    """Knights of the Nine does so with the altar in Chorrol: batch1_neutral_041 left it uncured (AI-813)."""
    s = _player()
    s.quest_uses = Uses({}, frozenset({"00000020"}), frozenset({"00010491"}))
    assert quest_uses.reacts(s, base, ref) is does


@pytest.mark.parametrize("script, found", [
    (_use("isactionref player == 1 && opened == 0 && getstage MQ == 50", "setstage MQ 60"),
     [("mq", 60, (("==", 50),), "")]),
    (_use("getstagedone MQ 10 == 1 && getactionref == player"), [("mq", 20, ((">=", 10),), "")]),
    # A choice between two levers, an offering, or a stage that says nothing about when: hers to weigh.
    (_use("getstage MQ >= 18 && MQ.switchtwo < 1", "set MQ.chambertwo to 2"), []),
    (_use("getstage MQ >= 18 && player.getitemcount greenmote >= 1"), []),
    (_use("isactionref player == 1"), []),
    (_use("getstage MQ < 40 && isactionref player == 1"), []),
    ("begin gamemode\nif getstage MQ == 10\nsetstage MQ 20\nendif\nend\n", []),
])
def test_what_using_it_does_stands_in_its_script(script, found):
    assert quest_uses.read(script) == found


def _world():
    there = W._Record(0xA1, ROOM, "DOOR", "Door", (900.0, 0.0, 0.0), link=0xA2)
    back = W._Record(0xA2, HALL, "DOOR", "Door", (0.0, 0.0, 0.0), link=0xA1)
    return W.World({ROOM: W._Cell("Castle Chorrol West Tower", None, None),
                    HALL: W._Cell("Castle Chorrol Private Quarters", None, None)}, {}, [there, back])


def _player(stage=35, uses=(CANVAS, CHEST), **more):
    return SimpleNamespace(
        world=_world(), quest_uses=Uses({0x3151E: tuple(uses)}, frozenset({"00000020"})), survey=[],
        quest_catalog={0x3151E: quest_log.Quest("Canvas the Castle", ())}, completed_quests=[],
        saved_journal=quest_log.SavedJournal(((0x3151E, stage, 0),), 0x3151E), new_game=True, _stash={},
        driver=SimpleNamespace(name="codex-cli"), survey_query="Unusual Painting", names_index=None,
        _onward=None, _onward_told={}, cur=_here(), **more)


def _here(target=None, kind=18, **more):
    return {"mode": 1, "cell_id": "0x00000900", "pos": [0.0, 0.0, 0.0], "hp": 100.0, "hud": [],
            "possessions": {"max_hp": 100.0}, "active_quest": "0x0003151E", "active_quest_stage": 35,
            "nearby": [{"ref": f"0x{target}", "base": "0x00000020", "ft": kind, "pos": [100, 0, 0]}] if (
                target) else [],
            "target": {"ref": f"0x{target}", "form_type": kind} if target else None, **more}


def test_the_quest_goes_on_at_what_she_has_not_used():
    s = _player()
    assert [use.name for _, use in quest_uses.waiting(s)] == ["Unusual Painting", "Lectern"]
    quest_uses.used(s, CANVAS.ref)
    assert [use.name for _, use in quest_uses.waiting(s)] == ["Lectern"]
    s.cur["active_quest_stage"] = 20
    assert quest_uses.waiting(s) == []


def test_the_journal_says_what_is_left_to_examine():
    s = _player()
    text = quest_uses.how(s, "Canvas the Castle")
    assert "Unusual Painting (" in text and "Lectern (" in text and 'query "Canvas the Castle"' in text
    row = quest_uses.rows(s, "Canvas the Castle")[0]
    assert (row["ref"], row["type"], row["name"]) == (CANVAS.ref, "ACTI", "Canvas the Castle")
    assert quest_uses.rows(s, "Some Other Quest") == [] and quest_uses.how(s, "Some Other Quest") is None


def _arrives(s, use, **more):
    s.survey = [{"ref": use.ref, "name": use.name, "type": use.kind, "cell": "00000900",
                 "can_approach": True}]
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = _here(use.ref, 23 if use.kind == "CONT" else 18, **more)
    return onward.decide(s, {"mode": "game", "last": {"result": {"outcome": "arrived"}}}, "")


def test_she_examines_the_clue_that_she_walked_up_to(monkeypatch):
    """canvas_1 stood before both clues, and the quest did not go on."""
    monkeypatch.setattr(onward, "ON", True)
    s = _player()
    out = _arrives(s, CANVAS)
    assert out[0]["action"] == {"type": "activate"} and "the quest goes on" in out[1]["why"]
    assert quest_uses.due(s, CANVAS.ref) is None


def test_she_looks_into_the_chest_of_the_quest_and_takes_nothing(monkeypatch):
    monkeypatch.setattr(onward, "ON", True)
    s = _player()
    assert _arrives(s, CHEST, crime_warning=True)[0]["action"] == {"type": "activate"}
    menu = {"mode": "menu", "menu": {"kind": "container"}, "last": {"result": {"outcome": "completed"}}}
    assert onward.decide(s, menu, "")[0]["action"] == {"type": "press", "key": "tab"}
    assert onward.decide(s, menu, "") is None


@pytest.mark.parametrize("reacts, offering, does", [(True, False, True), (False, False, False),
                                                    (True, True, False)])
def test_whatever_reacts_is_used_once_when_she_came_for_it(reacts, offering, does, monkeypatch):
    monkeypatch.setattr(onward, "ON", True)
    s = _player(uses=(), door_asks={"00000020": ()} if offering else {})
    if not reacts:
        s.quest_uses = Uses({}, frozenset())
    out = _arrives(s, CANVAS)
    assert bool(out) == does and (not does or out[0]["action"] == {"type": "activate"})
    s._onward = None
    s.cur = _here()
    assert _arrives(s, CANVAS) is None  # the second time she has something else in mind


FIRE = """scn SE32FlameScript
short Button
Begin OnActivate
    If IsActionRef Player == 1
        If Player.GetItemCount SE32Doll >= 1
            MessageBox "Do you want to put the doll in the fire?"  "Yes" "No"
        ElseIf GetStage SE32 < 190
            MessageBox "The fire seems to pull at you."
        EndIf
    EndIf
End
Begin gameMode
    Set Button to GetButtonPressed
    If Button > -1
        If GetStageDone SE32 50 == 0 && GetStageDone SE32 55 == 0
            If Button == 0
                SetStage SE32 50
            EndIf
        EndIf
    EndIf
End"""
DOLL = ("00012D0C", 1, "Desideratus' Doll")
POT = """scn DASheogorathPotScript
Begin OnActivate
    if isActionRef player == 1
     if ( GetStage DASheogorath >= 40 ) && ( GetStage DASheogorath <= 45 ) && ( Player.GetItemCount Gouda==1 )
            MessageBox "Place the Olroy Cheese in the cooking pot?" "Yes" "No"
            set messageOn to 1
        endif
    endif
End
Begin GameMode
if ( MessageOn == 1 )
    set button to GetButtonPressed
    if ( button == 0 )
        SetStage DASheogorath 47
    endif
endif
End"""  # the pot of Border Watch keeps in a variable of its own that it has asked
NOT_YET = (("not done", 50), ("not done", 55))


@pytest.mark.parametrize("script, found", [
    (FIRE, [("se32", 50, NOT_YET, (("se32doll", 1),), "yes")]),
    (POT, [("dasheogorath", 47, ((">=", 40), ("<=", 45)), (("gouda", 1),), "yes")]),
    (POT.replace("set messageOn to 1", ""), []),  # then something else has to happen first
    (_use("isactionref player == 1 && ( player.getitemcount Crystal > 0 ) && ( activated == 0 )"),
     [("mq", 20, (), (("crystal", 1),), "")]),
    (_use("getstage mq >= 10 && player.getitemcount Crystal >= 3"),
     [("mq", 20, ((">=", 10),), (("crystal", 3),), "")]),
    (_use("player.getitemcount Crystal == 0"), []),  # what it says to those who come without
    (_use("player.getitemcount Crystal > 0 && player.getlevel >= 20"), []),  # more is needed
    (_use("getstage mq >= 10"), []),  # nothing to carry: `read` has those
    # One of several that the quest counts: a pedestal, a glass of wine, a pump.
    (_use("DoOnce == 0 && player.getitemcount Crystal >= 1", "set MQ.placed to 1"),
     [("mq", math.inf, (), (("crystal", 1),), "")]),
    (_use("player.getitemcount Crystal >= 1 && getstage MQ >= 25 && ( MQ.placed == 0 )",
          "set MQ.placed to 1"),
     [("mq", math.inf, ((">=", 25),), (("crystal", 1),), "")]),
    (_use("player.getitemcount Crystal >= 1", "set MQ.broken to ( MQ.broken + 1 )"),
     [("mq", math.inf, (), (("crystal", 1),), "")]),
    (_use("player.getitemcount Crystal >= 1", "set MQ.placed to 0"), []),
    (_use("player.getitemcount Crystal >= 1 && MQ.other == 0", "set MQ.placed to 1"), []),
    (_use("player.getitemcount Crystal >= 1", "set MQ.placed to 1\nsetstage MQ 20"),
     [("mq", 20, (), (("crystal", 1),), "")]),  # the stage says more
])
def test_what_a_thing_that_she_carries_is_used_on(script, found):
    assert quest_uses.offers(script) == found


def test_while_she_carries_the_doll_the_fire_is_the_way_on():
    # batch1_neutral_165: Hloval was helped first, and that is a later stage. The doll was still to burn.
    s = _gifted(done=(45, 130))
    s.quest_uses = Uses({0x3151E: (Use("000952F4", "ACTI", "Brazier", ROOM, (300.0, 0.0, 0.0), 50, NOT_YET,
                                       (DOLL,), "yes"),)}, frozenset())
    s.saved_journal = quest_log.SavedJournal(
        ((0x3151E, 3, 0), (0x3151E, 5, 1)), 0x3151E, progress={0x3151E: (frozenset((45, 130)), {})})
    assert not quest_uses.waiting(s)
    s.cur["possessions"]["items"] = [{"id": "0x00012D0C", "count": 1}]
    assert [use.ref for _, use in quest_uses.waiting(s)] == ["000952F4"]
    quest_uses.used(s, "000952F4")  # she may have answered No
    says = quest_uses.how(s, "Canvas the Castle")
    assert "used Desideratus' Doll (answer \"Yes\") on one of these: Brazier" in says
    s.saved_journal = s.saved_journal.__class__(
        s.saved_journal.entries, 0x3151E, progress={0x3151E: (frozenset((45, 55)), {})})
    assert not quest_uses.waiting(s)  # she gave it to one of the invaders


def test_each_pedestal_gets_one_of_what_she_carries():
    # vanilla_new_knight_067 had both bezoars, and no word of it that the pedestals take them.
    s = _gifted(done=(40,))
    places = tuple(Use(ref, "ACTI", "Enchanted Pedestal", ROOM, (x, 0.0, 0.0), math.inf, (), (DOLL,))
                   for ref, x in (("04002534", 300.0), ("0400202C", 600.0)))
    s.quest_uses = Uses({0x3151E: places}, frozenset())
    s.cur["possessions"]["items"] = [{"id": "0x00012D0C", "count": 2}]
    assert [use.ref for _, use in quest_uses.waiting(s)] == ["04002534", "0400202C"]
    assert "one of these: Enchanted Pedestal" in quest_uses.how(s, "Canvas the Castle")
    quest_uses.used(s, "04002534")  # a pump leaves her the pipe, and is done all the same
    assert [use.ref for _, use in quest_uses.waiting(s)] == ["0400202C"]
    s.cur["possessions"]["items"] = []
    assert not quest_uses.waiting(s)


@pytest.mark.parametrize("listed", [True, False])
def test_she_faces_the_thing_that_her_quest_wants_used(monkeypatch, listed):
    """lab_doll1 climbed up to the brazier, and stood beside it with nothing under the crosshair."""
    from vibqa.play import skills, vision

    s, went = _player(), []
    row = {"ref": "0x000952F4", "form_type": 18, "base": "0x0001353F", "pos": [300.0, 0.0, 0.0]}
    s.cur["nearby"] = [row] if listed else []

    def travel(session, point, *, door):
        went.append("travel")
        session.cur["nearby"] = [row]
        return {"outcome": "arrived", "steps": 2, "frames": 20}

    monkeypatch.setattr(skills, "travel", travel)
    monkeypatch.setattr(skills, "go_to", lambda session, ref, **_: went.append(ref) or {
        "outcome": "arrived", "steps": 1, "frames": 5})
    hit = {"ref": "000952F4", "type": "ACTI", "name": "Ghosts of Vitharn", "examine": "Brazier",
           "static": True, "cell": "00000900", "pos": [300.0, 0.0, 0.0], "can_approach": True}
    out = vision.approach(s, hit)
    assert went == (["000952F4"] if listed else ["travel", "000952F4"])
    assert out["outcome"] == "arrived" and out["steps"] == (1 if listed else 3)


def _chest(condition, line):
    return f"begin gamemode\nif {condition}\n{line}\nremoveitem RodBook 1\nset clear to 1\nendif\nend\n"


@pytest.mark.parametrize("script, things", [
    (_chest("( GetItemCount RodBook > 0 )", "Set MainRef.BookDone to 1"), {"rodbook"}),
    (_chest("GetItemCount RodBook == 1", "SetStage MQ 40"), {"rodbook"}),
    (_chest("GetItemCount RodBook > 0", "set done to 1"), set()),  # it only gives it back
    (_chest("GetItemCount RodBook == 0", "SetStage MQ 40"), set()),  # waits until it is taken out
    (_chest("player.GetItemCount RodBook > 0", "SetStage MQ 40"), set()),  # her pack, and not the chest
])
def test_a_chest_says_in_its_script_what_it_waits_for(script, things):
    assert quest_uses.takes(script) == things


def test_what_she_carries_goes_into_the_chest_of_this_place_that_waits_for_it():
    s = _player()
    book = ("01000F07", "Rodgar's Book")
    here = quest_uses.Taker("01001D17", "01000EEC", f"{ROOM:08X}", "Chest", (book,))
    s.quest_uses = Uses({}, frozenset(), takers=(here, here._replace(ref="0008696E", cell="00000901")))
    s.cur["cell_id"] = f"0x{ROOM:08X}"
    assert quest_uses.to_put_in(s) == []
    s.cur["possessions"] = {"items": [{"id": "0x01000F07", "count": 1}]}
    assert quest_uses.to_put_in(s) == [(here, *book)]


def test_what_a_chest_here_waits_for_is_worth_taking_from_any_other():
    """The main chest of Fort Bulwark: "left: Rodgar's Skull", and that was what the quest wanted."""
    s, skull = _player(), ("01000F05", "Rodgar's Skull")
    here = quest_uses.Taker("01001D11", "01000EE6", f"{ROOM:08X}", "Chest", (skull,))
    s.quest_uses = Uses({}, frozenset(), takers=(here,), refills=frozenset({"01001D12"}))
    s.cur["cell_id"] = f"0x{ROOM:08X}"
    assert quest_uses.awaited(s, "01001D12") == {"Rodgar's Skull"}
    assert quest_uses.awaited(s, "01001D11") == set()  # there it belongs
    assert quest_uses.refills(s, "01001D12") and not quest_uses.refills(s, "01001D11")
    s.cur["cell_id"] = "0x00000901"
    assert quest_uses.awaited(s, "01001D12") == set()


# --- Things that wait to be struck by spells ---

PILLAR = """scriptName MG10GiantColumnSCRIPT
short trigger
short opened
begin onMagicEffectHit FIDG
	if ( GetStage MG10 >= 40 )
		return
	endif
	if ( opened == 0 )
		set opened to 1
		return
	else
		set trigger to 1
	endif
End
begin OnMagicEffectHit DGSP
	if ( opened == 1 )
		set opened to 2
		SetStage MG10 40
	else
		set trigger to 1
	endif
End
Begin OnMagicEffectHit
	if ( opened < 2 )
		set trigger to 1
	endif
End
Begin Gamemode
	if ( trigger == 1 )
		set opened to 0
	endif
End
"""
ROCK = """begin OnMagicEffectHit SHDG
if ( GetStageDone MG05A 40 == 1 )
	if ( Player.GetItemCount WelkyndStone >= 1 )
		if ( Player.GetDistance CloudTopRock < 700 )
			if ( targethit != -1 )
				set targethit to 1
			endif
		endif
	endif
endif
End
begin gamemode
if ( targethit == 1 )
	if ( GetStage MG05A == 40 )
		SetStage MG05A 100
	endif
endif
End
"""


def test_the_script_says_which_spells_and_in_which_order():
    assert struck.read(PILLAR) == ("mg10", 40, (), ("FIDG", "DGSP"), ())
    assert struck.read(ROCK) == ("mg05a", 100, ((">=", 40),), ("SHDG",), (("welkyndstone", 1),))
    # An altar that only works in a certain night is nothing that a spell alone brings about, and a trap that
    # spells set off is no quest's.
    assert struck.read(ROCK.replace("targethit != -1", "Moon.Halo == 1")) is None
    assert struck.read(PILLAR.replace("SetStage MG10 40", "")) is None


def _spells(path):
    """The pillar bears no name, and a chest in the same room has a scroll for it."""
    def placed(form, base, x):
        return _rec(b"REFR", form, _sub(b"NAME", struct.pack("<I", base)),
                    _sub(b"DATA", struct.pack("<6f", x, 0, 0, 0, 0, 0)))

    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", PILLAR.encode() + b"\0")))
        + _group(b"QUST", 0, _rec(b"QUST", 0x3151E, _sub(b"EDID", b"MG10\0"), _sub(b"FULL", b"Secret\0"),
                                  *(_sub(b"INDX", struct.pack("<H", n)) for n in (30, 37, 40, 50))))
        + _group(b"ACTI", 0, _rec(b"ACTI", 0x20, _sub(b"SCRI", b"\x10\0\0\0")))
        + _group(b"CONT", 0, _rec(b"CONT", 0x70, _sub(b"FULL", b"Chest\0"),
                                  _sub(b"CNTO", struct.pack("<Ii", 0x81, 1))))
        + _group(struct.pack("<I", ROOM), 6, placed(0x348E0, 0x20, 300), placed(0x348E7, 0x70, 500))
        + _group(struct.pack("<I", HALL), 6, placed(0x348E8, 0x70, 0)))
    return path


COLUMN = Use("000348E0", "ACTI", struck.NAMELESS, ROOM, (300.0, 0.0, 0.0), 40, ((">=", 37),),
             blows=("FIDG", "DGSP"))
LEFT = struck.Scroll("00000081", "000348E7", "Chest", (500.0, 0.0, 0.0), ROOM)


def test_what_waits_for_spells_is_found_without_a_name_and_with_the_chest_beside_it(tmp_path):
    uses = quest_uses.load(_spells(tmp_path / "m.esm"))
    assert uses.by_quest == {0x3151E: (COLUMN,)} and uses.scrolls == (LEFT,)


def _caster(stage=37, scrolls=0, hits=()):
    """She knows Flare, and Sever Magicka is a scroll. `hits`: what she loses at each cast."""
    effects = {"00000080": ("Flare", "spell", "FIDG", "target"),
               "00000081": ("Sever", "scroll", "DGSP", "touch"), "00000082": ("Own", "spell", "REHE", "self")}
    s = _player(stage, uses=(COLUMN,))
    s.quest_uses = s.quest_uses._replace(scrolls=(LEFT,))
    s.magic = SimpleNamespace(describe=lambda form: {} if form not in effects else {
        "name": effects[form][0], "kind": effects[form][1], "effects": [
            {"code": effects[form][2], "range": effects[form][3], "area": 0, "magnitude": 5}]})
    s.cur.update(active_quest_stage=stage, mp=50.0, possessions={
        "spells": [{"id": "0x00000080"}, {"id": "0x00000082"}], "selected_spell": "0x00000082",
        "items": [{"id": "0x00000081", "count": scrolls}] if scrolls else []})
    s.seq, s.hand, s.cast, blows = 1, "", [], iter(hits)

    def step(turn, kind):
        if any(line.endswith("key_down 0x2E") for line in turn.lines):
            s.cast.append(s.hand)
            s.cur["hp"] -= next(blows, 0)
            if s.hand == "Flare":
                s.cur["mp"] -= 5
            else:
                s.cur["possessions"]["items"][0]["count"] -= 1
            if s.cast == ["Flare", "Sever"]:
                s.cur["active_quest_stage"] = 40
        return s.cur

    s.step = step
    return s


def test_what_she_lacks_for_it_is_fetched_from_the_chest_first():
    s = _caster()
    assert quest_uses.waiting(s) == [] and struck.lacking(s, COLUMN.blows) == ("DGSP",)
    assert quest_uses.awaited(s, LEFT.chest) == {"Sever"} and quest_uses.awaited(s, "000348E8") == set()
    assert [(t.name, t.places[0].ref) for t in quest_things.waiting(s, "Canvas the Castle")] == [
        ("Sever", LEFT.chest)]
    assert quest_things.waiting(s, "canvas the castle")
    assert quest_uses.how(s, "Canvas the Castle") is None  # the chest is the next thing to say
    s.quest_uses = s.quest_uses._replace(scrolls=())
    assert "She still lacks: Damage Magicka" in quest_uses.how(s, "Canvas the Castle")

    s = _caster(scrolls=1)
    assert quest_uses.waiting(s) == [("Canvas the Castle", COLUMN)]
    assert quest_uses.awaited(s, LEFT.chest) == set()
    assert "struck by Fire Damage, then Damage Magicka" in quest_uses.how(s, "Canvas the Castle")
    assert quest_uses.waiting(_caster(stage=30, scrolls=1)) == []  # that is not what the quest is about yet


def test_what_lies_behind_it_is_not_where_the_quest_goes_on():
    # Brienne was sent to the shut door behind the pillar again and again.
    s = _caster()
    before, behind = (quest_spots.Spot(f"0000050{n}", (0.0, 0.0, 0.0), HALL, 100.0, stage, ((">=", 37),))
                      for n, stage in ((1, 38), (2, 50)))
    s.quest_spots = {0x3151E: (behind,)}
    assert quest_spots.waiting(s) == []
    s.quest_spots = {0x3151E: (before, behind)}
    assert quest_spots.waiting(s) == [("Canvas the Castle", before)]
    s.quest_spots, s.cur["active_quest_stage"] = {0x3151E: (behind,)}, 40
    assert quest_spots.waiting(s) == [("Canvas the Castle", behind)]


@pytest.fixture
def at_it(monkeypatch):
    from vibqa.play import chores, combat_magic, skills

    def select(s, name, *, power=False, scroll=False):
        s.hand = name
        return True, 1, 1

    monkeypatch.setattr(combat_magic, "select", select)
    monkeypatch.setattr(skills, "go_to", lambda s, ref: {"outcome": "arrived", "steps": 1, "frames": 5})
    monkeypatch.setattr(skills, "_find", lambda obs, ref: {"ref": ref, "pos": [300, 0, 0], "dist": 300.0})
    monkeypatch.setattr(chores, "face", lambda s, obs, it: (0.0, [], 1))


def test_she_casts_them_one_after_the_other(at_it):
    s = _caster(scrolls=1)
    assert quest_uses.castable(s, struck.NAMELESS) and not quest_uses.castable(s, "Berserk")
    out = quest_uses.cast(s, struck.NAMELESS)
    assert out["outcome"] == "cast" and s.cast == ["Flare", "Sever"]
    assert s.hand == "Own"  # healing counts on that one
    assert quest_uses.waiting(s) == []


def test_a_spell_whose_magicka_is_back_at_once_has_still_been_cast(at_it):
    """batch1_neutral_230: a Flare cost so little that the look after it found all of her magicka."""
    s = _caster(scrolls=1)
    step = s.step

    def and_it_is_back(turn, kind):
        casts = len(s.cast)
        step(turn, kind)
        s.cur["mp"], s.cur["body"] = 50.0, {"act": 2 if len(s.cast) > casts else -1}
        return s.cur

    s.step = and_it_is_back
    assert quest_uses.cast(s, struck.NAMELESS)["outcome"] == "cast" and s.cast == ["Flare", "Sever"]


def test_it_is_not_done_while_the_game_shows_that_the_quest_still_waits(at_it):
    """She had struck twice with the first one, which sets the pillar back, and believed that it was open."""
    s = _caster(scrolls=2)
    s.cast.append("Flare")  # one that nobody has counted
    out = quest_uses.cast(s, struck.NAMELESS)
    assert out["outcome"] == "cast_unconfirmed" and "from the first one" in out["hint"]
    assert quest_uses.waiting(s)
    s._stash["quest_things_used"] = {COLUMN.ref: 40}  # as an earlier session has left it
    assert quest_uses.waiting(s)
    s.cur["active_quest"] = None  # nothing on the screen speaks against it
    assert quest_uses.waiting(s) == []


def test_the_word_of_the_journal_after_the_last_one_is_no_failure(at_it):
    s = _caster(scrolls=1)
    step = s.step

    def and_then_the_journal(turn, kind):
        step(turn, kind)
        s.cur["mode"] = 2 if len(s.cast) == 2 else 1
        return s.cur

    s.step = and_then_the_journal
    out = quest_uses.cast(s, struck.NAMELESS)
    assert out["outcome"] == "cast" and out["spells"] == ["Flare", "Sever"] and quest_uses.waiting(s) == []


def test_she_stops_when_it_strikes_back(at_it):
    s = _caster(scrolls=1, hits=(30,))
    assert quest_uses.cast(s, struck.NAMELESS)["outcome"] == "hp_drop" and s.cast == ["Flare"]
    assert quest_uses.waiting(s)  # and may try again


def test_at_the_thing_she_casts_and_does_not_only_look(monkeypatch):
    s = _caster(scrolls=1)
    plan = {"next": "walk", "to": {"ref": COLUMN.ref}, "quest": "Canvas the Castle"}
    move = onward._examine(s, s.cur, plan, {"last": {"result": {"outcome": "arrived"}}})
    assert move["action"] == {"type": "cast", "item": struck.NAMELESS} and plan["next"] == "through"


STATUE = b"""Begin GameMode
if ( GetStage DASanguine == 30 )
SetStage DASanguine 100
Player.AddItem Rose 1
elseif ( Speech == 5 )
SetStage DASanguine 20
Player.AddSpell Stark
endif
End"""


@pytest.mark.parametrize("reach, known", [(2, True), (1, True), (0, False)])
def test_a_statue_gives_a_spell_to_use_on_others(tmp_path, reach, known):
    """Sanguine, Namira and Hermaeus Mora do so, in the breath that sets the stage."""
    path = tmp_path / "a.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", 0, _rec(b"SCPT", 0x10, _sub(b"SCTX", b"Begin ScriptEffectStart\nEnd\0")),
                 _rec(b"SCPT", 0x11, _sub(b"SCTX", STATUE + b"\0")))
        + _group(b"QUST", 0, _rec(
            b"QUST", 0x50, _sub(b"EDID", b"DASanguine\0"), _sub(b"FULL", b"Sanguine\0")))
        + _group(b"SPEL", 0, _rec(
            b"SPEL", 0x30, _sub(b"EDID", b"Stark\0"), _sub(b"FULL", b"Stark Reality\0"),
            *(part for code in (b"SEFF", b"DRHE") for part in (
                _sub(b"EFID", code), _sub(b"EFIT", struct.pack("<4s5I", code, 0, 300, 120, reach, 0)),
                *((_sub(b"SCIT", struct.pack("<I", 0x10)),) if code == b"SEFF" else ()))))))
    gifts = quest_uses.load(path).gifts
    assert gifts == ({0x50: (Gift("00000030", "Stark Reality", 20, "", 300),)} if known else {})


def _with_guests(monkeypatch, area, marker="0x00023500", asked=True, stage=5):
    """Two guests of Sanguine's dinner and a dead one, and the marker of the quest on the table."""
    from vibqa.play import combat_magic

    s = _gifted()
    s.quest_catalog = {0x3151E: quest_log.Quest(
        "Sanguine", ((3, "An offering."), (5, "I am to cast Stark Reality on her.")))}
    s.saved_journal = replace(s.saved_journal, entries=((0x3151E, 5, 1), (0x3151E, 3, 0)))
    gift = Gift("00000030", "Stark Reality", stage, "", area)
    s.quest_uses = Uses({}, frozenset(), gifts={0x3151E: (gift,)})
    s.magic = SimpleNamespace(describe=lambda _: {})
    there = {"0001C16B": [-1751, 540, -317], "0001C170": [-1874, 545, -319], "0001C1DD": [-1780, 628, -317]}
    s.cur.update(
        pos=[-1687.0, 364.0, -319.0], rot=[0.0, 0.0], mp=250.0, active_quest_stage=5,
        active_quest="0x0003151E" if asked else "0x00000001",
        markers=[{"target": marker, "door": "0x0", "pos": [-1781.0, 628.0, -290.0]}] if marker else [],
        nearby=[{"ref": f"0x{who}", "base": "0x1", "ft": 35, "pos": pos, "dead": int(who == "0001C1DD")}
                for who, pos in there.items()])
    monkeypatch.setattr(combat_magic, "select", lambda *_, **__: (True, 1, 1))
    return s


@pytest.mark.parametrize("ref, marker, asked, at", [
    (None, "0x0001C170", True, "0001C170"),  # a priest of Namira's quest, whom it points at
    ("0001C16B", "0x0001C170", True, "0001C16B"), ("0001C170", None, False, "0001C170"),
    (None, None, True, None), (None, "0x0001C170", False, None), (None, "0x00023500", True, None),
    ("00000999", "0x0001C170", True, None), ("0001C1DD", "0x0001C170", True, None)])  # a dead one
def test_a_spell_for_others_is_cast_at_one_of_them(monkeypatch, ref, marker, asked, at):
    """batch1_neutral_222 sat down to the dinner with the spell of Sanguine, and it was refused four times."""
    s, struck_at = _with_guests(monkeypatch, 1, marker, asked), []
    monkeypatch.setattr(quest_uses, "throw", lambda _, who, spell: struck_at.append((who, spell.name)) or {
        "outcome": "cast", "steps": 2, "frames": 2})
    assert "the ref of one of them" in quest_uses.how(s, "Sanguine")
    out = quest_uses.cast(s, "stark reality", ref)
    assert out["outcome"] == ("cast" if at else "gone")
    assert struck_at == ([(at, "Stark Reality")] if at else [])


@pytest.mark.parametrize("ref, walk, outcome", [
    (None, "arrived", "cast"), (None, "already_here", "cast"), ("0001C16B", "arrived", "cast"),
    (None, "stuck", "stuck"), ("00000999", "arrived", "gone")])
def test_a_wide_spell_is_cast_over_their_heads(monkeypatch, ref, walk, outcome):
    """lab_stark1 to 4: at one guest it took two of five, for the table was before the others. At the wall
    behind them it took all, and the quest went on."""
    from vibqa.play import skills

    s, turns = _with_guests(monkeypatch, 300), []
    monkeypatch.setattr(skills, "go_to", lambda *_: {"outcome": walk, "steps": 1, "frames": 1})
    monkeypatch.setattr(skills, "go_to_marker", lambda *_: {"outcome": walk, "steps": 1, "frames": 1})
    monkeypatch.setattr(quest_uses, "throw", lambda *_: pytest.fail("not at one of them"))

    def step(turn, kind):
        text = turn.text()
        if "key_down 0x2E" in text:
            turns.append(list(s.cur["rot"]))
            s.cur["mp"] -= 5.0
        for line in text.splitlines():
            if "mouse_move" in line:
                dx, dy = map(int, line.split()[2:4])
                pitch, yaw = s.cur["rot"]
                s.cur["rot"] = [pitch + dy / P.COUNTS_PER_RAD, yaw + dx / P.COUNTS_PER_RAD]
        return s.cur

    s.step = step
    assert quest_uses.cast(s, "Stark Reality", ref)["outcome"] == outcome
    for pitch, _ in turns:
        assert -25 < math.degrees(pitch) < -15
    assert len(turns) == (outcome == "cast")


def test_the_entry_after_the_spell_asks_for_no_other(monkeypatch):
    """"I have succeeded in casting the Stark Reality spell" stands at the next stage."""
    assert quest_uses.how(_with_guests(monkeypatch, 300, stage=3), "Sanguine") is None
