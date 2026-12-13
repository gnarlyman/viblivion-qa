"""H-109: opt-in Retail ms game clock in the shim, and selecting / keying the shim DLL."""

from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

from vibqa.compare.orchestrator import _vib_run_matches_config, shim_variant_matches
from vibqa.compare.state_diff import StateSample, build_shim_frame_lookup
from vibqa.config import DEFAULT_REPO_ROOT, SHIM_DLL_ENV, AppConfig
from vibqa.runners.viblivion_runner import (
    extract_shim_script_from_retail_script,
    retail_clock_offsets,
    shim_dll_identity,
    shim_dll_match_sha,
    shim_headless,
    shim_log_headless,
    shim_log_retail_clock_enabled,
)

WORLD = 800
CHANGE = 910
BACK = 960
SHIM_CPP = DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "vib_sdl2_shim.cpp"


def _cfg(tmp_path: Path) -> AppConfig:
    return AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path / "MissingGame",
        retail_exe=tmp_path / "MissingRetail.exe",
        standins_dir=tmp_path / "MissingStandins",
        artifacts_root=tmp_path / "qa_data",
        web_host="127.0.0.1",
        web_port=8770,
    )


def _retail(f: int) -> StateSample:
    return StateSample(
        frame=f,
        world_frame=(f - WORLD) if f >= WORLD else None,
        mode=2 if CHANGE <= f < BACK else 1,
        cell_id="0x000313B2" if f < CHANGE else "0x0002B578",
        cflags=0,
        pos=(0.0, 0.0, 0.0),
        rot=(0.0, 0.0),
    )


def _f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def _retail_ms(n: int) -> int:
    return (n * 16667) // 1000  # Python floor division, like FloorDiv in the shim


# ---- shim DLL selection --------------------------------------------------------------------


def test_shim_dll_defaults_and_env_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SHIM_DLL_ENV, raising=False)
    cfg = _cfg(tmp_path)
    assert cfg.shim_dll == tmp_path / "tools" / "vib_shim" / "out" / "vib_sdl2_shim.dll"
    assert cfg.shim_dll == cfg.default_shim_dll
    assert not cfg.shim_dll_is_custom
    assert shim_dll_match_sha(cfg) == ""

    custom = tmp_path / "exp" / "vib_sdl2_shim.dll"
    custom.parent.mkdir()
    custom.write_bytes(b"experimental shim")
    monkeypatch.setenv(SHIM_DLL_ENV, str(custom))
    assert cfg.shim_dll == custom
    assert cfg.shim_dll_is_custom
    ident = shim_dll_identity(cfg)
    assert ident["shim_dll_custom"] is True
    assert len(ident["shim_dll_sha256"]) == 64
    assert shim_dll_match_sha(cfg) == ident["shim_dll_sha256"]

    monkeypatch.setenv(SHIM_DLL_ENV, "exp/vib_sdl2_shim.dll")  # relative = repo root
    assert cfg.shim_dll == custom


def test_headless_request_and_proxy_confirmation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VIBQA_HEADLESS", raising=False)
    assert shim_headless()
    log = tmp_path / "shim.log"
    log.write_text("init: enabled=1\n")
    assert shim_log_headless(log) is None
    log.write_text("window: headless=1\n")
    assert shim_log_headless(log) is True
    monkeypatch.setenv("VIBQA_HEADLESS", "0")
    assert not shim_headless()
    log.write_text("window: headless=0\n")
    assert shim_log_headless(log) is False


