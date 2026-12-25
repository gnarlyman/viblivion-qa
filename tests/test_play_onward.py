"""Going through the doors to where she asked to be, without a question at each one (AI-380)."""

from types import SimpleNamespace

import pytest

from vibqa.play import curiosity, dialogue_gates, onward, quest_log, talk, v3

HALL, STREET, SHOP = "0x00000001", "0x00000002", "0x00000003"
GATE, DOOR, SMITH = "00000A01", "00000A02", "00000B01"


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(onward, "ON", True)


def world(cell=HALL, target=None, **more):
    return {"mode": 1, "cell_id": cell, "pos": [0, 0, 0], "hp": 100.0, "active_quest": "1",
            "active_quest_stage": 10, "hud": [], "nearby": [], "possessions": {"max_hp": 100.0},
            "target": {"ref": f"0x{target}", "form_type": 24} if target else None, **more}


def seen(outcome="arrived", **more):
    return {"mode": "game", "target": {"name": "Oak Door"}, "last": {"result": {"outcome": outcome}}, **more}


def smith(*, via=None):
    hit = {"ref": SMITH, "name": "Rasheda", "type": "NPC_", "cell": "00000003", "can_approach": True}
    return {**hit, "getting_there": {"type": "DOOR", "ref": via, "name": "Oak Door"}} if via else hit


def player(survey=(), obs=None, **more):
    return SimpleNamespace(new_game=True, driver=SimpleNamespace(name="codex-cli"), survey=list(survey),
                           survey_query="Rasheda", cur=obs or world(), names_index=None, _onward=None,
                           _onward_told={}, **more)


def test_one_request_goes_through_two_doors_to_the_person():
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "n")[0]["action"] == {"type": "activate"}
    s.cur = world(STREET)
    assert onward.decide(s, seen(None), "n")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    s.survey = [{"ref": "00000C01", "name": "Rasheda's sign", "can_approach": True}, smith(via=DOOR)]
    assert onward.decide(s, seen("searched"), "n")[0]["action"] == {"type": "travel", "option": 1}
    s.cur = world(STREET, DOOR)
    reply, record = onward.decide(s, seen("at_door"), "n")
    assert reply["action"] == {"type": "activate"} and record["source"] == "onward"
    s.cur, s.survey = world(SHOP), [smith()]
    assert onward.decide(s, seen(None), "n")[0]["action"]["type"] == "survey"
    assert onward.decide(s, seen("searched"), "n")[0]["action"] == {"type": "travel", "option": 0}
    assert onward.decide(s, seen(), "n") is None
    assert len(s._onward_told["went_on"]) == 6


@pytest.mark.parametrize("obs, view", [
    (world(HALL, GATE), seen("hostile_near")),
    (world(HALL, DOOR), seen()),  # the crosshair is on something else
    (world(HALL, GATE, crime_warning=True), seen()),
    (world(HALL, GATE, hud=["Locked"]), seen()),
    (world(HALL, GATE, hp=80.0), seen()),
    (world(HALL, GATE, mp=20.0, possessions={"max_hp": 100.0, "max_mp": 90.0}), seen()),
    (world(HALL, GATE, active_quest_stage=20), seen()),
    (world(HALL, GATE), seen(stalled="You are going in circles")),
    (world(HALL, GATE), seen(pursuit="A nearby hostile may follow")),
    (world(HALL, GATE, nearby=[{"ref": "0x5", "ft": 35, "hostile": 1, "pos": [300, 0, 0]}]), seen()),
])
def test_anything_unexpected_is_hers_to_decide(obs, view, monkeypatch):
    monkeypatch.setattr(onward.skills.P, "LOCK_PROMPTS", {"locked"}, raising=False)
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, world())
    s.cur = obs
    assert onward.decide(s, view, "") is None
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "") is None  # and it is not taken up again


@pytest.mark.parametrize("kind, state, does", [
    (24, "shut", "through Oak Door"), (24, "open", None), (24, None, None), (18, None, "using Oak Door")])
def test_what_she_walked_up_to_is_used(kind, state, does, monkeypatch):
    """life_01_015 was asked at each gate of Fort Strand, and shara_after_015 before each painting."""
    monkeypatch.setattr(onward.skills, "is_load_door", lambda session, ref: False)
    monkeypatch.setattr(onward.skills, "gate_state", lambda session, ref: state)
    s = player(obs=world(nearby=[{"ref": f"0x{GATE}", "ft": kind, "pos": [300, 0, 0]}]))
    onward.asked(s, {"type": "go_to", "ref": GATE}, s.cur)
    s.cur = world(target=GATE)
    s.cur["target"]["form_type"] = kind
    out = onward.decide(s, seen(), "")
    assert (out[0]["action"], out[1]["why"]) == ({"type": "activate"}, does) if does else out is None
    assert onward.decide(s, seen("completed"), "") is None  # what comes after it is hers


def test_the_trapdoor_to_the_right_floor_is_taken():
    """shara_after_016 in the Tower of the Fighters Guild: a sack one floor down took five decisions."""
    sack, trap = "00000D01", "00000D02"
    s = player(obs=world(nearby=[{"ref": f"0x{sack}", "ft": 23, "pos": [90, 0, -300]}]))
    other = seen("wrong_floor")
    other["last"]["result"]["via_ref"] = trap
    want = {"type": "go_to", "ref": sack}
    assert onward.asked(s, want, s.cur) == want
    assert onward.decide(s, other, "")[0]["action"] == {"type": "go_to", "ref": trap}
    s.cur = world(target=trap)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = world(pos=[0, 0, -300])
    assert onward.decide(s, seen(None), "")[0]["action"] == want
    assert onward.decide(s, other, "") is None  # the same door once more would lead in a ring

    s = player([smith()])  # a name is looked up again from there
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    onward.decide(s, other, "")
    s.cur = world(target=trap)
    onward.decide(s, seen(), "")
    assert onward.decide(s, seen(None), "") is None  # still on this floor: it did not open
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    onward.decide(s, other, "")
    onward.decide(s, seen(), "")
    s.cur = world(pos=[0, 0, -300])
    assert onward.decide(s, seen(None), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}


