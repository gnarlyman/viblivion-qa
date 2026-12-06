"""Unit tests for differential console/ObScript micro-fuzz harness."""

from __future__ import annotations

import shutil
import struct
from pathlib import Path
from typing import Any

import pytest

from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.runners import micro_fuzz
from vibqa.runners.micro_fuzz import (
    BROKEN_OPCODES_GE_0X157,
    MICRO_FUZZ_CATEGORIES,
    check_script_opcodes_safe,
    evaluate_micro_fuzz_pair,
    extract_console_commands,
    generate_micro_fuzz_script,
    is_safe_micro_fuzz_command,
    run_micro_fuzz_batch,
)
from vibqa.runners.retail_oracle import STANDIN_DLLS, build_retail_input_with_saves
from vibqa.runners.viblivion_runner import (
    _is_autoclose_console_command,
    extract_shim_script_from_retail_script,
    extract_tier0_actions_from_retail_script,
)


def _simulate_console_timeline(script_text: str) -> dict[str, Any]:
    """Simulate Retail input script events to verify monotonic timing and console closure."""
    events: list[tuple[int, str, str]] = []
    for raw in script_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 2)
        assert len(parts) >= 2
        fr = int(parts[0])
        op = parts[1].lower()
        arg = parts[2].strip() if len(parts) >= 3 else ""
        events.append((fr, op, arg))

    frames = [fr for fr, _, _ in events]
    assert frames == sorted(frames), "Script frames must be monotonically non-decreasing"

    console_open = False
    last_open_fr = -1
    last_text_fr = -1
    last_text_cmd = ""
    awaiting_enter = False
    open_intervals: list[tuple[int, int]] = []
    cur_open_start: int | None = None

    for fr, op, arg in events:
        if op == "key_down" and arg.lower() == "0x29":
            if not console_open:
                console_open = True
                last_open_fr = fr
                cur_open_start = fr
            else:
                assert not awaiting_enter, f"Closed console at frame {fr} before pressing Enter"
                console_open = False
                assert cur_open_start is not None
                open_intervals.append((cur_open_start, fr))
                cur_open_start = None
        elif op == "text":
            assert console_open, f"Typed console text {arg!r} at frame {fr} while console closed"
            assert fr - last_open_fr >= 24, f"Insufficient console settle before {arg!r} at {fr}"
            assert not awaiting_enter, f"Overlapping text {arg!r} before Enter on {last_text_cmd!r}"
            last_text_fr = fr
            last_text_cmd = arg
            awaiting_enter = True
        elif op == "key_down" and arg.lower() == "0x1c":
            assert console_open and awaiting_enter, f"Unexpected Enter at frame {fr}"
            assert fr - last_text_fr >= 28, f"Typing window too short for {last_text_cmd!r} at {fr}"
            awaiting_enter = False
            if _is_autoclose_console_command(last_text_cmd):
                console_open = False
                assert cur_open_start is not None
                open_intervals.append((cur_open_start, fr))
                cur_open_start = None

    assert not console_open, "Console remained open at end of script (failed to close to mode==1)"
    assert not awaiting_enter, "Dangling console command without Enter"
    return {
        "events": events,
        "last_event_frame": frames[-1],
        "open_intervals": open_intervals,
    }


def _mutate_ess_pc_level(ess_bytes: bytes, new_level: int) -> bytes:
    """Patch pc_level in an .ess header while keeping the binary structurally valid."""
    buf = bytearray(ess_bytes)
    off = 12 + 2 + 16 + 12  # TES4SAVEGAME + version + SYSTEMTIME + hdr/save_num
    pc_name_len = buf[off]
    off += 1 + pc_name_len
    struct.pack_into("<H", buf, off, int(new_level))
    return bytes(buf)


