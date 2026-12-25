from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from vibqa.config import AppConfig
from vibqa.play import advancement, care, danger, skills, v3, vision
from vibqa.play import protocol as P
from vibqa.play.drivers import MockDriver
from vibqa.play.session import PlayOptions, PlaySession


def test_wait_menu_is_an_ordinary_clean_game_key_distinct_from_elapsed_time():
    action = {"type": "press", "key": "wait_menu"}
    request = {"action": action, "why": "Check the time before looking for a shopkeeper."}
    assert v3.validate_reply_v3(request, clean=True)["action"] == action
    assert P.compile_action(action, 7).lines == ["0 key_down 0x14", "3 key_up 0x14"]
    assert P.compile_action({"type": "wait", "ms": 200}, 8).lines == []
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(request)


class Session:
    seq = 0

    def __init__(self, after: dict | None = None):
        self.cur = {
            "mode": 1, "cell_id": "00001000", "pos": [0, 0, 0], "rot": [0, 0], "hp": 50,
        }
        self.after = after or {}
        self.turns = []

    def step(self, turn, kind):
        self.turns.append((turn, kind))
        self.seq += 1
        self.cur = {**self.cur, "frames_run": turn.frames, **self.after}
        return self.cur


BED = {
    "ref": "00002000", "type": "FURN", "name": "Bedroll", "pos": [60, 85, 0],
    "cell": "00001000", "static": True, "can_approach": True,
    "i": 0, "leg_dist": 104, "leg_bearing": 35,
}


def test_static_bed_travel_looks_down_and_verifies_exact_live_pick(monkeypatch):
    s = Session({"target": {"ref": "0x00002000", "form_type": 32}})

    def walk(session, point, *, door):
        assert session is s and point == BED["pos"] and door is None
        return {"outcome": "arrived", "steps": 2, "frames": 20, "dist": 104}

    monkeypatch.setattr(skills, "travel", walk)
    out = vision.approach(s, BED)
    [(turn, kind)] = s.turns
    assert out == {"outcome": "arrived", "steps": 3, "frames": 20 + turn.frames, "dist": 104}
    assert kind == "aim_bed"
    assert all(line.split()[1] == "mouse_move" for line in turn.lines)
    assert sum(int(line.split()[3]) for line in turn.lines) > 0
    [choice] = vision.compact([{**BED, "path": [[0, 0, 0], BED["pos"]]}])
    assert choice["name"] == "Bedroll"
    assert not {"pos", "path", "ref"} & choice.keys()


@pytest.mark.parametrize(
    ("after", "outcome", "attempts"),
    [
        ({"target": {"ref": "00002001", "form_type": 32}}, "arrived_no_target", len(skills.AIM_OFFSETS)),
        ({"target": {"ref": "00002000", "form_type": 36}}, "arrived_no_target", len(skills.AIM_OFFSETS)),
        ({"mode": 2}, "menu_opened", 1),
        ({"hp": 45}, "hp_drop", 1),
        ({"cell_id": "00001001"}, "cell_changed", 1),
        (
            {"nearby": [{"ref": "00003000", "ft": 36, "pos": [10, 0, 0], "hostile": 1, "dead": 0}]},
            "hostile_near", 1,
        ),
    ],
)
def test_bed_aim_rejects_wrong_pick_and_stops_on_danger(monkeypatch, after, outcome, attempts):
    s = Session(after)
    monkeypatch.setattr(skills, "travel", lambda *_, **__: {"outcome": "arrived", "steps": 0, "frames": 0})
    assert vision.approach(s, BED)["outcome"] == outcome
    assert len(s.turns) == attempts


