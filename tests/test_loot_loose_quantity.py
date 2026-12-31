"""Regression tests for loose-stack QuantityMenu (1016) handling in `loot._Search`."""

from __future__ import annotations

from types import SimpleNamespace

from vibqa.play import loot


def _make_session(monkeypatch, *, counts_after: dict[str, int]):
    """Build a minimal fake session whose activate opens a loose-stack QuantityMenu."""
    calls: list[tuple[str, object]] = []
    state = {"mode": 1, "top_menu": 0, "counts": {}, "target": {"base": "0003C82C"}}

    def fake_menu(session):
        if state["mode"] == 2 and state["top_menu"] == 1016:
            return {
                "kind": "quantity",
                "options": [{"i": 0, "label": "Ok"}, {"i": 1, "label": "Cancel"}],
            }
        return {}

    def fake_step(turn, kind):
        calls.append((kind, turn))
        if kind == "loot_pick_up":
            state["mode"] = 2
            state["top_menu"] = 1016
        elif kind == "loot_close":
            # QuantityMenu ignores Tab completely.
            pass
        return {"frames_run": 6}

    def fake_pick(self, i):
        calls.append(("pick", i))
        if state["mode"] == 2 and state["top_menu"] == 1016:
            state["mode"] = 1
            state["top_menu"] = 0
            if i == 0:
                state["counts"] = dict(counts_after)
            return "clicked"
        return "no_option"

    s = SimpleNamespace(
        cur=state,
        seq=1,
        opt=SimpleNamespace(width=640, height=480),
        magic=None,
        step=fake_step,
        name_of=lambda ref, fid: "Dremora Field Arrow" if fid == "0003C82C" else fid,
    )
    monkeypatch.setattr(loot, "_menu", fake_menu)
    monkeypatch.setattr(loot, "belongings_counts", lambda _s: dict(state["counts"]))
    monkeypatch.setattr(loot._Search, "pick", fake_pick)
    monkeypatch.setattr(loot._Search, "menu", lambda self: fake_menu(self.s))
    return s, state, calls


def test_pick_up_loose_stack_clicks_ok_without_tab(monkeypatch):
    s, _, calls = _make_session(monkeypatch, counts_after={"0003C82C": 10})
    got = loot._Search(s).pick_up(keep=True)
    assert got == {"Dremora Field Arrow": 10}
    assert ("pick", 0) in calls
    assert all(kind != "loot_close" for kind, _ in calls)


def test_pick_up_loose_stack_cancel_when_not_keeping(monkeypatch):
    s, state, calls = _make_session(monkeypatch, counts_after={"0003C82C": 10})
    got = loot._Search(s).pick_up(keep=False)
    assert got == {}
    assert state["counts"] == {}
    assert ("pick", 1) in calls
    assert all(kind != "loot_close" for kind, _ in calls)


def test_close_clicks_cancel_on_quantity_menu_instead_of_tab(monkeypatch):
    s, state, calls = _make_session(monkeypatch, counts_after={"0003C82C": 10})
    state["mode"] = 2
    state["top_menu"] = 1016
    closed = loot._Search(s).close()
    assert closed is True
    assert state["mode"] == 1
    assert ("pick", 1) in calls
    assert all(kind != "loot_close" for kind, _ in calls)
