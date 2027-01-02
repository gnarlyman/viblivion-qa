"""Going through the doors to where she asked to be, without a question at each one (AI-380)."""

from types import SimpleNamespace

import pytest

from vibqa.play import curiosity, dialogue_gates, levers, onward, quest_log, talk, v3, vision
from vibqa.play import world as worlds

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


def test_a_look_round_for_a_kind_of_people_leads_to_those_at_hand():
    """rt_shara_52 looked for the necromancers in wait near Skingrad, and took the map to one in a cave near
    Bravil, twice (AI-707)."""
    def goes(name, many, query=None, **where):
        hit = {"ref": None, "type": "SPAWN", "name": name, "can_approach": True, **where}
        s = player([hit], world=SimpleNamespace(
            how_many=lambda n: many, same_space=lambda a, b: int(a, 16) == int(b, 16)))
        action = query or {"type": "survey", "query": name}
        assert onward.asked(s, action, s.cur)["type"] == "survey"
        out = onward.decide(s, seen("searched"), "n")
        return bool(out) and out[0]["action"]["type"] == "travel"

    far, near = {"cell": "00000009", "pos": [5, 5, 0]}, {"cell": "00000001", "pos": [5000, 0, 0]}
    assert not goes("Necromancer", 7, **far) and goes("Necromancer", 7, **near)
    assert not goes("Necromancer", 7, cell="00000001", pos=[9000, 0, 0])
    assert goes("Mercator Hosidus", 1, **far)
    assert goes("Necromancer", 7, {"type": "travel", "query": "Necromancer"}, **far)  # she means to go there


def test_she_takes_the_door_that_stands_in_the_place_of_the_one_she_came_for(monkeypatch):
    """While the Imperial City burns, the palace has another front door in the same frame. rt_life_45 walked
    up to the usual one eight times, and it was not there (AI-710)."""
    other = "0000AF01"
    door = worlds._Record(int(DOOR, 16), int(STREET, 16), "DOOR", "Wooden Door", (-2355.0, 0.0, 136.0), 1)
    atlas = SimpleNamespace(_by_ref={int(DOOR, 16): door}, same_space=lambda a, b: int(a, 16) == int(b, 16))

    def at(target=None, *there):
        near = [{"ref": ref, "type": "DOOR", "pos": [x, 0.0, 136.0]} for ref, x in there]
        monkeypatch.setattr(vision.P, "nearby_raw", lambda obs: near)
        return world(STREET, target, pos=[-2190.0, 0.0, 0.0])

    s = player([smith(via=DOOR)], world=atlas)
    monkeypatch.setattr(onward, "_door", lambda session, hit: DOOR)
    for near, found in (([(other, -2362.0)], other), ([(DOOR, -2355.0), (other, -2362.0)], None),
                        ([(other, -1737.0)], None), ([], None)):
        assert vision.stand_in(s, at(None, *near), DOOR) == found
    assert vision.stand_in(s, at(None, (other, -2362.0)), None) is None
    s.cur = at(None, (other, -2362.0))
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    assert onward.decide(s, seen("at_door"), "n")[0]["action"] == {"type": "go_to", "ref": other}
    s.cur = at(other, (other, -2362.0))
    assert onward.decide(s, seen(), "n")[0]["action"] == {"type": "activate"}


def test_past_enemies_she_goes_through_the_door_too(monkeypatch):
    """She stood before the open gate with Daedra at her heels: no time for another decision (AI-682)."""
    monkeypatch.setattr(onward.trip, "coming", lambda session, obs: "FF003600")
    for past, on in (({}, False), ({"past_enemies": True}, True)):
        s = player([smith(via=GATE)])
        onward.asked(s, {"type": "travel", "option": 0, **past}, s.cur)
        s.cur = world(HALL, GATE)
        s.cur["hp"] = 0.4 * s.cur["possessions"]["max_hp"]
        out = onward.decide(s, seen(pursuit={"ref": "FF003600"}), "n")
        assert (out and out[0]["action"]) == ({"type": "activate"} if on else None)


def test_outside_a_building_she_stays_before_its_door():
    """batch1_neutral_124 looked for a preacher before the chapel, went in and came out again."""
    stay = {"outside": True}
    chapel = {"ref": GATE, "name": "Door to Chapel of Dibella", "type": "DOOR", "can_approach": True}
    for how, beyond, on in (({}, False, True), (stay, False, False), (stay, True, True)):
        s = player([smith(via=GATE) if beyond else chapel])
        onward.asked(s, {"type": "travel", "option": 0, **how}, s.cur)
        s.cur = world(HALL, GATE)
        out = onward.decide(s, seen(), "n")
        assert (out and out[0]["action"]) == ({"type": "activate"} if on else None)
    s = player([smith(via=GATE)], world=SimpleNamespace(leads_into=lambda ref, cell: (ref, cell) == (
        GATE, "00000003")))  # the house she asked for begins right behind this door (AI-1177)
    onward.asked(s, {"type": "travel", "option": 0, **stay}, s.cur)
    s.cur, view = world(HALL, GATE), seen()
    view["last"]["result"]["next"] = "You are at this door: activate it now."
    assert onward.decide(s, view, "n") is None and view["last"]["result"]["next"] == onward.STAY_OUT
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0, **stay}, s.cur)
    s.cur = world(HALL, GATE)
    onward.decide(s, seen(), "n")
    s.survey = [smith(via=DOOR)]  # behind the city gate she still means to stay outside
    s.cur = world(STREET)
    assert onward.decide(s, seen(None), "n")[0]["action"]["type"] == "survey"
    assert onward.decide(s, seen("searched"), "n")[0]["action"] == {
        "type": "travel", "option": 0, "outside": True}


@pytest.mark.parametrize("target,uses", [(GATE, True), (None, False)])
def test_with_three_around_her_at_the_door_she_uses_it(monkeypatch, target, uses):
    """batch1_good_066 had reached it, and no run was possible any more: she stayed (AI-855)."""
    monkeypatch.setattr(onward.heels, "no_run", lambda session: True)
    s = player()
    monkeypatch.setattr(onward.P, "nearby_raw", lambda obs: [{"ref": GATE, "type": "DOOR"}])
    onward.asked(s, {"type": "go_to", "ref": GATE, "past_enemies": True}, s.cur)
    s.cur = world(HALL, target)
    s.cur["hp"] = 12.0
    out = onward.decide(s, seen(), "n")
    assert (out and out[0]["action"]) == ({"type": "activate"} if uses else None)


@pytest.mark.parametrize("left,comes,goes_on", [
    (1.0, None, True), (0.69, None, False), (1.0, "FF003600", False)])
