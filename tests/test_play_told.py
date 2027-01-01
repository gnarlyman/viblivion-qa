"""A door that says what it needs instead of opening (AI-513)."""

from types import SimpleNamespace

import pytest

from vibqa.play import levers, loot, onward, skills, told, vision
from vibqa.play.soak.chapters import TurnRing

DOOR, BASE = "0004D779", "0018D140"
FIRST, SECOND = ("0018D13E", "First Hunter's Run Key"), ("0018D13F", "Second Hunter's Run Key")
SAYS = "You must have the Hunter's Run keys to open this door."


def session(*bag, base=BASE):
    target = {"ref": f"0x{DOOR}", "base": f"0x{base}", "form_type": 24}
    nearby = [{"ref": "0x0001FEED", "base": "0x0001FEE8", "dead": 1, "dist": 1035.0}]
    cur = {"mode": 1, "target": target, "nearby": nearby,
           "possessions": {"items": [{"id": i, "count": 1} for i in bag]}}
    return SimpleNamespace(
        cur=cur, turns=[], door_asks={BASE: ((FIRST, SECOND),)}, holders={"0001FEE8": {SECOND[0]}},
        name_of=lambda ref, base: "Kurdan's Nord Hunter",
        names_index=SimpleNamespace(names={"0001FEE8": "Kurdan's Nord Hunter"}, lock_keys={}))


def use(s, ref=None):
    before = {**s.cur, "target": {**s.cur["target"], **({"ref": ref} if ref else {})}}
    s.turns.append({"actor": "model", "action": {"type": "activate"}, "before": before})


def test_it_tells_which_key_is_missing_and_who_has_it():
    s = session(FIRST[0])
    use(s)
    lacks = told.note(s, SAYS)
    assert lacks == ("You do not have the Second Hunter's Run Key. Kurdan's Nord Hunter had it and lies dead "
                     "near here: loot 0001FEED.")
    out = told.refusal(s)
    assert out["outcome"] == "says_the_same" and out["said"] == SAYS and out["hint"] == lacks
    s.cur["possessions"]["items"].append({"id": SECOND[0], "count": 1})
    assert told.refusal(s) is None and told.missing(s, BASE) is None


@pytest.mark.parametrize("carried", [True, False])
def test_what_the_game_says_when_a_key_opens_a_door_is_no_refusal(carried):
    # batch1_neutral_168 opened the armory of Vitharn twice, was thrown out and found it locked again. From
    # then on "Door opened with Vitharn Armory Key." stood for a refusal, and seven uses did nothing.
    key = "00052252"
    s = session(*([key] if carried else ["0000000F"]), base="00040130")
    s.names_index.lock_keys, s.cur["hud"] = {DOOR: key}, ["Hard"]
    for _ in range(3):
        use(s)
        told.note(s, "Door opened with Vitharn Armory Key.")
    assert (told.refusal(s) is None) == carried


def test_a_door_that_does_not_say_what_it_needs_is_tried_twice():
    s = session(base="00001234")
    use(s)
    assert told.note(s, "It won't budge.") is None and told.refusal(s) is None
    use(s)
    told.note(s, "It won't budge.")
    assert told.refusal(s)["outcome"] == "says_the_same"
    use(s, ref="0x00005678")  # a lever somewhere
    assert told.refusal(s) is None


def test_a_door_is_tried_again_after_hours_also_when_only_the_last_records_are_kept():
    """Agarmir's door is barred while he is home. Elara waited until 16 and 17, he was out, and the door was
    refused five times: its place in the list of records lay beyond the end of the 128 that are kept."""
    s = session(base="00001234")
    s.turns = TurnRing(8)
    for _ in range(20):
        s.turns.append({"actor": "skill", "action": {"type": "walk"}, "before": {}})
    for _ in range(2):
        use(s)
        told.note(s, "It appears that Agarmir is home, and the door is barred from the inside.")
    assert told.refusal(s)["outcome"] == "says_the_same"
    s.turns.append({"actor": "model", "action": {"type": "wait_hour"}, "before": {}})
    assert told.refusal(s) is None
    use(s)
    told.note(s, "It appears that Agarmir is home, and the door is barred from the inside.")
    assert told.refusal(s)["outcome"] == "says_the_same"
    for _ in range(8):  # so much later that the use of the door is no longer among them
        s.turns.append({"actor": "skill", "action": {"type": "walk"}, "before": {}})
    assert told.refusal(s) is None