def test_generate_micro_fuzz_script_determinism_and_seed_variation() -> None:
    assert MICRO_FUZZ_CATEGORIES == (
        "av_math",
        "skill_advancement",
        "magic_effects",
        "inventory_economy",
        "weather_calendar",
    )

    for cat in MICRO_FUZZ_CATEGORIES:
        first = generate_micro_fuzz_script(42, cat)
        second = generate_micro_fuzz_script(42, cat)
        assert first == second
        assert first["seed"] == 42
        assert first["category"] == cat
        assert first["expected_probes"]

        other = generate_micro_fuzz_script(43, cat)
        assert other["script_text"] != first["script_text"]

    with pytest.raises(ValueError, match="Unsupported micro-fuzz category"):
        generate_micro_fuzz_script(1, "unknown_category")
    with pytest.raises(ValueError, match="anchor_frame"):
        generate_micro_fuzz_script(1, "av_math", anchor_frame=770)
    with pytest.raises(ValueError, match="Invalid target cell"):
        generate_micro_fuzz_script(1, "av_math", cell="Bad;Cell")


def test_generate_micro_fuzz_script_prelude_pinning_opcodes_and_mode1_closure() -> None:
    for cat in MICRO_FUZZ_CATEGORIES:
        for seed in (0, 1, 7, 99):
            res = generate_micro_fuzz_script(
                seed,
                cat,
                anchor_frame=808,
                cell="TestHall",
                include_save_end=True,
            )
            txt = res["script_text"]
            cmds = [cmd for _, cmd in extract_console_commands(txt)]

            # Standard weye.ess load prelude (400..622) + first-person ready (770..774)
            assert "400 mouse_move -400 400" in txt
            assert "622 mouse_button 0 up" in txt
            assert "770 key_down 0x13" in txt
            assert "774 key_up 0x13" in txt

            # Inline coc + clear weather + noon GameHour pinning + end save
            assert "coc TestHall" in cmds
            assert "fw 00038EEE 1" in cmds
            assert "set gamehour to 12" in cmds
            assert cmds.index("coc TestHall") < cmds.index("fw 00038EEE 1")
            assert cmds.index("fw 00038EEE 1") < cmds.index("set gamehour to 12")
            assert "save qa_end" in cmds

            # Every emitted command strictly avoids broken opcodes >= 0x157
            assert check_script_opcodes_safe(txt) == []

            # Simulate console open/close and verify shots + exit_frame occur in mode==1
            sim = _simulate_console_timeline(txt)
            assert res["exit_frame"] >= sim["last_event_frame"] + 40
            for sh in res["shot_frames"]:
                assert 776 <= sh < res["exit_frame"]
                for o_start, o_end in sim["open_intervals"]:
                    assert not (o_start <= sh <= o_end), (
                        f"Shot @{sh} overlaps open console {o_start}..{o_end}"
                    )

            # Verify compatibility with Tier-0 and Tier-2 shim extractors & Retail save injector
            tier0 = extract_tier0_actions_from_retail_script(txt)
            assert tier0["wants_first_person"] is True
            assert len(tier0["console_commands"]) == len(cmds)

            shim_txt = extract_shim_script_from_retail_script(txt, world_anchor_frame=750, shim_fps=240)
            assert "coc TestHall" in shim_txt
            assert "save qa_end" in shim_txt

            retail_txt, eff_exit, _, _ = build_retail_input_with_saves(
                txt, exit_frame=res["exit_frame"], shot_frames=res["shot_frames"], save_checkpoints=[]
            )
            assert eff_exit == res["exit_frame"]
            assert "text save qa_end" in retail_txt

    # include_save_end=False omits save qa_end cleanly while remaining closed in mode==1
    no_save = generate_micro_fuzz_script(5, "weather_calendar", cell="WeyeExterior", include_save_end=False)
    assert "coc WeyeExterior" in no_save["script_text"]
    assert "save qa_end" not in no_save["script_text"]
    _simulate_console_timeline(no_save["script_text"])

    # Sanity check opcode guard rejects >= 0x157 console & script opcodes
    bad_cmds = (
        "ToggleDetectionStats",
        "tds",
        "qqq",
        "tfc",
        "olmp",
        "saq",
        "caqs",
        "pcb",
        "svs",
        "GetRandomPercent",
    )
    for bad in bad_cmds:
        assert not is_safe_micro_fuzz_command(bad)
    assert "tds" in BROKEN_OPCODES_GE_0X157
    assert "qqq" in BROKEN_OPCODES_GE_0X157