def test_behind_the_door_the_run_past_enemies_is_over(monkeypatch, left, comes, goes_on):
    """batch1_good_059 ran on past the Goblin Warlords in the mine, at 69% of her health (AI-848)."""
    monkeypatch.setattr(onward.trip, "coming", lambda session, obs: "FF003600")
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0, "past_enemies": True}, s.cur)
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "n")[0]["action"] == {"type": "activate"}
    monkeypatch.setattr(onward.trip, "coming", lambda session, obs: comes)
    s.cur = world(STREET)
    s.cur["hp"] = left * s.cur["possessions"]["max_hp"]
    out = onward.decide(s, seen(None), "n")
    assert (out and out[0]["action"]["type"]) == ("survey" if goes_on else None)
    if goes_on:
        s.survey = [smith(via=DOOR)]
        assert onward.decide(s, seen("searched"), "n")[0]["action"] == {"type": "travel", "option": 0}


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


@pytest.mark.parametrize("kind, used", [(18, True), (24, False)])
def test_what_works_at_a_press_is_used_with_enemies_coming(kind, used, monkeypatch):
    """AI-693: Mazgra walked up to the Great Sigil Stone twice, was not told that one press was left, and went
    away from it because two enemies were coming."""
    monkeypatch.setattr(onward.trip, "coming", lambda session, obs: "FF003600")
    monkeypatch.setattr(onward.skills, "is_load_door", lambda session, ref: False)
    monkeypatch.setattr(onward.skills, "gate_state", lambda session, ref: "shut")
    s = player(obs=world(nearby=[{"ref": f"0x{GATE}", "ft": kind, "pos": [300, 0, 0]}]))
    onward.asked(s, {"type": "go_to", "ref": GATE}, s.cur)
    s.cur = world(target=GATE, hp=30.0)
    s.cur["target"]["form_type"] = kind
    out = onward.decide(s, seen(pursuit={"ref": "FF003600"}), "")
    assert (out and out[0]["action"]) == ({"type": "activate"} if used else None)


@pytest.mark.parametrize("why, through", [
    ("", True), ("a gate of this place", False), ("into Oblivion", False), ("its key is needed", False),
    ("somebody stands before it", False)])
def test_a_door_she_went_to_with_enemies_near_is_gone_through(why, through, monkeypatch):
    """batch1_knight_033 went to a ladder to get away from three enemies, stood at it, and looked up where
    Blackwood lies. So it went in 56 of 120 cases (AI-804)."""
    monkeypatch.setattr(onward.trip, "coming", lambda session, obs: "FF003600")
    monkeypatch.setattr(onward.skills, "is_load_door", lambda session, ref: why != "a gate of this place")
    monkeypatch.setattr(onward.skills, "gate_state", lambda session, ref: "shut")
    monkeypatch.setattr(onward.skills, "key_held", lambda *_: why == "its key is needed" and "Key")
    s = player(obs=world(nearby=[{"ref": f"0x{GATE}", "ft": 24, "pos": [300, 0, 0]}]),
               world=SimpleNamespace(into_oblivion=lambda ref: why == "into Oblivion"))
    onward.asked(s, {"type": "go_to", "ref": GATE}, s.cur)
    s.cur = world(target=DOOR if why.startswith("somebody") else GATE, hp=30.0)
    out = onward.decide(s, seen(pursuit={"ref": "FF003600"}), "")
    assert (out and out[0]["action"]) == ({"type": "activate"} if through else None)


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


def test_a_lift_that_is_there_is_not_sent_away(monkeypatch):
    """Mograsha used the call beside a lift that stood on her floor, and it left without her (AI-1099)."""
    for at_hand in (True, False):
        monkeypatch.setattr(onward.lifts, "at_hand", lambda session, ref, now=at_hand: now and ref == GATE)
        s = player(obs=world(nearby=[{"ref": f"0x{GATE}", "ft": 18, "pos": [300, 0, 0]}]))
        onward.asked(s, {"type": "go_to", "ref": GATE}, s.cur)
        s.cur = world(target=GATE)
        s.cur["target"]["form_type"] = 18
        assert (onward.decide(s, seen(), "") is None) is at_hand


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


def test_door_after_door_to_a_floor_three_doors_away(monkeypatch):
    """rt_shara_39 took the first door and looked behind it for the last one (AI-653)."""
    goal, first, second = "00051A79", "00051A8D", "00051DFA"
    ahead = [{"ref": second, "leads_to": "The Flesh Spire"}]
    monkeypatch.setattr(onward.ask, "pending", lambda s, obs: list(ahead) or None)
    s = player(obs=world(HALL, nearby=[{"ref": f"0x{goal}", "ft": 24, "pos": [90, 0, 700]}]))
    want = {"type": "go_to", "ref": goal}
    onward.asked(s, want, s.cur)
    other = seen("wrong_floor")
    other["last"]["result"]["via_ref"] = first
    assert onward.decide(s, other, "")[0]["action"] == {"type": "go_to", "ref": first}
    s.cur = world(HALL, target=first)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = world(SHOP)
    assert onward.decide(s, seen("cell_changed"), "")[0]["action"] == {"type": "go_to", "ref": second}
    s.cur = world(SHOP, target=second)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    ahead.clear()  # she stands on the floor of the goal
    s.cur = world(HALL, pos=[0, 0, 700])
    assert onward.decide(s, seen("cell_changed"), "")[0]["action"] == want


def test_a_man_on_a_deck_is_not_forgotten_behind_the_first_door(monkeypatch):
    # Urzara asked for Ulfgar on the lighthouse, went in below, and out again by another door, nine times.
    man, first, second, spot = "0000BC82", "00035D3B", "00035DB6", (0x3C, [90, 0, 1700])
    row = {"ref": f"0x{man}", "type": "NPC_", "name": "Ulfgar", "ft": 40, "pos": spot[1]}
    s, bound = player(obs=world(nearby=[row]), name_of=lambda *_: "Ulfgar"), []
    monkeypatch.setattr(onward.ask, "bound_for", lambda s, obs, ref: spot if ref == man else None)
    monkeypatch.setattr(onward.ask, "head_for", lambda s, spot: bound.append(spot))
    monkeypatch.setattr(onward.ask, "pending", lambda s, obs: [{"ref": second}] if bound else None)
    onward.asked(s, {"type": "ask", "ref": man}, s.cur)
    other = seen("wrong_floor")
    other["last"]["result"]["via_ref"] = first
    assert onward.decide(s, other, "")[0]["action"] == {"type": "go_to", "ref": first}
    s.cur = world(target=first)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = world(SHOP)
    assert onward.decide(s, seen("cell_changed"), "")[0]["action"] == {"type": "go_to", "ref": second}
    assert bound == [spot]


