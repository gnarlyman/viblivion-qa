"""Map results, listening and gear operate without a plan, compass or quest-specific data."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import protocol as P
from vibqa.play import skills, v3, vision
from vibqa.play.nav import near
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


@pytest.mark.parametrize("kind", ["healing", "magicka", "repair"])
def test_supply_survey_is_a_lead_only_for_accessible_unsearched_live_containers(kind):
    s = _scene()
    s.cur["nearby"] = [
        dict(ft=23, ref=str(n), base=str(n), pos=[n, 0, 0]) for n in range(20, 26)
    ]
    s.world = SimpleNamespace(owner_match=lambda ref, cell, ranks: False if ref.endswith("23") else None)
    s.saved_stats = {"level": 3}
    s.progress = SimpleNamespace(opened={("000000AA", "00000020")}, access_warnings={"00000021": "CONT"})
    s.cur.update(target=dict(form_type=23, ref="22"), crime_warning=True)

    def potential(base, level, need):
        if level == 3 and need == kind:
            return dict(potential=[dict(name="test", source="fixed" if base.endswith("25") else "leveled")])
        return {}

    s.supply_lists = SimpleNamespace(query=potential)
    s.survey_query = "supplies " + kind
    s.survey_cell = s.cur["cell_id"]
    s.survey = vision.survey(s, s.survey_query)
    rows = vision.compact(s.survey)
    assert [r["ref"] for r in rows] == ["00000025", "00000024"]
    assert rows[0]["possible_stock"] == [{"source": "fixed", "name": "test"}]
    assert "unverified" in rows[0]["check"]
    s.progress.opened.add(("000000AA", "00000025"))
    s.progress.access_warnings["00000022"] = "CONT"  # recorded by Progress between observations
    s.cur.update(target=dict(form_type=23, ref="23"), crime_warning=False)
    visible = {}
    vision.refresh_survey(s, visible)
    assert [r["ref"] for r in visible["survey"]] == ["00000023", "00000024"]
    s.saved_stats = {}
    assert not vision.survey(s, s.survey_query)
    assert "loaded" in vision.empty_survey_hint(s.survey_query)


@pytest.mark.parametrize("kind,form", [("healing", 40), ("magicka", 40), ("repair", 27)])
def test_supply_survey_prioritizes_visible_loose_items_but_respects_ownership(kind, form):
    from vibqa.play.progress import Progress

    s = _scene()
    s.cur["nearby"] = [dict(ft=form, ref=str(n), base="A", pos=[n, 0, 0]) for n in range(21, 25)]
    s.cur["nearby"].append(dict(ft=23, ref="20", base="B", pos=[1, 0, 0]))
    s.world = SimpleNamespace(owner_match=lambda ref, cell, ranks: False if ref.endswith("23") else None)
    s.saved_stats = {"level": 3}
    s.progress = Progress()
    s.progress.remember_visit(dict(action={"type": "look"}, model_obs_after={"target": {
        "ref": "00000021", "type": P.FORM_TYPES[form], "crime_warning": True,
    }}))
    s.cur.update(target=dict(form_type=form, ref="22"), crime_warning=True)
    s.supply_lists = SimpleNamespace(
        query=lambda *args: dict(potential=[dict(name="possible", source="fixed")]),
        loose=lambda base, ft, need: "supply" if base == "0000000A" and need == kind else None,
    )
    query = "supplies " + kind
    rows = vision.compact(vision.survey(s, query))
    assert [r["ref"] for r in rows] == ["00000024", "00000020"]
    assert rows[0]["name"] == "supply" and rows[0]["type"] == P.FORM_TYPES[form]
    assert "possible_stock" not in rows[0] and "permission" in rows[0]["check"]
    assert rows[1]["possible_stock"][0]["source"] == "fixed"
    s.progress.remember_visit(dict(action={"type": "look"}, model_obs={"target": {
        "ref": "00000022", "type": P.FORM_TYPES[form], "crime_warning": True,
    }}))
    s.cur["nearby"].pop(3)
    s.cur.update(target=dict(form_type=form, ref="21"), crime_warning=False)
    assert [r["ref"] for r in vision.survey(s, query)] == ["00000021", "00000020"]


def test_crime_warning_belongs_only_to_the_current_valid_crosshair_target():
    session = _scene()
    session.cur["target"] = {"ref": "25", "form_type": 23}

    def view(clean=True):
        return v3.model_observation_v3(
            session.cur, turn=1, world0=0, names={}, last=None, name_of=session.name_of, clean=clean
        )

    for value in (True, False):
        session.cur["crime_warning"] = value
        assert view()["target"]["crime_warning"] is value
        assert all("crime_warning" not in row for row in view()["nearby"])
        assert "crime_warning" not in view(False)["target"]
    for unknown in (None, -1, "false"):
        session.cur["crime_warning"] = unknown
        assert "crime_warning" not in view()["target"]
    session.cur.update(crime_warning=True, target=None)
    assert view()["target"] is None


def test_owned_books_can_be_read_and_only_doors_block_the_route():
    session = _scene()
    session.training = SimpleNamespace(books={"00000030": "Alchemy"})
    session.progress = SimpleNamespace(access_warnings={"00000031": "BOOK"}, opened_books=set())
    session.cur["nearby"] = [
        dict(ref=ref, base="30", ft=21, pos=[distance, 0, 0])
        for ref, distance in (("31", 10), ("32", 20))
    ]

    def first():
        hit, = vision.skill_books(session, session.cur, {"Alchemy"}, limit=1)
        assert "prior_crime_warning" not in hit
        return hit["ref"]

    assert first() == "00000031"
    session.cur.update(target={"ref": "32", "form_type": 21}, crime_warning=True)
    warned, = vision.skill_books(session, session.cur, {"Alchemy"}, limit=1)
    assert warned["ref"] == "00000031" and "without taking" in warned["check"]
    assert not warned.get("prior_crime_warning")
    session.cur.update(target={"ref": "31", "form_type": 21}, crime_warning=False)
    assert first() == "00000031"
    assert session.progress.access_warnings == {"00000031": "BOOK"}


@pytest.mark.parametrize("query", ["skill book Alchemy", "trainer Alchemy"])
def test_survey_fills_page_with_unwarned_destinations_from_later_results(query):
    session = _scene()
    session.cur["nearby"] = []
    session.training = SimpleNamespace(books={"00000030": "Alchemy"})
    session.progress = SimpleNamespace(access_warnings={"000000D1": "DOOR"}, opened_books=set())
    requests = []
    atlas = [
        {
            "ref": f"{i:08X}" if query.startswith("skill") else None,
            "type": "BOOK" if query.startswith("skill") else "SPAWN",
            "name": f"Lead {i}", "cell": "000000CC", "pos": [0, 0, 0], "static": True,
            "getting_there": {
                "type": "DOOR", "ref": "000000D1" if i <= 8 else "000000D2",
                "destination": "000000CC", "cell": "000000AA", "pos": [10, 0, 0],
            },
        }
        for i in range(1, 11)
    ]

    def lookup(*args):
        requests.append(args[-1])
        return atlas[: args[-1]]

    session.world = SimpleNamespace(
        skill_book_locations=lookup, service_locations=lookup,
        door_destination=lambda ref: "000000CC", place=lambda cell: "Guild Hall",
    )
    results = vision.survey(session, query)
    assert requests == [8, 16]
    assert [hit["name"] for hit in results] == ["Lead 9", "Lead 10", *[f"Lead {i}" for i in range(1, 7)]]
    assert [bool(hit.get("prior_crime_warning")) for hit in results] == [False] * 2 + [True] * 6
    assert all("prior_crime_warning" not in hit for hit in atlas)

    requests.clear()
    session.cur.update(target={"ref": "D1", "form_type": 24}, crime_warning=False)
    assert [hit["name"] for hit in vision.survey(session, query)] == [f"Lead {i}" for i in range(1, 9)]
    assert requests == [8]


def test_unconfirmed_ownership_is_not_as_strong_as_a_live_crime_warning():
    session = _scene()
    session.progress = SimpleNamespace(access_warnings={"000000D1": "DOOR"})
    session.world = SimpleNamespace(door_destination=lambda ref: "000000CC")
    atlas = [
        dict(name=name, mapped_owner="no confirmed match", cell=cell,
             getting_there=dict(ref=ref, destination=dest))
        for name, cell, ref, dest in (
            ("Warned", "000000CC", "000000D1", "000000CC"),
            ("Entrance warned", "000000CC", "000000D2", "000000BB"),
            ("Unchecked", "000000DD", "000000D3", "000000DD"),
        )
    ]

    def first():
        result, = vision._access_order(session, session.cur, [], 1, lambda n: atlas[:n])
        assert result["mapped_owner"] == "no confirmed match"
        return result["name"]

    assert first() == "Unchecked"
    session.cur.update(target=dict(ref="D1", form_type=24), crime_warning=False)
    assert first() == "Warned"


def test_skill_book_search_explains_when_all_results_have_access_caveats():
    hit = dict(type="BOOK", skill="Armorer", static=True)
    a, b = dict(hit, mapped_owner="no confirmed match"), dict(hit, prior_crime_warning="Door")
    assert vision.book_access([b])["prior_warnings"] == 1
    for control in ([], [a, b], [a, hit], [a, dict(b, type="DOOR")], [dict(b, skill=None)]):
        assert not vision.book_access(control)


def test_remote_books_are_not_reported_as_local_quest_matches():
    remote = dict(type="BOOK", static=True, getting_there={"type": "DOOR"})
    assert vision.remote_item_matches([remote, remote])
    assert not vision.remote_item_matches([])
    assert not vision.remote_item_matches([remote, dict(type="BOOK", static=True)])
    assert not vision.remote_item_matches([remote, dict(type="BOOK", static=False)])
    assert not vision.remote_item_matches([dict(remote, type="SPAWN")])
    assert not vision.remote_item_matches([dict(remote, skill="Block")])


def test_survey_handles_live_state_and_filters_unknown():
    session = _scene()
    assert [r["dead"] for r in vision.survey(session, "actor")] == [True, False]
    assert [r["ref"] for r in vision.survey(session, "enemies")] == ["00000022"]
    assert [r["type"] for r in vision.survey(session, "loot")] == ["NPC_", "CONT"]
    assert not vision.survey(session, "name 00000024")
    assert not vision.survey(session, "item")
    assert vision.compact(vision.survey(session, "corpse"))[0]["dead"] is True


def test_named_target_search_does_not_hide_survivors_behind_corpses():
    s = _scene()
    s.name_of = lambda *_: "Cave Rat"
    s.cur["nearby"] = [
        dict(ref=f"{i:08X}", ft=36, dead=int(i <= 9), hostile=0, pos=[0, i * 100, 0])
        for i in range(1, 11)
    ]
    for term in ("rat", "path to Cave Rat", "creature"):
        hits = vision.compact(vision.survey(s, term))
        assert len(hits) == 8
        assert hits[0]["ref"] == "0000000A" and hits[0]["dead"] is False
        assert hits[0]["hostile"] is False
    assert len(vision.survey(s, "living Cave Rat")) == 1
    assert not vision.survey(s, "enemy")
    assert all(r["dead"] for r in vision.survey(s, "corpse"))
    assert vision.survey(s, "00000001")[0]["dead"] is True
    s.cur["nearby"] = s.cur["nearby"][:-1]
    assert not vision.survey(s, "path to living rat")


@pytest.mark.parametrize("bodies", [2, 8, 12])
def test_bodies_here_do_not_hide_the_living_elsewhere(monkeypatch, bodies):
    """Mograsha killed the eight trolls of one cave. Two stood in the next. She was told of bodies."""
    s = _scene()
    s.name_of = lambda *_: "Swamp Troll"
    s.cur["nearby"] = [dict(ref=f"{i:08X}", ft=36, dead=1, hostile=0, pos=[0, i * 100, 0])
                       for i in range(1, bodies + 1)]
    next_door = dict(name="Swamp Troll", type="SPAWN", static=True, cell="000000BB", pos=[50, 50, 0],
                     at_save="0004D049")
    s.world = SimpleNamespace(search=lambda *_, **__: [dict(next_door)], area_kind=lambda *_: "interior",
                              same_space=lambda *_: False)
    monkeypatch.setattr(vision, "where_it_goes_on", lambda *_: [])
    monkeypatch.setattr(vision, "laid_out", lambda session, hits, *_: hits)
    hits = vision._survey(s, "Swamp Troll")
    assert hits[0].get("at_save") == "0004D049" and len(hits) == min(8, bodies + 1)


@pytest.mark.parametrize("label", ["Gate", "Gate to Foothills"])
def test_live_door_search_keeps_destination_matches_ahead_of_other_cells(label):
    s = _scene()
    s.cur["nearby"] = [dict(ref="81", ft=24, pos=[0, 300, 0]), dict(ref="82", ft=24, pos=[0, 80, 0])]
    s.name_of = lambda ref, base: label if ref.endswith("81") else "Gate"
    local = dict(type="DOOR", cell="000000AA", name="Gate to Foothills", static=True, ref="00000081")
    remote = dict(local, ref="00000091", cell="000000CC", pos=[120, 200, 0])
    s.world = SimpleNamespace(
        door_destination=lambda ref: "000000BB" if ref.endswith("81") else "",
        place=lambda cid: "Foothills",
        search=lambda *a, **k: [local, remote],
        same_space=lambda *a: False,
    )
    for term in ("path to Gate to Foothills", "Foothills"):
        hits = vision.compact(vision.survey(s, term))
        assert len(hits) == 2 and hits[0]["ref"] == "00000081" and hits[0]["name"] == "Gate to Foothills"
        assert hits[1]["static"] and "ref" not in hits[1]
    assert not vision.survey(s, "Other destination")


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


@pytest.mark.parametrize("aimed", [False, True])
def test_a_door_that_was_far_away_is_faced_on_arrival(monkeypatch, aimed):
    """Mograsha crossed a plane of Oblivion to a cave, looked at the rock beside its door, and turned back."""
    s = _scene()
    s.world = SimpleNamespace(same_space=lambda *a: False)
    s.cur.update(nearby=[], target=None)
    door = dict(name="Door", type="DOOR", ref="00000077", static=True, pos=[9000, 0, 0],
                approach=[8960, 0, 0, 1], can_approach=True)

    def walk(session, p, door):
        row = {"ref": "0x00000077", "base": "0x1", "ft": 24, "pos": [9000, 0, 0]}
        session.cur.update(nearby=[row], pos=[8960, 0, 0],
                           target={"ref": "0x00000077"} if aimed else {"ref": "0x00000078"})
        return {"outcome": "at_door", "steps": 9, "frames": 90, "door": door}

    faced = []
    monkeypatch.setattr(skills, "travel", walk)
    monkeypatch.setattr(skills, "go_to", lambda session, ref: faced.append(ref) or {
        "outcome": "arrived", "steps": 1, "frames": 5})
    out = vision.approach(s, door)
    assert faced == ([] if aimed else ["00000077"])
    assert (out["outcome"], out["frames"]) == (("at_door", 90) if aimed else ("arrived", 95))


def test_loose_item_behind_a_wall_is_not_reported_as_arrived(monkeypatch):
    # AI-255: travel stops on straight-line distance. A Repair Hammer 44 units away through a wall
    # was "arrived" every time with zero steps, and the model nudged at the wall until it stalled.
    s = _scene()
    s.cur["nearby"] = []
    hammer = dict(
        name="Repair Hammer", type="MISC", ref="000000AB", static=False, pos=[40, 0, 0], can_approach=True
    )
    arrived = {"outcome": "arrived", "steps": 0, "frames": 0, "dist": 40}
    monkeypatch.setattr(skills, "travel", lambda s, p, door: arrived)
    out = vision.approach(s, hammer)
    assert out["outcome"] == "not_reachable_here" and "Repair Hammer" in out["hint"]
    s.cur["nearby"] = [dict(ref="AB", ft=31, pos=[600, 0, 0])]
    monkeypatch.setattr(skills, "go_to", lambda s, ref, open_gates: {"outcome": "arrived", "ref": ref})
    assert vision.approach(s, hammer) == {"outcome": "arrived", "ref": "000000AB"}
    # A world-data placement of the same item (static, not seen live) is also not reached...
    s.cur["nearby"] = []
    assert vision.approach(s, {**hammer, "static": True})["outcome"] == "not_reachable_here"
    # ...while places and furniture keep plain travel arrival.
    assert vision.approach(s, {**hammer, "static": True, "type": "STAT"})["outcome"] == "arrived"


@pytest.mark.parametrize("action", ["go_to", "travel"])
@pytest.mark.parametrize("routed", [False, True])
def test_timeout_shows_grid_progress_while_direct_distance_increases(monkeypatch, action, routed):
    s = _scene()
    goal = [1000, 0, 0]
    s.cur["nearby"] = [dict(ft=23, ref="81", pos=goal)]
    s.nav = SimpleNamespace(route=lambda *a, **kw: [[0, 800, 0], [1000, 800, 0], goal]) if routed else None
    monkeypatch.setattr(skills, "MAX_FRAMES", 1)
    monkeypatch.setattr(skills, "TRAVEL_MAX_FRAMES", 1)

    def step(tf, kind):
        s.cur = dict(s.cur, pos=[0, 400, 0], frames_run=tf.frames)
        return s.cur

    s.step = step
    preview = vision.preview(s, goal)
    result = skills.go_to(s, "00000081") if action == "go_to" else skills.travel(s, goal)
    assert result["outcome"] == "timeout" and result["dist"] > 1000
    if routed:
        assert preview["route_length"] == 2600
        assert result["route_progress"] == {"start": 2600, "remaining": 2200}
    else:
        assert "route_progress" not in result and "route_length" not in preview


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


@pytest.mark.parametrize("eye, seen", [(1, False), (3, True)])
def test_a_talk_is_overheard_crouched(eye, seen):
    # Veyra stood upright beside Ma'zaddha and Nelrene, night after night (AI-953)
    s = _scene()
    s.cur["nearby"], s.cur["body"], s.seq = [], {"sneaking": 0}, 1
    kinds = []

    def step(tf, kind):
        kinds.append(kind)
        if kind == "hide":
            assert any("0x1D" in line for line in tf.lines)
            s.cur["body"] = {"sneaking": 1 - s.cur["body"]["sneaking"], "detected": eye}
        else:
            assert s.cur["body"]["sneaking"] == 1
        return {**s.cur, "frames_run": tf.frames}

    s.step = step
    out = skills.overhear(s)
    assert out["outcome"] == "quiet" and out.get("seen", False) is seen and "eyed" not in out
    assert out.get("hint") == (skills.NOT_YET if seen else None)  # nobody has spoken: they may still come
    assert kinds == ["hide", *["listen"] * 30, "hide"] and s.cur["body"]["sneaking"] == 0


def test_a_talk_that_was_heard_was_not_spoiled():
    s = _scene()
    s.cur["nearby"], s.cur["body"], s.seq = [], {"sneaking": 1, "detected": 3}, 1
    heard = [[], [], ["Will Anya assist us?"], [], [], [], [], ["Good. Keep your head down."]]
    s.step = lambda tf, kind: {**s.cur, "frames_run": tf.frames, "hud_since": heard.pop(0) if heard else []}
    out = skills.listen(s, skills.OVERHEAR_S, looks=60, rest=skills.PAUSES_S)
    assert not heard and out["steps"] == 8 + 6  # five looks of silence between two lines do not end it
    assert out["eyed"] > 1 and out["spoke"]  # and what ends the talk well did not come
    heard[:] = [["Will Anya assist us?"], ["Good. Keep your head down."]]
    s.cur["body"] = {"sneaking": 1, "detected": 3}
    s.step = lambda tf, kind: {**s.cur, "frames_run": tf.frames, "hud_since": heard.pop(0),
                               "mode": 1 if heard else 2}
    out = skills.listen(s, skills.OVERHEAR_S, looks=60, rest=skills.PAUSES_S)
    assert out["outcome"] == "menu_opened" and "eyed" not in out  # the journal came up: it was heard


def _bear(*, near=True, hp=400.0, blow=10.0, ends=None):
    s = SimpleNamespace(seq=1, sent=[], cur={
        "mode": 1, "hp": hp, "possessions": {"max_hp": 400.0}, "nearby": [{"ref": "01002695"}] * near})

    def step(turn, kind):
        s.sent.append(turn)
        s.cur = {**s.cur, "hp": s.cur["hp"] - blow, "frames_run": turn.frames,
                 "mode": 2 if len(s.sent) == ends else 1}
        return s.cur

    s.step = step
    return s


@pytest.mark.parametrize("more, outcome, looks", [
    ({"ends": 15}, "menu_opened", 15), ({"blow": 30.0}, "hp_low", 9),
    ({"near": False, "blow": 0.0}, "quiet", skills.PAUSES_S), ({"blow": 0.0}, "time_limit", skills.ENDURE_S)])
def test_a_trial_is_borne_without_a_blow(monkeypatch, more, outcome, looks):
    # batch1_knight_142: `listen` ended before Kynareth's bear at once, and what came next was a fight.
    monkeypatch.setattr(skills, "_hostiles", lambda obs, near: {n["ref"] for n in obs["nearby"]})
    s = _bear(**more)
    out = skills.endure(s)
    assert (out["outcome"], out["steps"]) == (outcome, looks)
    assert not any(turn.lines for turn in s.sent)


def test_a_trial_is_borne_behind_the_shield(monkeypatch):
    """Urzara stood before Andragil with the shield on, and should block. It is raised once, kept up, and let
    go at the end."""
    from vibqa.play import chores

    s = _bear(ends=6)
    s.cur |= {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "body": {"weapon_out": 0}}
    foe = {"ref": "0000A131", "dist": 90.0, "pos": [0.0, 90.0, 0.0]}
    monkeypatch.setattr(skills.P, "nearby_raw", lambda obs: [foe])
    monkeypatch.setattr(skills, "_hostiles", lambda obs, near: {foe["ref"]})
    monkeypatch.setattr(chores, "shield_ready", lambda session: True)
    monkeypatch.setattr(chores, "face", lambda session, obs, foe: (0.0, ["1 mouse_move 3 0"], 1))
    first = s.step

    def step(turn, kind):
        out = first(turn, kind)
        out["body"] = {"weapon_out": 1}  # the first press draws it
        return out

    s.step = step
    assert skills.endure(s)["outcome"] == "menu_opened"
    down = [any("button 1 down" in line for line in turn.lines) for turn in s.sent]
    assert down == [False, True, False, False, False, False]
    assert all(turn.keep_buttons == 2 for turn in s.sent[1:])
    s = _bear(blow=60.0)
    s.cur |= {"body": {"weapon_out": 1}}
    assert skills.endure(s)["outcome"] == "hp_low" and s.sent[-1].lines == ["0 mouse_button 1 up"]



def _dive(monkeypatch, *, air=lambda s: False, away=(), ends=None):
    """On the bed of the bay, beside her teacher."""
    s = _bear(near=False, blow=0.0, ends=ends)
    s.walks = 0
    s.cur |= {"pos": [0.0, 0.0, -1100.0], "body": {"underwater": 1, "breath": 30.0}}

    def nearby(obs):
        gone = len(s.sent) in away and s.walks < away.index(len(s.sent)) + 1
        return [{"ref": "0003C166", "type": "NPC_", "dead": 0, "hostile": 0, "dist": 500.0 if gone else 90.0}]

    def go_to(session, ref, **how):
        assert ref == "0003C166" and how["following"]
        s.walks += 1
        return {"outcome": "stationary", "steps": 3, "frames": 60}

    monkeypatch.setattr(skills.P, "nearby_raw", nearby)
    monkeypatch.setattr(skills, "_find", lambda obs, ref: nearby(obs)[0])
    monkeypatch.setattr(skills, "_submerged", lambda obs: True)
    monkeypatch.setattr(skills, "swims", lambda obs: True)
    monkeypatch.setattr(skills, "_hostiles", lambda obs, near: set())
    monkeypatch.setattr(skills, "go_to", go_to)
    monkeypatch.setattr(skills, "surface", lambda s: {"outcome": "surfaced", "steps": 5, "frames": 100})
    monkeypatch.setattr(skills.breath, "ends", lambda session, obs: air(s))
    return s


def test_a_trial_under_water_is_borne_beside_the_teacher(monkeypatch):
    # batch1_knight_204: "hp_low" at full health, three times, because she swam. The trial takes six minutes.
    s = _dive(monkeypatch, ends=365)
    assert skills.endure(s)["outcome"] == "menu_opened" and len(s.sent) == 365 and not s.walks
    s = _dive(monkeypatch, away=[20, 200], ends=365)
    assert skills.endure(s)["outcome"] == "menu_opened" and s.walks == 2
    assert skills.endure(_dive(monkeypatch))["outcome"] == "time_limit"


def test_with_nothing_to_breathe_there_she_comes_up(monkeypatch):
    out = skills.endure(_dive(monkeypatch, air=lambda s: len(s.sent) >= 12))
    assert (out["outcome"], out["steps"]) == ("low_breath", 17)
    s = _bear(near=False)
    monkeypatch.setattr(skills, "_submerged", lambda obs: False)
    assert skills.endure(s)["outcome"] == "entered_liquid"  # at the surface: not too hurt for it


@pytest.mark.parametrize("how", ["unseen", "endure"])
def test_only_the_new_drivers_may_say_how_to_listen(how):
    reply = {"action": {"type": "listen", how: True}, "why": "w", "note": "n"}
    assert v3.validate_reply_v3(reply, clean=True)["action"] == {"type": "listen", how: True}
    reply["action"][how] = False
    assert v3.validate_reply_v3(reply, clean=True)["action"] == {"type": "listen"}
    reply["action"][how] = "yes"
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(reply, clean=True)


def test_small_talk_between_others_is_nothing_to_wait_for():
    # rt_shara_11 heard two mages out for a minute: news from Morrowind, a cough, "Goodbye" (AI-581).
    s = _scene()
    s.cur["nearby"], s.small_talk = [], frozenset({"have you heard any word about the other provinces?"})
    lines = [["Have you heard any word  about the other provinces?", "[COUGH]"], ["Ahhh...."], ["Great!"]]

    def step(tf, kind):
        return {**s.cur, "frames_run": tf.frames, "hud_since": lines.pop(0) if lines else []}

    s.step = step
    assert skills.listen(s, 4.0) == {"outcome": "quiet", "steps": 2, "frames": 240}
    lines[:] = [["Sir, this property has been seized. Leave immediately."], ["I'll go nowhere with you!"]]
    assert skills.listen(s, 4.0)["steps"] > 4  # a scene is heard to its end


def test_a_long_wait_with_nobody_hostile_near_listens_to_the_scene():
    # life_01_032 sat out the welcome at Cloud Ruler Temple in twelve waits of five seconds.
    s = _scene()
    assert not skills.lets_a_scene_play(s.cur, 5000)  # an enemy stands beside her
    s.cur["nearby"] = []
    assert skills.lets_a_scene_play(s.cur, 5000) and not skills.lets_a_scene_play(s.cur, 500)
    assert not skills.lets_a_scene_play({**s.cur, "mode": 2}, 5000)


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


@pytest.mark.parametrize("lock", ["Needs a key", "Requires a key", "Very Easy", "Easy",
                                  "Average", "Hard", "Very Hard"])
def test_prompt_under_crosshair_stops_walk_without_opening_gate(lock):
    s = _scene()
    s.new_game = True
    s.cur.update(target={"form_type": 24, "ref": "99"}, hud=[lock], rot=[0, 1.57])
    s.cur["nearby"][0]["pos"] = [300, 0, 0]  # too far to speak to between bars
    assert skills.go_to(s, "00000022")["blocked_by"] == "00000099"
    assert skills.open_door(s, "00000099")["outcome"] == "locked_door"
    s.cur["hud"] = []
    assert skills.locked_target(s.cur) is None
    s.cur.update(target={"form_type": 35, "ref": "22"}, hud=[lock])
    assert skills.locked_target(s.cur) is None


@pytest.mark.parametrize("state, locked", [(None, True), (3, True), (4, True), (1, False), (2, False)])
def test_the_word_for_its_lock_outlasts_the_opening_of_a_door(state, locked):
    # batch1_knight_173 at Cylarne: somebody was opening the door, and the screen still said "Needs a key".
    door = dict(ref="99", ft=24, pos=[100, 0, 0], **({"open_state": state} if state else {}))
    obs = {"mode": 1, "target": {"form_type": 24, "ref": "99"}, "hud": ["Needs a key"], "nearby": [door]}
    assert skills.locked_target(obs) == ("00000099" if locked else None)


@pytest.mark.parametrize("load_doors", [None, set(), {"00000099"}])
def test_locked_entrance_is_not_a_gate_on_a_walk_to_another_door(load_doors):
    s = _scene()
    s.new_game = True
    s.names_index = SimpleNamespace(load_doors=load_doors) if load_doors is not None else None
    s.cur.update(target={"form_type": 24, "ref": "99"}, hud=["Very Easy"], rot=[0, 1.57])
    s.cur["nearby"] = [
        dict(ref="99", ft=24, pos=[100, 0, 0]), dict(ref="22", ft=24, pos=[1000, 250, 0]),
    ]
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur = dict(s.cur, mode=2, stop_reason="menu_opened", frames_run=tf.frames)
        return s.cur

    s.step = step
    skills.remember_gate(s, s.cur)
    before = s.cur
    result, s.cur = skills.go_to(s, "00000022"), before
    if load_doors:
        assert sent == ["walk"]
        assert not getattr(s, "blocked_gates", {})
        assert result["outcome"] == "menu_opened"
    else:
        assert not sent and result["blocked_by"] == "00000099"
    assert skills.locked_target(s.cur) == "00000099"
    assert skills.open_door(s, "00000099")["outcome"] == "locked_door"
    assert "open_gate" not in sent


def test_aim_at_a_living_actor_reports_a_newly_visible_lock_without_sweeping():
    s = _scene()
    s.new_game = True
    actions = []

    def step(tf, kind):
        actions.append(kind)
        s.cur = dict(s.cur, frames_run=tf.frames, target=dict(ref="99", form_type=24), hud=["Very Easy"])
        return s.cur

    s.step = step
    assert skills.go_to(s, "00000022")["blocked_by"] == "00000099"
    assert set(actions) == {"aim"} and len(actions) == len(skills.AIM_OFFSETS)  # every point, and no sweep


@pytest.mark.parametrize("before", [False, True])  # the bar is under the crosshair from the start
@pytest.mark.parametrize("gap, outcome", [(3, "arrived"), (99, "locked_door")])
def test_a_prisoner_is_spoken_to_between_the_bars(gap, outcome, before):
    """Jorundr stood 98 units from batch1_knight_056, with a bar of his cell before the crosshair (AI-837)."""
    s = _scene()
    s.new_game = True
    s.cur["nearby"].append(dict(ref="99", ft=24, pos=[60, 0, 0]))
    if before:
        s.cur.update(target=dict(ref="99", form_type=24), hud=["Hard"], rot=[0, math.pi / 2])
    looks = []

    def step(tf, kind):
        looks.append(kind)
        bar = dict(target=dict(ref="99", form_type=24), hud=["Hard"])
        s.cur = dict(s.cur, frames_run=tf.frames, **(
            dict(target=dict(ref="22", form_type=35), hud=[]) if len(looks) >= gap else bar))
        return s.cur

    s.step = step
    assert skills.go_to(s, "00000022")["outcome"] == outcome
    assert looks.count("aim") == min(gap, len(skills.AIM_OFFSETS))


def test_retreat_heal_is_optional_and_limited_to_retreat():
    for kind, value in (("attack", True), ("retreat", "true"), ("retreat", 1), ("retreat", True)):
        action = dict(type=kind, ref="00000022", heal=value)
        reply = dict(action=action, why="Avoid harm", note="Wounded")
        if kind == "retreat" and value is True:
            assert v3.validate_reply_v3(reply, clean=True, nearby_refs={"00000022"})["action"] == action
        else:
            with pytest.raises(P.ActionError):
                v3.validate_reply_v3(reply, clean=True, nearby_refs={"00000022"})


@pytest.mark.parametrize("condition", ["ready", "fade", "stale", "mixed", "unaffordable", "full", "unknown"])
def test_retreat_only_casts_an_affordable_verified_self_heal_while_moving(monkeypatch, condition):
    from vibqa.play import care

    s = _scene()
    s.cur["nearby"][0]["pos"] = [0, 100, 0]
    effect = dict(effect="Restore Health", range="self", hostile=False, detrimental=False, magnitude=8)
    effects = [effect, dict(effect, hostile=True)] if condition == "mixed" else [effect]
    spell = dict(kind="spell", name="Recovery", effects=effects)
    s.peak_hp = 100
    s.magic = SimpleNamespace(describe=lambda key: spell if key == "0000000A" else {})
    s.cur.update(mp=20, hp=100 if condition == "full" else 60, possessions=dict(
        max_hp=100, spells_complete=condition != "unknown", spells=[dict(id="0000000A")],
        selected_spell="0000000B" if condition == "stale" else "0000000A",
    ))

    def pick(self, potion, **kw):
        assert not potion and kw["learned"] == {"recovery"}
        return dict(label="Recovery", effects=[effect], stats=dict(
            magicka_cost=21 if condition == "unaffordable" else 10,
        ))

    monkeypatch.setattr(care._Recovery, "choose", pick)
    turns = []

    def step(tf, kind):
        turns.append(tf)
        s.cur = dict(s.cur, frames_run=tf.frames, pos=[0, -20, 0], fade_lock=0)
        return s.cur

    s.step = step
    s.cur["fade_lock"] = int(condition == "fade")
    result = care.retreat_healing(s, "00000022")
    assert result["outcome"] == "blocked"
    taps = [t for t in turns if f"0 key_down 0x{P.KEY_DIK['cast']:02X}" in t.lines]
    # AI-303: magicka never dropped, so the press is retried a few steps later.
    assert len(taps) == (2 if condition in ("ready", "fade") else 0)
    if taps:
        first = int(condition == "fade")
        assert taps[0] is turns[first] and taps[1] is turns[first + skills.RETREAT_CAST_GAP]
        assert f"0 key_down 0x{P.KEY_DIK['back']:02X}" in taps[0].lines
        assert result["healing_attempt"]["mp"] == [20, 20]
        assert result["healing_attempt"]["presses"] == 2 and not result["healing_attempt"]["cast_landed"]


def test_a_retreat_heal_that_spends_magicka_is_not_pressed_again(monkeypatch):
    from vibqa.play import care

    s = _scene()
    s.cur["nearby"][0]["pos"] = [0, 100, 0]
    effect = dict(effect="Restore Health", range="self", hostile=False, detrimental=False, magnitude=8)
    s.peak_hp = 100
    s.magic = SimpleNamespace(describe=lambda key: dict(kind="spell", name="Recovery", effects=[effect]))
    s.cur.update(mp=20, hp=60, possessions=dict(
        max_hp=100, spells_complete=True, spells=[dict(id="0000000A")], selected_spell="0000000A",
    ))
    monkeypatch.setattr(care._Recovery, "choose", lambda self, potion, **kw: dict(
        label="Recovery", effects=[effect], stats=dict(magicka_cost=10)))
    turns = []

    def step(tf, kind):
        turns.append(tf)
        spent = 10 if any("0x" + f"{P.KEY_DIK['cast']:02X}" in line for t in turns for line in t.lines) else 0
        s.cur = dict(s.cur, frames_run=tf.frames, pos=[0, -20, 0], mp=20 - spent)
        return s.cur

    s.step = step
    result = care.retreat_healing(s, "00000022")
    taps = [t for t in turns if f"0 key_down 0x{P.KEY_DIK['cast']:02X}" in t.lines]
    assert len(taps) == 1 and result["healing_attempt"]["cast_landed"]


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
    # AI-296: after the first stalled step it backs away diagonally, left then right.
    assert len(turns) == 5 and all("key_down 0x1F" in tf.text() for tf in turns)
    assert "key_down 0x1E" not in turns[1].text() and "key_down 0x1E" in turns[2].text()
    assert "key_down 0x20" in turns[3].text()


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


@pytest.mark.parametrize("after", ["surface", "menu", "missing", "submerge"])
def test_surface_finishes_level_only_after_reaching_air(after):
    wet = {"swimming": 1, "underwater": 1}
    s = SimpleNamespace(cur=dict(mode=1, rot=[0, 1], body=wet), seq=0)
    sent = []

    def step(turn, kind):
        sent.append(turn)
        s.seq += 1
        level = len(sent) == 2
        body = dict(wet, underwater=int(level and after == "submerge"))
        s.cur = dict(mode=2 if after == "menu" else 1, frames_run=turn.frames,
                     body={} if after == "missing" else body, rot=[0 if level else -1.046866, 1])
        return s.cur

    s.step = step
    result = skills.surface(s)
    assert result["frames"] == sum(t.frames for t in sent)
    assert result["steps"] == len(sent)
    if after in ("menu", "missing"):
        assert len(sent) == 1 and result["outcome"] == "interrupted"
        return
    assert len(sent) == 2 and sent[1].seq == 1
    assert all(line.split()[1:3] == ["mouse_move", "0"] for line in sent[1].lines)
    assert sum(int(line.split()[-1]) for line in sent[1].lines) == 523
    assert result["outcome"] == ("interrupted" if after == "submerge" else "surfaced")
    if after == "surface":
        assert skills.surface(s)["outcome"] == "not_underwater" and len(sent) == 2


def test_only_the_door_she_came_through_is_the_way_back():
    # rt_shara_08: the upper door of the Corridors leads up in the same tower, and was called the way back.
    s = _scene()
    s.world = SimpleNamespace(door_destination=lambda ref: "000000BB", place=lambda cid: "The Fury Spike")
    s.area_history, s.came_by = ["000000BB", "000000AA"], "2"
    view = {"nearby": [{"type": "DOOR", "ref": ref} for ref in ("1", "2")]}
    vision.orient(s, view)
    assert [d.get("back_to_previous") for d in view["nearby"]] == [None, True]
    assert view["nearby"][0]["visited"]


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
    s.area_history = ["000000AA"]
    s.progress = SimpleNamespace(curiosity=SimpleNamespace(visited={"000000BB": "Inn"}))
    view = {"nearby": [{"type": "DOOR", "ref": "1"}]}
    vision.orient(s, view)
    assert view["nearby"][0] == dict(type="DOOR", ref="1", leads_to="BB", visited=True)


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
    # The click took her to a tab, and the rest of the list was gone from her view (AI-513).
    views = [[shown, dict(i=1, label="All items tab", _px=[60, 100])], [dict(i=0, label="All items tab",
             _px=[60, 100])], [tab]]
    s.cur.update(mode=2, cursor=[0, 0], rows=[item, tab])

    def step(tf, kind):
        s.cur = {**s.cur, "rows": views.pop(0)}
        return s.cur

    s.step = step
    out = skills.menu_select(s, 0)
    assert (out["outcome"], out["steps"], s.cur["rows"], views) == ("clicked", 3, [tab], [])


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

    def round_it(goal=goal, avoid=(), pos=(0, 0, 0), grid=grid):
        obs = {**s.cur, "pos": list(pos)}
        way = near.path(s, grid, obs, goal, avoid, skills.shut_gates(s))
        return way.points if way.round else []

    assert not round_it()
    skills.remember_gate(s, s.cur)
    path = round_it()
    assert path == [list(points[i]) for i in (0, 3, 4, 5, 6, 2)]
    assert not round_it(avoid=[list(points[4])])
    assert not round_it([300, 0, 70])
    assert not round_it([0, 0, 0], pos=goal)
    assert links[4] == [3] and links[5] == [6]
    # A gap through the gate itself, across floors, or round a corner is not inferred.
    for changed in [(420, 400, 230), (420, 490, 0), (500, 400, 0)]:
        other = NavGrid(points[:5] + [changed, points[6]], links, z_tol=100)
        assert not round_it(grid=other)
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


@pytest.mark.parametrize("kind, blocker, pick, expected", [
    (24, 28, "81", "arrived"), (24, 28, "82", "arrived_no_target"),
    (24, 35, "81", "arrived_no_target"), (21, 28, "81", "arrived_no_target"),
])
def test_look_to_each_side_of_a_blocked_door_center(monkeypatch, kind, blocker, pick, expected):
    s = _scene()
    s.new_game = True
    s.nav = None
    s.cur.update(nearby=[dict(ref="81", base="83", ft=kind, pos=[0, 55, 123])],
                 target=dict(ref="42", form_type=blocker))
    compile_action = P.compile_action
    looks = []

    def capture(action, seq):
        assert action["type"] == "look"
        looks.append(action)
        return compile_action(action, seq)

    def step(tf, phase):
        target = s.cur["target"]
        if looks[-1]["yaw_deg"] >= 40 and abs(looks[-1]["pitch_deg"]) < 5:
            target = dict(ref=pick, form_type=kind)
        return {**s.cur, "target": target, "frames_run": tf.frames}

    monkeypatch.setattr(P, "compile_action", capture)
    s.step = step
    assert skills.go_to(s, "00000081")["outcome"] == expected
    wide = [action for action in looks if abs(action["yaw_deg"]) >= 40]
    assert len(wide) == (2 if kind == 24 and blocker == 28 else 0)
    if wide:
        assert wide[0]["yaw_deg"] == -wide[1]["yaw_deg"]


def test_elevated_activator_routes_to_nearby_floor_and_keeps_live_target():
    s = _scene()
    s.new_game = True
    grid = NavGrid([(0, 0, 0), (0, 400, 0), (500, 400, 0)], [[1], [0, 2], [1]], z_tol=100)
    s.nav = NavGrid(interiors={0xAA: grid})
    target = [500, 500, 116]
    assert grid.route(s.cur["pos"], target)[-2:] == [[500, 400, 0], target]  # 116 above the floor (AI-563)
    floor = skills.interaction_approach(s, "00000081", "ACTI", target)
    assert floor == [500, 400, 0]
    assert [0, 400, 0] in grid.route(s.cur["pos"], floor, off_factor=near.OFF_GRID_LAND)
    assert skills.interaction_approach(s, "00000081", "NPC_", target) is None
    assert skills.interaction_approach(s, "00000081", "ACTI", [500, 500, 300]) is None


@pytest.mark.parametrize("height,picked,expected", [
    (186, True, "arrived"), (186, False, "arrived_no_target"), (250, True, "wrong_floor"),
])
def test_upper_shelf_uses_eye_distance_only_when_no_route_remains(height, picked, expected):
    s = _scene()
    s.new_game = True
    s.cur["nearby"] = [dict(ref="81", base="83", ft=21, pos=[0, 85, height])]
    s.nav = NavGrid(interiors={0xAA: NavGrid([(0, -110, 0), (165, 0, 0)], [[1], [0]], z_tol=100)})
    sent = []

    def step(tf, kind):
        sent.append(kind)
        target = dict(ref="81", form_type=21) if picked else dict(ref="42", form_type=28)
        return {**s.cur, "target": target, "frames_run": tf.frames}

    s.step = step
    assert skills.go_to(s, "00000081")["outcome"] == expected
    if expected == "wrong_floor":
        assert not sent
    else:
        assert sent[0] == "aim" and set(sent) <= {"aim", "sweep", "confirm"}


@pytest.mark.parametrize("height, picked, expected", [
    (232, True, "arrived"),  # the door out, from the lava below it (AI-806)
    (232, False, "wrong_floor"),  # a balcony hides it: as before
    (420, True, "wrong_floor"),  # far above her: she does not even look
])
def test_a_door_whose_floor_is_out_of_reach_is_used_when_the_door_is_not(height, picked, expected):
    s = _scene()
    s.new_game = True
    s.cur["nearby"] = [dict(ref="81", base="83", ft=24, pos=[0, 72, height])]
    s.names_index = SimpleNamespace(door_approach={"00000081": [0, 50, height - 80, 0]})
    sent = []

    def step(tf, kind):
        sent.append(kind)
        return {**s.cur, "target": dict(ref="81", form_type=24) if picked else None, "frames_run": tf.frames}

    s.step = step
    assert skills.go_to(s, "00000081")["outcome"] == expected
    assert bool(sent) is (height == 232)


def test_shelf_item_above_a_second_walkable_floor_uses_stairs_not_the_ceiling():
    s = _scene()
    s.new_game = True
    s.cur["nearby"] = [dict(ref="81", base="83", ft=21, pos=[0, 75, 349])]
    grid = NavGrid(
        [(0, 0, 0), (0, 360, 20), (0, 460, 130), (0, 370, 220), (0, 85, 220)],
        [[1], [0, 2], [1, 3], [2, 4], [3]], z_tol=100,
    )
    s.nav = NavGrid(interiors={0xAA: grid})
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur = {**s.cur, "target": dict(ref="81", form_type=21), "frames_run": tf.frames}
        return s.cur

    s.step = step
    assert skills.go_to(s, "00000081")["outcome"] == "arrived"
    assert sent[0] == "walk"
    assert skills.interaction_approach(s, "00000081", "BOOK", [0, 75, 349]) == [0, 85, 220]
    assert skills.interaction_approach(s, "00000081", "INGR", [0, 75, 349]) == [0, 85, 220]
    assert skills.interaction_approach(s, "00000081", "BOOK", [0, 75, 35]) is None


def _high_gate_scene(extra_floor=False):
    s = _scene()
    s.new_game = True
    s.names_index = SimpleNamespace(load_doors=set(), door_approach={})
    points = [(0, 0, 0), (0, 250, 128), (0, 500, 248), (248, 500, 248), (0, 748, 248)]
    links = [[1], [0, 2], [1, 3, 4], [2], [2]]
    if extra_floor:
        points += [(20, 500, 332), (260, 500, 332), (20, 740, 332)]
        links += [[6, 7], [5], [5]]
    grid = NavGrid(points, links, z_tol=100)
    s.nav = NavGrid(interiors={0xAA: grid})
    return s, grid


def test_tall_local_gate_uses_supported_floor_to_preview_climb():
    s, grid = _high_gate_scene()
    target = [0, 530, 496]
    start = s.cur["pos"]

    floor = skills.interaction_approach(s, "00000081", "DOOR", target)
    assert floor == [0, 500, 248]
    assert grid.route(start, target, off_factor=near.OFF_GRID_LAND)[-2:] == [floor, target]
    assert [0, 250, 128] in grid.route(start, floor, off_factor=near.OFF_GRID_LAND)


def test_tall_local_gate_requires_unambiguous_corridor_evidence():
    s, grid = _high_gate_scene(extra_floor=True)
    ref = "00000081"
    assert skills.interaction_approach(s, ref, "DOOR", [0, 530, 496]) is None
    s, grid = _high_gate_scene()
    assert skills.interaction_approach(s, ref, "DOOR", [0, 530, 600]) is None
    assert skills.interaction_approach(s, ref, "DOOR", [0, 605, 496]) is None
    assert skills.interaction_approach(s, ref, "CONT", [0, 530, 496]) is None
    grid.adj[2] = [1, 3]  # stair and one level link do not prove a corridor
    assert skills.interaction_approach(s, ref, "DOOR", [0, 530, 496]) is None


@pytest.mark.parametrize("ambiguous", [False, True])
def test_tall_gate_reports_the_approach_floor_separately_from_its_pivot(ambiguous):
    s, _ = _high_gate_scene(extra_floor=ambiguous)
    s.area_history = []
    s.cur.update(pos=[0, 400, 247], nearby=[dict(ref="81", ft=24, pos=[0, 530, 496])])
    view = {"nearby": [dict(type="DOOR", ref="00000081", dz=249)]}
    vision.orient(s, view)
    live = view["nearby"][0]
    survey = vision.compact(vision.survey(s, "door"))[0]
    assert live["dz"] == 249 and survey["pos"][2] == 496
    if ambiguous:
        assert "approach_dz" not in live and "approach_dz" not in survey
    else:
        assert live["approach_dz"] == survey["approach_dz"] == 1


@pytest.mark.parametrize("case", ["overhead", "stairs", "floor", "picked"])
def test_walking_below_another_storey_cannot_claim_door_arrival(case):
    s = _scene()
    s.new_game = True
    s.cur["nearby"] = [dict(ref="81", ft=24, pos=[0, 72, 890])]
    landing = [0, 50, 0 if case == "floor" else 740, 0]
    s.names_index = SimpleNamespace(door_approach={"00000081": landing})
    if case == "stairs":
        s.nav = SimpleNamespace(route=lambda *a, **kw: [[0, 400, 0], landing[:3]])
    target = dict(ref="81", form_type=24)
    if case == "picked":
        s.cur["target"] = target
    sent = []

    def step(tf, kind):
        sent.append(kind)
        s.cur = {**s.cur, "target": target, "frames_run": tf.frames}
        return s.cur

    s.step = step
    result = skills.go_to(s, "00000081")
    if case == "overhead":
        assert not sent and result["outcome"] == "wrong_floor" and result["approach_dz"] == 740
    else:
        assert result["outcome"] == "arrived"
        assert sent[0] == {"floor": "aim", "stairs": "walk", "picked": "confirm"}[case]


def test_paired_approach_wins_and_unknown_doors_do_not_use_the_tall_fallback():
    s, _ = _high_gate_scene()
    ref = "00000081"
    target = [0, 530, 496]
    s.names_index.load_doors.add(ref)
    assert skills.interaction_approach(s, ref, "DOOR", target) is None
    s.names_index.door_approach[ref] = [25, 450, 250, 0]
    assert skills.interaction_approach(s, ref, "DOOR", target) == [25, 450, 250]
    s.names_index = None
    assert skills.interaction_approach(s, ref, "DOOR", target) is None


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


def test_a_person_in_the_way_is_no_wall():
    # nat_01_zzzg: a worshipper stood in the aisle, and the altar was refused after they had walked on.
    s = _scene()
    s.new_game = True
    person = dict(ref="99", ft=35, pos=[30, 60, 0], dead=0, hostile=0)
    s.cur["nearby"] = [dict(ref="88", ft=24, pos=[0, 500, 0]), person]
    def step(tf, kind):
        s.seq += 1
        return {**s.cur, "frames_run": tf.frames}
    s.step = step
    first = skills.go_to(s, "00000088")
    assert first["outcome"] == "stuck" and "Someone stands in the way" in first["hint"]
    again = skills.go_to(s, "00000088")
    assert again["outcome"] == "same_blocked_route" and "Give them a moment" in again["hint"]
    person["pos"] = [300, 60, 0]
    assert skills.go_to(s, "00000088")["steps"] > 0


def test_a_person_behind_her_does_not_stand_in_the_way():
    """batch1_good_157 walked at the closed gate of Castle Anvil six times, and was told each time to give a
    guard behind them a moment (AI-965)."""
    s = _scene()
    s.new_game, s.stuck_targets = True, {}
    s.cur["nearby"] = [dict(ref="88", ft=24, pos=[0, 500, 0]),
                       dict(ref="99", ft=35, pos=[30, -60, 0], dead=0, hostile=0)]
    def step(tf, kind):
        s.seq += 1
        return {**s.cur, "frames_run": tf.frames}
    s.step = step
    first = skills.go_to(s, "00000088")
    assert first["outcome"] == "stuck" and "Someone stands" not in first.get("hint", "")
    assert s.stuck_targets["00000088"] == 1  # it counts as a failed way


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
    reply["action"]["pitch_deg"] = 120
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


def test_a_road_sign_named_after_a_town_is_labelled_and_ranked_last():
    # Haiku v17ak t46-t52 kept travelling to the "Chorrol" sign outside the town.
    from types import SimpleNamespace

    from vibqa.play import vision

    obs = {"pos": [0.0, 0.0, 0.0], "nearby": [
        {"ref": "0006557C", "base": "00012345", "pos": [100.0, 0.0, 0.0],
         "ft": next(k for k, v in P.FORM_TYPES.items() if v == "ACTI")},
    ]}
    s = SimpleNamespace(
        cur=obs, name_of=lambda ref, base: "Chorrol",
        world=SimpleNamespace(known_place=lambda name: name == "Chorrol"),
    )
    hits = vision._live(s, "chorrol")
    assert hits and hits[0]["signpost"] is True and hits[0]["name"] == "Road sign: Chorrol"


def test_road_signs_are_labelled_in_nearby_and_cannot_be_walked_to(monkeypatch):
    # Haiku v17aq saw the arms "Cheydinhal", "Bruma" and "Chorrol" in nearby and kept going back.
    from types import SimpleNamespace

    from vibqa.play import session as play_session
    from vibqa.play import skills

    PS = play_session.PlaySession
    s = SimpleNamespace(world=SimpleNamespace(known_place=lambda name: name in ("Bruma", "Chorrol")),
                        cur={"target": {"ref": "0006557F"}})
    visible = {
        "target": {"ref": "0006557F", "type": "ACTI", "name": "Bruma"},
        "nearby": [{"ref": "0006557D", "type": "ACTI", "name": "Chorrol"},
                   {"ref": "00012345", "type": "ACTI", "name": "Lever"},
                   # v17ar: World.known_place misses Skingrad, and this sign is spelt "SkinGrad".
                   {"ref": "0006556A", "type": "ACTI", "name": "SkinGrad"}],
    }
    PS._label_road_signs(s, visible)
    assert visible["target"]["name"] == "Road sign: Bruma" and visible["nearby"][0]["signpost"]
    assert visible["nearby"][1]["name"] == "Lever"
    assert visible["nearby"][2]["name"] == "Road sign: SkinGrad"
    assert PS._road_sign_target(s, {"type": "go_to", "ref": "0006557D"})["outcome"] == "refused"
    assert PS._road_sign_target(s, {"type": "go_to", "ref": "00012345"}) is None
    monkeypatch.setattr(skills, "_target_ref", lambda obs: (obs.get("target") or {}).get("ref"))
    assert PS._road_sign_target(s, {"type": "activate"})["outcome"] == "refused"


def test_one_trap_warns_once_until_the_player_has_been_well_away(monkeypatch):
    # AI-304: unstuck moves rocked DeepSeek v15dc across a flame trap's warning edge 9 times.
    from vibqa.play import hazards

    trap = {"ref": "0000345B", "name": "ActivatorFlameNode2", "type": "ACTI", "pos": [0, 0, 0],
            "proximity_check": 300}

    def nearby(session, obs, limit):
        return [dict(trap, distance=round(((obs["pos"][0]) ** 2 + obs["pos"][1] ** 2) ** 0.5))]

    monkeypatch.setattr(hazards, "nearby", nearby)
    monkeypatch.setattr(hazards, "newly_picked", lambda *a: None)
    monkeypatch.setattr(hazards, "compact", lambda hit, obs: {"ref": hit["ref"]})
    s = SimpleNamespace()
    out, inside = {"mode": 1, "pos": [500, 0, 0]}, {"mode": 1, "pos": [400, 0, 0]}
    assert hazards.approaching(s, out, inside) == {"ref": "0000345B"}
    assert hazards.approaching(s, out, inside) is None
    far = {"mode": 1, "pos": [2500, 0, 0]}
    assert hazards.approaching(s, inside, far) is None
    assert hazards.approaching(s, out, inside) == {"ref": "0000345B"}


def test_a_low_activator_is_approached_within_reach_of_its_center():
    # AI-308: Haiku stopped ~100 units from Anvil's floor-level Altar of the Nine; its bowl was out of reach.
    me = {"pos": [1058.0, 0.0, -555.0]}
    altar = {"type": "ACTI", "pos": [960.0, 0.0, -583.0]}
    reach = skills.low_fixture_reach(me, altar)
    assert skills.LOW_FIXTURE_MIN <= reach < 80 < skills.ARRIVE_DIST
    eye_drop = me["pos"][2] + skills.EYE_HEIGHT - (altar["pos"][2] + 15)
    assert (reach**2 + eye_drop**2) ** 0.5 < skills.PICK_DIST
    assert skills.low_fixture_reach(me, dict(altar, type="DOOR")) == skills.ARRIVE_DIST
    assert skills.low_fixture_reach(me, dict(altar, pos=[960.0, 0.0, -450.0])) == skills.ARRIVE_DIST


def test_a_placed_object_whose_base_a_plugin_swapped_keeps_its_master_file_name():
    # AI-338: Knights of the Nine swaps the base of Chorrol's Altar of the Nine (00010491 -> 01000E6A).
    from types import SimpleNamespace

    from vibqa.play.session import PlaySession

    world = SimpleNamespace(placed_name=lambda ref: "Altar of the Nine" if ref == "0x00010491" else None)
    s = SimpleNamespace(names={}, names_index=SimpleNamespace(name_of=lambda ref, base: None))
    s.__dict__["world"] = world
    assert PlaySession.name_of(s, "0x00010491", "0x01000E6A") == "Altar of the Nine"
    assert PlaySession.name_of(s, "0x00010491", "0x00064DAD") is None  # a master-file base: no guessing
    assert PlaySession.name_of(s, "0xFF001234", "0xFF001235") is None



def test_a_body_is_where_it_is_drawn():
    # shara_kv_p2: the Sigil Keeper's body slid down a ramp, 11 degrees left of its reference position.
    obs = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "mode": 1, "nearby": [
        dict(ref="81", ft=35, pos=[0.0, 100.0, 0.0], dead=1, mid=[-30.0, 90.0, 12.0], rad=70.0),
        dict(ref="82", ft=35, pos=[0.0, 200.0, 0.0], dead=0, mid=[5.0, 200.0, 65.0], rad=75.0),
        dict(ref="83", ft=18, pos=[0.0, 300.0, 0.0], mid=[0.0, 300.0, 400.0], rad=600.0)]}
    body, person, altar = (skills._find(obs, r) for r in ("00000081", "00000082", "00000083"))
    assert body["pos"] == [-30.0, 90.0, 12.0] and body["dist"] == pytest.approx(94.9, abs=0.1)
    assert person["pos"] == [0.0, 200.0, 0.0] and skills.drawn_at(person)[2] == 65.0
    assert skills.drawn_at(altar) is None  # too large: its middle hangs in the air
    down = skills.aim_pitch_deg(obs, body, body["dist"])
    assert down == pytest.approx(math.degrees(math.atan2(skills.eye_z(obs) - 12.0, 94.9)), abs=0.2)


def test_a_ladder_is_where_it_is_drawn_and_not_at_its_reference_point():
    # AI-387: shara_after_024 stood 86 from the reference point of the ladder to Kvatch's gatehouse and looked
    # north. It hangs on the south wall, 256 from that point.
    obs = {"pos": [-3628.0, -68.0, -14.0], "yaw": 0.0, "pitch": 0.0, "nearby": [
        dict(ref="0x00026593", base="0x000BB9D9", ft=24, pos=[-3680.0, 0.0, 64.0],
             mid=[-3680.1, -256.4, 299.0], rad=176.3),
        dict(ref="0x00000D01", base="0x1", ft=24, pos=[0.0, 0.0, 0.0], mid=[60.0, 0.0, 64.0], rad=90.0)]}
    ladder, door = P.nearby_raw(obs)
    assert ladder["apart"] and ladder["pos"] == [-3680.1, -256.4, 64.0] and round(ladder["dist"]) == 195
    assert -10.0 < skills.aim_pitch_deg(obs, ladder, ladder["dist"]) < 0.0  # its foot, not its middle
    assert not door["apart"] and door["pos"] == [0.0, 0.0, 0.0]


def test_a_short_wait_ends_when_nobody_speaks_and_hears_out_who_does():
    # rt_shara_08: every wait of five seconds in an empty inn took twelve (AI-558).
    s = _scene()
    s.cur["nearby"] = []
    s.step = lambda tf, kind: {**s.cur, "frames_run": tf.frames}
    assert skills.listen(s, 5.0) == {"outcome": "quiet", "steps": 2, "frames": 300}
    said = iter([["Go upstairs."], [], [], [], []])
    s.step = lambda tf, kind: {**s.cur, "frames_run": tf.frames, "hud_since": next(said)}
    assert skills.listen(s, 5.0) == {"outcome": "quiet", "steps": 4, "frames": 150 + 3 * 240}


def test_a_door_found_locked_is_marked_from_afar_until_she_has_the_key(monkeypatch):
    from vibqa.play.session import PlaySession

    s = SimpleNamespace(keyed_doors={"00047A11", "000000B2"}, cur={})
    monkeypatch.setattr(skills, "lock_hint", lambda session, obs, ref: {"carried": ref == "000000B2"})
    seen = {"nearby": [{"ref": r, "type": "DOOR"} for r in ("00047A11", "000000B2", "000000C3")]}
    PlaySession._mark_locked_doors(s, seen)
    assert [r.get("locked") for r in seen["nearby"]] == [True, None, None]


def test_a_lock_is_forgotten_only_on_evidence():
    """batch1_neutral_093 closed the lockpick menu, the word for the lock was not there yet, and the Very Hard
    gate counted as open: twice more it was the way out of the fight in which it died (AI-873)."""
    gate, door = "00022906", {"ref": "00022906", "type": "DOOR", "name": "Gate", "leads_to": "Morimath"}
    s = SimpleNamespace(keyed_doors={gate}, cur={"nearby": []})

    def open_by_now(frame, hud=(), target=door):
        return skills.no_lock_on(s, {"world_frame": frame, "hud": list(hud)}, target)

    assert not open_by_now(1000) and not open_by_now(1000 + skills.PROMPT_FRAMES - 1)
    assert not open_by_now(1050, ["Quicksaving..."])
    assert open_by_now(1000 + skills.PROMPT_FRAMES)  # it had the time to show, and did not
    assert not open_by_now(2000)
    assert open_by_now(2010, target={**door, "ref": "000000C3"})  # another door, never found locked
    assert not open_by_now(2000 + skills.PROMPT_FRAMES)  # looked away in between: from the start
    assert open_by_now(2130, ["Morimath"])
    s.cur["nearby"] = [{"ref": "0x00022906", "ft": 24, "open_state": 1}]
    assert open_by_now(3000)


def _way(name, walk, pos, back=False, type="DOOR", can=True):
    return {"name": name, "type": type, "estimated_walk": walk, "pos": pos, "can_approach": can,
            **({"back_to_previous": True} if back else {})}


# The survey for Bruma of batch1_knight_043, with three enemies on her by the door to Pale Pass (AI-819).
CITY_GATE = _way("City Gate to Bruma", 35731, [23618, 151255, 26897], back=True)
NORTH_GATE = _way("Bruma North Gate", 35827, [23729, 151057, 26646], type="PLACE")


@pytest.mark.parametrize("rows,foe,other", [
    ([CITY_GATE, NORTH_GATE], True, True), ([CITY_GATE, NORTH_GATE], False, False),
    ([NORTH_GATE, CITY_GATE], True, False),
    ([CITY_GATE, {**NORTH_GATE, "estimated_walk": 50000}], True, False),
    ([CITY_GATE, {**NORTH_GATE, "pos": [30000, 151057, 0]}], True, False),
    ([CITY_GATE, {**NORTH_GATE, "can_approach": False}], True, False), ([], True, False),
])
def test_with_enemies_on_her_the_way_does_not_lead_back_to_them(monkeypatch, rows, foe, other):
    monkeypatch.setattr(vision.skills, "_hostiles", lambda obs, near: [{"ref": "x"}] if foe else [])
    assert vision._not_back({}, rows) is (rows[1] if other else None)
