"""Unpacking a downloaded archive with 7-Zip. Archives are untrusted: their list is checked first."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

ARCHIVE_SUFFIXES = (".zip", ".7z", ".rar")
MAX_FILES = 200_000
MAX_UNPACKED = 60 * 1024**3
KEEP_FREE = 10 * 1024**3
_BAD_CHARS = re.compile(r'[\x00-\x1f<>:"|?*]')
_LINK_ATTRIBUTES = re.compile(r"(?:^|\s)l[r-][w-][xsS-]")
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", re.IGNORECASE)


class UnpackError(RuntimeError):
    """The archive cannot be used."""


@dataclass(frozen=True, slots=True)
class Entry:
    path: str  # forward slashes
    size: int


def find_7zip() -> Path | None:
    on_path = shutil.which("7z")
    if on_path:
        return Path(on_path)
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        exe = Path(os.environ.get(var) or "C:/Program Files") / "7-Zip" / "7z.exe"
        if exe.is_file():
            return exe
    return None


def _run(*args: str) -> str:
    exe = find_7zip()
    if exe is None:
        raise UnpackError("7-Zip is not installed. Get it from https://www.7-zip.org/")
    done = subprocess.run(
        [str(exe), *args],
        stdin=subprocess.DEVNULL,  # a password prompt fails instead of waiting
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    out = done.stdout.decode("utf-8", errors="replace")
    if done.returncode != 0:
        lines = f"{out}\n{done.stderr.decode('utf-8', errors='replace')}".splitlines()
        reason = next((ln.strip() for ln in lines if "error" in ln.lower() or "password" in ln.lower()), "")
        raise UnpackError(f"7-Zip failed with code {done.returncode}. {reason}".strip())
    return out


def _check_path(text: str) -> str:
    path = text.replace("\\", "/")
    parts = path.split("/")
    if (
        path.startswith("/")
        or _BAD_CHARS.search(path)
        or any(p in ("", ".", "..") or p != p.rstrip(" .") or _RESERVED.fullmatch(p) for p in parts)
    ):
        raise UnpackError(f"Unsafe path in the archive: {text!r}")
    return path


def list_archive(archive: Path) -> list[Entry]:
    """The files in the archive. Raises for unsafe paths, links, passwords and oversized content."""
    if archive.suffix.lower() not in ARCHIVE_SUFFIXES:
        raise UnpackError(f"{archive.name}: only {', '.join(ARCHIVE_SUFFIXES)} archives are supported")
    entries: list[Entry] = []
    seen: set[str] = set()
    for block in re.split(r"\r?\n\r?\n", _run("l", "-slt", "-ba", "-sccUTF-8", "--", str(archive))):
        info: dict[str, str] = {}
        for ln in block.splitlines():
            key, sep, value = ln.partition(" = ")
            if sep:
                info.setdefault(key, value)  # the first wins: a comment can hold "Path = …" lines too
        if "Path" not in info:
            continue
        attributes = info.get("Attributes", "")
        if (
            info.get("Symbolic Link", "").strip()
            or info.get("Hard Link", "").strip()
            or _LINK_ATTRIBUTES.search(attributes)
        ):
            raise UnpackError(f"The archive contains a link: {info['Path']!r}")
        if info.get("Encrypted", "").strip() == "+":
            raise UnpackError("The archive is password protected")
        if info.get("Folder", "").strip() == "+" or "D" in (attributes.split()[:1] or [""])[0]:
            _check_path(info["Path"].rstrip("\\/"))
            continue
        path = _check_path(info["Path"])
        if path.lower() in seen:
            raise UnpackError(f"The archive contains the same file twice: {path!r}")
        seen.add(path.lower())
        entries.append(Entry(path, int(info.get("Size", "").strip() or 0)))
        if len(entries) > MAX_FILES:
            raise UnpackError(f"The archive has more than {MAX_FILES:,} files")
    if not entries:
        raise UnpackError("The archive is empty")
    if sum(e.size for e in entries) > MAX_UNPACKED:
        raise UnpackError(f"The archive unpacks to more than {MAX_UNPACKED // 1024**3} GB")
    return entries


def unpack(archive: Path, entries: list[Entry], dest: Path) -> None:
    """Unpack into `dest`, a new folder, and check that exactly the listed files arrived."""
    dest.mkdir(parents=True)
    need, free = sum(e.size for e in entries), shutil.disk_usage(dest).free
    if free < need + KEEP_FREE:
        raise UnpackError(
            f"Not enough free space: needs {need / 1e9:.1f} GB plus 10 GB, has {free / 1e9:.1f} GB"
        )
    _run("x", "-y", "-bd", "-bb0", "-sccUTF-8", f"-o{dest}", "--", str(archive))
    wanted = {e.path.lower(): e.size for e in entries}
    for folder, dirs, files in os.walk(dest):
        for name in dirs + files:
            path = Path(folder) / name
            if path.is_symlink() or getattr(os.path, "isjunction", lambda _p: False)(path):
                raise UnpackError(f"The archive created a link: {name!r}")
        for name in files:
            path = Path(folder) / name
            rel = path.relative_to(dest).as_posix()
            if wanted.pop(rel.lower(), None) != path.stat().st_size:
                raise UnpackError(f"{rel!r} does not match the archive's list")
    if wanted:
        raise UnpackError(f"{len(wanted)} files were not unpacked, such as {next(iter(wanted))!r}")
