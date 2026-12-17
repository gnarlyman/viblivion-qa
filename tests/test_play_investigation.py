"""Adversarial controls for checkpoint replay, evidence pairing and permanent registration."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_probe_compare import _reading
from vibqa import probes
from vibqa.cli import _confirmed_with_scripts, _parser
from vibqa.compare.state_diff import StateSample
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.play.investigation import _name, _promote, assess
from vibqa.scenarios import load_scenario_index

SAVE = b"checkpoint"
CASE = {
    "session_id": "fresh",
    "node_id": "fresh_t00004",
    "turn": 6,
    "model_turn": 3,
    "git_sha": "a" * 40,
    "label": "Test door",
    "source": "00000001",
    "destination": "00000002",
    "target": "00000003",
    "position": [1, 2, 3],
    "key_frames": 3,
    "save_sha256": hashlib.sha256(SAVE).hexdigest(),
}


def _track(*, activate: bool, start: int = 890, stop: int = 960) -> list[StateSample]:
    return [
        StateSample(
            frame=i,
            world_frame=i - 745,
            mode=1,
            cell_id=CASE["destination"] if activate and i >= 902 else CASE["source"],
            cflags=1,
            pos=(1, 2, 3),
            rot=(0, 0),
        )
        for i in range(start, stop)
    ]


@pytest.mark.parametrize("shim", [False, True])
def test_each_engine_has_to_establish_causality(tmp_path, shim):
    log = tmp_path / "input.log"
    if shim:
        omitted = "exit: events_delivered=0/0 post_quit_presents=0\n"
        pressed = (
            "IN f=200 rel=155 kbd dik=0x39 sc=44 down\n"
            "IN f=205 rel=158 kbd dik=0x39 sc=44 up\n"
            "exit: events_delivered=2/2 post_quit_presents=0\n"
        )
    else:
        omitted = "IN frame=622 btn 0 up\n"
        pressed = omitted + "IN frame=900 kbd dik=57 down\nIN frame=1003 kbd dik=57 up\n"

    def check(samples, control=False, content=None):
        spec = probes.make_spec(CASE, control=control)
        log.write_text((omitted if control else pressed) if content is None else content)
        return probes.evaluate(spec, samples, shim=shim, input_log=log, trigger_frame=155 if shim else None)[
            "passed"
        ]

    # Retail logs the corresponding state one Present later.
    start = 890 if shim else 891
    use = _track(activate=True, start=start, stop=start + 70)
    omit = _track(activate=False, start=start, stop=start + 70)
    assert check(use) and check(omit, True)
    assert not check(omit) and not check(use, True)
    assert not check(use, content=omitted) and not check(omit, True, pressed)
    assert not check(use, content=pressed.replace("down", "up"))
    assert not check(omit, True, "")
    assert not check(omit[:-1], True)
    assert not check(omit[:14] + omit[15:], True)
    assert not check(use[1:])
    assert not check(use[: 902 - start + 9])  # only nine gameplay samples in destination
    assert not check(use[:16] + use[17:22])
    assert not check([replace(s, mode=2) if s.cell_id == CASE["destination"] else s for s in use])
    for change in ({"pos": (50, 0, 0)}, {"cell_id": "00000004"}, {"mode": 2}):
        assert not check([replace(use[0], **change), *use[1:]])
    use[11] = replace(use[11], cell_id="00000004", mode=2)
    assert not check(use)
    if shim:
        assert not probes.evaluate(probes.make_spec(CASE, control=True), omit, shim=True, input_log=log)[
            "passed"
        ]


def _experiment(names=None):
    planned, rows, runs = {}, {}, {}
    for i in range(4):
        name = names[i] if names else f"s_probe_{i}"
        spec = planned[name] = probes.make_spec(CASE, control=i >= 2)
        gate = {"passed": True}
        row = rows[name] = {
            "probe": gate,
            "hard_gate_failed": False,
            "status": "ok",
            "verdict_label": "NEAR_MATCH" if spec["control"] else "PARTIAL_MATCH",
        }
        for engine, side in (("retail", "baseline"), ("viblivion", "candidate")):
            rid = row[side + "_run_id"] = len(runs) + 1
            result = gate[side] = {"spec": spec, "passed": True, "activate_delivered": not spec["control"]}
            runs[rid] = {
                "engine_kind": engine,
                "build_id": 7 if side == "candidate" else 1,
                "status": "ok",
                "scenario_name": name,
                "host_clean": True,
                "premise_ok": True,
                "summary": {
                    "probe": result,
                    "headless_active": True,
                    "shots_expected": 3,
                    "shots_captured": 3,
                },
            }
    sweep = {"finished_at": "done", "results": rows, "harness_mode": "shim", "build_id": 7}
    return planned, sweep, runs


def test_only_repeated_paired_evidence_can_pass():
    planned, sweep, runs = _experiment()
    db = SimpleNamespace(get_run=runs.get)
    check = assess(db, planned, sweep, 7)
    assert check["passed"] and check["comparisons_for_review"] == []
    assert check["similarity_differences"] == ["s_probe_0", "s_probe_1"]
    assert check["priority"] == "none"
    assert not assess(db, {}, {**sweep, "results": {}}, 7)["passed"]
    assert not assess(db, planned, sweep, 8)["passed"]
    rows = sweep["results"]
    pins = {name: row["baseline_run_id"] for name, row in rows.items()}
    assert not assess(db, planned, sweep, 7, pinned=pins)["passed"]
    sweep["golden_pinned"] = pins
    assert assess(db, planned, sweep, 7, pinned=pins)["passed"]
    sweep["golden_pin_fallbacks"] = {"s_probe_3": "wrong script"}
    assert not assess(db, planned, sweep, 7, pinned=pins)["passed"]
    for obj, key, value in [
        (rows["s_probe_0"], "hard_gate_failed", True),
        (rows["s_probe_1"], "candidate_run_id", 2),
        (runs[5], "host_clean", False),
        (runs[6]["summary"], "headless_active", False),
        (runs[3]["summary"], "shots_captured", 1),
        (runs[7]["summary"]["probe"], "passed", False),
        (runs[8]["summary"]["probe"], "spec", planned["s_probe_1"]),
        (planned["s_probe_3"], "control", False),
        (planned["s_probe_3"], "key_frames", 9),
    ]:
        saved, obj[key] = obj[key], value
        assert not assess(db, planned, sweep, 7)["passed"], key
        obj[key] = saved


@pytest.mark.parametrize("run_id, field", [
    (2, "snapshot_sha256"), (4, "skill"), (8, "book_count_after"), (8, "different_seed"),
    (2, "credit_before"), (6, "credit_after"), (8, "different_credit"),
])
def test_investigation_reassesses_book_measurements(run_id, field):
    planned, sweep, runs = _experiment()
    for spec in planned.values():
        spec.update(kind="skill_book", skill="Armorer", book_base="000243D9")
    for run in runs.values():
        check = run["summary"]["probe"]
        spec = check["spec"]
        check.update(_reading(spec, control=spec["control"]))
    db = SimpleNamespace(get_run=runs.get)
    assert assess(db, planned, sweep, 7)["passed"]

    # The run and sweep still agree on the purported result. Missing measurements
    # must prevent promotion even when both marked this evidence as passing.
    check = runs[run_id]["summary"]["probe"]
    if field == "different_credit":
        for key in ("credit_before", "credit_after"):
            check[key]["Books Read"] += 1
        reason = "disagree on the starting checkpoint"
    elif field == "different_seed":
        check.update(skill_before=12, skill_after=12)
        reason = "disagree on the starting checkpoint"
    else:
        check.pop(field)
        reason = "lacks consistent skill book evidence"
    result = assess(db, planned, sweep, 7)
    assert not result["passed"] and result["outcome"] == "inconclusive"
    assert any(reason in item for item in result["reasons"])


def test_promotion_rechecks_verified_bytes_and_registers_confirmed_shim_only(tmp_path: Path):
    cfg = AppConfig(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "artifacts")
    trial = replace(cfg, repo_root=tmp_path / "trial")
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    sc = cfg.scenarios_dir
    sc.mkdir(exist_ok=True)
    index = sc / "index.json"
    index.write_text('{"scenarios":[]}')
    name = _name(CASE)
    spec = probes.make_spec(CASE, control=False)
    path = trial.scenarios_dir / "scripts" / f"{name}_use_1.txt"
    path.parent.mkdir(parents=True)
    fixture = probes.fixture_path(trial.scenarios_dir, spec)
    fixture.parent.mkdir()
    fixture.write_bytes(SAVE)
    body = probes.script(spec).encode()
    path.write_bytes(body + b"990 wait\n")
    with pytest.raises(ValueError, match="timeline"):
        _promote(cfg, CASE, trial, {"passed": True})
    path.write_bytes(body)
    with pytest.raises(ValueError, match="unverified"):
        _promote(cfg, CASE, trial, {"passed": False})
    assert json.loads(index.read_bytes())["scenarios"] == []
    assert _promote(cfg, CASE, trial, {"passed": True}) == name
    assert probes.read_probe(sc, name) == spec
    assert db.get_scenario(name)["status"] == "confirmed"
    confirmed = load_scenario_index(sc)
    assert confirmed[0]["source_sha256"] == hashlib.sha256(body).hexdigest()
    assert _confirmed_with_scripts(cfg, confirmed, shim=True) == confirmed
    assert not _confirmed_with_scripts(cfg, confirmed, shim=False)
    with pytest.raises(ValueError, match="replace"):
        _promote(cfg, CASE, trial, {"passed": True})
    probes.fixture_path(sc, spec).write_bytes(b"changed")
    with pytest.raises(ValueError, match="checkpoint"):
        probes.read_probe(sc, name)


def test_investigation_is_opt_in_before_writing():
    cmd = ["play", "investigate", "--build-id", "6", "session1"]
    assert not _parser().parse_args(cmd).promote
    with pytest.raises(SystemExit):
        _parser().parse_args(cmd + ["--promote", "--discover-only"])
    assert _parser().parse_args(cmd + ["--promote", "--resume-comparison", "a" * 32]).promote


@pytest.fixture
def pending_comparison(tmp_path, monkeypatch):
    from vibqa.play import investigation as inv

    cfg = AppConfig(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "artifacts")
    args = _parser().parse_args([
        "play", "investigate", "--build-id", "135", "--compare-build-id", "151",
        "--resume-comparison", "b" * 32, "fresh",
    ])
    work = cfg.artifacts_root / "ai_investigations" / args.resume_comparison
    trial = replace(cfg, artifacts_root=work, repo_root=work)
    sc = trial.scenarios_dir
    planned, entries = inv._plan(CASE)
    for name, spec in planned.items():
        inv._store(sc / "scripts" / f"{name}.txt", probes.script(spec).encode("ascii"))
    inv._store(probes.fixture_path(sc, CASE), SAVE)
    (sc / "index.json").write_text(json.dumps({"scenarios": entries}), encoding="utf-8")
    _, sweep, runs = _experiment(list(planned))
    sweep["build_id"] = 1
    for run in runs.values():
        if run["engine_kind"] == "viblivion":
            run["build_id"] = 1
    db_rows = [(i,) for i in runs]
    batches = [("sweep", "done", 4, 4, 0)]

    @contextmanager
    def connect():
        def execute(sql):
            if "FROM builds" in sql:
                return [(1,), (6,)]
            return db_rows if "FROM runs" in sql else batches

        yield SimpleNamespace(execute=execute)

    db = SimpleNamespace(get_run=runs.get, connect=connect)
    report = {
        "candidates": [CASE], "rejected": [], "selected": CASE, "build_id": 135, "trial_build_id": 1,
        "exe_sha256": "initial", "verification": assess(db, planned, sweep, 1),
    }
    path = work / "investigation.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    (work / "sweep.json").write_text(json.dumps(sweep), encoding="utf-8")
    source = inv.sessions_root(cfg) / "fresh" / "result.json"
    inv._store(source, b'{"run":{"exe_sha256":"initial"}}')
    builds = {
        135: {"git_sha": CASE["git_sha"], "exe_path": "one", "exe_sha256": "initial"},
        151: {"git_sha": "b" * 40, "exe_path": "two", "exe_sha256": "second"},
    }

    def get_build(db, ident):
        origin = {1: 135, 6: 151}.get(ident, ident)
        return {**builds[origin], "id": ident, "meta": {"source_build": origin}}

    monkeypatch.setattr(inv, "_trial_config", lambda *_: trial)
    monkeypatch.setattr(inv, "_ReadOnlyDatabase", lambda *_: db)
    monkeypatch.setattr(inv, "_build", get_build)
    monkeypatch.setattr(inv, "shim_headless", lambda: True)
    monkeypatch.setattr(inv, "_verify_golden_pins", lambda *_: None)
    discovery = {"candidates": [CASE]}
    monkeypatch.setattr(inv, "discover", lambda *_: discovery)
    return SimpleNamespace(
        inv=inv, cfg=cfg, args=args, path=path, planned=planned, sweep=sweep, runs=runs,
        sc=sc, db_rows=db_rows, discovery=discovery, source=source,
    )


@pytest.mark.parametrize("fallback", [False, True])
def test_resume_promotes_only_with_verified_pins(pending_comparison, monkeypatch, fallback):
    p = pending_comparison
    p.args.promote = True
    calls = []
    promoted = []
    monkeypatch.setattr(p.inv, "_require_capacity", lambda cfg, count: calls.append((cfg, count)))
    monkeypatch.setattr(p.inv, "_promote", lambda cfg, case, *_: promoted.append(case) or _name(case))

    def sweep(trial, build, planned, path, *, golden=None):
        assert calls == [(p.cfg, 4)]
        assert trial.artifacts_root == p.path.parent
        assert (build, planned, path, golden) == (
            6, p.planned, p.path.parent / "comparison.json", p.path.parent / "sweep.json",
        )
        rows = {}
        for name, row in p.sweep["results"].items():
            rid = row["candidate_run_id"]
            p.runs[rid + 10] = {**p.runs[rid], "build_id": 6}
            rows[name] = {**row, "candidate_run_id": rid + 10}
        return {
            **p.sweep, "build_id": 6, "results": rows,
            "golden_pinned": {name: row["baseline_run_id"] for name, row in rows.items()},
            "golden_pin_fallbacks": {next(iter(rows)): "stale"} if fallback else {},
        }

    monkeypatch.setattr(p.inv, "_sweep", sweep)
    assert p.inv.investigate(p.cfg, p.args) == int(fallback)
    updated = json.loads(p.path.read_bytes())
    assert updated["passed"] is not fallback and updated["comparison"]["trial_build_id"] == 6
    assert promoted == ([] if fallback else [CASE])
    with pytest.raises(ValueError, match="already completed"):
        p.inv.investigate(p.cfg, p.args)


def test_busy_host_leaves_comparison_retryable(pending_comparison, monkeypatch):
    p = pending_comparison
    before = p.path.read_bytes()

    def block(*_):
        raise RuntimeError("Host busy")

    monkeypatch.setattr(p.inv, "_require_capacity", block)
    monkeypatch.setattr(p.inv, "_sweep", lambda *a, **kw: pytest.fail("busy host reached sweep"))
    with pytest.raises(RuntimeError, match="Host busy"):
        p.inv.investigate(p.cfg, p.args)
    assert p.path.read_bytes() == before
    with p.inv._comparison_lock(p.path.parent):
        assert (p.path.parent / "comparison-resume.lock").is_file()


def test_comparison_lock_excludes_other_processes_and_survives_abrupt_exit(tmp_path):
    from vibqa.play.investigation import _comparison_lock

    # An empty file from an earlier owner must neither block the new owner nor be removed.
    lock = tmp_path / "comparison-resume.lock"
    lock.write_bytes(b"")
    child = """