def test_shim_variant_keys_run_reuse() -> None:
    old = {"harness_mode": "shim"}  # runs from before H-109: default DLL, exact clock
    custom = {"harness_mode": "shim", "shim_dll_custom": True, "shim_dll_sha256": "AB", "retail_clock": True}
    assert shim_variant_matches(old, harness_mode="shim")
    hidden = {**old, "headless": True}
    assert shim_variant_matches(old, harness_mode="shim", headless=False)
    assert not shim_variant_matches(old, harness_mode="shim", headless=True)
    assert not shim_variant_matches(hidden, harness_mode="shim", headless=False)
    assert shim_variant_matches(hidden, harness_mode="shim", headless=True)
    assert not shim_variant_matches(custom, harness_mode="shim")
    assert not shim_variant_matches(custom, harness_mode="shim", retail_clock=True)  # sha differs
    assert shim_variant_matches(custom, harness_mode="shim", retail_clock=True, shim_dll_sha="ab")
    assert not shim_variant_matches(old, harness_mode="shim", retail_clock=True)
    # An experimental phase (VIBQA_RETAIL_CLOCK_PHASE) is part of the key.
    phased = {**custom, "retail_clock_phase": 1}
    assert not shim_variant_matches(phased, harness_mode="shim", retail_clock=True, shim_dll_sha="ab")
    assert shim_variant_matches(
        phased, harness_mode="shim", retail_clock=True, shim_dll_sha="ab", retail_clock_phase=1
    )
    # None ignores the setting (WebUI "any run" lookups); tier0 runs never use the shim.
    assert shim_variant_matches(custom, harness_mode="shim", retail_clock=None, shim_dll_sha=None)
    assert shim_variant_matches({"harness_mode": "tier0"}, harness_mode="tier0", retail_clock=True)
    # find_matching_vib_run's matcher: default arguments keep picking only default-shim runs.
    assert _vib_run_matches_config(old, harness_mode="shim", load_pause=None)
    assert not _vib_run_matches_config(custom, harness_mode="shim", load_pause=None)


def test_h121_preworld_sync_keys_run_reuse(monkeypatch: pytest.MonkeyPatch) -> None:
    """H-121: the same DLL runs with and without pre-world sync, so the spec must be part of the key."""
    from vibqa.cli import _preworld_match_spec
    from vibqa.runners.viblivion_runner import H121_PREWORLD_ENV, H121_SHIM_SPEC

    base = {"harness_mode": "shim", "shim_dll_custom": True, "shim_dll_sha256": "AB", "retail_clock": True}
    proto = {**base, "h121_preworld_sync": H121_SHIM_SPEC}
    off = {**base, "h121_preworld_sync": None}
    kw = {"harness_mode": "shim", "retail_clock": True, "shim_dll_sha": "ab"}
    # Default (off) lookups never take a prototype run, with or without the summary field.
    assert shim_variant_matches(base, **kw)
    assert shim_variant_matches(off, **kw)
    assert not shim_variant_matches(proto, **kw)
    # Prototype lookups take only prototype runs with the same spec.
    assert shim_variant_matches(proto, **kw, preworld_sync=H121_SHIM_SPEC)
    assert not shim_variant_matches(off, **kw, preworld_sync=H121_SHIM_SPEC)
    assert not shim_variant_matches(proto, **kw, preworld_sync="631,638,2,99")
    assert shim_variant_matches(proto, **kw, preworld_sync=None)  # "any run" lookups
    # find_matching_vib_run's matcher and the CLI key follow the runner's env switch.
    assert not _vib_run_matches_config(
        proto, harness_mode="shim", load_pause=None, retail_clock=True, shim_dll_sha="ab"
    )
    monkeypatch.delenv(H121_PREWORLD_ENV, raising=False)
    monkeypatch.delenv("VIBQA_H121_FT_OFFSET", raising=False)
    assert _preworld_match_spec("shim", True) == ""
    monkeypatch.setenv(H121_PREWORLD_ENV, "1")
    assert _preworld_match_spec("shim", True) == H121_SHIM_SPEC
    assert _preworld_match_spec("shim", False) == ""  # the runner applies it only on the Retail clock
    assert _preworld_match_spec("tier0", True) == ""


def test_shim_log_reports_retail_clock(tmp_path: Path) -> None:
    log = tmp_path / "shim.log"
    assert shim_log_retail_clock_enabled(log) is None
    log.write_text("init: enabled=1\nretail_clock: enabled=1 phase=0 world_frame=812\n", encoding="utf-8")
    assert shim_log_retail_clock_enabled(log) is True
    log.write_text("retail_clock: enabled=0 phase=0\n", encoding="utf-8")
    assert shim_log_retail_clock_enabled(log) is False


# ---- Retail frame phase across loads --------------------------------------------------------


def test_clock_offsets_restore_retail_frame_after_load() -> None:
    samples = [_retail(f) for f in range(700, 1100)]
    ws, shim_at = build_shim_frame_lookup(samples, load_from_cell_change=True)
    assert ws == WORLD
    steps = retail_clock_offsets(samples, shim_at, ws)
    assert len(steps) == 1
    rel, off = steps[0]
    # Every gameplay frame after the load: Retail frame = world_start + rel + offset.
    for fr in range(BACK + 1, 1100):
        assert WORLD + shim_at(fr) + off == fr
    for fr in range(WORLD + 1, CHANGE):
        assert shim_at(fr) < rel and WORLD + shim_at(fr) == fr
    assert retail_clock_offsets(samples, None, ws) == []


