"""General statistics come from the player change record and survive variable offsets."""

from __future__ import annotations

import struct
from dataclasses import replace

import pytest

from tests.test_ess_diff import _replace_change_record
from vibqa.compare.ess_diff import parse_ess
from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.play import records

_SANCTUM = DEFAULT_REPO_ROOT / "docs" / "issues" / "G-108" / "sanctum.ess"
_WEYE = DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess"
_SANCTUM_COUNTERS_OFFSET = 1908


def test_real_saves_decode_zero_and_nonzero_values():
    sanctum = records.snapshot(_SANCTUM)
    assert {label: sanctum[label] for label in (
        "Days Jailed", "Days Passed", "Creatures Killed", "Locks Picked", "Murders", "Largest Bounty",
    )} == {
        "Days Jailed": 0, "Days Passed": 1, "Creatures Killed": 18,
        "Locks Picked": 1, "Murders": 0, "Largest Bounty": 0,
    }
    weye = records.snapshot(_WEYE)
    assert weye["Creatures Killed"] == 3
    assert weye["Places Discovered"] == 3
    assert weye["Hours Waited"] == 7


def test_current_bounty_is_independent_of_largest_bounty(tmp_path):
    from vibqa.probe_saves import _parse_inventory_changes

    save = parse_ess(_SANCTUM)
    player = next(rec for rec in save.change_records if rec.form_id == 0x14)
    _, pos = _parse_inventory_changes(player.data, 905, save.form_ids, player.version)
    body = bytearray(player.data)
    struct.pack_into("<I", body, _SANCTUM_COUNTERS_OFFSET + 4 * 4, 80)
    assert records.snapshot(_SANCTUM)["Current Bounty"] == 0
    count = struct.unpack_from("<H", body, pos)[0]
    struct.pack_into("<H", body, pos, count + 1)
    body[pos + 2:pos + 2] = struct.pack("<Bf", 0x3D, 40)
    path = tmp_path / "changed.ess"
    path.write_bytes(_replace_change_record(_SANCTUM.read_bytes(), 0x14, bytes(body),
                                            new_flags=player.flags | 0x80))
    report = records.snapshot(path)
    assert report["Current Bounty"] == 40 and report["Largest Bounty"] == 80
    struct.pack_into("<f", body, pos + 3, float("nan"))
    path.write_bytes(_replace_change_record(_SANCTUM.read_bytes(), 0x14, bytes(body)))
    assert "Current Bounty" not in records.snapshot(path)


def test_distinguishes_crime_counters_with_a_shifted_player_body(tmp_path):
    save = parse_ess(_SANCTUM)
    body = bytearray(next(rec.data for rec in save.change_records if rec.form_id == 0x14))
    # Vary crime rows independently of kill and ownership rows, and populate the unused days slot.
    for index, value in {0: 2, 1: 99, 4: 1010, 6: 5, 28: 8, 31: 3, 32: 1, 33: 4}.items():
        struct.pack_into("<I", body, _SANCTUM_COUNTERS_OFFSET + index * 4, value)
    body[_SANCTUM_COUNTERS_OFFSET:_SANCTUM_COUNTERS_OFFSET] = b"\xef" * 13
    path = tmp_path / "changed.ess"
    path.write_bytes(_replace_change_record(_SANCTUM.read_bytes(), 0x14, bytes(body)))
    result = records.snapshot(path)
    assert result["Days Jailed"] == 2
    assert result["Days Passed"] == 1
    assert result["Largest Bounty"] == 1010
    assert result["People Killed"] == 5
    assert result["Items Stolen"] == 8
    assert result["Assaults"] == 3
    assert result["Murders"] == 1
    assert result["Horses Stolen"] == 4


def test_invalid_save_or_player_layout_returns_no_statistics(tmp_path, monkeypatch):
    assert records.snapshot(tmp_path / "missing.ess") == {}
    truncated = tmp_path / "truncated.ess"
    truncated.write_bytes(_SANCTUM.read_bytes()[:-5])
    assert records.snapshot(truncated) == {}

    save = parse_ess(_SANCTUM)
    player = next(rec for rec in save.change_records if rec.form_id == 0x14)
    body = bytearray(player.data)
    struct.pack_into("<I", body, _SANCTUM_COUNTERS_OFFSET + 34 * 4 + 18, 20)
    for damaged in (
        replace(save, parse_complete=False),
        replace(save, header_version=0x7C),
        replace(save, plugins=["Other.esm"]),
        replace(save, change_records=[]),
        replace(save, change_records=[player, player]),
        replace(save, change_records=[replace(player, version=0x7C)]),
        replace(save, change_records=[replace(player, data=bytes(body))]),
    ):
        monkeypatch.setattr(records, "parse_ess", lambda _, damaged=damaged: damaged)
        assert records.snapshot(_SANCTUM) == {}


@pytest.mark.parametrize("globals", [{}, {0x39: 0.0}, {0x39: 1.75}])
def test_unconfirmed_days_global_is_omitted_without_removing_other_statistics(globals, monkeypatch):
    save = replace(parse_ess(_SANCTUM), globals=globals)
    monkeypatch.setattr(records, "parse_ess", lambda _: save)
    result = records.snapshot(_SANCTUM)
    assert "Days Passed" not in result
    assert result["Murders"] == 0
