import json

import pytest

from vibqa.compare.orchestrator import (
    classify_build_pair_scenario,
    compare_runs,
    compute_compare_cache_key,
    get_cached_or_compare_runs,
    read_cached_compare_report,
)
from vibqa.config import AppConfig
from vibqa.db import Database

_PASS = {"spec": {"effect": "delta", "expected": 5}, "passed": True, "reason": "", "observed": 5}
_FAIL = {**_PASS, "passed": False, "reason": "expected delta 5, observed 0", "observed": 0}


@pytest.fixture
def comparison(tmp_path, request):
    scenario = getattr(request, "param", "s_probe_test")
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path,
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    db.sync_scenarios_from_index([{"name": scenario, "subsystem": "Misc", "exit_frame": 800}])
    run_ids = []
    for engine in ("retail", "viblivion"):
        build_id = db.create_build(engine_kind=engine, label=engine)
        run_ids.append(db.create_run(build_id=build_id, engine_kind=engine, scenario_name=scenario))
    return cfg, db, *run_ids


def _finish(db, run_id, probe):
    db.finish_run(
        run_id,
        status="ok",
        exit_code=0,
        frames_run=800,
        world_entered_frame=700,
        premise_ok=True,
        summary={} if probe is None else {"probe": probe},
    )


@pytest.mark.parametrize(
    ("baseline", "candidate", "reasons"),
    [
        (_PASS, _PASS, []),
        (_PASS, _FAIL, ["Probe candidate failed: expected delta 5, observed 0"]),
        (_FAIL, _PASS, ["Probe baseline failed: expected delta 5, observed 0"]),
        (
            _FAIL,
            _FAIL,
            [
                "Probe baseline failed: expected delta 5, observed 0",
                "Probe candidate failed: expected delta 5, observed 0",
            ],
        ),
        (None, None, ["Probe baseline evidence is missing", "Probe candidate evidence is missing"]),
        (_PASS, {**_PASS, "passed": 1}, ["Probe candidate evidence is invalid"]),
        (_PASS, {**_PASS, "reason": None}, ["Probe candidate evidence is invalid"]),
        (_PASS, {**_PASS, "spec": "delta"}, ["Probe candidate evidence is invalid"]),
        (
            _PASS,
            {**_PASS, "spec": {"effect": "delta"}},
            [
                "Probe baseline and candidate specifications differ",
            ],
        ),
    ],
)
def test_probe_comparison_gate(comparison, baseline, candidate, reasons):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, baseline)
    _finish(db, candidate_id, candidate)

    scorecard = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]

    assert scorecard["probe"] == {
        "baseline": baseline,
        "candidate": candidate,
        "passed": not reasons,
        "status": "unverified" if reasons else "verified",
    }
    assert scorecard["hard_gate_failed"] is bool(reasons)
    assert scorecard["hard_gate_reasons"] == reasons
    if reasons:
        assert scorecard["verdict_label"] == "STATE/SYSTEM FAILURE"


@pytest.mark.parametrize("comparison", ["s_normal"], indirect=True)
def test_ordinary_comparison_ignores_probe_evidence(comparison):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _FAIL)
    _finish(db, candidate_id, _PASS)

    scorecard = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]

    assert "probe" not in scorecard
    assert scorecard["hard_gate_failed"] is False


def test_legacy_cached_probe_report_is_not_used(comparison):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, None)
    _finish(db, candidate_id, None)
    base = db.get_run(baseline_id)
    cand = db.get_run(candidate_id)
    key = compute_compare_cache_key(cfg, base, cand)
    del key["probe"]
    cache_path = cfg.artifacts_dir / f"cmp_{baseline_id}_{candidate_id}" / "compare_report_cache.json"
    cache_path.parent.mkdir()
    cache_path.write_text(
        json.dumps(
            {
                "cache_key": key,
                "report": {"candidate_run": cand, "scorecard": {"hard_gate_failed": False}},
            }
        ),
        encoding="utf-8",
    )

    assert read_cached_compare_report(cfg, baseline_id, candidate_id) is None
    report, _ = get_cached_or_compare_runs(cfg, db, baseline_id, candidate_id)
    assert report["scorecard"]["probe"]["passed"] is False
    current = read_cached_compare_report(cfg, baseline_id, candidate_id)
    assert current["scorecard"]["probe"]["passed"] is False


def test_cache_key_tracks_probe_evidence_without_other_metadata_changes(comparison):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _PASS)
    _finish(db, candidate_id, _PASS)
    base = db.get_run(baseline_id)
    cand = db.get_run(candidate_id)
    before = compute_compare_cache_key(cfg, base, cand)
    cand["summary"]["probe"] = _FAIL
    after = compute_compare_cache_key(cfg, base, cand)

    assert before != after


def _fight(dead, *, control=False):
    return {
        "spec": {"kind": "combat", "target": "00000042", "control": control, "save_sha256": "a" * 64},
        "attack_delivered": not control,
        "snapshot_sha256": "b" * 64,
        "dead_before": False,
        "dead_after": dead,
        "passed": dead != control,
        "reason": "verified" if dead != control else "target life state did not match",
    }


@pytest.mark.parametrize("base_dead,cand_dead", [(True, False), (False, True), (False, False)])
def test_clean_measured_survival_is_visible_without_a_system_failure(comparison, base_dead, cand_dead):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _fight(base_dead))
    _finish(db, candidate_id, _fight(cand_dead))
    report = compare_runs(cfg, db, baseline_id, candidate_id)
    card = report["scorecard"]
    assert not card["probe"]["passed"]
    assert not card["hard_gate_failed"]
    assert card["probe"]["status"] == ("replay_variation" if base_dead != cand_dead else "unreproduced")
    assert card["verdict_label"] == ("DIVERGED" if base_dead != cand_dead else "INCONCLUSIVE")
    card["headline_pct"] = 100.0
    assert classify_build_pair_scenario(
        run_a={"status": "ok"}, run_b={"status": "ok"}, direct_report=report, retail_delta={}
    )[0] == "CHANGED"


