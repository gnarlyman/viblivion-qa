from types import SimpleNamespace

import pytest

from vibqa.play import vision, world


@pytest.fixture
def session():
    cells = {
        1: world._Cell("Town", 42, (0, 0)),
        2: world._Cell("Outskirts", 60, (0, 0)),
        3: world._Cell("Storehouse", None, None),
        4: world._Cell("Unconnected", None, None),
    }
    records = [
        world._Record(10, 1, "DOOR", "Gate", (86, 0, 0), 11),
        world._Record(11, 2, "DOOR", "Gate", (8000, 0, 0), 10),
        world._Record(12, 2, "DOOR", "Storehouse", (8500, 0, 0), 13),
        world._Record(13, 3, "DOOR", "Exit", (-19000, 0, 0), 12),
        world._Record(14, 1, "DOOR", "Second gate", (4000, 0, 0), 15),
        world._Record(15, 2, "DOOR", "Second gate", (9000, 0, 0), 14),
        world._Record(20, 2, "FLOR", "Lady's Mantle", (61014, 0, 0)),
        world._Record(21, 3, "INGR", "Mint", (-18980, 0, 0)),
        world._Record(22, 3, "INGR", "Unknown mint", None),
        world._Record(23, 4, "INGR", "Unconnected carrot", (4, 0, 0)),
    ]
    return SimpleNamespace(world=world.World(cells, {}, records), cur=dict(cell_id="01", pos=[0, 0, 0]))


@pytest.mark.parametrize(
    ("query", "onward", "doors"), [("Lady's Mantle", 53014, 1), ("Mint", 520, 2)],
)
def test_survey_distinguishes_the_gate_from_the_destination(session, query, onward, doors):
    session.survey_query = query
    session.survey_cell = session.cur["cell_id"]
    view = {}
    vision.refresh_survey(session, view)

    row = view["survey"][0]
    assert row["via_ref"] == "0000000A" and row["dist"] == 86
    assert row["doors"] == doors
    assert row["walk_after_gate"] == onward and row["estimated_walk"] == 86 + onward
    assert row["route_distance_units"] == "game units"
    assert view["route_step"]["estimated_walk"] == row["estimated_walk"]

    session.cur.update(cell_id="02", pos=[8000, 0, 0])
    vision.refresh_survey(session, view := {})
    row = view["survey"][0]
    assert row["dist"] == (onward if doors == 1 else 500)
    if doors == 1:
        assert "via" not in row and "walk_after_gate" not in row
    else:
        assert row["doors"] == 1 and row["walk_after_gate"] == 20


@pytest.mark.parametrize("query", ["Unknown mint", "Unconnected carrot"])
def test_unknown_distance_does_not_get_an_estimate(session, query):
    (row,) = vision.compact(vision.survey(session, query))
    assert row.keys().isdisjoint({"estimated_walk", "walk_after_gate", "route_distance_units"})


def test_gate_refinement_keeps_the_walk_inside_the_final_door(session, monkeypatch):
    session.nav = SimpleNamespace(for_world=lambda space: space)

    def detour_from_first_gate(space, start, end, avoid, *, off_factor):
        return [[8000, 8000, 0], [8500, 8000, 0]] if space == 60 and start[0] == 8000 else []

    monkeypatch.setattr(vision.skills, "_route", detour_from_first_gate)
    row = vision.compact(vision.survey(session, "Mint"))[0]
    assert row["via_ref"] == "0000000E" and row["dist"] == 4000
    assert row["doors"] == 2
    assert row["walk_after_gate"] == 520 and row["estimated_walk"] == 4520
