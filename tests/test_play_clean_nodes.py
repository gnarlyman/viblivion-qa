from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from tests.test_play_checkpoints import StubSession
from vibqa.play import checkpoints as C
from vibqa.play.session import PlayOptions
from vibqa.play.walkthrough import Walkthrough

PLAN = {
    "version": 1,
    "source": {
        "url": "https://guide.example/tutorial",
        "section": "Opening",
        "retrieved": "2026-12-15",
        "sha256": "a" * 64,
        "edition": "Original PC",
        "attribution": "Offline fixture",
    },
    "steps": [
        {"id": "create", "instruction": "Create a character.", "until": {"mode": "game"}},
        {"id": "exit", "instruction": "Leave the prison.", "until": {"cell": "3C"}},
    ],
}


def _write(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def _fixture(
    root: Path,
    sid: str,
    *,
    parent: dict[str, Any] | None = None,
    legacy: bool = False,
    actor: str = "model",
    driver: str = "claude-cli",
    plan: dict[str, Any] | None = PLAN,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    session_dir = root / sid
    session_dir.mkdir()
    source_node = parent["node_id"] if parent else None
    origin = {"ok": True} if parent else {"ok": True, "origin": "new_game", "menu": "title", "saves": 0}
    launch = {
        "env": {"VIBQA_ANCHOR_MODE": "world" if parent else "boot"},
        "ini_overrides": [
            ["General", "sHarnessLoadSave", "parent" if parent else ""],
            ["General", "bHarnessGodMode", "0"],
            ["General", "bAllowConsole", "0"],
        ],
    }
    manifest = {
        "session_id": sid,
        "goal": "new_game",
        "from_node": source_node,
        "driver": driver,
        "seed_save_sha256": parent["save_sha256"] if parent else None,
        "options": {"from_node": source_node or "", "start_seed": None},
        "walkthrough": plan,
    }
    _write(session_dir / "manifest.json", manifest)
    first = (
        {"seq": 0, "mode": 1, "cell_id": parent["cell_id"]}
        if parent
        else {"seq": 0, "mode": 2, "top_menu": 1044}
    )
    at_cell = {"seq": 1, "mode": 1, "cell_id": "0001FBB9"}
    rows = [
        {
            "turn": 0,
            "seq": 0,
            "attempt": 0,
            "actor": actor,
            "phase": "play",
            "action": {"type": "wait"},
            "before": first,
            "after": at_cell,
            "compiled": "turn 0\nframes 30\nstop_on_target 0\nend\n",
        },
        {
            "turn": 1,
            "seq": 1,
            "attempt": 0,
            "actor": "harness",
            "phase": "checkpoint",
            "action": {"type": "press", "key": "quicksave"},
            "before": at_cell,
            "after": {**at_cell, "seq": 2},
            "compiled": "turn 1\nframes 30\nstop_on_target 0\n0 key_down 0x3F\n3 key_up 0x3F\nend\n",
        },
    ]
    nid = C.node_id(sid, 1)
    node = {
        "node_id": nid,
        "session_id": sid,
        "goal": "new_game",
        "turn": 1,
        "parent": source_node or f"new_game:{sid}",
        "cell_id": "0001FBB9",
        "save_sha256": hashlib.sha256(sid.encode()).hexdigest(),
    }
    if legacy:
        rows[0]["model_obs_after"] = {
            "walkthrough": {"step": 2, "total": 2, "instruction": "Leave the prison."}
        }
        _write(
            session_dir / "result.json",
            {
                "session_id": sid,
                "first_obs_check": origin,
                "run": {"launches": [launch]},
                "walkthrough": {"matched": [{"id": "create", "seq": 1}, {"id": "exit", "seq": 99}]},
            },
        )
    else:
        node["clean_progress"] = {
            "first_obs_check": origin,
            "launches": [launch],
            "plan": plan,
            "matched": ["create"] if plan else [],
        }
    node_dir = C.nodes_root(root) / nid
    node_dir.mkdir(parents=True)
    (node_dir / "save.ess").write_bytes(sid.encode())
    _write(node_dir / "node.json", node)
    _write_rows(session_dir, rows)
    return node, rows


def _write_rows(session_dir: Path, rows: list[dict[str, Any]]) -> None:
    (session_dir / "turns.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )


def test_completion_popup_must_be_visible_and_complete():
    titles = []
    tiles = [
        dict(v=1, n="qadd_quest_message", s="Quest completed"),
        dict(v=0, n="qadd_quest_name", s="Hidden"),
    ]
    sample = dict(top_menu=1011, menu_tiles=tiles)
    C.remember_completions(titles, sample)
    assert not titles
    tiles.append(dict(v=1, n="qadd_quest_name", s="A contract"))
    C.remember_completions(titles, sample)
    assert titles == ["A contract"]


def test_completion_history_uses_only_physical_notices_on_the_selected_branch(tmp_path):
    first, rows = _fixture(tmp_path, "fresh")
    rows[0]["after"]["hud_since"] = ["Quest updated: Errand", "Quest completed: Old job"]
    rows[0]["decision"] = {"note": "Quest completed: Imaginary"}
    rows.append({"turn": 2, "after": {"hud_since": ["Quest completed: Later"]}})
    _write_rows(tmp_path / "fresh", rows)
    resumed, rows = _fixture(tmp_path, "resumed", parent=first)
    rows[0]["after"]["hud_since"] = ["Quest completed: Old job", "Quest completed: New job"]
    _write_rows(tmp_path / "resumed", rows)
    assert C.clean_progress(tmp_path, resumed)["completed_quests"] == ["Old job", "New job"]
    assert C.clean_progress(tmp_path, first)["completed_quests"] == ["Old job"]


def test_service_history_stops_at_selected_checkpoint_and_does_not_inherit_stalls(tmp_path):
    from vibqa.play.progress import Progress

    first, rows = _fixture(tmp_path, "fresh")
    person = {"ref": "AB", "dead": False}
    rows[0].update(
        action={"type": "activate"}, model_turn=0,
        model_obs={"cell": "AA", "target": person},
        model_obs_after={"menu": {"kind": "dialogue"}},
    )
    rows.append({**rows[0], "turn": 2, "model_turn": 1})
    _write_rows(tmp_path / "fresh", rows)
    visits = Progress()
    C.clean_progress(tmp_path, first, visits=visits)
    visits.annotate_searches({"cell": "AA", "target": person})
    assert person["recent_visits"] == {"dialogues": 1, "barter_opened": 0}
    assert not visits.recent and not visits.stalled
    other = {"ref": "AB", "dead": False}
    visits.annotate_searches({"cell": "BB", "target": other})
    assert "recent_visits" not in other


def _with_a_visit(tmp_path):
    first, rows = _fixture(tmp_path, "fresh")
    rows[0].update(
        action={"type": "activate"}, model_turn=0,
        model_obs={"cell": "AA", "target": {"ref": "AB", "dead": False}},
        model_obs_after={"menu": {"kind": "dialogue"}},
    )
    _write_rows(tmp_path / "fresh", rows)
    resumed, rows = _fixture(tmp_path, "resumed", parent=first)
    rows[0]["after"]["hud_since"] = ["Quest completed: New job"]
    _write_rows(tmp_path / "resumed", rows)
    return resumed


def test_the_next_start_remembers_the_history_it_already_checked(tmp_path, monkeypatch):
    """Every start read all 132 sessions again, two minutes before the game even opened (AI-528)."""
    from vibqa.play.progress import Progress

    node, first, again = _with_a_visit(tmp_path), Progress(), Progress()
    checked = C.clean_progress(tmp_path, node, visits=first)
    monkeypatch.setattr(C, "_checkpoint_turns", lambda *a, **k: pytest.fail("read the turns again"))
    assert C.clean_progress(tmp_path, node, visits=again) == checked
    assert checked["completed_quests"] == ["New job"]
    seen = [{"ref": "AB", "dead": False}, {"ref": "AB", "dead": False}]
    for visits, person in zip((first, again), seen, strict=True):
        visits.annotate_searches({"cell": "AA", "target": person})
    assert seen[0] == seen[1] and seen[1]["recent_visits"] == {"dialogues": 1, "barter_opened": 0}
    assert again.__dict__.keys() == first.__dict__.keys()


def test_a_changed_history_is_checked_again(tmp_path):
    from vibqa.play.progress import Progress

    node = _with_a_visit(tmp_path)
    C.clean_progress(tmp_path, node, visits=Progress())
    turns = tmp_path / "resumed" / "turns.jsonl"
    rows = [json.loads(line) for line in turns.read_text(encoding="utf-8").splitlines()]
    rows[0]["after"]["hud_since"] = ["Quest completed: Another job"]
    _write_rows(tmp_path / "resumed", rows)
    assert C.clean_progress(tmp_path, node, visits=Progress())["completed_quests"] == ["Another job"]


@pytest.mark.parametrize("then, now, counted", [(None, None, 1), ("a1", "a1", 1), ("a1", "b2", 0)])
def test_a_walk_that_failed_with_older_code_may_be_tried_again(tmp_path, monkeypatch, then, now, counted):
    """The walk to a journal was mended, and shara_after_054 still shied away from it for ten decisions,
    because four walks of the sessions before had failed (AI-455)."""
    from vibqa.play.progress import Progress

    first, rows = _fixture(tmp_path, "fresh")
    rows[0].update(action={"type": "go_to", "ref": "000000AB"}, model_turn=0,
                   result={"go_to": {"outcome": "stuck"}})
    _write_rows(tmp_path / "fresh", rows)
    manifest = tmp_path / "fresh" / "manifest.json"
    kept = json.loads(manifest.read_text(encoding="utf-8"))
    _write(manifest, {**kept, **({"code": then} if then else {})})
    monkeypatch.setattr(C, "code_id", lambda: now)
    visits = Progress()
    C.clean_progress(tmp_path, first, visits=visits)
    assert visits.failed_targets == ({"000000AB": 1} if counted else {})


def test_plant_attempts_follow_delivered_input_only_up_to_the_selected_save(tmp_path):
    from vibqa.play.progress import Progress

    root, _ = _fixture(tmp_path, "fresh")
    first, rows = _fixture(tmp_path, "continued", parent=root)
    rows[0].update(
        action={"type": "activate"}, model_turn=0,
        compiled="turn 0\nframes 180\nstop_on_target 0\n0 key_down 0x39\n3 key_up 0x39\nend\n",
        model_obs={"cell": "0001FBB9", "target": {"ref": "000000AB", "type": "FLOR"}},
        before={**rows[0]["before"], "mode": 1, "cell_id": "0001FBB9", "world_frame": 10,
                "target": {"ref": "0xAB", "form_type": 31}},
        after={**rows[0]["after"], "world_frame": 190, "delivered": {"key_down": 1}},
    )
    rows.append({**rows[0], "turn": 2, "model_turn": 1})
    _write_rows(tmp_path / "continued", rows)
    visits = Progress()
    C.clean_progress(tmp_path, first, visits=visits)
    plant = {"ref": "000000AB", "type": "FLOR"}
    other = {"ref": "000000AC", "type": "FLOR"}
    visits.annotate_searches({"cell": "0001FBB9", "nearby": [plant, other]})
    assert plant["recent_attempts"] == 1 and "recent_attempts" not in other
    for update in (
        {"action": {"type": "wait"}}, {"compiled": "turn 0\nend\n"},
        {"after": {**rows[0]["after"], "delivered": {"key_down": 0}}},
        {"after": {**rows[0]["after"], "world_frame": 10}},
        {"before": {**rows[0]["before"], "target": {"ref": "0xAD", "form_type": 31}}},
    ):
        visits.remember_visit({**rows[0], **update})
    assert list(visits.plants) == ["000000AB"]


def test_legacy_restores_visible_guide_prefix_at_save_boundary(tmp_path: Path) -> None:
    node, rows = _fixture(tmp_path, "fresh", legacy=True)
    rows.append({"turn": 2, "actor": "human", "action": {"type": "raw"}})
    _write_rows(tmp_path / "fresh", rows)
    assert C.clean_progress(tmp_path, node) == {"matched": ["create"], "assisted": False, "plan": PLAN}


@pytest.mark.parametrize(("actor", "driver"), [("model", "mock"), ("human", "claude-cli")])
def test_clean_resume_preserves_assistance_from_ancestors(tmp_path: Path, actor: str, driver: str) -> None:
    first, _ = _fixture(tmp_path, "fresh", actor=actor, driver=driver)
    resumed, _ = _fixture(tmp_path, "resumed", parent=first)
    assert C.clean_progress(tmp_path, resumed) == {"matched": ["create"], "assisted": True, "plan": PLAN}


def test_clean_unguided_start_keeps_no_walkthrough(tmp_path: Path) -> None:
    node, _ = _fixture(tmp_path, "fresh", plan=None)
    assert C.clean_progress(tmp_path, node) == {"matched": [], "assisted": False, "plan": None}


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("seed", "lineage"),
        ("injected", "provenance"),
        ("cyclic", "cyclic"),
        ("wrong_goal", "provenance"),
        ("changed_save", "sha256"),
        ("wrong_title", "title"),
        ("missing_trace", "incomplete"),
        ("raw", "raw"),
        ("shortcut", "shortcut"),
        ("bad_prefix", "prefix"),
    ],
)
def test_clean_nodes_refuse_invalid_lineage(tmp_path: Path, fault: str, error: str) -> None:
    node, rows = _fixture(tmp_path, "fresh")
    directory = C.nodes_root(tmp_path) / node["node_id"]
    if fault == "seed":
        node["parent"] = "seed:weye.ess"
    elif fault == "injected":
        node["injected"] = True
    elif fault == "cyclic":
        node["parent"] = node["node_id"]
    elif fault == "wrong_goal":
        node["goal"] = "go_fish"
    elif fault == "changed_save":
        (directory / "save.ess").write_bytes(b"unrelated")
    elif fault == "wrong_title":
        rows[0]["before"]["top_menu"] = 1001
    elif fault == "missing_trace":
        rows.pop()
    elif fault == "raw":
        rows[0]["action"]["type"] = "raw"
    elif fault == "shortcut":
        rows[0]["compiled"] += "0 key_down 0x43\n"
    elif fault == "bad_prefix":
        node["clean_progress"]["matched"] = ["exit"]
    _write(directory / "node.json", node)
    _write_rows(tmp_path / "fresh", rows)
    with pytest.raises(ValueError, match=error):
        C.clean_progress(tmp_path, node)


def test_resume_refuses_a_different_parent_save_hash(tmp_path: Path) -> None:
    first, _ = _fixture(tmp_path, "fresh")
    resumed, _ = _fixture(tmp_path, "resumed", parent=first)
    manifest_path = tmp_path / "resumed" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    _write(manifest_path, {**manifest, "seed_save_sha256": "0" * 64})
    with pytest.raises(ValueError, match="unrelated"):
        C.clean_progress(tmp_path, resumed)


def test_commit_stores_guide_prefix_before_quicksave_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = StubSession(tmp_path)
    session.opt = PlayOptions(goal="new_game", senses=3)
    guide = Walkthrough(PLAN)
    guide.observe({}, {"mode": "game"}, seq=1)
    monkeypatch.setattr(session, "guide", guide, raising=False)
    monkeypatch.setattr(session, "guide_plan", PLAN, raising=False)
    first_check = {"ok": True, "origin": "new_game", "menu": "title", "saves": 0}
    monkeypatch.setattr(session, "manifest", {"first_obs_check": first_check}, raising=False)
    execute = session.execute

    def advance_during_save(action: dict[str, Any], *, actor: str, phase: str) -> dict[str, Any]:
        guide.observe({"cell_id": "3C"}, {"mode": "game"}, seq=2)
        return execute(action, actor=actor, phase=phase)

    monkeypatch.setattr(session, "execute", advance_during_save)
    node = C.commit(session, tmp_path / "tree", trigger={}, parent=f"new_game:{session.id}")
    assert guide.current() is None
    assert node["clean_progress"]["matched"] == ["create"]
    assert node["clean_progress"]["first_obs_check"] == first_check


def _append_checkpoint(
    root: Path,
    parent: dict[str, Any],
    rows: list[dict[str, Any]],
    *,
    actor: str = "model",
) -> dict[str, Any]:
    turn = len(rows)
    last = rows[-1]["after"]
    rows.extend(
        [
            {
                **rows[0],
                "turn": turn,
                "seq": last["seq"],
                "actor": actor,
                "before": last,
                "after": {**last, "seq": last["seq"] + 1},
            },
            {
                **rows[1],
                "turn": turn + 1,
                "seq": last["seq"] + 1,
                "before": {**last, "seq": last["seq"] + 1},
                "after": {**last, "seq": last["seq"] + 2},
            },
        ]
    )
    nid = C.node_id(parent["session_id"], turn + 1)
    node = {**parent, "node_id": nid, "parent": parent["node_id"], "turn": turn + 1}
    new_dir = C.nodes_root(root) / nid
    new_dir.mkdir()
    (new_dir / "save.ess").write_bytes(parent["session_id"].encode())
    _write(new_dir / "node.json", node)
    return node


def test_long_lineage_scans_each_session_once_and_stops_at_selected_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    selected, rows = _fixture(tmp_path, "fresh")
    for _ in range(39):
        selected = _append_checkpoint(tmp_path, selected, rows)
    _append_checkpoint(tmp_path, selected, rows, actor="human")
    _write_rows(tmp_path / "fresh", rows)
    journal_path = tmp_path / "fresh" / "turns.jsonl"
    with journal_path.open("ab") as fh:
        fh.write(b"not a complete JSON record from a later save\n")
    checked: list[int] = []
    opens: list[Path] = []
    verify_turn = C._verify_turn
    open_path = Path.open

    def verify(row: dict[str, Any], seq: int) -> tuple[int, bool]:
        checked.append(row["turn"])
        return verify_turn(row, seq)

    def track(path: Path, *args: Any, **kwargs: Any) -> Any:
        if path == journal_path:
            opens.append(path)
        return open_path(path, *args, **kwargs)

    monkeypatch.setattr(C, "_verify_turn", verify)
    monkeypatch.setattr(Path, "open", track)
    assert C.clean_progress(tmp_path, selected) == {"matched": ["create"], "assisted": False, "plan": PLAN}
    assert opens == [journal_path]
    assert checked == list(range(80))


@pytest.mark.parametrize("missing_model_turn", [False, True])
def test_clean_scan_reorders_deferred_dialogue_before_quicksave(
    tmp_path: Path, missing_model_turn: bool
) -> None:
    first, rows = _fixture(tmp_path, "fresh", legacy=True)
    selected = _append_checkpoint(tmp_path, first, rows, actor="human")
    rows[3] = {
        **rows[2],
        "turn": 3,
        "seq": 3,
        "actor": "skill",
        "phase": "dialogue",
        "before": {**rows[2]["after"], "seq": 3},
        "after": {**rows[2]["after"], "seq": 4},
    }
    # The model's physical turn, with seq 2, is logged after its automated dialogue with seq 3.
    # Append the real checkpoint at turn 4. The directory name encodes that same turn.
    old_dir = C.nodes_root(tmp_path) / selected["node_id"]
    selected = {**selected, "node_id": C.node_id("fresh", 4), "turn": 4}
    new_dir = C.nodes_root(tmp_path) / selected["node_id"]
    old_dir.rename(new_dir)
    _write(new_dir / "node.json", selected)
    save = {
        **rows[1],
        "turn": 4,
        "seq": 4,
        "before": rows[3]["after"],
        "after": {**rows[3]["after"], "seq": 5},
    }
    _write_rows(tmp_path / "fresh", [*rows[:2], rows[3], *([] if missing_model_turn else rows[2:3]), save])
    if missing_model_turn:
        with pytest.raises(ValueError, match="incomplete New Game turn history"):
            C.clean_progress(tmp_path, selected)
    else:
        assert C.clean_progress(tmp_path, selected) == {"matched": ["create"], "assisted": True, "plan": PLAN}


@pytest.mark.parametrize("frame, x, accepted", [(1013, 30.0, True), (1013, 9000.0, False), (5, 0.0, False),
                                                (90000, 0.0, False)])
def test_a_game_that_got_a_new_mailbox_goes_on_from_its_later_saves(tmp_path, frame, x, accepted):
    """The numbers of the steps start again at 0 then. batch1_good_238 could not go on from any save made
    after that, and the career stopped (H-543)."""
    first, rows = _fixture(tmp_path, "fresh")
    selected = _append_checkpoint(tmp_path, first, rows)
    rows[1]["after"] = {**rows[1]["after"], "frame": 1000, "pos": [0.0, 0.0, 0.0]}
    for n, row in enumerate(rows[2:]):
        place = {"cell_id": "0001FBB9", "mode": 1, "frame": frame + 30 * n, "pos": [x, 0.0, 0.0]}
        row.update(seq=n, before={**place, "seq": n}, after={**place, "seq": n + 1})
    _write_rows(tmp_path / "fresh", rows)
    if accepted:
        assert C.clean_progress(tmp_path, selected)["matched"] == ["create"]
    else:
        with pytest.raises(ValueError, match="incomplete physical input sequence"):
            C.clean_progress(tmp_path, selected)


def test_failed_go_to_toward_a_plant_counts_as_an_attempt():
    from vibqa.play import progress as PR

    plant = {"ref": "00090FA0", "type": "FLOR", "name": "Milk Thistle"}
    rec = {
        "actor": "model", "action": {"type": "go_to", "ref": "00090FA0"},
        "result": {"go_to": {"outcome": "stuck"}}, "model_obs": {"nearby": [plant]},
    }
    assert PR.failed_plant_approach(rec) == "00090FA0"
    assert PR.failed_plant_approach({**rec, "result": {"go_to": {"outcome": "same_blocked_route"}}})
    for control in (
        {**rec, "result": {"go_to": {"outcome": "arrived"}}},
        {**rec, "model_obs": {"nearby": [{**plant, "type": "NPC_"}]}},
        {**rec, "actor": "skill"},
    ):
        assert PR.failed_plant_approach(control) is None


def test_parents_failed_walks_carry_into_a_continued_session():
    from vibqa.play.progress import Progress

    p = Progress()
    failed = dict(go_to=dict(outcome="arrived_no_target"))
    rec = dict(action=dict(type="go_to", ref="000A915D"), result=failed)
    for _ in range(3):
        p.remember_visit(rec, source_session="parent")
    p.remember_visit(rec)  # live records are counted by the walker, not twice here
    p.remember_visit(dict(rec, result=dict(go_to=dict(outcome="arrived"))), source_session="parent")
    assert p.failed_targets == {"000A915D": 3}


def test_parents_fight_verdicts_and_kills_carry_into_a_continued_session():
    # v15aw restarted beside the ogres that had killed v15aq and attacked them again.
    from vibqa.play.progress import Progress

    p = Progress()
    ogre = {"ref": "0xFF00178D", "base": "00094076", "hp": 60, "hp_base": 60}
    lost = dict(
        action=dict(type="attack", ref="FF00178D", style="guarded"),
        result=dict(go_to=dict(outcome="timeout", fight_odds=dict(you_lost_hp=34, it_lost_pct=19))),
        before={"hp": 127, "nearby": [ogre]}, after={"hp": 92, "nearby": [ogre]},
        model_obs_after={"nearby": [{"ref": "0xFF00178D", "name": "Ogre Groundling"}]},
    )
    wolf = {"ref": "0xFF0016CC", "base": "0006E912", "hp": 20, "hp_base": 20}
    won = dict(
        action=dict(type="attack", ref="FF0016CC"), result=dict(go_to=dict(outcome="killed")),
        before={"hp": 136, "nearby": [wolf]}, after={"hp": 122, "nearby": []},
        model_obs={"nearby": [{"ref": "0xFF0016CC", "name": "Wolf"}]},
    )
    p.remember_visit(lost, source_session="parent")
    p.remember_visit(won, source_session="parent")
    assert p.too_strong == {"00094076": {"name": "Ogre Groundling", "you_lost": 34, "it_lost_pct": 19}}
    assert p.beaten == {"0006E912": {"name": "Wolf", "hp_base": 20, "you_lost": 14}}
    live = Progress()
    live.remember_visit(lost)  # live fights are recorded by the session itself
    assert not live.too_strong
