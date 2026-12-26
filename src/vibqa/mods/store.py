r"""The mod store: archives as downloaded, and one unpacked package per pin.

    <store>\inbox\                        archives downloaded by hand
    <store>\archives\<mod_id>\<sha16>\    archives in use
    <store>\packages\<name>\<tree16>\     Data\, obse\, package.json

A package is built in `staging`, renamed into place when complete and never changed afterwards. A changed
pin gets another folder, so a running game keeps its files.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import secrets
import shutil
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from vibqa.config import AppConfig
from vibqa.mods import nexus
from vibqa.mods.pins import InstallRule, ModFile, ModPin, PinError, load_pins, make_rule
from vibqa.mods.unpack import KEEP_FREE, Entry, UnpackError, _check_path, list_archive, unpack
from vibqa.sandbox import MOD_FILE_DATE, file_sha256

STORE_ENV = "VIBQA_MODS_DIR"
_LOCK_WAIT_S = 1800.0
# Never placed in Data. A pin has to name an OBSE plugin and its hash.
PROGRAM_SUFFIXES = (".dll", ".exe", ".asi", ".com", ".scr", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".lnk")
_DATA_FOLDERS = frozenset(
    "distantlod facegen fonts lsdata menus meshes music obse shaders sound textures trees video".split()
)
_DATA_FILES = (".esp", ".esm", ".bsa")


class ModsMissing(RuntimeError):
    """A mod is not in the store and has to be downloaded."""


class ModsInvalid(RuntimeError):
    """The files are not the pinned ones, or the store cannot be used."""


@dataclass(frozen=True, slots=True)
class Package:
    name: str
    tree: str
    folder: Path

    @property
    def data(self) -> Path:
        return self.folder / "Data"

    @property
    def obse(self) -> Path:
        return self.folder / "obse"


@dataclass(frozen=True, slots=True)
class Built:
    tree_sha256: str
    files: int
    size: int
    dropped: tuple[str, ...]  # programs left out


# --- the store folder ---------------------------------------------------------------------------------


def default_root(cfg: AppConfig) -> Path:
    return cfg.artifacts_root / "mods"


def store_root(cfg: AppConfig) -> Path:
    """The folder from the environment, else from the Settings page, else the default."""
    text = os.environ.get(STORE_ENV, "").strip() or saved_folder(cfg)
    return Path(text) if text else default_root(cfg)


def _settings_file(cfg: AppConfig) -> Path:
    return cfg.artifacts_root / "mods_settings.json"


def saved_folder(cfg: AppConfig) -> str:
    try:
        folder = json.loads(_settings_file(cfg).read_text(encoding="utf-8")).get("folder")
    except (OSError, ValueError, AttributeError):
        return ""
    return folder.strip() if isinstance(folder, str) else ""


def save_folder(cfg: AppConfig, folder: str) -> None:
    """Use this folder from now on, or the default for "". Files in the old one stay there."""
    path = _settings_file(cfg)
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps({"folder": folder}, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _links_work(folder: Path) -> bool:
    """Whether junctions can point here: a local drive with reparse points (NTFS, ReFS)."""
    if os.name != "nt":
        return True
    import ctypes

    drive = folder.drive
    if len(drive) != 2:
        return False
    k32, flags = ctypes.windll.kernel32, ctypes.c_ulong(0)
    remote, supports_reparse_points = 4, 0x80
    if k32.GetDriveTypeW(drive + "\\") == remote:
        return False
    if not k32.GetVolumeInformationW(drive + "\\", None, 0, None, None, ctypes.byref(flags), None, 0):
        return False
    return bool(flags.value & supports_reparse_points)


def check_store_root(cfg: AppConfig, root: Path) -> None:
    """Raise ModsInvalid if this folder cannot be the store."""
    if not root.is_absolute():
        raise ModsInvalid(f"The mods folder needs a full path, got {str(root)!r}")
    if not _links_work(root):
        raise ModsInvalid(
            f"{root}: the mods folder has to be on a local NTFS drive, because sandboxes link to it"
        )
    profile = Path(os.environ.get("USERPROFILE") or Path.home())
    for taken in (cfg.game_dir, profile / "Documents" / "My Games"):
        if root.resolve().is_relative_to(taken.resolve()):
            raise ModsInvalid(f"The mods folder cannot be inside {taken}")


@contextmanager
def _locked(root: Path, name: str) -> Iterator[None]:
    """One process at a time per mod. The system releases it if the holder dies."""
    folder = root / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{name}.lock").open("a+b") as fh:
        deadline = time.monotonic() + _LOCK_WAIT_S
        while True:
            try:
                _lock_byte(fh.fileno(), True)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise ModsInvalid(f"{name}: another process has been preparing it for too long") from None
                time.sleep(0.2)
        try:
            yield
        finally:
            _lock_byte(fh.fileno(), False)


def _lock_byte(fd: int, on: bool) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK if on else msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, (fcntl.LOCK_EX | fcntl.LOCK_NB) if on else fcntl.LOCK_UN)


# --- archives -----------------------------------------------------------------------------------------


def archive_path(root: Path, pin: ModPin, file: ModFile) -> Path:
    return root / "archives" / str(pin.mod_id) / file.sha256[:16] / file.name


def _is_file(path: Path, file: ModFile) -> bool:
    return path.is_file() and path.stat().st_size == file.size and file_sha256(path) == file.sha256


def add_archive(root: Path, pin: ModPin, file: ModFile, source: Path, *, move: bool = False) -> Path:
    """Put a checked archive in the store."""
    dest = archive_path(root, pin, file)
    if dest.is_file():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f"{dest.name}.{secrets.token_hex(4)}.part")
    try:
        if move:
            os.replace(source, part)
        else:
            shutil.copyfile(source, part)
        if not _is_file(part, file):
            raise ModsInvalid(f"{source.name} changed while it was copied")
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)
    return dest


def match_archive(pins: Iterable[ModPin], source: Path) -> tuple[ModPin, ModFile] | None:
    """The pin that wants this file, by content. Its name does not matter."""
    size = source.stat().st_size
    wanted = [(pin, f) for pin in pins for f in pin.files if f.size == size]
    if not wanted:
        return None
    sha = file_sha256(source)
    return next(((pin, f) for pin, f in wanted if f.sha256 == sha), None)


def _find_archive(root: Path, pin: ModPin, file: ModFile) -> Path:
    kept = archive_path(root, pin, file)
    if kept.exists():
        if not _is_file(kept, file):
            raise ModsInvalid(f"{kept} is not the pinned file any more. Delete it and import it again.")
        return kept
    inbox = root / "inbox"
    for path in sorted(inbox.iterdir()) if inbox.is_dir() else ():
        if _is_file(path, file):
            return add_archive(root, pin, file, path, move=True)
    raise ModsMissing(
        f"{pin.title} {pin.version} is not downloaded. Connect a Nexus account on the Settings page, "
        f"or {_by_hand(root, pin, file)}"
    )


def _by_hand(root: Path, pin: ModPin, file: ModFile) -> str:
    inbox = root / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    return f"get {file.name!r} from {pin.url} and save it in {inbox}. Then try again."


def check_space(root: Path, size: int) -> None:
    if shutil.disk_usage(root).free < size + KEEP_FREE:
        raise ModsInvalid(f"There is not enough free space in {root}")


def _get_archive(
    cfg: AppConfig, root: Path, pin: ModPin, file: ModFile, part: Path, progress: nexus.Progress | None
) -> Path:
    """The archive from the store or the inbox, else from Nexus if an account is connected."""
    try:
        return _find_archive(root, pin, file)
    except ModsMissing:
        key = nexus.load_key(cfg)
        if key is None:
            raise
    check_space(root, file.size)
    try:
        nexus.download(key, pin, file, part, progress)
    except nexus.PremiumOnly as exc:
        raise ModsMissing(f"{pin.title}: {exc} Please {_by_hand(root, pin, file)}") from None
    except nexus.NexusError as exc:
        raise ModsMissing(f"{pin.title}: {exc}") from None
    if not _is_file(part, file):
        raise ModsInvalid(f"{pin.title}: Nexus Mods sent another file than the pinned {file.name!r}")
    return add_archive(root, pin, file, part, move=True)


# --- packages -----------------------------------------------------------------------------------------


def package_dir(root: Path, pin: ModPin) -> Path:
    return root / "packages" / pin.name / pin.tree


def propose_install(entries: list[Entry]) -> InstallRule:
    """The archive folder that is the game's Data folder. Raises when that is not clear."""
    prefix = ""
    while True:
        here = [e.path[len(prefix) :] for e in entries if e.path.startswith(prefix)]
        folders = {p.split("/")[0] for p in here if "/" in p}
        data = [f for f in folders if f.lower() == "data"]
        if len(data) == 1:
            return make_rule(prefix + data[0], "Data", "layout")
        if any(f.lower() in _DATA_FOLDERS for f in folders) or any(
            "/" not in p and p.lower().endswith(_DATA_FILES) for p in here
        ):
            return make_rule(prefix, "Data", "layout")
        if len(folders) != 1:
            top = ", ".join(sorted({p.split("/")[0] for p in here})[:12])
            raise ModsInvalid(f"It is not clear what belongs in Data. Found: {top}. Use --install FROM=TO.")
        prefix += f"{folders.pop()}/"