@pytest.mark.parametrize("person, asks", [({}, True), ({"dead": 1}, False), ({"hostile": 1}, False)])
def test_a_person_she_walked_up_to_is_asked(person, asks):
    """24 of 29 times she spoke to them next."""
    row = {"ref": f"0x{SMITH}", "ft": 35, "pos": [90, 0, 0], **person}
    s = player(obs=world(nearby=[row]), name_of=lambda ref, base: "Rasheda")
    onward.asked(s, {"type": "go_to", "ref": SMITH}, s.cur)
    s.cur = {**world(target=SMITH), "nearby": [{**row, "hostile": 0}]}
    out = onward.decide(s, seen(), "")
    assert (out[0]["action"] == {"type": "ask", "ref": SMITH}) if asks else out is None


def test_a_name_is_looked_up_and_walked_to():
    s = player([smith(via=GATE)])
    first = onward.asked(s, {"type": "travel", "query": "rasheda"}, s.cur)
    assert first == {"type": "survey", "query": "rasheda"}
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}


@pytest.mark.parametrize("hits", [
    [],
    [smith(), {**smith(), "ref": "00000B02"}],  # two of that name
    [{**smith(), "can_approach": False}],
    [{**smith(), "name": "Seed-Neeus"}],  # asked for a kind of person, not a name
])
def test_she_chooses_when_the_name_does_not_settle_it(hits):
    s = player(hits)
    onward.asked(s, {"type": "travel", "query": "Rasheda"}, s.cur)
    assert onward.decide(s, seen("searched"), "") is None


def test_the_person_comes_before_what_bears_the_name():
    """amulet_try_002 asked for Jauffre and was led to Jauffre's Chest, behind the same door."""
    way = {"type": "DOOR", "ref": DOOR, "name": "Oak Door"}
    chest = {"name": "Rasheda's Chest", "type": "CONT", "cell": "3", "can_approach": True,
             "getting_there": way}
    assert onward._found([chest, {**chest, "name": "Rasheda", "type": "SPAWN"}], {"query": "rasheda"}) == 1
    assert onward._found([chest], {"query": "rasheda"}) == 0
    # In the room itself the person has a ref, which was not known from outside.
    to = {"query": "rasheda", "name": "Rasheda", "cell": "00000003", "ref": None, "type": "SPAWN"}
    there = {"name": "Rasheda", "type": "NPC_", "ref": SMITH, "can_approach": True}
    assert onward._found([there], to, SHOP) == 0 and onward._found([there], to, HALL) is None


def test_the_one_that_is_here_is_meant_and_a_longer_name_will_do():
    # onward_try_007: "Altar of the Nine" in the chapel of Chorrol, and "Great Chapel of Stendarr" outside it.
    out = {"type": "DOOR", "ref": DOOR, "name": "Door to Chorrol"}
    here = {"name": "Altar of the Nine", "type": "ACTI", "ref": "00010491", "can_approach": True}
    far = {**here, "ref": None, "cell": "4", "getting_there": out}
    asked = {"query": "Altar of the Nine"}
    assert onward._found([far, here, {**far, "cell": "5"}], asked) == 1
    assert onward._found([here, {**here, "ref": "00010492"}, far], asked) is None  # two of them here
    other = {**far, "cell": "5", "getting_there": {**out, "ref": "00000D02"}}
    assert onward._found([far, other], asked) is None
    doors = [{"name": "Door to Chapel of Stendarr", "type": "DOOR", "ref": ref, "can_approach": True}
             for ref in ("00000D03", "00000D04")]
    room = {"name": "Chapel of Stendarr", "type": "CELL", "cell": "6", "can_approach": True,
            "getting_there": doors[0]}
    assert onward._found([*doors, room], {"query": "Great Chapel of Stendarr"}) == 2
    assert onward._found([*doors, room], {"query": "Door to Chapel of Stendarr"}) is None  # which of the two?
    assert onward._found([{**here, "name": "Chapel"}], {"query": "Great Chapel of Stendarr"}) is None


def test_she_follows_a_leader_through_the_door():
    # shara_after_006: "Follow me", and Jauffre was out of the chapel. It took 24 decisions to find him.
    here = world(nearby=[dict(ref=f"0x{SMITH}", ft=35, pos=[50, 0, 0], dead=0)])
    s = player([smith(via=GATE)], here, name_of=lambda ref, base: "Rasheda")
    follow = {"type": "follow", "ref": SMITH}
    assert onward.asked(s, follow, s.cur) == follow
    assert onward.decide(s, seen("lost"), "") is None  # nobody knows where to
    onward.asked(s, follow, s.cur)
    s._left = {SMITH: "behind the gate"}
    assert onward.decide(s, seen("followed"), "") is None  # still in sight
    onward.asked(s, follow, s.cur)
    assert onward.decide(s, seen("lost"), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}


