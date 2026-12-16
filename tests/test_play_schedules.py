"""A schedule gives places and times to investigate without claiming an unloaded actor is present."""

import struct
from types import SimpleNamespace

from tests.test_play_world import _cell, _full, _group, _placed, _rec, _sub
from vibqa.play import vision, world


def _package(ref, kind, location, start, hours, weekday=-1, condition=False):
    return _rec(
        b"PACK", ref, _sub(b"PLDT", struct.pack("<iIi", kind, location, 100))
        + _sub(b"PSDT", struct.pack("<bbBbi", -1, weekday, 0, start, hours))
        + (_sub(b"CTDA", bytes(24)) if condition else b""),
    )


def test_daily_cell_and_reference_schedules_are_conditional_leads(tmp_path):
    path = tmp_path / "Schedule.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", _rec(b"NPC_", 51, _full("Mira Vale")
                 + b"".join(_sub(b"PKID", struct.pack("<I", v)) for v in range(101, 107))))
        + _group(0, b"PACK", _package(101, 1, 30, 8, 6), _package(102, 0, 60, 22, 5, condition=True),
                 _package(103, 1, 31, 11, 5, weekday=0), _package(104, 4, 31, 2, 3),
                 _package(105, 1, 32, 24, 4), _package(106, 0, 900, 10, 1))
        + _group(0, b"CELL", _cell(30, "Old Inn", _placed(88, 51, (1, 2, 3), kind=b"ACHR")),
                 _cell(31, "Other"), _cell(32, "Port", _placed(60, 15, (10, 20, 0))))
    )
    for _ in range(2):
        atlas = world.load(path, tmp_path)
        sample = SimpleNamespace(world=atlas, cur={"game_hour": 1.2})
        leads = vision.schedule_hint(sample, "path to living Mira")
        assert leads["name"] == "Mira Vale"
        first, second = leads["possible_places"]
        assert first["place"] == "Port" and first["hours"] == "22:00-03:00"
        assert first["conditional"] and "ref" not in first and "dead" not in first
        assert second["place"] == "Old Inn" and second["hours"] == "08:00-14:00"
        assert not vision.schedule_hint(sample, "Mira")
        assert not vision.schedule_hint(sample, "living")
        assert not vision.schedule_hint(sample, "living Mira Wrong")
        sample.cur = {"game_hour": 8.0}
        assert vision.schedule_hint(sample, "living Mira Vale")["possible_places"][0]["place"] == "Old Inn"


def test_package_prerequisites_filter_only_known_direct_stage_conflicts():
    cells = {n: world._Cell(place, None, None) for n, place in enumerate(["", "Home", "Farm", "Inn"])}
    inn = world._Record(99, 1, "NPC_", "Mira Vale", (0, 0, 0))
    other = inn._replace(ref=100, name="Mira Brook")
    schedules = {"00000063": [(8, 12, 2, True, [(9, 3, 100)]), (8, 12, 3, True, [(9, 4, 60)])]}
    atlas = world.World(cells, {}, [inn, other], schedules=schedules)
    assert not atlas.schedule("Mira", 10)

    def places(stages):
        return [r["place"] for r in atlas.schedule("Mira Vale", 10, stages)["possible_places"]]

    assert places({}) == ["Farm", "Inn"]
    assert places({9: 0}) == ["Inn"]
    assert places({9: 100}) == ["Farm"]
    assert places({9: False}) == ["Farm", "Inn"]
    uncertain = atlas.schedule("Mira Vale", 10, {}, frozenset({9}))
    assert [h["place"] for h in uncertain["possible_places"]] == ["Inn", "Farm"]


def test_disjunctive_or_variable_conditions_do_not_rule_out_destinations():
    def stage(op, function=58):
        return struct.pack("<B3xfIIII", op, 100, function, 9, 0, 0)

    assert world._required_stages([(b"CTDA", stage(96))]) == [(9, 3, 100)]
    for bad in (stage(97), stage(100), stage(96, 59), b"short"):
        assert not world._required_stages([(b"CTDA", bad)])
    assert not world._required_stages([(b"CTDA", stage(1)), (b"CTDA", stage(96))])