def _target_with_rule(path: str, rules: tuple[InstallRule, ...]) -> tuple[int, str] | None:
    """Where an archive file goes and which rule matched. Deepest match wins (later rule on ties)."""
    best: tuple[int, InstallRule] | None = None
    low_path = path.lower()
    for idx, rule in enumerate(rules):
        low_src = rule.source.lower()
        exact = bool(low_src) and low_path == low_src
        inside = not low_src or low_path.startswith(low_src + "/")
        if (exact or inside) and (best is None or len(rule.source) >= len(best[1].source)):
            best = (idx, rule)
    if best is None:
        return None
    idx, rule = best
    if rule.source and low_path == rule.source.lower():
        last_target = rule.target.rsplit("/", 1)[-1]
        if "." in last_target and rule.target.lower() != "data":
            return idx, rule.target
        return idx, f"{rule.target}/{path.rsplit('/', 1)[-1]}"
    return idx, f"{rule.target}/{path[len(rule.source) + 1 :] if rule.source else path}"


def _target(path: str, rules: tuple[InstallRule, ...]) -> str | None:
    """Where an archive file goes. The deepest matching folder or exact file rule decides."""
    matched = _target_with_rule(path, rules)
    return matched[1] if matched is not None else None


def _excluded(path: str, patterns: tuple[str, ...]) -> bool:
    low = path.lower()
    return any(
        fnmatch.fnmatchcase(low, p.lower()) or fnmatch.fnmatchcase(low.rsplit("/", 1)[-1], p.lower())
        for p in patterns
    )