def test_a_notice_on_the_way_does_not_end_the_way():
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    menu = {"kind": "generic", "text": ["A note", "Quest added"], "options": [
        {"i": 0, "label": "Continue"}, {"i": 1, "label": "Make this my active quest"}]}
    view = {"mode": "menu", "menu": menu, "last": {"result": {"outcome": "menu_opened"}}}
    assert onward.decide(s, view, "")[0]["action"] == {"type": "menu_select", "option": 0}
    assert onward.decide(s, seen("clicked"), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    # AI-501: what she has just read is about the very place she is going to.
    menu["text"] = ["I have found Rasheda's smithy. It is closed.", "Quest updated"]
    s._onward["next"] = "walk"
    assert onward.decide(s, view, "")[0]["action"] == {"type": "menu_select", "option": 0}
    assert onward.decide(s, seen("clicked"), "") is None
    menu["options"][1]["label"] = "Leave"
    assert onward.decide(s, view, "") is None


@pytest.mark.parametrize("carried", [1, 0])
def test_a_locked_door_on_the_way_is_opened_with_its_key(monkeypatch, carried):
    """life_01_001 had Baurus' Key and took four decisions for the gate it was given for."""
    monkeypatch.setattr(onward.skills.P, "LOCK_PROMPTS", {"needs a key"}, raising=False)
    s = player([smith()])
    s.names_index, s.name_of = SimpleNamespace(lock_keys={GATE: "0000AAAA"}), lambda ref, fid: "Baurus' Key"
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    held = {"max_hp": 100.0, "items": [{"id": "0000AAAA", "count": carried}], "items_complete": True}
    s.cur = world(HALL, GATE, hud=["Needs a key"], possessions=held)
    view = seen(last={"result": {"outcome": "locked_door", "blocked_by": GATE}})
    if not carried:
        assert onward.decide(s, view, "") is None
        return
    assert onward.decide(s, view, "")[0]["action"] == {"type": "activate"}
    s.cur = world(HALL, GATE, possessions=held)
    assert onward.decide(s, seen("clicked"), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur = world(HALL, GATE, hud=["Needs a key"], possessions=held)
    assert onward.decide(s, view, "") is None  # the key did not fit: once is enough


@pytest.mark.parametrize("carried", [1, 0])
def test_a_key_in_hand_answers_the_crime_mark_of_a_locked_door(monkeypatch, carried):
    """shara_after_014 had the Countess' key to the private quarters. The lock is on the door's far side."""
    monkeypatch.setattr(onward.skills.P, "LOCK_PROMPTS", {"easy"}, raising=False)
    s = player([smith(via=GATE)], progress=SimpleNamespace(access_warnings={GATE: "DOOR", DOOR: "DOOR"}))
    s.names_index = SimpleNamespace(lock_keys={}, reciprocal_lock_keys={GATE: "0000AAAA"})
    s.name_of = lambda ref, fid: "Chorrol Castle Private Area"
    held = {"max_hp": 100.0, "items": [{"id": "0000AAAA", "count": carried}], "items_complete": True}
    at_door = world(HALL, GATE, hud=["Easy"], possessions=held, crime_warning=True)
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = at_door
    if not carried:
        assert onward.decide(s, seen(), "") is None
        assert set(onward.vision.access_warnings(s, s.cur)) == {GATE, DOOR}
        return
    assert set(onward.vision.access_warnings(s, s.cur)) == {DOOR}  # a door whose key she lacks stays marked
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    menu = {"kind": "message", "text": ["Door opened with Chorrol Castle Private Area."],
            "options": [{"i": 0, "label": "Ok"}]}
    assert onward.decide(s, {"mode": "menu", "menu": menu}, "")[0]["action"]["type"] == "menu_select"
    s.cur = world(SHOP, possessions=held)
    assert onward.decide(s, seen("clicked"), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    onward.asked(s, {"type": "travel", "option": 0}, world())
    s._onward["tried"], s.cur = GATE, at_door
    assert onward.decide(s, seen(), "") is None  # it did not open


def test_a_place_is_reached_once_she_is_in_it():
    door = {"ref": GATE, "type": "DOOR", "name": "Door to Guild 2nd Floor", "can_approach": True}
    room = {"name": "Guild 2nd Floor", "cell": "00000003", "type": "CELL", "can_approach": True,
            "getting_there": door}
    s = player([door, room])
    onward.asked(s, {"type": "travel", "query": "guild 2nd floor"}, s.cur)
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 1}
    s.cur = world(HALL, GATE)
    onward.decide(s, seen(), "")
    s.cur = world(SHOP)
    assert onward.decide(s, seen(None), "") is None


def test_fast_travel_leaves_the_building_first():
    ways = {HALL: GATE, STREET: DOOR}  # a cellar, the hall above it, and then the street
    s = player(obs=world(HALL, cflags=1), world=SimpleNamespace(way_out=lambda cell, pos, shut: ways[cell]))
    trip_ = {"type": "fast_travel", "query": "Chorrol"}
    assert onward.asked(s, trip_, s.cur) == {"type": "survey", "query": "exits"}
    for cell, door, after in ((HALL, GATE, STREET), (STREET, DOOR, SHOP)):
        s.survey = [{"ref": "00000C09", "type": "DOOR", "name": "Door", "can_approach": True},
                    {"ref": door, "type": "DOOR", "name": "Door", "can_approach": True}]
        assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 1}
        s.cur = world(cell, door, cflags=1)
        assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
        s.cur = world(after, cflags=int(after != SHOP))
        then = onward.decide(s, seen(None), "")[0]["action"]
        assert then == (trip_ if after == SHOP else {"type": "survey", "query": "exits"})
    assert onward.decide(s, seen("travelled"), "") is None
    s.cur = world(HALL, cflags=0)
    assert onward.asked(s, trip_, s.cur) == trip_  # outdoors already


def test_a_balcony_door_is_left_for_the_other_one():
    """life_01_016 stood below the upper door of the smith in Skingrad, and the next look named the lower."""
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    assert onward.decide(s, seen("wrong_floor"), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    s.survey = [smith(via=DOOR)]
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    onward.decide(s, seen("wrong_floor"), "")
    assert onward.decide(s, seen("searched"), "") is None  # the same door again


def test_herbs_beyond_the_town_wall_are_gone_to():
    """onward_try_012 asked for herbs in Chorrol and in a cave, where none were left."""
    ways = {HALL: GATE, STREET: DOOR}  # a house in the town, the town, and the open land
    s = player(obs=world(HALL, cflags=1), world=SimpleNamespace(
        way_out=lambda cell, pos, shut: ways[cell],
        open_land=lambda cell, pos, shut: (ways[cell], SHOP, [0, 0, 0]) if cell in ways else None))
    herbs = {"type": "gather", "query": "Aloe Vera"}
    assert onward.asked(s, herbs, s.cur) == herbs
    exits, outside = {"type": "survey", "query": "exits"}, seen(onward.gather.OUTSIDE)
    assert onward.decide(s, outside, "")[0]["action"] == exits
    for cell, door, after in ((HALL, GATE, STREET), (STREET, DOOR, SHOP)):
        s.survey = [{"ref": door, "type": "DOOR", "name": "Door", "can_approach": True}]
        assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
        s.cur = world(cell, door, cflags=int(cell == HALL))
        assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
        s.cur = world(after)
        then = onward.decide(s, seen(None), "")[0]["action"]
        assert then == (herbs if after == SHOP else exits)
    assert onward.decide(s, seen("done"), "") is None
    onward.asked(s, herbs, s.cur)
    assert onward.decide(s, seen("none_left"), "") is None


def test_the_map_to_her_town_is_part_of_the_way():
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(STREET)
    assert onward.decide(s, seen("travelled"), "")[0]["action"]["type"] == "survey"
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}


def test_a_place_she_is_at_is_more_than_its_map_marker():
    # shara_after_006 stood at the gate of Cloud Ruler Temple, asked for it, and went down to its marker.
    temple = {"name": "Cloud Ruler Temple", "type": "PLACE", "cell": "4", "can_approach": True}
    wings = [{**temple, "name": f"Door to Cloud Ruler Temple {n} Wing", "type": "DOOR", "ref": ref}
             for n, ref in (("East", "00000D03"), ("West", "00000D04"))]
    asked = {"query": "Cloud Ruler Temple"}
    assert onward._found([*wings, {**temple, "dist": 100184}], asked) == 2
    assert onward._found([*wings, {**temple, "dist": 1603}], asked) is None
    s = player([{**temple, "dist": 100184}])
    onward.asked(s, {"type": "travel", "query": "Cloud Ruler Temple"}, s.cur)
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur, there = world(SHOP), {"mode": "game", "last": {"result": {"outcome": "travelled",
                                                                   "place": "Cloud Ruler Temple"}}}
    assert onward.decide(s, there, "") is None  # the map took her there, and that was all


def test_a_door_that_leads_back_ends_it():
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(HALL, GATE)
    onward.decide(s, seen(), "")
    s.cur = world(HALL)
    assert onward.decide(s, seen(None), "") is None


def test_the_street_side_of_her_own_door_means_outside():
    # Two of the girls left Arvena Thelas' house like this, and were taken in again.
    hit = {"name": "Oak Door", "type": "DOOR", "cell": STREET, "can_approach": True}
    s = player([{**hit, "getting_there": {"type": "DOOR", "ref": GATE, "name": "Oak Door"}}],
               world=SimpleNamespace(door_destination=lambda ref: HALL))
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = world(STREET)
    assert onward.decide(s, seen(None), "")[0]["action"]["type"] == "survey"
    s.survey = [{**hit, "ref": "000000F1", "cell": None}]
    assert onward.decide(s, seen("searched"), "") is None


def test_the_door_itself_was_the_goal():
    row = {"ref": f"0x{GATE}", "ft": 24, "pos": [100, 0, 0], "dist": 100}
    s = player(obs=world(nearby=[row]))
    onward.asked(s, {"type": "go_to", "ref": GATE}, s.cur)
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = world(STREET)
    assert onward.decide(s, seen(None), "") is None


def test_a_notice_is_acknowledged_and_she_gets_its_text():
    s = player()
    box = {"kind": "message", "text": ["Door opened with Iron Key."], "options": [{"i": 0, "label": "Ok"}]}
    assert onward.decide(s, {"mode": "menu", "menu": box}, "")[0]["action"] == {
        "type": "menu_select", "option": 0}
    assert s._onward_told == {"just_read": ["Door opened with Iron Key."]}
    question = {**box, "options": [{"i": 0, "label": "Yes"}, {"i": 1, "label": "No"}]}
    assert onward.decide(s, {"mode": "menu", "menu": question}, "") is None
    talk = {**question, "kind": "dialogue"}
    assert onward.decide(s, {"mode": "menu", "menu": talk}, "") is None


BASE = {"Strength": 50, "Intelligence": 45, "Willpower": 60, "Agility": 35, "Speed": 30, "Endurance": 70,
        "Personality": 25, "Luck": 50}


def level_screen(chosen=(), out=(), **bonus):
    """The screen as life_01_012 saw it: the chosen ones already show their new value."""
    rows = [{"label": f"+{b}" if b > 1 else str(v), "attribute": n, "bonus": b, "selected": n in chosen}
            for n, v in BASE.items() if n not in out for b in [bonus.get(n, 1 if n == "Luck" else 2)]]
    rows += [{"label": "Exit"}] * (len(chosen) == 3)
    return {"mode": "menu", "menu": {"kind": "level_up", "text": ["Choose 3 Attributes to Increase"],
                                     "options": [{"i": i, **r} for i, r in enumerate(rows)]}}


def level_player(**more):
    saved = {"attributes": BASE, "attribute_skill_counts": [{}], "skill_advance_count": 0, **more}
    return player(saved_stats=saved)


def test_the_level_up_screen_follows_her_plan():
    s, chosen = level_player(), []
    for want in ("Endurance", "Willpower", "Intelligence"):
        view = level_screen(chosen, Intelligence=5, Willpower=5, Endurance=5)
        option = onward.decide(s, view, "")[0]["action"]["option"]
        assert view["menu"]["options"][option]["attribute"] == want
        chosen.append(want)
    view = level_screen(chosen, Intelligence=5, Willpower=5, Endurance=5)
    assert view["menu"]["options"][onward.decide(s, view, "")[0]["action"]["option"]]["label"] == "Exit"
    assert s._onward_told["went_on"] == [
        "Endurance +5 for this level", "Willpower +5 for this level", "Intelligence +5 for this level",
        "the level is taken: Endurance, Willpower, Intelligence"]


@pytest.mark.parametrize("view, saved", [
    (level_screen(["Luck"]), {}),  # someone chose otherwise
    (level_screen(), {"attributes": {}}),  # nothing says what the bonus adds to
    ({**level_screen(), "stalled": "Nothing changes"}, {}),
])
def test_a_level_up_that_is_not_plain_is_hers(view, saved):
    assert onward.decide(level_player(**saved), view, "") is None


def test_a_person_who_plays_takes_every_step_alone():
    s = player([smith(via=GATE)], obs=world(HALL, GATE))
    s.driver.name = "external"
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    assert onward.decide(s, seen(), "") is None


def wheel(rows, best=None, **more):
    names = ("Admire", "Boast", "Joke", "Coerce")
    options = [{"i": i, "label": n, "reaction": r, "size_pct": p} for i, (n, (r, p)) in
               enumerate(zip(names, rows, strict=False))]
    menu = {"kind": "persuasion", "text": ["Orgnolf"], "options": [*options, {"i": 8, "label": "Bribe"}],
            "wheel": {"disposition": 33, **({"best_next_by_rotation": best} if best else {})}}
    return {"mode": "menu", "menu": menu, **more}


def offer(needs=60, free=True, clicked="Persuasion", net=None):
    topic = {"topic": "Gather Clues", "needs_disposition": needs}
    gate = {"opens_at_higher_disposition": {"topics": [topic]}}
    return {"mode": "menu", "menu": {
        "kind": "persuasion", "text": ["Orgnolf"], "options": [
            {"i": 0, "label": "Bribe"}, *([{"i": 1, "label": "Start"}] if free else []),
            {"i": 2, "label": "Done"}],
        "persuasion": {"disposition": 45, "free_round": free, **(gate if needs else {})}},
        "last": {"clicked_label": clicked, "result": {"persuasion_round": {"net": net}} if net else {}}}


def test_a_round_of_persuasion_is_played_out():
    s = player()
    four = [("dislikes", 25), ("hates", 100), ("loves", 50), ("likes", 75)]
    reply, record = onward.decide(s, wheel(four, ["Admire", "Joke"]), "n")
    assert reply["action"] == {"type": "menu_select", "option": 0} and record["source"] == "onward"
    assert onward.decide(s, wheel(four, ["Coerce"]), "n")[0]["action"]["option"] == 3
    assert onward.decide(s, wheel([("hates", 25)]), "n")[0]["action"]["option"] == 0  # the last one
    assert onward.decide(s, wheel([]), "n") is None  # the reactions were not read
    assert "loves" not in s._onward_told["went_on"][0] and len(s._onward_told["went_on"]) == 3
    # life_01_034 was told in the middle of a round that she was going in circles, and paid 30 gold.
    assert onward.decide(s, wheel(four, ["Admire"], stalled="No change."), "n")[0]["action"]["option"] == 0
    assert onward.decide(s, {**offer(), "stalled": "No change."}, "n") is None


@pytest.mark.parametrize("view, goes_on", [
    (offer(), True), (offer(clicked="Boast", net=12), True),
    (offer(clicked="Boast", net=-1), False),  # it does not help any more
    (offer(clicked="Boast"), False), (offer(clicked="Bribe"), False),
    (offer(needs=None), False),  # nothing known is out of reach: what for is hers to say
    (offer(free=False), False),
])
def test_another_round_is_played_while_it_helps_and_a_topic_is_out_of_reach(view, goes_on):
    out = onward.decide(player(), view, "n")
    assert (out is not None) == goes_on
    if goes_on:
        assert out[0]["action"]["option"] == 1 and "60 for Gather Clues" in out[1]["why"]


def test_whoever_leaves_before_she_can_ask_is_followed():
    # Orok gro-Ghoth went through the castle door as shara_after_015 spoke to him.
    here = {"ref": f"0x{SMITH}", "base": "0x00000005", "ft": 35, "pos": [50, 0, 0]}
    s = player(obs=world(nearby=[here]), name_of=lambda ref, base: "Rasheda")
    ask = {"type": "ask", "ref": SMITH}
    assert onward.asked(s, ask, s.cur) == ask
    s.cur, s._left = world(), {SMITH: object()}
    assert onward.decide(s, seen("left"), "")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    s.survey = [smith(via=GATE)]
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen("at_door"), "")[0]["action"] == {"type": "activate"}
    s.cur, s.survey = world(STREET), [smith()]
    assert onward.decide(s, seen(None), "")[0]["action"]["type"] == "survey"
    assert onward.decide(s, seen("searched"), "")[0]["action"]["type"] == "travel"
    s.cur = world(STREET, SMITH)
    assert onward.decide(s, seen("arrived"), "")[0]["action"] == ask
    assert onward.decide(s, seen("done"), "") is None
    onward.asked(s, ask, world(nearby=[here]))
    assert onward.decide(s, seen("greeting_only"), "") is None


