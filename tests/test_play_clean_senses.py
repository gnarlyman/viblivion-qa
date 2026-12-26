from __future__ import annotations

from typing import Any

import pytest

from vibqa.play import v3 as V3
from vibqa.play.protocol import ActionError


def _observe(
    obs: dict[str, Any], *, clean: bool = True, last: dict[str, Any] | None = None, **kwargs: Any
) -> dict[str, Any]:
    return V3.model_observation_v3(
        obs, turn=1, world0=0, names={}, last=last, name_of=lambda *_: None, clean=clean, **kwargs
    )


def test_clean_game_hides_internal_quest_and_inventory_fields() -> None:
    obs = {
        "mode": 1,
        "pos": [0, 0, 0],
        "rot": [0, 0, 0],
        "markers": [{"target": "00000001", "pos": [0, 50, 0]}],
        "active_quest": "00000002",
        "active_quest_stage": 50,
        "watch": {"i00000003": 2},
        "hp": 30,
        "body": {"swimming": 1, "underwater": 1, "breath": 10},
    }
    data = {
        "quests": {"00000002": {"name": "Hidden quest", "logs": {"50": "Unseen journal entry"}}},
        "items": {"00000003": "Watched item"},
        "heard": ["I heard you."],
    }
    clean = _observe(obs, **data)
    standard = _observe(obs, clean=False, **data)
    assert clean.keys().isdisjoint({"compass", "quest", "inventory", "watch", "markers"})
    assert clean["heard"] == ["I heard you."]
    assert clean["hp"] == 30 and clean["body"]["breath_pct"] == 50
    assert standard["compass"] == [{"marker": 0, "bearing_deg": 0.0, "in_view": True, "through_door": False}]
    assert standard["quest"] == {"name": "Hidden quest", "journal": "Unseen journal entry"}
    assert standard["inventory"] == {"Watched item": 2}


def test_clean_hud_trims_lines_and_keeps_the_first_occurrence_not_already_heard() -> None:
    heard = ["  Wait here.  ", "I'll be right back."]
    obs = {
        "mode": 1,
        "hud": ["Wait here.", "\tLocked\n", "  ", "Watch your step.", "Locked", None, {"text": "Ignored"}],
    }
    visible = _observe(obs, heard=heard)
    assert visible["hud"] == ["Locked", "Watch your step."]
    assert visible["heard"] == heard
    assert "hud" not in _observe(obs, clean=False, heard=heard)
    assert "hud" not in _observe({**obs, "mode": 2, "top_menu": 1001}, heard=heard)


@pytest.mark.parametrize("hud", [None, "A line", [], ["  ", None], [" Wait here. "]])
def test_clean_hud_is_omitted_without_new_on_screen_lines(hud: object) -> None:
    visible = _observe({"mode": 1, "hud": hud}, heard=["Wait here."])
    assert "hud" not in visible
    assert visible["heard"] == ["Wait here."]


def test_clean_actors_require_a_sampled_life_state() -> None:
    obs = {
        "mode": 1,
        "pos": [0, 0, 0],
        "rot": [0, 0, 0],
        "target": {"ref": "1", "form_type": 35},
        "nearby": [
            {"ref": "1", "ft": 35, "pos": [0, 10, 0], "dead": 0},
            {"ref": "2", "ft": 36, "pos": [0, 20, 0], "dead": 1},
            {"ref": "3", "ft": 35, "pos": [0, 30, 0]},
            {"ref": "4", "ft": 36, "pos": [0, 40, 0], "dead": -1},
            {"ref": "5", "ft": 35, "pos": [0, 50, 0], "dead": "false"},
            {"ref": "6", "ft": 24, "pos": [0, 60, 0]},
        ],
    }
    visible = _observe(obs)
    assert visible["target"]["dead"] is False
    assert [obj["ref"] for obj in visible["nearby"]] == ["00000001", "00000002", "00000006"]
    assert visible["nearby"][1]["dead"] is True
    unknown_target = {**obs, "target": {"ref": "3", "form_type": 35}}
    assert _observe(unknown_target)["target"] is None
    assert _observe(unknown_target, clean=False)["target"]["ref"] == "00000003"


@pytest.mark.parametrize(
    ("menu_id", "kind", "label"),
    [(1044, "title", "New Game"), (1036, "character_creation", "Done"), (1023, "map", "Visible quest")],
)
def test_clean_menus_report_their_visible_text_and_choices(menu_id: int, kind: str, label: str) -> None:
    obs = {
        "mode": 2,
        "top_menu": menu_id,
        "target": {"ref": "1", "form_type": 35},
        "nearby": [{"ref": "1", "ft": 35, "pos": [0, 10, 0], "dead": 0}],
        "menu_tiles": [
            {"i": 0, "v": 1, "s": "Visible text"},
            {"i": 1, "v": 0, "s": "Hidden text"},
            {"i": 2, "v": 1, "tg": 1, "id": 2, "s": label, "x": 16, "y": 32, "w": 48, "h": 32},
        ],
    }
    visible = _observe(obs)
    assert visible.keys().isdisjoint({"target", "nearby"})
    menu = dict(visible["menu"])
    if kind == "map":  # AI-330/AI-336: a map tab other than the world map says how to fast travel
        assert "World map tab" in menu.pop("hint")
    assert menu == {"kind": kind, "text": ["Visible text"], "options": [{"i": 0, "label": label}]}