@pytest.mark.parametrize("dist, takes", [(90, True), (900, False)])
def test_the_thing_of_a_quest_is_taken_from_where_she_stands(dist, takes):
    """rt_shara_10 stood before Jeanne's desk, looked past it, and went away again (AI-575)."""
    desk = "000A4AB7"
    hit = {"ref": desk, "name": "bruma recommendation", "type": "SPOT", "cell": "00000003",
           "can_approach": True, "take": "Manual of Spellcraft"}
    s = player([hit], world(HALL, nearby=[{"ref": f"0x{desk}", "ft": 23, "pos": [dist, 0, 0]}]))
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    out = onward.decide(s, seen(), "")
    assert (out and out[0]["action"]) == ({"type": "loot", "ref": desk} if takes else None)


@pytest.mark.parametrize("end", ["locked", "done"])
def test_she_does_not_set_out_for_it_again_from_where_it_lies(end):
    """rt_life_07 went six times to a locked drawer she stood before (AI-589)."""
    hit = {"ref": GATE, "name": "a quest", "type": "SPOT", "cell": "00000003", "can_approach": True,
           "take": "Black Soul Gem"}
    s = player([hit], world(HALL, nearby=[{"ref": f"0x{GATE}", "ft": 23, "pos": [90, 0, 0]}]))
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    assert onward.decide(s, seen(), "")[0]["action"]["type"] == "loot"
    assert onward.decide(s, seen(end), "") is None


@pytest.mark.parametrize("by", [{"type": "travel", "option": 0}, {"type": "loot", "ref": "00115EDA"}])
def test_the_lid_over_the_thing_of_a_quest_is_opened_like_a_door(by, monkeypatch):
    """batch1_neutral_223 went to the Olroy Cheese in its display case ten times, with the Skeleton Key."""
    cheese = "00115EDA"
    hit = {"ref": cheese, "name": "sheogorath", "type": "SPOT", "cell": "00000003", "can_approach": True,
           "take": "Olroy Cheese"}
    near = [{"ref": f"0x{cheese}", "ft": 27, "pos": [50, 0, 57]},
            {"ref": f"0x{GATE}", "ft": 24, "pos": [50, 0, 30]}]
    monkeypatch.setattr(onward.quest_things, "lid", lambda s, ref: GATE if ref == cheese else None)
    watched, free = [True], [False]
    monkeypatch.setattr(onward.alignment, "watcher", lambda s: "S'thasa" if watched[0] else None)
    monkeypatch.setattr(onward, "_only_watched", lambda *a: watched[0])
    monkeypatch.setattr(onward, "_free", lambda s, obs, ref: free[0])
    s = player([hit], world(HALL, nearby=near))
    onward.asked(s, by, s.cur)
    if by["type"] == "travel":
        assert onward.decide(s, seen(), "")[0]["action"] == {"type": "loot", "ref": cheese}
    assert onward.decide(s, seen("locked_door"), "")[0]["action"] == {"type": "go_to", "ref": GATE}
    s.cur = world(HALL, target=GATE, nearby=near)
    monkeypatch.setattr(onward.skills, "locked_target", lambda obs: None if free[0] else GATE)
    assert onward.decide(s, seen(), "")[0]["action"]["type"] == "wait"  # crouched, until nobody looks
    watched[0], s.cur["body"] = False, {"sneaking": 1}
    assert onward.decide(s, seen("completed"), "")[0]["action"] == {"type": "activate"}
    free[0] = True  # the lock is picked
    assert onward.decide(s, seen("clicked"), "")[0]["action"] == {"type": "loot", "ref": cheese}
    assert onward.decide(s, seen("locked_door"), "")[0]["why"] == "standing up again"  # once is enough


def test_she_waits_for_the_floor_to_fall_and_goes_on_from_below():
    """The way to the second nexus of Xedilian (AI-573)."""
    nexus, button = "00011EE3", "0004F25E"
    drop = levers.Drop(int(button, 16), "Push Button", 1, (0.0, 0.0, 0.0), (90.0, 0.0, 0.0))
    s = player(obs=world(nearby=[{"ref": f"0x{nexus}", "ft": 18, "pos": [90, 0, -600]}]),
               levers=levers.Levers({}, {}, {button: drop}))
    want = {"type": "go_to", "ref": nexus}
    onward.asked(s, want, s.cur)
    other = seen("wrong_floor")
    other["last"]["result"]["via_ref"] = button
    assert onward.decide(s, other, "")[0]["action"] == {"type": "go_to", "ref": button}
    s.cur = world(target=button)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    assert onward.decide(s, seen("completed"), "")[0]["action"] == {"type": "wait", "ms": 1500}
    s.cur = world(pos=[0, 0, -600])
    assert onward.decide(s, seen("waited"), "")[0]["action"] == want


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


@pytest.mark.parametrize(("action", "goes"), [
    ({"type": "survey", "query": "Olava the Fair"}, False),
    ({"type": "travel", "option": 0}, True),  # she has read it, and wants to go
])
def test_where_she_died_she_goes_only_when_she_says_so(action, goes):
    """vanilla_new_evil_085 was led back into the mine that had killed it (AI-1200)."""
    s = player([{**smith(), "danger": "Pillaged Mine: died there once"}])
    s.survey_query = "Olava the Fair"
    onward.asked(s, action, s.cur)
    onward.onward_state(s).plan["next"] = "look"
    out = onward.step(s, seen("searched"))
    assert bool(out and out["action"]["type"] == "travel") is goes


@pytest.mark.parametrize("ask, beaten, goes", [
    ("survey", False, False), ("survey", True, True), ("travel", False, True)])
def test_a_look_for_an_enemy_she_cannot_beat_is_no_walk_to_it(monkeypatch, ask, beaten, goes):
    # vanilla_new_evil_017 had got away to Bravil, looked whether Gable was still after her, and went to him.
    monkeypatch.setattr(onward.prospects, "hopeless", lambda session: {} if beaten else {"0": "Rasheda"})
    s = player([{**smith(), "type": "SPAWN"}])  # where he was at the last save
    onward.asked(s, {"type": ask, "query": "Rasheda"}, s.cur)
    out = onward.decide(s, seen("searched"), "")
    assert (out is not None and out[0]["action"]["type"] == "travel") is goes


