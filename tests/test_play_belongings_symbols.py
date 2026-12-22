from pathlib import Path

import pytest

from vibqa.play import symbols


@pytest.fixture
def verified_pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    exe = tmp_path / "Oblivion64.exe"
    exe.touch()
    exe.with_suffix(".pdb").touch()
    identity = symbols.DebugIdentity("fixture-guid", 1)
    monkeypatch.setattr(symbols, "read_exe_codeview", lambda _path: identity)
    monkeypatch.setattr(symbols, "read_pdb_identity", lambda _path: identity)
    monkeypatch.setattr(
        symbols, "_resolve_pdb_rvas_for_exe", lambda _path: dict.fromkeys(symbols.REQUIRED_RVAS, 1)
    )
    return exe


@pytest.mark.parametrize("senses", [1, 2, 3])
def test_active_effect_offsets_include_real_zero_values_for_vision_metadata(
    verified_pair: Path, monkeypatch: pytest.MonkeyPatch, senses: int
) -> None:
    zero_offsets = {"ae_item", "ae_code"}

    def offsets(_path, specs):
        return {key: 0 if key in zero_offsets else 1 for key, _, _ in specs}

    monkeypatch.setattr(symbols, "resolve_member_offsets", offsets)
    monkeypatch.setattr(symbols, "resolve_symbol_rvas", lambda _path, specs: dict.fromkeys(specs, 1))
    wire = symbols.check_symbols(verified_pair, senses=senses).shim_rvas()
    assert wire["pos_base_av_fn"] == wire["off_pc_magic_mod"] == wire["off_actor_life"] == 1
    assert wire["fPCBaseHealthMult"] == wire["fPCBaseMagickaMult"] == 1
    if senses == 3:
        assert wire["off_im_reticle"] == 1
        assert wire["ae_item"] == wire["ae_code"] == 0
        assert wire["ae_list"] == wire["ae_form_id_fn"] == 1
    else:
        assert "off_im_reticle" not in wire
        assert not any(key.startswith("ae_") for key in wire)


def test_missing_active_effect_metadata_does_not_disable_existing_senses(
    verified_pair: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def offsets(_path, specs):
        return {key: 1 for key, _, _ in specs if not key.startswith(("ae_", "off_im_reticle"))}

    def rvas(_path, specs):
        return {key: 1 for key in specs if not key.startswith("ae_")}

    monkeypatch.setattr(symbols, "resolve_member_offsets", offsets)
    monkeypatch.setattr(symbols, "resolve_symbol_rvas", rvas)
    wire = symbols.check_symbols(verified_pair, senses=3).shim_rvas()
    assert not any(key.startswith(("ae_", "off_im_reticle")) for key in wire)
    assert wire["pos_change_list"] == wire["menu_list"] == 1
