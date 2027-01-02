"""Aim at the middle of a body, and strike at the distance the game allows (AI-364)."""

import math
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import bodies, duel, nif, skills
from vibqa.play import protocol as P


def _archive(path, folder, box, packed=False):
    data = b"head\x03\x00\x00\x00BBX" + struct.pack("<6f", *box)
    names, files = b"skeleton.nif\0", struct.pack("<QII", 0, len(data), 0)
    name = folder.encode() + b"\0"
    body = 36 + 16
    at = body + 1 + len(name) + 16 + len(names)
    files = struct.pack("<QII", 0, len(data), at)
    path.write_bytes(struct.pack("<4s8I", b"BSA\x00", 103, 36, 3, 1, 1, len(name), len(names), 0)
                     + struct.pack("<QII", 0, 1, 0) + bytes([len(name)]) + name + files + names + data)


def test_the_body_box_is_read_from_every_mesh_archive(tmp_path):
    main, isles = (tmp_path / name for name in nif.ARCHIVES)
    _archive(main, r"meshes\creatures\imp", (0.0, -5.0, 160.0, 32.0, 32.0, 160.0))
    assert bodies.boxes(tmp_path) == {r"meshes\creatures\imp": (160.0, 37.0)}
    other = tmp_path / "with_the_isles"
    other.mkdir()
    (other / main.name).write_bytes(b"no archive" * 9)
    _archive(other / isles.name, r"meshes\creatures\elytra", (0.0, 0.0, 44.8, 40.0, 73.4, 44.8))
    assert bodies.boxes(other) == {r"meshes\creatures\elytra": (pytest.approx(44.8), pytest.approx(73.4))}


MASTER = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Data\Oblivion.esm")


@pytest.mark.skipif(not MASTER.with_name(nif.ARCHIVES[0]).is_file(), reason="needs the game")
def test_the_games_own_creatures():
    known = bodies.load(MASTER)
    assert known["00046698"] == (80.0, 16.0)  # an Imp hovers, and is short
    assert known["000CD335"] == (20.0, 56.0)  # a Rat is low and long


@pytest.mark.skipif(not MASTER.with_name(nif.ARCHIVES[1]).is_file(), reason="needs the Shivering Isles")
def test_a_short_blade_reaches_an_elytra_from_where_their_bodies_touch():
    """batch1_neutral_189, step 716: 155 apart it ran on at the Elytra with Goldbrand for seconds, as the blow
    was held to end at 112. Of 1,364 blows that hit an Elytra, 550 came from farther away than assumed."""
    s = SimpleNamespace(bodies={"E": bodies.boxes(MASTER.parent)[r"meshes\creatures\elytra"]})
    s.bodies["0000000E"] = s.bodies.pop("E")
    assert 155 < bodies.strike(s, 0.6, "0000000E") < 180


def test_an_imp_is_aimed_at_its_middle_and_a_person_as_before():
    s = SimpleNamespace(bodies={"00046698": (80.0, 16.0)})
    assert bodies.middle(s, {"base": "0x00046698"}, 45.0) == 80.0
    assert bodies.middle(s, {"base": "0x00000007"}, 90.0) == 90.0
    assert bodies.middle(SimpleNamespace(), {"base": "0x00046698"}, 45.0) == 45.0


def test_reach_agrees_with_the_blows_that_were_recorded():
    s = SimpleNamespace(bodies={"00046698": (80.0, 16.0)})
    dagger, sword = bodies.strike(s, 0.6, "0003DB34"), bodies.strike(s, 1.0, "0003DC25")
    # nat_01_zk with a dagger, nat_01_zf with a sword, both on bandits.
    assert max(113, 103, 104, 110, 106, 102) <= dagger + 3 and dagger < min(120, 121, 128, 143)
    assert max(152, 155, 168) <= sword + 6 and sword < min(175, 176, 183)
    assert bodies.strike(s, 0.6, "00046698") < dagger


@pytest.mark.parametrize("act,d,arm,clear,expected", [
    (duel.ACT_RECOIL, 65, 0.6, True, True), (duel.ACT_STAGGER, 120, 0.6, True, True),
    (duel.ACT_RECOIL, 40, 0.6, True, False),  # still against us
    (duel.ACT_RECOIL, 65, 1.0, True, False),  # a longsword reaches it where it lands
    (duel.ACT_FOLLOW, 65, 0.6, True, False), (duel.ACT_RECOIL, 65, 0.6, False, False)])
def test_a_short_weapon_runs_with_a_foe_thrown_back(act, d, arm, clear, expected):
    foe = SimpleNamespace(act=act, d=d, b=0.0)
    assert duel.run_with(foe, arm, faced=True, clear=clear) is expected
    assert not duel.run_with(foe, arm, faced=False, clear=clear)


