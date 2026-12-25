"""Pinned mods: unpacking untrusted archives, the package store, and what runs record (H-514, H-515)."""

from __future__ import annotations

import json
import os
import shutil
import threading
import zipfile
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from vibqa.cli import main
from vibqa.compare.orchestrator import ModMismatchError, validate_mod_match
from vibqa.config import load_config
from vibqa.mods import nexus, store, unpack
from vibqa.mods.inputs import mod_inputs
from vibqa.mods.pins import PinError, load_pins, parse_pin, pin_to_dict
from vibqa.runners.retail_oracle import capture_inputs_fingerprint, retail_inputs_current
from vibqa.sandbox import (
    MOD_FILE_DATE,
    file_sha256,
    safe_remove_sandbox,
    stage_retail_obse_overlay,
    stage_sandbox_data,
)

pytestmark = pytest.mark.skipif(unpack.find_7zip() is None, reason="7-Zip is not installed")

MOD = {
    "Readme.txt": b"read me",
    "Data/Fish.esp": b"plugin",
    "Data/Textures/Plants/weed.dds": b"weed",
    "Data/Textures/Thumbs.db": b"junk",
    "Data/OBSE/Plugins/Swim.dll": b"MZ swim",
    "Data/OBSE/Plugins/Swim.ini": b"[Swim]",
    "Data/setup.exe": b"MZ setup",
}


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(zipfile.ZipInfo(name, (2006, 5, 1, 12, 0, 0)), data)
    return path


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.delenv(store.STORE_ENV, raising=False)
    monkeypatch.delenv(nexus.KEY_ENV, raising=False)
    monkeypatch.setattr(nexus, "transport", httpx.MockTransport(lambda _req: pytest.fail("used the network")))
    scenarios = tmp_path / "repo" / "scenarios"
    (scenarios / "scripts").mkdir(parents=True)
    (scenarios / "scripts" / "s_fish.txt").write_text("quit\n", encoding="utf-8")
    write_index(scenarios, {"mods": ["fish"], "plugins": ["Fish.esp"]})
    game = tmp_path / "game"
    (game / "Data").mkdir(parents=True)
    base = load_config()
    return replace(base, repo_root=tmp_path / "repo", artifacts_root=tmp_path / "qa", game_dir=game)


def write_index(scenarios: Path, extra: dict) -> None:
    entry = {"name": "s_fish", "subsystem": "Mods", "intent": "", "status": "confirmed", "exit_frame": 100,
             "shot_frames": [50], **extra}
    (scenarios / "index.json").write_text(json.dumps({"scenarios": [entry]}), encoding="utf-8")


def add(cfg, monkeypatch, archive: Path, *extra: str) -> int:
    monkeypatch.setattr("vibqa.cli.load_config", lambda _path=None: cfg)
    named = ["mods", "add", "fish", "--mod-id", "6914", "--title", "Fish"]
    return main([*named, "--file", str(archive), *extra])


@pytest.fixture
def pinned(cfg, tmp_path, monkeypatch):
    archive = make_zip(tmp_path / "downloads" / "fish.zip", MOD)
    assert add(cfg, monkeypatch, archive, "--exclude", "thumbs.db", "--obse", "Swim.dll") == 0
    return cfg, load_pins(cfg.scenarios_dir)["fish"], archive


# --- pins ---------------------------------------------------------------------------------------------


def test_add_writes_a_pin_that_describes_the_package(pinned) -> None:
    cfg, pin, archive = pinned
    assert (pin.mod_id, pin.files[0].sha256, pin.files[0].file_id) == (6914, file_sha256(archive), None)
    assert [(r.source, r.target) for r in pin.files[0].install] == [("Data", "Data")]
    package = store.find_package(store.store_root(cfg), pin)
    found = {rel for rel, _st in store._walk(package.folder)}
    assert found == {
        "package.json", "Data/Fish.esp", "Data/Textures/Plants/weed.dds", "Data/OBSE/Plugins/Swim.ini",
        "obse/Swim.dll", "obse/Swim.ini",
    }  # no readme, no excluded file and no program in Data
    assert {int(st.st_mtime) for rel, st in store._walk(package.folder) if rel != "package.json"} == {
        MOD_FILE_DATE
    }
    assert archive.is_file()
    assert not any((store.store_root(cfg) / "staging").iterdir())
    assert parse_pin("fish", pin_to_dict(pin)) == pin


