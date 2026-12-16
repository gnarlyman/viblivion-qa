"""Turn audited play into a small paired experiment, then retain only a proven effect."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import uuid
from dataclasses import replace
from pathlib import Path

from vibqa import probe_effects, probes
from vibqa.compare.orchestrator import get_build_by_id
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.play import checkpoints, store
from vibqa.play.discovery import discover
from vibqa.play.session import _sha256_file, host_busy, sessions_root
from vibqa.runners.viblivion_runner import shim_headless
from vibqa.scenarios import append_scenario, load_scenario_index


def _name(candidate: dict) -> str:
    kind = candidate.get("kind", "cell_change")
    if kind == "cell_change":
        return f"s_probe_cell_{candidate['target']}_{candidate['destination']}".lower()
    suffix = candidate["source"]
    if kind == "inventory":
        signature = json.dumps(candidate["changes"], sort_keys=True).encode()
        suffix += "_" + hashlib.sha256(signature).hexdigest()[:10]
    return f"s_probe_{kind}_{candidate['target']}_{suffix}".lower()


def _entry(name: str, case: dict, spec: dict, body: bytes, *, confirmed: bool) -> dict:
    kind = spec["kind"]
    if kind == "cell_change":
        intent = (
            f"Activate {case['label']} ({spec['target']}) in {spec['source']} and confirm sustained "
            f"gameplay in {spec['destination']}."
            if not spec["control"]
            else f"Leave {case['label']} untouched and remain in {spec['source']}."
        )
    else:
        outcome = {
            "inventory": "inventory changes",
            "dialogue": "dialogue with the recorded speaker",
            "combat": "the target's death",
        }[kind]
        intent = f"Check {outcome} for {case['label']} ({spec['target']}) in {spec['source']}."
        if spec["control"]:
            intent = "Omit the recorded interaction. " + intent
    shots, exit_frame = probes.schedule(spec)
    return {
        "name": name,
        "subsystem": {"inventory": "Inventory", "dialogue": "Dialogue", "combat": "Combat"}.get(
            kind, "World & Cells"
        ),
        "status": "confirmed" if confirmed else "unconfirmed",
        "intent": intent,
        "world_anchor_frame": 750,
        "exit_frame": exit_frame,
        "shot_frames": shots,
        "disable_end_save": True,
        "source": "viblivion-qa",
        "play_source": {k: case[k] for k in ("session_id", "node_id", "turn", "model_turn", "git_sha")},
        "source_sha256": hashlib.sha256(body).hexdigest(),
    }


def _store(path: Path, content: bytes) -> None:
    """Never replace an existing fixture or script with different bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as f:
            f.write(content)
    except FileExistsError:
        if path.read_bytes() != content:
            raise ValueError(f"Conflicting artifact at {path}") from None


def _stage(cfg: AppConfig, case: dict, build: dict, work: Path) -> tuple[AppConfig, int, dict]:
    # Keep controls, failed experiments, and their DB rows out of the owner's registry.
    trial = replace(cfg, repo_root=work, artifacts_root=work, config_dir=cfg.config_dir or cfg.repo_root)
    if trial.shim_dll.resolve() != cfg.shim_dll.resolve():
        raise ValueError("Use an absolute shim path to keep the trial and final sweep identical")
    shutil.copytree(cfg.sandbox_config_dir, trial.sandbox_config_dir)
    fixture = checkpoints.load(sessions_root(cfg), case["node_id"], verify=True)
    if fixture["save_sha256"] != case["save_sha256"]:
        raise ValueError("Checkpoint changed after discovery")
    sc = trial.scenarios_dir
    _store(probes.fixture_path(sc, case), Path(fixture["save"]).read_bytes())
    entries = []
    planned = {}
    for control in (False, True):
        spec = probes.make_spec(case, control=control)
        body = probes.script(spec).encode("ascii")
        for repeat in (1, 2):
            name = _name(case) + ("_omit_" if control else "_use_") + str(repeat)
            planned[name] = spec
            _store(sc / "scripts" / f"{name}.txt", body)
            entries.append(_entry(name, case, spec, body, confirmed=False))
    (sc / "index.json").write_text(json.dumps({"scenarios": entries}, indent=2), encoding="utf-8")
    trial.ensure_runtime_dirs()
    db = Database(trial.db_path)
    db.init_schema()
    return trial, _register_build(db, build), planned


def _register_build(db: Database, build: dict) -> int:
    return db.create_build(
        engine_kind="viblivion",
        git_sha=build["git_sha"],
        label=build["label"],
        exe_path=build["exe_path"],
        meta={"source_build": build["id"]},
    )


