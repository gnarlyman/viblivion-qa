"""A door that says what it needs instead of opening (AI-513)."""

from types import SimpleNamespace

from vibqa.play import told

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