def test_a_long_story_is_heard_to_its_end():
    s, story = player(), {"mode": "menu", "menu": {"kind": "dialogue", "text": ["Orok"], "options": []}}
    for _ in range(onward.LISTENS):
        assert onward.decide(s, story, "n")[0]["action"] == {"type": "listen"}
    assert onward.decide(s, story, "n") is None
    s._onward_told = {}
    rows = [{"i": 0, "label": "Rumors"}, {"i": 1, "label": "Goodbye"}]
    asks = {**story, "menu": {**story["menu"], "options": rows}}
    assert onward.decide(s, asks, "n") is None


def test_the_only_answer_there_is_gets_given():
    # onward_try_010: "I saw you outside Arvena's house.", five times, twice after a Tab that did nothing.
    rows = [{"i": 0, "label": "I saw you outside Arvena's house."}]
    s = player()
    talk = {"mode": "menu", "menu": {"kind": "dialogue", "text": ["Quill-Weave"], "options": rows}}
    assert onward.decide(s, talk, "n")[0]["action"] == {"type": "menu_select", "option": 0}
    assert s._onward_told["went_on"] == [f"the only answer: {rows[0]['label']}"]
    assert onward.decide(s, {**talk, "stalled": "nothing moved"}, "n") is None
    for _ in range(onward.LISTENS):
        onward.decide(s, talk, "n")
    assert onward.decide(s, talk, "n") is None  # it leads nowhere
    s._onward_told = {}
    rows.append({"i": 1, "label": "She had nothing to do with it."})
    assert onward.decide(s, talk, "n") is None  # a choice is hers


