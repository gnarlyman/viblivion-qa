"""Preflight checks for loose game data outside the archive manifest."""

import struct
from pathlib import Path

import pytest

from vibqa import doctor
from vibqa.config import AppConfig


def test_missing_loose_data_fails_even_when_archives_pass(tmp_path: Path, monkeypatch) -> None:
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path / "source",
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path,
    )
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Oblivion.esm").touch()
    monkeypatch.setattr(doctor, "verify_sandbox_config", lambda *args, **kwargs: [])
    monkeypatch.setattr(doctor, "detect_vs2022", lambda: {})
    monkeypatch.setattr(doctor, "_port_listening", lambda port: False)
    report = doctor.run_doctor(cfg)
    checks = {item["name"]: item for item in report["checks"]}
    assert checks["game_data_manifest"]["status"] == "ok"
    loose = checks["game_data_loose"]
    assert loose["required"] and loose["status"] == "fail" and not report["ok"]
    for item in ("Music", "Video", "LSData", "Shaders/shaderpackage013.sdp"):
        assert item in loose["summary"]


@pytest.mark.parametrize("name", ["Music", "Video", "LSData"])
def test_loose_data_directories_and_package(tmp_path: Path, name: str) -> None:
    for sub in ("Music", "Video", "LSData", "Shaders"):
        if sub != name:
            (tmp_path / sub).mkdir()
    package = tmp_path / "Shaders" / "shaderpackage013.sdp"
    package.write_bytes(struct.pack("<III", 100, 1, 260) + bytes(260))
    assert doctor._loose_data_problems(tmp_path) == [f"{name}/ missing"]
    (tmp_path / name).mkdir()
    assert doctor._loose_data_problems(tmp_path) == []


@pytest.mark.parametrize("content", [b"", bytes(12), struct.pack("<III", 100, 1, 260)])
def test_incomplete_shader_package(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "Shaders").mkdir()
    (tmp_path / "Shaders" / "shaderpackage013.sdp").write_bytes(content)
    assert any("shaderpackage013.sdp" in p for p in doctor._loose_data_problems(tmp_path))
