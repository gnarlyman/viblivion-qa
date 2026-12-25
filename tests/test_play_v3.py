"""Senses v3 (docs/AI_PLAY_POC_SPEC.md section 16): pure functions and skills over synthetic observations."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.play import navgrid, navguide, skills
from vibqa.play import protocol as P
from vibqa.play import session as S
from vibqa.play import v3 as V3
from vibqa.play.drivers import _GoFishBot

# ---- navgrid ----


def _yard_grid() -> navgrid.NavGrid:
    """A yard wall along y = 50 from x = -100 to 600. Node 0 is just south of it; the graph goes round its
    east end (1, 2) to node 3 north of the wall, close to a straight line from the start but across it."""
    pts = [(550.0, 0.0, 0.0), (700.0, 0.0, 0.0), (700.0, 200.0, 0.0), (0.0, 250.0, 0.0), (0.0, 1000.0, 0.0)]
    adj = [[1], [0, 2], [1, 3], [2, 4], [3]]
    return navgrid.NavGrid(pts=pts, adj=adj)


def test_route_follows_the_graph_rather_than_a_long_start_leg() -> None:
    g = _yard_grid()
    route = g.route([560.0, -20.0, 0.0], [0.0, 1400.0, 0.0])
    # Goes round the wall's end by the graph; never straight to node 3 across the wall (613 away).
    xy = [tuple(p[:2]) for p in route]
    assert xy[0] != (0.0, 250.0)
    assert xy.index((700.0, 200.0)) < xy.index((0.0, 250.0))
    assert route[-1] == [0.0, 1400.0, 0.0]


def test_sneaking_uses_current_stance_independently_of_movement_and_equipment() -> None:
    for raw in (1, 0, 1):
        body = V3.body_of({"body": {"sneaking": raw, "swimming": 0, "weapon_out": 1}})
        assert body["sneaking"] is bool(raw)
    for old_or_invalid in [{}, {"sneaking": -1}, {"sneaking": "1"}, {"swimming": 1}]:
        assert "sneaking" not in V3.body_of({"body": old_or_invalid})


def _conversation_view(
    *, drawn=1, sneak=0, dead=0, hostile=0, threat=False, clean=True, last=None, fade_lock=0, off=0
):
    actor = {"ref": "00000123", "ft": 35, "pos": [0, 6, 0], "dead": dead, "hostile": hostile}
    nearby = [actor]
    if threat:
        nearby.append({**actor, "ref": "00000234", "hostile": 1})
    obs = {
        "mode": 1, "cell_id": "00000159", "pos": [0, 0, 0], "rot": [0, 0, 0],
        "nearby": nearby, "target": {"ref": actor["ref"], "form_type": actor["ft"]},
        "body": {"sneaking": sneak, "weapon_out": drawn},
        "fade_lock": fade_lock, **({"controls_off": 1} if off else {}),
    }
    return V3.model_observation_v3(
        obs, turn=1, world0=0, names={}, last=last, name_of=lambda *_: None, clean=clean
    )


def test_social_stance_reports_risk_and_allows_the_animation_to_finish():
    assert "disposition" in _conversation_view()["target"]["before_talking"]
    pending = _conversation_view(last={"action": "press", "key": "ready", "frames": 30})
    assert "wait" in pending["target"]["before_talking"]
    assert "press ready" not in pending["target"]["before_talking"]
    assert "pickpocket" in _conversation_view(drawn=0, sneak=1)["target"]["before_talking"]
    for args in ({"dead": 1}, {"hostile": 1}, {"hostile": None}, {"threat": True},
                 {"clean": False}, {"drawn": 0}):
        assert "before_talking" not in _conversation_view(**args)["target"]


def test_clean_observation_reports_when_controls_are_still_in_transition():
    assert "busy" not in _conversation_view()
    busy = _conversation_view(fade_lock=1)["busy"]
    assert "wait" in busy.lower() and "invalid_sample" in busy
    assert _conversation_view(off=1)["busy"] == V3.SCENE  # AI-512


def test_route_avoids_points_the_walker_got_stuck_on() -> None:
    g = _yard_grid()
    # With node 1 avoided (stuck short of it), the path through 1 is gone; a long start leg is the only way.
    route = g.route([560.0, -20.0, 0.0], [0.0, 1400.0, 0.0], avoid=[[700.0, 0.0, 0.0]])
    assert [700.0, 0.0, 0.0] not in route


def test_route_with_no_nodes_near_is_just_the_goal() -> None:
    g = _yard_grid()
    assert g.route([50000.0, 50000.0, 0.0], [1.0, 2.0, 3.0]) == [[1.0, 2.0, 3.0]]


# ---- menus ----


def _tile(i: int, p: int, **kw: Any) -> dict[str, Any]:
    t = {"i": i, "p": p, "v": 1, "x": 100.0, "y": 100.0, "w": 100.0, "h": 30.0}
    t.update(kw)
    return t


def test_visible_dialogue_service_icons_are_selectable_only_in_clean_dialogue() -> None:
    tiles = [
        _tile(1, 0, n="dialog_training", id=9, tg=1, x=195),
        _tile(2, 0, n="dialog_persuade", id=7, tg=1, x=120),
        _tile(3, 0, n="dialog_barter", id=8, tg=1, x=270),
        _tile(4, 0, n="dialog_repair", id=11, tg=1, v=0),
        _tile(5, 0, n="dialog_recharge", id=12, tg=1, a=0),
        _tile(6, 0, n="dialog_spell_buy", id=10, tg=0),
    ]
    obs = {"mode": 2, "top_menu": 1009, "menu_tiles": tiles}
    menu = V3.menu_of(obs, clean=True)
    assert [(o["label"], o["_tile"]) for o in menu["options"]] == [
        ("Persuasion", 2), ("Training", 1), ("Barter", 3)
    ]
    assert not V3.menu_of(obs)["options"]
    assert not V3.menu_of(dict(obs, top_menu=1012), clean=True)["options"]


@pytest.mark.parametrize("enabled", [0, 1])
def test_training_separates_price_and_rank_from_buttons(enabled: int) -> None:
    obs = {"mode": 2, "top_menu": 1028, "menu_tiles": [
        _tile(0, -1, n="Training_background", id=1, tg=1),
        _tile(1, 0, n="gold_text", s="Your Gold: 202"),
        _tile(2, 0, n="cost_text", s="Cost: 350"),
        _tile(3, 0, n="skill_name_Text", s="Blunt"),
        _tile(4, 0, n="train_button_train", tg=enabled, id=6),
        _tile(5, 4, n="cont_button_exit_text", s="Training"),
        _tile(6, 0, n="train_button_exit", tg=1, id=7, x=310),
        _tile(7, 6, n="cont_button_exit_text", s="Exit"),
    ]}
    menu = V3.menu_of(obs, clean=True)
    assert menu["kind"] == "training"
    assert {"Your Gold: 202", "Cost: 350", "Blunt"} <= set(menu["text"])
    buttons = [o["label"] for o in menu["options"]]
    assert buttons == (["Training", "Exit"] if enabled else ["Exit"])


def test_menu_of_dialogue_options_sorted_and_layout_excluded() -> None:
    tiles = [
        _tile(0, -1, n="dialog_root"),
        # The full-screen continue layout: alpha 0, but its text child still draws (alpha is per tile).
        _tile(1, 0, n="dialog_text_layout", tg=1, id=4, a=0, x=0.0, y=0.0, w=800.0, h=900.0),
        _tile(2, 1, s="Help an old fisherman out, won't you?"),
        _tile(3, 0, n="dialog_topics", vt=2),
        _tile(4, 3, n="topic", tg=1, id=10, y=400.0),
        _tile(5, 4, s="I have to go..."),
        _tile(6, 3, n="topic", tg=1, id=10, y=300.0),
        _tile(7, 6, s="About those scales..."),
        _tile(8, 0, n="dialog_goodbye", tg=1, id=5, y=800.0),
        _tile(9, 3, n="topic", tg=1, id=10, y=350.0, v=0),  # hidden: not an option
        _tile(10, 9, s="Hidden topic"),
    ]
    obs = {"mode": 2, "top_menu": 1009, "menu_tiles": tiles}
    m = V3.menu_of(obs)
    assert m is not None and m["kind"] == "dialogue"
    assert [o["label"] for o in m["options"]] == ["About those scales...", "I have to go...", "Goodbye"]
    assert [o["i"] for o in m["options"]] == [0, 1, 2]
    assert "Help an old fisherman out, won't you?" in m["text"]
    pub = V3.public_menu(m)
    assert pub is not None and all(set(o) <= {"i", "label", "detail"} for o in pub["options"])
    assert not V3.dialogue_speaking(obs)
    tiles[3]["vt"] = 1
    assert V3.dialogue_speaking(obs)


def test_menu_of_uses_menu_class_for_main_menus() -> None:
    obs = {"mode": 2, "top_menu": 1, "menu_class": 1023, "menu_tiles": []}
    assert V3.menu_of(obs) == {"kind": "map", "text": [], "options": []}
    assert V3.menu_of({"mode": 1}) is None


def test_alchemy_menu_exposes_whether_create_is_enabled() -> None:
    """The Create button is greyed and not an option row when a pair has no effect."""
    tiles = [
        _tile(0, -1, n="alchemy_root"),
        _tile(1, 0, n="alchemy_button_create", id=14, tg=0, a=128, x=300.0, y=730.0),
        _tile(2, 1, s="Create", a=128),
    ]
    obs = {"mode": 2, "top_menu": 1040, "menu_tiles": tiles}
    m = V3.menu_of(obs, clean=True)
    assert m["kind"] == "alchemy" and m["alchemy_create"]["enabled"] is False
    assert "different ingredient pair" in m["alchemy_create"]["note"]
    pub = V3.public_menu(m)
    assert pub["alchemy_create"]["enabled"] is False
    # Enabled tile (as when the mixture has an effect): no warning, and the
    # Create control is listed as a normal clickable option.
    tiles[1].update(tg=1, a=255)
    tiles[2]["a"] = 255
    m = V3.menu_of(obs, clean=True)
    assert m["alchemy_create"] == {"enabled": True}
    assert any(o.get("label") == "Create" for o in m["options"])


def test_clean_main_menus_include_the_clickable_hud_icons() -> None:
    obs = {
        "mode": 2, "top_menu": 1, "menu_class": 1023, "menu_tiles": [],
        "hud_targets": [
            {"id": 10, "name": "hudmain_weapon_cover", "x": 600.0, "y": 800.0, "w": 72.0, "h": 80.0},
            {"id": 11, "name": "hudmain_magic_cover", "x": 700.0, "y": 800.0, "w": 72.0, "h": 80.0},
            {"id": 13, "name": "not_a_click_target", "x": 10.0, "y": 10.0, "w": 72.0, "h": 80.0},
        ],
    }
    menu = V3.menu_of(obs, clean=True, width=640, height=480)
    assert [(o["label"], o["_px"]) for o in menu["options"]] == [
        ("Inventory icon", [318.0, 420.0]),
        ("Spell icon", [368.0, 420.0]),
    ]
    assert [o["i"] for o in menu["options"]] == [0, 1]
    public = V3.public_menu(menu)
    assert [o["label"] for o in public["options"]] == ["Inventory icon", "Spell icon"]
    assert all("_px" not in o and "_hud_target" not in o for o in public["options"])
    assert not V3.menu_of(obs)["options"]
    assert not V3.menu_of({**obs, "menu_class": 1009}, clean=True)["options"]


def test_heard_lines_leave_the_menu_text() -> None:
    tiles = [_tile(0, -1, s="Hello there."), _tile(1, -1, s="Other text", y=500.0)]
    obs = {"mode": 2, "top_menu": 1009, "menu_tiles": tiles, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
    out = V3.model_observation_v3(
        obs, turn=1, world0=0, names={}, last=None, name_of=lambda *_: None, heard=["Hello there."]
    )
    assert out["heard"] == ["Hello there."]
    assert out["menu"]["text"] == ["Other text"]


# ---- body ----


def test_derive_body_underwater_from_breath_below_its_max() -> None:
    host = SimpleNamespace(breath_max=0.0)
    on_land = {"body": {"breath": 13.0, "underwater": 1}}
    S.PlaySession._derive_body(host, on_land)  # type: ignore[arg-type]
    assert on_land["body"]["underwater"] == 0 and on_land["body"]["underwater_flag"] == 1
    diving = {"body": {"breath": 6.5, "underwater": 0}}
    S.PlaySession._derive_body(host, diving)  # type: ignore[arg-type]
    assert diving["body"]["underwater"] == 1 and diving["body"]["breath_max"] == 13.0
    assert V3.body_of(diving)["breath_pct"] == 50  # type: ignore[index]


# ---- skills ----


class _Session:
    """Records the turn files a skill sends; every step returns `obs` with the frames it ran."""

    def __init__(self, obs: dict[str, Any]) -> None:
        self.cur = obs
        self.seq = 1
        self.nav = None
        self.sent: list[tuple[str, P.TurnFile]] = []

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        self.sent.append((kind, tf))
        self.seq += 1
        self.cur = {**self.cur, "frames_run": tf.frames}
        return self.cur


def _fish_obs(**kw: Any) -> dict[str, Any]:
    obs = {
        "pos": [0.0, 0.0, -100.0],
        "rot": [0.0, 0.0, 0.0],
        "cell_id": "0x00007BA4",
        "cflags": 0,
        "markers": [{"target": "0x0000A0D1", "door": "0x00000000", "pos": [100.0, 100.0, 50.0]}],
        "nearby": [],
        "hp": 500.0,
    }
    obs.update(kw)
    return obs


def test_follow_is_an_explicit_clean_action_using_only_a_live_ref():
    reply = {"action": {"type": "follow", "ref": "00000234"}, "why": "Escort", "note": "Follow"}
    validate = V3.validate_reply_v3
    assert validate(reply, clean=True, nearby_refs={"00000234"})["action"] == reply["action"]
    for opts in ({"clean": False}, {"clean": True, "nearby_refs": set()}):
        with pytest.raises(P.ActionError):
            validate(reply, **opts)
    with pytest.raises(P.ActionError):
        validate({**reply, "action": {"type": "follow", "marker": 0}}, clean=True)


def test_fast_travel_outside_the_map_says_how_to_open_it():
    """AI-286: DeepSeek v15cj sent fast_travel from the game twice and ended driver_invalid."""
    reply = {"action": {"type": "fast_travel", "name": "Anvil"}, "why": "Go to Anvil", "note": ""}
    with pytest.raises(P.ActionError, match='"key":"map"'):
        V3.validate_reply_v3(reply, clean=True)
    assert V3.validate_reply_v3(reply, clean=True, menu_kind="map")["action"]["query"] == "Anvil"


def test_harmless_reply_slips_are_repaired_not_rejected():
    """AI-281: a restating flag, stray reason or long note does not end the session."""
    validate = V3.validate_reply_v3
    refs = {"00000234"}
    for extra in ({"stop_on_target": True}, {"reason": "Reach the bandit"}):
        reply = {"action": {"type": "go_to", "ref": "00000234", **extra}, "why": "Close in", "note": ""}
        assert validate(reply, clean=True, nearby_refs=refs)["action"] == {"type": "go_to", "ref": "00000234"}
    long_note = " ".join(["word"] * 60)
    reply = {"action": {"type": "go_to", "ref": "00000234"}, "why": "Close in", "note": long_note}
    out = validate(reply, clean=True, nearby_refs=refs)
    assert len(out["note"].split()) == P.NOTE_MAX_WORDS
    give_up = validate(
        {"action": {"type": "give_up", "reason": "stuck"}, "why": "Stuck", "note": ""}, clean=True
    )
    assert give_up["action"]["reason"] == "stuck"


def test_activate_with_extra_fields_returns_the_exact_allowed_shape():
    reply = {"action": {"type": "activate", "ref": "FF000835"}, "why": "Take the shield.", "note": "Shield"}
    with pytest.raises(P.ActionError) as exc:
        V3.validate_reply_v3(reply, clean=True)
    message = str(exc.value)
    assert "unknown keys for activate: ['ref']" in message
    assert "allowed keys: ['type']" in message
    assert '{"type":"activate"} only' in message
    assert V3.validate_reply_v3(
        {**reply, "action": {"type": "activate"}}, clean=True
    )["action"] == {"type": "activate"}


def test_fast_travel_accepts_destination_and_reason_aliases():
    reply = {
        "action": {"type": "fast_travel", "name": "Kvatch", "reason": "Go to Kvatch."},
        "reason": "Travel to Kvatch from the map.",
    }
    got = V3.validate_reply_v3(reply, clean=True, menu_kind="map")
    assert got["action"] == {"type": "fast_travel", "query": "Kvatch"}
    assert got["why"] == "Travel to Kvatch from the map."
    canonical = {"action": {"type": "fast_travel", "query": "Kvatch"}, "why": "Go to Kvatch."}
    assert V3.validate_reply_v3(canonical, clean=True, menu_kind="map")["action"]["query"] == "Kvatch"
    # AI-300: DeepSeek v15cy wrote {"claim": "Anvil"} three times and the run ended as driver_invalid.
    claim = {"action": {"type": "fast_travel", "claim": "Anvil"}, "why": "Night permits travel."}
    assert V3.validate_reply_v3(claim, clean=True, menu_kind="map")["action"] == {
        "type": "fast_travel", "query": "Anvil",
    }


def test_a_reply_with_a_note_and_no_why_uses_the_note():
    # AI-351: DeepSeek a9aa sent this shape three times and its session ended on turn 1.
    got = V3.validate_reply_v3(
        {"action": {"type": "wait", "ms": 250}, "note": "Wait indoors till morning."}, clean=True)
    assert got["why"] == "Wait indoors till morning."
    import pytest
    with pytest.raises(P.ActionError):
        V3.validate_reply_v3({"action": {"type": "wait", "ms": 250}}, clean=True)


def test_long_why_and_long_note_are_trimmed():
    words = " ".join(f"w{i}" for i in range(40))
    got = V3.validate_reply_v3({"action": {"type": "wait", "ms": 250}, "why": words}, clean=True)
    assert got["why"].split() == words.split()[: P.WHY_MAX_WORDS]
    got = V3.validate_reply_v3(
        {"action": {"type": "wait", "ms": 250}, "why": "ok", "note": "n " * (P.NOTE_MAX_WORDS + 5)},
        clean=True,
    )
    assert len(got["note"].split()) == P.NOTE_MAX_WORDS


def test_console_action_is_clean_only_and_restricted_to_tcl():
    reply = {"action": {"type": "console", "command": "tcl"}, "why": "Recover from the ledge."}
    got = V3.validate_reply_v3(reply, clean=True)
    assert got["action"] == {"type": "console", "command": "tcl"}
    with pytest.raises(P.ActionError):
        V3.validate_reply_v3(
            {"action": {"type": "console", "command": "tgm"}, "why": "No."}, clean=True
        )
    with pytest.raises(P.ActionError):
        V3.validate_reply_v3(reply, clean=False)
    with pytest.raises(P.ActionError):
        V3.validate_reply_v3(reply, clean=True, menu_kind="inventory")

    turn = P.compile_action(got["action"], 7)
    assert turn.frames > 30
    assert "0 key_down 0x29" in turn.lines
    assert any("key_down 0x14" in line for line in turn.lines)
    assert any("key_down 0x2E" in line for line in turn.lines)
    assert any("key_down 0x26" in line for line in turn.lines)
    assert any("0x1C" in line and "key_down" in line for line in turn.lines)


def test_console_tcl_only_advertised_when_explicitly_allowed():
    normal = S.driver_rules(S.PlayOptions(senses=3, goal="find_heir"))
    allowed = S.driver_rules(S.PlayOptions(senses=3, goal="find_heir", allow_console=True))
    assert '"command":"tcl"' not in normal
    assert '"command":"tcl"' not in allowed
    assert '{"type":"snap_pathgrid"}' in allowed
    assert "pathgrid.nearest_node" in allowed
    assert "never targets a door" in allowed


def test_snap_pathgrid_is_a_clean_game_mode_action_without_arguments():
    reply = {"action": {"type": "snap_pathgrid"}, "why": "Knocked off the grid at low HP."}
    allowed = V3.validate_reply_v3(reply, clean=True)
    assert allowed["action"] == {"type": "snap_pathgrid"}
    with pytest.raises(P.ActionError):
        V3.validate_reply_v3(reply, clean=False)
    with pytest.raises(P.ActionError):
        V3.validate_reply_v3(reply, clean=True, menu_kind="inventory")
    with pytest.raises(P.ActionError):
        V3.validate_reply_v3(
            {"action": {"type": "snap_pathgrid", "x": 1}, "why": "No arbitrary positions."},
            clean=True,
        )


def test_new_game_guidance_prefers_practical_readiness_over_an_early_gate():
    fresh = S.driver_rules(S.PlayOptions(senses=3, goal="new_game"))
    assert "practical readiness plan" in fresh
    assert "Reach saved level 5" in fresh
    assert "at least +4 in each of three useful attributes" in fresh
    assert "do not enter an Oblivion Gate under-leveled" in fresh
    for goal in ("deliver_amulet", "find_heir", "weynon_priory"):
        assert "Reach saved level 5" in S.driver_rules(S.PlayOptions(senses=3, goal=goal))
    training = S.driver_rules(S.PlayOptions(senses=3, goal="field_training"))
    assert "Reach saved level 5" not in training
    assert "an optional lead, not your assignment" in training
    # AI-261: field practice first; dungeons only on a held job with a healing potion.
    assert "Train in the field, not with paid lessons" in training
    assert "when a held job sends you there and you carry a healing potion" in training
    assert "Do not enter a cave" not in training
    assert "Use class skills as preparation engines" in training
    assert "keep owned apparatus instead of selling it" in training
    assert "free Novice Mortar & Pestle" in training
    alchemy = S.driver_rules(S.PlayOptions(senses=3, goal="field_alchemy"))
    assert "not completion of every quest" not in alchemy


def test_trade_guidance_requires_a_concrete_transaction_not_endless_tabbing():
    rules = S.driver_rules(S.PlayOptions(senses=3, goal="field_training"))
    assert "changing tabs" in rules and "is not a transaction" in rules
    assert "check that gold or the item count actually changed" in rules
    assert "stop cycling tabs" in rules


def test_console_set_pos_uses_only_the_given_node_and_keeps_collision():
    class FakeConsoleSession:
        def __init__(self, allowed=True):
            self.opt = SimpleNamespace(allow_console=allowed)
            self.cur = {"mode": 1}
            self.seq = 0
            self.calls = []

        def step(self, turnfile, kind):
            self.calls.append((kind, turnfile))
            self.seq += 1
            self.cur = {"mode": (2 if len(self.calls) < 3 else 1), "frames_run": 5}
            return self.cur

    session = FakeConsoleSession()
    got = skills.console_set_pos(session, [2087.3542, 1476.9172, 520.2942])
    assert got["outcome"] == "snapped"
    assert got["target"] == [2087.354, 1476.917, 520.294]
    assert len(session.calls) == 3 and all(kind == "console" for kind, _ in session.calls)
    typed = session.calls[1][1].text()
    decoded = ""
    reverse = {v: chr(k) for k, v in skills._CONSOLE_DIK.items()}
    for line in typed.splitlines():
        if " key_down " in line and "key_down 0x29" not in line:
            code = int(line.rsplit("0x", 1)[1], 16)
            decoded += "{ENTER}" if code == 0x1C else reverse.get(code, "")
    assert decoded == (
        "player.setpos z 520.294{ENTER}player.setpos x 2087.354{ENTER}"
        "player.setpos y 1476.917{ENTER}"
    )
    assert session.calls[0][1].text().count("key_down 0x29") == 1
    assert session.calls[2][1].text().count("key_down 0x29") == 1


def test_snap_pathgrid_refuses_an_on_grid_player_and_uses_the_live_nearest_node(monkeypatch):
    class FakeSnapSession:
        def __init__(self):
            self.cur = {"mode": 1, "pos": [100.0, 100.0, 10.0]}
            self.opt = SimpleNamespace(allow_console=True)
            self.allow_console = True
            self.snapped_to = None

        def step(self, tf, kind):
            self.cur = {"mode": 1, "pos": list(self.snapped_to), "frames_run": 5}
            return self.cur

    session = FakeSnapSession()
    states = iter([
        {"on_pathgrid": True, "distance_to_path": 1.0},
        {"on_pathgrid": False, "nearest_node": [120.0, 130.0, 11.0], "distance_to_path": 80.0},
        {"on_pathgrid": True, "distance_to_path": 0.0},
    ])
    monkeypatch.setattr(navguide, "path_status", lambda _session, _obs: next(states))
    assert navguide.snap_pathgrid(session) == {"outcome": "already_on_path", "steps": 0, "frames": 0}
    monkeypatch.setattr(skills, "console_set_pos", lambda s, target: (
        setattr(s, "snapped_to", target) or {
            "outcome": "snapped", "target": list(target), "steps": 3, "frames": 15,
        }
    ))
    got = navguide.snap_pathgrid(session)
    assert got["outcome"] == "snapped" and got["on_pathgrid"] is True
    assert got["target"] == [120.0, 130.0, 11.0] and got["from_pos"] == [100.0, 100.0, 10.0]

    # Live regression (b9e6 turns 148-149): the console accepted input and
    # closed, but the character never moved and stayed off the grid. Never
    # report that silent no-op as a successful snap.
    stuck = FakeSnapSession()
    silent = iter([
        {"on_pathgrid": False, "nearest_node": [120.0, 130.0, 11.0], "distance_to_path": 80.0},
        {"on_pathgrid": False, "distance_to_path": 80.0},
    ])
    monkeypatch.setattr(navguide, "path_status", lambda _session, _obs: next(silent))
    got = navguide.snap_pathgrid(stuck)
    assert got["outcome"] == "no_effect" and got["on_pathgrid"] is False
    assert "did not reach the pathgrid" in got["warning"]
    assert "Do not repeat this snap blindly" in got["warning"]


def test_v3_lifts_nested_reply_metadata_used_by_models_in_dialogue():
    """DeepSeek Flash has put why/note inside action.plan when re-planning during dialogue."""
    plan = {
        "horizon": "short", "difficulty": "low", "goal": "Obtain healing potions",
        "reason": "No verified instant healing supply yet.", "need": "healing", "minimum": 3,
    }
    reply = {
        "action": {"type": "plan", "goals": [plan], "why": "Set supplies first.", "note": "In dialogue."},
    }
    got = V3.validate_reply_v3(reply, clean=True, menu_kind="dialogue")
    assert got["action"]["type"] == "plan" and got["action"]["goals"] == [plan]
    assert "why" not in got["action"] and "note" not in got["action"]
    assert got["why"] == "Set supplies first." and got["note"] == "In dialogue."
    # Explicit top-level values win over accidental duplicates inside the action.
    both = {"action": {"type": "wait", "ms": 250, "why": "nested"}, "why": "top", "note": "keep"}
    got = V3.validate_reply_v3(both, clean=True)
    assert got == {"action": {"type": "wait", "ms": 250}, "why": "top", "note": "keep"}


def test_console_tcl_skill_toggles_through_console_menu_and_restores_game_mode():
    class FakeConsoleSession:
        def __init__(self, allowed=True):
            self.opt = SimpleNamespace(allow_console=allowed)
            self.cur = {"mode": 1}
            self.seq = 0
            self.calls = []

        def step(self, turnfile, kind):
            self.calls.append((kind, turnfile))
            self.seq += 1
            self.cur = {"mode": (2 if len(self.calls) < 3 else 1), "frames_run": 5}
            return self.cur

    session = FakeConsoleSession()
    got = skills.console_tcl(session)
    assert got["outcome"] == "toggled"
    assert session.tcl_enabled is True
    assert len(session.calls) == 3
    assert all(kind == "console" for kind, _ in session.calls)
    assert "0 key_down 0x29" in session.calls[0][1].text()
    typed = session.calls[1][1].text()
    assert all(token in typed for token in ("key_down 0x14", "key_down 0x2E", "key_down 0x26"))
    assert "0x1C" in typed and "key_down" in typed
    assert "0 key_down 0x29" in session.calls[2][1].text()
    refused = FakeConsoleSession(allowed=False)
    assert skills.console_tcl(refused)["outcome"] == "console_not_allowed"
    assert refused.calls == []


class _Escort(_Session):
    def __init__(self, *, change=None, speed=70, **actor):
        leader = dict(ref="00000234", ft=35, pos=[0, 100, -100], dead=0, hostile=0)
        super().__init__(_fish_obs(mode=1, nearby=[{**leader, **actor}], body={"sneaking": 1}))
        self.new_game = True
        self.speed, self.change = speed, change

    def step(self, tf, kind):
        obs = super().step(tf, kind)
        leader = obs["nearby"][0]
        y = leader["pos"][1] + self.speed * tf.frames / P.SHIM_FPS
        obs["nearby"] = [{**leader, "pos": [0, y, -100]}]
        if kind == "walk":
            obs["pos"] = [0, obs["pos"][1] + 35, -100]
        if self.change:
            obs.update(self.change)
        return obs


def test_follow_holds_a_gap_and_preserves_sneak_without_interaction():
    s = _Escort()
    before = s.cur
    action = {"type": "follow", "ref": "00000234"}
    result = S.PlaySession._skill_for(s, action)()
    assert result["outcome"] == "followed" and result["leader_moved"] >= 700
    assert 12 * P.SHIM_FPS < result["frames"] <= skills.FOLLOW_FRAMES and 200 < result["dist"] < 500
    assert {k for k, _ in s.sent} == {"watch", "walk"}
    assert P.last_summary(action, before, s.cur)["moved"] > 300
    assert s.cur["body"]["sneaking"] == 1


def test_follow_returns_control_on_a_stop_threat_or_unconfirmed_actor():
    for args, outcome in [
        ({"speed": 0}, "stationary"), ({"change": {"nearby": []}}, "lost"),
        ({"change": {"hp": 490}}, "hp_drop"), ({"change": {"mode": 2}}, "menu_opened"),
        ({"dead": 1}, "unsuitable_leader"), ({"hostile": 1}, "unsuitable_leader"),
        ({"hostile": None}, "unsuitable_leader"), ({"ft": 24}, "unsuitable_leader"),
    ]:
        game = _Escort(**args)
        result = skills.follow(game, "00000234")
        assert result["outcome"] == outcome
        assert result["frames"] <= skills.LEADER_WAITS
        assert not any(tf.lines for _, tf in game.sent)


def test_follow_steps_up_to_a_guide_who_waits_for_her():
    """AI-422: Baurus walks on only when she is right behind him."""
    guide = _Escort(speed=0, pos=[0, 300, -100])
    ahead = guide.step

    def step(tf, kind):
        obs = guide.cur
        guide.speed = 70 if math.dist(obs["pos"], obs["nearby"][0]["pos"]) < 200 else 0
        return ahead(tf, kind)

    guide.step = step
    result = skills.follow(guide, "00000234")
    assert result["outcome"] == "followed" and result["leader_moved"] > 300
    there = _Escort(speed=0, pos=[0, 300, -100])  # one who has arrived still ends it
    assert skills.follow(there, "00000234")["outcome"] == "stationary"


def test_follow_waits_out_a_fade_instead_of_returning_an_unusable_sample():
    # L5_terra_68, turns 82 to 105: eight follows in a row ended without a frame, because nothing ran.
    game = _Escort()
    game.cur["fade_lock"] = 1
    lifted = game.step

    def step(tf, kind):
        obs = lifted(tf, kind)
        obs["fade_lock"] = int(len(game.sent) < 6)
        return obs

    game.step = step
    assert skills.follow(game, "00000234")["outcome"] == "followed"
    stuck = _Escort(change={"fade_lock": 1})
    stuck.cur["fade_lock"] = 1
    result = skills.follow(stuck, "00000234")
    assert result["outcome"] == "invalid_sample" and 0 < result["frames"] <= skills.FADE_WAITS


@pytest.mark.parametrize("case", ["door", "nearby", "lost", "swimming", "picked", "actor"])
def test_outdoor_door_keeps_its_remaining_path_when_the_last_corner_is_close(monkeypatch, case):
    ref = "00000234"
    door = dict(ref=ref, ft=24, pos=[0, 600, 105])
    first = [0, 160, 0] if case == "nearby" else [0, 0, 0]
    s = _Session(_fish_obs(mode=1, pos=first, nearby=[door]))
    s.new_game = True
    s.names_index = SimpleNamespace(load_doors={ref}, door_approach={ref: [0, 520, 0, 0]})
    if case == "actor":
        s.names_index = None
        door.update(ft=35, dead=0, hostile=0)
    bearings = []
    plans = []

    def route(start, goal, **options):
        plans.append(goal)
        return [[0, 160, 0], [250, 160, 0], [250, 520, 0], goal]

    def step(tf, kind):
        obs = _Session.step(s, tf, kind)
        obs["pos"] = [0, 160, 0]
        if case == "swimming":
            obs["body"] = {"swimming": 1}
        if case == "actor":
            obs["nearby"] = [{**door, "pos": [0, 540, 0]}]
        if case == "picked":
            obs["target"] = {"ref": ref}
        if case == "lost" or len(s.sent) >= 2:
            obs["nearby"] = []
        return obs

    walk = skills.walk_step

    def observe(seq, bearing, pitch):
        bearings.append(round(bearing))
        return walk(seq, bearing, pitch)

    s.step = step
    s.nav = SimpleNamespace(route=route)
    monkeypatch.setattr(skills, "walk_step", observe)
    result = skills._go_to(s, ref)  # one walk of a trip
    if case == "picked":
        assert result["outcome"] == "arrived" and bearings == [0]
    elif case == "lost":
        assert result["outcome"] == "lost" and bearings == [0]
    elif case == "door":
        assert bearings == [0, 90] and plans == [[0, 520, 0]]
    else:
        assert bearings == [0, 0]
        if case == "nearby":
            assert not plans


def test_go_to_marker_already_here_lets_time_pass() -> None:
    sess = _Session(_fish_obs())
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "already_here"
    assert [k for k, _ in sess.sent] == ["idle"]
    assert (
        sess.sent[0][1].frames == skills.ARRIVED_IDLE_FRAMES and out["frames"] == skills.ARRIVED_IDLE_FRAMES
    )


def test_go_to_marker_gone_and_out_of_range_index() -> None:
    assert skills.go_to_marker(_Session(_fish_obs(markers=[])), 0)["outcome"] == "marker_gone"
    assert skills.go_to_marker(_Session(_fish_obs()), 3)["outcome"] == "marker_gone"


def test_aim_pitch_lower_for_creatures_than_people() -> None:
    obs = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
    person = skills.aim_pitch_deg(obs, {"type": "NPC_", "pos": [100.0, 0.0, 0.0]}, 100.0)
    fish = skills.aim_pitch_deg(obs, {"type": "CREA", "pos": [100.0, 0.0, 0.0]}, 100.0)
    assert 0 < person < fish  # both below the eye; the fish further down


@pytest.mark.parametrize(("form", "side"), [(21, -1), (27, 1)])
def test_nearby_narrow_item_uses_the_visible_face_and_confirms_its_identity(monkeypatch, form, side):
    # A roughly six-unit-wide object among neighbors. Its visible edge is
    # closer than the item's reference origin. The larger yaw sweep misses it.
    obs = dict(
        pos=[0, 0, 0], rot=[0, 0], mode=1, nearby=[dict(ref="10", ft=form, pos=[0, 44, 53])],
    )
    monkeypatch.setattr(P, "compile_action", lambda action, seq: action)
    calls = []

    def step(action, phase):
        calls.append(action)
        pitch, yaw = obs["rot"]
        pitch += math.radians(action["pitch_deg"])
        yaw += math.radians(action["yaw_deg"])
        obs["rot"] = [pitch, yaw]
        x, z = math.tan(yaw) * 36, skills.EYE_HEIGHT - math.tan(pitch) * 36
        hit = 1 <= x * side <= 5 and 48 <= z <= 58
        obs["target"] = dict(ref="10" if hit else "11")
        return obs

    s = SimpleNamespace(seq=1, new_game=True, step=step)
    result = skills._aim(s, "00000010", obs, 0, 0, lambda outcome, **kw: outcome)
    assert result == "arrived"
    assert len(calls) <= 6 and all(action["type"] == "look" for action in calls)


class _Floor:
    """A nav grid double: floor nodes every 20 units at z 2280 over the given xy boxes."""

    def __init__(self, boxes):
        self.pts = [
            (float(x), float(y), 2280.0)
            for x0, y0, x1, y1 in boxes for x in range(x0, x1 + 1, 20) for y in range(y0, y1 + 1, 20)
        ]

    def near(self, x, y, r):
        out = [(math.hypot(p[0] - x, p[1] - y), i) for i, p in enumerate(self.pts)]
        return sorted(o for o in out if o[0] <= r)


@pytest.mark.parametrize(("interrupted", "start_x", "hit_at"), [
    (False, 209.0, None), (True, 209.0, None), (False, 150.0, None), (False, 209.0, 2),
])
def test_tall_door_face_is_found_out_along_its_own_axis(monkeypatch, interrupted, start_x, hit_at):
    # sig_p37: Citadel Hall Door 00085F69, pivot (240, 608, 2528), rot_z -90 deg. Its panel was only
    # pickable from 64-185 units out on local +x (world north). The player stood under the pivot.
    monkeypatch.setattr(P, "compile_action", lambda action, seq: action)
    door = dict(ref="0x00085F69", ft=24, pos=[240.0, 608.0, 2528.0])
    # start_x 150 is 90 units off the axis, outside the door's pick band; hit_at: a blow lands on that step.
    obs = dict(pos=[start_x, 559.0, 2280.0], rot=[0.0, math.radians(214.0)], mode=1, cell_id="0x00085E4F",
               nearby=[door], target=None, hp=176.0)
    sent = []

    def step(action, phase):
        sent.append(action)
        o = dict(obs)
        pitch, yaw = o["rot"]
        stopped = interrupted and action["type"] == "look" and len(sent) == 1
        if action["type"] == "look":
            # Interrupted: an unrelated corpse crosses the crosshair halfway through the first turn.
            share = 0.5 if stopped else 1.0
            yaw += math.radians(action["yaw_deg"] * share)
            pitch += math.radians(action["pitch_deg"] * share)
        else:  # never walk on a stale heading
            assert abs(math.degrees(math.atan2(math.sin(yaw), math.cos(yaw)))) < 45.0
            o["pos"] = [o["pos"][0] + 30 * math.sin(yaw), o["pos"][1] + 30 * math.cos(yaw), 2280.0]
        o["rot"] = [pitch, yaw]
        lx, ly = o["pos"][1] - 608.0, 240.0 - o["pos"][0]
        facing_north = math.cos(yaw) > 0.9
        o["target"] = dict(ref="0x00085F69") if facing_north and 64 <= lx <= 185 and abs(ly) < 60 else None
        if stopped:
            o["target"], o["stop_reason"] = dict(ref="0x0006BC4E"), "target_changed"
        if len(sent) == hit_at:
            o["hp"] = 150.0
        obs.update(o)
        return dict(obs)

    grid = _Floor([(140, 400, 340, 1000)])  # a corridor running north-south through the pivot
    index = SimpleNamespace(door_rot={"00085F69": -1.5708})
    s = SimpleNamespace(seq=1, step=step, nav=grid, names_index=index)
    axes = skills.door_axes(grid, door["pos"], 2280.0, -1.5708)
    # North first: the same floor runs both ways along local x.
    assert [tuple(round(v) for v in u) for u in axes] == [(0, 1), (0, -1)]
    out, steps, _, halt = skills._probe_door_face(s, "00085F69", dict(obs), door, -1.5708)
    if hit_at:
        assert halt == "hp_drop" and len(sent) == hit_at  # nothing is sent after the blow
        return
    assert halt is None and skills._target_ref(out) == "00085F69" and steps < 16
    looks = 2 if interrupted else 1
    assert all(a["type"] == "look" for a in sent[:looks]) and sent[looks]["type"] == "move"


class _GateSession(_Session):
    """A shut gate 100 units north blocks the walk north until it is activated with the crosshair on it.
    A load door stands next to it: it must never be the one activated."""

    GATE, LOAD = "00095BF2", "00031571"

    def __init__(self) -> None:
        from types import SimpleNamespace

        super().__init__(
            _fish_obs(
                pos=[0.0, 0.0, 0.0],
                mode=1,
                markers=[{"target": "0x0000A0D1", "door": "0x00000000", "pos": [0.0, 1500.0, 0.0]}],
                nearby=[
                    {"ref": "0x" + self.GATE, "ft": 24, "pos": [0.0, 100.0, 0.0]},
                    {"ref": "0x" + self.LOAD, "ft": 24, "pos": [60.0, 120.0, 0.0]},
                ],
            )
        )
        self.names_index = SimpleNamespace(load_doors={self.LOAD})
        self.open = False
        self.activated: list[str | None] = []

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        obs = super().step(tf, kind)
        if kind in ("aim", "sweep"):
            obs["target"] = {"ref": "0x" + self.GATE}
        if kind == "open_gate":
            self.activated.append((obs.get("target") or {}).get("ref"))
            self.open = True
            obs.pop("target", None)
        if kind in ("walk", "detour") and self.open:
            obs["pos"] = [obs["pos"][0], obs["pos"][1] + 40.0, 0.0]
        self.cur = obs
        return obs


def test_go_to_marker_opens_a_blocking_gate_never_a_load_door() -> None:
    sess = _GateSession()
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "arrived"
    assert sess.activated == ["0x" + _GateSession.GATE]
    assert out["gates"] == [{"ref": _GateSession.GATE, "outcome": "opened"}]
    assert "detour" not in [k for k, _ in sess.sent]  # opened the gate before trying to go round


def test_go_to_marker_behind_a_door_stops_at_the_door() -> None:
    # X3_bot6: the marker (Aelwin, indoors) sat on his house door; `already_here` repeated for 40 turns.
    door = "00031571"

    class S(_Session):
        def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
            obs = super().step(tf, kind)
            if kind == "walk":
                obs["pos"] = [0.0, obs["pos"][1] + 40.0, 0.0]
            if kind in ("aim", "sweep"):
                obs["target"] = {"ref": "0x" + door}
            self.cur = obs
            return obs

    sess = S(
        _fish_obs(
            pos=[0.0, 0.0, 0.0],
            mode=1,
            markers=[{"target": "0x0000A0D1", "door": "0x" + door, "pos": [0.0, 250.0, 0.0]}],
            nearby=[{"ref": "0x" + door, "ft": 24, "pos": [0.0, 250.0, 0.0]}],
        )
    )
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "at_door" and out["door"] == door
    assert "idle" not in [k for k, _ in sess.sent]  # no 3 s wait at a door marker


def test_go_to_marker_behind_a_door_walks_to_its_approach_point() -> None:
    # X3_bot8/9: aiming at the door (inside the wall) led round the back of the house. The goal is the spot
    # the game puts a player coming out (the paired door's XTEL): reached, the skill turns to the door.
    door = "00031571"
    appr = [300.0, 1900.0, 0.0]

    class S(_Session):
        reached = False

        def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
            obs = super().step(tf, kind)
            if kind == "walk":
                # Toward the approach point only (a wall stands between any other line and the door); from
                # there, on to the door, whose crosshair pick works within 150 units.
                x, y, _ = obs["pos"]
                self.reached = self.reached or math.hypot(appr[0] - x, appr[1] - y) < 1.0
                tx, ty = (0.0, 2000.0) if self.reached else (appr[0], appr[1])
                dx, dy = tx - x, ty - y
                k = min(1.0, 60.0 / max(1e-6, math.hypot(dx, dy)))
                obs["pos"] = [x + dx * k, y + dy * k, 0.0]
            if math.hypot(obs["pos"][0], obs["pos"][1] - 2000.0) <= 150:
                obs["target"] = {"ref": "0x" + door}
            self.cur = obs
            return obs

    sess = S(
        _fish_obs(
            pos=[0.0, 0.0, 0.0],
            mode=1,
            markers=[{"target": "0x0000A0D1", "door": "0x" + door, "pos": [0.0, 2000.0, 0.0]}],
            nearby=[{"ref": "0x" + door, "ft": 24, "pos": [0.0, 2000.0, 0.0]}],
        )
    )
    sess.names_index = SimpleNamespace(load_doors={door}, door_approach={door: [*appr, 3.1]})
    goals: list[list[float]] = []

    class Nav:  # records what the walk plans for
        def route(self, start: list[float], goal: list[float], **_k: Any) -> list[list[float]]:
            goals.append(list(goal))
            return [list(goal)]

    sess.nav = Nav()
    assert skills.door_approach(sess, door) == appr and skills.door_approach(sess, "00000001") is None
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "at_door" and out["door"] == door, out
    assert goals and all(g == appr for g in goals), goals  # never the door's own position


def test_go_fish_bot_activates_the_door_after_at_door() -> None:
    bot = _GoFishBot()
    obs = {
        "mode": "game",
        "quest": {"name": "Go Fish"},
        "inventory": {"Rumare Slaughterfish Scales": 12},
        "target": {"ref": "00031571", "type": "DOOR", "name": "Door to Weye"},
        "last": {"action": "go_to", "marker": 0, "result": {"outcome": "at_door", "door": "00031571"}},
        "compass": [{"marker": 0, "through_door": True}],
    }
    assert bot.reply(obs)["action"] == {"type": "activate"}


def test_no_gate_opened_without_the_door_index() -> None:
    sess = _GateSession()
    sess.names_index = None  # cannot tell a gate from a load door: open nothing
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "stuck" and sess.activated == [] and "gates" not in out


# ---- go_fish control bot ----


def _menu(kind: str, *labels: str) -> dict[str, Any]:
    return {"kind": kind, "text": [], "options": [{"i": i, "label": lab} for i, lab in enumerate(labels)]}


def test_click_history_remembers_the_visible_label_from_that_menu_only() -> None:
    def summary(menu, outcome="clicked", action="menu_select"):
        last = dict(action=action, option=1, result=dict(outcome=outcome))
        V3.annotate_click(last, menu)
        return last.get("clicked_label")

    choices = _menu("dialogue", "Rumors", "Persuasion")
    assert summary(choices) == "Persuasion"
    assert summary(_menu("persuasion", "Bribe", "Done")) == "Done"
    assert summary(_menu("book", "Exit")) is None
    assert summary(choices, "blocked") is None
    assert summary(choices, action="travel") is None
    choices["options"].append({"i": 1, "label": "Duplicate"})
    assert summary(choices) is None


def test_go_fish_bot_accepts_then_activates_the_quest_in_the_journal() -> None:
    bot = _GoFishBot()
    tutorial = {"name": "Tutorial", "journal": "..."}
    door = {"ref": "00031412", "type": "DOOR", "name": "Door to Weye", "dist": 300}
    inside = {"mode": "game", "interior": True, "quest": tutorial, "nearby": [door], "target": None}
    assert bot.reply(inside)["action"] == {"type": "go_to", "ref": "00031412"}
    assert bot.reply({**inside, "target": door})["action"] == {"type": "activate"}
    aelwin = {"ref": "00185FE1", "type": "NPC_", "name": "Aelwin Merowald", "dist": 40}
    outside = {"mode": "game", "interior": False, "quest": tutorial, "nearby": [aelwin], "target": aelwin}
    assert bot.reply(outside)["action"] == {"type": "activate"}
    talk = {
        "mode": "menu",
        "quest": tutorial,
        "menu": _menu("dialogue", "How can I help?", "[Laugh in his face]"),
    }
    assert bot.reply(talk)["action"] == {"type": "menu_select", "option": 0}
    talk2 = {**talk, "menu": _menu("dialogue", "I have to go...", "About those scales...")}
    assert bot.reply(talk2)["action"] == {"type": "menu_select", "option": 1}
    assert bot.accepted
    assert bot.reply({**outside, "target": None})["action"] == {"type": "press", "key": "map"}
    tabs = (
        "Local map tab",
        "World map tab",
        "Active quest tab",
        "Current quests tab",
        "Completed quests tab",
    )
    m = {"mode": "menu", "quest": tutorial, "menu": _menu("map", *tabs)}
    assert bot.reply(m)["action"] == {"type": "menu_select", "option": 3}
    m2 = {**m, "menu": _menu("map", "Go Fish", "Tutorial", *tabs)}
    assert bot.reply(m2)["action"] == {"type": "menu_select", "option": 0}
    m3 = {**m2, "quest": {"name": "Go Fish", "journal": "..."}}
    assert bot.reply(m3)["action"] == {"type": "press", "key": "tab"}


def test_go_fish_bot_hunts_loots_and_hands_in() -> None:
    bot = _GoFishBot()
    q = {"name": "Go Fish", "journal": "..."}
    fish = {
        "ref": "FF0008FD",
        "type": "CREA",
        "name": "Rumare Slaughterfish Spawn",
        "dist": 400,
        "hostile": False,
    }
    base = {"mode": "game", "quest": q, "inventory": {"Rumare Slaughterfish Scales": 3}, "target": None}
    assert bot.reply({**base, "compass": [{"marker": 0}]})["action"] == {"type": "go_to", "marker": 0}
    assert bot.reply({**base, "nearby": [fish]})["action"] == {"type": "attack", "ref": "FF0008FD"}
    dead = {**fish, "dead": True}
    assert bot.reply({**base, "nearby": [dead]})["action"] == {"type": "go_to", "ref": "FF0008FD"}
    assert bot.reply({**base, "nearby": [dead], "target": dead})["action"] == {"type": "activate"}
    loot = {
        **base,
        "mode": "menu",
        "menu": _menu("container", "Ingredients", "Rumare Slaughterfish Scales", "Take All"),
    }
    assert bot.reply(loot)["action"] == {"type": "menu_select", "option": 2}
    assert bot.reply({**base, "nearby": [dead]})["action"]["type"] == "wait"  # looted: not again
    assert bot.reply({**base, "body": {"breath_pct": 20}})["action"] == {"type": "surface"}
    aelwin = {"ref": "00185FE1", "type": "NPC_", "name": "Aelwin Merowald", "dist": 300}
    full = {**base, "inventory": {"Rumare Slaughterfish Scales": 12}, "nearby": [aelwin]}
    assert bot.reply(full)["action"] == {"type": "go_to", "ref": "00185FE1"}
    talk = {**full, "mode": "menu", "menu": _menu("dialogue", "About those scales...")}
    assert bot.reply(talk)["action"] == {"type": "menu_select", "option": 0}
    won = {**full, "inventory": {"Rumare Slaughterfish Scales": 0, "Jewel of the Rumare": 1}}
    assert bot.reply(won)["action"]["type"] == "done"


def test_go_fish_bot_retries_a_skipped_fish_when_idle_at_the_marker() -> None:
    # X3_bot5: three attack timeouts skipped the marker's own fish; the bot then waited by it for 40 turns.
    bot = _GoFishBot()
    fish = {"ref": "FF00090D", "type": "CREA", "name": "Rumare Slaughterfish Spawn", "dist": 700}
    base = {
        "mode": "game",
        "quest": {"name": "Go Fish"},
        "inventory": {"Rumare Slaughterfish Scales": 3},
        "nearby": [fish],
        "compass": [{"marker": 0}],
    }
    timeout = {"action": "attack", "ref": "FF00090D", "result": {"outcome": "timeout"}}
    for _ in range(3):
        bot.reply({**base, "last": timeout})
    idle = {"action": "go_to", "marker": 0, "result": {"outcome": "already_here"}}
    assert bot.reply({**base, "last": idle})["action"] == {"type": "go_to", "marker": 0}  # skipped
    assert bot.reply({**base, "last": idle})["action"] == {"type": "attack", "ref": "FF00090D"}  # again


def test_go_to_marker_already_here_surfaces_before_waiting() -> None:
    sess = _Session(_fish_obs(mode=1, body={"underwater": 1, "swimming": 1, "breath": 5.0}))
    real_step = sess.step

    def step(tf: P.TurnFile, kind: str) -> dict[str, Any]:
        obs = real_step(tf, kind)
        if kind == "surface":  # one stroke up brings the head out
            obs["body"] = {"underwater": 0, "swimming": 1}
        return obs

    sess.step = step  # type: ignore[method-assign]
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "already_here"
    assert [k for k, _ in sess.sent] == ["surface", "idle"]


def test_interrupted_ascent_does_not_idle_underwater():
    sess = _Session(_fish_obs(mode=1, body={"underwater": 1, "swimming": 1, "breath": 5.0}))
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "ceiling"  # she does not rise in this double
    assert {k for k, _ in sess.sent} == {"surface"}


# ---- judge ----


def _jt(turn: int, done: list[int], scales: int, ring: int, actor: str = "model") -> dict[str, Any]:
    watch = {"q00185FEE": {"stage": max(done or [0]), "done": done}, "i00185FE2": scales, "i000C89CB": ring}
    return {"turn": turn, "actor": actor, "after": {"watch": watch}}


def test_judge_go_fish_gates() -> None:
    from vibqa.play.judge import judge_go_fish, load_goal

    goal = load_goal("go_fish")
    turns = [_jt(1, [], 0, 0), _jt(2, [10], 0, 0), _jt(3, [10, 15], 1, 0), _jt(9, [10, 15, 90, 100], 0, 1)]
    v = judge_go_fish(turns, goal, forced_stop=False)
    assert v["verdict"] == "passed", v
    assert (v["checks"]["accept_turn"], v["checks"]["first_scale_turn"], v["checks"]["complete_turn"]) == (
        2,
        3,
        9,
    )
    assert v["checks"]["max_scales"] == 1
    part = judge_go_fish(turns[:3], goal, forced_stop=False)
    assert part["verdict"] == "failed" and part["checks"]["gate"] == "R3"
    human = judge_go_fish(
        [*turns[:3], _jt(9, [10, 15, 90, 100], 0, 1, actor="human")], goal, forced_stop=False
    )
    assert human["verdict"] == "failed" and any("human" in r for r in human["reasons"])


def test_attack_goes_round_when_blocked_closing_in() -> None:
    fish = {"ref": "0xFF00090D", "base": "0x00068826", "ft": 36, "pos": [0.0, 300.0, -10.0], "dead": 0}
    obs = _fish_obs(nearby=[fish], body={"weapon_out": 1, "swimming": 1}, markers=[])
    sess = _Session(obs)  # nothing moves: the player is blocked
    out = skills.attack(sess, "FF00090D")
    kinds = [k for k, _ in sess.sent]
    assert "detour" in kinds and kinds.index("detour") > kinds.index("close_in")
    assert out["outcome"] in ("timeout", "stuck") and out["swings"] == 0


def test_edge_aim_keeps_to_the_route_edge() -> None:
    a, b = [0.0, 0.0, 0.0], [1000.0, 0.0, 0.0]
    # Pushed 200 units off the edge at x=300: aim back onto it, ahead, not straight at its far node.
    assert [round(v, 6) for v in skills.edge_aim([300.0, 200.0, 0.0], a, b)] == [450.0, 0.0, 0.0]
    assert skills.edge_aim([990.0, 5.0, 0.0], a, b) == b  # clipped to the node
    assert skills.edge_aim([5.0, 5.0, 0.0], a, a) == a


def test_go_to_marker_sees_sliding_along_a_fence_as_blocked() -> None:
    # X3_bot8: one slide ran 52 steps at 5-10 units a step, unseen by "20 units over 5 steps".
    class S(_Session):
        n = 0

        def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
            obs = super().step(tf, kind)
            if kind == "walk":
                self.n += 1
                v = 28.0 if self.n <= 6 else 7.0  # free, then along the fence
                obs["pos"] = [obs["pos"][0], obs["pos"][1] + v, 0.0]
            self.cur = obs
            return obs

    far = [{"target": "0x0000A0D1", "pos": [0.0, 5000.0, 0.0]}]
    sess = S(_fish_obs(pos=[0.0, 0.0, 0.0], mode=1, markers=far))
    sess.names_index = SimpleNamespace(load_doors=set(), door_approach={})
    skills.go_to_marker(sess, 0)
    kinds = [k for k, _ in sess.sent]
    assert "detour" in kinds and kinds.index("detour") <= 6 + skills.SLOW_STEPS + 1, kinds[:15]


def test_route_prices_a_land_leg_off_the_graph_high() -> None:
    # A path goes round a house; the goal (a door's landing spot) is 100 units off its end, 1000 straight
    # through the house. Priced 2x, the straight leg wins (2000 < 3500); priced 6x, the path (3900 < 6000).
    pts = [(0.0, 0.0, 0.0), (1200.0, 0.0, 0.0), (1200.0, 1000.0, 0.0), (100.0, 1000.0, 0.0)]
    g = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2]])
    start, goal = [0.0, 0.0, 0.0], [0.0, 1000.0, 0.0]
    assert g.route(start, goal, off_factor=2.0) == [goal]  # straight from the start
    assert g.route(start, goal, off_factor=6.0) == [[*p] for p in pts] + [goal]


def test_attack_goes_round_when_swings_cannot_land() -> None:
    # X3_walk_full1: a fish 116 units away (in reach) behind a rock; 90 turns of swings hit the rock.
    fish = {"ref": "0xFF00090D", "base": "0x00068826", "ft": 36, "pos": [0.0, 110.0, -48.0], "hp": 24.6}
    sess = _Session(
        _fish_obs(pos=[0.0, 0.0, -91.0], mode=1, nearby=[fish], body={"weapon_out": 1, "breath": 13.0})
    )
    skills.attack(sess, "FF00090D")
    kinds = [k for k, _ in sess.sent]
    assert "detour" in kinds and kinds.index("detour") <= skills.FUTILE_SWINGS + 1, kinds[:12]


def test_go_fish_bot_stops_forgiving_a_fish_it_cannot_reach() -> None:
    # X3_walk_full1: attack (timeout) x3, go_to marker (already_here) x2, forgiven, again, for 90 turns.
    bot = _GoFishBot()
    fish = {"ref": "FF00090D", "type": "CREA", "name": "Slaughterfish", "dist": 120, "hostile": 0}
    obs: dict[str, Any] = {
        "mode": "game",
        "quest": {"name": "Go Fish"},
        "inventory": {"Rumare Slaughterfish Scales": 11},
        "nearby": [fish],
        "compass": [{"marker": 0}],
    }
    attacks = 0
    for _ in range(60):
        act = bot.reply(obs)["action"]
        if act["type"] == "attack":
            attacks += 1
            res = {"action": "attack", "ref": act["ref"], "result": {"outcome": "timeout"}}
        elif act["type"] == "go_to":
            res = {"action": "go_to", "marker": 0, "result": {"outcome": "already_here"}}
        else:
            res = {"action": act["type"], "result": {"outcome": "completed"}}
        obs = {**obs, "last": res}
    assert 3 < attacks <= 9, attacks  # 3 tries, then 2 second chances of 3


def test_engagement_fights_a_lone_foe_and_separates_a_group():
    from vibqa.play import danger

    foe = {"ref": "FF000DC6", "name": "Bandit Hedge Wizard", "hostile": True, "dead": False,
           "dist": 433, "health_pct": 100}
    view = {"hp": 106.0, "max_hp": 126.0, "nearby": [foe]}
    one = danger.engagement(view)
    assert one["hostiles"] == 1 and "attack" in one["advice"] and one["nearest"]["ref"] == "FF000DC6"
    group = danger.engagement(dict(view, nearby=[foe, dict(foe, ref="B", dist=900)]))
    assert "Several" in group["advice"]
    assert "Low HP" in danger.engagement(dict(view, hp=40.0))["advice"]
    assert danger.engagement(dict(view, nearby=[dict(foe, dist=3000)])) is None
    assert danger.engagement(dict(view, nearby=[dict(foe, dead=True)])) is None


def test_travel_takes_an_option_or_a_name():
    def check(action, **more):
        return V3.validate_reply_v3({"action": {"type": "travel", **action}, "why": "x", "note": ""}, **{
            "clean": True, "n_results": 2, **more})["action"]

    assert check({"option": 1}) == {"type": "travel", "option": 1}
    assert check({"query": " Rasheda "}, n_results=0) == {"type": "travel", "query": "Rasheda"}
    for bad in ({}, {"option": 0, "query": "Rasheda"}, {"query": " "}):
        with pytest.raises(P.ActionError):
            check(bad)
    with pytest.raises(P.ActionError):
        check({"query": "Rasheda"}, menu_kind="dialogue")
    with pytest.raises(P.ActionError):
        check({"query": "Rasheda"}, clean=False)


def test_with_water_breathing_her_depth_says_that_she_is_under_water() -> None:
    # life_01_040: at the floor of a flooded tunnel, 550 deep, with full air, she was steered like a swimmer
    # on the surface, and `surface` answered "not_underwater" (AI-494).
    from vibqa.play import world

    cells = {0x704CF: world._Cell("Courage", None, None, 7552.0), 1: world._Cell("Bay", 60, (0, 0)),
             2: world._Cell("Inn", None, None)}
    index = world.World(cells, {}, [])
    assert [index.water(c) for c in ("0x000704CF", "00000001", "00000002", None)] == [7552.0, 0.0, None, None]
    s = SimpleNamespace(breath_max=34.0, world=index)
    for z, swimming, under in ((7000.0, 1, True), (7453.0, 1, False), (7000.0, 0, False)):
        obs = {"mode": 1, "cell_id": "0x000704CF", "pos": [0.0, 0.0, z],
               "body": {"swimming": swimming, "in_water": swimming, "breath": 34.0}}
        S.PlaySession._derive_body(s, obs)  # type: ignore[arg-type]
        assert skills._submerged(obs) is under and obs["body"]["underwater"] == 0
        view = V3.body_of(obs) or {}
        assert view["underwater"] is under and ("water_breathing" in view) is under