def test_add_does_not_change_an_existing_pin_by_accident(pinned, monkeypatch, tmp_path, capsys) -> None:
    cfg, pin, _archive = pinned
    other = make_zip(tmp_path / "downloads" / "new.zip", {"Data/Fish.esp": b"version 2"})
    assert add(cfg, monkeypatch, other) == 1
    assert "--replace" in capsys.readouterr().err
    assert load_pins(cfg.scenarios_dir)["fish"] == pin
    assert add(cfg, monkeypatch, other, "--replace") == 0
    assert load_pins(cfg.scenarios_dir)["fish"].tree != pin.tree
    assert store.find_package(store.store_root(cfg), pin)  # a running game keeps its files


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"tree_sha256": "abc"}, "SHA-256"),
        ({"files": []}, "at least one file"),
        ({"nexus": {}}, "missing or wrong field"),
        ({"obse": {"../x.dll": "0" * 64}}, "bare .dll"),
    ],
)
def test_wrong_pins_are_named(pinned, change, message) -> None:
    _cfg, pin, _archive = pinned
    with pytest.raises(PinError, match=message):
        parse_pin("fish", {**pin_to_dict(pin), **change})


@pytest.mark.parametrize("target", ["..", "Data/../..", "C:/Games", "/Data", "OBSE"])
def test_a_pin_installs_only_below_data(pinned, target) -> None:
    _cfg, pin, _archive = pinned
    raw = pin_to_dict(pin)
    raw["files"][0]["install"] = [{"from": "", "to": target}]
    with pytest.raises(PinError):
        parse_pin("fish", raw)


@pytest.mark.parametrize(
    ("paths", "source"),
    [
        (["Data/a.esp", "readme.txt"], "Data"),
        (["a.esp", "readme.txt"], ""),
        (["Meshes/a.nif"], ""),
        (["Fish 1.0/Data/a.esp", "Fish 1.0/readme.txt"], "Fish 1.0/Data"),
        (["Fish 1.0/textures/a.dds"], "Fish 1.0"),
        (["00 Core/a.esp", "01 Extra/b.esp"], None),
        (["readme.txt"], None),
    ],
)
def test_layout_is_found_or_refused(paths, source) -> None:
    entries = [unpack.Entry(p, 1) for p in paths]
    if source is None:
        with pytest.raises(store.ModsInvalid, match="--install"):
            store.propose_install(entries)
    else:
        assert store.propose_install(entries).source == source


def test_option_folders_can_be_chosen(cfg, tmp_path, monkeypatch) -> None:
    archive = make_zip(
        tmp_path / "d" / "pack.zip",
        {"00 Core/a.esp": b"a", "01 Big/Textures/a.dds": b"big", "02 Small/Textures/a.dds": b"small"},
    )
    chosen = ["--install", "00 Core=Data", "--install", "02 Small=Data"]
    assert add(cfg, monkeypatch, archive, *chosen) == 0
    package = store.prepare(cfg, load_pins(cfg.scenarios_dir)["fish"])
    assert (package.data / "a.esp").read_bytes() == b"a"
    assert (package.data / "Textures" / "a.dds").read_bytes() == b"small"


# --- untrusted archives -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    ["../evil.esp", "Data/../../evil.esp", "/evil.esp", "C:/evil.esp", "Data/a.esp:hidden", "Data/nul.txt"],
)
def test_unsafe_paths_are_refused_before_unpacking(cfg, tmp_path, monkeypatch, capsys, name) -> None:
    archive = make_zip(tmp_path / "d" / "bad.zip", {"Data/ok.esp": b"ok", name: b"evil"})
    assert add(cfg, monkeypatch, archive) == 1
    assert "error:" in capsys.readouterr().err
    assert not list(tmp_path.rglob("evil.esp")) and not load_pins(cfg.scenarios_dir)