def test_bed_at_wrong_floor_or_out_of_pick_range_is_not_aimed_at(monkeypatch):
    s = Session()
    monkeypatch.setattr(
        skills, "travel", lambda *_, **__: {"outcome": "wrong_floor", "steps": 1, "frames": 10}
    )
    assert vision.approach(s, BED)["outcome"] == "wrong_floor"
    monkeypatch.setattr(skills, "travel", lambda *_, **__: {"outcome": "arrived", "steps": 1, "frames": 10})
    assert vision.approach(s, {**BED, "pos": [180, 0, 0]})["outcome"] == "arrived_no_target"
    assert s.turns == []


TENT = {"target": {"ref": "0000C1AB", "form_type": 28}}


def test_bed_inside_a_tent_is_aimed_at_from_its_other_sides(monkeypatch):
    """AI-341: from the closed side the crosshair hits the tent; the open side picks the bedroll."""
    s = Session(TENT)
    s.cur.update(TENT)
    walks = []

    def walk(session, point, *, door=None):
        walks.append(point)
        if len(walks) == 3:  # the third side tried is the tent's open side
            session.after = {"target": {"ref": "00002000", "form_type": 32}}
        return {"outcome": "arrived", "steps": 1, "frames": 5}

    monkeypatch.setattr(skills, "travel", walk)
    out = vision.approach(s, BED)
    assert out["outcome"] == "arrived"
    assert len(walks) == 3 and walks[0] == BED["pos"]
    assert all(abs(math.dist(w[:2], BED["pos"][:2]) - vision.BED_SIDE_RADIUS) < 1e-6 for w in walks[1:])


def test_a_body_lying_on_the_bed_counts_as_a_blocker(monkeypatch):
    """AI-341: DeepSeek stood on a Grayrock Cave bedroll whose pick always hit a dead rat on it."""
    corpse = {"target": {"ref": "00088356", "form_type": 36},
              "nearby": [{"ref": "0x00088356", "ft": 36, "pos": [55, 80, 0], "dead": 1, "hostile": 0}]}
    s = Session(corpse)
    s.cur.update(corpse)
    monkeypatch.setattr(skills, "travel", lambda *_, **__: {"outcome": "arrived", "steps": 1, "frames": 5})
    out = vision.approach(s, BED)
    assert out["sides_tried"] >= 3 and "CREA 00088356" in out["hint"]
    live = {"target": {"ref": "00088356", "form_type": 36}}
    s = Session(live)
    s.cur.update(live)
    assert "sides_tried" not in vision.approach(s, BED)


def test_bed_blocked_from_every_side_says_so(monkeypatch):
    s = Session(TENT)
    s.cur.update(TENT)
    monkeypatch.setattr(skills, "travel", lambda *_, **__: {"outcome": "arrived", "steps": 1, "frames": 5})
    out = vision.approach(s, BED)
    assert out["outcome"] == "arrived_no_target"
    assert out["sides_tried"] >= 3
    assert "STAT 0000C1AB" in out["hint"] and "another bed" in out["hint"]


def _tile(i, name, *, parent=0, text=None, target=False, alpha=200):
    return {
        "i": i, "n": name, "p": parent, "s": text, "tg": target, "a": alpha,
        "id": i + 1, "v": 1, "x": 100 + i * 20, "y": 100 + i * 20, "w": 60, "h": 30,
    }


@pytest.mark.parametrize("query", ["living", "Living Captain", "path to living Shopkeeper"])
def test_absent_actor_search_distinguishes_missing_sample_from_dead_actor(query):
    hint = vision.empty_survey_hint(query)
    assert "wait_hour" in hint and "does not establish death" in hint
    assert "surface" not in hint
    assert "surface" in vision.empty_survey_hint("window")


