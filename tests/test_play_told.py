"""A door that says what it needs instead of opening (AI-513)."""

from types import SimpleNamespace

import pytest

from vibqa.play import levers, loot, onward, told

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


def test_a_door_that_does_not_say_what_it_needs_is_tried_twice():
    s = session(base="00001234")
    use(s)
    assert told.note(s, "It won't budge.") is None and told.refusal(s) is None
    use(s)
    told.note(s, "It won't budge.")
    assert told.refusal(s)["outcome"] == "says_the_same"
    use(s, ref="0x00005678")  # a lever somewhere
    assert told.refusal(s) is None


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
