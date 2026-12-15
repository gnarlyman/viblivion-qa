"""Map results, listening and gear operate without a plan, compass or quest-specific data."""

from types import SimpleNamespace

import pytest

from vibqa.play import protocol as P
from vibqa.play import skills, v3, vision
from vibqa.play.navgrid import NavGrid


def _scene():
    return SimpleNamespace(
        cur={
            "cell_id": "000000AA",
            "cflags": 1,
            "mode": 1,
            "pos": [0, 0, 0],
            "rot": [0, 0],
            "hp": 80,
            "nearby": [
                {"ref": "22", "ft": 36, "dead": 0, "hostile": 1, "pos": [100, 0, 0]},
                {"ref": "23", "ft": 35, "dead": 1, "pos": [-30, 0, 0]},
                {"ref": "24", "ft": 35, "pos": [1, 0, 0]},
                {"ref": "25", "ft": 23, "pos": [40, 0, 0]},
            ],
        },
        name_of=lambda ref, base: "name " + ref,
        world=None,
        guide=None,
        seq=1,
    )


def test_survey_handles_live_state_and_filters_unknown():
    session = _scene()
    assert [r["dead"] for r in vision.survey(session, "actor")] == [True, False]
    assert [r["ref"] for r in vision.survey(session, "enemies")] == ["00000022"]
    assert [r["type"] for r in vision.survey(session, "loot")] == ["NPC_", "CONT"]
    assert not vision.survey(session, "name 00000024")
    assert not vision.survey(session, "item")
    assert vision.compact(vision.survey(session, "corpse"))[0]["dead"] is True


def test_remote_route_only_approaches_first_door(monkeypatch):
    s = _scene()
    door = dict(
        cell="000000AA", name="Gate", type="DOOR", ref="00000077", pos=[40, 0, 0], approach=[20, 0, 0, 1]
    )
    remote = dict(cell="000000BB", type="SPAWN", name="Courier", static=True, ref=None, pos=[9999, 0, 0])
    s.world = SimpleNamespace(
        search=lambda *a, **k: [{**remote, "getting_there": door}, remote], same_space=lambda *a: False
    )
    hits = vision.survey(s, "Courier")
    view = vision.compact(hits)
    assert view[0]["via"] == "Gate" and view[0]["dist"] == 20
    assert "ref" not in view[0] and "getting_there" not in view[0]
    assert view[1]["no_route"]
    monkeypatch.setattr(skills, "travel", lambda s, p, door: (p, door))
    assert vision.approach(s, hits[0]) == ([20, 0, 0], "00000077")
    assert vision.approach(s, hits[1])["outcome"] == "no_route"


def test_path_query_is_bounded_and_uses_correct_interior():
    s = _scene()
    grid = NavGrid([(100 * i, 0, 0) for i in range(30)], [[] for _ in range(30)])
    s.nav = NavGrid(interiors={0xAA: grid})
    result = vision.survey(s, "path")
    assert len(result) == 8 and result[0]["pos"] == [200, 0, 0]
    s.cur["cell_id"] = "BB"
    assert not vision.survey(s, "path")


def test_options_expire_and_queries_cannot_run_from_a_menu():
    action = {"action": {"type": "travel", "option": 0}, "why": "approach"}
    assert v3.validate_reply_v3(action, clean=True, n_results=1)["action"] == action["action"]
    for kw in ({"n_results": 0}, {"n_results": 1, "menu_kind": "inventory"}, {"clean": False}):
        with pytest.raises(P.ActionError):
            v3.validate_reply_v3(action, **{"clean": True, **kw})
    for query in (" ", "x" * 91, None):
        with pytest.raises(P.ActionError):
            v3.validate_reply_v3({"action": {"type": "survey", "query": query}, "why": ""}, clean=True)


@pytest.mark.parametrize(("key", "code"), [("inventory", "3C"), ("magic", "3D"), ("cast", "2E")])
def test_clean_press_uses_normal_keys_only(key, code):
    reply = {"action": {"type": "press", "key": key}, "why": "check"}
    action = v3.validate_reply_v3(reply, clean=True)["action"]
    assert P.compile_action(action, 0).lines == [f"0 key_down 0x{code}", f"3 key_up 0x{code}"]
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(reply)