def _sleep_menu(*, hours=1, label="Rest"):
    return {
        "mode": 2, "top_menu": 1012, "cursor": [150, 175],
        "menu_tiles": [
            _tile(0, "sleep_background", parent=-1, target=True),
            _tile(1, "game_info_2", text="Last Seed 27, 3E433"),
            _tile(2, "game_info_1", text="Morndas 5:13 pm"),
            _tile(3, "sleep_button_sleep_wait", target=True),
            _tile(4, "cont_button_exit_text", parent=3, text=label),
            _tile(5, "sleep_button_cancel", target=True),
            _tile(6, "cont_button_exit_text", parent=5, text="Cancel"),
            _tile(7, "rest_time_text3", text="s", alpha=0 if hours == 1 else 200),
            _tile(8, "rest_time_text2", text="hour"),
            _tile(9, "rest_time_text", text=str(hours)),
            _tile(10, "sleep_scroll_marker", target=True),
            _tile(11, "sleep_display_text", target=True, text="How long would you like to rest?"),
        ],
    }


@pytest.mark.parametrize("label", ["Wait", "Rest"])
def test_cancelling_wait_keeps_the_displayed_time_in_the_action_result(label):
    def select(option=1, *, hidden=False, after=None):
        s = SimpleNamespace(cur=_sleep_menu(label=label), opt=SimpleNamespace(width=640, height=480),
                            new_game=True, seq=1)
        if hidden:
            s.cur["menu_tiles"][2]["v"] = 0
        s.step = lambda *_: after or {"mode": 1}
        return skills.menu_select(s, option)

    assert select()["clock_before_cancel"] == "Morndas 5:13 pm"
    assert "clock_before_cancel" not in select(0)
    assert "clock_before_cancel" not in select(hidden=True)
    assert "clock_before_cancel" not in select(after={"mode": 2, "top_menu": 1001})


def _refill_session(*states):
    s = Session()
    s.opt = SimpleNamespace(width=640, height=480)
    s.new_game, s.peak_hp, s.pursuit = True, 100, danger.Pursuit()
    s.cur.update(
        hp=100, mp=20, possessions={"max_mp": 80}, nearby_ok=True, nearby=[],
        valid=dict(player=True, cell=True, im=True), world_frame=50, cflags=1,
    )
    updates = iter(states)
    step = s.step

    def advance(turn, kind):
        s.after = next(updates)
        return step(turn, kind)

    s.step = advance
    return s


def test_wait_hour_is_fixed_and_validates_actual_mp_after_countdown_and_fade():
    request = dict(action={"type": "wait_hour", "hours": 8}, why="Recover.")
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(request, clean=True)
    prompt = _sleep_menu(label="Wait")
    countdown = _sleep_menu(label="Wait")
    countdown["menu_tiles"][3]["tg"] = False
    s = _refill_session(prompt, countdown, dict(mode=1, top_menu=0, mp=80, fade_lock=1), dict(fade_lock=0))
    result = care.wait_hour(s)
    assert [kind for _, kind in s.turns] == ["heal_wait_menu", "click", "heal_countdown", "heal_menu_fade"]
    assert result == dict(
        outcome="restored", steps=4, frames=sum(turn.frames for turn, _ in s.turns),
        mp_before=20, mp_after=80, target_mp=80, hp_before=100, hp_after=100,
    )
    assert s.turns[0][0].lines == ["0 key_down 0x14", "3 key_up 0x14"]


@pytest.mark.parametrize(
    "state,outcome",
    [
        ({"mp": 80}, "mp_full"), ({"possessions": {}}, "unavailable"),
        ({"mp": None}, "unavailable"), ({"nearby_ok": False}, "interrupted"),
        ({"body": {"swimming": 1}}, "unsafe"),
        ({"nearby": [{"ref": "00000098", "pos": [50, 0, 0], "hostile": 1, "dead": 0}]}, "unsafe"),
    ],
)
def test_wait_hour_checks_need_and_safety_before_opening_menu(state, outcome):
    s = _refill_session()
    s.cur.update(state)
    out = care.wait_hour(s)
    assert out["outcome"] == outcome and (out.get("hint") == care.AFLOAT) is ("body" in state)
    assert not s.turns


