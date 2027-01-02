"""A schedule gives places and times to investigate without claiming an unloaded actor is present."""

import struct
from types import SimpleNamespace

import pytest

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
        first, second, third = leads["possible_places"]
        assert third["place"] == "Other" and third["conditional"]  # on one day of the week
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


def test_a_package_for_any_hour_is_where_they_are_the_rest_of_the_day(tmp_path):
    # AI-632: the Countess of Anvil has hours for her throne and her dinner. Between them she is in her rooms.
    path = tmp_path / "Schedule.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", _rec(b"NPC_", 51, _full("Mira Vale")
                 + b"".join(_sub(b"PKID", struct.pack("<I", v)) for v in (101, 102, 103))))
        + _group(0, b"PACK", _package(101, 1, 31, -1, 0, condition=True), _package(102, 1, 30, 8, 8),
                 _package(103, 1, 32, -1, 0))
        + _group(0, b"CELL", _cell(30, "Hall", _placed(88, 51, (1, 2, 3), kind=b"ACHR")
                 + _placed(60, 15, (10, 20, 0))), _cell(31, "Sewer"),
                 _cell(32, "Royal Quarters", _placed(61, 15, (10, 20, 0)))))
    atlas = world.load(path, tmp_path)
    evening, noon = (atlas.schedule("Mira Vale", h) for h in (18.5, 12.0))
    assert [(p["place"], p["hours"], p["now"]) for p in evening["possible_places"]] == [
        ("Royal Quarters", "all other hours", True), ("Hall", "08:00-16:00", False)]
    assert "not_scheduled_now" not in evening
    assert [(p["place"], p["now"]) for p in noon["possible_places"]] == [
        ("Hall", True), ("Royal Quarters", False)]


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


def test_a_shepherd_is_out_by_day_and_locks_his_house_for_it(tmp_path):
    """AI-1191: "They are there at all hours", and Mograsha came at eight, nine, noon and five. The pasture is
    open land, which has no name, so those hours were left out."""
    def plan(ref, flags, kind, location, start, hours):
        return _rec(b"PACK", ref, _sub(b"PKDT", struct.pack("<II", flags, 6))
                    + _sub(b"PLDT", struct.pack("<iIi", kind, location, 100))
                    + _sub(b"PSDT", struct.pack("<bbBbi", -1, -1, 0, start, hours)))

    path = tmp_path / "Farm.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", _rec(b"NPC_", 51, _full("Thorley Aethelred")
                 + b"".join(_sub(b"PKID", struct.pack("<I", v)) for v in range(101, 106))))
        + _group(0, b"PACK", plan(101, 0x100, 0, 61, 18, 3), plan(102, 0x8, 0, 60, 9, 9),
                 plan(103, 0x100, 0, 61, 6, 3), plan(104, 0x20, 3, 0, 0, 6), plan(105, 0x300, 0, 61, -1, 0))
        + _group(0, b"CELL", _cell(30, "Shardrock Interior", _placed(88, 51, (1, 2, 3), kind=b"ACHR"),
                                   _placed(61, 15, (10, 20, 0))))
        + _group(0, b"WRLD", _rec(b"WRLD", 0x3C, b""), _group(1, 0x3C, _cell(
            32, "", _placed(60, 15, (900, 800, 5)),
            _placed(62, 0x10, (500, 300, 8), extra=_sub(b"XMRK", b"") + _full("Shardrock")), grid=(0, 0)))))
    for _ in range(2):  # first build, then the cache
        atlas = world.load(path, tmp_path)
        s = SimpleNamespace(world=atlas, cur={"game_hour": 9.0})
        day = vision.day_of(s, "Thorley Aethelred")
        assert "09:00-18:00 outdoors: Near Shardrock" in day["where"]
        assert "unlocked 06:00-09:00 and 18:00-00:00" in day["hint"] and "until 18, and go in" in day["hint"]
        assert "at all hours" not in day["hint"]
        assert [(cell, tuple(pos)) for cell, pos in atlas.routine(88, 12.0, {})][0] == (32, (900, 800, 5))
        s.cur["game_hour"] = 3.0
        assert "until 6, and go in" in vision.day_of(s, "Thorley Aethelred")["hint"]