def test_listen_halts_on_danger_quiet_repetition_and_damage():
    s = _scene()
    assert skills.listen(s)["steps"] == 0
    s.cur["nearby"] = []
    for change, outcome, steps in [
        ({}, "quiet", 3),
        ({"hud_since": ["Move!"]}, "repeated_line", 2),
        ({"hp": 79}, "hp_drop", 1),
        ({"mode": 2}, "menu_opened", 1),
    ]:
        s.step = lambda tf, kind, change=change: {**s.cur, "frames_run": tf.frames, **change}
        result = skills.listen(s)
        assert (result["outcome"], result["steps"], result["frames"]) == (outcome, steps, 240 * steps)


@pytest.mark.parametrize("kind", ["inventory", "magic", "container"])
def test_menu_click_never_double_uses_an_item(monkeypatch, kind):
    s = _scene()
    s.new_game = True
    s.opt = SimpleNamespace(width=640, height=480)
    s.cur.update(mode=2, cursor=[10, 10])
    menu = {
        "kind": kind,
        "options": [
            {"i": 0, "label": "Test", "stats": {"weight": 1}, "_px": [20, 20]},
            {"i": 1, "label": "tab", "_px": [10, 20]},
        ],
        "text": [],
    }
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: menu)
    turns = []

    def step(tf, kind):
        turns.append(tf)
        return s.cur

    s.step = step
    assert skills.menu_select(s, 0)["outcome"] == "unconfirmed"
    assert len(turns) == 1
    assert skills.menu_select(s, 1, drop=True)["steps"] == 0
    assert skills.menu_select(s, 0, drop=True)["steps"] == int(kind == "inventory")
    if kind == "inventory":
        assert any("key_down 0x2A" in line for line in turns[-1].lines)


def test_prompt_under_crosshair_stops_walk_without_opening_gate():
    s = _scene()
    s.new_game = True
    s.cur.update(target={"form_type": 24, "ref": "99"}, hud=["Needs a key"], rot=[0, 1.57])
    assert skills.go_to(s, "00000022")["blocked_by"] == "00000099"
    assert skills.open_door(s, "00000099")["outcome"] == "locked_door"
    s.cur["hud"] = []
    assert skills.locked_target(s.cur) is None
    s.cur.update(target={"form_type": 35, "ref": "22"}, hud=["Needs a key"])
    assert skills.locked_target(s.cur) is None


def test_retreat_faces_reference_and_stops_at_obstacle():
    s = _scene()
    s.cur["nearby"][0].update(pos=[0, 100, 0], hostile=0)
    turns = []

    def step(tf, kind):
        turns.append(tf)
        return {**s.cur, "frames_run": tf.frames, "pos": [0, -90, 0]}

    s.step = step
    assert skills.retreat(s, "00000000")["outcome"] == "lost" and not turns
    result = skills.retreat(s, "00000022")
    assert result["outcome"] == "blocked" and result["moved"] == 90
    assert len(turns) == 3 and all("key_down 0x1F" in tf.text() for tf in turns)


def test_cli_schema_always_requests_working_memory_only_for_clean_sessions():
    assert "note" in v3.reply_schema_v3(clean=True)["required"]
    assert "note" not in v3.reply_schema_v3()["required"]
    assert "note" not in P.REPLY_SCHEMA["required"]


@pytest.mark.parametrize("angle", [-82, 51, 88])
def test_walk_relevels_in_both_directions_without_steering_swimming_or_manual_aim(angle):
    import math

    obs = {"mode": 1, "rot": [math.radians(angle), 1.0], "pos": [0, 0, 0]}
    pitch = skills.swim_pitch(obs, [0, 500, 0], 500)
    assert pitch == pytest.approx(-angle)
    tf = skills.walk_step(0, 0, pitch)
    assert (
        sum(int(line.split()[-1]) for line in tf.lines if "mouse_move" in line) == P.look_counts(0, -angle)[1]
    )
    direct = P.compile_action({"type": "move", "dir": "forward", "ms": 50, "stop_on_target": False}, seq=7)
    adjusted = skills.level_move(obs, direct)
    assert adjusted.seq == 7 and adjusted.frames > direct.frames
    assert all(line.split()[2] == "0" for line in adjusted.lines if "mouse_move" in line)
    assert skills.level_move({**obs, "body": {"in_water": 1}}, direct) is direct
    assert skills.level_pitch({**obs, "mode": 2}) == 0
    assert skills.level_pitch({**obs, "rot": [0.01, 0]}) == 0
    assert skills.swim_pitch({**obs, "body": {"swimming": 1}}, [0, 40, -500], 40) != pitch