def test_wait_hour_waits_for_health_when_magicka_is_full():
    s = _refill_session(_sleep_menu(label="Wait"))
    s.cur.update(mp=80, hp=40, possessions={"max_mp": 80, "max_hp": 176})
    with pytest.raises(StopIteration):  # the fixture runs out of frames once the menu is open
        care.wait_hour(s)
    assert [kind for _, kind in s.turns][:1] == ["heal_wait_menu"]


@pytest.mark.parametrize("changed", [False, True])
def test_wait_hour_resets_remembered_duration_and_requires_one_hour_wait(changed):
    remembered = _sleep_menu(label="Wait", hours=16)
    reset = _sleep_menu(label="Rest" if changed else "Wait")
    for menu in (remembered, reset):
        menu["menu_tiles"].append(_tile(12, "horizontal_scroll_marker", target=True))
    s = _refill_session(remembered, reset, dict(mode=1, top_menu=0, mp=80))
    result = care.wait_hour(s)
    assert result["outcome"] == ("wait_unconfirmed" if changed else "restored")
    assert result["steps"] == len(s.turns) == (2 if changed else 3)
    assert [k for _, k in s.turns][:2] == ["heal_wait_menu", "set_hours"]
    assert all("mouse_button" not in line for line in s.turns[1][0].lines)


def test_wait_hour_rejects_pending_pursuit_even_in_empty_room():
    s = _refill_session()
    s.pursuit.refs.add("00000098")
    result = care.wait_hour(s)
    assert result["outcome"] == "unsafe"
    assert "pursuit" in result["hint"] and result["frames"] == 0
    assert not s.turns


@pytest.mark.parametrize(
    "prompt,outcome",
    [
        ({}, "wait_blocked"), ({"mode": 2, "top_menu": 1001}, "wait_blocked"),
        (_sleep_menu(), "wait_unconfirmed"), (_sleep_menu(label="Wait", hours=2), "wait_unconfirmed"),
    ],
)
def test_wait_hour_never_confirms_a_bed_another_duration_or_a_refusal(prompt, outcome):
    s = _refill_session(prompt)
    assert care.wait_hour(s)["outcome"] == outcome
    assert [kind for _, kind in s.turns] == ["heal_wait_menu"]


def test_a_blow_ends_the_wait_and_closes_its_menu_but_a_smoldering_burn_does_not():
    # onward_try_027 and 029: 0.03 health less, and the Wait menu stayed open for her to deal with.
    s = _refill_session(dict(_sleep_menu(label="Wait"), hp=88), dict(mode=1, top_menu=0))
    assert care.wait_hour(s)["outcome"] == "interrupted"
    assert [kind for _, kind in s.turns] == ["heal_wait_menu", "click"] and s.cur["mode"] == 1
    s = _refill_session(dict(_sleep_menu(label="Wait"), hp=99.97), dict(mode=1, top_menu=0, mp=80, hp=100))
    assert care.wait_hour(s)["outcome"] == "restored"
    assert [kind for _, kind in s.turns] == ["heal_wait_menu", "click"]


@pytest.mark.parametrize(
    "post,outcome",
    [
        (_sleep_menu(label="Wait"), "wait_unconfirmed"),
        (dict(mode=1, top_menu=0, mp=20), "no_gain"),
        (dict(mode=1, top_menu=0, mp=40), "partial"),
        (dict(mode=1, top_menu=0, mp=80, hp=99), "unsafe"),
        (dict(mode=1, top_menu=0, mp=80, cell_id="00001111"), "interrupted"),
    ],
)
def test_wait_hour_clicks_only_once_and_measures_result(post, outcome):
    s = _refill_session(_sleep_menu(label="Wait"), post)
    assert care.wait_hour(s)["outcome"] == outcome
    assert [kind for _, kind in s.turns] == ["heal_wait_menu", "click"]