def test_tutorial_controls_match_the_rendered_message() -> None:
    # NG_model_01 frame 20. Preserve the unexpanded raw observation and unknown bindings.
    raw = ("&sUActnForward;, &sUActnBack;, &sUActnSldleft;, &sUActnSldright;, &sUActnRun;, &sUActnUse;, "
           "&sUActnOther;")
    obs = {"mode": 2, "top_menu": 1011, "menu_tiles": [{"i": 1, "v": 1, "s": raw}]}
    assert _observe(obs)["menu"]["text"] == [
        "push W, push S, push A, push D, push L-Shift, click the left mouse button, &sUActnOther;"]
    assert _observe(obs, clean=False)["menu"]["text"] == [raw]


def test_name_field_uses_text_anchor_instead_of_rectangle_center() -> None:
    # NG_title_10, sequence 3. The label spans pixels 80..270 on a 640x480 frame.
    name = {
        "i": 21,
        "n": "race_name",
        "id": 10,
        "x": 350,
        "y": 130,
        "w": 379,
        "h": 38,
        "v": 1,
        "tg": 1,
        "a": 255,
        "s": "Enter character name.",
    }
    obs = {"mode": 2, "top_menu": 1036, "menu_tiles": [name]}
    assert V3.menu_of(obs, clean=True)["options"][0]["_px"] == [175, 74.5]
    name["s"] = "Ari\x7f"
    assert V3.menu_of(obs, clean=True)["options"][0]["label"] == "Ari"
    name["s"] = "|"
    assert V3.menu_of(obs, clean=True)["options"][0]["label"] == "Name (ready to type)"
    name["n"] = "ordinary_button"
    assert V3.menu_of(obs, clean=True)["options"][0]["_px"] == [269.8, 74.5]


def test_clean_title_has_a_clickable_new_game_option() -> None:
    # NG_flow_02/obs_000000: only the button text is opaque, and Continue is hidden.
    obs = {
        "mode": 2,
        "top_menu": 1044,
        "menu_tiles": [
            {
                "i": 9,
                "n": "main_new",
                "id": 3,
                "x": 258,
                "y": 725,
                "w": 111,
                "h": 64,
                "v": 1,
                "tg": 1,
                "a": 0,
                "s": "New",
            },
            {"i": 10, "p": 9, "n": "button_text", "v": 1, "a": 255, "s": "New"},
            {"i": 11, "n": "main_continue", "id": 2, "v": 0, "tg": 1, "a": 0, "s": "Continue"},
            {"i": 12, "p": 11, "n": "button_text", "v": 0, "a": 255, "s": "Continue"},
        ],
    }
    assert _observe(obs)["menu"] == {"kind": "title", "text": [], "options": [{"i": 0, "label": "New"}]}
    menu = V3.menu_of(obs, clean=True)
    assert menu is not None and menu["options"][0]["_px"] == [156.8, 378.5]


def test_clean_message_keeps_the_prompt_as_text_and_clicks_the_actual_buttons() -> None:
    # NG_flow_02/obs_000002: both the transparent background and the message text are hit targets.
    obs = {
        "mode": 2,
        "top_menu": 1001,
        "menu_tiles": [
            {
                "i": 0,
                "n": "background",
                "id": 1,
                "x": 290,
                "y": 390.5,
                "w": 700,
                "h": 179,
                "v": 1,
                "tg": 1,
                "a": 0,
            },
            {
                "i": 9,
                "p": 0,
                "n": "button_2",
                "id": 5,
                "x": 619,
                "y": 506.5,
                "w": 42,
                "h": 38,
                "v": 1,
                "tg": 1,
                "a": 0,
                "s": "No",
            },
            {"i": 10, "p": 9, "n": "button_2_text", "v": 1, "a": 255, "s": "No"},
            {
                "i": 11,
                "p": 0,
                "n": "button_1",
                "id": 4,
                "x": 612.5,
                "y": 458.5,
                "w": 55,
                "h": 38,
                "v": 1,
                "tg": 1,
                "a": 0,
                "s": "Yes",
            },
            {"i": 12, "p": 11, "n": "button_1_text", "v": 1, "a": 255, "s": "Yes"},
            {
                "i": 13,
                "p": 0,
                "n": "message_text",
                "id": 2,
                "x": 495.5,
                "y": 405.5,
                "w": 289,
                "h": 38,
                "v": 1,
                "tg": 1,
                "a": 255,
                "s": "Start new game?",
            },
        ],
    }
    assert _observe(obs)["menu"] == {
        "kind": "message",
        "text": ["Start new game?"],
        "options": [{"i": 0, "label": "Yes"}, {"i": 1, "label": "No"}],
    }
    menu = V3.menu_of(obs, clean=True)
    assert menu is not None
    assert [(o["i"], o["_tile"], o["_px"]) for o in menu["options"]] == [
        (0, 11, [320.0, 238.8]),
        (1, 9, [320.0, 262.8]),
    ]
    legacy = _observe(obs, clean=False)["menu"]
    assert [o["label"] for o in legacy["options"]] == ["Start new game?", "Yes", "Start new game?", "No"]


