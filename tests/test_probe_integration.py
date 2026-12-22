from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.db import Database
from vibqa.probes import fixture_path, script
from vibqa.runners import retail_oracle, viblivion_runner
from vibqa.scenarios import load_scenario_index, resolve_save_checkpoints


@pytest.mark.parametrize("control", [True, False])
def test_probe_runners_use_pinned_save_and_measure_physical_input(tmp_path, monkeypatch, control) -> None:
    name = "s_probe_open_door"
    fixture_bytes = b"pinned probe save"
    probe = {
        "version": 1,
        "kind": "cell_change",
        "control": control,
        "action_frame": 900,
        "source": "000313B2",
        "destination": "000313B3",
        "target": "000313B4",
        "position": [1, 2, 3],
        "save_sha256": hashlib.sha256(fixture_bytes).hexdigest(),
        "key_frames": 4,
    }
    script_bytes = script(probe).encode("utf-8")
    scenario = {
        "name": name,
        "subsystem": "Movement",
        "status": "confirmed",
        "exit_frame": 1050,
        "shot_frames": [900],
        "world_anchor_frame": 750,
        "source_sha256": hashlib.sha256(script_bytes).hexdigest(),
    }
    (tmp_path / "scenarios" / "scripts").mkdir(parents=True)
    (tmp_path / "scenarios" / "scripts" / f"{name}.txt").write_bytes(script_bytes)
    (tmp_path / "scenarios" / "index.json").write_text(json.dumps({"scenarios": [scenario]}))
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    fixture = fixture_path(tmp_path / "scenarios", probe)
    fixture.parent.mkdir()
    fixture.write_bytes(fixture_bytes)
    retail_exe = tmp_path / "Oblivion.exe"
    retail_exe.write_bytes(b"MZ")
    for dll in retail_oracle.STANDIN_DLLS:
        (tmp_path / dll).write_bytes(b"MZ")
    vib_exe = tmp_path / "Oblivion64.exe"
    vib_exe.write_bytes(b"MZ")
    (tmp_path / "viblivion").mkdir()
    (tmp_path / "viblivion" / "SDL2.dll").write_bytes(b"MZ")
    shim_dll = tmp_path / "shim.dll"
    shim_dll.write_bytes(b"MZ")
    monkeypatch.setenv("VIBQA_SHIM_DLL", str(shim_dll))
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path / "viblivion",
        oblivion_host_repo=tmp_path,
        game_dir=tmp_path,
        retail_exe=retail_exe,
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "artifacts",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    db.sync_scenarios_from_index(load_scenario_index(cfg.scenarios_dir))
    build = db.create_build(engine_kind="viblivion", label="test", exe_path=str(vib_exe))

    def evaluate(spec, samples, *, shim, input_log, seed, output, trigger_frame=None):
        assert seed.read_bytes() == fixture_bytes and output.is_dir()
        assert input_log.name == ("shim.log" if shim else "input.log")
        assert spec == probe
        assert [sample.frame for sample in samples] == ([752] if shim else [748])
        assert trigger_frame == (152 if shim else None)
        return {"passed": False, "reason": "test verdict"}

    class FakeProcess:
        returncode = 0

        def __init__(self, args, *, cwd, env, **_):
            sandbox = Path(cwd)
            assert (sandbox / "Saves" / "weye.ess").read_bytes() == fixture_bytes
            if Path(args[0]).name == "Oblivion.exe":
                assert (b"900 key_down 0x39" in Path(env["OBLIVION_INPUT_SCRIPT"]).read_bytes()) != control
                assert b" text " not in Path(env["OBLIVION_INPUT_SCRIPT"]).read_bytes()
                (sandbox / "state.log").write_text("ST frame=748 mode=1 cellid=000313B2\n")
                raw_shot_dir = Path(env["OBLIVION_SHOT_DIR"])
                Image.new("RGB", (4, 4)).save(raw_shot_dir / "retail_f00900.png")
            else:
                shim_input = Path(env["VIBQA_INPUT_SCRIPT"]).read_text()
                assert ("152 key_down 0x39" in shim_input) != control
                assert " text " not in shim_input and " mouse_button " not in shim_input
                assert env["VIBQA_STATE_EVERY"] == "1"
                Path(env["VIBQA_STATE_LOG"]).write_text(
                    '{"frame":752,"world_frame":52,"mode":1,"cell_id":"000313B2"}\n'
                )
                (sandbox / "Harness.log").write_text("main menu up\nin world\nquit\n")

        def poll(self):
            return self.returncode

    monkeypatch.setattr("vibqa.sandbox.create_junction", lambda link, _target: link.mkdir())
    for runner in (retail_oracle, viblivion_runner):
        monkeypatch.setattr(runner, "evaluate", evaluate)
        monkeypatch.setattr(runner.subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(viblivion_runner, "_resolve_pdb_rvas_for_exe", lambda _exe: {"pPlayer": 1})

    assert resolve_save_checkpoints({"name": name, "save_checkpoints": [{"name": "qa_end"}]}) == []
    retail = retail_oracle.run_retail_capture(cfg, db, name, weather_sync=True)
    assert retail["status"] == "ok"
    assert retail["summary"]["capture_inputs"]["save_sha256"] == probe["save_sha256"]
    assert retail["summary"]["probe"]["passed"] is False
    assert retail["summary"]["weather_pin_events"] == []
    with pytest.raises(ValueError, match="requires --shim"):
        viblivion_runner.run_viblivion_scenario(cfg, db, name, weather_sync=True)

    vib = viblivion_runner.run_viblivion_scenario(
        cfg, db, name, build_id=build, harness_mode="shim", weather_sync=True, retail_run_id=retail["id"]
    )
    assert vib["status"] == "ok"
    summary = vib["summary"]
    assert summary["probe"]["passed"] is False
    assert summary["weather_pin_events"] == summary["save_checkpoints"] == []
    assert summary["harness_overrides"]["General:sHarnessConsole"] == ""

    with pytest.raises(ValueError, match="does not match probe"):
        viblivion_runner._load_retail_reference_for_scenario(
            cfg,
            db,
            name,
            retail_run_id=retail["id"],
            weather_sync=True,
            probe={**probe, "save_sha256": "bad"},
        )

    fixture.write_bytes(b"different save")
    for run in (retail_oracle.run_retail_capture, viblivion_runner.run_viblivion_scenario):
        with pytest.raises(ValueError, match="Missing or changed probe checkpoint"):
            run(cfg, db, name)
    assert len(db.list_runs(scenario_name=name)) == 2