def _p(start, hours, sells=False, *, day=-1, certain=True, locks=None, begins=None):
    return world._Plan(day, start, hours, certain, sells, begins, (sells if locks is None else locks) or None)


@pytest.mark.parametrize("plans, hours", [
    ([_p(8, 12), _p(20, 12)], []),  # who never locks anything
    ([_p(0, 6, begins=True), _p(6, 18, begins=False)], [(6, 18)]),
    ([_p(0, 6, begins=True), _p(6, 18)], []),  # locked, and nothing in the day ever unlocks it
    ([_p(8, 12, begins=False, locks=True), _p(20, 12)], [(8, 12)]),  # a shop, locked up when it closes
    ([_p(0, 6, begins=True, certain=False), _p(0, 24, begins=False)], []),  # only if a quest says so
])
def test_the_hours_in_which_somebody_leaves_their_doors_unlocked(plans, hours):
    assert world._unlocked_hours(plans) == hours


@pytest.mark.parametrize("plans, hours", [
    ([_p(8, 12, True)], [(8, 12)]),
    ([_p(0, 6), _p(6, 2), _p(-1, 0, True)], [(8, 16)]),  # "always open", but Phintias sleeps and eats first
    ([_p(-1, 0, True), _p(0, 6)], [(0, 24)]),
    ([_p(21, 0), _p(8, 12, True)], [(8, 12)]),  # Rasheda locks up at nine: done at once, not for 24 hours
    ([_p(20, 4, day=9), _p(20, 4, day=10), _p(-1, 0, True)], [(0, 24)]),  # there at the weekend, maybe today
    ([_p(20, 4, day=7), _p(20, 4, day=8), _p(8, 16, True)], [(8, 12)]),
    ([_p(22, 4, day=7), _p(22, 4, day=8), _p(20, 6, True)], [(20, 2)]),  # nights run into the next day
    ([_p(8, 12, certain=False), _p(8, 12, True)], [(8, 12)]),  # a quest may keep them. It need not
    ([_p(18, 2), _p(14, 4, True, locks=False), _p(12, 2), _p(8, 12, True, locks=False)],
     [(8, 4), (14, 4)]),  # Sabine Laul visits the other smith from six to eight
    ([_p(8, 12)], []),
])
def test_a_shopkeeper_sells_when_no_earlier_plan_takes_them_away(plans, hours):
    assert world._selling_hours(plans) == hours


def test_a_search_for_a_shop_at_night_says_when_it_opens(tmp_path):
    def plan(ref, flags, start, hours):
        return _rec(b"PACK", ref, _sub(b"PKDT", struct.pack("<IB3x", flags, 6))
                    + _sub(b"PSDT", struct.pack("<bbBbi", -1, -1, 0, start, hours)))

    def seller(ref, name, *plans):
        return _rec(b"NPC_", ref, _full(name) + _sub(b"AIDT", struct.pack("<4xIbB2x", 1, 0, 0))
                    + b"".join(_sub(b"PKID", struct.pack("<I", p)) for p in plans))

    path = tmp_path / "Shop.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", seller(51, "Maro", 101), seller(52, "Varnado", 102), seller(53, "Friar", 102))
        + _group(0, b"PACK", plan(101, 0x311, 8, 12), plan(102, 0x201, 8, 12))
        + _group(0, b"CONT", _rec(b"CONT", 60, _full("Chest")))
        + _group(0, b"CELL", _cell(30, "The Best Defense", _placed(88, 51, (1, 2, 3), kind=b"ACHR"),
                                   _placed(89, 52, (9, 2, 3), kind=b"ACHR")),
                 # The chest comes after everyone who sells: shara_after_019 could not start for that.
                 _cell(31, "Chapel", _placed(90, 53, (1, 2, 3), kind=b"ACHR"), _placed(91, 60, (9, 9, 9))))
    )
    for _ in range(2):  # first build, then the cache
        atlas = world.load(path, tmp_path)
        s = SimpleNamespace(world=atlas, name_of=lambda *_: "", new_game=True, cur=dict(
            cell_id="0000001E", mode=1, pos=[0, 0, 0], rot=[0, 0], nearby=[], game_hour=22.4))
        rows = {r["name"]: r for r in vision.compact(vision.survey(s, "weapon merchant"))}
        # Varnado keeps no lock of his own. He sells in the shop that Maro locks up.
        assert rows["Maro"]["sells_again"] == rows["Varnado"]["sells_again"] == "08:00"
        assert "sells_again" not in rows["Friar"] and vision.shut_note(list(rows.values())) is None
        assert "until 9" in vision.shut_note([rows["Maro"], rows["Varnado"]])
        assert atlas.shop_opens("0000001E", 22.4) == 8 and atlas.shop_opens("0000001F", 22.4) is None
        s.cur["game_hour"] = 12.0
        assert not any("sells_again" in r for r in vision.survey(s, "weapon merchant"))
        assert atlas.shop_opens("0000001E", 12.0) is None and atlas.shop_opens("0000001E", None) is None
        # The friar may sell at any hour, so nothing is said before he has shown that he does not.
        friar = "0000005A"
        assert atlas.sells_again(friar, 22.4) is None and atlas.serves_again(friar, 22.4) == 8
        assert atlas.serves_again(friar, 12.0) is None and atlas.serves_again("00000000", 22.4) is None