def test_quantity_reads_the_stack_and_leaves_payment_to_the_driver():
    req = {"action": {"type": "set_quantity", "count": 1}, "why": "Buy one."}
    assert v3.validate_reply_v3(req, menu_kind="quantity", clean=True)["action"]["count"] == 1
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(req, menu_kind="sleep_wait", clean=True)
    for count in (0, -1, True, 1.5):
        req["action"]["count"] = count
        with pytest.raises(P.ActionError):
            v3.validate_reply_v3(req, menu_kind="quantity", clean=True)

    def quantity(count):
        return dict(mode=2, top_menu=1016, cursor=[200, 200], menu_tiles=[
            _tile(0, "quantity_background", parent=-1, target=True),
            _tile(1, "quantity_button_okay", target=True),
            _tile(2, "button_short_text", parent=1, text="Ok"),
            _tile(3, "quantity_count_text", text=str(count)),
            _tile(4, "horizontal_scroll_marker", target=True),
            _tile(5, "quantity_display_text", text="How Many?", target=True),
        ])

    s = Session(quantity(1))
    s.opt = SimpleNamespace(width=640, height=480)
    s.cur = quantity(3)
    menu = v3.menu_of(s.cur, clean=True)
    assert "3" in menu["text"] and [o["label"] for o in menu["options"]] == ["Ok"]
    assert skills.set_hours(s, 1)["outcome"] == "no_slider"
    assert skills.set_quantity(s, 1)["count"] == 1
    assert not any("mouse_button" in line for turn, _ in s.turns for line in turn.lines)
    s.cur, s.after = quantity(3), _sleep_menu()
    assert skills.set_quantity(s, 1)["outcome"] == "unconfirmed"


def test_duration_requires_sleep_wait_and_a_valid_integer():
    reply = {"action": {"type": "set_hours", "hours": 8}, "why": "Wait until morning."}
    assert v3.validate_reply_v3(reply, menu_kind="sleep_wait", clean=True)["action"]["hours"] == 8
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(reply, menu_kind="inventory", clean=True)
    for value in (0, 25, -1, True, 1.5):
        reply["action"]["hours"] = value
        with pytest.raises(P.ActionError):
            v3.validate_reply_v3(reply, menu_kind="sleep_wait", clean=True)


@pytest.mark.parametrize(("hours", "actual"), [(8, 8), (8, 9), (1, 1)])
def test_adjusting_hour_slider_requires_readback_and_never_confirms(hours, actual):
    s = Session(_sleep_menu(hours=actual))
    s.opt = SimpleNamespace(width=640, height=480)
    s.cur = _sleep_menu(hours=3)
    assert skills.set_hours(s, hours)["outcome"] == "no_slider"
    assert not s.turns
    s.cur["menu_tiles"].append(_tile(12, "horizontal_scroll_marker", target=True))
    s.after["menu_tiles"].append(_tile(12, "horizontal_scroll_marker", target=True))
    result = skills.set_hours(s, hours)
    assert result["outcome"] == ("set" if actual == hours else "unconfirmed")
    assert len(s.turns) == (1 if actual == hours else 2)
    if actual != hours:
        assert not any("mouse_" in line for line in s.turns[1][0].lines)
        assert sum("key_down 0xCB" in line for line in s.turns[1][0].lines) == 1
    lines = s.turns[0][0].lines
    assert not any("mouse_button" in line for line in lines)
    key = "0xCD" if hours > 3 else "0xCB"
    assert sum(line.endswith("key_down " + key) for line in lines) == abs(hours - 3)
    assert sum(line.endswith("key_up " + key) for line in lines) == abs(hours - 3)


