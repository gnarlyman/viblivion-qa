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
        assert any(row.endswith("Old Inn") for row in vision.routine(sample, "living Mira Vale"))
        assert vision.routine(sample, "Mira") is None


def test_conditional_lead_names_the_unconditional_place_to_try_next():
    # AI-251 v16o: Orgnolf's conditional Great Hall entry came before his unconditional Private Quarters.
    cells = {n: world._Cell(place, None, None) for n, place in enumerate(["", "Quarters", "Hall"])}
    person = world._Record(99, 1, "NPC_", "Orgnolf Hairy-Legs", (0, 0, 0))
    schedules = {"00000063": [(6, 18, 2, True, []), (6, 18, 1, False, [])]}
    atlas = world.World(cells, {}, [person], schedules=schedules)
    leads = atlas.schedule("Orgnolf Hairy-Legs", 15)
    assert leads["possible_places"][0]["place"] == "Hall"
    assert leads["if_not_found"]["place"] == "Quarters" and not leads["if_not_found"]["conditional"]
    plain = world.World(cells, {}, [person], schedules={"00000063": [(6, 18, 1, False, [])]})
    assert "if_not_found" not in plain.schedule("Orgnolf Hairy-Legs", 15)


def test_off_hours_say_wait_for_the_next_window_instead_of_searching():
    # AI-257: both models searched for Orgnolf room to room at night, when no routine placed him anywhere.
    cells = {n: world._Cell(place, None, None) for n, place in enumerate(["", "Quarters", "Hall", "Town"])}
    person = world._Record(99, 1, "NPC_", "Orgnolf Hairy-Legs", (0, 0, 0))
    schedules = {"00000063": [(6, 18, 2, True, []), (6, 18, 1, False, []), (16, 4, 3, True, [])]}
    atlas = world.World(cells, {}, [person], schedules=schedules)
    night = atlas.schedule("Orgnolf Hairy-Legs", 1.5)
    assert night["game_time"] == "01:30"
    assert not any(p["now"] for p in night["possible_places"])
    assert night["not_scheduled_now"]["next_window_starts"] == "06:00"
    assert night["not_scheduled_now"]["hours_to_wait"] == 5
    day = atlas.schedule("Orgnolf Hairy-Legs", 17.0)
    assert "not_scheduled_now" not in day
    assert {p["place"] for p in day["possible_places"] if p["now"]} == {"Hall", "Quarters", "Town"}
    # The unconditional routine sets the time to return; a conditional one may never start.
    routine = {"00000063": [(3, 1, 2, True, []), (8, 10, 1, False, [])]}
    late = world.World(cells, {}, [person], schedules=routine)
    assert late.schedule("Orgnolf Hairy-Legs", 1.0)["not_scheduled_now"]["next_window_starts"] == "08:00"
    unknown = atlas.schedule("Orgnolf Hairy-Legs", None)
    assert "game_time" not in unknown and "not_scheduled_now" not in unknown
    assert "now" not in unknown["possible_places"][0]


def test_an_empty_current_place_points_to_the_next_firm_window_not_short_waits():
    # AI-251 v17d: Countess Valga's 06:00-08:00 dining place was empty at 06:47; the throne opens at 08:00.
    cells = {n: world._Cell(place, None, None) for n, place in enumerate(["", "Quarters", "Hall", "Throne"])}
    person = world._Record(99, 1, "NPC_", "Arriana Valga", (0, 0, 0))
    schedules = {"00000063": [(8, 10, 3, False, []), (6, 2, 2, False, []), (0, 6, 1, False, [])]}
    atlas = world.World(cells, {}, [person], schedules=schedules)
    dawn = atlas.schedule("Arriana Valga", 6.8)
    assert [p["place"] for p in dawn["possible_places"] if p["now"]] == ["Hall"]
    assert dawn["if_not_seen_now"]["next_window_starts"] == "08:00"
    assert dawn["if_not_seen_now"]["hours_to_wait"] == 2
    assert "in Throne after 08:00" in dawn["if_not_seen_now"]["hint"]
    soon = atlas.schedule("Arriana Valga", 7.5)["if_not_seen_now"]
    assert (soon["next_window_starts"], soon["hours_to_wait"]) == ("08:00", 1)
    assert "if_not_seen_now" not in atlas.schedule("Arriana Valga", None)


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


def test_a_schedule_place_shared_by_many_towns_names_its_town():
    # AI-298: Haiku v17bw waited in Skingrad's Fighters Guild for Modryn Oreyn, whose guild is Chorrol's.
    cells = {n: world._Cell(place, None, None) for n, place in enumerate(["", "Fighters Guild", "Chorrol"])}
    person = world._Record(99, 1, "NPC_", "Modryn Oreyn", (0, 0, 0))
    routine = [(18, 2, 1, False, []), (0, 6, 2, False, [])]
    atlas = world.World(cells, {}, [person], schedules={"00000063": routine})
    atlas._region = lambda cell: "Chorrol"
    guild, town = atlas.schedule("Modryn Oreyn", 18.5)["possible_places"]
    assert guild["place"] == "Fighters Guild" and guild["town"] == "Chorrol"
    assert "town" not in town  # the place already names it

def test_a_schedule_in_another_town_says_travel_instead_of_wait():
    # AI-299: Haiku v17bx saw "town: Chorrol" but the hint said to wait, so it waited in Skingrad.
    cells = {n: world._Cell(place, None, None) for n, place in enumerate(["", "Fighters Guild", "House"])}
    person = world._Record(99, 1, "NPC_", "Modryn Oreyn", (0, 0, 0))
    routine = [(18, 2, 1, False, []), (12, 2, 1, False, []), (0, 6, 2, False, [])]
    atlas = world.World(cells, {}, [person], schedules={"00000063": routine})
    atlas._region = lambda cell: "Chorrol"
    here = {"Skingrad": "00000001", "Chorrol": "00000002"}
    atlas.region = lambda cell_id: next(k for k, v in here.items() if v == cell_id)
    away = SimpleNamespace(world=atlas, cur={"game_hour": 18.8, "cell_id": here["Skingrad"]})
    leads = vision.schedule_hint(away, "living Modryn")
    assert leads["elsewhere"]["town"] == "Chorrol" and leads["elsewhere"]["you_are_in"] == "Skingrad"
    assert "Travel to Chorrol" in leads["elsewhere"]["hint"]
    assert "if_not_seen_now" not in leads and "not_scheduled_now" not in leads
    home = SimpleNamespace(world=atlas, cur={"game_hour": 18.8, "cell_id": here["Chorrol"]})
    near = vision.schedule_hint(home, "living Modryn")
    assert "elsewhere" not in near and "if_not_seen_now" in near
