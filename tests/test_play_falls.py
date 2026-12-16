from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import checkpoints, falls
from vibqa.play.navgrid import TAMRIEL, NavGrid

CELL = "00001234"
SOURCE = "original"
RETRY = "retry"
NODE = f"{SOURCE}_t00001"
APPROACH = [500, 0, 0]


def sample(frame: int, hp: int, *, liquid: bool = False, x: int = 500, z: int = 0) -> dict:
    return {
        "mode": 1, "cell_id": CELL, "cflags": 0, "world_frame": frame,
        "pos": [x, 0, z], "hp": hp, "body": {"in_water": int(liquid), "swimming": int(liquid)},
    }


def physical(turn: int, before: dict, after: dict, *, actor: str = "skill", kind: str = "walk") -> dict:
    return {"turn": turn, "seq": turn, "actor": actor, "action": {"kind": kind},
            "before": before, "after": after}


def trace() -> list[dict]:
    start = sample(4, 40)
    hit = sample(14, 30, x=520, z=-30)
    landing = sample(32, 30, liquid=True, x=540, z=-125)
    death = sample(80, 0, liquid=True, x=900, z=-135)
    return [physical(1, start, hit), physical(2, hit, landing), physical(3, landing, death)]


def test_impact_identifies_dry_approach_and_ignores_overlapping_model_summary():
    rows = trace()
    rows.append({"actor": "model", "after": sample(80, 0, x=999)})
    assert falls.impact(rows) == {"turn": 1, "cell_id": CELL, "cflags": 0, "pos": APPROACH, "frame": 14}


@pytest.mark.parametrize("case", ["dry_damage", "normal_swim", "recovered", "later_swim", "other_cell"])
def test_impact_rejects_unrelated_damage_or_water(case):
    rows = trace()
    if case == "dry_damage":
        for row in rows[1:]:
            row["after"]["body"] = {"in_water": 0, "swimming": 0}
    elif case == "normal_swim":
        rows[0]["after"]["hp"] = 40
        rows[1]["after"]["hp"] = 40
        rows[1]["after"]["pos"][2] = -50
    elif case == "recovered":
        ashore = sample(66, 24, x=540, z=-10)
        rows[-1] = physical(3, rows[1]["after"], ashore)
        # A later ordinary swim must not inherit the earlier fall after getting ashore.
        swimming = sample(80, 24, liquid=True, x=560, z=-30)
        rows.extend([
            physical(4, ashore, swimming),
            physical(5, swimming, sample(120, 0, liquid=True, z=-40)),
        ])
    elif case == "later_swim":
        rows[1]["after"]["world_frame"] = 300
        rows[2]["after"]["world_frame"] = 350
    else:
        rows[1]["after"]["cell_id"] = rows[2]["after"]["cell_id"] = "00004321"
    assert falls.impact(rows) is None


def graph(*, detour: bool = False) -> NavGrid:
    if detour:
        return NavGrid([(0, 0, 0), (1000, 0, 0), (0, 300, 0), (1000, 300, 0)],
                       [[1, 2], [0, 3], [0, 3], [1, 2]])
    return NavGrid([(0, 0, 0), (1000, 0, 0)], [[1], [0]])


def test_midpoint_risk_penalizes_both_directions_without_removing_edges():
    start, goal = [0, 0, 0], [1000, 0, 0]
    detour = graph(detour=True)
    ordinary = detour.route(start, goal)
    assert [0, 300, 0] not in ordinary
    detour.mark_risk(APPROACH)
    first_risk = detour.risk.copy()
    assert first_risk == {(0, 1): 920, (1, 0): 920}
    detour.mark_risk(APPROACH)
    assert detour.risk == first_risk
    assert [0, 300, 0] in detour.route(start, goal)
    assert [1000, 300, 0] in detour.route(goal, start)

    necessary = graph()
    before = necessary.route(start, goal)
    assert before[0] == start and before[-1] == goal
    necessary.mark_risk(APPROACH)
    assert necessary.route(start, goal) == before
    assert necessary.adj == [[1], [0]]