def test_evaluate_micro_fuzz_pair_pass_and_mismatch_detection(tmp_path: Path) -> None:
    ref_lines = [
        "100.000 in world",
        "103.500 con: God Mode enabled.",
        "104.000 con: set global >> 12.00",
        "105.000 con: GetRandomPercent >> 17.00",
        "106.000 con: GetActorValue: Strength >> 65.00",
        "107.000 con: GetBaseActorValue: Strength >> 50.00",
        "108.000 con: GetLevel >> 1.00",
        "109.000 con: GetItemCount >> 150.00",
        "110.000 con: GetGlobalValue >> 12.00",
        "115.000 player: run speed 972.50 walk 182.80 magic effectiveness 1.000",
        "116.000 audio created 10 loadfail 0 played 10 playfail 0 voices 0 music 1 musicfail 0 backenderr 0",
    ]
    cand_lines_ok = [
        "480100.000 con: God Mode enabled.",
        "480105.000 con: GetRandomPercent >> 88.00",
        "480106.000 con: GetActorValue: Strength >> 65.00",
        "480107.000 con: GetBaseActorValue: Strength >> 50.00",
        "480108.000 con: GetLevel >> 1.00",
        "480109.000 con: GetItemCount >> 150.00",
        "480110.000 con: GetGlobalValue >> 12.00",
        "480115.000 player: run speed 972.50 walk 182.80 magic effectiveness 1.000",
        "480116.000 audio created 10 loadfail 0 played 10 playfail 0 "
        "voices 0 music 1 musicfail 0 backenderr 0",
    ]
    ref_log = tmp_path / "ref_Harness.log"
    cand_log = tmp_path / "cand_Harness.log"
    ref_log.write_text("\n".join(ref_lines) + "\n", encoding="utf-8")
    cand_log.write_text("\n".join(cand_lines_ok) + "\n", encoding="utf-8")

    seed_ess = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    ref_ess = tmp_path / "ref.ess"
    cand_ess_ok = tmp_path / "cand_ok.ess"
    shutil.copy2(seed_ess, ref_ess)
    shutil.copy2(seed_ess, cand_ess_ok)

    passed = evaluate_micro_fuzz_pair(ref_log, cand_log, ref_ess=ref_ess, cand_ess=cand_ess_ok)
    assert passed["ok"] is True
    assert passed["discrete_failures"] == 0
    assert passed["assertion_diff"]["match"] is True
    assert passed["assertion_diff"]["matched_count"] == 6
    assert passed["stats_diff"]["match"] is True
    assert passed["ess_diff"] is not None and passed["ess_diff"]["comparable"] is True
    assert passed["ess_diff"]["save_match_pct"] == 100.0
    assert passed["summary"]["ok"] is True

    # 1. Assertion mismatch (including GetActorValue: Strength colon normalization!)
    cand_bad_av = [
        ln.replace("Strength >> 65.00", "Strength >> 55.00") for ln in cand_lines_ok
    ]
    bad_av_res = evaluate_micro_fuzz_pair(ref_lines, cand_bad_av)
    assert bad_av_res["ok"] is False
    assert bad_av_res["assertion_diff"]["match"] is False
    assert bad_av_res["discrete_failures"] == 1

    # 2. Player stats mismatch
    cand_bad_stats = [
        ln.replace("walk 182.80", "walk 210.00") for ln in cand_lines_ok
    ]
    bad_stats_res = evaluate_micro_fuzz_pair(ref_lines, cand_bad_stats)
    assert bad_stats_res["ok"] is False
    assert bad_stats_res["stats_diff"]["match"] is False
    assert bad_stats_res["discrete_failures"] == 1

    # 3. ESS save mismatch (pc_level mutated)
    cand_ess_bad = tmp_path / "cand_bad.ess"
    cand_ess_bad.write_bytes(_mutate_ess_pc_level(seed_ess.read_bytes(), 9))
    bad_ess_res = evaluate_micro_fuzz_pair(ref_log, cand_log, ref_ess=ref_ess, cand_ess=cand_ess_bad)
    assert bad_ess_res["ok"] is False
    assert bad_ess_res["ess_diff"] is not None
    assert bad_ess_res["ess_diff"]["discrete_failures"] >= 1
    assert bad_ess_res["discrete_failures"] >= 1

    # 4. Script parse error in candidate log
    cand_err = [*cand_lines_ok, "480112.000 con: Missing parameter Integer."]
    err_res = evaluate_micro_fuzz_pair(ref_lines, cand_err)
    assert err_res["ok"] is False
    assert err_res["summary"]["script_errors"]["cand"] == ["Missing parameter Integer."]

    # 5. String inputs, explicit player_stats overrides, missing/asymmetric .ess guards
    str_res = evaluate_micro_fuzz_pair(
        "\n".join(ref_lines),
        "\n".join(cand_lines_ok),
        ref_player_stats=[{"run_speed": 972.5, "walk_speed": 182.8, "magic_effectiveness": 1.0}],
        cand_player_stats=[{"run_speed": 972.5, "walk_speed": 182.8, "magic_effectiveness": 1.0}],
    )
    assert str_res["ok"] is True

    ps_override_bad = evaluate_micro_fuzz_pair(
        "\n".join(ref_lines),
        "\n".join(cand_lines_ok),
        ref_player_stats=[{"run_speed": 972.5, "walk_speed": 182.8, "magic_effectiveness": 1.0}],
        cand_player_stats=[{"run_speed": 900.0, "walk_speed": 182.8, "magic_effectiveness": 1.0}],
    )
    assert ps_override_bad["ok"] is False
    assert ps_override_bad["stats_diff"]["match"] is False

    asym_ess = evaluate_micro_fuzz_pair(ref_lines, cand_lines_ok, ref_ess=ref_ess, cand_ess=None)
    assert asym_ess["ok"] is False
    assert asym_ess["ess_diff"] is not None
    assert asym_ess["ess_diff"]["reason"] == "missing_ess_pair_side"

    miss_ess = evaluate_micro_fuzz_pair(
        ref_lines, cand_lines_ok, ref_ess=tmp_path / "missing.ess", cand_ess=cand_ess_ok
    )
    assert miss_ess["ok"] is False
    assert miss_ess["discrete_failures"] >= 1


