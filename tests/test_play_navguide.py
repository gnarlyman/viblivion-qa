"""Pathgrid status, off-grid recovery and cover hints on a tiny U-shaped walk graph."""

from __future__ import annotations

import itertools
import math
import random
from types import SimpleNamespace

import pytest

from vibqa.play import navgrid, navguide, v3
from vibqa.play import protocol as P


def _world() -> tuple[SimpleNamespace, dict]:
    pts = [
        (0.0, 0.0, 0.0), (200.0, 0.0, 0.0), (400.0, 0.0, 0.0),
        (400.0, 200.0, 0.0), (400.0, 400.0, 0.0), (200.0, 400.0, 0.0), (0.0, 400.0, 0.0),
    ]
    adj = [[1], [0, 2], [1, 3], [2, 4], [3, 5], [4, 6], [5]]
    grid = navgrid.NavGrid(pts=pts, adj=adj, z_tol=100.0)
    root = navgrid.NavGrid(interiors={0x0000ABC: grid})
    session = SimpleNamespace(nav=root, world=None, new_game=True)
    obs = {
        "mode": 1, "pos": [0.0, 0.0, 0.0], "cell_id": "0x0000ABC", "cflags": 1,
        "nearby": [{
            "ref": "0x00000099", "base": "0x00000099", "ft": 36, "pos": [0.0, 400.0, 0.0],
            "hostile": 1, "dead": 0, "hp": 20.0, "hp_base": 20.0,
        }],
    }
    return session, obs


def test_off_grid_position_is_reported_with_the_nearest_node(monkeypatch) -> None:
    session, obs = _world()
    obs["pos"] = [100.0, 100.0, 0.0]
    # Indoors, a short way off the grid (beside a person) is a note, not an order to rejoin.
    near = navguide.path_status(session, obs)
    assert "warning" not in near and "only if a raw move" in near["note"]
    monkeypatch.setattr(navguide, "FAR_OFF_PATH", 50.0)
    info = navguide.path_status(session, obs)
    assert info["on_pathgrid"] is False
    assert info["distance_to_path"] > navguide.ON_PATH_DISTANCE
    assert "rejoin_path" in info["warning"]
    assert len(info["nearest_node"]) == 3 and info["nearest_node_distance"] > 0
    inside = navguide.path_status(session, obs | {"pos": [200.0, 0.0, 0.0]})
    assert inside["on_pathgrid"] is True and "warning" not in inside
    # Outdoors, being beside a plant off the path is normal: a note, not an order to rejoin.
    grid = navguide.skills.nav_for(session, obs)
    monkeypatch.setattr(navguide.skills, "nav_for", lambda _session, _obs: grid)
    monkeypatch.setattr(P, "is_interior", lambda _obs: False)
    outdoors = navguide.path_status(session, obs)
    assert "warning" not in outdoors and "only if a raw move" in outdoors["note"]
    monkeypatch.setattr(P, "is_interior", lambda _obs: None)
    assert "warning" in navguide.path_status(session, obs)


def test_cover_candidate_uses_a_detoured_reachable_pathgrid_route() -> None:
    session, obs = _world()
    candidates = navguide.cover_candidates(session, obs)
    assert candidates
    candidate = candidates[0]
    assert candidate["i"] == 0 and candidate["likely_from"] == ["00000099"]
    assert candidate["detour_ratio"] > 1.3 and candidate["route_length"] >= candidate["dist"]
    assert candidate["confidence"] == "likely_from_pathgrid_detour"
    assert candidate["outside_heal_danger_range"] is True
    assert candidate["node"] == [400.0, 0.0, 0.0]
    nearer = candidates[1]
    assert nearer["outside_heal_danger_range"] is False
    assert nearer["detour_ratio"] > 1.5 and nearer["node"] == [200.0, 0.0, 0.0]


def test_evade_walks_the_pathgrid_route_to_the_chosen_candidate(monkeypatch) -> None:
    session, obs = _world()
    session.cur = obs
    seen = []

    def fake_travel(s, goal):
        seen.append(goal)
        return {"outcome": "arrived", "steps": 2, "frames": 20}

    monkeypatch.setattr(navguide.skills, "travel", fake_travel)
    result = navguide.evade(session, 0)
    assert result["outcome"] == "arrived" and result["candidate"] == 0
    assert seen == [[400.0, 0.0, 0.0]]
    assert navguide.evade(session, 99)["outcome"] == "no_option"


def test_evade_goes_to_the_spot_that_was_shown_and_not_to_its_number(monkeypatch) -> None:
    """batch1_knight_051 chose the second of three, and by then there was none left, twice (AI-827)."""
    session, obs = _world()
    session.cur = obs
    seen = []
    monkeypatch.setattr(navguide.skills, "travel", lambda s, goal: seen.append(goal) or {
        "outcome": "arrived", "steps": 2, "frames": 20})
    monkeypatch.setattr(navguide, "path_status", lambda *a: None)
    visible: dict = {}
    navguide.annotate(session, visible, obs)
    shown = [row["node"] for row in visible["cover_candidates"]]
    monkeypatch.setattr(navguide, "cover_candidates", lambda *a, **k: [])  # the enemy has come nearer
    assert navguide.evade(session, 1)["outcome"] == "arrived" and seen == [shown[1]]
    foe = {**obs["nearby"][0], "pos": list(shown[1])}
    session.cur = {**obs, "nearby": [foe]}
    assert "stands there" in navguide.evade(session, 1)["hint"] and len(seen) == 1
    session.cur = {**obs, "cell_id": "0x0000DEF"}  # through a door: what was shown is no more
    assert navguide.evade(session, 1)["outcome"] == "no_option"