def _require_capacity(cfg: AppConfig, count: int) -> None:
    # Check the host registry, not the private trial DB. Each planned case runs at most
    # one engine at a time. The second sweep reuses the same four Retail captures.
    local = replace(cfg, web_host="127.0.0.1") if cfg.web_host == "0.0.0.0" else cfg
    busy = host_busy(local, include_processes=False)
    slots = store.slots_in_use(sessions_root(cfg), cfg.db_path)
    if busy or slots["sweep_reserved"] or slots["in_use"] + count > min(12, cfg.play.max_total_games):
        raise RuntimeError(f"Host busy, retry when capacity is available: {slots} {busy}")


def _sweep(cfg: AppConfig, build_id: int, planned: dict, path: Path, *, golden: Path | None = None) -> dict:
    from vibqa.cli import _parser, _run_sweep_cmd

    args = _parser().parse_args(
        [
            "sweep",
            "--build-id",
            str(build_id),
            "--shim",
            "--weather-sync",
            *(["--golden-from", str(golden)] if golden else ["--refresh-retail"]),
            "--scenarios",
            ",".join(planned),
            "--report-out",
            str(path),
        ]
    )
    if _run_sweep_cmd(cfg, args):
        raise RuntimeError(f"Could not complete investigation sweep at {path}")
    return json.loads(path.read_bytes())


def assess(db: Database, planned: dict, sweep: dict, build_id: int, *, pinned: dict | None = None) -> dict:
    """Do not promote from exit codes, an aggregate similarity score, or a single successful capture."""
    reasons = []
    used = set()
    rows = sweep.get("results", {})
    review = []
    similarity = []
    variants = {json.dumps({**spec, "control": False}, sort_keys=True) for spec in planned.values()}
    flags = [spec.get("control") for spec in planned.values()]
    if len(variants) != 1 or sum(f is True for f in flags) != 2 or sum(f is False for f in flags) != 2:
        reasons.append("expected two repeats each with and without the same input")
    if (
        not sweep.get("finished_at")
        or sweep.get("harness_mode") != "shim"
        or sweep.get("build_id") != build_id
        or rows.keys() != planned.keys()
    ):
        reasons.append("incomplete sweep or wrong build")
    if pinned is not None and (
        sweep.get("golden_pinned") != pinned
        or sweep.get("golden_pin_fallbacks")
        or {k: r.get("baseline_run_id") for k, r in rows.items()} != pinned
    ):
        reasons.append("the second build did not use the same Retail captures")
    # Separate a valid observation from proof that the recorded effect is repeatable.
    complete = not reasons
    effects: dict[str, list[bool]] = {"retail": [], "viblivion": []}
    inventory_results: dict[str, dict[str, int]] = {}
    for name, spec in planned.items():
        row = rows.get(name, {})
        if row.get("verdict_label") in {"PARTIAL_MATCH", "DIVERGED"}:
            similarity.append(name)
        gate = row.get("probe") or {}
        clean = row.get("status") == "ok" and row.get("hard_gate_failed") is False
        if not clean or gate.get("passed") is not True:
            reasons.append(f"{name} did not verify the recorded interaction")
            variation = (
                clean
                and spec["kind"] == "combat"
                and gate.get("status") in {"replay_variation", "unreproduced"}
            )
            if not variation:
                review.append(name)
            measured_transfer = (
                spec["kind"] == "inventory"
                and row.get("status") == "ok"
                and row.get("hard_gate_failed") is True
            )
            if spec["control"] or gate.get("passed") is not False or not (variation or measured_transfer):
                complete = False
        for engine, side in (("retail", "baseline"), ("viblivion", "candidate")):
            rid = row.get(f"{side}_run_id")
            run = db.get_run(rid) if type(rid) is int else None
            if not run or rid in used:
                complete = False
                reasons.append(f"{name} missing or reused {engine} capture")
                continue
            used.add(rid)
            summary = run["summary"]
            check = summary.get("probe") or {}
            if (
                run["engine_kind"] != engine
                or run["scenario_name"] != name
                or run["status"] != "ok"
                or not run["host_clean"]
                or not run["premise_ok"]
                or (
                    engine == "viblivion"
                    and (run["build_id"] != build_id or not summary.get("headless_active"))
                )
                or not summary.get("shots_expected")
                or summary["shots_expected"] != summary.get("shots_captured")
                or summary.get("weather_pin_events")
                or summary.get("saves_captured")
                or check.get("attack_delivered" if spec["kind"] == "combat" else "activate_delivered")
                is not (not spec["control"])
                or check.get("spec") != spec
                or type(check.get("passed")) is not bool
                or gate.get(side) != check
            ):
                complete = False
                reasons.append(
                    f"{name} {engine} #{rid} lacks clean evidence: {check.get('reason', 'missing')}"
                )
                continue
            if spec["kind"] == "combat" and not probe_effects.combat_measured(check):
                complete = False
                reasons.append(f"{name} {engine} #{rid} lacks consistent actor life states")
            if spec["kind"] == "inventory":
                changes = check.get("changes")
                expected = dict.fromkeys(spec["changes"], 0) if spec["control"] else spec["changes"]
                if (
                    not isinstance(changes, dict)
                    or changes.keys() != expected.keys()
                    or any(type(n) is not int for n in changes.values())
                    or (changes == expected) != check["passed"]
                ):
                    complete = False
                    reasons.append(f"{name} {engine} #{rid} lacks consistent inventory evidence")
                elif not spec["control"] and inventory_results.setdefault(engine, changes) != changes:
                    complete = False
                    reasons.append(f"{engine} inventory changes differ between repeats")
            if not check["passed"]:
                reasons.append(f"{name} {engine} #{rid}: {check.get('reason', 'failed probe')}")
                if spec["control"] or spec["kind"] not in {"inventory", "combat"} or gate.get("passed"):
                    complete = False
            if not spec["control"]:
                effects[engine].append(check["passed"])
    outcome = "verified" if not reasons else "inconclusive"
    priority = "none" if not reasons else "review"
    if complete and reasons and sorted(sum(v) for v in effects.values()) == [0, 2]:
        if next(iter(planned.values()))["kind"] == "combat":
            outcome, priority = "replay_variation", "low"
        else:
            outcome, priority = "repeatable_difference", "high"
    return {
        "passed": not reasons,
        "reasons": reasons,
        "similarity_differences": similarity,
        "comparisons_for_review": review,
        "priority": priority,
        "interpretation": {
            "verified": "Both engines demonstrated the effect and its omission controls.",
            "replay_variation": (
                "The same inputs led to different life states. Contact was not established. "
                "Escalate only with evidence of a broken interaction or blocked progress."
            ),
            "repeatable_difference": "Check the repeated item count discrepancy under matched conditions.",
            "inconclusive": "The experiment did not establish a reliable difference or verify the effect.",
        }[outcome],
        "outcome": outcome,
        "positive_passes": {k: sum(v) for k, v in effects.items()},
    }