def test_with_nothing_left_to_ask_she_says_goodbye():
    # onward_try_011: Arvena had her answer, Norbert had paid, and each time one more question to the model.
    memory = SimpleNamespace(_answers={("7", "Rumors")}, _speaker="7")
    s = player(progress=SimpleNamespace(curiosity=memory))

    def after(*labels, clicked="Quill-Weave was behind it.", **more):
        rows = [{"i": i, "label": label} for i, label in enumerate((*labels, "Persuasion", "Goodbye"))]
        s._onward_told = {}
        return onward.decide(s, {"mode": "menu", "last": {"clicked_label": clicked}, "menu": {
            "kind": "dialogue", "text": ["Arvena Thelas"], "options": rows, **more}}, "n")

    assert after("Anvil", "Rumors")[0]["action"] == {"type": "menu_select", "option": 3}
    assert after("Rumors", "Stolen Painting") is None  # somebody else told her of it
    assert after("Rumors", "Barter") is None
    assert after("Rumors", clicked=None) is None  # she has only just begun
    assert after("Rumors", clicked="Done") is None  # she persuaded them for something
    assert after("Rumors", persuasion={"opens_at_higher_disposition": {"topics": [1]}}) is None


def test_what_someone_held_back_is_asked_once_they_like_her_enough(monkeypatch):
    # shara_after_047 won Arnora's trust for "Jorundr", said goodbye with that unasked, and had to come back.
    held = curiosity._Answer("None of your business.", False, 0)
    memory = SimpleNamespace(_answers={("7", "Rumors"): curiosity._Answer("Mice.", False, 0),
                                       ("7", "Jorundr"): held}, _speaker="7")
    s = player(progress=SimpleNamespace(curiosity=memory), dispositions_seen={"arnora auria": 64},
               dialogue_gates=dialogue_gates.Gates({"arnora auria": {"Jorundr": 60, "The Gold": 80}}))
    rows = [{"i": i, "label": t} for i, t in enumerate(("Jorundr", "Rumors", "Persuasion", "Goodbye"))]
    seen = {"mode": "menu", "last": {"clicked_label": "Done"}, "menu": {
        "kind": "dialogue", "text": ["Arnora Auria"], "options": rows}}
    s._onward_told = {}
    out = onward.decide(s, seen, "n")[0]
    assert out["action"] == {"type": "menu_select", "option": 0} and "hear about Jorundr" in out["why"]
    assert [r["label"] for r in talk.topics(s, seen["menu"], "7", set())] == ["Jorundr"]
    held.count, seen["last"]["clicked_label"] = 1, "Jorundr"  # she has asked again
    s._onward_told = {}
    assert onward.decide(s, seen, "n")[0]["action"]["option"] == 3
    held.count, s.dispositions_seen["arnora auria"], s._onward_told = 0, 59, {}
    assert onward.decide(s, seen, "n")[0]["action"]["option"] == 3


