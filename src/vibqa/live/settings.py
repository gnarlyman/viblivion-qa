"""Where recordings go and how large the video is. Edited on the WebUI's Settings page."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path, PureWindowsPath

DEFAULT_FOLDER = r"Z:\Viblivion QA\AI recordings"
FPS_CHOICES = (30, 60)
HEIGHT_CHOICES = (720, 1080, 1440, 0)  # 0 = the game's own size
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]+")


@dataclass(frozen=True, slots=True)
class LiveSettings:
    folder: str = DEFAULT_FOLDER
    fps: int = 30
    max_height: int = 1080


def _file(artifacts_root: Path) -> Path:
    return artifacts_root / "live_video" / "settings.json"


def load(artifacts_root: Path) -> LiveSettings:
    base = LiveSettings()
    try:
        raw = json.loads(_file(artifacts_root).read_text(encoding="utf-8"))
        folder, fps, height = raw.get("folder"), raw.get("fps"), raw.get("max_height")
    except (OSError, ValueError, AttributeError):
        return base
    return LiveSettings(
        folder if isinstance(folder, str) and folder.strip() else base.folder,
        fps if fps in FPS_CHOICES else base.fps,
        height if height in HEIGHT_CHOICES else base.max_height,
    )


def save(artifacts_root: Path, settings: LiveSettings) -> None:
    path = _file(artifacts_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _mapped_drive(letter: str) -> str:
    """The network share behind a drive letter this user mapped, from the registry."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Network\{letter}") as key:
            return str(winreg.QueryValueEx(key, "RemotePath")[0])
    except (ImportError, OSError):
        return ""


def resolve_folder(text: str) -> Path:
    r"""An absolute folder. A mapped drive exists only in the logon that mapped it (a service or an elevated
    process does not see `Z:`), so its share path is used when the letter is missing."""
    text = text.strip().strip('"')
    pure = PureWindowsPath(text)
    if not text or not pure.is_absolute() or ".." in pure.parts or any(ord(c) < 32 for c in text):
        raise ValueError(r"Enter a full folder path, such as Z:\Recordings or \\server\share\Recordings.")
    drive = pure.drive
    if len(drive) == 2 and not os.path.exists(drive + "\\"):
        share = _mapped_drive(drive[0])
        if share:
            return Path(share.rstrip("\\") + "\\", *pure.parts[1:])
    return Path(text)


def folder_status(text: str) -> dict[str, object]:
    """Whether the folder can be reached, without creating anything. May block on a sleeping NAS."""
    folder = resolve_folder(text)
    probe = folder
    while not probe.is_dir():
        if probe.parent == probe:
            return {"ok": False, "path": str(folder), "message": "This location is not reachable."}
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    return {"ok": True, "path": str(folder), "exists": probe == folder, "free_bytes": usage.free,
            "total_bytes": usage.total}


def prepare_folder(text: str) -> dict[str, object]:
    """Create the folder and prove that a file can be written there. Raises OSError when it cannot."""
    folder = resolve_folder(text)
    folder.mkdir(parents=True, exist_ok=True)
    probe = folder / f".vibqa-write-test-{secrets.token_hex(4)}"
    probe.write_bytes(b"ok")
    probe.unlink()
    return folder_status(text)


def recording_path(folder: Path, session_id: str, stamp: str) -> Path:
    """`<folder>/<session>/<session>_<stamp>.mp4`, numbered if that exists."""
    name = _UNSAFE.sub("_", session_id).strip(".") or "session"
    base = folder / name / f"{name}_{stamp}.mp4"
    path, n = base, 1
    while path.exists():
        n += 1
        path = base.with_name(f"{base.stem}_{n}.mp4")
    return path
