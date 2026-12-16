from vibqa.play import navgrid, skills


def _room():
    # A near overhead node is on another floor. A longer lower arc goes around stacked furniture.
    return navgrid.NavGrid(
        pts=[(-92, 890, -16), (-154, 998, -16), (-146, 1111, -16), (-25, 1184, -16),
             (79, 1146, -14), (80, 929, 526), (25, 1030, 526)],
        adj=[[1], [0, 2], [1, 3], [2, 4], [3], [6], [5]], z_tol=100,
    )


def test_raised_fixture_can_use_connected_floor_beyond_pick_distance_after_block():
    grid = _room()
    pos = [-57, 896, -14]
    obj = {"type": "ACTI", "pos": [108, 976, 103]}
    assert not skills._route(grid, pos, obj["pos"], [], off_factor=skills.OFF_GRID_LAND)
    detour = skills._offset_approach(grid, pos, obj, [])
    assert [79, 1146, -14] in detour and all(z < 0 for _, _, z in detour)
    assert not skills._offset_approach(grid, pos, dict(obj, type="NPC_"), [])
    assert not skills._offset_approach(grid, pos, dict(obj, pos=[108, 976, 250]), [])
    assert not skills._offset_approach(grid, pos, dict(obj, pos=[108, 976, 32]), [])
    assert not skills._offset_approach(grid, pos, obj, [[79, 1146, -14]])
    grid.adj[3].remove(4)
    grid.adj[4].clear()
    assert not skills._offset_approach(grid, pos, obj, [])