def test_a_free_round_that_did_it_is_the_last():
    s = player()
    rows = [{"i": 0, "label": "Bribe"}, {"i": 1, "label": "Start"}, {"i": 2, "label": "Done"}]
    seen = {"mode": "menu", "last": {"clicked_label": "Coerce", "result": {"persuasion_round": {"net": 8}}},
            "menu": {"kind": "persuasion", "options": rows,
                     "persuasion": {"disposition": 64, "free_round": True}}}
    s._onward_told = {}
    assert onward.decide(s, seen, "n") is None  # she persuades for a reason of her own
    s._onward_told = {"went_on": ["a free round: 56 now, 60 for Jorundr"]}
    assert onward.decide(s, seen, "n")[0]["action"] == {"type": "menu_select", "option": 2}


def test_locked_controls_are_waited_for():
    # shara_after_018 was asked three times in 80 decisions, and each time waited half a second.
    s, busy = player(), {"mode": "game", "busy": "Controls are still locked"}
    for _ in range(onward.LISTENS):
        assert onward.decide(s, busy, "n")[0]["action"] == {"type": "wait", "ms": 500}
    assert onward.decide(s, busy, "n") is None  # a scene that goes on
    assert onward.decide(player(), {"mode": "game"}, "n") is None


def test_a_scene_that_holds_her_is_waited_out():
    # life_01 was asked nine times how to get out of Haskill's chair, in both sessions (AI-512).
    s = player()
    s.cur = {**s.cur, "mode": 1, "controls_off": 1}
    seen = {"mode": "game", "busy": "A scene"}
    for _ in range(onward.SCENE_WAITS):
        assert onward.decide(s, seen, "n")[0]["action"] == {"type": "wait", "ms": 3000}
    assert onward.decide(s, {"mode": "game"}, "n") is None  # longer than any scene: she is asked
    s._onward_told = {}
    assert onward.decide(s, {"mode": "menu", "menu": {"kind": "map"}}, "n") is None
    s.cur.pop("controls_off")
    assert onward.decide(s, {"mode": "game"}, "n") is None


@pytest.mark.parametrize("state, text, taken", [
    ("waiting", "How long would you like to rest?", True),
    ("building", "How long would you like to rest?", False),
    ("waiting", "How long would you like to wait?", False)])
def test_with_a_level_earned_she_sleeps_at_the_bed(monkeypatch, state, text, taken):
    """onward_try_021 pressed Cancel five times at the bed of her guild hall (AI-397)."""
    menu = {"kind": "sleep_wait", "text": [text],
            "options": [{"i": 0, "label": "Rest"}, {"i": 1, "label": "Cancel"}]}
    monkeypatch.setattr(onward.leveling, "current", lambda s: {})
    monkeypatch.setattr(onward.leveling, "plan", lambda saved: {"state": state})
    went = onward.decide(player(), {"mode": "menu", "menu": menu}, "n")
    assert (went[0]["action"] if went else None) == ({"type": "menu_select", "option": 0} if taken else None)


def test_with_no_weapon_she_takes_the_one_that_lies_free(monkeypatch):
    offer = {"id": "arm_yourself", "why": "a dagger lies free", "action": {"type": "loot", "ref": "00000C11"}}
    monkeypatch.setattr("vibqa.play.preparation.arm_offers", lambda s, obs: [offer])
    assert onward.decide(player(), {"mode": "game"}, "n")[0]["action"] == offer["action"]
    assert onward.decide(player(), {"mode": "game", "busy": "Controls are still locked"}, "n")[0]["action"][
        "type"] == "wait"


