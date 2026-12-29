"""System disk inventory, including offline and multi-volume drives."""

import subprocess
from unittest.mock import Mock

from fastapi.testclient import TestClient

from vibqa.config import AppConfig
from vibqa.web import disks
from vibqa.web.app import create_app


def test_inventory_groups_data_volumes_and_skips_virtual_disks():
    def device(number, bus="NVMe", offline=False):
        return dict(Number=number, Bus=bus, FriendlyName="SSD", Size=500, IsOffline=offline)

    def partition(number, *paths, kind="Basic", hidden=False):
        return dict(DiskNumber=0, PartitionNumber=number, Type=kind, IsHidden=hidden, AccessPaths=paths)

    rows = disks._devices(
        {
            "disks": [device(1, "USB", offline=True), device(0), device(2, "Virtual"), device(3, "iSCSI")],
            "parts": [
                partition(1, "system", kind="System"),
                partition(2, "C:\\", "volume1"),
                partition(3, "hidden", hidden=True),
                partition(4, "C:\\Games\\", "volume2"),
                partition(5, "recovery", kind="Recovery"),
                partition(6, r"\\?\Volume{missing}"),
            ],
            "volumes": [
                dict(Path="Volume1", DriveLetter="C", Size=300, SizeRemaining=0),
                dict(Path="volume2", DriveLetter="\0", Size=100, SizeRemaining=60),
            ],
        }
    )
    assert [d["number"] for d in rows] == [0, 1]
    assert rows[0]["volumes"] == [
        dict(label="C:", total=300, free=0),
        dict(label="C:\\Games\\", total=100, free=60),
        dict(label="Partition 6", total=None, free=None),
    ]
    assert rows[1]["offline"] and not rows[1]["volumes"]


def test_disk_endpoint_refreshes_independently_of_doctor(tmp_path, monkeypatch):
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path,
        game_dir=tmp_path,
        standins_dir=tmp_path,
        retail_exe=tmp_path / "game.exe",
        artifacts_root=tmp_path / "qa",
    )
    client = TestClient(create_app(cfg))
    probe = Mock(side_effect=[[{"number": 0}], subprocess.TimeoutExpired("inventory", 12), []])
    monkeypatch.setattr(disks, "_WINDOWS", True)
    monkeypatch.setattr(disks, "_probe", probe)
    monkeypatch.setattr(disks, "_until", 0)
    monkeypatch.setattr(disks, "_snapshot", {})
    for _ in range(2):
        assert client.get("/api/doctor/disks").json()["disks"] == [{"number": 0}]
    assert probe.call_count == 1
    monkeypatch.setattr(disks, "_until", 0)
    assert "error" in client.get("/api/doctor/disks").json()
    monkeypatch.setattr(disks, "_until", 0)
    assert client.get("/api/doctor/disks").json()["disks"] == []
    assert client.app.state.db.latest_doctor_snapshot() is None
