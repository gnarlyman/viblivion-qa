"""H-165: shim DLL / stand-ins resolve from the config repo under a worktree, and a missing shim
fails a batch up front. H-166: `sweep --golden-from <report>` pins each scenario's Retail golden."""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import shutil
from pathlib import Path

import pytest

import vibqa.cli as cli_mod
from vibqa.config import DEFAULT_REPO_ROOT, SHIM_DLL_ENV, AppConfig, load_config
from vibqa.db import Database
from vibqa.runners.retail_oracle import capture_inputs_fingerprint
from vibqa.runners.viblivion_runner import shim_dll_match_sha
from vibqa.sandbox import compute_retail_oracle_fingerprint

SHIM_REL = ("tools", "vib_shim", "out", "vib_sdl2_shim.dll")


def _bare_cfg(repo_root: Path, config_dir: Path | None) -> AppConfig:
    return AppConfig(
        repo_root=repo_root,
        viblivion_repo=repo_root,
        game_dir=repo_root / "MissingGame",
        retail_exe=repo_root / "MissingRetail.exe",
        standins_dir=repo_root / "MissingStandins",
        artifacts_root=repo_root / "qa_data",
        config_dir=config_dir,
    )


def _write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# ---- H-165 ------------------------------------------------------------------------------------


def test_default_shim_falls_back_to_config_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SHIM_DLL_ENV, raising=False)
    main, wt = tmp_path / "main", tmp_path / "wt"
    wt.mkdir()
    main_dll = _write(main.joinpath(*SHIM_REL), b"main shim")

    cfg = _bare_cfg(wt, main)
    assert cfg.default_shim_dll == main_dll
    assert cfg.shim_dll == main_dll
    assert not cfg.shim_dll_is_custom
    # Run reuse (H-152) keys on the sha of the DLL actually used, so worktree runs match main runs.
    assert shim_dll_match_sha(cfg) == hashlib.sha256(b"main shim").hexdigest()

    # A shim built in the worktree itself wins.
    wt_dll = _write(wt.joinpath(*SHIM_REL), b"worktree shim")
    assert cfg.shim_dll == wt_dll
    assert shim_dll_match_sha(cfg) == hashlib.sha256(b"worktree shim").hexdigest()

    # VIBQA_SHIM_DLL still overrides everything (relative = repo root).
    custom = _write(wt / "exp" / "x.dll", b"experiment")
    monkeypatch.setenv(SHIM_DLL_ENV, "exp/x.dll")
    assert cfg.shim_dll == custom
    assert cfg.shim_dll_is_custom


def test_missing_everywhere_names_repo_root_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SHIM_DLL_ENV, raising=False)
    cfg = _bare_cfg(tmp_path / "wt", tmp_path / "main")
    assert cfg.default_shim_dll == (tmp_path / "wt").joinpath(*SHIM_REL)
    err = cli_mod._missing_shim_dll_error(cfg)
    assert err is not None and "vib_sdl2_shim.dll" in err and "build_shim.py" in err
    monkeypatch.setenv(SHIM_DLL_ENV, str(tmp_path / "nope.dll"))
    err = cli_mod._missing_shim_dll_error(cfg)
    assert err is not None and SHIM_DLL_ENV in err and "nope.dll" in err


def test_load_config_from_worktree_uses_config_repo_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(SHIM_DLL_ENV, raising=False)
    monkeypatch.delenv("VIBQA_HOME", raising=False)
    main, wt = tmp_path / "main", tmp_path / "wt"
    wt.mkdir()
    main_dll = _write(main.joinpath(*SHIM_REL), b"main shim")
    _write(main / "tools" / "retail_standins" / "out" / "d3d9.dll", b"MZ")
    # repo_root stands in for the package-relative default a worktree PYTHONPATH gives.
    (main / "config.toml").write_text(
        f'repo_root = "{str(wt).replace(chr(92), "/")}"\ngame_dir = "G"\nartifacts_root = "var"\n',
        encoding="utf-8",
    )
    cfg = load_config(main / "config.toml")
    assert cfg.repo_root == wt.resolve()
    assert cfg.config_dir == main.resolve()
    assert cfg.shim_dll.resolve() == main_dll.resolve()
    assert cfg.standins_dir.resolve() == (main / "tools" / "retail_standins" / "out").resolve()