def _rule_targets_omod(entry_path: str, rules: tuple[InstallRule, ...]) -> bool:
    """True when an install rule explicitly selects or descends into this `.omod` entry."""
    low = entry_path.lower()
    if not low.endswith(".omod"):
        return False
    return any(
        (src := rule.source.lower()) == low or src.startswith(low + "/")
        for rule in rules
    )


def _expand_targeted_omods(
    entries: list[Entry], file: ModFile, scratch: Path
) -> list[tuple[str, Path]]:
    """Return `(virtual_path, disk_path)` pairs, expanding any `.omod` explicitly targeted by `install`."""
    from vibqa.mods.omod import list_omod, unpack_omod

    expanded: list[tuple[str, Path]] = []
    omod_idx = 0
    for entry in entries:
        disk_path = scratch / entry.path
        if _rule_targets_omod(entry.path, file.install):
            sub_entries = list_omod(disk_path)
            sub_dest = scratch.parent / f"{scratch.name}_omod{omod_idx}"
            omod_idx += 1
            unpack_omod(disk_path, sub_entries, sub_dest)
            for sub in sub_entries:
                expanded.append((f"{entry.path}/{sub.path}", sub_dest / sub.path))
        else:
            expanded.append((entry.path, disk_path))
    return expanded


def _place(pin: ModPin, file: ModFile, archive: Path, scratch: Path, out: Path) -> list[str]:
    """Unpack one archive and move its files into the package. Returns the programs left out."""
    entries = list_archive(archive)
    unpack(archive, entries, scratch)
    obse = {name.lower(): (name, sha) for name, sha in pin.obse.items()}
    dropped: list[str] = []
    moves_by_dest: dict[str, tuple[int, Path, Path]] = {}
    for entry_path, source in _expand_targeted_omods(entries, file, scratch):
        matched = _target_with_rule(entry_path, file.install)
        if matched is None or _excluded(entry_path, pin.exclude):
            continue
        rule_idx, target = matched
        _check_path(target)
        base = entry_path.rsplit("/", 1)[-1].lower()
        rel_obse = target[18:].lower() if target.lower().startswith("data/obse/plugins/") else ""
        obse_key = rel_obse if rel_obse in obse else (base if base in obse else "")
        if obse_key:
            name, sha = obse[obse_key]
            if file_sha256(source) != sha:
                raise ModsInvalid(f"{pin.name}: {entry_path} is not the pinned {name}")
            dest_dll = out / "obse" / name
            dest_dll.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest_dll)
            settings = source.with_suffix(".ini")
            if settings.is_file():
                shutil.copyfile(settings, dest_dll.with_suffix(".ini"))
        elif base.endswith(PROGRAM_SUFFIXES):
            dropped.append(entry_path)
        else:
            dest_key = target.lower()
            prev = moves_by_dest.get(dest_key)
            if prev is None or rule_idx >= prev[0]:
                moves_by_dest[dest_key] = (rule_idx, source, out / target)
    for _rule_idx, source, dest in moves_by_dest.values():
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(source, dest)
    return dropped