@pytest.mark.parametrize(
    "baseline,candidate",
    [
        (_fight(False, control=True), _fight(True, control=True)),
        (_fight(True), {**_fight(False), "dead_before": True}),
        (_fight(True), {**_fight(False), "dead_after": None}),
        (_fight(True), {**_fight(False), "passed": True}),
        (_fight(True), {**_fight(False), "attack_delivered": False}),
        (_fight(True), {**_fight(False), "snapshot_sha256": "a" * 64}),
        (_fight(True), {**_fight(False), "spec": {**_fight(False)["spec"], "target": "00000043"}}),
    ],
)
def test_survival_cannot_excuse_invalid_evidence_or_a_failed_control(comparison, baseline, candidate):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, baseline)
    _finish(db, candidate_id, candidate)
    card = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]
    assert card["hard_gate_failed"] and not card["probe"]["passed"]


def test_replay_variation_does_not_hide_a_crash(comparison):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _fight(True))
    db.finish_run(
        candidate_id,
        status="failed",
        exit_code=1,
        frames_run=800,
        world_entered_frame=700,
        premise_ok=True,
        summary={"probe": _fight(False)},
    )
    card = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]
    assert card["hard_gate_failed"] and card["verdict_label"] == "STATE/SYSTEM FAILURE"
    assert any("Stability" in reason for reason in card["hard_gate_reasons"])


def _reading(spec=None, *, control=False):
    from vibqa.compare.ess_diff import ATTRIBUTE_NAMES

    initial = {
        **dict.fromkeys(ATTRIBUTE_NAMES, 0), "Skill Increases": 6, "Books Read": 5, "Skill Books Read": 2,
        "Items Stolen": 1, "Current Bounty": 0, "Largest Bounty": 15,
    }
    earned = {**initial, "Endurance": 1, "Skill Increases": 7, "Books Read": 6, "Skill Books Read": 3}
    return {
        "spec": spec or {"kind": "skill_book", "skill": "Armorer", "book_base": "000243D9",
                         "control": control, "save_sha256": "a" * 64},
        "activate_delivered": not control, "snapshot_sha256": "b" * 64, "passed": True, "reason": "verified",
        "skill": "Armorer", "book_base": "000243D9", "level_before": 1, "level_after": 1,
        "skill_before": 10, "skill_after": 10 if control else 11, "other_rank_changes": {},
        "book_count_before": 0, "book_count_after": 0,
        "credit_before": initial, "credit_after": dict(initial) if control else earned,
    }


@pytest.mark.parametrize("control", [False, True])
def test_comparison_accepts_measured_skill_books_and_omissions(comparison, control):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _reading(control=control))
    _finish(db, candidate_id, _reading(control=control))
    card = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]
    assert card["probe"]["passed"] and not card["hard_gate_failed"]


@pytest.mark.parametrize("control, field, value", [
    (False, "skill", "Block"), (False, "book_base", "000243E8"), (False, "activate_delivered", False),
    (False, "snapshot_sha256", "a" * 64), (False, "snapshot_sha256", None), (False, "skill_after", 10),
    (False, "other_rank_changes", {"Blade": 1}), (False, "book_count_after", 1),
    (False, "book_count_before", None), (False, "level_after", 2), (True, "skill_after", 11),
    (True, "activate_delivered", True),
    (False, "credit_before", None), (True, "credit_after", {}),
])
def test_book_comparison_rejects_uncorroborated_success(comparison, control, field, value):
    cfg, db, baseline_id, candidate_id = comparison
    evidence = _reading(control=control)
    _finish(db, baseline_id, evidence)
    _finish(db, candidate_id, {**evidence, field: value})
    card = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]
    assert card["hard_gate_failed"] and not card["probe"]["passed"]
    assert card["hard_gate_reasons"] == ["Probe candidate lacks consistent skill book evidence"]


@pytest.mark.parametrize("comparison", ["s_probe_skill_book_armorer"], indirect=True)
def test_book_comparison_rejects_two_passing_attestations_for_another_kind(comparison):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _fight(True))
    _finish(db, candidate_id, _fight(True))
    card = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]
    assert card["hard_gate_failed"] and not card["probe"]["passed"]
    assert len(card["hard_gate_reasons"]) == 2
    assert all("wrong interaction kind" in reason for reason in card["hard_gate_reasons"])


@pytest.mark.parametrize("control", [False, True])
def test_inventory_neutral_reading_cannot_hide_a_theft(comparison, control):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _reading(control=control))
    other = _reading(control=control)
    other["credit_after"]["Items Stolen"] += 1
    _finish(db, candidate_id, other)
    card = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]
    assert card["hard_gate_failed"] and not card["probe"]["passed"]


@pytest.mark.parametrize("change", ["rank", "Books Read", "Endurance", "Current Bounty"])
def test_book_comparison_requires_agreement_about_the_shared_seed(comparison, change):
    cfg, db, baseline_id, candidate_id = comparison
    _finish(db, baseline_id, _reading())
    other = _reading()
    if change == "rank":
        other.update(skill_before=11, skill_after=12)
    else:
        for key in ("credit_before", "credit_after"):
            other[key][change] += 1
    _finish(db, candidate_id, other)
    card = compare_runs(cfg, db, baseline_id, candidate_id)["scorecard"]
    assert card["hard_gate_failed"] and not card["probe"]["passed"]
    assert card["hard_gate_reasons"] == ["Probe baseline and candidate disagree on the skill book checkpoint"]
