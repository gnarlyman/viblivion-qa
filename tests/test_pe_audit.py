"""Tests for pure-Python PE32/PE64 import parser and viblivion DLL isolation audit."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from vibqa.compare.pe_audit import audit_viblivion_exe, parse_pe_imports


def test_parse_system_x64_pe() -> None:
    py_exe = Path(sys.executable)
    parsed_py = parse_pe_imports(py_exe)
    assert parsed_py["arch"] == "x64"
    assert any(d.lower() == "kernel32.dll" for d in parsed_py["direct_imports"])

    notepad = Path(r"C:\Windows\System32\notepad.exe")
    if notepad.is_file():
        parsed_np = parse_pe_imports(notepad)
        assert parsed_np["arch"] == "x64"
        assert any(d.lower() == "user32.dll" for d in parsed_np["direct_imports"])
        assert len(parsed_np["delay_imports"]) > 0


def test_audit_flags_forbidden_and_unisolated(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rt = tmp_path / "viblivion"
    rt.mkdir()
    (rt / "SDL2.dll").write_bytes(b"stub")
    (rt / "OpenAL32.dll").write_bytes(b"stub")
    exe = tmp_path / "Oblivion.exe"
    exe.write_bytes(b"MZ")

    monkeypatch.setattr(
        "vibqa.compare.pe_audit.parse_pe_imports",
        lambda _p: {
            "path": str(exe),
            "arch": "x64",
            "direct_imports": ["KERNEL32.dll", "d3d9.dll", "SDL2.dll"],
            "delay_imports": ["OpenAL32.dll"],
        },
    )
    res = audit_viblivion_exe(exe)
    assert res["ok"] is False
    assert "d3d9.dll" in res["forbidden_imports"]
    assert "SDL2.dll" in res["unisolated_direct_imports"]

    monkeypatch.setattr(
        "vibqa.compare.pe_audit.parse_pe_imports",
        lambda _p: {
            "path": str(exe),
            "arch": "x64",
            "direct_imports": ["KERNEL32.dll", "USER32.dll"],
            "delay_imports": ["SDL2.dll", "OpenAL32.dll"],
        },
    )
    res_clean = audit_viblivion_exe(exe)
    assert res_clean["ok"] is True
    assert res_clean["forbidden_imports"] == []
