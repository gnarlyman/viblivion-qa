"""OBMM `.omod` archive support: LZMA & Zip/Deflate unpacking, CRC checks, safety, wizard rules, staging."""

from __future__ import annotations

import io
import lzma
import struct
import zipfile
import zlib
from pathlib import Path

import pytest
from test_mods import add, make_zip
from test_mods import cfg as cfg  # noqa: PLC0414

from vibqa.cli import main
from vibqa.mods import omod, store, unpack
from vibqa.mods.pins import load_pins
from vibqa.sandbox import (
    MOD_FILE_DATE,
    safe_remove_sandbox,
    stage_retail_obse_overlay,
    stage_sandbox_data,
)


def _write_7bit_int(buf: io.BytesIO, value: int) -> None:
    while value >= 0x80:
        buf.write(bytes([(value & 0x7F) | 0x80]))
        value >>= 7
    buf.write(bytes([value]))


def _write_dotnet_str(buf: io.BytesIO, text: str | bytes) -> None:
    raw = text.encode("utf-8") if isinstance(text, str) else text
    _write_7bit_int(buf, len(raw))
    buf.write(raw)


def _build_config(
    *,
    version: int = 4,
    name: str = "Test OMOD",
    major: int = 1,
    minor: int = 3,
    build: int = 2,
    author: str = "Tester",
    compression_type: int = omod.COMPRESSION_SEVENZIP,
) -> bytes:
    buf = io.BytesIO()
    buf.write(bytes([version]))
    _write_dotnet_str(buf, name)
    buf.write(struct.pack("<ii", major, minor))
    _write_dotnet_str(buf, author)
    _write_dotnet_str(buf, "")
    _write_dotnet_str(buf, "")
    _write_dotnet_str(buf, "Test description")
    if version >= 2:
        buf.write(struct.pack("<q", -8589729286953879358))
    else:
        _write_dotnet_str(buf, "01/07/2006 22:03")
    buf.write(bytes([compression_type]))
    if version >= 1:
        buf.write(struct.pack("<i", build))
    return buf.getvalue()


def _pack_stream(
    files: dict[str, bytes],
    *,
    compression_type: int = omod.COMPRESSION_SEVENZIP,
    zip_mode: str = "obmm_zip",  # "obmm_zip" | "raw_deflate" | "zlib"
    corrupt_crc_for: str | None = None,
    truncate_bytes: int = 0,
    trailing_bytes: bytes = b"",
) -> tuple[bytes, bytes]:
    crc_buf = io.BytesIO()
    raw_buf = io.BytesIO()
    for rel, content in files.items():
        _write_dotnet_str(crc_buf, rel)
        crc = zlib.crc32(content) & 0xFFFFFFFF
        if rel == corrupt_crc_for:
            crc ^= 0x12345678
        crc_buf.write(struct.pack("<Iq", crc, len(content)))
        raw_buf.write(content)
    payload = raw_buf.getvalue()
    if truncate_bytes:
        payload = payload[:-truncate_bytes]
    if trailing_bytes:
        payload = payload + trailing_bytes

    if compression_type == omod.COMPRESSION_SEVENZIP:
        alone = lzma.compress(payload, format=lzma.FORMAT_ALONE)
        # OBMM stores 5-byte LZMA properties + raw LZMA stream (omitting the 8-byte size field).
        compressed = alone[:5] + alone[13:]
    elif compression_type == omod.COMPRESSION_ZIP:
        if zip_mode == "obmm_zip":
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as inner:
                inner.writestr("a", payload)
            compressed = zbuf.getvalue()
        elif zip_mode == "raw_deflate":
            comp = zlib.compressobj(level=6, wbits=-zlib.MAX_WBITS)
            compressed = comp.compress(payload) + comp.flush()
        elif zip_mode == "zlib":
            compressed = zlib.compress(payload)
        else:
            raise AssertionError(zip_mode)
    else:
        compressed = payload
    return crc_buf.getvalue(), compressed


