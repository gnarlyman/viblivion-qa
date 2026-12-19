"""Unit tests for PR #144 corrupt/edge-case .ess fixture generation."""

from __future__ import annotations

import importlib.util
import struct
import sys
from pathlib import Path

import pytest

from vibqa.compare.ess_diff import parse_ess

REPO_ROOT = Path(__file__).resolve().parents[1]
SEED_SAVE = REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
GENERATOR_PATH = REPO_ROOT / "docs" / "repro" / "pr144" / "make_pr144_corrupt_save_fixtures.py"

EXPECTED_FIXTURES = (
    "zero_numeric_offset.ess",
    "zero_plugin_count.ess",
    "empty_plugin_name.ess",
    "truncated_plugin_name.ess",
    "embedded_null_plugin_name.ess",
    "missing_plugin_warning.ess",
    "oob_index_eq_table_size.ess",
)


def _load_generator():
    spec = importlib.util.spec_from_file_location("make_pr144_corrupt_save_fixtures", GENERATOR_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_generate_pr144_fixtures_all_present_and_deterministic(tmp_path: Path) -> None:
    gen = _load_generator()
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"

    written_a = gen.generate_pr144_fixtures(SEED_SAVE, out_a)
    written_b = gen.generate_pr144_fixtures(SEED_SAVE, out_b)

    assert set(written_a.keys()) == set(EXPECTED_FIXTURES)
    assert set(written_b.keys()) == set(EXPECTED_FIXTURES)
    for name in EXPECTED_FIXTURES:
        assert written_a[name].read_bytes() == written_b[name].read_bytes()


def test_zero_numeric_offset_fixture(tmp_path: Path) -> None:
    gen = _load_generator()
    orig_bytes = SEED_SAVE.read_bytes()
    orig_layout = gen.parse_ess_layout(orig_bytes)

    written = gen.generate_pr144_fixtures(SEED_SAVE, tmp_path)
    mut_bytes = written["zero_numeric_offset.ess"].read_bytes()

    assert len(mut_bytes) == len(orig_bytes)
    (fid_off,) = struct.unpack_from("<I", mut_bytes, orig_layout.form_header_offset)
    assert fid_off == 0
    assert mut_bytes[: orig_layout.form_header_offset] == orig_bytes[: orig_layout.form_header_offset]
    with pytest.raises(ValueError):
        gen.parse_ess_layout(mut_bytes)


def test_zero_plugin_count_fixture(tmp_path: Path) -> None:
    gen = _load_generator()
    orig_bytes = SEED_SAVE.read_bytes()
    orig_layout = gen.parse_ess_layout(orig_bytes)

    written = gen.generate_pr144_fixtures(SEED_SAVE, tmp_path)
    mut_bytes = written["zero_plugin_count.ess"].read_bytes()

    assert len(mut_bytes) == len(orig_bytes)
    assert mut_bytes[orig_layout.plugins_count_offset] == 0
    with pytest.raises(ValueError):
        parse_ess(written["zero_plugin_count.ess"])


def test_empty_plugin_name_fixture(tmp_path: Path) -> None:
    gen = _load_generator()
    orig_bytes = SEED_SAVE.read_bytes()
    orig_layout = gen.parse_ess_layout(orig_bytes)

    written = gen.generate_pr144_fixtures(SEED_SAVE, tmp_path)
    mut_bytes = written["empty_plugin_name.ess"].read_bytes()

    assert len(mut_bytes) == len(orig_bytes)
    first_len_off = orig_layout.plugins[0].len_offset
    assert mut_bytes[first_len_off] == 0
    assert mut_bytes[orig_layout.plugins_count_offset] == orig_layout.plugins_count
    with pytest.raises((ValueError, struct.error)):
        parse_ess(written["empty_plugin_name.ess"])


def test_truncated_plugin_name_fixture(tmp_path: Path) -> None:
    gen = _load_generator()
    orig_bytes = SEED_SAVE.read_bytes()
    orig_layout = gen.parse_ess_layout(orig_bytes)

    written = gen.generate_pr144_fixtures(SEED_SAVE, tmp_path)
    mut_path = written["truncated_plugin_name.ess"]
    mut_bytes = mut_path.read_bytes()

    first = orig_layout.plugins[0]
    declared_len = mut_bytes[first.len_offset]
    available = len(mut_bytes) - (first.len_offset + 1)
    assert declared_len == first.name_len
    assert 0 < available < declared_len
    with pytest.raises(ValueError, match="Truncated bstring"):
        parse_ess(mut_path)


def test_embedded_null_plugin_name_fixture(tmp_path: Path) -> None:
    gen = _load_generator()
    orig_bytes = SEED_SAVE.read_bytes()
    orig_layout = gen.parse_ess_layout(orig_bytes)

    written = gen.generate_pr144_fixtures(SEED_SAVE, tmp_path)
    mut_bytes = written["embedded_null_plugin_name.ess"].read_bytes()

    first = orig_layout.plugins[0]
    assert len(mut_bytes) == len(orig_bytes)
    assert mut_bytes[first.len_offset] == first.name_len
    raw_name = mut_bytes[first.len_offset + 1 : first.len_offset + 1 + first.name_len]
    assert b"\x00" in raw_name
    assert raw_name[0] != 0
    assert raw_name[-1] != 0


def test_missing_plugin_warning_fixture_parses_cleanly(tmp_path: Path) -> None:
    gen = _load_generator()
    orig = parse_ess(SEED_SAVE)

    written = gen.generate_pr144_fixtures(SEED_SAVE, tmp_path)
    mut_path = written["missing_plugin_warning.ess"]
    mut = parse_ess(mut_path)

    assert mut.parse_complete is True
    assert mut.size_bytes == orig.size_bytes + 14
    assert mut.form_ids_offset == orig.form_ids_offset + 14
    assert mut.plugins == [*orig.plugins, "MissingQA.esp"]
    assert mut.records_num == orig.records_num
    assert mut.form_ids == orig.form_ids
    assert mut.worldspaces == orig.worldspaces


def test_oob_index_eq_table_size_fixture(tmp_path: Path) -> None:
    gen = _load_generator()
    orig_bytes = SEED_SAVE.read_bytes()
    orig_layout = gen.parse_ess_layout(orig_bytes)
    target_rec = gen.find_moved_ref_record(orig_bytes, orig_layout)
    assert target_rec is not None

    written = gen.generate_pr144_fixtures(SEED_SAVE, tmp_path)
    mut_path = written["oob_index_eq_table_size.ess"]
    mut_bytes = mut_path.read_bytes()
    mut = parse_ess(mut_path)

    assert mut.parse_complete is True
    assert len(mut.form_ids) == orig_layout.form_ids_count
    (patched_idx,) = struct.unpack_from("<I", mut_bytes, target_rec.body_offset)
    assert patched_idx == len(mut.form_ids)

    # Confirm the exact matching change record holds index == formIdsNum
    matching = [r for r in mut.change_records if r.form_id == target_rec.form_id]
    assert len(matching) == 1
    (rec_idx,) = struct.unpack_from("<I", matching[0].data, 0)
    assert rec_idx == len(mut.form_ids)


def test_oob_index_synthesis_fallback(tmp_path: Path) -> None:
    """Exercise synthesis fallback when a save contains no eligible moved ref."""
    gen = _load_generator()
    orig_bytes = SEED_SAVE.read_bytes()
    orig_layout = gen.parse_ess_layout(orig_bytes)

    # Zero out the cell index on all eligible moved refs so synthesis path triggers.
    scrubbed = bytearray(orig_bytes)
    for rec in orig_layout.change_records:
        if (
            rec.form_type in gen.MOVED_REF_FORM_TYPES
            and (rec.flags & gen.CHANGE_REFR_MOVE) != 0
            and (rec.flags & gen.CHANGE_FORM_FLAGS) == 0
            and rec.data_size >= 28
        ):
            struct.pack_into("<I", scrubbed, rec.body_offset, 0)

    scrubbed_layout = gen.parse_ess_layout(bytes(scrubbed))
    assert gen.find_moved_ref_record(bytes(scrubbed), scrubbed_layout) is None

    synth_bytes = gen.build_oob_index_eq_table_size(bytes(scrubbed), scrubbed_layout)
    synth_path = tmp_path / "synth_oob.ess"
    synth_path.write_bytes(synth_bytes)

    parsed = parse_ess(synth_path)
    assert parsed.parse_complete is True
    assert parsed.records_num == orig_layout.records_num + 1
    assert parsed.form_ids_offset == orig_layout.form_ids_offset + 40
    added = parsed.change_records[-1]
    assert added.form_type == 49
    assert added.flags == gen.CHANGE_REFR_MOVE
    assert added.data_size == 28
    (rec_idx,) = struct.unpack_from("<I", added.data, 0)
    assert rec_idx == len(parsed.form_ids)


def test_with_obse_and_cli(tmp_path: Path) -> None:
    gen = _load_generator()
    out_dir = tmp_path / "cli_out"
    rc = gen.main(["--source", str(SEED_SAVE), "--out-dir", str(out_dir), "--with-obse"])
    assert rc == 0
    for name in EXPECTED_FIXTURES:
        assert (out_dir / name).is_file()
        assert (out_dir / name).with_suffix(".obse").is_file()
