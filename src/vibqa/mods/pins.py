"""`scenarios/mods.json`: the exact Nexus Mods file behind each mod, and which of its folders to use."""

from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class PinError(ValueError):
    """`mods.json` is not usable as written."""


@dataclass(frozen=True, slots=True)
class InstallRule:
    source: str  # folder in the archive, "" = its top level
    target: str  # "Data" or a folder below it


@dataclass(frozen=True, slots=True)
class ModFile:
    name: str
    size: int
    sha256: str
    install: tuple[InstallRule, ...]
    file_id: int | None = None  # Nexus file ID; unknown for a file that was added by hand


@dataclass(frozen=True, slots=True)
class ModPin:
    name: str
    title: str
    version: str
    game: str
    mod_id: int
    files: tuple[ModFile, ...]
    tree_sha256: str
    exclude: tuple[str, ...] = ()
    obse: dict[str, str] = field(default_factory=dict)  # 32-bit OBSE plugin DLL name -> SHA-256

    @property
    def tree(self) -> str:
        return self.tree_sha256[:16]

    @property
    def url(self) -> str:
        return f"https://www.nexusmods.com/{self.game}/mods/{self.mod_id}?tab=files"


def pins_path(scenarios_dir: Path) -> Path:
    return scenarios_dir / "mods.json"


def clean_name(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise PinError(f"Mod name {name!r} must be 1-40 of a-z, 0-9, '-' and '_'")
    return name


def _sha(value: Any, what: str) -> str:
    text = str(value or "").lower()
    if not _SHA256.fullmatch(text):
        raise PinError(f"{what} needs a full SHA-256")
    return text


def clean_folder(text: Any, what: str) -> str:
    """A relative folder with forward slashes, or "" for the top level."""
    parts = [p for p in str(text or "").replace("\\", "/").split("/") if p not in ("", ".")]
    if str(text or "").startswith(("/", "\\")) or any(p == ".." or ":" in p for p in parts):
        raise PinError(f"{what}: {text!r} must be a relative folder")
    return "/".join(parts)


def make_rule(source: Any, target: Any, what: str) -> InstallRule:
    folder = clean_folder(target, what)
    if folder.split("/")[0].lower() != "data":
        raise PinError(f"{what}: mods can only be installed below Data, got {target!r}")
    return InstallRule(clean_folder(source, what), "/".join(["Data", *folder.split("/")[1:]]))


def parse_pin(name: str, raw: Any) -> ModPin:
    clean_name(name)
    if not isinstance(raw, dict):
        raise PinError(f"{name}: expected an object")
    try:
        nexus = raw["nexus"]
        files = tuple(
            ModFile(
                name=str(f["name"]),
                size=int(f["size"]),
                sha256=_sha(f["sha256"], f"{name}: {f['name']}"),
                install=tuple(make_rule(r["from"], r["to"], name) for r in f["install"]),
                file_id=int(f["file_id"]) if f.get("file_id") else None,
            )
            for f in raw["files"]
        )
        pin = ModPin(
            name=name,
            title=str(raw["title"]),
            version=str(raw.get("version") or ""),
            game=str(nexus["game"]),
            mod_id=int(nexus["mod_id"]),
            files=files,
            tree_sha256=_sha(raw["tree_sha256"], f"{name}: tree_sha256"),
            exclude=tuple(str(x) for x in raw.get("exclude") or ()),
            obse={str(k): _sha(v, f"{name}: {k}") for k, v in (raw.get("obse") or {}).items()},
        )
    except PinError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise PinError(f"{name}: missing or wrong field ({type(exc).__name__}: {exc})") from None
    if not files or any(not f.install for f in files):
        raise PinError(f"{name}: needs at least one file, each with an install entry")
    for f in files:
        if f.name != Path(f.name.replace("\\", "/")).name or ":" in f.name or f.name in ("", ".", ".."):
            raise PinError(f"{name}: {f.name!r} must be a bare file name")
    for dll in pin.obse:
        parts = dll.split("/")
        if (
            "\\" in dll
            or ":" in dll
            or len(parts) > 2
            or any(not p or p in (".", "..") for p in parts)
            or not parts[-1].lower().endswith(".dll")
            or len(parts[-1]) <= 4
        ):
            raise PinError(f"{name}: OBSE plugin {dll!r} must be a bare .dll name (or Subdir/Name.dll)")
    return pin


def load_pins(scenarios_dir: Path) -> dict[str, ModPin]:
    from vibqa.scenarios import _manifest_cache

    path = pins_path(scenarios_dir)
    cache = _manifest_cache.get()
    if cache is not None and path in cache:
        return cache[path]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise PinError(f"{path}: {exc}") from None
    if not isinstance(raw, dict) or raw.get("version") != 1 or not isinstance(raw.get("mods"), dict):
        raise PinError(f'{path}: expected {{"version": 1, "mods": {{…}}}}')
    result = {name: parse_pin(name, entry) for name, entry in raw["mods"].items()}
    if cache is not None:
        cache[path] = result
    return result


def pin_to_dict(pin: ModPin) -> dict[str, Any]:
    return {
        "title": pin.title,
        "version": pin.version,
        "nexus": {"game": pin.game, "mod_id": pin.mod_id},
        "files": [
            {
                "name": f.name,
                "file_id": f.file_id,
                "size": f.size,
                "sha256": f.sha256,
                "install": [{"from": r.source, "to": r.target} for r in f.install],
            }
            for f in pin.files
        ],
        **({"exclude": list(pin.exclude)} if pin.exclude else {}),
        **({"obse": pin.obse} if pin.obse else {}),
        "tree_sha256": pin.tree_sha256,
    }


def save_pin(scenarios_dir: Path, pin: ModPin) -> Path:
    pins = {**load_pins(scenarios_dir), pin.name: pin}
    body = {"version": 1, "mods": {name: pin_to_dict(pins[name]) for name in sorted(pins)}}
    path = pins_path(scenarios_dir)
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return path
