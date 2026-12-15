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