@pytest.mark.parametrize("act,d,idle,practice,arm,expected", [
    (duel.ACT_FOLLOW, 90, 0, True, 0.6, True),  # it has just struck: at once
    (duel.ACT_NONE, 90, 4, True, 0.6, False), (duel.ACT_NONE, 90, 12, True, 0.6, True),
    (duel.ACT_FOLLOW, 107, 0, True, 0.6, False),  # out of reach
    (duel.ACT_ATTACK, 90, 40, True, 0.6, False),  # its blow comes: the shield stays up
    (duel.ACT_BLOCK, 90, 40, True, 0.6, False),
    (duel.ACT_FOLLOW, 90, 40, False, 1.0, False),  # a real fight with the sword is as before
    (duel.ACT_FOLLOW, 90, 0, True, 1.0, True),
])
def test_in_practice_a_foe_in_reach_is_struck_without_waiting_for_it_to_reel(
        act, d, idle, practice, arm, expected):
    s = SimpleNamespace(_practice_fight=practice)
    foe = SimpleNamespace(act=act, d=d, b=0.0, reach=duel.Reach(ours=110.0, slack=0.0, floor=110.0))
    assert duel.jab(s, foe, arm, clear=True, faced=True, idle=idle) is expected
    assert not duel.jab(s, foe, arm, clear=False, faced=True, idle=idle)


def test_the_camera_is_as_high_as_the_race_and_sex(monkeypatch, tmp_path):
    master = tmp_path / "Oblivion.esm"
    master.write_bytes(b"")
    monkeypatch.setattr(bodies, "_heights", lambda *a: {"000191C0": (1.045, 1.06), "000223C8": (0.9, 1.0)})
    assert bodies.eyes(master, "000191C0", "female") == 121.5
    assert bodies.eyes(master, "000223C8", "male") == 103.1
    assert bodies.eyes(master, "000191C0", None) is None  # not known: the usual height
    assert bodies.eyes(master, "00000001", "male") is None  # a race of a mod
    assert bodies.eyes(tmp_path / "no", "000191C0", "male") is None


@pytest.mark.skipif(not MASTER.is_file(), reason="needs the game")
def test_the_races_of_the_game_have_their_heights():
    assert bodies.eyes(MASTER, "000191C0", "female") == 121.5


class _Table:
    """A strawberry on a table beside a bowl, and a camera at a height of its own (AI-550)."""

    def __init__(self, camera, eye=None, clear=True):
        self.camera, self.clear, self.seq, self.new_game, self.kinds = camera, clear, 1, True, []
        self.cur = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "mode": 1, "nearby": [
            {"ref": "0x00000010", "base": "0x1", "ft": 25, "pos": [0.0, 80.0, 60.0],
             "mid": [0.0, 80.0, 60.0], "rad": 4.0}]}
        if eye:
            self.cur["eye"] = eye

    def step(self, action, phase):
        self.kinds.append(action["type"])
        rot = self.cur["rot"]
        rot[0] += math.radians(action.get("pitch_deg", 0.0))
        rot[1] += math.radians(action.get("yaw_deg", 0.0))
        x, z = math.tan(rot[1]) * 80, self.camera - math.tan(rot[0]) * 80
        hit = self.clear and abs(x) < 4 and abs(z - 60) < 4
        self.cur["target"] = {"ref": "0x00000010" if hit else "0x00000011"}
        return self.cur


def _reach(table):
    return skills._aim(table, "00000010", table.cur, 0, 0, lambda outcome, **kw: outcome)


def test_a_small_thing_is_aimed_at_from_the_real_eyes(monkeypatch):
    # rt_shara_07 looked 0.06 degrees past a cup by its own reckoning. The game had something 4.6 degrees
    # higher under the crosshair. It got 4 of 12 things off the tables of the guild in Anvil.
    monkeypatch.setattr(P, "compile_action", lambda action, seq: action)
    known, guessed = _Table(121.5, eye=121.5), _Table(121.5)
    assert _reach(known) == "arrived" and len(known.kinds) <= 3
    _reach(guessed)
    assert len(guessed.kinds) > len(known.kinds)


def test_in_passing_it_does_not_search_for_what_lies_behind_something(monkeypatch):
    monkeypatch.setattr(P, "compile_action", lambda action, seq: action)
    table, passing = _Table(121.5, eye=121.5, clear=False), _Table(121.5, eye=121.5, clear=False)
    passing.in_passing = True
    assert _reach(table) == _reach(passing) == "arrived_no_target"
    assert len(passing.kinds) < len(table.kinds) and len(passing.kinds) <= 10
