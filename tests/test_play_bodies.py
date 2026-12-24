"""Aim at the middle of a body, and strike at the distance the game allows (AI-364)."""

import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import bodies, duel


def _archive(path, folder, box, packed=False):
    data = b"head\x03\x00\x00\x00BBX" + struct.pack("<6f", *box)
    names, files = b"skeleton.nif\0", struct.pack("<QII", 0, len(data), 0)
    name = folder.encode() + b"\0"
    body = 36 + 16
    at = body + 1 + len(name) + 16 + len(names)
    files = struct.pack("<QII", 0, len(data), at)
    path.write_bytes(struct.pack("<4s8I", b"BSA\x00", 103, 36, 3, 1, 1, len(name), len(names), 0)
                     + struct.pack("<QII", 0, 1, 0) + bytes([len(name)]) + name + files + names + data)


def test_the_body_box_is_read_from_the_mesh_archive(tmp_path):
    path = tmp_path / bodies.ARCHIVE
    _archive(path, r"meshes\creatures\imp", (0.0, -5.0, 160.0, 32.0, 32.0, 160.0))
    assert bodies.boxes(path) == {r"meshes\creatures\imp": (160.0, 37.0)}
    path.write_bytes(b"no archive" * 9)
    with pytest.raises(ValueError):
        bodies.boxes(path)


MASTER = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Data\Oblivion.esm")


@pytest.mark.skipif(not MASTER.with_name(bodies.ARCHIVE).is_file(), reason="needs the game")
def test_the_games_own_creatures():
    known = bodies.load(MASTER)
    assert known["00046698"] == (80.0, 16.0)  # an Imp hovers, and is short
    assert known["000CD335"] == (20.0, 56.0)  # a Rat is low and long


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
