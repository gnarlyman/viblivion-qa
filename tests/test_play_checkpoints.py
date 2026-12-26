"""Save tree (vibqa.play.checkpoints): when a node is due, the quiet gate, the quicksave commit, lineage,
the per-node reload journal and starting a session from a node."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vibqa.config import AppConfig
from vibqa.play import checkpoints as C
from vibqa.play import protocol as P
from vibqa.play import session as S
from vibqa.play.drivers import MockDriver

REPO = Path(__file__).resolve().parents[1]
Q = "q00185FEE"
SAVE = (REPO / "sandbox_config" / "Saves" / "weye.ess").read_bytes()  # a real save: commit parses it


def _obs(done: list[int], **kw: Any) -> dict[str, Any]:
    o = {
        "valid": True,
        "mode": 1,
        "fade_lock": 0,
        "cell_id": "0x00007C06",
        "pos": [1127.0, 55274.0, -145.0],
        "rot": [0.0, 2.98],
        "body": {"in_water": 0, "swimming": 0},
        "nearby": [{"ref": "0x00000014", "hostile": 0, "pos": [1127.0, 55274.0, -145.0]}],
        "watch": {Q: {"stage": 90, "done": done}, "i00185FE2": 12},
    }
    o.update(kw)
    return o


class StubSession:
    """The surface checkpoints.commit and PlaySession._maybe_checkpoint use. F5 writes the quicksave, as
    the game does, after `lag` further turns."""

    def __init__(self, tmp: Path, lag: int = 1, writes: bool = True, torn_for: int = 0) -> None:
        self.id = "SESS"
        self.sandbox = tmp / "sb"
        (self.sandbox / "Saves").mkdir(parents=True)
        self.turn_index = 7
        self.build = {"id": 135, "label": "b", "git_sha": "abc"}
        self.opt = S.PlayOptions(goal="go_fish", senses=3)
        self.cur = _obs([10, 15, 20, 90])
        self.acts: list[dict[str, Any]] = []
        self._lag = -1
        self.lag = lag
        self.writes = writes
        self.torn_for = torn_for  # turns the save sits half written (the game paused mid-write)

    def execute(self, action: dict[str, Any], *, actor: str, phase: str) -> dict[str, Any]:
        assert actor == "harness" and phase == "checkpoint"
        self.acts.append(action)
        self.turn_index += 1
        if action == {"type": "press", "key": "quicksave"}:
            self._lag = self.lag
        qs = self.sandbox / "Saves" / "quicksave.ess"
        if self.writes and self._lag == 0:
            qs.write_bytes(SAVE[: len(SAVE) // 2] if self.torn_for else SAVE)
        elif self.writes and self.torn_for and self._lag == -self.torn_for:
            qs.write_bytes(SAVE)
        self._lag -= 1
        return {}


def test_quicksave_is_a_harness_key_only() -> None:
    assert P.KEY_DIK["quicksave"] == 0x3F and "quicksave" not in P.PRESS_KEYS
    with pytest.raises(P.ActionError):
        P.validate_reply({"action": {"type": "press", "key": "quicksave"}, "why": "x"}, senses=1)


def test_new_stages_and_quiet_gate() -> None:
    old = C.quest_signature(_obs([10, 15, 20]))
    new = C.quest_signature(_obs([10, 15, 20, 90]))
    assert C.new_stages(old, new) == {"00185FEE": [90]}
    assert C.new_stages(new, new) == {}
    assert C.why_not_quiet(_obs([])) is None  # the player itself is listed in nearby: never a threat
    assert C.why_not_quiet(_obs([], mode=0)) == "menu"
    assert C.why_not_quiet(_obs([], body={"in_water": 1})) == "in water"
    mud = {"ref": "0x0001AAAA", "hostile": 1, "dead": 0, "pos": [1500.0, 55274.0, -145.0]}
    assert C.why_not_quiet(_obs([], nearby=[mud])) == "hostile near"
    assert C.why_not_quiet(_obs([], nearby=[{**mud, "dead": 1}])) is None


def test_commit_waits_for_a_fresh_quicksave_and_writes_a_node(tmp_path: Path) -> None:
    s = StubSession(tmp_path, lag=2)
    old = s.sandbox / "Saves" / "quicksave.ess"
    old.write_bytes(b"old")  # an earlier quicksave: not mistaken for the new one
    import os

    os.utime(old, ns=(1, 1))
    root = tmp_path / "ai"
    node = C.commit(s, root, trigger={"stages_done": {"00185FEE": [90]}}, parent="seed:weye_fish.ess")
    assert node["node_id"] == "SESS_t00007" and node["parent"] == "seed:weye_fish.ess"
    assert s.acts[0] == {"type": "press", "key": "quicksave"} and all(a["type"] == "wait" for a in s.acts[1:])
    d = C.nodes_root(root) / node["node_id"]
    assert (d / "save.ess").read_bytes() == SAVE
    on_disk = json.loads((d / "node.json").read_text(encoding="utf-8"))
    assert on_disk["watch"][Q]["done"] == [10, 15, 20, 90] and on_disk["pov"] == "first"
    assert on_disk["save_sha256"] == node["save_sha256"]
    loaded = C.load(root, node["node_id"])
    assert Path(loaded["save"]).is_file()
    C.record_load(root, node["node_id"], {"ok": True, "dist": 0.4}, "NEXT")
    C.record_load(root, node["node_id"], {"ok": False}, "NEXT2")
    (lst,) = C.list_nodes(root, "go_fish")
    assert [x["ok"] for x in lst["loads"]] == [True, False]
    assert C.list_nodes(root, "weye_exit") == []
    assert C.lineage(root, node["node_id"]) == [node["node_id"], "seed:weye_fish.ess"]


def test_commit_gives_up_without_ending_the_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(C, "SAVE_WAIT_S", 0.05)
    s = StubSession(tmp_path, writes=False)
    node = C.commit(s, tmp_path / "ai", trigger={}, parent=None)
    assert node["error"] == "quicksave not written"
    assert not C.nodes_root(tmp_path / "ai").exists()


def test_commit_waits_out_a_half_written_save(tmp_path: Path) -> None:
    # The half-written file holds its size and mtime for 3 waits; only the whole save becomes the node.
    # Before the parse check, the stable half file was taken.
    s = StubSession(tmp_path, lag=1, torn_for=4)
    node = C.commit(s, tmp_path / "ai", trigger={}, parent=None)
    assert "error" not in node, node
    assert (C.nodes_root(tmp_path / "ai") / node["node_id"] / "save.ess").read_bytes() == SAVE


def test_commit_reports_a_save_that_never_completes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(C, "SAVE_WAIT_S", 0.3)
    s = StubSession(tmp_path, lag=1, torn_for=10_000)
    assert C.commit(s, tmp_path / "ai", trigger={}, parent=None)["error"] == "quicksave incomplete"


def _cfg(tmp_path: Path) -> AppConfig:
    return AppConfig(
        repo_root=REPO,
        viblivion_repo=REPO,
        game_dir=tmp_path / "game",
        retail_exe=tmp_path / "r.exe",
        standins_dir=tmp_path / "st",
        artifacts_root=tmp_path / "art",
    )


def _sess(cfg: AppConfig, **opts: Any) -> S.PlaySession:
    return S.PlaySession(
        cfg,
        exe_path=Path("C:/fake/Oblivion64.exe"),
        build={"id": 135},
        driver=MockDriver("noop"),
        options=S.PlayOptions(goal="go_fish", senses=3, **opts),
    )


def test_sample_only_the_live_intended_target_once_and_while_quiet():
    person = dict(ref="0002D06C", type="NPC_", dead=False, hostile=False)
    arrival = dict(
        action=dict(type="go_to", ref=person["ref"]), result={"go_to": {"outcome": "arrived"}},
        model_obs_after=dict(target=person),
    )
    obs = dict(mode=1, hp=100, target=dict(ref="0x0002D06C", form_type=35))
    assert C.interaction_target(arrival, obs, set()) == person["ref"]
    assert C.interaction_target(arrival, obs, {person["ref"]}) is None
    assert C.interaction_target(arrival, obs, {str(i) for i in range(8)}) is None
    for override in (dict(mode=2), dict(fade_lock=True), dict(target={}), dict(hp=0)):
        assert C.interaction_target(arrival, {**obs, **override}, set()) is None
    for change in (dict(hostile=True), dict(dead=None), dict(crime_warning=True), dict(ref="0002D06D")):
        data = {**arrival, "model_obs_after": dict(target={**person, **change})}
        assert C.interaction_target(data, obs, set()) is None
    arrival["action"]["ref"] = "00000011"
    assert C.interaction_target(arrival, obs, set()) is None


def test_ready_bed_milestone_requires_matching_legal_live_pick():
    raw = dict(ref="0x000000AD", form_type=32, base="15")
    obs = dict(mode=1, crime_warning=False, target=raw)
    target = dict(ref="000000AD", type="FURN", name="Bedroll", crime_warning=False)
    rec = dict(
        action=dict(type="travel", option=0), result={"go_to": {"outcome": "arrived"}},
        model_obs_after=dict(target=target),
    )
    ready = {"ready_to_level_up": True, "level": 1}
    assert C.ready_bed(rec, obs, ready) == (1, "000000AD")
    assert C.ready_bed(rec, obs, {}) is None
    assert C.ready_bed(rec, dict(obs, crime_warning=True), ready) is None
    assert C.ready_bed(rec, dict(obs, target={**raw, "ref": "AE"}), ready) is None
    for change in ({"crime_warning": None}, {"name": "Chair"}, {"type": "DOOR"}):
        other = dict(rec, model_obs_after=dict(target={**target, **change}))
        assert C.ready_bed(other, obs, ready) is None
    rec["result"]["go_to"]["outcome"] = "arrived_no_target"
    assert C.ready_bed(rec, obs, ready) is None


def test_book_approach_needs_matching_live_ownership_signals_for_a_read_probe():
    target = dict(ref="000000AD", type="BOOK", crime_warning=False)
    arrival = dict(
        action=dict(type="go_to", ref=target["ref"]), result={"go_to": {"outcome": "arrived"}},
        model_obs_after=dict(target=target),
    )
    obs = dict(mode=1, crime_warning=False, target=dict(ref="AD", form_type=21, base="15"))
    assert C.interaction_target(arrival, obs, set()) == target["ref"]
    for change in (
        dict(crime_warning=True), dict(crime_warning=None), dict(target=dict(ref="AD", form_type=21)),
    ):
        assert C.interaction_target(arrival, {**obs, **change}, set()) is None
    target["crime_warning"] = True
    assert C.interaction_target(arrival, dict(obs, crime_warning=True), set()) == target["ref"]
    assert C.interaction_target(arrival, obs, set()) is None
    target.pop("crime_warning")
    assert C.interaction_target(arrival, obs, set()) is None


@pytest.mark.parametrize("change, wait_count, captured", [
    ({}, 1, True),
    ({"fade_lock": 1}, 4, False),
    ({"target": dict(ref="AC", form_type=21, base="15")}, 1, False),
    ({"cell_id": "BB"}, 1, False),
    ({"crime_warning": True}, 1, False),
    ({"mode": 2}, 1, False),
    ({"hp": 99}, 1, False),
    ({"nearby": [dict(hostile=1, pos=[1127, 55274, -144])]}, 1, False),
])
def test_sample_rechecks_a_fading_item_before_the_next_decision(tmp_path, change, wait_count, captured):
    s = _sess(_cfg(tmp_path), sample_interactions=True)
    target = dict(ref="000000AD", type="BOOK", crime_warning=False)
    rec = dict(action=dict(type="go_to", ref=target["ref"]), result={"go_to": {"outcome": "arrived"}},
               model_obs_after=dict(target=target))
    s.cur = _obs([], hp=100, fade_lock=1, crime_warning=False, target=dict(ref="AD", form_type=21, base="15"))
    waits = []

    def wait(action, *, actor, phase):
        assert actor == "harness" and phase == "settle"
        assert action == {"type": "wait", "ms": 100.0}
        waits.append(action)
        s.cur = {**s.cur, "fade_lock": 0, **change}

    s.execute = wait
    s._honour_control = s._check_wall = lambda: None
    original = s.cur
    for override in ({"crime_warning": True}, {"hp": 0}, {"mode": 2}, {"nearby": [
        dict(hostile=1, pos=[1127, 55274, -144]),
    ]}):
        s.cur = {**original, **override}
        assert s._sample_arrival(rec) is None
    assert not waits
    s.cur = original
    assert s._sample_arrival(rec) == (target["ref"] if captured else None)
    assert len(waits) == wait_count
    assert original["fade_lock"] == 1


@pytest.mark.parametrize("drift, captured", [
    ([0.13, 0.48, 0.55, 0.55], True),
    ([0.13, 0.48, 0.55, 0.56, 0.57, 0.58], False),
    ([0.78, 2.43, 2.48, 2.48], True),
    ([0.78, 2.43, 2.96, 3.31, 3.33, 3.33], True),
    ([0.78, 2.43, 2.96, 3.31, 3.33, 3.34], False),
    ([0.78, 2.90], False),
    ([0.78, 2.43, 4.01], False),
    ([1.01], False),
])
def test_arrival_waits_for_a_stationary_pick_after_a_small_drift(tmp_path, drift, captured):
    s = _sess(_cfg(tmp_path), sample_interactions=True)
    target = dict(ref="000000AD", type="BOOK", crime_warning=False)
    rec = dict(action=dict(type="go_to", ref=target["ref"]), result={"go_to": {"outcome": "arrived"}},
               model_obs_after=dict(target=target))
    s.cur = _obs([], hp=100, fade_lock=1, crime_warning=False, target=dict(ref="AD", form_type=21, base="15"))
    waits = []

    def wait(action, *, actor, phase):
        assert actor == "harness" and phase == "settle" and action["type"] == "wait"
        dist = drift[len(waits)]
        waits.append(action["ms"])
        s.cur = {**s.cur, "fade_lock": 0, "pos": [1127 + dist, 55274.0, -145.0]}

    s.execute = wait
    s._honour_control = s._check_wall = lambda: None
    assert s._sample_arrival(rec) == (target["ref"] if captured else None)
    assert waits == [100.0, *([500.0] * (len(drift) - 1))]


def test_sample_quiet_named_activator_with_live_permission():
    target = dict(ref="000000AD", type="ACTI", name="Study", crime_warning=False)
    rec = dict(action=dict(type="go_to", ref="000000AD"), result={"go_to": {"outcome": "arrived"}},
               model_obs_after=dict(target=target))
    obs = dict(mode=1, crime_warning=False, target=dict(ref="AD", form_type=18, base="15"))
    assert C.interaction_target(rec, obs, set()) == target["ref"]
    for changes in (dict(crime_warning=True), dict(crime_warning=None), dict(mode=2)):
        assert not C.interaction_target(rec, {**obs, **changes}, set())
    target["name"] = ""
    assert not C.interaction_target(rec, obs, set())


def test_sample_uses_the_door_from_the_selected_route_before_movement():
    target = dict(ref="00030968", type="DOOR", leads_to="Anvil")
    arrival = dict(
        action=dict(type="travel", option=0), result={"go_to": {"outcome": "arrived"}},
        model_obs=dict(survey=[dict(i=0, ref="000308D5", via_ref=target["ref"])]),
        model_obs_after=dict(target=target, survey=[]),
    )
    obs = dict(mode=1, target=dict(ref=target["ref"], form_type=24))
    assert C.interaction_target(arrival, obs, set()) == target["ref"]
    arrival["action"]["option"] = 2
    assert C.interaction_target(arrival, obs, set()) is None
    arrival["action"]["option"] = 0
    arrival["result"]["go_to"]["outcome"] = "stuck"
    assert C.interaction_target(arrival, obs, set()) is None


def test_payment_coalesces_to_one_quiet_save_when_leaving_a_shop(tmp_path, monkeypatch):
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess._ck_parent = "source"
    sess._progress_event = "inventory_exchange"
    sess.cur = dict(mode=2, pos=[100, 0, 0], hp=100, nearby=[])
    monkeypatch.setattr(C, "commit", lambda *a, trigger, **kw: {"node_id": "safe", "trigger": trigger})
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "menu"
    sess._ck_event = "dialogue_ended"
    sess._dialogue_pos = [100, 0, 0]
    sess.cur.update(mode=1)
    assert sess._maybe_checkpoint()["trigger"]["event"] == "inventory_exchange"
    assert sess._maybe_checkpoint() is None


def test_confirmed_completion_saves_after_dialogue_without_waiting_for_a_walk(tmp_path, monkeypatch):
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess._ck_event = "dialogue_ended"
    sess._ck_parent = "source"
    sess._dialogue_pos = [100, 0, 0]
    sess.cur = dict(mode=1, pos=[100, 0, 0], hp=100, nearby=[])
    monkeypatch.setattr(C, "commit", lambda *a, trigger, **kw: {"node_id": "safe", "trigger": trigger})
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "still at conversation"
    sess.completed_quests.append("New job")
    sess.cur.update(mode=2)
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "menu"
    sess.cur.update(mode=1)
    assert sess._maybe_checkpoint()["trigger"]["event"] == "quest_completed"
    assert sess._maybe_checkpoint() is None


def test_unwatched_journal_progress_respects_dialogue_and_quiet_save(tmp_path, monkeypatch):
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess.cur = _obs([], pos=[100, 0, 0])
    sess.quest_updates.observe(dict(hud_since=["Quest updated: Another job"]))
    sess._ck_event = "dialogue_ended"
    sess._dialogue_pos = [100, 0, 0]
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "still at conversation"
    sess.cur["pos"] = [800, 0, 0]
    commits = []

    def commit(*args, trigger, **kwargs):
        commits.append(trigger)
        return {"node_id": "N1"}

    monkeypatch.setattr(C, "commit", commit)
    sess._maybe_checkpoint()
    assert len(commits) == 1 and not sess.quest_updates.pending
    sess.quest_updates.observe(dict(hud_since=["Quest added: A new job"]))
    sess._maybe_checkpoint()
    assert commits[-1]["event"] == "journal_update"
    assert sess._maybe_checkpoint() is None and len(commits) == 2


def test_the_journal_is_read_once_after_a_quest_has_moved(tmp_path, monkeypatch):
    """shara_after_017: she asked Maelona, and the next decision went into the journal."""
    from types import SimpleNamespace

    from vibqa.play import quest_log, world_map

    read = []
    monkeypatch.setattr(world_map, "read_quests", lambda session: read.append(1) or {
        "entries": {"another job": "New directions."}})
    sess = _sess(_cfg(tmp_path))
    sess.new_game = sess._entered_world = True
    sess.driver = SimpleNamespace(name="codex-cli")
    sess.quest_catalog = {1: quest_log.Quest("Another job", ((10, "Old directions."),))}
    sess.saved_journal = quest_log.SavedJournal(((1, 10, 0),), 1)
    news, foe = dict(hud_since=["Quest updated: Another job"]), dict(ref="0x100", hostile=1, dead=0, hp=5)
    sess.cur = _obs([], pos=[100, 0, 0])
    sess._read_moved_quests()
    sess.quest_updates.observe(news)
    sess.cur = {**_obs([], pos=[100, 0, 0]), "nearby": [dict(foe, ft=35, pos=[300, 0, 0])]}
    sess._read_moved_quests()
    sess.cur = {**_obs([], pos=[100, 0, 0]), "mode": 2}
    sess._read_moved_quests()
    assert not read  # nothing has moved, then an enemy is near, then she is still in a talk
    sess.cur = _obs([], pos=[100, 0, 0])
    sess._read_moved_quests()
    sess._read_moved_quests()
    assert len(read) == 1 and quest_log.standing(
        sess.quest_catalog, sess.saved_journal, sess.quest_updates.newest, sess.quest_updates) == {
            "name": "Another job", "entry": "New directions."}


def test_pending_journal_reads_the_live_page_and_says_what_to_do_when_it_cannot(tmp_path, monkeypatch):
    from vibqa.play import quest_log, world_map

    page = {"outcome": "map_unavailable", "steps": 2, "frames": 9, "entries": {}}
    monkeypatch.setattr(world_map, "read_quests", lambda session: page)
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess.cur = _obs([], pos=[100, 0, 0])
    sess.quest_catalog = {1: quest_log.Quest("Another job", ((10, "Old directions."),))}
    sess.saved_journal = quest_log.SavedJournal(((1, 10, 0),), 1)
    sess.quest_updates.observe(dict(hud_since=["Quest updated: Another job"]))
    sess._ck_event = "dialogue_ended"
    sess._dialogue_pos = [100, 0, 0]
    consult = sess._skill_for(dict(type="consult", topic="journal", query="Another job"))
    for pos in ([100, 0, 0], [599, 0, 0]):
        sess.cur["pos"] = pos
        assert sess._maybe_checkpoint() is None
        result = consult()
        assert result["outcome"] == "pending_checkpoint" and not result["quests"]
        assert "500" in result["warning"] and "Active quest tab" in result["warning"]
        assert result["frames"] == 9 and result["steps"] == 2  # it tried
    sess.cur["nearby"].append(dict(ref="0x00000100", hostile=1, dead=0, pos=[600, 0, 0]))
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "hostile near"
    assert "500" not in consult()["warning"]
    page.update(outcome="read", entries={"another job": "New directions."})
    result = consult()
    assert result["quests"] == [{"title": "Another job", "entry": "New directions."}]
    assert "warning" not in result and result["frames"] == 9
    assert consult()["frames"] == 0  # once is enough
    sess.quest_updates.saved()
    assert consult()["quests"][0]["entry"] == "Old directions."
    assert "warning" not in consult()


def test_new_potion_refreshes_its_catalog_only_after_a_successful_checkpoint(tmp_path, monkeypatch):
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess.cur = _obs([], possessions=dict(items=[dict(ft=40, id="FF000984", count=1)]))
    refreshed = []

    class Catalog:
        def describe(self, fid):
            return {"name": "Recovered"} if refreshed else {}

        def with_saved_potions(self, path):
            refreshed.append(path)
            return Catalog()

    original = sess.magic = Catalog()
    results = iter([{}, dict(node_id="N1"), dict(node_id="N2")])
    monkeypatch.setattr(C, "commit", lambda *_a, **_k: next(results))
    sess._ck_event = "skill_notice"
    sess._maybe_checkpoint()
    assert sess.magic is original and not refreshed
    for _ in range(2):
        sess._ck_event = "area_changed"
        sess._maybe_checkpoint()
    assert sess.magic is not original
    assert refreshed == [C.nodes_root(S.sessions_root(sess.cfg)) / "N1" / "save.ess"]


def test_door_followers_delay_non_arrival_saves(tmp_path, monkeypatch):
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess._ck_event = "quest_completed"
    sess._ck_parent = "source"
    before = dict(
        mode=1, cflags=1, cell_id="0001D0C8", pos=[0, 0, 0],
        nearby=[dict(ref="FF000991", ft=36, hostile=1, dead=0, pos=[211, 0, 0])],
    )
    sess.cur = dict(before, cell_id="0001D0C7", world_frame=41503, nearby=[], hp=29)
    sess.pursuit.crossed(before, sess.cur, C.QUIET_HOSTILE_RANGE)
    commits = []

    def commit(*args, trigger, **kwargs):
        commits.append(trigger)
        return {"node_id": "safe", "trigger": trigger}

    monkeypatch.setattr(C, "commit", commit)
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "possible pursuit"
    sess.cur.update(world_frame=41626, nearby=before["nearby"])
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "hostile near"
    sess.cur.update(world_frame=41800)
    assert sess._maybe_checkpoint() is None and not commits
    sess.cur.update(nearby=[])
    assert sess._maybe_checkpoint()["node_id"] == "safe" and len(commits) == 1


def test_area_change_saves_when_current_area_is_clear_even_if_a_follower_is_remembered(
    tmp_path, monkeypatch
):
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess._ck_event = "area_changed"
    sess._ck_parent = "source"
    before = dict(
        mode=1, cflags=1, cell_id="0001D0C8", pos=[0, 0, 0],
        nearby=[dict(ref="FF000991", ft=36, hostile=1, dead=0, pos=[211, 0, 0])],
    )
    sess.cur = dict(before, cell_id="0001D0C7", world_frame=41503, nearby=[], hp=29)
    sess.pursuit.crossed(before, sess.cur, C.QUIET_HOSTILE_RANGE)
    commits = []

    def commit(*args, trigger, **kwargs):
        commits.append(trigger)
        return {"node_id": "arrival", "trigger": trigger}

    monkeypatch.setattr(C, "commit", commit)
    # A newly entered area with no hostile currently listed is worth preserving.
    # The old rule let follower memory alone block the save until a chaser showed
    # up in range, losing every deeper-area gain on death.
    assert sess._maybe_checkpoint()["node_id"] == "arrival"
    assert len(commits) == 1
    # A hostile actually listed in the arrival sample still delays the save.
    sess._ck_event = "area_changed"
    sess.cur.update(nearby=before["nearby"])
    assert sess._maybe_checkpoint() is None and sess._ck_wait == "hostile near"
    assert len(commits) == 1


def test_maybe_checkpoint_saves_once_per_new_stage_on_a_quiet_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sess = _sess(_cfg(tmp_path))
    commits: list[dict[str, Any]] = []

    def fake_commit(_s: Any, _root: Path, *, trigger: dict[str, Any], parent: str | None) -> dict[str, Any]:
        n = {"node_id": f"N{len(commits)}", "trigger": trigger, "parent": parent}
        commits.append(n)
        return n

    monkeypatch.setattr(C, "commit", fake_commit)
    sess._ck_sig = C.quest_signature(_obs([10, 15, 20]))
    sess._ck_parent = "seed:weye_fish.ess"
    sess.cur = _obs([10, 15, 20, 90], body={"in_water": 1})  # stage 90 done while still swimming
    assert sess._maybe_checkpoint() is None and not commits
    sess.cur = _obs([10, 15, 20, 90])  # ashore: saved now, noting what deferred it
    node = sess._maybe_checkpoint()
    assert node is not None
    assert node["trigger"] == {"stages_done": {"00185FEE": [90]}, "deferred_by": "in water"}
    assert node["parent"] == "seed:weye_fish.ess"
    assert sess._maybe_checkpoint() is None  # nothing new
    sess.cur = _obs([10, 15, 20, 90, 100])
    assert sess._maybe_checkpoint()["parent"] == "N0"  # a chain: the next node hangs off the last
    assert len(commits) == 2
    off = _sess(_cfg(tmp_path), checkpoints=False)
    off._ck_sig = sess._ck_sig
    off.cur = _obs([10, 15, 20, 90, 100, 110])
    assert off._maybe_checkpoint() is None


def test_session_from_a_node_uses_its_save(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    root = S.sessions_root(cfg)
    d = C.nodes_root(root) / "X_t00042"
    d.mkdir(parents=True)
    (d / "save.ess").write_bytes(b"save")
    (d / "node.json").write_text(
        json.dumps({"node_id": "X_t00042", "parent": "seed:weye_fish.ess", "pov": "first"}), encoding="utf-8"
    )
    sess = _sess(cfg, from_node="X_t00042")
    assert sess.seed_save() == d / "save.ess" and sess._parent_node() == "X_t00042"
    with pytest.raises(ValueError, match="start-seed"):
        _sess(cfg, from_node="X_t00042", start_seed=3)
    with pytest.raises(ValueError, match="no save-tree node"):
        _sess(cfg, from_node="missing")


def _node(root: Path, nid: str, build_id: int, save: bytes = b"save") -> Path:
    import hashlib

    d = C.nodes_root(root) / nid
    d.mkdir(parents=True)
    (d / "save.ess").write_bytes(save)
    sha = hashlib.sha256(save).hexdigest()
    meta = {"node_id": nid, "parent": None, "build": {"id": build_id}, "save_sha256": sha}
    (d / "node.json").write_text(json.dumps(meta), encoding="utf-8")
    return d


def test_node_from_another_build_needs_cross_build(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    root = S.sessions_root(cfg)
    _node(root, "OLD_t00001", build_id=134)
    with pytest.raises(ValueError, match="saved on build 134"):
        _sess(cfg, from_node="OLD_t00001")  # this session is build 135
    assert _sess(cfg, from_node="OLD_t00001", cross_build=True).node["build"]["id"] == 134
    _node(root, "SAME_t00001", build_id=135)
    assert _sess(cfg, from_node="SAME_t00001").node is not None


def test_node_whose_save_changed_is_refused(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    d = _node(S.sessions_root(cfg), "X_t00001", build_id=135)
    (d / "save.ess").write_bytes(b"something else")
    with pytest.raises(ValueError, match="does not match its recorded sha256"):
        _sess(cfg, from_node="X_t00001")


def test_first_obs_check_accepts_an_exterior_save(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An exterior save names the worldspace (0x3C) as the player's cell; the shim reports the exterior
    cell (X3_node1 failed this way, 0.049 units from the saved position)."""
    from types import SimpleNamespace

    ess = SimpleNamespace(
        pc_cell_id=0x3C, pc_pos=(784.665, 60670.652, 767.572), worldspaces=(0, 0x3C, 0x1C31D)
    )
    monkeypatch.setattr(S, "parse_ess", lambda _p: ess)
    sess = _sess(_cfg(tmp_path))
    obs = {"cell_id": "0x00007BE5", "cflags": 18, "pos": [784.68, 60670.65, 767.62], "valid": {}}
    assert sess._first_obs_check(obs)["ok"] is True
    with pytest.raises(S.SessionEnd):  # an interior at the same coordinates is not the save
        sess._first_obs_check({**obs, "cflags": 17})
    with pytest.raises(S.SessionEnd):
        sess._first_obs_check({**obs, "pos": [1784.68, 60670.65, 767.62]})
    # Saved in the middle of a jump: rt_life_35 stood 106 units below by the first look.
    assert sess._first_obs_check({**obs, "pos": [790.0, 60668.0, 661.0]})["ok"] is True
    with pytest.raises(S.SessionEnd):
        sess._first_obs_check({**obs, "pos": [790.0, 60668.0, 900.0]})


