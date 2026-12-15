"""Goal-generic AI play: the data-driven judge (goal `success` block), a session running a goal without the
go_fish / weye_exit private fields, dialogue topics in senses v3, and the venerable_vintage (SQ08) goal and
its scripted control bot. Module attributes are looked up inside each test so that every claim fails on its
own against code without the change."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest

from tests.test_play_session import REPO, FakeGame, _session, env  # noqa: F401
from vibqa.play import drivers as D
from vibqa.play import judge as J
from vibqa.play import session as S
from vibqa.play import v3 as V3

QUEST, WINE, GOLD = "00185FED", "00185DCD", "0000000F"


def _wt(turn: int, done: list[int], wine: int, gold: int, actor: str = "model") -> dict[str, Any]:
    watch = {f"q{QUEST}": {"stage": max(done or [0]), "done": done}, f"i{WINE}": wine, f"i{GOLD}": gold}
    return {"turn": turn, "actor": actor, "before": {"watch": watch}, "after": {"watch": watch}}


# ---- data-driven judge ----


def _two_gate_goal() -> dict[str, Any]:
    """The SQ08 goal with an extra first gate (stage 20), to test that gates latch in order."""
    goal = J.load_goal("venerable_vintage")
    gates = [{"id": "accepted", "quests": {QUEST: [20]}}, *goal["success"]["gates"]]
    return {**goal, "success": {"gates": gates}}


def test_real_goal_passes_from_the_seed_state() -> None:
    # The seed's six bottles already set stage 30 (vib_run_8537); the hand-in sets 100 without stage 20.
    goal = J.load_goal("venerable_vintage")
    turns = [_wt(0, [30], 6, 0), _wt(1, [30], 6, 0), _wt(2, [30, 100], 0, 1000)]
    v = J.judge_success(turns, goal, forced_stop=False)
    assert v["verdict"] == "passed" and v["checks"]["complete_turn"] == 2, v
    assert J.judge_success(turns[:2], goal, forced_stop=False)["verdict"] == "failed"


def test_success_judge_passes_sq08_and_names_gate_turns() -> None:
    goal = _two_gate_goal()
    assert J.judge_for("venerable_vintage", goal) is J.judge_success
    turns = [_wt(0, [], 6, 25), _wt(1, [20], 6, 25), _wt(2, [20], 6, 25), _wt(3, [20, 100], 0, 1025)]
    v = J.judge_success(turns, goal, forced_stop=False)
    assert v["verdict"] == "passed", v
    assert v["checks"]["gate_turns"] == {"accepted": 1, "complete": 3}
    assert v["checks"]["complete_turn"] == 3 and v["checks"]["gate"] == "complete"
    assert v["checks"]["baseline"] == {f"i{GOLD}": 25, f"i{WINE}": 6}


def test_success_judge_controls_fail() -> None:
    goal = _two_gate_goal()
    start, acc = _wt(0, [], 6, 0), _wt(1, [20], 6, 0)
    cases = {
        "stage only, no gold": [start, acc, _wt(2, [20, 100], 0, 0)],
        "gold short": [start, acc, _wt(2, [20, 100], 0, 999)],
        "wine kept": [start, acc, _wt(2, [20, 100], 6, 1000)],
        "accept never seen": [start, _wt(2, [100], 0, 1000)],  # gates latch in order
        "accept only": [start, acc],
    }
    for name, turns in cases.items():
        v = J.judge_success(turns, goal, forced_stop=False)
        assert v["verdict"] == "failed" and v["checks"]["complete_turn"] is None, name
    ok = [start, acc, _wt(2, [20, 100], 0, 1000)]
    assert J.judge_success(ok, goal, forced_stop=True)["verdict"] == "failed"
    human = [start, acc, _wt(2, [20, 100], 0, 1000, actor="human")]
    assert J.judge_success(human, goal, forced_stop=False)["verdict"] == "failed"
    fault = [start, acc, {"turn": 2, "actor": "model", "after": {"watch": {f"q{QUEST}": "fault"}}}]
    assert J.judge_success(fault, goal, forced_stop=False)["checks"]["watch_faults"] == 1


def test_validate_success_rejects_unwatched_and_malformed() -> None:
    goal = _two_gate_goal()
    bad_item = {**goal, "success": {"gates": [{"id": "x", "items": {"00012345": {"min": 1}}}]}}
    with pytest.raises(ValueError, match="watch list"):
        J.validate_success(bad_item)
    with pytest.raises(ValueError, match="bounds"):
        J.validate_success({**goal, "success": {"gates": [{"items": {WINE: {"atleast": 1}}}]}})
    with pytest.raises(ValueError, match="no condition"):
        J.validate_success({**goal, "success": {"gates": [{"id": "empty"}]}})
    assert [g["id"] for g in J.validate_success(goal)] == ["accepted", "complete"]


def test_bespoke_judges_are_still_chosen() -> None:
    for gid in ("weye_exit", "go_fish"):
        g = J.load_goal(gid)
        assert J.judge_for(gid, g) is J.JUDGES[gid]
        # Even with a success block, the bespoke judge wins (their verdicts stay as they were).
        assert J.judge_for(gid, {**g, "success": {"gates": []}}) is J.JUDGES[gid]
    assert J.judge_for("nothing", {"private": {}}) is None


# ---- session ----


def test_preroll_accepts_goal_without_door_ref() -> None:
    priv = J.load_goal("venerable_vintage")["private"]
    assert "door_ref" not in priv
    end = {"mode": 1, "cell_id": "0x000313B2", "target": {"ref": "0x00031412"}}
    assert S.preroll_accepts(end, priv)
    assert not S.preroll_accepts({**end, "cell_id": "0x00031349"}, priv)
    assert not S.preroll_accepts({**end, "mode": 2}, priv)
    # weye_exit still refuses a pre-roll that ends looking at its door.
    wpriv = J.load_goal("weye_exit")["private"]
    assert not S.preroll_accepts(end, wpriv)
    assert S.preroll_accepts({**end, "target": None}, wpriv)


class WineGame(FakeGame):
    """The fake game with the SQ08 watch list: stage 20 after 3 turns, stage 100 and the payment after 6."""

    def _extra_obs(self) -> dict[str, Any]:
        done = [20, 100] if self.seq >= 6 else ([20] if self.seq >= 3 else [])
        paid = self.seq >= 6
        return {
            "watch": {
                f"q{QUEST}": {"stage": max(done or [0]), "done": done},
                f"i{WINE}": 0 if paid else 6,
                f"i{GOLD}": 1000 if paid else 0,
            }
        }


def _wine_session(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch, **opts: Any) -> S.PlaySession:  # noqa: F811
    # The seed save weye_wine.ess is made by hand later; the fake game starts at the weye.ess spawn.
    monkeypatch.setattr(
        S.PlaySession, "seed_save", lambda self: REPO / "sandbox_config" / "Saves" / "weye.ess"
    )
    monkeypatch.setattr("tests.test_play_session.FakeGame", WineGame)
    return _session(env, D.MockDriver("noop"), goal="venerable_vintage", **opts)


def test_session_runs_success_goal_to_complete(
    env: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sess = _wine_session(env, monkeypatch, max_turns=40, start_seed=3)
    res = sess.run()
    assert res["preroll"] and res["preroll"][-1]["accepted"] is True, res
    assert res["stop_reason"] == "complete", res
    assert res["verdict"] == "passed", res
    assert res["judge_checks"]["gate"] == "complete"
    assert not any(t["phase"] == "confirm" for t in sess.turns)  # no outside waits: not an exit goal


def test_session_success_goal_unfinished_is_failed_not_unverified(
    env: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    res = _wine_session(env, monkeypatch, max_turns=2).run()
    assert res["stop_reason"] == "max_turns"
    assert res["verdict"] == "failed" and res["judge_checks"]["complete_turn"] is None


# ---- senses v3 dialogue topics ----


def _tile(i: int, p: int, **kw: Any) -> dict[str, Any]:
    t = {"i": i, "p": p, "v": 1, "x": 100.0, "y": 100.0, "w": 100.0, "h": 30.0}
    t.update(kw)
    return t


def _nerussa_dialogue(speaking: bool = False) -> dict[str, Any]:
    tiles = [
        _tile(0, -1, n="dialog_root"),
        _tile(1, 0, n="dialog_text_layout", tg=1, id=4, a=0, x=0.0, y=0.0, w=800.0, h=900.0),
        _tile(2, 1, n="dialog_text", s="Welcome to the Wawnet Inn. Could I interest you in a room?"),
        _tile(3, 0, n="dialog_speaker", s="Nerussa", y=40.0),
        _tile(4, 0, n="dialog_topics", vt=1 if speaking else 2),
        _tile(5, 4, n="topic", tg=1, id=10, y=300.0),
        _tile(6, 5, s="Wine"),
        _tile(7, 4, n="topic", tg=1, id=10, y=340.0),
        _tile(8, 7, s="Rumors"),
        _tile(9, 4, n="topic", tg=1, id=10, y=380.0),
        _tile(10, 9, s="Shadowbanish Wine"),
        _tile(11, 0, n="dialog_goodbye", tg=1, id=5, y=800.0),
    ]
    return {
        "mode": 2,
        "top_menu": 1009,
        "menu_tiles": tiles,
        "pos": [0.0, 0.0, 0.0],
        "rot": [0.0, 0.0, 0.0],
        "cell_id": "0x00031349",
        "cflags": 1,
    }


def test_dialogue_topics_reach_the_model_and_are_selectable() -> None:
    obs = _nerussa_dialogue()
    out = V3.model_observation_v3(obs, turn=4, world0=0, names={}, last=None, name_of=lambda *_: None)
    menu = out["menu"]
    assert menu["kind"] == "dialogue"
    labels = [o["label"] for o in menu["options"]]
    assert labels == ["Wine", "Rumors", "Shadowbanish Wine", "Goodbye"]
    assert "Nerussa" in menu["text"]
    assert all(set(o) <= {"i", "label", "detail"} for o in menu["options"])  # no pixel positions leak
    n = len(menu["options"])
    ok = V3.validate_reply_v3(
        {"action": {"type": "menu_select", "option": labels.index("Wine")}, "why": "ask"}, n_options=n
    )
    assert ok["action"] == {"type": "menu_select", "option": 0}
    with pytest.raises(Exception, match="not in menu.options"):
        V3.validate_reply_v3({"action": {"type": "menu_select", "option": n}, "why": "x"}, n_options=n)
    # The session's click point for "Wine" is its topic tile's centre.
    full = V3.menu_of(obs)
    assert full is not None and full["options"][0]["_tile"] == 5
    # While she speaks the topic list is hidden: the session clicks her lines away first.
    assert V3.dialogue_speaking(_nerussa_dialogue(speaking=True))


# ---- goal file, seed script, bot ----


def test_venerable_vintage_goal_file() -> None:
    g = J.load_goal("venerable_vintage")
    priv = g["private"]
    assert (priv["quest"], priv["accept_stage"], priv["complete_stage"]) == (QUEST, 20, 100)
    assert (priv["item"], priv["item_needed"], priv["reward"], priv["reward_delta"]) == (WINE, 6, GOLD, 1000)
    assert g["inventory_items"] == {WINE: "Shadowbanish Wine", GOLD: "Gold"}
    assert g["seed_save"] == "weye_wine.ess"
    assert "door_ref" not in priv and "exit_cell" not in priv
    # No private ID or stage number leaks into the goal text the model reads.
    for v in (*priv.values(), *g["inventory_items"]):
        if isinstance(v, str) and len(v) == 8:
            assert v not in g["goal_text"]


def test_seed_script_is_lf_and_indexed_with_its_hash() -> None:
    p = REPO / "scenarios" / "scripts" / "s_play_seed_venerable_vintage.txt"
    raw = p.read_bytes()
    assert b"\r" not in raw
    assert b"player.additem 00185DCD 6" in raw and b"save qa_weye_wine" in raw
    idx = json.loads((REPO / "scenarios" / "index.json").read_text(encoding="utf-8"))
    ent = next(e for e in idx["scenarios"] if e["name"] == "s_play_seed_venerable_vintage")
    assert ent["source_sha256"] == hashlib.sha256(raw).hexdigest()
    last = max(int(ln.split()[0]) for ln in raw.decode().splitlines() if ln[:1].isdigit())
    assert ent["exit_frame"] > last and max(ent["shot_frames"]) < ent["exit_frame"]


def _game_obs(nearby: list[dict[str, Any]], *, interior: bool, target: str | None = None, **kw: Any) -> dict:
    inv = kw.pop("inventory", {"Shadowbanish Wine": 6, "Gold": 0})
    return {
        "mode": "game",
        "interior": interior,
        "nearby": nearby,
        "target": {"ref": target} if target else None,
        "menu": None,
        "inventory": inv,
        **kw,
    }


def _menu_obs(*labels: str, inventory: dict[str, int] | None = None) -> dict[str, Any]:
    return {
        "mode": "menu",
        "menu": {
            "kind": "dialogue",
            "text": [],
            "options": [{"i": i, "label": x} for i, x in enumerate(labels)],
        },
        "inventory": inventory or {"Shadowbanish Wine": 6, "Gold": 0},
    }


def test_wine_bot_walks_the_quest() -> None:
    assert D.MockDriver("venerable_vintage").model == "mock:venerable_vintage"
    bot = D._WineBot()
    house_door = {"ref": "00031412", "type": "DOOR", "name": "Door to Weye", "dist": 300}
    inn_door = {"ref": "00031386", "type": "DOOR", "name": "Door to Wawnet Inn", "dist": 1500}
    out_door = {"ref": "00031383", "type": "DOOR", "name": "Door to Weye", "dist": 100}
    nerussa = {"ref": "000BB9CC", "type": "NPC_", "name": "Nerussa", "dist": 500}
    steps = [
        (_game_obs([house_door], interior=True), {"type": "go_to", "ref": "00031412"}),
        (_game_obs([house_door], interior=True, target="00031412"), {"type": "activate"}),
        (_game_obs([inn_door], interior=False), {"type": "go_to", "ref": "00031386"}),
        (_game_obs([inn_door], interior=False, target="00031386"), {"type": "activate"}),
        (_game_obs([out_door, nerussa], interior=True), {"type": "go_to", "ref": "000BB9CC"}),
        (_game_obs([out_door, nerussa], interior=True, target="000BB9CC"), {"type": "activate"}),
        (_menu_obs("Rumors", "Wine", "Goodbye"), {"type": "menu_select", "option": 1}),
        (_menu_obs("Rumors", "Shadowbanish Wine", "Wine", "Goodbye"), {"type": "menu_select", "option": 2}),
        (
            _menu_obs("Rumors", "Wine", "Goodbye", inventory={"Shadowbanish Wine": 0, "Gold": 1000}),
            {"type": "menu_select", "option": 2},
        ),
        (
            _game_obs([nerussa], interior=True, inventory={"Shadowbanish Wine": 0, "Gold": 1000}),
            {"type": "done", "claim": "Nerussa paid for the six bottles"},
        ),
    ]
    for i, (obs, want) in enumerate(steps):
        got = bot.reply(obs)["action"]
        assert got == want, (i, got)
        assert V3.validate_reply_v3({"action": got, "why": "x"}) is not None


def test_wine_bot_control_without_payment_never_claims_done() -> None:
    bot = D._WineBot()
    nerussa = {"ref": "000BB9CC", "type": "NPC_", "name": "Nerussa", "dist": 500}
    bot.reply(_game_obs([nerussa], interior=True))
    acts = [bot.reply(_menu_obs("Wine", "Goodbye"))["action"] for _ in range(5)]
    assert acts[: bot.MAX_TOPIC_ASKS] == [{"type": "menu_select", "option": 0}] * bot.MAX_TOPIC_ASKS
    assert acts[-1] == {"type": "menu_select", "option": 1}  # Goodbye once the asks run out
    # Gold from elsewhere with the wine still carried is not the reward.
    rich = _game_obs(
        [nerussa], interior=True, target="000BB9CC", inventory={"Shadowbanish Wine": 6, "Gold": 5000}
    )
    assert bot.reply(rich)["action"]["type"] != "done"