def test_return_door_is_visible_and_still_usable():
    s = _scene()
    s.area_history = []
    for cell in ("aa", "0xaa", "BB", "AA"):
        vision.enter(s.area_history, cell)
    assert s.area_history == ["000000AA", "000000BB", "000000AA"]
    s.world = SimpleNamespace(
        door_destination=lambda ref: {"1": "000000BB", "2": ""}.get(ref), place=lambda cid: cid[-2:]
    )
    view = {"nearby": [{"type": "DOOR", "ref": str(i)} for i in range(1, 4)]}
    vision.orient(s, view)
    assert view["recent_areas"] == ["AA", "BB", "AA"] and "revisit" in view
    assert view["nearby"][0]["back_to_previous"] and view["nearby"][0]["leads_to"] == "BB"
    assert view["nearby"][1]["passage"] == "local gate"
    assert "passage" not in view["nearby"][2]


def test_disconnected_indoor_levels_get_only_short_one_way_descent_hypotheses():
    s = _scene()
    s.new_game = True
    s.cur["pos"] = [0, 0, 0]
    path = [(0, 0, 0), (150, 0, 0), (300, 0, -174), (450, 0, -174), (600, 0, -366)]
    links = [[1], [0], [3], [2], []]
    grid = NavGrid(path, links, z_tol=100)
    s.nav = NavGrid(interiors={0xAA: grid})
    goal = list(path[-1])
    assert grid.route(s.cur["pos"], goal) == [goal]
    s.cur["nearby"][0]["pos"] = goal
    answer = vision.compact(vision.survey(s, "path to name 00000022"))[0]
    assert answer["possible_one_way_drops"] == [174, 192] and answer["dead"] is False
    assert grid.descent(goal, s.cur["pos"], []) == []
    assert grid.descent(s.cur["pos"], goal, [list(path[2])]) == []
    assert not NavGrid(path, links).descent(s.cur["pos"], goal, [])
    assert not NavGrid([(0, 0, 0), (100, 0, -400)], [[], []], z_tol=100).descent(
        [0, 0, 0], [100, 0, -400], []
    )
    connected = NavGrid(path, [[1], [0, 2], [1, 3], [2, 4], [3]], z_tol=100)
    assert not connected.descent(s.cur["pos"], goal, [])
    assert links == [[1], [0], [3], [2], []]


def test_hidden_row_relocated_by_identity_before_click(monkeypatch):
    s = _scene()
    s.new_game = True
    s.opt = SimpleNamespace(width=640, height=480)
    tab = dict(i=1, label="Armor and clothing tab", _px=[120, 100])
    item = dict(
        i=0, label="Steel armor", category="Apparel", stats={"armor": 4}, _px=[20, 400], _clipped=True
    )
    shown = {**item, "_clipped": False, "_px": [30, 120]}

    def menu(o, **kw):
        return {"kind": "inventory", "options": o["rows"], "text": []}

    monkeypatch.setattr(v3, "menu_of", menu)
    for rows, expected in [([shown], 2), ([dict(shown, label="Another piece")], 1), ([shown, shown], 1)]:
        s.cur.update(mode=2, cursor=[0, 0], rows=[item, tab])
        clicks = []

        def step(tf, kind, rows=rows, clicks=clicks):
            clicks.append(tf)
            s.cur = {**s.cur, "rows": rows}
            return s.cur

        s.step = step
        assert skills.menu_select(s, 0)["steps"] == expected
        assert len(clicks) == expected