def branch(root: Path, sid: str, result: dict, rows: list[dict] | None = None):
    path = root / sid
    path.mkdir()
    (path / "result.json").write_text(json.dumps(result), encoding="utf-8")
    if rows is not None:
        (path / "turns.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


@pytest.fixture
def retry_session(tmp_path):
    saved = b"fixture save"
    node = {"goal": "mq02", "session_id": SOURCE, "node_id": NODE, "turn": 1,
            "save_sha256": hashlib.sha256(saved).hexdigest()}
    d = checkpoints.nodes_root(tmp_path) / NODE
    d.mkdir(parents=True)
    (d / "save.ess").write_bytes(saved)
    (d / "node.json").write_text(json.dumps(node), encoding="utf-8")
    return SimpleNamespace(
        node=checkpoints.load(tmp_path, NODE, verify=True),
        opt=SimpleNamespace(goal="mq02", recovery={"session_id": RETRY}),
        nav=graph(), world=SimpleNamespace(worldspace=lambda _cell: f"{TAMRIEL:08X}"),
    )


def result(sid: str = RETRY) -> dict:
    return {"session_id": sid, "stop_reason": "dead", "from_node": NODE,
            "judge_checks": {"assisted": False, "origin_verified": True}}


@pytest.mark.parametrize("sid", [SOURCE, RETRY])
def test_only_a_matching_failed_branch_marks_the_grid(tmp_path, retry_session, sid):
    metadata = result(sid)
    rows = trace()
    if sid == SOURCE:
        metadata["nodes"] = [retry_session.node]
        rows.insert(0, physical(0, sample(0, 40), sample(4, 40)))
    branch(tmp_path, sid, metadata, rows)
    observed = falls.apply_retry(retry_session, tmp_path)
    assert observed is not None
    assert observed["source"] == sid and observed["pos"] == APPROACH
    assert retry_session.nav.risk == {(0, 1): 920, (1, 0): 920}


@pytest.mark.parametrize(
    "case",
    ["missing", "corrupt", "wrong_source", "wrong_parent", "unverified", "assisted", "other_goal", "alive"],
)
def test_unsafe_retry_evidence_does_not_change_navigation(tmp_path, retry_session, case):
    metadata = result()
    if case == "wrong_source":
        metadata["session_id"] = "unrelated"
    elif case == "wrong_parent":
        metadata["from_node"] = "another_t00001"
    elif case == "unverified":
        metadata["judge_checks"]["origin_verified"] = False
    elif case == "assisted":
        metadata["judge_checks"]["assisted"] = True
    elif case == "other_goal":
        retry_session.opt.goal = "another_quest"
    elif case == "alive":
        metadata["stop_reason"] = "max_turns"
    path = branch(tmp_path, RETRY, metadata, None if case == "missing" else trace())
    if case == "corrupt":
        with (path / "turns.jsonl").open("a", encoding="utf-8") as f:
            f.write('{"partial":')
    assert falls.apply_retry(retry_session, tmp_path) is None
    assert retry_session.nav.risk == {}


def test_source_receipt_must_match_verified_save_hash(tmp_path, retry_session):
    metadata = {**result(SOURCE), "nodes": [{**retry_session.node, "save_sha256": "bad hash"}]}
    branch(tmp_path, SOURCE, metadata, [{}, *trace()])
    assert falls.apply_retry(retry_session, tmp_path) is None
    assert retry_session.nav.risk == {}
    (checkpoints.nodes_root(tmp_path) / NODE / "save.ess").write_bytes(b"different bytes")
    with pytest.raises(ValueError, match="recorded sha256"):
        checkpoints.load(tmp_path, NODE, verify=True)


def test_risk_is_scoped_to_the_fall_worldspace(tmp_path, retry_session):
    oblivion = 0x4567
    other_grid = graph()
    retry_session.nav.exteriors[oblivion] = other_grid
    retry_session.world.worldspace = lambda cell: f"{oblivion:08X}" if cell == CELL else f"{TAMRIEL:08X}"
    branch(tmp_path, RETRY, result(), trace())
    assert falls.apply_retry(retry_session, tmp_path) is not None
    assert other_grid.risk and not retry_session.nav.risk


def test_missing_worldspace_grid_leaves_tamriel_untouched(tmp_path, retry_session):
    retry_session.world.worldspace = lambda _cell: "00004567"
    branch(tmp_path, RETRY, result(), trace())
    assert falls.apply_retry(retry_session, tmp_path) is None
    assert retry_session.nav.risk == {}
