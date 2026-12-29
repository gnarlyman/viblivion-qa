"""Unit and build tests for read-only ground-truth PDB specs and shim compilation."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from vibqa.play import symbols

BUILD_406_EXE = Path(r"E:\ViblivionQA\builds\qa-live-rc7\Oblivion64.exe")
SHIM_DIR = Path(__file__).resolve().parents[1] / "tools" / "vib_shim"


def _load_build_shim_module():
    spec = importlib.util.spec_from_file_location("build_shim", SHIM_DIR / "build_shim.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ground_truth_specs_wired_into_check_symbols_build_406() -> None:
    if not BUILD_406_EXE.is_file() or symbols.find_pdb(BUILD_406_EXE) is None:
        pytest.skip("Build #406 EXE/PDB not available on this host")
    manifest = symbols.check_symbols(BUILD_406_EXE, senses=3)
    for key, _, _ in symbols.GROUND_TRUTH_OFFSET_SPECS:
        assert key in manifest.offsets, f"Missing ground-truth offset {key}"
        assert isinstance(manifest.offsets[key], int) and manifest.offsets[key] >= 0
    for key in symbols.GROUND_TRUTH_SYMBOLS:
        assert key in manifest.rvas, f"Missing ground-truth RVA {key}"
        assert isinstance(manifest.rvas[key], int) and manifest.rvas[key] > 0


def test_shim_builds_and_matches_bundled_exports(tmp_path: Path) -> None:
    build_shim = _load_build_shim_module()
    try:
        build_shim.find_vcvars64()
    except FileNotFoundError:
        pytest.skip("MSVC vcvars64.bat not installed on this host")
    dll = build_shim.build_shim(out_dir=tmp_path, quiet=True)
    assert dll.is_file() and dll.stat().st_size > 0
    built_exports = set(build_shim.extract_pe_exports(dll))
    bundled = {
        ln.strip()
        for ln in (SHIM_DIR / "sdl2_exports.txt").read_text(encoding="ascii").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    }
    assert bundled <= built_exports
    assert set(build_shim.WRAPPED_EXPORTS) <= built_exports


def test_shim_declares_no_bmp_shm_capture_flag() -> None:
    src = (SHIM_DIR / "vib_sdl2_shim.cpp").read_text(encoding="utf-8")
    assert "VIBQA_TURN_NO_BMP" in src
    assert '"no_bmp "' in src
    assert '\\"shm\\":1' in src
