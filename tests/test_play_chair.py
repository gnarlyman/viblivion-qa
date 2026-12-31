"""AI-384: sitting down as asked and getting up again, and what each number and word of a turn means."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vibqa.play import navgrid, preparation, seats, session, skills, v3, vision, world
from vibqa.play import protocol as P
from vibqa.play.nav import NoWay, Way

STOOL = {
    "ref": "00002000", "type": "FURN", "name": "Stool", "pos": [60, 85, 0], "cell": "00001000",
    "static": True, "can_approach": True, "i": 0, "leg_dist": 104, "leg_bearing": 35,
}


class Seat:
    """A chair: only the use key with nothing usable under the crosshair gets her up."""

    seq = 0

    def __init__(self, target=None, sit=4):
        self.cur = {"mode": 1, "cell_id": "00001000", "pos": [0, 0, 0], "rot": [0.0, 0.0], "hp": 50,
                    "body": {"sit": sit}, "target": target}
        self.kinds = []

    def step(self, turn, kind):
        self.kinds.append(kind)
        self.seq += 1
        cur = {**self.cur, "frames_run": turn.frames, "body": dict(self.cur["body"])}
        if kind == "look_away":
            cur["target"] = None
        elif kind == "get_up" and (cur["target"] or {}).get("form_type") in (None, *skills.PASSIVE_TARGETS):
            cur["body"]["sit"] = 5
        elif kind == "get_up_wait":
            cur["body"]["sit"] = 0
        self.cur = cur
        return cur


@pytest.mark.parametrize("target,kinds", [
    (None, ["get_up", "get_up_wait"]),
    ({"ref": "0002AB4E", "form_type": 32}, ["get_up", "get_up_wait"]),  # the stool itself
    ({"ref": "000238E4", "form_type": 35}, ["look_away", "get_up", "get_up_wait"]),  # she would talk to him
])
def test_the_use_key_gets_her_up_once_nothing_usable_is_in_the_way(target, kinds):
    s = Seat(target)
    assert skills.get_up(s)["up"] and s.kinds == kinds


def test_nobody_gets_up_who_is_not_sitting():
    for state in (0, 3, 9, None):
        s = Seat(sit=state)
        assert skills.get_up(s)["steps"] == 0 and s.kinds == []


def test_the_use_key_with_nothing_under_the_crosshair_is_for_the_chair():
    act = {"type": "activate"}
    s = SimpleNamespace(new_game=True, cur={"mode": 1, "top_menu": 0, "target": None, "nearby": [],
                                            "body": {"sit": 4}})
    assert session.PlaySession._blind_activation(s, act) is None
    s.cur["body"]["sit"] = 0
    assert session.PlaySession._blind_activation(s, act)["outcome"] == "refused"


def test_walking_and_fighting_leave_the_chair_and_talking_does_not():
    on_foot = session.PlaySession._ON_FOOT
    assert {"move", "go_to", "travel", "follow", "attack", "loot"} <= on_foot
    assert not on_foot & {"look", "activate", "ask", "listen", "wait", "survey", "menu_select", "press"}


def test_the_body_says_that_she_sits():
    body = {"swimming": 0, "in_water": 0, "underwater": 0}
    assert v3.body_of({"body": {**body, "sit": 4}})["sitting"] is True
    assert "sitting" not in (v3.body_of({"body": {**body, "sit": 0}}) or {})


@pytest.mark.parametrize("on_it", [False, True])
def test_a_stool_is_aimed_at_like_a_bed(monkeypatch, on_it):
    # shara_after_009 stood over the stool beside Baurus and looked for it with nine decisions.
    s = Seat(sit=0)
    seen = {"ref": "000238E4", "form_type": 35} if on_it else {"ref": "00002000", "form_type": 32}
    s.step = lambda turn, kind: s.cur.update(frames_run=turn.frames, target=seen) or s.cur
    monkeypatch.setattr(skills, "travel", lambda *_, **__: {"outcome": "arrived", "steps": 1, "frames": 5})
    out = vision.approach(s, STOOL)
    if on_it:
        assert out["outcome"] == "arrived_no_target" and "Take another one" in out["hint"]
    else:
        assert out["outcome"] == "arrived"


# ---- sitting down when somebody asks for it

def _bar(monkeypatch, near=(), works=("00000B03",)):
    stools = {f"00000B0{n}": [120 * (n - 1), 0, 0] for n in (1, 2, 3, 4)}
    s = Seat(sit=0)
    s.world = SimpleNamespace(seats=lambda cell: [dict(STOOL, ref=r, pos=p) for r, p in stools.items()])
    s.cur.update(pos=[300, 60, 0], nearby=[
        dict(ref="0x" + ref, ft=35, pos=pos, dead=0, hostile=0) for ref, pos in near])
    tried = []

    def approach(session, hit):
        tried.append(hit["ref"])
        return {"outcome": "arrived" if hit["ref"] in works else "arrived_no_target", "steps": 1, "frames": 5}

    def step(turn, kind):
        s.kinds.append(kind)
        s.cur = {**s.cur, "frames_run": turn.frames, "body": {"sit": 4 if kind == "sit_wait" else 1}}
        return s.cur

    s.step = step
    monkeypatch.setattr(vision, "approach", approach)
    return s, tried


def test_she_takes_the_free_seat_nearest_to_whoever_asked(monkeypatch):
    s, tried = _bar(monkeypatch, near=[("00032A17", [10, 0, 5]), ("00022B0C", [125, 5, 5])])
    out = seats.sit(s, "00032A17")
    assert out["outcome"] == "seated" and tried == ["00000B03"]  # both seats nearer to Baurus are taken
    assert s.kinds == ["sit", "sit_wait"]
    assert seats.sit(s)["steps"] == 0  # she sits already


HASKILL = "000133D4"


@pytest.mark.parametrize("says,at,asked", [
    ((), [130, 100, 0], True),  # batch1_neutral_117: he waits to be spoken to
    (("Good. Now listen.",), [130, 100, 0], False),  # Baurus goes on by himself
    ((), [130, 900, 0], False),  # the sponsor has yet to come: a walk to them would get her up
])
def test_who_offered_the_seat_is_spoken_to_from_it(monkeypatch, says, at, asked):
    s, _ = _bar(monkeypatch, near=[(HASKILL, at)])
    s.heard, talks = [], []

    def listen(session, silence):
        session.heard.extend(says)
        return {"outcome": "quiet", "steps": 3, "frames": 300}

    def ask(session, ref):
        talks.append((ref, skills.seated(session.cur)))
        return {"outcome": "choice", "steps": 2, "frames": 40, "speaker": {"ref": ref, "name": "Haskill"}}

    monkeypatch.setattr(skills, "listen", listen)
    monkeypatch.setattr(seats.talk, "ask", ask)
    for _ in range(2):  # sitting down, and when she sits already
        out = seats.sit(s, HASKILL)
        assert out["outcome"] == ("choice" if asked else "seated") and skills.seated(s.cur)
        assert (out.get("speaker") or {}).get("ref") == (HASKILL if asked else None)
    assert talks == ([(HASKILL, True)] * 2 if asked else [])


def test_a_seat_that_cannot_be_used_is_followed_by_the_next(monkeypatch):
    s, tried = _bar(monkeypatch, works=("00000B02",))
    assert seats.sit(s)["outcome"] == "seated" and tried == ["00000B03", "00000B04", "00000B02"]
    s, tried = _bar(monkeypatch, works=())
    assert seats.sit(s)["outcome"] == "no_free_seat" and len(tried) == seats.SEATS_TRIED
    s.world = SimpleNamespace(seats=lambda cell: [])
    assert seats.sit(s) == {**seats.sit(s), "outcome": "no_free_seat", "steps": 0}


def test_a_seat_below_the_balcony_is_hers_if_she_can_walk_down_to_it(monkeypatch):
    # vanilla_new_evil_039 and vanilla_new_good_015 came in above the sponsor's chair.
    s, tried = _bar(monkeypatch, near=[("00032A17", [10, 0, 5])])
    s.cur["pos"] = [300, 60, 300]
    assert seats.sit(s)["outcome"] == "no_free_seat" and not tried  # no map: only what is level with her
    door = SimpleNamespace(ref=0xB1)
    ways = {0: NoWay("cut_off", -300), 120: Way(((door, None),), 900, 80, 900, 900),
            240: Way((), 500, 500, 500, 500), 360: Way((), 620, 620, 620, 620)}
    monkeypatch.setattr(seats.ask, "way", lambda session, obs, cell, at: ways[at[0]])
    assert [row["ref"] for row in seats.free(s, "00032A17")] == ["00000B03", "00000B04"]
    assert seats.sit(s, "00032A17")["outcome"] == "seated" and tried == ["00000B03"]


def test_what_ends_the_walk_to_the_seat_is_told(monkeypatch):
    s, _ = _bar(monkeypatch)
    monkeypatch.setattr(vision, "approach", lambda *_: {"outcome": "hostile_near", "steps": 2, "frames": 9})
    assert seats.sit(s) == {"outcome": "hostile_near", "steps": 2, "frames": 9}


def test_beds_and_altars_are_no_seats():
    names = ("Chair", "Bed", "Bench", "Bedroll", "Sleeping Slab", "Altar", "A Battered Stool", "FURN")
    rows = [SimpleNamespace(name=n, pos=[0, 0, 0]) for n in names]
    atlas = SimpleNamespace(_by_type={"FURN": {0x2C1BE: rows}}, _describe=lambda r: r.name)
    assert world.World.seats(atlas, "0x0002C1BE") == ["Chair", "Bench", "A Battered Stool"]
    assert world.World.seats(atlas, "0x00000001") == []


def test_sit_is_an_action_of_its_own():
    assert _reply(type="sit") == {"type": "sit"}
    got = v3.validate_reply_v3({"action": {"type": "sit", "ref": "00032A17"}, "why": "he asks"},
                               clean=True, nearby_refs=["00032A17"])
    assert got["action"] == {"type": "sit", "ref": "00032A17"}


# ---- the words of a turn

def _reply(**action):
    return v3.validate_reply_v3({"action": action, "why": "aim lower"}, clean=True)["action"]


@pytest.mark.parametrize("asked,yaw,pitch", [
    ({"down_deg": 20}, 0, 20), ({"up_deg": 20}, 0, -20), ({"left_deg": 45}, -45, 0),
    ({"right_deg": 45, "up_deg": 5}, 45, -5), ({"yaw_deg": 10, "pitch_deg": 3}, 10, 3),
])
def test_a_turn_is_asked_for_by_its_direction(asked, yaw, pitch):
    got = _reply(type="look", **asked)
    assert got.get("yaw_deg") == yaw and got.get("pitch_deg") == pitch and not P.TURNS.keys() & got.keys()


def test_two_turns_the_same_way_round_are_a_mistake():
    with pytest.raises(P.ActionError, match="same way round"):
        _reply(type="look", right_deg=10, left_deg=20)
    with pytest.raises(P.ActionError):
        _reply(type="look", down_deg="far")


def test_what_happened_is_told_in_the_same_words():
    row = {"view": {"x": 1}, "pitch_deg": 12.0,
           "last": {"stop_reason": "completed", "asked_pitch_deg": 20, "got_pitch_deg": 12,
                    "asked_yaw_deg": -5, "got_yaw_deg": -5},
           "action": {"type": "look", "yaw_deg": -5, "pitch_deg": 20}}
    out = P.told(row)
    assert out["looking_down_deg"] == 12.0 and "pitch_deg" not in out
    assert out["last"] == {"stop_reason": "step_done", "asked_down_deg": 20, "got_down_deg": 12,
                           "asked_right_deg": -5, "got_right_deg": -5}
    assert out["action"] == {"type": "look", "right_deg": -5, "down_deg": 20}
    assert row["last"]["stop_reason"] == "completed"  # the record itself stays as it was
    assert P.told(None) is None and P.told({"stop_reason": "timeout"}) == {"stop_reason": "timeout"}


# ---- things that cannot be reached from here

def _hall():
    return navgrid.NavGrid(
        pts=[(0, 0, 0), (0, 200, 0), (200, 300, 0), (200, 480, 0), (0, 520, 0)],
        adj=[[1], [0, 2], [1, 3], [2, 4], [3]], z_tol=100)


def test_a_thing_behind_a_post_is_looked_at_from_the_other_side():
    sack = {"type": "CONT", "pos": [0, 330, 20]}
    path = skills._other_side(_hall(), [0, 200, 0], sack, [])
    assert path and path[-1] in ([200, 300, 0], [200, 480, 0], [0, 520, 0])
    assert not skills._other_side(_hall(), [0, 200, 0], dict(sack, type="NPC_"), [])
    assert skills._other_side(_hall(), [0, 200, 0], dict(sack, type="NPC_"), [], someone=True) == path
    assert skills._other_side(_hall(), [0, 200, 0], dict(sack, type="ACTI"), []) == path  # a painting
    beside = {"mode": 1, "target": {"ref": "0x00000B02", "form_type": 35}}
    assert skills._someone_before(beside, "00000B01") and not skills._someone_before(beside, "00000B02")
    beside["target"]["form_type"] = 24  # a door
    assert not skills._someone_before(beside, "00000B01")
    assert not skills._other_side(_hall(), [0, 200, 0], dict(sack, pos=[0, 330, -200]), [])  # another floor
    one_side = navgrid.NavGrid(pts=[(0, 0, 0), (0, 200, 0)], adj=[[1], [0]], z_tol=100)
    assert not skills._other_side(one_side, [0, 200, 0], sack, [])


def test_the_other_side_is_not_behind_the_wall_of_the_next_room():
    # The upper floor of Olav's Tap and Tack: Raynil's room, the hall and the room beside his.
    inn = navgrid.NavGrid(
        pts=[(504, 355, -136), (506, 234, -136), (563, 137, -134), (548, 40, -134),
             (415, 357, -135), (307, 357, -135), (303, 250, -136), (284, 138, -134)],
        adj=[[1, 4], [0, 2], [1, 3], [2], [0, 5], [4, 6], [5, 7], [6]], z_tol=100)
    journal = {"type": "BOOK", "pos": [416, 188, -123]}  # on the floor behind the drawers
    path = skills._other_side(inn, [479, 228, -137], journal, [])
    assert path and path[-1] == [563, 137, -134]


@pytest.mark.parametrize("goal,label", [
    ("own_life", "ready_for_a_hard_fight"), ("prepare_kvatch", "ready_for_kvatch"),
])
def test_after_kvatch_the_measures_are_for_any_hard_fight(monkeypatch, goal, label):
    from test_preparation import _obs, _report, _session
    s = _session(monkeypatch, _report(), opt=SimpleNamespace(goal=goal, career=None))
    assert label in preparation.view(s, _obs())


@pytest.mark.parametrize("quests", [True, False])
def test_with_the_level_almost_over_a_quest_goes_on_all_the_same(quests):
    # onward_try_036 kept away from the main quest for 280 decisions, to save two gains (AI-431).
    row = {"state": "building", "majors_left": 2, "counts": {}, "need": {"Endurance": 3}, "weapon": "Blade",
           "hold": True, "minors": 3}
    note = preparation._level_card(row, quests)["note"]
    assert ("A quest does not wait for it" in note) is quests and "fought all the same" in note
