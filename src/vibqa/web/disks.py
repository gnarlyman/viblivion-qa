"""Physical disk and filesystem usage for the Windows host running the WebUI."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)
_WINDOWS = os.name == "nt"

# Take one inventory per refresh. Volume GUIDs link partitions to filesystems
# even when mounted in a folder or reachable through several different paths.
_INVENTORY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$disks = @(Get-Disk | Select-Object Number, FriendlyName, Size, IsOffline, @{n='Bus';e={[string]$_.BusType}})
$parts = @(Get-Partition | Select-Object DiskNumber, PartitionNumber, Type, IsHidden, AccessPaths)
$volumes = @(Get-Volume | Select-Object Path, DriveLetter, Size, SizeRemaining)
@{disks=$disks;parts=$parts;volumes=$volumes} | ConvertTo-Json -Depth 5 -Compress
"""


def _devices(inventory: dict) -> list[dict]:
    volumes = {v["Path"].casefold(): v for v in inventory["volumes"] if v.get("Path")}
    devices = {}
    for disk in sorted(inventory["disks"], key=lambda d: d["Number"]):
        bus = disk["Bus"] or "Unknown"
        if bus.casefold() in {
            "iscsi",
            "virtual",
            "file backed virtual",
            "spaces",
            "storage spaces",
            "fibre channel",
        }:
            continue
        number = disk["Number"]
        devices[number] = dict(
            number=number,
            model=disk["FriendlyName"],
            bus=bus,
            size=disk["Size"],
            offline=disk["IsOffline"],
            volumes=[],
        )
    for part in sorted(inventory["parts"], key=lambda p: p["PartitionNumber"]):
        device = devices.get(part["DiskNumber"])
        if not device or device["offline"] or part["IsHidden"]:
            continue
        if part["Type"] in {"System", "Recovery", "Reserved"}:
            continue
        paths = part["AccessPaths"] or []
        volume = next((volumes[p.casefold()] for p in paths if p.casefold() in volumes), {})
        letter = (volume.get("DriveLetter") or "").strip("\0")
        mount = next((p for p in paths if p[1:3] == ":\\"), None)
        label = f"{letter}:" if letter else mount or f"Partition {part['PartitionNumber']}"
        total, free = volume.get("Size"), volume.get("SizeRemaining")
        readable = total and free is not None and 0 <= free <= total
        device["volumes"].append(
            dict(label=label, total=total if readable else None, free=free if readable else None)
        )
    return list(devices.values())


def _probe() -> list[dict]:
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", "-"],
        input=_INVENTORY,
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=12,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return _devices(json.loads(result.stdout))


_lock = threading.Lock()
_until = 0.0
_snapshot: dict = {}


def disk_usage() -> dict:
    """Share a short-lived sample across tabs, independently of the stored doctor report."""
    global _until, _snapshot
    if not _WINDOWS:
        return {"disks": [], "error": "Physical disk inventory requires Windows."}
    with _lock:
        if time.monotonic() >= _until:
            try:
                _snapshot = {"disks": _probe(), "sampled_at": int(time.time())}
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
                log.warning("Cannot read Windows disk usage", exc_info=True)
                _snapshot = {"disks": [], "error": "Disk usage unavailable. Retrying automatically."}
            _until = time.monotonic() + 15
        return _snapshot