def test_run_micro_fuzz_batch_mocked_multi_seed_and_multi_fps(tmp_path: Path) -> None:
    seed_ess = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    ref_ess = tmp_path / "ref.ess"
    cand_ess = tmp_path / "cand.ess"
    shutil.copy2(seed_ess, ref_ess)
    shutil.copy2(seed_ess, cand_ess)

    ref_calls: list[tuple[int, str, int]] = []
    cand_calls: list[tuple[int, str, int]] = []

    def _fake_ref(case: dict[str, Any], fps: int = 60) -> dict[str, Any]:
        ref_calls.append((case["seed"], case["category"], fps))
        return {
            "status": "ok",
            "harness_lines": [
                f"10.0 con: GetLevel >> {1 + (case['seed'] % 2)}.00",
                f"11.0 con: GetGlobalValue >> {12 if case['category'] != 'weather_calendar' else 15}.00",
                "12.0 player: run speed 972.50 walk 182.80 magic effectiveness 1.000",
            ],
            "ess_path": ref_ess,
        }

    def _fake_cand(case: dict[str, Any], fps: int = 60) -> dict[str, Any]:
        cand_calls.append((case["seed"], case["category"], fps))
        return {
            "status": "ok",
            "harness_lines": [
                f"200.0 con: GetLevel >> {1 + (case['seed'] % 2)}.00",
                f"201.0 con: GetGlobalValue >> {12 if case['category'] != 'weather_calendar' else 15}.00",
                "202.0 player: run speed 972.50 walk 182.80 magic effectiveness 1.000",
            ],
            "ess_path": cand_ess,
        }

    batch_ok = run_micro_fuzz_batch(
        seeds=[10, 20],
        categories=["av_math", "weather_calendar"],
        fps_list=[60, 240],
        ref_runner=_fake_ref,
        cand_runner=_fake_cand,
    )
    assert batch_ok["ok"] is True
    assert batch_ok["total_count"] == 8
    assert batch_ok["passed_count"] == 8
    assert batch_ok["failed_count"] == 0
    assert len(ref_calls) == 4  # cached per (seed, category)
    assert len(cand_calls) == 8
    assert batch_ok["by_fps"][60] == {"passed": 4, "failed": 0, "total": 4}
    assert batch_ok["by_fps"][240] == {"passed": 4, "failed": 0, "total": 4}
    assert batch_ok["by_category"]["av_math"] == {"passed": 4, "failed": 0, "total": 4}

    # Verify FPS-specific divergence (60 Hz passes, 240 Hz diverges on weather_calendar)
    def _fake_cand_240_bug(case: dict[str, Any], fps: int = 60) -> dict[str, Any]:
        val = 99 if (fps == 240 and case["category"] == "weather_calendar") else 15
        return {
            "status": "ok",
            "harness_lines": [
                f"200.0 con: GetLevel >> {1 + (case['seed'] % 2)}.00",
                f"201.0 con: GetGlobalValue >> {12 if case['category'] != 'weather_calendar' else val}.00",
                "202.0 player: run speed 972.50 walk 182.80 magic effectiveness 1.000",
            ],
            "ess_path": cand_ess,
        }

    batch_div = run_micro_fuzz_batch(
        seeds=[10, 20],
        categories=["av_math", "weather_calendar"],
        fps_list=[60, 240],
        ref_runner=_fake_ref,
        cand_runner=_fake_cand_240_bug,
    )
    assert batch_div["ok"] is False
    assert batch_div["passed_count"] == 6
    assert batch_div["failed_count"] == 2
    assert batch_div["by_fps"][60] == {"passed": 4, "failed": 0, "total": 4}
    assert batch_div["by_fps"][240] == {"passed": 2, "failed": 2, "total": 4}
    assert all(f["fps"] == 240 and f["category"] == "weather_calendar" for f in batch_div["failures"])

    # Verify stop_on_failure + runner exception handling
    seen_stop: list[tuple[int, str, int]] = []

    def _fake_cand_crash(case: dict[str, Any], fps: int = 60) -> dict[str, Any]:
        seen_stop.append((case["seed"], case["category"], fps))
        if fps == 240:
            raise RuntimeError("simulated crash at 240 Hz")
        return _fake_cand(case, fps=fps)

    batch_stop = run_micro_fuzz_batch(
        seeds=[1, 2],
        categories=["av_math", "skill_advancement"],
        fps_list=[60, 240],
        cache_ref_per_case=False,
        stop_on_failure=True,
        ref_runner=_fake_ref,
        cand_runner=_fake_cand_crash,
    )
    assert batch_stop["ok"] is False
    assert batch_stop["stopped_early"] is True
    assert batch_stop["total_count"] == 2
    assert batch_stop["failures"][0]["status"] == "runner_error"
    assert "simulated crash" in batch_stop["failures"][0]["error"]


