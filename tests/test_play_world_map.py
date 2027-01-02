from types import SimpleNamespace

import pytest

from vibqa.play import protocol, v3, world_map


def test_portal_changes_world_even_without_map_or_interior():
    from types import SimpleNamespace

    world = SimpleNamespace(worldspace={"a": "3C", "b": "3C", "c": "99"}.get)
    origin = {"mode": 1, "pos": [100, 20, 3], "cell_id": "a"}
    assert world_map.changed_area(origin, dict(origin, cell_id="c"), world)
    assert not world_map.changed_area(origin, dict(origin, cell_id="b"), world)
    assert not world_map.changed_area(origin, dict(origin, cell_id="unknown"), world)


def _map():
    # Menu geometry from the first City Isle world map in MQ02_terra_01, turn 129.
    tile = dict(p=4, id=43, v=1, tg=1, a=255, w=32, h=32, x=-266.5, y=449.1)
    return {
        "mode": 2,
        "top_menu": 1,
        "menu_class": 1023,
        "cursor": [132, 398],
        "menu_tiles": [
            dict(i=3, n="map_world_map_window", v=1, x=83, y=261, w=1090, h=460),
            dict(i=4, n="map_world_map", p=3, v=1),
            dict(tile, i=5, n="map_world_player", tg=0),
            dict(tile, i=6, n="player_set_marker"),
            dict(tile, i=7, n="map_world_icon"),
            dict(tile, i=8, n="Hidden", v=0),
            dict(tile, i=9, n="Disabled", tg=0),
            dict(tile, i=10, n="Transparent", a=0),
            dict(tile, i=11, n="Other_Panel", p=3),
            dict(tile, i=12, n="Kvatch", y=1401),
            dict(tile, i=13, n="Weynon_Priory"),
        ],
    }


def test_search_uses_only_named_world_buttons_and_bounds_the_results():
    obs = _map()
    assert world_map.search(obs, "", 1)["places"] == ["Kvatch", "Weynon Priory"]
    assert world_map.search(obs, "wey", 1)["places"] == ["Weynon Priory"]
    assert v3.public_menu(v3.menu_of(obs, clean=True))["world_map"]
    tile = obs["menu_tiles"][-1]
    obs["menu_tiles"].extend(dict(tile, i=20 + i, n=f"Gate_{i:02d}") for i in range(16))
    assert world_map.search(obs, "Gate", 2)["places"] == [f"Gate {i}" for i in range(10, 16)]
    assert world_map.search(dict(obs, mode=1), "wey", 1)["outcome"] == "open_world_map"


def test_visible_unvisited_stop_uses_closer_eligible_point_and_gets_no_click():
    from vibqa.play.world import World, _Cell, _Record

    # The city and the wilderness use unrelated coordinate origins. The two
    # exits enter the wilderness at different distances from the destination.
    world = World(
        {1: _Cell("City", 50, None), 2: _Cell("", 60, None)},
        {},
        [
            _Record(10, 1, "DOOR", "North", (10, 0, 0), 11),
            _Record(11, 2, "DOOR", "North", (5000, 0, 0), 10),
            _Record(12, 1, "DOOR", "South", (100, 0, 0), 13),
            _Record(13, 2, "DOOR", "South", (6300, 0, 0), 12),
            _Record(20, 2, "PLACE", "Mine", (6800, 0, 0)),
            _Record(21, 2, "MAP_STOP", "Stable", (6600, 0, 0)),
            _Record(22, 2, "PLACE", "Old Fort", (6790, 0, 0)),
        ],
    )
    obs = dict(_map(), pos=[0, 0, 0], cell_id="1")
    mine, stable = obs["menu_tiles"][-2:]
    mine.update(n="Mine", map_icon_row=1)
    stable.update(n="Stable", map_icon_row=2)
    obs["menu_tiles"].append(dict(mine, n="Old_Fort", i=14))
    answer = world_map.search(obs, "Mine", 1, world)
    assert answer["access"] == {"Mine": "visit_on_foot"}
    assert answer["route"] == {
        "target": "Mine",
        "estimated_walk_from_here": 600,
        "fast_travel_to": "Stable",
        "estimated_walk_after": 200,
    }
    session = SimpleNamespace(cur=obs, world=world, opt=SimpleNamespace(width=640, height=480))
    blocked = world_map.select(session, "Mine")
    assert blocked["outcome"] == "visit_on_foot" and blocked["steps"] == 0
    assert blocked["route"] == answer["route"]
    mine["map_icon_row"] = 2
    assert world_map.search(obs, "Mine", 1, world)["route"]["fast_travel_to"] == "Mine"
    mine["map_icon_row"] = 1
    obs.update(cell_id="2", pos=[6750, 0, 0])
    assert "fast_travel_to" not in world_map.search(obs, "Mine", 1, world)["route"]
    obs.update(cell_id="1", pos=[0, 0, 0])
    del stable["map_icon_row"]
    assert "fast_travel_to" not in world_map.search(obs, "Mine", 1, world)["route"]
    assert world_map.search(obs, "Stable", 1, world)["access"]["Stable"] == "unknown"
    assert world.search("Stable", "1", obs["pos"]) == []