@pytest.mark.parametrize(("hours", "label", "duration"), [(1, "Rest", "1 hour"), (4, "Wait", "4 hours")])
def test_clean_sleep_menu_keeps_action_buttons_and_readable_text(hours, label, duration):
    raw = _sleep_menu(hours=hours, label=label)
    menu = v3.menu_of(raw, clean=True)
    assert menu["kind"] == "sleep_wait"
    assert [choice["label"] for choice in menu["options"]] == [label, "Cancel"]
    assert set(menu["text"]) == {
        duration, "Last Seed 27, 3E433", "Morndas 5:13 pm", "How long would you like to rest?",
    }
    legacy_menu = v3.menu_of(raw)
    assert "How long would you like to rest?" in {o["label"] for o in legacy_menu["options"]}


@pytest.mark.parametrize("menu_id", [1012, 1027])
def test_clean_sleep_and_level_up_click_once_when_the_menu_looks_unchanged(menu_id):
    s = Session()
    s.new_game = True
    s.opt = SimpleNamespace(width=640, height=480)
    s.cur.update(
        _sleep_menu() if menu_id == 1012 else {
            "mode": 2, "top_menu": 1027, "cursor": [150, 175],
            "menu_tiles": [_tile(0, "level_attribute", parent=-1, text="Endurance", target=True)],
        }
    )
    result = skills.menu_select(s, 0)
    assert result["outcome"] == "unconfirmed"
    assert result["steps"] == 1
    [(turn, kind)] = s.turns
    assert kind == "click"
    assert [line.split()[1:] for line in turn.lines if "mouse_button" in line] == [
        ["mouse_button", "0", "down"], ["mouse_button", "0", "up"],
    ]


def _recorded_level_menu():
    # L5_terra_11 turn 1379. Preserve the emitted tags for Exit and one attribute.
    tiles = [
        (0, -1, "levelup_exit_button", 1, -1, 933, 817, 177, 44, 2, 0, 128, None),
        (1, 0, "cont_button_exit_text", -1, -1, 1017.5, 817, 71, 38, 0, 0, 128, "Exit"),
        (2, -1, "levelup_pane", 2, -1, 170, 325, 540, 536, 0, 0, 0, None),
        (10, 2, "Endurance", 3, 5, 170, 660, 450, 67, 2, 1, 0, None),
        (11, 10, "levelup_item_multiplier", -1, -1, 650, 674.5, 36, 38, 2, 0, 255, "+2"),
        (12, 10, "levelup_item_value", -1, -1, 550, 674.5, 36, 38, 0, 0, 255, "50"),
        (13, 10, "levelup_item_text", -1, -1, 300, 674.5, 178, 38, 0, 0, 255, "Endurance"),
        (35, -1, "levelup_instructions", -1, -1, 234.5, 281, 351, 24, 0, 0, 255,
         "Choose 3 Attributes to Increase"),
        (37, -1, "levelup_title", -1, -1, 400.5, 99, 479, 38, 0, 0, 255, "You have ascended to level 2"),
    ]
    fields = ("i", "p", "n", "id", "li", "x", "y", "w", "h", "vt", "tg", "a", "s")
    return {
        "mode": 3, "fade_lock": 1, "top_menu": 1027, "menu_class": 1027, "cursor": [342.0, 314.0],
        "menu_tiles": [{**dict(zip(fields, tile, strict=True)), "v": 1} for tile in tiles],
    }


@pytest.mark.parametrize("change", ["cleared", "fading", "changed"])
def test_level_up_settles_and_confirms_row_before_click(change):
    after = dict(mode=2, fade_lock=0, cursor=[320, 240])
    if change == "changed":
        tiles = _recorded_level_menu()["menu_tiles"]
        tiles[5]["s"] = "52"
        after["menu_tiles"] = tiles
    s = Session({} if change == "fading" else after)
    s.new_game = True
    s.opt = SimpleNamespace(width=640, height=480)
    s.cur.update(_recorded_level_menu())
    result = skills.menu_select(s, 0)
    assert result["steps"] == len(s.turns)
    assert s.turns[0][0].lines == []
    assert [k for _, k in s.turns if k == "click"] == (["click"] if change == "cleared" else [])


