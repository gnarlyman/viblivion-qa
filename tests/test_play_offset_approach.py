from vibqa.play import navgrid, skills
from vibqa.play.nav import near


def _room():
    # A near overhead node is on another floor. A longer lower arc goes around stacked furniture.
    return navgrid.NavGrid(
        pts=[(-92, 890, -16), (-154, 998, -16), (-146, 1111, -16), (-25, 1184, -16),
             (79, 1146, -14), (80, 929, 526), (25, 1030, 526)],
        adj=[[1], [0, 2], [1, 3], [2, 4], [3], [6], [5]], z_tol=100,
    )


def test_detour_keeps_a_corner_even_when_the_next_link_is_long():
    path = [[31, -18, 0], [-101, 94, 0], [-170, 175, 0]]
    # A walking step can land just inside half the next edge length,
    # still on the wrong side of the wall beside the opening.
    assert not skills.waypoint_passed([-29, -78, -2], path, interior=True, detouring=True)
    assert skills.waypoint_passed([5, -36, -2], path, interior=True, detouring=True)
    assert skills.waypoint_passed([-100, 110, -2], path[-1:], interior=True, detouring=True)


def test_occluded_high_shelf_requires_a_connected_floor_beyond_the_obstruction():
    grid = navgrid.NavGrid(
        pts=[(0, -120, 0), (200, -100, 0), (300, 30, 0), (260, 150, 0), (100, 220, 0)],
        adj=[[1], [0, 2], [1, 3], [2, 4], [3]], z_tol=100,
    )
    item = dict(type="BOOK", pos=[0, 85, 186])
    assert not skills._offset_approach(grid, [0, 0, 0], item, [])
    route = skills._offset_approach(grid, [0, 0, 0], item, [], occluded=True)
    assert route[-2:] == [[100, 220, 0], [0, 85, 0]]
    assert not skills._offset_approach(grid, [0, 0, 0], dict(item, type="NPC_"), [], occluded=True)
    grid.adj[3].remove(4)
    grid.adj[4].clear()
    assert not skills._offset_approach(grid, [0, 0, 0], item, [], occluded=True)


def test_raised_fixture_can_use_connected_floor_beyond_pick_distance_after_block():
    grid = _room()
    pos = [-57, 896, -14]
    obj = {"type": "ACTI", "pos": [108, 976, 103]}
    assert not near.route(grid, pos, obj["pos"], [], off_factor=near.OFF_GRID_LAND)
    detour = skills._offset_approach(grid, pos, obj, [])
    assert [79, 1146, -14] in detour and all(z < 0 for _, _, z in detour)
    assert not skills._offset_approach(grid, pos, dict(obj, type="NPC_"), [])
    assert not skills._offset_approach(grid, pos, dict(obj, pos=[108, 976, 250]), [])
    assert not skills._offset_approach(grid, pos, dict(obj, pos=[108, 976, 32]), [])
    assert not skills._offset_approach(grid, pos, obj, [[79, 1146, -14]])
    grid.adj[3].remove(4)
    grid.adj[4].clear()
    assert not skills._offset_approach(grid, pos, obj, [])