def _walk(folder: Path) -> list[tuple[str, os.stat_result]]:
    """Every file below `folder` as (relative path, stat), without following links."""
    out: list[tuple[str, os.stat_result]] = []
    stack = [(folder, "")]
    while stack:
        where, prefix = stack.pop()
        with os.scandir(where) as it:
            for e in it:
                rel = f"{prefix}{e.name}"
                if e.is_dir(follow_symlinks=False):
                    stack.append((Path(e.path), f"{rel}/"))
                else:
                    out.append((rel, e.stat(follow_symlinks=False)))
    return sorted(out, key=lambda item: item[0].lower())


def tree_hash(files: Iterable[tuple[str, int, str]]) -> str:
    """One hash for (path, size, SHA-256) of every file. The date rule is part of the header."""
    h = hashlib.sha256(f"vibqa mod tree 1, dates {MOD_FILE_DATE}\n".encode())
    for rel, size, sha in sorted(files, key=lambda f: f[0].lower()):
        h.update(f"{rel.lower()}\0{size}\0{sha}\n".encode())
    return h.hexdigest()


def _hash_tree(folder: Path) -> list[tuple[str, int, str]]:
    return [(rel, st.st_size, file_sha256(folder / rel)) for rel, st in _walk(folder)]


def build_tree(pin: ModPin, archives: list[Path], out: Path, scratch: Path) -> Built:
    """Unpack all archives of a pin into the new folder `out` and describe the result."""
    out.mkdir(parents=True)
    dropped: list[str] = []
    for n, (file, archive) in enumerate(zip(pin.files, archives, strict=True)):
        dropped += _place(pin, file, archive, scratch / f"archive{n}", out)
    if not (out / "Data").is_dir() and not (out / "obse").is_dir():
        raise ModsInvalid(f"{pin.name}: nothing in the archive matches the install entries")
    absent = [name for name in pin.obse if not (out / "obse" / name).is_file()]
    if absent:
        raise ModsInvalid(f"{pin.name}: {', '.join(absent)} is not in the archive")
    (out / "Data").mkdir(exist_ok=True)
    files = _hash_tree(out)
    for rel, _size, _sha in files:
        os.utime(out / rel, (MOD_FILE_DATE, MOD_FILE_DATE))
    built = Built(tree_hash(files), len(files), sum(size for _rel, size, _sha in files), tuple(dropped))
    record = {"version": 1, "name": pin.name, "tree_sha256": built.tree_sha256, "files": files}
    (out / "package.json").write_text(json.dumps(record), encoding="utf-8")
    return built