def test_sweep_and_compare_builds_fail_up_front_without_shim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(SHIM_DLL_ENV, raising=False)
    cfg, db, v_build = _minimal_env(tmp_path)
    cfg.default_shim_dll.unlink()

    def _boom(*_a: object, **_kw: object) -> None:
        raise AssertionError("must not start a game")

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "run_viblivion_scenario", _boom)
    monkeypatch.setattr(cli_mod, "run_retail_capture", _boom)
    assert cli_mod.main(["sweep", "--build-id", str(v_build), "--shim", "--scenarios", "s_walk"]) == 1
    assert "SDL2 proxy shim DLL missing" in capsys.readouterr().out
    assert cli_mod.main(["compare-builds", str(v_build), str(v_build), "--shim", "--no-run"]) == 1
    assert "SDL2 proxy shim DLL missing" in capsys.readouterr().out
    assert cli_mod.main(["run-ab", "s_walk", "--build-id", str(v_build), "--shim"]) == 1
    assert "SDL2 proxy shim DLL missing" in capsys.readouterr().out
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0


# ---- H-166 ------------------------------------------------------------------------------------


def _minimal_env(tmp_path: Path) -> tuple[AppConfig, Database, int]:
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    retail_exe = _write(tmp_path / "Oblivion.exe", b"MZ")
    vib_exe = _write(tmp_path / "vib_build" / "Oblivion64.exe", b"MZ")
    _write(tmp_path.joinpath(*SHIM_REL), b"MZ")
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path,
        retail_exe=retail_exe,
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    from vibqa.scenarios import load_scenario_index

    db.sync_scenarios_from_index(load_scenario_index(cfg.scenarios_dir))
    v_build = db.create_build(engine_kind="viblivion", label="v-test", exe_path=str(vib_exe))
    return cfg, db, v_build