def _done(tmp_path, monkeypatch, *looks):
    """A session whose part is done, and what each wait shows it next."""
    sess = _sess(_cfg(tmp_path))
    sess.new_game = True
    sess.cur = dict(mode=5, fade_lock=1, pos=[0, 0, 0], hp=196, nearby=[])
    looks, waits = list(looks), []

    def execute(action, *, actor, phase):
        assert (action["type"], actor, phase) == ("wait", "harness", "settle")
        waits.append(action["ms"])
        if looks:
            sess.cur.update(looks.pop(0))

    monkeypatch.setattr(sess, "execute", execute)
    monkeypatch.setattr(sess, "_honour_control", lambda: None)
    monkeypatch.setattr(sess, "_check_wall", lambda: None)
    monkeypatch.setattr(C, "commit", lambda *a, trigger, **kw: {"node_id": "safe", "trigger": trigger})
    return sess, waits


def test_a_finished_part_waits_out_the_loading_screen_and_is_saved(tmp_path, monkeypatch):
    # AI-411: onward_try_027 closed the gate at Kvatch and ended in the fade, unsaved.
    sess, waits = _done(tmp_path, monkeypatch, {}, dict(mode=1), dict(fade_lock=0))
    node = sess._save_on_goal()
    assert node["node_id"] == "safe" and node["trigger"]["event"] == "goal_completed"
    assert len(waits) == 3


