"""Statues that a handle turns. The angles are those of Fort Bulwark, as Veyra's saves had them."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vibqa.play import protocol as P
from vibqa.play import skills, turning, vision
from vibqa.rt_play import moves

SCRIPT = """scn ND05Statue04Script
short done
short Active
Begin OnActivate
if ( IsActionRef Player == 1 )
return
else
set Active to 1 ; it starts
endif
End
Begin GameMode
if ( Active == 1 )
  set timer to {seconds}
  set Active to 2
elseif ( Active == 2 )
  rotate z, {speed}
  if ( Timer <= 0 )
    set ZAngle to GetAngle z
  else
    set timer to ( timer - GetSecondsPassed )
  endif
endif
if ( done == 0 )
  if ( ZAngle > {low} )
    if ( ZAngle < {high} )
      SetAngle z {goal}
      set done to 1
    endif
  endif
endif
End"""
STATUES = {
    "01001442": turning.Statue("01001447", 0.0, 180.0, 10.0, 180.0, 170.0, 190.0),
    "0100143F": turning.Statue("01001446", 90.0, 45.0, 4.5, 270.0, 260.0, 280.0),
    "01001441": turning.Statue("01001445", -180.0, -90.0, 9.0, 360.0, 350.0, 370.0),
    "01001440": turning.Statue("01001444", 0.0, -270.0, 9.0, 90.0, 80.0, 100.0),
}
KEY = f"key_down 0x{P.KEY_DIK['activate']:02X}"


class _Hall:
    """She stands before a handle. Each step takes its time, and an activation goes to `turning`."""

    def __init__(self, handle, angles=None, foe_at=None):
        self.statues, self.seq, self.pulls, self.foe_at = STATUES, 0, [], foe_at
        self.saved_journal = SimpleNamespace(angles=angles or {})
        self.cur = {"mode": 1, "hp": 100.0, "world_frame": 1000, "nearby": [],
                    "target": {"ref": f"0x{handle}"}}
        turning.learn(self)

    def step(self, turn, phase):
        text, before = turn.text(), self.cur
        frames = 180 if KEY in text else 60
        if KEY in text:
            self.pulls.append(before["world_frame"])
        self.cur = {**before, "world_frame": before["world_frame"] + frames, "frames_run": frames}
        if self.foe_at == len(self.pulls):
            self.cur["hp"] = before["hp"] - 5
        turning.observe(self, before, text)
        return self.cur


@pytest.mark.parametrize("low, high, turned", [
    (80, 100, (-270.0, 9.0, 90.0, 80.0, 100.0)), (350, 370, (-270.0, 9.0, 90.0, 350.0, 370.0))])
def test_the_script_says_how_far_a_pull_turns_and_what_is_right(low, high, turned):
    text = SCRIPT.format(seconds=9, speed=-30, low=low, high=high, goal=90)
    assert turning._turns(text) == turned
    assert turning._turns(text.replace("SetAngle z 90", "")) is None  # no angle is right


@pytest.mark.parametrize("handle, start, now", [
    ("01001442", 1, 1), ("0100143F", 4, 0), ("01001441", 2, 2), ("01001440", 1, 3)])
def test_the_save_says_how_many_pulls_are_left(handle, start, now):
    """Veyra had counted 1, 4, 3 and 1 pulls. Earlier sessions had pulled too."""
    assert turning.left(_Hall(handle), handle) == start  # nothing has moved: not in the save
    angles = {0x01001444: 179.2, 0x01001445: 179.3, 0x01001446: 270.0, 0x01001447: 0.5}
    assert turning.left(_Hall(handle, angles), handle) == now


def test_one_use_makes_all_the_pulls_and_each_waits_for_the_one_before():
    hall = _Hall("01001440", {0x01001444: 179.2})
    hall.cur["nearby"] = [{"ref": "0x01001458", "ft": 24, "pos": [0, 0, 0]}]
    hall.cur["pos"], hall.stuck_targets = [0.0, 0.0, 0.0], {"01001458": 3, "00000AAA": 1}
    out = turning.work(hall, "01001440")
    assert (out["outcome"], out["pulls"], out["pulls_left"]) == (turning.OVER, 3, 0)
    assert hall.stuck_targets == {"00000AAA": 1}  # walks that failed before the wall opened prove nothing
    assert all(b - a >= 9 * P.SHIM_FPS for a, b in zip(hall.pulls, hall.pulls[1:], strict=False))
    assert turning.work(hall, "01001440")["outcome"] == turning.RIGHT and len(hall.pulls) == 3


def test_a_pull_while_the_statue_still_turns_does_not_count():
    hall = _Hall("01001441")
    before = hall.cur
    turning.observe(hall, before, KEY)
    turning.observe(hall, {**before, "world_frame": 1000 + 5 * P.SHIM_FPS}, KEY)
    assert turning.left(hall, "01001441") == 1
    turning.observe(hall, {**before, "world_frame": 1000 + 10 * P.SHIM_FPS}, KEY)
    assert turning.left(hall, "01001441") == 0


def test_a_blow_stops_her_and_she_goes_on_later():
    hall = _Hall("0100143F", foe_at=2)
    out = turning.work(hall, "0100143F")
    assert (out["outcome"], out["pulls"], out["pulls_left"]) == ("interrupted", 2, 2)
    hall.foe_at = None
    assert turning.work(hall, "0100143F")["pulls"] == 2


def test_without_a_save_or_for_any_other_thing_nothing_is_said():
    hall = _Hall("01001442")
    assert turning.left(hall, "00001234") is None and turning.note(hall, "00001234") == {}
    assert turning.note(hall, None) == {}
    fresh = SimpleNamespace(statues=STATUES, cur=hall.cur, saved_journal=None)
    turning.learn(fresh)
    assert turning.left(fresh, "01001442") is None
    assert turning.left(SimpleNamespace(cur=hall.cur), "01001442") is None


def test_the_rows_name_what_is_left_and_offer_only_that():
    hall = _Hall("0100143F", {0x01001446: 270.0})
    assert turning.note(hall, "01001440") == {"pulls_left": 1}
    assert turning.note(hall, "0100143F") == {"pulls_left": 0, "used": True}
    assert turning.note(hall, "01001444") == {"stands_right": False, "turned_by": "01001440"}
    assert skills._target_ref(hall.cur) == "0100143F"
    row = {"ref": "01001440", "type": "ACTI", "name": "Turn Handle", "dist": 300}
    assert moves.TURNS
    texts = {n: [m.text for m in moves._thing(row | turning.note(hall, ref), None)] for n, ref in (
        ("left", "01001440"), ("done", "0100143F"), ("statue", "01001444"))}
    assert texts["left"][0].endswith(moves.TURNS) and texts["done"] == texts["statue"] == []


def test_a_search_from_another_room_tells_the_four_handles_apart(monkeypatch):
    """All four are called "Turn Handle", as the levers of three drawbridges are (batch1_neutral_185)."""
    hall = _Hall("0100143F", {0x01001446: 270.0})
    hall.cur["cell_id"], hall.world = "0x01000FD6", None
    hits = [{"i": 0, "name": "Turn Handle", "type": "ACTI", "static": True, "cell": "01001432", "ref": ref,
             "can_approach": True, "leg_dist": 900, "leg_bearing": 0}
            for ref in ("0100143F", "01001440", "01001035")]
    monkeypatch.setattr(vision, "_survey", lambda *_: hits)
    monkeypatch.setattr(vision.ask, "atlas", lambda *_: None)
    rows = vision.compact(vision.survey(hall, "Turn Handle"))
    left = {row.get("ref"): row.get("pulls_left") for row in rows}
    assert left == {"0100143F": 0, "01001440": 1, None: None}
