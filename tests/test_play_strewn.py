"""AI-488: a body that came apart is searched over the floor it lies strewn on."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import loot, skills
from vibqa.play import protocol as P

BODY = 0x35DE3
MID = [100.0, 0.0, 20.0]


class _Hall:
    """A floor at height 0, pieces of a body on it, and a rock over their middle that nobody gets onto."""

    def __init__(self, pieces, rock=60.0, rad=222.0):
        self.pieces, self.rock, self.seq, self.kinds = pieces, rock, 0, []
        self.cur = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "mode": 1, "hp": 100.0, "nearby": [
            {"ref": f"0x{BODY:08X}", "base": "0x00035DA9", "ft": 36, "pos": [*pieces[0], 0.0], "mid": MID,
             "rad": rad, "dead": 1, "hostile": 0}]}

    def _under(self):
        pitch, yaw = self.cur["rot"]
        if pitch <= 0.02:
            return None
        far = skills.EYE_HEIGHT / math.tan(pitch)
        if math.hypot(far, skills.EYE_HEIGHT) > skills.PICK_DIST:
            return None
        x, y = self.cur["pos"][0] + far * math.sin(yaw), self.cur["pos"][1] + far * math.cos(yaw)
        if math.dist((x, y), MID[:2]) < self.rock:
            return {"ref": "0x000B12BE"}
        return {"ref": f"0x{BODY:08X}"} if any(math.dist((x, y), p) < 12.0 for p in self.pieces) else None

    def step(self, turn, kind):
        self.kinds.append(kind)
        start, ran = self.cur.get("target"), 0
        for frame in range(turn.frames):
            ran += 1
            for line in turn.lines:
                at, what, *rest = line.split()
                if int(at) != frame:
                    continue
                if what == "mouse_move":
                    self.cur["rot"][1] += int(rest[0]) / P.COUNTS_PER_RAD
                    self.cur["rot"][0] += int(rest[1]) / P.COUNTS_PER_RAD
            if any("key_down" in line for line in turn.lines):
                yaw, (x, y, z) = self.cur["rot"][1], self.cur["pos"]
                x, y = x + 5.0 * math.sin(yaw), y + 5.0 * math.cos(yaw)
                if math.dist((x, y), MID[:2]) >= self.rock:
                    self.cur["pos"] = [x, y, z]
            self.cur["target"] = self._under()
            if turn.stop_on_target and self.cur["target"] and self.cur["target"] != start:
                break
        self.cur["frames_run"] = ran
        return self.cur


def _travel(session, pos, **_):
    """It goes round the rock and stops 110 units off."""
    x, y = pos[0] - MID[0], pos[1] - MID[1]
    d = math.hypot(x, y)
    ux, uy = (x / d, y / d) if d else (-1.0, 0.0)
    session.cur["pos"] = [pos[0] + 110.0 * ux, pos[1] + 110.0 * uy, 0.0]
    return {"outcome": "arrived", "steps": 1, "frames": 10}


@pytest.mark.parametrize("pieces", [
    [(226.0, -32.0)],  # Kastav's arm, where the game says that he is
    [(100.0, 10.0), (100.0, 190.0)],  # that one is under the rock, another lies on the far side
])
def test_a_piece_of_it_is_found_beside_the_rock(monkeypatch, pieces):
    monkeypatch.setattr(skills, "travel", _travel)
    hall = _Hall(pieces)
    out = skills.rummage(hall, f"{BODY:08X}")
    assert out["outcome"] == "arrived" and skills._target_ref(hall.cur) == f"{BODY:08X}"


def test_nothing_to_find_ends_with_a_level_view(monkeypatch):
    monkeypatch.setattr(skills, "travel", _travel)
    hall = _Hall([(100.0, 0.0)])
    assert skills.rummage(hall, f"{BODY:08X}")["outcome"] == "arrived_no_target"
    assert abs(P.pitch_deg_of(hall.cur)) < 1.0 and hall.kinds[-1] == "level"


def test_an_enemy_ends_it(monkeypatch):
    monkeypatch.setattr(skills, "travel", lambda s, pos, **_: {
        "outcome": "hostile_near", "steps": 2, "frames": 20, "hostile": "000000AA"})
    out = skills.rummage(_Hall([(226.0, -32.0)]), f"{BODY:08X}")
    assert (out["outcome"], out["hostile"], out["steps"]) == ("hostile_near", "000000AA", 2)


def test_what_is_left_of_a_wisp_is_smaller_than_its_glow(monkeypatch):
    """AI-740: the middle of the glow was in reach, and the drops on the floor below it were not."""
    monkeypatch.setattr(skills, "travel", _travel)
    wisp = _Hall([(160.0, 60.0)], rock=0.0, rad=95.0)
    assert skills.rummage(wisp, f"{BODY:08X}")["outcome"] == "arrived"
    gone = _Hall([(900.0, 900.0)], rock=0.0, rad=95.0)
    gone.cur["nearby"][0]["pos"] = [100.0, 40.0, 0.0]
    assert skills.rummage(gone, f"{BODY:08X}")["outcome"] == "arrived_no_target"
    assert gone.kinds.count("rummage") < 60  # two places to stand, not six
    alive = _Hall([(160.0, 60.0)], rad=95.0)
    alive.cur["nearby"][0]["dead"] = 0
    assert skills.rummage(alive, f"{BODY:08X}")["outcome"] == "arrived_no_target" and not alive.kinds


@pytest.mark.parametrize("outcome", ["arrived", "stuck"])
def test_a_body_up_on_a_wall_is_not_looked_for_on_the_ground(monkeypatch, outcome):
    """batch1_neutral_115: 277 units above her, and she looked in four places for 36 seconds (AI-904)."""
    monkeypatch.setattr(skills, "travel", lambda s, pos, **_: (
        {"outcome": "stuck", "steps": 9, "frames": 90} if pos[2] > 200.0 and outcome == "stuck"
        else _travel(s, pos)))
    hall = _Hall([(226.0, -32.0)], rock=0.0, rad=337.0)
    hall.cur["nearby"][0] |= {"pos": [226.0, -32.0, 277.0], "mid": [100.0, 0.0, 70.0]}
    assert skills.rummage(hall, f"{BODY:08X}")["outcome"] == "arrived_no_target"
    assert "rummage" not in hall.kinds


def test_a_body_she_names_is_walked_to_from_anywhere():
    # shara_after_061 stood by the gate, 1,700 units from the body with its key, and was told: nothing here.
    session = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "mode": 1, "nearby": [
        {"ref": f"0x{BODY:08X}", "base": "0x1", "ft": 36, "pos": [1700.0, 0.0, 0.0], "dead": 1}]})
    session._stash = {}
    session.world = None
    assert [r["ref"] for r in loot.places(session, f"{BODY:08X}")] == [f"{BODY:08X}"]


def test_a_body_that_slid_from_its_glow_lies_on_the_far_rim():
    """AI-740: the two wisps of batch1_good_054, by the numbers in its record."""
    near = {"point": [111690.5, 139254.9, 21481.1], "mid": [112073.1, 139531.5, 21404.7], "rad": 515.7,
            "dead": True}
    far = {"point": [108480.0, 139928.4, 22149.3], "mid": [110705.3, 142246.8, 21085.7], "rad": 3452.3,
           "dead": True}
    assert [round(v) for v in skills.slid(near)] == [112456, 139808, 21328]
    assert [round(v) for v in skills.slid(far)] == [112931, 144565, 20022]
    assert skills.slid({**near, "dead": False}) is None and skills.slid(None) is None
    assert skills.slid({**near, "mid": near["point"]}) is None  # pieces on all sides
    assert skills.slid({**near, "rad": 95.0}) is None  # it did not go anywhere


def test_she_goes_to_where_it_slid_first(monkeypatch):
    went = []

    def travel(session, pos, **_):
        went.append(list(pos))
        row = session.cur["nearby"][0]
        if len(went) == 1:  # it slid on while she was on her way
            row.update(mid=[500.0, 0.0, 0.0], rad=520.0)
        if len(went) == 2:
            session.cur["target"] = {"ref": row["ref"]}
        return {"outcome": "stuck" if len(went) == 1 else "arrived", "steps": 1, "frames": 10}

    monkeypatch.setattr(skills, "travel", travel)
    wisp = _Hall([(0.0, 0.0)], rock=0.0, rad=320.0)
    wisp.cur["nearby"][0].update(pos=[0.0, 0.0, 0.0], mid=[300.0, 0.0, 0.0])
    assert skills.rummage(wisp, f"{BODY:08X}")["outcome"] == "arrived"
    assert went == [[600.0, 0.0, 0.0], [1000.0, 0.0, 0.0]]
