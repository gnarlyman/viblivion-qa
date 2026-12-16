"""Campaign qualification controls using the normal lineage audit and binary save reader."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

import pytest

from tests.test_play_clean_nodes import _append_checkpoint, _fixture, _write, _write_rows
from vibqa.compare.ess_diff import ATTRIBUTE_NAMES, parse_ess
from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.play import advancement, checkpoints, cli, qualification, session

_SAVE = DEFAULT_REPO_ROOT / "docs" / "issues" / "G-108" / "sanctum.ess"
_BASE = (40, 40, 30, 30, 40, 40, 50, 50)
_BONUS = (4, 0, 5, 0, 0, 4, 0, 0)


@pytest.fixture(scope="module")
def save_layout():
    raw = _SAVE.read_bytes()
    parsed = parse_ess(_SAVE)
    player = next(record for record in parsed.change_records if record.form_id == 7)
    assert player.flags & 8 and raw.count(player.data) == 1
    attrs_offset = raw.index(player.data) + (4 if player.version >= 0x6D and player.flags & 1 else 0)
    assert raw[attrs_offset:attrs_offset + 8] == bytes(_BASE)
    # The save header's player name starts at 42 and is length-prefixed.
    level_offset = 43 + raw[42]
    assert struct.unpack_from("<H", raw, level_offset) == (1,)
    return raw, level_offset, attrs_offset


def _store(root: Path, node: dict, layout, level: int, attrs: tuple[int, ...]) -> None:
    raw, level_offset, attrs_offset = layout
    data = bytearray(raw)
    struct.pack_into("<H", data, level_offset, level)
    data[attrs_offset:attrs_offset + 8] = bytes(attrs)
    directory = checkpoints.nodes_root(root) / node["node_id"]
    (directory / "save.ess").write_bytes(data)
    node["save_sha256"] = hashlib.sha256(data).hexdigest()
    # A model or node summary can claim success independently of the physical save.
    node["advancement"] = {"level": 5, "attributes": dict.fromkeys(ATTRIBUTE_NAMES, 100)}
    _write(directory / "node.json", node)


def _close_level_menu(turn: dict) -> None:
    turn["before"] = {**turn["before"], "mode": 2, "top_menu": 1027}
    turn["action"] = {"type": "menu_select", "option": 1}
    turn["compiled"] = f"turn {turn['turn']}\nframes 30\n0 mouse_button 1 1\n3 mouse_button 1 0\nend\n"


def _branch(root: Path, layout, states, *, menu: bool = True):
    start, rows = _fixture(root, "campaign", plan=None)
    end = start
    previous_level = states[0][0]
    _store(root, start, layout, *states[0])
    nodes = [start]
    for level, attrs in states[1:]:
        end = _append_checkpoint(root, end, rows)
        if menu and level > previous_level:
            _close_level_menu(rows[-2])
        _store(root, end, layout, level, attrs)
        nodes.append(end)
        previous_level = level
    _write_rows(root / "campaign", rows)
    return nodes, rows


def _at(level: int) -> tuple[int, tuple[int, ...]]:
    return level, tuple(base + (level - 1) * gain for base, gain in zip(_BASE, _BONUS, strict=True))


def _assess(root: Path, start: dict, end: dict) -> dict:
    return qualification.assess(root, start["node_id"], end["node_id"])


@pytest.mark.parametrize("level,code,status", [(2, 1, "in_progress"), (5, 0, "passed")])
def test_qualify_cli(tmp_path, save_layout, monkeypatch, capsys, level, code, status):
    nodes, _ = _branch(tmp_path, save_layout, [_at(i) for i in range(1, 6)])
    monkeypatch.setattr(session, "sessions_root", lambda cfg: tmp_path)
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers())
    args = parser.parse_args(["play", "qualify", nodes[0]["node_id"], nodes[level - 1]["node_id"]])
    assert cli.play_main(None, args) == code
    assert json.loads(capsys.readouterr().out)["status"] == status


def test_verifies_all_four_levels_from_binary_saves(tmp_path, save_layout):
    nodes, _ = _branch(tmp_path, save_layout, [_at(level) for level in range(1, 6)])
    result = _assess(tmp_path, nodes[0], nodes[-1])
    assert result["status"] == "passed" and result["passed"]
    assert result["origin_verified"] and result["assisted"] is False
    assert [row["to_level"] for row in result["transitions"]] == [2, 3, 4, 5]
    assert [row["status"] for row in result["transitions"]] == ["passed"] * 4
    assert result["start"]["base_attributes"] == dict(zip(ATTRIBUTE_NAMES, _BASE, strict=True))
    assert result["end"]["save_sha256"] == nodes[-1]["save_sha256"]
    for row, before, after in zip(result["transitions"], nodes[:-1], nodes[1:], strict=True):
        assert row["before"]["node_id"] == before["node_id"]
        assert row["after"]["node_id"] == after["node_id"]
        assert row["deltas"] == dict(zip(ATTRIBUTE_NAMES, _BONUS, strict=True))
        assert row["menu_closures"][0]["turn"] == after["turn"] - 1


def test_assesses_in_progress_and_does_not_read_unrelated_save_binaries(tmp_path, save_layout, monkeypatch):
    title, _ = _fixture(tmp_path, "title", plan=None)
    start, _ = _fixture(tmp_path, "start", parent=title, plan=None)
    _store(tmp_path, start, save_layout, *_at(1))
    resumed, rows = _fixture(tmp_path, "resume", parent=start, plan=None)
    _store(tmp_path, resumed, save_layout, *_at(1))
    end = _append_checkpoint(tmp_path, resumed, rows)
    _close_level_menu(rows[-2])
    _write_rows(tmp_path / "resume", rows)
    _store(tmp_path, end, save_layout, *_at(2))
    _fixture(tmp_path, "other", parent=start, plan=None)
    parsed = []
    snapshot = advancement.snapshot

    def track(path):
        parsed.append(path.parent.name)
        return snapshot(path)

    monkeypatch.setattr(advancement, "snapshot", track)
    result = _assess(tmp_path, start, end)
    assert result["status"] == "in_progress"
    assert [row["status"] for row in result["transitions"]] == ["passed", "pending", "pending", "pending"]
    assert parsed == [start["node_id"], resumed["node_id"], end["node_id"]]


@pytest.mark.parametrize("interrupt", [None, "warning", "checkpoint", "still_fading"])
def test_level_closure_remains_in_its_own_save_interval(tmp_path, interrupt):
    journal = tmp_path / "test" / "turns.jsonl"
    journal.parent.mkdir()
    row = {
        "before": dict(session_id="test", turn=0), "after": dict(session_id="test", turn=4),
        "status": "unverified", "reason": "not closed", "menu_closures": [],
    }
    fade = dict(mode=3, top_menu=0, fade_lock=1)
    blank = dict(mode=1, top_menu=0, fade_lock=1)
    if interrupt == "warning":
        blank["top_menu"] = 1001
    entries = [
        dict(turn=1, seq=1, before=dict(mode=2, top_menu=1027), after=fade),
        dict(turn=2, seq=2, before=fade, after=blank, phase=interrupt),
        dict(turn=3, seq=3, before=blank, after=dict(mode=1, fade_lock=int(interrupt == "still_fading"))),
        dict(turn=4, seq=4, phase="checkpoint"),
    ]
    _write_rows(journal.parent, entries)
    qualification._confirm_menu_closures(tmp_path, [row])
    assert row["status"] == ("unverified" if interrupt else "passed")
    assert [edge["turn"] for edge in row["menu_closures"]] == ([] if interrupt else [3])


def test_prior_same_level_gains_do_not_fill_a_short_transition(tmp_path, save_layout):
    nodes, _ = _branch(tmp_path, save_layout, [_at(1), (1, (42, *_BASE[1:])), _at(2)])
    result = _assess(tmp_path, nodes[1], nodes[2])
    row = result["transitions"][0]
    assert result["status"] == "failed"
    assert row["deltas"]["Strength"] == 2
    assert row["qualifying_attributes"] == ["Willpower", "Endurance"]


@pytest.mark.parametrize("fault", ["skipped_level", "missing_menu", "impossible_gain", "bad_save"])
def test_ambiguous_or_missing_evidence_never_qualifies(tmp_path, save_layout, fault):
    states = {
        "skipped_level": [_at(1), _at(3)],
        "missing_menu": [_at(1), _at(2)],
        "impossible_gain": [_at(1), (2, (46, *_at(2)[1][1:]))],
        "bad_save": [_at(1), _at(2)],
    }[fault]
    nodes, _ = _branch(tmp_path, save_layout, states, menu=fault != "missing_menu")
    if fault == "bad_save":
        path = checkpoints.nodes_root(tmp_path) / nodes[-1]["node_id"]
        (path / "save.ess").write_bytes(b"malformed save")
        nodes[-1]["save_sha256"] = hashlib.sha256(b"malformed save").hexdigest()
        _write(path / "node.json", nodes[-1])
    result = _assess(tmp_path, nodes[0], nodes[-1])
    assert result["status"] == "unverified" and not result["passed"]
    if fault == "skipped_level":
        assert [row["status"] for row in result["transitions"][:2]] == ["unverified"] * 2
        assert all("deltas" not in row for row in result["transitions"])


@pytest.mark.parametrize("field", ["compass", "markers"])
def test_only_exposed_markers_disqualify_the_campaign(tmp_path, save_layout, field):
    nodes, rows = _branch(tmp_path, save_layout, [_at(i) for i in range(1, 6)])
    rows[0]["before"]["markers"] = [{"ref": "ABC"}]
    _write_rows(tmp_path / "campaign", rows)
    assert _assess(tmp_path, nodes[0], nodes[-1])["passed"]
    rows[0]["model_obs"] = {field: [{"ref": "ABC"}]}
    _write_rows(tmp_path / "campaign", rows)
    report = _assess(tmp_path, nodes[0], nodes[-1])
    assert report["assisted"] and report["status"] == "failed"


@pytest.mark.parametrize(
    "fault", ["assisted", "injected", "tampered", "different_branch", "wrong_start_level"],
)
def test_refuses_invalid_provenance_or_locked_start(tmp_path, save_layout, fault):
    nodes, rows = _branch(tmp_path, save_layout, [_at(1), _at(2)])
    start, end = nodes
    path = checkpoints.nodes_root(tmp_path) / end["node_id"]
    if fault == "assisted":
        rows[0]["actor"] = "human"
        _write_rows(tmp_path / "campaign", rows)
    elif fault == "injected":
        _write(path / "node.json", {**end, "injected": True})
    elif fault == "tampered":
        (path / "save.ess").write_bytes(_SAVE.read_bytes())
    elif fault == "different_branch":
        start, _ = _fixture(tmp_path, "other", plan=None)
    elif fault == "wrong_start_level":
        start = end
    result = _assess(tmp_path, start, end)
    assert result["status"] == ("failed" if fault in ("assisted", "wrong_start_level") else "unverified")
    assert result["issues"]
    assert not result["passed"]