def test_large_map_transfer_is_an_arrival_but_walking_and_cancel_are_not():
    before = dict(mode=2, top_menu=1001, pos=[47073, 82958, 294])
    after = dict(mode=1, top_menu=0, pos=[-56998, 85906, 13306])
    assert world_map.changed_area(before, after)
    assert not world_map.changed_area(before, dict(after, pos=before["pos"]))
    assert not world_map.changed_area(dict(before, mode=1), after)
    assert not world_map.changed_area(before, dict(after, mode=2))


def test_duplicate_destination_or_missing_world_tab_cannot_move_the_cursor():
    obs = _map()
    obs["menu_tiles"].append(dict(obs["menu_tiles"][-1], i=14))
    session = SimpleNamespace(cur=obs, opt=SimpleNamespace(width=640, height=480))
    assert world_map.select(session, "Weynon Priory")["outcome"] == "ambiguous"
    obs["menu_tiles"][1]["v"] = 0
    assert world_map.select(session, "Weynon Priory")["outcome"] == "open_world_map"


@pytest.mark.parametrize("pan_ok", [True, False])
def test_pan_remeasures_and_never_confirms_travel(pan_ok):
    obs = _map()
    calls = []

    def step(turn, kind):
        calls.append(kind)
        assert sum("mouse_button 0 down" in line for line in turn.lines) == 1
        assert sum("mouse_button 0 up" in line for line in turn.lines) == 1
        if kind == "map_pan" and pan_ok:
            obs["menu_tiles"][-1].update(x=503, y=360)
        if kind == "map_click":
            moves = [line.split() for line in turn.lines if "mouse_move" in line]
            assert [sum(int(m[i]) for m in moves) for i in (2, 3)] == [128, -210]
            obs.update(menu_class=1001)
        return obs

    session = SimpleNamespace(cur=obs, opt=SimpleNamespace(width=640, height=480), step=step, seq=1)
    assert world_map.select(session, "Weynon")["outcome"] == "no_match"
    assert not calls
    result = world_map.select(session, "weynon priory")
    assert result["outcome"] == ("location_clicked" if pan_ok else "pan_blocked")
    assert calls == (["map_pan", "map_click"] if pan_ok else ["map_pan"])


def test_fast_travel_action_is_map_only_and_rejects_marker_or_coordinates():
    action = {"type": "fast_travel", "query": "Kvatch"}
    message = {"why": "Travel", "note": "Check the trip", "action": action}
    assert v3.validate_reply_v3(message, menu_kind="map", clean=True)["action"] == action
    for clean, menu, extra in [
        (False, "map", {}),
        (True, None, {}),
        (True, "map", {"marker": 0}),
        (True, "map", {"x": 51}),
        (True, "map", {"query": " "}),
    ]:
        with pytest.raises(protocol.ActionError):
            v3.validate_reply_v3(dict(message, action={**action, **extra}), menu_kind=menu, clean=clean)


@pytest.mark.parametrize("query,name", [
    ("Chorrol", ["Chorrol North Gate", "Chorrol South Gate", "Chorrol - Castle"]),
    ("Imperial City, Market District", ["Imperial City Market District"]),
    ("Imperial City, Green Emperor Way", ["Imperial City Market District"]), ("Skingrad, Castle", []),
    ("weynon priory", ["Weynon Priory"]), ("Skingrad", []), ("Fort Ash", [])])  # known but never visited
def test_a_town_is_found_by_its_gate_and_only_visited_places_count(query, name):
    def place(label, row):
        return label, {"map_icon_row": row}

    places = [place("Chorrol - Castle", 2), place("Chorrol South Gate", 2), place("Chorrol North Gate", 2),
              place("Weynon Priory", 2), place("Imperial City Market District", 2),
              place("Fort Ash Ruins", 1)]
    assert world_map._names(places, query) == name