@pytest.mark.parametrize("hits", [
    [],
    [{**smith(), "type": "CONT"}, {**smith(), "type": "CONT", "ref": "00000B02"}],  # two of that name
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


@pytest.mark.parametrize("same_space, goes_on", [(True, True), (False, False)])
def test_out_of_doors_a_person_seen_down_the_street_is_the_one_she_looks_for(same_space, goes_on):
    """rt_shara_06 came out of Llevana's house, saw her two squares of the map away, and went elsewhere: 100
    seconds (AI-542)."""
    s = player([{**smith(via=GATE), "ref": None, "type": "SPAWN", "cell": "00000009"}],
               world=SimpleNamespace(same_space=lambda a, b: same_space))
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "n")[0]["action"] == {"type": "activate"}
    s.cur, there = world(STREET), smith()
    del there["cell"]
    assert onward.decide(s, seen(None), "n")[0]["action"]["type"] == "survey"
    s.survey = [there]
    assert (onward.decide(s, seen("searched"), "n") is not None) is goes_on


def test_in_the_village_she_asked_for_she_does_not_leave_for_a_thing_named_after_it():
    """vanilla_new_good_074 stood in Fellmoor, was to go to Fellmoor, and took the map to another land for a
    bottle of Fellmoor Red Wine, twice (AI-1301)."""
    village = {"name": "Fellmoor", "type": "PLACE", "cell": STREET, "dist": 1486}
    wine = {"name": "Fellmoor Red Wine", "type": "ALCH", "cell": SHOP, "dist": 33629, "can_approach": True,
            "getting_there": {"ref": "0005541C"}}
    way_in = {"name": "Wooden Door to Fellmoor Mine", "type": "DOOR", "ref": "00000D07", "can_approach": True}
    asked = {"query": "Fellmoor"}
    assert onward._found([village, wine, {**wine}], asked, STREET) is None
    assert onward._found([village, wine, way_in], asked, STREET) == 2
    assert onward._found([{**village, "dist": 60000, "can_approach": True,
                            "getting_there": {"ref": "0005541C"}}, wine],
                         asked, STREET) == 0
    s = player([village, wine])
    s.survey_query, s.survey_cell = "Fellmoor", STREET
    s.cur = world(STREET)
    assert onward.is_here(s, "Fellmoor", s.cur, seen(None))
    s.survey = [village, wine, way_in]
    assert not onward.is_here(s, "Fellmoor", s.cur, seen(None))  # there is a way further in
    s.survey, s.survey_cell = [village, wine], HALL
    assert not onward.is_here(s, "Fellmoor", s.cur, seen(None))  # seen from somewhere else


def test_the_sigil_stone_of_this_tower_is_meant_and_not_those_behind_the_gate():
    # rt_shara_08 looked for it three times and did not set off (AI-561).
    def stone(cell, ref, **more):
        return {"name": "Sigil Stone", "type": "ACTI", "cell": cell, "can_approach": True,
                "getting_there": {"type": "DOOR", "ref": ref, "name": "Door"}, **more}

    tamriel = [stone("4", "00000D01", beyond_gate=True), stone("5", "00000D01", beyond_gate=True)]
    nowhere = {"name": "Sigil Stone", "type": "ACTI", "cell": "6", "can_approach": False}
    tower, asked = stone("3", "00000D02"), {"query": "Sigil Stone"}
    assert onward._found([tamriel[0], tower, tamriel[1], nowhere], asked) == 1
    assert onward._found([*tamriel, nowhere], asked) == 0  # one door leads to both, as before
    assert onward._found([tower, {**tower, "cell": "7", "getting_there": tamriel[0]["getting_there"]}],
                         asked) is None  # two of them here


def test_of_several_foes_with_one_name_the_nearest_that_was_seen_will_do():
    """rt_life_12 looked for "Necromancer" twice, went to none of the five, and left the cave (AI-611)."""
    door = {"type": "DOOR", "ref": DOOR, "name": "Wood Door"}
    foe = {"name": "Necromancer", "type": "SPAWN", "static": True, "can_approach": True,
           "getting_there": door}
    seen_far, seen_near = ({**foe, "seen": "here", "estimated_walk": n} for n in (6921, 6817))
    elsewhere = {**foe, "estimated_walk": 217501, "getting_there": {**door, "ref": "00000D02"}}
    asked = {"query": "Necromancer"}
    assert onward._found([{**foe, "estimated_walk": 6443}, seen_far, seen_near, elsewhere], asked) == 2
    here = {"name": "Necromancer", "type": "SPAWN", "can_approach": True, "dist": 900}
    assert onward._found([{**here, "ref": "FF000001"}, {**here, "ref": "FF000002", "dist": 400}], asked) == 1
    assert onward._found([{**here, "ref": "FF000001", "dead": True}, {**here, "ref": "FF000002"}], asked) == 1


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


@pytest.mark.parametrize("door", [None, GATE])
def test_nobody_walks_up_to_what_only_an_unseen_hand_can_take(monkeypatch, door):
    # batch1_neutral_169 chose "Walk to Althel's Arrows" five times, upright, and was thrown out.
    arrows, take = "00012D23", {"type": "loot", "ref": "00012D23"}
    hit = {"type": "AMMO", "name": "Althel's Arrows", "ref": arrows, "cell": HALL, "dist": 500.0,
           "can_approach": True}
    monkeypatch.setattr(onward.skills, "shut_door_on_the_way", lambda s, obs, goal: door)
    s = player([hit])
    travel = {"type": "travel", "option": 0}
    assert onward.asked(s, travel, s.cur) == travel  # too far off to be seen from here
    s.cur = world(HALL, None, nearby=[{"ref": f"0x{arrows}", "ft": 34, "dist": 500.0, "pos": [0, 500, 0]}])
    go = {"type": "go_to", "ref": arrows}
    assert onward.asked(s, go, s.cur) == (go if door else take)
    assert onward.asked(s, travel, s.cur) == (travel if door else take)
    onward.asked(s, {"type": "travel", "query": "Althel's Arrows"}, s.cur)
    assert onward.decide(s, seen("searched"), "")[0]["action"] == (travel if door else take)


@pytest.mark.parametrize("action,then", [
    ({"type": "travel", "option": 0}, {"type": "survey", "query": "Rasheda"}),
    ({"type": "go_to", "ref": "00012D23"}, {"type": "survey", "query": "Althel's Arrows"})])
@pytest.mark.parametrize("took", [{"Armory Key": 1}, {}])
def test_the_key_that_lies_about_is_fetched_and_the_way_goes_on(monkeypatch, action, then, took):
    """batch1_neutral_168 stood before the armory of Vitharn, with its key on the other side of the keep."""
    key = {"type": "KEYM", "name": "Armory Key", "ref": "00095269", "cell": HALL, "dist": 900.0,
           "can_approach": True, "take": "Armory Key"}
    monkeypatch.setattr(onward.locks, "to_fetch", lambda s, ref: "Armory Key" if ref == GATE else None)
    monkeypatch.setattr(onward.skills, "shut_door_on_the_way", lambda s, obs, goal: GATE)
    s = player([smith()])
    s.name_of = lambda ref, base: "Althel's Arrows" if ref == "00012D23" else None
    s.cur = world(HALL, None, nearby=[
        {"ref": "0x00012D23", "base": "0x0001E972", "ft": 34, "dist": 500.0, "pos": [0, 500, 0]}])
    onward.asked(s, action, s.cur)
    out = onward.decide(s, seen(last={"result": {"outcome": "locked_door", "blocked_by": GATE}}), "")
    assert out[0]["action"] == {"type": "survey", "query": "Armory Key"}
    s.survey, s.survey_query = [key], "Armory Key"
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur = world(HALL, None, nearby=[{"ref": "0x00095269", "ft": 27, "dist": 60.0, "pos": [0, 0, 0]}])
    assert onward.decide(s, seen("arrived"), "")[0]["action"] == {"type": "loot", "ref": "00095269"}
    out = onward.decide(s, seen(last={"result": {"outcome": "done", "took": took}}), "")
    assert (out and out[0]["action"]) == (then if took else None)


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
    # It leads on a moment after she has read that (AI-547).
    assert onward.decide(s, seen("clicked"), "")[0]["action"] == {"type": "wait", "ms": 500}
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


def test_the_ways_out_are_not_the_thing_that_nobody_knows():
    """batch1_good_202 looked for a handle by its reference inside a fort, and was led out of it twice."""
    exit_ = {"ref": DOOR, "type": "DOOR", "name": "Old Wooden Door", "can_approach": True}
    s = player([exit_])
    s.survey_query = "exits"
    onward.asked(s, {"type": "travel", "query": "01001442"}, s.cur)
    assert onward.decide(s, seen("searched"), "") is None
    s.survey_query = "01001442"  # it is known, and this door is on the way
    onward.asked(s, {"type": "travel", "query": "01001442"}, s.cur)
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}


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


