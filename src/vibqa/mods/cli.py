"""`vibqa mods`: pin, import and check the mods that scenarios use."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.mods import nexus, omod, store
from vibqa.mods.nexus import Progress
from vibqa.mods.pins import (
    ModFile,
    ModPin,
    PinError,
    clean_name,
    load_pins,
    make_rule,
    parse_pin,
    pin_to_dict,
    save_pin,
)
from vibqa.mods.unpack import ARCHIVE_SUFFIXES, UnpackError, _list_7zip, _unpack_7zip, list_archive
from vibqa.sandbox import file_sha256

_MOD_PAGE = re.compile(r"https://(?:www\.)?nexusmods\.com/(?:games/)?([a-z0-9]+)/mods/(\d+)(?:[/?#].*)?")


@dataclass(frozen=True, slots=True)
class _Source:
    """What `add` pins: archives on this PC, and where they are on Nexus."""

    game: str
    mod_id: int
    title: str
    version: str
    files: list[tuple[Path, str, int | None]]  # archive, name on Nexus, Nexus file ID


def add_mods_parser(sub: Any) -> None:
    mods = sub.add_parser("mods", help="Pinned mods for scenarios (scenarios/mods.json)")
    msub = mods.add_subparsers(dest="mods_cmd", required=True)
    msub.add_parser("list", help="Every pinned mod, whether it is ready, and the scenarios that use it")
    imp = msub.add_parser("import", help="Take archives downloaded by hand and unpack their mods")
    imp.add_argument("files", nargs="+", type=Path)
    get = msub.add_parser("fetch", help="Download and unpack mods now, with the connected Nexus account")
    get.add_argument("names", nargs="*", help="Mod names (default: all)")
    ver = msub.add_parser("verify", help="Check every byte of the unpacked mods")
    ver.add_argument("names", nargs="*", help="Mod names (default: all that are unpacked)")
    ins = msub.add_parser(
        "inspect",
        help="Show the layout, metadata, and OBMM install script hints of an archive or .omod",
    )
    ins.add_argument("archive", type=Path, help="Path to an .omod, .zip, .7z, or .rar archive")
    ins.add_argument("--script", action="store_true", help="Print the full OBMM install script")
    add = msub.add_parser("add", help="Pin a new mod from its Nexus page, or from archives on this PC")
    add.add_argument("name", help="Short name for scenarios, such as ocov2")
    add.add_argument("url", nargs="?", help="The mod's page. Downloads its main file")
    add.add_argument(
        "--file-id", dest="file_ids", action="append", type=int, default=[],
        help="Nexus file ID to use instead of the main file. Can be repeated",
    )
    add.add_argument(
        "--file", dest="files", action="append", type=Path, default=[],
        help="Archive on this PC, with --mod-id and --title. Can be repeated",
    )
    add.add_argument("--mod-id", type=int, help="The number in the mod page's address")
    add.add_argument("--title", default="")
    add.add_argument("--version", default="")
    add.add_argument("--game", default="oblivion")
    add.add_argument(
        "--install", action="append", default=[], metavar="FROM=TO",
        help="Archive folder and its place below Data. Found automatically when the layout is clear",
    )
    add.add_argument("--exclude", action="append", default=[], metavar="PATTERN", help="Files to leave out")
    add.add_argument("--obse", action="append", default=[], metavar="DLL", help="32-bit OBSE plugin to keep")
    add.add_argument("--replace", action="store_true", help="Change a mod that is already pinned")


def mods_main(cfg: AppConfig, args: argparse.Namespace) -> int:
    try:
        commands = {
            "list": _list,
            "import": _import,
            "fetch": _fetch,
            "verify": _verify,
            "inspect": _inspect,
            "add": _add,
        }
        return commands[args.mods_cmd](cfg, args)
    except (
        PinError, UnpackError, nexus.NexusError, store.ModsMissing, store.ModsInvalid, OSError
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _list(cfg: AppConfig, _args: argparse.Namespace) -> int:
    root, pins = store.store_root(cfg), load_pins(cfg.scenarios_dir)
    users = store.mod_users(cfg.scenarios_dir)
    words = {"ready": "ready", "downloaded": "downloaded, unpacked at the next run"}
    print(f"Mods folder: {root}")
    for pin in pins.values():
        state = words.get(store.state(root, pin), f"not downloaded: {pin.url}")
        print(f"{pin.name}  {pin.title} {pin.version}  [{state}]")
        print(f"    used by: {', '.join(users.pop(pin.name, [])) or 'no scenario'}")
    for name, scenarios in users.items():
        print(f"{name}  NOT PINNED, but used by: {', '.join(scenarios)}")
    return 1 if users else 0


def _import(cfg: AppConfig, args: argparse.Namespace) -> int:
    root, pins = store.store_root(cfg), load_pins(cfg.scenarios_dir)
    store.check_store_root(cfg, root)
    touched: dict[str, ModPin] = {}
    failed = False
    for source in args.files:
        found = store.match_archive(pins.values(), source)
        if found is None:
            print(f"error: {source} is not a pinned file. Pin it with: vibqa mods add", file=sys.stderr)
            failed = True
            continue
        pin, file = found
        store.add_archive(root, pin, file, source)
        touched[pin.name] = pin
    for pin in touched.values():
        try:
            print(f"{pin.name}: ready in {store.prepare(cfg, pin).folder}")
        except store.ModsMissing as exc:  # a mod made of several archives
            print(f"{pin.name}: {exc}")
    return 1 if failed else 0


def _named(cfg: AppConfig, names: list[str]) -> list[ModPin]:
    pins = load_pins(cfg.scenarios_dir)
    unknown = [n for n in names if n not in pins]
    if unknown:
        raise PinError(f"Not in scenarios/mods.json: {', '.join(unknown)}")
    return [pins[n] for n in names] or list(pins.values())


def _fetch(cfg: AppConfig, args: argparse.Namespace) -> int:
    bad = 0
    for pin in _named(cfg, args.names):
        try:
            print(f"{pin.name}: ready in {store.prepare(cfg, pin, _percent(pin.name)).folder}")
        except (store.ModsMissing, store.ModsInvalid) as exc:
            print(f"error: {exc}", file=sys.stderr)
            bad += 1
    return 1 if bad else 0


def _percent(name: str) -> Progress:
    shown = -1

    def report(done: int, total: int) -> None:
        nonlocal shown
        step = done * 10 // total
        if step != shown:
            shown = step
            print(f"{name}: {step * 10}% of {total / 1e6:.0f} MB", file=sys.stderr)

    return report


def _verify(cfg: AppConfig, args: argparse.Namespace) -> int:
    root, bad = store.store_root(cfg), 0
    for pin in _named(cfg, args.names):
        package = store.find_package(root, pin)
        if package is None:
            print(f"{pin.name}: not unpacked")
            bad += bool(args.names)
            continue
        try:
            store.check_package(package, full=True)
            print(f"{pin.name}: ok")
        except store.ModsInvalid as exc:
            print(f"error: {exc}", file=sys.stderr)
            bad += 1
    return 1 if bad else 0


def _inspect(_cfg: AppConfig, args: argparse.Namespace) -> int:
    import tempfile
    from collections import Counter

    archive: Path = args.archive
    suffix = archive.suffix.lower()
    if suffix not in ARCHIVE_SUFFIXES:
        raise UnpackError(f"{archive.name}: only {', '.join(ARCHIVE_SUFFIXES)} archives are supported")
    if suffix == ".omod":
        _print_omod_info(archive.name, omod.inspect_omod(archive), show_script=args.script)
        return 0
    raw_entries = _list_7zip(archive)
    omod_entries = [e for e in raw_entries if e.path.lower().endswith(".omod")]
    if omod_entries:
        with tempfile.TemporaryDirectory(prefix="vibqa_omod_inspect_") as tmp:
            root = Path(tmp) / "outer"
            _unpack_7zip(archive, raw_entries, root)
            if len(raw_entries) > len(omod_entries):
                others = [e.path for e in raw_entries if not e.path.lower().endswith(".omod")]
                print(f"Archive {archive.name}: {len(raw_entries)} entries ({len(omod_entries)} .omod)")
                for other in others[:20]:
                    print(f"    outer file: {other}")
            for entry in omod_entries:
                label = f"{archive.name} :: {entry.path}"
                _print_omod_info(label, omod.inspect_omod(root / entry.path), show_script=args.script)
        return 0
    tops = Counter(e.path.split("/")[0] for e in raw_entries)
    total = sum(e.size for e in raw_entries)
    print(f"Archive {archive.name}: {len(raw_entries):,} files, {total / 1e6:.2f} MB")
    for folder, count in sorted(tops.items()):
        print(f"    {folder}: {count:,}")
    return 0


def _print_omod_info(label: str, info: omod.OmodInfo, *, show_script: bool) -> None:
    from collections import Counter

    cfg = info.config
    total = sum(e.size for e in info.all_entries)
    print(f"OMOD {label}")
    print(
        f"    name: {cfg.name}  version: {cfg.version_text}  author: {cfg.author or '(none)'}  "
        f"format: v{cfg.version} / {cfg.compression_name}"
    )
    print(
        f"    files: {len(info.plugins):,} plugins, {len(info.data):,} data "
        f"({total / 1e6:.2f} MB uncompressed)"
    )
    if info.plugins:
        print("    plugins:")
        for p in info.plugins[:20]:
            print(f"        {p.path} ({p.size:,} B)")
    tops = Counter(e.path.split("/")[0] for e in info.data)
    if tops:
        print("    data top-level:")
        for folder, count in sorted(tops.items()):
            print(f"        {folder}: {count:,}")
    if info.script_text is not None:
        lines = info.script_text.splitlines()
        print(f"    install script: {info.script_type} ({len(lines):,} lines)")
        hints = omod.extract_script_hints(info.script_text)
        for bucket, items in hints.items():
            print(f"        {bucket} ({len(items)}):")
            for ln in items[:12]:
                print(f"            {ln}")
        if show_script:
            print("    --- script ---")
            print(info.script_text)


def _add(cfg: AppConfig, args: argparse.Namespace) -> int:
    name = clean_name(args.name)
    if name in load_pins(cfg.scenarios_dir) and not args.replace:
        raise PinError(f"{name} is already pinned. Use --replace to change it.")
    given = []
    for text in args.install:
        source, sep, target = text.partition("=")
        if not sep:
            raise PinError(f"--install {text!r} must be FROM=TO, such as 'Core/Data=Data'")
        given.append(make_rule(source, target, "--install"))
    with _from_nexus(cfg, args) if args.url else _from_disk(args) as found:
        if given and len(found.files) > 1:
            raise PinError("--install works with one file. For several, edit scenarios/mods.json afterwards.")
        paths = [path for path, _name, _id in found.files]
        files = tuple(
            ModFile(
                name=file_name,
                size=path.stat().st_size,
                sha256=file_sha256(path),
                install=tuple(given) or (store.propose_install(list_archive(path)),),
                file_id=file_id,
            )
            for path, file_name, file_id in found.files
        )
        pin = ModPin(
            name=name,
            title=args.title or found.title,
            version=args.version or found.version,
            game=found.game,
            mod_id=found.mod_id,
            files=files,
            tree_sha256="0" * 64,
            exclude=tuple(args.exclude),
            obse=_obse_hashes(cfg, paths, args.obse),
        )
        pin, built = store.measure(cfg, pin, paths)
        parse_pin(name, pin_to_dict(pin))
        root = store.store_root(cfg)
        for file, path in zip(pin.files, paths, strict=True):
            store.add_archive(root, pin, file, path)
    package = store.prepare(cfg, pin)
    print(f"Pinned {pin.title} {pin.version} as {name} in {save_pin(cfg.scenarios_dir, pin)}")
    for file in pin.files:
        for rule in file.install:
            print(f"    {file.name}: {rule.source or '(top level)'} -> {rule.target}")
    print(f"    {built.files:,} files, {built.size / 1e6:.1f} MB in {package.folder}")
    for dropped in built.dropped:
        print(f"    left out, programs are not installed: {dropped}")
    return 0


@contextmanager
def _from_disk(args: argparse.Namespace) -> Iterator[_Source]:
    if not args.files or args.mod_id is None or not args.title:
        raise PinError("Give the address of the mod's page, or --file, --mod-id and --title.")
    if args.file_ids:
        raise PinError("--file-id needs the address of the mod's page.")
    yield _Source(args.game, args.mod_id, args.title, args.version, [(p, p.name, None) for p in args.files])


@contextmanager
def _from_nexus(cfg: AppConfig, args: argparse.Namespace) -> Iterator[_Source]:
    """Download the chosen files of a mod's page. They are deleted when the pin is written or fails."""
    page = _MOD_PAGE.fullmatch(args.url)
    if page is None:
        raise PinError(f"{args.url!r} is not a mod's page, such as https://www.nexusmods.com/oblivion/mods/6914")
    if args.files or args.mod_id is not None:
        raise PinError("Give either the address of the mod's page, or --file and --mod-id.")
    key = nexus.load_key(cfg)
    if key is None:
        raise PinError("Connect a Nexus account on the Settings page first.")
    game, mod_id = page[1], int(page[2])
    title, version = nexus.mod_page(key, game, mod_id)
    chosen = _choose(nexus.mod_files(key, game, mod_id), args.file_ids)
    root = store.store_root(cfg)
    store.check_store_root(cfg, root)
    with store.staging(root) as work:
        store.check_space(root, sum(f.size for f in chosen))
        files: list[tuple[Path, str, int | None]] = []
        for f in chosen:
            path = work / f"{f.file_id}{Path(f.name).suffix.lower()}"
            nexus.download_file(key, game, mod_id, f.file_id, path, f.size, _percent(f.name))
            files.append((path, f.name, f.file_id))
        yield _Source(game, mod_id, title, chosen[0].version or version, files)


def _choose(listed: list[nexus.Listed], wanted: list[int]) -> list[nexus.Listed]:
    """The files with these IDs, or the only main file."""
    by_id = {f.file_id: f for f in listed}
    main = [f for f in listed if f.category == "MAIN"]
    chosen = [by_id[i] for i in wanted if i in by_id] if wanted else main
    if len(chosen) == (len(wanted) or 1):
        return chosen
    rows = [f"    {f.file_id}  {f.category:<12} {f.version:<8} {f.name}" for f in listed]
    raise PinError("\n".join(["Choose a file with --file-id:", *rows]))


def _obse_hashes(cfg: AppConfig, archives: list[Path], names: list[str]) -> dict[str, str]:
    """The SHA-256 of each --obse DLL, read from the archives."""
    if not names:
        return {}
    found = store.hash_members(cfg, archives, {n.lower() for n in names})
    absent = [n for n in names if n.lower() not in found]
    if absent:
        raise PinError(f"Not in the archive: {', '.join(absent)}")
    return {n: found[n.lower()] for n in names}
