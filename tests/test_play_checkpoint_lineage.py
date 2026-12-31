"""Continuation checkpoints must remain connected to a verified title start."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from tests.test_play_checkpoints import StubSession
from tests.test_play_clean_nodes import _append_checkpoint, _fixture, _write, _write_rows
from vibqa.play import checkpoints
from vibqa.play.session import PlayOptions

_CONTINUATION = "deliver_amulet"


def _node_path(root: Path, node: dict) -> Path:
    return checkpoints.nodes_root(root) / node["node_id"] / "node.json"


def _set_goal(root: Path, node: dict, goal: str) -> None:
    manifest_path = root / node["session_id"] / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["goal"] = node["goal"] = goal
    _write(manifest_path, manifest)
    _write(_node_path(root, node), node)


def test_continuation_accepts_multiple_checkpoints_and_can_resume_again(tmp_path: Path) -> None:
    root, _ = _fixture(tmp_path, "title", plan=None)
    first, rows = _fixture(tmp_path, "amulet", parent=root, plan=None)
    _set_goal(tmp_path, first, _CONTINUATION)
    followup = _append_checkpoint(tmp_path, first, rows)
    _write_rows(tmp_path / "amulet", rows)
    resumed, _ = _fixture(tmp_path, "amulet_resumed", parent=followup, plan=None)
    _set_goal(tmp_path, resumed, _CONTINUATION)

    assert checkpoints.clean_progress(tmp_path, resumed) == {
        "matched": [],
        "assisted": False,
        "plan": None,
    }


def test_continuation_cannot_claim_a_title_root(tmp_path: Path) -> None:
    root, _ = _fixture(tmp_path, "title", plan=None)
    _set_goal(tmp_path, root, _CONTINUATION)

    with pytest.raises(ValueError, match="must start with the new_game goal"):
        checkpoints.clean_progress(tmp_path, root)


@pytest.mark.parametrize(
    ("look", "fine"),
    [
        ({"mode": 2, "top_menu": 1011}, True),  # a DLC notice, as in batch1_neutral_002
        ({"mode": 2, "top_menu": 1044}, False),  # the title
        ({"mode": 2, "top_menu": 1007}, False),
        ({"mode": 2, "top_menu": 1011, "cell_id": "0000BEEF"}, False),
    ],
)
def test_a_notice_may_be_up_before_the_first_look(tmp_path: Path, look: dict, fine: bool) -> None:
    root, _ = _fixture(tmp_path, "title", plan=None)
    node, rows = _fixture(tmp_path, "amulet", parent=root, plan=None)
    _set_goal(tmp_path, node, _CONTINUATION)
    rows[0]["before"] = {**rows[0]["before"], **look}
    _write_rows(tmp_path / "amulet", rows)
    if fine:
        assert checkpoints.clean_progress(tmp_path, node)["matched"] == []
    else:
        with pytest.raises(ValueError, match="parent save's cell"):
            checkpoints.clean_progress(tmp_path, node)


def test_every_node_in_a_session_matches_its_manifest_goal(tmp_path: Path) -> None:
    root, _ = _fixture(tmp_path, "title", plan=None)
    first, rows = _fixture(tmp_path, "amulet", parent=root, plan=None)
    _set_goal(tmp_path, first, _CONTINUATION)
    followup = _append_checkpoint(tmp_path, first, rows)
    _write_rows(tmp_path / "amulet", rows)
    # Only the older of the two checkpoints claims a different goal.
    first["goal"] = "new_game"
    _write(_node_path(tmp_path, first), first)

    with pytest.raises(ValueError, match="manifest goal does not match"):
        checkpoints.clean_progress(tmp_path, followup)


@pytest.mark.parametrize(
    ("fault", "error"),
    [("missing_snapshot", "clean checkpoint snapshot"), ("seed", "seeded ancestry"), ("marker", "marker")],
)
def test_continuation_rejects_incomplete_or_assisted_provenance(
    tmp_path: Path, fault: str, error: str
) -> None:
    root, _ = _fixture(tmp_path, "title", plan=None)
    node, rows = _fixture(tmp_path, "amulet", parent=root, plan=None)
    _set_goal(tmp_path, node, _CONTINUATION)
    if fault == "missing_snapshot":
        del node["clean_progress"]
        _write(_node_path(tmp_path, node), node)
    elif fault == "seed":
        path = tmp_path / "amulet" / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["options"]["start_seed"] = 12
        _write(path, manifest)
    elif fault == "marker":
        rows[0]["action"] = {"type": "go_to", "marker": 1}
        _write_rows(tmp_path / "amulet", rows)

    with pytest.raises(ValueError, match=error):
        checkpoints.clean_progress(tmp_path, node)


@pytest.mark.parametrize("assisted_session", ["title", "amulet"])
def test_continuation_preserves_assistance_attribution(tmp_path: Path, assisted_session: str) -> None:
    root, _ = _fixture(
        tmp_path, "title", actor="human" if assisted_session == "title" else "model", plan=None
    )
    node, _ = _fixture(
        tmp_path, "amulet", parent=root, actor="human" if assisted_session == "amulet" else "model", plan=None
    )
    _set_goal(tmp_path, node, _CONTINUATION)

    assert checkpoints.clean_progress(tmp_path, node)["assisted"] is True


def test_commit_persists_continuation_proof(tmp_path: Path) -> None:
    session = StubSession(tmp_path)
    session.opt = PlayOptions(goal=_CONTINUATION, senses=3)
    check, launches = {"ok": True}, [{"attempt": 0}]
    session.manifest = {"first_obs_check": check, "launches": launches}
    root = tmp_path / "tree"
    node = checkpoints.commit(session, root, trigger={}, parent="title_t00001")

    written = checkpoints.load(root, node["node_id"], verify=True)
    assert written["goal"] == _CONTINUATION
    assert written["clean_progress"] == {
        "first_obs_check": check,
        "launches": launches,
        "plan": None,
        "matched": [],
    }


def test_what_is_remembered_of_a_history_outlives_a_change_of_words(tmp_path):
    """AI-670: each change in the healing code cost 164 seconds at the next start of every character."""
    def code(text, stamp, only=()):
        (tmp_path / "x.py").write_text(text, encoding="utf-8")
        return checkpoints._code(tmp_path / "x.py", stamp, only)

    first = code('def a():\n    """One."""\n    return 1\n\ndef b():\n    return 2\n', 1)
    assert first == code('# why\ndef a():\n    """Two."""\n    return 1\n\ndef b():\n    return 2\n', 2)
    assert first != code("def a():\n    return 3\n\ndef b():\n    return 2\n", 3)
    part = code("def a():\n    return 1\n\ndef b():\n    return 2\n", 4, ("a",))
    assert part == code("def a():\n    return 1\n\ndef b():\n    return 9\n", 5, ("a",))
    table = code("A = {1: 2}\nB = 3\n", 6, ("A",))
    assert table == code("A = {1: 2}\nB = 4\n", 7, ("A",)) != code("A = {1: 3}\nB = 3\n", 8, ("A",))


def test_the_check_uses_no_more_of_a_file_than_is_watched():
    package = Path(checkpoints.__file__).resolve().parents[1]
    for name, watched in checkpoints._CHECKED_PART.items():
        module = Path(name).stem
        tree = ast.parse((package / name).read_text(encoding="utf-8"))
        names = set().union(*map(checkpoints._names, tree.body))
        assert set(watched) <= names
        used = set()
        for other in checkpoints._CHECKED_BY:
            text = (package / other).read_text(encoding="utf-8")
            used |= set(re.findall(rf"\b{module}\.([a-zA-Z_]\w*)", text))
            used |= {a.name for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom)
                     and n.module == f"vibqa.play.{module}" for a in n.names}
            # Only for the answer of a model in a running game
            assert other == "play/protocol.py" or "validate_reply" not in text
        inside = {c.id for n in tree.body if checkpoints._names(n) & set(watched) for c in ast.walk(n)
                  if isinstance(c, ast.Name)}
        assert (used | inside) & names <= {*watched, "validate_reply_v3"}


def test_each_career_keeps_its_own_results(tmp_path, monkeypatch):
    """A session of hours stays in one place while the others start again and again (AI-1049)."""
    monkeypatch.setattr(checkpoints, "REMEMBERED", 2)
    mine = checkpoints._home(tmp_path, "batch1_good_186_t05463")
    other = checkpoints._home(tmp_path, "vanilla_new_evil_021_t00012")
    assert (mine.name, other.name) == ("batch1_good", "vanilla_new_evil") and mine.parent == other.parent
    checkpoints._remember(mine, "old", {"plan": 1})
    for n in range(4):
        checkpoints._remember(other, str(n), {})
        checkpoints._trim(other)
    assert checkpoints._recall(mine, "old") == {"plan": 1} and len(list(other.glob("*.pkl"))) == 2
