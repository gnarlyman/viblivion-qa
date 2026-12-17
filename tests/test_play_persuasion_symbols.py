from pathlib import Path

import pytest

from vibqa.play import symbols


@pytest.mark.parametrize(
    ("senses", "omitted", "wedge_count", "published"),
    [(2, None, 4, False), (3, None, 4, True), (3, "pers_reaction", 4, False), (3, None, 3, False)],
)
def test_optional_wedge_layout_is_published_only_when_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, senses, omitted, wedge_count, published,
):
    exe = tmp_path / "Oblivion64.exe"
    exe.touch()
    exe.with_suffix(".pdb").touch()
    identity = symbols.DebugIdentity("fixture-guid", 1)
    monkeypatch.setattr(symbols, "read_exe_codeview", lambda _path: identity)
    monkeypatch.setattr(symbols, "read_pdb_identity", lambda _path: identity)
    monkeypatch.setattr(
        symbols, "_resolve_pdb_rvas_for_exe", lambda _path: dict.fromkeys(symbols.REQUIRED_RVAS, 1),
    )
    shape = {
        "pers_wedge_size": 24,
        "pers_wedges": 72,
        "pers_wedges_end": 72 + wedge_count * 24,
        "pers_reaction": 0,
    }
    monkeypatch.setattr(
        symbols, "resolve_member_offsets",
        lambda _path, specs: {key: shape.get(key, 1) for key, _, _ in specs if key != omitted},
    )
    monkeypatch.setattr(symbols, "resolve_symbol_rvas", lambda _path, specs: dict.fromkeys(specs, 1))

    wire = symbols.check_symbols(exe, senses=senses).shim_rvas()
    expected = {key for key, _, _ in symbols.PERSUASION_OFFSET_SPECS} if published else set()
    assert {key for key in wire if key.startswith("pers_")} == expected
    if published:
        assert wire["pers_reaction"] == 0
    if senses == 3:
        assert wire["menu_list"] == wire["off_tile_traits"] == 1