def test_with_the_hours_set_she_begins_to_wait():
    menu = {"kind": "sleep_wait", "options": [{"i": 0, "label": "Wait"}, {"i": 1, "label": "Cancel"}]}
    view = {"mode": "menu", "menu": menu, "last": {"result": {"outcome": "set", "hours": 3}}}
    assert onward.decide(player(), view, "n")[0]["action"] == {"type": "menu_select", "option": 0}
    assert onward.decide(player(), {**view, "last": {"result": {"outcome": "no_slider"}}}, "n") is None


def test_behind_a_locked_door_she_is_told_when_they_get_up(monkeypatch):
    """shara_after_018: Velwyn Benirus, asleep behind a locked door at four in the morning."""
    room = {"place": "The Counts Arms Private Rooms", "hours": "00:00-06:00", "now": True}
    bar = {"place": "The Count's Arms", "hours": "12:00-14:00", "conditional": False, "now": False}
    s = player([smith()], world=SimpleNamespace(schedule=lambda name, *more: {
        "name": name, "possible_places": [{**room, "hours": "00:00-08:00", "conditional": True},
                                          {**room, "conditional": False}, bar]}))
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    monkeypatch.setattr(onward.skills, "key_held", lambda *a: None)
    view = seen("locked_door")
    assert onward.decide(s, view, "n") is None
    assert "until 6," in view["their_day"]["hint"] and len(view["their_day"]["where"]) == 3
    # The same when she spoke to somebody by name: Earana, at seven in the evening (AI-514).
    s.cur = world(nearby=[{"ref": SMITH, "base": "00000B02", "pos": [0, 0, 0]}])
    s.name_of = lambda ref, base: "Rasheda"
    onward.asked(s, {"type": "ask", "ref": SMITH}, s.cur)
    view = seen("locked_door")
    assert onward.decide(s, view, "n") is None and "until 6," in view["their_day"]["hint"]


def test_looking_for_somebody_by_name_is_going_there_and_asking():
    # Of 94 lookups of a person by name, 88 were followed by "go there", and 57 of 73 arrivals by speaking.
    here = {"ref": f"0x{SMITH}", "base": "0x00000005", "ft": 35, "pos": [50, 0, 0]}
    s = player([smith()], name_of=lambda ref, base: "Rasheda")
    look = {"type": "survey", "query": "Rasheda"}

    def arrive(**more):
        s._onward_told = {}
        assert onward.asked(s, look, world()) == look
        s.cur = world()
        assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
        s.cur = world(HALL, SMITH, nearby=[{**here, **more}])
        return onward.decide(s, seen("arrived"), "")

    assert arrive()[0]["action"] == {"type": "ask", "ref": SMITH}
    assert onward.decide(s, seen("done"), "") is None
    assert arrive(sit_sleep=onward.P.SIT_SLEEP_SLEEPING) is None
    s._asked_at, s._stash = {(SMITH, "rumors"): 40.0}, {"hours": 41.0}
    assert arrive() is None  # she has just spoken to them
    s._stash["hours"] = 44.0
    assert arrive()
    onward.asked(s, {"type": "follow", "ref": SMITH}, world(nearby=[here]))
    assert arrive() is None  # they lead her somewhere


@pytest.mark.parametrize("query, hit, goes", [
    ("Rasheda", {}, True),
    ("rasheda the smith", {}, False),
    ("Rasheda", {"failed_approaches": 2}, False),
    ("Fire and Steel", {"name": "Fire and Steel", "type": "CELL"}, True),
    ("bed", {"name": "Bed", "type": "FURN"}, False),
    ("path to Wood Door to Crumbling Mine", {"name": "Wood Door to Crumbling Mine", "type": "DOOR"}, True),
])
def test_looking_round_is_not_going_there(query, hit, goes):
    s = player([{**smith(), **hit}])
    onward.asked(s, {"type": "survey", "query": query}, s.cur)
    assert bool(onward.decide(s, seen("searched"), "")) == goes


def test_the_place_is_meant_and_not_one_of_its_doors():
    # 23 times she took the second hit, 12 times the fourth: whichever was the room itself.
    guild = "Chorrol Fighters Guild Tower"
    doors = [{"ref": f"00000D0{i}", "name": f"{kind} to {guild}", "type": "DOOR", "leads_to": guild,
              "can_approach": True} for i, kind in enumerate(("Wooden Door", "Trap Door", "Ladder"))]
    room = {"name": guild, "type": "CELL", "cell": SHOP, "can_approach": True,
            "getting_there": {"type": "DOOR", "ref": GATE, "name": "Oak Door"}}
    assert onward._found([*doors, room], {"query": guild}) == 3
    assert onward._found(doors, {"query": guild}) is None


def test_a_town_is_meant_and_not_what_bears_its_name():
    """onward_try_038 asked for Kvatch, and was sent into a tent to a shield called Kvatch Shield (AI-453)."""
    way = {"type": "DOOR", "ref": DOOR, "name": "Oak Door"}
    gate = {"name": "Gate to Kvatch", "type": "DOOR", "cell": STREET, "can_approach": True}
    shield = {**gate, "name": "Kvatch Shield", "type": "ARMO", "cell": SHOP, "getting_there": way}
    sign = {**gate, "name": "Road sign: Kvatch", "type": "ACTI", "ref": "00000C02", "signpost": True}
    want = {"query": "Kvatch"}
    assert onward._found([shield, {**gate, "getting_there": way}, sign, gate], want) == 1
    assert onward._found([sign], want) is None and onward._found([shield], want) == 0
    assert onward._found([gate, gate], want, there=True) is None  # she is in it
    halls = [{**gate, "name": "Door to Fighters Guild"}] * 2  # every town has one
    assert onward._found(halls, {"query": "Fighters Guild"}) is None