import os
import sys
from pathlib import Path
from vibqa.play.investigation import _comparison_lock

try:
    with _comparison_lock(Path(sys.argv[1])):
        os._exit(0)
except RuntimeError as exc:
    if 'already in progress' not in str(exc):
        raise
    raise SystemExit(13)
"""
    command = [sys.executable, "-c", child, str(tmp_path)]
    with _comparison_lock(tmp_path):
        assert subprocess.run(command, timeout=15, check=False).returncode == 13
    subprocess.run(command, timeout=15, check=True)
    with _comparison_lock(tmp_path):
        assert lock.is_file()
    assert lock.read_bytes() == b""


@pytest.mark.parametrize("fault, reason", [
    ("id", "Invalid investigation ID"), ("session", "same source sessions"),
    ("selection", "were not rediscovered"), ("source", "matches the play evidence"),
    ("script", "Staged input changed"), ("fixture", "changed probe checkpoint"),
    ("evidence", "no longer supports a comparison"), ("run", "additional sweep activity"),
    ("pin", "pinned Retail run"),
    ("partial", "already completed or started"),
])
def test_resume_rejects_changed_or_partial_trials(pending_comparison, monkeypatch, fault, reason):
    p = pending_comparison
    if fault == "id":
        p.args.resume_comparison = "../" + p.args.resume_comparison
    elif fault == "session":
        p.args.sessions = ["other"]
    elif fault == "selection":
        p.discovery["candidates"] = [{**CASE, "turn": CASE["turn"] + 1}]
    elif fault == "source":
        p.source.write_text('{"run":{"exe_sha256":"changed"}}', encoding="utf-8")
    elif fault == "script":
        next((p.sc / "scripts").iterdir()).write_text("changed", encoding="utf-8")
    elif fault == "fixture":
        probes.fixture_path(p.sc, CASE).write_bytes(b"changed")
    elif fault == "evidence":
        p.runs[1]["host_clean"] = False
    elif fault == "run":
        p.db_rows.append((9,))
    elif fault == "pin":
        def stale_pin(*_):
            raise ValueError("The pinned Retail run cannot be reused")

        monkeypatch.setattr(p.inv, "_verify_golden_pins", stale_pin)
    else:
        (p.path.parent / "comparison.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(p.inv, "_require_capacity", lambda *_: pytest.fail("invalid trial reached admission"))
    with pytest.raises(ValueError, match=reason):
        p.inv.investigate(p.cfg, p.args)


def test_private_sweeps_check_the_shared_host_capacity(tmp_path, monkeypatch):
    from vibqa.play import investigation

    cfg = AppConfig(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "artifacts")
    slots = {"in_use": 8, "sweep_reserved": 0}
    busy = []
    monkeypatch.setattr(investigation, "host_busy", lambda *a, **kw: busy)
    monkeypatch.setattr(investigation.store, "slots_in_use", lambda *a: slots)
    investigation._require_capacity(cfg, 4)
    with pytest.raises(RuntimeError, match="Host busy"):
        investigation._require_capacity(cfg, 5)
    slots["sweep_reserved"] = 1
    with pytest.raises(RuntimeError, match="Host busy"):
        investigation._require_capacity(cfg, 4)
    slots["sweep_reserved"] = 0
    busy.append("batch running")
    with pytest.raises(RuntimeError, match="Host busy"):
        investigation._require_capacity(cfg, 4)


@pytest.mark.parametrize("fallback", [False, True])
def test_select_next_case_and_require_pinned_retail_before_publishing(tmp_path, monkeypatch, fallback):
    from vibqa.play import investigation as inv

    cfg = AppConfig(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path / "artifacts")
    args = _parser().parse_args(
        ["play", "investigate", "--build-id", "6", "--compare-build-id", "8", "--promote", "fresh"]
    )
    session = inv.sessions_root(cfg) / "fresh"
    session.mkdir(parents=True)
    (session / "result.json").write_text('{"run":{"exe_sha256":"test"}}')
    existing = {**CASE, "target": "00000123"}
    monkeypatch.setattr(inv, "discover", lambda *a: {"candidates": [existing, CASE]})
    monkeypatch.setattr(inv, "load_scenario_index", lambda *_: [{"name": _name(existing)}])
    monkeypatch.setattr(inv, "shim_headless", lambda: True)
    monkeypatch.setattr(inv, "_build", lambda db, n: {"id": n, "git_sha": "a" * 40, "exe_sha256": "test"})
    monkeypatch.setattr(inv, "_require_capacity", lambda *a: None)
    planned, sweep, runs = _experiment()
    monkeypatch.setattr(inv, "Database", lambda *_: SimpleNamespace(get_run=runs.get))
    monkeypatch.setattr(inv, "_stage", lambda *a: (cfg, 7, planned))
    monkeypatch.setattr(inv, "_register_build", lambda *a: 9)
    promoted = []
    monkeypatch.setattr(inv, "_promote", lambda cfg, case, *a: promoted.append(case) or _name(case))

    def verify(trial, build, cases, path, *, golden=None):
        assert cases == planned
        if build == 7:
            assert golden is None
            return sweep
        assert build == 9 and golden == path.parent / "sweep.json"
        rows = {}
        for name, row in sweep["results"].items():
            rid = row["candidate_run_id"]
            runs[rid + 10] = {**runs[rid], "build_id": 9}
            rows[name] = {**row, "candidate_run_id": rid + 10}
        return {
            **sweep,
            "build_id": 9,
            "results": rows,
            "golden_pinned": {k: r["baseline_run_id"] for k, r in rows.items()},
            "golden_pin_fallbacks": {"s_probe_1": "stale"} if fallback else {},
        }

    monkeypatch.setattr(inv, "_sweep", verify)
    assert inv.investigate(cfg, args) == (1 if fallback else 0)
    assert promoted == ([] if fallback else [CASE])


@pytest.mark.parametrize("surviving_side", ["baseline", "candidate"])
def test_combat_survival_is_low_priority_and_never_promoted(surviving_side):
    planned, sweep, runs = _experiment()
    db = SimpleNamespace(get_run=runs.get)
    for name, spec in planned.items():
        spec["kind"] = "combat"
        row = sweep["results"][name]
        for side in ("baseline", "candidate"):
            check = row["probe"][side]
            check["attack_delivered"] = check.pop("activate_delivered")
            check.update(
                dead_before=False,
                dead_after=not spec["control"] and side != surviving_side,
                snapshot_sha256="a" * 64,
            )
        if not spec["control"]:
            row["probe"].update(passed=False, status="replay_variation")
            row["probe"][surviving_side]["passed"] = False
            row["verdict_label"] = "DIVERGED"
    report = assess(db, planned, sweep, 7)
    assert report["outcome"] == "replay_variation" and not report["passed"]
    assert report["priority"] == "low" and report["comparisons_for_review"] == []
    assert sorted(report["positive_passes"].values()) == [0, 2]
    for obj, key, value in [
        (runs[2], "host_clean", False),
        (sweep["results"]["s_probe_0"], "hard_gate_failed", True),
        (runs[1]["summary"]["probe"], "dead_after", None),
        (runs[5]["summary"]["probe"], "dead_after", True),
        (runs[3]["summary"]["probe"], "snapshot_sha256", ""),
    ]:
        old, obj[key] = obj[key], value
        assert assess(db, planned, sweep, 7)["outcome"] == "inconclusive"
        obj[key] = old
    # The passing side must independently prove the reported death.
    for name in ("s_probe_0", "s_probe_1"):
        gate = sweep["results"][name]["probe"]
        gate.update(passed=True, status="verified")
        gate[surviving_side]["passed"] = True
    assert not assess(db, planned, sweep, 7)["passed"]
    for name in ("s_probe_0", "s_probe_1"):
        sweep["results"][name]["probe"][surviving_side]["dead_after"] = True
    assert assess(db, planned, sweep, 7)["passed"]


def test_inventory_difference_requires_the_same_measured_counts_on_each_repeat():
    planned, sweep, runs = _experiment()
    db = SimpleNamespace(get_run=runs.get)
    for name, spec in planned.items():
        spec.update(kind="inventory", changes={"00000004": 1})
        row = sweep["results"][name]
        row["probe"]["baseline"]["changes"] = {"00000004": int(not spec["control"])}
        row["probe"]["candidate"]["changes"] = {"00000004": 0}
        if not spec["control"]:
            row["hard_gate_failed"] = True
            row["probe"]["passed"] = False
            row["probe"]["candidate"]["passed"] = False
    result = assess(db, planned, sweep, 7)
    assert result["outcome"] == "repeatable_difference" and result["priority"] == "high"
    assert len(result["comparisons_for_review"]) == 2
    second = runs[4]["summary"]["probe"]
    for changes in ({"00000004": -1}, {}, {"00000004": False}, {"00000005": 0}):
        second["changes"] = changes
        assert assess(db, planned, sweep, 7)["outcome"] == "inconclusive"


def test_probe_uses_actual_present_boundary_and_detects_prior_pause(tmp_path):
    log = tmp_path / "input.log"
    spec = probes.make_spec(CASE, control=False)
    log.write_text("IN frame=622 btn 0 up\nIN frame=900 kbd dik=57 down\nIN frame=903 kbd dik=57 up\n")

    def check_retail(states):
        return probes.evaluate(spec, states, shim=False, input_log=log)["passed"]

    # A change at Retail ST 900 predates the press delivered at IN 900.
    states = _track(activate=True)
    states[10].cell_id = CASE["destination"]
    assert not check_retail(states)
    states[10] = replace(states[10], cell_id=CASE["source"])
    assert check_retail(states)
    assert check_retail(states[1:])  # pre-input window is ST 891..900 inclusive
    assert not check_retail(states[2:])

    # Six held frames before the action. The press occurs at rel=155,
    # world_frame=161. The response window must continue on physical time.
    log.write_text(
        "IN f=906 rel=155 kbd dik=0x39 sc=44 down\n"
        "IN f=909 rel=158 kbd dik=0x39 sc=44 up\n"
        "exit: events_delivered=2/2 post_quit_presents=0\n"
    )
    states = [
        replace(
            s,
            extra={"script_frame": s.world_frame - 6},
            cell_id=CASE["destination"] if s.frame >= 906 else CASE["source"],
        )
        for s in _track(activate=True, stop=966)
    ]

    def check_shim(test):
        return probes.evaluate(test, states, shim=True, input_log=log, trigger_frame=155)["passed"]

    assert check_shim(spec)
    states[17].extra["script_frame"] = 155
    assert not check_shim(spec)  # ambiguous trigger on a held script clock
    states[17].extra["script_frame"] = 156
    states[15].cell_id = CASE["destination"]
    assert not check_shim(spec)
    for state in states:
        state.cell_id = CASE["source"]
    log.write_text("exit: events_delivered=0/0 post_quit_presents=0\n")
    omitted = probes.make_spec(CASE, control=True)
    assert check_shim(omitted)
    del states[75:]
    assert not check_shim(omitted)


def test_replay_variation_moves_behind_new_evidence_without_blacklisting(tmp_path):
    from vibqa.play.investigation import _combined_priority, _prioritize, _record_priority

    case = {
        **CASE, "kind": "combat",
        "inputs": ["0 mouse_button 0 down", "3 mouse_button 0 up"],
    }
    new = {**case, "save_sha256": "b" * 64}
    altered = {**case, "inputs": ["1 mouse_button 0 down", "3 mouse_button 0 up"]}

    def order(build=151):
        return _prioritize(tmp_path, [case, new, altered], 135, build)

    assert order() == [case, new, altered]
    assert not list(tmp_path.iterdir())
    low = {
        "outcome": "replay_variation", "priority": "low",
        "passed": False, "positive_passes": {"retail": 0, "viblivion": 2},
    }
    assert _combined_priority(low, {**low, "reasons": ["different IDs"]}) == low
    reversed_result = {**low, "positive_passes": {"retail": 2, "viblivion": 0}}
    assert _combined_priority(low, reversed_result)["priority"] == "review"
    assert _combined_priority(low, None)["priority"] == "review"
    _record_priority(tmp_path, case, 135, 151, "first", low)
    ranked = order()
    assert ranked[:2] == [new, altered] and ranked[-1]["previous_observation"] == "first"
    assert _prioritize(tmp_path, [case], 135, 151) == [ranked[-1]]
    assert order(152)[0] == case
    _record_priority(tmp_path, case, 135, 151, "retry", {"outcome": "inconclusive", "priority": "review"})
    assert order()[0] == case