def test_default_retail_and_viblivion_runners_mocked_popen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    game_dir = tmp_path / "Game"
    (game_dir / "Data").mkdir(parents=True)
    retail_exe = game_dir / "Oblivion.exe"
    retail_exe.write_bytes(b"MZ-RETAIL")
    standins_dir = tmp_path / "standins"
    standins_dir.mkdir()
    for dll in STANDIN_DLLS:
        (standins_dir / dll).write_bytes(b"MZ-DLL")

    vib_dir = tmp_path / "vib"
    (vib_dir / "viblivion").mkdir(parents=True)
    (vib_dir / "viblivion" / "SDL2.dll").write_bytes(b"MZ-SDL2")
    vib_exe = vib_dir / "Oblivion64.exe"
    vib_exe.write_bytes(b"MZ-VIB64")
    shim_dir = tmp_path / "tools" / "vib_shim" / "out"
    shim_dir.mkdir(parents=True)
    (shim_dir / "vib_sdl2_shim.dll").write_bytes(b"MZ-SHIM")

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path / "v",
        oblivion_host_repo=tmp_path / "h",
        game_dir=game_dir,
        retail_exe=retail_exe,
        standins_dir=standins_dir,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()

    monkeypatch.setattr(
        micro_fuzz,
        "create_junction",
        lambda link, _t: link.mkdir(parents=True, exist_ok=True),
    )
    monkeypatch.setattr(micro_fuzz, "host_watch_roots", lambda _g: [])
    monkeypatch.setattr(micro_fuzz, "snapshot_host_dirs", lambda _r: {})

    seed_save = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
    launched: list[dict[str, Any]] = []

    class _MockPopen:
        def __init__(self, cmd: list[str], *, cwd: str, env: dict[str, str], **_kw: Any) -> None:
            sb = Path(cwd)
            launched.append({"exe": Path(cmd[0]).name, "fps": env.get("VIBQA_SHIM_FPS"), "cwd": sb})
            shutil.copy2(seed_save, sb / "Saves" / "qa_end.ess")
            if Path(cmd[0]).name == "Oblivion64.exe":
                (sb / "Harness.log").write_text(
                    "10.0 in world\n"
                    "11.0 con: GetLevel >> 1.00\n"
                    "12.0 player: run speed 972.50 walk 182.80 magic effectiveness 1.000\n",
                    encoding="utf-8",
                )
            self.returncode = 0
            self.pid = 4242

        def poll(self) -> int:
            return 0

        def wait(self, timeout: float | None = None) -> int:
            return 0

    monkeypatch.setattr(micro_fuzz.subprocess, "Popen", _MockPopen)

    batch = run_micro_fuzz_batch(
        seeds=[3],
        categories=["av_math"],
        fps_list=[60, 240],
        cfg=cfg,
        viblivion_exe=vib_exe,
        ref_engine="retail",
        harness_mode="shim",
    )
    assert batch["ok"] is True
    assert batch["total_count"] == 2
    assert [entry["exe"] for entry in launched] == ["Oblivion.exe", "Oblivion64.exe", "Oblivion64.exe"]
    assert [entry["fps"] for entry in launched] == [None, "60", "240"]
    assert all(r["evaluation"]["ess_diff"]["save_match_pct"] == 100.0 for r in batch["results"])

    # Uncached ref_runner receives each FPS & batch validates required inputs
    uncached_ref_fps: list[int] = []
    uncached = run_micro_fuzz_batch(
        seeds=[1],
        categories=["av_math"],
        fps_list=[60, 240],
        cache_ref_per_case=False,
        ref_runner=lambda case, fps=60: (
            uncached_ref_fps.append(fps) or {"harness_lines": ["10.0 con: GetLevel >> 1.00"]}
        ),
        cand_runner=lambda case, fps=60: {"harness_lines": ["20.0 con: GetLevel >> 1.00"]},
    )
    assert uncached["ok"] is True
    assert uncached_ref_fps == [60, 240]

    with pytest.raises(ValueError, match="seeds must not be empty"):
        run_micro_fuzz_batch(seeds=[], ref_runner=lambda _c: {}, cand_runner=lambda _c: {})
    with pytest.raises(ValueError, match="cfg is required"):
        run_micro_fuzz_batch(seeds=[1], categories=["av_math"], fps_list=[60])