def test_a_refusal_that_names_somebody_tells_their_hours(monkeypatch):
    """Elara was told that Agarmir is home, and waited for him until an hour at which he is home too."""
    asked = []

    def day_of(session, name):
        asked.append(name)
        return {"where": ["20-08 Agarmir's House"], "hint": "until 8:00"} if name == "Agarmir" else None

    monkeypatch.setattr(vision, "day_of", day_of)
    s = session(base="00001234")
    for _ in range(2):
        use(s)
        assert told.note(s, "It appears that Agarmir is home, and the door is barred from the inside.") == (
            "Agarmir: 20-08 Agarmir's House. until 8:00")
    assert told.refusal(s)["hint"].startswith("Agarmir: ") and asked[-1] == "Agarmir"
    s.turns.append({"actor": "model", "action": {"type": "wait_hour"}, "before": {}})
    assert told.refusal(s) is None  # he may have gone out


def test_what_a_script_asks_for():
    door = """Begin OnActivate
        if ( Player.GetItemCount KeyA == 1 ) && ( Player.GetItemCount KeyB == 1 )
            Activate
        endif
    End"""
    assert told.wants(door) == [("keya", "keyb")]
    shrine = """Begin OnActivate
        if player.getitemcount Bear >= 1 && player.getitemcount Wolf >= 1
        elseif player.getitemcount Bear >= 1
        elseif player.getitemcount Wolf >= 1
        endif
    End
    Begin GameMode
        if player.getitemcount Cat == 1
        endif
    End"""
    assert told.wants(shrine) == [("bear",), ("wolf",)]
    s = session()
    s.door_asks = {BASE: ((("1", "Bear Pelt"),), (("2", "Wolf Pelt"),))}
    assert told.missing(s, BASE) == "It takes one of these, and you have none: Bear Pelt; Wolf Pelt."


GROTTO = """short activateOK
    begin OnActivate
        if IsActionRef player == 1
            if player.GetEquipped MQ15Bracers == 1
                MessageBox "The bands emit a red glow and the door opens.", "Done"
                set activateOK to 1
            else
                MessageBox "The door is smooth and featureless."
            endif
        else
            Activate
        endif
    end
    begin gamemode
        if getbuttonpressed > -1 && activateOK == 1
            set activateOK to 0
            Activate player
        endif
    end"""


@pytest.mark.parametrize("script, asks", [
    (GROTTO, [("mq15bracers",)]),
    ("""Begin OnActivate
        if IsActionRef player == 1
            If player.GetItemCount Key == 0
                Lock 100
            else
                Unlock
                Activate
            endif
        elseif IsActionRef Telaendril == 1
            Activate
        endif
    End""", [("key",)]),
    ("""Begin OnActivate
        if ( Player.GetItemCount KeyA == 1 ) && ( Player.GetItemCount KeyB == 1 )
            Activate
        endif
    End""", [("keya", "keyb")]),
    # It opens without the thing as well, or something else has to be so that nobody can tell from here.
    ("""Begin OnActivate
        if ( GetStage MS08 < 60 )
            Activate
        elseif ( Player.GetItemCount Key == 1 )
            Activate
        endif
    End""", []),
    ("""Begin OnActivate
        if actionRef.GetEquipped MQ15Bracers == 1
            MessageBox "The bands on your wrists glow."
        else
            Activate
        endif
    End""", []),
    ("""Begin OnActivate
        if player.GetEquipped Cowl == 1
            set SECrime.Cowl to 1
        endif
        Activate
    End""", []),
])
def test_the_things_without_which_a_door_never_opens(script, asks):
    assert told.seals(script) == asks