@pytest.mark.parametrize("opens", ["world", "quests", None])  # the page that was read last, or no map
def test_the_page_of_current_quests_is_read_and_closed(monkeypatch, opens):
    s = SimpleNamespace(cur={"mode": 1}, seq=0, opt=SimpleNamespace(width=640, height=480))
    page = {"at": None}
    kinds = []

    def step(turn, kind):
        kinds.append(kind)
        if kind == "map_open" and opens:
            page["at"], s.cur = opens, {"mode": 2}
        if kind == "map_close":
            page["at"], s.cur = None, {"mode": 1}
        s.cur["frames_run"] = 3
        return s.cur

    def menu(obs, **kw):
        if page["at"] is None:
            return None
        quests = [{"i": 0, "label": "The Path  of Dawn", "detail": "I must follow the man."}]
        tab = {"i": 9, "label": "Current quests tab"}  # no button while its page is open
        return {"kind": "map", "options": [*(quests if page["at"] == "quests" else [tab]),
                                           {"i": 8, "label": "Active quest tab"}]}

    def click(session, i):
        page["at"] = "quests"
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = step
    monkeypatch.setattr(world_map.v3, "menu_of", menu)
    monkeypatch.setattr(world_map.skills, "menu_select", click)
    out = world_map.read_quests(s)
    if opens:
        click_it = opens == "world"
        assert out == {"entries": {"the path of dawn": "I must follow the man."}, "outcome": "read",
                       "steps": 2 + click_it, "frames": 6 + 4 * click_it}
        assert kinds == ["map_open", "map_close"] and s.cur["mode"] == 1
    else:
        assert out["outcome"] == "map_unavailable" and out["entries"] == {}


@pytest.mark.parametrize("hud", [["Autosaving..."], ["You cannot fast travel with enemies nearby."]])
def test_a_click_that_opens_nothing_is_an_enemy_nearby(monkeypatch, hud):
    # life_01_019: the game's refusal waited behind "Autosaving...", and she set out on foot for Cloud Top.
    monkeypatch.setattr(world_map._Pages, "open", lambda self: True)
    monkeypatch.setattr(world_map._Pages, "menu", lambda self: {"kind": "map"})
    monkeypatch.setattr(world_map, "_destinations", lambda obs: ({}, []))
    monkeypatch.setattr(world_map, "_names", lambda places, query: ["Weynon Priory"])
    monkeypatch.setattr(world_map, "select", lambda *a: {
        "outcome": "travel_unconfirmed", "steps": 1, "frames": 9})
    steps = []
    s = SimpleNamespace(seq=1, cur={"mode": 2, "cell_id": "1", "hud": hud},
                        step=lambda turn, kind: steps.append(kind) or s.cur)
    out = world_map.travel(s, "Weynon Priory")
    assert out["outcome"] == "refused_by_game" and out["enemies_near"] and steps == ["map_close"]


def test_the_game_goes_on_at_the_place_and_nothing_is_looked_up_twice(monkeypatch):
    """vanilla_new_evil_073 came to Gnoll Mountain with 319 health, and had 122 before her first step. Then
    the game was stopped for that look. After 206 of 380 arrivals the next step looked it up again."""
    monkeypatch.setattr(world_map._Pages, "open", lambda self: True)
    monkeypatch.setattr(world_map._Pages, "click", lambda self, label: True)
    monkeypatch.setattr(world_map, "_destinations", lambda obs: ({}, []))
    monkeypatch.setattr(world_map, "_names", lambda places, query: ["Gnoll Mountain"])
    monkeypatch.setattr(world_map, "select", lambda *a: {
        "outcome": "location_clicked", "steps": 1, "frames": 9})
    s = SimpleNamespace(seq=1, cur={"mode": 2, "cell_id": "1", "hud": []}, survey_query="Gnoll Mountain",
                        survey=[{"i": 0}], survey_cache_key=(1,),
                        stand_still=lambda **how: pytest.fail("the game stood still"))

    def step(turn, kind):
        s.cur = {"mode": 1, "cell_id": "2", "hud": []}
        return s.cur

    s.step = step
    assert world_map.travel(s, "Gnoll Mountain")["outcome"] == "travelled"
    assert (s.survey_query, s.survey, s.survey_cache_key) == (None, [], None)


@pytest.mark.parametrize("cflags, says", [(0, "from this very ground"), (1, "works outdoors only")])
def test_ground_without_fast_travel_is_told_from_a_room(monkeypatch, cflags, says):
    # batch1_neutral_118 stood on the walls of Fort Grief, and was told to go outside (AI-908).
    monkeypatch.setattr(world_map._Pages, "open", lambda self: True)
    monkeypatch.setattr(world_map._Pages, "menu", lambda self: {"kind": "map"})
    monkeypatch.setattr(world_map, "_destinations", lambda obs: ({}, []))
    monkeypatch.setattr(world_map, "_names", lambda places, query: ["Bravil"])
    monkeypatch.setattr(world_map, "select", lambda *a: {
        "outcome": "travel_unconfirmed", "steps": 1, "frames": 9})
    s = SimpleNamespace(seq=1, cur={"mode": 2, "cell_id": "0x000065C8", "cflags": cflags, "hud": [
        "You cannot fast travel from this location."]}, step=lambda turn, kind: s.cur)
    out = world_map.travel(s, "Bravil")
    assert out["outcome"] == "refused_by_game" and says in out["hint"]