@pytest.mark.parametrize("menu_id", [1044, 1001])
def test_clean_menus_without_a_cell_omit_placeholder_player_state(menu_id: int) -> None:
    obs = {
        "mode": 2,
        "top_menu": menu_id,
        "pos": [2048, 2048, 128],
        "rot": [0, 0],
        "hp": 80,
        "body": {"in_water": 1},
    }
    absent = {"cell", "interior", "pos", "yaw_deg", "pitch_deg", "hp", "body"}
    assert _observe(obs).keys().isdisjoint(absent)
    assert absent <= _observe(obs, clean=False).keys()
    in_world = _observe({**obs, "cell_id": "00000123", "cflags": 1})
    assert absent <= in_world.keys()
    assert in_world["body"]["swimming"] is True


def test_creation_menu_hides_placeholder_swimming_state() -> None:
    obs = {"mode": 2, "top_menu": 1036, "cell_id": "0001FBB9", "body": {"in_water": 1}}
    assert "body" not in _observe(obs)
    assert _observe({**obs, "mode": 1, "top_menu": 0})["body"]["swimming"]


def test_clean_travel_only_accepts_nearby_refs() -> None:
    by_marker = {"action": {"type": "go_to", "marker": 0}, "why": "Travel"}
    by_ref = {"action": {"type": "go_to", "ref": "1"}, "why": "Approach"}
    assert V3.validate_reply_v3(by_marker, n_markers=1)["action"]["marker"] == 0
    with pytest.raises(ActionError, match="marker"):
        V3.validate_reply_v3(by_marker, clean=True, n_markers=1)
    assert V3.validate_reply_v3(by_ref, clean=True, nearby_refs={"00000001"})["action"]["ref"] == "00000001"
    with pytest.raises(ActionError, match="not in nearby"):
        V3.validate_reply_v3(by_ref, clean=True, nearby_refs=set())
    with pytest.raises(ActionError, match="not in nearby"):
        V3.validate_reply_v3(by_ref, clean=True, menu_kind="title")


def test_clean_schema_offers_naming_and_omits_marker_travel() -> None:
    clean = V3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]
    standard = V3.reply_schema_v3()["properties"]["action"]["properties"]
    assert "marker" not in clean and "name" in clean
    assert "marker" in standard and "name" not in standard
    assert "name_character" in clean["type"]["enum"] and "name_character" not in standard["type"]["enum"]


def test_clean_last_omits_prior_marker_travel() -> None:
    marker_travel = {"action": "go_to", "marker": 0, "result": {"outcome": "arrived"}}
    assert _observe({"mode": 1}, last=marker_travel)["last"] is None
    assert _observe({"mode": 1}, clean=False, last=marker_travel)["last"] == marker_travel


@pytest.mark.parametrize("name", ["A", "Alex", "SixteenLettersAb"])
def test_clean_naming_accepts_ascii_letters_in_character_creation(name: str) -> None:
    reply = {"action": {"type": "name_character", "name": name}, "why": "Name my character"}
    validated = V3.validate_reply_v3(reply, clean=True, menu_kind=V3.CHARACTER_CREATION_MENU)
    assert validated["action"] == reply["action"]


@pytest.mark.parametrize("name", ["", "ABCDEFGHIJKLMNOpq", "A B", "A1", "A\n", "Élan", 1])
def test_clean_naming_rejects_invalid_names(name: object) -> None:
    reply = {"action": {"type": "name_character", "name": name}, "why": "Name my character"}
    with pytest.raises(ActionError, match="ASCII letters"):
        V3.validate_reply_v3(reply, clean=True, menu_kind=V3.CHARACTER_CREATION_MENU)


@pytest.mark.parametrize(
    ("clean", "menu_kind"),
    [(True, "title"), (True, "class"), (True, None), (False, "character_creation")],
)
def test_naming_requires_clean_character_creation(clean: bool, menu_kind: str | None) -> None:
    reply = {"action": {"type": "name_character", "name": "Alex"}, "why": "Name my character"}
    with pytest.raises(ActionError):
        V3.validate_reply_v3(reply, clean=clean, menu_kind=menu_kind)


@pytest.mark.parametrize("hostile", [1, 0, None, -1])
def test_target_combat_status_comes_from_the_exact_live_ref(hostile):
    obs = {
        "mode": 1,
        "pos": [0, 0, 0],
        "rot": [0, 0, 0],
        "target": {"ref": "1", "form_type": 35},
        "nearby": [
            {"ref": "2", "ft": 35, "pos": [0, 2, 0], "dead": 0, "hostile": 1},
            {"ref": "1", "ft": 35, "pos": [0, 5, 0], "dead": 0, "hostile": hostile},
        ],
    }
    target = _observe(obs)["target"]
    assert target["dead"] is False
    if hostile in (0, 1):
        assert target["hostile"] is bool(hostile)
    else:
        assert "hostile" not in target