def test_a_place_behind_a_sealed_door_is_shut_off_until_she_has_the_thing():
    """rt_life_41 died at the smooth door of the Forbidden Grotto, without the bands that open it."""
    bands = ("0003C803", "Bands of the Chosen", True)
    s = session()
    s.door_seals = {"000391B6": ((bands,),)}
    beyond = {"type": "CELL", "name": "The Forbidden Grotto", "_by_doors": ["00038078", "000391B6"]}
    assert told.on_the_way(s, beyond) is None  # nothing is known of what she carries
    s.cur["possessions"]["items"].append({"id": FIRST[0], "count": 1})
    says = "by a door that opens only while you wear the Bands of the Chosen. You do not have it"
    assert told.on_the_way(s, beyond) == says
    assert told.on_the_way(s, {"type": "DOOR", "ref": "000391B6"}) == says
    assert told.on_the_way(s, {"type": "DOOR", "ref": "00038078"}) is None
    assert levers.doors_off(s) == {"000391B6"}
    s.cur["possessions"]["items"].append({"id": bands[0], "count": 1, "equipped": False})
    assert told.on_the_way(s, beyond) is None and not levers.doors_off(s)  # she puts them on at the door


def test_at_the_door_she_puts_on_what_it_asks_for(monkeypatch):
    """rt_life_43 carried the bands for 110 seconds, and no step of a plan could put them on."""
    bands, key, wore = ("0003C803", "Bands of the Chosen", True), (*FIRST[:2], False), []
    monkeypatch.setattr(loot._Search, "wear", lambda self, gear, **k: wore.append(gear) or gear)
    s = session()
    s.door_seals = {"000391B6": ((key, bands),)}
    s.cur.update(mode=1, target={"ref": "000391B6", "form_type": 24})
    items = s.cur["possessions"]["items"]
    items.append({"id": bands[0], "count": 1, "equipped": False})
    assert told.put_on_for_it(s) == [] and not wore  # it takes the key as well
    items.append({"id": key[0], "count": 1})
    assert told.put_on_for_it(s) == [bands[1]] and wore == [[bands[1]]]
    s.cur["target"] = {"ref": "00038078", "form_type": 24}
    assert told.put_on_for_it(s) == []
    s.cur["target"] = {"ref": "000391B6", "form_type": 24}
    items[-2]["equipped"] = True
    assert told.put_on_for_it(s) == [] and len(wore) == 1


def test_no_other_way_in_is_known_either():
    sealed = {"name": "The Forbidden Grotto", "shut_off": "by a door", "can_approach": False}
    above = {"name": "The Forbidden Grotto", "no_way": "it is on another level", "can_approach": True}
    assert onward.shut_in([above, sealed], "Forbidden Grotto") == "by a door"
    assert onward.shut_in([{**above, "no_way": None}, sealed], "Forbidden Grotto") is None
    assert onward.shut_in([above], "Forbidden Grotto") is None and onward.shut_in([], "x") is None


ARENA = """Begin OnActivate
    if IsActionRef player == 1
        if Arena.FightOver == 0
            MessageBox "You may not exit the Arena until you have slain your opponent!"
            Lock 100
        endif
        if Arena.FightOver == 1
            Unlock
            Activate
        endif
    endif
End"""


def test_a_door_that_locks_itself_opens_when_it_is_used_again():
    """batch1_knight_217 had won the match, and every way out passed for locked (AI-1180)."""
    assert told.latch(told.on_use(ARENA)) and not told.latch(told.on_use(ARENA.replace("Lock 100", "")))
    assert not told.latch(told.on_use(ARENA.replace("Unlock", "")))
    door = {"ref": "0x00091B75", "ft": 24, "open_state": 3, "locked": 1, "lock_level": 100,
            "link": "0x00127671", "pos": [0.0, 0.0, 0.0]}
    foe = {"ref": "0x0018AE5B", "ft": 35, "hostile": 1, "dead": 0, "pos": [300.0, 0.0, 0.0], "dist": 300.0}

    def seen(*nearby, latches=frozenset({"00091B75"})):
        s = SimpleNamespace(
            levers=levers.Levers({}, {}), door_latches=latches, world=None, nav=None, _stash={"hours": 5.0},
            cur={"mode": 1, "cell_id": "0x00000001", "cflags": 1, "pos": [0.0, 0.0, 0.0], "world_frame": 10,
                 "target": {"ref": "0x00091B75", "form_type": 24}, "hud": ["Needs a key"],
                 "crime_warning": True,
                 "nearby": [dict(row) for row in nearby]})
        levers.observe_live(s, s.cur)
        # The game marks every locked door that is not hers as a crime.
        return skills.locked_target(s.cur), levers.shut_passage(s, "00091B75"), skills.shut_to_her(
            s, s.cur, "00091B75"), "00091B75" in vision.access_warnings(s, s.cur)

    assert seen(door) == (None, False, False, False)
    assert seen(door, latches=frozenset()) == ("00091B75", True, True, True)
    assert seen(door, foe) == ("00091B75", True, True, True)  # the match is not over: no way out of this
    target = {"ref": "00091B75", "type": "DOOR", "crime_warning": True, "lock_prompt": "Needs a key"}
    shown = told.as_it_opens(target)
    assert shown["crime_warning"] is False and "lock_prompt" not in shown and "activate" in shown["opens"]


