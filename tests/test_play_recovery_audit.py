"""Automatic recovery is provenance to verify, not an exemption from clean-play audit."""

import json
from copy import deepcopy

import pytest

from vibqa.play import continuation_audit as audit


def _edge():
    prior = dict(session_id="prior", created_at="2026-12-16T10:00:00+00:00", from_node="seed",
                 goal="field_training", driver="codex-cli", model="terra",
                 options=dict(max_turns=100, max_active_ms=10000, wall_limit_s=1000,
                              from_node="seed", recovery=None, skip_idle_check=False, width=640))
    result = dict(stop_reason="dead", failure_context=dict(reason="dead"), sandbox_removed=True,
                  oblivion_processes_after=[], model_turns=10, virtual_ms=1000, wall_s=100,
                  finished_at="2026-12-16T10:01:40+00:00", nodes=[])
    current = deepcopy(prior)
    current.update(session_id="retry", created_at="2026-12-16T10:01:41+00:00")
    current["options"].update(max_turns=90, max_active_ms=9000, wall_limit_s=899,
                              recovery=dict(session_id="prior", reason="dead", failure=dict(reason="dead")))
    return current, prior, result


def test_correct_automatic_cli_recovery_edge_and_latest_checkpoint():
    current, prior, result = _edge()
    retried = set()
    audit._recovery_edge(current, prior, result, retried)
    assert retried == {"seed"}
    result["nodes"] = [dict(node_id="prior_t00009"), dict(error="not saved")]
    current["from_node"] = current["options"]["from_node"] = "prior_t00009"
    audit._recovery_edge(current, prior, result, retried)
    assert retried == {"seed", "prior_t00009"}


def test_development_recovery_allows_independently_audited_prompt_revision():
    current, prior, result = _edge()
    prior["prompt_sha256"] = "a" * 64
    current["prompt_sha256"] = "b" * 64
    audit._recovery_edge(current, prior, result, set())


@pytest.mark.parametrize("key", ["max_turns", "max_active_ms", "wall_limit_s"])
def test_disabled_limit_cannot_be_changed_during_recovery(key):
    current, prior, result = _edge()
    current["options"][key] = None
    with pytest.raises(ValueError):
        audit._recovery_edge(current, prior, result, set())
    prior["options"][key] = None
    audit._recovery_edge(current, prior, result, set())
    current["options"][key] = 20
    with pytest.raises(ValueError):
        audit._recovery_edge(current, prior, result, set())


@pytest.mark.parametrize("change", [
    "failure", "reason", "model", "width", "turns", "active", "wall", "chronology",
    "branch", "leftover", "sandbox", "reused_node", "bool_budget", "write_error", "extra_recovery",
    "goal_revision", "walkthrough",
])
def test_forged_changed_or_unrelated_recovery_edges_fail(change):
    current, prior, result = _edge()
    retried = set()
    if change == "failure":
        current["options"]["recovery"]["failure"] = {}
    elif change == "reason":
        result["stop_reason"] = "max_turns"
    elif change == "model":
        current["model"] = "other"
    elif change == "width":
        current["options"]["width"] = 800
    elif change == "turns":
        current["options"]["max_turns"] = 100
    elif change == "active":
        current["options"]["max_active_ms"] = 10000
    elif change == "wall":
        current["options"]["wall_limit_s"] = 1000
    elif change == "chronology":
        current["created_at"] = "2026-12-16T09:59:00+00:00"
    elif change == "branch":
        current["from_node"] = current["options"]["from_node"] = "unrelated"
    elif change == "leftover":
        result["oblivion_processes_after"] = [123]
    elif change == "sandbox":
        result["sandbox_removed"] = False
    elif change == "reused_node":
        retried.add("seed")
    elif change == "bool_budget":
        result["model_turns"] = True
    elif change == "write_error":
        result["result_write_error"] = "failed"
    elif change == "goal_revision":
        current["goal_sha256"] = "b" * 64
    elif change == "walkthrough":
        current["walkthrough"] = {"text": "Changed knowledge"}
    else:
        current["options"]["recovery"]["extra"] = "untrusted"
    with pytest.raises(ValueError):
        audit._recovery_edge(current, prior, result, retried)


@pytest.mark.parametrize("source", ["../outside", ".", "..", "retry", None])
def test_malformed_paths_and_cyclic_recoveries_rejected_before_read(tmp_path, source):
    current, _, _ = _edge()
    current["options"]["recovery"]["session_id"] = source
    with pytest.raises(ValueError, match="cyclic recovery source"):
        audit.load_attempt(tmp_path / "retry", current)


def test_predecessor_must_pass_independent_audit(tmp_path, monkeypatch):
    current, prior, _ = _edge()
    path = tmp_path / "prior"
    path.mkdir()
    (path / "manifest.json").write_text(json.dumps(prior))
    visited = []

    def reject(folder, manifest):
        visited.append(folder.name)
        raise ValueError("assisted predecessor")

    monkeypatch.setattr(audit, "_load_single", reject)
    with pytest.raises(ValueError, match="assisted predecessor"):
        audit.load_attempt(tmp_path / "retry", current)
    assert visited == ["prior"]


def test_multiple_attempt_cycle_rejected_without_auditing(tmp_path):
    current, prior, _ = _edge()
    prior["options"]["recovery"] = dict(session_id="retry", reason="dead", failure={})
    path = tmp_path / "prior"
    path.mkdir()
    (path / "manifest.json").write_text(json.dumps(prior))
    with pytest.raises(ValueError, match="cyclic"):
        audit.load_attempt(tmp_path / "retry", current)


def test_chain_cannot_exceed_retries_the_cli_can_launch(tmp_path):
    current, _, _ = _edge()
    for sid, parent in (("prior", "p2"), ("p2", "p3"), ("p3", "p4")):
        path = tmp_path / sid
        path.mkdir()
        recovery = dict(session_id=parent, reason="dead", failure={})
        (path / "manifest.json").write_text(json.dumps(dict(options=dict(recovery=recovery))))
    with pytest.raises(ValueError, match="exceeds"):
        audit.load_attempt(tmp_path / "retry", current)


def test_failure_context_in_decisions_must_match_the_verified_edge():
    current, _, _ = _edge()
    link = current["options"]["recovery"]
    rows = [dict(actor="model", model_turn=i, model_obs={"previous_attempt": link}) for i in range(4)]
    audit._check_context(rows, link)
    rows[-1]["model_obs"] = {}
    audit._check_context(rows, link)
    with pytest.raises(ValueError, match="failure context"):
        audit._check_context(rows, None)
    rows[1]["model_obs"] = {}
    with pytest.raises(ValueError, match="failure context"):
        audit._check_context(rows, link)
    rows[1]["model_obs"] = {"previous_attempt": {**link, "reason": "stalled"}}
    with pytest.raises(ValueError, match="failure context"):
        audit._check_context(rows, link)