def test_links_duplicates_and_other_formats_are_refused(tmp_path) -> None:
    link = zipfile.ZipInfo("Data/link")
    link.create_system, link.external_attr = 3, 0o120777 << 16
    linked = tmp_path / "link.zip"
    with zipfile.ZipFile(linked, "w") as z:
        z.writestr(link, "C:/Windows")
    with pytest.raises(unpack.UnpackError, match="link"):
        unpack.list_archive(linked)
    with pytest.raises(unpack.UnpackError, match="twice"):
        unpack.list_archive(make_zip(tmp_path / "twice.zip", {"Data/A.esp": b"1", "data/a.esp": b"2"}))
    with pytest.raises(unpack.UnpackError, match="supported"):
        unpack.list_archive(tmp_path / "mod.omod")
    (tmp_path / "broken.zip").write_bytes(b"not a zip")
    with pytest.raises(unpack.UnpackError, match="7-Zip failed"):
        unpack.list_archive(tmp_path / "broken.zip")


def test_a_comment_cannot_replace_the_listed_path(monkeypatch, tmp_path) -> None:
    listing = "Path = ..\\evil.esp\nFolder = -\nSize = 1\nComment = x\nPath = fine.esp\n"
    monkeypatch.setattr(unpack, "_run", lambda *_a: listing)
    with pytest.raises(unpack.UnpackError, match="Unsafe"):
        unpack.list_archive(tmp_path / "a.zip")


def test_read_only_7z_folders_are_skipped_as_directories(monkeypatch, tmp_path) -> None:
    listing = (
        "Path = 00 Core\\Textures\\Orb\nSize = 0\nAttributes = RDA\n\n"
        "Path = 00 Core\\HUD Status Bars.esp\nSize = 6\nAttributes = A\n"
    )
    monkeypatch.setattr(unpack, "_run", lambda *_a: listing)
    assert unpack.list_archive(tmp_path / "a.7z") == [unpack.Entry("00 Core/HUD Status Bars.esp", 6)]


def test_oversized_archives_and_full_drives_are_refused(tmp_path, monkeypatch) -> None:
    archive = make_zip(tmp_path / "a.zip", MOD)
    entries = unpack.list_archive(archive)
    monkeypatch.setattr(unpack, "KEEP_FREE", 1 << 60)
    with pytest.raises(unpack.UnpackError, match="free space"):
        unpack.unpack(archive, entries, tmp_path / "out")
    monkeypatch.setattr(unpack, "MAX_UNPACKED", 3)
    with pytest.raises(unpack.UnpackError, match="more than"):
        unpack.list_archive(archive)


# --- the store ----------------------------------------------------------------------------------------


def empty_store(cfg) -> Path:
    root = store.store_root(cfg)
    shutil.rmtree(root)
    return root


def test_missing_mod_says_where_to_get_it(pinned) -> None:
    cfg, _pin, _archive = pinned
    empty_store(cfg)
    with pytest.raises(store.ModsMissing, match=r"nexusmods\.com/oblivion/mods/6914.*inbox"):
        store.scenario_packages(cfg, "s_fish")


def test_import_matches_by_content_and_keeps_the_download(pinned, tmp_path, capsys) -> None:
    cfg, pin, archive = pinned
    root = empty_store(cfg)
    renamed = shutil.copy(archive, tmp_path / "renamed by the browser (1).zip")
    assert main(["mods", "import", str(renamed)]) == 0
    assert Path(renamed).is_file() and store.archive_path(root, pin, pin.files[0]).is_file()
    assert main(["mods", "import", str(make_zip(tmp_path / "other.zip", {"a.esp": b"?"}))]) == 1
    assert "not a pinned file" in capsys.readouterr().err
    assert main(["mods", "list"]) == 0
    assert "[ready]" in capsys.readouterr().out


