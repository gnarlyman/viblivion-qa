"""`vibqa mods`: pin, import and check the mods that scenarios use."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.mods import store
from vibqa.mods.nexus import Progress
from vibqa.mods.pins import ModFile, ModPin, PinError, clean_name, load_pins, make_rule, save_pin
from vibqa.mods.unpack import UnpackError, list_archive
from vibqa.sandbox import file_sha256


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
    add = msub.add_parser("add", help="Pin a new mod from its downloaded archives")
    add.add_argument("name", help="Short name for scenarios, such as ocov2")
    add.add_argument(
        "--file", dest="files", action="append", type=Path, required=True, help="Can be repeated"
    )
    add.add_argument("--mod-id", type=int, required=True, help="The number in the mod page's address")
    add.add_argument("--title", required=True)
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
        commands = {"list": _list, "import": _import, "fetch": _fetch, "verify": _verify, "add": _add}
        return commands[args.mods_cmd](cfg, args)
    except (PinError, UnpackError, store.ModsMissing, store.ModsInvalid, OSError) as exc:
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


def _add(cfg: AppConfig, args: argparse.Namespace) -> int:
    name = clean_name(args.name)
    if name in load_pins(cfg.scenarios_dir) and not args.replace:
        raise PinError(f"{name} is already pinned. Use --replace to change it.")
    if args.install and len(args.files) > 1:
        raise PinError("--install works with one --file. For several, edit scenarios/mods.json afterwards.")
    given = []
    for text in args.install:
        source, sep, target = text.partition("=")
        if not sep:
            raise PinError(f"--install {text!r} must be FROM=TO, such as 'Core/Data=Data'")
        given.append(make_rule(source, target, "--install"))
    files = []
    for path in args.files:
        rules = tuple(given) or (store.propose_install(list_archive(path)),)
        files.append(ModFile(path.name, path.stat().st_size, file_sha256(path), rules))
    pin = ModPin(
        name=name,
        title=args.title,
        version=args.version,
        game=args.game,
        mod_id=args.mod_id,
        files=tuple(files),
        tree_sha256="0" * 64,
        exclude=tuple(args.exclude),
        obse=_obse_hashes(cfg, args),
    )
    pin, built = store.measure(cfg, pin, args.files)
    root = store.store_root(cfg)
    for file, path in zip(pin.files, args.files, strict=True):
        store.add_archive(root, pin, file, path)
    package = store.prepare(cfg, pin)
    print(f"Pinned {name} in {save_pin(cfg.scenarios_dir, pin)}")
    for file in pin.files:
        for rule in file.install:
            print(f"    {file.name}: {rule.source or '(top level)'} -> {rule.target}")
    print(f"    {built.files:,} files, {built.size / 1e6:.0f} MB in {package.folder}")
    for dropped in built.dropped:
        print(f"    left out, programs are not installed: {dropped}")
    return 0


def _obse_hashes(cfg: AppConfig, args: argparse.Namespace) -> dict[str, str]:
    """The SHA-256 of each --obse DLL, read from the archives."""
    if not args.obse:
        return {}
    found = store.hash_members(cfg, args.files, {n.lower() for n in args.obse})
    absent = [n for n in args.obse if n.lower() not in found]
    if absent:
        raise PinError(f"Not in the archive: {', '.join(absent)}")
    return {n: found[n.lower()] for n in args.obse}