@pytest.mark.parametrize("foot", [{}, {"on_foot": True}])
def test_a_way_to_be_walked_is_walked(foot):
    """The ambush of the Anvil Recommendation waits on the Gold Road, and the map went past it (AI-453)."""
    s = player([smith(via=GATE)])
    assert onward.asked(s, {"type": "travel", "query": "Rasheda", **foot}, s.cur)["type"] == "survey"
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0, **foot}
    action = {"type": "travel", "query": "Rasheda", **foot}
    assert v3.validate_reply_v3({"action": action, "why": "w"}, clean=True)["action"] == action
    action = {"type": "travel", "option": 0, "on_foot": bool(foot)}
    assert v3.validate_reply_v3({"action": action, "why": "w"}, clean=True, n_results=1)["action"] == {
        "type": "travel", "option": 0, **foot}


def test_the_model_can_send_every_field_there_is():
    """`wait_hour` took an hour, and no model was able to send one: it was missing from the schema."""
    fields = v3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]
    assert {k for kind in v3.ACTION_TYPES_CLEAN for k in v3.action_keys(kind, clean=True)} <= set(fields)


def test_a_second_place_of_that_name_without_a_way_is_not_meant():
    # shara_after_029: two houses are called Weatherleah, and one of them is for later.
    house = {"name": "Weatherleah", "type": "CELL", "cell": SHOP, "can_approach": True}
    later = {**house, "cell": "00095347", "can_approach": False, "no_route": True}
    assert onward._found([house, later], {"query": "Weatherleah"}) == 0
    assert onward._found([later], {"query": "Weatherleah"}) is None


def _olav(*labels, kind="dialogue", last=None, **more):
    rows = [{"i": i, "label": label} for i, label in enumerate(labels)]
    return {"mode": "menu", "last": last or {}, "menu": {
        "kind": kind, "text": ["Olav"], "options": rows, **more}}


def test_who_holds_something_back_is_won_over_without_a_question_to_her():
    # shara_after_048, 158 to 195: 70 is needed for Raynil Dralas, the free rounds ended at 63, 45 gold gave 4
    # more, and she had 2,783.
    memory = SimpleNamespace(_answers={("7", "Raynil Dralas"): SimpleNamespace(count=1)}, _speaker="7")
    s = player(progress=SimpleNamespace(curiosity=memory), dispositions_seen={"olav": 59},
               dialogue_gates=dialogue_gates.Gates({"olav": {"Raynil Dralas": 70}}))
    topic = {"topic": "Raynil Dralas", "needs_disposition": 70}

    def then(view):
        out = onward.decide(s, view, "n")
        return out and view["menu"]["options"][out[0]["action"]["option"]]["label"]

    def screen(score, free, clicked, net=None, purse=2783):
        bribe = dict(gold=45, disposition_bonus=4, disposition_if_paid=score + 4, gold_if_paid=purse - 45)
        gate = {"opens_at_higher_disposition": {"topics": [topic]}} if score < 70 else {}
        last = {"clicked_label": clicked, "result": {"persuasion_round": {"net": net}} if net else {}}
        return _olav("Bribe", *(["Start"] if free else []), "Done", kind="persuasion", last=last,
                     persuasion=dict(disposition=score, free_round=free, bribe=bribe, **gate))

    list_ = ("Raynil Dralas", "Persuasion", "Goodbye")
    assert then(_olav(*list_, last={"result": {"outcome": "done", "held_back": [topic]}})) == "Persuasion"
    assert then(screen(59, True, "Persuasion")) == "Start"
    assert then(screen(63, False, "Boast", 4, purse=400)) is None  # a tenth of her gold is hers to spend
    assert then(screen(63, False, "Boast", 4)) == "Bribe"
    assert then(screen(67, False, "Bribe")) == "Bribe"
    assert then(screen(71, False, "Bribe")) == "Done"
    s.dispositions_seen["olav"], memory._answers["7", "Raynil Dralas"].count = 71, 0
    assert then(_olav(*list_, last={"clicked_label": "Done"})) == "Raynil Dralas"
    memory._answers["7", "Raynil Dralas"].count = 1
    assert then(_olav(*list_, last={"clicked_label": "Raynil Dralas"})) == "Goodbye"
    # What she never asked about is not worth gold.
    memory._answers.clear()
    s._onward_told = {}
    assert then(screen(63, False, "Persuasion")) is None


def test_she_lets_some_seconds_pass_where_a_quest_may_have_somebody_come(monkeypatch):
    # AI-476: the gang walks into The Flowing Bowl ten seconds after her, and the game stood still meanwhile.
    text = "I have enough information to pay a visit to The Flowing Bowl."
    monkeypatch.setattr(quest_log, "current", lambda s: {"The Siren's Deception": text})
    monkeypatch.setattr(onward.P, "is_interior", lambda obs: obs["cell_id"] != STREET)
    guests = [{"ref": "00000B02", "name": "Isolde"}]
    monkeypatch.setattr(curiosity, "unasked", lambda s, known: guests)
    s = player(world=SimpleNamespace(place=lambda cell: {SHOP: "The Flowing Bowl", HALL: "Hall"}[cell]))
    s.cur = world(HALL)
    assert onward.decide(s, seen(None), "") is None  # the journal does not name it
    s.cur = world(STREET)
    assert onward.decide(s, seen(None), "") is None
    s.cur = world(SHOP, nearby=[{"ref": "0x5", "ft": 35, "hostile": 1, "pos": [300, 0, 0]}])
    assert onward.decide(s, seen(None), "") is None
    s.cur = world(SHOP)
    for _ in range(3):
        assert onward.decide(s, seen(None), "")[0]["action"] == {"type": "wait", "ms": 5000}
    assert onward.decide(s, seen(None), "") is None  # nobody came
    # Some hours later it is worth another look.
    assert onward.decide(s, seen("waited"), "")[0]["action"] == {"type": "wait", "ms": 5000}
    assert onward.decide(s, seen(None), "") is None
    s._lingered, guests[:] = {}, []  # nobody lives here: no place to meet anyone
    assert onward.decide(s, seen(None), "") is None