def test_a_file_in_the_inbox_is_picked_up_by_the_next_run(pinned) -> None:
    cfg, _pin, archive = pinned
    inbox = empty_store(cfg) / "inbox"
    inbox.mkdir(parents=True)
    shutil.copy(archive, inbox / "download.zip")
    (inbox / "unrelated.txt").write_text("x", encoding="utf-8")
    assert (store.scenario_packages(cfg, "s_fish")[0].data / "Fish.esp").is_file()
    assert [p.name for p in inbox.iterdir()] == ["unrelated.txt"]


def test_changed_packages_stop_the_run(pinned) -> None:
    cfg, pin, _archive = pinned
    package = store.prepare(cfg, pin)
    plugin = package.data / "Fish.esp"
    plugin.write_bytes(b"PLUGIN")
    with pytest.raises(store.ModsInvalid, match="Fish.esp"):  # its date is new
        store.prepare(cfg, pin)
    os.utime(plugin, (MOD_FILE_DATE, MOD_FILE_DATE))
    store.prepare(cfg, pin)
    assert main(["mods", "verify"]) == 1  # the full check reads every byte
    plugin.write_bytes(b"plugin")
    os.utime(plugin, (MOD_FILE_DATE, MOD_FILE_DATE))
    assert main(["mods", "verify"]) == 0
    (package.data / "extra.esp").write_bytes(b"x")
    with pytest.raises(store.ModsInvalid, match="extra.esp was added"):
        store.prepare(cfg, pin)


def test_edited_install_entries_need_a_new_hash(pinned) -> None:
    cfg, pin, archive = pinned
    empty_store(cfg)
    assert main(["mods", "import", str(archive)]) == 0
    empty = replace(pin, exclude=())
    shutil.rmtree(store.package_dir(store.store_root(cfg), pin))
    with pytest.raises(store.ModsInvalid, match="without a new tree_sha256"):
        store.prepare(cfg, empty)