@pytest.mark.parametrize(("begins", "clock", "said"), [
    (("08:00", "20:00"), 21.5, "until 8,"),
    (("08:00", "20:00"), 9.0, "until 20,"),
    ((), 9.0, "at all hours"),
])
def test_all_other_hours_end_when_they_go_somewhere_else(begins, clock, said):
    """batch1_good_005 ended with an error at such a door (AI-773)."""
    places = [{"place": "Her room", "hours": "all other hours", "conditional": False, "now": True},
              *({"place": "Hall", "hours": f"{h}-23:00", "conditional": False, "now": False} for h in begins)]
    s = player([smith()], world=SimpleNamespace(
        schedule=lambda name, *more: {"name": name, "possible_places": places}))
    s.cur = {**s.cur, "game_hour": clock}
    assert said in vision.day_of(s, "Chanel")["hint"]


HOUSE, LAND = "Kishashi's House", "Realm of Sheogorath"


@pytest.mark.parametrize(("clock", "now", "until"), [
    (22.0, 2, 0), (5.0, 3, 0), (10.1, 4, 0), (18.5, 4, 0)])
def test_the_next_part_of_a_day_can_be_the_same_house(clock, now, until):
    """batch1_knight_208 at a locked house: its man is out from midnight to four."""
    rows = [("00:00-04:00", LAND, False), ("09:00-21:00", LAND, True), ("21:00-00:00", HOUSE, False),
            ("04:00-09:00", HOUSE, False), ("all other hours", HOUSE, False)]
    places = [{"hours": h, "place": p, "conditional": c, "now": i == now} for i, (h, p, c) in enumerate(rows)]
    s = player([], world=SimpleNamespace(
        schedule=lambda name, *more: {"name": name, "possible_places": places}))
    s.cur = {**s.cur, "game_hour": clock}
    assert f"until {until}," in vision.day_of(s, "Ranarr-Jo")["hint"]
    # As the search itself has it. batch1_good_212 was never told, for this looked for the `via_ref` of the
    # printed row, and she waited before the trainer's door at ten, one, six and eight.
    s.survey = [{"name": "Ranarr-Jo", "type": "SPAWN", "getting_there": {"ref": GATE, "type": "DOOR"}}]
    assert f"Ranarr-Jo is behind it. 00:00-04:00 {LAND}" in vision.who_is_in(s, GATE)
    assert vision.who_is_in(s, SMITH) is None
    s.survey[0]["type"] = "CONT"
    assert vision.who_is_in(s, GATE) is None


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
    assert arrive(sit_sleep=onward.P.SIT_SLEEP_SLEEPING)  # "ask" wakes them (AI-565)
    assert onward.decide(s, seen("done"), "") is None
    s._asked_at, s._stash = {(SMITH, "rumors"): 40.0}, {"hours": 41.0}
    assert arrive() is None  # she has just spoken to them
    s.quest_updates = SimpleNamespace(moves=3)
    onward.decide(s, seen("done", last={"action": "ask", "result": {"speaker": {"ref": SMITH}}}), "")
    assert arrive() is None
    s.quest_updates.moves = 4  # somebody else has sent her back to them (AI-607)
    assert arrive()
    s._stash["hours"], s.quest_updates.moves = 44.0, 3
    assert arrive()
    assert arrive(dead=1) is None  # a dead thief was asked eight times, with a troll on her (AI-810)
    s._stash["hours"], s._they_want = 41.0, {SMITH: [((7, 2),)]}
    assert arrive() is None  # what they asked to see is not in her pack
    pack = {"max_hp": 100.0, "items_complete": True, "items": [{"id": "0x00000007", "count": 1}]}
    onward.asked(s, look, world())
    s.cur = world(HALL, SMITH, nearby=[here], possessions=pack)
    assert not talk.has_news(s, SMITH)
    pack["items"][0]["count"] = 2  # now it is (AI-820)
    assert talk.has_news(s, SMITH)
    s._stash["hours"], s._they_want = 44.0, {}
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


def _bed(name, right, **more):
    return {"name": name, "type": "FURN", "ref": DOOR, "can_approach": True,
            "sleep": vision.BED_RIGHTS[right], **more}


@pytest.mark.parametrize("beds, takes", [
    ([_bed("Bedroll", "member", dist=300), _bed("Bed", "other", dist=90)], 0),
    ([_bed("Bed", "rented", dist=90), _bed("Bed", "member", dist=300)], 1),  # free before paid for
    ([_bed("Bed", "nobody", dist=90, getting_there={"ref": GATE}), _bed("Bed", "nobody", dist=300)], 1),
    ([_bed("Bed", "other")], None),
    ([_bed("Bed", "member", can_approach=False)], None),
    ([_bed("Bed", "member", sleep=None)], None),  # whose it is, nobody knows
])
def test_any_bed_she_may_lie_in_will_do(beds, takes):
    """rt_shara_09 stood in the hall of her guild and went to somebody else's bed (AI-565)."""
    assert onward._found(beds, {"query": "bed"}) == takes


@pytest.mark.parametrize("state, more, does", [
    ("waiting", {}, {"type": "activate"}), ("building", {}, None),
    ("waiting", {"crime_warning": True}, None)])