def test_script_gets_clock_offset_lines_only_with_retail_clock() -> None:
    samples = [_retail(f) for f in range(700, 1100)]
    script = "900 key_down 0x11\n906 key_up 0x11\n1000 key_down 0x1F\n1001 key_up 0x1F\n"
    plain = extract_shim_script_from_retail_script(
        script, retail_state_samples=samples, load_pause=True
    )
    rc = extract_shim_script_from_retail_script(
        script, retail_state_samples=samples, load_pause=True, retail_clock=True
    )
    assert "clock_offset" not in plain
    lines = rc.splitlines()
    off_lines = [ln for ln in lines if "clock_offset" in ln]
    assert len(off_lines) == 1
    # The rest of the script is unchanged.
    assert [ln for ln in lines if "clock_offset" not in ln] == plain.splitlines()
    # It precedes the inputs of its frame.
    rel = int(off_lines[0].split()[0])
    same_frame = [ln for ln in lines if ln.split()[0] == str(rel)]
    assert same_frame[0] == off_lines[0]


# ---- the clock itself (model of AdvanceRetailClock in vib_sdl2_shim.cpp) --------------------


def _shim_retail_clock(
    world_frame: int, anchor: int, frames: int, offsets: list[tuple[int, int]], paused: dict[int, int]
) -> list[int]:
    """vms per shim frame: d = ms(L) - ms(L - 1), L = W + rel + offset(rel) after the anchor."""
    vms = [0]
    for nxt in range(1, frames):
        if nxt > anchor:
            rel = nxt - anchor - paused.get(nxt, 0)
            off = 0
            for r, o in offsets:
                if r <= rel:
                    off = o
            big_l = world_frame + rel + off
        else:
            big_l = nxt
        vms.append(vms[-1] + _retail_ms(big_l) - _retail_ms(big_l - 1))
    return vms


def test_shim_clock_reproduces_retail_fdelta_bits() -> None:
    world, anchor = 812, 123
    vms = _shim_retail_clock(world, anchor, 3000, [], {})
    qpf = 10_000_000
    for f in range(anchor + 1, 3000):
        retail_f = world + (f - anchor)
        retail_dms = _retail_ms(retail_f) - _retail_ms(retail_f - 1)
        assert vms[f] - vms[f - 1] == retail_dms
        # Retail: BSTimer::Update fDelta = (float)(dms * (double)0.001f).
        retail_fdelta = _f32(retail_dms * _f32(0.001))
        # viblivion UpdateHiRes: (float)((double)dQPC / QPF), QPC = base + vms * QPF / 1000.
        dqpc = (vms[f] * qpf) // 1000 - (vms[f - 1] * qpf) // 1000
        assert _f32(dqpc / qpf) == retail_fdelta
    steps = {vms[f] - vms[f - 1] for f in range(1, 3000)}
    assert steps == {16, 17}
    # 6 frames span 100 or 101 ms (6 x 16.667), 180 frames 3000 or 3001 ms: whole ms, never 99.99.
    assert {vms[f + 6] - vms[f] for f in range(anchor, 2990)} <= {100, 101}
    assert {vms[f + 180] - vms[f] for f in range(anchor, 2800)} <= {3000, 3001}


def test_shim_clock_follows_retail_frame_after_a_held_load() -> None:
    world, anchor = 800, 100
    # Shim: a 30-frame load held from rel 109 (frames 210..239 paused); Retail's load took 50 frames.
    paused = {f: min(max(0, f - 210), 31) for f in range(400)}
    vms = _shim_retail_clock(world, anchor, 400, [(110, 50)], paused)
    for f in range(250, 400):
        rel = f - anchor - paused[f]
        retail_f = world + rel + 50
        assert vms[f] - vms[f - 1] == _retail_ms(retail_f) - _retail_ms(retail_f - 1)


def test_shim_source_has_the_retail_clock() -> None:
    src = SHIM_CPP.read_text(encoding="utf-8", errors="replace")
    assert "VIBQA_RETAIL_CLOCK" in src
    assert re.search(r"RetailMs\(LONG64 L\) \{ return FloorDiv\(L \* 16667LL, 1000LL\); \}", src)
    # HarnessTick keeps the exact clock (the shot encoding depends on it).
    assert "harness ? VirtualQpcForFrame(clockFrame) : GameQpcForFrame(clockFrame)" in src
    assert "AdvanceRetailClock(g_frame + 1);" in src