HELD = """Begin OnActivate
    If IsActionRef Player == 1
        If GetStage SE32 < 200
            MessageBox "The door is held shut by a supernatural force."
        Else
            Activate
        Endif
    Else
        Activate
    EndIf
End"""


@pytest.mark.parametrize("script, shut", [
    (HELD, {0, 20, 45, 199}),
    ("""Begin OnActivate
        if ( IsActionRef player == 1 )
            if ( GetStage SE32 == 20 )
                MessageBox "Your task is not yet complete."
                return
            endif
        endif
        Activate
    End""", {20}),
    ("""Begin OnActivate
        If GetStage SE32 >= 10 && GetStage SE32 < 195
            If IsActionRef Player == 1
                MessageBox "I need to help defend the palace."
            EndIf
        Else
            Activate
        EndIf
    End""", {20, 45}),
    ("""Begin OnActivate
        if ( ( GetStage SE32 <= 10 ) || ( GetStage SE32 >= 45 ) )
            Activate
        endif
    End""", {20}),
    ("""Begin OnActivate
        if GetStageDone SE32 45 == 0
            return
        elseif IsActionRef Martin == 1
            return
        endif
        Activate
    End""", {0, 20}),
    # The rest depends on more than the stage, or it asks and goes by the answer.
    ("""Begin OnActivate
        if ( GetStage SE32 >= 45 ) && ( SE32.Talked == 1 )
            Activate
        endif
    End""", {0, 20}),
    ("""Begin OnActivate
        if GetStageDone SE32 45 == 0
            MessageBox "You may revise your character.", "Edit race", "Finished"
        else
            Activate
        endif
    End""", set()),
    ("""Begin OnActivate
        if ( SE32.Dead == 0 )
            return
        endif
        Activate
    End""", set()),
])
def test_a_door_that_a_quest_holds_shut(script, shut):
    use = told.on_use(script)
    for stage in (0, 20, 45, 199, 200):
        done = {"se32": frozenset(n for n in (20, 45, 199, 200) if n <= stage)}
        assert told.lets_her(use, {"se32": stage}, done) is (stage not in shut), stage
    assert told.lets_her(use, {}, {})  # nothing is known of the quest


def test_no_way_leads_through_a_door_that_a_quest_holds(monkeypatch):
    """batch1_neutral_165 was sent through the door from Vitharn to Ebrocca twice."""
    s, at = session(), {0x120DA: 130}
    monkeypatch.setattr(told.quest_log, "stages_now", lambda _: at)
    monkeypatch.setattr(told.quest_log, "progress_now", lambda _: {0x120DA: (frozenset(at.values()), {})})
    s.door_holds = {"000150D0": told.Hold(told.on_use(HELD), (("se32", 0x120DA, "Ghosts of Vitharn"),))}
    furnace = {"type": "ACTI", "_by_doors": ["000150D0", "00015000"]}
    says = 'by a door that does not open as the quest "Ghosts of Vitharn" stands now'
    assert told.on_the_way(s, furnace) == says and levers.doors_off(s) == {"000150D0"}
    # From the other side it is a door like any other.
    assert told.on_the_way(s, {"type": "CELL", "_by_doors": ["00015000", "000150D0"]}) is None
    at[0x120DA] = 200
    assert told.on_the_way(s, furnace) is None and not levers.doors_off(s)
