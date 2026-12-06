"""Mocked unit tests for cross-engine .ess save round-trip runner."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from vibqa.compare.ess_diff import parse_ess
from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.db import Database
from vibqa.runners import cross_save
from vibqa.runners.retail_oracle import STANDIN_DLLS, build_retail_input_with_saves
from vibqa.sandbox import get_ini_key


def _make_test_env(tmp_path: Path) -> tuple[AppConfig, Path, Path]:
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    game_dir = tmp_path / "Game"
    (game_dir / "Data").mkdir(parents=True)

    retail_exe = game_dir / "Oblivion.exe"
    retail_exe.write_bytes(b"MZ-RETAIL-STUB")

    standins_dir = tmp_path / "standins"
    standins_dir.mkdir()
    for dll in STANDIN_DLLS:
        (standins_dir / dll).write_bytes(b"MZ-STANDIN")

    vib_dir = tmp_path / "vib_build"
    (vib_dir / "viblivion").mkdir(parents=True)
    (vib_dir / "VkShaders").mkdir(parents=True)
    (vib_dir / "viblivion" / "SDL2.dll").write_bytes(b"MZ-SDL2")
    (vib_dir / "VkShaders" / "test.spv").write_bytes(b"SPV")
    vib_exe = vib_dir / "Oblivion64.exe"
    vib_exe.write_bytes(b"MZ-VIB64")

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path / "viblivion",
        oblivion_host_repo=tmp_path / "host",
        game_dir=game_dir,
        retail_exe=retail_exe,
        standins_dir=standins_dir,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    seed_save = tmp_path / "seed_input.ess"
    shutil.copy2(DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess", seed_save)
    return cfg, seed_save, vib_exe


def _patch_sandbox_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_junction(link: Path, _target: Path) -> None:
        link.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(cross_save, "create_junction", _fake_junction)
    monkeypatch.setattr(cross_save, "host_watch_roots", lambda _g: [])
    monkeypatch.setattr(cross_save, "snapshot_host_dirs", lambda _r: {})


class _FakePopen:
    def __init__(
        self,
        cmd: list[str],
        *,
        cwd: str,
        env: dict[str, str],
        stdout: Any,
        stderr: Any,
        returncode: int = 0,
        polls_before_exit: int = 1,
        on_start: Any = None,
    ) -> None:
        self.cmd = cmd
        self.cwd = cwd
        self.env = env
        self.stdout = stdout
        self.stderr = stderr
        self.pid = 99999
        self._polls_left = polls_before_exit
        self._target_rc = returncode
        self.returncode: int | None = None
        if on_start is not None:
            on_start(Path(cwd), env, stdout)

    def poll(self) -> int | None:
        if self._polls_left > 0:
            self._polls_left -= 1
            return None
        self.returncode = self._target_rc
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.returncode = self._target_rc if self.returncode is None else self.returncode
        return self.returncode


def test_cross_save_viblivion_to_retail_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, seed_save, _ = _make_test_env(tmp_path)
    _patch_sandbox_safety(monkeypatch)

    observed: dict[str, Any] = {}

    def _fake_popen(cmd: list[str], **kwargs: Any) -> _FakePopen:
        def _on_start(sb: Path, env: dict[str, str], stdout_fh: Any) -> None:
            observed["cmd"] = list(cmd)
            observed["env"] = dict(env)
            observed["saves"] = sorted(p.name for p in (sb / "Saves").glob("*.ess"))
            observed["ini"] = (sb / "Oblivion.ini").read_text(encoding="latin-1").splitlines()
            observed["input"] = (sb / "input.txt").read_text(encoding="utf-8")
            observed["standins"] = [p.name for p in sb.iterdir() if p.name in STANDIN_DLLS]
            observed["steam_appid"] = (sb / "steam_appid.txt").read_text(encoding="ascii").strip()
            # Simulate Retail writing qa_roundtrip.ess
            shutil.copy2(sb / "Saves" / "qa_seed.ess", sb / "Saves" / "qa_roundtrip.ess")
            stdout_fh.write(b"retail roundtrip ok\n")

        return _FakePopen(cmd, **kwargs, on_start=_on_start)

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)

    res = cross_save.run_cross_save_roundtrip(
        cfg,
        seed_save,
        "viblivion_to_retail",
        ini_overrides={"Display:iMaxFPS": "60", "General:bBorderRegionsEnabled": "0"},
        save_frame=850,
    )

    assert res["ok"] is True
    assert res["direction"] == "viblivion_to_retail"
    assert res["exit_code"] == 0
    assert res["error"] is None
    assert res["host_clean"] is True
    assert res["roundtrip_save"] is not None
    rt_path = Path(res["roundtrip_save"])
    assert rt_path.is_file()
    assert rt_path.name == "qa_roundtrip.ess"
    assert res["ess_diff"]["comparable"] is True
    assert res["ess_diff"]["save_match_pct"] == 100.0
    assert res["ess_diff"]["discrete_failures"] == 0

    # Verify Retail staging details & filtering of viblivion-only INI keys
    assert observed["saves"] == ["qa_seed.ess"]
    assert sorted(observed["standins"]) == sorted(STANDIN_DLLS)
    assert observed["steam_appid"] == "22330"
    assert get_ini_key(observed["ini"], "General", "bUseMyGamesDirectory") == "0"
    assert get_ini_key(observed["ini"], "General", "bBorderRegionsEnabled") == "0"
    assert get_ini_key(observed["ini"], "Display", "iMaxFPS") is None
    assert "428 mouse_move 118 -101" in observed["input"]
    assert "text save qa_roundtrip" in observed["input"]
    assert observed["env"]["OBLIVION_FIXED_CLOCK"] == "1"
    assert observed["env"]["OBLIVION_THREAD_MODE"] == "sched"
    # Sandbox removed by default
    assert list(cfg.sandboxes_dir.iterdir()) == []


def test_cross_save_retail_to_viblivion_via_db_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, seed_save, vib_exe = _make_test_env(tmp_path)
    _patch_sandbox_safety(monkeypatch)
    db = Database(cfg.db_path)
    db.init_schema()
    bid = db.create_build(
        engine_kind="viblivion",
        label="v-test",
        exe_path=str(vib_exe),
        status="ready",
    )

    observed: dict[str, Any] = {}

    def _fake_popen(cmd: list[str], **kwargs: Any) -> _FakePopen:
        def _on_start(sb: Path, env: dict[str, str], stdout_fh: Any) -> None:
            observed["cmd"] = list(cmd)
            observed["env"] = dict(env)
            observed["saves"] = sorted(p.name for p in (sb / "Saves").glob("*.ess"))
            observed["ini"] = (sb / "Oblivion.ini").read_text(encoding="latin-1").splitlines()
            observed["vk_shaders"] = (sb / "VkShaders" / "test.spv").is_file()
            shutil.copy2(sb / "Saves" / "qa_seed.ess", sb / "Saves" / "custom_rt.ess")
            (sb / "Harness.log").write_text("main menu up\nin world\nquit\n", encoding="utf-8")
            stdout_fh.write(b"viblivion ok\n")

        return _FakePopen(cmd, **kwargs, on_start=_on_start)

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    monkeypatch.setenv("VIBQA_FOO", "stale")

    out_dir = tmp_path / "custom_out"
    res = cross_save.run_cross_save_roundtrip(
        cfg,
        seed_save,
        "retail_to_viblivion",
        db=db,
        build_id=bid,
        roundtrip_name="custom_rt",
        out_dir=out_dir,
        load_delay_s=1.0,
        save_delay_s=0.75,
        quit_after_s=4.0,
        keep_sandbox=True,
        extra_env={"VK_LAYER_KHRONOS_profiles": "1"},
    )

    assert res["ok"] is True
    assert res["direction"] == "retail_to_viblivion"
    assert res["roundtrip_save"] == str(out_dir / "custom_rt.ess")
    assert (out_dir / "Harness.log").is_file()
    assert observed["vk_shaders"] is True
    assert observed["saves"] == ["qa_seed.ess"]
    assert "VIBQA_FOO" not in observed["env"]
    assert observed["env"]["TES4_USER_DIR"] == str(Path(observed["cmd"][0]).parent)
    assert observed["env"]["VK_LAYER_KHRONOS_profiles"] == "1"
    assert get_ini_key(observed["ini"], "General", "sHarnessLoadSave") == "qa_seed"
    assert get_ini_key(observed["ini"], "General", "sHarnessConsole") == "0.75:save custom_rt"
    assert get_ini_key(observed["ini"], "General", "fHarnessQuitAfter") == "4"
    assert get_ini_key(observed["ini"], "General", "bHarnessConsoleLog") == "1"
    # keep_sandbox=True preserved the sandbox dir
    assert len(list(cfg.sandboxes_dir.iterdir())) == 1


def test_cross_save_detects_corrupt_or_diverged_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, seed_save, vib_exe = _make_test_env(tmp_path)
    _patch_sandbox_safety(monkeypatch)

    # First: corrupt bytes produced in qa_roundtrip.ess
    def _corrupt_popen(cmd: list[str], **kwargs: Any) -> _FakePopen:
        def _on_start(sb: Path, _env: dict[str, str], _stdout: Any) -> None:
            (sb / "Saves" / "qa_roundtrip.ess").write_bytes(b"BAD_SAVE")

        return _FakePopen(cmd, **kwargs, on_start=_on_start)

    monkeypatch.setattr(subprocess, "Popen", _corrupt_popen)
    res_bad = cross_save.run_cross_save_roundtrip(
        cfg,
        seed_save,
        "retail_to_viblivion",
        viblivion_exe=vib_exe,
    )
    assert res_bad["ok"] is False
    assert res_bad["ess_diff"] is not None
    assert res_bad["ess_diff"]["comparable"] is False
    assert "not comparable" in str(res_bad["error"])

    # Second: valid .ess with mutated pc_level -> discrete_failures > 0
    raw = bytearray(seed_save.read_bytes())
    parsed = parse_ess(seed_save)
    assert parsed.pc_level >= 0
    # Mutate pc_level right after pc_name bstring
    off = 12 + 2 + 16 + 12
    name_len = raw[off]
    lvl_off = off + 1 + name_len
    raw[lvl_off] = (raw[lvl_off] + 5) & 0xFF

    def _level_drift_popen(cmd: list[str], **kwargs: Any) -> _FakePopen:
        def _on_start(sb: Path, _env: dict[str, str], _stdout: Any) -> None:
            (sb / "Saves" / "qa_roundtrip.ess").write_bytes(bytes(raw))

        return _FakePopen(cmd, **kwargs, on_start=_on_start)

    monkeypatch.setattr(subprocess, "Popen", _level_drift_popen)
    res_drift = cross_save.run_cross_save_roundtrip(
        cfg,
        seed_save,
        "retail_to_viblivion",
        viblivion_exe=vib_exe,
    )
    assert res_drift["ok"] is False
    assert res_drift["ess_diff"]["comparable"] is True
    assert res_drift["ess_diff"]["discrete_failures"] >= 1
    assert "discrete failure" in str(res_drift["error"])


def test_cross_save_handles_nonzero_exit_missing_save_timeout_and_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, seed_save, vib_exe = _make_test_env(tmp_path)
    _patch_sandbox_safety(monkeypatch)
    killed: list[int] = []
    monkeypatch.setattr(cross_save, "kill_process_tree", lambda p: killed.append(p.pid))

    # 1. Non-zero exit code
    monkeypatch.setattr(
        subprocess,
        "Popen",
        lambda cmd, **kw: _FakePopen(
            cmd,
            **kw,
            returncode=0xC0000005,
            on_start=lambda _sb, _env, fh: fh.write(b"access violation"),
        ),
    )
    r_crash = cross_save.run_cross_save_roundtrip(
        cfg, seed_save, "viblivion_to_retail", thread_mode="free"
    )
    assert r_crash["ok"] is False
    assert r_crash["exit_code"] == 0xC0000005
    assert "access violation" in str(r_crash["error"])

    # 2. Exit 0 but save file missing
    monkeypatch.setattr(
        subprocess,
        "Popen",
        lambda cmd, **kw: _FakePopen(cmd, **kw, returncode=0),
    )
    r_missing = cross_save.run_cross_save_roundtrip(
        cfg, seed_save, "retail_to_viblivion", viblivion_exe=vib_exe
    )
    assert r_missing["ok"] is False
    assert r_missing["roundtrip_save"] is None
    assert "not produced" in str(r_missing["error"])

    # 3. Cancelled mid-run
    monkeypatch.setattr(
        subprocess,
        "Popen",
        lambda cmd, **kw: _FakePopen(cmd, **kw, polls_before_exit=100),
    )
    r_cancel = cross_save.run_cross_save_roundtrip(
        cfg,
        seed_save,
        "retail_to_viblivion",
        viblivion_exe=vib_exe,
        cancel_check=lambda: True,
    )
    assert r_cancel["ok"] is False
    assert r_cancel["cancelled"] is True
    assert r_cancel["error"] == "cancelled"
    assert len(killed) == 1

    # 4. Timed out
    times = iter([0.0, 5.0])
    monkeypatch.setattr(cross_save.time, "monotonic", lambda: next(times, 5.0))
    r_to = cross_save.run_cross_save_roundtrip(
        cfg,
        seed_save,
        "retail_to_viblivion",
        viblivion_exe=vib_exe,
        timeout_s=1,
    )
    assert r_to["ok"] is False
    assert r_to["timed_out"] is True
    assert r_to["error"] == "timeout"
    assert len(killed) == 2


def test_cross_save_validation_errors(tmp_path: Path) -> None:
    cfg, seed_save, vib_exe = _make_test_env(tmp_path)

    with pytest.raises(ValueError, match="direction"):
        cross_save.run_cross_save_roundtrip(cfg, seed_save, "invalid_dir")

    with pytest.raises(ValueError, match="roundtrip_name"):
        cross_save.run_cross_save_roundtrip(
            cfg, seed_save, "retail_to_viblivion", roundtrip_name="../escape", viblivion_exe=vib_exe
        )

    with pytest.raises(FileNotFoundError, match="Seed .ess"):
        cross_save.run_cross_save_roundtrip(
            cfg, tmp_path / "missing.ess", "retail_to_viblivion", viblivion_exe=vib_exe
        )

    (cfg.standins_dir / "d3d9.dll").unlink()
    with pytest.raises(FileNotFoundError, match="stand-in DLL"):
        cross_save.run_cross_save_roundtrip(cfg, seed_save, "viblivion_to_retail")


def test_build_retail_input_with_saves_enter_timing_and_checkpoint_spacing() -> None:
    prelude = "400 mouse_move -400 400\n"

    # Long checkpoint name (e.g. "save qa_roundtrip", len=17) needs 2 frames/char + 6 = 40 frames
    rt_txt, _, rt_frames, _ = build_retail_input_with_saves(
        prelude,
        exit_frame=1050,
        shot_frames=[],
        save_checkpoints=[{"name": "qa_roundtrip", "frame": 900, "kind": "end"}],
    )
    assert rt_frames == {"qa_roundtrip": 900}
    rt_lines = [ln.strip() for ln in rt_txt.splitlines() if ln.strip() and not ln.startswith("#")]
    rt_type_f = int(next(ln for ln in rt_lines if "text save qa_roundtrip" in ln).split()[0])
    rt_enter_f = int(
        next(ln for ln in rt_lines if "key_down 0x1C" in ln and int(ln.split()[0]) > rt_type_f).split()[0]
    )
    assert rt_type_f == 924
    assert rt_enter_f >= rt_type_f + (len("save qa_roundtrip") * 2) + 6
    assert rt_enter_f == 964

    # Short checkpoint name ("save qa_end", len=11) retains enter_f == type_f + 28 (952)
    end_txt, _, end_frames, _ = build_retail_input_with_saves(
        prelude,
        exit_frame=1050,
        shot_frames=[],
        save_checkpoints=[{"name": "qa_end", "frame": 900, "kind": "end"}],
    )
    assert end_frames == {"qa_end": 900}
    end_lines = [ln.strip() for ln in end_txt.splitlines() if ln.strip() and not ln.startswith("#")]
    end_type_f = int(next(ln for ln in end_lines if "text save qa_end" in ln).split()[0])
    end_enter_f = int(
        next(ln for ln in end_lines if "key_down 0x1C" in ln and int(ln.split()[0]) > end_type_f).split()[0]
    )
    assert end_type_f == 924
    assert end_enter_f == end_type_f + 28 == 952

    # Sequential auto-placed checkpoints must not collide for long names, while qa_end retains +95
    seq_long_txt, _, seq_long_frames, _ = build_retail_input_with_saves(
        prelude,
        exit_frame=1050,
        shot_frames=[],
        save_checkpoints=[
            {"name": "qa_roundtrip", "frame": None, "kind": "end"},
            {"name": "qa_end", "frame": None, "kind": "end"},
        ],
    )
    long_base = seq_long_frames["qa_roundtrip"]
    assert long_base is not None
    long_close_up_f = max(
        int(ln.split()[0])
        for ln in seq_long_txt.splitlines()
        if "key_up 0x29" in ln and int(ln.split()[0]) < (seq_long_frames["qa_end"] or 0)
    )
    assert seq_long_frames["qa_end"] == (long_base + 24 + 40 + 20) + 20
    assert (seq_long_frames["qa_end"] or 0) > long_close_up_f

    _, _, seq_short_frames, _ = build_retail_input_with_saves(
        prelude,
        exit_frame=1050,
        shot_frames=[],
        save_checkpoints=[
            {"name": "qa_end", "frame": None, "kind": "end"},
            {"name": "qa_next", "frame": None, "kind": "end"},
        ],
    )
    assert seq_short_frames["qa_end"] is not None
    assert seq_short_frames["qa_next"] == seq_short_frames["qa_end"] + 95