def test_parallel_runs_unpack_once(pinned, monkeypatch) -> None:
    cfg, pin, archive = pinned
    empty_store(cfg)
    store.add_archive(store.store_root(cfg), pin, pin.files[0], archive)
    calls, real = [], store._build
    monkeypatch.setattr(store, "_build", lambda *a: calls.append(1) or real(*a))
    results: list[object] = []
    threads = [threading.Thread(target=lambda: results.append(store.prepare(cfg, pin))) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert len(calls) == 1 and len(results) == 6 and len(set(results)) == 1


def test_store_folder_rules(cfg, monkeypatch, tmp_path) -> None:
    monkeypatch.setenv(store.STORE_ENV, str(tmp_path / "elsewhere"))
    assert store.store_root(cfg) == tmp_path / "elsewhere"
    store.check_store_root(cfg, tmp_path / "elsewhere")
    with pytest.raises(store.ModsInvalid, match="inside"):
        store.check_store_root(cfg, cfg.game_dir / "Data" / "mods")
    with pytest.raises(store.ModsInvalid, match="full path"):
        store.check_store_root(cfg, Path("mods"))
    if os.name == "nt":
        with pytest.raises(store.ModsInvalid, match="local NTFS"):
            store.check_store_root(cfg, Path(r"\\nas\share\mods"))


# --- runs ---------------------------------------------------------------------------------------------


def golden(cfg) -> dict:
    inputs = capture_inputs_fingerprint(cfg, "s_fish")
    return {"scenario_name": "s_fish", "summary": {"capture_inputs": inputs}}


def test_goldens_follow_the_mod_version_not_the_folder(pinned, monkeypatch, tmp_path) -> None:
    cfg, pin, _archive = pinned
    run = golden(cfg)
    assert run["summary"]["capture_inputs"]["mod_inputs"] == {
        "packages": [f"fish@{pin.tree}"], "plugins": ["fish.esp"]
    }
    monkeypatch.setenv(store.STORE_ENV, str(tmp_path / "moved"))
    assert retail_inputs_current(cfg, run)
    monkeypatch.delenv(store.STORE_ENV)
    assert add(cfg, monkeypatch, make_zip(tmp_path / "v2.zip", {"Fish.esp": b"v2"}), "--replace") == 0
    assert not retail_inputs_current(cfg, run)


def test_goldens_notice_changed_overlay_files(cfg) -> None:
    """H-514: the folder path used to be all that was recorded."""
    write_index(cfg.scenarios_dir, {"mod_overlays": ["mods/fish/Data"]})
    plugin = cfg.artifacts_root / "mods" / "fish" / "Data" / "Fish.esp"
    plugin.parent.mkdir(parents=True)
    plugin.write_bytes(b"version 1")
    run = golden(cfg)
    assert retail_inputs_current(cfg, run)
    plugin.write_bytes(b"another version")
    assert not retail_inputs_current(cfg, run)


def test_scenarios_without_mods_record_nothing_new(cfg) -> None:
    write_index(cfg.scenarios_dir, {})
    assert mod_inputs(cfg, "s_fish") == {}
    assert not {"mod_inputs", "overlay_link_dates"} & set(capture_inputs_fingerprint(cfg, "s_fish"))


def test_an_unpinned_name_is_an_error(cfg) -> None:
    with pytest.raises(store.ModsInvalid, match="not in scenarios/mods.json"):
        store.scenario_packages(cfg, "s_fish")
    assert "error" in mod_inputs(cfg, "s_fish")


def test_retail_reference_with_other_mods_is_refused() -> None:
    def run(kind: str, tree: str | None) -> dict:
        mods = {"mod_inputs": {"packages": [f"fish@{tree}"]}} if tree else {}
        summary = {"capture_inputs": mods} if kind == "retail" else mods
        return {"id": 1, "engine_kind": kind, "summary": summary}

    validate_mod_match(run("retail", "a"), run("viblivion", "a"))
    validate_mod_match(run("retail", None), run("viblivion", "a"))  # from before it was recorded
    validate_mod_match(run("viblivion", "a"), run("viblivion", "b"))  # comparing versions is a test
    with pytest.raises(ModMismatchError):
        validate_mod_match(run("retail", "a"), run("viblivion", "b"))


def test_plugins_load_in_the_listed_order(tmp_path) -> None:
    """H-515: the game sorts plugins by date, and mod files carry whatever date the author had."""
    game, mod, sandbox = tmp_path / "game", tmp_path / "mod", tmp_path / "sandbox"
    for folder in (game, mod, sandbox):
        folder.mkdir()
    for path, date in ((game / "DLC.esp", 1_760_000_000), (mod / "Main.esp", 300), (mod / "Addon.esp", 100)):
        path.write_bytes(path.stem.encode())
        os.utime(path, (date, date))
    data = sandbox / "Data"
    stage_sandbox_data(data, game, mod_overlays=[mod], plugin_order=["Main.esp", "Addon.esp", "DLC.esp"])
    assert sorted((p.name for p in data.iterdir()), key=lambda n: (data / n).stat().st_mtime) == [
        "DLC.esp", "Main.esp", "Addon.esp"
    ]
    assert (data / "Main.esp").read_bytes() == b"Main"
    assert [int((mod / n).stat().st_mtime) for n in ("Main.esp", "Addon.esp")] == [300, 100]  # untouched
    safe_remove_sandbox(sandbox)
    assert (mod / "Main.esp").is_file() and (game / "DLC.esp").is_file()


def test_obse_plugin_comes_from_the_mod(pinned, tmp_path) -> None:
    cfg, pin, _archive = pinned
    runtime = tmp_path / "obse_retail"
    (runtime / "Plugins").mkdir(parents=True)
    (runtime / "obse_1_2_416.dll").write_bytes(b"MZ obse")
    (runtime / "Plugins" / "Swim.dll").write_bytes(b"MZ copied by hand")
    package = store.prepare(cfg, pin)
    overlay = stage_retail_obse_overlay(tmp_path / "sb", runtime, ["Swim.dll"], mod_dirs=[package.obse])
    assert (overlay / "OBSE" / "Plugins" / "Swim.dll").read_bytes() == b"MZ swim"
    assert (overlay / "OBSE" / "Plugins" / "Swim.ini").read_bytes() == b"[Swim]"


def test_obse_plugin_submodules_stage_for_retail_only(cfg, tmp_path, monkeypatch) -> None:
    archive = make_zip(
        tmp_path / "downloads" / "mq.zip",
        {
            "Data/OBSE/Plugins/OBSE_Kyoma_MenuQue.dll": b"MZ loader",
            "Data/OBSE/Plugins/MenuQue.dll": b"MZ core",
            "Data/OBSE/Plugins/MenuQue/Submodule.Game.dll": b"MZ game",
            "Data/OBSE/Plugins/MenuQue/Submodule.CS.dll": b"MZ cs",
            "Data/OBSE/Plugins/MenuQue/Settings.ini": b"[General]\n",
        },
    )
    assert (
        add(
            cfg,
            monkeypatch,
            archive,
            "--replace",
            "--obse",
            "OBSE_Kyoma_MenuQue.dll",
            "--obse",
            "MenuQue.dll",
            "--obse",
            "MenuQue/Submodule.Game.dll",
        )
        == 0
    )
    pin = load_pins(cfg.scenarios_dir)["fish"]
    package = store.prepare(cfg, pin)
    assert not list(package.data.rglob("*.dll"))
    assert (package.data / "OBSE" / "Plugins" / "MenuQue" / "Settings.ini").is_file()
    assert (package.obse / "MenuQue" / "Submodule.Game.dll").read_bytes() == b"MZ game"

    runtime = tmp_path / "obse_retail"
    runtime.mkdir(parents=True)
    (runtime / "obse_1_2_416.dll").write_bytes(b"MZ obse")
    overlay = stage_retail_obse_overlay(
        tmp_path / "sb",
        runtime,
        ["OBSE_Kyoma_MenuQue.dll", "MenuQue.dll"],
        mod_dirs=[package.obse],
    )
    assert (overlay / "OBSE" / "Plugins" / "OBSE_Kyoma_MenuQue.dll").read_bytes() == b"MZ loader"
    assert (overlay / "OBSE" / "Plugins" / "MenuQue.dll").read_bytes() == b"MZ core"
    assert (overlay / "OBSE" / "Plugins" / "MenuQue" / "Submodule.Game.dll").read_bytes() == b"MZ game"
    assert not (overlay / "OBSE" / "Plugins" / "MenuQue" / "Submodule.CS.dll").exists()


def test_the_committed_pins_are_valid() -> None:
    cfg = load_config()
    pins = load_pins(cfg.scenarios_dir)
    index = json.loads((cfg.scenarios_dir / "index.json").read_text(encoding="utf-8"))["scenarios"]
    assert {name for entry in index for name in entry.get("mods") or ()} <= set(pins)


def test_doctor_names_mods_that_are_not_ready(pinned) -> None:
    from vibqa.doctor import _mods_state

    cfg, _pin, _archive = pinned
    assert _mods_state(cfg) == ("", f"1 ready in {store.store_root(cfg)}")
    empty_store(cfg)
    assert _mods_state(cfg)[0] == "Not unpacked: fish"


def test_a_run_without_its_mod_says_so_and_starts_nothing(pinned, monkeypatch, capsys) -> None:
    from vibqa.db import Database

    cfg, _pin, _archive = pinned
    empty_store(cfg)
    exe = cfg.artifacts_root / "retail.exe"
    exe.write_bytes(b"MZ")
    cfg = replace(cfg, retail_exe=exe, standins_dir=cfg.artifacts_root)
    for dll in ("d3d9.dll", "dinput8.dll", "binkw32.dll", "dsound.dll"):
        (cfg.artifacts_root / dll).write_bytes(b"MZ")
    monkeypatch.setattr("vibqa.cli.load_config", lambda _path=None: cfg)
    assert main(["capture-retail", "s_fish"]) == 1
    assert "Connect a Nexus account" in json.loads(capsys.readouterr().out)["error"]
    assert Database(cfg.db_path).list_runs(scenario_name="s_fish", limit=5) == []
