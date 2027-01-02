"""Reload and handover paths exercised without a game, model or live supervisor."""

import json
import os
from types import SimpleNamespace as NS

from vibqa.compare import ess_diff
from vibqa.play import career, checkpoints, cli, goal_board, packing, running, session, vision
from vibqa.play.soak.chapters import ChapterWriter, metadata, read_chapter


def test_only_explicit_kill_reaches_shim(tmp_path):
    box = tmp_path / "mailbox"
    box.mkdir()
    cli.request_stop(tmp_path)
    assert json.loads((tmp_path / "control.jsonl").read_bytes())["cmd"] == "stop"
    assert not (box / "stop").exists()
    cli.request_stop(tmp_path, kill_game=True)
    assert (box / "stop").is_file()


def test_keep_parked_process_and_upgrade_only_changed_supervisor(tmp_path, monkeypatch):
    note = tmp_path / "game.json"
    (tmp_path / "parked.json").touch()
    note.write_text(json.dumps(dict(place=str(tmp_path), pid=17, born=12)))
    monkeypatch.setattr(running, "probe_process", lambda pid: ("alive", 12))
    monkeypatch.setattr(running, "quit_parked", lambda *_a, **_k: 1 / 0)
    assert career.kept_game(tmp_path) == note
    calls = []
    monkeypatch.setattr(os, "execve", lambda *args: calls.append(args))
    old, new = tmp_path / "old", tmp_path / "new"
    for folder in (old, new):
        path = folder / "src/vibqa/play/career.py"
        path.parent.mkdir(parents=True)
        path.write_text("before")
    args = (old, new, tmp_path, "abc", {"PYTHONPATH": str(new / "src")}, ["py"], NS(name="x", sessions=4), 2)
    career._upgrade_supervisor(*args)
    assert not calls
    path.write_text("after")
    career._upgrade_supervisor(*args)
    _, cmd, env = calls.pop()
    assert cmd == ["py", "play", "career", "x", "--sessions", "2"]
    assert env["VIBQA_CAREER_SOURCE"] == str(tmp_path) and env["PYTHONPATH"] == str(new / "src")


def test_only_music_setting_is_ignored():
    game = dict(build=1, shim="x", size=[800, 600], handover_version=running.HANDOVER_VERSION)
    args = dict(build=1, shim="x", env={})
    assert not running.differs(game, ini=[("Audio", "bMusicEnabled", 0)], **args)
    assert running.differs(game, ini=[("Other", "bMusicEnabled", 0)], **args)
    assert running.differs(game, ini=[("Audio", "bSoundEnabled", 0)], **args)


def test_seed_parse_scope_and_hash_invalidation(tmp_path, monkeypatch):
    path = tmp_path / "save.ess"
    path.write_bytes(b"seed")
    calls = []
    monkeypatch.setattr(ess_diff, "_parse_ess", lambda p: calls.append(p) or object())
    with ess_diff.shared_seed(path):
        assert ess_diff.parse_ess(path) is ess_diff.parse_ess(path)
    assert len(calls) == 1
    ess_diff.parse_ess(path)
    assert len(calls) == 2
    cache = tmp_path / "_cache"
    digest = checkpoints._save_hash(path, cache)
    original = checkpoints._sha256
    monkeypatch.setattr(checkpoints, "_sha256", lambda p: 1 / 0)
    assert checkpoints._save_hash(path, cache) == digest
    monkeypatch.setattr(checkpoints, "_sha256", original)
    before = path.stat().st_mtime_ns
    path.write_bytes(b"next")
    os.utime(path, ns=(before, before + 1000000000))
    assert checkpoints._save_hash(path, cache) != digest


def test_prefix_key_for_each_node_survives_unrelated_release(tmp_path, monkeypatch):
    first, second = [dict(dir=str(tmp_path / k), node_id=k) for k in ("a", "b")]
    snapshots = {}
    checkpoints._prefix_keys(tmp_path, [("one", [first, second])], snapshots)
    monkeypatch.setattr(checkpoints, "code_id", lambda: "changed")
    assert snapshots["a"] != snapshots["b"]
    assert checkpoints._prefix_keys(tmp_path, [("one", [first])]) == [snapshots["a"]]


def test_detached_chapter_and_finalizer_retain_last_living_row(tmp_path, monkeypatch):
    folder = tmp_path / "lab"
    folder.mkdir()
    writer = ChapterWriter(folder, subprocess_pack=True)
    writer.append("turns", dict(turn=1))
    first = writer.seal()
    assert metadata(first)["streams"]["turns"]["packed_bytes"]
    for i in range(2, 133):
        writer.append("turns", dict(turn=i, after=dict(cell_id="1", hp=0 if i == 132 else i)))
    last = writer.current
    writer.close(defer_pack=True)
    assert len((folder / "turns.tail.jsonl").read_bytes().splitlines()) == 128
    assert len(list(read_chapter(last))) == 131
    assert "packed_bytes" not in metadata(last)["streams"]["turns"]
    (folder / "result.json").write_text(json.dumps(dict(session_id="lab", stop_reason="error")))
    worker = packing.start_worker("--finalize", folder)
    assert worker.wait(timeout=45) == 0, (folder / "packing.log").read_text()
    assert metadata(last)["streams"]["turns"]["packed_bytes"]
    assert len(list(read_chapter(last))) == 131
    assert (folder / "timeline.html").exists()
    assert (folder / "review.json").exists()
    assert not (folder / ".packing.lock").exists()
    monkeypatch.setattr(career.journal, "open_lines", lambda *_: 1 / 0)
    assert career.last_state(folder)["hp"] == 131