def _promote(cfg: AppConfig, case: dict, trial: AppConfig, evidence: dict) -> str:
    if evidence.get("passed") is not True:
        raise ValueError("An unverified investigation cannot be promoted")
    name = _name(case)
    sc = cfg.scenarios_dir
    spec = probes.make_spec(case, control=False)
    index_path = sc / "index.json"
    original = index_path.read_bytes()
    index = json.loads(original)
    db = Database(cfg.db_path)
    if any(row["name"] == name for row in index["scenarios"]) or db.get_scenario(name):
        raise ValueError(f"Refusing to replace existing scenario {name}")
    if probes.read_probe(trial.scenarios_dir, name + "_use_1") != spec:
        raise ValueError("Verified input changed before promotion")
    body = probes.script(spec).encode("ascii")
    entry = _entry(name, case, spec, body, confirmed=True)
    _store(probes.fixture_path(sc, spec), probes.fixture_path(trial.scenarios_dir, spec).read_bytes())
    _store(sc / "scripts" / f"{name}.txt", body)
    probes.read_probe(sc, name)
    append_scenario(sc, entry, original=original)
    db.sync_scenarios_from_index([entry])
    return name


def _build(db: Database, build_id: int) -> dict:
    build = get_build_by_id(db, build_id)
    if not build or build["status"] != "ready" or build["engine_kind"] != "viblivion":
        raise ValueError(f"Build #{build_id} is not a ready Viblivion build")
    build["exe_sha256"] = _sha256_file(Path(build["exe_path"]))
    return build


def _priority_path(root: Path, case: dict, build: int, other: int | None) -> Path:
    # Scope the hint to these exact checkpoint bytes, inputs, target and builds.
    spec = probes.make_spec(case, control=False)
    key = json.dumps([case["git_sha"], build, other, spec], sort_keys=True).encode()
    return root / "priorities" / (hashlib.sha256(key).hexdigest() + ".json")


