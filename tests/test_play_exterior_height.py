from types import SimpleNamespace

from vibqa.play import navgrid, vision, world


def test_exterior_climb_starts_on_the_players_level():
    points = [(0, 0, 0), (0, 900, 150), (0, 0, 400), (1800, 0, 400)]
    grid = navgrid.NavGrid(points, [[1], [0, 2], [1, 3], [2]])

    assert grid.route(list(points[0]), list(points[-1]), off_factor=6)[:-1] == [list(p) for p in points]


def test_exterior_anchor_cannot_confirm_a_goal_overhead():
    grid = navgrid.NavGrid([(0, 0, 0), (1200, 0, 0)], [[1], [0]])
    start, goal = [0, 0, 0], [1200, 0, 600]

    assert grid.anchored_route(start, goal) == []
    assert grid.route(start, goal, off_factor=6) == [start, [1200, 0, 0], goal]


def test_exterior_route_accepts_a_goal_without_height():
    grid = navgrid.NavGrid()

    assert grid.route([0, 0, 500], [1200, 0], off_factor=6) == [[1200, 0, 0]]


def test_survey_prefers_gate_with_path_to_elevated_destination():
    start, city_climb, high_gate = (0, 0, 0), (0, 1200, 200), (2400, 0, 400)
    low_landing, wrong_level = (-3000, 0, 0), (-2400, 0, 0)
    high_landing, road, destination = (3000, 0, 400), (3000, 1000, 500), (1000, 0, 500)
    city = navgrid.NavGrid([start, city_climb, high_gate], [[1], [0, 2], [1]])
    outside = navgrid.NavGrid(
        [low_landing, wrong_level, high_landing, road, destination],
        [[1], [0], [3], [2, 4], [3]],
        exteriors={42: city},
    )
    atlas = world.World(
        {
            1: world._Cell("Town", 42, (0, 0)),
            2: world._Cell("", navgrid.TAMRIEL, (0, 0)),
            3: world._Cell("Lookout", None, None),
            4: world._Cell("Inner Lookout", None, None),
        },
        {},
        [
            world._Record(10, 1, "DOOR", "Gate", start, 11),
            world._Record(11, 2, "DOOR", "Gate", low_landing, 10),
            world._Record(12, 1, "DOOR", "Gate", high_gate, 13),
            world._Record(13, 2, "DOOR", "Gate", high_landing, 12),
            world._Record(14, 2, "DOOR", "Door", destination, 15),
            world._Record(15, 3, "DOOR", "Door", start, 14),
            world._Record(16, 3, "DOOR", "Passage", (50, 0, 0), 17),
            world._Record(17, 4, "DOOR", "Passage", start, 16),
            world._Record(18, 4, "BOOK", "Lookout Diary", (10, 0, 0)),
        ],
    )
    session = SimpleNamespace(
        world=atlas, nav=outside, cur=dict(mode=1, cell_id="01", pos=list(start), nearby=[], nearby_ok=True)
    )

    hit = vision.survey(session, "path to Lookout")[0]
    assert hit["getting_there"]["ref"] == "0000000C"
    # The player can emerge above a sparse street grid. Both doors still lead to
    # the same subsequent passage. Only one landing has a path to it.
    session.cur["pos"] = [0, 0, 350]
    hits = vision.survey(session, "path to Lookout")
    assert len(hits) >= 3
    assert {h["getting_there"]["ref"] for h in hits} == {"0000000C"}
    # AI-313: a path query matches an item only by its exact name.
    assert all(h["name"] != "Lookout Diary" for h in hits)
    diary = next(h for h in vision.survey(session, "path to Lookout Diary") if h["name"] == "Lookout Diary")
    assert diary["doors"] == 3
    assert diary["walk_after_gate"] == hits[0]["walk_after_gate"] + 60