def test_a_finished_part_does_not_wait_for_what_only_she_can_change(tmp_path, monkeypatch):
    enemy = dict(ref="FF000001", hostile=1, pos=[300, 0, 0])
    sess, waits = _done(tmp_path, monkeypatch, dict(mode=1, fade_lock=0, nearby=[enemy]))
    assert sess._save_on_goal() is None and sess._ck_wait == "hostile near" and len(waits) == 1
    sess, waits = _done(tmp_path, monkeypatch, dict(mode=2, fade_lock=0))  # its journal
    assert sess._save_on_goal() is None and sess._ck_wait == "menu" and len(waits) == 1
    sess, waits = _done(tmp_path, monkeypatch, dict(hp=0))
    assert sess._save_on_goal() is None and len(waits) == 1
    sess, waits = _done(tmp_path, monkeypatch)  # the loading screen never ends
    assert sess._save_on_goal() is None and len(waits) == sess.GOAL_WAITS


def test_a_door_is_no_reason_to_save_again_at_once_while_the_game_runs_on(tmp_path, monkeypatch):
    """rt_shara_16 saved at each of 36 doors and stood still for a second each time (AI-606)."""
    sess = _sess(_cfg(tmp_path))
    now = [1000.0]
    monkeypatch.setattr(S.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(C, "commit", lambda *a, trigger, **kw: {"node_id": "safe", "trigger": trigger})
    sess.new_game, sess.opt.real_time, sess._ck_parent = True, True, "source"
    sess.cur = dict(mode=1, pos=[100, 0, 0], hp=100, nearby=[])

    def door():
        sess._ck_event = "area_changed"
        return sess._maybe_checkpoint()

    assert door()
    now[0] += 20
    assert door() is None and sess._ck_wait == "saved a moment ago"
    sess._progress_event = "inventory_exchange"  # there is something to lose
    assert sess._maybe_checkpoint()
    now[0] += C.DOORS_APART_S - 1
    assert door() is None
    now[0] += 1
    assert sess._maybe_checkpoint()["trigger"]["event"] == "area_changed"  # it was only put off
    sess.opt.real_time = False
    assert door()


def test_a_save_that_the_game_refuses_is_given_up_soon_while_it_runs_on(tmp_path, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(C.time, "monotonic", lambda: now.__setitem__(0, now[0] + 0.5) or now[0])
    waits = []
    for real_time in (True, False):
        s = StubSession(tmp_path / str(real_time), writes=False)
        s.opt.real_time = real_time
        assert C.commit(s, tmp_path / "ai", trigger={}, parent=None)["error"] == "quicksave not written"
        waits.append(len(s.acts))
    assert waits[0] < 12 < 30 < waits[1]