def test_at_the_bed_she_lies_down_when_a_level_is_earned(monkeypatch, state, more, does):
    monkeypatch.setattr(onward.leveling, "plan", lambda saved: {"state": state})
    s = player([_bed("Bed", "member")])
    onward.asked(s, {"type": "travel", "query": "bed"}, s.cur)
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur = world(HALL, DOOR, **more)
    out = onward.decide(s, seen("arrived"), "")
    assert (out and out[0]["action"]) == does


def test_a_bed_that_does_nothing_is_taken_and_the_next_one_is_tried(monkeypatch):
    """AI-798: batch1_knight_022 went back ten times to a bed that somebody had claimed."""
    monkeypatch.setattr(onward.leveling, "plan", lambda saved: {"state": "waiting"})
    first, second = _bed("Bed", "member", dist=90), _bed("Bed", "member", dist=300, ref=GATE)
    s = player([first, second])
    s._stash, s.saved_stats = {"hours": 10.0}, {"faction_ranks": {}}
    s.world = SimpleNamespace(bed_rights=lambda ref, cell, ranks: "member")
    onward.asked(s, {"type": "travel", "query": "bed"}, s.cur)
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s.cur = world(HALL, DOOR)
    assert onward.decide(s, seen("arrived"), "")[0]["action"] == {"type": "activate"}
    assert onward.decide(s, seen("completed"), "")[0]["action"] == {"type": "survey", "query": "bed"}
    s.survey = vision._beds(s, [first, second])
    assert [b["ref"] for b in s.survey] == [GATE, DOOR] and "take another" in s.survey[1]["sleep"]
    assert onward._found([s.survey[1]], {"query": "bed"}) is None
    assert onward.decide(s, seen("searched"), "")[0]["action"] == {"type": "travel", "option": 0}
    s._stash["hours"] = 30.0  # whoever it was has got up
    assert vision._beds(s, [first])[0]["sleep"] == vision.BED_RIGHTS["member"]


def test_home_is_the_house_that_is_hers(monkeypatch):
    """To its real name she can arrive, and its bed is her own (AI-1228)."""
    s = player([_bed("Bed", "member")])
    monkeypatch.setattr(onward.housing, "meant", lambda s, q: "My City House" if q == "home" else q)
    assert onward.asked(s, {"type": "travel", "query": "home"}, s.cur) == {
        "type": "survey", "query": "My City House"}
    assert onward.onward_state(s).plan["to"] == {"query": "My City House"}
    assert onward.asked(s, {"type": "survey", "query": "bed"}, s.cur)["query"] == "bed"
    s.saved_stats = {"faction_ranks": {}}
    s.world = SimpleNamespace(bed_rights=lambda ref, cell, ranks: "other")
    bed = _bed("Bed", "other")
    for hers, says in ((set(), "other"), ({bed["ref"]}, "hers")):
        monkeypatch.setattr(vision.housing, "active_beds", lambda s, hers=hers: hers)
        assert vision._beds(s, [bed])[0]["sleep"] == vision.BED_RIGHTS[says]


def test_with_the_disease_of_vampires_she_drinks_the_cure_before_she_lies_down(monkeypatch):
    """rt_shara_59 slept with it, with three such potions in her pack (AI-743)."""
    monkeypatch.setattr(onward.leveling, "plan", lambda saved: {"state": "waiting"})
    monkeypatch.setattr(onward.potions, "infected", lambda obs: obs.get("ill"))
    monkeypatch.setattr(onward.potions, "find", lambda obs, magic, query: obs.get("cure"))
    for cure in ({"count": 3}, None):
        s = player([_bed("Bed", "member")])
        onward.asked(s, {"type": "travel", "query": "bed"}, s.cur)
        onward.decide(s, seen("searched"), "")
        s.cur = {**world(HALL, DOOR), "ill": True, "cure": cure}
        out = onward.decide(s, seen("arrived"), "")
        if not cure:
            assert out is None  # she has to find one first
            continue
        assert out[0]["action"] == {"type": "drink", "query": "Cure Disease"}
        s.cur = world(HALL, DOOR)
        assert onward.decide(s, seen("drunk"), "")[0]["action"] == {"type": "activate"}


def test_a_hall_on_the_way_twice_is_no_ring_and_the_same_door_twice_is():
    """The way up the tower led through the Anguish Keep, through the next hall, and through the keep again on
    a higher floor. rt_shara_56 stopped there and went for the Count, without the Sigil Stone (AI-731)."""
    up, other = "00000A03", "00000A04"
    for second, on in ((up, True), (GATE, False)):
        s = player([smith(via=GATE)])
        onward.asked(s, {"type": "travel", "option": 0}, s.cur)
        s.cur = world(HALL, GATE)
        assert onward.decide(s, seen(), "n")[0]["action"] == {"type": "activate"}
        s.cur = world(STREET)
        assert onward.decide(s, seen(None), "n")[0]["action"]["type"] == "survey"
        s.survey = [smith(via=second)]
        out = onward.decide(s, seen("searched"), "n")
        assert bool(out) == on
        if not on:
            continue
        s.cur = world(STREET, second)
        assert onward.decide(s, seen(), "n")[0]["action"] == {"type": "activate"}
        s.cur, s.survey = world(HALL), [smith(via=other)]
        assert onward.decide(s, seen(None), "n")[0]["action"]["type"] == "survey"
        assert onward.decide(s, seen("searched"), "n")[0]["action"] == {"type": "travel", "option": 0}
        assert "not_there_yet" not in s._onward_told


def test_stopping_behind_a_door_on_the_way_is_said():
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "n")
    s.cur = {**world(STREET), "hp": 10.0}
    assert onward.decide(s, now := seen(None), "n") is None
    assert s._onward_told["not_there_yet"] == now["not_there_yet"] == "Rasheda"


@pytest.mark.parametrize("height, does", [(240, {"type": "survey", "query": "Rasheda"}), (0, None)])
def test_a_trap_door_to_another_floor_of_the_same_house_is_a_step_on_the_way(height, does):
    s = player([smith(via=GATE)])
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen(), "n")[0]["action"] == {"type": "activate"}
    s.cur = world(HALL, pos=[0, 0, height])
    out = onward.decide(s, seen(None), "n")
    assert (out and out[0]["action"]) == does
    if does:  # and not down again through the door she came by
        assert onward.decide(s, seen("searched"), "n") is None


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
    s._lingered, s.flows = {}, lambda: True  # rt-play: time passes while she thinks, so once is enough
    assert onward.decide(s, seen(None), "")[0]["action"] == {"type": "wait", "ms": 5000}
    assert onward.decide(s, seen(None), "") is None
    s._lingered, guests[:] = {}, []  # nobody lives here: no place to meet anyone
    assert onward.decide(s, seen(None), "") is None


