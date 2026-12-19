"""Oblivion quick keys: assign a Magic row while the number key is held, then press to select."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vibqa.play import hotkeys, v3
from vibqa.play import protocol as P


def _reply(action: dict) -> dict:
    return {"action": action, "why": "Bind a spell for quick switching.", "note": "Quick key."}


def test_quick_key_digits_are_exposed_and_map_to_oblivion_dik_codes() -> None:
    assert [P.KEY_DIK[f"quick{i}"] for i in range(1, 9)] == list(range(0x02, 0x0A))
    for i in range(1, 9):
        assert f"quick{i}" in v3.PRESS_KEYS_CLEAN
        assert P.compile_action({"type": "press", "key": f"quick{i}"}, 1).lines[0] == (
            f"0 key_down 0x{P.KEY_DIK[f'quick{i}']:02X}"
        )


def test_bind_hotkey_requires_magic_menu_and_valid_slot() -> None:
    action = {"type": "bind_hotkey", "option": 2, "slot": 1}
    assert v3.validate_reply_v3(
        _reply(action), clean=True, menu_kind="magic", n_options=5
    )["action"] == action
    schema_type = v3.reply_schema_v3(clean=True)["properties"]["action"]["properties"]["type"]
    assert "bind_hotkey" in schema_type["enum"]
    for kwargs, match in (
        ({"menu_kind": None, "n_options": 5}, "requires the Magic menu"),
        ({"menu_kind": "magic", "n_options": 5}, "slot must be"),
    ):
        bad = {**action, "slot": 9} if "slot" in match else action
        with pytest.raises(P.ActionError, match=match):
            v3.validate_reply_v3(_reply(bad), clean=True, **kwargs)
    with pytest.raises(P.ActionError):
        v3.validate_reply_v3(_reply({**action, "option": 9}), clean=True, menu_kind="magic", n_options=5)


class _MenuSession:
    opt = SimpleNamespace(width=640, height=480)

    def __init__(self) -> None:
        self.seq = 10
        self.turns = []
        self.cur = {
            "mode": 2, "cursor": [100, 100],
            "possessions": {"selected_spell": "000A"},
        }

    def step(self, turn, kind):
        self.turns.append((kind, turn))
        self.seq += 1
        # Simulate a successful bind: magic stays open and selected_spell is unchanged.
        return {**self.cur, "frames_run": 60, "mode": 2}


def test_bind_hotkey_holds_the_key_around_the_menu_click(monkeypatch) -> None:
    session = _MenuSession()
    menu = {"kind": "magic", "options": [{"_px": [200, 150], "label": "Flare"}]}
    monkeypatch.setattr(hotkeys.v3, "menu_of", lambda *a, **k: menu)
    result = hotkeys.bind(session, 0, 1)
    assert result["outcome"] == "bind_sent" and result["selected_spell_changed"] is False
    kind, turn = session.turns[0]
    assert kind == "bind_hotkey"
    lines = turn.lines
    assert lines[0] == "0 key_down 0x02" and lines[-1].endswith("key_up 0x02")
    downs = [i for i, line in enumerate(lines) if "mouse_button 0 down" in line]
    ups = [i for i, line in enumerate(lines) if "key_up" in line]
    assert downs and downs[0] < ups[0]
    assert session.cur["possessions"]["selected_spell"] == "000A"


def test_bind_hotkey_reports_when_click_selected_instead_of_binding(monkeypatch) -> None:
    class Selected(_MenuSession):
        def step(self, turn, kind):
            out = super().step(turn, kind)
            self.cur["possessions"]["selected_spell"] = "000B"
            return out

    session = Selected()
    menu = {"kind": "magic", "options": [{"_px": [200, 150], "label": "Flare"}]}
    monkeypatch.setattr(hotkeys.v3, "menu_of", lambda *a, **k: menu)
    result = hotkeys.bind(session, 0, 1)
    assert result["outcome"] == "selected_instead" and result["selected_spell_changed"] is True
    assert "reopen Magic" in result["check"]