@contextmanager
def staging(root: Path) -> Iterator[Path]:
    folder = root / "staging" / f"{os.getpid()}_{secrets.token_hex(4)}"
    folder.mkdir(parents=True)
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _publish(built: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(20):
        try:
            os.rename(built, dest)
            return
        except PermissionError:  # a virus scanner still has a new file open
            if attempt == 19:
                raise
            time.sleep(0.5)


def check_package(package: Package, *, full: bool = False) -> None:
    """Compare a package with its record: names, sizes and dates, or with `full` every byte."""
    try:
        record = json.loads((package.folder / "package.json").read_text(encoding="utf-8"))
        files = [(str(rel), int(size), str(sha)) for rel, size, sha in record["files"]]
    except (OSError, ValueError, KeyError, TypeError):
        raise _changed(package, "package.json is damaged") from None
    if tree_hash(files)[:16] != package.tree:
        raise _changed(package, "package.json does not belong to the pin")
    found = {rel: st for rel, st in _walk(package.folder) if rel != "package.json"}
    for rel, size, _sha in files:
        st = found.pop(rel, None)
        if st is None or st.st_size != size or int(st.st_mtime) != MOD_FILE_DATE:
            raise _changed(package, rel)
    if found:
        raise _changed(package, f"{next(iter(found))} was added")
    if full:
        for rel, _size, sha in files:
            if file_sha256(package.folder / rel) != sha:
                raise _changed(package, rel)


def _changed(package: Package, what: str) -> ModsInvalid:
    return ModsInvalid(
        f"{package.name}: files changed after unpacking ({what}). "
        f"Delete {package.folder} and run again to unpack it anew."
    )


def find_package(root: Path, pin: ModPin) -> Package | None:
    folder = package_dir(root, pin)
    return Package(pin.name, pin.tree, folder) if folder.is_dir() else None


def state(root: Path, pin: ModPin) -> str:
    """`ready`, `downloaded` (unpacked at the next use) or `missing`."""
    if find_package(root, pin):
        return "ready"
    kept = all(archive_path(root, pin, f).is_file() for f in pin.files)
    return "downloaded" if kept else "missing"


def prepare(cfg: AppConfig, pin: ModPin, progress: nexus.Progress | None = None) -> Package:
    """The unpacked, checked package of a pin. Downloads and unpacks what is not there yet."""
    root = store_root(cfg)
    package = find_package(root, pin)
    if package is None:
        check_store_root(cfg, root)
        with _locked(root, pin.name):
            package = find_package(root, pin) or _build(cfg, root, pin, progress)
    check_package(package)
    return package


def _build(cfg: AppConfig, root: Path, pin: ModPin, progress: nexus.Progress | None) -> Package:
    total = sum(f.size for f in pin.files)
    with staging(root) as work:
        archives: list[Path] = []
        for n, file in enumerate(pin.files):
            before = sum(f.size for f in pin.files[:n])
            report = (lambda done, _size, b=before: progress(b + done, total)) if progress else None
            archives.append(_get_archive(cfg, root, pin, file, work / f"download{n}", report))
        try:
            built = build_tree(pin, archives, work / "package", work)
        except UnpackError as exc:
            raise ModsInvalid(f"{pin.name}: {exc}") from None
        if built.tree_sha256 != pin.tree_sha256:
            raise ModsInvalid(
                f"{pin.name}: unpacking gave {built.tree_sha256[:16]}, the pin says {pin.tree}. "
                "Its install, exclude or obse entries were changed without a new tree_sha256."
            )
        dest = package_dir(root, pin)
        _publish(work / "package", dest)
    return Package(pin.name, pin.tree, dest)


def measure(cfg: AppConfig, pin: ModPin, sources: list[Path]) -> tuple[ModPin, Built]:
    """Unpack archives of a new pin once to learn its `tree_sha256`."""
    root = store_root(cfg)
    check_store_root(cfg, root)
    with staging(root) as work:
        built = build_tree(pin, sources, work / "package", work)
    return replace(pin, tree_sha256=built.tree_sha256), built


def hash_members(cfg: AppConfig, archives: list[Path], names: set[str]) -> dict[str, str]:
    """SHA-256 of the archive files with these lowercase names. Two different ones are an error."""
    from vibqa.mods.omod import list_omod, unpack_omod

    def _scan(root_dir: Path, entry_list: list[Entry]) -> None:
        for entry in entry_list:
            low_path = entry.path.lower()
            base = low_path.rsplit("/", 1)[-1]
            candidates = {base}
            marker = "obse/plugins/"
            idx = low_path.find(marker)
            if idx != -1:
                candidates.add(low_path[idx + len(marker) :])
            matched = candidates & names
            if matched:
                sha = file_sha256(root_dir / entry.path)
                for key in matched:
                    if found.setdefault(key, sha) != sha:
                        raise ModsInvalid(f"The archive has two different files named {key}")

    root, found = store_root(cfg), {}
    check_store_root(cfg, root)
    with staging(root) as work:
        for n, archive in enumerate(archives):
            entries = list_archive(archive)
            dest = work / str(n)
            unpack(archive, entries, dest)
            _scan(dest, entries)
            if names - set(found):
                for m, entry in enumerate(entries):
                    if entry.path.lower().endswith(".omod"):
                        sub_entries = list_omod(dest / entry.path)
                        sub_dest = work / f"{n}_omod{m}"
                        unpack_omod(dest / entry.path, sub_entries, sub_dest)
                        _scan(sub_dest, sub_entries)
    return found


# --- what a scenario uses -----------------------------------------------------------------------------


def mod_users(scenarios_dir: Path) -> dict[str, list[str]]:
    """Mod name -> the scenarios that use it."""
    from vibqa.scenarios import load_scenario_index

    out: dict[str, list[str]] = {}
    for entry in load_scenario_index(scenarios_dir):
        for name in entry.get("mods") or ():
            out.setdefault(str(name), []).append(str(entry.get("name")))
    return out


def fetch_for(cfg: AppConfig, scenario_names: Iterable[str]) -> list[str]:
    """Download the mods of these scenarios before any game starts. Returns what went wrong, in words.

    A scenario without its mods reports the same when it runs, so the others still can.
    """
    wanted, problems = set(scenario_names), []
    names = [mod for mod, users in mod_users(cfg.scenarios_dir).items() if wanted.intersection(users)]
    if not names:
        return []
    try:
        pins = load_pins(cfg.scenarios_dir)
    except PinError as exc:
        return [str(exc)]
    for name in names:
        try:
            if name in pins:
                prepare(cfg, pins[name])
        except (ModsMissing, ModsInvalid, OSError) as exc:
            problems.append(str(exc))
    return problems


def scenario_packages(cfg: AppConfig, scenario_name: str) -> list[Package]:
    """The packages of a scenario's `mods`, in its order. Later ones win."""
    return [prepare(cfg, pin) for pin in scenario_pins(cfg.scenarios_dir, scenario_name)]


def scenario_pins(scenarios_dir: Path, scenario_name: str) -> list[ModPin]:
    from vibqa.scenarios import resolve_scenario_mods

    names = resolve_scenario_mods(scenarios_dir, scenario_name)
    if not names:
        return []
    pins = load_pins(scenarios_dir)
    unknown = [n for n in names if n not in pins]
    if unknown:
        raise ModsInvalid(f"{scenario_name}: {', '.join(unknown)} is not in scenarios/mods.json")
    return [pins[n] for n in names]
