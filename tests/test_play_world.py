"""Static world queries against a small synthetic TES4 master."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import esm_names, hazards, navgrid, vision, whereabouts, world
from vibqa.play import protocol as P
from vibqa.play.nav import NoWay, Way, outside


def test_a_door_to_rooms_with_no_other_way_out_is_a_dead_end():
    """The deck has a hull that is open to the land, a cabin, and two hatches to the hold (AI-785)."""
    at = (0, 0, 0)
    rooms = {1: world._Cell("Deck", None, None), 2: world._Cell("Cabin", None, None),
             3: world._Cell("Hold", None, None), 9: world._Cell("Land", 60, (0, 0))}

    def pair(a, room, b, other):
        return [world._Record(a, room, "DOOR", "Door", at, b, (*at, 0)),
                world._Record(b, other, "DOOR", "Door", at, a, (*at, 0))]

    ship = world.World(rooms, {}, [*pair(10, 1, 11, 9), *pair(12, 1, 13, 2), *pair(14, 1, 15, 3),
                                   *pair(16, 1, 17, 3)])
    dead = {n for n in range(10, 18) if ship.dead_end(f"{n:08X}")}
    assert dead == {12}  # not the hold, with its second hatch, and nothing that is seen from outside
    assert vision.door_context(ship, [], "0000000C")["dead_end"] is True
    assert "dead_end" not in vision.door_context(ship, [], "0000000A") and not ship.dead_end("000000FF")


def test_the_front_door_leads_into_the_cellar_too():
    """Agarmir's quest goes on in his cellar. Elara stood before his locked house and saw no reason to
    open it."""
    at = (0, 0, 0)
    rooms = {1: world._Cell("House", None, None), 2: world._Cell("Cellar", None, None),
             3: world._Cell("Sewer", None, None), 4: world._Cell("Far Sewer", None, None),
             9: world._Cell("Street", 60, (0, 0))}

    def pair(a, room, b, other):
        return [world._Record(a, room, "DOOR", "Door", at, b, (*at, 0)),
                world._Record(b, other, "DOOR", "Door", at, a, (*at, 0))]

    atlas = world.World(rooms, {}, [
        *pair(10, 9, 11, 1), *pair(12, 9, 13, 1), *pair(14, 1, 15, 2), *pair(16, 2, 17, 3),
        *pair(18, 3, 19, 4), *pair(20, 9, 21, 4)])
    into = {cell: {n for n in range(10, 22) if atlas.leads_into(f"{n:08X}", f"{cell:08X}")} for cell in rooms}
    assert into[1] == {10, 12, 15}  # the front door, the balcony's, and the one that leads up
    assert into[2] == {10, 12, 14, 17, 19}  # through the house or the sewer
    assert into[4] == {18, 20}  # it has a way in of its own: the house is none
    assert into[9] == {11, 13, 21}
    assert not atlas.leads_into(None, "00000001") and not atlas.leads_into("0000000A", None)


@pytest.mark.parametrize("case", ["linked", "other_cell", "unpaired", "exterior"])
def test_only_a_pair_of_doors_in_one_room_changes_the_floor(case):
    top, landing = (175, 0, 500), (175, 0, 0)
    atlas = world.World(
        {1: world._Cell("Hall", 60 if case == "exterior" else None, None),
         2: world._Cell("Room", None, None)}, {}, [
            world._Record(10, 1, "DOOR", "Hatch", top, 11, (*top, 0)),
            world._Record(11, 2 if case == "other_cell" else 1, "DOOR", "Ladder", landing,
                          None if case == "unpaired" else 10, (*landing, 0)),
        ],
    )
    down, up = (vision.door_context(atlas, [], ref) for ref in ("0000000A", "0000000B"))
    if case == "linked":
        assert (down["floor_change_dz"], up["floor_change_dz"]) == (-500, 500)
    else:
        assert "floor_change_dz" not in down


def test_two_doors_that_have_each_others_spot_are_used_from_their_own():
    """AI-672: the hall of The Claw Monolith. Its two doors stand 1,024 apart, and whoever comes out of one is
    set down before the other. rt_shara_45 ran to and fro between them."""
    from vibqa.play import floorroute, skills

    west, east, gate = (0.0, 0.0, 250.0), (1000.0, 0.0, 250.0), (3000.0, 0.0, 300.0)
    atlas = world.World({1: world._Cell("Hall", None, None), 2: world._Cell("Room", None, None)}, {}, [
        world._Record(10, 1, "DOOR", "Door", west, 20, (1000.0, 80.0, 0.0, 0.5)),
        world._Record(11, 1, "DOOR", "Door", east, 21, (10.0, 80.0, 0.0, 0.7)),
        world._Record(12, 1, "DOOR", "Gate", gate, 22, (3000.0, 900.0, 0.0, 0.0)),
        world._Record(13, 1, "DOOR", "Hatch", (5000.0, 0.0, 0.0), 23, (5100.0, 0.0, 0.0, 0.0)),
        *(world._Record(n, 2, "DOOR", "Door", (0.0, n * 100.0, 0.0), n - 10, (0.0, n * 100.0, 0.0, 0.0))
          for n in (20, 21, 22, 23))])
    doors = atlas._by_ref
    assert floorroute._front(doors[10]) == (10.0, 80.0, 0.0) == floorroute.landing(doors[11])
    assert floorroute._front(doors[11]) == (1000.0, 80.0, 0.0) == floorroute.landing(doors[10])
    assert floorroute._front(doors[12]) == gate  # nobody else comes out there: the door itself
    assert doors[13].stand is None and floorroute._front(doors[13]) == (5100.0, 0.0, 0.0)
    index = SimpleNamespace(door_approach={"0000000A": list(doors[10].approach)})
    s = SimpleNamespace(world=atlas, names_index=index)
    assert skills.door_approach(s, "0000000A") == [10.0, 80.0, 0.0]
    s.world = None
    assert skills.door_approach(s, "0000000A") == [1000.0, 80.0, 0.0]


def test_named_location_and_nearest_landmark_stay_in_the_right_worldspace():
    atlas = world.World(
        {1: world._Cell("", 60, (0, 0)), 2: world._Cell("Inn", None, None),
         3: world._Cell("City", 75, (0, 0)), 4: world._Cell("", 60, (1, 0))},
        {60: "", 75: "City"}, [
            world._Record(10, 4, "PLACE", "Priory", (4210, 0, 0)),
            world._Record(11, 3, "PLACE", "Palace", (4000, 0, 0)),
            world._Record(12, 1, "MAP_STOP", "Hidden Fort", (4001, 0, 0)),
        ],
    )
    assert atlas.location_label("01", [4000, 0, 0]) == "Near Priory"
    assert atlas.known_place("Priory") and not atlas.known_place("Old Priory")
    assert atlas.location_label("02", [4000, 0, 0]) == "Inn"
    assert atlas.location_label("03", [4000, 0, 0]) == "City"
    assert atlas.location_label("01", [-20000, 0, 0]) == "Cyrodiil wilderness"
    assert not atlas.location_label("FF", [0, 0, 0])


def _sub(kind: bytes, body: bytes) -> bytes:
    return struct.pack("<4sH", kind, len(body)) + body


def _full(name: str) -> bytes:
    return _sub(b"FULL", name.encode("cp1252") + b"\0")


def _rec(kind: bytes, ref: int, body: bytes = b"", *, flags: int = 0) -> bytes:
    if flags & 0x40000:
        body = struct.pack("<I", len(body)) + zlib.compress(body)
    return struct.pack("<4sIII4x", kind, len(body), flags, ref) + body


def _group(kind: int, label: bytes | int, *records: bytes) -> bytes:
    tag = struct.pack("<I", label) if isinstance(label, int) else label
    body = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", len(body) + 20, tag, kind) + body


def _placed(
    ref: int,
    base: int,
    pos: tuple[float, float, float],
    *,
    kind: bytes = b"REFR",
    flags: int = 0,
    link: int = 0,
    extra: bytes = b"",
) -> bytes:
    body = _sub(b"NAME", struct.pack("<I", base)) + _sub(b"DATA", struct.pack("<6f", *pos, 0, 0, 0))
    if link:
        body += _sub(b"XTEL", struct.pack("<I6f", link, 1, 2, 3, 0, 0, 0.5))
    return _rec(kind, ref, body + extra, flags=flags)


def _cell(ref: int, name: str, *refs: bytes, grid: tuple[int, int] | None = None) -> bytes:
    body = _full(name)
    if grid is not None:
        body += _sub(b"XCLC", struct.pack("<ii", *grid))
    return _rec(b"CELL", ref, body) + _group(6, ref, _group(8 if grid is None else 9, ref, *refs))


def test_trade_lead_requires_matching_rank_and_respects_live_warnings(tmp_path):
    from vibqa.play import opportunities
    from vibqa.play.progress import Progress

    path = tmp_path / "goods.esm"
    owner = _sub(b"XOWN", struct.pack("<I", 555)) + _sub(b"XRNK", struct.pack("<I", 1))
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"MISC", _rec(b"MISC", 16, _full("Gem")))
        + _group(0, b"DOOR", _rec(b"DOOR", 13, _full("Door")))
        + _group(0, b"CELL",
                 _cell(1, "Hall", _placed(21, 13, (100, 0, 0), link=22)),
                 _cell(2, "Guild", _placed(22, 13, (0, 0, 0), link=21),
                       _placed(31, 16, (10, 0, 0)), _placed(32, 16, (80, 0, 0), extra=owner),
                       _placed(33, 16, (100, 0, 0), extra=owner + _sub(b"XESP", struct.pack("<II", 77, 0)))))
    )
    entry = dict(type="MISC", base_value=80, name="Gem", enchanted=False, scripted=False)
    s = SimpleNamespace(
        cur=dict(cell_id="00000001", cflags=1, pos=[0, 0, 0], rot=[0, 0], nearby=[]),
        world=world.load(path, tmp_path), commerce={"00000010": entry}, saved_stats={},
        progress=Progress(), name_of=lambda *_: "Gem", nav=None,
    )
    assert not vision.survey(s, "trade goods")
    s.saved_stats["faction_ranks"] = {"0000022B": 0}
    assert not vision.survey(s, "trade goods")
    s.saved_stats["faction_ranks"]["0000022B"] = 1
    row, = vision.compact(vision.survey(s, "trade goods"))
    assert row["static"] and row["cell_name"] == "Guild" and row["base_value"] == 80
    assert "ref" not in row and "permission" in row["check"]
    lead = opportunities.guild_goods(s)["possible_trade_goods"]
    assert lead["name"] == "Gem" and lead["area"] == "Guild" and lead["survey"] == "trade goods"
    s.progress.access_warnings["00000015"] = "DOOR"
    assert not vision.survey(s, "trade goods")
    s.progress.access_warnings.clear()
    entry["scripted"] = True
    assert not vision.survey(s, "trade goods")
    entry["scripted"] = False
    s.cur.update(cell_id="00000002", nearby=[dict(ft=27, ref="20", base="10", pos=[10, 0, 0])])
    live, = vision.compact(vision.survey(s, "trade goods"))
    assert live["ref"] == "00000020" and not live["static"]
    s.cur.update(target=dict(ref="20", form_type=27), crime_warning=True)
    assert not vision.survey(s, "trade goods")
    s.cur.update(cell_id="00000001", nearby=[], target={}, crime_warning=False)
    s.progress.tried_loose.add("00000020")
    assert not vision.survey(s, "trade goods")


def test_a_door_is_locked_when_the_one_behind_it_is(tmp_path):
    """Between the bailey of Vitharn and its keep only the inner door has the lock."""
    lock = _sub(b"XLOC", struct.pack("<III", 20, 0, 0))
    path = tmp_path / "doors.esm"
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"DOOR", _rec(b"DOOR", 13, _full("Door")))
        + _group(0, b"CELL",
                 _cell(1, "Bailey", _placed(21, 13, (100, 0, 0), link=22),
                       _placed(23, 13, (500, 0, 0), link=24), _placed(25, 13, (900, 0, 0), link=22)),
                 _cell(2, "Keep", _placed(22, 13, (0, 0, 0), link=21, extra=lock),
                       _placed(24, 13, (400, 0, 0), link=23))))
    for _ in range(2):  # as read, and as kept
        doors = world.load(path, tmp_path)._by_ref
        assert doors[21].mapped_lock and doors[21].lock_beyond
        assert doors[22].mapped_lock and not doors[22].lock_beyond
        assert not any(doors[n].mapped_lock or doors[n].lock_beyond for n in (23, 24, 25))


def test_loose_supply_map_offers_only_nearby_untried_accessible_placements(tmp_path):
    from vibqa.play.progress import Progress
    from vibqa.play.supply_lists import SupplyLists

    path = tmp_path / "supplies.esm"
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"MISC", _rec(b"MISC", 12, _full("Repair Hammer")))
        + _group(0, b"DOOR", _rec(b"DOOR", 13, _full("Door")))
        + _group(0, b"CELL",
                 _cell(1, "Hall", _placed(21, 13, (100, 0, 0), link=22)),
                 _cell(2, "Workshop", _placed(22, 13, (0, 0, 0), link=21),
                       _placed(31, 12, (100, 0, 0)),
                       _placed(32, 12, (80, 0, 0), extra=_sub(b"XOWN", struct.pack("<I", 555))),
                       _placed(33, 12, (70, 0, 0), extra=_sub(b"XESP", struct.pack("<II", 777, 0))),
                       _placed(34, 12, (100000, 0, 0))),
                 _cell(3, "Unreachable", _placed(35, 12, (0, 0, 0))))
    )
    s = SimpleNamespace(
        cur=dict(cell_id="00000001", cflags=1, pos=[0, 0, 0], rot=[0, 0], nearby=[]),
        world=world.load(path, tmp_path), supply_lists=SupplyLists.load(path, None), saved_stats={"level": 3},
        progress=Progress(), name_of=lambda *_: "Hammer", nav=None,
    )
    assert not vision.supply_leads(s, "repair")  # automatic hints stay local
    for _ in range(2):
        hits = vision.survey(s, "supplies repair")
        assert [h["ref"] for h in hits] == ["0000001F"]
        assert not vision.remote_item_matches(hits)  # an intentional supply lead, no quest required
        row = vision.compact(hits)[0]
        assert row["static"] and row["cell_name"] == "Workshop" and row["via_ref"] == "00000015"
        assert "ref" not in row and "unverified" in row["check"]
        s.world = world.load(path, tmp_path)
    s.progress.access_warnings["00000015"] = "DOOR"
    assert not vision.survey(s, "supplies repair")
    s.progress.access_warnings.clear()
    s.cur["nearby"] = [dict(ft=40, ref="1F", base="66", pos=[10, 0, 0])]
    assert not vision.survey(s, "supplies repair")  # live evidence overrides the map
    s.cur["nearby"] = []
    s.progress.remember_visit(dict(action={"type": "activate"}, model_obs={
        "target": {"ref": "0000001F", "type": "MISC"},
    }))
    assert not vision.survey(s, "supplies repair")
    s.cur.update(cell_id="00000002", nearby=[dict(ft=27, ref="1F", base="C", pos=[10, 0, 0])])
    assert vision.compact(vision.survey(s, "supplies repair"))[0]["ref"] == "0000001F"


@pytest.mark.parametrize("query", ["repair hammer", "supplies repair"])
@pytest.mark.parametrize("manual", [True, False])
def test_prior_pickups_hide_only_the_mapped_item(tmp_path, query, manual):
    # nat_01_zh m15 walked to 000C861A, which had left the world on this save in nat_01_g.
    from vibqa.play.progress import Progress
    from vibqa.play.supply_lists import SupplyLists

    path = tmp_path / "picked.esm"
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"MISC", _rec(b"MISC", 12, _full("Repair Hammer")))
        + _group(0, b"DOOR", _rec(b"DOOR", 13, _full("Door")))
        + _group(0, b"CELL", _cell(1, "Hall", _placed(21, 13, (100, 0, 0), link=22)),
                 _cell(2, "Basement", _placed(22, 13, (0, 0, 0), link=21),
                       *(_placed(i, 12, (i, 0, 0)) for i in range(31, 40))))
    )
    s = SimpleNamespace(
        cur=dict(cell_id="00000001", cflags=1, pos=[0, 0, 0], rot=[0, 0], nearby=[]),
        world=world.load(path, tmp_path), supply_lists=SupplyLists.load(path, None), saved_stats={"level": 2},
        progress=Progress(), name_of=lambda *_: "Repair Hammer", nav=None, _stash={"searched": {}},
    )
    assert vision.survey(s, query)[0]["ref"] == "0000001F"
    for fid in range(31, 39):
        if manual:
            s.progress.picked_loose.add((f"{fid:08X}", "0000000C"))
        else:
            s._stash["searched"][f"{fid:08X}"] = 1.0
    assert [h["ref"] for h in vision.survey(s, query)] == ["00000027"]
    s.cur.update(cell_id="00000002", nearby=[dict(ft=27, ref="1F", base="C", pos=[10, 0, 0])])
    first = vision.survey(s, query)[0]
    assert first["ref"] == "0000001F" and not first["static"]


def test_what_she_has_just_searched_is_not_shown_while_others_are_left(tmp_path):
    """Eight beds of clams were on the list, seven of them searched, and Urzara swam back (AI-1123)."""
    path = tmp_path / "clams.esm"
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"CONT", _rec(b"CONT", 12, _full("Clams")))
        + _group(0, b"CELL", _cell(1, "Lake", *(_placed(i, 12, (i, 0, 0)) for i in range(31, 42)))))
    s = SimpleNamespace(
        cur=dict(cell_id="00000001", cflags=1, pos=[0, 0, 0], rot=[0, 0],
                 nearby=[dict(ft=23, ref="1F", base="C", pos=[31, 0, 0])]),
        world=world.load(path, tmp_path), saved_stats={"level": 2}, progress=None,
        name_of=lambda *_: "Clams", nav=None, _stash={"hours": 90.0, "searched": {
            f"{i:08X}": 80.0 for i in range(31, 40)}})

    def refs(query="clams"):
        return [(row["ref"], bool(row.get("searched"))) for row in vision.survey(s, query)]

    assert refs() == [("00000028", False), ("00000029", False), ("0000001F", True)]
    assert refs("00000020") == [("00000020", False)]  # asked for itself
    s._stash["searched"] |= {"00000028": 80.0, "00000029": 80.0}
    assert len(refs()) == 8 and all(old for _, old in refs())  # better than nothing
    assert "within the last three days" in vision.survey(s, "clams")[0]["note"]
    s._stash["containers"] = {"0000001F": {}}  # her own chest
    assert refs()[0] == ("0000001F", False)
    s._stash["hours"] = 200.0
    assert not any(old for _, old in refs())


def test_city_exit_and_last_sighting_do_not_claim_that_a_character_left():
    cells = {1: world._Cell("", 42, (0, 0)), 2: world._Cell("", 0x3C, (-1, 0))}
    atlas = world.World(cells, {42: "Port", 0x3C: ""}, [
        world._Record(10, 1, "DOOR", "Gate", (0, 0, 100), 11),
        world._Record(11, 2, "DOOR", "Gate", (0, 0, 100), 10),
    ])
    person = dict(ref="00000077", ft=35, dead=0, pos=[0, 25, 0])
    gate = dict(ref="0000000A", ft=24, pos=[0, 0, 100])
    current = dict(mode=1, cell_id="01", pos=[0, 10, 0], nearby=[gate], nearby_ok=True)
    before = dict(current, nearby=[gate, person])
    s = SimpleNamespace(
        world=atlas, cur=current, turns=[dict(turn=12, seq=4, before=before)],
        name_of=lambda *_: "Traveler Smith", area_history=[],
    )
    view = {"target": {"type": "DOOR", "ref": "0000000A"}}
    vision.orient(s, view)
    assert view["current_area"] == "separate exterior"
    assert view["target"]["destination_area"] == "open world"
    assert view["target"]["leads_to"] == "Tamriel"
    hint = vision.last_seen_by_door(s, "path to living Traveler")
    assert hint["near_door"] == gate["ref"] and hint["dead"] is False
    assert hint["turn"] == 12 and "unconfirmed" in hint["hint"]
    assert not vision.last_seen_by_door(s, "living Traveler Jones")
    for change in (dict(dead=1), dict(dead=None), dict(pos=[0, 0, 800])):
        before["nearby"] = [gate, dict(person, **change)]
        assert not vision.last_seen_by_door(s, "living Traveler")
    before["nearby"] = [gate, person]
    current["nearby"] = [gate, dict(person, dead=1)]
    assert not vision.last_seen_by_door(s, "living Traveler")
    current.update(cell_id="02", nearby=[])
    assert not vision.last_seen_by_door(s, "living Traveler")


def test_service_search_compares_total_walk_across_different_door_counts():
    cells = {
        1: world._Cell("Shop", None, None), 2: world._Cell("", 60, (0, 0)),
        3: world._Cell("Guild hall", None, None),
    }
    atlas = world.World(cells, {}, [
        world._Record(10, 1, "DOOR", "Exit", (0, 0, 0), 11),
        world._Record(11, 2, "DOOR", "Door", (100000, 0, 0), 10),
        world._Record(12, 2, "DOOR", "Door", (101000, 0, 0), 13),
        world._Record(13, 3, "DOOR", "Exit", (0, 0, 0), 12),
        world._Record(14, 2, "NPC_", "Far", (150000, 0, 0)),
        world._Record(15, 3, "NPC_", "Near", (0, 50, 0)),
    ], providers={f"{i:08X}": {"offers": ["Potion merchant"]} for i in (14, 15)})
    s = SimpleNamespace(world=atlas, cur=dict(cell_id="01", pos=[0, 0, 0], nearby=[]))
    near, far = vision.compact(vision.survey(s, "potion merchant"))
    assert near["name"] == "Near" and near["cell_name"] == "Guild hall"
    assert near["estimated_walk"] == 1050 and near["doors"] == 2
    assert far["estimated_walk"] == 50000 and far["doors"] == 1
    assert near["dist"] == far["dist"] == 0
    assert "ref" not in near and "dead" not in near
    s.cur.update(cell_id="02", pos=[100000, 0, 0])
    assert atlas.service_locations("potion merchant", "02", s.cur["pos"], [], 1)[0]["name"] == "Near"
    assert not vision.survey(s, "living potion merchant")


def test_service_search_keeps_placements_distinct_from_present_providers(tmp_path):
    def actor(fid, name, flags, rank=40):
        data = struct.pack("<4xIbB2x", flags, 3, rank)
        return _rec(b"NPC_", fid, _full(name) + _sub(b"AIDT", data))

    p = tmp_path / "Training.esm"
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(
            0, b"NPC_", actor(1, "Mentor", 0x4000), actor(2, "Healer", 0x2000),
            actor(3, "Citizen", 0), actor(4, "Inactive", 0x4000, 0),
        )
        + _group(
            0, b"CELL", _cell(
                0x100, "Guild", *[_placed(0x10 + i, i, (0, 20 * i, 0), kind=b"ACHR") for i in range(1, 5)]
            )
        )
    )
    for _ in range(2):  # first build, then the cache
        atlas = world.load(p, tmp_path)
        obs = dict(cell_id="00000100", mode=1, pos=[0, 0, 0], rot=[0, 0], nearby=[])
        s = SimpleNamespace(world=atlas, cur=obs, name_of=lambda *_: "Mentor", new_game=True)
        [spawn] = vision.compact(vision.survey(s, "trainer Block"))
        assert spawn["type"] == "SPAWN" and "ref" not in spawn and "dead" not in spawn
        assert spawn["possible_services"] == ["Trainer Block"]
        s.progress = SimpleNamespace(service_menus={"00000011": frozenset({"Barter"})})
        [lead] = vision.survey(s, "trainer Block")
        assert lead["last_dialogue"] == {"service": "Training", "shown": False}
        assert lead["ref"] is None and "_provider_ref" not in lead
        assert "last_dialogue" not in vision.survey(s, "potion merchant")[0]
        assert not vision.survey(s, "living trainer")
        assert not vision.survey(s, "trainer Restoration")
        assert [hit["name"] for hit in vision.survey(s, "potion merchant")] == ["Healer"]

        live = dict(ft=35, ref="00000011", base="00000001", pos=[5, 10, 0], dead=0, hostile=0)
        obs["nearby"] = [live]
        [hit] = vision.compact(vision.survey(s, "living trainer Block"))
        assert hit["ref"] == live["ref"] and hit["dead"] is False and hit["hostile"] is False
        for change in (dict(dead=1), dict(dead=None), dict(hostile=1), dict(base="00000002")):
            obs["nearby"] = [dict(live, **change)]
            assert not vision.survey(s, "trainer")
    assert not world._services(b"")


def test_what_a_script_can_give_her_is_nobodys_until_she_looks(tmp_path):
    # life_01: "I keep a few things here in my chest. Help yourself." The house is the priory's, so `loot`
    # passed the chest by. Rented beds and bought houses change hands the same way.
    def edid(name):
        return _sub(b"EDID", name.encode() + b"\0")

    owner = _sub(b"XOWN", struct.pack("<I", 0xAA))
    master = tmp_path / "Gifts.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"SCPT", _rec(b"SCPT", 2, _sub(
            b"SCTX", b"JauffreChest.unlock\r\nJauffreChest.setOwnership playerFaction\r\n"
                     b"; Desk.SetOwnership\r\nset x to 1\r\nBed.SetOwnership\r\nShelf.SetOwnership Willet")))
        + _group(0, b"QUST", _rec(b"QUST", 3, _sub(b"SCTX", b"; nothing yet")
                                  + _sub(b"SCTX", b"SetCellOwnership HouseForSale")))
        + _group(0, b"CONT", _rec(b"CONT", 1, _full("Chest")))
        + _group(0, b"CELL",
                 _rec(b"CELL", 0x100, _full("Priory") + owner), _group(6, 0x100, _group(
                     8, 0x100, _placed(0x11, 1, (5, 0, 0), extra=edid("JauffreChest")),
                     _placed(0x12, 1, (6, 0, 0), extra=edid("Desk")),
                     _placed(0x13, 1, (7, 0, 0), extra=edid("Bed") + owner),
                     _placed(0x14, 1, (8, 0, 0), extra=edid("Shelf")))),
                 _rec(b"CELL", 0x200, _full("House") + edid("HouseForSale") + owner), _group(6, 0x200, _group(
                     8, 0x200, _placed(0x21, 1, (5, 0, 0)), _placed(0x22, 1, (6, 0, 0), extra=owner)))))
    atlas = world.load(master, tmp_path)
    whose = {ref: atlas.owner_match(ref, cell, {}) for ref, cell in (
        ("11", "100"), ("12", "100"), ("13", "100"), ("14", "100"), ("21", "200"), ("22", "200"))}
    assert whose == {"11": None, "12": False, "13": None, "14": False, "21": None, "22": False}


def test_a_house_goes_by_both_its_names_once_a_quest_can_rename_it(tmp_path):
    # batch1_good_210: the shack on the Waterfront was bought, and "My Imperial City House" was nowhere.
    def edid(name):
        return _sub(b"EDID", name.encode() + b"\0")

    master = tmp_path / "Houses.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"QUST", _rec(b"QUST", 3, _sub(
            b"SCTX", b'SetCellFullName ShackCell "My City House"\r\n'
                     b'setcellfullname HallCell, "Old Hall - Mine"')))
        + _group(0, b"DOOR", _rec(b"DOOR", 13, _full("Wooden Door")))
        + _group(0, b"CELL",
                 _cell(1, "Market", _placed(21, 13, (100, 0, 0), link=22),
                       _placed(23, 13, (200, 0, 0), link=24)),
                 _rec(b"CELL", 2, edid("ShackCell") + _full("Shack for Sale")), _group(6, 2, _group(
                     8, 2, _placed(22, 13, (0, 0, 0), link=21))),
                 _rec(b"CELL", 3, edid("HallCell") + _full("Old Hall")), _group(6, 3, _group(
                     8, 3, _placed(24, 13, (0, 0, 0), link=23)))))
    for _ in range(2):  # as read, and as kept
        atlas = world.load(master, tmp_path)
        assert atlas.place("00000002") == "My City House (Shack for Sale until it is yours)"
        assert atlas.place("00000003") == "Old Hall - Mine" and atlas.place("00000001") == "Market"
        for query in ("My City House", "Wooden Door to My City House", "Shack for Sale"):
            assert "00000015" in [hit.get("ref") for hit in atlas.search(query, "00000001", [0, 0, 0])], query
    mine = set()
    atlas.hers = mine.__contains__
    assert atlas.place("00000002") == "My City House (Shack for Sale until it is yours)"
    assert atlas.place("00000003") == "Old Hall"  # nor is that one hers yet
    mine |= {"00000002", "00000003"}
    assert atlas.place("00000002") == "My City House" and atlas.place("00000003") == "Old Hall - Mine"
    door = atlas.search("My City House", "00000001", [0, 0, 0])[0]
    assert (door["name"], door["destination_name"]) == ("Wooden Door to My City House", "My City House")


def test_owned_books_stay_in_distance_order_and_keep_ownership_information(tmp_path):
    def owner(form, rank=0):
        return _sub(b"XOWN", struct.pack("<I", form)) + _sub(b"XRNK", struct.pack("<i", rank))

    master = tmp_path / "Library.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"BOOK", _rec(
            b"BOOK", 1, _full("Manual") + _sub(b"DATA", struct.pack("<BBIf", 0, 3, 1, 1)),
        ))
        + _group(0, b"CELL", _rec(b"CELL", 0x100, _full("Hall") + owner(0xAA, 1)),
                 _group(6, 0x100, _group(
                     8, 0x100, _placed(0x11, 1, (5, 0, 0), extra=owner(0xBB)),
                     _placed(0x12, 1, (10, 0, 0)),
                     _placed(0x13, 1, (15, 0, 0), extra=owner(0xAA)),
                 )))
    )
    obs = dict(cell_id="100", pos=[0, 0, 0], nearby=[], nearby_ok=True, rot=[0, 0, 0])
    ranks = {"000000AA": 0}
    s = SimpleNamespace(
        training=SimpleNamespace(books={"00000001": "Block"}), saved_stats={"faction_ranks": ranks},
        world=world.load(master, tmp_path), cur=obs, name_of=lambda *_: "Manual",
    )
    [best] = vision.skill_books(s, obs, {"Block"}, limit=1)
    assert best["ref"] == "00000011" and "crime_warning" not in best
    assert best["mapped_owner"] == "no confirmed match"
    hits = vision.compact(vision.survey(s, "skill book Block"))
    assert hits[1]["mapped_owner"] == "no confirmed match"
    assert hits[2]["mapped_owner"] == "saved faction rank matches"
    s.world = world.load(master, tmp_path)
    ranks["000000AA"] = 1
    assert vision.skill_books(s, obs, {"Block"}, 2)[1]["mapped_owner"] == "saved faction rank matches"
    obs.update(nearby=[dict(ft=21, ref="11", base="1", pos=[5, 0, 0])],
               target=dict(ref="11", form_type=21), crime_warning=False)
    assert vision.skill_books(s, obs, {"Block"}, 1)[0]["ref"] == "00000011"
    obs.update(nearby=[dict(ft=21, ref="12", base="1", pos=[10, 0, 0])],
               target=dict(ref="12", form_type=21), crime_warning=True)
    assert vision.skill_books(s, obs, {"Block"}, 1)[0]["ref"] == "00000012"


def test_skill_book_locations_use_exact_loose_books_on_directed_routes(tmp_path, monkeypatch):
    def book(base, title, skill, flags=0):
        body = _full(title) + _sub(b"DATA", struct.pack("<BBIf", flags, skill, 25, 1))
        return _rec(b"BOOK", base, body)

    master = tmp_path / "Study.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(
            0, b"BOOK", book(1, "The Mirror", 3), book(2, "The Mirror", 255),
            book(3, "Quiet Work", 19), book(4, "Teaching Scroll", 3, flags=1),
        )
        + _group(0, b"DOOR", _rec(b"DOOR", 5, _full("Door")))
        + _group(
            0, b"CELL",
            _cell(0x100, "Guild", _placed(0x1000, 5, (10, 0, 0), link=0x2000),
                  _placed(0x1001, 1, (20, 0, 0)), _placed(0x1002, 2, (2, 0, 0)),
                  _placed(0x1003, 4, (3, 0, 0)), _placed(0x1004, 1, (4, 0, 0), flags=0x800)),
            _cell(0x200, "Library", _placed(0x2000, 5, (0, 0, 0), link=0x1000),
                  _placed(0x2001, 3, (5, 0, 0)), _placed(0x2002, 1, (8, 0, 0))),
            _cell(0x300, "Warehouse", _placed(0x3000, 5, (0, 0, 0), link=0x2000),
                  _placed(0x3001, 3, (0, 0, 0))),
        )
    )
    atlas = world.load(master, tmp_path)
    position = [0, 0, 0]
    hits = atlas.skill_book_locations({"Block", "Sneak"}, "100", position, {"0x1001"}, set(), 5)
    assert [(hit["ref"], hit["skill"], hit["book_base"]) for hit in hits] == [
        ("00002001", "Sneak", "00000003"), ("00002002", "Block", "00000001"),
    ]
    assert hits[0]["static"] is True and hits[0]["type"] == "BOOK"
    assert hits[0]["cell_name"] == "Library" and hits[0]["estimated_walk"] == 9 and hits[0]["doors"] == 1
    assert hits[0]["getting_there"]["ref"] == "00001000" and "crime_warning" not in hits[0]
    assert atlas.skill_book_locations({"Block", "Sneak"}, "100", position, set(), {"0x1"}, 1) == hits[:1]
    assert atlas.skill_book_locations({"Block"}, "100", position, set(), {"00000001"}, 5) == []
    assert atlas.skill_book_locations({"Block"}, "999", position, set(), set(), 5) == []

    def unexpected_build(_):
        pytest.fail("book placements should survive a cache round trip")

    monkeypatch.setattr(world, "_index", unexpected_build)
    cached = world.load(master, tmp_path)
    assert cached.skill_book_locations({"Block", "Sneak"}, "100", position, {"00001001"}, set(), 5) == hits


def test_what_a_quest_will_bring_is_found_and_said_to_come_later(tmp_path):
    # Gelebourne's Journal comes to its room during the quest. The search knew only a copy in a test cell.
    master = tmp_path / "Later.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"BOOK", _rec(b"BOOK", 1, _full("Gelebourne's Journal"), flags=0x400),
                 _rec(b"BOOK", 2, _full("Bravil: Daughter of the Niben")))
        + _group(0, b"CELL",
                 _cell(0x100, "Olav's Tap and Tack", _placed(0x1001, 1, (736, 0, 0), flags=0x800),
                       _placed(0x1002, 2, (5, 0, 0), flags=0x800)),
                 _cell(0x200, "TestDead", _placed(0x2001, 1, (0, 0, 0)))))
    atlas = world.load(master, tmp_path)
    hits = atlas.search("Gelebourne's Journal", "100", [0, 0, 0], 5)
    assert [h["ref"] for h in hits] == ["00001001"] and "quest" in hits[0]["there"]
    assert not atlas.search("Daughter of the Niben", "100", [0, 0, 0], 5)


def test_a_door_that_a_script_opens_later_is_known_and_no_way_yet(tmp_path):
    """Rythe paints the way out of his picture. rt_shara_15 asked for the "Return Portal" ten times and was
    told to look at the scenery (AI-598)."""
    def door(ref, base, to, name=b"", flags=0):
        return _placed(ref, base, (50, 0, 0), link=to, flags=flags,
                       extra=name and _sub(b"EDID", name + b"\0"))

    master = tmp_path / "Portal.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"DOOR", _rec(b"DOOR", 1, _full("Return Portal")), _rec(b"DOOR", 2, _full("Trap Door")))
        + _group(0, b"CELL",
                 _cell(0x100, "The Painted World", door(0x1001, 1, 0x2001, b"MS14ReturnPortalDoorRef", 0x800),
                       door(0x1002, 2, 0x2002, flags=0x800)),
                 _cell(0x200, "Rythe's House", door(0x2001, 2, 0x1001), door(0x2002, 2, 0x1002))))
    atlas = world.load(master, tmp_path)
    hit, = atlas.search("Return Portal", "100", [0, 0, 0], 5)
    assert hit["ref"] == "00001001" and "quest" in hit["there"]
    assert "00001002" not in {h["ref"] for h in atlas.search("Trap Door", "100", [0, 0, 0], 5)}
    assert not atlas._edges  # nobody can go through it yet


def test_a_door_inside_a_room_that_a_script_brings_is_known(tmp_path):
    """The way into the crawlspace of Baenlin's House comes with its quest and leads nowhere else. Left out,
    no rule could tell that it only swings open."""
    def door(ref, base, name=b""):
        return _placed(ref, base, (50, 0, 0), flags=0x800, extra=name and _sub(b"EDID", name + b"\0"))

    master = tmp_path / "Crawlspace.esm"
    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"DOOR", _rec(b"DOOR", 1, _full("Crawlspace Door")),
                 _rec(b"DOOR", 2, _full("Oblivion Gate") + _sub(b"TNAM", struct.pack("<I", 0x100))))
        + _group(0, b"CELL", _cell(0x100, "Baenlin's House", door(0x1001, 1, b"CrawlspaceDoor"),
                                   door(0x1002, 1), door(0x1003, 2, b"SomeGate"))))
    atlas = world.load(master, tmp_path)
    assert atlas.door_destination("00001001") == ""  # it opens where it stands
    assert atlas.door_destination("00001002") is None and atlas.door_destination("00001003") is None
    hit, = atlas.search("Crawlspace Door", "100", [0, 0, 0], 5)
    assert hit["ref"] == "00001001" and "quest" in hit["there"]


def test_a_door_that_its_quest_brings_is_the_way_when_there_is_no_other(tmp_path):
    """The Great Gate opened before Bruma, and rt_life_29 read "no route" to it (AI-680)."""
    def door(ref, base, to, x=50, flags=0):
        return _placed(ref, base, (x, 0, 0), link=to, flags=flags, extra=_sub(b"EDID", b"Gate%x\0" % ref))

    def load(name, *hill):
        master = tmp_path / name
        master.write_bytes(
            _rec(b"TES4", 0)
            + _group(0, b"DOOR", _rec(b"DOOR", 1, _full("Great Gate")), _rec(b"DOOR", 2, _full("Cave")))
            + _group(0, b"MISC", _rec(b"MISC", 3, _full("Great Sigil Stone")))
            + _group(0, b"CELL",
                     _cell(0x100, "Hill", door(0x1001, 1, 0x2001, flags=0x800), *hill),
                     _cell(0x200, "Plain", door(0x2001, 1, 0x1001), _placed(0x2002, 3, (90, 0, 0)),
                           *([door(0x2003, 2, 0x1003)] if hill else []))))
        return world.load(master, tmp_path)

    atlas = load("Gate.esm")
    stone, = atlas.search("Great Sigil Stone", "100", [0, 0, 0], 5)
    assert stone["getting_there"]["ref"] == "00001001" and "quest" in stone["getting_there"]["there"]
    out, *_ = atlas.search("Great Gate", "200", [0, 0, 0], 5)
    assert out["ref"] == "00002001" and "there" not in out  # and out again
    beside = load("Beside.esm", door(0x1003, 2, 0x2003, x=9000))
    stone, = beside.search("Great Sigil Stone", "100", [0, 0, 0], 5)
    assert stone["getting_there"]["ref"] == "00001003"  # a door that is there comes first, however far


@pytest.fixture
def region_atlas():
    cells = {i: world._Cell(f"Room {i}", None, None) for i in range(1, 13)}
    cells.update({
        21: world._Cell("Quay", 40, (0, 0)), 22: world._Cell("Market", 41, (0, 0)),
        23: world._Cell("Road", 0x3C, (0, 0)), 24: world._Cell("Camp", 42, (0, 0)),
    })
    books = [world._Record(100 + room, room, "BOOK", f"Study {room}", (0, 0, 0)) for room in cells]
    doors = []
    # 1 has a nearby clear region and a longer route to another region. 3 has
    # conflicting exits at the same depth, and 6 cannot return through its only door.
    for begin, end, reciprocal in (
        (1, 2, True), (2, 21, True), (2, 7, True), (7, 22, True),
        (3, 21, True), (3, 22, True), (4, 23, True), (5, 24, True), (6, 21, False),
        (8, 9, True), (9, 10, True), (10, 11, True), (11, 22, True),
    ):
        ref = 200 + len(doors)
        doors.extend((
            world._Record(ref, begin, "DOOR", "Exit", (10, 0, 0), ref + 1),
            world._Record(ref + 1, end, "DOOR", "Entry", (10, 0, 0), ref if reciprocal else None),
        ))
    return world.World(
        cells, {40: "Port", 41: "Hill Town", 0x3C: "Tamriel", 42: ""},
        [*doors, *books, world._Record(500, 1, "NPC_", "Merchant", (0, 0, 0))],
        providers={"000001F4": {"offers": ["Potion merchant"]}},
        books={f"{book.ref:08X}": ("00000001", "Block") for book in books},
    )


def test_static_book_and_service_leads_share_the_nearest_region(region_atlas, monkeypatch):
    origin = [0, 0, 0]
    [book] = region_atlas.skill_book_locations({"Block"}, "01", origin, set(), set(), 1)
    assert book["name"] == "Study 1" and book["region"] == "Port"
    monkeypatch.setattr(region_atlas, "_find_region", lambda *_: pytest.fail("region search was not cached"))
    [provider] = region_atlas.service_locations("potion merchant", "01", origin, set(), 1)
    assert provider["name"] == "Merchant" and provider["region"] == "Port"


@pytest.mark.parametrize("cell, expected", [
    (3, None), (4, None), (5, None), (6, None), (8, None), (21, "Port"), (23, None), (24, None),
])
def test_book_leads_do_not_guess_a_region_from_ambiguous_or_unsuitable_exits(region_atlas, cell, expected):
    [book] = region_atlas.skill_book_locations({"Block"}, f"{cell:X}", [0, 0, 0], set(), set(), 1)
    assert book["name"] == f"Study {cell}" and book.get("region") == expected


def test_spell_merchant_matches_spells_and_schools_without_claiming_stock(tmp_path):
    from tests.test_play_magic import _effect, _spell

    spells = b"".join(_sub(b"SPLO", struct.pack("<I", i)) for i in (8, 9, 10, 11, 8))

    def actor(fid, name, flags):
        data = struct.pack("<4xIbB2x", flags, -1, 0)
        return _rec(b"NPC_", fid, _full(name) + _sub(b"AIDT", data) + spells)

    school = _sub(b"EDID", b"REHE\0") + _full("Restore Health") + _sub(b"DATA", struct.pack("<12xI", 5))
    heal = _effect(b"REHE", 8, 0)
    advanced = _rec(
        b"SPEL", 9, _full("Remedy") + _sub(b"SPIT", struct.pack("<4I", 0, 45, 1, 0)) + heal
    )
    path = tmp_path / "Sellers.esm"
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"MGEF", _rec(b"MGEF", 7, school))
        + _group(
            0, b"SPEL", _spell(8, "Cure", heal), advanced, _spell(10, "Gift", heal, kind=2)
        )
        + _group(0, b"NPC_", actor(1, "Merchant", 0x800), actor(2, "Smith", 0x20003),
                 actor(3, "Outfitter", 0x404), actor(4, "Bookseller", 0x008))
        + _group(
            0, b"CELL", _cell(0x100, "Guild", _placed(17, 1, (0, 20, 0), kind=b"ACHR"),
                              _placed(18, 2, (20, 0, 0), kind=b"ACHR"),
                              _placed(19, 3, (50, 0, 0), kind=b"ACHR"),
                              _placed(21, 4, (75, 0, 0), kind=b"ACHR"))
        )
    )
    for _ in range(2):
        atlas = world.load(path, tmp_path)
        cur = dict(cell_id="00000100", mode=1, pos=[0, 0, 0], rot=[0, 0], nearby=[])
        s = SimpleNamespace(cur=cur, world=atlas, name_of=lambda *_: "Merchant", new_game=True)
        for query in ("repair service", "armor merchant", "weapon merchant"):
            assert [r["name"] for r in vision.survey(s, query)] == ["Smith"]
        for query in ("general merchants", "clothing merchant"):
            assert [r["name"] for r in vision.survey(s, query)] == ["Outfitter"]
        assert [r["name"] for r in vision.survey(s, "book merchant")] == ["Bookseller"]
        assert not vision.survey(s, "living book merchant")
        assert not vision.survey(s, "living general merchant")
        assert not vision.survey(s, "potion merchant")
        [seller] = vision.compact(vision.survey(s, "spell merchant Restoration"))
        assert "ref" not in seller and seller["possible_spells"] == [
            dict(name="Cure", school="Restoration", base_min_skill=0),
            dict(name="Remedy", school="Restoration", base_min_skill=25),
        ]
        [novice] = vision.survey(s, "spell merchant novice Restore Health")
        assert novice["possible_spells"] == seller["possible_spells"][:1]
        assert not vision.survey(s, "spell merchant novice Remedy")
        assert not vision.survey(s, "spell merchant Gift")
        assert not vision.survey(s, "spell merchant Conjuration")
        # AI-310: a cure query in any wording searches the spell merchants' lists.
        cure = vision.survey(s, "spell merchant cure disease")
        assert vision.survey(s, "potion merchant Cure Disease") == cure
        npc = dict(ft=35, ref="00000011", base="00000001", pos=[5, 10, 0], dead=0, hostile=0)
        cur["nearby"] = [npc]
        [seller] = vision.compact(vision.survey(s, "living spell merchant Remedy"))
        assert [spell["name"] for spell in seller["possible_spells"]] == ["Remedy"]
        assert seller["dead"] is False
        for change in ({"hostile": None}, {"hostile": 1}, {"dead": 1}, {"base": "00000002"}):
            cur["nearby"] = [{**npc, **change}]
            assert not vision.survey(s, "spell merchant Remedy")


def test_scripted_hazards_need_active_script_and_matching_live_ref(tmp_path):
    def scripted(kind, ref, label, script):
        return _rec(kind, ref, _full(label) + _sub(b"SCRI", struct.pack("<I", script)))

    p = tmp_path / "Traps.esm"
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(
            0,
            b"SCPT",
            _rec(b"SCPT", 71, _sub(b"SCTX", b"if GetDistance Player < 250\nset fTrapDamage to 5")),
            _rec(b"SCPT", 72, _sub(b"SCTX", b"; set fTrapDamage to 5\nset fTrapDamage to 0")),
            _rec(b"SCPT", 73, _sub(b"SCTX", b"Begin OnTrigger Player\nset x to GetParentRef\nx.Activate")),
        )
        + _group(0, b"FLOR", scripted(b"FLOR", 1, "Thorn", 71), scripted(b"FLOR", 2, "Grass", 72))
        + _group(0, b"ACTI", scripted(b"ACTI", 3, "Switch", 73))
        + _group(
            0,
            b"CELL",
            _cell(
                0x100,
                "Hall",
                _placed(0x11, 1, (0, 400, 0)),
                _placed(0x12, 2, (0, 120, 0)),
                _placed(0x13, 3, (0, 650, 0), extra=_sub(b"XESP", struct.pack("<II", 0x11, 0))),
                _placed(0x14, 3, (0, 100, 0), extra=_sub(b"XESP", struct.pack("<II", 0x12, 0))),
                _placed(0x15, 1, (0, 280, 0)),
                _placed(0x16, 1, (0, 200, 0)),
            ),
        )
    )
    obs = dict(
        mode=1,
        pos=[0, 0, 0],
        cell_id="100",
        rot=[0, 0, 0],
        nearby=[
            dict(ref="11", base="1", ft=31, pos=[0, 400, 0]),
            dict(ref="12", base="2", ft=31, pos=[0, 120, 0]),
            dict(ref="13", base="3", ft=18, pos=[0, 650, 0]),
            dict(ref="14", base="3", ft=18, pos=[0, 100, 0]),
            dict(ref="15", base="2", ft=31, pos=[0, 280, 0]),
        ],
    )
    for _ in range(2):
        atlas = world.load(p, tmp_path / "cache")
        s = SimpleNamespace(world=atlas, cur=obs, name_of=lambda *_: None, new_game=True)
        hits = vision.compact(vision.survey(s, "hazards"))
        assert [h["name"] for h in hits] == ["Thorn", "Trigger for Thorn"]
        assert hits[0]["proximity_check"] == 250 and "dead" not in hits[0]
        assert hits[1]["linked_trap"] == "00000011"
        assert vision.survey(s, "enemy") == []
        assert not hazards.nearby(s, dict(obs, pos=[0, 400, 1300]), limit=1200)
        near = dict(obs, pos=[0, 40, 0])
        assert hazards.approaching(s, obs, near)["name"] == "Thorn"
        assert hazards.approaching(s, near, near) is None  # can proceed, even inside a trap
        assert hazards.approaching(s, near, obs) is None
        grid = navgrid.NavGrid(pts=[(0, 0, 0), (0, 800, 0)], adj=[[1], [0]])
        hazards.prepare(s, obs, grid)
        assert grid.risk[0, 1] > 0


def test_a_walk_keeps_off_a_flame_and_goes_on():
    # AI-406: 590 walks stopped 190 to 420 units off a torch that singes only who stands in it.
    script = "begin OnTrigger Player\r\n if active == 0\n cast TrapFlame Player\n endif\nend\n"
    risk = hazards.classify(script)
    assert risk == {"effect": "trap spell", "player_trigger": True}
    for other in (script + "begin GameMode\ncast TrapFlame Player\nend",
                  script.replace("OnTrigger Player", "OnActivate"), script + "if GetDistance player < 200"):
        assert "player_trigger" not in hazards.classify(other)
    info = dict(name="Flame", type="ACTI", base="00000001", **risk)
    s = SimpleNamespace(world=SimpleNamespace(hazards={"00000011": info}))
    s.new_game = True
    before = dict(mode=1, pos=[0, 0, 0], rot=[0, 0, 0], nearby=[dict(ref="11", base="1", ft=18,
                                                                      pos=[0, 430, 0])])
    after = dict(before, pos=[0, 20, 0])
    target = {"ref": "11", "base": "1", "form_type": 18}
    grid = navgrid.NavGrid(pts=[(0, 0, 0), (0, 800, 0), (200, 0, 0), (200, 800, 0)], adj=[[1], [0], [3], [2]])
    hazards.prepare(s, before, grid)
    assert grid.risk[0, 1] > 0 and (2, 3) not in grid.risk
    assert not hazards.approaching(s, before, after)
    assert not hazards.approaching(s, after, dict(after, pos=[0, 420, 0]))
    assert not hazards.approaching(s, before, dict(after, target=target))
    info.pop("player_trigger")  # the same spell from a trap that shoots
    assert hazards.approaching(s, before, after)
    assert hazards.approaching(s, before, dict(after, target=target))["on_crosshair"]


def test_scenery_can_explain_a_local_destination_without_replacing_live_targets(tmp_path, monkeypatch):
    master = tmp_path / "Test.esm"

    def model(base, name):
        return _rec(b"STAT", base, _sub(b"MODL", b"Architecture\\" + name + b".NIF\0"))

    master.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"STAT", model(1, b"OldAltar01"), model(2, b"ShrinePlatform02"),
                 model(3, b"StatueOfSpring01"), model(4, b"HorseMarker"), model(5, b"StatueOfWinter"))
        + _group(0, b"ACTI", _rec(b"ACTI", 6, _full("Shrine of Spring")))
        + _group(0, b"DOOR", _rec(b"DOOR", 7, _full("Wooden Door")))
        + _group(0, b"CELL", _cell(0x100, "Hall",
                 _placed(11, 1, (1200, 50, 0)), _placed(12, 2, (1250, 50, 0)),
                 _placed(13, 3, (1650, 280, 260)), _placed(14, 4, (10, 0, 0)),
                 _placed(15, 5, (2500, 50, 0)), _placed(16, 1, (10, 0, 0), flags=0x800),
                 _placed(17, 1, (11, 0, 0), flags=0x20), _placed(18, 7, (50, 0, 0), link=19)),
                 _cell(0x101, "Hills", _placed(19, 7, (120, 0, 0), link=18),
                       _placed(22, 6, (6000, 0, 0)), _placed(21, 1, (1, 0, 0))))
    )
    s = SimpleNamespace(cur=dict(cell_id="100", pos=[0, 0, 0], nearby=[]), name_of=lambda *_: "Old Altar")
    for _ in range(2):
        s.world = world.load(master, tmp_path)
        here, away = vision.compact(vision.survey(s, "path to Shrine of Spring"))
        assert here["type"] == "SCENERY" and here["static"] and "ref" not in here
        assert here["pos"] == [1250, 50, 0] and "Statue" in here["name"] and "via" not in here
        assert away["type"] == "ACTI" and away["via_ref"] == "00000012"
        hit, = vision.survey(s, "path to altar")
        assert hit["pos"] == [1200, 50, 0]
        assert not vision.survey(s, "scenery horse")
        assert not vision.survey(s, "scenery shrine of winter")
        assert not vision.survey(s, "living altar")
        assert not s.world.search("altar", "100", [0, 0, 0])
        assert not vision.survey(s, "scenery old altar boy")
    monkeypatch.setattr(vision.skills, "travel", lambda session, point, door: (point, door))
    assert vision.approach(s, hit) == ([1200, 50, 0], None)
    s.cur["nearby"] = [dict(ref="21", base="6", ft=18, pos=[80, 0, 0])]
    assert not vision.survey(s, "altar")[0]["static"]


def test_restoring_activation_is_separate_from_a_trap():
    catalog = {"trapwell": "Restore Health", "better": "Restore Health"}
    script = "Begin OnActivate\nCast TrapWell Player\nCast Better player\n; cast TrapBad player"
    assert hazards.classify(script) == {"effect": "trap spell"}
    spec = hazards.classify(script, catalog)
    assert spec == {"restores": "Restore Health"}
    assert hazards.classify(script.replace("Player", "NPC"), catalog) == {"effect": "trap spell"}
    assert hazards.classify(script + "\ncast TrapBad player", catalog) == {"effect": "trap spell"}
    assert hazards.classify(script + "\nset fTrapDamage to 5", catalog) == {"effect": "impact"}
    assert not hazards.classify("cast TrapWell player", catalog)
    data = hazards.catalog(
        {10: SimpleNamespace(base=1), 11: SimpleNamespace(base=2)},
        {11: 10},
        {1: ("Well", "ACTI", 12), 2: ("Trigger", "ACTI", 13)},
        {12: spec, 13: {"trigger": True}},
    )
    s = SimpleNamespace(world=world.World({}, {}, [], data))
    item = dict(ref="A", base="1", ft=18, pos=[100, 0, 0])
    obs = dict(pos=[0, 0, 0], mode=1, nearby=[item], target=dict(ref="A", base="1", form_type=18))
    assert not s.world.hazards and not hazards.picked(s, obs)
    assert hazards.nearby(s, obs, restorative=True)[0]["restores"] == "Restore Health"
    s.cur = dict(obs, cell_id="100", rot=[0, 0, 0])
    assert vision.compact(vision.survey(s, "restoratives"))[0]["restores"] == "Restore Health"
    assert not vision.survey(s, "hazards")
    assert not hazards.nearby(s, obs, restorative=True, limit=90)
    assert not hazards.nearby(s, dict(obs, nearby=[dict(item, base="2")]), restorative=True)


def test_script_clues_are_potential_hazards_only():
    assert hazards.classify("Cast TrapCloud victim") == {"effect": "trap spell"}
    assert not hazards.classify("; Cast TrapCloud victim\nset fTrapDamage to 0")
    assert not hazards.classify("begin OnTrigger player\nactivate")
    assert not hazards.classify("cast Heal player")


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path]:
    p = tmp_path / "Synthetic.esm"
    forms = (
        _group(0, b"DOOR", _rec(b"DOOR", 1, _full("Wooden Door"))),
        _group(0, b"WEAP", _rec(b"WEAP", 2, _full("Iron Sword"), flags=0x40000)),
        _group(0, b"NPC_", _rec(b"NPC_", 3, _full("Ari the Smith"))),
        _group(0, b"CREA", _rec(b"CREA", 4, _full("Forest Wolf"))),
        _group(0, b"CONT", _rec(b"CONT", 5, _full("Armory Chest"), flags=0x20)),
        _group(0, b"CONT", _rec(b"CONT", 6, _full("Small Chest"))),
    )
    interiors = _group(
        0,
        b"CELL",
        _group(
            2,
            0,
            _group(
                3,
                0,
                _cell(
                    0x100,
                    "Armory",
                    _placed(0x110, 1, (4, 0, 0), link=0x210),
                    _placed(0x111, 1, (10, 0, 0), link=0x211),
                    _placed(0x112, 1, (80, 0, 0), link=0x121),
                    _placed(0x190, 2, (50, 0, 0)),
                    _placed(0x191, 2, (10, 0, 0)),
                    _placed(0x192, 2, (1, 0, 0), flags=0x800),
                    _placed(0x193, 2, (2, 0, 0), flags=0x20),
                    _placed(0x194, 5, (0, 0, 0)),
                    _placed(0x195, 6, (0, 20, 0), extra=_sub(b"CNTO", struct.pack("<Ii", 2, 5))),
                    _placed(0x196, 3, (10, 0, 0), kind=b"ACHR"),
                ),
                _cell(
                    0x120,
                    "Hall",
                    _placed(0x121, 1, (5, 0, 0), link=0x112),
                    _placed(0x122, 1, (30, 0, 0), link=0x141),
                ),
                _cell(0x140, "One Way Room", _placed(0x141, 1, (3, 5, 0))),
                _cell(0x160, "Unconnected Cell", _placed(0x161, 4, (9, 0, 0), kind=b"ACRE", flags=0x800)),
            ),
        ),
    )
    exteriors = _group(
        0,
        b"WRLD",
        _rec(b"WRLD", 0x3C, _full("Tamriel")),
        _group(
            1,
            0x3C,
            _cell(
                0x201,
                "",
                _placed(0x210, 1, (20, 0, 0), link=0x110),
                _placed(0x212, 2, (-2, 0, 0)),
                _placed(0x213, 2, (20000, 0, 0)),  # no cell at this coordinate
            ),
            _group(
                4,
                0,
                _group(
                    5,
                    0,
                    _cell(
                        0x200,
                        "Harbor",
                        _placed(0x211, 1, (100, 0, 0), link=0x111),
                        _placed(0x216, 1, (1, 0, 0), link=0x121, flags=0x800),
                        _placed(0x217, 1, (2, 0, 0), link=0x141, flags=0x20),
                        _placed(0x218, 4, (30, 20, 0), kind=b"ACRE"),
                        _placed(0x219, 0x10, (500, 300, 8), extra=_sub(b"XMRK", b"") + _full("Old Wharf")),
                        grid=(0, 0),
                    ),
                    _cell(0x202, "West Bank", grid=(-1, 0)),
                ),
            ),
        ),
        _rec(b"WRLD", 0x400, _full("Elsewhere")),
        _group(1, 0x400, _cell(0x401, "Elsewhere Shore", _placed(0x402, 2, (1, 0, 0)), grid=(0, 0))),
    )
    p.write_bytes(_rec(b"TES4", 0) + b"".join(forms) + interiors + exteriors)
    return p, tmp_path / "cache"


@pytest.fixture
def atlas(files: tuple[Path, Path]) -> world.World:
    return world.load(*files)


def test_search_prefers_nearby_placements_and_only_indexes_valid_records(atlas: world.World) -> None:
    hits = atlas.search(" iron SWORD  ", "0x100", [0, 0, 0], limit=10)
    assert [hit["ref"] for hit in hits] == ["00000191", "00000190", "00000212"]  # and none without a way
    assert hits[0] == {
        "ref": "00000191",
        "cell": "00000100",
        "cell_name": "Armory",
        "type": "WEAP",
        "pos": [10.0, 0.0, 0.0],
        "name": "Iron Sword",
        "static": True,
    }
    assert hits[2]["getting_there"]["ref"] == "00000110"
    assert atlas.search("items", "100", [0, 0, 0], limit=1) == hits[:1]
    assert atlas.search("WEAP", "100", [0, 0, 0], limit=1) == hits[:1]
    assert atlas.search("Armory Chest", "100", [0, 0, 0]) == []
    assert [hit["ref"] for hit in atlas.search("containers", "100", [0, 0, 0])] == ["00000195"]
    assert atlas.search("00000195", "100", [0, 0, 0])[0]["name"] == "Small Chest"  # by its reference
    assert atlas.search("", "100", [0, 0, 0]) == []
    assert atlas.search("door", "100", [0, 0, 0], limit=0) == []


def test_a_creature_switched_off_is_only_in_the_search_with_the_save(atlas: world.World) -> None:
    # The Gatekeeper stands before his gate eight times, switched off until the quest wants him (AI-516).
    here, name = ("160", [0, 0, 0]), "Forest Wolf"
    assert "00000160" not in [hit["cell"] for hit in atlas.search(name, *here)]
    on = whereabouts.Place(0x160, (9.0, 1.0, 0.0), 0x409, False)
    hits = atlas.search(name, *here, where=lambda ref: on if ref == 0x161 else None)
    assert hits[0]["pos"] == [9.0, 1.0, 0.0] and hits[0]["at_save"] and hits[0]["type"] == "SPAWN"


def test_type_search_with_enough_source_items_does_not_scan_other_cells(
    atlas: world.World, monkeypatch: pytest.MonkeyPatch
) -> None:
    space = atlas._space
    assert atlas.atlas  # the doors of all places are looked at once

    def source_only(cell: int) -> world.Space:
        assert cell == 0x100, f"scanned cell {cell:08X} even though the source had enough items"
        return space(cell)

    monkeypatch.setattr(atlas, "_space", source_only)
    hits = atlas.search("item", "100", [0, 0, 0], limit=2)
    assert [hit["ref"] for hit in hits] == ["00000191", "00000190"]


def test_a_person_comes_before_the_house_that_bears_their_name() -> None:
    # life_01: "Vilena Donton" gave eight doors and rooms of her home. She takes new members at the guild.
    from vibqa.play import vision

    cells = {1: world._Cell("Weynon House", None, None), 2: world._Cell("Fighters Guild", None, None)}
    doors = [world._Record(ref, 1, "DOOR", "Vilena Donton's House", (ref, 0, 0), None, None)
             for ref in range(10, 20)]
    vilena = world._Record(30, 2, "NPC_", "Vilena Donton", (0, 0, 0), None, None)
    ways = [world._Record(40, 1, "DOOR", "Way out", (0, 0, 0), 41),
            world._Record(41, 2, "DOOR", "Way out", (0, 0, 0), 40)]
    atlas = world.World(cells, {}, [*doors, *ways, vilena])
    first, second = atlas.search("Vilena Donton", "1", [0, 0, 0], 2)
    assert first["type"] == "SPAWN" and first["cell_name"] == "Fighters Guild" and second["ref"] == "0000000A"
    # Two of the doors are loaded here and are listed first otherwise.
    near = [dict(ref=f"{ref:X}", base="1", ft=24, pos=[ref, 0, 0]) for ref in (10, 11)]
    s = SimpleNamespace(world=atlas, cur=dict(cell_id="1", pos=[0, 0, 0], rot=[0, 0, 0], nearby=near,
                                              nearby_ok=True), name_of=lambda *_: "Vilena Donton's House")
    names = [h["name"] for h in vision.survey(s, "Vilena Donton")]
    assert names[:2] == ["Vilena Donton", "Vilena Donton's House"]


def test_the_signs_on_the_roads_do_not_hide_the_city() -> None:
    # onward_try_016 asked for "Cheydinhal": two signs came first, and it walked to one of them.
    cells = {1: world._Cell("Hills", None, None), 2: world._Cell("Cheydinhal", None, None)}
    signs = [world._Record(ref, 1, "ACTI", "Cheydinhal", (ref, 0, 0), None, None) for ref in range(10, 20)]
    gate = world._Record(30, 1, "DOOR", "Door to Cheydinhal", (9000, 0, 0), None, None)
    shrine = world._Record(40, 1, "ACTI", "Shrine of Sanguine", (0, 0, 0), None, None)
    atlas = world.World(cells, {}, [*signs, gate, shrine])
    assert [hit["ref"] for hit in atlas.search("Cheydinhal", "1", [0, 0, 0])] == ["0000001E"]
    assert world.World(cells, {}, signs).search("Cheydinhal", "1", [0, 0, 0])  # nothing else bears the name
    # A Daedric shrine has a place on the map of the same name, and is no sign.
    assert atlas.search("Shrine of Sanguine", "1", [0, 0, 0]) and not world.is_road_sign("Shrine of Sanguine")


def test_the_town_itself_comes_before_what_only_has_its_name_in_it() -> None:
    # batch1_knight_215 asked for "Bravil", was led to a door on the bed of the bay, and drowned.
    cells = {1: world._Cell("Bay", 0x3C, (0, 0)), 2: world._Cell("Bravil", 0x400, (0, 0)),
             3: world._Cell("Bravil Wizard's Grotto", None, None), 4: world._Cell("Silverhome", None, None)}
    rows = [(10, 1, "Trap Door", 100, 11), (11, 3, "Ladder", 0, 10), (20, 1, "Gate Door", 9000, 21),
            (21, 2, "Gate Door", 0, 20), (30, 4, "Door", 0, 31), (31, 2, "Door", 50, 30)]
    atlas = world.World(cells, {}, [world._Record(ref, cell, "DOOR", name, (x, 0, 0), link, None)
                                    for ref, cell, name, x, link in rows])
    names = [hit["name"] for hit in atlas.search("Bravil", "1", [0, 0, 0])]
    assert names[:2] == ["Gate Door to Bravil", "Trap Door to Bravil Wizard's Grotto"]
    assert atlas.search("Bravil", "4", [0, 0, 0])[0]["ref"] == "0000001E"  # out of the house she is in


def test_type_search_keeps_source_priority_and_distance_name_ref_ties() -> None:
    atlas = world.World(
        {
            1: world._Cell("Source", 0x3C, (0, 0)),
            2: world._Cell("Neighbor", 0x3C, (1, 0)),
            3: world._Cell("Another World", 0x400, (0, 0)),
        },
        {0x3C: "Tamriel", 0x400: "Elsewhere"},
        [
            world._Record(0x30, 1, "WEAP", "Steel Axe", (4000, 0, 0)),
            world._Record(0x20, 1, "WEAP", "Iron Axe", (4000, 0, 0)),
            world._Record(0x10, 1, "WEAP", "Iron Axe", (4000, 0, 0)),
            world._Record(0x40, 2, "WEAP", "Closest Axe", (4096, 0, 0)),
            world._Record(0x50, 3, "WEAP", "Axe in another space", (4095, 0, 0)),
        ],
    )
    position = [4095, 0, 0]
    expected = ["00000010", "00000020", "00000030", "00000040", "00000050"]
    for query in ("item", "axe"):
        for limit in (2, 4, 5):
            assert [hit["ref"] for hit in atlas.search(query, "1", position, limit)] == expected[:limit]


def test_exterior_land_route_does_not_abandon_connected_path_at_a_long_wall():
    pts = [(0, 0, 0), (0, 8000, 0), (2000, 8000, 0), (2000, 0, 0)]
    grid = navgrid.NavGrid(pts, [[1], [0, 2], [1, 3], [2]])
    start, goal = list(pts[0]), list(pts[-1])
    assert grid.route(start, goal) == [goal]  # open water
    assert grid.route(start, goal, off_factor=6)[1:3] == [list(p) for p in pts[1:3]]
    assert grid.route(start, goal, off_factor=6, max_expand=1) == [goal]
    assert grid.route(start, goal, off_factor=6, avoid=[list(pts[2])]) == [goal]


@pytest.mark.parametrize("query", ["path to Market", "Shopkeeper"])
def test_survey_chooses_gate_by_walk_on_both_sides_of_city_wall(query):
    cells = {
        1: world._Cell("Town", 42, (0, 0)), 2: world._Cell("", 60, (0, 0)),
        3: world._Cell("Market", None, None),
    }
    start, far, goal = (0, 0, 0), (4000, 0, 0), (2000, 0, 0)
    atlas = world.World(cells, {}, [
        world._Record(10, 1, "DOOR", "Gate", start, 11),
        world._Record(11, 2, "DOOR", "Gate", start, 10),
        world._Record(12, 1, "DOOR", "Gate", far, 13),
        world._Record(13, 2, "DOOR", "Gate", far, 12),
        world._Record(14, 2, "DOOR", "Door", goal, 15),
        world._Record(15, 3, "DOOR", "Door", start, 14),
        world._Record(16, 3, "NPC_", "Shopkeeper", start),
    ])
    s = SimpleNamespace(
        world=atlas, cur=dict(mode=1, cell_id="01", pos=list(start), nearby=[], nearby_ok=True),
    )
    assert vision.survey(s, query)[0]["getting_there"]["ref"] == "0000000A"
    city = navgrid.NavGrid([start, far], [[1], [0]])
    s.nav = navgrid.NavGrid(
        [start, (0, 8000, 0), (2000, 8000, 0), goal, far],
        [[1], [0, 2], [1, 3], [2, 4], [3]], exteriors={42: city},
    )
    hit = vision.survey(s, query)[0]
    assert hit["getting_there"]["ref"] == "0000000C"
    row = vision.compact([hit])[0]
    assert row["via_ref"] == "0000000C" and row["dist"] == 4000
    assert row["walk_after_gate"] == 2000
    if query == "Shopkeeper":
        assert "ref" not in row and row["type"] == "SPAWN"
    s.survey_query, s.survey_cell, s.survey = query, "01", [hit]
    view = {"target": {"type": "DOOR", "ref": "0000000A"}}
    vision.refresh_survey(s, view)
    assert view["route_step"]["approach"] == {"type": "travel", "option": 0}
    assert view["route_step"]["different_door_targeted"] == "0000000A"
    view = {"target": {"type": "DOOR", "ref": "0000000C"}}
    vision.refresh_survey(s, view)
    assert view["route_step"]["at_gate"] == "0000000C"
    assert "approach" not in view["route_step"]
    # Crossing the gate must resolve the query again against the new world.
    s.cur.update(cell_id="02", pos=list(far))
    view = {}
    vision.refresh_survey(s, view)
    assert s.survey_cell == "02" and view["survey_query"] == query
    assert view["survey"][0].get("via_ref") != "0000000C"
    assert view["survey"][0]["dist"] == 2000
    # Unrelated cell changes discard the query and all stale live options.
    s.cur.update(cell_id="04")
    view = {}
    vision.refresh_survey(s, view)
    assert not s.survey and not s.survey_query and not view


def test_what_is_in_this_land_comes_before_its_namesakes_behind_an_oblivion_gate() -> None:
    # rt_shara_08 stood before the tower and looked for its Sigil Stone: the stones of Tamriel came first.
    # rt_shara_12 left the plane twice for one of them, so they are not named at all (AI-586).
    rec = world._Record
    atlas = world.World(
        {1: world._Cell("Plane", 7, (0, 0)), 2: world._Cell("Tower", None, None),
         3: world._Cell("Sigillum", None, None), 4: world._Cell("Hills", 8, (0, 0)),
         5: world._Cell("Museum", None, None)}, {},
        [rec(10, 1, "DOOR", "Oblivion Gate", (10, 0, 0), 11),
         rec(11, 4, "DOOR", "Oblivion Gate", (0, 0, 0), 10),
         rec(12, 1, "DOOR", "Tower Portal", (9000, 0, 0), 13), rec(13, 2, "DOOR", "Way out", (0, 0, 0), 12),
         rec(14, 2, "DOOR", "Upper door", (0, 0, 0), 15), rec(15, 3, "DOOR", "Lower door", (0, 0, 0), 14),
         rec(16, 4, "DOOR", "Museum", (0, 0, 0), 17), rec(17, 5, "DOOR", "Hills", (0, 0, 0), 16),
         rec(20, 3, "ACTI", "Sigil Stone", (0, 0, 0)), rec(21, 4, "ACTI", "Sigil Stone", (0, 0, 0)),
         rec(22, 5, "ACTI", "Sigil Stone", (0, 0, 0))])

    def found(cell):
        return [(h["cell"], h.get("beyond_gate")) for h in atlas.search("Sigil Stone", cell, [0, 0, 0])]

    assert found("1") == found("2") == [("00000003", None)]
    assert found("4") == [("00000004", None), ("00000005", None)]
    assert [h.get("beyond_gate") for h in atlas.search("Museum", "1", [0, 0, 0])] == [True]


def test_remote_placements_include_the_walk_after_a_load_door() -> None:
    atlas = world.World(
        {
            1: world._Cell("Shop", None, None),
            2: world._Cell("Market", 2, (0, 0)),
            3: world._Cell("Hills", 3, (0, 0)),
        },
        {},
        [
            world._Record(10, 1, "DOOR", "Exit", (1, 0, 0), 11),
            world._Record(11, 2, "DOOR", "Shop", (8000, 0, 0), 10),
            world._Record(12, 2, "DOOR", "East", (8100, 0, 0), 13),
            world._Record(13, 3, "DOOR", "Town", (9000, 0, 0), 12),
            world._Record(14, 2, "DOOR", "West", (7800, 0, 0), 15),
            world._Record(15, 3, "DOOR", "Town", (-7000, 0, 0), 14),
            world._Record(20, 3, "FLOR", "Mint", (10, 0, 0)),
            world._Record(21, 3, "FLOR", "Mint", (-6990, 0, 0)),
            world._Record(22, 3, "FLOR", "Mint", (9030, 0, 0)),
        ],
    )
    hits = atlas.search("Mint", "1", [0, 0, 0], limit=2)
    assert [h["pos"][0] for h in hits] == [9030, -6990]
    assert {h["getting_there"]["ref"] for h in hits} == {"0000000A"}
    hits = atlas.search("Mint", "2", [8000, 0, 0], limit=2)
    assert [h["getting_there"]["name"] for h in hits] == ["East to Hills", "West to Hills"]


def test_spawn_queries_are_historical_placements_without_actor_targets(atlas: world.World) -> None:
    npc = atlas.search("Ari the Smith", "100", [0, 0, 0])
    assert npc == atlas.search("NPC_", "100", [0, 0, 0])
    creature = atlas.search("creature", "200", [0, 0, 0])
    assert creature[0]["name"] == "Forest Wolf"
    assert npc[0]["pos"] == [10.0, 0.0, 0.0]
    for hit in (*npc, *creature):
        assert hit["ref"] is None and hit["type"] == "SPAWN" and hit["static"] is True
        assert hit.keys().isdisjoint({"dead", "hostile", "inventory", "loot"})


def test_worldspace_and_cell_follow_exterior_coordinates_only_within_that_world(atlas: world.World) -> None:
    sword, *_ = atlas.search("Iron Sword", "202", [-2, 0, 0])
    assert sword["cell"] == "00000202" and sword["worldspace"] == "0000003C"
    assert sword["pos"] == [-2.0, 0.0, 0.0]
    marker, *_ = atlas.search("Old Wharf", "200", [0, 0, 0])
    assert marker["type"] == "PLACE" and marker["pos"] == [500.0, 300.0, 8.0]
    assert atlas.same_space("0x200", "202") and atlas.same_space("100", "00000100")
    assert not atlas.same_space("200", "401") and not atlas.same_space("100", "120")
    assert not atlas.same_space("999", "999")
    assert atlas.worldspace("200") == "0000003C" and atlas.worldspace("401") == "00000400"
    assert atlas.worldspace("100") is None and atlas.worldspace("999") is None


def _first(atlas: world.World, source: str, destination: str, pos: list[float]) -> str | None:
    """The first door on the way to that place."""
    way = atlas.atlas.plan((int(source, 16), pos), (int(destination, 16), None))
    return f"{way.steps[0][0].ref:08X}" if isinstance(way, Way) and way.steps else None


def test_the_first_door_of_the_shortest_way(atlas: world.World) -> None:
    assert _first(atlas, "200", "120", [0, 0, 0]) == "00000210"
    assert _first(atlas, "120", "202", [0, 0, 0]) == "00000121"
    assert _first(atlas, "120", "140", [0, 0, 0]) == "00000122"
    for source, destination in [("140", "120"), ("200", "202"), ("200", "401"), ("100", "160")]:
        assert _first(atlas, source, destination, [0, 0, 0]) is None
    door = atlas._describe(atlas._by_ref[0x210])
    assert door["cell"] == "00000200" and door["destination"] == "00000100"
    assert door["destination_ref"] == "00000110" and door["destination_name"] == "Armory"
    assert door["pos"] == [20.0, 0.0, 0.0] and door["approach"] == [1.0, 2.0, 3.0, 0.5]
    assert "approach" not in atlas._describe(atlas._by_ref[0x122])


def test_static_cache_round_trips_places_and_door_routes(
    files: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    original = world.load(*files)

    def unexpected_build(p: Path) -> None:
        pytest.fail(f"rebuilt index for {p}")

    monkeypatch.setattr(world, "_index", unexpected_build)
    cached = world.load(*files)
    assert cached.search("places", "200", [0, 0, 0]) == original.search("places", "200", [0, 0, 0])
    assert _first(cached, "120", "202", [50, 0, 0]) == _first(original, "120", "202", [50, 0, 0])


def test_lock_keys_are_static_links_and_check_carried_counts_separately(tmp_path):
    from types import SimpleNamespace

    from vibqa.play import esm_names, skills

    def lock(ref, key):
        return _placed(ref, 1, (0, 0, 0), extra=_sub(b"XLOC", struct.pack("<III", 100, key, 0)))

    p = tmp_path / "Locks.esm"
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"KEYM", _rec(b"KEYM", 0x72, _full("Brass Key")))
        + _group(0, b"CONT", _rec(b"CONT", 1, _full("Chest")))
        + _group(0, b"CELL", _cell(0x100, "Study", lock(0x110, 0x72), lock(0x111, 0)))
    )
    for _ in range(2):
        assert [r.ref for r in world.load(p, tmp_path).lock_leads(0x100)] == [0x111]
        index = esm_names.load_index(p, tmp_path)
        assert index.lock_keys == {"00000110": "00000072"}
    session = SimpleNamespace(names_index=index, name_of=index.name_of)
    bag = {"items": [{"id": "72", "count": 0}, {"id": "99", "count": 1}]}
    obs = {"possessions": bag}
    assert skills.lock_key(session, obs, "00000111") is None
    assert skills.lock_key(session, obs, "00000110")["carried"] is None
    bag["items_complete"] = True
    assert skills.lock_key(session, obs, "00000110")["carried"] is False
    bag["items"][0]["count"] = 1
    assert skills.lock_key(session, obs, "00000110") == {
        "id": "00000072",
        "name": "Brass Key",
        "carried": True,
    }


def test_city_departures_compete_with_nearby_shops_but_distant_cities_do_not():
    cells = {
        1: world._Cell("City", 50, (0, 0)),
        2: world._Cell("Wilderness", 60, (0, 0)),
        3: world._Cell("Shop", None, None),
    }
    doors = [
        world._Record(i, 1, "DOOR", "Entrance", (i, 0, 0), 100 + i) for i in range(1, 12)
    ] + [world._Record(100 + i, 3, "DOOR", "Exit", (0, 0, 0), i) for i in range(1, 12)]
    for i, dist in enumerate([3500, 6000, 50000], start=20):
        doors.extend([
            world._Record(i, 1, "DOOR", "City Door", (dist, 0, 0), 100 + i),
            world._Record(100 + i, 2, "DOOR", "Entry", (dist, 0, 0), i),
        ])
    atlas = world.World(cells, {}, doors)
    exits = atlas.exits("1", [0, 0, 0], None, 8)
    assert [int(e["ref"], 16) for e in exits] == [20, 21, 1, 2, 3, 4, 5, 6]
    assert atlas.exits("1", [0, 0, 0], None, 1) == exits[:1]
    assert len(atlas.exits("3", [0, 0, 0], None, 8)) == 8


def test_exit_door_search_uses_direct_links_prioritizing_onward_routes(atlas: world.World) -> None:
    from types import SimpleNamespace

    from vibqa.play import vision

    session = SimpleNamespace(
        cur={
            "pos": [0, 0, 0],
            "cell_id": "00000120",
            "nearby": [
                {"ft": 24, "ref": "999", "pos": [1, 0, 0]},
                {"ft": 24, "ref": "122", "pos": [29, 0, 0]},
            ],
        },
        name_of=lambda ref, base: "Gate" if ref == "00000999" else "Door",
        world=atlas,
        area_history=["00000100", "00000120"],
    )
    for query in ("exit door", "exits"):
        exits = vision.compact(vision.survey(session, query))
        assert [e["leads_to"] for e in exits] == ["One Way Room", "Armory"]
        assert exits[0]["ref"] == "00000122" and not exits[0]["static"]
        assert exits[1]["back_to_previous"] and exits[1]["static"] and "ref" not in exits[1]
    assert atlas.exits("140", [0, 0, 0], None, 8) == []  # unpaired landing
    assert atlas.exits("DEAD", [0, 0, 0], None, 8) == []

def test_a_path_query_skips_items_named_after_the_place():
    # AI-313: "path to Anvil" in Chorrol returned five "Guide to Anvil" books.
    from vibqa.play import vision

    assert vision._named_item({"type": "BOOK", "name": "Guide to Anvil"}, "anvil")
    assert not vision._named_item({"type": "BOOK", "name": "Guide to Anvil"}, "guide to anvil")
    assert not vision._named_item({"type": "DOOR", "name": "Door to Anvil"}, "anvil")


def test_the_way_out_passes_the_fewest_doors_and_leaves_out_shut_ones() -> None:
    def door(ref, cell, link, x):
        return world._Record(ref, cell, "DOOR", "Door", (x, 0.0, 0.0), link, (x, 0.0, 0.0, 0.0))

    cells = {1: world._Cell("Cellar", None, None), 2: world._Cell("Hall", None, None),
             3: world._Cell("Tunnel", None, None), 4: world._Cell("Street", 0x3C, (0, 0))}
    doors = [door(10, 1, 11, 500.0), door(11, 2, 10, 0.0),  # cellar and hall
             door(20, 1, 21, 10.0), door(21, 3, 20, 0.0),  # cellar and tunnel, nearer
             door(30, 3, 31, 9000.0), door(31, 2, 30, 50.0),  # tunnel and hall
             door(40, 2, 41, 100.0), door(41, 4, 40, 0.0)]  # hall and street
    atlas = world.World(cells, {}, doors)
    here = [0.0, 0.0, 0.0]
    assert atlas.way_out("1", here) == world.fmt_id(10)
    assert atlas.way_out("1", here, {world.fmt_id(10)}) == world.fmt_id(20)
    assert atlas.way_out("2", here) == world.fmt_id(40)
    assert atlas.way_out("2", here, {world.fmt_id(40)}) is None
    assert atlas.way_out("4", here) is None


def test_a_name_is_found_as_the_game_spells_it():
    # AI-418: "runestone" and "Captain Burd" found nothing. They are the Hestra Rune Stone and Burd.
    def row(ref, kind):
        return SimpleNamespace(ref=ref, kind=kind)

    atlas = world.World({}, {}, [], {})
    atlas._by_name = {"hestra rune stone": [row(1, "ACTI")], "burd": [row(2, "NPC_")],
                      "captain steffan": [row(3, "NPC_")], "iron sword": [row(4, "WEAP")]}
    assert atlas.spelled("Runestone") == "rune stone" and atlas.spelled("runestones") == "rune stone"
    assert atlas.spelled("Captain Burd") == "burd"
    assert atlas.spelled("rune stone") is None and atlas.spelled("steffan") is None  # found as they are
    assert atlas.spelled("rusty iron sword") is None and atlas.spelled("Baurus") is None  # a thing, nobody
    # AI-500: the bed is asked for, not whose house it is in.
    assert atlas.spelled("Bed in Burd's House") is None and atlas.spelled("Bed near Captain Burd") is None


def test_any_placed_thing_is_found_by_its_reference(monkeypatch):
    handle = SimpleNamespace(ref=0x1001442, kind="ACTI", name="Turn Handle", cell=1)
    atlas = world.World({}, {}, [], {})
    other = SimpleNamespace(ref=7, kind="ACTI", name="Turn Handle")
    atlas._by_type = {"ACTI": {"turn handle": [handle, other]}}
    monkeypatch.setattr(atlas, "_rank_matches", lambda matches, *a, **k: matches)
    assert atlas.search("01001442", "00000001", [0, 0, 0]) == [handle]
    assert atlas.search("01001443", "00000001", [0, 0, 0]) == []


def test_what_lies_in_a_room_without_a_way_in_is_not_offered():
    """"Blind Watcher's Eye" lies in The Waiting Room, which no door leads into. Urzara set out 22 times."""
    cells = {1: world._Cell("Hills", 60, (0, 0)), 2: world._Cell("Museum", None, None),
             3: world._Cell("The Waiting Room", None, None), 4: world._Cell("New House", None, None)}
    atlas = world.World(cells, {60: "Tamriel"}, [
        world._Record(10, 1, "DOOR", "Door", (0, 0, 0), 11),
        world._Record(11, 2, "DOOR", "Door", (0, 0, 0), 10),
        world._Record(12, 1, "DOOR", "Door", (9, 0, 0), later=True, opens_to=13),  # its quest brings it
        world._Record(13, 4, "DOOR", "Door", (0, 0, 0), 12),
        *(world._Record(20 + cell, cell, "MISC", "Eye", (1, 0, 0)) for cell in (2, 3)),
        world._Record(25, 3, "NPC_", "Haskill", (1, 0, 0)),
        world._Record(33, 3, "DOOR", "Door", (0, 0, 0), 34),
        world._Record(34, 3, "DOOR", "Door", (5, 0, 0), 33)])

    def found(cell, name="Eye", **more):
        return [hit["cell_name"] for hit in atlas.search(name, cell, [0, 0, 0], **more)]

    assert atlas._no_way_in == {3}
    assert found("1") == ["Museum"]
    assert found("3") == ["The Waiting Room"]  # for whoever is in there
    there = SimpleNamespace(cell=3, pos=(1, 0, 0), gone=False, dead=False, door=None, holder=None, news=None)
    assert found("1", "Haskill") == []
    assert found("1", "Haskill", where={25: there}.get) == ["The Waiting Room"]  # the save says so


def test_a_person_is_found_by_part_of_their_name():
    # The journal said "Countess Carvain", and nobody by that name was known. "Countess Valga" found only the
    # door of her bedroom.
    def rows(*kinds):
        return [SimpleNamespace(ref=i, kind=kind) for i, kind in enumerate(kinds)]

    atlas = world.World({}, {}, [], {})
    atlas._by_name = {
        "countess narina carvain": rows("NPC_"), "countess arriana valga": rows("NPC_"),
        "countess valga s bedchambers": rows("DOOR"), "brother martin": rows("NPC_"), "baurus": rows("NPC_"),
        "imperial watch captain": rows("NPC_"), "imperial legion captain": rows("NPC_"),
        "iron war axe": rows("WEAP")}
    assert atlas.whole_name("Countess Carvain") == "countess narina carvain"
    assert atlas.whole_name("Countess Valga") == "countess arriana valga"
    for query in ("Brother Martin", "Baurus", "Imperial Captain", "iron axe", "Countess", ""):
        assert atlas.whole_name(query) is None  # found as it is, more than one, a thing, or too little said


def test_where_released_prisoners_are_put_is_no_door(tmp_path):
    # shara_after_047 looked for the one of Castle Bruma above her head, and gave up a quest (AI-433).
    path, marker = tmp_path / "jail.esm", esm_names.PRISON_MARKER
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"DOOR", _rec(b"DOOR", marker, _full("Door")),
                                  _rec(b"DOOR", 13, _full("Door")))
        + _group(0, b"CELL",
                 _cell(1, "Yard", _placed(21, 13, (900, 0, 0), link=22),
                       _placed(23, marker, (9, 0, 0), link=24)),
                 _cell(2, "Jail", _placed(22, 13, (0, 0, 0), link=21),
                       _placed(24, marker, (5, 0, 0), link=23))))
    assert set(world.load(path, tmp_path)._by_ref) == {21, 22}
    assert esm_names.load_index(path, tmp_path).load_doors == {"00000015", "00000016"}
    rows = [dict(ref=ref, base=base, ft=24, pos=[9, 0, 0]) for ref, base in (("17", "0x4"), ("15", "0xD"))]
    assert [r["ref"] for r in P.nearby_raw({"pos": [0, 0, 0], "nearby": rows})] == ["00000015"]


def test_a_smith_whose_name_others_share_is_not_sent_for():
    from vibqa.play.world import World

    rows = [SimpleNamespace(name=n) for n in ("Porter", "Porter", "Varel")]
    here = SimpleNamespace(_providers=rows, service_locations=lambda *a: [{"name": r.name} for r in rows[1:]])
    assert World.smiths(here, "0x1", [0.0, 0.0, 0.0]) == [{"name": "Varel"}]


def _floor(space, doors, *spots, down=True):
    return outside.Island(space, frozenset(doors), outside._tiles(spots), down)


def _bridge():
    """A bridge at 3,000 between the gates of a city and a university, over land with a cave and the main gate
    of the city: rt_life_08 came out on it for the cave (AI-590)."""
    land, city, school, cave = 1, 2, 3, 4
    door = {
        "to_school": (10, land, (0.0, 0.0, 3000.0), 11), "school": (11, school, (0.0, 0.0, 0.0), 10),
        "to_city": (12, land, (0.0, 600.0, 3000.0), 13), "city": (13, city, (0.0, 0.0, 0.0), 12),
        "main_out": (14, city, (3000.0, 0.0, 0.0), 15), "main_in": (15, land, (-9000.0, 0.0, 0.0), 14),
        "to_cave": (16, land, (4000.0, 0.0, 0.0), 17), "cave": (17, cave, (0.0, 0.0, 0.0), 16),
    }
    rows = [world._Record(ref, cell, "DOOR", name, at, link, (*at, 0.0)) for name, (ref, cell, at, link)
            in door.items()]
    rows += [world._Record(20, land, "PLACE", "Cave", (4000.0, 0.0, 0.0)),
             world._Record(21, school, "PLACE", "School", (0.0, 10.0, 0.0)),
             world._Record(22, land, "PLACE", "Inn", (9000.0, 0.0, 0.0))]
    atlas = world.World(
        {land: world._Cell("", 60, (0, 0)), city: world._Cell("City", 75, (0, 0)),
         school: world._Cell("School", 76, (0, 0)), cave: world._Cell("Cave", None, None)},
        {60: "", 75: "City", 76: "School"}, rows)
    atlas.part([_floor(60, {10, 12}, *((0.0, 40.0 * i, 3000.0) for i in range(16)), down=False)])
    return atlas


ON_IT, BELOW_IT = [0.0, 290.0, 3010.0], [0.0, 290.0, 20.0]


def test_from_an_island_only_its_doors_lead_on():
    atlas = _bridge()
    assert {d["ref"] for d in atlas.exits("01", ON_IT, None, 8)} == {"0000000A", "0000000C"}
    way = atlas.search("cave", "01", ON_IT, limit=1)[0]
    assert way["getting_there"]["ref"] == "0000000C" and way["doors"] == 2
    assert atlas.open_land("01", ON_IT)[0] == "0000000C"
    assert _first(atlas, "01", "04", ON_IT) == "0000000C"


def test_from_below_the_bridge_the_way_up_is_through_the_city():
    atlas = _bridge()
    assert {d["ref"] for d in atlas.exits("01", BELOW_IT, None, 8)} == {"0000000F", "00000010"}
    assert _first(atlas, "01", "03", BELOW_IT) == "0000000F"
    assert "getting_there" not in atlas.search("cave", "01", BELOW_IT, limit=1)[0]


def test_nobody_leaves_a_house_by_its_balcony():
    """AI-633: the upper door of Benirus Manor leads to Anvil too, and rt_life_14 stood on the balcony."""
    town, house = 1, 2
    cells = {town: world._Cell("Town", 75, (0, 0)), house: world._Cell("Manor", None, None)}
    rows = [world._Record(0x10, town, "DOOR", "Door", (0.0, 0.0, 387.0), 0x11, (0.0, -60.0, 297.0, 0.0)),
            world._Record(0x11, house, "DOOR", "Door", (0.0, 0.0, 100.0), 0x10, (0.0, 0.0, 20.0, 0.0)),
            world._Record(0x12, town, "DOOR", "Door", (10.0, 0.0, 669.0), 0x13, (10.0, -40.0, 594.0, 0.0)),
            world._Record(0x13, house, "DOOR", "Door", (0.0, 0.0, 340.0), 0x12, (0.0, 0.0, 270.0, 0.0)),
            world._Record(0x20, town, "NPC_", "Arvin", (900.0, 0.0, 300.0))]
    atlas = world.World(cells, {75: "Anvil"}, rows)
    atlas.part([_floor(75, {0x12}, (10.0, -40.0, 594.0))])
    upstairs = atlas.search("Arvin", "02", [0.0, 0.0, 270.0], limit=1)[0]
    assert upstairs["getting_there"]["ref"] == "00000011"
    assert atlas.way_out("02", [0.0, 0.0, 270.0]) == "00000011"


def test_a_stone_that_hangs_in_the_air_is_not_the_one_beyond_the_gate():
    """AI-617: rt_life_12 stood before the open gate, and was sent under the stone of the siege engine."""
    land, plane, tower = 1, 2, 3
    cells = {land: world._Cell("", 60, (0, 0)), plane: world._Cell("Plane of Oblivion", 77, (0, 0)),
             tower: world._Cell("Sigillum Sanguis", None, None)}
    at = (900.0, 0.0, 0.0)
    rows = [world._Record(0x10, land, "DOOR", "Oblivion Gate", at, 0x11, (*at, 0.0)),
            world._Record(0x11, plane, "DOOR", "Oblivion Gate", (0.0, 0.0, 0.0), 0x10, (0.0, 0.0, 0.0, 0.0)),
            world._Record(0x12, plane, "DOOR", "Door", (90.0, 0.0, 0.0), 0x13, (90.0, 0.0, 0.0, 0.0)),
            world._Record(0x13, tower, "DOOR", "Door", (0.0, 0.0, 0.0), 0x12, (0.0, 0.0, 0.0, 0.0)),
            world._Record(0x20, land, "ACTI", "Sigil Stone", (300.0, 0.0, 1138.0)),
            world._Record(0x21, tower, "ACTI", "Sigil Stone", (1.0, 32.0, 339.0)),
            world._Record(0x22, land, "ACTI", "Shrine", (300.0, 0.0, 400.0)),
            world._Record(0x23, land, "CONT", "Chest", (300.0, 0.0, 900.0))]
    atlas = world.World(cells, {60: "", 77: "Plane"}, rows)
    first = atlas.search("sigil stone", "01", [0.0, 0.0, 0.0], limit=4)
    assert [h["ref"] for h in first] == ["00000020"]
    paths = navgrid.NavGrid([(0.0, 0.0, 0.0), (300.0, 0.0, 0.0)], [[1], [0]])
    looks = []
    atlas.hanging(paths, SimpleNamespace(height=lambda space, x, y: 0.0),
                  lambda cell, pos: looks.append((cell, pos[2])) or pos[2] == 900.0)  # a ruin bears the chest
    assert not looks  # only when somebody asks
    assert atlas.hangs("00000020") and not atlas.hangs("00000022") and not atlas.hangs(None)
    assert not atlas.hangs("00000023") and atlas.hangs("00000020")
    assert looks == [(land, 1138.0), (land, 900.0)]  # once each
    hits = atlas.search("sigil stone", "01", [0.0, 0.0, 0.0], limit=4)
    assert [h["ref"] for h in hits] == ["00000021", "00000020"]
    assert hits[0]["getting_there"]["ref"] == "00000010"


def _upstairs(front: bool, down: bool = True) -> world.World:
    """A house with a door to a balcony, and with `front` one to the street."""
    cells = {1: world._Cell("", 75, (0, 0)), 2: world._Cell("House", None, None)}
    rows = [world._Record(0x12, 1, "DOOR", "Door", (900.0, 0.0, 560.0), 0x13, (900.0, -40.0, 500.0, 0.0)),
            world._Record(0x13, 2, "DOOR", "Door", (0.0, 0.0, 400.0), 0x12, (0.0, 0.0, 400.0, 0.0)),
            world._Record(0x20, 1, "NPC_", "Arvin", (900.0, 0.0, 0.0)),
            world._Record(0x21, 1, "CONT", "Chest", (930.0, -40.0, 505.0))]
    if front:
        rows += [world._Record(0x10, 1, "DOOR", "Door", (0.0, 0.0, 60.0), 0x11, (0.0, -60.0, 0.0, 0.0)),
                 world._Record(0x11, 2, "DOOR", "Door", (0.0, 600.0, 0.0), 0x10, (0.0, 600.0, 0.0, 0.0))]
    atlas = world.World(cells, {75: "Passwall"}, rows)
    atlas.part([_floor(75, {0x12}, (900.0, -40.0, 500.0), down=down)])
    return atlas


def test_a_house_is_left_by_the_door_at_the_ground():
    """AI-917: from upstairs the door to the balcony was the nearer one, with no way down but a fall."""
    atlas = _upstairs(front=True)
    assert atlas.search("Arvin", "02", [0.0, 0.0, 400.0], limit=1)[0]["getting_there"]["ref"] == "00000011"
    assert atlas.search("Door", "01", [900.0, 0.0, 0.0], limit=2)[0]["ref"] == "00000010"


@pytest.mark.parametrize("ref", ["00000012", "00000021"])
def test_only_a_door_leads_to_what_is_on_a_balcony(ref):
    atlas = _upstairs(front=True)
    assert atlas.no_walk(ref, "01", [900.0, 0.0, 0.0]) == NoWay(
        "onto_island", 500 if ref == "00000012" else 505, "00000010")
    assert atlas.no_walk(ref, "01", [900.0, 0.0, 490.0]) is None  # she stands up there
    assert atlas.no_walk(ref, "02", [0.0, 0.0, 400.0]) is None  # indoors the way is by the doors anyway
    for other in ("00000010", "00000020", "00000099", None):
        assert atlas.no_walk(other, "01", [900.0, 0.0, 0.0]) is None


@pytest.mark.parametrize("down", [True, False])
def test_from_a_high_roof_the_way_to_the_street_is_the_door(down):
    atlas, up = _upstairs(front=True, down=down), [900.0, -40.0, 500.0]
    answer = None if down else NoWay("off_island", -500, "00000012")
    assert atlas.no_walk("00000010", "01", up) == answer
    assert atlas.no_walk("0000BEEF", "01", up, [900.0, 0.0, 0.0]) == answer  # a thing that lies there now
    assert atlas.no_walk("00000021", "01", up) is None and atlas.no_walk("0000BEEF", "01", up, up) is None


def test_whoever_walked_off_the_balcony_is_looked_for_where_he_is():
    atlas = _upstairs(front=True)
    street, deck = [900.0, 0.0, 0.0], [910.0, -40.0, 500.0]
    assert atlas.no_walk("0000BEEF", "01", street, street) is None
    assert atlas.no_walk("0000BEEF", "01", street, deck).nearest_reachable == "00000010"


def test_the_only_door_of_a_house_can_be_reached_somehow():
    atlas = _upstairs(front=False)
    assert atlas.no_walk("00000012", "01", [900.0, 0.0, 0.0]) is None
    assert _first(atlas, "01", "02", [900.0, 0.0, 0.0]) == "00000012"


def test_the_map_counts_the_walk_down_from_the_bridge():
    """In a straight line the University was the nearest stop to the cave, and she was sent back to it."""
    here, stops = _bridge().walks_to("01", ON_IT, "04", None, ["School", "Inn"])
    assert stops["Inn"] == 5000 and stops["School"] > 13000 and here > 13000


def _ward() -> world.World:
    """A walled city with one gate, and behind it a castle that only a passage leads to."""
    land, city, ward, passage, hall = 1, 2, 3, 4, 5
    cells = {land: world._Cell("", 60, (0, 0)), city: world._Cell("Town", 70, (0, 0)),
             ward: world._Cell("Ward", 71, (0, 0)), passage: world._Cell("Passage", None, None),
             hall: world._Cell("Great Hall", None, None)}

    def pair(ref: int, a: int, at: tuple, b: int, to: tuple) -> list[world._Record]:
        return [world._Record(ref, a, "DOOR", "Door", at, ref + 1, (*at, 0.0)),
                world._Record(ref + 1, b, "DOOR", "Door", to, ref, (*to, 0.0))]

    return world.World(cells, {60: "", 70: "Town", 71: "Ward"}, [
        *pair(0x10, land, (100000.0, 0.0, 0.0), city, (0.0, 0.0, 0.0)),
        *pair(0x20, city, (0.0, 3000.0, 0.0), passage, (0.0, 0.0, 0.0)),
        *pair(0x30, passage, (0.0, 900.0, 0.0), ward, (0.0, 0.0, 0.0)),
        *pair(0x40, ward, (0.0, 2000.0, 0.0), hall, (0.0, 0.0, 0.0)),
        world._Record(0x50, land, "PLACE", "Town", (99000.0, 0.0, 0.0))])


def test_a_castle_that_only_a_passage_leads_to_is_as_far_as_its_town():
    """AI-736: rt_shara_58 set out on foot from the Imperial City for the Great Hall of Kvatch."""
    atlas = _ward()
    here, stops = atlas.walks_to("01", [0.0, 0.0, 0.0], "05", None, ["Town"])
    assert here == 105000 and stops == {"Town": 6000}
    assert atlas.walks_to("03", [0.0, 0.0, 0.0], "05", None, ["Town"]) == (2000, {})  # she is in the ward
    here, _ = atlas.walks_to("03", [0.0, 500.0, 0.0], "01", [90000.0, 0.0, 0.0], [])
    assert here == 13500  # and out again


def test_the_middle_square_of_a_land_is_stored_without_its_coordinates(tmp_path):
    """AI-634: the Element of Courage, the Market District and 25 others were missing from the map."""
    path = tmp_path / "land.esm"
    lasting = _rec(b"CELL", 40, _full(""), flags=0x400) + _group(6, 40, _group(
        8, 40, _placed(22, 13, (50, 60, 0), link=21)))
    middle = _rec(b"CELL", 41, _full("")) + _group(6, 41, _group(9, 41, _placed(31, 12, (100, 200, 0))))
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"ACTI", _rec(b"ACTI", 12, _full("Element of Courage")))
        + _group(0, b"DOOR", _rec(b"DOOR", 13, _full("Door")))
        + _group(0, b"CELL", _cell(1, "Shaft", _placed(21, 13, (100, 0, 0), link=22)))
        + _group(0, b"WRLD", _rec(b"WRLD", 30, _full("Grotto")), _group(1, 30, lasting, _group(
            4, 0, _group(5, 0, middle))))
    )
    index = world.load(path, tmp_path)
    hit, = index.search("Element of Courage", "00000001", [0, 0, 0])
    assert hit["cell"] == "00000029" and hit["getting_there"]["ref"] == "00000015"
    assert index.door_destination("00000015") == "00000029"


def test_no_way_leads_through_a_door_behind_a_gate_she_found_shut(tmp_path):
    """AI-872: a land with two doors to one house. The near one is behind a shut gate."""
    def door(ref, x, link):
        return _placed(ref, 0x50, (x, 0.0, 0.0), link=link)

    path = tmp_path / "gate.esm"
    path.write_bytes(
        _rec(b"TES4", 0) + _group(0, b"DOOR", _rec(b"DOOR", 0x50, _full("Trap Door")))
        + _group(0, b"CELL", _cell(0x10, "Yard", door(0x100, 100.0, 0x200), door(0x101, 5000.0, 0x201)),
                 _cell(0x20, "Passage", door(0x200, 0.0, 0x100), door(0x201, 900.0, 0x101))))
    land = world.load(path, tmp_path)
    assert _first(land, "10", "20", [0.0, 0.0, 0.0]) == "00000100"
    land.barred = frozenset({0x100})
    assert _first(land, "10", "20", [0.0, 0.0, 0.0]) == "00000101"


def test_dry_interior_cell_xclw_sentinel_is_ignored(tmp_path):
    """Dry interior cells carry DATA&0x02==0 alongside sentinel XCLW floats like -2147483648.0."""
    dry_body = _full("DryRuins") + _sub(b"DATA", b"\x41") + _sub(b"XCLW", struct.pack("<f", -2147483648.0))
    wet_body = _full("WetRuins") + _sub(b"DATA", b"\x43") + _sub(b"XCLW", struct.pack("<f", 120.0))
    path = tmp_path / "water_flags.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"CELL", _rec(b"CELL", 0x10, dry_body), _rec(b"CELL", 0x20, wet_body))
    )
    land = world.load(path, tmp_path)
    assert land.water("0x00000010") is None
    assert land.water("0x00000020") == 120.0


def test_the_text_of_a_quest_names_people_by_the_first_name_only():
    book = world.World.__new__(world.World)
    book.__dict__["_folk"] = (
        {"jayred ice veins": "Jayred Ice-Veins", "martin": "Martin", "sir casimir": "Sir Casimir"},
        {"jayred": "Jayred Ice-Veins", "martin": "Martin", "sir": None})
    assert book.named_in("Jayred is willing. I found Sir Casimir's grave, and Martin's Sir.") == [
        "Jayred Ice-Veins", "Sir Casimir", "Martin"]


def test_a_text_names_a_place_only_by_a_name_that_one_place_has():
    """"One open Oblivion Gate" could be any of them. "The Great Gate has opened!" can only be that one."""
    def rows(kind, times=1):
        return [SimpleNamespace(kind=kind)] * times

    book = world.World.__new__(world.World)
    book._map_points = {"bruma": rows("MAP_STOP")}
    book._by_name = {"oblivion gate": rows("DOOR", 30), "the great gate": rows("DOOR"),
                     "great sigil stone": rows("ACTI"), "chapel of akatosh": rows("CELL") + rows("DOOR", 3)}
    assert book.places_in("The Great Gate has opened! I must enter it and get its Great Sigil Stone.") == [
        "The Great Gate"]
    assert book.places_in("I arrived at Bruma to find one open Oblivion Gate.") == ["Bruma"]
    assert book.places_in("Martin is in the Chapel of Akatosh.") == ["Chapel of Akatosh"]