def test_live_door_preview_uses_floor_point_when_available(monkeypatch):
    s = _scene()
    s.cur["nearby"] = [dict(ref="88", ft=24, pos=[0, 320, 160])]
    monkeypatch.setattr(vision, "preview", lambda s, p: {"path": p})
    assert vision.survey(s, "path to door")[0]["path"] == [0, 320, 160]
    s.names_index = SimpleNamespace(door_approach={"00000088": [0, 240, 0, 0]})
    hit = vision.survey(s, "path to door")[0]
    assert hit["path"] == [0, 240, 0] and hit["leg_dist"] == 240


def test_detour_uses_aligned_corridor_gap_only_for_observed_obstacle():
    points = [
        (0, 0, 0), (300, 0, 0), (600, 0, 0),
        (0, 400, 0), (180, 400, 0), (420, 400, 0), (600, 400, 0),
    ]
    links = [[1, 3], [0, 2], [1, 6], [0, 4], [3], [6], [5, 2]]
    grid = NavGrid(points, links, z_tol=100)
    s = _scene()
    s.new_game = True
    s.cur.update(target=dict(form_type=24, ref="99"), hud=["Needs a key"])
    s.cur["nearby"].append(dict(ref="99", ft=24, pos=[300, 0, 70]))
    goal = [600, 0, 0]
    assert not skills.detour(s, grid, s.cur, goal, [])
    skills.remember_gate(s, s.cur)
    path = skills.detour(s, grid, s.cur, goal, [])
    assert path == [list(points[i]) for i in (0, 3, 4, 5, 6, 2)]
    assert not skills.detour(s, grid, s.cur, goal, [list(points[4])])
    assert not skills.detour(s, grid, s.cur, [300, 0, 70], [])
    assert not skills.detour(s, grid, {**s.cur, "pos": goal}, [0, 0, 0], [])
    assert links[4] == [3] and links[5] == [6]
    # A gap through the gate itself, across floors, or round a corner is not inferred.
    for changed in [(420, 400, 230), (420, 490, 0), (500, 400, 0)]:
        other = NavGrid(points[:5] + [changed, points[6]], links, z_tol=100)
        assert not skills.detour(s, other, s.cur, goal, [])
    assert not NavGrid(points[:3], [[1], [0, 2], [1]], z_tol=100).detour(
        [0, 0, 0], goal, [], [[300, 0, 70]]
    )


def test_path_search_and_action_validation_accept_current_live_survey_refs_only():
    from vibqa.play.session import PlaySession

    s = _scene()
    hits = vision.compact(vision.survey(s, "path to 00000022"))
    assert len(hits) == 1 and hits[0]["dead"] is False
    assert not vision.survey(s, "path to 00000024")  # unknown life state
    view = {"nearby": [], "survey": [*hits, {"ref": "00000044", "static": True}]}
    assert PlaySession._nearby_refs(view) == {"00000022"}
    assert PlaySession._nearby_refs({"nearby": []}) == set()
    assert PlaySession._nearby_refs({"survey": hits}) is None


def test_elevated_activator_routes_to_nearby_floor_and_keeps_live_target():
    s = _scene()
    s.new_game = True
    grid = NavGrid([(0, 0, 0), (0, 400, 0), (500, 400, 0)], [[1], [0, 2], [1]], z_tol=100)
    s.nav = NavGrid(interiors={0xAA: grid})
    target = [500, 500, 116]
    assert grid.route(s.cur["pos"], target) == [target]
    floor = skills.interaction_approach(s, "00000081", "ACTI", target)
    assert floor == [500, 400, 0]
    assert [0, 400, 0] in grid.route(s.cur["pos"], floor, off_factor=skills.OFF_GRID_LAND)
    assert skills.interaction_approach(s, "00000081", "NPC_", target) is None
    assert skills.interaction_approach(s, "00000081", "ACTI", [500, 500, 300]) is None


def test_travel_and_go_to_share_failed_approach_until_the_world_changes():
    s = _scene()
    s.new_game = True
    s.cur["nearby"] = [dict(ref="88", ft=24, pos=[0, 500, 0])]
    def step(tf, kind):
        s.seq += 1
        return {**s.cur, "frames_run": tf.frames}
    s.step = step
    assert skills.go_to(s, "00000088")["outcome"] == "stuck"
    hit = vision.survey(s, "door")[0]
    result = vision.approach(s, hit)
    assert result["outcome"] == "same_blocked_route" and result["steps"] == 0
    s.cur["pos"] = [0, 200, 0]
    assert vision.approach(s, hit)["steps"] > 0


