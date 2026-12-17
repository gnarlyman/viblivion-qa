"""Historical directions may change; the independently audited judge contract may not."""

import hashlib
import json

import pytest

from vibqa.play import continuation_audit


def _bytes(goal):
    return json.dumps(goal, indent=2).encode() + b"\n"


@pytest.fixture
def goals(tmp_path, monkeypatch):
    root = tmp_path / "goals"
    root.mkdir()
    current = {
        "id": "field_training", "goal_text": "Choose your own work", "self_directed": True,
        "requires_new_game_node": True, "success": {"reach_level": 5},
        "private": {"watch": "q123:10"}, "walkthrough": "field_training.txt",
    }
    raw = _bytes(current)
    (root / "field_training.json").write_bytes(raw)
    monkeypatch.setattr(continuation_audit, "GOALS_DIR", root)
    return root, current, raw


def _archive(root, goal):
    raw = _bytes(goal)
    digest = hashlib.sha256(raw).hexdigest()
    path = root / "history" / "field_training" / f"{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return path, raw, digest


def test_current_goal_needs_no_archive(goals):
    _, _, raw = goals
    assert continuation_audit._goal_bytes("field_training", hashlib.sha256(raw).hexdigest()) == raw


def test_historical_directions_preserve_exact_bytes_and_judge_contract(goals):
    root, current, _ = goals
    old = {k: v for k, v in current.items() if k != "self_directed"}
    old["goal_text"] = "Original campaign directions"
    path, raw, digest = _archive(root, old)
    assert continuation_audit._goal_bytes("field_training", digest) == raw
    path.write_bytes(raw.replace(b"Original", b"Tampered"))
    with pytest.raises(ValueError, match="digest"):
        continuation_audit._goal_bytes("field_training", digest)


@pytest.mark.parametrize("change", [
    {"success": {"reach_level": 2}}, {"success": {"reach_level": 5.0}},
    {"requires_new_game_node": False},
    {"private": {}}, {"walkthrough": "other.txt"}, {"id": "other"}, {"extra": True},
    {"self_directed": "true"},
])
def test_matching_hash_cannot_authorize_changed_contract(goals, change):
    root, current, _ = goals
    _, _, digest = _archive(root, {**current, **change})
    with pytest.raises(ValueError):
        continuation_audit._goal_bytes("field_training", digest)


@pytest.mark.parametrize("goal_id,digest", [
    ("../field_training", "a" * 64), ("..\\field_training", "a" * 64),
    ("C:\\field_training", "a" * 64), ("/field_training", "a" * 64),
    ("field_training.json", "a" * 64), ("field_training", "../" + "a" * 61),
    ("field_training", "A" * 64), ("field_training", "a" * 63),
    (None, "a" * 64), ("field_training", None),
])
def test_goal_history_rejects_untrusted_paths_and_digests(goals, goal_id, digest):
    with pytest.raises(ValueError, match="identity or digest"):
        continuation_audit._goal_bytes(goal_id, digest)


def test_missing_repository_archive_never_uses_session_copy(goals):
    root, current, _ = goals
    raw = _bytes({**current, "goal_text": "Old directions"})
    digest = hashlib.sha256(raw).hexdigest()
    (root.parent / "goal.json").write_bytes(raw)
    with pytest.raises(FileNotFoundError):
        continuation_audit._goal_bytes("field_training", digest)


def test_shipped_history_has_pinned_hash_and_same_contract():
    digest = "17436834cb50c22185fea4393b5d3360ce02742e0d2af1be58f2c65d78a65847"
    raw = continuation_audit._goal_bytes("field_training", digest)
    assert hashlib.sha256(raw).hexdigest() == digest
    assert "self_directed" not in json.loads(raw)