def test_level_up_uses_saved_base_and_displayed_values_for_toggles():
    stats = dict(ready_to_level_up=True, attributes=dict(Endurance=50, Luck=50))
    for value, selected in ((50, False), (52, True), (50, False), (51, None)):
        menu = v3.public_menu(v3.menu_of(_recorded_level_menu(), clean=True))
        menu["options"][0]["detail"] = f"{value} Endurance"
        menu["options"].append({"i": 1, "label": "51", "detail": "Luck"})
        advancement.annotate_level_menu(menu, stats)
        assert menu["options"][0].get("selected") is selected
        assert menu["options"][1]["selected"] is True
        assert menu["options"][1]["bonus"] == 1
        assert menu["can_confirm"] is False
    menu = dict(kind="level_up", options=[dict(label="Exit")])
    advancement.annotate_level_menu(menu, {})
    assert menu["can_confirm"] is True


def test_recorded_level_menu_during_fade_has_no_actionable_exit():
    menu = v3.public_menu(v3.menu_of(_recorded_level_menu(), clean=True))
    assert menu["kind"] == "level_up"
    assert menu["options"] == [{"i": 0, "label": "+2", "detail": "50 Endurance"}]
    assert {"Exit", "Choose 3 Attributes to Increase", "You have ascended to level 2"} <= set(menu["text"])


def test_direct_edge_can_be_read_without_an_earlier_pending_sample():
    game = {"mode": 1, "top_menu": 0, "fade_lock": 0}
    assert advancement.level_menu_edge(_recorded_level_menu(), game) == (False, True)
    assert advancement.level_menu_edge(game, game) == (False, False)


@pytest.mark.parametrize("path, expected", [
    ("direct", "level_menu_closed"), ("fade", "level_menu_closed"),
    ("rest_only", None), ("other_menu", None), ("warning_during_fade", None),
])
def test_level_menu_checkpoint_waits_for_playable_return(tmp_path, monkeypatch, path, expected):
    cfg = AppConfig(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "artifacts")
    session = PlaySession(
        cfg, exe_path=tmp_path / "Oblivion64.exe", build={"id": 135}, driver=MockDriver("noop"),
        options=PlayOptions(goal="new_game", senses=3, walkthrough="off"),
    )
    session.goal = {"success": {"reach_level": 5}}
    session._entered_world = True
    session.model_world0 = 0
    session.mailbox.mkdir(parents=True)
    seed = {"level": 1, "ready_to_level_up": True, "attributes": {"Endurance": 50}}
    session.saved_stats = seed
    game = {"mode": 1, "fade_lock": 0, "top_menu": 0, "cell_id": "0x00027D58",
            "pos": [-169.9824, -106.1379, -116.3966], "rot": [0.71, 2.243594], "hp": 100.0}
    session.cur = {**game, **_sleep_menu()}
    steps = [] if path == "rest_only" else [_recorded_level_menu()]
    if path in {"fade", "rest_only"}:
        steps.extend(({"mode": 3, "fade_lock": 1}, {"mode": 1, "fade_lock": 1}))
    if path == "other_menu":
        steps.append({"mode": 2, "top_menu": 1001})
    if path == "warning_during_fade":
        steps.append({"mode": 3, "fade_lock": 1, "top_menu": 1001})
    samples = iter([{**game, **step} for step in (*steps, {})])
    monkeypatch.setattr(session, "_wait_obs", lambda *_: next(samples))
    monkeypatch.setattr(session, "_frame_png", lambda *_: None)
    checkpoint_events = []
    for _ in range(len(steps) + 1):
        session.execute({"type": "wait", "ms": 100}, actor="model", phase="play", defer=True)
        checkpoint_events.append(session._ck_event)
    assert checkpoint_events == [None] * len(steps) + [expected]
    assert session.saved_stats == ({} if expected else seed)
    assert session.prior_stats == (seed if expected else {})
