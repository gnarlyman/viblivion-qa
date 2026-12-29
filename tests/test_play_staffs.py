"""AI-496: staffs that hurt at a distance, what is left in them, and what the model is told."""

import struct
from types import SimpleNamespace

from test_play_quest_spots import _group, _rec, _sub

from vibqa.play import staffs
from vibqa.play.ui import holdings

BOLT, CALM, SWORD = 0x100, 0x101, 0x102


def _enchantment(form, cost, *effects):
    rows = [_sub(b"ENIT", struct.pack("<4I", 2, 0, cost, 0))]
    rows += [_sub(b"EFIT", struct.pack("<4s5I", code, size, area, seconds, reach, 0))
             for code, size, area, seconds, reach in effects]
    return _rec(b"ENCH", form, *rows)


def _weapon(form, name, kind, spell, charge):
    data = struct.pack("<IffIIIfH", kind, 1.0, 1.0, 0, 50, 100, 10.0, 0)
    return _rec(b"WEAP", form, _sub(b"FULL", name.encode() + b"\0"), _sub(b"DATA", data),
                _sub(b"ENAM", struct.pack("<I", spell)), _sub(b"ANAM", struct.pack("<H", charge)))


def _known(tmp_path):
    path = tmp_path / "a.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"ENCH", 0, _enchantment(0x200, 65, (b"SHDG", 40, 0, 0, 2)),
                 _enchantment(0x201, 30, (b"CALM", 5, 0, 20, 2)),
                 _enchantment(0x202, 10, (b"FIDG", 5, 10, 3, 1)),  # a blade's, on touch
                 _enchantment(0x203, 50, (b"FIDG", 10, 15, 3, 2), (b"DGHE", 5, 0, 1, 2)))
        + _group(b"WEAP", 0, _weapon(BOLT, "Staff of Lightning", 4, 0x200, 1600),
                 _weapon(CALM, "Staff of Calm", 4, 0x201, 900), _weapon(SWORD, "Fire Sword", 0, 0x202, 900),
                 _weapon(0x103, "Staff of Fire", 4, 0x203, 500)))
    return staffs.load(path)


def _session(known, *items):
    rows = [{"id": f"0x{form:08X}", "count": 1, "equipped": held} for form, held in items]
    return SimpleNamespace(staffs=known, _stash={}, cur={"possessions": {"items": rows}})


def test_only_a_staff_that_hurts_from_afar(tmp_path):
    known = _known(tmp_path)
    assert {s.name: s[2:] for s in known.values()} == {
        "Staff of Lightning": (40, "shock", 0, 24, 65, 1600),  # 1600 / 65
        "Staff of Fire": (35, "fire", 15, 10, 50, 500)}  # 10 for three seconds, and 5


def test_the_shots_are_counted_and_kept_with_the_save(tmp_path):
    s = _session(_known(tmp_path), (BOLT, False), (SWORD, True))
    staff, left, held = staffs.carried(s)[0]
    assert (left, held) == (24, False)
    staffs.fired(s, staff, 10)
    assert staffs.carried(s)[0][1] == 14 and s._stash == {"staff_shots": {"00000100": 10}}
    staffs.fired(s, staff, 99)
    assert staffs.carried(s) == []  # empty: nothing to fight with


def test_the_list_of_weapons_names_a_staff_in_hand(tmp_path):
    # life_01_044 was told "nothing: you fight bare-handed" and changed it for the axe.
    def told(held):
        view = {"gear_priorities": {"1_weapon": {"wielding": "nothing: you fight bare-handed"}}}
        staffs.annotate(_session(_known(tmp_path), (BOLT, held)), view)
        return view["gear_priorities"]["1_weapon"]

    text = "Staff of Lightning: 40 shock damage a shot from a distance, 24 shots left"
    assert told(True)["wielding"] == text and "carried_staffs" not in told(True)
    assert told(False)["wielding"].startswith("nothing") and told(False)["carried_staffs"] == [text]
    assert "keeps away" in told(True)["staff_use"]


def test_without_a_staff_nothing_is_added(tmp_path):
    for s in (SimpleNamespace(), _session(_known(tmp_path), (SWORD, True)), _session(None, (BOLT, True))):
        view = {"gear_priorities": {"1_weapon": {"wielding": "Fire Sword"}}}
        staffs.annotate(s, view)
        assert view == {"gear_priorities": {"1_weapon": {"wielding": "Fire Sword"}}}
    staffs.annotate(_session(_known(tmp_path), (BOLT, True)), {})


def _kept(session):
    """Staffs that have a use, by what is left in them or by a soul that is worth it."""
    shoot, dry = holdings._staffs(session)
    return shoot | dry


def test_the_save_tells_what_somebody_else_has_left_in_it(tmp_path):
    """Mankar Camoran's Staff had 9 of 5,000 left when Veyra took it, and 19 are a shot (AI-900)."""
    s = _session(_known(tmp_path), (BOLT, True))
    s.saved_charge = {"00000100": 200.0}
    staff, left, _ = staffs.carried(s)[0]
    assert left == 3 and _kept(s) == {"00000100"}  # 200 / 65
    staffs.fired(s, staff)
    assert staffs.carried(s)[0][1] == 2 and s.saved_charge == {"00000100": 135.0}
    s.saved_charge = {"00000100": 64.0}
    assert staffs.carried(s) == [] and _kept(s) == set()
    s.saved_charge, s.cur["possessions"]["items"][0]["equipped"] = {"00000100": 135.0}, False
    assert staffs.carried(s) and _kept(s) == set()  # two shots: not worth carrying