def test_a_search_for_a_bed_says_whose_it_is(tmp_path):
    """onward_try_010 rented a bed, and had no way to tell it from the other three in the house."""
    def bed(ref, x, *extra):
        return _placed(ref, 60, (x, 0, 0), extra=b"".join(extra))

    def owned(ref):
        return _sub(b"XOWN", struct.pack("<I", ref))

    path = tmp_path / "Inn.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"SCPT", _rec(b"SCPT", 70, _sub(
            b"SCTX", b"if rent == 1\r\n InnBed.setownership\r\nendif")))
        + _group(0, b"FURN", _rec(b"FURN", 60, _full("Bed")))
        + _group(0, b"CELL", _cell(30, "Brina Cross Inn", bed(91, 10, owned(500)),
                                   bed(92, 20, _sub(b"EDID", b"InnBed\0"), owned(500)),
                                   bed(93, 30, owned(501)), bed(94, 40)))
    )
    for _ in range(2):  # first build, then the cache
        s = SimpleNamespace(world=world.load(path, tmp_path), name_of=lambda *_: "", new_game=True,
                            saved_stats={"faction_ranks": {"000001F5": 0}}, cur=dict(
                                cell_id="0000001E", mode=1, pos=[0, 0, 0], rot=[0, 0], nearby=[]))
        rows = vision.survey(s, "bed")
        assert [r["ref"] for r in rows] == ["0000005C", "0000005D", "0000005E", "0000005B"]
        assert [r["i"] for r in rows] == [0, 1, 2, 3]  # shara_after_027 was led to a stranger's door
        assert ["paid" in rows[0]["sleep"], "guild" in rows[1]["sleep"], "nobody" in rows[2]["sleep"],
                "crime" in rows[3]["sleep"]] == [True] * 4
        assert vision.compact([{**rows[0], "can_approach": False}])[0]["sleep"] == rows[0]["sleep"]
        s.saved_stats = None  # no word on her guilds
        assert not any("sleep" in r for r in vision.survey(s, "bed"))


def test_a_locked_shop_door_says_when_it_opens():
    atlas = SimpleNamespace(door_destination=lambda ref: "0000001E" if ref == "0002C3D3" else None,
                            shop_opens=lambda cell, hour: 8 if hour > 20 else None)
    s = SimpleNamespace(world=atlas, cur={"game_hour": 22.4})
    note = vision.shop_shut(s, "0002C3D3")
    assert "opens at 08:00" in note and "until 9" in note
    assert vision.shop_shut(s, "0002C3D4") is None
    s.cur["game_hour"] = 12.0
    assert vision.shop_shut(s, "0002C3D3") is None


def test_a_house_whose_people_unlock_it_by_day_is_known():
    cells = {1: world._Cell("Shop", None, None), 2: world._Cell("Street", 0x3C, (0, 0)),
             3: world._Cell("Cellar", None, None)}
    atlas = world.World(cells, {}, [], schedules={
        "00000063": [(8, 12, 1, False, []), (20, 2, 2, False, [])], "00000064": [(0, 24, 3, False, [])]},
        unlocked={"00000063": [[8, 12]]})
    assert atlas.opened_daily == {1}