def test_the_hall_of_a_town_goes_by_the_name_she_asked_for(monkeypatch):
    """The game calls it "Mages' Guild", and rt_shara_06 asked for the "Cheydinhal Mages Guild" (AI-544)."""
    rooms = {1: ("Mages' Guild", None, "Cheydinhal"), 2: ("Mages Guild Well", None, "Cheydinhal"),
             3: ("Skingrad Mages Guild", None, "Skingrad"), 4: ("Fighters Guild Hall", None, "Anvil"),
             5: ("Fighters Guild Offices", None, "Anvil")}
    index = SimpleNamespace(
        _worlds=dict(enumerate(("Cheydinhal", "Skingrad", "Anvil", ""))),
        _cells={c: SimpleNamespace(name=n, world=w) for c, (n, w, _) in rooms.items()},
        _region=lambda c: rooms[c][2], _space=lambda c: (False, c),
        _edges={(False, 4): [((True, 60), None)], (False, 5): [((False, 4), None)]})

    def hall(query):
        return worlds.World.in_town(index, query)

    assert hall("Cheydinhal Mages Guild") == ("Mages' Guild", "00000001")
    assert hall("Skingrad Mages Guild") == ("Skingrad Mages Guild", "00000003")
    assert hall("Anvil Fighters Guild") == ("Fighters Guild Hall", "00000004")  # behind the street door
    assert hall("Mages Guild") is None and hall("Cheydinhal") is None

    door = {"type": "DOOR", "ref": DOOR, "name": "Wooden Door to Mages' Guild", "can_approach": True}
    well = {"type": "DOOR", "ref": GATE, "name": "Door to Mages Guild Well", "can_approach": True}
    room = {"type": "CELL", "cell": "00000001", "name": "Mages' Guild", "can_approach": True,
            "getting_there": door}
    s = player(world=SimpleNamespace(in_town=hall, door_destination={DOOR: "00000001", GATE: "00000002"}.get))
    rows = {"Mages' Guild": [well, door, room]}
    monkeypatch.setattr(vision, "_survey", lambda s, query: rows.get(query, []))
    asked = "Cheydinhal Mages Guild"
    hits = vision._in_town(s, asked, [well])
    assert [h["name"] for h in hits] == [door["name"], room["name"]]
    assert onward._found(hits, {"query": asked}) == 1 and onward._by_name(hits[1], asked)
    assert vision._in_town(s, "Skingrad Mages Guild", [well]) == [well]  # nothing better found


def test_of_two_places_with_one_name_the_one_in_this_town_is_meant():
    """rt_shara_15 stood beside the door to the "Mages Guild Basement" and asked for a new plan, because
    another town has one too (AI-594)."""
    here = {"type": "CELL", "name": "Mages Guild Basement", "can_approach": True, "estimated_walk": 1517,
            "getting_there": {"ref": DOOR}}
    there = {**here, "estimated_walk": 186935, "getting_there": {"ref": GATE}}
    asked = {"query": "Mages Guild Basement"}
    assert onward._found([there, here], asked) == 1
    assert onward._found([{**here, "getting_there": {"ref": GATE}}, here], asked) is None  # two in this town


def test_the_door_across_the_room_comes_before_the_way_round():
    """The living quarters of the Dagon Shrine have a door to the caverns, and she went back through the
    shrine, where the gate had shut behind her (AI-599)."""
    door = {"type": "DOOR", "name": "Wood Door to Lake Arrius Caverns", "leads_to": "Lake Arrius Caverns",
            "can_approach": True, "dist": 6495, "ref": DOOR}
    place = {"type": "CELL", "name": "Lake Arrius Caverns", "leads_to": "Dagon Shrine", "can_approach": True,
             "cell": "00005D54", "estimated_walk": 9633, "getting_there": {"ref": GATE}}
    asked = {"query": "Lake Arrius Caverns"}
    assert onward._found([door, place], asked, "00022D9F") == 0
    assert onward._found([{**door, "locked": True}, place], asked, "00022D9F") == 1
    assert onward._found([{**door, "dist": 9700}, place], asked, "00022D9F") == 1
    assert onward._found([{**door, "cell": "00022DB1", "getting_there": {"ref": GATE}}, place], asked) == 1


def test_what_a_chest_or_a_person_has_leads_to_them():
    chest = {"type": "CONT", "name": "Drawers", "has": "Black Soul Gem", "can_approach": True,
             "estimated_walk": 1876, "getting_there": {"ref": DOOR}}
    far = {"type": "SPAWN", "name": "Necromancer", "has": "Black Soul Gem", "can_approach": True,
           "estimated_walk": 174015, "getting_there": {"ref": GATE}}
    asked = {"query": "Black Soul Gem"}
    assert onward._found([chest, far, far], asked) == 0 and onward._found([far], asked) == 0
    assert onward._found([far, far], asked) is None  # which of them, and is it worth the way?


def test_a_lawful_lock_on_her_way_is_picked(monkeypatch):
    """rt_life_11 stood three times before the house that Burd had let her search, and left again (AI-609)."""
    from vibqa.play import locks

    monkeypatch.setattr(locks, "security", lambda session: 29)
    monkeypatch.setattr(locks, "picks_carried", lambda session: s.picks)
    monkeypatch.setattr(onward.skills, "is_load_door", lambda session, ref: True)
    monkeypatch.setattr(onward.skills, "key_held", lambda *a: None)
    s = player([smith(via=DOOR)])
    door = {"target": {"name": "Door to Jearl's House", "lock_prompt": "Average"}}
    menu = {"kind": "lockpick", "options": [{"i": 0, "label": "Auto Attempt"}, {"i": 1, "label": "Exit"}]}

    def stand(picks=72, **more):
        s.picks = picks
        onward.asked(s, {"type": "travel", "option": 0}, s.cur)
        s.cur = world(HALL, DOOR, hud=["Average"], **more)
        return onward.decide(s, seen(**door), "n")

    assert stand(crime_warning=True) is None and stand(picks=1) is None
    assert stand()[0]["action"] == {"type": "activate"}
    s.cur = {**s.cur, "mode": 2}
    assert onward.decide(s, seen(None, mode="menu", menu=menu), "n")[0]["action"] == {
        "type": "menu_select", "option": 0}
    s.cur = world(HALL, DOOR)  # the prompt is gone
    assert onward.decide(s, seen("clicked"), "n")[0]["action"] == {"type": "activate"}
    s.cur = world(STREET)
    assert onward.decide(s, seen(None), "n")[0]["action"] == {"type": "survey", "query": "Rasheda"}
    assert stand()
    s.cur = {**s.cur, "mode": 2}
    tried = {"outcome": "clicked", "tries": 40, "opened": False}
    assert onward.decide(s, seen(mode="menu", menu=menu, last={"result": tried}), "n") is None


