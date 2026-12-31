from types import SimpleNamespace

import pytest

from vibqa.play import protocol, town_exploration, world


def _session(*, owned=False, dangerous=False, reciprocal=True, commerce=True, locked=False):
    cells = {1: world._Cell("Street", 75, (0, 0)),
             2: world._Cell("Common Hall", None, None),
             3: world._Cell("Common Hall", None, None)}
    records = []
    providers = {}
    for cell in (2, 3):
        door, back = 10 * cell, 10 * cell + 1
        records.extend([
            world._Record(door, 1, "DOOR", "Door", (100 * cell, 0, 0), back,
                          (100 * cell, 0, 0, 0), locked),
            world._Record(back, cell, "DOOR", "Door", (0, 0, 0), door if reciprocal else None,
                          (0, 0, 0, 0)),
            world._Record(cell, cell, "CELL", "Common Hall", (0, 0, 0)),
            world._Record(100 + cell, cell, "NPC_", "Seller", (0, 0, 0)),
        ])
        providers[f"{100 + cell:08X}"] = {"offers": ["Potion merchant"] if commerce else ["Trainer Block"]}
    if dangerous:
        records.append(world._Record(200, 2, "CREA", "Creature", (0, 0, 0)))
    atlas = world.World(cells, {75: "Town"}, records, providers=providers,
                        owners={"00000014": [99, 0]} if owned else {})
    return SimpleNamespace(world=atlas, cur={"cell_id": "00000001", "pos": [0, 0, 0]},
                           progress=SimpleNamespace(access_warnings={}))


def test_identity_visited_and_surveys_and_cached_index(monkeypatch):
    session = _session()
    result = town_exploration.interiors(session, set())
    assert {r["cell"] for r in result} == {"00000002", "00000003"}
    assert all(r["survey"] == "Common Hall" and "unverified" in r["access"] for r in result)
    for row in result:
        assert any(h.get("cell") == row["cell"] or h.get("destination") == row["cell"]
                   for h in session.world.search(row["survey"], "00000001", [0, 0, 0]))
    monkeypatch.setattr(session.world, "search", lambda *a, **k: pytest.fail("repeated world scan"))
    assert town_exploration.interiors(session, {"00000002"}) == [result[1]]
    assert town_exploration.interiors(session, {"00000002", "00000003"}) == []
    assert len(town_exploration.interiors(session, set(), 1)) == 1


@pytest.mark.parametrize("fault", ["owned", "dangerous", "reciprocal", "commerce"])
def test_reject_private_dangerous_and_broken_leads(fault):
    session = _session(**{fault: fault not in ("reciprocal", "commerce")})
    rows = town_exploration.interiors(session, set())
    assert "00000002" not in {r["cell"] for r in rows}
    if fault in ("reciprocal", "commerce"):
        assert rows == []


def test_a_shop_that_locks_up_at_night_stays_on_the_list():
    rows = town_exploration.interiors(_session(locked=True), set())
    assert {r["cell"] for r in rows} == {"00000002", "00000003"}


def test_live_warning_or_lock_blocks_all_doors_to_same_cell():
    session = _session()
    session.progress.access_warnings["00000014"] = "DOOR"
    assert {r["cell"] for r in town_exploration.interiors(session, set())} == {"00000003"}
    session.progress.access_warnings.clear()
    session.cur.update(mode=1, target={"form_type": 24, "ref": "00000014"},
                       hud=[next(iter(protocol.LOCK_PROMPTS))])
    assert {r["cell"] for r in town_exploration.interiors(session, set())} == {"00000003"}


def test_duplicate_entrances_are_one_destination_and_private_named_venues_are_rejected():
    session = _session()
    atlas = session.world
    extra = [world._Record(40, 1, "DOOR", "Door", (500, 0, 0), 41, (500, 0, 0, 0)),
             world._Record(41, 2, "DOOR", "Door", (0, 0, 0), 40, (0, 0, 0, 0))]
    records = [r for cells in atlas._by_type.values() for rows in cells.values() for r in rows]
    session.world = world.World(atlas._cells, atlas._worlds, records + extra, providers=atlas.providers)
    assert len(town_exploration.interiors(session, set())) == 2
    session = _session()
    session.world._cells[2] = world._Cell("Seller's House", None, None)
    assert {r["cell"] for r in town_exploration.interiors(session, set())} == {"00000003"}


def test_inside_nearby_settlement_and_missing_data():
    session = _session()
    session.cur["cell_id"] = "00000002"
    assert {r["cell"] for r in town_exploration.interiors(session, set())} == {"00000003"}
    session.cur["cell_id"] = "00000001"
    session = _session()
    session.world._cells[1] = world._Cell("", 60, (0, 0))
    assert len(town_exploration.interiors(session, set())) == 2
    session.cur["pos"] = [90000, 0, 0]
    assert town_exploration.interiors(session, set()) == []
    session.cur = {}
    assert town_exploration.interiors(session, set()) == []
    session.world = None
    assert town_exploration.interiors(session, set()) == []