def _golden(cfg: AppConfig, db: Database, build: int, sc: str, fp: dict[str, object]) -> int:
    rid = db.create_run(build_id=build, engine_kind="retail", scenario_name=sc)
    summary = {"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(cfg, sc)}
    db.finish_run(rid, status="ok", summary=summary)
    return rid


def test_load_golden_pins_reads_sweep_and_compare_builds_reports(tmp_path: Path) -> None:
    rep = tmp_path / "r.json"
    rep.write_text(
        json.dumps(
            {
                "results": {
                    "s_a": {"status": "ok", "baseline_run_id": 11},
                    "s_b": {"status": "retail_failed", "baseline_run_id": None},
                    "s_c": {"status": "CHANGED", "retail_a": {"baseline_run_id": 7}, "retail_b": None},
                }
            }
        ),
        encoding="utf-8",
    )
    assert cli_mod.load_golden_pins(rep) == {"s_a": 11, "s_c": 7}
    rep.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        cli_mod.load_golden_pins(rep)


def test_sweep_golden_from_pins_and_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(SHIM_DLL_ENV, raising=False)
    cfg, db, v_build = _minimal_env(tmp_path)
    ret_b = db.create_build(engine_kind="retail", label="retail")
    fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=None,
        weather_sync=False,
    )
    older = _golden(cfg, db, ret_b, "s_walk", fp)
    newer = _golden(cfg, db, ret_b, "s_walk", fp)
    stale = _golden(cfg, db, ret_b, "s_walk", {**fp, "width": 1})

    compared: list[int] = []

    def _fake_vib(_cfg: AppConfig, database: Database, sc_name: str, build_id: int, **kw: object):
        vid = database.create_run(build_id=build_id, engine_kind="viblivion", scenario_name=sc_name)
        rc = bool(kw.get("retail_clock"))
        summary = {
            "wall_seconds": 0.1,
            "harness_mode": "shim",
            "shim_fps": 60,
            "load_pause": bool(kw.get("load_pause")),
            "thread_sched": bool(kw.get("thread_sched")),
            "retail_clock": rc,
            "shim_dll_sha256": shim_dll_match_sha(cfg),
            "headless": cli_mod.shim_headless(),
            "h121_preworld_sync": cli_mod._preworld_match_spec("shim", rc),
        }
        database.finish_run(vid, status="ok", summary=summary)
        return database.get_run(vid)

    def _fake_compare(_cfg: AppConfig, database: Database, base_id: int, cand_id: int, **_kw: object):
        compared.append(int(base_id))
        card = {"headline_pct": 100.0, "verdict_label": "MATCH", "hard_gate_failed": False, "tracks": {}}
        database.upsert_comparison_summary(
            baseline_run_id=int(base_id),
            candidate_run_id=int(cand_id),
            scenario_name="s_walk",
            scorecard=card,
        )
        return {"scorecard": card}

    def _no_capture(*_a: object, **_kw: object) -> None:
        raise AssertionError("no Retail capture expected")

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "run_viblivion_scenario", _fake_vib)
    monkeypatch.setattr(cli_mod, "compare_runs", _fake_compare)
    monkeypatch.setattr(cli_mod, "run_retail_capture", _no_capture)
    monkeypatch.setattr(cli_mod, "_SWEEP_COMPARE_EXECUTOR", concurrent.futures.ThreadPoolExecutor)

    def _sweep(out: Path, *extra: str) -> dict[str, object]:
        argv = ["sweep", "--build-id", str(v_build), "--shim", "--scenarios", "s_walk"]
        assert cli_mod.main([*argv, "--report-out", str(out), *extra]) == 0
        return json.loads(out.read_text(encoding="utf-8"))

    # Unpinned: the newest current golden, recorded per scenario as baseline_run_id.
    rep0 = _sweep(tmp_path / "r0.json")
    assert rep0["results"]["s_walk"]["baseline_run_id"] == newer
    assert compared[-1] == newer
    assert f"R#{newer}" in capsys.readouterr().out

    # Pinned to the older (still current) golden.
    prev = tmp_path / "prev.json"
    prev.write_text(json.dumps({"results": {"s_walk": {"baseline_run_id": older}}}), encoding="utf-8")
    rep1 = _sweep(tmp_path / "r1.json", "--golden-from", str(prev))
    assert rep1["results"]["s_walk"]["baseline_run_id"] == older
    assert compared[-1] == older
    assert rep1["golden_pinned"] == {"s_walk": older}
    assert rep1["golden_pin_fallbacks"] == {}

    # --resume with a pin keeps only a comparison against the pinned golden (both are stored now).
    rep2 = _sweep(tmp_path / "r2.json", "--golden-from", str(prev), "--resume")
    assert rep2["results"]["s_walk"]["status"] == "resumed"
    assert rep2["results"]["s_walk"]["baseline_run_id"] == older
    prev_new = tmp_path / "prev_new.json"
    prev_new.write_text(json.dumps({"results": {"s_walk": {"baseline_run_id": newer}}}), encoding="utf-8")
    rep2b = _sweep(tmp_path / "r2b.json", "--golden-from", str(prev_new), "--resume")
    assert rep2b["results"]["s_walk"]["status"] == "resumed"
    assert rep2b["results"]["s_walk"]["baseline_run_id"] == newer

    # A pin that is no longer current warns and falls back to the newest current golden.
    prev.write_text(json.dumps({"results": {"s_walk": {"baseline_run_id": stale}}}), encoding="utf-8")
    capsys.readouterr()
    rep3 = _sweep(tmp_path / "r3.json", "--golden-from", str(prev))
    assert rep3["results"]["s_walk"]["baseline_run_id"] == newer
    assert "s_walk" in rep3["golden_pin_fallbacks"]
    assert f"pinned golden R#{stale}" in capsys.readouterr().err

    # Pinning conflicts with --refresh-retail.
    argv = ["sweep", "--build-id", str(v_build), "--shim", "--scenarios", "s_walk"]
    assert cli_mod.main([*argv, "--golden-from", str(prev), "--refresh-retail"]) == 1