def test_a_lawful_lock_in_the_middle_of_her_way_is_picked_too(monkeypatch):
    """Urzara stood before the very easy lock of the Gardens of Flesh and Bone with 52 picks, and left."""
    from vibqa.play import locks

    monkeypatch.setattr(locks, "security", lambda session: 32)
    monkeypatch.setattr(locks, "picks_carried", lambda session: 52)
    monkeypatch.setattr(onward.skills, "is_load_door", lambda session, ref: False)
    monkeypatch.setattr(onward.skills, "key_held", lambda *a: None)
    menu = {"kind": "lockpick", "options": [{"i": 0, "label": "Auto Attempt"}, {"i": 1, "label": "Close"}]}
    s = player([smith()])

    def stand(level="Very Easy", **more):
        onward.asked(s, {"type": "travel", "option": 0}, s.cur)
        s.cur = world(HALL, GATE, hud=[level], **more)
        shut = seen(last={"result": {"outcome": "locked_door", "blocked_by": GATE}},
                    target={"name": "Gate", "lock_prompt": level})
        return onward.decide(s, shut, "n")

    assert stand(crime_warning=True) is None
    assert stand()[0]["action"] == {"type": "activate"}
    s.cur = {**s.cur, "mode": 2}
    assert onward.decide(s, seen(None, mode="menu", menu=menu), "n")[0]["action"] == {
        "type": "menu_select", "option": 0}
    s.cur = world(HALL, GATE)
    assert onward.decide(s, seen("clicked"), "n")[0]["action"] == {"type": "survey", "query": "Rasheda"}


@pytest.mark.parametrize("name, on", [("Realm of Oblivion", False), ("Rasheda", True)])
def test_back_in_the_land_she_named_she_does_not_look_for_it(name, on):
    """rt_life_23 came out of a tower into the Realm of Oblivion, and went on to the gate that leads out."""
    out = {"ref": "00000C07", "name": f"Door to {name}", "type": "DOOR", "cell": HALL, "can_approach": True}
    s = player([out], world(HALL))
    s.survey_query, s.world = name, SimpleNamespace(region=lambda cell: "Realm of Oblivion")
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = world(HALL, "00000C07")
    s._onward["beyond"] = True
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = world(STREET)
    s.cur["cflags"] = 0
    after = onward.decide(s, seen("cell_changed"), "")
    assert (after is not None and after[0]["action"]["type"] == "survey") is on


def test_a_door_that_a_key_has_just_opened_gets_a_moment():
    """"Door opened with Ulrich Leland's Key." It took batch1_knight_037 through a second later (AI-821)."""
    letter, door = "0003C37F", "00000F95"
    s = player(obs=world(nearby=[{"ref": f"0x{letter}", "ft": 21, "pos": [90, 0, 80]}]))
    want = {"type": "go_to", "ref": letter}
    onward.asked(s, want, s.cur)
    behind = seen("wrong_floor")
    behind["last"]["result"]["via_ref"] = door
    assert onward.decide(s, behind, "")[0]["action"] == {"type": "go_to", "ref": door}
    s.cur = world(target=door)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    notice = seen("clicked")
    notice["last"]["clicked_label"] = "Ok"
    assert onward.decide(s, notice, "")[0]["action"] == {"type": "wait", "ms": 1500}
    s.cur = world(pos=[400, 0, 0])
    assert onward.decide(s, seen("completed"), "")[0]["action"] == want


@pytest.mark.parametrize("asked_for", [True, False])
def test_what_lies_behind_the_wall_is_fetched_through_the_door(asked_for):
    """vanilla_new_good_006 went through that door and straight out again: nobody went on to the letter
    (AI-1008)."""
    letter, door = "0003C37F", "00000F95"
    near = world(nearby=[{"ref": f"0x{letter}", "ft": 21, "pos": [90, 0, 80], "dist": 120}])
    s, take = player(obs=near), {"type": "loot", "ref": letter}
    onward.asked(s, take, s.cur)
    if not asked_for:  # the last step of a journey to it
        s._onward.update(next="take", to={"query": "Suspicious Letter", "ref": letter, "take": "letter"})
    behind = seen("wrong_floor")
    behind["last"]["result"]["via_ref"] = door
    assert onward.decide(s, behind, "")[0]["action"] == {"type": "go_to", "ref": door}
    s.cur = world(target=door)
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    s.cur = world(pos=[400, 0, 0])
    assert onward.decide(s, seen("completed"), "")[0]["action"] == (
        take if asked_for else {"type": "survey", "query": "Suspicious Letter"})
    if asked_for:
        done = seen("done")
        done["last"]["result"]["took"] = {"Suspicious Letter": 1}
        assert onward.decide(s, done, "") is None


def test_the_one_place_where_a_quest_goes_on_is_meant_whatever_she_called_it():
    """"Torture Chamber" found only the spot of "The Lady of Paranoia", in the same house. It was not taken as
    the answer, batch1_good_181 went out of the house instead, and that broke the scene."""
    spot = {"ref": GATE, "name": "The Lady of Paranoia", "type": "SPOT", "cell": HALL, "can_approach": True}
    asked = {"query": "Torture Chamber"}
    assert onward._found([spot], asked) == 0
    assert onward._found([{**spot, "can_approach": False}], asked) is None
    assert onward._found([spot, {**spot, "ref": SHOP}], asked) is None  # she has to choose
    assert onward._found([{**spot, "type": "DOOR"}], asked) is None


def test_only_a_warning_that_is_new_ends_the_way():
    """"You are going in circles: take another way." In Vitharn Keep batch1_good_186 chose to leave three
    times, and three times it ended with the look for the exits."""
    def way(first, then):
        s = player([smith(via=GATE)], gains=SimpleNamespace(told=lambda: first))
        onward.asked(s, {"type": "travel", "query": "Rasheda"}, s.cur)
        out = onward.decide(s, seen("searched", stalled=first), "n")
        assert out[0]["action"]["type"] == "travel"
        s.cur = world(HALL, GATE)
        out = onward.decide(s, seen(stalled=then), "n")
        return out and out[0]["action"]["type"]

    assert way(None, None) == way("In circles.", None) == "activate"
    assert way("In circles: 54.", "In circles: 55.") == "activate"
    assert way(None, "In circles.") is None


def test_to_follow_somebody_who_has_left_is_to_go_after_them():
    """"Let's move out!" Savlian was through the door before Mograsha set out to follow, and that ended at
    once, twice. The next door was a guess, and so were the two after it."""
    s = player([])
    s.cur = world(nearby=[], mode=1)
    s.name_of = lambda ref, base: "Savlian Matius" if ref == SMITH else None
    assert onward.asked(s, {"type": "follow", "ref": SMITH}, s.cur) == {
        "type": "survey", "query": "Savlian Matius"}
    assert onward.onward_state(s).plan["to"] == {"query": "Savlian Matius"}
    s.name_of = lambda ref, base: None
    assert onward.asked(s, {"type": "follow", "ref": SMITH}, s.cur)["type"] == "follow"