def test_empty_survey_reused_until_key_changes(monkeypatch):
    calls = []
    s = NS(cur=dict(pos=[0, 0, 0], cell_id="A"), survey=[], survey_cell="A", survey_query="place",
           world=NS(barred=set()))
    monkeypatch.setattr(vision, "survey", lambda s, q: calls.append(q) or [])
    vision.refresh_survey(s, {})
    vision.refresh_survey(s, {})
    assert calls == ["place"]
    s.cur["pos"][0] = 300
    vision.refresh_survey(s, {})
    s.world.barred.add("door")
    vision.refresh_survey(s, {})
    assert len(calls) == 3
    # After a wait people are elsewhere: batch1_knight_232 waited before a door from ten to four and back.
    for hour, looks in ((10.1, 4), (10.9, 4), (16.8, 5)):
        s.cur["game_hour"] = hour
        vision.refresh_survey(s, {})
        assert len(calls) == looks


def test_gear_needs_break_evidence():
    item = dict(id="A", equipped=False, health=35)
    s = NS(cur=dict(possessions=dict(items=[item])), broken_items=set())
    for health in (35, None, 0):
        item["health"] = health
        session.PlaySession._note_broken_gear(s, {"A"}, out := {})
        assert ("gear_broke" in out) == (health == 0)
    item.pop("health")
    s.broken_items.add("A")
    session.PlaySession._note_broken_gear(s, {"A"}, out := {})
    assert "gear_broke" in out

def test_preview_is_independent_and_only_reused_for_the_same_shim_step(monkeypatch):
    calls = []
    s = session.PlaySession.__new__(session.PlaySession)
    s.seq, s.cur, s.goal, s._entered_world = 4, {"stop_reason": "completed"}, {}, True
    s._goal_board = goal_board.Board()
    s._model_obs = lambda *_: calls.append(1) or {"new": True}
    monkeypatch.setattr(session.preparation, "active", lambda *_: True)
    monkeypatch.setattr(session.skills, "_hostiles", lambda *_: ["foe"])
    recorded = {"stop_reason": "arrived", "mode": "game", "nearby": [{"name": "wolf"}]}
    preview = (4, s.cur, recorded)
    seen = s._decision_obs(5, {}, preview)
    assert not calls and seen["stop_reason"] == "completed"
    assert "readiness" not in seen and "your_goals" not in seen
    seen["nearby"].clear()
    assert recorded["nearby"] and recorded["stop_reason"] == "arrived"
    monkeypatch.setattr(session.stash, "summary", lambda *_: {"home": 1})
    monkeypatch.setattr(session.preparation, "view", lambda *_: {"ready": True})
    monkeypatch.setattr(session.tracker, "view", lambda *_: {"go": True})
    planner = s.planner_view(seen)
    assert planner["readiness"]["ready"] and planner["your_goals"]["go"] and planner["stash"]["home"]
    assert "readiness" not in seen
    s.seq += 1
    assert s._decision_obs(5, {}, preview)["new"]
    s.seq, s.cur = 4, dict(s.cur)
    assert s._decision_obs(5, {}, preview)["new"]

def test_rollback_reuses_verified_interior_checkpoint(tmp_path, monkeypatch):
    from tests.test_play_clean_nodes import _append_checkpoint, _fixture, _write_rows
    from vibqa.play.progress import Progress

    first, rows = _fixture(tmp_path, "start", plan=None)
    later = _append_checkpoint(tmp_path, first, rows)
    _write_rows(tmp_path / "start", rows)
    expected = checkpoints.clean_progress(tmp_path, later, visits=Progress())
    monkeypatch.setattr(checkpoints, "_checkpoint_turns", lambda *_a, **_k: 1 / 0)
    assert checkpoints.clean_progress(tmp_path, first, visits=Progress()) == expected


def test_preflight_cache_isolates_sessions_and_tracks_plugins_and_code(tmp_path, monkeypatch):
    from vibqa.play import esm_names

    game = tmp_path / "game"
    game.mkdir()
    master = game / "Oblivion.esm"
    dlc = game / "Knights.esp"
    loader = game / "loader.py"
    loader.write_text("first")
    monkeypatch.setattr(session, "__file__", str(loader))
    monkeypatch.setattr(esm_names, "load_order", lambda m, ps: (m, *ps))
    master.write_bytes(b"master")
    dlc.write_bytes(b"one")
    cache = tmp_path / "cache"
    calls = []
    monkeypatch.setattr(session, "_catalogs", lambda *a: calls.append(a) or NS(entries=[]))

    def read():
        return session._preflight_bundle(master, [dlc], cache)

    read().entries.append("session marker")
    assert read().entries == [] and len(calls) == 1
    dlc.write_bytes(b"second")
    read()
    assert len(calls) == 2
    loader.write_text("changed")
    read()
    assert len(calls) == 3
    for entry in cache.glob("*.pkl"):
        entry.write_bytes(b"torn")
    assert read().entries == [] and len(calls) == 4


def test_only_the_last_used_bundles_are_kept(tmp_path):
    bundles = [tmp_path / f"preflight_bundle_v1_{n:024x}.pkl" for n in range(session.BUNDLES + 3)]
    for n, path in enumerate([*bundles, other := tmp_path / "esm_world.json.gz"]):
        path.write_bytes(b"x")
        os.utime(path, (n, n))
    os.utime(bundles[0], (999, 999))  # an older version that is still in use
    session._drop_old_bundles(tmp_path)
    assert [p.exists() for p in bundles] == [True, *[False] * 3, *[True] * (session.BUNDLES - 1)]
    assert other.exists()
