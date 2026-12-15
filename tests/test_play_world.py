"""Static world queries against a small synthetic TES4 master."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest

from vibqa.play import world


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
                _cell(0x160, "Unconnected Cell"),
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
    assert [hit["ref"] for hit in hits] == ["00000191", "00000190", "00000212", "00000402"]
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
    assert hits[3]["worldspace"] == "00000400"
    assert "getting_there" not in hits[3]
    assert atlas.search("items", "100", [0, 0, 0], limit=1) == hits[:1]
    assert atlas.search("WEAP", "100", [0, 0, 0], limit=1) == hits[:1]
    assert atlas.search("Armory Chest", "100", [0, 0, 0]) == []
    assert [hit["ref"] for hit in atlas.search("containers", "100", [0, 0, 0])] == ["00000195"]
    assert atlas.search("", "100", [0, 0, 0]) == []
    assert atlas.search("door", "100", [0, 0, 0], limit=0) == []


def test_type_search_with_enough_source_items_does_not_scan_other_cells(
    atlas: world.World, monkeypatch: pytest.MonkeyPatch
) -> None:
    space = atlas._space

    def source_only(cell: int) -> world.Space:
        assert cell == 0x100, f"scanned cell {cell:08X} even though the source had enough items"
        return space(cell)

    monkeypatch.setattr(atlas, "_space", source_only)
    hits = atlas.search("item", "100", [0, 0, 0], limit=2)
    assert [hit["ref"] for hit in hits] == ["00000191", "00000190"]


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


def test_first_door_chooses_a_shortest_directed_path_and_closest_entrance(atlas: world.World) -> None:
    door = atlas.first_door("200", "120", [0, 0, 0])
    assert door is not None and door["ref"] == "00000210"
    assert door["cell"] == "00000200" and door["destination"] == "00000100"
    assert door["destination_ref"] == "00000110" and door["destination_name"] == "Armory"
    assert door["pos"] == [20.0, 0.0, 0.0] and door["approach"] == [1.0, 2.0, 3.0, 0.5]
    other_door = atlas.first_door("200", "120", [90, 0, 0])
    assert other_door is not None and other_door["ref"] == "00000211"
    tied_door = atlas.first_door("200", "120", [60, 0, 0])
    assert tied_door is not None and tied_door["ref"] == "00000210"
    return_door = atlas.first_door("120", "202", [0, 0, 0])
    assert return_door is not None and return_door["ref"] == "00000121"
    one_way = atlas.first_door("120", "140", [0, 0, 0])
    assert one_way is not None and one_way["ref"] == "00000122" and "approach" not in one_way
    for source, destination in [
        ("140", "120"),
        ("200", "202"),
        ("200", "401"),
        ("100", "160"),
        ("999", "120"),
    ]:
        assert atlas.first_door(source, destination, [0, 0, 0]) is None


def test_static_cache_round_trips_places_and_door_routes(
    files: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    original = world.load(*files)

    def unexpected_build(p: Path) -> None:
        pytest.fail(f"rebuilt index for {p}")

    monkeypatch.setattr(world, "_index", unexpected_build)
    cached = world.load(*files)
    assert cached.search("places", "200", [0, 0, 0]) == original.search("places", "200", [0, 0, 0])
    assert cached.first_door("120", "202", [50, 0, 0]) == original.first_door("120", "202", [50, 0, 0])


def test_lock_keys_are_static_links_and_check_carried_counts_separately(tmp_path):
    from types import SimpleNamespace

    from vibqa.play import esm_names, skills

    def lock(ref, key):
        return _placed(ref, 1, (0, 0, 0), extra=_sub(b"XLOC", struct.pack("<III", 100, key, 0)))

    p = tmp_path / "Locks.esm"
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"KEYM", _rec(b"KEYM", 0x72, _full("Brass Key")))
        + _group(0, b"CELL", _cell(0x100, "Study", lock(0x110, 0x72), lock(0x111, 0)))
    )
    for _ in range(2):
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
        "id": "00000072", "name": "Brass Key", "carried": True
    }


def test_exit_door_search_uses_direct_links_prioritizing_onward_routes(atlas: world.World) -> None:
    from types import SimpleNamespace

    from vibqa.play import vision

    session = SimpleNamespace(
        cur={
            "pos": [0, 0, 0], "cell_id": "00000120",
            "nearby": [
                {"ft": 24, "ref": "999", "pos": [1, 0, 0]},
                {"ft": 24, "ref": "122", "pos": [29, 0, 0]},
            ],
        },
        name_of=lambda ref, base: "Gate" if ref == "00000999" else "Door",
        world=atlas, area_history=["00000100", "00000120"],
    )
    for query in ("exit door", "exits"):
        exits = vision.compact(vision.survey(session, query))
        assert [e["leads_to"] for e in exits] == ["One Way Room", "Armory"]
        assert exits[0]["ref"] == "00000122" and not exits[0]["static"]
        assert exits[1]["back_to_previous"] and exits[1]["static"] and "ref" not in exits[1]
    assert atlas.exits("140", [0, 0, 0], None, 8) == []  # unpaired landing
    assert atlas.exits("DEAD", [0, 0, 0], None, 8) == []