@pytest.mark.parametrize("label", ["Enter character name.", "AlreadyNamed", "Hero|"])
def test_character_name_never_types_blindly_or_twice(label, monkeypatch):
    s = _scene()
    s.opt = SimpleNamespace(width=640, height=480)
    s.cur.update(mode=2, top_menu=1036, menu_tiles=[
        dict(i=7, id=10, n="race_name", v=1, tg=1, s=label, x=150, y=90, w=100, h=38)
    ])
    monkeypatch.setattr(skills, "menu_select", lambda *_: {"steps": 1, "frames": 32})
    s.step = lambda *_: pytest.fail("typing without a verified empty cursor")
    result = skills.name_character(s, "Hero")
    assert result["outcome"] == ("name_verified" if label == "Hero|" else "name_not_ready")


def test_directed_inspection_uses_one_uninterrupted_look_then_requests_the_frame():
    s = _scene()
    reply = {"action": {"type": "inspect", "yaw_deg": 180, "pitch_deg": -32}, "why": "look up"}
    action = v3.validate_reply_v3(reply, clean=True)["action"]
    turns = []

    def step(tf, kind):
        turns.append((tf, kind))
        return {"frames_run": tf.frames, "mode": 1}

    s.step = step
    assert skills.inspect_view(s, {"type": "inspect"})["frames"] == 0
    result = skills.inspect_view(s, action)
    assert len(turns) == 1 and turns[0][1] == "look"
    tf = turns[0][0]
    assert not tf.stop_on_target and tf.frames == result["frames"] > 0
    assert all(" mouse_move " in line for line in tf.lines)
    assert sum(int(line.split()[3]) for line in tf.lines) < 0
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(reply, clean=True, menu_kind="dialogue")
    reply["action"]["pitch_deg"] = 90
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(reply, clean=True)


@pytest.mark.parametrize(
    "after_scroll, expected",
    [("visible", "clicked"), ("same", "outside_list"), ("different", "recheck_list")],
)
def test_scroll_list_checks_pane_and_relocates_the_requested_row(after_scroll, expected):
    def menu(y, label):
        return {
            "mode": 2, "top_menu": 1032, "cursor": [0, 0], "frames_run": 38,
            "menu_tiles": [
                dict(i=3, p=-1, n="skills_list_pane", v=1, y=205),
                dict(i=4, p=3, n="row", v=1, tg=1, id=99, li=12, x=200, y=y, w=270, h=55),
                dict(i=5, p=4, n="row_name", v=1, a=200, x=210, y=y+8, w=180, h=38, s=label),
                dict(i=6, p=-1, n="skills_list_scroll_bar", v=1, tg=1, id=2, x=480, y=237, w=20, h=500),
                dict(i=7, p=6, n="vertical_scroll_marker", v=1, tg=1, id=3, x=480, y=237, w=20, h=42),
            ],
        }

    s = _scene()
    s.new_game = True
    s.opt = SimpleNamespace(width=640, height=480)
    s.cur = menu(865, "Choice")
    first = v3.menu_of(s.cur, clean=True)
    assert first["kind"] == "birthsign"
    assert first["options"][0]["_scroll_px"] == [245, 129, 358]
    below = v3.menu_of(menu(1200, "Below"), clean=True)
    assert below["options"][0]["_scroll_px"] == [245, 129, 358]
    assert v3.public_menu(first)["options"] == [{"i": 0, "label": "Choice"}]
    clicks = []

    def step(tf, kind):
        clicks.append(tf)
        if len(clicks) == 1:
            s.cur = menu(
                865 if after_scroll == "same" else 700, "Other" if after_scroll == "different" else "Choice"
            )
        else:
            s.cur = {"mode": 1}
        return s.cur

    s.step = step
    result = skills.menu_select(s, 0)
    assert result["outcome"] == expected
    assert len(clicks) == (2 if expected == "clicked" else 1)