def test_rejoin_path_returns_to_the_nearest_node_and_reports_rejoined(monkeypatch) -> None:
    session, obs = _world()
    session.cur = {**obs, "pos": [100.0, 100.0, 0.0]}

    def fake_travel(s, goal):
        s.cur = {**s.cur, "pos": list(goal)}
        return {"outcome": "arrived", "steps": 2, "frames": 20}

    monkeypatch.setattr(navguide.skills, "travel", fake_travel)
    result = navguide.rejoin_path(session)
    assert result["outcome"] == "arrived" and result["rejoined"] is True
    assert result["target"] == [200.0, 0.0, 0.0]
    assert result["via_node"] == [0.0, 0.0, 0.0]
    session.cur = {**obs, "pos": [200.0, 0.0, 0.0]}
    assert navguide.rejoin_path(session)["outcome"] == "already_on_path"


def test_clean_actions_expose_evade_and_rejoin_path() -> None:
    action = {"type": "evade", "option": 1}
    assert v3.validate_reply_v3(
        {"action": action, "why": "Take cover.", "note": "Cover."}, clean=True
    )["action"] == action
    assert v3.validate_reply_v3(
        {"action": {"type": "rejoin_path"}, "why": "Back to grid.", "note": "Rejoin."}, clean=True
    )["action"] == {"type": "rejoin_path"}
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(
            {"action": {"type": "evade", "option": True}, "why": "x", "note": "y"}, clean=True
        )
    assert "evade" in v3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]["type"]["enum"]


def test_upper_floor_uses_its_own_edge_not_the_one_below() -> None:
    pts = [(0.0, 0.0, 0.0), (400.0, 0.0, 0.0), (0.0, 150.0, 430.0), (400.0, 150.0, 430.0)]
    grid = navgrid.NavGrid(pts=pts, adj=[[1], [0], [3], [2]], z_tol=100.0)
    point = navguide._nearest_segment(grid, [200.0, 10.0, 436.0])
    assert point["dz"] < 10 and round(point["distance"]) == 140
    below = navguide._nearest_segment(grid, [200.0, 10.0, 5.0])
    assert below["dz"] < 10 and round(below["distance"]) == 10


def test_rejoin_path_goes_up_a_hillside_outdoors(monkeypatch) -> None:
    # life_01_018 m21: the nearest node 363 above her and 476 away, on the slope of City Isle
    session, obs = _world()
    walked = []
    monkeypatch.setattr(navguide.skills, "travel", lambda s, target, **_: walked.append(target) or {
        "outcome": "arrived", "steps": 1, "frames": 1})
    session.cur = {**obs, "pos": [-476.0, 0.0, -363.0]}
    assert navguide.rejoin_path(session)["outcome"] == "node_on_other_floor"  # a building
    inside = session.nav.interiors[0xABC]
    session.nav = navgrid.NavGrid(pts=inside.pts, adj=inside.adj)
    session.cur["cflags"] = 0
    assert navguide.rejoin_path(session)["outcome"] == "arrived" and walked


def test_rejoin_path_refuses_a_nearest_node_on_another_level(monkeypatch) -> None:
    # DeepSeek v15bd t225: the node was 170 above on an Oblivion walkway; walking at it fell.
    session, obs = _world()
    session.cur = {**obs, "pos": [100.0, 100.0, -170.0]}
    monkeypatch.setattr(navguide.skills, "travel", lambda *_: pytest.fail("walked toward another floor"))
    result = navguide.rejoin_path(session)
    assert result["outcome"] == "node_on_other_floor" and result["dz"] == 170


def test_the_nearest_link_is_found_without_a_look_at_all_of_them(monkeypatch) -> None:
    rng = random.Random(7)
    pts = [(rng.uniform(-30000, 30000), rng.uniform(-30000, 30000), rng.uniform(0, 900)) for _ in range(900)]
    adj: list[list[int]] = [[] for _ in pts]
    for i, j in itertools.combinations(range(len(pts)), 2):
        if math.dist(pts[i], pts[j]) < navguide.LINK and rng.random() < 0.5:
            adj[i].append(j)
            adj[j].append(i)
    links = [(i, j) for i, row in enumerate(adj) for j in row if i < j]
    asked, real = [], navguide._on_link
    monkeypatch.setattr(navguide, "_on_link", lambda a, b, pos: asked.append(1) or real(a, b, pos))
    grid = navgrid.NavGrid(pts=pts, adj=adj)
    for _ in range(40):
        pos = [rng.uniform(-40000, 40000), rng.uniform(-30000, 30000), 400.0]
        asked.clear()
        found = navguide._nearest_segment(grid, pos)
        assert len(asked) < len(links)
        assert math.hypot(found["distance"], found["dz"]) == pytest.approx(
            min(real(pts[i], pts[j], pos)[0] for i, j in links))