def _prioritize(root: Path, candidates: list[dict], build: int, other: int | None) -> list[dict]:
    """Stable partition only. A previous variation never suppresses a test or changes its verdict."""
    regular, deferred = [], []
    for case in candidates:
        note = store.read_json_cached(_priority_path(root, case, build, other))
        if isinstance(note, dict) and note.get("priority") == "low" and note.get("investigation"):
            deferred.append({**case, "previous_observation": note["investigation"]})
        else:
            regular.append(case)
    return regular + deferred


def _record_priority(
    root: Path, case: dict, build: int, other: int | None, investigation: str, verdict: dict
) -> None:
    path = _priority_path(root, case, build, other)
    if verdict["priority"] != "low" and not path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    note = {"priority": verdict["priority"], "outcome": verdict["outcome"], "investigation": investigation}
    tmp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(note), encoding="utf-8")
    store.replace_retry(tmp, path)


def _combined_priority(primary: dict, other: dict | None) -> dict:
    # Compare measured effects, never run IDs or prose in per-build diagnostics.
    if other and all(
        primary[key] == other[key] for key in ("outcome", "positive_passes", "priority")
    ):
        return primary
    return {"priority": "review", "outcome": "inconclusive"}


def investigate(cfg: AppConfig, args: argparse.Namespace) -> int:
    report = discover(sessions_root(cfg), args.sessions, args.build_id, args.kind)
    root = cfg.artifacts_root / "ai_investigations"
    report["candidates"] = _prioritize(root, report["candidates"], args.build_id, args.compare_build_id)
    existing = {s["name"] for s in load_scenario_index(cfg.scenarios_dir)}
    case = next((c for c in report["candidates"] if _name(c) not in existing), None)
    report.update(build_id=args.build_id, selected=case)
    if args.discover_only or not case:
        print(json.dumps(report, indent=2))
        return 0 if case else 1
    if not shim_headless():
        raise ValueError("Investigation requires headless capture")
    builds = Database(cfg.db_path)
    build = _build(builds, args.build_id)
    second = None
    if args.compare_build_id is not None:
        if args.compare_build_id == args.build_id:
            raise ValueError("The comparison requires a different build")
        second = _build(builds, args.compare_build_id)
    source = json.loads((sessions_root(cfg) / case["session_id"] / "result.json").read_bytes())
    if build["git_sha"] != case["git_sha"] or build["exe_sha256"] != source["run"].get("exe_sha256"):
        raise ValueError("Selected build no longer matches the play evidence")
    report["exe_sha256"] = build["exe_sha256"]
    work = root / uuid.uuid4().hex
    work.mkdir(parents=True)
    path = work / "investigation.json"
    print(json.dumps({"selected": case, "report": str(path)}), flush=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    trial, local_id, planned = _stage(cfg, case, build, work)
    _require_capacity(cfg, len(planned))
    sweep = _sweep(trial, local_id, planned, work / "sweep.json")
    db = Database(trial.db_path)
    verdict = assess(db, planned, sweep, local_id)
    report.update(verification=verdict, trial_build_id=local_id)
    if second is not None and verdict["outcome"] in ("verified", "repeatable_difference", "replay_variation"):
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        other_id = _register_build(db, second)
        _require_capacity(cfg, len(planned))
        other = _sweep(trial, other_id, planned, work / "comparison.json", golden=work / "sweep.json")
        pins = {k: row["baseline_run_id"] for k, row in sweep["results"].items()}
        check = assess(db, planned, other, other_id, pinned=pins)
        report["comparison"] = {
            "build_id": second["id"],
            "trial_build_id": other_id,
            "git_sha": second["git_sha"],
            "exe_sha256": second["exe_sha256"],
            "verification": check,
        }
        if not check["passed"]:
            verdict = check
    report["passed"] = verdict["passed"]
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    primary = report["verification"]
    _record_priority(root, case, args.build_id, None, work.name, primary)
    if args.compare_build_id is not None:
        other = report.get("comparison", {}).get("verification")
        hint = _combined_priority(primary, other)
        _record_priority(root, case, args.build_id, args.compare_build_id, work.name, hint)
    if args.promote and verdict["passed"]:
        report["promoted"] = _promote(cfg, case, trial, verdict)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "report": str(path),
                "passed": report["passed"],
                "verification": report["verification"],
                "comparison": report.get("comparison"),
                "promoted": report.get("promoted"),
            }
        )
    )
    return 0 if verdict["passed"] else 1