def make_omod(
    path: Path,
    *,
    data_files: dict[str, bytes] | None = None,
    plugin_files: dict[str, bytes] | None = None,
    config_version: int = 4,
    compression_type: int = omod.COMPRESSION_SEVENZIP,
    zip_mode: str = "obmm_zip",
    script: tuple[int, str] | None = None,
    readme: str | None = None,
    corrupt_crc_for: str | None = None,
    truncate_bytes: int = 0,
    trailing_bytes: bytes = b"",
    extra_zip_members: dict[str, bytes] | None = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cfg_bytes = _build_config(version=config_version, compression_type=compression_type)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("config", cfg_bytes)
        if plugin_files is not None:
            pcrc, pstream = _pack_stream(
                plugin_files,
                compression_type=compression_type,
                zip_mode=zip_mode,
                corrupt_crc_for=corrupt_crc_for,
            )
            zf.writestr("plugins.crc", pcrc)
            zf.writestr("plugins", pstream)
        if data_files is not None:
            dcrc, dstream = _pack_stream(
                data_files,
                compression_type=compression_type,
                zip_mode=zip_mode,
                corrupt_crc_for=corrupt_crc_for,
                truncate_bytes=truncate_bytes,
                trailing_bytes=trailing_bytes,
            )
            zf.writestr("data.crc", dcrc)
            zf.writestr("data", dstream)
        if script is not None:
            sbuf = io.BytesIO()
            _write_dotnet_str(sbuf, bytes([script[0]]) + script[1].encode("utf-8"))
            zf.writestr("script", sbuf.getvalue())
        if readme is not None:
            rbuf = io.BytesIO()
            _write_dotnet_str(rbuf, readme)
            zf.writestr("readme", rbuf.getvalue())
        for mname, mbytes in (extra_zip_members or {}).items():
            zf.writestr(mname, mbytes)
    return path


# --- LZMA & Zip/Deflate formats + config versions ----------------------------------------------------


@pytest.mark.parametrize("config_version", [0, 1, 2, 4])
@pytest.mark.parametrize(
    ("compression_type", "zip_mode"),
    [
        (omod.COMPRESSION_SEVENZIP, "obmm_zip"),
        (omod.COMPRESSION_ZIP, "obmm_zip"),
        (omod.COMPRESSION_ZIP, "raw_deflate"),
        (omod.COMPRESSION_ZIP, "zlib"),
    ],
)
def test_omod_unpacks_lzma_and_deflate_with_plugins_and_data(
    tmp_path: Path, config_version: int, compression_type: int, zip_mode: str
) -> None:
    plugins = {"MyMod.esp": b"TES4plugin-bytes-1234"}
    data = {
        r"textures\menus\icon.dds": b"DDS " + b"\xab" * 4096,
        r"menus\main\hud_main_menu.xml": b"<menu name='HUDMainMenu'/>",
        r"empty_marker.txt": b"",
    }
    archive = make_omod(
        tmp_path / f"v{config_version}_{compression_type}_{zip_mode}.omod",
        plugin_files=plugins,
        data_files=data,
        config_version=config_version,
        compression_type=compression_type,
        zip_mode=zip_mode,
        script=(
            0x02,
            'sf.InstallDataFolder("menus", true);\nsf.EditINI("[Fonts]", "SFontFile_2", "a.fnt");\n',
        ),
        readme="Mod readme text",
    )

    entries = unpack.list_archive(archive)
    assert [(e.path, e.size) for e in entries] == [
        ("MyMod.esp", len(plugins["MyMod.esp"])),
        ("textures/menus/icon.dds", len(data[r"textures\menus\icon.dds"])),
        ("menus/main/hud_main_menu.xml", len(data[r"menus\main\hud_main_menu.xml"])),
        ("empty_marker.txt", 0),
    ]

    dest = tmp_path / "unpacked"
    unpack.unpack(archive, entries, dest)
    assert (dest / "MyMod.esp").read_bytes() == plugins["MyMod.esp"]
    assert (dest / "textures" / "menus" / "icon.dds").read_bytes() == data[r"textures\menus\icon.dds"]
    hud_path = dest / "menus" / "main" / "hud_main_menu.xml"
    assert hud_path.read_bytes() == data[r"menus\main\hud_main_menu.xml"]
    assert (dest / "empty_marker.txt").read_bytes() == b""

    info = omod.inspect_omod(archive)
    assert info.config.version == config_version
    assert info.config.compression_type == compression_type
    assert info.script_type == "csharp"
    assert info.readme_text == "Mod readme text"
    hints = omod.extract_script_hints(info.script_text)
    assert "ini_edits" in hints and "install_folders" in hints


# --- Integrity, CRC, truncation, trailing bytes, and security ----------------------------------------


@pytest.mark.parametrize("compression_type", [omod.COMPRESSION_SEVENZIP, omod.COMPRESSION_ZIP])
def test_omod_rejects_crc_mismatch(tmp_path: Path, compression_type: int) -> None:
    archive = make_omod(
        tmp_path / "bad_crc.omod",
        data_files={r"menus\a.xml": b"<xml>hello</xml>"},
        compression_type=compression_type,
        corrupt_crc_for=r"menus\a.xml",
    )
    entries = unpack.list_archive(archive)
    with pytest.raises(unpack.UnpackError, match="CRC mismatch"):
        unpack.unpack(archive, entries, tmp_path / "out")


@pytest.mark.parametrize("compression_type", [omod.COMPRESSION_SEVENZIP, omod.COMPRESSION_ZIP])
def test_omod_rejects_truncated_stream(tmp_path: Path, compression_type: int) -> None:
    archive = make_omod(
        tmp_path / "trunc.omod",
        data_files={r"menus\a.xml": b"0123456789abcdef"},
        compression_type=compression_type,
        truncate_bytes=4,
    )
    entries = unpack.list_archive(archive)
    with pytest.raises(unpack.UnpackError, match="truncated|LZMA decompression failed"):
        unpack.unpack(archive, entries, tmp_path / "out")


def test_omod_rejects_trailing_data_in_zip_stream(tmp_path: Path) -> None:
    archive = make_omod(
        tmp_path / "trailing.omod",
        data_files={r"menus\a.xml": b"hello"},
        compression_type=omod.COMPRESSION_ZIP,
        trailing_bytes=b"EXTRA",
    )
    entries = unpack.list_archive(archive)
    with pytest.raises(unpack.UnpackError, match="trailing data"):
        unpack.unpack(archive, entries, tmp_path / "out")


@pytest.mark.parametrize(
    "bad_path",
    [
        "../evil.esp",
        r"Data\..\..\evil.esp",
        "/evil.esp",
        "C:/evil.esp",
        "Data/a.esp:hidden",
        "Data/nul.txt",
    ],
)
def test_omod_rejects_unsafe_paths_before_unpacking(tmp_path: Path, bad_path: str) -> None:
    archive = make_omod(
        tmp_path / "traversal.omod",
        data_files={"menus/ok.xml": b"ok", bad_path: b"evil"},
    )
    with pytest.raises(unpack.UnpackError, match="Unsafe path"):
        unpack.list_archive(archive)


def test_omod_rejects_duplicates_links_missing_config_and_bad_compression(tmp_path: Path) -> None:
    # Duplicate across plugins.crc and data.crc (case-insensitive).
    dup = make_omod(
        tmp_path / "dup.omod",
        plugin_files={"Mod.esp": b"a"},
        data_files={"mod.esp": b"b"},
    )
    with pytest.raises(unpack.UnpackError, match="twice"):
        unpack.list_archive(dup)

    # Missing config.
    no_cfg = tmp_path / "no_cfg.omod"
    with zipfile.ZipFile(no_cfg, "w") as zf:
        zf.writestr("data", b"")
    with pytest.raises(unpack.UnpackError, match="missing its 'config'"):
        unpack.list_archive(no_cfg)

    # Symlink entry inside outer .omod ZIP.
    sym = tmp_path / "sym.omod"
    link = zipfile.ZipInfo("config")
    link.create_system, link.external_attr = 3, 0o120777 << 16
    with zipfile.ZipFile(sym, "w") as zf:
        zf.writestr(link, "/etc/passwd")
    with pytest.raises(unpack.UnpackError, match="link"):
        unpack.list_archive(sym)

    # Unsupported compression type.
    bad_comp = tmp_path / "bad_comp.omod"
    with zipfile.ZipFile(bad_comp, "w") as zf:
        zf.writestr("config", _build_config(compression_type=99))
    with pytest.raises(unpack.UnpackError, match="Unsupported OMOD compression"):
        unpack.list_archive(bad_comp)

    # Negative size in data.crc.
    neg_crc = io.BytesIO()
    _write_dotnet_str(neg_crc, "menus/a.xml")
    neg_crc.write(struct.pack("<Iq", 0, -5))
    bad_neg = tmp_path / "neg.omod"
    with zipfile.ZipFile(bad_neg, "w") as zf:
        zf.writestr("config", _build_config())
        zf.writestr("data.crc", neg_crc.getvalue())
        zf.writestr("data", b"")
    with pytest.raises(unpack.UnpackError, match="Negative file size"):
        unpack.list_archive(bad_neg)


# --- Transparent integration with vibqa.mods (wizard rules, wrappers, mixed zips, staging) -----------


def test_direct_omod_wizard_options_single_file_override_and_staging_parity(
    cfg, tmp_path: Path, monkeypatch
) -> None:
    omod_path = make_omod(
        tmp_path / "downloads" / "DarnStyle.omod",
        plugin_files={"UIHelper.esp": b"TES4helper"},
        data_files={
            r"menus\main\inventory_menu.xml": b"<default-inv/>",
            r"menus\generic\quest_added.xml": b"<default-quest/>",
            r"menus\options\main_menu.xml": b"<override-main/>",
            r"textures\menus\darn\frame.dds": b"DDS frame",
            r"fonts\DarN_14.fnt": b"FNT14",
            r"custom_files\classic_inventory\menus\main\inventory_menu.xml": b"<classic-inv/>",
            r"custom_files\empty.xml": b"<empty/>",
            r"installfiles\preview.png": b"PNG wizard junk",
            r"OBSE\Plugins\UiExt.dll": b"MZ uiext",
            r"OBSE\Plugins\UiExt.ini": b"[UiExt]\nEnabled=1\n",
        },
        compression_type=omod.COMPRESSION_SEVENZIP,
    )

    rc = add(
        cfg,
        monkeypatch,
        omod_path,
        "--install",
        "UIHelper.esp=Data",
        "--install",
        "menus=Data/menus",
        "--install",
        "textures=Data/textures",
        "--install",
        "fonts=Data/fonts",
        "--install",
        "OBSE=Data/OBSE",
        "--install",
        "custom_files/classic_inventory=Data",
        "--install",
        "custom_files/empty.xml=Data/menus/generic/quest_added.xml",
        "--exclude",
        "*/options/main_menu.xml",
        "--obse",
        "UiExt.dll",
    )
    assert rc == 0
    pin = load_pins(cfg.scenarios_dir)["fish"]
    pkg = store.prepare(cfg, pin)

    # Wizard selections applied cleanly; wizard junk excluded; later install rules won deterministically.
    assert (pkg.data / "UIHelper.esp").read_bytes() == b"TES4helper"
    assert (pkg.data / "menus" / "main" / "inventory_menu.xml").read_bytes() == b"<classic-inv/>"
    assert (pkg.data / "menus" / "generic" / "quest_added.xml").read_bytes() == b"<empty/>"
    assert not (pkg.data / "menus" / "options" / "main_menu.xml").exists()
    assert not (pkg.data / "installfiles").exists()
    assert (pkg.data / "textures" / "menus" / "darn" / "frame.dds").read_bytes() == b"DDS frame"
    assert (pkg.data / "fonts" / "DarN_14.fnt").read_bytes() == b"FNT14"
    # OBSE DLL kept out of Data/ and placed in obse/ for Retail-only staging.
    assert not list(pkg.data.rglob("*.dll"))
    assert (pkg.obse / "UiExt.dll").read_bytes() == b"MZ uiext"
    assert (pkg.obse / "UiExt.ini").read_bytes() == b"[UiExt]\nEnabled=1\n"
    assert {int(st.st_mtime) for rel, st in store._walk(pkg.folder) if rel != "package.json"} == {
        MOD_FILE_DATE
    }

    # Full verify passes.
    assert main(["mods", "verify", "fish"]) == 0

    # Stage identically into Retail and Viblivion sandboxes.
    retail_sb = tmp_path / "sb_retail"
    vib_sb = tmp_path / "sb_vib"
    runtime = tmp_path / "obse_retail"
    runtime.mkdir(parents=True)
    (runtime / "obse_1_2_416.dll").write_bytes(b"MZ obse")
    obse_ov = stage_retail_obse_overlay(retail_sb, runtime, ["UiExt.dll"], mod_dirs=[pkg.obse])
    stage_sandbox_data(
        retail_sb / "Data",
        cfg.game_dir / "Data",
        mod_overlays=[pkg.data, obse_ov],
        plugin_order=["UIHelper.esp"],
    )
    stage_sandbox_data(
        vib_sb / "Data",
        cfg.game_dir / "Data",
        mod_overlays=[pkg.data],
        plugin_order=["UIHelper.esp"],
    )
    assert (retail_sb / "Data" / "menus" / "main" / "inventory_menu.xml").read_bytes() == b"<classic-inv/>"
    assert (vib_sb / "Data" / "menus" / "main" / "inventory_menu.xml").read_bytes() == b"<classic-inv/>"
    assert (retail_sb / "Data" / "OBSE" / "Plugins" / "UiExt.dll").read_bytes() == b"MZ uiext"
    assert not (vib_sb / "Data" / "OBSE" / "Plugins" / "UiExt.dll").exists()
    safe_remove_sandbox(retail_sb)
    safe_remove_sandbox(vib_sb)


@pytest.mark.skipif(unpack.find_7zip() is None, reason="7-Zip is not installed")
def test_single_omod_wrapped_in_zip_works_transparently(cfg, tmp_path: Path, monkeypatch) -> None:
    """Nexus often distributes .omod mods as a .zip containing only the .omod (e.g. DarNified UI 10763)."""
    inner_omod = make_omod(
        tmp_path / "build" / "Color Map Mod(1.1).omod",
        data_files={r"Textures\menus\map\world\cyrodiil_resized.dds": b"DDS colormap"},
        compression_type=omod.COMPRESSION_ZIP,
    )
    wrapper_zip = make_zip(
        tmp_path / "downloads" / "Color Map Mod-1950.zip",
        {"Color Map Mod(1.1).omod": inner_omod.read_bytes()},
    )
    # No --install flag needed: propose_install detects Textures/ inside the unwrapped .omod!
    assert add(cfg, monkeypatch, wrapper_zip) == 0
    pin = load_pins(cfg.scenarios_dir)["fish"]
    pkg = store.prepare(cfg, pin)
    assert (
        pkg.data / "Textures" / "menus" / "map" / "world" / "cyrodiil_resized.dds"
    ).read_bytes() == b"DDS colormap"
    assert main(["mods", "verify", "fish"]) == 0


@pytest.mark.skipif(unpack.find_7zip() is None, reason="7-Zip is not installed")
def test_mixed_zip_preserves_untargeted_omod_and_unpacks_targeted_omod(
    cfg, tmp_path: Path, monkeypatch
) -> None:
    """Untargeted .omod stays intact (Streamline compat); targeted .omod unpacks (Elaborate Eyes)."""
    inner_omod = make_omod(
        tmp_path / "build" / "Pack.omod",
        plugin_files={"Eyes.esp": b"TES4eyes"},
        data_files={r"Textures\characters\eye.dds": b"DDS eye"},
    )
    mixed_zip = make_zip(
        tmp_path / "downloads" / "Mixed.zip",
        {
            "Pack.omod": inner_omod.read_bytes(),
            "Loose.esp": b"TES4loose",
            "Readme.txt": b"readme",
        },
    )

    # 1. Default root install (like Streamline): leaves Pack.omod as a plain file, preserves tree_sha256.
    assert add(cfg, monkeypatch, mixed_zip) == 0
    pkg_default = store.prepare(cfg, load_pins(cfg.scenarios_dir)["fish"])
    assert (pkg_default.data / "Loose.esp").read_bytes() == b"TES4loose"
    assert (pkg_default.data / "Pack.omod").is_file()
    assert not (pkg_default.data / "Eyes.esp").exists()

    # 2. Explicit .omod install rule (like Elaborate Eyes): unpacks Pack.omod into Data cleanly.
    assert add(cfg, monkeypatch, mixed_zip, "--replace", "--install", "Pack.omod=Data") == 0
    pkg_omod = store.prepare(cfg, load_pins(cfg.scenarios_dir)["fish"])
    assert (pkg_omod.data / "Eyes.esp").read_bytes() == b"TES4eyes"
    assert (pkg_omod.data / "Textures" / "characters" / "eye.dds").read_bytes() == b"DDS eye"
    assert not (pkg_omod.data / "Pack.omod").exists()
    assert not (pkg_omod.data / "Loose.esp").exists()


@pytest.mark.skipif(unpack.find_7zip() is None, reason="7-Zip is not installed")
def test_mods_inspect_cli_shows_omod_metadata_and_hints(cfg, tmp_path: Path, monkeypatch, capsys) -> None:
    omod_path = make_omod(
        tmp_path / "Sample.omod",
        plugin_files={"Sample.esp": b"TES4"},
        data_files={r"menus\hud.xml": b"<hud/>"},
        script=(0x02, 'sf.EditINI("[Fonts]", "SFontFile_2", "Data\\\\Fonts\\\\DarN.fnt");\n'),
    )
    wrapper = make_zip(tmp_path / "Sample.zip", {"Sample.omod": omod_path.read_bytes()})
    monkeypatch.setattr("vibqa.cli.load_config", lambda _path=None: cfg)
    assert main(["mods", "inspect", str(omod_path)]) == 0
    out1 = capsys.readouterr().out
    assert "Test OMOD" in out1 and "LZMA" in out1 and "ini_edits" in out1
    assert main(["mods", "inspect", str(wrapper), "--script"]) == 0
    out2 = capsys.readouterr().out
    assert "Sample.zip :: Sample.omod" in out2 and "SFontFile_2" in out2
